import logging

import httpx
import pytest

from talent_scout.tools.adzuna import AdzunaClient, JobQuery, JobsAPIError

AD = {
    "id": 42,
    "title": "<strong>Data</strong> Analyst &amp; Reporting",
    "company": {"display_name": "Acme"},
    "location": {"display_name": "Bangalore, Karnataka"},
    "created": "2026-12-01T10:00:00Z",
    "description": "SQL and Python",
    "redirect_url": "https://www.adzuna.in/land/ad/42?v=abc&utm_medium=api&utm_source=my-app-id",
    "salary_min": 600000,
    "salary_max": 900000,
    "salary_is_predicted": "1",
}
PAGE = {"count": 1234, "results": [AD]}
QUERY = JobQuery(country="in", title="data analyst", where="Bangalore", radius_km=30)


class FakeAdzuna:
    """Answers with the given responses in turn and records requests and waits."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []
        self.waits: list[float] = []
        self.client = AdzunaClient(
            "my-app-id",
            "my-secret-key",
            transport=httpx.MockTransport(self._answer),
            sleep=self.waits.append,
        )

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        response = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(response, Exception):
            raise response
        return response


def ok() -> httpx.Response:
    return httpx.Response(200, json=PAGE)


def test_searches_titles_only_within_an_explicit_radius():
    adzuna = FakeAdzuna(ok())

    adzuna.client.search(QUERY)

    sent = adzuna.requests[0].url.params
    assert adzuna.requests[0].url.path.endswith("/in/search/1")
    assert sent["title_only"] == "data analyst"
    assert "what" not in sent
    assert (sent["where"], sent["distance"]) == ("Bangalore", "30")


def test_country_wide_remote_search_sends_a_keyword_and_no_place():
    adzuna = FakeAdzuna(ok())

    adzuna.client.search(JobQuery(country="in", title="data analyst", keywords="remote"))

    sent = adzuna.requests[0].url.params
    assert sent["what_and"] == "remote"
    assert "where" not in sent and "distance" not in sent


def test_reads_an_ad_and_hides_our_app_id_from_its_link():
    result = FakeAdzuna(ok()).client.search(QUERY)

    posting = result.postings[0]
    assert result.total == 1234
    assert posting["title"] == "Data Analyst & Reporting"
    assert posting["created"] == "2026-12-01"
    assert posting["salary_is_predicted"] is True
    assert posting["currency"] == "INR"
    assert posting["url"] == "https://www.adzuna.in/land/ad/42?v=abc&utm_medium=api"


def test_a_rate_limit_waits_longer_than_a_server_error():
    limited = FakeAdzuna(httpx.Response(429), ok())
    broken = FakeAdzuna(httpx.Response(503), ok())

    assert limited.client.search(QUERY).total == 1234
    assert broken.client.search(QUERY).total == 1234

    assert limited.waits == [5]
    assert broken.waits == [1]


def test_honours_retry_after_up_to_a_cap():
    adzuna = FakeAdzuna(
        httpx.Response(429, headers={"Retry-After": "7"}),
        httpx.Response(429, headers={"Retry-After": "9000"}),
        ok(),
    )

    adzuna.client.search(QUERY)

    assert adzuna.waits == [7, 30]


def test_gives_up_after_repeated_timeouts():
    adzuna = FakeAdzuna(httpx.ReadTimeout("slow"))

    with pytest.raises(JobsAPIError, match="timed out"):
        adzuna.client.search(QUERY)
    assert len(adzuna.requests) == 5


@pytest.mark.parametrize("status", [401, 403])
def test_does_not_retry_refused_credentials(status):
    adzuna = FakeAdzuna(httpx.Response(status))

    with pytest.raises(JobsAPIError, match="ADZUNA_APP_KEY"):
        adzuna.client.search(QUERY)
    assert len(adzuna.requests) == 1


def test_a_page_that_is_not_json_is_an_api_error():
    with pytest.raises(JobsAPIError, match="not JSON"):
        FakeAdzuna(httpx.Response(200, text="<html>maintenance</html>")).client.search(QUERY)


def test_keys_never_reach_the_logs(caplog):
    caplog.set_level(logging.DEBUG)

    FakeAdzuna(httpx.Response(503), ok()).client.search(QUERY)

    assert "503" in caplog.text
    assert "my-secret-key" not in caplog.text
