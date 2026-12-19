"""Tests for POST /api/ask-image (9f, D-093): a question about a photo.

A fake Gemini answers; the "photos" are just the first bytes of a PNG or JPG.
"""
import base64
import json

from fastapi.testclient import TestClient

from research_agent.api.app import IMAGE_MAX_BASE64, create_app
from research_agent.api.jobs import JobManager
from research_agent.llm import LLMError
from research_agent.qa.image import ImageAnswer
from tests.test_image import JPG, PNG, FakeLLM
from tests.login import log_in


def no_research(topic, questions, pages, progress):
    raise AssertionError("an image question must never start research")


def client_for(reply) -> tuple[TestClient, FakeLLM]:
    llm = FakeLLM(reply)
    app = create_app(JobManager(no_research, run_in_thread=False), image_llm=llm)
    return log_in(TestClient(app)), llm


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def test_answers_about_the_photo_and_offers_its_topic():
    client, llm = client_for({"answer": "A heat pump's outdoor unit.", "research_topic": "How do heat pumps work?"})
    response = client.post("/api/ask-image", json={"question": "What is this box?", "image": b64(PNG)})
    assert response.status_code == 200
    reply = response.json()
    assert reply["answer"] == "A heat pump's outdoor unit." and reply["answered"] is True
    assert reply["offer"]["kind"] == "image_topic" and reply["offer"]["topic"] == "How do heat pumps work?"
    assert llm.calls[0]["images"] == [(PNG, "image/png")]


def test_streamed_reply_sends_waits_then_the_reply():
    client, _ = client_for({"answer": "A cat.", "research_topic": ""})
    response = client.post("/api/ask-image", json={"image": b64(JPG), "stream": True})
    assert response.headers["content-type"].startswith("application/x-ndjson")
    lines = [json.loads(line) for line in response.text.splitlines() if line.strip()]
    assert lines[-1]["type"] == "reply"
    assert lines[-1]["reply"]["question"] == "What is in this picture?"
    assert lines[-1]["reply"]["offer"] is None


def test_unusable_photos_are_refused_before_gemini_is_asked():
    client, llm = client_for({"answer": "x", "research_topic": ""})
    not_base64 = client.post("/api/ask-image", json={"image": "this is not base64!!"})
    gif = client.post("/api/ask-image", json={"image": b64(b"GIF89a" + b"\x00" * 50)})
    empty = client.post("/api/ask-image", json={"image": ""})
    too_long = client.post("/api/ask-image", json={"image": "A" * (IMAGE_MAX_BASE64 + 4)})
    assert not_base64.status_code == 400 and "base64" in not_base64.json()["detail"]
    assert gif.status_code == 400 and "JPG, PNG or WebP" in gif.json()["detail"]
    assert empty.status_code == 422 and too_long.status_code == 422
    assert llm.calls == []


def test_a_photo_just_over_the_limit_gets_413(monkeypatch):
    from research_agent import config
    monkeypatch.setattr(config, "IMAGE_MAX_BYTES", 50)
    client, llm = client_for({"answer": "x", "research_topic": ""})
    response = client.post("/api/ask-image", json={"image": b64(PNG)})        # 108 bytes
    assert response.status_code == 413 and "too large" in response.json()["detail"]
    assert llm.calls == []


def test_a_gemini_error_is_a_failed_reply_not_a_guess():
    client, _ = client_for(LLMError("busy"))
    reply = client.post("/api/ask-image", json={"question": "What is it?", "image": b64(PNG)}).json()
    assert reply["failed"] is True and reply["answered"] is False and reply["answer"] == ""


def test_only_the_website_may_send_photos():
    client, _ = client_for({"answer": "x", "research_topic": ""})
    other = client.options("/api/ask-image", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    ours = client.options("/api/ask-image", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
                                                     "Access-Control-Request-Headers": "content-type"})
    assert "access-control-allow-origin" not in other.headers
    assert ours.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_image_answer_dict_shape():
    data = ImageAnswer(question="q", answer="a", research_topic="").to_dict()
    assert set(data) == {"question", "answer", "research_topic", "failed", "answered", "offer"}
