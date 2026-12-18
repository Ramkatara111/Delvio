"""Write the research report: summary, one section per sub-question, sources.

Steps (D-037):
1. Combine each sub-question's notes into key points and contradictions
   (synthesis.py, 1 LLM call per sub-question). A section that failed -
   usually because Gemini was busy - is retried once after a short wait.
2. One more LLM call reads all the key points and writes a short SUMMARY
   (every sentence with its source numbers, checked by code like the key
   points) and a list of OPEN QUESTIONS the research could not answer.
   If it fails, it is also retried once after a wait.
3. `render_markdown()` turns it all into a Markdown document. Only sources
   the report actually cites are listed, renumbered 1, 2, 3, ... in the
   order they first appear, so the reader never sees gaps. Every [n] is a
   link that jumps to source n in that list, and each source's title links
   to the page itself (D-038).

    from research_agent.agent.run_store import load_run
    from research_agent.report.writer import write_report, render_markdown
    report = write_report(load_run("data/runs/....json"))
    path = save_report(render_markdown(report), report.topic)   # reports/<time>_<topic>.md
"""
import logging
import time
from urllib.parse import urlparse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, ValidationError

from research_agent import config
from research_agent.concurrency import run_at_once
from research_agent.agent.researcher import ResearchResult, Source
from research_agent.agent.run_store import run_file_name
from research_agent.llm import LLMClient, LLMError
from research_agent.report.verify import verify_sections
from research_agent.report.synthesis import (
    KeyPoint,
    QuestionSynthesis,
    _LLMKeyPoint,
    check_key_point,
    synthesize_question,
)

logger = logging.getLogger(__name__)


# --- The report ----------------------------------------------------------------------

@dataclass
class Report:
    """Everything needed to render the report. Source ids are the RUN's ids."""

    topic: str
    researched_at: str                   # when the research ran (UTC, ISO 8601)
    summary: list[KeyPoint]              # summary sentences, each with sources
    sections: list[QuestionSynthesis]    # one per sub-question
    open_questions: list[str]
    sources: list[Source]                # the run's full numbered source list
    problems: list[str] = field(default_factory=list)   # summary problems, for the log/script
    # The number check (verify.py, D-040): facts with numbers, and how many
    # had a number not found in their cited sources' notes.
    facts_with_numbers: int = 0
    facts_unverified: int = 0


# --- Summary and open questions (one LLM call) -----------------------------------------

class _LLMOverview(BaseModel):
    summary: list[_LLMKeyPoint]     # short sentences, each with its source numbers
    open_questions: list[str]       # what the research could not answer


OVERVIEW_SYSTEM_INSTRUCTION = """You are writing the summary of a research report.
You are given the topic and, for each research question, key points that
were already checked against their sources. Each key point ends with its
source numbers in brackets, e.g. [2][5].

1. summary: the most important findings about the topic in a few short,
   self-contained sentences, as a reader new to the topic needs them.
   - Use ONLY the key points. Never add outside knowledge.
   - For each sentence, list in source_ids the numbers of the key points it
     is based on. Do not put [n] markers in the text.
   - If sources disagree on something important, say so.
   - Do not repeat points marked "uncertain" as facts.
2. open_questions: what this research could NOT answer well - questions with
   no or few key points, disagreements that remain unresolved, important
   claims that rest only on uncertain sources. Write each as a short
   question. If everything was answered well, return an empty list."""


def build_overview_prompt(topic: str, sections: list[QuestionSynthesis], max_sentences: int,
                          max_open_questions: int) -> str:
    """All key points and contradictions of the report, grouped by question."""
    lines = [f"Topic: {topic}", ""]
    for number, section in enumerate(sections, start=1):
        lines.append(f"Question {number}: {section.question}")
        if not section.key_points:
            lines.append("  (no key points found)")
        for point in section.key_points:
            uncertain = " (uncertain: only low-reliability sources)" if point.weak else ""
            lines.append(f"  - {point.text}{uncertain} {cite(point.source_ids)}")
        for contradiction in section.contradictions:
            versions = " vs ".join(f"{c.text} {cite(c.source_ids)}" for c in contradiction.claims)
            lines.append(f"  - Sources disagree on {contradiction.subject}: {versions}")
        lines.append("")
    lines.append(f"Write at most {max_sentences} summary sentences and at most "
                 f"{max_open_questions} open questions.")
    return "\n".join(lines)


