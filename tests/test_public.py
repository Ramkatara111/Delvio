"""Ready for the public (9d, D-098): the server delivers the website, HTTPS-only cookies, safety headers."""
import pytest
from fastapi.testclient import TestClient

from research_agent import config
from research_agent.accounts import UserStore
from research_agent.api.app import create_app
from research_agent.api.jobs import JobManager
from research_agent.api.website import website_file
from tests.login import log_in


@pytest.fixture
def site(tmp_path):
    built = tmp_path / "dist"
    (built / "assets").mkdir(parents=True)
    (built / "index.html").write_text("<!doctype html><title>AI Research Agent</title><div id=root>", encoding="utf-8")
    (built / "assets" / "index-abc123.js").write_text("console.log('app')", encoding="utf-8")
    (built / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("not for the web", encoding="utf-8")
    app = create_app(JobManager(lambda *args: {}, run_in_thread=False),
                     users=UserStore(tmp_path / "users.db"), website_dir=built)
    return TestClient(app), built


def test_the_start_page_and_its_files_come_from_the_built_website(site):
    client, _ = site
    page = client.get("/")
    assert page.status_code == 200 and "<div id=root>" in page.text
    assert page.headers["cache-control"] == "no-cache"           # a new build shows at once
    script = client.get("/assets/index-abc123.js")
    assert script.text == "console.log('app')" and "immutable" in script.headers["cache-control"]
    assert client.get("/favicon.svg").text == "<svg/>"


def test_any_other_page_address_gets_the_app(site):
    client, _ = site
    assert "<div id=root>" in client.get("/some/page").text      # the app has one page; it decides what to show


def test_api_addresses_are_never_answered_with_the_website(site):
    client, _ = site
    assert client.get("/api/no-such-thing").status_code == 404
    assert client.get("/api/topics").status_code == 401          # the real API still asks for a login
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/docs").status_code == 200


@pytest.mark.parametrize("path", ["../secret.txt", "..%2Fsecret.txt", "assets/../../secret.txt", "%2e%2e/secret.txt"])
def test_no_file_outside_the_website_folder_can_be_read(site, path):
    client, _ = site
    answer = client.get("/" + path)
    assert "not for the web" not in answer.text


def test_website_file_refuses_paths_that_leave_the_folder(site, tmp_path):
    _, built = site
    assert website_file(built, "../secret.txt") is None
    assert website_file(built, str(tmp_path / "secret.txt")) is None     # an absolute path
    assert website_file(built, "assets") is None                          # a folder, not a file
    assert website_file(built, "favicon.svg") == (built / "favicon.svg").resolve()


def test_an_unbuilt_website_says_how_to_build_it(tmp_path):
    client = TestClient(create_app(JobManager(lambda *args: {}, run_in_thread=False),
                                   users=UserStore(tmp_path / "users.db"), website_dir=tmp_path / "nothing"))
    page = client.get("/")
    assert page.status_code == 503 and "npm run build" in page.text


def test_pages_may_not_be_shown_inside_other_sites(site):
    client, _ = site
    for answer in (client.get("/"), client.get("/api/health")):
        assert answer.headers["x-frame-options"] == "DENY"
        assert answer.headers["x-content-type-options"] == "nosniff"
        assert answer.headers["referrer-policy"] == "same-origin"


def cookie_header(answer) -> str:
    return answer.headers["set-cookie"]


def test_visitors_through_the_tunnel_get_https_only_cookies(site):
    client, _ = site
    answer = client.post("/api/auth/signup", json={"username": "alice", "password": "test password 123"},
                         headers={"X-Forwarded-Proto": "https"})
    assert answer.status_code == 201 and "Secure" in cookie_header(answer)
    assert "HttpOnly" in cookie_header(answer) and "SameSite=lax" in cookie_header(answer)
    logged_in = client.post("/api/auth/login", json={"username": "alice", "password": "test password 123"},
                            headers={"X-Forwarded-Proto": "https"})
    assert "Secure" in cookie_header(logged_in)


def test_on_this_computer_over_http_the_cookie_still_works(site):
    client, _ = site
    answer = client.post("/api/auth/signup", json={"username": "bob", "password": "test password 123"})
    assert "Secure" not in cookie_header(answer)                 # else plain http://127.0.0.1 couldn't log in


def test_the_setting_makes_every_cookie_https_only(site, monkeypatch):
    client, _ = site
    monkeypatch.setattr(config, "SESSION_COOKIE_SECURE", True)
    answer = client.post("/api/auth/signup", json={"username": "carol", "password": "test password 123"})
    assert "Secure" in cookie_header(answer)


def test_the_whole_site_works_from_one_address(site):
    client, _ = site
    log_in(client, "dave")                                      # same address: no CORS needed at all
    assert client.get("/api/auth/me").json()["username"] == "dave"
    assert client.get("/api/topics").status_code == 200
