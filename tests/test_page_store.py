"""Tests for research_agent.agent.page_store (full page text, D-041)."""
import re

from research_agent.agent.page_store import load_page, page_file_name, save_page, save_pages
from research_agent.tools.fetch import Page


def page(url: str, text: str = "Full text.", fetched_at: str = "2026-12-17T10:00:00+00:00") -> Page:
    return Page(url=url, final_url=url, kind="html", title="DeepSeek", text=text,
                published_date="2025-01-20", language="en", word_count=2, truncated=False,
                fetched_at=fetched_at)


def test_page_is_saved_and_loaded_back_unchanged(tmp_path) -> None:
    original = page("https://en.wikipedia.org/wiki/DeepSeek", text="深度求索 — “quotes” ⚠️\n" * 3)
    save_page(original, tmp_path)
    assert load_page("https://en.wikipedia.org/wiki/DeepSeek", tmp_path) == original


def test_missing_page_gives_none(tmp_path) -> None:
    assert load_page("https://nowhere.com", tmp_path) is None


def test_file_name_is_safe_and_fixed_for_a_url() -> None:
    name = page_file_name("https://a.com/p?x=1&y=2#frag:part")
    assert re.fullmatch(r"[0-9a-f]{16}\.json", name)
    assert name == page_file_name("https://a.com/p?x=1&y=2#frag:part")
    assert name != page_file_name("https://a.com/p?x=1&y=3#frag:part")


def test_same_page_twice_is_one_file_with_the_latest_text(tmp_path) -> None:
    save_pages([page("https://a.com", "old", "2026-12-16T10:00:00+00:00"),
                page("https://a.com", "new", "2026-12-17T10:00:00+00:00"),
                page("https://b.com")], tmp_path)
    assert len(list(tmp_path.glob("*.json"))) == 2
    assert load_page("https://a.com", tmp_path).text == "new"


def test_unknown_fields_in_a_file_are_ignored(tmp_path) -> None:
    # A later version may add fields; loading must not crash on them.
    path = save_page(page("https://a.com"), tmp_path)
    path.write_text(path.read_text(encoding="utf-8").replace('"kind"', '"extra": 1, "kind"'), encoding="utf-8")
    assert load_page("https://a.com", tmp_path).title == "DeepSeek"


# --- Downloading pages of older runs again (D-049) --------------------------------------------

from research_agent.agent.page_store import fetch_missing_pages  # noqa: E402
from research_agent.tools.fetch import FetchError  # noqa: E402


class FakeFetcher:
    """Returns a page for each URL; 'broken' URLs fail; 'moved' URLs redirect elsewhere."""

    def __init__(self) -> None:
        self.fetched: list[str] = []

    def fetch(self, url: str) -> Page:
        self.fetched.append(url)
        if "broken" in url:
            raise FetchError(f"HTTP 404: {url}")
        final = url.replace("moved", "new-home") if "moved" in url else url
        return Page(url=url, final_url=final, kind="html", title="T", text=f"Text of {url}",
                    published_date=None, language="en", word_count=3, truncated=False)


def test_missing_pages_are_downloaded_and_saved(tmp_path) -> None:
    fetcher, waits = FakeFetcher(), []
    summary = fetch_missing_pages(["https://a.com", "https://b.com"], fetcher=fetcher, folder=tmp_path,
                                  wait_seconds=1.5, sleep=waits.append)
    assert summary.saved == ["https://a.com", "https://b.com"]
    assert load_page("https://b.com", tmp_path).text == "Text of https://b.com"
    assert waits == [1.5]                                     # a pause between downloads, not before the first


def test_pages_already_saved_are_not_downloaded_again(tmp_path) -> None:
    save_page(page("https://a.com"), tmp_path)
    fetcher = FakeFetcher()
    summary = fetch_missing_pages(["https://a.com", "https://b.com"], fetcher=fetcher, folder=tmp_path,
                                  sleep=lambda s: None)
    assert fetcher.fetched == ["https://b.com"]
    assert (summary.already, summary.saved) == (["https://a.com"], ["https://b.com"])


def test_failures_are_recorded_not_raised(tmp_path) -> None:
    summary = fetch_missing_pages(["https://broken.com", "https://a.com"], fetcher=FakeFetcher(),
                                  folder=tmp_path, sleep=lambda s: None)
    assert summary.failed == {"https://broken.com": "HTTP 404: https://broken.com"}
    assert summary.saved == ["https://a.com"]


def test_a_redirected_page_is_filed_under_the_address_the_run_knows(tmp_path) -> None:
    fetch_missing_pages(["https://moved.com/x"], fetcher=FakeFetcher(), folder=tmp_path, sleep=lambda s: None)
    saved = load_page("https://moved.com/x", tmp_path)
    assert saved is not None and saved.final_url == "https://new-home.com/x"
