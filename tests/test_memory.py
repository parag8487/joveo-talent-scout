import pytest
from langgraph.store.memory import InMemoryStore

from talent_scout.graph import build_graph
from talent_scout.memory import open_memory
from talent_scout.runner import load_run, resume_run, start_run
from tests.conftest import ENGINEER_TEXAS, parsed, script


def test_pay_is_reported_in_the_local_currency_by_default(make_deps):
    state = start_run(build_graph(make_deps(script())), "Data Analyst, Bangalore").state

    assert state["currency"] == "INR"
    assert not any("Pay is" in a for a in state.get("assumptions", []))


def test_a_chosen_currency_is_remembered_for_the_next_run(make_deps):
    store = InMemoryStore()
    local = start_run(build_graph(make_deps(script())), "Data Analyst, Bangalore").state["brief"]

    start_run(build_graph(make_deps(script()), store=store), "Data Analyst", currency="usd")
    later = start_run(build_graph(make_deps(script()), store=store), "Data Analyst, Bangalore")

    band = later.state["brief"]["recommendation"]["salary_band"]
    assert band["currency"] == "USD"
    assert band["median"] == pytest.approx(
        local["recommendation"]["salary_band"]["median"] / 92.42, rel=0.01
    )
    assert any("USD" in a and "remembered" in a for a in later.state["assumptions"])


def test_local_forgets_the_chosen_currency(make_deps):
    store = InMemoryStore()
    start_run(build_graph(make_deps(script()), store=store), "Data Analyst", currency="EUR")

    reset = start_run(
        build_graph(make_deps(script()), store=store), "Data Analyst", currency="local"
    )
    later = start_run(build_graph(make_deps(script()), store=store), "Data Analyst")

    assert (reset.state["currency"], later.state["currency"]) == ("INR", "INR")


def test_a_currency_named_in_the_request_is_used_for_that_run_only(make_deps):
    store = InMemoryStore()
    in_dollars = make_deps(script(ParsedRequest=[parsed(currency="usd")]))

    asked = start_run(build_graph(in_dollars, store=store), "Data Analyst, Bangalore, in USD")
    later = start_run(build_graph(make_deps(script()), store=store), "Data Analyst, Bangalore")

    assert (asked.state["currency"], later.state["currency"]) == ("USD", "INR")


def test_a_currency_without_a_rate_is_reported_and_not_ignored(make_deps):
    deps = make_deps(script(ParsedRequest=[parsed(currency="JPY")]))

    state = start_run(build_graph(deps), "Data Analyst, Bangalore, in yen").state

    assert state["currency"] == "INR"
    assert any("JPY" in note for note in state["assumptions"])


def test_an_unknown_currency_is_refused_before_the_run(make_deps):
    with pytest.raises(ValueError, match="XYZ"):
        start_run(build_graph(make_deps(script())), "Data Analyst", currency="XYZ")


def test_a_run_cut_off_halfway_is_reported_not_crashed_on(make_deps):
    graph = build_graph(make_deps(script()))
    config = {"configurable": {"thread_id": "cut-off"}}
    stream = graph.stream({"raw_request": "Data Analyst, Bangalore"}, config)
    next(stream)
    stream.close()

    with pytest.raises(ValueError, match="cut off"):
        load_run(graph, "cut-off")


def test_a_paused_run_and_a_preference_survive_a_restart(make_deps, tmp_path):
    answers = script(ParsedRequest=[ENGINEER_TEXAS, parsed(role="Software Engineer")])
    deps = make_deps(answers)

    with open_memory(tmp_path / "memory") as (checkpointer, store):
        graph = build_graph(deps, checkpointer, store)
        paused = start_run(graph, "Engineer, Texas", currency="EUR")

    with open_memory(tmp_path / "memory") as (checkpointer, store):
        graph = build_graph(deps, checkpointer, store)
        done = resume_run(graph, paused.thread_id, ["Software", "Austin"])
        later = start_run(graph, "Data Analyst, Bangalore")

    assert done.state["brief"]["recommendation"]["salary_band"]["currency"] == "EUR"
    assert later.state["currency"] == "EUR"
