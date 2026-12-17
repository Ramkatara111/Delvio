"""The research loop: step 2 of the research agent.

For every sub-question in the plan, the researcher repeats a small loop:

    1. search the web             (WebSearch)
    2. read the best new pages    (PageFetcher), skipping ones that fail
    3. take notes from each page  (LLM), keeping the page's URL with every note
    4. REFLECT                    (LLM): "Is the question answered now?"
         - yes                -> stop, go to the next sub-question
         - no, X is missing   -> search again with a new query (back to 1)

Step 4 is what makes it an *agent* rather than a fixed recipe: the LLM looks
at what it has found and decides what to do next. Hard limits (rounds per
question, searches and LLM calls per run) make sure it always stops and never
uses up the free quota (D-029).

    from research_agent.agent.planner import make_plan
    from research_agent.agent.researcher import Researcher
    result = Researcher(progress=print).research(make_plan("DeepSeek"))
"""
from dataclasses import dataclass, field
from typing import Callable

from pydantic import BaseModel, ValidationError

from research_agent import config
from research_agent.agent.planner import ResearchPlan, SubQuestion
from research_agent.llm import LLMClient, LLMError
from research_agent.tools.fetch import FetchError, Page, PageFetcher, now_utc_iso
from research_agent.tools.search import SearchError, WebSearch


# --- Results -------------------------------------------------------------------------

@dataclass
class PageNotes:
    """The notes taken from one page, plus where they came from."""

    url: str
    title: str
    kind: str                   # "html" or "pdf"
    published_date: str | None
    notes: list[str]            # facts from this page relevant to the question
    fetched_at: str = ""        # when the page was downloaded (UTC, ISO 8601)


@dataclass
class QuestionFindings:
    """Everything found for one sub-question."""

    sub_question: SubQuestion
    pages: list[PageNotes] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)   # every search query used, in order
    skipped: list[str] = field(default_factory=list)   # what failed or was not useful, and why
    stop_reason: str = ""   # why the agent stopped researching this question

    @property
    def notes(self) -> list[str]:
        return [note for page in self.pages for note in page.notes]


@dataclass
class Source:
    """One page used in a research run, with its number for citations ([1], [2], ...)."""

    id: int                     # 1, 2, 3, ... in the order the run first used it
    url: str
    title: str
    kind: str
    published_date: str | None
    fetched_at: str
    questions: list[int]        # which sub-questions (1-based) it gave notes for
    notes_count: int            # notes taken from it, over all sub-questions


@dataclass
class ResearchResult:
    """The output of a whole research run."""

    topic: str
    findings: list[QuestionFindings]
    searches_used: int = 0
    llm_calls_used: int = 0
    created_at: str = field(default_factory=now_utc_iso)

    @property
    def source_urls(self) -> list[str]:
        """Every page that gave notes, in first-used order, without repeats."""
        return [source.url for source in self.sources]

    @property
    def sources(self) -> list[Source]:
        """The run's numbered source list: every page that gave notes, once.

        The numbers are stable for a given run (first-used order), so the
        report can cite a note as [3] and list source 3 at the end.
        """
        by_url: dict[str, Source] = {}
        for question_number, findings in enumerate(self.findings, start=1):
            for page in findings.pages:
                source = by_url.get(page.url)
                if source is None:
                    source = Source(
                        id=len(by_url) + 1,
                        url=page.url,
                        title=page.title,
                        kind=page.kind,
                        published_date=page.published_date,
                        fetched_at=page.fetched_at,
                        questions=[],
                        notes_count=0,
                    )
                    by_url[page.url] = source
                if question_number not in source.questions:
                    source.questions.append(question_number)
                source.notes_count += len(page.notes)
        return list(by_url.values())

    def source_id(self, url: str) -> int:
        """The citation number of `url` in this run. Raises KeyError if unused."""
        for source in self.sources:
            if source.url == url:
                return source.id
        raise KeyError(url)


# --- Budget ---------------------------------------------------------------------------

class Budget:
    """Counts searches and LLM calls in one run and says when to stop.

    An agent that decides for itself what to do next could, in theory, keep
    going forever. A budget is the safety net: whatever the LLM decides, the
    run ends when the budget is spent.
    """

    def __init__(self, max_searches: int, max_llm_calls: int) -> None:
        self.max_searches = max_searches
        self.max_llm_calls = max_llm_calls
        self.searches = 0
        self.llm_calls = 0

    def can_search(self) -> bool:
        return self.searches < self.max_searches

    def can_call_llm(self) -> bool:
        return self.llm_calls < self.max_llm_calls


