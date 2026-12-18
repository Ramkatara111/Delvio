"""Where a research run's time goes (9c): measured during a run, or read from a run's log.

Before making research faster we measure it, so we know which part is worth
speeding up. A `TimeBreakdown` adds up the seconds spent on each kind of work:

    Gemini: notes        26 calls   98.4 s
    Gemini: reflection    9 calls   21.0 s
    web search            9 calls   16.2 s
    download             14 pages   31.5 s
    waiting for Gemini    4 waits   22.0 s
    ...

`measure()` records a live run by timing the real functions as they are called;
`breakdown_from_log()` reads the same numbers from a log file of an earlier run
(older logs don't record waits, so there they are part of the Gemini times).
"""
from __future__ import annotations

import functools
import re
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from unittest import mock

# What each kind of Gemini call is for (the name of the JSON shape it must return).
GEMINI_PURPOSES = {
    "_LLMPlan": "plan",
    "_LLMNotes": "notes",
    "_LLMReflection": "reflection",
    "_LLMSynthesis": "report",
    "_LLMOverview": "report",
}

# The parts of a run, in the order they are shown.
PARTS = [
    "Gemini: plan", "Gemini: notes", "Gemini: reflection", "Gemini: report", "Gemini: other",
    "waiting for Gemini", "web search", "download", "page cache lookup", "knowledge base",
]
UNITS = {"web search": "searches", "download": "pages", "page cache lookup": "lookups",
         "waiting for Gemini": "waits", "knowledge base": "adds"}


def gemini_part(purpose: str) -> str:
    """"_LLMNotes" -> "Gemini: notes"."""
    return f"Gemini: {GEMINI_PURPOSES.get(purpose, 'other')}"


@dataclass
class Tally:
    """How often something happened and how long it took in total."""

    count: int = 0
    seconds: float = 0.0

    def add(self, seconds: float) -> None:
        self.count += 1
        self.seconds += seconds


@dataclass
class TimeBreakdown:
    """The seconds a run spent on each part, plus its stages' wall-clock times."""

    total: float = 0.0                                          # first to last moment of the run
    parts: dict[str, Tally] = field(default_factory=dict)       # see PARTS
    stages: dict[str, float] = field(default_factory=dict)      # "plan", "research", "store", "report"
    retries: int = 0                                            # failed Gemini tries (logs)

    def add(self, part: str, seconds: float) -> None:
        self.parts.setdefault(part, Tally()).add(seconds)

    def counted(self) -> float:
        """Seconds explained by the parts (the rest is the agent's own work: chunking, saving...)."""
        return sum(tally.seconds for tally in self.parts.values())

    def table(self) -> str:
        """The breakdown as text, largest share first after the stages."""
        lines = [f"Total: {self.total:.0f} s"]
        if self.stages:
            lines.append("Stages: " + ", ".join(f"{stage} {seconds:.0f} s" for stage, seconds in self.stages.items()))
        lines.append("")
        lines.append(f"{'part':<22}{'count':>15}{'seconds':>10}{'share':>8}{'average':>10}")
        order = sorted(self.parts, key=lambda part: -self.parts[part].seconds)
        for part in order:
            tally = self.parts[part]
            unit = UNITS.get(part, "calls")
            share = tally.seconds / self.total * 100 if self.total else 0.0
            average = tally.seconds / tally.count if tally.count else 0.0
            lines.append(f"{part:<22}{tally.count:>6} {unit:<8}{tally.seconds:>10.1f}{share:>7.0f}%{average:>9.1f}s")
        rest = max(0.0, self.total - self.counted())
        if self.total:
            lines.append(f"{'other (agent itself)':<22}{'':>15}{rest:>10.1f}{rest / self.total * 100:>7.0f}%")
        if self.retries:
            lines.append(f"\nFailed Gemini tries (retried): {self.retries}")
        return "\n".join(lines)

    def to_dict(self) -> dict:
        return {"total": round(self.total, 1), "stages": {k: round(v, 1) for k, v in self.stages.items()},
                "parts": {k: {"count": v.count, "seconds": round(v.seconds, 1)} for k, v in self.parts.items()},
                "retries": self.retries}


# --- Measuring a live run --------------------------------------------------------------