def write_overview(
    report: Report, llm: LLMClient,
    max_sentences: int = config.REPORT_SUMMARY_SENTENCES,
    max_open_questions: int = config.REPORT_MAX_OPEN_QUESTIONS,
) -> None:
    """Fill in `report.summary` and `report.open_questions` (one LLM call).

    Summary sentences may only cite sources that some key point cites. On
    failure the report simply has no summary; the problem is recorded.
    """
    used = cited_ids(report.sections)
    allowed = {source.id: source for source in report.sources if source.id in used}
    if not allowed:
        report.problems.append("no key points to summarise")
        return
    try:
        answer = llm.generate(
            build_overview_prompt(report.topic, report.sections, max_sentences, max_open_questions),
            system=OVERVIEW_SYSTEM_INSTRUCTION,
            temperature=config.REPORT_TEMPERATURE,
            response_schema=_LLMOverview,
        )
        overview = _LLMOverview.model_validate_json(answer.text)
    except (LLMError, ValidationError) as error:
        report.problems.append(f"summary failed: {error}")
        logger.warning("summary failed: %s", error)
        return
    for sentence in overview.summary[:max_sentences]:
        point = check_key_point(sentence, allowed, report.problems)
        if point is not None:
            report.summary.append(point)
    report.open_questions = [
        " ".join(q.split()) for q in overview.open_questions if q.strip()
    ][:max_open_questions]
    logger.info("summary: %d sentences, %d open questions (%d problems)",
                len(report.summary), len(report.open_questions), len(report.problems))


# --- Building the report ----------------------------------------------------------------

def write_report(
    run: ResearchResult,
    llm: LLMClient | None = None,
    progress: Callable[[str], None] | None = None,
    retry_wait: float = config.REPORT_RETRY_WAIT_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
    at_once: int = config.GEMINI_MAX_AT_ONCE,
) -> Report:
    """Build the report for a research run (about 1 LLM call per sub-question + 1).

    The sections are written at the same time, `at_once` at a time (D-088), and
    kept in the sub-questions' order. `sleep` exists so tests don't really wait.
    """
    llm = llm or LLMClient()
    show = progress or (lambda message: None)
    total = len(run.findings)
    for number, findings in enumerate(run.findings, start=1):
        show(f"[{number}/{total}] combining notes: {findings.sub_question.question}")
    sections: list[QuestionSynthesis] = run_at_once(
        lambda findings: synthesize_question(findings, run, llm=llm), run.findings, at_once)

    # Retry sections that failed (usually Gemini busy, C-013) once, after a wait.
    failed = [i for i, s in enumerate(sections) if synthesis_failed(s)]
    if failed and llm.out_of_quota():
        # Waiting can't help: the quota resets in hours (C-016).
        show(f"{len(failed)} section(s) failed; not retrying: Gemini's free quota is used up")
    elif failed:
        show(f"{len(failed)} section(s) failed; retrying in {retry_wait:.0f} s")
        sleep(retry_wait)
        for i in failed:
            show(f"   retrying: {sections[i].question}")
        retried = run_at_once(lambda i: synthesize_question(run.findings[i], run, llm=llm), failed, at_once)
        for i, section in zip(failed, retried):
            sections[i] = section

    report = Report(topic=run.topic, researched_at=run.created_at, summary=[],
                    sections=sections, open_questions=[], sources=run.sources)
    show("writing the summary")
    write_overview(report, llm)
    summary_failed = any(problem.startswith("summary failed") for problem in report.problems)
    if summary_failed and llm.out_of_quota():
        show("summary failed; not retrying: Gemini's free quota is used up")
    elif summary_failed:
        # Same idea as the sections: Gemini's busy spells are usually short.
        show(f"summary failed; retrying in {retry_wait:.0f} s")
        sleep(retry_wait)
        report.problems.clear()
        write_overview(report, llm)

    # Do the cited sources contain the numbers each fact states? (free, D-040)
    report.facts_with_numbers, report.facts_unverified = verify_sections(
        report.sections, report.summary, run)
    show(f"number check: {report.facts_with_numbers} facts with numbers, "
         f"{report.facts_unverified} with a number not found in their sources")
    return report