# --- LLM instructions ----------------------------------------------------------------

class _LLMNotes(BaseModel):
    """The JSON shape the LLM returns when taking notes from one page."""

    relevant: bool      # does the page help answer the question at all?
    notes: list[str]    # self-contained facts, taken only from the page


class _LLMReflection(BaseModel):
    """The JSON shape the LLM returns when judging whether we know enough.

    Field order matters: the model writes the JSON top to bottom, so asking
    for `missing` first makes it look for gaps BEFORE giving its verdict.
    """

    missing: str             # what important information is missing or weakly supported
    enough: bool             # is the question answered well enough?
    next_search_query: str   # a NEW query to find what is missing ("" if enough)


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


REFLECTION_SYSTEM_INSTRUCTION = """You are the lead researcher checking progress.
You are given a research question, the notes collected so far, and the
search queries already used.

First, in `missing`, list what is missing or weakly supported. Then decide
whether the notes answer the question well enough for a reliable, balanced
report section.
- enough = false if something IMPORTANT is missing; if key facts (numbers,
  dates, names) rest on a single source, on estimates, or on weak sources
  such as anonymous blogs; or if sources contradict each other on a key fact.
- enough = true if the main points are covered and key facts are supported by
  more than one reasonable source. Do not chase minor details.
- If not enough: give ONE new, short web-search query (3-8 words) that is
  clearly different from the queries already used and likely to find a
  stronger or more official source (for example the original paper, the
  company's own announcement, or major news coverage).
- If enough: next_search_query = ""."""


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


def build_reflection_prompt(findings: QuestionFindings) -> str:
    """The message sent to the LLM to decide whether to keep searching."""
    lines = [f"Research question: {findings.sub_question.question}", "", "Notes so far:"]
    if not findings.pages:
        lines.append("(none yet)")
    for number, page in enumerate(findings.pages, start=1):
        lines.append(f"[Source {number}] {page.title} ({page.url})")
        lines.extend(f"  - {note}" for note in page.notes)
    lines += ["", "Search queries already used:"]
    lines += [f"- {query}" for query in findings.queries]
    return "\n".join(lines)


def too_few_sources(findings: QuestionFindings, min_sources: int) -> bool:
    """True if the question has notes from fewer than `min_sources` pages.

    This is a rule in code, not in the prompt: the LLM tends to say "enough"
    too easily (C-008), and code rules are always followed.
    """
    return len(findings.pages) < min_sources


# --- The researcher -------------------------------------------------------------------

