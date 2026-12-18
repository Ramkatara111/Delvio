"""A time limit for one Gemini call, all tries included (D-089, C-031).

A fake Gemini that "gets stuck" moves a fake clock forward; the fake sleep moves
it too. So these tests check minutes of waiting without really waiting.
"""
import httpx2
import pytest
from google.genai import errors

from research_agent.agent.researcher import Researcher, _LLMNotes
from research_agent.llm import LLMClient, LLMTimeLimitError
from tests.test_llm import FakeClock, api_error, ok
from tests.test_researcher import FakeFetcher, FakeLLM, FakeSearch, plan


class StuckGemini:
    """Each scripted step is (seconds the call takes, result or error to raise)."""

    def __init__(self, clock: FakeClock, script: list) -> None:
        self.clock = clock
        self.script = list(script)
        self.timeouts_ms: list[int | None] = []    # each try's own timeout
        self.models = self

    def generate_content(self, model: str, contents: str, config: object) -> object:
        options = getattr(config, "http_options", None)
        self.timeouts_ms.append(options.timeout if options else None)
        seconds, result = self.script.pop(0)
        timeout = options.timeout / 1000 if options and options.timeout else None
        if timeout is not None and seconds > timeout:
            # Like the real library: the try gives up when its own timeout is reached.
            self.clock.now += timeout
            raise httpx2.ReadTimeout("timed out")
        self.clock.now += seconds
        if isinstance(result, Exception):
            raise result
        return result


def stuck_client(script: list) -> tuple[LLMClient, StuckGemini, list[float]]:
    clock = FakeClock()
    gemini = StuckGemini(clock, script)
    slept: list[float] = []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        clock.now += seconds

    client = LLMClient(models=["main", "fallback"], client=gemini, sleep=sleep, clock=clock)
    return client, gemini, slept


def busy() -> errors.APIError:
    return api_error(503, "UNAVAILABLE")


def test_without_a_time_limit_nothing_changes() -> None:
    client, gemini, _ = stuck_client([(1, ok())])
    client.generate("hi")
    assert gemini.timeouts_ms == [None]          # the client's usual 120 s timeout applies


def test_an_answer_within_the_limit_comes_back_normally() -> None:
    client, gemini, _ = stuck_client([(50, busy()), (5, ok())])
    answer = client.generate("hi", time_limit=60)
    assert answer.attempts == 2


def test_each_try_only_gets_the_time_that_is_left() -> None:
    # Try 1 hangs 50 s, then a 2 s wait: 8 s are left, so try 2 may wait only 8 s.
    client, gemini, _ = stuck_client([(50, busy()), (8, busy()), (1, ok())])
    with pytest.raises(LLMTimeLimitError, match="within 60 s"):
        client.generate("hi", time_limit=60)
    assert gemini.timeouts_ms == [60_000, 8_000]
    assert len(gemini.script) == 1               # no third try: time was up


def test_it_never_waits_past_the_deadline() -> None:
    # After a 58 s try, the 2 s wait would end exactly at the deadline: stop instead of waiting.
    client, gemini, slept = stuck_client([(58, busy()), (1, ok())])
    with pytest.raises(LLMTimeLimitError):
        client.generate("hi", time_limit=60)
    assert slept == []


def test_a_slow_fallback_try_is_cut_off_at_the_deadline() -> None:
    # Three failures on the main model take 56 s; the slow fallback model only gets the 4 s left.
    client, gemini, _ = stuck_client([(15, busy()), (15, busy()), (20, busy()), (100, ok())])
    with pytest.raises(LLMTimeLimitError):
        client.generate("hi", time_limit=60)
    assert gemini.timeouts_ms[-1] == 4_000       # not its usual 120 s
    assert client._clock() - 1_000_000 <= 60     # the whole call stayed within its minute


def test_no_try_starts_with_too_little_time_left() -> None:
    # 59 s gone and no wait due (the next model's first try): 1 s left is too little to try.
    client, gemini, _ = stuck_client([(15, busy()), (15, busy()), (23, busy()), (1, ok())])
    with pytest.raises(LLMTimeLimitError):
        client.generate("hi", time_limit=60)
    assert len(gemini.script) == 1               # the fallback model was never called


def test_a_time_limit_error_is_an_llm_error() -> None:
    # Code that already handles LLMError (report, answers) keeps working.
    from research_agent.llm import LLMError
    assert issubclass(LLMTimeLimitError, LLMError)


# --- The researcher skips a page that took too long ----------------------------------------

class SlowPageLLM(FakeLLM):
    def generate(self, prompt: str, **kwargs: object):
        if kwargs.get("response_schema") is _LLMNotes:
            assert kwargs.get("time_limit") == 60      # every page gets its own limit
            if "https://slow.com" in prompt:
                self.calls.append({"prompt": prompt, **kwargs})
                raise LLMTimeLimitError("No answer from Gemini within 60 s.")
        return super().generate(prompt, **kwargs)


def test_a_page_that_took_too_long_is_skipped_and_the_others_are_kept() -> None:
    messages: list[str] = []
    researcher = Researcher(
        llm=SlowPageLLM(), search=FakeSearch({"q1": ["https://a.com", "https://slow.com", "https://c.com"]}),
        fetcher=FakeFetcher(), pages_per_question=3, max_rounds=1, min_sources=1,
        progress=messages.append, at_once=3, notes_time_limit=60)
    findings = researcher.research(plan("q1")).findings[0]
    assert [p.url for p in findings.pages] == ["https://a.com", "https://c.com"]
    assert "took too long (over 60 s): https://slow.com" in findings.skipped
    assert "   took too long (over 60 s), skipped: Title of https://slow.com" in messages
