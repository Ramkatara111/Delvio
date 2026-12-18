"""A limiter for Gemini requests (D-088): at most N at once, at most M per minute.

Research now sends several requests at the same time. Google's free tier
allows 15 requests a minute; going over it only earns "429 too many requests"
and waiting. The limiter is like a doorman for all Gemini requests of this
program, whoever sends them:

    with GEMINI_LIMITER.slot():          # waits here if 3 are inside, or 14 started this minute
        response = gemini.generate_content(...)

`slot()` takes an `on_wait(seconds)` function, called before a per-minute
wait, so the wait can be shown on screen like the other waits (9c).
"""
from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from research_agent import config


class RateLimiter:
    """At most `at_once` requests inside at the same time, at most `per_minute` started in any `window` seconds."""

    def __init__(self, at_once: int, per_minute: int, window: float = 60.0,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep) -> None:
        self.at_once = at_once
        self.per_minute = per_minute
        self.window = window
        self._clock = clock
        self._sleep = sleep
        self._places = threading.BoundedSemaphore(at_once)   # a counter threads wait on
        self._lock = threading.Lock()                         # guards `_starts`
        self._starts: deque[float] = deque()                  # when the recent requests started

    @contextmanager
    def slot(self, on_wait: Callable[[float], None] | None = None) -> Iterator[None]:
        """Wait for a free place and for room in this minute; release the place afterwards."""
        with self._places:
            self._wait_for_room(on_wait)
            yield

    def _wait_for_room(self, on_wait: Callable[[float], None] | None) -> None:
        while True:
            with self._lock:
                now = self._clock()
                while self._starts and now - self._starts[0] >= self.window:
                    self._starts.popleft()               # older than a minute: doesn't count any more
                if len(self._starts) < self.per_minute:
                    self._starts.append(now)
                    return
                wait = self.window - (now - self._starts[0])   # until the oldest one is a minute old
            if on_wait is not None:
                on_wait(wait)
            self._sleep(wait)


# The one limiter every real LLMClient shares.
GEMINI_LIMITER = RateLimiter(config.GEMINI_MAX_AT_ONCE, config.GEMINI_MAX_PER_MINUTE)
