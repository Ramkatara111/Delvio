"""Page fetcher tool: download a web page and keep only its readable text.

A web page's HTML is mostly clutter for our purpose: menus, ads, cookie
banners, scripts, footers. The agent only needs the article itself. We:

1. download the HTML with `requests` (with a timeout and a size limit), then
2. hand it to `trafilatura`, a library built to find the main text of a page
   and its title / publish date (decision D-024).

    from research_agent.tools.fetch import PageFetcher
    page = PageFetcher().fetch("https://en.wikipedia.org/wiki/DeepSeek")
    print(page.title, page.word_count)
    print(page.text[:500])
"""
from dataclasses import dataclass
from typing import Any

import requests
import trafilatura

from research_agent import config

# Content types we can extract text from. PDFs and other files are not
# supported yet (see PLAN.md, Phase 1 "Handle failures").
_HTML_TYPES = ("text/html", "application/xhtml+xml")


class FetchError(RuntimeError):
    """Raised when a page cannot be downloaded or has no readable text."""


@dataclass
class Page:
    """The readable content of one web page."""

    url: str                    # the address we asked for
    final_url: str              # the address after redirects (use this to cite)
    title: str
    text: str                   # the main article text only
    published_date: str | None  # e.g. "2025-02-01", if the page states one
    word_count: int
    truncated: bool             # True if text was cut to FETCH_MAX_CHARS


class PageFetcher:
    """Downloads pages and extracts their main text.

    `session` can be replaced by a fake in tests (dependency injection).
    """

    def __init__(
        self,
        timeout_seconds: float = config.FETCH_TIMEOUT_SECONDS,
        max_bytes: int = config.FETCH_MAX_BYTES,
        max_chars: int = config.FETCH_MAX_CHARS,
        min_words: int = config.FETCH_MIN_WORDS,
        session: Any = None,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_bytes = max_bytes
        self.max_chars = max_chars
        self.min_words = min_words
        if session is None:
            # A Session reuses connections, which is faster when fetching
            # several pages from the same site.
            session = requests.Session()
            session.headers["User-Agent"] = config.FETCH_USER_AGENT
        self._session = session

    def fetch(self, url: str) -> Page:
        """Download `url` and return its readable text as a Page.

        Raises:
            FetchError: bad URL, network problem, blocked/missing page,
                not an HTML page, too big, or no readable text found.
        """
        url = url.strip()
        if not url.startswith(("http://", "https://")):
            raise FetchError(f"Not a web address: {url!r}")

        html, final_url = self._download(url)
        return self._extract(html, url, final_url)

    def _download(self, url: str) -> tuple[bytes, str]:
        """Download the page's HTML. Returns (raw bytes, final URL)."""
        try:
            # stream=True: read the page in pieces so we can stop if it is huge.
            with self._session.get(url, timeout=self.timeout_seconds, stream=True) as response:
                self._check_status(response, url)

                content_type = response.headers.get("Content-Type", "").lower()
                if content_type and not content_type.startswith(_HTML_TYPES):
                    raise FetchError(
                        f"Not an HTML page ({content_type.split(';')[0]}): {url}"
                    )

                chunks: list[bytes] = []
                size = 0
                for chunk in response.iter_content(chunk_size=64_000):
                    size += len(chunk)
                    if size > self.max_bytes:
                        raise FetchError(
                            f"Page is larger than {self.max_bytes // 1_000_000} MB: {url}"
                        )
                    chunks.append(chunk)
                return b"".join(chunks), response.url or url
        except requests.Timeout as error:
            raise FetchError(f"Timed out after {self.timeout_seconds:.0f}s: {url}") from error
        except requests.RequestException as error:
            raise FetchError(f"Could not download {url} ({type(error).__name__})") from error

    @staticmethod
    def _check_status(response: Any, url: str) -> None:
        """Turn HTTP error codes into clear FetchErrors."""
        code = response.status_code
        if code < 400:
            return
        if code in (401, 403, 429):
            reason = "the site blocks automated access"
        elif code in (404, 410):
            reason = "page not found"
        else:
            reason = "the site returned an error"
        raise FetchError(f"HTTP {code}, {reason}: {url}")

    def _extract(self, html: bytes, url: str, final_url: str) -> Page:
        """Use trafilatura to pull out the main text, title and date."""
        document = trafilatura.bare_extraction(
            html,
            url=final_url,
            with_metadata=True,     # also find title and publish date
            include_comments=False,  # reader comments are not reliable sources
            include_tables=True,     # tables often hold facts (dates, numbers)
        )
        text = (getattr(document, "text", None) or "").strip()
        word_count = len(text.split())
        if word_count < self.min_words:
            raise FetchError(f"No readable article text found ({word_count} words): {url}")

        truncated = len(text) > self.max_chars
        if truncated:
            text = text[: self.max_chars]
            word_count = len(text.split())

        return Page(
            url=url,
            final_url=final_url,
            title=(getattr(document, "title", None) or final_url).strip(),
            text=text,
            published_date=getattr(document, "date", None),
            word_count=word_count,
            truncated=truncated,
        )
