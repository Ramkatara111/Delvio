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

In the same call the LLM also lists CONTRADICTIONS: places where sources
give different, incompatible facts about the same thing (D-036). The code
checks those too: each version needs a valid source, there must be at
least two versions, and they must come from at least two sources.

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
from research_agent.report.wording import match_source_count

logger = logging.getLogger(__name__)


# --- Results -------------------------------------------------------------------------

@dataclass
class KeyPoint:
    """One merged fact or finding, with the sources that support it."""

    text: str
    source_ids: list[int]       # citation numbers from the run's source list
    weak: bool = False          # True if every supporting source is rated low
    # Numbers in the text not found in the cited sources' notes (verify.py, D-040).
    unverified: list[str] = field(default_factory=list)


@dataclass
class Contradiction:
    """Sources disagree about one thing: each version with its own sources."""

    subject: str                # what they disagree about, e.g. "R1 training cost"
    claims: list[KeyPoint]      # the versions (2 or more), each with its sources
    explanation: str = ""       # a reason stated in the notes, or "" (unchecked by code)


@dataclass
class QuestionSynthesis:
    """The key points (and any contradictions) for one sub-question."""

    question: str
    key_points: list[KeyPoint] = field(default_factory=list)
    contradictions: list[Contradiction] = field(default_factory=list)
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


class _LLMContradiction(BaseModel):
    subject: str                    # what the sources disagree about
    claims: list[_LLMKeyPoint]      # each version, with the sources that say it
    explanation: str                # a reason a note itself states, or "" (never a guess, C-014)


class _LLMSynthesis(BaseModel):
    key_points: list[_LLMKeyPoint]
    contradictions: list[_LLMContradiction]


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
- Order the key points from most to least important for the question.

Then list the contradictions: facts about the SAME thing on which sources
give different, incompatible answers (a different number, date, name, or
yes/no). For each, give the subject and every version as a claim with its
own source numbers. For the explanation: only a reason that a note itself
states (e.g. a note says the figure "includes only the final training run");
quote or closely paraphrase that note. If no note states a reason, the
explanation MUST be "" - never guess one (C-014).
These are NOT contradictions:
- rounding or approximation ($5.58M vs "about $5.6M");
- one version just being more precise: "2015" vs "June 2015", "July 2023"
  vs "July 17, 2023", "China" vs "Hangzhou, China" - both can be true;
- different aspects of a topic, or extra detail in one source;
- values that changed over time when the sources give different dates;
- one source being more cautious than another.
Most questions have no contradictions; then return an empty list. Never
invent one."""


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
    for llm_contradiction in llm_result.contradictions:
        contradiction = check_contradiction(llm_contradiction, allowed, result.problems)
        if contradiction is not None:
            result.contradictions.append(contradiction)
    logger.info(
        "synthesised %r: %d key points, %d contradictions from %d notes (%d problems)",
        question, len(result.key_points), len(result.contradictions),
        len(findings.notes), len(result.problems),
    )
    for contradiction in result.contradictions:
        logger.info(
            "   contradiction on %r: %s", contradiction.subject,
            " vs ".join(f"{c.text!r} {c.source_ids}" for c in contradiction.claims),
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
    text = match_source_count(text, len(valid))     # "one source" must cite one (C-022)
    return KeyPoint(text=text, source_ids=valid, weak=weak)


def check_contradiction(
    contradiction: _LLMContradiction, allowed: dict[int, Source], problems: list[str]
) -> Contradiction | None:
    """Clean one LLM contradiction; None (and a recorded problem) if it doesn't hold up.

    It needs at least two versions with valid sources, from at least two
    different sources: one page can't contradict itself here.
    """
    subject = " ".join(contradiction.subject.split()) or "unnamed"
    claims = [
        claim for claim in (check_key_point(c, allowed, problems) for c in contradiction.claims)
        if claim is not None
    ]
    distinct_sources = {sid for claim in claims for sid in claim.source_ids}
    if len(claims) < 2 or len(distinct_sources) < 2:
        problems.append(f"dropped contradiction without two sourced versions: {subject[:80]}")
        return None
    return Contradiction(
        subject=subject, claims=claims, explanation=" ".join(contradiction.explanation.split())
    )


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
