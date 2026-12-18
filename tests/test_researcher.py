"""Tests for research_agent.agent.researcher.

All three tools (search, fetch, LLM) are replaced by fakes, so these tests
check the loop's logic offline, instantly and without using any quota.
"""
import json
import threading
import time

import pytest

from research_agent.agent.planner import ResearchPlan, SubQuestion
from research_agent.agent.researcher import (
    NOTES_SYSTEM_INSTRUCTION,
    REFLECTION_SYSTEM_INSTRUCTION,
    Researcher,
    _LLMNotes,
    _LLMReflection,
)
from research_agent.llm import LLMError, LLMResponse
from research_agent.tools.fetch import FetchError, Page
from research_agent.tools.search import SearchError, SearchResult


# --- Fakes ---------------------------------------------------------------------------

class FakeSearch:
    """Returns the URLs listed for each query (or raises SearchError)."""

    def __init__(self, results_by_query: dict[str, list[str] | Exception]) -> None:
        self.results_by_query = results_by_query
        self.queries: list[str] = []

    def search(self, query: str) -> list[SearchResult]:
        self.queries.append(query)
        result = self.results_by_query[query]
        if isinstance(result, Exception):
            raise result
        return [SearchResult(title=u, url=u, snippet="", score=1.0) for u in result]


class FakeFetcher:
    """Returns a Page for each URL; URLs listed in `broken` raise FetchError."""

    def __init__(self, broken: set[str] | None = None) -> None:
        self.broken = broken or set()
        self.fetched: list[str] = []

    def fetch(self, url: str) -> Page:
        self.fetched.append(url)
        if url in self.broken:
            raise FetchError(f"HTTP 403, the site blocks automated access: {url}")
        return Page(
            url=url, final_url=url, kind="html", title=f"Title of {url}",
            text=f"Text of {url}", published_date="2025-01-20", language="en",
            word_count=500, truncated=False,
        )


class FakeLLM:
    """Takes 'notes' by rule: pages whose URL contains 'useless' are not relevant,
    'llm-error' raises LLMError, 'bad-json' returns broken JSON, 'lowq' is
    rated a low-reliability blog (others: reference, high).

    Reflection calls return the next scripted decision from `reflections`
    (each a dict, or an Exception to raise); by default "enough"."""

    def __init__(self, reflections: list | None = None) -> None:
        self.calls: list[dict] = []
        self.reflections = list(reflections or [])

    def generate(self, prompt: str, **kwargs: object) -> LLMResponse:
        self.calls.append({"prompt": prompt, **kwargs})
        if kwargs.get("response_schema") is _LLMReflection:
            decision = self.reflections.pop(0) if self.reflections else enough()
            if isinstance(decision, Exception):
                raise decision
            return self._reply(json.dumps(decision))
        url = prompt.split("Source URL: ")[1].split("\n")[0]
        if "llm-error" in url:
            raise LLMError("All models failed.")
        if "bad-json" in url:
            text = "not json"
        elif "useless" in url:
            text = json.dumps({**rating(url), "relevant": False, "notes": []})
        else:
            text = json.dumps({**rating(url), "relevant": True,
                               "notes": [f"Fact A from {url}.", f"  Fact   B from {url}. "]})
        return self._reply(text)

    @staticmethod
    def _reply(text: str) -> LLMResponse:
        return LLMResponse(text=text, model="fake", prompt_tokens=0, reply_tokens=0,
                           seconds=0.0, attempts=1, failures=[])

    def count(self, schema: type) -> int:
        """How many calls used this response schema (notes or reflection)."""
        return sum(1 for call in self.calls if call.get("response_schema") is schema)


def rating(url: str) -> dict:
    """The fake LLM's source rating: 'lowq' URLs are weak blogs."""
    if "lowq" in url:
        return {"source_type": "blog", "reliability": "low", "reliability_reason": "Anonymous  SEO page."}
    return {"source_type": "reference", "reliability": "high", "reliability_reason": "Well sourced."}


def enough() -> dict:
    return {"enough": True, "missing": "", "next_search_query": ""}


def not_enough(query: str, missing: str = "the cost figure") -> dict:
    return {"enough": False, "missing": missing, "next_search_query": query}


