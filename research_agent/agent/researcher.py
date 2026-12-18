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
import logging
import threading
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Callable, Literal

from pydantic import BaseModel, ValidationError

from research_agent import config
from research_agent.agent.page_store import load_fresh_page
from research_agent.agent.planner import ResearchPlan, SubQuestion
from research_agent.concurrency import run_at_once
from research_agent.llm import LLMClient, LLMError, LLMQuotaError, LLMTimeLimitError
from research_agent.tools.fetch import FetchError, Page, PageFetcher, now_utc_iso, page_address
from research_agent.tools.search import SearchError, SearchSetupError, WebSearch

logger = logging.getLogger(__name__)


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
    # How much to trust this page, judged by the LLM while taking notes (D-031).
    source_type: str = "unknown"      # official, academic, news, reference, blog, forum, other
    reliability: str = "unknown"      # high, medium, low
    reliability_reason: str = ""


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
    source_type: str = "unknown"
    reliability: str = "unknown"
    reliability_reason: str = ""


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
                        source_type=page.source_type,
                        reliability=page.reliability,
                        reliability_reason=page.reliability_reason,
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
        self.llm_stopped = ""    # set when the LLM can't be used any more (C-013)
        self.prompt_tokens = 0   # tokens sent to the LLM (free tiers limit these too)
        self.reply_tokens = 0    # tokens the LLM wrote back
        # Pages are read at the same time (D-088): two threads must never both
        # change a count at once, or one change could be lost.
        self._lock = threading.Lock()

    def use_llm_call(self) -> None:
        """Count one LLM call."""
        with self._lock:
            self.llm_calls += 1

    def llm_calls_left(self) -> int:
        """How many more LLM calls the budget allows (0 once stopped)."""
        return 0 if self.llm_stopped else max(0, self.max_llm_calls - self.llm_calls)

    def add_tokens(self, prompt_tokens: int | None, reply_tokens: int | None) -> None:
        """Add one LLM answer's token counts (None when the API did not say)."""
        with self._lock:
            self.prompt_tokens += prompt_tokens or 0
            self.reply_tokens += reply_tokens or 0

    def summary(self) -> str:
        return (
            f"{self.searches}/{self.max_searches} searches, "
            f"{self.llm_calls}/{self.max_llm_calls} LLM calls, "
            f"{self.prompt_tokens} tokens in, {self.reply_tokens} tokens out"
        )

    def can_search(self) -> bool:
        return self.searches < self.max_searches

    def can_call_llm(self) -> bool:
        return not self.llm_stopped and self.llm_calls < self.max_llm_calls

    def stop_llm(self, reason: str) -> None:
        """No more LLM calls in this run (e.g. the free quota is used up)."""
        self.llm_stopped = reason

    def llm_stop_reason(self) -> str:
        """Why `can_call_llm()` is False."""
        return self.llm_stopped or "LLM budget used up"


# --- LLM instructions ----------------------------------------------------------------

SourceType = Literal["official", "academic", "news", "reference", "blog", "forum", "other"]
Reliability = Literal["high", "medium", "low"]


class _LLMNotes(BaseModel):
    """The JSON shape the LLM returns when taking notes from one page.

    The LLM rates the source in the same call it takes notes in: it is
    reading the page anyway, so judging it costs no extra call (D-031).
    """

    source_type: SourceType    # what kind of source the page is
    reliability: Reliability   # how much to trust its facts
    reliability_reason: str    # one short sentence explaining the rating
    relevant: bool             # does the page help answer the question at all?
    notes: list[str]           # self-contained facts, taken only from the page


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
- If nothing in the source helps, set relevant to false and notes to [].

Also judge the SOURCE itself, from its URL, title and text:
- source_type: official (the organisation itself, its paper, docs, code or
  announcement; a government), academic (research papers, journals,
  universities), news (established news outlets), reference (encyclopedias
  such as Wikipedia, documentation sites), blog (personal, company or content
  blogs, newsletters), forum (Reddit, Q&A sites, discussions), or other.
