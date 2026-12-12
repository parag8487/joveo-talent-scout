from talent_scout.graph import build_graph
from talent_scout.nodes.review import apply_edits
from talent_scout.runner import resume_run, start_run
from tests.conftest import script
from tests.test_fetch import PLAN


def test_no_review_unless_asked_for(make_deps):
    assert start_run(build_graph(make_deps(script())), "Data Analyst, Bangalore").pause is None


def test_pauses_with_the_plan_before_any_search(make_deps):
    graph = build_graph(make_deps(script()))

    paused = start_run(graph, "Data Analyst, Bangalore", review=True)

    assert paused.pause["type"] == "plan_review"
    assert paused.pause["plan"]["titles"] == ["Data Analyst", "BI Analyst"]
    assert "searches" not in paused.state or not paused.state["searches"]


def test_the_search_follows_the_edited_plan(make_deps):
    graph = build_graph(make_deps(script()))
    paused = start_run(graph, "Data Analyst, Bangalore", review=True)

    done = resume_run(
        graph, paused.thread_id, {"titles": ["Data Analyst", "MIS Analyst"], "where": "Pune"}
    )

    assert {(s["title"], s["where"]) for s in done.state["searches"]} == {
        ("Data Analyst", "Pune"),
        ("MIS Analyst", "Pune"),
    }
    assert any("MIS Analyst" in a for a in done.state["assumptions"])
    assert "Pune" in done.state["brief"]["place"]


def test_approving_changes_nothing():
    for answer in ("", "ok", None, {}, {"titles": []}, {"titles": [" "]}, ["x"]):
        assert apply_edits(PLAN, answer) == PLAN


def test_only_titles_place_and_window_can_be_edited():
    edited = apply_edits(PLAN, {"window_days": 14, "country": "us", "where": "Pune"})

    assert (edited["window_days"], edited["where"], edited["country"]) == (14, "Pune", "in")
    assert apply_edits(PLAN, {"window_days": "soon"})["window_days"] == 30


def test_the_whole_country_has_no_radius():
    edited = apply_edits(PLAN, {"where": ""})

    assert (edited["where"], edited["radius_km"]) == ("", None)


def test_a_broader_title_the_user_picks_becomes_a_normal_one(make_deps):
    graph = build_graph(make_deps(script()))
    paused = start_run(graph, "Data Analyst, Bangalore", review=True)

    brief = resume_run(graph, paused.thread_id, {"titles": ["Business Analyst"]}).state["brief"]

    assert brief["recommendation"]["title"] == "Business Analyst"
    assert '"Business Analyst"' in brief["insights"][0]["evidence"]
