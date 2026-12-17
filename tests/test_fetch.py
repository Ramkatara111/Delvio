"""Tests for research_agent.tools.fetch.

The network is faked (FakeSession), but trafilatura really runs on our sample
HTML, so text extraction is tested for real, offline. The `live` tests fetch
real pages and are skipped unless you run `pytest -m live`.
"""
import pytest
import requests

from research_agent.tools.fetch import FetchError, PageFetcher

ARTICLE_HTML = """<html><head><title>DeepSeek explained | TechSite</title>
<meta property="article:published_time" content="2025-02-01"></head>
<body>
<nav>Home | News | Login | Subscribe</nav>
<div class="ad">BUY NOW - LIMITED OFFER</div>
<article><h1>DeepSeek explained</h1>
<p>DeepSeek is a Chinese AI company founded in 2023 by Liang Wenfeng. It is known for
releasing open-weight large language models that anyone can download and run.</p>
<p>Its R1 reasoning model was released in January 2025 and attracted wide attention
because of its low reported training cost compared with other frontier models.</p>
</article>
<footer>Copyright 2025 TechSite. Privacy policy. Cookie settings.</footer>
<script>trackVisitor();</script>
</body></html>"""


class FakeResponse:
    """Pretends to be a requests.Response."""

    def __init__(self, body: bytes, status: int = 200,
                 content_type: str = "text/html; charset=utf-8", url: str = "") -> None:
        self.body = body
        self.status_code = status
        self.headers = {"Content-Type": content_type} if content_type else {}
        self.url = url

    def iter_content(self, chunk_size: int) -> list[bytes]:
        return [self.body[i:i + chunk_size] for i in range(0, len(self.body), chunk_size)]

    # Lets the response be used in a `with` block, like the real one.
    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        pass


class FakeSession:
    """Pretends to be requests.Session: returns or raises one scripted result."""

    def __init__(self, result: object) -> None:
        self.result = result
        self.calls: list[tuple[str, dict]] = []

    def get(self, url: str, **kwargs: object) -> FakeResponse:
        self.calls.append((url, kwargs))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def fetcher_for(result: object, **settings: object) -> PageFetcher:
    return PageFetcher(session=FakeSession(result), **settings)


# --- Successful extraction ----------------------------------------------------

def test_extracts_article_and_drops_clutter() -> None:
    page = fetcher_for(FakeResponse(ARTICLE_HTML.encode())).fetch("https://techsite.com/deepseek")
    assert "Liang Wenfeng" in page.text
    assert "R1 reasoning model" in page.text
    for clutter in ("BUY NOW", "Subscribe", "Cookie settings", "trackVisitor"):
        assert clutter not in page.text
    assert page.title == "DeepSeek explained"
    assert page.published_date == "2025-02-01"
    assert page.word_count >= 30
    assert page.truncated is False


def test_final_url_after_redirect_is_kept() -> None:
    response = FakeResponse(ARTICLE_HTML.encode(), url="https://techsite.com/new-address")
    page = fetcher_for(response).fetch("https://techsite.com/old-address")
    assert page.url == "https://techsite.com/old-address"
    assert page.final_url == "https://techsite.com/new-address"


def test_long_text_is_truncated() -> None:
    page = fetcher_for(FakeResponse(ARTICLE_HTML.encode()), max_chars=100).fetch("https://a.com")
    assert len(page.text) == 100
    assert page.truncated is True


def test_sends_timeout_and_streams() -> None:
    session = FakeSession(FakeResponse(ARTICLE_HTML.encode()))
    PageFetcher(session=session, timeout_seconds=7).fetch("  https://a.com  ")
    url, options = session.calls[0]
    assert url == "https://a.com"  # spaces removed
    assert options == {"timeout": 7, "stream": True}


# --- Problems ------------------------------------------------------------------

@pytest.mark.parametrize("bad_url", ["", "ftp://a.com/file", "www.a.com", "javascript:alert(1)"])
def test_rejects_non_web_addresses(bad_url: str) -> None:
    session = FakeSession(FakeResponse(b""))
    with pytest.raises(FetchError, match="Not a web address"):
        PageFetcher(session=session).fetch(bad_url)
    assert session.calls == []  # never tried to download


@pytest.mark.parametrize("status,message", [
    (403, "blocks automated access"),
    (429, "blocks automated access"),
    (404, "not found"),
    (500, "returned an error"),
])
def test_http_errors_become_clear_messages(status: int, message: str) -> None:
    with pytest.raises(FetchError, match=message):
        fetcher_for(FakeResponse(b"", status=status)).fetch("https://a.com")


def test_pdf_is_rejected_for_now() -> None:
    with pytest.raises(FetchError, match="application/pdf"):
        fetcher_for(FakeResponse(b"%PDF-1.7", content_type="application/pdf")).fetch("https://a.com/x.pdf")


def test_huge_page_is_stopped() -> None:
    with pytest.raises(FetchError, match="larger than"):
        fetcher_for(FakeResponse(b"x" * 3_000_000), max_bytes=1_000_000).fetch("https://a.com")


def test_page_without_article_text_is_rejected() -> None:
    html = b"<html><body><nav>Home | Login</nav><footer>(c) 2025</footer></body></html>"
    with pytest.raises(FetchError, match="No readable article text"):
        fetcher_for(FakeResponse(html)).fetch("https://a.com")


def test_missing_content_type_is_still_tried() -> None:
    page = fetcher_for(FakeResponse(ARTICLE_HTML.encode(), content_type="")).fetch("https://a.com")
    assert "Liang Wenfeng" in page.text


@pytest.mark.parametrize("error,message", [
    (requests.Timeout(), "Timed out"),
    (requests.ConnectionError(), "Could not download"),
    (requests.TooManyRedirects(), "Could not download"),
])
def test_network_errors_become_fetch_errors(error: Exception, message: str) -> None:
    with pytest.raises(FetchError, match=message):
        fetcher_for(error).fetch("https://a.com")


# --- Live --------------------------------------------------------------------------

@pytest.mark.live
def test_live_fetch_wikipedia() -> None:
    """Downloads a real page (no API key or credits needed). Run: pytest -m live"""
    page = PageFetcher().fetch("https://en.wikipedia.org/wiki/DeepSeek")
    assert "DeepSeek" in page.title
    assert page.word_count > 300
    assert "Liang Wenfeng" in page.text
