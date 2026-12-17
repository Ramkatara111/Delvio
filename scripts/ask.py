r"""Ask a follow-up question; the answer comes from the saved research (Phase 5, D-051).

    .\.venv\Scripts\python.exe -m scripts.ask "Who founded DeepSeek?"
    .\.venv\Scripts\python.exe -m scripts.ask "Who founded DeepSeek?" --topic "Tell me everything about DeepSeek"
    .\.venv\Scripts\python.exe -m scripts.ask "Who founded DeepSeek?" --passages   (no Gemini call)

Costs 1 Gemini call per question (none with --passages). No web searches -
unless the saved research has no answer and you accept the offer to research
the question now (D-053): a small run of 3 sub-questions with 2 pages each
(~3-9 Tavily searches, ~15-30 Gemini calls). --research accepts without
asking, --no-research never offers.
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
    offer = parser.add_mutually_exclusive_group()
    offer.add_argument("--research", action="store_true",
                       help="if the saved research has no answer, research the question now without asking")
    offer.add_argument("--no-research", action="store_true", help="never offer new research")
    args = parser.parse_args()

    log_file = setup_logging("ask")
    print(f"Log file: {log_file}\n")
    from research_agent.knowledge.store import KnowledgeBase   # loads ChromaDB (slow)
    from research_agent.qa.answer import FAILED, answer_question, should_offer_research, build_passages, describe_passage, format_answer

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

    if should_offer_research(answer) and not args.no_research and wants_research(args):
        answer = research_and_answer_again(args.question, kb)
    return 0 if answer.answered else 1


def wants_research(args: argparse.Namespace) -> bool:
    """Offer new web research; True if the user accepts (or gave --research)."""
    cost = (f"{config.QA_RESEARCH_QUESTIONS} sub-questions, {config.QA_RESEARCH_PAGES} pages each: "
            f"about {config.QA_RESEARCH_QUESTIONS}-{config.QA_RESEARCH_QUESTIONS * 3} Tavily searches "
            f"and {config.QA_RESEARCH_QUESTIONS * 5}-{config.QA_RESEARCH_QUESTIONS * 10} Gemini calls, 1-3 minutes")
    if args.research:
        print(f"\nResearching it on the web now ({cost}).")
        return True
    if not sys.stdin.isatty():         # no one to ask (e.g. run from another program)
        print(f"\nTip: add --research to research it on the web ({cost}).")
        return False
    reply = input(f"\nResearch it on the web now? ({cost}) [y/N] ")
    return reply.strip().lower() in ("y", "yes")


def research_and_answer_again(question: str, kb):
    """Run a small research on the question, store it, and answer again."""
    from research_agent.agent.pipeline import research_topic
    from research_agent.agent.planner import PlanError
    from research_agent.llm import LLMError
    from research_agent.qa.answer import Answer, answer_question, format_answer

    try:
        outcome = research_topic(question, questions=config.QA_RESEARCH_QUESTIONS,
                                 pages=config.QA_RESEARCH_PAGES, progress=print, kb=kb)
    except (PlanError, LLMError) as error:
        print(f"Research failed: {error}")
        return Answer(question=question)
    added = outcome.added
    print(f"Saved {outcome.run_file.name}; added {added.notes if added else 0} notes and "
          f"{added.chunks if added else 0} chunks to the knowledge base.\n")
    # The new research has its own topic (the question), so search everything again.
    answer = answer_question(question, kb=kb)
    print(format_answer(answer))
    return answer


if __name__ == "__main__":
    sys.exit(main())
