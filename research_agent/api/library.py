"""Past research and saved reports for the web (Phase 6b, D-062).

The same files as `.\\agent list` / `.\\agent show` (D-058): runs in
data/runs, reports in reports/, paired by name. Read-only.

Names come from the browser, so they are checked before any file is
opened: only plain names of files that are really in the folder.
"""
from __future__ import annotations

import re
from dataclasses import asdict
from pathlib import Path

from research_agent.agent.history import PastResearch, list_research
from research_agent.agent.run_store import load_run

_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,150}$")


def safe_file(folder: Path, name: str, suffix: str) -> Path | None:
    """`folder/name+suffix` if `name` is a plain file name and that file exists there; else None.

    Refuses anything like "../.env" or "C:\\x": the result must be directly inside `folder`.
    """
    if not _SAFE_NAME.match(name) or ".." in name:
        return None
    path = folder / f"{name}{suffix}"
    if path.parent.resolve() != folder.resolve() or not path.is_file():
        return None
    return path


def topic_summary(item: PastResearch) -> dict:
    """One past research for the topic list."""
    return {
        "number": item.number, "name": item.name, "topic": item.topic,
        "when": item.when.isoformat(timespec="minutes") if item.when else None,
        "questions": item.questions, "sources": item.sources,
        "reports": [path.stem for path in item.reports],
        "latest_report": item.latest_report.stem if item.latest_report else None,
    }


def list_topics(runs_dir: Path, reports_dir: Path) -> list[dict]:
    """Every saved research, newest first."""
    return [topic_summary(item) for item in list_research(runs_dir, reports_dir)]


def topic_details(name: str, runs_dir: Path, reports_dir: Path) -> dict | None:
    """One research: its summary, sub-questions and numbered sources; None if not found."""
    run_file = safe_file(runs_dir, name, ".json")
    if run_file is None:
        return None
    item = next((p for p in list_research(runs_dir, reports_dir) if p.name == name), None)
    if item is None:                 # the file exists but can't be read
        return None
    run = load_run(run_file)
    details = topic_summary(item)
    details["sub_questions"] = [
        {"question": f.sub_question.question, "sources": len(f.pages), "stop_reason": f.stop_reason}
        for f in run.findings
    ]
    details["source_list"] = [asdict(source) for source in run.sources]
    return details


def delete_topic(name: str, runs_dir: Path, reports_dir: Path, pages_dir: Path, kb) -> dict | None:
    """Delete one saved research (D-084); what was removed and kept, or None if not found.
    Raises DeleteError (nothing removed) if a run file can't be read."""
    from research_agent.agent.delete import delete_research

    run_file = safe_file(runs_dir, name, ".json")          # never a path built from raw request input
    if run_file is None:
        return None
    item = next((p for p in list_research(runs_dir, reports_dir) if p.name == name), None)
    if item is None:                 # the file exists but can't be read
        return None
    result = delete_research(item, kb=kb, runs_dir=runs_dir, pages_dir=pages_dir)
    knowledge = result.knowledge
    return {
        "name": name, "topic": result.topic, "reports": result.reports,
        "notes_removed": knowledge.notes, "passages_removed": knowledge.chunks,
        "items_kept": knowledge.kept, "pages_removed": result.pages_removed, "pages_kept": result.pages_kept,
    }


def read_report(name: str, reports_dir: Path, runs_dir: Path) -> dict | None:
    """A saved report's Markdown, and which research it belongs to; None if not found."""
    path = safe_file(reports_dir, name, ".md")
    if path is None:
        return None
    run_name = re.sub(r"-\d+$", "", name)
    run_name = run_name if safe_file(runs_dir, run_name, ".json") else None
    return {"name": name, "run_name": run_name, "markdown": path.read_text(encoding="utf-8")}