- reliability:
  high   = official or primary sources, peer-reviewed research, established
           news outlets with editorial standards;
  medium = reference works, specialist publications, technical blogs with a
           named author, specific details and their own sources;
  low    = content farms and SEO articles, anonymous or promotional pages,
           pages with vague or unsourced claims, forums, aggregators.
- reliability_reason: one short sentence saying why.
Judge what the page shows, not what you know about the topic. Be careful:
- "official" means published BY the organisation itself on its own website
  or accounts (e.g. its own domain, its own GitHub organisation, its own
  paper). A page that only calls itself "official", or a fan, community,
  clone or tracker site about the organisation, is NOT official.
- Being long, detailed or well structured is not evidence of reliability.
  Look for who published it, named authors, and sources for its claims.
- Pages from the same website should get the same rating."""


REFLECTION_SYSTEM_INSTRUCTION = """You are the lead researcher checking progress.
You are given a research question, the notes collected so far, and the
search queries already used.

First, in `missing`, list what is missing or weakly supported. Then decide
whether the notes answer the question well enough for a reliable, balanced
report section.
- enough = false if something IMPORTANT is missing; if key facts (numbers,
  dates, names) rest on a single source, on estimates, or on low-reliability
  sources; or if sources contradict each other on a key fact.
- enough = true if the main points are covered and key facts are supported by
  more than one reasonable source. Do not chase minor details.
