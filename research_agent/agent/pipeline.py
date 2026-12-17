"""Research a topic and keep everything: plan -> research -> save -> knowledge base (D-053).

    from research_agent.agent.pipeline import research_topic
    outcome = research_topic("Is coffee good for health?", questions=3, pages=2, progress=print)
    print(outcome.run_file, outcome.added)

One function for the whole chain, so every program (the research script, the
ask script's "research it now?", later the web app) does it the same way.
Planning failures raise PlanError / LLMError; everything after that never
stops the run (the researcher skips what fails).
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from research_agent import config
from research_agent.agent.page_store import save_pages
from research_agent.agent.planner import make_plan
from research_agent.agent.researcher import Researcher, ResearchResult
from research_agent.agent.run_store import save_run
from research_agent.progress import start_stage

logger = logging.getLogger(__name__)


@dataclass
class ResearchOutcome:
    """What research_topic did."""

    result: ResearchResult
    run_file: Path                  # the saved run (data/runs/...)
    pages_saved: int                # full page texts saved (data/pages/...)
    added: object | None = None     # the knowledge base's AddResult, or None if not stored


def research_topic(
    topic: str,
    questions: int = config.PLAN_MAX_QUESTIONS,
    pages: int = config.RESEARCH_PAGES_PER_QUESTION,
    progress: Callable[[str], None] = lambda message: None,
    kb=None,
    store_in_kb: bool = True,
    plan_maker: Callable = make_plan,
    researcher: Researcher | None = None,
    runs_dir: Path = config.RUNS_DIR,
    pages_dir: Path = config.PAGES_DIR,
) -> ResearchOutcome:
    """Plan and research `topic`, save the run and its pages, and add it to the
    knowledge base (unless `store_in_kb` is False).

    Raises PlanError or LLMError if the plan can't be made (nothing is saved then).
    """
    # Stages are announced for live progress (D-057); a ProgressTracker turns them into events.
    start_stage(progress, "plan", message=f"Planning: {topic}")
    plan = plan_maker(topic, max_questions=questions)
    start_stage(progress, "research", steps=len(plan.sub_questions),
                message=f"Researching {len(plan.sub_questions)} sub-questions")
    researcher = researcher or Researcher(pages_per_question=pages, progress=progress)
    result = researcher.research(plan)
    start_stage(progress, "store", message="Saving the run and its pages")
    run_file = save_run(result, runs_dir)
    pages_saved = save_pages(researcher.pages_used(result), pages_dir)
    logger.info("research on %r saved to %s with %d page text(s)", topic, run_file, pages_saved)
    outcome = ResearchOutcome(result=result, run_file=run_file, pages_saved=pages_saved)
    if store_in_kb and result.sources:
        if kb is None:
            from research_agent.knowledge.store import KnowledgeBase   # loads ChromaDB (slow)
            kb = KnowledgeBase()
        progress("Adding it to the knowledge base...")
        outcome.added = kb.add_run(result, run_name=run_file.stem)
        logger.info("added to the knowledge base: %s", outcome.added)
    return outcome
