"""The shared Gemini limiter and the run-at-once helper (D-088).

The limiter tests use a fake clock and a fake sleep for the per-minute rule (no
real waiting), and short real threads for the "at most N at once" rule.
"""
import contextvars
import threading
import time

import pytest

from research_agent.concurrency import run_at_once
from research_agent.limiter import GEMINI_LIMITER, RateLimiter
from research_agent.llm import PACING, LLMClient, report_waits
from tests.test_llm import FakeClock, FakeGemini, ok


class StepClock:
    """A clock that only moves when the fake sleep says so."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


# --- The limiter -----------------------------------------------------------------------------

def test_requests_within_the_per_minute_limit_never_wait() -> None:
    clock = StepClock()
    limiter = RateLimiter(at_once=3, per_minute=3, clock=clock, sleep=clock.sleep)
    for _ in range(3):
        with limiter.slot():
            clock.now += 1
    assert clock.slept == []


def test_the_request_over_the_limit_waits_until_the_oldest_is_a_minute_old() -> None:
    clock = StepClock()
    limiter = RateLimiter(at_once=3, per_minute=3, clock=clock, sleep=clock.sleep)
    announced: list[float] = []
    for _ in range(3):
        with limiter.slot():
            clock.now += 10                  # starts at 1000, 1010, 1020
    with limiter.slot(on_wait=announced.append):   # at 1030: the first was 30 s ago
        pass
    assert clock.slept == [30.0] and announced == [30.0]


def test_starts_older_than_a_minute_no_longer_count() -> None:
    clock = StepClock()
    limiter = RateLimiter(at_once=3, per_minute=2, clock=clock, sleep=clock.sleep)
    with limiter.slot():
        pass
    with limiter.slot():
        pass
    clock.now += 61
    with limiter.slot():
        pass
    assert clock.slept == []


def test_at_most_n_requests_are_inside_at_the_same_time() -> None:
    limiter = RateLimiter(at_once=2, per_minute=100)
    lock = threading.Lock()
    inside = most = 0

    def request(_: int) -> None:
        nonlocal inside, most
        with limiter.slot():
            with lock:
                inside += 1
                most = max(most, inside)
            time.sleep(0.05)
            with lock:
                inside -= 1

    run_at_once(request, list(range(6)), at_once=6)
    assert most == 2


# --- The limiter inside the LLM client -------------------------------------------------------

def test_a_per_minute_wait_is_announced_like_the_other_waits() -> None:
    clock = StepClock()
    limiter = RateLimiter(at_once=3, per_minute=1, clock=clock, sleep=clock.sleep)
    client = LLMClient(models=["main"], client=FakeGemini([ok(), ok()]), sleep=lambda s: None,
                       clock=FakeClock(), limiter=limiter)
    waits = []
    with report_waits(waits.append):
        client.generate("one")
        client.generate("two")            # 1 a minute: this one waits 60 s
    assert clock.slept == [60.0]
    assert [w.reason for w in waits] == [PACING]
    assert waits[0].message == ("Keeping under Gemini's free limit of 15 requests a minute, "
                                "waiting… next request in 60 s")


def test_fake_clients_have_no_limiter_and_real_ones_share_one() -> None:
    assert LLMClient(models=["main"], client=FakeGemini([]))._limiter is None
    assert GEMINI_LIMITER.at_once == 3 and GEMINI_LIMITER.per_minute == 14


# --- run_at_once -----------------------------------------------------------------------------

def test_results_come_back_in_the_order_of_the_items() -> None:
    def slow_square(n: int) -> int:
        time.sleep(0.05 * (4 - n))      # the first item finishes last
        return n * n

    assert run_at_once(slow_square, [1, 2, 3], at_once=3) == [1, 4, 9]


def test_items_really_run_at_the_same_time() -> None:
    started = time.monotonic()
    run_at_once(lambda _: time.sleep(0.2), [1, 2, 3], at_once=3)
    assert time.monotonic() - started < 0.5          # one by one would take 0.6 s


def test_each_thread_sees_the_callers_context() -> None:
    # Who is told about waits lives in a ContextVar: the threads must see it too.
    setting = contextvars.ContextVar("setting", default="unset")
    setting.set("from the caller")
    assert run_at_once(lambda _: setting.get(), [1, 2], at_once=2) == ["from the caller"] * 2


def test_an_error_in_one_item_is_raised_to_the_caller() -> None:
    def maybe_fail(n: int) -> int:
        if n == 2:
            raise ValueError("item 2 failed")
        return n

    with pytest.raises(ValueError, match="item 2 failed"):
        run_at_once(maybe_fail, [1, 2, 3], at_once=3)


def test_one_at_a_time_runs_in_the_callers_thread() -> None:
    caller = threading.get_ident()
    assert run_at_once(lambda _: threading.get_ident(), [1, 2], at_once=1) == [caller, caller]
