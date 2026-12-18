"""Deleting a saved research (Phase 9b, D-084).

A research leaves four kinds of things behind:
  1. its notes and page passages in the knowledge base (so Ask can answer from it),
  2. the full text of the pages it read, in data/pages/,
  3. its reports, in reports/,
  4. its run file, in data/runs/.

Two researches can share a page (or an exact note), and shared things are
stored once. So before removing anything, we read the OTHER saved runs and
keep whatever they still use (the user's choice, D-084).

The run file goes last: if anything fails half-way, the research is still
listed and deleting it again finishes the job (every step can be repeated).

    past = find_research("3", list_research())
    result = delete_research(past)
"""
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from research_agent import config
from research_agent.agent.history import PastResearch
from research_agent.agent.page_store import load_page, page_file_name
from research_agent.agent.researcher import ResearchResult
from research_agent.agent.run_store import RunFileError, load_run

if TYPE_CHECKING:     # only for type hints: importing the knowledge base loads ChromaDB
    from research_agent.knowledge.store import ForgetResult, KnowledgeBase

logger = logging.getLogger(__name__)


class DeleteError(RuntimeError):
    """Raised when a research can't be deleted safely; nothing has been removed."""


@dataclass
class DeleteResult:
    """What delete_research removed and kept."""

    topic: str
    run_file: str
    reports: list[str] = field(default_factory=list)   # report file names removed
    pages_removed: int = 0                              # saved page files removed
    pages_kept: int = 0                                 # pages another research still uses
    knowledge: "ForgetResult | None" = None             # notes/passages removed and kept


def other_runs(run_file: Path, runs_dir: Path) -> list[tuple[str, ResearchResult]]:
    """Every saved run except `run_file`, as (name, run) pairs.

    If one can't be read we can't know what it uses, so we stop: deleting
    could remove a page or passage that research still needs.
    """
    runs = []
    for path in sorted(runs_dir.glob("*.json")):
        if path.resolve() == run_file.resolve():
            continue
        try:
            runs.append((path.stem, load_run(path)))
        except RunFileError as error:
            raise DeleteError(
                f"Not deleted: the saved research {path.name} can't be read ({error}), so it's "
                "impossible to tell which pages it still uses. Fix or remove that file first."
            ) from error
    return runs


def saved_page_addresses(url: str, pages_dir: Path) -> set[str]:
    """Every address the saved page for `url` is filed under: the address
    itself and, for a redirected page, the other one (D-075)."""
    addresses = {url}
    try:
        page = load_page(url, pages_dir)
    except (OSError, ValueError, TypeError):
        return addresses              # unreadable: it is only filed under this address
    if page is not None:
        addresses |= {address for address in (page.url, page.final_url) if address}
    return addresses


def remove_saved_pages(deleted_urls: set[str], remaining_urls: set[str], pages_dir: Path) -> tuple[int, int]:
    """Remove the saved page files only the deleted research used.
    Returns (files removed, pages kept because another research uses them)."""
    removed = kept = 0
    for url in sorted(deleted_urls):
        if not (pages_dir / page_file_name(url)).exists():
            continue                   # never saved, or already removed with its redirect twin
        addresses = saved_page_addresses(url, pages_dir)
        if addresses & remaining_urls:
            kept += 1
            continue
        for address in addresses:
            path = pages_dir / page_file_name(address)
            if path.exists():
                path.unlink()
                removed += 1
    return removed, kept


def delete_research(
    past: PastResearch,
    kb: "KnowledgeBase | None" = None,
    runs_dir: Path = config.RUNS_DIR,
    pages_dir: Path = config.PAGES_DIR,
    labels_file: Path | None = None,
) -> DeleteResult:
    """Delete one saved research: its knowledge-base items, saved pages,
    reports and run file, keeping anything another saved research uses.

    Raises DeleteError (and removes nothing) if the run file or another saved
    run can't be read. Tests pass a knowledge base with a fake embedder.
    """
    from research_agent.knowledge.store import KnowledgeBase, run_usage

    try:
        run = load_run(past.run_file)
    except RunFileError as error:
        raise DeleteError(f"Not deleted: {past.run_file.name} can't be read ({error}).") from error
    others = other_runs(past.run_file, runs_dir)
    deleted = run_usage([(past.name, run)])
    remaining = run_usage(others)
    result = DeleteResult(topic=run.topic, run_file=past.run_file.name)

    # 1. The knowledge base first: after this, Ask can no longer answer from it.
    kb = kb or KnowledgeBase(pages_dir=pages_dir)
    result.knowledge = kb.forget_run(past.name, deleted, remaining)
    # 2. Saved pages no other research read.
    result.pages_removed, result.pages_kept = remove_saved_pages(set(deleted.urls), set(remaining.urls), pages_dir)
    # 3. Reports, 4. the run file (last, so a failure above leaves it listed to try again).
    for report in past.reports:
        if report.exists():
            report.unlink()
            result.reports.append(report.name)
    past.run_file.unlink(missing_ok=True)
    # 5. Its shown name and pin (D-085). The research is gone already, so a broken
    #    names file only gets a warning instead of failing the delete.
    from research_agent.agent.labels import LabelError, LabelStore
    try:
        LabelStore(labels_file).forget(past.name)
    except LabelError as error:
        logger.warning("deleted %s, but its name/pin could not be removed: %s", past.name, error)
    logger.info("deleted research %r (%s): %s; %d page file(s) removed, %d kept; %d report(s)",
                run.topic, past.name, result.knowledge, result.pages_removed, result.pages_kept, len(result.reports))
    return result
