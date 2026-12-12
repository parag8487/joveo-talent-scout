from langgraph.checkpoint.memory import InMemorySaver

from talent_scout.graph import build_graph
from talent_scout.nodes.clarify import pair_answers
from talent_scout.runner import resume_run, start_run
from tests.conftest import ENGINEER_TEXAS, parsed, script

SOFTWARE_AUSTIN = parsed(role="Software Engineer", location="Austin", country_code="us")


def test_a_clear_request_never_pauses(make_deps):
    graph = build_graph(make_deps(script()))

    step = start_run(graph, "Data Analyst, Bangalore")

    assert step.pause is None
    assert step.state["request"]["role"] == "Data Analyst"
    assert not step.state.get("qa")


def test_an_ambiguous_request_pauses_and_resumes_on_the_same_thread(make_deps):
    graph = build_graph(make_deps(script(ParsedRequest=[ENGINEER_TEXAS, SOFTWARE_AUSTIN])))

    paused = start_run(graph, "Engineer, Texas")
    assert paused.pause["type"] == "clarification"
    assert len(paused.pause["questions"]) == 2
    assert "request" not in paused.state

    done = resume_run(graph, paused.thread_id, ["Software", "Austin"])

    assert done.pause is None
    assert done.thread_id == paused.thread_id
    assert [pair["answer"] for pair in done.state["qa"]] == ["Software", "Austin"]
    assert done.state["request"]["role"] == "Software Engineer"


def test_the_pause_lives_in_the_checkpointer_not_in_the_process(make_deps):
    deps = make_deps(script(ParsedRequest=[ENGINEER_TEXAS, SOFTWARE_AUSTIN]))
    checkpointer = InMemorySaver()
    paused = start_run(build_graph(deps, checkpointer), "Engineer, Texas")

    # A second graph object that shares nothing with the first but the checkpointer.
    done = resume_run(build_graph(deps, checkpointer), paused.thread_id, ["Software", "Austin"])

    assert done.state["request"]["location"] == "Austin"


def test_vague_answers_cannot_keep_it_asking_forever(make_deps):
    deps = make_deps(script(ParsedRequest=[ENGINEER_TEXAS]))
    graph = build_graph(deps)

    step = start_run(graph, "Engineer, Texas")
    pauses = 0
    while step.pause:
        pauses += 1
        step = resume_run(graph, step.thread_id, ["not sure", "anywhere"])

    assert pauses == 2
    assert any("Still unclear" in note for note in step.state["assumptions"])


def test_each_decision_is_reported_while_it_runs(make_deps):
    graph = build_graph(make_deps(script(ParsedRequest=[ENGINEER_TEXAS, SOFTWARE_AUSTIN])))
    seen = []

    def note(node: str, line: str) -> None:
        seen.append((node, line))

    paused = start_run(graph, "Engineer, Texas", on_trace=note)
    resume_run(graph, paused.thread_id, ["Software", "Austin"], on_trace=note)

    assert [node for node, _ in seen][:4] == ["intake", "clarify", "intake", "plan"]
    assert seen[2][1] == "Read as Software Engineer, Austin (US)."


def test_answers_are_matched_to_their_questions():
    questions = ["Which field?", "Which city?"]

    assert pair_answers(questions, ["Software", "Austin"])[1] == {
        "question": "Which city?",
        "answer": "Austin",
    }
    assert pair_answers(questions, ["Software"])[1]["answer"] == "(no answer)"
    assert pair_answers(questions, "Software, in Austin") == [
        {"question": "Which field? / Which city?", "answer": "Software, in Austin"}
    ]
