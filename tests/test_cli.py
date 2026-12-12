import builtins
import json
import re

import pytest

from talent_scout import cli
from talent_scout.config import Settings
from tests.conftest import ENGINEER_TEXAS, parsed, script


@pytest.fixture
def run(make_deps, monkeypatch, capsys, tmp_path):
    """Run the command line on scripted model answers. Returns (exit code, stdout, stderr)."""
    monkeypatch.chdir(tmp_path)  # saved runs go to the current folder

    def go(*argv, answers=None, typed=()):
        typed = list(typed)

        def type_next(prompt=""):
            if not typed:
                raise EOFError
            if typed[0] is KeyboardInterrupt:
                raise typed.pop(0)
            return typed.pop(0)

        monkeypatch.setattr(cli, "get_settings", Settings)
        monkeypatch.setattr(cli, "missing_llm_key", lambda model: None)
        monkeypatch.setattr(cli, "make_deps", lambda settings: make_deps(answers or script()))
        monkeypatch.setattr(builtins, "input", type_next)
        code = cli.main(list(argv))
        out, err = capsys.readouterr()
        return code, out, err

    return go


ASKS_FIRST = script(ParsedRequest=[ENGINEER_TEXAS, parsed(role="Software Engineer")])


def test_shows_each_decision_and_then_the_brief(run):
    code, out, err = run("Data Analyst, Bangalore")

    assert code == 0
    assert "Read as Data Analyst, Bangalore (IN)." in err
    assert "made-up postings" in err
    assert out.startswith("# Data Analyst, Bangalore")


def test_saves_the_brief_as_json_and_markdown(run, tmp_path):
    run("Data Analyst, Bangalore", "--out", str(tmp_path / "new"))

    saved = json.loads((tmp_path / "new" / "data-analyst-bangalore-india.json").read_text("utf-8"))
    assert saved["role"] == "Data Analyst"
    assert (
        (tmp_path / "new" / "data-analyst-bangalore-india.md").read_text("utf-8").startswith("# ")
    )


def test_the_file_is_named_after_what_was_searched_not_what_was_typed(run, tmp_path):
    run("Data Analyst, Bangalore", "--review", "--out", str(tmp_path / "new"), typed=["", "Pune"])

    assert (tmp_path / "new" / "data-analyst-pune-india.json").exists()


def test_asks_the_questions_and_uses_what_was_typed(run):
    _, _, err = run("Engineer, Texas", answers=ASKS_FIRST, typed=["Software", "Austin"])

    assert "Software, civil or mechanical engineering?" in err
    assert "Read as Software Engineer" in err


def test_answers_can_be_given_up_front(run):
    code, _, err = run("Engineer, Texas", "--answers", "Software", "Austin", answers=ASKS_FIRST)

    assert code == 0
    assert "> Software" in err and "> Austin" in err


def test_goes_ahead_when_nobody_is_there_to_answer(run):
    code, _, err = run("Engineer, Texas", answers=ASKS_FIRST)

    assert code == 0
    assert "(no answer)" in err


def test_the_plan_can_be_edited_before_the_search(run):
    _, _, err = run("Data Analyst, Bangalore", "--review", typed=["Data Analyst, MIS Analyst", ""])

    assert "Titles [Data Analyst, BI Analyst]" in err
    assert "'MIS Analyst' in Bangalore" in err


def test_a_run_left_at_a_question_can_be_resumed_later(run):
    code, out, err = run("Engineer, Texas", answers=ASKS_FIRST, typed=[KeyboardInterrupt])
    assert (code, out) == (130, "")
    thread_id = re.search(r"--resume (\w+)", err).group(1)

    reads_answers = script(ParsedRequest=[parsed(role="Software Engineer")])
    code, out, err = run("--resume", thread_id, answers=reads_answers, typed=["Software", "Austin"])

    assert code == 0
    assert "Software, civil or mechanical engineering?" in err
    assert "**Austin**" in out


def test_resuming_an_unknown_run_is_an_error(run):
    code, _, err = run("--resume", "nope")

    assert code == 2
    assert "No run" in err


def test_the_currency_is_remembered(run):
    run("Data Analyst, Bangalore", "--currency", "usd")
    _, out, _ = run("Data Analyst, Bangalore")

    assert "**Salary band:** USD" in out


def test_an_unknown_currency_is_an_error(run):
    assert run("Data Analyst, Bangalore", "--currency", "XYZ")[0] == 2


def test_a_missing_model_key_stops_the_run_before_it_starts(monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_settings", Settings)
    monkeypatch.setattr(cli, "missing_llm_key", lambda model: "ANTHROPIC_API_KEY")

    assert cli.main(["Data Analyst, Bangalore"]) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_says_when_claude_calls_go_to_another_server(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://proxy.example.com")

    assert any("proxy.example.com" in note for note in cli.startup_notes(Settings()))
