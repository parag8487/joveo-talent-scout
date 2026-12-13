import pytest

from talent_scout.config import Settings
from talent_scout.nodes.intake import intake
from tests.conftest import ENGINEER_TEXAS, parsed


@pytest.fixture
def read(make_deps):
    """Run the intake node on one scripted reading of the request."""

    def run(reading, request="(scripted)", **state) -> dict:
        deps = make_deps({"ParsedRequest": [reading]})
        return intake({"raw_request": request, **state}, deps)

    return run


def test_a_clear_request_goes_ahead_without_questions(read):
    result = read(parsed())

    assert result["questions"] == []
    assert result["request"]["role"] == "Data Analyst"
    assert result["request"]["location"] == "Bangalore"
    assert result["request"]["country"] == "in"


def test_an_ambiguous_request_asks_about_the_role_and_the_place(read):
    result = read(ENGINEER_TEXAS)

    assert result["questions"] == [
        "Software, civil or mechanical engineering?",
        "All of Texas, or one metro area such as Austin or Houston?",
    ]
    assert "request" not in result


def test_a_question_about_a_clear_role_is_not_asked(read):
    result = read(parsed(role_question="Junior or senior?"))

    assert result["questions"] == []


def test_a_missing_role_is_asked_for_even_if_the_model_saw_no_problem(read):
    assert read(parsed(role=None))["questions"] == ["Which job title are you hiring for?"]


def test_a_missing_place_is_asked_for(read):
    (question,) = read(parsed(location=None, location_scope="missing"))["questions"]

    assert question.startswith("Which city or region")


def test_an_unknown_country_is_asked_for_instead_of_assumed(read):
    result = read(parsed(location=None, location_scope="remote", country_code=None))

    assert result["questions"] == ["Which country should I search in?"]


def test_a_country_without_data_gets_the_list_of_countries(read):
    (question,) = read(parsed(location="Tokyo", country_code="jp"))["questions"]

    assert "India" in question and "United Kingdom" in question


def test_a_whole_country_is_not_passed_on_as_a_place_name(read):
    result = read(parsed(location="India", location_scope="country"))

    assert result["request"]["location"] == ""


def test_after_two_rounds_it_goes_ahead_and_says_so(read):
    result = read(ENGINEER_TEXAS, clarify_rounds=2)

    assert result["questions"] == []
    assert result["request"]["role"] == "Engineer"
    assert any("Still unclear" in note for note in result["assumptions"])


def test_a_gap_left_at_the_end_is_filled_and_noted(read):
    vague = parsed(location=None, location_scope="missing", country_code=None)

    result = read(vague, clarify_rounds=2)

    assert result["request"]["country"] == "us"
    assert result["request"]["location_scope"] == "country"
    assert any("United States" in note for note in result["assumptions"])


@pytest.mark.parametrize(
    ("role", "seniority", "searched"),
    [
        ("Data Analyst", "Senior", "Senior Data Analyst"),
        ("Data Analyst", "sr. level", "Senior Data Analyst"),
        ("Senior Data Analyst", "senior", "Senior Data Analyst"),
        ("Sr Data Analyst", "senior", "Sr Data Analyst"),
    ],
)
def test_a_level_that_job_titles_use_becomes_part_of_the_title(read, role, seniority, searched):
    result = read(parsed(role=role, seniority=seniority))

    assert result["request"]["role"] == searched
    assert result["assumptions"] == []


def test_a_level_that_job_titles_do_not_use_is_noted(read):
    result = read(parsed(seniority="mid-level"))

    assert result["request"]["role"] == "Data Analyst"
    assert any("mid-level" in note for note in result["assumptions"])


def test_the_model_sees_earlier_answers(make_deps):
    deps = make_deps({"ParsedRequest": [parsed()]})
    qa = [{"question": "Which field?", "answer": "Software"}]

    intake({"raw_request": "Engineer, Texas", "qa": qa}, deps)

    assert "Q: Which field?\nA: Software" in deps.model.last_prompt


def test_a_plain_request_is_split_at_the_comma_when_the_model_is_down(read):
    result = read(ConnectionError("down"), request="Data Analyst, Bangalore")

    assert result["request"]["role"] == "Data Analyst"
    assert result["request"]["location"] == "Bangalore"
    assert result["request"]["country"] == "in"
    assert any("model could not" in warning for warning in result["warnings"])


def test_a_wrong_default_country_is_reported_at_start():
    with pytest.raises(ValueError, match="DEFAULT_COUNTRY"):
        Settings(default_country="uk")


def test_without_a_role_after_two_rounds_the_place_is_not_part_of_the_title(read):
    result = read(parsed(role=None), request="Engineer, Texas", clarify_rounds=2)

    assert result["request"]["role"] == "Engineer"


def test_the_model_is_told_when_it_cannot_ask_again(make_deps):
    deps = make_deps({"ParsedRequest": [ENGINEER_TEXAS]})

    intake({"raw_request": "Engineer, Texas", "clarify_rounds": 1}, deps)
    assert "No more questions" not in deps.model.last_prompt

    intake({"raw_request": "Engineer, Texas", "clarify_rounds": 2}, deps)
    assert "No more questions" in deps.model.last_prompt
