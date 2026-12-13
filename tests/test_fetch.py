from talent_scout.graph import build_graph
from talent_scout.nodes.fetch import fetch, keep_to_plan
from talent_scout.runner import start_run
from talent_scout.tools.adzuna import JobsAPIError
from talent_scout.tools.offline import OfflineJobs
from tests.conftest import script
from tests.fakes import ScriptedModel

PLAN = {
    "titles": ["Data Analyst", "BI Analyst"],
    "broader_titles": ["Business Analyst"],
    "rationale": "",
    "country": "in",
    "where": "Bangalore",
    "radius_km": 30,
    "keywords": "",
    "window_days": 30,
}


def asks(title, pages=1, **args) -> dict:
    return {"name": "search_jobs", "args": {"title": title, "pages": pages, **args}}


def test_the_model_decides_how_deep_to_search_each_title(make_deps):
    deps = make_deps({"tools": [[asks("Data Analyst", 3), asks("BI Analyst", 1)]]})

    result = fetch({"plan": PLAN}, deps)

    assert [s["rows"] for s in result["searches"]] == [150, 50]


def test_the_model_cannot_move_the_search_to_another_market(make_deps):
    stray = asks("Data Analyst", country="us", location="Mumbai", max_days_old=90)
    deps = make_deps({"tools": [[stray, asks("Data Engineer")]]})

    result = fetch({"plan": PLAN}, deps)

    assert {(s["country"], s["where"], s["window_days"]) for s in result["searches"]} == {
        ("in", "Bangalore", 30)
    }
    assert [s["title"] for s in result["searches"]] == ["Data Analyst", "BI Analyst"]


def test_requests_per_attempt_are_capped(make_deps):
    settings = make_deps({}).settings
    calls = [asks("Data Analyst", 50), asks("BI Analyst", 50)]

    pages = [args["pages"] for args in keep_to_plan(calls, PLAN, settings)]

    assert pages == [7, 1]


def test_the_requested_title_is_never_searched_thinly(make_deps):
    calls = [asks("Data Analyst", 1), asks("BI Analyst", 1)]

    pages = [args["pages"] for args in keep_to_plan(calls, PLAN, make_deps({}).settings)]

    assert pages == [3, 1]  # 150 ads are the target


def test_a_nonsense_page_count_is_replaced_by_an_even_share(make_deps):
    settings = make_deps({}).settings

    for nonsense in ("lots", -3, None):
        searches = keep_to_plan([asks("Data Analyst", nonsense)], PLAN, settings)
        assert [args["pages"] for args in searches] == [3, 2]


def test_the_plan_runs_without_tool_calls(make_deps):
    for no_calls in ([], ConnectionError("down")):
        result = fetch({"plan": PLAN}, make_deps({"tools": [no_calls]}))

        assert [s["rows"] for s in result["searches"]] == [150, 100]
        assert any("no usable tool calls" in w for w in result["warnings"])


def test_every_row_is_accounted_for_across_attempts(make_deps):
    deps = make_deps({"tools": [[]]})

    first = fetch({"plan": PLAN}, deps)
    second = fetch(first | {"plan": PLAN}, deps)

    counts = second["counts"]
    assert counts["fetched"] == 500
    assert counts["repeats"] == 250
    assert counts["fetched"] == sum(v for k, v in counts.items() if k != "fetched")
    assert counts["analysed"] == len(second["postings"])


def test_stops_searching_once_the_jobs_api_has_given_up(make_deps):
    class GoesDown(OfflineJobs):
        searched = []

        def search(self, query):
            self.searched.append(query.title)
            raise JobsAPIError("Adzuna failed 4 times: HTTP 503")

    deps = make_deps({"tools": [[]]})
    deps.jobs = GoesDown()

    result = fetch({"plan": PLAN}, deps)

    assert deps.jobs.searched == ["Data Analyst"]
    assert result["postings"] == []
    assert any("HTTP 503" in w for w in result["warnings"])


def test_from_request_to_postings(make_deps):
    step = start_run(build_graph(make_deps(script())), "Data Analyst, Bangalore")

    assert step.pause is None
    assert len(step.state["postings"]) > 150
    assert all("Analyst" in p["title"] for p in step.state["postings"])


def test_the_fallback_model_calls_the_tool_when_the_first_cannot_be_reached(make_deps):
    deps = make_deps(script(tools=[ConnectionError("quota used up")]))
    deps.fallback_model = ScriptedModel(script())

    state = start_run(build_graph(deps), "Data Analyst, Bangalore").state

    assert deps.fallback_model.calls("tools") == 1
    assert not any("no usable tool calls" in warning for warning in state["warnings"])
