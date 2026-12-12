from datetime import date, timedelta

from talent_scout.config import Settings
from talent_scout.tools.adzuna import AdzunaClient, JobQuery, JobsAPIError, SearchResult
from talent_scout.tools.offline import OfflineJobs
from talent_scout.tools.search import make_jobs_source, make_search_tool


class FailsOnPageTwo:
    name = "flaky"

    def search(self, query: JobQuery) -> SearchResult:
        if query.page == 2:
            raise JobsAPIError("Adzuna failed 4 times: HTTP 503")
        return OfflineJobs().search(query)


def call(source, **args):
    return make_search_tool(source).invoke(
        {"type": "tool_call", "id": "1", "name": "search_jobs", "args": args}
    )


def test_the_model_reads_a_summary_and_the_graph_gets_the_postings():
    message = call(OfflineJobs(), title="Data Analyst", country="in", location="Bangalore", pages=2)

    assert message.content == "'Data Analyst' in Bangalore (IN): 230 ads match, fetched 100."
    assert len(message.artifact["postings"]) == 100
    assert message.artifact["search"]["matches"] == 230
    assert message.artifact["search"]["error"] is None


def test_stops_when_a_page_is_not_full():
    message = call(OfflineJobs(), title="Underwater Welder", country="gb", pages=4)

    search = message.artifact["search"]
    assert search["rows"] == search["matches"] < 50


def test_keeps_earlier_pages_and_reports_the_error_when_a_later_page_fails():
    message = call(FailsOnPageTwo(), title="Data Analyst", country="in", pages=3)

    assert len(message.artifact["postings"]) == 50
    assert "HTTP 503" in message.artifact["search"]["error"]
    assert "HTTP 503" in message.content


def test_a_country_without_data_is_an_error_the_model_can_read():
    message = call(OfflineJobs(), title="Data Analyst", country="jp")

    assert "no data for 'jp'" in message.content
    assert message.artifact["postings"] == []


def test_offline_postings_are_repeatable_and_recent():
    query = JobQuery(country="in", title="Data Analyst", where="Bangalore")

    first, second = OfflineJobs().search(query), OfflineJobs().search(query)

    assert first == second
    oldest = (date.today() - timedelta(days=30)).isoformat()
    assert all(oldest <= p["created"] <= date.today().isoformat() for p in first.postings)


def test_adzuna_is_used_once_both_keys_are_set():
    assert make_jobs_source(Settings()).name == OfflineJobs.name

    source = make_jobs_source(Settings(adzuna_app_id="id", adzuna_app_key="key"))
    assert isinstance(source, AdzunaClient)
