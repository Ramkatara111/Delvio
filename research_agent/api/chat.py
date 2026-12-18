"""Questions from the web: answers with chat memory, and when to offer research (Phase 6b, D-061).

    chats = ChatStore(kb_factory)
    reply = chats.ask("How much did it cost?", conversation_id="ab12...")

Each browser conversation keeps its own `Conversation` (D-054), so a
follow-up like "how much did it cost?" is understood from the earlier
questions. The reply never *starts* research (that spends quota): it only
says, in `offer`, which research the browser could start with
POST /api/research - a full run for a new topic (D-055), or a small run when
the saved research can't answer (D-053).
"""
from __future__ import annotations

import json
import logging
import queue
import threading
import uuid
from collections import OrderedDict
from collections.abc import Callable, Iterator
from dataclasses import asdict

from fastapi.encoders import jsonable_encoder

from research_agent import config
from research_agent.llm import report_waits

logger = logging.getLogger(__name__)

MAX_CONVERSATIONS = 50       # the oldest are forgotten after this (they only live in memory)


def answer_to_dict(answer) -> dict:
    """An Answer (qa/answer.py) as JSON for the browser."""
    data = asdict(answer)
    data["answered"] = answer.answered
    return data


def research_offer(route, answer) -> dict | None:
    """Which research the browser may offer the user, or None."""
    from research_agent.agent.orchestrator import RESEARCH
    from research_agent.qa.answer import should_offer_research

    if route.action == RESEARCH:
        return {"kind": "new_topic", "topic": answer.asked or answer.question, "reason": route.reason,
                "questions": config.PLAN_MAX_QUESTIONS, "pages": config.RESEARCH_PAGES_PER_QUESTION}
    if should_offer_research(answer):
        return {"kind": "missing_answer", "topic": answer.question,
                "reason": "the saved research doesn't answer this question",
                "questions": config.QA_RESEARCH_QUESTIONS, "pages": config.QA_RESEARCH_PAGES}
    return None


class ChatStore:
    """Keeps one Conversation per conversation id (newest MAX_CONVERSATIONS)."""

    def __init__(self, knowledge_base, llm=None, max_conversations: int = MAX_CONVERSATIONS) -> None:
        self.knowledge_base = knowledge_base     # a function returning the shared knowledge base
        self.llm = llm                           # None = the real Gemini client
        self.max_conversations = max_conversations
        self.conversations: OrderedDict[str, object] = OrderedDict()
        self._lock = threading.Lock()

    def conversation(self, conversation_id: str | None, topic: str | None) -> tuple[str, object]:
        """The conversation with this id, or a new one (an unknown id also starts a new one)."""
        from research_agent.qa.conversation import Conversation

        with self._lock:
            if conversation_id in self.conversations:
                self.conversations.move_to_end(conversation_id)
                return conversation_id, self.conversations[conversation_id]
            new_id = uuid.uuid4().hex[:12]
            where = {"topic": topic} if topic else None
            self.conversations[new_id] = Conversation(kb=self.knowledge_base(), llm=self.llm, where=where)
            while len(self.conversations) > self.max_conversations:
                self.conversations.popitem(last=False)
            return new_id, self.conversations[new_id]

    def ask(self, question: str, conversation_id: str | None = None, topic: str | None = None) -> dict:
        """Answer `question` in its conversation; returns the JSON reply."""
        from research_agent.agent.orchestrator import decide

        conversation_id, chat = self.conversation(conversation_id, topic)
        route = decide(question, kb=chat.kb)
        answer = chat.ask(question, rewrite=not route.bare_topic)
        reply = answer_to_dict(answer)
        reply.update(
            conversation_id=conversation_id,
            turn=len(chat.turns),
            route={"action": route.action, "reason": route.reason},
            offer=research_offer(route, answer),
        )
        return reply


def stream_answer(answer: Callable[[], dict]) -> Iterator[str]:
    """Answer while telling the browser about every wait for Gemini (9c).

    `answer()` runs in its own thread; this yields lines of JSON ("NDJSON", one
    object per line), so the browser can show each line as it arrives:

        {"type": "wait", "reason": "Gemini is busy", "seconds": 2, "until": ..., ...}
        {"type": "reply", "reply": {...the usual answer...}}

    The last line is the reply, or {"type": "error", "status": 503/500, "detail": "..."}.
    """
    lines: queue.Queue[dict] = queue.Queue()

    def work() -> None:
        try:
            with report_waits(lambda info: lines.put({"type": "wait", **info.to_dict()})):
                reply = answer()
            lines.put({"type": "reply", "reply": jsonable_encoder(reply)})
        except config.SetupError as error:          # something only the user can fix (D-077)
            lines.put({"type": "error", "status": 503, "detail": str(error)})
        except Exception as error:                  # a bug: keep its traceback in the log
            logger.exception("answering a question failed")
            lines.put({"type": "error", "status": 500, "detail": f"Could not answer: {type(error).__name__}: {error}"})

    threading.Thread(target=work, daemon=True).start()
    while True:
        line = lines.get()                          # waits until the next line is ready
        yield json.dumps(line) + "\n"
        if line["type"] != "wait":
            return
