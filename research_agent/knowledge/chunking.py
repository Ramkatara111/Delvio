"""Cut page text into overlapping chunks for the knowledge base (D-042).

Why chunks? An embedding sums up a text's meaning in a few hundred numbers.
For a whole page that becomes a blurry average; a small piece stays "about"
one thing, so a question about a detail finds it. And the embedding model
(all-MiniLM-L6-v2) reads at most 256 tokens (~190 words) and ignores the
rest, so a chunk must fit in that window.

How:
1. Split the text into sentences (and paragraphs).
2. Pack whole sentences into a chunk until the next one would make it longer
   than `max_length` tokens, counted with the embedding model's own tokenizer
   (C-017: counting words was badly wrong). A chunk never cuts a sentence in
   half, except a single sentence that is too long on its own.
3. Start the next chunk with the last sentences of the previous one, up to
   `overlap` tokens, so a fact on the boundary is whole in at least one chunk.

    chunks = chunk_text(page.text)          # -> list[Chunk]
    chunks = chunk_page(page)               # same, plus the page's URL and title
"""
import functools
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

from research_agent import config
from research_agent.tools.fetch import Page

logger = logging.getLogger(__name__)

# A sentence ends at . ! or ? followed by space and something that can start
# a sentence (capital letter, digit, quote, bracket).
_SENTENCE_END = re.compile(r"(?<=[.!?])[\"')\]]?\s+(?=[A-Z0-9\"“'(\[])")

# A piece ending in an abbreviation ("U.S.", "Dr.", "e.g.") is not a sentence
# end: it is joined to the next piece again.
_ABBREVIATION_END = re.compile(
    r"(\b(?:[A-Za-z]\.){2,}|\b(?:Mr|Mrs|Ms|Dr|Prof|Sr|Jr|St|Inc|Ltd|Co|Corp|vs|etc|No|Fig|approx)\.)$"
)


@dataclass
class Chunk:
    """One piece of a page's text."""

    text: str
    index: int              # 0, 1, 2, ... in the page
    size: int               # length as measured when chunking (model tokens by default)
    word_count: int
    url: str = ""           # the page it came from (set by chunk_page)
    title: str = ""


def split_sentences(text: str) -> list[str]:
    """Paragraphs, then sentences inside them; empty pieces are dropped."""
    sentences = []
    for paragraph in text.split("\n"):
        paragraph = " ".join(paragraph.split())
        if not paragraph:
            continue
        pieces = [s.strip() for s in _SENTENCE_END.split(paragraph) if s.strip()]
        merged: list[str] = []
        for piece in pieces:
            if merged and _ABBREVIATION_END.search(merged[-1]):
                merged[-1] += " " + piece      # "The U.S." + "Senate held hearings!"
            else:
                merged.append(piece)
        sentences += merged
    return sentences


def count_words(text: str) -> int:
    """The simplest length measure: words. Used by the tests."""
    return len(text.split())


def quiet_model_library() -> None:
    """Keep the Hugging Face libraries' own messages out of the agent's output (C-023).

    They print progress bars ("Loading weights: 100%") and notices while
    loading the model; the agent's logs already say what is happening.
    """
    import logging as std_logging

    from huggingface_hub.utils import disable_progress_bars
    from transformers.utils import logging as transformers_logging

    disable_progress_bars()
    transformers_logging.disable_progress_bar()
    transformers_logging.set_verbosity_error()
    std_logging.getLogger("huggingface_hub").setLevel(std_logging.ERROR)


T = TypeVar("T")


def load_local_first(load: Callable[[bool], T], what: str) -> T:
    """Load a model from the local download only; download it just the first time.

    `load(local_files_only)` does the loading. Trying the local copy first
    means no request to the Hugging Face website on every start (that check
    printed "unauthenticated requests to the HF Hub" warnings, C-023).
    """
    quiet_model_library()
    try:
        return load(True)
    except (OSError, ValueError) as error:      # not downloaded yet
        logger.info("%s is not downloaded yet (%s): downloading it once", what, type(error).__name__)
    try:
        return load(False)
    except (OSError, ValueError) as error:
        logger.error("could not download %s: %s", what, error)
        raise config.ModelDownloadError(
            f"{what[:1].upper()}{what[1:]} isn't on this computer yet and couldn't be downloaded "
            f"({type(error).__name__}). Check your internet connection: it is downloaded "
            "once (about 90 MB), on first use."
        ) from error


