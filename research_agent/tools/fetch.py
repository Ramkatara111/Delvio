"""Page fetcher tool: download a web page or PDF and keep only its readable text.

A web page's HTML is mostly clutter for our purpose: menus, ads, cookie
banners, scripts, footers. The agent only needs the article itself. We:

1. download the file with `requests` (with a timeout and a size limit), then
2. extract the text:
   - HTML pages -> `trafilatura`, which finds the main article text plus the
     title and publish date (D-024);
   - PDF files  -> `pypdf`, which reads the text of each page (D-025).
     Research papers (e.g. DeepSeek's own R1 paper) are often PDFs.
3. detect the language with `py3langid` and skip pages that are not in an
   allowed language (English only for now, D-026).

    from research_agent.tools.fetch import PageFetcher
    page = PageFetcher().fetch("https://en.wikipedia.org/wiki/DeepSeek")
    print(page.kind, page.title, page.word_count)
    print(page.text[:500])
"""
import io
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urldefrag

import py3langid
import requests
import trafilatura
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from research_agent import config

logger = logging.getLogger(__name__)

_HTML_TYPES = ("text/html", "application/xhtml+xml")
_PDF_TYPE = "application/pdf"
# Some servers do not say what they send. We then look at the first bytes:
# every PDF file starts with "%PDF".
_UNKNOWN_TYPES = ("", "application/octet-stream", "binary/octet-stream")

# "Are you a robot?" pages (C-011). Some sites answer automated downloads with
# one of these instead of the article. They are valid HTML with some text, so
# without this check they would cost an LLM call to learn they are useless.
# Titles that are always a bot check (compared in lowercase, exactly):
_BOT_CHECK_TITLES = (
    "client challenge",
    "just a moment...",
    "just a moment",
    "attention required! | cloudflare",
    "attention required!",   # trafilatura cuts the " | Cloudflare" site name off titles
    "access denied",
    "robot check",
    "are you a robot?",
    "security check",
    "ddos-guard",
    "please wait...",
)
# Phrases that mark a bot check - but only on SHORT pages (see config):
_BOT_CHECK_PHRASES = (
    "verify you are human",
    "verify that you are human",
    "verifying you are human",
    "are you a robot",
    "checking your browser",
    "enable javascript and cookies to continue",
    "complete the security check",
    "unusual traffic from your computer",
    "press & hold to confirm you are",
    "captcha",
)


class FetchError(RuntimeError):
    """Raised when a page cannot be downloaded or has no readable text."""


@dataclass
class Page:
    """The readable content of one web page or PDF."""

    url: str                    # the address we asked for
    final_url: str              # the address after redirects (use this to cite)
    kind: str                   # "html" or "pdf"
    title: str
    text: str                   # the main text only
    published_date: str | None  # e.g. "2025-02-01", if found (treat as a hint)
    language: str               # detected language code, e.g. "en"
    word_count: int
    truncated: bool             # True if text was cut to FETCH_MAX_CHARS (100,000)
    # When we downloaded it (UTC, ISO 8601). Web pages change, so a citation
    # should say when the page was read, like "accessed on" in a bibliography.
    fetched_at: str = field(default_factory=lambda: now_utc_iso())


