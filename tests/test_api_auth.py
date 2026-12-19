"""Tests for the account endpoints (research_agent/api/auth.py, 9d, D-094)."""
from fastapi.testclient import TestClient

from research_agent import config
from research_agent.accounts import UserStore
from research_agent.api.app import create_app
from research_agent.api.auth import COOKIE
from research_agent.api.jobs import JobManager


def no_research(topic, questions, pages, progress):
    raise AssertionError("not used here")


def make_client(tmp_path) -> tuple[TestClient, UserStore]:
    users = UserStore(tmp_path / "users.db")
    return TestClient(create_app(JobManager(no_research, run_in_thread=False), users=users)), users


def test_sign_up_logs_in_with_a_safe_cookie(tmp_path):
    client, users = make_client(tmp_path)
    response = client.post("/api/auth/signup", json={"username": "Ram", "password": "correct horse battery"})
    assert response.status_code == 201 and response.json() == {"username": "ram"}
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}=")
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/" in cookie
    assert "Secure" not in cookie                       # http on this laptop; True once on HTTPS
    assert client.get("/api/auth/me").json() == {"username": "ram"}


def test_log_out_then_log_in_again(tmp_path):
    client, _ = make_client(tmp_path)
    client.post("/api/auth/signup", json={"username": "ram", "password": "correct horse battery"})
    old_token = client.cookies.get(COOKIE)
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    client.cookies.set(COOKIE, old_token)               # the old token no longer works
    assert client.get("/api/auth/me").status_code == 401
    client.cookies.clear()
    assert client.post("/api/auth/login", json={"username": "ram", "password": "correct horse battery"}).status_code == 200
    assert client.get("/api/auth/me").json()["username"] == "ram"


def test_wrong_logins_are_401_then_429_when_locked(tmp_path):
    client, _ = make_client(tmp_path)
    client.post("/api/auth/signup", json={"username": "ram", "password": "correct horse battery"})
    client.cookies.clear()
    for _ in range(config.LOGIN_MAX_FAILURES):
        response = client.post("/api/auth/login", json={"username": "ram", "password": "wrong guess!!"})
        assert response.status_code == 401 and response.json()["detail"] == "Wrong username or password."
        assert "set-cookie" not in response.headers
    assert client.post("/api/auth/login", json={"username": "ram", "password": "correct horse battery"}).status_code == 429


def test_bad_sign_ups_are_refused_with_the_reason(tmp_path):
    client, users = make_client(tmp_path)
    short = client.post("/api/auth/signup", json={"username": "ram", "password": "short"})
    assert short.status_code == 400 and "at least 8" in short.json()["detail"]
    client.post("/api/auth/signup", json={"username": "ram", "password": "correct horse battery"})
    taken = client.post("/api/auth/signup", json={"username": "RAM", "password": "another password"})
    assert taken.status_code == 400 and "taken" in taken.json()["detail"]
    assert client.post("/api/auth/signup", json={"username": "x" * 61, "password": "long enough pw"}).status_code == 422
    assert [u.username for u in users.all_users()] == ["ram"]


def test_a_made_up_cookie_is_nobody(tmp_path):
    client, _ = make_client(tmp_path)
    client.cookies.set(COOKIE, "made-up-token")
    assert client.get("/api/auth/me").status_code == 401


def test_the_website_may_send_the_cookie_other_sites_may_not(tmp_path):
    client, _ = make_client(tmp_path)
    ours = client.options("/api/auth/login", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
                                                      "Access-Control-Request-Headers": "content-type"})
    other = client.options("/api/auth/login", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert ours.headers["access-control-allow-credentials"] == "true"
    assert ours.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in other.headers


def test_passwords_never_appear_in_the_logs(tmp_path, caplog):
    client, _ = make_client(tmp_path)
    with caplog.at_level("DEBUG"):
        client.post("/api/auth/signup", json={"username": "ram", "password": "secret-words-123"})
        client.post("/api/auth/login", json={"username": "ram", "password": "wrong-secret-456"})
    assert "secret-words-123" not in caplog.text and "wrong-secret-456" not in caplog.text