def synthesis_failed(section: QuestionSynthesis) -> bool:
    """True if the LLM call for this section failed (not: the section had no notes)."""
    return any(problem.startswith("synthesis failed") for problem in section.problems)


def cited_ids(sections: list[QuestionSynthesis]) -> set[int]:
    """Every source id cited by a key point or a contradiction."""
    ids: set[int] = set()
    for section in sections:
        for point in section.key_points:
            ids.update(point.source_ids)
        for contradiction in section.contradictions:
            for claim in contradiction.claims:
                ids.update(claim.source_ids)
    return ids


# --- Markdown -------------------------------------------------------------------------

def cite(source_ids: list[int]) -> str:
    """Plain citations, [2][5], for the LLM prompt (the run's own numbers)."""
    return "".join(f"[{n}]" for n in sorted(source_ids))


def source_anchor(number: int) -> str:
    """The id of source `number` in the source list, e.g. "source-3"."""
    return f"source-{number}"


def cite_links(source_ids: list[int], numbers: dict[int, int]) -> str:
    """Clickable citations: [[2]](#source-2)[[5]](#source-5), shown as [2][5].

    Each one jumps to that source in the report's source list (D-038).
    """
    report_numbers = sorted(numbers[sid] for sid in source_ids)
    return "".join(f"[[{n}]](#{source_anchor(n)})" for n in report_numbers)


def report_numbering(report: Report) -> dict[int, int]:
    """Run source id -> report number (1, 2, 3, ...) in order of first citation."""
    numbers: dict[int, int] = {}

    def add(ids: list[int]) -> None:
        for sid in ids:
            numbers.setdefault(sid, len(numbers) + 1)

    for point in report.summary:
        add(point.source_ids)
    for section in report.sections:
        for point in section.key_points:
            add(point.source_ids)
        for contradiction in section.contradictions:
            for claim in contradiction.claims:
                add(claim.source_ids)
    return numbers


UNCERTAIN = "*(uncertain: only low-reliability sources)*"


def check_note(point: KeyPoint) -> str:
    """' *(check: 2024 not found in the cited sources)*', or '' if all numbers were found."""
    if not point.unverified:
        return ""
    return f" *(check: {', '.join(point.unverified)} not found in the cited sources)*"


# Characters that mean something in Markdown inside a line: \ escapes, * and _ make
# italic/bold ("__init__" would become bold "init"), ` code, [ ] links, < > HTML (a web
# page's "<script>" must stay text), ~ strikethrough. A backslash before any of them
# shows it as a plain character (C-021).
MARKDOWN_SPECIAL = "\\`*_[]<>~"


def escape_markdown(text: str) -> str:
    """Text from the web or the AI, made safe to put into Markdown: shown exactly as written."""
    return "".join("\\" + char if char in MARKDOWN_SPECIAL else char for char in text)


