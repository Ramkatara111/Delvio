"""Project settings in one place.

Every other module imports its settings (paths, model names, API keys) from
here, so changing a value means editing one line instead of hunting through
the code. See CLAUDE.md: "Configuration in one config place".
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# --- Paths -------------------------------------------------------------------
# This file is research_agent/config.py, so the project root is two levels up.
# Building paths from here means the program works no matter which folder it
# is started from.
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
ENV_FILE: Path = PROJECT_ROOT / ".env"
REPORTS_DIR: Path = PROJECT_ROOT / "reports"
DATA_DIR: Path = PROJECT_ROOT / "data"  # created later; git-ignored

# Read the .env file into environment variables. We pass the exact path
# (see CHALLENGES.md C-002). Keys already set in the environment win.
load_dotenv(ENV_FILE)

# --- LLM ---------------------------------------------------------------------
# Main model: Google's recommended model for new free-tier users (D-018).
GEMINI_MODEL: str = "gemini-3.8-flash"
# Older but fast model that also works on the free tier. Used as a fallback
# once the LLM client gets retry logic in Phase 1.
GEMINI_FALLBACK_MODEL: str = "gemini-2.5-flash"


class MissingAPIKeyError(RuntimeError):
    """Raised when a required API key is not set in .env."""


def get_api_key(name: str) -> str:
    """Return the API key called `name` from the environment.

    Raises MissingAPIKeyError with setup instructions if it is missing,
    instead of failing later with a confusing error from the API.
    """
    value = os.environ.get(name, "").strip()
    if not value:
        raise MissingAPIKeyError(
            f"{name} is not set. Open {ENV_FILE} and add a line like "
            f"'{name}=your-key' (see .env.example)."
        )
    return value
