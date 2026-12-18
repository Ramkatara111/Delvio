"""Tests for research_agent.progress (progress events, D-057) and how the CLI shows them."""
from research_agent.cli import ProgressPrinter
from research_agent.progress import DETAIL, STAGE, STEP, ProgressTracker, start_stage

STAGES = ["plan", "research", "store", "report"]


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def tracker_with(events: list, clock=None) -> ProgressTracker:
    return ProgressTracker(events.append, stages=STAGES, clock=clock or Clock())


def test_messages_become_stage_step_and_detail_events() -> None:
    events, clock = [], Clock()
    tracker = tracker_with(events, clock)
    start_stage(tracker, "research", steps=5, message="Researching 5 sub-questions")
    clock.now = 112.34
    tracker("[2/5] How was R1 trained?")
    tracker("   searched 'R1 training': 5 results")
    tracker("   ")                                            # empty messages are ignored
    assert [e.kind for e in events] == [STAGE, STEP, DETAIL]
    stage, step, detail = events
    assert (stage.stage, stage.stage_number, stage.stages, stage.steps) == ("research", 2, 4, 5)
    assert (step.step, step.steps, step.message, step.elapsed) == (2, 5, "How was R1 trained?", 12.3)
    assert detail.message == "searched 'R1 training': 5 results" and detail.step == 2


def test_a_new_stage_resets_the_step() -> None:
    events = []
    tracker = tracker_with(events)
    start_stage(tracker, "research", steps=2)
    tracker("[2/2] last question")
    start_stage(tracker, "report", steps=2)
    assert (events[-1].stage, events[-1].step, events[-1].steps, events[-1].message) == ("report", 0, 2, "Writing the report")


def test_events_can_be_sent_as_json() -> None:
    events = []
    tracker_with(events)("before any stage")
    assert events[0].to_dict() == {"kind": DETAIL, "stage": "", "stage_number": 0, "stages": 4,
                                   "message": "before any stage", "step": 0, "steps": 0, "elapsed": 0.0,
                                   "wait": None}


def test_start_stage_with_a_plain_function_just_prints_the_message() -> None:
    lines = []
    start_stage(lines.append, "plan", message="Planning: coffee")
    start_stage(lines.append, "store")                       # no message: nothing to print
    assert lines == ["Planning: coffee"]


def test_the_pipeline_announces_its_stages(tmp_path) -> None:
    from research_agent.agent.pipeline import research_topic
    from tests.test_pipeline import FakeKB, FakeResearcher, fake_plan

    events = []
    research_topic("Is coffee healthy?", questions=2, progress=tracker_with(events), kb=FakeKB(),
                   plan_maker=fake_plan, researcher=FakeResearcher(), runs_dir=tmp_path, pages_dir=tmp_path)
    assert [e.stage for e in events if e.kind == STAGE] == ["plan", "research", "store"]


def test_the_cli_prints_events_readably() -> None:
    lines, clock = [], Clock()
    tracker = ProgressTracker(ProgressPrinter(lines.append), stages=STAGES, clock=clock)
    start_stage(tracker, "research", steps=5, message="Researching 5 sub-questions")
    clock.now = 138
    tracker("[2/5] How was R1 trained?")
    tracker("   took 8 notes (paper, reliability high)")
    assert lines == ["\n[2/4 Researching] Researching 5 sub-questions   0s",
                     "[2/4 Researching] Question 2/5: How was R1 trained?   38s",
                     "      took 8 notes (paper, reliability high)"]
