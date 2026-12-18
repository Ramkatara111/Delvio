"""Smoke tests for the project setup.

A "smoke test" is a quick check that the basics work before testing details:
here, that our packages and the libraries we depend on can be imported.
"""
import importlib

import pytest

# Every sub-package of our project (see D-016 in DECISIONS.md).
PROJECT_PACKAGES = [
    "research_agent",
    "research_agent.tools",
    "research_agent.agent",
    "research_agent.report",
    "research_agent.knowledge",
    "research_agent.qa",
    "research_agent.api",
]

# Import names of the libraries in requirements.txt.
# (The install name can differ: "google-genai" is imported as "google.genai".)
THIRD_PARTY_LIBRARIES = [
    "google.genai",
    "tavily",
    "torch",
    "sentence_transformers",
    "chromadb",
    "onnxruntime",
    "tokenizers",
    "huggingface_hub",
    "numpy",
    "dotenv",
    "requests",
    "trafilatura",
    "httpx2",
    "pypdf",
    "py3langid",
    "pydantic",
]


@pytest.mark.parametrize("name", PROJECT_PACKAGES)
def test_project_package_imports(name: str) -> None:
    """Each project package can be imported and describes itself."""
    module = importlib.import_module(name)
    assert module.__doc__, f"{name} should have a docstring explaining its job"


@pytest.mark.parametrize("name", THIRD_PARTY_LIBRARIES)
def test_library_is_installed(name: str) -> None:
    """Each required library is installed in the virtual environment."""
    importlib.import_module(name)


def test_torch_is_cpu_build() -> None:
    """We installed the CPU-only PyTorch build on purpose (D-015)."""
    import torch

    assert "+cpu" in torch.__version__
