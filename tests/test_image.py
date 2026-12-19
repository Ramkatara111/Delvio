"""Tests for questions about a photo (research_agent/qa/image.py, 9f, D-093).

A fake Gemini answers, so nothing is sent anywhere. The "photos" are just the first
bytes that make a file a JPG, PNG or WebP, followed by padding.
"""
import json
import logging
from types import SimpleNamespace

import pytest

from research_agent.llm import LLMClient, LLMError, LLMResponse
from research_agent.qa.image import (
    DEFAULT_QUESTION,
    ImageError,
    answer_about_image,
    check_image,
    image_offer,
    image_type,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 100
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 100


class FakeLLM:
    """Returns one scripted reply (a dict becomes JSON; an Exception is raised) and remembers the call."""

    def __init__(self, reply: object) -> None:
        self.reply = reply
        self.calls: list[dict] = []

    def generate(self, prompt: str, **options) -> LLMResponse:
        self.calls.append({"prompt": prompt, **options})
        if isinstance(self.reply, Exception):
            raise self.reply
        return LLMResponse(text=json.dumps(self.reply), model="fake", prompt_tokens=300, reply_tokens=40,
                           seconds=0.1, attempts=1, failures=[])


def test_the_type_comes_from_the_file_itself():
    assert image_type(PNG) == "image/png"
    assert image_type(JPG) == "image/jpeg"
    assert image_type(WEBP) == "image/webp"
    assert image_type(b"GIF89a" + b"\x00" * 20) is None          # GIF is not allowed
    assert image_type(b"<svg xmlns=...") is None                  # nor SVG, which can hold scripts


@pytest.mark.parametrize("data, problem", [
    (b"", "empty"),
    (b"%PDF-1.7 not a photo", "Only JPG, PNG or WebP"),
    (PNG + b"\x00" * 2000, "too large"),
])
def test_unusable_uploads_are_refused_with_a_reason(data, problem):
    with pytest.raises(ImageError, match=problem):
        check_image(data, max_bytes=1000)


def test_one_call_sends_the_photo_with_the_question_and_returns_answer_and_topic():
    llm = FakeLLM({"answer": "It is a Monstera, a tropical house plant.", "research_topic": "Monstera deliciosa care"})
    reply = answer_about_image("  What plant   is this? ", PNG, llm=llm)
    assert len(llm.calls) == 1                                    # 1 Gemini call per question
    call = llm.calls[0]
    assert call["images"] == [(PNG, "image/png")]
    assert "What plant is this?" in call["prompt"]
    assert reply.answer == "It is a Monstera, a tropical house plant."
    data = reply.to_dict()
    assert data["answered"] is True
    assert data["offer"] == {"kind": "image_topic", "topic": "Monstera deliciosa care", "reason": "the photo is about this",
                             "questions": 5, "pages": 3}


def test_no_question_typed_asks_what_is_in_the_picture():
    llm = FakeLLM({"answer": "A cat.", "research_topic": ""})
    reply = answer_about_image("", JPG, llm=llm)
    assert reply.question == DEFAULT_QUESTION
    assert reply.to_dict()["offer"] is None                       # nothing to research: no offer


def test_a_refused_photo_is_never_sent_to_gemini():
    llm = FakeLLM({"answer": "x", "research_topic": ""})
    with pytest.raises(ImageError):
        answer_about_image("What is this?", b"not a photo", llm=llm)
    assert llm.calls == []


def test_a_gemini_error_says_it_failed_and_never_logs_the_photo(caplog):
    llm = FakeLLM(LLMError("Gemini is busy"))
    with caplog.at_level(logging.DEBUG):
        reply = answer_about_image("What is this?", PNG, llm=llm)
    assert reply.failed is True and reply.answer == ""
    assert reply.to_dict()["offer"] is None and reply.to_dict()["answered"] is False
    assert "PNG" not in caplog.text and "\\x89" not in caplog.text


def test_offer_topic_is_tidied():
    from research_agent.qa.image import ImageAnswer
    offer = image_offer(ImageAnswer(question="q", answer="a", research_topic="  Eiffel   Tower history "))
    assert offer["topic"] == "Eiffel Tower history"


def test_the_llm_client_puts_the_picture_before_the_question():
    sent = []

    class Client:
        models = None

        def generate_content(self, model, contents, config):
            sent.append(contents)
            return SimpleNamespace(text="ok", usage_metadata=SimpleNamespace(prompt_token_count=1, candidates_token_count=1))

    client = Client()
    client.models = client
    llm = LLMClient(models=["m"], client=client, sleep=lambda s: None)
    llm.generate("What is this?", images=[(PNG, "image/png")])
    llm.generate("No picture")
    picture, question = sent[0]
    assert picture.inline_data.data == PNG and picture.inline_data.mime_type == "image/png"
    assert question == "What is this?"
    assert sent[1] == "No picture"                                 # unchanged without images
