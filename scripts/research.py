"""Run the research agent on a topic and print what it found.

    .\\.venv\\Scripts\\python.exe -m scripts.research "DeepSeek"
    .\\.venv\\Scripts\\python.exe -m scripts.research "DeepSeek" --questions 2 --pages 2
    .\\.venv\\Scripts\\python.exe -m scripts.research --show data\\runs\\<file>.json

Uses real APIs: about 1 Tavily credit per sub-question and 1 Gemini call per
page read, plus 1 for the plan. Use --questions/--pages to keep test runs
small. Every run is saved to data/runs/ (D-030) with a detailed log in
logs/ (D-032), and added to the knowledge base (D-053; --no-kb to skip);
--show prints a saved run again without using any quota. This is a learning script; the proper
command-line interface comes in Phase 6.
"""
import argparse
import logging
import sys
import time

from research_agent.agent.pipeline import research_topic
from research_agent.agent.planner import PlanError
from research_agent.agent.researcher import ResearchResult
from research_agent.agent.run_store import RunFileError, load_run
from research_agent.config import RESEARCH_PAGES_PER_QUESTION, PLAN_MAX_QUESTIONS
from research_agent.llm import LLMError
from research_agent.logging_setup import setup_logging


def print_result(result: ResearchResult) -> None:
    """Print the notes per sub-question (each tagged with its source number) and the sources."""
    print("\n" + "=" * 70)
    print(f"Topic: {result.topic}   (researched {result.created_at})")
    for findings in result.findings:
        print(f"\n## {findings.sub_question.question}")
        print(f"   searches: {findings.queries}  |  stopped: {findings.stop_reason}")
        if not findings.pages:
            print("   (no useful pages found)")
        for page in findings.pages:
            source_id = result.source_id(page.url)
            for note in page.notes:
                print(f"   - {note} [{source_id}]")

    print("\n## Sources")
    for source in result.sources:
        date = f", published {source.published_date}" if source.published_date else ""
        print(f"[{source.id}] {source.title[:80]}")
        print(f"    {source.url}")
        print(f"    {source.kind.upper()}{date}, read {source.fetched_at}, "
              f"{source.notes_count} notes, used for question(s) {source.questions}")
        print(f"    {source.source_type}, reliability {source.reliability}: {source.reliability_reason}")
    print(f"\nSources used: {len(result.sources)}   "
          f"Searches: {result.searches_used}   LLM calls: {result.llm_calls_used} (+1 plan)")


def main() -> int:
    """Run the script; return 0 on success, 1 on failure (the exit code)."""
    parser = argparse.ArgumentParser(description="Research a topic and print notes.")
    parser.add_argument("topic", nargs="?", help="what to research, in quotes")
    parser.add_argument("--questions", type=int, default=PLAN_MAX_QUESTIONS,
                        help=f"max sub-questions (default {PLAN_MAX_QUESTIONS})")
    parser.add_argument("--pages", type=int, default=RESEARCH_PAGES_PER_QUESTION,
                        help=f"pages to read per sub-question (default {RESEARCH_PAGES_PER_QUESTION})")
    parser.add_argument("--show", metavar="FILE", help="print a saved run (no research, no quota used)")
    parser.add_argument("--no-kb", action="store_true", help="don't add the run to the knowledge base")
    args = parser.parse_args()

    if args.show:
        try:
            print_result(load_run(args.show))
        except RunFileError as error:
            print(f"Could not load run: {error}")
            return 1
        return 0
    if not args.topic:
        parser.error("give a topic to research, or --show FILE")

    start = time.time()
    log_file = setup_logging(args.topic)
    print(f"Log file: {log_file}")
    try:
        outcome = research_topic(args.topic, questions=args.questions, pages=args.pages,
                                 progress=print, store_in_kb=not args.no_kb)
    except (PlanError, LLMError) as error:
        # LLMError: Gemini could not answer at all (busy, quota used up, bad key).
        logging.getLogger("research_agent").error("planning failed: %s", error)
        print(f"Planning failed: {error}")
        print(f"Log file: {log_file}")
        return 1

    print_result(outcome.result)
    print(f"Time: {time.time() - start:.0f}s")
    print(f"Saved to: {outcome.run_file}")
    # The full text of every page used, for the knowledge base (D-041).
    print(f"Saved the full text of {outcome.pages_saved} page(s) to data/pages/")
    if outcome.added is not None:
        added = outcome.added
        print(f"Added to the knowledge base: {added.notes} notes, {added.chunks} chunks")
    print(f"Log file: {log_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
