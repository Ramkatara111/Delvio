"""The planner: step 1 of the research agent.

A broad topic like "Tell me everything about DeepSeek" is too big to search
for directly. Good human researchers first break it into smaller questions.
The planner asks the LLM to do exactly that:

    topic  ->  ~5 sub-questions, each with a short web-search query

    from research_agent.agent.planner import make_plan
    plan = make_plan("Tell me everything about DeepSeek")
    for sq in plan.sub_questions:
        print(sq.question, "->", sq.search_query)

The LLM replies in JSON matching the `ResearchPlan` shape below ("structured
output"), so we get Python objects instead of free text we would have to
pick apart ourselves.
"""
import logging
from datetime import date

from pydantic import BaseModel, Field, ValidationError

from research_agent import config
from research_agent.llm import LLMClient

logger = logging.getLogger(__name__)


class PlanError(RuntimeError):
    """Raised when no usable research plan could be made."""


class SubQuestion(BaseModel):
    """One focused question the agent will research."""

    question: str = Field(description="A clear, specific research question.")
    search_query: str = Field(
        description="A short web-search query (3-8 words) to find answers."
    )


class ResearchPlan(BaseModel):
    """The plan for researching one topic."""

    topic: str
    sub_questions: list[SubQuestion]


class _LLMPlan(BaseModel):
    """The JSON shape we ask the LLM for. (The topic is added by us.)"""

    sub_questions: list[SubQuestion]


SYSTEM_INSTRUCTION = """You are a research planner for an AI research assistant.
You turn a user's topic or question into focused sub-questions that,
answered together, give a complete, balanced picture.

Rules:
- Each sub-question covers a DIFFERENT aspect. No overlaps.
- Cover, where relevant: what it is / background, key facts and people,
  how it works, important events and recent developments, impact,
  and criticisms, controversies or limitations.
- If the user asks a narrow question, use fewer sub-questions that stay
  on that question.
- Each search_query is short (3-8 words), uses specific names and terms,
  and would work well in a web search engine.
- Write everything in English."""


def build_prompt(topic: str, max_questions: int, today: date) -> str:
    """The message we send to the LLM for one topic."""
    return (
        f"Today's date is {today.isoformat()}.\n"
        f"Topic or question: {topic}\n\n"
        f"Write at most {max_questions} sub-questions to research it."
    )


def make_plan(
    topic: str,
    llm: LLMClient | None = None,
    max_questions: int = config.PLAN_MAX_QUESTIONS,
    today: date | None = None,
) -> ResearchPlan:
    """Ask the LLM to split `topic` into focused sub-questions.

    Args:
        topic: what the user wants researched, e.g. "DeepSeek".
        llm: the LLM client to use (tests pass a fake one).
        max_questions: upper limit on sub-questions.
        today: today's date (tests pass a fixed date). The LLM does not know
            today's date by itself, and needs it to ask about "recent" events.

    Raises:
        PlanError: empty topic, or the LLM's reply was not a usable plan.
    """
    topic = topic.strip()
    if not topic:
        raise PlanError("The topic is empty.")

    llm = llm or LLMClient()
    answer = llm.generate(
        build_prompt(topic, max_questions, today or date.today()),
        system=SYSTEM_INSTRUCTION,
        temperature=config.PLAN_TEMPERATURE,
        response_schema=_LLMPlan,
    )

    try:
        llm_plan = _LLMPlan.model_validate_json(answer.text)
    except ValidationError as error:
        raise PlanError(f"The LLM's plan was not valid JSON in the expected shape: {error}") from error

    sub_questions = _clean(llm_plan.sub_questions, max_questions)
    if not sub_questions:
        raise PlanError("The LLM returned no usable sub-questions.")
    logger.info("plan for %r: %d sub-questions", topic, len(sub_questions))
    for number, sq in enumerate(sub_questions, start=1):
        logger.info("   %d. %s  [search: %s]", number, sq.question, sq.search_query)
    return ResearchPlan(topic=topic, sub_questions=sub_questions)


def _clean(sub_questions: list[SubQuestion], max_questions: int) -> list[SubQuestion]:
    """Tidy the LLM's list: trim spaces, drop empty or repeated items, and keep
    at most `max_questions`. LLMs usually follow instructions, but code should
    not rely on it."""
    cleaned: list[SubQuestion] = []
    seen: set[str] = set()
    for sq in sub_questions:
        question = " ".join(sq.question.split())
        query = " ".join(sq.search_query.split()) or question
        key = question.lower()
        if not question or key in seen:
            continue
        seen.add(key)
        cleaned.append(SubQuestion(question=question, search_query=query))
    return cleaned[:max_questions]
