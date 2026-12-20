"""Daily limits per website user (9d, D-096).

The whole site shares one free Gemini key (500 calls a day) and one Tavily key
(1,000 searches a MONTH). So each user may start a few research runs and ask a
number of questions per day: `config.DAILY_RESEARCH_LIMIT` and
`config.DAILY_QUESTION_LIMIT` (photo questions count as questions). A day is
Google's quota day, which starts at midnight Pacific time. Accounts listed in
`config.UNLIMITED_USERS` (the site's owner) have no limits.

Counts are kept in the users database (data/users.db), table daily_use:
one row per user, day and kind. Counting and checking happen in one
database transaction, so two requests at the same moment can't both slip past
the limit.
"""
from __future__ import annotations

import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from research_agent import config
from research_agent.accounts import User
from research_agent.usage import QUOTA_DAY_ZONE

RESEARCH = "research"
QUESTION = "question"
KINDS = (RESEARCH, QUESTION)


class LimitReached(Exception):
    """The user has used today's allowance of this kind."""


def limit_for(kind: str) -> int:
    """Today's allowance of `kind` (read from config each time: settings.toml can change it)."""
    return config.DAILY_RESEARCH_LIMIT if kind == RESEARCH else config.DAILY_QUESTION_LIMIT


def quota_day(now: float) -> str:
    """The quota day (Pacific time) that the moment `now` belongs to, e.g. '2026-12-20'."""
    return datetime.fromtimestamp(now, QUOTA_DAY_ZONE).date().isoformat()


def next_reset(now: float) -> datetime:
    """When the next quota day starts: the next midnight Pacific time."""
    local = datetime.fromtimestamp(now, QUOTA_DAY_ZONE)
    midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.astimezone(timezone.utc)


def time_until(reset: datetime, now: float) -> str:
    """'about 5 hours' / 'about 40 minutes' until `reset`."""
    minutes = max(1, round((reset.timestamp() - now) / 60))
    if minutes < 90:
        return f"about {minutes} minute{'s' if minutes != 1 else ''}"
    return f"about {round(minutes / 60)} hours"


class DailyLimits:
    """Counts each user's research runs and questions per quota day, and stops them at the limit."""

    def __init__(self, path: Path | None = None, clock: Callable[[], float] = time.time) -> None:
        self.path = Path(path or config.USERS_FILE)
        self.clock = clock
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS daily_use (
                              user_id INTEGER NOT NULL, day TEXT NOT NULL, kind TEXT NOT NULL,
                              count INTEGER NOT NULL, PRIMARY KEY (user_id, day, kind))""")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10, isolation_level=None)   # we open transactions ourselves

    @staticmethod
    def unlimited(user: User) -> bool:
        return user.username.lower() in config.UNLIMITED_USERS

    def used(self, user: User, kind: str) -> int:
        """How many of `kind` the user has used today."""
        with self._connect() as db:
            row = db.execute("SELECT count FROM daily_use WHERE user_id=? AND day=? AND kind=?",
                             (user.id, quota_day(self.clock()), kind)).fetchone()
        return row[0] if row else 0

    def use(self, user: User, kind: str) -> None:
        """Count one `kind` for the user, or raise LimitReached (nothing counted) if today's are used up."""
        if self.unlimited(user):
            return
        now = self.clock()
        day, limit = quota_day(now), limit_for(kind)
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")        # one writer at a time: check and count together
            row = db.execute("SELECT count FROM daily_use WHERE user_id=? AND day=? AND kind=?",
                             (user.id, day, kind)).fetchone()
            used = row[0] if row else 0
            if used >= limit:
                db.execute("ROLLBACK")
                raise LimitReached(self.message(kind, limit, now))
            db.execute("""INSERT INTO daily_use (user_id, day, kind, count) VALUES (?, ?, ?, 1)
                          ON CONFLICT (user_id, day, kind) DO UPDATE SET count = count + 1""",
                       (user.id, day, kind))
            db.execute("COMMIT")
        finally:
            db.close()

    def give_back(self, user: User, kind: str) -> None:
        """Undo one count, e.g. a research that couldn't start because another one was running."""
        if self.unlimited(user):
            return
        with self._connect() as db:
            db.execute("UPDATE daily_use SET count = count - 1 WHERE user_id=? AND day=? AND kind=? AND count > 0",
                       (user.id, quota_day(self.clock()), kind))

    def message(self, kind: str, limit: int, now: float) -> str:
        what = f"today's {limit} research run{'s' if limit != 1 else ''}" if kind == RESEARCH \
            else f"today's {limit} question{'s' if limit != 1 else ''}"
        return (f"You have used {what}. The free quota is shared by everyone on this site; "
                f"more from midnight Pacific time (in {time_until(next_reset(now), now)}).")

    def summary(self, user: User) -> dict | None:
        """What the user has left today, for the website; None if they have no limits."""
        if self.unlimited(user):
            return None
        now = self.clock()
        result: dict = {"resets_at": next_reset(now).isoformat(timespec="minutes")}
        for kind in KINDS:
            used, limit = self.used(user, kind), limit_for(kind)
            result[kind] = {"used": used, "limit": limit, "left": max(0, limit - used)}
        return result
