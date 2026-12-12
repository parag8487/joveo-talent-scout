import json

import pytest
from fastapi.testclient import TestClient

from talent_scout.ui.app import create_app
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
