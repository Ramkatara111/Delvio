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


# --- Retrieval (D-046) ----------------------------------------------------------------------

class WordEmbedder:
    """'Embeds' by which of a few words a text contains, so closeness is predictable."""

    WORDS = ["founded", "liang", "r1", "trained", "funded", "kim"]

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            low = text.lower()
            v = [float(word in low) for word in self.WORDS] + [0.1]
            n = math.sqrt(sum(x * x for x in v))
            vectors.append([x / n for x in v])
        return vectors


@pytest.fixture
def word_kb(tmp_path) -> KnowledgeBase:
    kb = KnowledgeBase(client=chromadb.EphemeralClient(), embedder=WordEmbedder(), pages_dir=tmp_path,
                       chunk_length=count_words, collection_name=f"test_kb_{next(_names)}")
    kb.add_run(make_run(), run_name="run-1")
    return kb


def test_search_returns_the_closest_items_best_first(word_kb) -> None:
    hits = word_kb.search("When was R1 trained?", k=3)
    assert len(hits) == 3
    assert hits[0].text == "R1 was trained for $5.6M."
    assert hits[0].score == pytest.approx(max(h.score for h in hits))
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)


def test_search_hits_carry_source_and_labels(word_kb) -> None:
    [hit] = word_kb.search("Who funded it?", k=1)
    assert hit.text == "DeepSeek is funded by the hedge fund High-Flyer."
    assert (hit.type, hit.url, hit.title) == ("note", "https://c.com", "Title c.com")
    assert hit.metadata["reliability"] == "medium" and hit.metadata["topic"] == "DeepSeek"
    assert hit.urls == ["https://c.com"]


def test_search_can_filter_by_label(word_kb) -> None:
    hits = word_kb.search("Who founded DeepSeek?", k=10, where={"reliability": "high"})
    assert hits and {h.url for h in hits} == {"https://a.com"}


def test_k_limits_the_results(word_kb) -> None:
    assert len(word_kb.search("anything", k=2)) == 2
    assert len(word_kb.search("anything", k=100, group_duplicates=False)) == 6   # everything stored


def test_search_in_an_empty_knowledge_base_finds_nothing(kb) -> None:
    assert kb.search("Who founded DeepSeek?") == []


def test_other_urls_are_part_of_a_hit(word_kb) -> None:
    run = make_run()
    run.findings[0].pages[2].notes.append("DeepSeek was founded in 2023 by Liang Wenfeng.")   # copy on c.com
    word_kb.add_run(run)
    hit = word_kb.search("founded by Liang", k=1)[0]
    assert hit.urls == ["https://a.com", "https://c.com"]



# --- Near-duplicates grouped, not crowding the top k (D-047) ---------------------------------

from research_agent.knowledge.store import SearchHit, group_near_duplicates, key_terms  # noqa: E402


def hit(text: str, vector: list[float], score: float = 0.9) -> SearchHit:
    n = math.sqrt(sum(x * x for x in vector))
    return SearchHit(text=text, score=score, type="note", url=f"https://{len(text)}.com", title="",
                     other_urls=[], metadata={}, embedding=[x / n for x in vector], similarity=score)


def test_key_terms_are_numbers_and_names() -> None:
    assert key_terms("DeepSeek V3 cost $5.6M to train.") == {"v3", "5.6m"}
    assert key_terms("DeepSeek R1 cost $5.60M to train.") == {"r1", "5.6m"}
    assert key_terms("128,000 tokens; GPT-4o, PEP 779 and MATH-500 (97.30%).") == {
        "128000", "gpt-4o", "pep", "779", "math-500", "97.3"}
    assert key_terms("Founded in July 2023 by Liang Wenfeng.") == {"2023"}


def test_same_fact_in_other_words_is_grouped(word_kb) -> None:
    hits = word_kb.search("Who founded DeepSeek?", k=3)
    founders = [h for h in hits if "Liang" in h.text]
    assert len(founders) == 1                                   # one place in the top 3
    assert len(founders[0].similar) == 1                        # the other source is attached
    assert {founders[0].url, founders[0].similar[0].url} == {"https://a.com", "https://b.com"}


def test_similar_texts_with_different_names_or_numbers_are_not_grouped() -> None:
    v = [1.0, 0.0, 0.01]
    hits = [hit("DeepSeek R1 cost $5.6M to train.", v), hit("DeepSeek V3 cost $5.6M to train.", v),
            hit("DeepSeek R1 cost $5.58M to train.", v)]
    picked = group_near_duplicates(hits, k=3, threshold=0.9)
    assert [h.text for h in picked] == [h.text for h in hits] and all(not h.similar for h in picked)


def test_grouping_frees_places_for_other_information() -> None:
    same = [1.0, 0.0, 0.0]
    hits = [hit("A was founded in 2023.", same, 0.9), hit("A was set up in 2023.", same, 0.85),
            hit("A was established in 2023.", same, 0.8), hit("A is based in Hangzhou.", [0.0, 1.0, 0.0], 0.5)]
    picked = group_near_duplicates(hits, k=2, threshold=0.9)
    assert [h.text for h in picked] == ["A was founded in 2023.", "A is based in Hangzhou."]
    assert [h.text for h in picked[0].similar] == ["A was set up in 2023.", "A was established in 2023."]


