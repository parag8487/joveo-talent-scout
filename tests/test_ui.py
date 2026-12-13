import json

import pytest
from fastapi.testclient import TestClient

from talent_scout.ui.app import RunLimit, create_app
from tests.conftest import ENGINEER_TEXAS, parsed, script


@pytest.fixture
def client(make_deps, tmp_path):
    answers = script(ParsedRequest=[ENGINEER_TEXAS, parsed(role="Software Engineer")])
    with TestClient(create_app(make_deps(answers), tmp_path)) as client:
        yield client


def events(response):
    assert response.status_code == 200
    return [json.loads(line) for line in response.text.splitlines()]


def test_the_page_loads(client):
    page = client.get("/")

    assert page.status_code == 200
    assert "Talent Market Scout" in page.text


def test_a_run_pauses_for_answers_and_then_finishes(client):
    first = events(client.post("/api/runs", json={"request": "Engineer, Texas"}))
    assert first[0]["type"] == "trace"
    assert first[-1]["type"] == "pause"
    assert len(first[-1]["pause"]["questions"]) == 2

    path = f"/api/runs/{first[-1]['thread_id']}/answer"
    second = events(client.post(path, json={"answer": ["Software", "Austin"]}))

    assert second[-1]["type"] == "brief"
    assert second[-1]["brief"]["role"] == "Software Engineer"
    assert second[-1]["markdown"].startswith("# Software Engineer")


def test_bad_input_is_an_error_message_not_a_crash(client):
    assert client.post("/api/runs", json={"request": "   "}).status_code == 422
    assert client.post("/api/runs", json={"request": "x" * 301}).status_code == 422

    bad_currency = client.post("/api/runs", json={"request": "Nurse, Leeds", "currency": "XYZ"})
    assert events(bad_currency)[-1]["type"] == "error"

    unknown = client.post("/api/runs/nope/answer", json={"answer": ["x"]})
    assert "No run" in events(unknown)[-1]["message"]


def test_an_unexpected_failure_does_not_show_its_details(make_deps, tmp_path):
    deps = make_deps(script())
    deps.jobs = None  # breaks the search tool

    with TestClient(create_app(deps, tmp_path)) as client:
        last = events(client.post("/api/runs", json={"request": "Data Analyst, Pune"}))[-1]

    assert last["type"] == "error"
    assert "NoneType" not in last["message"]


def test_a_public_page_stops_starting_runs_at_the_limit(make_deps, tmp_path):
    answers = script(ParsedRequest=[ENGINEER_TEXAS, parsed(role="Software Engineer")])
    deps = make_deps(answers, max_runs_per_hour=1)

    with TestClient(create_app(deps, tmp_path)) as client:
        first = events(client.post("/api/runs", json={"request": "Engineer, Texas"}))[-1]
        refused = events(client.post("/api/runs", json={"request": "Nurse, Leeds"}))
        path = f"/api/runs/{first['thread_id']}/answer"
        answered = events(client.post(path, json={"answer": ["Software", "Austin"]}))[-1]

    assert [event["type"] for event in refused] == ["error"]
    assert "1 run an hour" in refused[0]["message"]
    assert answered["type"] == "brief"  # a run that was let in can always be finished


def test_runs_are_allowed_again_after_an_hour():
    now = [0.0]
    limit = RunLimit(2, clock=lambda: now[0])
    limit.take()
    now[0] = 1800
    limit.take()

    now[0] = 3540
    with pytest.raises(ValueError, match="in 1 minute"):
        limit.take()
    now[0] = 3600
    limit.take()


def test_one_visitor_does_not_set_the_currency_for_another(make_deps, tmp_path):
    def currency(client, **body):
        last = events(client.post("/api/runs", json={"request": "Data Analyst, Pune"} | body))[-1]
        return last["brief"]["currency"]

    with TestClient(create_app(make_deps(script()), tmp_path)) as client:
        assert currency(client, visitor="a", currency="USD") == "USD"
        assert currency(client, visitor="b") == "INR"
        assert currency(client, visitor="a") == "USD"
