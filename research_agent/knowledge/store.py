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
    for hit in kb.search("Who founded DeepSeek?"):     # retrieval (D-046)
        print(hit.score, hit.type, hit.url, hit.text)

Each item has an id made from its content, so adding the same run again
updates items instead of storing them twice. Exact copies of a text from
different URLs (syndicated articles, repeated site boilerplate) are stored
once, and the item lists every URL it appeared on (D-045). Near-duplicates
are kept: "DeepSeek V3 supports 128K tokens" and "DeepSeek R1 supports 128K
tokens" are 0.98 similar but different facts.
"""
import hashlib
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from research_agent import config
from research_agent.agent.page_store import load_page
from research_agent.agent.researcher import ResearchResult
from research_agent.knowledge.chunking import chunk_page
from research_agent.knowledge.embeddings import Embedder, similarity

logger = logging.getLogger(__name__)

UPSERT_BATCH = 64      # items embedded and stored at once: a progress step after each (C-041)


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
    copies: int = 0             # exact copies of an already stored text: URL added, not stored again


def fingerprint(text: str, length: int = 16) -> str:
    """A short, fixed hash of a text (same text -> same fingerprint)."""
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:length]


def note_id(url: str, note: str) -> str:
    return f"note-{fingerprint(url + chr(10) + note, 20)}"


def chunk_id(url: str, index: int) -> str:
    return f"chunk-{fingerprint(url)}-{index}"


def text_key(text: str) -> str:
    """The same for texts that differ only in case, spacing or punctuation."""
    return fingerprint(re.sub(r"[^a-z0-9]+", " ", text.lower()).strip(), 20)


def url_list(other_urls: str) -> list[str]:
    """The `other_urls` label (URLs separated by spaces) as a list."""
    return other_urls.split()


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
                    "type": "note", "text_key": text_key(note), "other_urls": "", "url": page.url, "title": page.title, "topic": run.topic,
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
                "type": "chunk", "text_key": text_key(chunk.text), "other_urls": "", "url": url, "title": source.title, "topic": run.topic,
                "run": run_name, "question": "", "chunk_index": chunk.index,
                "published_date": source.published_date, "fetched_at": page.fetched_at,
                "kind": source.kind, "source_type": source.source_type, "reliability": source.reliability,
            })))
            result.chunks += 1
    return items, result


@dataclass
class RunUsage:
    """What some saved runs use (D-084): their notes (by `text_key`) and the
    pages they read (by URL), each with the name and topic of a run using it."""

    notes: dict[str, tuple[str, str]] = field(default_factory=dict)   # text_key -> (run name, topic)
    urls: dict[str, tuple[str, str]] = field(default_factory=dict)    # page URL -> (run name, topic)
    titles: dict[str, str] = field(default_factory=dict)              # page URL -> its title


def run_usage(runs: list[tuple[str, ResearchResult]]) -> RunUsage:
    """What these (run name, run) pairs use. The first run to use something is its owner."""
    usage = RunUsage()
    for name, run in runs:
        for findings in run.findings:
            for page in findings.pages:
                usage.urls.setdefault(page.url, (name, run.topic))
                usage.titles.setdefault(page.url, page.title)
                for note in page.notes:
                    usage.notes.setdefault(text_key(note), (name, run.topic))
    return usage


@dataclass
class ForgetResult:
    """What forget_run removed and kept."""

    notes: int = 0          # notes removed
    chunks: int = 0         # chunks (page passages) removed
    kept: int = 0           # items of the deleted run that another run still uses
    relabelled: int = 0     # kept items whose labels changed (run, topic, or a page only the deleted run read)


def stored_ids(stored: dict[str, tuple[str, dict]]) -> set[str]:
    return {item_id for item_id, _ in stored.values()}


def add_url(metadata: dict, url: str) -> None:
    """Record that this item's text also appeared on `url` (unless already known)."""
    others = url_list(str(metadata.get("other_urls", "")))
    if url != metadata["url"] and url not in others:
        metadata["other_urls"] = " ".join(others + [url])


