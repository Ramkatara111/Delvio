"""Clear error messages for setup problems (Phase 8): missing or wrong keys, no
internet, a busy port. Each problem must say what happened and what to do."""
import socket

import httpx2
import pytest
from google.genai import errors
from tavily import errors as tavily_errors

from research_agent import config
from research_agent.llm import LLMConnectionError, LLMError
from research_agent.tools.search import SearchError, SearchSetupError
from tests.test_llm import api_error, make_client, ok
from tests.test_search import make_search
from tests.login import log_in


# --- API keys ------------------------------------------------------------------

def test_a_missing_key_says_where_to_put_it_and_where_to_get_it(monkeypatch) -> None:
    monkeypatch.setenv("TAVILY_API_KEY", "")
    with pytest.raises(config.MissingAPIKeyError) as error:
        config.get_api_key("TAVILY_API_KEY")
    message = str(error.value)
    assert "TAVILY_API_KEY is not set" in message and ".env" in message and "https://app.tavily.com" in message


def test_research_checks_both_keys_before_spending_anything(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "set")
    monkeypatch.setenv("TAVILY_API_KEY", "")
    with pytest.raises(config.MissingAPIKeyError, match="TAVILY_API_KEY"):
        config.require_research_keys()


def test_a_wrong_gemini_key_is_named_as_such() -> None:
    wrong = errors.ClientError(400, {"error": {"code": 400, "status": "INVALID_ARGUMENT",
                                               "message": "API key not valid. Please pass a valid API key."}})
    client, fake, _ = make_client([wrong, ok()])
    with pytest.raises(LLMError) as error:
        client.generate("q")
    assert str(error.value) == ("Gemini rejected the API key. Check GEMINI_API_KEY in .env "
                                "(a free key comes from https://aistudio.google.com).")
    assert len(fake.models_called) == 1                     # no retries: they can't help


def test_other_refusals_keep_googles_reason_without_a_double_full_stop() -> None:
    client, _, _ = make_client([api_error(400, "INVALID_ARGUMENT")])
    with pytest.raises(LLMError) as error:
        client.generate("q")
    assert ".." not in str(error.value) and "Retrying will not help" in str(error.value)


@pytest.mark.parametrize("error", [tavily_errors.InvalidAPIKeyError("bad"),
                                   tavily_errors.UsageLimitExceededError("limit")])
def test_a_wrong_tavily_key_or_no_searches_left_is_a_setup_error(error) -> None:
    search, _, _ = make_search([error])
    with pytest.raises(SearchSetupError):
        search.search("x")


def test_a_setup_error_stops_the_research_run() -> None:
    from tests.test_researcher import FakeFetcher, FakeLLM, plan
    from research_agent.agent.researcher import Researcher

    class WrongKeySearch:
        calls = 0

        def search(self, query):
            WrongKeySearch.calls += 1
            raise SearchSetupError("Tavily rejected the API key. Check TAVILY_API_KEY in .env.")

    researcher = Researcher(llm=FakeLLM(), search=WrongKeySearch(), fetcher=FakeFetcher(), max_rounds=3)
    with pytest.raises(SearchSetupError):
        researcher.research(plan("q1", "q2"))
    assert WrongKeySearch.calls == 1            # not one failed search per round and question


def test_one_failed_search_still_does_not_stop_the_run() -> None:
    from tests.test_researcher import FakeFetcher, FakeLLM, FakeSearch, plan
    from research_agent.agent.researcher import Researcher

    class FlakySearch(FakeSearch):
        def search(self, query):
            if query == "q1":
                raise SearchError("Could not reach Tavily after 2 tries (ConnectionError).")
            return super().search(query)

    researcher = Researcher(llm=FakeLLM(), search=FlakySearch({"q2": ["https://b.com"]}), fetcher=FakeFetcher(),
                            max_rounds=1, min_sources=1)
    result = researcher.research(plan("q1", "q2"))
    assert result.findings[1].pages and "search failed" in result.findings[0].skipped[0]


# --- No internet ---------------------------------------------------------------

def test_no_connection_stops_after_two_tries_with_a_clear_message() -> None:
    client, fake, sleeps = make_client([httpx2.ConnectError("no route")] * 10, passes=2)
    with pytest.raises(LLMConnectionError) as error:
        client.generate("q")
    assert "Check your internet connection" in str(error.value)
    assert len(fake.models_called) == 2 and sum(sleeps) < 5   # seconds, not minutes


def test_a_slow_answer_is_still_retried_normally() -> None:
    client, fake, _ = make_client([httpx2.ReadTimeout("slow"), httpx2.ReadTimeout("slow"), ok()])
    assert client.generate("q").text == "hello" and len(fake.models_called) == 3


# --- The command line and the web server --------------------------------------

def test_the_command_line_shows_a_missing_key_as_one_line(monkeypatch) -> None:
    from research_agent import cli
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setattr(cli, "setup_logging", lambda name: "log.txt")
    monkeypatch.setattr(cli, "open_knowledge_base", lambda: None)

    def ask(args, kb, say, ask_user):
        config.get_api_key("GEMINI_API_KEY")

    monkeypatch.setattr(cli, "ask_command", ask)
    lines: list[str] = []
    assert cli.main(["ask", "Who founded DeepSeek?"], say=lines.append) == 2
    assert lines[-1].startswith("Setup problem: GEMINI_API_KEY is not set.")


def test_serve_refuses_a_busy_port_with_advice() -> None:
    from research_agent.cli import port_is_free, serve_command
    with socket.socket() as busy:
        busy.bind((config.API_HOST, 0))
        busy.listen()
        port = busy.getsockname()[1]
        assert not port_is_free(config.API_HOST, port)
        lines: list[str] = []
        assert serve_command(port, lines.append) == 1
    assert f"Port {port} is already in use" in lines[0] and f"--port {port + 1}" in lines[0]
    assert port_is_free(config.API_HOST, port)


def test_the_web_server_answers_a_missing_key_with_503_and_the_fix(monkeypatch) -> None:
    from fastapi.testclient import TestClient
    from research_agent.api.app import create_app
    from research_agent.api.chat import ChatStore

    class NoKeyChats(ChatStore):
        def ask(self, *args, **kwargs):
            raise config.MissingAPIKeyError("GEMINI_API_KEY is not set. Open .env and add a line like 'GEMINI_API_KEY=your-key'.")

    client = log_in(TestClient(create_app(chats=NoKeyChats(knowledge_base=None))))
    response = client.post("/api/ask", json={"question": "Who founded DeepSeek?"})
    assert response.status_code == 503
    assert response.json()["detail"].startswith("GEMINI_API_KEY is not set")


def test_a_model_that_cannot_be_downloaded_gives_a_setup_error() -> None:
    from research_agent.knowledge.local_model import load_local_first
    tries: list[bool] = []

    def load(local_only: bool):
        tries.append(local_only)
        raise OSError("We couldn't connect to 'https://huggingface.co'")

    with pytest.raises(config.ModelDownloadError) as error:
        load_local_first(load, "the embedding model all-MiniLM-L6-v2")
    assert tries == [True, False]
    assert str(error.value).startswith("The embedding model all-MiniLM-L6-v2 isn't on this computer yet")
    assert "Check your internet connection" in str(error.value)
    assert isinstance(error.value, config.SetupError)