@functools.cache
def model_token_counter(model_name: str = config.EMBEDDING_MODEL) -> Callable[[str], int]:
    """A function counting tokens exactly as the embedding model sees them.

    Loaded once (cached) from the local Hugging Face cache; `transformers` is
    imported here, not at the top, because it is slow to import.
    """
    from transformers import AutoTokenizer

    tokenizer = load_local_first(
        lambda local_only: AutoTokenizer.from_pretrained(model_name, local_files_only=local_only),
        f"the tokenizer of {model_name}",
    )
    tokenizer.model_max_length = 10**9    # we only count; don't warn about long texts

    def count_tokens(text: str) -> int:
        return len(tokenizer(text, add_special_tokens=False)["input_ids"])

    return count_tokens


def _split_long(sentence: str, max_length: int, length: Callable[[str], int]) -> list[str]:
    """Cut a sentence longer than max_length into pieces, word by word."""
    pieces: list[str] = []
    current: list[str] = []
    for word in sentence.split():
        if current and length(" ".join(current + [word])) > max_length:
            pieces.append(" ".join(current))
            current = []
        current.append(word)
    if current:
        pieces.append(" ".join(current))
    return pieces


def chunk_text(
    text: str,
    max_length: int = config.CHUNK_MAX_TOKENS,
    overlap: int = config.CHUNK_OVERLAP_TOKENS,
    length: Callable[[str], int] | None = None,
) -> list[Chunk]:
    """Cut `text` into chunks of whole sentences, each at most `max_length`
    long and starting with up to `overlap` from the end of the previous one.

    `length` measures a piece of text; by default the embedding model's tokens
    (C-017). Tests pass `count_words` to stay fast and offline.
    """
    if overlap >= max_length:
        raise ValueError("overlap must be smaller than max_length")
    length = length or model_token_counter()

    # Each sentence with its length, measured once.
    sized: list[tuple[str, int]] = []
    for sentence in split_sentences(text):
        size = length(sentence)
        if size > max_length:
            sized += [(piece, length(piece)) for piece in _split_long(sentence, max_length, length)]
        else:
            sized.append((sentence, size))

    chunks: list[list[tuple[str, int]]] = []
    current: list[tuple[str, int]] = []
    new_in_current = 0                    # sentences not carried over from the previous chunk
    for sentence, size in sized:
        if current and total(current) + size > max_length:
            chunks.append(current)
            current = overlap_tail(current, overlap)
            new_in_current = 0
            # A long sentence may not fit next to the overlap: drop overlap as needed.
            while current and total(current) + size > max_length:
                current = current[1:]
        current.append((sentence, size))
        new_in_current += 1
    if current and new_in_current:        # skip a last chunk that is only overlap
        chunks.append(current)

    return [
        Chunk(text=" ".join(s for s, _ in c), index=i, size=total(c),
              word_count=sum(count_words(s) for s, _ in c))
        for i, c in enumerate(chunks)
    ]


def total(sized: list[tuple[str, int]]) -> int:
    """Total length of (sentence, length) pairs."""
    return sum(size for _, size in sized)


def overlap_tail(sized: list[tuple[str, int]], overlap: int) -> list[tuple[str, int]]:
    """The last whole sentences of a chunk, together at most `overlap` long."""
    tail: list[tuple[str, int]] = []
    for item in reversed(sized):
        if total(tail) + item[1] > overlap:
            break
        tail.insert(0, item)
    return tail


def chunk_page(page: Page, **options) -> list[Chunk]:
    """Chunks of a page's full text, each with the page's URL and title.
    `options` are passed to chunk_text (max_length, overlap, length)."""
    chunks = chunk_text(page.text, **options)
    for chunk in chunks:
        chunk.url, chunk.title = page.final_url, page.title
    return chunks