@dataclass
class SearchHit:
    """One stored chunk or note found for a question."""

    text: str
    score: float            # ranking score: similarity + key-term bonus (D-048)
    type: str               # "note" or "chunk"
    url: str
    title: str
    other_urls: list[str]   # other pages with exactly this text (D-045)
    metadata: dict          # every label (topic, run, question, reliability, dates, ...)
    # Lower-ranked results saying the same thing (same meaning, numbers and names),
    # grouped here instead of taking a place in the top k (D-047).
    similar: list["SearchHit"] = field(default_factory=list)
    embedding: list[float] = field(default_factory=list, repr=False)
    # Pure cosine similarity with the question (1 = same meaning, ~0 unrelated),
    # without the bonus: use this to decide "the knowledge base doesn't know".
    similarity: float = 0.0

    @property
    def urls(self) -> list[str]:
        """Every page this text came from: the main one first."""
        return [self.url] + self.other_urls


# A number word: "2023", "128,000", "5.6M", "97.3", "14.8T" (number + optional unit letters).
_NUMBER_WORD = re.compile(r"^(\d[\d,]*(?:\.\d+)?)([a-z]*)$", re.IGNORECASE)
_STRIP = "$€£₹%()[]{}\"'“”‘’,.;:!?"


def key_terms(text: str) -> set[str]:
    """The numbers and names in a text that change what it says: if two texts
    differ in these, they are different facts however similar they look (D-047).

    Numbers are normalised ("$5.60M" -> "5.6m", "128,000" -> "128000"); names
    are words with a digit or in capitals ("V3", "GPT-4o", "PEP"), lower-cased.
    "DeepSeek V3 cost $5.6M" -> {"v3", "5.6m"}; "R1 cost $5.6M" -> {"r1", "5.6m"}.
    """
    terms = set()
    for word in text.split():
        word = word.strip(_STRIP)
        number = _NUMBER_WORD.match(word)
        if number:
            value = number.group(1).replace(",", "")
            if "." in value:
                value = value.rstrip("0").rstrip(".")
            terms.add(value + number.group(2).lower())
        elif any(c.isdigit() for c in word) or (len(word) >= 2 and word.isupper()):
            terms.add(word.lower())
    return terms


