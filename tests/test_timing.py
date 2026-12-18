"""Tests for research_agent.timing: where a research run's time goes (9c)."""
from types import SimpleNamespace

from research_agent.llm import LLMClient
from research_agent.timing import Recorder, TimeBreakdown, breakdown_from_log, gemini_part, measure
from tests.test_llm import FakeGemini, api_error, ok


class StepClock:
    """A clock we move by hand."""

    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


LOG = """\
19:03:17 INFO    research_agent: research run started
19:03:18 DEBUG   research_agent.llm: LLM call (_LLMPlan) ok: model=gemini-2.5-flash tokens in=203 out=221 time=1.8s attempts=1
19:03:21 DEBUG   research_agent.tools.search: search 'immune cells': 5 results in 2.0s
19:03:24 DEBUG   research_agent.tools.fetch: fetched https://a.com/x: html, 325 words, language=en, truncated=False, 3.1s
19:03:25 INFO    research_agent.tools.fetch: fetch failed after 0.5s: 403 Forbidden
19:03:26 WARNING research_agent.llm: LLM gemini-2.5-flash try 1 failed: 503 UNAVAILABLE
19:03:26 INFO    research_agent.llm: LLM waiting 2.0s: Gemini is busy, waiting… retrying in 2 s (try 2 of 3)
19:03:30 DEBUG   research_agent.llm: LLM call (_LLMNotes) ok: model=gemini-2.5-flash tokens in=900 out=300 time=6.0s attempts=2
19:03:34 DEBUG   research_agent.llm: LLM call (_LLMReflection) ok: model=gemini-2.5-flash tokens in=500 out=80 time=4.0s attempts=1
19:04:00 INFO    research_agent: run saved (43s)
""".splitlines()


def test_a_log_is_split_into_its_parts() -> None:
    b = breakdown_from_log(LOG)
    assert b.total == 43                                     # 19:03:17 to 19:04:00
    assert b.parts["web search"].count == 1 and b.parts["web search"].seconds == 2.0
    assert b.parts["download"].count == 2 and b.parts["download"].seconds == 3.6   # failed downloads count too
    assert b.parts["waiting for Gemini"].seconds == 2.0
    assert b.retries == 1
    # The 2 s wait is taken out of the Gemini times (1.8 + 6.0 + 4.0 = 11.8 -> 9.8 in all).
    gemini = sum(t.seconds for part, t in b.parts.items() if part.startswith("Gemini"))
    assert round(gemini, 6) == 9.8
    assert b.parts["Gemini: notes"].count == 1


def test_an_old_log_without_waits_keeps_the_gemini_times() -> None:
    old = [line for line in LOG if "LLM waiting" not in line]
    b = breakdown_from_log(old)
    assert "waiting for Gemini" not in b.parts
    assert b.parts["Gemini: notes"].seconds == 6.0


def test_a_run_past_midnight_still_has_a_positive_total() -> None:
    b = breakdown_from_log(["23:59:50 INFO start", "00:00:10 INFO end"])
    assert b.total == 20


def test_gemini_calls_are_named_by_what_they_are_for() -> None:
    assert gemini_part("_LLMNotes") == "Gemini: notes"
    assert gemini_part("_LLMSynthesis") == gemini_part("_LLMOverview") == "Gemini: report"
    assert gemini_part("_LLMAnswer") == "Gemini: other"


def test_the_table_shows_shares_and_the_rest() -> None:
    b = TimeBreakdown(total=100.0)
    b.add("Gemini: notes", 60.0)
    b.add("download", 15.0)
    b.add("download", 5.0)
    text = b.table()
    assert "Gemini: notes" in text and "60%" in text
    assert "2 pages" in text and "10.0s" in text            # 2 downloads, 10 s each on average
    assert "other (agent itself)" in text and "20%" in text  # 100 - 60 - 20


def test_the_recorder_times_stages_and_counts_waits_apart_from_gemini() -> None:
    clock = StepClock()
    recorder = Recorder(clock)
    stage = lambda name: SimpleNamespace(kind="stage", stage=name, wait=None)

    recorder.on_event(stage("plan"))
    clock.now += 3
    recorder.on_event(stage("research"))

    def generate(llm, prompt, response_schema=None):
        clock.now += 2                                       # Gemini works 2 s
        recorder.on_event(SimpleNamespace(kind="wait", stage="research", wait={"seconds": 5.0}))
        clock.now += 5                                       # the wait
        clock.now += 1                                       # Gemini works 1 s more
        return "answer"

    timed = recorder.timed_gemini(generate)
    notes = type("_LLMNotes", (), {})
    assert timed(None, "prompt", response_schema=notes) == "answer"
    clock.now += 4
    b = recorder.finish()
    assert b.stages == {"plan": 3.0, "research": 12.0}
    assert b.parts["Gemini: notes"].seconds == 3.0           # 8 s minus the 5 s wait
    assert b.parts["waiting for Gemini"].seconds == 5.0
    assert b.total == 15.0


def test_measure_times_real_calls_and_puts_everything_back() -> None:
    original = LLMClient.generate
    client = LLMClient(models=["main"], client=FakeGemini([api_error(503, "UNAVAILABLE"), ok()]), sleep=lambda s: None)
    with measure() as recorder:
        assert client.generate("hi").text == "hello"
    b = recorder.finish()
    assert b.parts["Gemini: other"].count == 1               # a plain text call
    assert LLMClient.generate is original                    # the real method is back