def test_different_meaning_is_never_grouped() -> None:
    hits = [hit("A was founded in 2023.", [1.0, 0.0, 0.0]), hit("B was founded in 2023.", [0.6, 0.8, 0.0])]
    assert len(group_near_duplicates(hits, k=2, threshold=0.9)) == 2      # similarity 0.6



# --- Key-term bonus (D-048) -------------------------------------------------------------------

from research_agent.knowledge.store import key_term_share  # noqa: E402


def test_key_term_share_counts_whole_terms_only() -> None:
    assert key_term_share({"v3"}, "Training DeepSeek-V3 cost $5.6M.") == 1.0
    assert key_term_share({"v3"}, "DeepSeek R1 is based on V30 ideas.") == 0.0      # "v30" is not "v3"
    assert key_term_share({"v3", "2022"}, "V3 came out later.") == 0.5
    assert key_term_share(set(), "anything") == 0.0


def test_bonus_moves_results_with_the_questions_names_up(word_kb) -> None:
    # The fake embedder ignores years, so "Who founded DeepSeek by 2025?" is closest to the
    # founder notes; only the bonus for the key term "2025" can lift the R1 note.
    question = "Who founded DeepSeek by 2025?"
    plain = word_kb.search(question, k=6, key_term_bonus=0.0, group_duplicates=False)
    boosted = word_kb.search(question, k=6, key_term_bonus=1.0, group_duplicates=False)
    r1 = "DeepSeek released R1 in January 2025."
    assert [h.text for h in plain].index(r1) > 0
    assert boosted[0].text == r1
    assert boosted[0].score == pytest.approx(boosted[0].similarity + 1.0)    # score includes the bonus
    assert all(h.score == pytest.approx(h.similarity) for h in plain)


def test_without_key_terms_score_equals_similarity(word_kb) -> None:
    for h in word_kb.search("who founded it", k=3, key_term_bonus=0.15):
        assert h.score == pytest.approx(h.similarity)


# --- Places kept for notes (C-020, D-050) -----------------------------------------------------

from research_agent.knowledge.store import reserve_note_places  # noqa: E402


def typed(text: str, kind: str, vector: list[float], score: float) -> SearchHit:
    h = hit(text, vector, score)
    h.type = kind
    return h


def test_notes_replace_the_lowest_chunks() -> None:
    chunks = [typed(f"chunk {i}", "chunk", [1, i, 0], 0.9 - i / 100) for i in range(4)]
    note = typed("a short fact", "note", [0, 0, 1], 0.5)
    result = reserve_note_places(chunks[:3], chunks + [note], min_notes=1, threshold=0.9)
    assert [h.text for h in result] == ["chunk 0", "chunk 1", "a short fact"]   # chunk 2 made room


def test_nothing_changes_when_enough_notes_are_picked() -> None:
    picked = [typed("n1", "note", [1, 0, 0], 0.9), typed("n2", "note", [0, 1, 0], 0.8)]
    assert reserve_note_places(picked, picked, min_notes=2, threshold=0.9) == picked


def test_a_note_already_shown_or_repeating_a_result_is_not_added() -> None:
    picked = [typed("a chunk", "chunk", [1, 0, 0], 0.9)]
    attached = typed("attached note", "note", [0, 1, 0], 0.6)
    picked[0].similar.append(attached)
    repeat = typed("repeating note", "note", [1, 0.01, 0], 0.5)        # same direction as the chunk
    assert reserve_note_places(picked, [*picked, attached, repeat], min_notes=1, threshold=0.9) == picked


def test_search_keeps_places_for_notes(word_kb) -> None:
    question = "Sentence number 3 says something about DeepSeek"
    word_kb.add_run(make_run(), run_name="run-1")
    from research_agent.agent.page_store import save_page
    save_page(long_page("https://a.com"), word_kb.pages_dir)
    word_kb.add_run(make_run(), run_name="run-1")                       # now with chunks of a.com
    plain = word_kb.search(question, k=3, min_notes=0)
    kept = word_kb.search(question, k=3, min_notes=2)
    assert all(h.type == "chunk" for h in plain)
    assert sum(h.type == "note" for h in kept) == 2


def test_note_places_never_make_more_than_k_results(word_kb) -> None:
    for k in (1, 2, 3):
        assert len(word_kb.search("Who funded it?", k=k, min_notes=2)) == k


def test_a_free_place_is_filled_without_dropping_a_chunk() -> None:
    chunk = typed("a chunk", "chunk", [1, 0, 0], 0.9)
    note = typed("a note", "note", [0, 1, 0], 0.4)
    assert [h.text for h in reserve_note_places([chunk], [chunk, note], 1, 0.9, k=2)] == ["a chunk", "a note"]


def test_a_filter_chromadb_rejects_gives_no_results_instead_of_an_error(kb) -> None:
    kb.add_run(make_run(), run_name="run1")
    assert kb.search("DeepSeek", where={"$bogus": "x"}) == []


def test_storing_reports_progress_after_each_batch(kb, monkeypatch):
    # Embedding hundreds of passages takes minutes: the page hears about each batch (C-041).
    from research_agent.knowledge import store
    monkeypatch.setattr(store, "UPSERT_BATCH", 2)
    heard = []
    added = kb.add_run(make_run(), run_name="run-1", progress=heard.append)
    total = added.notes + added.chunks
    assert heard and heard[-1].startswith(f"[{len(heard)}/{len(heard)}] {total} of {total} passages")
    assert heard[0].startswith(f"[1/{len(heard)}] 2 of {total}")

