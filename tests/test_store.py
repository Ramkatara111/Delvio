"""Tests for research_agent.knowledge.store (ChromaDB knowledge base, D-044).

They use an in-memory ChromaDB (a new collection per test) and a fake
embedder, so they need no model and leave no files behind.
"""
import itertools
import math

import chromadb
import pytest

from research_agent.agent.page_store import save_page
from research_agent.knowledge.chunking import count_words
from research_agent.knowledge.store import KnowledgeBase, chunk_id, clean_metadata, note_id
from research_agent.tools.fetch import Page
from tests.test_synthesis import make_run

_names = itertools.count()


class FakeEmbedder:
    """'Embeds' a text as [length, number of e's, 1], normalised."""

    def __init__(self) -> None:
        self.texts: list[str] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.texts += texts
        vectors = []
        for text in texts:
            v = [float(len(text)), float(text.count("e")), 1.0]
            n = math.sqrt(sum(x * x for x in v))
            vectors.append([x / n for x in v])
        return vectors


@pytest.fixture
def kb(tmp_path) -> KnowledgeBase:
    client = chromadb.EphemeralClient()
    return KnowledgeBase(client=client, embedder=FakeEmbedder(), pages_dir=tmp_path, chunk_length=count_words,
                         collection_name=f"test_kb_{next(_names)}")


def long_page(url: str, sentences: int = 120) -> Page:
    text = " ".join(f"Sentence number {i} says something about DeepSeek." for i in range(sentences))
    return Page(url=url, final_url=url, kind="html", title=f"Page {url}", text=text,
                published_date=None, language="en", word_count=sentences * 7, truncated=False,
                fetched_at="2026-12-17T10:00:00+00:00")


def test_notes_of_a_run_are_stored_with_labels(kb) -> None:
    added = kb.add_run(make_run(), run_name="run-1")
    assert (added.notes, added.chunks) == (6, 0)
    assert kb.counts() == {"note": 6, "chunk": 0}
    stored = kb.collection.get(ids=[note_id("https://d.com", "R1 was trained for $5.6M.")],
                               include=["documents", "metadatas"])
    assert stored["documents"] == ["R1 was trained for $5.6M."]
    meta = stored["metadatas"][0]
    assert meta["type"] == "note" and meta["url"] == "https://d.com" and meta["topic"] == "DeepSeek"
    assert meta["run"] == "run-1" and meta["question"] == "What models did it release?"
    assert meta["reliability"] == "low" and meta["published_date"] == ""      # None stored as ""


def test_pages_without_saved_text_give_notes_only(kb) -> None:
    added = kb.add_run(make_run())
    assert added.pages_with_text == 0
    assert sorted(added.pages_without_text) == ["https://a.com", "https://b.com", "https://c.com", "https://d.com"]


def test_saved_pages_are_chunked_and_labelled(kb, tmp_path) -> None:
    save_page(long_page("https://a.com"), tmp_path)
    added = kb.add_run(make_run(), run_name="run-1")
    assert added.pages_with_text == 1 and added.chunks > 1
    assert kb.counts() == {"note": 6, "chunk": added.chunks}
    stored = kb.collection.get(ids=[chunk_id("https://a.com", 0)], include=["documents", "metadatas"])
    assert stored["documents"][0].startswith("Sentence number 0 says")
    meta = stored["metadatas"][0]
    assert (meta["type"], meta["chunk_index"], meta["reliability"], meta["title"]) == ("chunk", 0, "high", "Title a.com")


def test_adding_the_same_run_twice_stores_nothing_twice(kb, tmp_path) -> None:
    save_page(long_page("https://a.com"), tmp_path)
    kb.add_run(make_run(), run_name="first")
    before = kb.counts()
    kb.add_run(make_run(), run_name="second")
    assert kb.counts() == before
    meta = kb.collection.get(ids=[chunk_id("https://a.com", 0)], include=["metadatas"])["metadatas"][0]
    assert meta["run"] == "second"                      # updated, not duplicated


def test_a_shorter_page_leaves_no_old_chunks_behind(kb, tmp_path) -> None:
    save_page(long_page("https://a.com", sentences=120), tmp_path)
    long_count = kb.add_run(make_run()).chunks
    save_page(long_page("https://a.com", sentences=10), tmp_path)    # the page got shorter
    kb.add_run(make_run())
    assert long_count > 1 and kb.counts()["chunk"] == 1


