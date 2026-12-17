"""Tests for research_agent.knowledge.embeddings (D-043), with a fake model."""
import logging
import math

import pytest

from research_agent.knowledge.chunking import count_words
from research_agent.knowledge.embeddings import Embedder, similarity


class FakeModel:
    """Like SentenceTransformer: 'embeds' a text as [number of a's, number of b's, 1], normalised."""

    max_seq_length = 10

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def get_sentence_embedding_dimension(self) -> int:
        return 3

    def encode(self, texts, batch_size, normalize_embeddings, convert_to_numpy, show_progress_bar):
        self.calls.append({"texts": list(texts), "batch_size": batch_size, "normalize": normalize_embeddings})
        vectors = []
        for text in texts:
            v = [text.count("a"), text.count("b"), 1.0]
            n = math.sqrt(sum(x * x for x in v))
            vectors.append([x / n for x in v])
        return vectors


def embedder(**options) -> tuple[Embedder, FakeModel]:
    model = FakeModel()
    return Embedder(model=model, count_tokens=count_words, batch_size=4, **options), model


def test_one_embedding_per_text_in_order() -> None:
    emb, model = embedder()
    vectors = emb.embed(["aaa", "bbb", "ab"])
    assert len(vectors) == 3 and all(len(v) == 3 for v in vectors)
    assert vectors[0][0] > vectors[0][1] and vectors[1][1] > vectors[1][0]
    assert model.calls == [{"texts": ["aaa", "bbb", "ab"], "batch_size": 4, "normalize": True}]


def test_embeddings_are_plain_floats_with_length_one() -> None:
    emb, _ = embedder()
    [vector] = emb.embed(["aab"])
    assert all(type(x) is float for x in vector)
    assert math.isclose(sum(x * x for x in vector), 1.0)


def test_empty_list_does_not_call_the_model() -> None:
    emb, model = embedder()
    assert emb.embed([]) == []
    assert model.calls == []


def test_embed_one_and_dimension() -> None:
    emb, _ = embedder()
    assert emb.embed_one("ab") == emb.embed(["ab"])[0]
    assert emb.dimension == 3


def test_similarity_is_higher_for_similar_texts() -> None:
    emb, _ = embedder()
    a1, a2, b = emb.embed(["aaaa", "aaa", "bbbb"])
    assert similarity(a1, a2) > similarity(a1, b)
    assert similarity(a1, a1) == pytest.approx(1.0)


def test_texts_longer_than_the_window_are_warned_about(caplog) -> None:
    emb, _ = embedder()
    with caplog.at_level(logging.WARNING):
        emb.embed(["short text", "one two three four five six seven eight nine"])   # 9 + 2 > 10
    assert "1 of 2 text(s) are longer than the model's 10-token window" in caplog.text
    assert "(first: #1)" in caplog.text


def test_model_is_not_loaded_until_needed() -> None:
    emb = Embedder(model_name="not-a-real-model")      # would fail if it were loaded now
    assert emb._model is None
