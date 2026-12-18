"""Where does a research run's time go? (9c)

    python -m scripts.measure_research "How do heat pumps work?"            # a real run: costs quota
    python -m scripts.measure_research "..." --questions 3 --pages 2
    python -m scripts.measure_research --logs logs\20261217-*.log            # earlier runs: free

A real run here is a SANDBOX: the run, its pages and report go to a temporary
folder and an in-memory knowledge base, so nothing is added to your saved
research (but the Gemini calls and web searches are real and count towards
the free quota). The breakdown is saved in data/evals/ for before/after
comparisons.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from research_agent import config
from research_agent.logging_setup import setup_logging
from research_agent.timing import TimeBreakdown, breakdown_from_log, measure


def measure_run(topic: str, questions: int, pages: int) -> TimeBreakdown:
    """Research and write a report for `topic` in a sandbox, timing every part."""
    import chromadb

    from research_agent.agent.pipeline import research_topic
    from research_agent.knowledge.store import KnowledgeBase
    from research_agent.progress import ProgressTracker, show_waits, start_stage
    from research_agent.report.writer import render_markdown, save_report, write_report
    from research_agent.cli import ProgressPrinter

    printer = ProgressPrinter(print)
    with tempfile.TemporaryDirectory(prefix="measure_") as folder, measure() as recorder:
        root = Path(folder)

        def listener(event) -> None:
            recorder.on_event(event)
            printer(event)

        tracker = ProgressTracker(listener, stages=["plan", "research", "store", "report"])
        kb = KnowledgeBase(client=chromadb.EphemeralClient(), collection_name="measure", pages_dir=root / "pages")
        outcome = research_topic(topic, questions=questions, pages=pages, progress=tracker, kb=kb,
                                 runs_dir=root / "runs", pages_dir=root / "pages")
        if outcome.result.sources:
            with show_waits(tracker):
                start_stage(tracker, "report", steps=len(outcome.result.findings), message="Writing the report")
                report = write_report(outcome.result, progress=tracker)
                save_report(render_markdown(report), report.topic, folder=root / "reports")
        breakdown = recorder.finish()
        print(f"\nSources: {len(outcome.result.sources)}")
    return breakdown


def save(breakdown: TimeBreakdown, topic: str, questions: int, pages: int) -> Path:
    config.EVALS_DIR.mkdir(parents=True, exist_ok=True)
    path = config.EVALS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}_timing.json"
    path.write_text(json.dumps({"topic": topic, "questions": questions, "pages": pages,
                                **breakdown.to_dict()}, indent=2), encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure where a research run's time goes.")
    parser.add_argument("topic", nargs="?", help="research this topic in a sandbox (costs free quota)")
    parser.add_argument("--questions", type=int, default=config.PLAN_MAX_QUESTIONS)
    parser.add_argument("--pages", type=int, default=config.RESEARCH_PAGES_PER_QUESTION)
    parser.add_argument("--logs", nargs="+", type=Path, help="read earlier runs' log files instead (free)")
    args = parser.parse_args(argv)
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if args.logs:
        for path in args.logs:
            print(f"\n=== {path.name}")
            print(breakdown_from_log(path.read_text(encoding="utf-8", errors="replace").splitlines()).table())
        return 0
    if not args.topic:
        parser.error("give a topic, or --logs")
    setup_logging(f"measure {args.topic}")
    breakdown = measure_run(args.topic, args.questions, args.pages)
    print("\n" + breakdown.table())
    print(f"\nSaved: {save(breakdown, args.topic, args.questions, args.pages)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
