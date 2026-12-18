r"""Measure answer accuracy on known questions (Phase 7, D-073).

Uses Gemini: about 1 call per answerable or near-topic question (~26 for the
full set). Results are printed and saved to data/evals/<time>_answers.json.

    .\.venv\Scripts\python.exe -m scripts.eval_answers            # the whole set
    .\.venv\Scripts\python.exe -m scripts.eval_answers --limit 5  # first 5 answerable questions only
"""
import argparse
import json
import sys
from datetime import datetime

from research_agent import config
from research_agent.knowledge.evaluation import load_questions
from research_agent.knowledge.store import KnowledgeBase
from research_agent.llm import LLMClient
from research_agent.logging_setup import setup_logging
from research_agent.qa.answer import answer_question
from research_agent.qa.evaluation import evaluate_answers, format_answer_report


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure answer accuracy on known questions.")
    parser.add_argument("--limit", type=int, default=None, help="only the first N answerable questions")
    args = parser.parse_args()

    print("Log file:", setup_logging("eval_answers"))
    kb, llm = KnowledgeBase(), LLMClient()
    if kb.count() == 0:
        print("The knowledge base is empty: run 'python -m scripts.knowledge add --all' first.")
        return 1
    report = evaluate_answers(load_questions(), ask=lambda q: answer_question(q, kb=kb, llm=llm),
                              limit=args.limit, progress=print)
    print()
    print(format_answer_report(report))

    config.EVALS_DIR.mkdir(parents=True, exist_ok=True)
    out = config.EVALS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}_answers.json"
    out.write_text(json.dumps(report.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
