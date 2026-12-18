"""Turn text into embeddings with the local model (D-043).

An embedding is a list of numbers (384 for all-MiniLM-L6-v2) that captures
what a text means: texts with similar meaning get similar numbers, even
with different words ("founded" / "started"). The knowledge base stores one
embedding per chunk or note and compares a question's embedding with them.

    embedder = Embedder()
    vectors = embedder.embed(["DeepSeek was founded in 2023.", "..."])
    question = embedder.embed_one("Who started DeepSeek?")
    similarity(question, vectors[0])        # 1.0 = same meaning, ~0 = unrelated

Runs on the CPU, offline after the first download; costs no API quota.
"""
import logging
from collections.abc import Callable
from typing import Any

from research_agent import config
from research_agent.knowledge.chunking import load_local_first, model_token_counter

logger = logging.getLogger(__name__)


class Embedder:
    """Embeds texts with a sentence-transformers model, in batches.

    `model` and `count_tokens` can be passed in (tests use fakes); by default
    the real model is loaded the first time it is needed (a few seconds).
    """

    def __init__(
        self,
        model_name: str = config.EMBEDDING_MODEL,
        batch_size: int = config.EMBEDDING_BATCH_SIZE,
        model: Any = None,
        count_tokens: Callable[[str], int] | None = None,
    ) -> None:
        self.model_name = model_name
        self.batch_size = batch_size
        self._model = model
        self._count_tokens = count_tokens

    @property
    def model(self) -> Any:
        """The sentence-transformers model, loaded on first use."""
        if self._model is None:
            from sentence_transformers import SentenceTransformer   # slow import: only when needed

            logger.info("loading embedding model %s", self.model_name)
            self._model = load_local_first(
                lambda local_only: SentenceTransformer(self.model_name, device="cpu", local_files_only=local_only),
                f"the embedding model {self.model_name}",
            )
        return self._model

    @property
    def dimension(self) -> int:
        """How many numbers each embedding has (384 for all-MiniLM-L6-v2)."""
        return self.model.get_sentence_embedding_dimension()

    def embed(self, texts: list[str]) -> list[list[float]]:
        """One embedding per text, in the same order. Each has length 1
        ("normalised"), so similarity is a simple dot product."""
        if not texts:
            return []
        self._warn_if_too_long(texts)
        vectors = self.model.encode(
            texts,
            batch_size=self.batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return [[float(x) for x in vector] for vector in vectors]

    def embed_one(self, text: str) -> list[float]:
        """The embedding of a single text (e.g. a question)."""
        return self.embed([text])[0]

    def _warn_if_too_long(self, texts: list[str]) -> None:
        """The model silently ignores text past its window (C-017): say so."""
        window = getattr(self.model, "max_seq_length", None)
        if not window:
            return
        count = self._count_tokens or model_token_counter(self.model_name)
        too_long = [i for i, text in enumerate(texts) if count(text) + 2 > window]   # +2 special tokens
        if too_long:
            logger.warning(
                "%d of %d text(s) are longer than the model's %d-token window and will be cut "
                "(first: #%d)", len(too_long), len(texts), window, too_long[0],
            )


def similarity(a: list[float], b: list[float]) -> float:
    """Cosine similarity of two normalised embeddings: their dot product.
    1.0 = pointing the same way (same meaning), 0 = unrelated."""
    return sum(x * y for x, y in zip(a, b))
