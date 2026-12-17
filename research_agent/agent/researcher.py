"""The research loop: step 2 of the research agent.

For every sub-question in the plan, the researcher:

    1. searches the web            (WebSearch)
    2. reads the best pages        (PageFetcher), skipping ones that fail
    3. takes notes from each page  (the LLM), keeping the page's URL with
                                    every note so the report can cite it

    from research_agent.agent.planner import make_plan
    from research_agent.agent.researcher import Researcher
    result = Researcher().research(make_plan("DeepSeek"))

This version follows a fixed recipe (search -> read -> note, for each
question). Letting the agent decide by itself when it knows enough comes in
a later task (PLAN.md, Phase 2).
"""
from dataclasses import dataclass, field
from typing import Callable

from pydantic import BaseModel, ValidationError

from research_agent import config
from research_agent.agent.planner import ResearchPlan, SubQuestion
from research_agent.llm import LLMClient, LLMError
from research_agent.tools.fetch import FetchError, Page, PageFetcher
from research_agent.tools.search import SearchError, WebSearch


@dataclass
class PageNotes:
    """The notes taken from one page, plus where they came from."""

    url: str
    title: str
    kind: str                   # "html" or "pdf"
    published_date: str | None
    notes: list[str]            # facts from this page relevant to the question


@dataclass
class QuestionFindings:
    """Everything found for one sub-question."""

    sub_question: SubQuestion
    pages: list[PageNotes] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # what failed or was not useful, and why


@dataclass
class ResearchResult:
    """The output of a whole research run."""

    topic: str
    findings: list[QuestionFindings]

    @property
    def source_urls(self) -> list[str]:
        """Every page that gave notes, in first-used order, without repeats."""
        return list(dict.fromkeys(p.url for f in self.findings for p in f.pages))


class _LLMNotes(BaseModel):
    """The JSON shape the LLM returns when taking notes from one page."""

    relevant: bool      # does the page help answer the question at all?
    notes: list[str]    # self-contained facts, taken only from the page


NOTES_SYSTEM_INSTRUCTION = """You are a careful research assistant taking notes.
You are given a research question and the text of ONE source.

Rules:
- Use ONLY information stated in the source text. Never add outside knowledge.
- Write each note as one self-contained sentence that makes sense on its own
  (name the subject; do not write "it" or "the company" without saying who).
- Keep specifics: names, numbers, dates, model names, amounts.
- If the source says something is an estimate, a claim or disputed, say so
  in the note ("According to ...", "reportedly", "estimated").
- Only include notes that help answer the question.
- If nothing in the source helps, set relevant to false and notes to []."""


def build_notes_prompt(question: str, page: Page, max_notes: int) -> str:
    """The message sent to the LLM to take notes from one page."""
    date_line = f"Published: {page.published_date}\n" if page.published_date else ""
    return (
        f"Research question: {question}\n\n"
        f"Source title: {page.title}\n"
        f"Source URL: {page.final_url}\n"
        f"{date_line}"
        f"--- SOURCE TEXT START ---\n{page.text}\n--- SOURCE TEXT END ---\n\n"
        f"Write at most {max_notes} notes."
    )


class Researcher:
    """Runs search -> read -> take notes for every sub-question of a plan.

    The LLM, search and fetch tools can be replaced by fakes in tests.
    `progress` is called with a short message at each step, so a caller
    (script, CLI, web UI) can show what the agent is doing.
    """

    def __init__(
        self,
        llm: LLMClient | None = None,
        search: WebSearch | None = None,
        fetcher: PageFetcher | None = None,
        pages_per_question: int = config.RESEARCH_PAGES_PER_QUESTION,
        max_notes_per_page: int = config.NOTES_MAX_PER_PAGE,
        progress: Callable[[str], None] | None = None,
    ) -> None:
        self.llm = llm or LLMClient()
        self.search = search or WebSearch()
        self.fetcher = fetcher or PageFetcher()
        self.pages_per_question = pages_per_question
        self.max_notes_per_page = max_notes_per_page
        self._progress = progress or (lambda message: None)
        # Pages already downloaded in this run, by URL. A page found again
        # for another sub-question is reused instead of downloaded twice.
        self._page_cache: dict[str, Page] = {}
        # Pages that failed in this run, with the reason, so we never retry
        # a blocked or broken page for a later sub-question.
        self._failed_urls: dict[str, str] = {}

    def research(self, plan: ResearchPlan) -> ResearchResult:
        """Research every sub-question in `plan` and return all findings."""
        findings = []
        total = len(plan.sub_questions)
        for number, sub_question in enumerate(plan.sub_questions, start=1):
            self._progress(f"[{number}/{total}] {sub_question.question}")
            findings.append(self.research_question(sub_question))
        return ResearchResult(topic=plan.topic, findings=findings)

    def research_question(self, sub_question: SubQuestion) -> QuestionFindings:
        """Search for one sub-question, read pages and take notes.

        Nothing here stops the whole run: a failed search, page or LLM call is
        recorded in `skipped` and the agent moves on.
        """
        findings = QuestionFindings(sub_question=sub_question)
        try:
            results = self.search.search(sub_question.search_query)
        except SearchError as error:
            findings.skipped.append(f"search failed: {error}")
            self._progress(f"   search failed: {error}")
            return findings
        self._progress(f"   searched '{sub_question.search_query}': {len(results)} results")

        # Go down the results, best first, until we have enough useful pages.
        for result in results:
            if len(findings.pages) >= self.pages_per_question:
                break
            page = self._get_page(result.url, findings)
            if page is None:
                continue
            notes = self._take_notes(sub_question.question, page, findings)
            if notes:
                findings.pages.append(
                    PageNotes(
                        url=page.final_url,
                        title=page.title,
                        kind=page.kind,
                        published_date=page.published_date,
                        notes=notes,
                    )
                )
        return findings

    def _get_page(self, url: str, findings: QuestionFindings) -> Page | None:
        """Download a page (or reuse it from this run). None if it failed."""
        if url in self._page_cache:
            self._progress(f"   reused {url}")
            return self._page_cache[url]
        if url in self._failed_urls:
            findings.skipped.append(f"fetch failed earlier: {self._failed_urls[url]}")
            return None
        try:
            page = self.fetcher.fetch(url)
        except FetchError as error:
            self._failed_urls[url] = str(error)
            findings.skipped.append(f"fetch failed: {error}")
            self._progress(f"   skipped: {error}")
            return None
        self._page_cache[url] = page
        self._progress(f"   read {page.kind.upper()} {page.word_count} words: {page.title[:70]}")
        return page

    def _take_notes(self, question: str, page: Page, findings: QuestionFindings) -> list[str]:
        """Ask the LLM for notes from `page` that help answer `question`."""
        try:
            answer = self.llm.generate(
                build_notes_prompt(question, page, self.max_notes_per_page),
                system=NOTES_SYSTEM_INSTRUCTION,
                temperature=config.NOTES_TEMPERATURE,
                response_schema=_LLMNotes,
            )
            llm_notes = _LLMNotes.model_validate_json(answer.text)
        except (LLMError, ValidationError) as error:
            findings.skipped.append(f"notes failed for {page.final_url}: {error}")
            self._progress(f"   notes failed: {type(error).__name__}")
            return []

        notes = [" ".join(n.split()) for n in llm_notes.notes if n.strip()]
        notes = notes[: self.max_notes_per_page]
        if not llm_notes.relevant or not notes:
            findings.skipped.append(f"not relevant: {page.final_url}")
            self._progress("   not relevant, skipped")
            return []
        self._progress(f"   took {len(notes)} notes")
        return notes