def render_markdown(report: Report) -> str:
    """The report as a Markdown document.

    Every text that came from the web or the AI goes through escape_markdown();
    only the agent's own formatting (headings, citations, notes) is Markdown.
    """
    md = escape_markdown
    numbers = report_numbering(report)
    date = report.researched_at[:10]
    lines = [
        f"# {md(report.topic)}",
        "",
        f"*Research report · researched {date} · {len(numbers)} sources · "
        "written by an AI research agent from web sources: check important facts "
        "in the sources. Source ratings are the agent's own judgement.*",
        "",
        f"*Number check: {report.facts_with_numbers} facts contain numbers; "
        f"{report.facts_unverified} have a number that was not found in the notes from "
        "their cited sources and are marked \"check\".*",
        "",
        "## Summary",
        "",
    ]
    if report.summary:
        lines.append(" ".join(
            f"{md(p.text)} {cite_links(p.source_ids, numbers)}{check_note(p)}" for p in report.summary))
    else:
        lines.append("*No summary could be written for this report.*")

    for number, section in enumerate(report.sections, start=1):
        lines += ["", f"## {number}. {md(section.question)}", ""]
        if not section.key_points:
            if synthesis_failed(section):
                lines.append("*This section could not be written: the AI model was unavailable.*")
            else:
                lines.append("*The research found no usable sources for this question.*")
        for point in section.key_points:
            uncertain = f" {UNCERTAIN}" if point.weak else ""
            lines.append(f"- {md(point.text)} {cite_links(point.source_ids, numbers)}{uncertain}{check_note(point)}")
        for contradiction in section.contradictions:
            lines += ["", f"> ⚠️ **Sources disagree: {md(contradiction.subject)}**"]
            for claim in contradiction.claims:
                uncertain = f" {UNCERTAIN}" if claim.weak else ""
                lines.append(f"> - {md(claim.text)} {cite_links(claim.source_ids, numbers)}{uncertain}{check_note(claim)}")
            if contradiction.explanation:
                lines.append(f">\n> Reason given in the sources: {md(contradiction.explanation)}")

    if report.open_questions:
        lines += ["", "## Open questions", ""]
        lines += [f"- {md(question)}" for question in report.open_questions]

    lines += ["", "## Sources", ""]
    by_id = {source.id: source for source in report.sources}
    for sid, number in sorted(numbers.items(), key=lambda item: item[1]):
        # The empty <a id=...> is the target the [n] links jump to.
        lines.append(f'{number}. <a id="{source_anchor(number)}"></a>{source_line(by_id[sid])}')
    return "\n".join(lines) + "\n"


REPORT_TITLE_MAX_CHARS = 100   # some page titles are whole paragraphs


def shorten(text: str, max_chars: int) -> str:
    """Cut long text at a word boundary and add "..."."""
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:-—") + "..."


def source_line(source: Source) -> str:
    """One entry of the source list: the title (a link to the page), website, type, reliability, dates."""
    title = shorten(" ".join(source.title.split()), REPORT_TITLE_MAX_CHARS) or source.url
    # Brackets would break the [title](url) link; _ * < … would format it (C-021).
    title = escape_markdown(title)
    website = urlparse(source.url).netloc.split("@")[-1].removeprefix("www.")
    if source.source_type == source.reliability == "unknown":
        details = ["not rated"]   # runs saved before sources were rated (D-031)
    else:
        details = [source.source_type, f"reliability {source.reliability}"]
    if source.kind == "pdf":
        details.append("PDF")
    if source.published_date:
        details.append(f"published {source.published_date}")
    if source.fetched_at:
        details.append(f"read {source.fetched_at[:10]}")
    # <url> in the link allows URLs with spaces or brackets.
    return f"[{title}](<{source.url}>) — {website} ({', '.join(details)})"


# --- Saving ---------------------------------------------------------------------------

def save_report(
    markdown: str, topic: str, folder: Path = config.REPORTS_DIR, name: str | None = None
) -> Path:
    """Save the report as a .md file in `folder` (created if needed). Returns the path.

    `name` is the file name without ".md"; give the run file's name (e.g.
    "20261217-180909_tell-me-everything-about-deepseek") so the report and
    its run pair up. Without it, the name is made from the time and topic,
    like a run file. An existing report is never overwritten: "-2", "-3"...
    is added instead.
    """
    folder.mkdir(parents=True, exist_ok=True)
    stem = name or run_file_name(topic).removesuffix(".json")
    path = folder / f"{stem}.md"
    number = 2
    while path.exists():
        path = folder / f"{stem}-{number}.md"
        number += 1
    path.write_text(markdown, encoding="utf-8")
    logger.info("report saved: %s", path)
    return path
