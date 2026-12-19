"""Questions about a photo (9f, D-093): one Gemini call answers the question about
the picture and names a topic it is about, which the website can offer to research.

The answer comes from the picture, not from web pages, so it has no sources; the
website labels it "from the image". The photo is only held in memory while Gemini
answers: it is never written to disk or logged.

Usage:
    reply = answer_about_image("What plant is this?", photo_bytes)
    reply.answer, reply.research_topic
"""
from __future__ import annotations

import logging
from dataclasses import asdict, dataclass

from pydantic import BaseModel, Field

from research_agent import config
from research_agent.llm import LLMClient, LLMError

logger = logging.getLogger(__name__)

DEFAULT_QUESTION = "What is in this picture?"

# The first bytes of each allowed file type ("magic numbers"): the file's own
# content says what it is, whatever its name or the browser claims.
SIGNATURES = {
    "image/jpeg": lambda data: data[:3] == b"\xff\xd8\xff",
    "image/png": lambda data: data[:8] == b"\x89PNG\r\n\x1a\n",
    "image/webp": lambda data: data[:4] == b"RIFF" and data[8:12] == b"WEBP",
}

SYSTEM = (
    "You answer a user's question about the picture they uploaded. Describe only what "
    "you can see or reasonably recognise; if you are not sure, say so. Never invent "
    "names, numbers or facts you can't see. Answer in English, in at most 6 sentences."
)

PROMPT = """The user's question about the picture: {question}

Reply with:
- answer: your answer to the question, based on the picture.
- research_topic: if the picture shows something worth researching on the web (a
  product, a place, a species, a device, an event ...), a short research topic for
  it, e.g. "How do heat pumps work?" or "Monstera deliciosa care"; else "".
"""


class ImageError(ValueError):
    """The upload is not a usable photo (wrong type, empty or too large)."""


class _ImageReply(BaseModel):
    """The JSON shape Gemini must reply in."""
    answer: str = Field(description="The answer to the question, based on the picture.")
    research_topic: str = Field(description="A short topic to research on the web, or empty.")


@dataclass
class ImageAnswer:
    """The reply to a question about a photo."""
    question: str
    answer: str = ""            # empty when Gemini couldn't answer
    research_topic: str = ""    # empty when there is nothing to research
    failed: bool = False        # Gemini errored: "Could not answer right now"

    def to_dict(self) -> dict:
        reply = asdict(self)
        reply["answered"] = bool(self.answer)
        reply["offer"] = image_offer(self)
        return reply


def image_type(data: bytes) -> str | None:
    """The photo's type from its first bytes, or None if it isn't JPG, PNG or WebP."""
    for mime, matches in SIGNATURES.items():
        if matches(data):
            return mime
    return None


def check_image(data: bytes, max_bytes: int | None = None) -> str:
    """Return the photo's type, or raise ImageError saying what is wrong with it."""
    max_bytes = max_bytes or config.IMAGE_MAX_BYTES
    if not data:
        raise ImageError("The photo is empty.")
    if len(data) > max_bytes:
        raise ImageError(f"The photo is too large: {len(data) / 1e6:.1f} MB (at most {max_bytes / 1e6:.0f} MB).")
    mime = image_type(data)
    if mime is None:
        raise ImageError("Only JPG, PNG or WebP photos can be used.")
    return mime


def image_offer(reply: ImageAnswer) -> dict | None:
    """The research the website may offer for the photo's topic; it starts only on a click (D-061)."""
    topic = " ".join(reply.research_topic.split())
    if not topic or reply.failed:
        return None
    return {"kind": "image_topic", "topic": topic[:300], "reason": "the photo is about this",
            "questions": config.PLAN_MAX_QUESTIONS, "pages": config.RESEARCH_PAGES_PER_QUESTION}


def answer_about_image(question: str, data: bytes, llm: LLMClient | None = None) -> ImageAnswer:
    """Answer `question` about the photo in `data` with 1 Gemini call.

    Raises ImageError if the photo isn't usable (nothing is sent to Gemini then).
    A Gemini error gives `failed=True` ("Could not answer right now"), never a guess.
    """
    question = " ".join(question.split()) or DEFAULT_QUESTION
    mime = check_image(data)
    llm = llm or LLMClient()
    try:
        response = llm.generate(PROMPT.format(question=question), system=SYSTEM,
                                response_schema=_ImageReply, images=[(data, mime)])
        reply = _ImageReply.model_validate_json(response.text)
    except (LLMError, ValueError) as error:
        # Only the error's name and message: never the photo.
        logger.warning("Image question failed: %s: %s", type(error).__name__, error)
        return ImageAnswer(question=question, failed=True)
    logger.info("Image question answered (%s, %d KB)", mime, len(data) // 1024)
    return ImageAnswer(question=question, answer=reply.answer.strip(), research_topic=reply.research_topic.strip())