class PageFetcher:
    """Downloads pages/PDFs and extracts their main text.

    `session` can be replaced by a fake in tests (dependency injection).
    """

    def __init__(
        self,
        timeout_seconds: float = config.FETCH_TIMEOUT_SECONDS,
        max_bytes: int = config.FETCH_MAX_BYTES,
        max_pdf_bytes: int = config.FETCH_MAX_PDF_BYTES,
        max_chars: int = config.FETCH_MAX_CHARS,
        min_words: int = config.FETCH_MIN_WORDS,
        bot_check_max_words: int = config.FETCH_BOT_CHECK_MAX_WORDS,
        allowed_languages: tuple[str, ...] | None = config.FETCH_ALLOWED_LANGUAGES,
        session: Any = None,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_bytes = max_bytes
        self.max_pdf_bytes = max_pdf_bytes
        self.max_chars = max_chars
        self.min_words = min_words
        self.bot_check_max_words = bot_check_max_words
        self.allowed_languages = allowed_languages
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
                unsupported file type, too big, or no readable text found.
        """
        start = time.time()
        try:
            page = self._fetch(page_address(url))
        except FetchError as error:
            logger.info("fetch failed after %.1fs: %s", time.time() - start, error)
            raise
        logger.debug(
            "fetched %s: %s, %d words, language=%s, truncated=%s, %.1fs%s",
            page.final_url, page.kind, page.word_count, page.language, page.truncated,
            time.time() - start, "" if page.final_url == page.url else f" (redirected from {page.url})",
        )
        return page

    def _fetch(self, url: str) -> Page:
        """Download and extract one page (see `fetch`)."""
        if not url.startswith(("http://", "https://")):
            raise FetchError(f"Not a web address: {url!r}")

        body, final_url, kind = self._download(url)
        if kind == "pdf":
            title, text, date = self._extract_pdf(body, final_url)
        else:
            title, text, date = self._extract_html(body, final_url)
        return self._make_page(url, final_url, kind, title, text, date)

    # --- Step 1: download --------------------------------------------------------

    def _download(self, url: str) -> tuple[bytes, str, str]:
        """Download the file. Returns (raw bytes, final URL, "html" or "pdf")."""
        try:
            # stream=True: read the file in pieces so we can stop if it is huge.
            with self._session.get(url, timeout=self.timeout_seconds, stream=True) as response:
                self._check_status(response, url)

                content_type = response.headers.get("Content-Type", "")
                content_type = content_type.split(";")[0].strip().lower()
                if content_type.startswith(_HTML_TYPES):
                    kind, limit = "html", self.max_bytes
                elif content_type == _PDF_TYPE:
                    kind, limit = "pdf", self.max_pdf_bytes
                elif content_type in _UNKNOWN_TYPES:
                    kind, limit = "unknown", self.max_pdf_bytes
                else:
                    raise FetchError(f"Unsupported file type ({content_type}): {url}")

                body = self._read_limited(response, limit, url)
                final_url = page_address(response.url or url)
        except requests.Timeout as error:
            raise FetchError(f"Timed out after {self.timeout_seconds:.0f}s: {url}") from error
        except requests.RequestException as error:
            raise FetchError(f"Could not download {url} ({type(error).__name__})") from error

        if kind == "unknown":
            kind = "pdf" if body.startswith(b"%PDF") else "html"
        return body, final_url, kind

    @staticmethod
    def _read_limited(response: Any, limit: int, url: str) -> bytes:
        """Read the response body, stopping with an error past `limit` bytes."""
        chunks: list[bytes] = []
        size = 0
        for chunk in response.iter_content(chunk_size=64_000):
            size += len(chunk)
            if size > limit:
                raise FetchError(f"File is larger than {limit // 1_000_000} MB: {url}")
            chunks.append(chunk)
        return b"".join(chunks)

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

    # --- Step 2a: HTML -----------------------------------------------------------

    @staticmethod
    def _extract_html(html: bytes, url: str) -> tuple[str, str, str | None]:
        """Use trafilatura to pull out the main text, title and date."""
        document = trafilatura.bare_extraction(
            html,
            url=url,
            with_metadata=True,      # also find title and publish date
            include_comments=False,  # reader comments are not reliable sources
            include_tables=True,     # tables often hold facts (dates, numbers)
        )
        text = (getattr(document, "text", None) or "").strip()
        title = (getattr(document, "title", None) or "").strip()
        return title, text, getattr(document, "date", None)

    # --- Step 2b: PDF ------------------------------------------------------------

    def _extract_pdf(self, data: bytes, url: str) -> tuple[str, str, str | None]:
        """Use pypdf to read the text of a PDF, page by page."""
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted and not reader.decrypt(""):
                raise FetchError(f"PDF is password-protected: {url}")

            page_texts: list[str] = []
            total_chars = 0
            for pdf_page in reader.pages:
                # Stop early once we have more than we will keep: a long
                # paper can have 80+ pages and we only keep max_chars.
                if total_chars > self.max_chars:
                    break
                page_text = pdf_page.extract_text() or ""
                page_texts.append(page_text)
                total_chars += len(page_text)
            metadata = reader.metadata
        except PdfReadError as error:
            raise FetchError(f"Could not read PDF ({error}): {url}") from error

        text = _clean_pdf_text("\n".join(page_texts))
        return _pdf_title(metadata, text), text, _pdf_date(metadata)

    # --- Step 3: checks shared by HTML and PDF -------------------------------------

    def _make_page(
        self, url: str, final_url: str, kind: str, title: str, text: str, date: str | None
    ) -> Page:
        """Check for bot-check pages, language and amount of text; build the Page."""
        if is_bot_check_page(title, text, self.bot_check_max_words):
            raise FetchError(f"Bot-check page ('{title[:40]}'), the site wants a human visitor: {url}")

        # Language first: Chinese and Japanese do not put spaces between
        # words, so a long Chinese page would look like "too few words" and
        # be rejected for the wrong reason. Below ~100 characters there is
        # too little text to judge the language, so the word check decides.
        language = detect_language(text) if len(text) >= 100 else "unknown"
        if (
            language != "unknown"
            and self.allowed_languages is not None
            and language not in self.allowed_languages
        ):
            raise FetchError(
                f"Page is in language '{language}', skipped "
                f"(allowed: {', '.join(self.allowed_languages)}): {url}"
            )

        word_count = len(text.split())
        if word_count < self.min_words:
            hint = " (it may be a scanned image without a text layer)" if kind == "pdf" else ""
            raise FetchError(f"No readable text found ({word_count} words){hint}: {url}")

        truncated = len(text) > self.max_chars
        if truncated:
            text = text[: self.max_chars]
            word_count = len(text.split())

        return Page(
            url=url,
            final_url=final_url,
            kind=kind,
            title=title or final_url,
            text=text,
            published_date=date,
            language=language,
            word_count=word_count,
            truncated=truncated,
        )


def page_address(url: str) -> str:
    """The URL without its "#fragment", which only points to a spot in a page.

    "https://docs.python.org/3/whatsnew/3.14.html#removed" and the same URL
    without "#removed" are the same page, so they must count as ONE source
    (found while testing on 3 topics). The fragment is never sent to the
    server anyway.
    """
    return urldefrag(url.strip()).url


def is_bot_check_page(title: str, text: str, max_words: int = config.FETCH_BOT_CHECK_MAX_WORDS) -> bool:
    """True if the page looks like an "are you a robot?" page, not content.

    A known bot-check title is enough. A robot-check phrase only counts on a
    short page, so an article that discusses CAPTCHAs is not rejected.
    """
    if (title or "").strip().lower() in _BOT_CHECK_TITLES:
        return True
    if len(text.split()) >= max_words:
        return False
    lowered = text.lower()
    return any(phrase in lowered for phrase in _BOT_CHECK_PHRASES)


def now_utc_iso() -> str:
    """The current time in UTC as ISO 8601, e.g. "2026-12-17T10:42:05+00:00"."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --- Language detection ----------------------------------------------------------

def detect_language(text: str) -> str:
    """Return the ISO 639-1 code of the text's main language, e.g. "en".

    py3langid compares the text's letter patterns with patterns learned from
    ~100 languages. Looking at the first few thousand characters is enough
    and keeps it fast. A few foreign words (like a Chinese company name in an
    English article) do not change the result.
    """
    sample = text[: config.FETCH_LANGUAGE_SAMPLE_CHARS]
    language, _score = py3langid.classify(sample)
    return language


# --- PDF helper functions ----------------------------------------------------------

def _clean_pdf_text(text: str) -> str:
    """Tidy text extracted from a PDF.

    PDFs store lines, not paragraphs, so words get split at line ends:
    "intelli-\\ngence" -> "intelligence". We only join when both sides are
    lowercase letters, which covers most hyphenated line breaks (a rare real
    hyphen at a line end, like "chain-of-\\nthought", gets joined too).
    """
    text = re.sub(r"([a-z])-\n([a-z])", r"\1\2", text)
    text = re.sub(r"[ \t]+", " ", text)        # repeated spaces -> one space
    text = re.sub(r"\n{3,}", "\n\n", text)     # many blank lines -> one
    return text.strip()


def _pdf_title(metadata: Any, text: str) -> str:
    """The PDF's title from its metadata, else its first line of text."""
    title = str((metadata or {}).get("/Title") or "").strip()
    # Metadata titles are often junk left by the program that made the PDF.
    if title and not title.lower().startswith(("untitled", "microsoft word")):
        return title
    first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
    return first_line[:200]


def _pdf_date(metadata: Any) -> str | None:
    """Creation date from PDF metadata ("D:20250122..." -> "2025-01-22")."""
    raw = str((metadata or {}).get("/CreationDate") or "")
    match = re.match(r"D:(\d{4})(\d{2})(\d{2})", raw)
    return f"{match[1]}-{match[2]}-{match[3]}" if match else None
