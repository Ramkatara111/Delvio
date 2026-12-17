"""Tests for research_agent.tools.fetch.

The network is faked (FakeSession), but trafilatura really runs on our sample
HTML, so text extraction is tested for real, offline. The `live` tests fetch
real pages and are skipped unless you run `pytest -m live`.
"""
import io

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
    assert page.fetched_at.endswith("+00:00")  # stamped when downloaded, in UTC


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


@pytest.mark.parametrize("content_type", ["image/png", "application/zip", "video/mp4"])
def test_unsupported_file_types_are_rejected(content_type: str) -> None:
    with pytest.raises(FetchError, match="Unsupported file type"):
        fetcher_for(FakeResponse(b"...", content_type=content_type)).fetch("https://a.com/file")


def test_huge_page_is_stopped() -> None:
    with pytest.raises(FetchError, match="larger than"):
        fetcher_for(FakeResponse(b"x" * 3_000_000), max_bytes=1_000_000).fetch("https://a.com")


def test_page_without_article_text_is_rejected() -> None:
    html = b"<html><body><nav>Home | Login</nav><footer>(c) 2025</footer></body></html>"
    with pytest.raises(FetchError, match="No readable text"):
        fetcher_for(FakeResponse(html)).fetch("https://a.com")


def test_html_page_kind() -> None:
    page = fetcher_for(FakeResponse(ARTICLE_HTML.encode())).fetch("https://a.com")
    assert page.kind == "html"


# --- Languages (English only, D-026) -------------------------------------------------

def article(paragraphs: list[str], lang: str) -> bytes:
    """A small HTML article page in the given language."""
    body = "".join(f"<p>{p}</p>" for p in paragraphs)
    return f'<html lang="{lang}"><head><title>T</title></head><body><article>{body}</article></body></html>'.encode()


CHINESE = [
    "深度求索是一家位于杭州的中国人工智能公司，由梁文锋于二零二三年创立，专注于研究和开发大型语言模型。",
    "该公司发布了多个开放权重的模型，其中推理模型在二零二五年一月发布后引起了全球的广泛关注和讨论。",
    "许多分析人士认为，该公司以较低的训练成本取得了接近领先水平的性能，这对整个人工智能行业产生了影响。",
]
FRENCH = [
    "DeepSeek est une entreprise chinoise d'intelligence artificielle fondée en 2023 à Hangzhou par Liang Wenfeng.",
    "L'entreprise publie des modèles de langage à poids ouverts que tout le monde peut télécharger et utiliser.",
    "Son modèle de raisonnement R1, publié en janvier 2025, a attiré une attention mondiale grâce à son faible coût.",
]


def test_english_page_language_is_recorded() -> None:
    page = fetcher_for(FakeResponse(ARTICLE_HTML.encode())).fetch("https://a.com")
    assert page.language == "en"


@pytest.mark.parametrize("paragraphs,lang", [(CHINESE, "zh"), (FRENCH, "fr")])
def test_non_english_pages_are_skipped(paragraphs: list[str], lang: str) -> None:
    with pytest.raises(FetchError, match=f"language '{lang}', skipped"):
        fetcher_for(FakeResponse(article(paragraphs, lang))).fetch("https://a.com")


def test_chinese_page_is_not_mistaken_for_an_empty_page() -> None:
    # Chinese has no spaces between words, so it has very few "words" by
    # text.split(). The error must name the language, not "no readable text".
    with pytest.raises(FetchError) as error:
        fetcher_for(FakeResponse(article(CHINESE, "zh"))).fetch("https://a.com")
    assert "language 'zh'" in str(error.value)
    assert "No readable text" not in str(error.value)


def test_all_languages_allowed_when_setting_is_none() -> None:
    page = fetcher_for(FakeResponse(article(FRENCH, "fr")), allowed_languages=None).fetch("https://a.com")
    assert page.language == "fr"


def test_english_article_with_a_chinese_name_is_kept() -> None:
    paragraphs = [
        "DeepSeek (深度求索) is a Chinese artificial intelligence company based in Hangzhou, founded in 2023.",
        "It is known for releasing open-weight large language models that anyone can download and run.",
        "Its R1 reasoning model, released in January 2025, drew attention for its low reported training cost.",
    ]
    page = fetcher_for(FakeResponse(article(paragraphs, "en"))).fetch("https://a.com")
    assert page.language == "en"


# --- PDFs ---------------------------------------------------------------------------

