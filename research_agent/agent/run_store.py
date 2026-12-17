"""Save a research run to a JSON file, and load it back.

A research run costs free-tier quota (searches and LLM calls) and takes a
minute or two. Saving it means the work is never lost when the script ends,
and later steps (the report in Phase 3, the knowledge base in Phase 4) can
start from a saved run instead of researching again (D-030).

    from research_agent.agent.run_store import save_run, load_run
    path = save_run(result)          # data/runs/20261217-104205_deepseek.json
    result = load_run(path)

The file is plain JSON, so you can also open it in any editor and read it.
"""
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from research_agent import config
from research_agent.agent.planner import SubQuestion
from research_agent.agent.researcher import PageNotes, QuestionFindings, ResearchResult

# Bump this if the file layout changes, so old files can be recognised.
# 1: first version.  2: pages carry source_type / reliability (D-031).
RUN_FORMAT_VERSION = 2
# Older versions we can still read (missing fields get their defaults).
READABLE_FORMAT_VERSIONS = (1, 2)


class RunFileError(RuntimeError):
    """Raised when a saved run file cannot be read."""


def run_to_dict(result: ResearchResult) -> dict[str, Any]:
    """Turn a ResearchResult into plain dicts and lists (ready for JSON)."""
    return {
        "format": RUN_FORMAT_VERSION,
        "topic": result.topic,
        "created_at": result.created_at,
        "searches_used": result.searches_used,
        "llm_calls_used": result.llm_calls_used,
        "findings": [
            {
                "question": f.sub_question.question,
                "search_query": f.sub_question.search_query,
                "queries": f.queries,
                "stop_reason": f.stop_reason,
                "skipped": f.skipped,
                "pages": [
                    {
                        "url": p.url,
                        "title": p.title,
                        "kind": p.kind,
                        "published_date": p.published_date,
                        "fetched_at": p.fetched_at,
                        "source_type": p.source_type,
                        "reliability": p.reliability,
                        "reliability_reason": p.reliability_reason,
                        "notes": p.notes,
                    }
                    for p in f.pages
                ],
            }
            for f in result.findings
        ],
        # Not needed to load the run (it is rebuilt from the pages), but it
        # makes the file easy to read for a human.
        "sources": [
            {"id": s.id, "url": s.url, "title": s.title, "source_type": s.source_type,
             "reliability": s.reliability, "questions": s.questions}
            for s in result.sources
        ],
    }


def run_from_dict(data: dict[str, Any]) -> ResearchResult:
    """Rebuild a ResearchResult from the dict made by `run_to_dict`."""
    if data.get("format") not in READABLE_FORMAT_VERSIONS:
        raise RunFileError(
            f"Unknown run file format {data.get('format')!r} (can read {READABLE_FORMAT_VERSIONS})"
        )
    try:
        findings = [
            QuestionFindings(
                sub_question=SubQuestion(question=f["question"], search_query=f["search_query"]),
                pages=[PageNotes(**page) for page in f["pages"]],
                queries=f["queries"],
                skipped=f["skipped"],
                stop_reason=f["stop_reason"],
            )
            for f in data["findings"]
        ]
        return ResearchResult(
            topic=data["topic"],
            findings=findings,
            searches_used=data["searches_used"],
            llm_calls_used=data["llm_calls_used"],
            created_at=data["created_at"],
        )
    except (KeyError, TypeError) as error:
        raise RunFileError(f"Run file is missing or has a wrong field: {error}") from error


def run_file_name(topic: str, when: datetime | None = None) -> str:
    """A readable, Windows-safe file name, e.g. '20261217-104205_tell-me-everything-about-deepseek.json'."""
    when = when or datetime.now()
    slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")[:50].rstrip("-") or "research"
    return f"{when:%Y%m%d-%H%M%S}_{slug}.json"


def save_run(result: ResearchResult, folder: Path = config.RUNS_DIR) -> Path:
    """Save `result` as JSON in `folder` (created if needed). Returns the file path."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / run_file_name(result.topic)
    text = json.dumps(run_to_dict(result), ensure_ascii=False, indent=2)
    path.write_text(text, encoding="utf-8")
    return path


def load_run(path: Path | str) -> ResearchResult:
    """Load a run saved by `save_run`. Raises RunFileError if it cannot be read."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise RunFileError(f"Run file not found: {path}") from error
    except json.JSONDecodeError as error:
        raise RunFileError(f"Run file is not valid JSON: {path} ({error})") from error
    return run_from_dict(data)
