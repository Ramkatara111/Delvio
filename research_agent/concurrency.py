"""Doing several things at the same time (D-088), kept in one small helper.

    notes = run_at_once(read_page, urls, at_once=3)   # like [read_page(u) for u in urls], but 3 at a time

Each item runs in its own *thread* (a second line of work inside the same
program). While one thread waits for Gemini or a website, the others go on.
The results come back in the same order as the items, whatever finishes first.
"""
from __future__ import annotations

import contextvars
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar

Item = TypeVar("Item")
Result = TypeVar("Result")


def run_at_once(function: Callable[[Item], Result], items: Sequence[Item], at_once: int) -> list[Result]:
    """`[function(item) for item in items]`, with up to `at_once` running at the same time.

    Each thread gets a copy of the caller's *context*, so settings that live in a
    ContextVar (like who is told about waits for Gemini) still apply inside it.
    An exception in any item is raised here, after the others have finished.
    """
    if at_once <= 1 or len(items) <= 1:
        return [function(item) for item in items]
    with ThreadPoolExecutor(max_workers=min(at_once, len(items))) as pool:
        futures = [pool.submit(contextvars.copy_context().run, function, item) for item in items]
        return [future.result() for future in futures]
