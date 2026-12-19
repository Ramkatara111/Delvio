r"""The web server (FastAPI) the React app talks to (Phase 6b, D-059).

Start it:   .\agent serve            (http://127.0.0.1:8000, docs at /docs)

Endpoints so far:
    GET  /api/health                  is the server up?
    POST /api/research                start a research run (+ report) in the background -> the job
    GET  /api/research                every job of this server session, newest first
    GET  /api/research/{job_id}       one job: status, progress events (?since=N for new ones only), result
    GET  /api/research/{job_id}/events   live progress as Server-Sent Events (D-060)
    POST /api/ask                     answer a question from the saved research, with chat memory (D-061)
    POST /api/ask-image               answer a question about a photo, and suggest a topic to research (D-093)
    GET  /api/topics                  past research, newest first (D-062)
    GET  /api/topics/{name}           one research: sub-questions, numbered sources, reports
    GET  /api/reports/{name}          a saved report's Markdown
    POST /api/auth/signup | login | logout, GET /api/auth/me   accounts (api/auth.py, D-094)

Like the command line, this module only calls into the agent; the agent
never imports it.
"""
from __future__ import annotations

import base64
import binascii
import logging
import threading

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from research_agent import config
from research_agent.accounts import UserStore
from research_agent.api.auth import auth_routes
from research_agent.api.chat import ChatStore, stream_answer
from research_agent.api.jobs import JobBusyError, JobManager
from research_agent.agent.delete import DeleteError
from research_agent.agent.labels import LabelError, LabelFileError, LabelStore
from research_agent.api.library import delete_topic, list_topics, read_report, topic_details, update_topic
from research_agent.qa.image import ImageError, answer_about_image, check_image

logger = logging.getLogger(__name__)


class ResearchRequest(BaseModel):
    """What the browser sends to start research."""

    topic: str = Field(min_length=3, max_length=300, description="what to research")
    questions: int = Field(default=config.PLAN_MAX_QUESTIONS, ge=1, le=config.PLAN_MAX_QUESTIONS)
    pages: int = Field(default=config.RESEARCH_PAGES_PER_QUESTION, ge=1, le=config.RESEARCH_PAGES_PER_QUESTION)


class AskRequest(BaseModel):
    """A question from the browser."""

    question: str = Field(min_length=2, max_length=500)
    conversation_id: str | None = Field(default=None, description="from an earlier reply, for follow-ups")
    topic: str | None = Field(default=None, description="only use research on this exact topic")
    stream: bool = Field(default=False, description="send live waits for Gemini first, as lines of JSON (9c)")


# A photo of IMAGE_MAX_BYTES is about 4/3 as long in base64 text, plus a little room.
IMAGE_MAX_BASE64 = config.IMAGE_MAX_BYTES * 4 // 3 + 16


class ImageQuestion(BaseModel):
    """A question about a photo (9f, D-093). The photo comes as base64 text inside the JSON."""

    question: str = Field(default="", max_length=500, description="empty: 'What is in this picture?'")
    image: str = Field(min_length=1, max_length=IMAGE_MAX_BASE64, description="the photo's bytes in base64")
    stream: bool = Field(default=False, description="send live waits for Gemini first, as lines of JSON (9c)")



class TopicUpdate(BaseModel):
    """A new shown name and/or pin for a saved research (D-085). Send only what changes."""

    title: str | None = Field(default=None, max_length=1000, description="the new name (empty names are refused)")
    pinned: bool | None = Field(default=None, description="true = show it at the top under Pinned")


class SharedKnowledgeBase:
    """Opens the knowledge base on first use and shares it between requests."""

    def __init__(self) -> None:
        self._kb = None
        self._lock = threading.Lock()

    def __call__(self):
        with self._lock:
            if self._kb is None:
                from research_agent.knowledge.store import KnowledgeBase
                self._kb = KnowledgeBase()
            return self._kb