- If not enough: give ONE new, short web-search query (3-8 words) that is
  clearly different from the queries already used and likely to find a
  stronger or more official source (for example the original paper, the
  company's own announcement, or major news coverage).
- If enough: next_search_query = ""."""


def build_notes_prompt(
    question: str, page: Page, max_notes: int, max_chars: int = config.NOTES_MAX_CHARS
) -> str:
    """The message sent to the LLM to take notes from one page.

    Only the first `max_chars` characters are sent: the fetcher keeps more
    (for the knowledge base, D-041), but more text would cost more tokens.
    """
    date_line = f"Published: {page.published_date}\n" if page.published_date else ""
    return (
        f"Research question: {question}\n\n"
        f"Source title: {page.title}\n"
        f"Source URL: {page.final_url}\n"
        f"{date_line}"
        f"--- SOURCE TEXT START ---\n{page.text[:max_chars]}\n--- SOURCE TEXT END ---\n\n"
        f"Write at most {max_notes} notes."
    )


def build_reflection_prompt(findings: QuestionFindings, today: date) -> str:
    """The message sent to the LLM to decide whether to keep searching.

    It includes today's date: the LLM only knows the world up to its training
    data, so without it, recent events look like "future" claims (C-009).
    """
    lines = [
        f"Today's date is {today.isoformat()}.",
        f"Research question: {findings.sub_question.question}",
        "",
        "Notes so far:",
    ]
    if not findings.pages:
        lines.append("(none yet)")
    for number, page in enumerate(findings.pages, start=1):
        lines.append(
            f"[Source {number}] {page.title} ({page.url}) "
            f"- {page.source_type}, reliability {page.reliability}"
        )
        lines.extend(f"  - {note}" for note in page.notes)
    lines += ["", "Search queries already used:"]
    lines += [f"- {query}" for query in findings.queries]
    return "\n".join(lines)


def trusted_sources(findings: QuestionFindings) -> int:
    """How many pages gave notes AND were not rated low-reliability."""
    return sum(1 for page in findings.pages if page.reliability != "low")


def too_few_sources(findings: QuestionFindings, min_sources: int) -> bool:
    """True if fewer than `min_sources` trusted pages gave notes.

    This is a rule in code, not in the prompt: the LLM tends to say "enough"
    too easily (C-008), and code rules are always followed. Low-reliability
    pages keep their notes but do not count towards the minimum (D-031).
    """
    return trusted_sources(findings) < min_sources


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
        today: date | None = None,
        page_cache: Path | None = None,
        at_once: int = config.GEMINI_MAX_AT_ONCE,
        notes_time_limit: float = config.NOTES_TIME_LIMIT_SECONDS,
    ) -> None:
        # Pages saved by earlier runs are reused from `page_cache` (D-075). By
        # default only with the real fetcher: tests with a fake fetcher never
        # read the real data/pages/ folder unless they pass a folder.
        if page_cache is None and fetcher is None:
            page_cache = config.PAGES_DIR
        self.page_cache = page_cache
        self.llm = llm or LLMClient()
        self.search = search or WebSearch()
        self.fetcher = fetcher or PageFetcher()
        self.pages_per_question = pages_per_question
        self.max_notes_per_page = max_notes_per_page
        self.max_rounds = max_rounds
        self.min_sources = min_sources
        self.max_searches = max_searches
        self.max_llm_calls = max_llm_calls
        self.at_once = at_once     # pages of one sub-question read at the same time (D-088)
        self.notes_time_limit = notes_time_limit   # seconds for one page's notes (D-089)
        show = progress or (lambda message: None)

        def report(message: str) -> None:
            # Every progress message is also written to the log file.
            logger.info(message.strip())
            show(message)

        self._progress = report
        self.today = today   # None = the real date; tests pass a fixed one
        self.budget = Budget(max_searches, max_llm_calls)
        # Pages already downloaded in this run, by URL. A page found again
        # for another sub-question is reused instead of downloaded twice.
        self._page_cache: dict[str, Page] = {}
        # Pages that failed in this run, with the reason, so we never retry
        # a blocked or broken page for a later sub-question.
        self._failed_urls: dict[str, str] = {}
        self.pages_from_cache = 0     # pages reused from earlier runs (D-075)
        self._lock = threading.Lock() # guards pages_from_cache while pages are read at once

    def research(self, plan: ResearchPlan) -> ResearchResult:
        """Research every sub-question in `plan` and return all findings."""
        self.budget = Budget(self.max_searches, self.max_llm_calls)  # fresh budget per run
        self.pages_from_cache = 0
        logger.info(
            "research run started: %r, %d sub-questions, limits: %d pages/question, "
            "%d rounds/question, min %d sources, %d searches, %d LLM calls",
            plan.topic, len(plan.sub_questions), self.pages_per_question, self.max_rounds,
            self.min_sources, self.max_searches, self.max_llm_calls,
        )
        findings = []
        total = len(plan.sub_questions)
        for number, sub_question in enumerate(plan.sub_questions, start=1):
            self._progress(f"[{number}/{total}] {sub_question.question}")
            question_findings = self.research_question(sub_question)
            logger.info(
                "question %d done: %d sources (%d trusted), queries=%s, stop=%r, skipped=%d",
                number, len(question_findings.pages), trusted_sources(question_findings),
                question_findings.queries, question_findings.stop_reason,
                len(question_findings.skipped),
            )
            for reason in question_findings.skipped:
                logger.debug("   skipped: %s", reason)
            findings.append(question_findings)
        logger.info("research run finished: %s; %d page(s) reused from earlier runs",
                    self.budget.summary(), self.pages_from_cache)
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
            if not self.budget.can_call_llm():
                # Searching costs a credit; without the LLM the results can't be read.
                findings.stop_reason = self.budget.llm_stop_reason()
                break
            if round_number > 1:
                self._progress(f"   follow-up search {round_number - 1}: '{query}'")
            self._search_and_read(query, findings)

            if round_number == self.max_rounds:
                findings.stop_reason = f"reached {self.max_rounds} search rounds"
                break
            if not self.budget.can_call_llm():
                findings.stop_reason = self.budget.llm_stop_reason()
                break

            decision = self._reflect(findings)
            if decision is None:
                findings.stop_reason = "reflection failed"
                break
            if decision.enough and too_few_sources(findings, self.min_sources):
                # Code overrides the LLM: one source is never enough (C-008).
                decision.enough = False
                decision.missing = (
                    f"only {trusted_sources(findings)} trusted source(s); need {self.min_sources}"
                )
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

        if findings.stop_reason.endswith("used up"):
            self._progress(f"   stopped: {findings.stop_reason}")
        return findings

    # --- One round: search, then read and take notes ----------------------------------

    def _search_and_read(self, query: str, findings: QuestionFindings) -> None:
        """Search `query` and add notes from up to `pages_per_question` new pages."""
        findings.queries.append(query)
        self.budget.searches += 1
        try:
            results = self.search.search(query)
        except SearchSetupError:
            raise           # a wrong key or no searches left: every search would fail, so stop the run
        except SearchError as error:
            findings.skipped.append(f"search failed: {error}")
            self._progress(f"   search failed: {error}")
            return
        self._progress(f"   searched '{query}': {len(results)} results")

        # The pages to read, in search order, without pages this question already has.
        used_urls = {page.url for page in findings.pages}
        candidates: list[str] = []
        for result in results:
            url = page_address(result.url)   # "page#part" and "page" are one source
            if url not in used_urls and url not in candidates:
                candidates.append(url)

        # Read the pages still needed AT THE SAME TIME (D-088); if some fail, read
        # the next ones. Results keep the search order, so sources are numbered as before.
        new_pages = 0
        while candidates and new_pages < self.pages_per_question:
            calls_left = self.budget.llm_calls_left()
            if calls_left == 0:
                findings.skipped.append(f"{self.budget.llm_stop_reason()} before reading more pages")
                return
            batch_size = min(self.pages_per_question - new_pages, calls_left)
            batch, candidates = candidates[:batch_size], candidates[batch_size:]
            question = findings.sub_question.question
            read = run_at_once(lambda url: self._read_page(url, question, used_urls, findings), batch, self.at_once)
            for page_notes in read:
                if page_notes is None or page_notes.url in used_urls:
                    continue   # failed, not relevant, or the same page as another one (a redirect)
                findings.pages.append(page_notes)
                used_urls.add(page_notes.url)
                new_pages += 1

    def _read_page(self, url: str, question: str, used_urls: set[str],
                   findings: QuestionFindings) -> PageNotes | None:
        """Download one page and take notes on it (runs at the same time as other pages)."""
        if not self.budget.can_call_llm():      # e.g. the quota ran out while earlier pages were read
            return None
        page = self._get_page(url, findings)
        if page is None or page.final_url in used_urls:
            return None
        return self._take_notes(question, page, findings)

    def pages_used(self, result: ResearchResult) -> list[Page]:
        """The downloaded pages that gave notes in `result`, one per source.

        Their full text is what the knowledge base stores (D-041); save them
        with `page_store.save_pages()`.
        """
        by_final_url = {page.final_url: page for page in self._page_cache.values()}
        return [by_final_url[url] for url in result.source_urls if url in by_final_url]

    def _get_page(self, url: str, findings: QuestionFindings) -> Page | None:
        """Download a page (or reuse it from this run). None if it failed."""
        if url in self._page_cache:
            self._progress(f"   reused {url}")
            return self._page_cache[url]
        if url in self._failed_urls:
            findings.skipped.append(f"fetch failed earlier: {self._failed_urls[url]}")
            return None
        if self.page_cache is not None:
            saved = load_fresh_page(url, self.page_cache)
            if saved is not None:       # read by an earlier run, recently: no download
                self._page_cache[url] = saved
                with self._lock:
                    self.pages_from_cache += 1
                self._progress(f"   saved copy ({saved.fetched_at[:10]}) {saved.kind.upper()} "
                               f"{saved.word_count} words: {saved.title[:60]}")
                return saved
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

    def _take_notes(self, question: str, page: Page, findings: QuestionFindings) -> PageNotes | None:
        """Ask the LLM for notes from `page` and a rating of the source.

        Returns None if the call failed or the page did not help.
        """
        self.budget.use_llm_call()
        try:
            answer = self.llm.generate(
                build_notes_prompt(question, page, self.max_notes_per_page),
                system=NOTES_SYSTEM_INSTRUCTION,
                temperature=config.NOTES_TEMPERATURE,
                response_schema=_LLMNotes,
                time_limit=self.notes_time_limit,
            )
            self.budget.add_tokens(answer.prompt_tokens, answer.reply_tokens)
            llm_notes = _LLMNotes.model_validate_json(answer.text)
        except LLMQuotaError as error:
            self._stop_llm(error, findings)
            return None
        except LLMTimeLimitError:
            # One stuck page mustn't hold up the question's other pages (D-089, C-031).
            findings.skipped.append(f"took too long (over {self.notes_time_limit:.0f} s): {page.final_url}")
            self._progress(f"   took too long (over {self.notes_time_limit:.0f} s), skipped: {page.title[:50]}")
            return None
        except (LLMError, ValidationError) as error:
            findings.skipped.append(f"notes failed for {page.final_url}: {error}")
            self._progress(f"   notes failed: {type(error).__name__}")
            return None

        notes = [" ".join(n.split()) for n in llm_notes.notes if n.strip()]
        notes = notes[: self.max_notes_per_page]
        if not llm_notes.relevant or not notes:
            findings.skipped.append(f"not relevant: {page.final_url}")
            self._progress(f"   not relevant, skipped: {page.title[:50]}")
            return None
        # The page's title, too: pages are read at the same time, so messages can mix.
        self._progress(
            f"   took {len(notes)} notes ({llm_notes.source_type}, reliability {llm_notes.reliability}): "
            f"{page.title[:50]}"
        )
        logger.debug("   rating reason for %s: %s", page.final_url, llm_notes.reliability_reason)
        return PageNotes(
            url=page.final_url,
            title=page.title,
            kind=page.kind,
            published_date=page.published_date,
            notes=notes,
            fetched_at=page.fetched_at,
            source_type=llm_notes.source_type,
            reliability=llm_notes.reliability,
            reliability_reason=" ".join(llm_notes.reliability_reason.split()),
        )

    def _stop_llm(self, error: LLMQuotaError, findings: QuestionFindings) -> None:
        """The free quota is used up: stop calling the LLM for the rest of the run.

        Without this, every remaining page would be downloaded and then fail
        (C-013). The run ends early but keeps everything found so far.
        """
        self.budget.stop_llm("Gemini free quota used up")
        findings.skipped.append(f"stopped: {error}")
        self._progress(f"   stopped: {error}")

    # --- Reflection: does the agent know enough? -------------------------------------

    def _reflect(self, findings: QuestionFindings) -> _LLMReflection | None:
        """Ask the LLM whether the notes answer the question. None on failure."""
        self.budget.use_llm_call()
        try:
            answer = self.llm.generate(
                build_reflection_prompt(findings, self.today or date.today()),
                system=REFLECTION_SYSTEM_INSTRUCTION,
                temperature=config.REFLECTION_TEMPERATURE,
                response_schema=_LLMReflection,
            )
            self.budget.add_tokens(answer.prompt_tokens, answer.reply_tokens)
            decision = _LLMReflection.model_validate_json(answer.text)
        except LLMQuotaError as error:
            self._stop_llm(error, findings)
            return None
        except (LLMError, ValidationError) as error:
            findings.skipped.append(f"reflection failed: {error}")
            self._progress(f"   reflection failed: {type(error).__name__}")
            return None
        logger.debug(
            "   reflection: enough=%s missing=%r next_query=%r (%d sources, %d trusted)",
            decision.enough, decision.missing, decision.next_search_query,
            len(findings.pages), trusted_sources(findings),
        )
        return decision