def plan(*queries: str) -> ResearchPlan:
    return ResearchPlan(
        topic="DeepSeek",
        sub_questions=[SubQuestion(question=f"Question about {q}?", search_query=q) for q in queries],
    )


def make_researcher(results: dict, broken: set[str] | None = None, pages: int = 2,
                    rounds: int = 1, reflections: list | None = None, min_sources: int = 1,
                    max_searches: int = 50, max_llm_calls: int = 100, at_once: int = 1):
    """A Researcher wired to fakes. rounds=1 means no reflection (fixed recipe).

    Pages are read one at a time by default, so these tests can check the exact
    order of downloads; the tests under "Pages at the same time" use at_once=3.
    """
    messages: list[str] = []
    fetcher = FakeFetcher(broken)
    llm = FakeLLM(reflections)
    researcher = Researcher(
        llm=llm, search=FakeSearch(results), fetcher=fetcher,
        pages_per_question=pages, max_notes_per_page=8, max_rounds=rounds, min_sources=min_sources,
        max_searches=max_searches, max_llm_calls=max_llm_calls, progress=messages.append,
        at_once=at_once,
    )
    return researcher, fetcher, llm, messages


# --- Tests ---------------------------------------------------------------------------

def test_happy_path_notes_keep_their_source() -> None:
    researcher, _, _, _ = make_researcher({"q1": ["https://a.com", "https://b.com"]})
    result = researcher.research(plan("q1"))
    assert result.topic == "DeepSeek"
    pages = result.findings[0].pages
    assert [p.url for p in pages] == ["https://a.com", "https://b.com"]
    assert pages[0].notes == ["Fact A from https://a.com.", "Fact B from https://a.com."]  # spaces tidied
    assert pages[0].title == "Title of https://a.com"
    assert pages[0].published_date == "2025-01-20"


def test_stops_after_enough_pages() -> None:
    urls = [f"https://site{i}.com" for i in range(5)]
    researcher, fetcher, _, _ = make_researcher({"q1": urls}, pages=2)
    result = researcher.research(plan("q1"))
    assert len(result.findings[0].pages) == 2
    assert fetcher.fetched == urls[:2]  # did not download the rest


def test_failed_page_is_skipped_and_next_result_used() -> None:
    researcher, _, _, _ = make_researcher(
        {"q1": ["https://blocked.com", "https://a.com", "https://b.com"]}, broken={"https://blocked.com"}
    )
    findings = researcher.research(plan("q1")).findings[0]
    assert [p.url for p in findings.pages] == ["https://a.com", "https://b.com"]
    assert any("blocks automated access" in s for s in findings.skipped)


def test_irrelevant_page_is_skipped() -> None:
    researcher, _, _, _ = make_researcher({"q1": ["https://useless.com", "https://a.com"]})
    findings = researcher.research(plan("q1")).findings[0]
    assert [p.url for p in findings.pages] == ["https://a.com"]
    assert "not relevant: https://useless.com" in findings.skipped


@pytest.mark.parametrize("url", ["https://llm-error.com", "https://bad-json.com"])
def test_note_taking_failure_is_recorded_not_fatal(url: str) -> None:
    researcher, _, _, _ = make_researcher({"q1": [url, "https://a.com"]})
    findings = researcher.research(plan("q1")).findings[0]
    assert [p.url for p in findings.pages] == ["https://a.com"]
    assert any(s.startswith(f"notes failed for {url}") for s in findings.skipped)


def test_search_failure_skips_question_but_run_continues() -> None:
    researcher, _, _, _ = make_researcher({
        "q1": SearchError("Tavily's free monthly search limit is used up."),
        "q2": ["https://a.com"],
    })
    result = researcher.research(plan("q1", "q2"))
    assert result.findings[0].pages == []
    assert "monthly search limit" in result.findings[0].skipped[0]
    assert [p.url for p in result.findings[1].pages] == ["https://a.com"]


