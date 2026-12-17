"""Tests for research_agent.config (no internet, no API quota used)."""
import pytest

from research_agent import config


def test_project_root_is_the_repository_folder() -> None:
    """PROJECT_ROOT must point at the folder that holds PLAN.md."""
    assert (config.PROJECT_ROOT / "PLAN.md").is_file()
    assert config.ENV_FILE == config.PROJECT_ROOT / ".env"


def test_model_names_are_set() -> None:
    assert config.GEMINI_MODEL
    assert config.GEMINI_FALLBACK_MODEL
    assert config.GEMINI_MODEL != config.GEMINI_FALLBACK_MODEL


def test_get_api_key_returns_value_without_spaces(monkeypatch: pytest.MonkeyPatch) -> None:
    # monkeypatch sets a fake environment variable just for this test,
    # so we never touch the real key.
    monkeypatch.setenv("FAKE_TEST_KEY", "  abc123  ")
    assert config.get_api_key("FAKE_TEST_KEY") == "abc123"


@pytest.mark.parametrize("value", [None, "", "   "])
def test_get_api_key_missing_raises_helpful_error(
    monkeypatch: pytest.MonkeyPatch, value: str | None
) -> None:
    if value is None:
        monkeypatch.delenv("FAKE_TEST_KEY", raising=False)
    else:
        monkeypatch.setenv("FAKE_TEST_KEY", value)

    with pytest.raises(config.MissingAPIKeyError) as error:
        config.get_api_key("FAKE_TEST_KEY")

    # The message should tell the user exactly what to do.
    assert "FAKE_TEST_KEY" in str(error.value)
    assert ".env" in str(error.value)
