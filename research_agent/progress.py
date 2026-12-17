"""Progress events: which stage and step the agent is on (D-057).

    from research_agent.progress import ProgressTracker
    tracker = ProgressTracker(listener, stages=["plan", "research", "store", "report"])
    research_and_report("coffee", progress=tracker)

The agent's code reports progress as short text messages ("[2/5] How was R1
trained?", "   searched 'R1 training': 5 results"). A ProgressTracker is a
drop-in `progress` function that turns those messages into ProgressEvents
with a stage ("2 of 4: researching"), a step ("question 2 of 5"), and the
elapsed time, and passes them to a `listener`: the command line prints them,
the web server (Phase 6b) will stream them. Stage starts are announced by
the pipeline with `start_stage()`.
"""
from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass

STAGE_LABELS = {
    "plan": "Planning",
    "research": "Researching",
    "store": "Saving and adding to the knowledge base",
    "report": "Writing the report",
}
STEP_WORDS = {"research": "Question", "report": "Section"}   # what one step of a stage is called

STAGE, STEP, DETAIL = "stage", "step", "detail"
_STEP = re.compile(r"^\[(\d+)/(\d+)\]\s*(.*)$")


@dataclass
class ProgressEvent:
    """One progress update."""

    kind: str               # STAGE (a new stage started), STEP (next question/section), DETAIL
    stage: str              # "plan", "research", "store", "report" (or "" before any stage)
    stage_number: int       # 1-based position of the stage in this run
    stages: int             # how many stages this run has
    message: str
    step: int = 0           # e.g. question 2 ...
    steps: int = 0          # ... of 5
    elapsed: float = 0.0    # seconds since the run started

    def __str__(self) -> str:
        return self.message

    def to_dict(self) -> dict:
        return asdict(self)


class ProgressTracker:
    """A `progress` function (takes text) that sends ProgressEvents to `listener`."""

    def __init__(
        self,
        listener: Callable[[ProgressEvent], None],
        stages: list[str],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.listener = listener
        self.stages = stages
        self.clock = clock
        self.started = clock()
        self.stage = ""
        self.step = 0
        self.steps = 0

    def start(self, stage: str, steps: int = 0, message: str = "") -> None:
        """A new stage begins (e.g. "research" with 5 questions)."""
        self.stage, self.step, self.steps = stage, 0, steps
        self._emit(STAGE, message or STAGE_LABELS.get(stage, stage))

    def __call__(self, message: str) -> None:
        """A text message from the agent: "[i/n] ..." is the next step, anything else a detail."""
        text = message.strip()
        if not text:
            return
        match = _STEP.match(text)
        if match:
            self.step, self.steps = int(match.group(1)), int(match.group(2))
            self._emit(STEP, match.group(3))
        else:
            self._emit(DETAIL, text)

    def _emit(self, kind: str, message: str) -> None:
        number = self.stages.index(self.stage) + 1 if self.stage in self.stages else 0
        self.listener(ProgressEvent(
            kind=kind, stage=self.stage, stage_number=number, stages=len(self.stages), message=message,
            step=self.step, steps=self.steps, elapsed=round(self.clock() - self.started, 1),
        ))


def start_stage(progress: Callable[[str], None], stage: str, steps: int = 0, message: str = "") -> None:
    """Announce a stage: to a ProgressTracker as a stage event, to a plain function as text."""
    if isinstance(progress, ProgressTracker):
        progress.start(stage, steps, message)
    elif message:
        progress(message)