def test_page_found_twice_is_downloaded_once() -> None:
    researcher, fetcher, llm, _ = make_researcher({"q1": ["https://a.com"], "q2": ["https://a.com"]})
    result = researcher.research(plan("q1", "q2"))
    assert fetcher.fetched == ["https://a.com"]          # downloaded once
    assert len(llm.calls) == 2                            # but notes taken per question
    assert result.source_urls == ["https://a.com"]       # listed once as a source


def test_broken_page_is_not_retried_for_later_questions() -> None:
    researcher, fetcher, _, _ = make_researcher(
        {"q1": ["https://blocked.com"], "q2": ["https://blocked.com"]}, broken={"https://blocked.com"}
    )
    result = researcher.research(plan("q1", "q2"))
    assert fetcher.fetched == ["https://blocked.com"]
    assert "fetch failed earlier" in result.findings[1].skipped[0]


def test_notes_request_contains_question_source_and_rules() -> None:
    researcher, _, llm, _ = make_researcher({"q1": ["https://a.com"]})
    researcher.research(plan("q1"))
    call = llm.calls[0]
    assert "Research question: Question about q1?" in call["prompt"]
    assert "Source URL: https://a.com" in call["prompt"]
    assert "Text of https://a.com" in call["prompt"]
    assert "Published: 2025-01-20" in call["prompt"]
    assert call["system"] == NOTES_SYSTEM_INSTRUCTION
    assert call["response_schema"] is _LLMNotes
    assert call["temperature"] == 0.0


def test_progress_messages_describe_each_step() -> None:
    researcher, _, _, messages = make_researcher(
        {"q1": ["https://blocked.com", "https://a.com"]}, broken={"https://blocked.com"}
    )
    researcher.research(plan("q1"))
    text = "\n".join(messages)
    assert "[1/1] Question about q1?" in text
    assert "searched 'q1': 2 results" in text
    assert "skipped: HTTP 403" in text
    assert "took 2 notes" in text


# --- The agent decides when it knows enough (reflection + budget, D-029) -------------

def test_stops_after_first_round_when_llm_says_enough() -> None:
    researcher, _, llm, messages = make_researcher(
        {"q1": ["https://a.com"]}, rounds=3, reflections=[enough()]
    )
    findings = researcher.research(plan("q1")).findings[0]
    assert findings.queries == ["q1"]
    assert findings.stop_reason == "enough information"
    assert llm.count(_LLMReflection) == 1
    assert "   decided: enough information" in messages


def test_searches_again_with_the_llms_new_query() -> None:
    researcher, _, _, messages = make_researcher(
        {"q1": ["https://a.com"], "deepseek r1 cost": ["https://b.com"]},
        rounds=3, reflections=[not_enough("deepseek r1 cost"), enough()],
    )
    findings = researcher.research(plan("q1")).findings[0]
    assert findings.queries == ["q1", "deepseek r1 cost"]
    assert [p.url for p in findings.pages] == ["https://a.com", "https://b.com"]
    assert findings.stop_reason == "enough information"
    assert "   follow-up search 1: 'deepseek r1 cost'" in messages


def test_follow_up_round_does_not_reuse_pages_already_noted() -> None:
    researcher, fetcher, llm, _ = make_researcher(
        {"q1": ["https://a.com"], "more": ["https://a.com", "https://b.com"]},
        rounds=2, reflections=[not_enough("more")],
    )
    findings = researcher.research(plan("q1")).findings[0]
    assert [p.url for p in findings.pages] == ["https://a.com", "https://b.com"]
    assert llm.count(_LLMNotes) == 2          # a.com was not noted twice
    assert fetcher.fetched == ["https://a.com", "https://b.com"]


def test_stops_at_max_rounds_even_if_llm_wants_more() -> None:
    researcher, _, llm, _ = make_researcher(
        {"q1": [], "r2": [], "r3": []},
        rounds=3, reflections=[not_enough("r2"), not_enough("r3"), not_enough("r4")],
    )
    findings = researcher.research(plan("q1")).findings[0]
    assert findings.queries == ["q1", "r2", "r3"]
    assert findings.stop_reason == "reached 3 search rounds"
    assert llm.count(_LLMReflection) == 2  # no reflection after the last round