def make_research_runner(knowledge_base):
    """The real job runner: research + knowledge base + report (D-055), summed up as JSON."""

    def run(topic: str, questions: int, pages: int, progress) -> dict:
        from research_agent.agent.orchestrator import research_and_report
        done = research_and_report(topic, questions=questions, pages=pages, progress=progress, kb=knowledge_base())
        outcome, added = done.outcome, done.outcome.added
        return {
            "topic": outcome.result.topic,
            "run_name": outcome.run_file.stem,
            "sources": len(outcome.result.sources),
            "notes_added": added.notes if added else 0,
            "chunks_added": added.chunks if added else 0,
            "report_name": done.report_file.stem if done.report_file else None,
            "summary": [point.text for point in done.report.summary] if done.report else [],
            "cost": done.cost.describe() if done.cost else "",
        }

    return run


def create_app(jobs: JobManager | None = None, poll_seconds: float = 0.5,
               chats: ChatStore | None = None, runs_dir=None, reports_dir=None, pages_dir=None,
               allowed_origins: list[str] | None = None, knowledge_base=None, labels_file=None,
               image_llm=None, users: UserStore | None = None) -> FastAPI:
    """Build the app. Tests pass a JobManager with a fake runner (and a short poll)
    and a ChatStore with a fake knowledge base and Gemini; delete tests pass folders
    and `knowledge_base`, a function returning a test knowledge base; image tests
    pass `image_llm`, a fake Gemini (None = the real one); account tests pass `users`."""
    knowledge_base = knowledge_base or SharedKnowledgeBase()
    jobs = jobs or JobManager(make_research_runner(knowledge_base))
    chats = chats or ChatStore(knowledge_base)
    runs_dir = runs_dir or config.RUNS_DIR            # tests pass temporary folders
    reports_dir = reports_dir or config.REPORTS_DIR
    pages_dir = pages_dir or config.PAGES_DIR
    labels = LabelStore(labels_file)                   # shown names and pins (D-085)
    users = users or UserStore()                       # accounts and sessions (D-094)
    app = FastAPI(title="AI Research Agent", version="0.1",
                  description="Research topics on the web, then ask questions about them.")

    @app.exception_handler(config.SetupError)
    def setup_problem(request, error: config.SetupError) -> JSONResponse:
        # Not a crash: the server's setup is incomplete. 503 = "service unavailable", with the fix.
        return JSONResponse(status_code=503, content={"detail": str(error)})
    # CORS (D-063): browsers only let a page from another address read our answers if we
    # say so. Only the React app's address is allowed - not every website on the internet.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.API_ALLOWED_ORIGINS if allowed_origins is None else allowed_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Last-Event-ID"],
        allow_credentials=True,        # the login cookie may come along, from the allowed addresses only
    )
    app.include_router(auth_routes(users))

    @app.get("/api/health")
    def health() -> dict:
        # The research size limits come from config, which settings.toml can
        # change (D-076); the website reads them here instead of fixing its own.
        return {"status": "ok", "max_questions": config.PLAN_MAX_QUESTIONS,
                "max_pages": config.RESEARCH_PAGES_PER_QUESTION}

    @app.post("/api/research", status_code=202)
    def start_research(request: ResearchRequest) -> dict:
        """Start research in the background; returns the job at once (202 Accepted)."""
        topic = " ".join(request.topic.split())
        try:
            job = jobs.start(topic, request.questions, request.pages)
        except JobBusyError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        return job.to_dict()

    @app.get("/api/research")
    def list_jobs() -> list[dict]:
        return [job.to_dict(since=len(job.events)) for job in jobs.all()]     # without the events

    def find_job(job_id: str):
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"no research job {job_id!r}")
        return job

    @app.get("/api/research/{job_id}")
    def get_job(job_id: str, since: int = Query(default=0, ge=0)) -> dict:
        return find_job(job_id).to_dict(since=since)

    @app.get("/api/research/{job_id}/events")
    def job_events(job_id: str, since: int = Query(default=0, ge=0),
                   last_event_id: str | None = Header(default=None)) -> StreamingResponse:
        """Push each progress event as it happens (Server-Sent Events), ending with an "end" event.

        In the browser: new EventSource("/api/research/<id>/events"). After a lost
        connection the browser sends Last-Event-ID and only gets what it missed.
        """
        job = find_job(job_id)
        if last_event_id and last_event_id.isdigit():
            since = max(since, int(last_event_id))
        return StreamingResponse(
            jobs.stream(job, since=since, poll_seconds=poll_seconds),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/ask", response_model=None)
    def ask(request: AskRequest) -> dict | StreamingResponse:
        """Answer from the saved research (1 Gemini call, +1 to rewrite a follow-up).

        Send the reply's conversation_id with the next question for follow-ups.
        `offer` says which research the browser may suggest; nothing is researched here.
        With `"stream": true` the reply comes as lines of JSON: first a line for every
        wait for a busy Gemini, then the answer (api/chat.py stream_answer; 9c).
        """
        question = " ".join(request.question.split())
        if request.stream:
            return StreamingResponse(
                stream_answer(lambda: chats.ask(question, request.conversation_id, request.topic)),
                media_type="application/x-ndjson")
        return chats.ask(question, request.conversation_id, request.topic)

    @app.post("/api/ask-image", response_model=None)
    def ask_image(request: ImageQuestion) -> dict | StreamingResponse:
        """Answer a question about a photo with 1 Gemini call (9f, D-093).

        The reply has `answer` (from the picture, no web sources), `research_topic`
        and `offer`, research the browser may suggest; nothing is researched here.
        The photo stays in memory while Gemini answers: never saved or logged.
        """
        try:
            data = base64.b64decode(request.image, validate=True)
            check_image(data)                    # refused here, before anything is streamed
        except binascii.Error:
            raise HTTPException(400, "The photo could not be read (not valid base64).") from None
        except ImageError as error:
            raise HTTPException(413 if "too large" in str(error) else 400, str(error)) from None

        def answer() -> dict:
            return answer_about_image(request.question, data, llm=image_llm).to_dict()

        if request.stream:
            return StreamingResponse(stream_answer(answer), media_type="application/x-ndjson")
        return answer()

    @app.get("/api/topics")
    def topics() -> list[dict]:
        """Every saved research (pinned first, then newest first), with its shown name and reports."""
        return list_topics(runs_dir, reports_dir, labels)

    @app.get("/api/topics/{name}")
    def topic(name: str) -> dict:
        details = topic_details(name, runs_dir, reports_dir, labels)
        if details is None:
            raise HTTPException(status_code=404, detail=f"no saved research {name!r}")
        return details

    @app.patch("/api/topics/{name}")
    def update(name: str, change: TopicUpdate) -> dict:
        """Rename and/or pin a saved research. Only how it is SHOWN changes (D-085):
        its files, reports and knowledge-base items keep their run name."""
        if change.title is None and change.pinned is None:
            raise HTTPException(status_code=400, detail="Nothing to change: send a title and/or pinned.")
        try:
            updated = update_topic(name, runs_dir, reports_dir, labels, change.title, change.pinned)
        except LabelFileError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except LabelError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        if updated is None:
            raise HTTPException(status_code=404, detail=f"no saved research {name!r}")
        return updated

    @app.delete("/api/topics/{name}")
    def delete(name: str) -> dict:
        """Delete one saved research: its run, reports, saved pages and knowledge-base
        items, keeping what another research uses (D-084). The browser asks first."""
        busy = jobs.busy()
        if busy:
            # A running research may be saving the very pages this would remove.
            raise HTTPException(status_code=409, detail=f"Research on {busy.topic!r} is still running: "
                                "delete when it has finished.")
        try:
            deleted = delete_topic(name, runs_dir, reports_dir, pages_dir, knowledge_base(), labels.path)
        except DeleteError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        if deleted is None:
            raise HTTPException(status_code=404, detail=f"no saved research {name!r}")
        return deleted

    @app.get("/api/reports/{name}")
    def report(name: str) -> dict:
        found = read_report(name, reports_dir, runs_dir)
        if found is None:
            raise HTTPException(status_code=404, detail=f"no saved report {name!r}")
        return found

    return app
