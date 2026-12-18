"""Save and load the full text of pages the agent read (D-041).

The knowledge base (Phase 4) stores chunks of each page's full text next to
the notes. Research runs only keep the notes (run_store.py), so the page
text is saved separately: one JSON file per page in data/pages/, named from
its URL. A page used by several runs is stored once (the latest download
wins), and run files stay small.

    from research_agent.agent.page_store import save_pages, load_page
    save_pages(researcher.pages_used(result))
    page = load_page("https://en.wikipedia.org/wiki/DeepSeek")   # Page or None
"""
import hashlib
import json
from datetime import datetime, timedelta, timezone
import logging
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from research_agent import config
from research_agent.tools.fetch import FetchError, Page, PageFetcher

logger = logging.getLogger(__name__)

PAGE_FORMAT_VERSION = 1


def page_file_name(url: str) -> str:
    """A safe, fixed-length file name for a URL, e.g. '3f2a9c0d1b7e4a56.json'.

    URLs contain characters Windows doesn't allow in file names (? : /), so
    the name is the start of the URL's SHA-1 "hash": a fingerprint of the
    text that is always the same for the same URL.
    """
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:16] + ".json"


def save_page(page: Page, folder: Path = config.PAGES_DIR, url: str | None = None) -> Path:
    """Save one page (all its fields, including the full text). Returns the path.

    It is filed under `page.final_url`, or under `url` if given: a page
    downloaded again may now redirect elsewhere, but must be found under the
    address the research run knows.
    """
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / page_file_name(url or page.final_url)
    data = {"format_version": PAGE_FORMAT_VERSION, **asdict(page)}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def save_pages(pages: list[Page], folder: Path = config.PAGES_DIR) -> int:
    """Save several pages; returns how many were saved.

    A page reached through a redirect is also filed under the address we
    asked for, because that is the address a later search returns and the
    page cache looks up (D-075).
    """
    for page in pages:
        save_page(page, folder)
        if page.url and page.url != page.final_url:
            save_page(page, folder, url=page.url)
    logger.info("saved %d page(s) to %s", len(pages), folder)
    return len(pages)


def load_fresh_page(url: str, folder: Path, max_age_days: float = config.PAGE_CACHE_MAX_AGE_DAYS,
                    now: datetime | None = None) -> Page | None:
    """The saved page for `url` if it was downloaded less than `max_age_days`
    ago (D-075), else None. A broken or undated file counts as not saved."""
    try:
        page = load_page(url, folder)
    except (OSError, ValueError, TypeError) as error:
        logger.warning("ignoring the unreadable saved page for %s: %s", url, error)
        return None
    if page is None:
        return None
    try:
        fetched = datetime.fromisoformat(page.fetched_at)
    except (TypeError, ValueError):
        return None
    if fetched.tzinfo is None:
        fetched = fetched.replace(tzinfo=timezone.utc)
    age = (now or datetime.now(timezone.utc)) - fetched
    return page if age <= timedelta(days=max_age_days) else None


def load_page(url: str, folder: Path = config.PAGES_DIR) -> Page | None:
    """The saved page for `url` (its final address), or None if there is none."""
    path = folder / page_file_name(url)
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    names = {f.name for f in fields(Page)}
    return Page(**{key: value for key, value in data.items() if key in names})


@dataclass
class FetchSummary:
    """What fetch_missing_pages did."""

    saved: list[str] = field(default_factory=list)          # URLs downloaded and saved now
    already: list[str] = field(default_factory=list)        # URLs that had saved text already
    failed: dict[str, str] = field(default_factory=dict)    # URL -> why it failed


def fetch_missing_pages(
    urls: list[str],
    fetcher: PageFetcher | None = None,
    folder: Path = config.PAGES_DIR,
    wait_seconds: float = config.REFETCH_WAIT_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
    progress: Callable[[str], None] = lambda message: None,
) -> FetchSummary:
    """Download and save the pages in `urls` whose text isn't saved yet.

    For research runs saved before pages were kept (D-041). The page today
    may differ from the one the notes were taken from; its `fetched_at` says
    when this text was downloaded. Failures are recorded, never raised.
    """
    fetcher = fetcher or PageFetcher()
    summary = FetchSummary()
    for number, url in enumerate(urls, start=1):
        if load_page(url, folder) is not None:
            summary.already.append(url)
            continue
        if summary.saved or summary.failed:
            sleep(wait_seconds)                 # be polite to websites: one page at a time
        try:
            page = fetcher.fetch(url)
        except FetchError as error:
            summary.failed[url] = str(error)
            progress(f"[{number}/{len(urls)}] failed: {error}")
            continue
        save_page(page, folder, url=url)
        summary.saved.append(url)
        progress(f"[{number}/{len(urls)}] saved {page.word_count:,} words: {url}")
    logger.info("fetch_missing_pages: %d saved, %d already saved, %d failed",
                len(summary.saved), len(summary.already), len(summary.failed))
    return summary
