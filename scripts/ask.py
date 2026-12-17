r"""Ask a follow-up question; the answer comes from the saved research (Phase 5, D-051).

    .\.venv\Scripts\python.exe -m scripts.ask "Who founded DeepSeek?"
    .\.venv\Scripts\python.exe -m scripts.ask "Who founded DeepSeek?" --topic "Tell me everything about DeepSeek"
    .\.venv\Scripts\python.exe -m scripts.ask "Who founded DeepSeek?" --passages   (no Gemini call)

Costs 1 Gemini call per question (none with --passages). No web searches.
"""
import argparse
import sys
import time

from research_agent import config
from research_agent.logging_setup import setup_logging


def main() -> int:
    parser = argparse.ArgumentParser(description="Answer a question from the saved research.")
    parser.add_argument("question", help="the question, in quotes")
    parser.add_argument("-k", type=int, default=config.RETRIEVAL_TOP_K, help="search results to use")
    parser.add_argument("--topic", help="only use research on this exact topic")
    parser.add_argument("--passages", action="store_true",
                        help="only show the passages Gemini would get (no Gemini call)")
    args = parser.parse_args()

    log_file = setup_logging("ask")
    print(f"Log file: {log_file}\n")
    from research_agent.knowledge.store import KnowledgeBase   # loads ChromaDB (slow)
    from research_agent.qa.answer import FAILED, answer_question, build_passages, describe_passage, format_answer

    kb = KnowledgeBase()
    where = {"topic": args.topic} if args.topic else None
    if args.passages:
        passages = build_passages(kb.search(args.question, k=args.k, where=where),
                                  min_similarity=config.QA_MIN_SIMILARITY)
        if not passages:
            print(f"No passage reaches similarity {config.QA_MIN_SIMILARITY}: the answer would be "
                  "\"I don't know\" (no Gemini call).")
        for passage in passages:
            print(f"{describe_passage(passage)}  similarity {passage.similarity:.2f}\n    {passage.text[:300]}\n")
        return 0
    start = time.time()
    answer = answer_question(args.question, kb=kb, k=args.k, where=where)
    print(format_answer(answer))
    if not answer.passages:
        gemini = "no Gemini call"
    elif answer.reason == FAILED:
        gemini = f"{len(answer.passages)} passages found, but Gemini didn't answer"
    else:
        gemini = f"{len(answer.passages)} passages shown to {answer.model}"
    print(f"\n({gemini}, {time.time() - start:.1f}s)")
    return 0 if answer.answered else 1


if __name__ == "__main__":
    sys.exit(main())