@pytest.mark.parametrize("bad_query", ["", "   ", "Q1"])
def test_stops_when_llm_gives_no_new_query(bad_query: str) -> None:
    researcher, _, _, _ = make_researcher(
        {"q1": ["https://a.com"]}, rounds=3, reflections=[not_enough(bad_query)]
    )
    findings = researcher.research(plan("q1")).findings[0]
    assert findings.queries == ["q1"]
    assert findings.stop_reason == "no new search query"


@pytest.mark.parametrize("failure", [LLMError("All models failed."), {"wrong": "shape"}])
def test_reflection_failure_stops_question_but_keeps_notes(failure: object) -> None:
    researcher, _, _, _ = make_researcher({"q1": ["https://a.com"]}, rounds=3, reflections=[failure])
    findings = researcher.research(plan("q1")).findings[0]
    assert [p.url for p in findings.pages] == ["https://a.com"]
    assert findings.stop_reason == "reflection failed"
    assert any(s.startswith("reflection failed") for s in findings.skipped)


def test_search_budget_stops_the_run_safely() -> None:
    researcher, _, _, messages = make_researcher(
        {"q1": ["https://a.com"], "more": ["https://b.com"], "q2": ["https://c.com"]},
        rounds=3, reflections=[not_enough("more")], max_searches=2,
    )
    result = researcher.research(plan("q1", "q2"))
    assert result.searches_used == 2
    assert result.findings[0].queries == ["q1", "more"]
    assert result.findings[1].queries == []
    assert result.findings[1].stop_reason == "search budget used up"
    assert "   stopped: search budget used up" in messages


def test_llm_budget_stops_reading_more_pages() -> None:
    researcher, fetcher, llm, _ = make_researcher(
        {"q1": ["https://a.com", "https://b.com", "https://c.com"]},
        pages=3, rounds=1, max_llm_calls=2,
    )
    result = researcher.research(plan("q1"))
    assert result.llm_calls_used == 2
    assert len(result.findings[0].pages) == 2
    assert fetcher.fetched == ["https://a.com", "https://b.com"]  # c.com never downloaded
    assert "LLM budget used up before reading more pages" in result.findings[0].skipped


def test_budget_is_fresh_for_each_run() -> None:
    researcher, _, _, _ = make_researcher({"q1": ["https://a.com"]}, max_searches=1)
    assert researcher.research(plan("q1")).searches_used == 1
    assert researcher.research(plan("q1")).searches_used == 1  # not blocked by the first run


def test_reflection_request_shows_notes_sources_and_used_queries() -> None:
    researcher, _, llm, _ = make_researcher(
        {"q1": ["https://a.com"]}, rounds=2, reflections=[enough()]
    )
    researcher.research(plan("q1"))
    call = next(c for c in llm.calls if c.get("response_schema") is _LLMReflection)
    assert "Research question: Question about q1?" in call["prompt"]
    assert "[Source 1] Title of https://a.com (https://a.com)" in call["prompt"]
    assert "  - Fact A from https://a.com." in call["prompt"]
    assert "Search queries already used:\n- q1" in call["prompt"]
    assert call["system"] == REFLECTION_SYSTEM_INSTRUCTION


# --- One source is never enough (C-008) ----------------------------------------------

def test_code_overrides_enough_when_too_few_sources() -> None:
    researcher, _, llm, messages = make_researcher(
        {"q1": ["https://blog.com"], "Question about q1?": ["https://paper.org"]},
        pages=1, rounds=3, min_sources=2, reflections=[enough(), enough()],
    )
    findings = researcher.research(plan("q1")).findings[0]
    # The LLM said "enough" after 1 source, gave no query: the agent searched
    # again using the question itself, then accepted "enough" with 2 sources.
    assert findings.queries == ["q1", "Question about q1?"]
    assert [p.url for p in findings.pages] == ["https://blog.com", "https://paper.org"]
    assert findings.stop_reason == "enough information"
    assert "   decided: missing only 1 trusted source(s); need 2" in messages


