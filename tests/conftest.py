"""Shared test setup. Runs before any test module imports the agent's code."""
import os

# Tests must give the same results on every machine, whatever is in the user's
# settings.toml (D-076): point the agent at a settings file that doesn't exist.
os.environ["RESEARCH_AGENT_SETTINGS"] = os.path.join(os.path.dirname(__file__), "no-settings.toml")


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def separate_library_file(tmp_path, monkeypatch):
    """Every test gets its own names-and-pins file (D-085), never the real data/library.json."""
    from research_agent import config
    monkeypatch.setattr(config, "LIBRARY_FILE", tmp_path / "library.json")
    monkeypatch.setattr(config, "USERS_FILE", tmp_path / "users.db")
