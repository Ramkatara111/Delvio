"""The knowledge base: chunks and notes with embeddings in ChromaDB (D-044).

What is stored (D-041, option C): for every research run
  - each **note** (one fact, written by Gemini while reading a page), and
  - **chunks** of each page's full text (if it was saved in data/pages/),
each with its embedding and labels ("metadata") the search can filter on:
type (note/chunk), url, title, topic, run, question, dates, source type and
reliability.

    kb = KnowledgeBase()
    added = kb.add_run(load_run("data/runs/....json"), run_name="....")
    kb.counts()          # {"note": 941, "chunk": 0}

Each item has an id made from its content, so adding the same run again
updates items instead of storing them twice.
"""
import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from research_agent import config
from research_agent.agent.page_store import load_page
from research_agent.agent.researcher import ResearchResult
from research_agent.knowledge.chunking import chunk_page
from research_agent.knowledge.embeddings import Embedder

logger = logging.getLogger(__name__)

UPSERT_BATCH = 500     # items sent to ChromaDB at once


@dataclass
class Item:
    """One thing to store: its id, text and labels."""

    id: str
    text: str
    metadata: dict[str, str | int]


@dataclass
class AddResult:
    """What add_run stored."""

    notes: int = 0              # different notes (a note repeated in one run counts once)
    chunks: int = 0
    pages_with_text: int = 0
    pages_without_text: list[str] = field(default_factory=list)   # URLs: notes only


def fingerprint(text: str, length: int = 16) -> str:
    """A short, fixed hash of a text (same text -> same fingerprint)."""
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:length]


def note_id(url: str, note: str) -> str:
    return f"note-{fingerprint(url + chr(10) + note, 20)}"


def chunk_id(url: str, index: int) -> str:
    return f"chunk-{fingerprint(url)}-{index}"


def clean_metadata(metadata: dict[str, Any]) -> dict[str, str | int]:
    """ChromaDB drops an item's whole metadata if a value is None: use ""."""
    return {key: ("" if value is None else value) for key, value in metadata.items()}


def run_items(
    run: ResearchResult, run_name: str, pages_dir: Path, chunk_length: Callable[[str], int] | None = None
) -> tuple[list[Item], AddResult]:
    """Every note and chunk of a run, ready to store. `chunk_length` measures
    chunks (default: the embedding model's tokens)."""
    result = AddResult()
    items: list[Item] = []
    sources = {source.url: source for source in run.sources}

    for findings in run.findings:
        for page in findings.pages:
            for note in page.notes:
                items.append(Item(note_id(page.url, note), note, clean_metadata({
                    "type": "note", "url": page.url, "title": page.title, "topic": run.topic,
                    "run": run_name, "question": findings.sub_question.question,
                    "published_date": page.published_date, "fetched_at": page.fetched_at,
                    "kind": page.kind, "source_type": page.source_type, "reliability": page.reliability,
                })))
                result.notes += 1

    for url, source in sources.items():
        page = load_page(url, pages_dir)
        if page is None:
            result.pages_without_text.append(url)
            continue
        result.pages_with_text += 1
        for chunk in chunk_page(page, length=chunk_length):
            items.append(Item(chunk_id(url, chunk.index), chunk.text, clean_metadata({
                "type": "chunk", "url": url, "title": source.title, "topic": run.topic,
                "run": run_name, "question": "", "chunk_index": chunk.index,
                "published_date": source.published_date, "fetched_at": page.fetched_at,
                "kind": source.kind, "source_type": source.source_type, "reliability": source.reliability,
            })))
            result.chunks += 1
    return items, result


class KnowledgeBase:
    """Stores and (later) searches chunks and notes in a ChromaDB collection.

    `client` and `embedder` can be passed in (tests use an in-memory ChromaDB
    and a fake embedder); by default the database is the folder data/knowledge.
    """

    def __init__(
        self,
        path: Path = config.KNOWLEDGE_DIR,
        embedder: Embedder | None = None,
        client: Any = None,
        collection_name: str = config.KNOWLEDGE_COLLECTION,
        pages_dir: Path = config.PAGES_DIR,
        chunk_length: Callable[[str], int] | None = None,
    ) -> None:
        if client is None:
            import chromadb   # slow import: only when a knowledge base is used

            client = chromadb.PersistentClient(path=str(path))
        self.embedder = embedder or Embedder()
        self.pages_dir = pages_dir
        self.chunk_length = chunk_length     # tests: count_words; default: model tokens
        # We give ChromaDB our own embeddings (embedding_function=None), and
        # "cosine" makes its distance = 1 - our similarity.
        self.collection = client.get_or_create_collection(
            collection_name, embedding_function=None, configuration={"hnsw": {"space": "cosine"}},
        )

    def add_run(self, run: ResearchResult, run_name: str = "") -> AddResult:
        """Embed and store every note of `run`, and chunks of its saved pages."""
        items, result = run_items(run, run_name or run.created_at, self.pages_dir, self.chunk_length)
        # A page's chunks are replaced as a whole: if the page changed, no old pieces stay.
        for url in {item.metadata["url"] for item in items if item.metadata["type"] == "chunk"}:
            self.collection.delete(where={"$and": [{"type": "chunk"}, {"url": url}]})
        # The same note can appear twice in one run (one page, two questions): keep one.
        unique = list({item.id: item for item in items}.values())
        result.notes = sum(item.metadata["type"] == "note" for item in unique)
        for start in range(0, len(unique), UPSERT_BATCH):
            batch = unique[start:start + UPSERT_BATCH]
            self.collection.upsert(
                ids=[item.id for item in batch],
                documents=[item.text for item in batch],
                embeddings=self.embedder.embed([item.text for item in batch]),
                metadatas=[item.metadata for item in batch],
            )
        logger.info("knowledge base: run %r added: %d notes, %d chunks from %d page(s); %d page(s) "
                    "without saved text", run.topic, result.notes, result.chunks,
                    result.pages_with_text, len(result.pages_without_text))
        return result

    def count(self) -> int:
        """How many items (chunks + notes) are stored."""
        return self.collection.count()

    def counts(self) -> dict[str, int]:
        """How many notes and chunks are stored."""
        return {kind: len(self.collection.get(where={"type": kind}, include=[])["ids"])
                for kind in ("note", "chunk")}
