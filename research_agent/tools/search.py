"""Web search tool: turn a query into a short list of search results.

The agent uses this to "Google" each research sub-question. It returns only
titles, links and short snippets; reading the full pages is the job of the
page fetcher (next task).

    from research_agent.tools.search import WebSearch
    results = WebSearch().search("DeepSeek R1 training cost")
    for r in results:
        print(r.title, r.url)
"""
import logging
import time
from dataclasses import dataclass
from typing import Any, Callable

import requests  # used by the Tavily library for its network calls
from tavily import TavilyClient
from tavily import errors as tavily_errors

from research_agent import config
from research_agent.usage import SEARCH, UsageLedger

logger = logging.getLogger(__name__)


class SearchError(RuntimeError):
    """Raised when a search cannot be completed."""


class SearchSetupError(SearchError):
    """Every search will fail until the user fixes something (wrong key, monthly
    limit used up), so research stops instead of trying every query (Phase 8)."""


@dataclass
class SearchResult:
    """One search hit."""

    title: str
    url: str
    snippet: str   # a short piece of the page's text chosen by the search engine
    score: float   # Tavily's relevance score, 0 to 1 (higher = more relevant)


# Errors that are probably temporary: worth one more try.
_RETRYABLE_ERRORS = (tavily_errors.TimeoutError, requests.ConnectionError, requests.Timeout)


class WebSearch:
    """Searches the web with Tavily.

    `client` and `sleep` can be replaced by fakes in tests (dependency
    injection, same idea as LLMClient).
    """

    def __init__(
        self,
        max_results: int = config.SEARCH_MAX_RESULTS,
        depth: str = config.SEARCH_DEPTH,
        timeout_seconds: float = config.SEARCH_TIMEOUT_SECONDS,
        attempts: int = config.SEARCH_ATTEMPTS,
        retry_delay: float = config.SEARCH_RETRY_DELAY,
        client: Any = None,
        sleep: Callable[[float], None] = time.sleep,
        usage: UsageLedger | None = None,
    ) -> None:
        self.max_results = max_results
        self.depth = depth
        self.timeout_seconds = timeout_seconds
        self.attempts = attempts
        self.retry_delay = retry_delay
        self._sleep = sleep
        # Every real search costs 1 free credit: record it (D-074). Fakes record nothing.
        self._usage = usage if usage is not None or client is not None else UsageLedger()
        self._client = client or TavilyClient(api_key=config.get_api_key("TAVILY_API_KEY"))

    def search(self, query: str) -> list[SearchResult]:
        """Search the web for `query` and return the results, best first.

        Results without a URL are dropped, and the same URL never appears
        twice. Returns an empty list if nothing was found.

        Raises:
            SearchError: bad key, monthly limit used up, bad query, or the
                service could not be reached after retrying.
        """
        query = query.strip()
        if not query:
            raise SearchError("Search query is empty.")

        start = time.time()
        try:
            raw = self._call_tavily(query)
        except SearchError as error:
            logger.warning("search %r failed: %s", query, error)
            raise
        if self._usage:
            self._usage.record(SEARCH, query=query)
        results = self._parse_results(raw)
        logger.debug("search %r: %d results in %.1fs", query, len(results), time.time() - start)
        for result in results:
            logger.debug("   %.2f %s", result.score, result.url)
        return results

    def _call_tavily(self, query: str) -> dict:
        """Call Tavily, retrying once on temporary network problems."""
        for attempt in range(1, self.attempts + 1):
            try:
                return self._client.search(
                    query=query,
                    max_results=self.max_results,
                    search_depth=self.depth,
                    timeout=self.timeout_seconds,
                )
            except tavily_errors.InvalidAPIKeyError as error:
                raise SearchSetupError(
                    "Tavily rejected the API key. Check TAVILY_API_KEY in .env "
                    "(a free key comes from https://app.tavily.com)."
                ) from error
            except tavily_errors.UsageLimitExceededError as error:
                raise SearchSetupError(
                    "Tavily's free monthly search limit is used up. "
                    "Wait for next month's credits or check your Tavily dashboard."
                ) from error
            except (tavily_errors.BadRequestError, tavily_errors.ForbiddenError) as error:
                raise SearchError(f"Tavily refused the search: {error}") from error
            except _RETRYABLE_ERRORS as error:
                if attempt == self.attempts:
                    raise SearchError(
                        f"Could not reach Tavily after {self.attempts} tries "
                        f"({type(error).__name__}). Check your internet connection."
                    ) from error
                self._sleep(self.retry_delay)
        raise AssertionError("unreachable")  # the loop always returns or raises

    @staticmethod
    def _parse_results(raw: dict) -> list[SearchResult]:
        """Turn Tavily's JSON-like dict into clean SearchResult objects."""
        results: list[SearchResult] = []
        seen_urls: set[str] = set()
        for item in raw.get("results", []):
            url = (item.get("url") or "").strip()
            if not url or url in seen_urls:
                continue  # skip broken or duplicate results
            seen_urls.add(url)
            results.append(
                SearchResult(
                    title=(item.get("title") or url).strip(),
                    url=url,
                    snippet=(item.get("content") or "").strip(),
                    score=float(item.get("score") or 0.0),
                )
            )
        results.sort(key=lambda r: r.score, reverse=True)
        return results
