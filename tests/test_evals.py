import re

from evals.ask_or_skip import load_cases, score

from talent_scout.prompts.intake import SYSTEM
from tests.conftest import ENGINEER_TEXAS, parsed


def test_score_counts_right_missed_and_needless_questions(make_deps):
    cases = [
        {"request": "Data Analyst, Bangalore", "ask": []},
        {"request": "Engineer, Texas", "ask": ["role", "place"]},
        {"request": "Engineer, Austin", "ask": ["role"]},
        {"request": "Nurse, Leeds", "ask": []},
    ]
    deps = make_deps({"ParsedRequest": [parsed(), ENGINEER_TEXAS, parsed(), ENGINEER_TEXAS]})

    results = score(cases, deps)

    assert [r["verdict"] for r in results] == ["right", "right", "missed", "needless"]


def test_the_labels_cover_both_decisions():
    cases = load_cases()

    assert len({c["request"] for c in cases}) == len(cases) == 36
    assert sum(not c["ask"] for c in cases) == 18
    assert {topic for c in cases for topic in c["ask"]} == {"role", "place"}


def test_held_out_requests_share_no_names_with_the_prompt():
    """Otherwise the score would show that the model can copy our examples."""
    prompt = set(re.findall(r"\w+", SYSTEM.lower()))
    held_out = [c["request"] for c in load_cases() if c.get("held_out")]

    assert len(held_out) == 12
    assert not {w for r in held_out for w in re.findall(r"\w+", r.lower())} & prompt
