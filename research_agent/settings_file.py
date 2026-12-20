"""Optional user settings from settings.toml (Phase 8, D-076).

config.py holds every setting with its default and the reason for it. A few
of them are things a user may want to change without editing Python code,
such as the Gemini model or how many sub-questions a research has. Those can be
set in `settings.toml` in the project folder (see settings.example.toml):

    [research]
    questions = 3
    pages_per_question = 2

TOML is a simple text format for settings ("key = value" under [sections]);
Python reads it with the built-in `tomllib`, so no extra package is needed.

Only the settings listed in SETTINGS below can be changed this way, each with
a type and allowed range. A missing file changes nothing. An unknown name,
wrong type or out-of-range value raises SettingsError with a clear message,
because a typo silently ignored ("qestions = 3") is worse than an error.

This module must not import config: config imports it.
"""
from __future__ import annotations

import difflib
import tomllib
from dataclasses import dataclass
from pathlib import Path


class SettingsError(ValueError):
    """settings.toml can't be used: bad syntax, unknown name, wrong type or value."""


@dataclass(frozen=True)
class Setting:
    """One setting a user may change: where it lives in config.py and what is allowed."""

    name: str              # the config.py name it changes, e.g. "PLAN_MAX_QUESTIONS"
    kind: type             # int, float, str or list (a list of names in quotes)
    help: str              # shown by `.\\agent settings`
    low: float | None = None
    high: float | None = None


# "section.key" in settings.toml -> the config.py setting it changes.
SETTINGS: dict[str, Setting] = {
    "gemini.model": Setting("GEMINI_MODEL", str, "main Gemini model"),
    "gemini.fallback_model": Setting("GEMINI_FALLBACK_MODEL", str, "used when the main model is busy or out of quota"),
    "gemini.daily_limit": Setting("GEMINI_DAILY_LIMIT", int, "free Gemini calls per day (for the quota check)", 1, 100_000),
    "research.questions": Setting("PLAN_MAX_QUESTIONS", int, "sub-questions per research", 1, 10),
    "research.pages_per_question": Setting("RESEARCH_PAGES_PER_QUESTION", int, "pages read per search round", 1, 10),
    "research.max_rounds_per_question": Setting("RESEARCH_MAX_ROUNDS_PER_QUESTION", int, "search rounds per sub-question", 1, 5),
    "research.min_sources_per_question": Setting("RESEARCH_MIN_SOURCES_PER_QUESTION", int, "sources needed before a sub-question counts as answered", 1, 10),
    "research.max_searches": Setting("RESEARCH_MAX_SEARCHES", int, "web searches per run, at most", 1, 100),
    "research.max_llm_calls": Setting("RESEARCH_MAX_LLM_CALLS", int, "Gemini calls per run for research, at most", 1, 300),
    "search.results_per_query": Setting("SEARCH_MAX_RESULTS", int, "results per web search", 1, 20),
    "search.monthly_limit": Setting("TAVILY_MONTHLY_LIMIT", int, "free web searches per month (for the quota check)", 1, 1_000_000),
    "knowledge.top_k": Setting("RETRIEVAL_TOP_K", int, "passages found for a question", 2, 30),
    "knowledge.page_cache_days": Setting("PAGE_CACHE_MAX_AGE_DAYS", int, "reuse a saved page if younger than this (0 = always download)", 0, 365),
    "answers.research_questions": Setting("QA_RESEARCH_QUESTIONS", int, "sub-questions of the small research offered by ask", 1, 10),
    "answers.research_pages": Setting("QA_RESEARCH_PAGES", int, "pages per round of that small research", 1, 10),
    "server.port": Setting("API_PORT", int, "port of .\\agent serve", 1024, 65535),
    "command_line.user": Setting("CLI_USER", str, "website account the command line works in (unset = the old shared folders)"),
    "limits.research_per_day": Setting("DAILY_RESEARCH_LIMIT", int, "research runs each website user may start per day", 0, 100),
    "limits.questions_per_day": Setting("DAILY_QUESTION_LIMIT", int, "questions (photo questions too) each website user may ask per day", 0, 1000),
    "limits.unlimited": Setting("UNLIMITED_USERS", list, "website accounts with no daily limits, e.g. [\"ram\"]"),
}


def read_settings(path: Path) -> dict[str, object]:
    """The settings in `path`, checked, as {config name: value}. {} if there is no file.

    Raises SettingsError for bad syntax, unknown names, wrong types or values.
    """
    if not path.exists():
        return {}
    try:
        with path.open("rb") as file:
            data = tomllib.load(file)
    except tomllib.TOMLDecodeError as error:
        raise SettingsError(f"{path.name}: {error}") from None

    found: dict[str, object] = {}
    for section, values in data.items():
        if not isinstance(values, dict):
            raise SettingsError(f"{path.name}: '{section} = ...' must be inside a [section], "
                                f"e.g. [research] then questions = 3")
        for key, value in values.items():
            full = f"{section}.{key}"
            setting = SETTINGS.get(full)
            if setting is None:
                raise SettingsError(f"{path.name}: unknown setting '{full}'.{did_you_mean(full)}")
            found[setting.name] = checked(full, setting, value, path.name)
    return found


def checked(full: str, setting: Setting, value: object, file_name: str) -> object:
    """`value` if it has the right type and range, else SettingsError."""
    if setting.kind is int and (isinstance(value, bool) or not isinstance(value, int)):
        raise SettingsError(f"{file_name}: '{full}' must be a whole number, like {full.split('.')[1]} = 3 "
                            f"(got {value!r}).")
    if setting.kind is list:
        if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
            raise SettingsError(f"{file_name}: '{full}' must be a list of names in quotes, like "
                                f"{full.split('.')[1]} = [\"ram\"].")
        return [item.strip().lower() for item in value]
    if setting.kind is str and (not isinstance(value, str) or not value.strip()):
        raise SettingsError(f"{file_name}: '{full}' must be text in quotes, like model = \"gemini-2.5-flash\".")
    if setting.low is not None and setting.high is not None and not setting.low <= value <= setting.high:
        raise SettingsError(f"{file_name}: '{full}' must be between {setting.low:g} and {setting.high:g} "
                            f"(got {value}).")
    return value.strip() if isinstance(value, str) else value


def did_you_mean(full: str) -> str:
    close = difflib.get_close_matches(full, SETTINGS, n=1, cutoff=0.6)
    if close:
        return f" Did you mean '{close[0]}'?"
    return " Run '.\\agent settings' to see every setting."


def apply_settings(namespace: dict, path: Path) -> dict[str, tuple[object, object]]:
    """Change the settings in `namespace` (config.py's globals) to those in `path`.

    Returns {config name: (default, new value)} for what was set. config.py
    calls this once, at import, before any other module reads a setting.
    """
    changes = read_settings(path)
    applied = {name: (namespace.get(name), value) for name, value in changes.items()}
    namespace.update(changes)
    return applied
