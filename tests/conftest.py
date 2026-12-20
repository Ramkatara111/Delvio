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
    monkeypatch.setattr(config, "USERS_DATA_DIR", tmp_path / "users")
    monkeypatch.setattr(config, "KNOWLEDGE_DIR", tmp_path / "knowledge")
    # A safety net (C-036): code that reads these settings while running writes to the test's
    # temporary folder, never to the real data/ and reports/ folders.
    for name, folder in (("RUNS_DIR", "runs"), ("PAGES_DIR", "pages"), ("REPORTS_DIR", "reports"),
                         ("CLAIM_BACKUP_DIR", "backup-before-accounts")):
        monkeypatch.setattr(config, name, tmp_path / folder)
