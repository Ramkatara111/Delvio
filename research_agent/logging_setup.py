"""Logging: a detailed record of every step the agent takes, saved to a file.

Two kinds of output exist in this project:

- **progress** messages (the `progress=` callback): short lines for the person
  watching, e.g. "took 8 notes". The CLI and the web app show these.
- **log** records (Python's `logging` module): the full detail for whoever
  debugs a run later - every LLM call with model, tokens and time, every
  search with its URLs, every page with its size and language, every
  decision with its reasoning.

Library code only *writes* log records (`logger = logging.getLogger(__name__)`
at the top of a module, then `logger.info(...)`). It never decides where
they go. A program (a script, the CLI, the API server) calls `setup_logging`
once at start-up to send them to a file.

    from research_agent.logging_setup import setup_logging
    log_file = setup_logging(topic="DeepSeek")   # logs/20261217-104205_deepseek.log

Safety: a filter replaces any API key value with *** before a record is
written, so a key can never end up in a log file (CLAUDE.md).
"""
import logging
import os
import re
from datetime import datetime
from pathlib import Path

from research_agent import config

# The name every logger in this project starts with ("research_agent.llm", ...).
ROOT_LOGGER_NAME = "research_agent"

LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"
LOG_DATE_FORMAT = "%H:%M:%S"

# Environment variables that hold secrets; their values are hidden in logs.
SECRET_ENV_NAMES = ("GEMINI_API_KEY", "TAVILY_API_KEY", "GROQ_API_KEY", "GOOGLE_API_KEY")


class SecretFilter(logging.Filter):
    """Replaces known secret values with *** in every log record.

    A safety net: our code never logs keys on purpose, but an error message
    from a library might contain one.
    """

    def __init__(self, secrets: list[str] | None = None) -> None:
        super().__init__()
        if secrets is None:
            secrets = [os.environ.get(name, "") for name in SECRET_ENV_NAMES]
        # Very short values are not real keys and would hide normal text.
        self.secrets = [s.strip() for s in secrets if s and len(s.strip()) >= 8]

    def redact(self, text: str) -> str:
        """Return `text` with every secret replaced by ***."""
        for secret in self.secrets:
            text = text.replace(secret, "***")
        return text

    def filter(self, record: logging.LogRecord) -> bool:
        if self.secrets:
            # Build the final message once, hide secrets, then freeze it.
            record.msg = self.redact(record.getMessage())
            record.args = None
            if record.exc_info and not record.exc_text:
                record.exc_text = logging.Formatter().formatException(record.exc_info)
            if record.exc_text:
                record.exc_text = self.redact(record.exc_text)
        return True  # never drop a record, only clean it


def log_file_name(topic: str, when: datetime | None = None) -> str:
    """e.g. '20261217-104205_tell-me-everything-about-deepseek.log' (same style as run files)."""
    when = when or datetime.now()
    slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")[:50].rstrip("-") or "research"
    return f"{when:%Y%m%d-%H%M%S}_{slug}.log"


def setup_logging(
    topic: str = "research",
    folder: Path = config.LOGS_DIR,
    level: int = logging.DEBUG,
) -> Path:
    """Send this project's log records to a new file in `folder`. Returns its path.

    Calling it again (e.g. a second run in the same program) replaces the
    previous file handler, so each run gets its own file.
    """
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / log_file_name(topic)

    logger = logging.getLogger(ROOT_LOGGER_NAME)
    logger.setLevel(level)
    logger.propagate = False   # don't also print to the console via the root logger
    for old in list(logger.handlers):
        logger.removeHandler(old)
        old.close()

    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(logging.Formatter(LOG_FORMAT, LOG_DATE_FORMAT))
    handler.addFilter(SecretFilter())
    logger.addHandler(handler)
    return path
