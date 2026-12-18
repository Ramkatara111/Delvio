"""The local embedding model's files, and running the model with ONNX Runtime (C-027, D-078).

The embedding model (all-MiniLM-L6-v2) is the same as before; only the
program that runs it changed. sentence-transformers runs it with PyTorch,
which took ~26 seconds just to import on this laptop, before every first
question. ONNX Runtime runs the same model, exported by its authors to the
ONNX file format, and loads in about a second. Its vectors are the same:
all 4,744 stored texts gave the same vector (similarity 1.000000).

Running the model takes four steps, which sentence-transformers used to do
for us:
1. the tokenizer turns each text into token numbers (max 256 tokens);
2. the model turns each token into a vector of 384 numbers;
3. mean pooling: the text's vector is the average of its tokens' vectors
   (padding tokens, added to make a batch rectangular, are left out);
4. normalising: the vector is scaled to length 1, so similarity is a dot product.
"""
import functools
import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from research_agent import config

logger = logging.getLogger(__name__)

# The model's files we use (from the model's page on Hugging Face). The
# PyTorch weights (model.safetensors) are not needed any more.
MODEL_FILES = (
    "tokenizer.json",               # how text is split into tokens
    "sentence_bert_config.json",    # max_seq_length: the 256-token window
    "1_Pooling/config.json",        # how token vectors become one text vector
    "onnx/model.onnx",              # the model itself, ~90 MB
)


def quiet_model_library() -> None:
    """Keep the Hugging Face library's own messages out of the agent's output (C-023).

    It prints progress bars and notices while downloading; the agent's logs
    already say what is happening.
    """
    from huggingface_hub.utils import disable_progress_bars

    disable_progress_bars()
    logging.getLogger("huggingface_hub").setLevel(logging.ERROR)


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
def model_folder(model_name: str = config.EMBEDDING_MODEL) -> Path:
    """The local folder holding the model's files; downloads missing ones once."""
    from huggingface_hub import hf_hub_download

    def files(local_only: bool) -> Path:
        paths = [hf_hub_download(model_name, name, local_files_only=local_only) for name in MODEL_FILES]
        return Path(paths[0]).parent

    return load_local_first(files, f"the embedding model {model_name}")


def mean_pool(token_vectors, mask):
    """Steps 3 and 4: average each text's real tokens, then scale to length 1.

    `token_vectors` has shape (texts, tokens, numbers); `mask` (texts, tokens)
    is 1 for a real token and 0 for padding.
    """
    import numpy as np

    weights = mask[..., None].astype(np.float32)
    mean = (token_vectors * weights).sum(axis=1) / np.clip(weights.sum(axis=1), 1e-9, None)
    length = np.linalg.norm(mean, axis=1, keepdims=True)
    return mean / np.clip(length, 1e-12, None)


class OnnxEmbeddingModel:
    """The embedding model run by ONNX Runtime: text in, normalised vectors out."""

    def __init__(self, folder: Path) -> None:
        import onnxruntime
        from tokenizers import Tokenizer

        pooling = json.loads((folder / "1_Pooling" / "config.json").read_text(encoding="utf-8"))
        if not pooling.get("pooling_mode_mean_tokens"):
            # mean_pool() is the only pooling we implement; another model may need another
            raise ValueError(f"{folder}: this model does not use mean pooling")
        settings = json.loads((folder / "sentence_bert_config.json").read_text(encoding="utf-8"))
        self.max_seq_length: int = int(settings["max_seq_length"])
        self._dimension = int(pooling["word_embedding_dimension"])

        self._tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self._tokenizer.enable_truncation(self.max_seq_length)   # the model's window
        self._tokenizer.enable_padding()                          # same length within a batch

        options = onnxruntime.SessionOptions()
        options.log_severity_level = 3          # errors only
        self._session = onnxruntime.InferenceSession(
            str(folder / "onnx" / "model.onnx"), options, providers=["CPUExecutionProvider"],
        )
        self._input_names = {item.name for item in self._session.get_inputs()}

    def get_sentence_embedding_dimension(self) -> int:
        """How many numbers each vector has (384)."""
        return self._dimension

    def encode(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        """One normalised vector per text, in order, `batch_size` texts at a time."""
        vectors: list[list[float]] = []
        for start in range(0, len(texts), batch_size):
            vectors.extend(self._encode_batch(texts[start:start + batch_size]))
        return vectors

    def _encode_batch(self, texts: list[str]) -> list[list[float]]:
        import numpy as np

        encodings = self._tokenizer.encode_batch(texts)                       # step 1
        ids = np.array([e.ids for e in encodings], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encodings], dtype=np.int64)
        inputs = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        token_vectors = self._session.run(                                      # step 2
            None, {name: value for name, value in inputs.items() if name in self._input_names},
        )[0]
        return mean_pool(token_vectors, mask).tolist()                          # steps 3 and 4


def load_embedding_model(model_name: str = config.EMBEDDING_MODEL) -> OnnxEmbeddingModel:
    """The embedding model, from the local copy (downloaded once, ~90 MB)."""
    return OnnxEmbeddingModel(model_folder(model_name))


@functools.cache
def model_token_counter(model_name: str = config.EMBEDDING_MODEL) -> Callable[[str], int]:
    """A function counting tokens exactly as the embedding model sees them.

    Loaded once (cached). Uses the model's own tokenizer file, without the
    special start and end tokens and without cutting long texts (C-017).
    """
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(model_folder(model_name) / "tokenizer.json"))
    tokenizer.no_truncation()       # we only count: never cut the text
    tokenizer.no_padding()

    def count_tokens(text: str) -> int:
        return len(tokenizer.encode(text, add_special_tokens=False).ids)

    return count_tokens
