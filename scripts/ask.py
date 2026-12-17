r"""Ask a follow-up question; the answer comes from the saved research (Phase 5, D-051).

    .\.venv\Scripts\python.exe -m scripts.ask "Who founded DeepSeek?"
    .\.venv\Scripts\python.exe -m scripts.ask "Who founded DeepSeek?" --topic "Tell me everything about DeepSeek"
    .\.venv\Scripts\python.exe -m scripts.ask "Who founded DeepSeek?" --passages   (no Gemini call)
    .\.venv\Scripts\python.exe -m scripts.ask --chat     (follow-up questions, D-054)
    .\.venv\Scripts\python.exe -m scripts.ask "Tell me everything about solar power"   (a new topic, D-055)

Each input first goes through the orchestrator (D-055): a new topic ("research
X", "tell me everything about X", or a bare topic the saved research doesn't
cover) is offered as a full research run plus report (~5-12 Tavily searches,
~36 Gemini calls); a question is answered from the saved research.

Costs 1 Gemini call per question (+1 to rewrite each follow-up in --chat; none with --passages). No web searches -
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
    parser.add_argument("question", nargs="?", help="the question, in quotes")
    parser.add_argument("--chat", action="store_true",
                        help="keep asking: follow-ups like 'how much did it cost?' are understood (D-054)")
    parser.add_argument("-k", type=int, default=config.RETRIEVAL_TOP_K, help="search results to use")
    parser.add_argument("--topic", help="only use research on this exact topic")
    parser.add_argument("--passages", action="store_true",
                        help="only show the passages Gemini would get (no Gemini call)")
    offer = parser.add_mutually_exclusive_group()
    offer.add_argument("--research", action="store_true",
                       help="if the saved research has no answer, research the question now without asking")
    offer.add_argument("--no-research", action="store_true", help="never offer new research")
    args = parser.parse_args()
    if not args.question and not args.chat:
        parser.error("give a question in quotes, or --chat")

    log_file = setup_logging("ask")
    print(f"Log file: {log_file}\n")
    from research_agent.knowledge.store import KnowledgeBase   # loads ChromaDB (slow)
    from research_agent.qa.answer import build_passages, describe_passage
    from research_agent.qa.conversation import Conversation

    kb = KnowledgeBase()
    where = {"topic": args.topic} if args.topic else None
    if args.passages:
        if not args.question:
            parser.error("--passages needs a question")
        passages = build_passages(kb.search(args.question, k=args.k, where=where),
                                  min_similarity=config.QA_MIN_SIMILARITY)
        if not passages:
            print(f"No passage reaches similarity {config.QA_MIN_SIMILARITY}: the answer would be "
                  "\"I don't know\" (no Gemini call).")
        for passage in passages:
            print(f"{describe_passage(passage)}  similarity {passage.similarity:.2f}\n    {passage.text[:300]}\n")
        return 0

    chat = Conversation(kb=kb, where=where)
    if not args.chat:
        return 0 if ask_once(chat, args.question, args) else 1
    print("Chat mode: ask a question; follow-ups can say 'it' or 'they'. Empty line or 'exit' to stop.\n")
    if args.question:
        ask_once(chat, args.question, args)
    while True:
        try:
            question = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if question.lower() in ("", "exit", "quit"):
            break
        print()
        ask_once(chat, question, args)
    print(f"\n{len(chat.turns)} question(s) in this chat.")
    return 0


def ask_once(chat, question: str, args: argparse.Namespace) -> bool:
    """Route one input: research a new topic, or answer a question (offering research
    if the saved research can't). True if something was answered or researched."""
    from research_agent.agent.orchestrator import RESEARCH, decide
    from research_agent.qa.answer import FAILED, format_answer, should_offer_research

    route = decide(question, kb=chat.kb)
    offered = False
    if route.action == RESEARCH:
        offered = True
        print(f"This looks like a new research topic: {route.reason}.")
        cost = (f"{config.PLAN_MAX_QUESTIONS} sub-questions, {config.RESEARCH_PAGES_PER_QUESTION} pages each, "
                f"then a report: about {config.PLAN_MAX_QUESTIONS}-{config.RESEARCH_MAX_SEARCHES} Tavily searches "
                f"and 25-45 Gemini calls, 3-6 minutes")
        if not args.no_research and wants_research(args, cost, "Research it and write a report?"):
            return research_new_topic(question, chat.kb)
        print("Answering from the saved research instead.\n")

    start = time.time()
    answer = chat.ask(question, rewrite=not route.bare_topic)
    print(format_answer(answer))
    if not answer.passages:
        gemini = "no Gemini call"
    elif answer.reason == FAILED:
        gemini = f"{len(answer.passages)} passages found, but Gemini didn't answer"
    else:
        gemini = f"{len(answer.passages)} passages shown to {answer.model}"
    print(f"\n({gemini}, {time.time() - start:.1f}s)")
    if should_offer_research(answer) and not offered and not args.no_research and wants_research(args, small_research_cost()):
        # Research the understood (standalone) question, then answer it again.
        answer = research_and_answer_again(answer.question, chat.kb)
        chat.replace_last_answer(answer)
    return answer.answered


def small_research_cost() -> str:
    return (f"{config.QA_RESEARCH_QUESTIONS} sub-questions, {config.QA_RESEARCH_PAGES} pages each: "
            f"about {config.QA_RESEARCH_QUESTIONS}-{config.QA_RESEARCH_QUESTIONS * 3} Tavily searches "
            f"and {config.QA_RESEARCH_QUESTIONS * 5}-{config.QA_RESEARCH_QUESTIONS * 10} Gemini calls, 1-3 minutes")


def wants_research(args: argparse.Namespace, cost: str, prompt: str = "Research it on the web now?") -> bool:
    """Offer web research (it spends quota); True if the user accepts (or gave --research)."""
    if args.research:
        print(f"\nResearching it on the web now ({cost}).")
        return True
    if not sys.stdin.isatty():         # no one to ask (e.g. run from another program)
        print(f"\nTip: add --research to research it on the web ({cost}).")
        return False
    reply = input(f"\n{prompt} ({cost}) [y/N] ")
    return reply.strip().lower() in ("y", "yes")


def research_new_topic(topic: str, kb) -> bool:
    """The orchestrator's research path: full research, knowledge base, report."""
    from research_agent.agent.orchestrator import research_and_report
    from research_agent.agent.planner import PlanError
    from research_agent.llm import LLMError

    start = time.time()
    try:
        done = research_and_report(topic, progress=print, kb=kb)
    except (PlanError, LLMError) as error:
        print(f"Research failed: {error}")
        return False
    added = done.outcome.added
    print(f"\nResearched in {time.time() - start:.0f}s: {len(done.outcome.result.sources)} sources; "
          f"{added.notes if added else 0} notes and {added.chunks if added else 0} chunks added to the knowledge base.")
    if done.report is not None:
        for point in done.report.summary:
            print(f"- {point.text}")
        print(f"\nReport saved: {done.report_file}")
    print("Ask follow-up questions about it now.")
    return True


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
