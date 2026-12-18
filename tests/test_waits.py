"""Live wait messages (9c): when Gemini is busy or rate-limited, the agent says
so before it waits, so the screen never looks frozen.

Everything here uses a fake Gemini and a fake sleep: no real calls, no real waiting.
"""
import argparse

from research_agent.agent.pipeline import research_topic
from research_agent.llm import ALL_BUSY, BUSY, NO_ANSWER, RATE_LIMITED, LLMClient, report_waits
from research_agent.progress import WAIT, ProgressTracker, show_waits
from tests.test_llm import FakeClock, FakeGemini, api_error, ok, quota_error
from tests.test_pipeline import FakeKB, FakeResearcher, fake_plan

import httpx2


def busy_client(script: list, **settings) -> tuple[LLMClient, list[float]]:
    """An LLMClient on a scripted fake Gemini; returns it and the list of sleeps it made."""
    slept: list[float] = []
    client = LLMClient(models=["main", "fallback"], client=FakeGemini(script), sleep=slept.append,
                       clock=FakeClock(), **settings)
    return client, slept


def test_each_wait_is_announced_before_it_happens() -> None:
    client, slept = busy_client([api_error(503, "UNAVAILABLE"), api_error(503, "UNAVAILABLE"), ok()])
    waits = []
    with report_waits(waits.append):
        client.generate("hi")
    assert [w.seconds for w in waits] == slept == [2.0, 4.0]            # the same waits, in order
    assert [w.reason for w in waits] == [BUSY, BUSY]
    assert [w.attempt for w in waits] == ["try 2 of 3", "try 3 of 3"]
    assert waits[0].message == "Gemini is busy, waiting… retrying in 2 s (try 2 of 3)"
    assert waits[0].until == 1_000_002.0                                 # the clock's "now" + 2 s


def test_a_rate_limit_says_so_and_uses_googles_wait() -> None:
    client, slept = busy_client([quota_error(20), ok()])
    waits = []
    with report_waits(waits.append):
        client.generate("hi")
    assert slept == [20.0]
    assert waits[0].reason == RATE_LIMITED
    assert waits[0].message == "Gemini's per-minute limit was reached, waiting… retrying in 20 s (try 2 of 3)"


def test_network_problems_and_the_fallback_model_are_named() -> None:
    timeout = httpx2.ReadTimeout("slow")
    client, _ = busy_client([timeout, timeout, timeout, api_error(503, "UNAVAILABLE"), ok()])
    waits = []
    with report_waits(waits.append):
        client.generate("hi")
    assert [w.reason for w in waits] == [NO_ANSWER, NO_ANSWER, BUSY]
    assert waits[-1].attempt == "try 2 of 3, fallback model"


def test_the_cool_down_between_rounds_is_announced() -> None:
    busy = api_error(503, "UNAVAILABLE")
    client, slept = busy_client([busy, busy, ok()], attempts_per_model=1, passes=2, cooldown_seconds=20)
    waits = []
    with report_waits(waits.append):
        client.generate("hi")
    assert slept == [20]
    assert (waits[0].reason, waits[0].attempt) == (ALL_BUSY, "round 2 of 2")


def test_without_a_listener_nothing_changes() -> None:
    client, slept = busy_client([api_error(503, "UNAVAILABLE"), ok()])
    assert client.generate("hi").text == "hello"
    assert slept == [2.0]


def test_the_listener_only_lasts_for_its_block() -> None:
    client, _ = busy_client([api_error(503, "UNAVAILABLE"), ok(), api_error(503, "UNAVAILABLE"), ok()])
    waits = []
    with report_waits(waits.append):
        client.generate("inside")
    client.generate("outside")
    assert len(waits) == 1


def test_a_progress_tracker_turns_waits_into_wait_events() -> None:
    events = []
    tracker = ProgressTracker(events.append, stages=["plan"])
    client, _ = busy_client([api_error(503, "UNAVAILABLE"), ok()])
    with show_waits(tracker):
        client.generate("hi")
    assert events[0].kind == WAIT
    assert events[0].message == "Gemini is busy, waiting… retrying in 2 s (try 2 of 3)"
    assert events[0].to_dict()["wait"] == {"reason": BUSY, "seconds": 2.0, "attempt": "try 2 of 3",
                                           "until": 1_000_002.0, "next": "retrying", "message": events[0].message}


def test_a_plain_progress_function_gets_the_text() -> None:
    lines = []
    client, _ = busy_client([api_error(503, "UNAVAILABLE"), ok()])
    with show_waits(lines.append):
        client.generate("hi")
    assert lines == ["Gemini is busy, waiting… retrying in 2 s (try 2 of 3)"]


def test_research_shows_waits_in_its_progress(tmp_path) -> None:
    """A busy Gemini while planning shows up as a WAIT event in the research's progress."""
    client, _ = busy_client([api_error(503, "UNAVAILABLE"), ok()])

    def busy_plan(topic: str, max_questions: int = 5):
        client.generate("plan this")            # Gemini is busy once, then answers
        return fake_plan(topic, max_questions)

    events = []
    tracker = ProgressTracker(events.append, stages=["plan", "research", "store", "report"])
    research_topic("T", progress=tracker, kb=FakeKB(), plan_maker=busy_plan, researcher=FakeResearcher(),
                   runs_dir=tmp_path / "runs", pages_dir=tmp_path / "pages")
    waits = [event for event in events if event.kind == WAIT]
    assert len(waits) == 1 and waits[0].stage == "plan"


def test_the_command_line_prints_waits_while_answering(monkeypatch) -> None:
    import research_agent.agent.orchestrator as orchestrator
    from research_agent.cli import Asker
    from research_agent.qa.answer import Answer

    class BusyChat:
        """A chat whose Gemini is busy once before it answers."""
        kb = None

        def ask(self, text: str, rewrite: bool = True) -> Answer:
            client, _ = busy_client([api_error(503, "UNAVAILABLE"), ok()])
            client.generate(text)
            return Answer(question=text, sentences=[], sources=[], passages=[])

    monkeypatch.setattr(orchestrator, "decide", lambda text, kb: orchestrator.Route(
        action="answer", reason="a question", best_similarity=0.9, bare_topic=False))
    said = []
    args = argparse.Namespace(research=False, no_research=True)
    Asker(args, BusyChat(), said.append, ask_user=lambda prompt: "n").handle("Who founded DeepSeek?")
    assert "... Gemini is busy, waiting… retrying in 2 s (try 2 of 3)" in said
