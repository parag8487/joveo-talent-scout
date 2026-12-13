from talent_scout.graph import build_graph, route_after_fetch
from talent_scout.nodes.broaden import broaden
from talent_scout.runner import start_run
from talent_scout.tools.adzuna import JobsAPIError, SearchResult
from talent_scout.tools.offline import OfflineJobs
from tests.conftest import parsed, script
from tests.test_fetch import PLAN

FOUND = {"rows": 10, "error": None}


def after_fetch(analysed, attempts=1, error=None):
    return {
        "counts": {"analysed": analysed},
        "fetch_attempts": attempts,
        "searches": [FOUND | {"error": error}],
    }


def test_route_after_fetch(make_deps):
    settings = make_deps({}).settings

    assert route_after_fetch(after_fetch(30), settings) == "analyse"
    assert route_after_fetch(after_fetch(29), settings) == "broaden"
    assert route_after_fetch(after_fetch(0, attempts=3), settings) == "analyse"
    assert route_after_fetch(after_fetch(0, error="HTTP 503"), settings) == "analyse"


def test_first_older_ads_then_the_whole_country_for_the_same_job():
    first = broaden({"plan": PLAN, "counts": {"analysed": 4}, "fetch_attempts": 1})["plan"]
    assert (first["window_days"], first["where"]) == (60, "Bangalore")

    second = broaden({"plan": first, "counts": {"analysed": 9}, "fetch_attempts": 2})["plan"]
    assert (second["where"], second["radius_km"], second["window_days"]) == ("", None, 60)

    # Ads for a neighbouring job would outnumber the few for this one and change its skills.
    assert first["titles"] == second["titles"] == PLAN["titles"]


def test_neighbouring_titles_only_when_the_search_already_covers_the_country():
    plan = PLAN | {"where": "", "radius_km": None, "window_days": 60}

    result = broaden({"plan": plan, "counts": {"analysed": 9}, "fetch_attempts": 2})

    assert result["plan"]["titles"] == ["Data Analyst", "BI Analyst", "Business Analyst"]
    assert "Business Analyst" in result["assumptions"][0]


def test_a_country_wide_search_without_neighbouring_titles_goes_further_back():
    plan = PLAN | {"where": "", "radius_km": None, "window_days": 60, "broader_titles": []}

    result = broaden({"plan": plan, "counts": {"analysed": 9}, "fetch_attempts": 2})

    assert result["plan"]["window_days"] == 90


def test_a_rare_role_is_broadened_twice_and_the_brief_is_told(make_deps):
    class Rare(OfflineJobs):
        def search(self, query):
            result = super().search(query)
            return SearchResult(3, result.postings[:3])

    deps = make_deps(script(ParsedRequest=[parsed(role="Falconer")]))
    deps.jobs = Rare()

    state = start_run(build_graph(deps), "Falconer, Bangalore").state

    assert state["fetch_attempts"] == 3
    assert state["ads_as_asked"] <= 6
    assert len([a for a in state["assumptions"] if " relevant ads so far" in a]) == 2
    assert state["rows"]


def test_an_outage_is_not_treated_as_an_empty_market(make_deps):
    class Down(OfflineJobs):
        def search(self, query):
            raise JobsAPIError("Adzuna failed 4 times: HTTP 503")

    deps = make_deps(script())
    deps.jobs = Down()

    state = start_run(build_graph(deps), "Data Analyst, Bangalore").state

    assert state["fetch_attempts"] == 1
    assert state["rows"] == []
