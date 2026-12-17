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
