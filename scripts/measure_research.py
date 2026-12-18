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


def measure_run(topic: str, questions: int, pages: int, plan=None,
                one_at_a_time: bool = False) -> tuple[TimeBreakdown, dict]:
    """Research and write a report for `topic` in a sandbox, timing every part.

    `plan`: research this plan instead of making a new one (to compare two ways of
    running on the same sub-questions). `one_at_a_time`: the old way, before D-088
    and D-089 (pages and report sections one by one, no time limit per page).
    Returns the time breakdown and a few numbers about the report's quality.
    """
    import chromadb

    from research_agent.agent.pipeline import research_topic
    from research_agent.agent.researcher import Researcher
    from research_agent.knowledge.store import KnowledgeBase
    from research_agent.progress import ProgressTracker, show_waits, start_stage
    from research_agent.report.writer import render_markdown, save_report, write_report
    from research_agent.cli import ProgressPrinter

    at_once = 1 if one_at_a_time else config.GEMINI_MAX_AT_ONCE
    printer = ProgressPrinter(print)
    report = None
    with tempfile.TemporaryDirectory(prefix="measure_") as folder, measure() as recorder:
        root = Path(folder)

        def listener(event) -> None:
            recorder.on_event(event)
            printer(event)

        tracker = ProgressTracker(listener, stages=["plan", "research", "store", "report"])
        kb = KnowledgeBase(client=chromadb.EphemeralClient(), collection_name="measure", pages_dir=root / "pages")
        researcher = Researcher(pages_per_question=pages, progress=tracker, at_once=at_once,
                                notes_time_limit=None if one_at_a_time else config.NOTES_TIME_LIMIT_SECONDS)
        extra = {} if plan is None else {"plan_maker": lambda topic, max_questions: plan}
        outcome = research_topic(topic, questions=questions, pages=pages, progress=tracker, kb=kb,
                                 researcher=researcher, runs_dir=root / "runs", pages_dir=root / "pages", **extra)
        if outcome.result.sources:
            with show_waits(tracker):
                start_stage(tracker, "report", steps=len(outcome.result.findings), message="Writing the report")
                report = write_report(outcome.result, progress=tracker, at_once=at_once)
                markdown = render_markdown(report)
                save_report(markdown, report.topic, folder=root / "reports")
                config.EVALS_DIR.mkdir(parents=True, exist_ok=True)
                mode = "one-at-a-time" if one_at_a_time else "parallel"
                (config.EVALS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}_{mode}_report.md").write_text(
                    markdown, encoding="utf-8")
        breakdown = recorder.finish()
        print(f"\nSources: {len(outcome.result.sources)}")
    return breakdown, report_quality(outcome.result, report)


def report_quality(result, report) -> dict:
    """Numbers to compare two runs' reports: what was found, cited and checked."""
    from research_agent.agent.researcher import trusted_sources
    from research_agent.report.writer import cited_ids, synthesis_failed

    findings = result.findings
    quality = {
        "sources": len(result.sources),
        "notes": sum(len(page.notes) for f in findings for page in f.pages),
        "questions with 2+ trusted sources": sum(trusted_sources(f) >= 2 for f in findings),
        "pages that took too long": sum(r.startswith("took too long") for f in findings for r in f.skipped),
    }
    if report is not None:
        quality.update({
            "key points": sum(len(s.key_points) for s in report.sections),
            "sources cited": len(cited_ids(report.sections)),
            "summary sentences": len(report.summary),
            "facts with numbers": report.facts_with_numbers,
            "numbers not found in sources": report.facts_unverified,
            "sections that failed": sum(synthesis_failed(s) for s in report.sections),
        })
    return quality


def compare(topic: str, questions: int, pages: int) -> dict:
    """The same plan, researched one page at a time and then three at a time."""
    from research_agent.agent.planner import make_plan

    plan = make_plan(topic, max_questions=questions)
    print(f"Plan ({len(plan.sub_questions)} sub-questions), used by both runs:")
    for sub in plan.sub_questions:
        print(f"  - {sub.question}")
    runs = {}
    for name, one_at_a_time in (("one at a time", True), ("parallel", False)):
        print(f"\n===== {name} =====")
        breakdown, quality = measure_run(topic, questions, pages, plan=plan, one_at_a_time=one_at_a_time)
        print("\n" + breakdown.table())
        runs[name] = {"seconds": round(breakdown.total, 1), **quality, "timing": breakdown.to_dict()}
    print("\n" + comparison_table(runs))
    return {"topic": topic, "plan": [s.question for s in plan.sub_questions], "runs": runs}


def comparison_table(runs: dict) -> str:
    """Side by side: one row per number, one column per run."""
    names = list(runs)
    rows = [k for k in runs[names[0]] if k != "timing"]
    lines = [f"{'':34}" + "".join(f"{n:>16}" for n in names)]
    for row in rows:
        lines.append(f"{row:34}" + "".join(f"{runs[n].get(row, ''):>16}" for n in names))
    return "\n".join(lines)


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
    parser.add_argument("--compare", action="store_true",
                        help="make one plan, then research it one page at a time and in parallel (twice the quota)")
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
    if args.compare:
        config.EVALS_DIR.mkdir(parents=True, exist_ok=True)
        path = config.EVALS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}_compare.json"
        result = compare(args.topic, args.questions, args.pages)
        path.write_text(json.dumps({"questions": args.questions, "pages": args.pages, **result}, indent=2),
                        encoding="utf-8")
        print(f"\nSaved: {path}")
        return 0
    breakdown, quality = measure_run(args.topic, args.questions, args.pages)
    print("\n" + breakdown.table())
    print(f"\nSaved: {save(breakdown, args.topic, args.questions, args.pages)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