def test_too_few_sources_uses_the_llms_query_when_it_gives_one() -> None:
    researcher, _, _, _ = make_researcher(
        {"q1": ["https://blog.com"], "deepseek r1 paper": ["https://paper.org"]},
        pages=1, rounds=3, min_sources=2,
        reflections=[{"missing": "", "enough": True, "next_search_query": "deepseek r1 paper"}, enough()],
    )
    findings = researcher.research(plan("q1")).findings[0]
    assert findings.queries == ["q1", "deepseek r1 paper"]


def test_enough_is_accepted_once_min_sources_reached() -> None:
    researcher, _, llm, _ = make_researcher(
        {"q1": ["https://a.com", "https://b.com"]}, pages=2, rounds=3, min_sources=2, reflections=[enough()],
    )
    findings = researcher.research(plan("q1")).findings[0]
    assert findings.queries == ["q1"]
    assert findings.stop_reason == "enough information"


def test_reflection_asks_for_gaps_before_the_verdict() -> None:
    # The model writes JSON in field order, so "missing" must come before "enough".
    assert list(_LLMReflection.model_fields) == ["missing", "enough", "next_search_query"]


# --- Tracking sources ----------------------------------------------------------------

def test_sources_are_numbered_once_in_first_used_order() -> None:
    researcher, _, _, _ = make_researcher({
        "q1": ["https://a.com", "https://b.com"],
        "q2": ["https://c.com", "https://a.com"],
    })
    result = researcher.research(plan("q1", "q2"))
    sources = result.sources
    assert [(s.id, s.url) for s in sources] == [
        (1, "https://a.com"), (2, "https://b.com"), (3, "https://c.com"),
    ]
    a = sources[0]
    assert a.questions == [1, 2]      # used for both sub-questions
    assert a.notes_count == 4         # 2 notes per question
    assert a.title == "Title of https://a.com"
    assert a.published_date == "2025-01-20"
    assert result.source_id("https://c.com") == 3
    assert result.source_urls == ["https://a.com", "https://b.com", "https://c.com"]
    with pytest.raises(KeyError):
        result.source_id("https://never-used.com")


def test_page_notes_keep_the_fetch_time() -> None:
    researcher, _, _, _ = make_researcher({"q1": ["https://a.com"]})
    result = researcher.research(plan("q1"))
    fetched_at = result.findings[0].pages[0].fetched_at
    assert fetched_at.endswith("+00:00")          # UTC
    assert result.sources[0].fetched_at == fetched_at
    assert result.created_at.endswith("+00:00")


# --- Source quality (D-031) ----------------------------------------------------------

def test_notes_carry_the_source_rating() -> None:
    researcher, _, _, messages = make_researcher({"q1": ["https://a.com", "https://lowq.com"]})
    result = researcher.research(plan("q1"))
    good, weak = result.findings[0].pages
    assert (good.source_type, good.reliability) == ("reference", "high")
    assert (weak.source_type, weak.reliability) == ("blog", "low")
    assert weak.reliability_reason == "Anonymous SEO page."      # spaces tidied
    assert weak.notes                                            # low pages keep their notes
    assert result.sources[1].reliability == "low"
    assert "   took 2 notes (blog, reliability low): Title of https://lowq.com" in messages


def test_notes_request_asks_for_a_source_rating() -> None:
    researcher, _, llm, _ = make_researcher({"q1": ["https://a.com"]})
    researcher.research(plan("q1"))
    assert "reliability" in NOTES_SYSTEM_INSTRUCTION
    assert list(_LLMNotes.model_fields)[:3] == ["source_type", "reliability", "reliability_reason"]


def test_invalid_rating_value_is_a_failed_note_not_a_crash() -> None:
    class BadRatingLLM(FakeLLM):
        def generate(self, prompt: str, **kwargs: object) -> LLMResponse:
            self.calls.append({"prompt": prompt, **kwargs})
            return self._reply(json.dumps({"source_type": "blog", "reliability": "very good",
                                           "reliability_reason": "", "relevant": True, "notes": ["x"]}))
    researcher = Researcher(llm=BadRatingLLM(), search=FakeSearch({"q1": ["https://a.com"]}),
                            fetcher=FakeFetcher(), max_rounds=1)
    findings = researcher.research(plan("q1")).findings[0]
    assert findings.pages == []
    assert findings.skipped[0].startswith("notes failed for https://a.com")


