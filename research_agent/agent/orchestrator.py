"""The orchestrator: is the input a new topic to research, or a question? (D-055)

    from research_agent.agent.orchestrator import decide, RESEARCH, ANSWER
    route = decide("Tell me everything about solar power", kb=kb)
    route.action   # "research"
    route.reason   # "asks for research ('tell me everything about')"

Free rules, no Gemini call, checked in this order:
1. Research wording at the start ("research ...", "tell me everything about
   ...", "write a report on ...")                        -> research
2. Question wording ("...?", "who/what/how...", "and ...", "explain ...",
   "tell me about ...")                                   -> answer from the
   saved research (if it can't, Q&A offers research, D-053)
3. Anything else is a bare topic ("DeepSeek", "solar power in Germany"):
   answer if the saved research covers it (similarity >= ROUTE_TOPIC_MIN_SIMILARITY,
   higher than Q&A's cut-off: near topics score 0.43-0.64), otherwise research it.
Research always needs the user's OK in the interface: it spends quota.
"""
from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from research_agent import config

logger = logging.getLogger(__name__)

RESEARCH = "research"
ANSWER = "answer"

_RESEARCH_START = re.compile(
    r"^(?:please\s+|can you\s+|could you\s+)?(?:"
    r"(?:research|investigate|look into|dig into|study)\b"
    r"|(?:tell|show|teach) me everything\b"
    r"|(?:find out|learn) (?:everything|all)\b"
    r"|everything (?:about|on)\b"
    r"|(?:write|make|create|generate|prepare|give me|produce|do)\s+(?:me\s+)?(?:an?\s+)?"
    r"(?:\w+\s+){0,2}(?:report|research|overview|deep dive)\b"
    r")",
    re.IGNORECASE,
)
_QUESTION_START = re.compile(
    r"^(?:who|whom|whose|what|when|where|why|how|which|is|are|was|were|do|does|did|can|could|"
    r"should|would|will|has|have|had|and|but|so|also|then|tell me about|explain|describe|compare|"
    r"list|define|summari[sz]e|give me (?:the|a) (?:short|quick|brief))\b",
    re.IGNORECASE,
)


@dataclass
class Route:
    """What to do with an input, and why."""

    action: str                          # RESEARCH or ANSWER
    reason: str                          # for the user and the log
    best_similarity: float | None = None  # only checked for bare topics
    # A bare topic is a new subject: no follow-up rewrite needed (D-054).
    bare_topic: bool = False


def decide(text: str, kb=None, min_similarity: float = config.ROUTE_TOPIC_MIN_SIMILARITY) -> Route:
    """Decide whether `text` is a new topic to research or a question to answer."""
    text = " ".join(text.split())
    research = _RESEARCH_START.match(text)
    if research:
        return _log(text, Route(RESEARCH, f"asks for research ('{research.group(0).strip().lower()}')"))
    question = _QUESTION_START.match(text)
    if text.endswith("?") or question:
        why = "ends with '?'" if text.endswith("?") else f"starts like a question ('{question.group(0).lower()}')"
        return _log(text, Route(ANSWER, f"a question: {why}"))
    # A bare topic: answer if the saved research is about it, otherwise research it.
    if kb is None:
        from research_agent.knowledge.store import KnowledgeBase   # loads ChromaDB (slow)
        kb = KnowledgeBase()
    hits = kb.search(text, k=3)
    best = max((h.similarity for h in hits), default=0.0)
    if best >= min_similarity:
        return _log(text, Route(ANSWER, f"a topic the saved research covers (similarity {best:.2f})", best, True))
    return _log(text, Route(RESEARCH, f"a topic the saved research doesn't cover (similarity {best:.2f})", best, True))


def _log(text: str, route: Route) -> Route:
    logger.info("route for %r: %s (%s)", text, route.action, route.reason)
    return route


@dataclass
class ResearchReport:
    """What research_and_report did."""

    outcome: object                  # pipeline.ResearchOutcome
    report_file: Path | None         # the saved Markdown report, or None
    report: object | None = None     # writer.Report
    cost: object | None = None       # usage.Usage: what the whole run spent (D-074)


def research_and_report(
    topic: str,
    questions: int = config.PLAN_MAX_QUESTIONS,
    pages: int = config.RESEARCH_PAGES_PER_QUESTION,
    progress: Callable[[str], None] = lambda message: None,
    kb=None,
    usage=None,
    runs_dir: Path | None = None,
    pages_dir: Path | None = None,
    reports_dir: Path | None = None,
) -> ResearchReport:
    """The research path: research and store the topic (pipeline), then write
    and save its report. Planning failures raise PlanError / LLMError; not
    enough free quota left raises NotEnoughQuota. `usage` is the ledger the
    run's cost is read from (tests pass their own). The folders are the user's own
    on the website (D-094); None = the usual data/ folders."""
    from research_agent.agent.pipeline import research_topic
    from research_agent.progress import show_waits, start_stage
    from research_agent.report.writer import render_markdown, save_report, write_report

    with show_waits(progress):   # also while the report is written (9c)
        # Only folders that were given: research_topic's own defaults stay in charge otherwise (C-036).
        folders = {key: value for key, value in (("runs_dir", runs_dir), ("pages_dir", pages_dir)) if value}
        outcome = research_topic(topic, questions=questions, pages=pages, progress=progress, kb=kb, usage=usage,
                                 **folders)
        if not outcome.result.sources:
            progress("No usable sources were found, so there is no report.")
            return ResearchReport(outcome=outcome, report_file=None, cost=run_cost(outcome, usage))
        start_stage(progress, "report", steps=len(outcome.result.findings), message="Writing the report")
        report = write_report(outcome.result, progress=progress)
        where = {"folder": reports_dir} if reports_dir else {}      # a user's own folder (D-094)
        path = save_report(render_markdown(report), report.topic, name=outcome.run_file.stem, **where)
        logger.info("report for %r saved to %s", topic, path)
        return ResearchReport(outcome=outcome, report_file=path, report=report, cost=run_cost(outcome, usage))


def run_cost(outcome, usage=None):
    """What the run spent, from the usage ledger (plan, research, retries and report)."""
    from research_agent.usage import UsageLedger
    cost = (usage or UsageLedger()).between(outcome.started)
    logger.info("run cost: %s", cost.describe())
    return cost
