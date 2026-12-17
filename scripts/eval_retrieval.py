r"""Measure retrieval quality on known questions (D-048). No API quota.

    .\.venv\Scripts\python.exe -m scripts.eval_retrieval
"""
import sys

from research_agent.knowledge.evaluation import evaluate, format_report, load_questions
from research_agent.knowledge.store import KnowledgeBase


def main() -> int:
    kb = KnowledgeBase()
    if kb.count() == 0:
        print("The knowledge base is empty: run 'python -m scripts.knowledge add --all' first.")
        return 1
    print(format_report(evaluate(kb, load_questions())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