def test_low_reliability_sources_do_not_count_towards_the_minimum() -> None:
    researcher, _, _, messages = make_researcher(
        {"q1": ["https://lowq1.com", "https://lowq2.com"], "official source": ["https://paper.org"],
         "Question about q1?": ["https://news.com"]},
        pages=2, rounds=3, min_sources=2,
        reflections=[{"missing": "", "enough": True, "next_search_query": "official source"},
                     {"missing": "", "enough": True, "next_search_query": ""}],
    )
    findings = researcher.research(plan("q1")).findings[0]
    # 2 low pages after round 1 = 0 trusted sources -> "enough" overridden.
    assert "   decided: missing only 0 trusted source(s); need 2" in messages
    # After round 2 there is still only 1 trusted source (paper.org), so the
    # agent searches a third time (falling back to the question itself).
    assert findings.queries == ["q1", "official source", "Question about q1?"]
    assert [p.url for p in findings.pages] == [
        "https://lowq1.com", "https://lowq2.com", "https://paper.org", "https://news.com",
    ]
    assert findings.stop_reason == "reached 3 search rounds"


def test_reflection_request_shows_each_sources_rating() -> None:
    researcher, _, llm, _ = make_researcher(
        {"q1": ["https://lowq.com", "https://a.com"]}, rounds=2, reflections=[enough()]
    )
    researcher.research(plan("q1"))
    call = next(c for c in llm.calls if c.get("response_schema") is _LLMReflection)
    assert "(https://lowq.com) - blog, reliability low" in call["prompt"]
    assert "(https://a.com) - reference, high" not in call["prompt"]
    assert "(https://a.com) - reference, reliability high" in call["prompt"]


def test_reflection_is_told_todays_date() -> None:
    # Without the date, the LLM treated 2026 events as "future" claims (C-009).
    from datetime import date
    llm = FakeLLM([enough()])
    researcher = Researcher(llm=llm, search=FakeSearch({"q1": ["https://a.com"]}), fetcher=FakeFetcher(),
                            max_rounds=2, min_sources=1, today=date(2026, 12, 17))
    researcher.research(plan("q1"))
    call = next(c for c in llm.calls if c.get("response_schema") is _LLMReflection)
    assert call["prompt"].startswith("Today's date is 2026-12-17.\n")


def test_rating_rules_guard_against_surface_signals() -> None:
    # C-010: a community repo named "...-official-tracker" was rated "official".
    text = NOTES_SYSTEM_INSTRUCTION
    assert "only calls itself \"official\"" in text
    assert "not evidence of reliability" in text
    assert "same website should get the same rating" in text


def test_same_page_with_different_fragments_is_one_source() -> None:
    # Found testing "What's new in Python 3.14?": #removed and #:~:text=... versions
    # of one docs page counted as 3 sources (and could satisfy the 2-source rule).
    page = "https://docs.python.org/3/whatsnew/3.14.html"
    researcher, fetcher, llm, _ = make_researcher(
        {"q1": [page, f"{page}#removed", f"{page}#:~:text=The%20biggest", "https://b.com"],
         "q2": [f"{page}#summary"]},
        pages=3,
    )
    result = researcher.research(plan("q1", "q2"))
    assert [p.url for p in result.findings[0].pages] == [page, "https://b.com"]
    assert fetcher.fetched == [page, "https://b.com"]       # downloaded once
    assert result.source_urls == [page, "https://b.com"]    # one source, not three
    assert result.findings[1].pages[0].url == page          # reused for q2, no fragment



