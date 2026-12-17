"""Run the research agent on a topic and print what it found.

    .\\.venv\\Scripts\\python.exe -m scripts.research "DeepSeek"
    .\\.venv\\Scripts\\python.exe -m scripts.research "DeepSeek" --questions 2 --pages 2

Uses real APIs: about 1 Tavily credit per sub-question and 1 Gemini call per
page read, plus 1 for the plan. Use --questions/--pages to keep test runs
small. This is a learning script; the proper command-line interface comes in
Phase 6.
"""
import argparse
import sys
import time

from research_agent.agent.planner import PlanError, make_plan
from research_agent.agent.researcher import Researcher
from research_agent.config import RESEARCH_PAGES_PER_QUESTION, PLAN_MAX_QUESTIONS


def main() -> int:
    """Run the script; return 0 on success, 1 on failure (the exit code)."""
    parser = argparse.ArgumentParser(description="Research a topic and print notes.")
    parser.add_argument("topic", help="what to research, in quotes")
    parser.add_argument("--questions", type=int, default=PLAN_MAX_QUESTIONS,
                        help=f"max sub-questions (default {PLAN_MAX_QUESTIONS})")
    parser.add_argument("--pages", type=int, default=RESEARCH_PAGES_PER_QUESTION,
                        help=f"pages to read per sub-question (default {RESEARCH_PAGES_PER_QUESTION})")
    args = parser.parse_args()

    start = time.time()
    print(f"Planning: {args.topic}")
    try:
        plan = make_plan(args.topic, max_questions=args.questions)
    except PlanError as error:
        print(f"Planning failed: {error}")
        return 1

    researcher = Researcher(pages_per_question=args.pages, progress=print)
    result = researcher.research(plan)

    print("\n" + "=" * 70)
    for findings in result.findings:
        print(f"\n## {findings.sub_question.question}")
        print(f"   searches: {findings.queries}  |  stopped: {findings.stop_reason}")
        if not findings.pages:
            print("   (no useful pages found)")
        for page in findings.pages:
            print(f"\n   Source: {page.title[:80]}\n   {page.url}")
            for note in page.notes:
                print(f"   - {note}")
    print(
        f"\nSources used: {len(result.source_urls)}   "
        f"Searches: {result.searches_used}   LLM calls: {result.llm_calls_used} (+1 plan)   "
        f"Time: {time.time() - start:.0f}s"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
