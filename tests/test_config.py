import os

import pytest

from talent_scout.config import load_env, missing_llm_key, settings_from_env


@pytest.fixture(autouse=True)
def restore_environment(monkeypatch):
    # load_env writes to os.environ, so register every name first to have it undone.
    for name in ("ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.setenv(name, "")
    for name in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY", "JOBS_SOURCE", "LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)


def test_env_file_wins_over_a_machine_wide_setting(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://proxy.example.com")
    env = tmp_path / ".env"
    env.write_text("ANTHROPIC_BASE_URL=https://api.anthropic.com\n")

    load_env(env)

    assert os.environ["ANTHROPIC_BASE_URL"] == "https://api.anthropic.com"


def test_blank_line_in_env_file_keeps_the_existing_key(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "set-on-the-machine")
    env = tmp_path / ".env"
    env.write_text("ANTHROPIC_API_KEY=\n")

    load_env(env)

    assert os.environ["ANTHROPIC_API_KEY"] == "set-on-the-machine"


def test_jobs_source_falls_back_to_offline_without_keys(monkeypatch):
    assert settings_from_env().use_offline_jobs is True

    monkeypatch.setenv("ADZUNA_APP_ID", "id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key")
    assert settings_from_env().use_offline_jobs is False


def test_missing_llm_key_names_the_variable_to_set(monkeypatch):
    assert missing_llm_key("anthropic:claude-opus-5-5") == "ANTHROPIC_API_KEY"

    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert missing_llm_key("anthropic:claude-opus-5-5") is None


def test_gemini_key_is_accepted_under_either_name(monkeypatch):
    assert missing_llm_key("google_genai:gemini-3.5-flash-lite") == "GOOGLE_API_KEY"

    monkeypatch.setenv("GEMINI_API_KEY", "x")
    assert missing_llm_key("google_genai:gemini-3.5-flash-lite") is None