@pytest.mark.parametrize("at_once", [1, 3])
def test_quota_used_up_stops_llm_and_searches_for_the_rest_of_the_run(at_once: int) -> None:
    from research_agent.llm import LLMQuotaError

    class QuotaLLM(FakeLLM):
        def generate(self, prompt: str, **kwargs: object) -> LLMResponse:
            if "https://b.com" in prompt:
                raise LLMQuotaError("The free Gemini quota is used up for every model.")
            return super().generate(prompt, **kwargs)

    search = FakeSearch({"q1": ["https://a.com", "https://b.com", "https://c.com", "https://e.com"],
                         "q2": ["https://d.com"]})
    fetcher = FakeFetcher()
    messages: list[str] = []
    researcher = Researcher(llm=QuotaLLM(), search=search, fetcher=fetcher, pages_per_question=3,
                            max_rounds=1, progress=messages.append, at_once=at_once)
    result = researcher.research(plan("q1", "q2"))
    first, second = result.findings
    # One at a time, the quota error on b stops before c. Three at a time, a, b and c start
    # together (D-088): c is read if it started before b's error arrived (that depends on
    # timing), but nothing after them is read.
    urls = [p.url for p in first.pages]
    assert urls[0] == "https://a.com" and "https://b.com" not in urls  # notes found so far are kept
    if at_once == 1:
        assert urls == ["https://a.com"]
    assert "https://e.com" not in fetcher.fetched                    # nothing more downloaded
    assert search.queries == ["q1"]                                  # no search wasted on q2
    assert second.stop_reason == "Gemini free quota used up"
    assert any(m.startswith("   stopped: The free Gemini quota") for m in messages)


# --- Full page text for the knowledge base (D-041) ------------------------------------------

def test_pages_used_are_the_pages_that_gave_notes_once_each() -> None:
    researcher, fetcher, llm, _ = make_researcher(
        {"q1": ["https://a.com", "https://useless.com", "https://b.com"], "q2": ["https://a.com#x"]},
        pages=3,
    )
    result = researcher.research(plan("q1", "q2"))
    pages = researcher.pages_used(result)
    assert [p.final_url for p in pages] == ["https://a.com", "https://b.com"]   # not "useless", a.com once
    assert pages[0].text == "Text of https://a.com"


def test_notes_prompt_sends_only_the_start_of_a_long_page() -> None:
    from research_agent.agent.researcher import build_notes_prompt
    page = Page(url="u", final_url="u", kind="html", title="T", text="A" * 50 + "B" * 50,
                published_date=None, language="en", word_count=1, truncated=False)
    prompt = build_notes_prompt("Q?", page, max_notes=8, max_chars=50)
    assert "A" * 50 in prompt and "B" not in prompt


# --- Pages saved by earlier runs are reused, not downloaded again (D-075) ------

def test_a_page_saved_by_an_earlier_run_is_not_downloaded_again(tmp_path) -> None:
    from research_agent.agent.page_store import save_pages
    saved = FakeFetcher().fetch("https://a.com")           # "downloaded" by an earlier run, just now
    save_pages([saved], tmp_path)
    messages: list[str] = []
    fetcher = FakeFetcher()
    researcher = Researcher(llm=FakeLLM(), search=FakeSearch({"q1": ["https://a.com", "https://b.com"]}),
                            fetcher=fetcher, pages_per_question=2, max_rounds=1, min_sources=1,
                            progress=messages.append, page_cache=tmp_path)
    result = researcher.research(plan("q1"))
    assert fetcher.fetched == ["https://b.com"]              # a.com came from the saved copy
    assert [p.url for p in result.findings[0].pages] == ["https://a.com", "https://b.com"]
    assert researcher.pages_from_cache == 1
    assert any("saved copy" in m for m in messages)
    assert researcher.pages_used(result)[0].text == saved.text   # stored in the knowledge base as before


def test_an_old_saved_page_is_downloaded_fresh(tmp_path) -> None:
    from research_agent.agent.page_store import save_pages
    old = FakeFetcher().fetch("https://a.com")
    old.fetched_at = "2020-01-01T00:00:00+00:00"
    save_pages([old], tmp_path)
    fetcher = FakeFetcher()
    researcher = Researcher(llm=FakeLLM(), search=FakeSearch({"q1": ["https://a.com"]}), fetcher=fetcher,
                            pages_per_question=1, max_rounds=1, min_sources=1, page_cache=tmp_path)
    researcher.research(plan("q1"))
    assert fetcher.fetched == ["https://a.com"] and researcher.pages_from_cache == 0


def test_with_a_fake_fetcher_the_real_page_folder_is_not_used() -> None:
    researcher, _, _, _ = make_researcher({"q1": ["https://a.com"]})
    assert researcher.page_cache is None


# --- Pages at the same time (D-088) ---------------------------------------------------------

