"""Record what the agent spends: Gemini calls, tokens and web searches (D-074).

Everything is free, but the free tiers have limits: 500 Gemini requests a
day (reset at midnight Pacific time, ~13:30 IST) and 1,000 Tavily searches a
month. Each real call adds one line to `data/usage.jsonl` (a "ledger"):

    {"time": "2026-12-18T08:16:05+00:00", "kind": "gemini", "model": "gemini-2.5-flash",
     "purpose": "_LLMNotes", "prompt_tokens": 5210, "reply_tokens": 380}
    {"time": "2026-12-18T08:16:07+00:00", "kind": "search", "query": "deepseek v3 cost"}
    {"time": "2026-12-19T08:16:09+00:00", "kind": "gemini", "model": "gemini-2.5-flash",
     "purpose": "_LLMNotes", "failed": "503 UNAVAILABLE"}

A failed try is recorded too (C-032): Google counts every request towards the
daily limit, also the ones that only got "busy, try again".

From it, the agent can say what one run cost and how much is left today,
and refuse to start research that would run out half-way (C-016).

Only real calls are recorded: tests use fake clients, which never write here.
A try that never reached Google (no connection) is not recorded.
Calls made outside this project (e.g. in AI Studio) are not seen, so the
"left today" numbers are estimates.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from research_agent import config

logger = logging.getLogger(__name__)

GEMINI = "gemini"
SEARCH = "search"
# Google resets the free daily limits at midnight Pacific time.
QUOTA_DAY_ZONE = ZoneInfo("America/Los_Angeles")


@dataclass
class Usage:
    """What was spent in some period."""

    gemini_calls: int = 0      # requests Gemini answered
    prompt_tokens: int = 0
    reply_tokens: int = 0
    searches: int = 0
    failed_tries: int = 0      # requests that failed ("busy", timeouts...): Google counts them too (C-032)

    @property
    def gemini_requests(self) -> int:
        """Every request Google received: what its daily limit counts."""
        return self.gemini_calls + self.failed_tries

    def describe(self) -> str:
        """e.g. '35 Gemini calls + 12 failed tries (52,310 tokens in, 9,120 out), 9 web searches'."""
        failed = f" + {self.failed_tries} failed tries" if self.failed_tries else ""
        return (f"{self.gemini_calls} Gemini calls{failed} ({self.prompt_tokens:,} tokens in, "
                f"{self.reply_tokens:,} out), {self.searches} web searches")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class UsageLedger:
    """Appends one JSON line per real Gemini call or web search, and sums them up."""

    def __init__(self, path: Path = config.USAGE_FILE) -> None:
        self.path = path

    def record(self, kind: str, **details: object) -> None:
        """Add one entry. A broken ledger must never stop the agent: problems are only logged."""
        entry = {"time": now_utc().isoformat(timespec="seconds"), "kind": kind, **details}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError as error:
            logger.warning("could not write the usage ledger %s: %s", self.path, error)

    def entries(self) -> list[dict]:
        """Every entry, oldest first (unreadable lines are skipped)."""
        if not self.path.exists():
            return []
        found = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                entry = json.loads(line)
                entry["_time"] = datetime.fromisoformat(entry["time"])
                found.append(entry)
            except (ValueError, KeyError):
                continue
        return found

    def between(self, start: datetime, end: datetime | None = None) -> Usage:
        """What was spent from `start` to `end` (default: now), e.g. during one research run."""
        end = end or now_utc()
        # Entries are stored to the second: compare whole seconds, or calls made in
        # the run's first second would be missed.
        start = start.replace(microsecond=0)
        return total(e for e in self.entries() if start <= e["_time"] <= end)

    def quota_day(self, when: datetime | None = None) -> Usage:
        """What was spent in the current Gemini quota day (since midnight Pacific)."""
        when = (when or now_utc()).astimezone(QUOTA_DAY_ZONE)
        midnight = when.replace(hour=0, minute=0, second=0, microsecond=0)
        return total(e for e in self.entries() if e["_time"] >= midnight)

    def month(self, when: datetime | None = None) -> Usage:
        """What was spent this calendar month (UTC): Tavily counts credits per month."""
        when = (when or now_utc()).astimezone(timezone.utc)
        return total(e for e in self.entries()
                     if (e["_time"].year, e["_time"].month) == (when.year, when.month))


def total(entries) -> Usage:
    usage = Usage()
    for entry in entries:
        if entry.get("kind") == GEMINI and entry.get("failed"):
            usage.failed_tries += 1
        elif entry.get("kind") == GEMINI:
            usage.gemini_calls += 1
            usage.prompt_tokens += int(entry.get("prompt_tokens") or 0)
            usage.reply_tokens += int(entry.get("reply_tokens") or 0)
        elif entry.get("kind") == SEARCH:
            usage.searches += 1
    return usage


def research_estimate(questions: int, pages: int) -> Usage:
    """The most a research run with report may spend, from the run limits (config)."""
    research_calls = min(config.RESEARCH_MAX_LLM_CALLS, questions * config.RESEARCH_MAX_ROUNDS_PER_QUESTION * (pages + 1))
    return Usage(
        gemini_calls=1 + research_calls + questions + 1,        # plan + research + report sections + summary
        searches=min(config.RESEARCH_MAX_SEARCHES, questions * config.RESEARCH_MAX_ROUNDS_PER_QUESTION),
    )


class NotEnoughQuota(Exception):
    """Research was not started: the free quota left would run out half-way."""


def check_quota(questions: int, pages: int, ledger: UsageLedger | None = None) -> None:
    """Raise NotEnoughQuota if a research run of this size should not start now."""
    problem = quota_problem(questions, pages, ledger)
    if problem:
        raise NotEnoughQuota(problem)


def quota_problem(questions: int, pages: int, ledger: UsageLedger | None = None,
                  when: datetime | None = None) -> str:
    """Why a research run should not start now ("" = fine): it would run out of free quota half-way."""
    ledger = ledger or UsageLedger()
    need = research_estimate(questions, pages)
    today = ledger.quota_day(when)
    month = ledger.month(when)
    gemini_left = config.GEMINI_DAILY_LIMIT - today.gemini_requests     # failed tries count too (C-032)
    searches_left = config.TAVILY_MONTHLY_LIMIT - month.searches
    if gemini_left < need.gemini_calls:
        return (f"Only about {max(gemini_left, 0)} of the {config.GEMINI_DAILY_LIMIT} free Gemini requests are left "
                f"today, and this research can use up to {need.gemini_calls}. The limit resets at midnight "
                f"Pacific time (about 13:30 IST). Try fewer sub-questions or pages, or wait.")
    if searches_left < need.searches:
        return (f"Only about {max(searches_left, 0)} of the {config.TAVILY_MONTHLY_LIMIT} free web searches are "
                f"left this month, and this research can use up to {need.searches}.")
    return ""
