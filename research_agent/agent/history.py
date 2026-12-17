"""Past research: the saved runs and their reports (Phase 6a, D-058).

    for past in list_research():
        print(past.number, past.when, past.topic, past.reports)

A run file `data/runs/<name>.json` and its reports `reports/<name>.md`,
`reports/<name>-2.md`... share the same name (D-039), so pairing them needs
no index file. Newest first; numbered 1, 2, 3... in that order so the
command line can say `.\\agent show 1`.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from research_agent import config
from research_agent.agent.run_store import RunFileError, load_run

logger = logging.getLogger(__name__)

_WHEN = re.compile(r"^(\d{8}-\d{6})_")


@dataclass
class PastResearch:
    """One saved research run and the reports written from it."""

    number: int                   # 1 = newest
    name: str                     # file name without .json, e.g. "20261217-180909_tell-me-..."
    topic: str
    when: datetime | None         # from the file name
    questions: int
    sources: int
    run_file: Path
    reports: list[Path] = field(default_factory=list)   # oldest first; the last is the newest

    @property
    def latest_report(self) -> Path | None:
        return self.reports[-1] if self.reports else None


def run_time(name: str) -> datetime | None:
    """The time in a run file name ("20261217-180909_...") or None."""
    match = _WHEN.match(name)
    return datetime.strptime(match.group(1), "%Y%m%d-%H%M%S") if match else None


def reports_for(name: str, reports_dir: Path) -> list[Path]:
    """Reports written from run `name`: name.md, name-2.md, name-3.md... (oldest first)."""
    found = []
    for path in reports_dir.glob(f"{name}*.md"):
        rest = path.stem[len(name):]
        if rest == "":
            found.append((1, path))
        elif re.fullmatch(r"-\d+", rest):
            found.append((int(rest[1:]), path))
    return [path for _, path in sorted(found)]


def list_research(runs_dir: Path = config.RUNS_DIR, reports_dir: Path = config.REPORTS_DIR) -> list[PastResearch]:
    """Every saved run, newest first. Unreadable run files are skipped (and logged)."""
    past = []
    for run_file in sorted(runs_dir.glob("*.json"), reverse=True):
        try:
            run = load_run(run_file)
        except RunFileError as error:
            logger.warning("skipping %s: %s", run_file.name, error)
            continue
        past.append(PastResearch(
            number=len(past) + 1, name=run_file.stem, topic=run.topic, when=run_time(run_file.stem),
            questions=len(run.findings), sources=len(run.sources), run_file=run_file,
            reports=reports_for(run_file.stem, reports_dir),
        ))
    return past


def find_research(choice: str, past: list[PastResearch]) -> PastResearch | None:
    """Pick one by its number ("1") or by words of its topic ("deepseek v3"); None if no match."""
    choice = choice.strip()
    if choice.isdigit():
        number = int(choice)
        return next((p for p in past if p.number == number), None)
    words = choice.lower().split()
    matches = [p for p in past if all(w in p.topic.lower() for w in words)]
    return matches[0] if matches else None        # newest match
