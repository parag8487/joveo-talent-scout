import pytest

from talent_scout.nodes.plan import plan
from tests.conftest import PLAN_DRAFT

REQUEST = {
    "role": "Data Analyst",
    "location": "Bangalore",
    "location_scope": "city",
    "country": "in",
    "seniority": None,
    "work_mode": "any",
}


@pytest.fixture
def make_plan(make_deps):
    def run(draft=PLAN_DRAFT, **request) -> dict:
        return plan({"request": REQUEST | request}, make_deps({"SearchPlanDraft": [draft]}))

    return run


def test_the_requested_title_always_comes_first(make_plan):
    result = make_plan(PLAN_DRAFT | {"other_titles": ["BI Analyst", "data analyst", " "]})

    assert result["plan"]["titles"] == ["Data Analyst", "BI Analyst"]


def test_a_broader_title_is_not_listed_twice(make_plan):
    result = make_plan(PLAN_DRAFT | {"broader_titles": ["bi analyst", "Business Analyst"]})

    assert result["plan"]["broader_titles"] == ["Business Analyst"]


def test_only_a_city_gets_a_radius(make_plan):
    assert make_plan()["plan"]["radius_km"] == 30
    assert make_plan(location="Texas", location_scope="region")["plan"]["radius_km"] is None
    assert make_plan(location="", location_scope="country")["plan"]["radius_km"] is None


def test_remote_work_is_searched_for_by_keyword(make_plan):
    assert make_plan()["plan"]["keywords"] == ""
    assert make_plan(location="", location_scope="remote")["plan"]["keywords"] == "remote"
    remote = make_plan(work_mode="remote")

    assert remote["plan"]["keywords"] == "remote"
    assert any("word remote" in note for note in remote["assumptions"])


def test_a_work_mode_we_cannot_filter_on_is_noted(make_plan):
    (note,) = make_plan(work_mode="hybrid")["assumptions"]

    assert "hybrid" in note


def test_without_the_model_only_the_requested_title_is_searched(make_plan):
    result = make_plan(ConnectionError("down"))

    assert result["plan"]["titles"] == ["Data Analyst"]
    assert result["warnings"]


def test_a_title_that_drops_words_of_the_role_is_broader(make_plan):
    result = make_plan(PLAN_DRAFT | {"other_titles": ["Data Analyst"]}, role="Senior Data Analyst")

    assert result["plan"]["titles"] == ["Senior Data Analyst"]
    assert result["plan"]["broader_titles"] == ["Data Analyst", "Business Analyst"]
