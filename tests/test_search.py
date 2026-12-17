"""Tests for research_agent.tools.search.

Offline tests use a fake Tavily. The `live` test uses 1 real search credit
and is skipped unless you run `pytest -m live`.
"""
import pytest
import requests
from tavily import errors as tavily_errors

from research_agent.tools.search import SearchError, SearchResult, WebSearch


class FakeTavily:
    """Pretends to be TavilyClient: returns/raises scripted results in order."""

    def __init__(self, script: list) -> None:
        self.script = list(script)
        self.calls: list[dict] = []

    def search(self, **kwargs: object) -> dict:
        self.calls.append(kwargs)
        result = self.script.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def make_search(script: list) -> tuple[WebSearch, FakeTavily, list[float]]:
    fake = FakeTavily(script)
    sleeps: list[float] = []
    return WebSearch(max_results=5, client=fake, sleep=sleeps.append), fake, sleeps


def hit(url: str, score: float = 0.5, title: str = "A title", content: str = "Some text") -> dict:
    """One fake Tavily result in Tavily's own format."""
    return {"url": url, "score": score, "title": title, "content": content}


def test_results_are_parsed_and_sorted_best_first() -> None:
    search, fake, _ = make_search([{"results": [
        hit("https://b.com", score=0.4, title="B"),
        hit("https://a.com", score=0.9, title="A", content="  DeepSeek is an AI lab.  "),
    ]}])
    results = search.search("DeepSeek")
    assert [r.url for r in results] == ["https://a.com", "https://b.com"]
    assert results[0] == SearchResult("A", "https://a.com", "DeepSeek is an AI lab.", 0.9)


def test_settings_are_sent_to_tavily() -> None:
    search, fake, _ = make_search([{"results": []}])
    search.search("  DeepSeek founder  ")
    sent = fake.calls[0]
    assert sent["query"] == "DeepSeek founder"  # extra spaces removed
    assert sent["max_results"] == 5
    assert sent["search_depth"] == "basic"


def test_duplicates_and_results_without_url_are_dropped() -> None:
    search, _, _ = make_search([{"results": [
        hit("https://a.com"), hit("https://a.com"), hit(""), {"title": "no url"},
    ]}])
    assert [r.url for r in search.search("x")] == ["https://a.com"]


def test_missing_title_falls_back_to_url() -> None:
    search, _, _ = make_search([{"results": [{"url": "https://a.com", "title": None}]}])
    result = search.search("x")[0]
    assert result.title == "https://a.com"
    assert (result.snippet, result.score) == ("", 0.0)


def test_no_results_gives_empty_list() -> None:
    search, _, _ = make_search([{"results": []}])
    assert search.search("zzzz nothing") == []


def test_empty_query_is_rejected_without_calling_tavily() -> None:
    search, fake, _ = make_search([])
    with pytest.raises(SearchError, match="empty"):
        search.search("   ")
    assert fake.calls == []


@pytest.mark.parametrize("error", [
    tavily_errors.TimeoutError(30),
    requests.ConnectionError("no internet"),
])
def test_temporary_network_problem_is_retried_once(error: Exception) -> None:
    search, fake, sleeps = make_search([error, {"results": [hit("https://a.com")]}])
    assert len(search.search("x")) == 1
    assert len(fake.calls) == 2
    assert sleeps == [2.0]


def test_gives_up_after_retry_with_clear_message() -> None:
    search, fake, _ = make_search([requests.ConnectionError(), requests.ConnectionError()])
    with pytest.raises(SearchError, match="internet connection"):
        search.search("x")
    assert len(fake.calls) == 2


@pytest.mark.parametrize("error,message", [
    (tavily_errors.InvalidAPIKeyError("bad"), "TAVILY_API_KEY"),
    (tavily_errors.UsageLimitExceededError("limit"), "monthly search limit"),
    (tavily_errors.BadRequestError("bad query"), "refused"),
])
def test_permanent_errors_stop_immediately(error: Exception, message: str) -> None:
    search, fake, sleeps = make_search([error, {"results": []}])
    with pytest.raises(SearchError, match=message):
        search.search("x")
    assert len(fake.calls) == 1  # no retry
    assert sleeps == []


@pytest.mark.live
def test_live_search_finds_deepseek() -> None:
    """Real Tavily search (uses 1 free credit). Run: pytest -m live"""
    results = WebSearch(max_results=3).search("DeepSeek AI company")
    assert 1 <= len(results) <= 3
    assert all(r.url.startswith("http") for r in results)
    assert any("deepseek" in (r.title + r.snippet).lower() for r in results)
