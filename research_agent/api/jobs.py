"""Background research jobs for the web server (Phase 6b, D-059).

A research run takes minutes, far longer than a web request should wait.
So `POST /api/research` only *starts* a job: the research runs in a
background thread, and the browser asks for (later: is sent) its progress
and result by the job's id.

    manager = JobManager(runner)
    job = manager.start("solar power", questions=5, pages=3)   # returns at once
    manager.get(job.id).status                                 # "running" ... "done"

Only one job runs at a time: every run spends the free Gemini/Tavily quota,
and two at once would compete for it.
"""
from __future__ import annotations

import logging
import json
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone

from research_agent.progress import ProgressEvent, ProgressTracker

logger = logging.getLogger(__name__)

QUEUED, RUNNING, DONE, FAILED = "queued", "running", "done", "failed"
STAGES = ["plan", "research", "store", "report"]

# runner(topic, questions, pages, progress) -> result dict for the browser
Runner = Callable[[str, int, int, Callable[[str], None]], dict]


def sse(data: dict, event: str, event_id: int) -> str:
    """One Server-Sent Events message: lines "id:", "event:", "data:", then an empty line."""
    return f"id: {event_id}\nevent: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


class JobBusyError(RuntimeError):
    """Another research job is still running."""


@dataclass
class Job:
    """One research run started from the web."""

    id: str
    topic: str
    questions: int
    pages: int
    status: str = QUEUED
    events: list[ProgressEvent] = field(default_factory=list)
    result: dict | None = None
    error: str = ""
    started: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))
    finished: str = ""
    owner: int | None = None                     # the user who started it (D-094); never sent to the browser
    runner: Runner | None = None                 # that user's research function (their folders)

    def to_dict(self, since: int = 0) -> dict:
        """The job as JSON; `since` leaves out the first events the browser already has."""
        return {
            "id": self.id, "topic": self.topic, "questions": self.questions, "pages": self.pages,
            "status": self.status, "error": self.error, "started": self.started, "finished": self.finished,
            "event_count": len(self.events), "events": [e.to_dict() for e in self.events[since:]],
            "result": self.result,
        }


class JobManager:
    """Starts research jobs in background threads and keeps them in memory."""

    def __init__(self, runner: Runner, run_in_thread: bool = True) -> None:
        self.runner = runner
        self.run_in_thread = run_in_thread       # tests run jobs directly, to finish before asserting
        self.jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def start(self, topic: str, questions: int, pages: int, owner: int | None = None,
              runner: Runner | None = None) -> Job:
        """Start a job for `owner`; raises JobBusyError if one is still running.

        One research at a time for the whole server, to protect the shared free quota.
        Another user's topic is never named in the message.
        """
        with self._lock:
            busy = [j for j in self.jobs.values() if j.status in (QUEUED, RUNNING)]
            if busy and busy[0].owner == owner:
                raise JobBusyError(f"research on {busy[0].topic!r} is still running (job {busy[0].id})")
            if busy:
                raise JobBusyError("another research is running on this server; try again when it has finished")
            job = Job(id=uuid.uuid4().hex[:12], topic=topic, questions=questions, pages=pages,
                      owner=owner, runner=runner)
            self.jobs[job.id] = job
        logger.info("job %s started: %r", job.id, topic)
        if self.run_in_thread:
            threading.Thread(target=self._run, args=(job,), daemon=True, name=f"job-{job.id}").start()
        else:
            self._run(job)
        return job

    def busy(self, owner: int | None = None) -> Job | None:
        """The job still queued or running (only `owner`'s, if given), if any."""
        with self._lock:
            return next((j for j in self.jobs.values() if j.status in (QUEUED, RUNNING)
                         and (owner is None or j.owner == owner)), None)

    def get(self, job_id: str, owner: int | None = None) -> Job | None:
        """The job with this id; with `owner`, only if that user started it."""
        job = self.jobs.get(job_id)
        if job is None or (owner is not None and job.owner != owner):
            return None
        return job

    def all(self, owner: int | None = None) -> list[Job]:
        """Every job of this server session (only `owner`'s, if given), newest first."""
        return [j for j in reversed(self.jobs.values()) if owner is None or j.owner == owner]

    def stream(self, job: Job, since: int = 0, poll_seconds: float = 0.5,
               max_seconds: float = 3600, sleep: Callable[[float], None] = time.sleep):
        """Server-Sent Events for `job`: each progress event as soon as it exists, then an "end" event.

        Every message has an `id` (its event number), so a browser that loses
        the connection reconnects with Last-Event-ID and gets only what it missed.
        """
        sent, waited = since, 0.0
        while True:
            finished = job.status in (DONE, FAILED)     # read before the events: none can be missed
            while sent < len(job.events):
                yield sse(job.events[sent].to_dict(), event="progress", event_id=sent + 1)
                sent += 1
            if finished or waited >= max_seconds:
                yield sse(job.to_dict(since=len(job.events)), event="end", event_id=sent)
                return
            sleep(poll_seconds)
            waited += poll_seconds

    def _run(self, job: Job) -> None:
        job.status = RUNNING
        tracker = ProgressTracker(job.events.append, stages=STAGES)
        try:
            job.result = (job.runner or self.runner)(job.topic, job.questions, job.pages, tracker)
            job.status = DONE
        except Exception as error:               # never let a failed job take the server down
            logger.exception("job %s failed", job.id)
            job.error = f"{type(error).__name__}: {error}"
            job.status = FAILED
        job.finished = datetime.now(timezone.utc).isoformat(timespec="seconds")
        logger.info("job %s %s", job.id, job.status)
