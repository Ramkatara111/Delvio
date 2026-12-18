"""Tests for research_agent.settings_file: your own settings in settings.toml (D-076)."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from research_agent import config
from research_agent.settings_file import SETTINGS, SettingsError, apply_settings, read_settings

ROOT = Path(__file__).resolve().parent.parent


def write(tmp_path, text: str) -> Path:
    path = tmp_path / "settings.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_no_file_changes_nothing(tmp_path) -> None:
    assert read_settings(tmp_path / "missing.toml") == {}


def test_settings_are_read_into_their_config_names(tmp_path) -> None:
    path = write(tmp_path, '[research]\nquestions = 3\npages_per_question = 2\n\n[gemini]\nmodel = " gemini-x "\n')
    assert read_settings(path) == {"PLAN_MAX_QUESTIONS": 3, "RESEARCH_PAGES_PER_QUESTION": 2, "GEMINI_MODEL": "gemini-x"}


def test_apply_changes_the_namespace_and_remembers_the_default(tmp_path) -> None:
    namespace = {"PLAN_MAX_QUESTIONS": 5, "API_PORT": 8000}
    applied = apply_settings(namespace, write(tmp_path, "[research]\nquestions = 2\n"))
    assert namespace == {"PLAN_MAX_QUESTIONS": 2, "API_PORT": 8000}
    assert applied == {"PLAN_MAX_QUESTIONS": (5, 2)}


@pytest.mark.parametrize("text, message", [
    ("[research]\nqestions = 3\n", "unknown setting 'research.qestions'. Did you mean 'research.questions'?"),
    ("[colours]\nblue = 1\n", "unknown setting 'colours.blue'. Run '.\\agent settings'"),
    ("questions = 3\n", "must be inside a [section]"),
    ("[research]\nquestions = \"3\"\n", "'research.questions' must be a whole number"),
    ("[research]\nquestions = 2.5\n", "must be a whole number"),
    ("[research]\nquestions = true\n", "must be a whole number"),
    ("[research]\nquestions = 50\n", "'research.questions' must be between 1 and 10 (got 50)"),
    ("[gemini]\nmodel = 3\n", "'gemini.model' must be text in quotes"),
    ("[gemini]\nmodel = \"  \"\n", "must be text in quotes"),
    ("[research\nquestions = 3\n", "settings.toml:"),          # broken TOML: the parser's message, with the line
])
def test_mistakes_give_a_clear_error(tmp_path, text, message) -> None:
    with pytest.raises(SettingsError) as error:
        read_settings(write(tmp_path, text))
    assert message in str(error.value)


def test_every_setting_names_a_real_config_value_of_its_type() -> None:
    for key, setting in SETTINGS.items():
        assert hasattr(config, setting.name), key
        assert isinstance(getattr(config, setting.name), setting.kind), key


def test_the_example_file_lists_every_setting_with_its_default() -> None:
    example = (ROOT / "settings.example.toml").read_text(encoding="utf-8")
    assert read_settings(ROOT / "settings.example.toml") == {}      # all commented out: changes nothing
    for key, setting in SETTINGS.items():
        value = getattr(config, setting.name)
        shown = f'"{value}"' if isinstance(value, str) else str(value)
        assert f"# {key.split('.')[1]} = {shown} " in example, key


def run_agent(settings: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, RESEARCH_AGENT_SETTINGS=str(settings), PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, "-m", "research_agent", *args], cwd=ROOT, env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=120)


def test_the_agent_uses_the_settings_file_everywhere(tmp_path) -> None:
    """A real program start: the changed values reach config and the defaults of other modules."""
    path = write(tmp_path, "[research]\nquestions = 2\n")
    env = dict(os.environ, RESEARCH_AGENT_SETTINGS=str(path))
    code = ("from research_agent import config; from research_agent.agent.planner import make_plan; "
            "import inspect; print(config.PLAN_MAX_QUESTIONS, "
            "inspect.signature(make_plan).parameters['max_questions'].default)")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert out.stdout.split() == ["2", "2"], out.stderr
    shown = run_agent(path, "settings").stdout
    assert "questions = 2   <- yours (default 5)" in shown


def test_a_bad_settings_file_stops_the_agent_with_a_clear_message(tmp_path) -> None:
    out = run_agent(write(tmp_path, "[research]\nquestions = 99\n"), "list")
    assert out.returncode == 2
    assert out.stdout.startswith("Settings problem: settings.toml: 'research.questions' must be between 1 and 10")
    assert "Traceback" not in out.stdout + out.stderr
