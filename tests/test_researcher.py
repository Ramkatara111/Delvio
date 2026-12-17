"""Tests for research_agent.agent.researcher.

All three tools (search, fetch, LLM) are replaced by fakes, so these tests
check the loop's logic offline, instantly and without using any quota.
"""
import json

import pytest

from research_agent.agent.planner import ResearchPlan, SubQuestion
from research_agent.agent.researcher import (
    NOTES_SYSTEM_INSTRUCTION,
    Researcher,
    _LLMNotes,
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
    'llm-error' raises LLMError, 'bad-json' returns broken JSON."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def generate(self, prompt: str, **kwargs: object) -> LLMResponse:
        self.calls.append({"prompt": prompt, **kwargs})
        url = prompt.split("Source URL: ")[1].split("\n")[0]
        if "llm-error" in url:
            raise LLMError("All models failed.")
        if "bad-json" in url:
            text = "not json"
        elif "useless" in url:
            text = json.dumps({"relevant": False, "notes": []})
        else:
            text = json.dumps({"relevant": True, "notes": [f"Fact A from {url}.", f"  Fact   B from {url}. "]})
        return LLMResponse(text=text, model="fake", prompt_tokens=0, reply_tokens=0,
                           seconds=0.0, attempts=1, failures=[])


def plan(*queries: str) -> ResearchPlan:
    return ResearchPlan(
        topic="DeepSeek",
        sub_questions=[SubQuestion(question=f"Question about {q}?", search_query=q) for q in queries],
    )


def make_researcher(results: dict, broken: set[str] | None = None, pages: int = 2):
    messages: list[str] = []
    fetcher = FakeFetcher(broken)
    llm = FakeLLM()
    researcher = Researcher(
        llm=llm, search=FakeSearch(results), fetcher=fetcher,
        pages_per_question=pages, max_notes_per_page=8, progress=messages.append,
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