def test_the_same_note_twice_in_a_run_is_stored_once(kb) -> None:
    run = make_run()
    run.findings[1].pages[0].notes.append("DeepSeek was founded in 2023 by Liang Wenfeng.")  # a.com again
    assert kb.add_run(run).notes == 6
    assert kb.counts()["note"] == 6


def test_stored_embeddings_come_from_our_embedder(kb) -> None:
    kb.add_run(make_run())
    assert "Kim Benzie co-founded it." in kb.embedder.texts
    stored = kb.collection.get(ids=[note_id("https://b.com", "Kim Benzie co-founded it.")], include=["embeddings"])
    assert list(stored["embeddings"][0]) == pytest.approx(kb.embedder.embed(["Kim Benzie co-founded it."])[0])


def test_ids_depend_on_url_and_text() -> None:
    assert note_id("https://a.com", "x") == note_id("https://a.com", "x")
    assert note_id("https://a.com", "x") != note_id("https://b.com", "x")
    assert chunk_id("https://a.com", 0) != chunk_id("https://a.com", 1)
    assert clean_metadata({"a": None, "b": 2}) == {"a": "", "b": 2}


# --- Exact copies from different URLs (D-045) -----------------------------------------------

def meta_of(kb, item_id: str) -> dict:
    return kb.collection.get(ids=[item_id], include=["metadatas"])["metadatas"][0]


def test_an_exact_copy_on_another_url_is_stored_once_with_both_urls(kb) -> None:
    run = make_run()
    # c.com repeats a.com's note word for word (only case and punctuation differ).
    run.findings[0].pages[2].notes.append("deepseek was founded in 2023, by Liang Wenfeng")
    added = kb.add_run(run)
    assert (added.notes, added.copies) == (6, 1)
    meta = meta_of(kb, note_id("https://a.com", "DeepSeek was founded in 2023 by Liang Wenfeng."))
    assert meta["url"] == "https://a.com" and meta["other_urls"] == "https://c.com"


def test_a_copy_in_a_later_run_adds_its_url_to_the_stored_item(kb) -> None:
    kb.add_run(make_run())
    later = make_run()
    later.findings = [later.findings[1]]
    later.findings[0].pages[1].url = "https://copy.com"          # d.com's note, now on copy.com
    added = kb.add_run(later)
    assert added.copies == 1
    meta = meta_of(kb, note_id("https://d.com", "R1 was trained for $5.6M."))
    assert meta["other_urls"] == "https://copy.com"
    assert kb.counts()["note"] == 6


def test_re_adding_keeps_the_collected_urls(kb) -> None:
    run = make_run()
    run.findings[0].pages[2].notes.append("DeepSeek was founded in 2023 by Liang Wenfeng.")
    kb.add_run(run)
    kb.add_run(run)                                              # same run again
    meta = meta_of(kb, note_id("https://a.com", "DeepSeek was founded in 2023 by Liang Wenfeng."))
    assert meta["other_urls"] == "https://c.com"
    assert kb.counts()["note"] == 6


def test_similar_but_different_facts_are_both_kept(kb) -> None:
    run = make_run()
    run.findings[1].pages[1].notes = ["R1 was trained for $5.6M.", "V3 was trained for $5.6M."]
    added = kb.add_run(run)
    assert added.copies == 0 and kb.counts()["note"] == 7


def test_identical_chunks_of_two_pages_are_stored_once(kb, tmp_path) -> None:
    save_page(long_page("https://a.com", sentences=10), tmp_path)
    save_page(long_page("https://b.com", sentences=10), tmp_path)    # same text, other site
    added = kb.add_run(make_run())
    assert (added.chunks, added.copies) == (1, 1)
    meta = meta_of(kb, chunk_id("https://a.com", 0))
    assert meta["other_urls"] == "https://b.com"


def test_a_copy_stored_twice_before_is_cleaned_up(kb) -> None:
    # Before D-045 a copy on another URL got its own item; re-adding must remove it.
    copy = "DeepSeek was founded in 2023 by Liang Wenfeng."
    run = make_run()
    run.findings[0].pages[2].notes.append(copy)                 # c.com repeats a.com's note
    old_id = note_id("https://c.com", copy)
    kb.collection.upsert(ids=[old_id], documents=[copy], embeddings=[[0.0, 0.0, 1.0]],
                         metadatas=[{"type": "note", "url": "https://c.com", "text_key": "old"}])
    kb.add_run(run)
    assert kb.collection.get(ids=[old_id])["ids"] == []
    assert kb.counts()["note"] == 6
