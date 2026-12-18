"""Tests for research_agent.cli (the command line, D-056), with fakes - no quota used."""
import pytest

from research_agent import cli
from research_agent.agent.planner import PlanError
from tests.test_answer import HITS, FakeKB, FakeLLM, reply


class Output:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def __call__(self, text: str) -> None:
        self.lines.append(text)

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


def args_for(*argv: str):
    return cli.build_parser().parse_args(list(argv))


def test_commands_need_their_text() -> None:
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["research"])
    with pytest.raises(SystemExit):
        cli.main(["ask"], say=Output())
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["ask", "q", "--research", "--no-research"])
    assert args_for("research", "coffee", "--questions", "2").questions == 2


# --- research ---------------------------------------------------------------------------

class Done:
    def __init__(self, sources: int = 3) -> None:
        added = type("Added", (), {"notes": 12, "chunks": 30})()
        result = type("Run", (), {"sources": ["s"] * sources})()
        self.outcome = type("Outcome", (), {"added": added, "result": result})()
        point = type("Point", (), {"text": "Coffee is widely drunk."})()
        self.report = type("Report", (), {"summary": [point]})()
        self.report_file = "reports/coffee.md"
        self.cost = None


def test_research_prints_the_summary_and_report_path(monkeypatch) -> None:
    import research_agent.agent.orchestrator as orchestrator
    calls = []
    monkeypatch.setattr(orchestrator, "research_and_report",
                        lambda topic, **kw: calls.append((topic, kw["questions"], kw["pages"])) or Done())
    out = Output()
    assert cli.research_command("coffee", 2, 1, kb=object(), say=out)
    assert calls == [("coffee", 2, 1)]
    assert "3 sources; 12 notes and 30 chunks added" in out.text
    assert "- Coffee is widely drunk." in out.text and "Report saved: reports/coffee.md" in out.text


def test_research_failure_is_reported(monkeypatch) -> None:
    import research_agent.agent.orchestrator as orchestrator

    def fail(topic, **kw):
        raise PlanError("no plan")
    monkeypatch.setattr(orchestrator, "research_and_report", fail)
    out = Output()
    assert not cli.research_command("coffee", 2, 1, kb=object(), say=out)
    assert out.lines[-1] == "Research failed: no plan"


# --- ask ----------------------------------------------------------------------------------

def test_ask_answers_a_question() -> None:
    out = Output()
    llm = FakeLLM(reply(("DeepSeek was founded in July 2023 by Liang Wenfeng.", [1])))
    code = cli.ask_command(args_for("ask", "Who founded DeepSeek?"), FakeKB(HITS), out, input, llm=llm)
    assert code == 0 and "founded in July 2023 by Liang Wenfeng. [1]" in out.text
    assert "passages shown to fake" in out.text


def test_a_new_topic_is_offered_as_research_and_answered_if_declined() -> None:
    out, asked = Output(), []
    llm = FakeLLM(reply(("A fact.", [1])))
    kb = FakeKB(HITS)
    args = args_for("ask", "Tell me everything about DeepSeek")
    cli.ask_command(args, kb, out, lambda prompt: asked.append(prompt) or "n", llm=llm)
    assert "This looks like a new research topic: asks for research ('tell me everything')." in out.text
    assert "Research it and write a report?" in asked[0]
    assert "Answering from the saved research instead." in out.text and "A fact. [1]" in out.text
    assert len(asked) == 1                  # one offer per input


def test_a_new_topic_is_researched_when_accepted(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(cli, "research_command", lambda topic, q, p, kb, say: calls.append(topic) or True)
    code = cli.ask_command(args_for("ask", "Research solar power", "--research"), FakeKB(HITS), Output(), input,
                           llm=FakeLLM())
    assert code == 0 and calls == ["Research solar power"]


def test_no_research_never_offers() -> None:
    out = Output()
    llm = FakeLLM(reply(missing="Nothing about solar power."))
    code = cli.ask_command(args_for("ask", "How much solar power does Germany make?", "--no-research"),
                           FakeKB(HITS), out, lambda p: pytest.fail("asked"), llm=llm)
    assert code == 1 and "I don't know from the saved research." in out.text


def test_chat_keeps_asking_until_an_empty_line() -> None:
    out = Output()
    inputs = iter(["What is DeepSeek V3?", "How much did it cost?", ""])
    llm = FakeLLM(reply(("DeepSeek V3 is a model.", [4])),
                  {"standalone_question": "How much did DeepSeek V3 cost?"},
                  reply(("Training DeepSeek V3 cost $5.6M.", [4])))
    code = cli.ask_command(args_for("ask", "--chat", "--no-research"), FakeKB(HITS), out,
                           lambda prompt: next(inputs), llm=llm)
    assert code == 0
    assert "(understood as: How much did DeepSeek V3 cost?)" in out.text
    assert out.lines[-1] == "\n2 question(s) in this chat."


def test_passages_need_no_gemini() -> None:
    out = Output()
    code = cli.ask_command(args_for("ask", "Who founded DeepSeek?", "--passages"), FakeKB(HITS), out, input,
                           llm=FakeLLM())
    assert code == 0 and out.text.startswith('[1] note from "Title of https://a.com"')


def test_main_runs_a_command(monkeypatch) -> None:
    monkeypatch.setattr(cli, "open_knowledge_base", lambda: "kb")
    monkeypatch.setattr(cli, "setup_logging", lambda name: f"logs/{name}.log")
    seen = []
    monkeypatch.setattr(cli, "research_command", lambda topic, q, p, kb, say: seen.append((topic, kb)) or True)
    out = Output()
    assert cli.main(["research", "coffee"], say=out) == 0
    assert seen == [("coffee", "kb")] and out.lines[0] == "Log file: logs/research.log\n"
