"""Conversation memory: follow-up questions like "How much did it cost?" (D-054).

    from research_agent.qa.conversation import Conversation
    chat = Conversation()
    chat.ask("What is DeepSeek V3?")
    answer = chat.ask("How much did it cost to train?")
    print(answer.question)     # "How much did it cost to train DeepSeek V3?"

A follow-up only makes sense with what came before: "it" means DeepSeek V3
here. Searching the knowledge base (and asking Gemini) with "it" can find
the wrong model. So each follow-up is first REWRITTEN into a standalone
question by one Gemini call that sees the last few turns, then answered as
usual (answer.py). The first question of a conversation needs no rewrite.
If the rewrite fails, the previous question is added to the follow-up
instead (free; measured: hit@8 93% -> 100% on 14 follow-ups).
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError

from research_agent import config
from research_agent.llm import LLMClient, LLMError
from research_agent.qa.answer import Answer, answer_question

logger = logging.getLogger(__name__)


@dataclass
class Turn:
    """One question and answer of a conversation."""

    asked: str          # what the user typed
    question: str       # the standalone question that was answered
    answer: Answer


# Words that point back to earlier questions; only then does the free fallback
# attach the previous question ("DeepSeek" alone is a new subject, not a follow-up).
_REFERS_BACK = re.compile(
    r"\b(?:it|its|it's|they|them|their|theirs|this|that|these|those|there|he|she|his|her|the same|"
    r"the first|the second|the last|the other)\b|^(?:and|also|but|so|then|what about|how about)\b",
    re.IGNORECASE,
)


def refers_back(question: str) -> bool:
    """True if the question seems to point at something said earlier."""
    return bool(_REFERS_BACK.search(question))


class _LLMRewrite(BaseModel):
    standalone_question: str


REWRITE_SYSTEM_INSTRUCTION = """You rewrite the latest question of a
conversation so it can be understood WITHOUT the conversation.
- Replace words like "it", "they", "them", "that", "there", "the company",
  "the first one" with what they refer to in the conversation.
- Keep the user's wording otherwise. Don't answer the question and don't
  add facts.
- If the latest question is already complete, or starts a new subject,
  return it unchanged.
- Write in English."""


def build_rewrite_prompt(turns: list[Turn], question: str) -> str:
    """The last turns (question + start of the answer), then the new question."""
    lines = ["Conversation so far:"]
    for turn in turns:
        reply = " ".join(s.text for s in turn.answer.sentences) or "(no answer found)"
        lines.append(f"User: {turn.question}")
        lines.append(f"Assistant: {reply[:400]}")
    lines += ["", f"Latest question: {question}"]
    return "\n".join(lines)


class Conversation:
    """Questions and answers in order; follow-ups are made standalone before answering."""

    def __init__(
        self,
        kb=None,
        llm: LLMClient | None = None,
        where: dict | None = None,
        history_turns: int = config.QA_HISTORY_TURNS,
    ) -> None:
        self.kb = kb
        self.llm = llm
        self.where = where
        self.history_turns = history_turns
        self.turns: list[Turn] = []

    def ask(self, question: str, rewrite: bool = True) -> Answer:
        """Answer `question` in the context of the earlier turns.

        `rewrite=False` skips the rewrite, e.g. for a bare topic that the
        orchestrator already knows is a new subject (D-055).
        """
        asked = " ".join(question.split())
        if self.kb is None:
            from research_agent.knowledge.store import KnowledgeBase   # loads ChromaDB (slow)
            self.kb = KnowledgeBase()
        self.llm = self.llm or LLMClient()
        standalone, problem = self.standalone(asked) if rewrite else (asked, "")
        answer = answer_question(standalone, kb=self.kb, llm=self.llm, where=self.where)
        answer.asked = asked
        if problem:
            answer.problems.insert(0, problem)
        self.turns.append(Turn(asked=asked, question=standalone, answer=answer))
        return answer

    def replace_last_answer(self, answer: Answer) -> None:
        """Use `answer` for the last turn (e.g. after new research answered it)."""
        if self.turns:
            answer.asked = self.turns[-1].asked
            self.turns[-1].answer = answer

    def standalone(self, question: str) -> tuple[str, str]:
        """The question made standalone, and a problem message ("" if none)."""
        if not self.turns:
            return question, ""                       # nothing to refer back to
        recent = self.turns[-self.history_turns:]
        try:
            response = self.llm.generate(
                build_rewrite_prompt(recent, question),
                system=REWRITE_SYSTEM_INSTRUCTION,
                temperature=config.QA_REWRITE_TEMPERATURE,
                response_schema=_LLMRewrite,
            )
            rewritten = " ".join(_LLMRewrite.model_validate_json(response.text).standalone_question.split())
        except (LLMError, ValidationError) as error:
            rewritten, problem = "", f"rewriting the follow-up failed: {error}"
        else:
            problem = "" if rewritten else "rewriting the follow-up gave an empty question"
        if rewritten:
            logger.info("follow-up %r rewritten as %r", question, rewritten)
            return rewritten, ""
        if not refers_back(question):
            logger.warning("%s; %r doesn't refer back, so it is used as it is", problem, question)
            return question, problem
        # Free fallback: carry the previous question along (search and Gemini both see it).
        fallback = f"{question} (follow-up to: {recent[-1].question})"
        logger.warning("%s; using %r", problem, fallback)
        return fallback, problem
