"""Combine the notes of each sub-question into a few cited key points.

After research, a sub-question has many separate notes, page by page, and
several pages often say the same thing. This step asks the LLM to merge
them into a short, ordered list of key points. Each key point lists the
numbers of the sources that support it ([1], [2], ... from the run's source
list), so the report can cite every fact.

The LLM writes the points; the CODE checks the citations (D-035):
- a source number that does not exist, or was not used for this
  sub-question, is removed;
- a point left with no valid source is dropped - every fact must carry a
  source (CLAUDE.md);
- a point backed only by low-reliability sources is flagged `weak`.

    from research_agent.agent.run_store import load_run
    from research_agent.report.synthesis import synthesize_run
    run = load_run("data/runs/....json")
    for section in synthesize_run(run).sections:
        for point in section.key_points:
            print(point.text, point.source_ids)
"""
import logging
from dataclasses import dataclass, field
from typing import Callable

from pydantic import BaseModel, ValidationError

from research_agent import config
from research_agent.agent.researcher import QuestionFindings, ResearchResult, Source
from research_agent.llm import LLMClient, LLMError

logger = logging.getLogger(__name__)


# --- Results -------------------------------------------------------------------------

@dataclass
class KeyPoint:
    """One merged fact or finding, with the sources that support it."""

    text: str
    source_ids: list[int]       # citation numbers from the run's source list
    weak: bool = False          # True if every supporting source is rated low


@dataclass
class QuestionSynthesis:
    """The key points for one sub-question."""

    question: str
    key_points: list[KeyPoint] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)   # dropped points, removed citations, errors


@dataclass
class RunSynthesis:
    """The key points for every sub-question of a research run."""

    topic: str
    sections: list[QuestionSynthesis]


# --- LLM instructions ----------------------------------------------------------------

class _LLMKeyPoint(BaseModel):
    text: str               # one clear sentence (or two), no citation markers
    source_ids: list[int]   # the [n] numbers of the notes that support it


class _LLMSynthesis(BaseModel):
    key_points: list[_LLMKeyPoint]


SYNTHESIS_SYSTEM_INSTRUCTION = """You are a careful research analyst.
You are given a research question and numbered notes taken from several
sources. Each note starts with its source number in brackets, e.g. [3], and
each source has a type and a reliability rating.

Merge the notes into a short list of key points that answer the question.
Rules:
- Use ONLY information in the notes. Never add outside knowledge.
- If several notes say the same thing, write ONE key point and list ALL of
  their source numbers.
- Each key point: one or two clear, self-contained sentences. Do not put
  [n] markers in the text; list the numbers in source_ids instead.
- Keep specifics: names, numbers, dates, amounts.
- Prefer facts from high- and medium-reliability sources. If a fact comes
  only from low-reliability sources, keep it only if it matters, and word it
  as a claim ("According to some sources, ...").
- If the notes disagree on a fact, do not pick a side silently: state both
  versions in one key point, each with its own sources.
- Order the key points from most to least important for the question."""


def build_synthesis_prompt(
    question: str, findings: QuestionFindings, source_by_url: dict[str, Source], max_points: int
) -> str:
    """The message sent to the LLM: the question, then every note with its source number."""
    lines = [f"Research question: {question}", "", "Sources:"]
    seen: set[int] = set()
    for page in findings.pages:
        source = source_by_url[page.url]
        if source.id not in seen:
            seen.add(source.id)
            lines.append(
                f"[{source.id}] {source.title} - {source.source_type}, reliability {source.reliability}"
            )
    lines += ["", "Notes:"]
    for page in findings.pages:
        source_id = source_by_url[page.url].id
        lines.extend(f"[{source_id}] {note}" for note in page.notes)
    lines += ["", f"Write at most {max_points} key points."]
    return "\n".join(lines)


# --- Synthesis -----------------------------------------------------------------------

def synthesize_question(
    findings: QuestionFindings,
    run: ResearchResult,
    llm: LLMClient | None = None,
    max_points: int = config.SYNTHESIS_MAX_POINTS,
) -> QuestionSynthesis:
    """Merge one sub-question's notes into cited key points (one LLM call).

    Never raises for LLM problems: they are recorded in `problems`, and the
    section simply has no key points.
    """
    question = findings.sub_question.question
    result = QuestionSynthesis(question=question)
    if not findings.pages:
        result.problems.append("no notes to combine")
        return result

    source_by_url = {source.url: source for source in run.sources}
    llm = llm or LLMClient()
    try:
        answer = llm.generate(
            build_synthesis_prompt(question, findings, source_by_url, max_points),
            system=SYNTHESIS_SYSTEM_INSTRUCTION,
            temperature=config.SYNTHESIS_TEMPERATURE,
            response_schema=_LLMSynthesis,
        )
        llm_result = _LLMSynthesis.model_validate_json(answer.text)
    except (LLMError, ValidationError) as error:
        result.problems.append(f"synthesis failed: {error}")
        logger.warning("synthesis failed for %r: %s", question, error)
        return result

    # Only sources that gave notes for THIS question may be cited for it.
    allowed = {source_by_url[page.url].id: source_by_url[page.url] for page in findings.pages}
    for point in llm_result.key_points[:max_points]:
        key_point = check_key_point(point, allowed, result.problems)
        if key_point is not None:
            result.key_points.append(key_point)
    logger.info(
        "synthesised %r: %d key points from %d notes (%d problems)",
        question, len(result.key_points), len(findings.notes), len(result.problems),
    )
    for problem in result.problems:
        logger.debug("   %s", problem)
    return result


def check_key_point(
    point: _LLMKeyPoint, allowed: dict[int, Source], problems: list[str]
) -> KeyPoint | None:
    """Clean one LLM key point; None (and a recorded problem) if it has no valid source."""
    text = " ".join(point.text.split())
    if not text:
        return None
    valid = sorted({sid for sid in point.source_ids if sid in allowed})
    invalid = sorted({sid for sid in point.source_ids if sid not in allowed})
    if invalid:
        problems.append(f"removed citation(s) {invalid} not among this question's sources: {text[:80]}")
    if not valid:
        problems.append(f"dropped point without a valid source: {text[:80]}")
        return None
    weak = all(allowed[sid].reliability == "low" for sid in valid)
    return KeyPoint(text=text, source_ids=valid, weak=weak)


def synthesize_run(
    run: ResearchResult,
    llm: LLMClient | None = None,
    progress: Callable[[str], None] | None = None,
) -> RunSynthesis:
    """Synthesise every sub-question of a run (one LLM call each)."""
    llm = llm or LLMClient()
    show = progress or (lambda message: None)
    sections = []
    total = len(run.findings)
    for number, findings in enumerate(run.findings, start=1):
        show(f"[{number}/{total}] combining notes: {findings.sub_question.question}")
        sections.append(synthesize_question(findings, run, llm=llm))
    return RunSynthesis(topic=run.topic, sections=sections)
