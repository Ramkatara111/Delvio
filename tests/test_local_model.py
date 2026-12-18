"""Tests for research_agent.knowledge.local_model: the embedding model run by ONNX Runtime (C-027)."""
import json
import subprocess
import sys

import numpy as np
import pytest

from research_agent.knowledge import local_model
from research_agent.knowledge.local_model import MODEL_FILES, OnnxEmbeddingModel, mean_pool, model_folder


# --- Offline -----------------------------------------------------------------

def test_mean_pool_averages_real_tokens_and_ignores_padding() -> None:
    tokens = np.array([[[2.0, 0.0], [0.0, 2.0], [99.0, 99.0]]])   # 2 real tokens + 1 padding
    mask = np.array([[1, 1, 0]])
    (vector,) = mean_pool(tokens, mask)
    assert vector == pytest.approx([2 ** -0.5, 2 ** -0.5])        # average (1, 1), scaled to length 1


def test_mean_pool_gives_length_one_vectors() -> None:
    rng = np.random.default_rng(0)
    vectors = mean_pool(rng.normal(size=(3, 5, 4)), np.ones((3, 5), dtype=np.int64))
    assert np.linalg.norm(vectors, axis=1) == pytest.approx([1.0, 1.0, 1.0])


def fake_hub(monkeypatch, tmp_path, on_disk: bool) -> list[tuple[str, bool]]:
    """Replace the Hugging Face download function; return the requests it gets."""
    import huggingface_hub

    asked: list[tuple[str, bool]] = []

    def hf_hub_download(repo, name, local_files_only):
        asked.append((name, local_files_only))
        if local_files_only and not on_disk:
            raise FileNotFoundError(name)            # what the library raises: not downloaded
        return str(tmp_path / name)

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", hf_hub_download)
    model_folder.cache_clear()
    return asked


def test_model_files_come_from_the_local_copy_without_asking_the_website(monkeypatch, tmp_path) -> None:
    asked = fake_hub(monkeypatch, tmp_path, on_disk=True)
    assert model_folder("test/model-a") == tmp_path
    assert asked == [(name, True) for name in MODEL_FILES]         # local only: no download
    model_folder.cache_clear()


def test_missing_model_files_are_downloaded_once(monkeypatch, tmp_path) -> None:
    asked = fake_hub(monkeypatch, tmp_path, on_disk=False)
    model_folder("test/model-b")
    model_folder("test/model-b")                                   # cached: not asked again
    assert asked[-len(MODEL_FILES):] == [(name, False) for name in MODEL_FILES]
    assert len(asked) == 1 + len(MODEL_FILES)                      # 1 failed local try, then the download
    model_folder.cache_clear()


def test_a_model_with_another_pooling_is_refused(tmp_path) -> None:
    (tmp_path / "1_Pooling").mkdir()
    (tmp_path / "1_Pooling" / "config.json").write_text(json.dumps({"pooling_mode_mean_tokens": False}))
    with pytest.raises(ValueError, match="mean pooling"):
        OnnxEmbeddingModel(tmp_path)


# --- Live: the real model (no API quota; needs the model files) ---------------

SENTENCES = [
    "DeepSeek was founded in July 2023 by Liang Wenfeng.",
    "Who started DeepSeek?",
    "Python 3.14 makes the free-threaded build officially supported, with __annotate__ functions.",
    "Lithium-ion batteries power most electric cars sold in India. " * 30,   # longer than the 256-token window
]


@pytest.mark.live
def test_onnx_vectors_equal_the_pytorch_ones() -> None:
    """The same model run two ways must give the same vectors (C-027)."""
    pytest.importorskip("sentence_transformers")
    from sentence_transformers import SentenceTransformer

    onnx = local_model.load_embedding_model()
    torch_model = SentenceTransformer(str(model_folder()), device="cpu")
    ours = np.array(onnx.encode(SENTENCES))
    theirs = torch_model.encode(SENTENCES, normalize_embeddings=True)
    assert ours.shape == (4, 384)
    assert (ours * theirs).sum(axis=1) == pytest.approx([1.0] * 4, abs=1e-5)


@pytest.mark.live
def test_token_counts_equal_the_transformers_tokenizer() -> None:
    pytest.importorskip("transformers")
    from transformers import AutoTokenizer

    count = local_model.model_token_counter()
    reference = AutoTokenizer.from_pretrained(str(model_folder()))
    reference.model_max_length = 10**9
    for text in SENTENCES:
        assert count(text) == len(reference(text, add_special_tokens=False)["input_ids"])


@pytest.mark.live
def test_embedding_does_not_load_pytorch() -> None:
    """The point of C-027: answering a question must not import torch (~26 s)."""
    code = (
        "import sys\n"
        "from research_agent.knowledge.embeddings import Embedder\n"
        "from research_agent.knowledge.chunking import chunk_text\n"
        "Embedder().embed([c.text for c in chunk_text('DeepSeek was founded in 2023. ' * 50)])\n"
        "print(sorted(m for m in ('torch', 'transformers', 'sentence_transformers') if m in sys.modules))\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=300, check=True)
    assert out.stdout.strip() == "[]"