class Researcher:
    """Researches every sub-question of a plan, deciding when it knows enough.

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
        max_rounds: int = config.RESEARCH_MAX_ROUNDS_PER_QUESTION,
        min_sources: int = config.RESEARCH_MIN_SOURCES_PER_QUESTION,
        max_searches: int = config.RESEARCH_MAX_SEARCHES,
        max_llm_calls: int = config.RESEARCH_MAX_LLM_CALLS,
        progress: Callable[[str], None] | None = None,
    ) -> None:
        self.llm = llm or LLMClient()
        self.search = search or WebSearch()
        self.fetcher = fetcher or PageFetcher()
        self.pages_per_question = pages_per_question
        self.max_notes_per_page = max_notes_per_page
        self.max_rounds = max_rounds
        self.min_sources = min_sources
        self.max_searches = max_searches
        self.max_llm_calls = max_llm_calls
        self._progress = progress or (lambda message: None)
        self.budget = Budget(max_searches, max_llm_calls)
        # Pages already downloaded in this run, by URL. A page found again
        # for another sub-question is reused instead of downloaded twice.
        self._page_cache: dict[str, Page] = {}
        # Pages that failed in this run, with the reason, so we never retry
        # a blocked or broken page for a later sub-question.
        self._failed_urls: dict[str, str] = {}

    def research(self, plan: ResearchPlan) -> ResearchResult:
        """Research every sub-question in `plan` and return all findings."""
        self.budget = Budget(self.max_searches, self.max_llm_calls)  # fresh budget per run
        findings = []
        total = len(plan.sub_questions)
        for number, sub_question in enumerate(plan.sub_questions, start=1):
            self._progress(f"[{number}/{total}] {sub_question.question}")
            findings.append(self.research_question(sub_question))
        return ResearchResult(
            topic=plan.topic,
            findings=findings,
            searches_used=self.budget.searches,
            llm_calls_used=self.budget.llm_calls,
        )

    def research_question(self, sub_question: SubQuestion) -> QuestionFindings:
        """Research one sub-question: search, read, note, reflect, repeat.

        Nothing here stops the whole run: failures are recorded in `skipped`
        and the agent moves on. `stop_reason` records why it stopped.
        """
        findings = QuestionFindings(sub_question=sub_question)
        query = sub_question.search_query

        for round_number in range(1, self.max_rounds + 1):
            if not self.budget.can_search():
                findings.stop_reason = "search budget used up"
                break
            if round_number > 1:
                self._progress(f"   follow-up search {round_number - 1}: '{query}'")
            self._search_and_read(query, findings)

            if round_number == self.max_rounds:
                findings.stop_reason = f"reached {self.max_rounds} search rounds"
                break
            if not self.budget.can_call_llm():
                findings.stop_reason = "LLM budget used up"
                break

            decision = self._reflect(findings)
            if decision is None:
                findings.stop_reason = "reflection failed"
                break
            if decision.enough and too_few_sources(findings, self.min_sources):
                # Code overrides the LLM: one source is never enough (C-008).
                decision.enough = False
                decision.missing = f"only {len(findings.pages)} source(s); need {self.min_sources}"
            if decision.enough:
                findings.stop_reason = "enough information"
                self._progress("   decided: enough information")
                break

            next_query = " ".join(decision.next_search_query.split())
            used = {q.lower() for q in findings.queries}
            if not next_query and too_few_sources(findings, self.min_sources):
                # The LLM said "enough" so gave no query; fall back to the question itself.
                next_query = " ".join(findings.sub_question.question.split())
            if not next_query or next_query.lower() in used:
                findings.stop_reason = "no new search query"
                break
            self._progress(f"   decided: missing {decision.missing.strip()[:100]}")
            query = next_query

        if findings.stop_reason.endswith("budget used up"):
            self._progress(f"   stopped: {findings.stop_reason}")
        return findings

    # --- One round: search, then read and take notes ----------------------------------

    def _search_and_read(self, query: str, findings: QuestionFindings) -> None:
        """Search `query` and add notes from up to `pages_per_question` new pages."""
        findings.queries.append(query)
        self.budget.searches += 1
        try:
            results = self.search.search(query)
        except SearchError as error:
            findings.skipped.append(f"search failed: {error}")
            self._progress(f"   search failed: {error}")
            return
        self._progress(f"   searched '{query}': {len(results)} results")

        used_urls = {page.url for page in findings.pages}
        new_pages = 0
        for result in results:
            if new_pages >= self.pages_per_question:
                break
            if result.url in used_urls:
                continue  # already have notes from this page for this question
            if not self.budget.can_call_llm():
                findings.skipped.append("LLM budget used up before reading more pages")
                return
            page = self._get_page(result.url, findings)
            if page is None or page.final_url in used_urls:
                continue
            notes = self._take_notes(findings.sub_question.question, page, findings)
            if notes:
                findings.pages.append(
                    PageNotes(
                        url=page.final_url,
                        title=page.title,
                        kind=page.kind,
                        published_date=page.published_date,
                        notes=notes,
                        fetched_at=page.fetched_at,
                    )
                )
                used_urls.add(page.final_url)
                new_pages += 1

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
        self.budget.llm_calls += 1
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

    # --- Reflection: does the agent know enough? -------------------------------------

    def _reflect(self, findings: QuestionFindings) -> _LLMReflection | None:
        """Ask the LLM whether the notes answer the question. None on failure."""
        self.budget.llm_calls += 1
        try:
            answer = self.llm.generate(
                build_reflection_prompt(findings),
                system=REFLECTION_SYSTEM_INSTRUCTION,
                temperature=config.REFLECTION_TEMPERATURE,
                response_schema=_LLMReflection,
            )
            return _LLMReflection.model_validate_json(answer.text)
        except (LLMError, ValidationError) as error:
            findings.skipped.append(f"reflection failed: {error}")
            self._progress(f"   reflection failed: {type(error).__name__}")
            return None