class SlowFetcher(FakeFetcher):
    """Waits a little per page (longest for the first URLs) and records how many overlap."""

    def __init__(self, delays: dict[str, float]) -> None:
        super().__init__()
        self.delays = delays
        self.active = 0
        self.most_at_once = 0
        self._lock = threading.Lock()

    def fetch(self, url: str) -> Page:
        with self._lock:
            self.active += 1
            self.most_at_once = max(self.most_at_once, self.active)
        time.sleep(self.delays.get(url, 0.0))
        with self._lock:
            self.active -= 1
        return super().fetch(url)


def parallel_researcher(results: dict, fetcher: FakeFetcher, **kwargs):
    messages: list[str] = []
    llm = FakeLLM()
    researcher = Researcher(llm=llm, search=FakeSearch(results), fetcher=fetcher, max_notes_per_page=8,
                            min_sources=1, progress=messages.append, at_once=3, **kwargs)
    return researcher, llm, messages


def test_a_questions_pages_are_read_at_the_same_time() -> None:
    urls = ["https://a.com", "https://b.com", "https://c.com"]
    fetcher = SlowFetcher({url: 0.2 for url in urls})
    researcher, llm, _ = parallel_researcher({"q1": urls}, fetcher, pages_per_question=3, max_rounds=1)
    started = time.monotonic()
    result = researcher.research(plan("q1"))
    assert fetcher.most_at_once == 3                       # all three were downloading together
    assert time.monotonic() - started < 0.5                # 3 x 0.2 s one by one would be 0.6 s
    assert len(result.findings[0].pages) == 3


def test_sources_keep_the_search_order_whatever_finishes_first() -> None:
    urls = ["https://a.com", "https://b.com", "https://c.com"]
    fetcher = SlowFetcher({"https://a.com": 0.3, "https://b.com": 0.1})   # a finishes last
    researcher, _, _ = parallel_researcher({"q1": urls}, fetcher, pages_per_question=3, max_rounds=1)
    result = researcher.research(plan("q1"))
    assert [p.url for p in result.findings[0].pages] == urls
    assert result.source_urls == urls                      # [1] [2] [3] as before


def test_a_failed_page_is_replaced_by_the_next_result() -> None:
    urls = ["https://a.com", "https://broken.com", "https://useless.com", "https://d.com", "https://e.com"]
    fetcher = SlowFetcher({})
    fetcher.broken = {"https://broken.com"}
    researcher, _, _ = parallel_researcher({"q1": urls}, fetcher, pages_per_question=3, max_rounds=1)
    findings = researcher.research(plan("q1")).findings[0]
    # broken.com failed and useless.com wasn't relevant, so d.com and e.com were read next
    assert [p.url for p in findings.pages] == ["https://a.com", "https://d.com", "https://e.com"]


def test_the_budget_stays_exact_when_pages_are_read_at_once() -> None:
    urls = ["https://a.com", "https://b.com", "https://c.com"]
    fetcher = SlowFetcher({})
    researcher, llm, _ = parallel_researcher({"q1": urls}, fetcher, pages_per_question=3, max_rounds=1,
                                             max_llm_calls=2)
    result = researcher.research(plan("q1"))
    assert result.llm_calls_used == 2 == llm.count(_LLMNotes)     # never 3, even all at once
    assert "https://c.com" not in fetcher.fetched
    assert "LLM budget used up before reading more pages" in result.findings[0].skipped


def test_two_results_that_redirect_to_one_page_count_once() -> None:
    class RedirectFetcher(SlowFetcher):
        def fetch(self, url: str) -> Page:
            page = super().fetch(url)
            if url == "https://old.com":
                page.final_url = "https://a.com"           # old.com redirects to a.com
            return page

    fetcher = RedirectFetcher({})
    researcher, _, _ = parallel_researcher(
        {"q1": ["https://a.com", "https://old.com", "https://b.com", "https://c.com"]},
        fetcher, pages_per_question=3, max_rounds=1)
    findings = researcher.research(plan("q1")).findings[0]
    assert [p.url for p in findings.pages] == ["https://a.com", "https://b.com", "https://c.com"]