def key_term_share(question_terms: set[str], text: str) -> float:
    """Share (0..1) of the question's key terms that appear in `text`, e.g.
    "v3" in "DeepSeek-V3 cost ..." (a term counts if no letter or digit touches it)."""
    if not question_terms:
        return 0.0
    low = text.lower()
    found = sum(bool(re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", low)) for term in question_terms)
    return found / len(question_terms)


def reserve_note_places(
    picked: list["SearchHit"], candidates: list["SearchHit"], min_notes: int, threshold: float,
    k: int | None = None,
) -> list["SearchHit"]:
    """Make sure at least `min_notes` of the picked results are notes (C-020).

    Missing notes are taken from the best candidate notes not already shown
    (not picked, attached, or a near-duplicate of a picked result); each one
    fills a free place (fewer than `k` picked) or replaces the lowest-ranked
    chunk, so there are never more than `k` results. Sorted best first.
    """
    k = len(picked) if k is None else k
    missing = min(min_notes, k) - sum(h.type == "note" for h in picked)
    if missing <= 0:
        return picked
    shown = {id(h) for p in picked for h in [p, *p.similar]}
    extra = [h for h in candidates
             if h.type == "note" and id(h) not in shown
             and not any(is_near_duplicate(p, h, threshold) for p in picked)][:missing]
    chunks = [h for h in picked if h.type != "note"]
    extra = extra[:max(0, k - len(picked)) + len(chunks)]
    to_drop = max(0, len(picked) + len(extra) - k)
    drop = {id(h) for h in chunks[len(chunks) - to_drop:]} if to_drop else set()
    result = [h for h in picked if id(h) not in drop] + extra
    return sorted(result, key=lambda h: h.score, reverse=True)


def is_near_duplicate(a: "SearchHit", b: "SearchHit", threshold: float) -> bool:
    """Same meaning AND the same numbers and names (D-047)."""
    return (similarity(a.embedding, b.embedding) >= threshold
            and key_terms(a.text) == key_terms(b.text))


def group_near_duplicates(candidates: list["SearchHit"], k: int, threshold: float) -> list["SearchHit"]:
    """Pick up to k results best first; a candidate that repeats an already
    picked result is attached to it (`similar`) instead of taking a place."""
    picked: list[SearchHit] = []
    for hit in candidates:
        original = next((p for p in picked if is_near_duplicate(p, hit, threshold)), None)
        if original is not None:
            original.similar.append(hit)
        elif len(picked) < k:
            picked.append(hit)
    return picked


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
        self.client = client                 # the ChromaDB client (other collections: claim.py)
        self.embedder = embedder or Embedder()
        self.pages_dir = pages_dir
        self.chunk_length = chunk_length     # tests: count_words; default: model tokens
        # We give ChromaDB our own embeddings (embedding_function=None), and
        # "cosine" makes its distance = 1 - our similarity.
        self.collection = client.get_or_create_collection(
            collection_name, embedding_function=None, configuration={"hnsw": {"space": "cosine"}},
        )

    def add_run(self, run: ResearchResult, run_name: str = "", progress=None) -> AddResult:
        """Embed and store every note of `run`, and chunks of its saved pages.

        `progress` (optional) hears "[i/n] ..." after each batch: embedding hundreds of texts
        on the laptop's processor can take minutes, and the page must not look stuck (C-041).
        """
        items, result = run_items(run, run_name or run.created_at, self.pages_dir, self.chunk_length)
        # A page's chunks are replaced as a whole: if the page changed, no old pieces stay.
        for url in {item.metadata["url"] for item in items if item.metadata["type"] == "chunk"}:
            self.collection.delete(where={"$and": [{"type": "chunk"}, {"url": url}]})
        # The same note can appear twice in one run (one page, two questions): keep one.
        unique = list({item.id: item for item in items}.values())
        unique, result.copies = self._merge_copies(unique)
        result.notes = sum(item.metadata["type"] == "note" for item in unique)
        result.chunks = sum(item.metadata["type"] == "chunk" for item in unique)
        batches = (len(unique) + UPSERT_BATCH - 1) // UPSERT_BATCH
        for number, start in enumerate(range(0, len(unique), UPSERT_BATCH), start=1):
            batch = unique[start:start + UPSERT_BATCH]
            self.collection.upsert(
                ids=[item.id for item in batch],
                documents=[item.text for item in batch],
                embeddings=self.embedder.embed([item.text for item in batch]),
                metadatas=[item.metadata for item in batch],
            )
            if progress:
                progress(f"[{number}/{batches}] {start + len(batch)} of {len(unique)} passages "
                         "added to the knowledge base")
        logger.info("knowledge base: run %r added: %d notes, %d chunks from %d page(s); %d page(s) "
                    "without saved text; %d exact copies stored once", run.topic, result.notes,
                    result.chunks, result.pages_with_text, len(result.pages_without_text), result.copies)
        return result

    def _merge_copies(self, items: list[Item]) -> tuple[list[Item], int]:
        """Store each exact text once (D-045). Returns the items still to store
        and how many were copies whose URL was added to another item instead."""
        # 1. Copies inside this run: the first item keeps the text, the others give their URL.
        first: dict[str, Item] = {}
        to_store: list[Item] = []
        copies = 0
        dropped: list[str] = []     # ids of copies; an older version may still be stored
        for item in items:
            original = first.get(item.metadata["text_key"])
            if original is None:
                first[item.metadata["text_key"]] = item
                to_store.append(item)
            else:
                add_url(original.metadata, str(item.metadata["url"]))
                dropped.append(item.id)
                copies += 1

        # 2. Copies of texts already stored (from earlier runs or other pages).
        stored = self._stored_by_key([str(item.metadata["text_key"]) for item in to_store])
        remaining: list[Item] = []
        updates: dict[str, dict] = {}
        for item in to_store:
            match = stored.get(str(item.metadata["text_key"]))
            if match is None:
                remaining.append(item)
                continue
            stored_id, stored_meta = match
            if stored_id == item.id:
                # The same item again (same URL): keep the URLs it already collected.
                for url in url_list(str(stored_meta.get("other_urls", ""))):
                    add_url(item.metadata, url)
                remaining.append(item)
            else:
                meta = updates.setdefault(stored_id, dict(stored_meta))
                for url in [str(item.metadata["url"])] + url_list(str(item.metadata["other_urls"])):
                    add_url(meta, url)
                dropped.append(item.id)
                copies += 1
        # A copy stored before D-045 (under its own id) would stay a duplicate: remove it.
        stale = [item_id for item_id in dropped if item_id not in updates and item_id not in stored_ids(stored)]
        if stale:
            self.collection.delete(ids=stale)
        if updates:
            self.collection.update(ids=list(updates), metadatas=list(updates.values()))
        return remaining, copies

    def _stored_by_key(self, keys: list[str]) -> dict[str, tuple[str, dict]]:
        """Stored items whose text_key is one of `keys`: key -> (id, metadata)."""
        found: dict[str, tuple[str, dict]] = {}
        for start in range(0, len(keys), UPSERT_BATCH):
            batch = keys[start:start + UPSERT_BATCH]
            if not batch:
                continue
            got = self.collection.get(where={"text_key": {"$in": batch}}, include=["metadatas"])
            for item_id, meta in zip(got["ids"], got["metadatas"]):
                found.setdefault(meta["text_key"], (item_id, meta))
        return found

    def search(
        self,
        question: str,
        k: int = config.RETRIEVAL_TOP_K,
        where: dict | None = None,
        group_duplicates: bool = True,
        key_term_bonus: float | None = None,
        min_notes: int | None = None,
    ) -> list[SearchHit]:
        """The `k` stored chunks and notes closest in meaning to `question`, best first.

        `where` is an optional ChromaDB filter on the labels, e.g.
        {"type": "note"} or {"topic": "DeepSeek"}. With `group_duplicates`,
        results repeating a better one (same meaning, numbers and names) are
        attached to it as `hit.similar`, so the k places hold different
        information (D-047). `key_term_bonus` (default from config) raises the
        score of results containing the question's names and numbers (D-048).
        `min_notes` (default from config) keeps that many of the k places for
        notes when matching notes exist, so long general chunks can't push
        every short note out (D-050).
        """
        bonus = config.KEY_TERM_BONUS if key_term_bonus is None else key_term_bonus
        min_notes = config.RETRIEVAL_MIN_NOTES if min_notes is None else min_notes
        if self.collection.count() == 0:
            return []
        vector = self.embedder.embed([question])[0]
        wanted = k * config.RETRIEVAL_CANDIDATES_FACTOR if (group_duplicates or bonus) else k
        hits = self._query(vector, wanted, where)
        if min_notes:
            # Notes rarely make the candidate list when there are many chunks: ask for them separately.
            seen = {(h.url, h.text) for h in hits}
            note_filter = {"type": "note"} if where is None else {"$and": [where, {"type": "note"}]}
            hits += [h for h in self._query(vector, min_notes * config.RETRIEVAL_CANDIDATES_FACTOR, note_filter)
                     if (h.url, h.text) not in seen]
        if bonus:
            terms = key_terms(question)
            for hit in hits:
                hit.score += bonus * key_term_share(terms, hit.text)
        hits.sort(key=lambda h: h.score, reverse=True)
        if group_duplicates:
            picked = group_near_duplicates(hits, k, config.NEAR_DUPLICATE_SIMILARITY)
        else:
            picked = hits[:k]
        if min_notes:
            picked = reserve_note_places(picked, hits, min_notes, config.NEAR_DUPLICATE_SIMILARITY, k)
        logger.debug("search %r: %d hit(s), best %.2f", question, len(picked), picked[0].score if picked else 0.0)
        return picked

    def _query(self, vector: list[float], n: int, where: dict | None) -> list[SearchHit]:
        """The `n` stored items closest to `vector` (matching `where`) as SearchHits."""
        try:
            found = self.collection.query(
                query_embeddings=[vector],
                n_results=n,
                where=where,
                include=["documents", "metadatas", "distances", "embeddings"],
            )
        except Exception as error:   # e.g. no item matches the filter
            logger.debug("query with %r failed: %s", where, error)
            return []
        return [
            SearchHit(
                text=text,
                score=1.0 - distance,      # ChromaDB's cosine distance = 1 - similarity
                similarity=1.0 - distance,
                type=str(meta.get("type", "")),
                url=str(meta.get("url", "")),
                title=str(meta.get("title", "")),
                other_urls=url_list(str(meta.get("other_urls", ""))),
                metadata=meta,
                embedding=[float(x) for x in vector],
            )
            for text, meta, distance, vector in zip(
                found["documents"][0], found["metadatas"][0], found["distances"][0], found["embeddings"][0])
        ]

    def forget_run(self, run_name: str, deleted: RunUsage, remaining: RunUsage) -> ForgetResult:
        """Remove the notes and page passages of a deleted run, keeping what
        the remaining runs still use (D-084).

        A note is removed when its text belongs to the deleted run and to no
        remaining run. A passage (chunk) is removed when one of its pages was
        read by the deleted run and none by a remaining run.

        A kept item loses every trace of the deleted run: pages only it read
        leave the item's URL list (the answer then cites a page a remaining
        research read), and the item takes the name and topic of a run that
        still uses it, so a topic filter no longer finds the deleted topic.
        """
        result = ForgetResult()
        stored = self.collection.get(include=["metadatas"])
        to_delete: list[str] = []
        relabel: dict[str, dict] = {}
        for item_id, meta in zip(stored["ids"], stored["metadatas"]):
            if meta.get("type") == "note":
                key = str(meta.get("text_key", ""))
                if key not in deleted.notes:
                    continue                          # not the deleted run's note
                owner = remaining.notes.get(key)
            else:
                urls = [str(meta.get("url", ""))] + url_list(str(meta.get("other_urls", "")))
                if not any(url in deleted.urls for url in urls):
                    continue                          # not a page the deleted run read
                owner = next((remaining.urls[url] for url in urls if url in remaining.urls), None)
            if owner is None:
                to_delete.append(item_id)
                if meta.get("type") == "note":
                    result.notes += 1
                else:
                    result.chunks += 1
                continue
            result.kept += 1
            new_meta = self._without_run(meta, run_name, owner, deleted, remaining)
            if new_meta != meta:
                relabel[item_id] = new_meta
        for start in range(0, len(to_delete), UPSERT_BATCH):
            self.collection.delete(ids=to_delete[start:start + UPSERT_BATCH])
        if relabel:
            self.collection.update(ids=list(relabel), metadatas=list(relabel.values()))
        result.relabelled = len(relabel)
        logger.info("knowledge base: run %r forgotten: %d notes and %d chunks removed, %d kept "
                    "(used by another run), %d relabelled", run_name, result.notes, result.chunks,
                    result.kept, result.relabelled)
        return result

    @staticmethod
    def _without_run(meta: dict, run_name: str, owner: tuple[str, str],
                     deleted: RunUsage, remaining: RunUsage) -> dict:
        """A kept item's labels with the deleted run taken out (see forget_run)."""
        meta = dict(meta)
        urls = [str(meta.get("url", ""))] + url_list(str(meta.get("other_urls", "")))
        kept_urls = [url for url in urls if url not in deleted.urls or url in remaining.urls]
        if kept_urls and kept_urls != urls:
            # Put a page a remaining research read first: it becomes the cited source.
            kept_urls.sort(key=lambda url: url not in remaining.urls)
            meta["url"], meta["other_urls"] = kept_urls[0], " ".join(kept_urls[1:])
            meta["title"] = remaining.titles.get(kept_urls[0], meta.get("title", ""))
        if meta.get("run") == run_name:
            meta["run"], meta["topic"] = owner
        return meta

    def count(self) -> int:
        """How many items (chunks + notes) are stored."""
        return self.collection.count()

    def counts(self) -> dict[str, int]:
        """How many notes and chunks are stored."""
        return {kind: len(self.collection.get(where={"type": kind}, include=[])["ids"])
                for kind in ("note", "chunk")}