def make_pdf(lines: list[str], title: str | None = None, created: str | None = None) -> bytes:
    """Build a tiny but real PDF file in memory with the given lines of text.

    A PDF is a list of numbered "objects" (catalog, pages, page, font, text
    content) plus a table of where each object starts in the file (the xref).
    """
    text_ops = " ".join(f"({line}) Tj 0 -16 Td" for line in lines)
    content = f"BT /F1 11 Tf 40 800 Td {text_ops} ET".encode()
    info = ""
    if title:
        info += f"/Title ({title}) "
    if created:
        info += f"/CreationDate ({created}) "
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content),
        f"<< {info}>>".encode(),
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref_start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info 6 0 R >>\n" % (len(objects) + 1)
    out += b"startxref\n%d\n%%%%EOF\n" % xref_start
    return out


PAPER_LINES = [
    "DeepSeek-R1: Reasoning via Reinforcement Learning",
    "DeepSeek-AI",
    "Abstract",
    "We introduce DeepSeek-R1, a reasoning model trained with large scale reinforce-",
    "ment learning. The model shows strong performance on math, code and logic",
    "benchmarks while keeping training costs low compared with similar models.",
]


def test_pdf_text_title_and_date_are_extracted() -> None:
    pdf = make_pdf(PAPER_LINES, title="DeepSeek-R1 Paper", created="D:20250122093000Z")
    page = fetcher_for(FakeResponse(pdf, content_type="application/pdf")).fetch("https://arxiv.org/pdf/x")
    assert page.kind == "pdf"
    assert page.title == "DeepSeek-R1 Paper"
    assert page.published_date == "2025-01-22"
    assert "math, code and logic" in page.text
    assert page.word_count >= 30


def test_pdf_hyphenated_line_breaks_are_joined() -> None:
    pdf = make_pdf(PAPER_LINES)
    page = fetcher_for(FakeResponse(pdf, content_type="application/pdf")).fetch("https://a.com/p.pdf")
    assert "reinforcement learning" in page.text
    assert "reinforce-" not in page.text


def test_pdf_without_title_metadata_uses_first_line() -> None:
    pdf = make_pdf(PAPER_LINES)
    page = fetcher_for(FakeResponse(pdf, content_type="application/pdf")).fetch("https://a.com/p.pdf")
    assert page.title == "DeepSeek-R1: Reasoning via Reinforcement Learning"
    assert page.published_date is None


def test_pdf_detected_when_server_does_not_say_the_type() -> None:
    pdf = make_pdf(PAPER_LINES)
    for content_type in ("", "application/octet-stream"):
        page = fetcher_for(FakeResponse(pdf, content_type=content_type)).fetch("https://a.com/p")
        assert page.kind == "pdf"


def test_pdf_size_limit_is_separate_from_html_limit() -> None:
    pdf = make_pdf(PAPER_LINES)
    fetcher = fetcher_for(
        FakeResponse(pdf, content_type="application/pdf"), max_bytes=100, max_pdf_bytes=1_000_000
    )
    assert fetcher.fetch("https://a.com/p.pdf").kind == "pdf"  # bigger than max_bytes: OK


def test_pdf_with_almost_no_text_mentions_scans() -> None:
    pdf = make_pdf(["Figure 1"])
    with pytest.raises(FetchError, match="scanned image"):
        fetcher_for(FakeResponse(pdf, content_type="application/pdf")).fetch("https://a.com/p.pdf")


def test_broken_pdf_gives_fetch_error() -> None:
    with pytest.raises(FetchError, match="Could not read PDF"):
        fetcher_for(FakeResponse(b"%PDF-1.7 garbage", content_type="application/pdf")).fetch("https://a.com/p.pdf")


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


@pytest.mark.live
def test_live_fetch_deepseek_r1_paper_pdf() -> None:
    """Downloads DeepSeek's R1 paper from arXiv (~5 MB PDF). Run: pytest -m live"""
    page = PageFetcher().fetch("https://arxiv.org/pdf/2501.12948")
    assert page.kind == "pdf"
    assert "DeepSeek-R1" in page.title
    assert "reinforcement learning" in page.text.lower()
    assert page.truncated is True  # 86 pages > FETCH_MAX_CHARS


def test_page_records_when_it_was_fetched() -> None:
    from research_agent.tools.fetch import now_utc_iso
    stamp = now_utc_iso()
    assert len(stamp) == 25 and stamp.endswith("+00:00")   # e.g. 2026-12-17T10:42:05+00:00


