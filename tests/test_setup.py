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


@pytest.mark.parametrize("name", ["torch", "transformers", "sentence_transformers"])
def test_the_agent_does_not_import_pytorch_libraries(name: str) -> None:
    """They took ~23 s to import (C-027) and were removed (D-079): no code may need them again."""
    for path in __import__("pathlib").Path("research_agent").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert f"import {name}" not in text and f"from {name}" not in text, path
