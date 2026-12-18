"""Tests for research_agent.knowledge.chunking (cutting pages into chunks, D-042)."""
import pytest

from functools import partial

from research_agent.knowledge import chunking
from research_agent.knowledge.chunking import chunk_page, chunk_text, count_words, split_sentences

# Tests measure length in words (fast, offline); real use counts model tokens.
chunk_text = partial(chunking.chunk_text, length=count_words)
from research_agent.tools.fetch import Page


def sentences(n: int, words: int = 10) -> str:
    """n numbered sentences of `words` words each, e.g. 'S1 w w w ... w.'"""
    return " ".join(f"S{i} " + "w " * (words - 2) + "end." for i in range(1, n + 1))


# --- Sentences ----------------------------------------------------------------------------

def test_sentences_and_paragraphs_are_split() -> None:
    text = 'DeepSeek was founded in 2023. Is it big? "Yes," he said!\n\nNew paragraph\nwithout a full stop'
    assert split_sentences(text) == ["DeepSeek was founded in 2023.", "Is it big?", '"Yes," he said!',
                                     "New paragraph", "without a full stop"]


def test_abbreviations_do_not_end_a_sentence() -> None:
    text = "The U.S. Senate met. Dr. Liang spoke. Apple Inc. joined. The A.I. boom grew."
    assert split_sentences(text) == ["The U.S. Senate met.", "Dr. Liang spoke.", "Apple Inc. joined.",
                                     "The A.I. boom grew."]


def test_decimals_and_lowercase_after_a_dot_are_not_splits() -> None:
    # "$5.6" and "3.14" are not sentence ends; neither is ". v" (lowercase next).
    assert split_sentences("It cost $5.6 million. version 3.14 is out.") == [
        "It cost $5.6 million. version 3.14 is out."]


# --- Chunks -------------------------------------------------------------------------------

def test_short_text_is_one_chunk() -> None:
    [chunk] = chunk_text("One sentence. Two sentences.")
    assert (chunk.text, chunk.index, chunk.size, chunk.word_count) == ("One sentence. Two sentences.", 0, 4, 4)


def test_empty_text_gives_no_chunks() -> None:
    assert chunk_text("   \n\n ") == []


def test_chunks_respect_the_word_limit_and_keep_sentences_whole() -> None:
    chunks = chunk_text(sentences(20), max_length=35, overlap=10)
    assert all(c.size <= 35 and c.size == c.word_count for c in chunks)
    for c in chunks:                                # every chunk = whole sentences
        assert c.text.startswith("S") and c.text.endswith("end.")
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_consecutive_chunks_overlap_by_whole_sentences() -> None:
    chunks = chunk_text(sentences(12), max_length=30, overlap=10)
    # 30 words = 3 sentences; the last one (10 words) starts the next chunk again.
    assert [c.text.split()[0] for c in chunks] == ["S1", "S3", "S5", "S7", "S9", "S11"]
    last_sentence_of_first = "S3 " + "w " * 8 + "end."
    assert chunks[0].text.endswith(last_sentence_of_first)
    assert chunks[1].text.startswith(last_sentence_of_first)


def test_every_sentence_appears_in_some_chunk() -> None:
    text = sentences(37, words=7)
    joined = " ".join(c.text for c in chunk_text(text, max_length=50, overlap=15))
    assert all(f"S{i} " in joined for i in range(1, 38))


def test_no_chunk_is_only_overlap() -> None:
    chunks = chunk_text(sentences(4), max_length=30, overlap=10)
    assert [c.text.split()[0] for c in chunks] == ["S1", "S3"]       # not a third chunk of just "S4"


def test_sentence_longer_than_the_limit_is_cut_by_words() -> None:
    long_sentence = " ".join(f"w{i}" for i in range(1, 101)) + "."
    chunks = chunk_text("Short one. " + long_sentence + " Last one.", max_length=40, overlap=10)
    assert all(c.size <= 40 for c in chunks)
    joined = " ".join(c.text for c in chunks)
    assert all(f"w{i}" in joined.split() or f"w{i}." in joined.split() for i in range(1, 101))


def test_overlap_must_be_smaller_than_the_chunk() -> None:
    with pytest.raises(ValueError):
        chunk_text("x", max_length=20, overlap=20)


def test_chunk_page_adds_url_and_title() -> None:
    page = Page(url="https://a.com#x", final_url="https://a.com", kind="html", title="DeepSeek",
                text=sentences(30), published_date=None, language="en", word_count=300, truncated=False)
    chunks = chunk_page(page, max_length=60, overlap=10, length=count_words)
    assert len(chunks) > 1
    assert {(c.url, c.title) for c in chunks} == {("https://a.com", "DeepSeek")}


def test_length_is_measured_with_the_given_function() -> None:
    # A "length" that counts characters: same words, different chunks.
    text = "Aaaaaaaaaa bbbbbbbbbb. Cc. Dd. Ee."
    by_chars = chunking.chunk_text(text, max_length=12, overlap=3, length=len)
    assert [c.text for c in by_chars] == ["Aaaaaaaaaa", "bbbbbbbbbb.", "Cc. Dd. Ee."]
    assert all(c.size <= 12 for c in by_chars)


def test_overlap_is_dropped_when_a_long_sentence_would_not_fit_next_to_it() -> None:
    # 10 words per chunk, 4 words overlap: the 8-word sentence can't sit next to a 4-word
    # overlap, so the overlap is dropped instead of exceeding the limit.
    text = "One two three four. Five six seven eight. A long sentence with exactly eight words here."
    chunks = chunk_text(text, max_length=10, overlap=4, length=count_words)
    assert all(chunk.size <= 10 for chunk in chunks)
    assert chunks[-1].text == "A long sentence with exactly eight words here."


def test_models_load_from_the_local_copy_and_download_only_if_missing() -> None:
    from research_agent.knowledge.local_model import load_local_first

    tries = []

    def present(local_only: bool) -> str:
        tries.append(local_only)
        return "model"

    assert load_local_first(present, "test model") == "model" and tries == [True]   # no website request

    tries.clear()

    def missing(local_only: bool) -> str:
        tries.append(local_only)
        if local_only:
            raise OSError("not in the local cache")
        return "downloaded"

    assert load_local_first(missing, "test model") == "downloaded" and tries == [True, False]