class Recorder:
    """Collects timings while a run is going (used by `measure()`)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.breakdown = TimeBreakdown()
        self.started = clock()
        self._stage: tuple[str, float] | None = None
        self._waited_in_call = 0.0     # waits inside the Gemini call going on now

    def on_event(self, event) -> None:
        """A progress event: stage changes give the stages' times; waits are counted."""
        now = self.clock()
        if event.kind == "stage":
            self._close_stage(now)
            self._stage = (event.stage, now)
        elif event.kind == "wait" and event.wait:
            self.breakdown.add("waiting for Gemini", event.wait["seconds"])
            self._waited_in_call += event.wait["seconds"]

    def finish(self) -> TimeBreakdown:
        now = self.clock()
        self._close_stage(now)
        self.breakdown.total = now - self.started
        return self.breakdown

    def _close_stage(self, now: float) -> None:
        if self._stage:
            stage, since = self._stage
            self.breakdown.stages[stage] = self.breakdown.stages.get(stage, 0.0) + now - since

    def timed(self, part: Callable[..., str], original: Callable) -> Callable:
        """Wrap a method so each call's time is added to `part(*args, **kwargs)`."""
        @functools.wraps(original)
        def wrapper(*args, **kwargs):
            start = self.clock()
            try:
                return original(*args, **kwargs)
            finally:
                self.breakdown.add(part(*args, **kwargs), self.clock() - start)
        return wrapper

    def timed_gemini(self, original: Callable) -> Callable:
        """Like `timed`, but the waits inside the call are counted as waiting, not as Gemini's time."""
        @functools.wraps(original)
        def wrapper(llm, prompt, *args, response_schema=None, **kwargs):
            self._waited_in_call = 0.0
            start = self.clock()
            try:
                return original(llm, prompt, *args, response_schema=response_schema, **kwargs)
            finally:
                seconds = self.clock() - start - self._waited_in_call
                purpose = response_schema.__name__ if response_schema else "text"
                self.breakdown.add(gemini_part(purpose), max(0.0, seconds))
        return wrapper


@contextmanager
def measure(clock: Callable[[], float] = time.monotonic) -> Iterator[Recorder]:
    """Time every Gemini call, web search, download, cached page and knowledge-base add
    made inside this block. Pass `recorder.on_event` as (part of) the progress listener;
    call `recorder.finish()` at the end for the breakdown.

    It works by temporarily wrapping the real functions (the same trick tests use to
    replace them), so the agent's code needs no timing code of its own.
    """
    from research_agent.agent import researcher
    from research_agent.knowledge.store import KnowledgeBase
    from research_agent.llm import LLMClient
    from research_agent.tools.fetch import PageFetcher
    from research_agent.tools.search import WebSearch

    recorder = Recorder(clock)

    def cached_page_part(*args, **kwargs) -> str:
        return "page cache lookup"

    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(LLMClient, "generate", recorder.timed_gemini(LLMClient.generate)))
        stack.enter_context(mock.patch.object(
            WebSearch, "search", recorder.timed(lambda *a, **k: "web search", WebSearch.search)))
        stack.enter_context(mock.patch.object(
            PageFetcher, "fetch", recorder.timed(lambda *a, **k: "download", PageFetcher.fetch)))
        stack.enter_context(mock.patch.object(
            KnowledgeBase, "add_run", recorder.timed(lambda *a, **k: "knowledge base", KnowledgeBase.add_run)))
        stack.enter_context(mock.patch.object(
            researcher, "load_fresh_page", recorder.timed(cached_page_part, researcher.load_fresh_page)))
        yield recorder


# --- Reading an earlier run's log ------------------------------------------------------

_TIME = re.compile(r"^(\d\d):(\d\d):(\d\d) ")
_LLM_OK = re.compile(r"LLM call \((\w+)\) ok: .* time=([\d.]+)s attempts=(\d+)")
_SEARCH = re.compile(r"research_agent\.tools\.search: search .*: \d+ results? in ([\d.]+)s")
_FETCHED = re.compile(r"research_agent\.tools\.fetch: fetched .*, ([\d.]+)s")
_FETCH_FAILED = re.compile(r"fetch failed after ([\d.]+)s")
_WAITING = re.compile(r"LLM waiting ([\d.]+)s")
_TRY_FAILED = re.compile(r"LLM \S+ try \d+ failed")


def breakdown_from_log(lines: list[str]) -> TimeBreakdown:
    """The same breakdown from a research run's log file (logs/<time>_<topic>.log).

    Logs only have whole seconds for the overall time, but each call's own
    time to 0.1 s. Logs from before 9c don't record waits: there, waiting is
    included in the Gemini times (`retries` says how often Gemini failed).
    Newer logs do; the waits are then taken out of the Gemini times in
    proportion (a close estimate: the log doesn't say which call each wait
    belonged to).
    """
    result = TimeBreakdown()
    first = last = None
    for line in lines:
        stamp = _TIME.match(line)
        if stamp:
            seconds = int(stamp[1]) * 3600 + int(stamp[2]) * 60 + int(stamp[3])
            if first is None:
                first = seconds
            if last is not None and seconds < last:      # past midnight
                seconds += 24 * 3600
            last = seconds
        if match := _LLM_OK.search(line):
            result.add(gemini_part(match[1]), float(match[2]))
        elif match := _SEARCH.search(line):
            result.add("web search", float(match[1]))
        elif match := _FETCHED.search(line) or _FETCH_FAILED.search(line):
            result.add("download", float(match[1]))
        elif match := _WAITING.search(line):
            result.add("waiting for Gemini", float(match[1]))
        elif _TRY_FAILED.search(line):
            result.retries += 1
    # Newer logs record waits separately: take them out of the Gemini times they are part of.
    waited = result.parts.get("waiting for Gemini", Tally()).seconds
    gemini = [part for part in result.parts if part.startswith("Gemini")]
    total_gemini = sum(result.parts[part].seconds for part in gemini)
    if waited and total_gemini:
        for part in gemini:
            result.parts[part].seconds -= waited * result.parts[part].seconds / total_gemini
    result.total = float(last - first) if first is not None and last is not None else 0.0
    return result