# --- Bot-check pages (C-011) ---------------------------------------------------------

from research_agent.tools.fetch import is_bot_check_page  # noqa: E402

FILLER = " ".join(["Some ordinary words to make the page long enough to pass the word check."] * 5)


def bot_page(title: str, body: str) -> bytes:
    return f"<html><head><title>{title}</title></head><body><main><p>{body}</p></main></body></html>".encode()


@pytest.mark.parametrize("title", ["Client Challenge", "Just a moment...", "Attention Required! | Cloudflare",
                                   "Robot Check", "ACCESS DENIED"])
def test_known_bot_check_titles_are_rejected(title: str) -> None:
    with pytest.raises(FetchError, match="Bot-check page"):
        fetcher_for(FakeResponse(bot_page(title, FILLER))).fetch("https://site.com/doc")


@pytest.mark.parametrize("phrase", ["Please verify you are human by completing the action below.",
                                    "Checking your browser before accessing site.com.",
                                    "Enable JavaScript and cookies to continue."])
def test_short_page_with_robot_check_phrase_is_rejected(phrase: str) -> None:
    with pytest.raises(FetchError, match="the site wants a human visitor"):
        fetcher_for(FakeResponse(bot_page("site.com", f"{phrase} {FILLER}"))).fetch("https://site.com/doc")


def test_long_article_about_captchas_is_kept() -> None:
    article = " ".join(["Researchers showed that AI models can now solve a CAPTCHA, the test that checks "
                        "whether you are human, and asked if websites should verify you are human another way."] * 20)
    page = fetcher_for(FakeResponse(bot_page("Can AI beat CAPTCHAs?", article))).fetch("https://news.com/captcha")
    assert page.word_count > 300
    assert "CAPTCHA" in page.text


def test_title_must_match_exactly_not_just_contain_the_words() -> None:
    assert is_bot_check_page("Access denied: why Italy blocked DeepSeek", FILLER) is False
    assert is_bot_check_page("Just a moment of history", FILLER) is False
    assert is_bot_check_page("  Just a moment...  ", "") is True


def test_normal_article_is_not_a_bot_check() -> None:
    page = fetcher_for(FakeResponse(ARTICLE_HTML.encode())).fetch("https://techsite.com/deepseek")
    assert page.title == "DeepSeek explained"


def test_cloudflare_title_is_caught_after_trafilatura_shortens_it() -> None:
    # trafilatura turns "Attention Required! | Cloudflare" into "Attention Required!"
    assert is_bot_check_page("Attention Required!", FILLER) is True


def test_page_address_drops_the_fragment_only() -> None:
    from research_agent.tools.fetch import page_address
    assert page_address(" https://docs.python.org/3/whatsnew/3.14.html#removed ") == \
        "https://docs.python.org/3/whatsnew/3.14.html"
    assert page_address("https://a.com/p?id=7#x") == "https://a.com/p?id=7"   # query kept
    assert page_address("https://a.com/p") == "https://a.com/p"


def test_fetched_page_urls_have_no_fragment() -> None:
    page = fetcher_for(FakeResponse(ARTICLE_HTML.encode(), url="https://techsite.com/deepseek#top")) \
        .fetch("https://techsite.com/deepseek#intro")
    assert page.url == "https://techsite.com/deepseek"
    assert page.final_url == "https://techsite.com/deepseek"


def test_password_protected_pdf_is_a_clear_error() -> None:
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    writer.append(PdfReader(io.BytesIO(make_pdf(PAPER_LINES))))
    writer.encrypt(user_password="secret", owner_password="owner")
    locked = io.BytesIO()
    writer.write(locked)
    with pytest.raises(FetchError, match="password-protected"):
        fetcher_for(FakeResponse(locked.getvalue(), content_type="application/pdf")).fetch("https://a.com/p.pdf")


def test_long_pdf_stops_reading_pages_once_enough_text_is_kept() -> None:
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    for _ in range(5):    # 5 identical pages of the paper
        writer.append(PdfReader(io.BytesIO(make_pdf(PAPER_LINES))))
    pdf = io.BytesIO()
    writer.write(pdf)
    page = fetcher_for(FakeResponse(pdf.getvalue(), content_type="application/pdf"), max_chars=300).fetch(
        "https://a.com/p.pdf")
    assert page.truncated and len(page.text) <= 300
