"""The graph: nodes, edges, routing and the checkpointer."""

from functools import partial

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from talent_scout.deps import Deps
from talent_scout.nodes.clarify import clarify
from talent_scout.nodes.fetch import fetch
from talent_scout.nodes.intake import intake
from talent_scout.nodes.plan import plan
from talent_scout.state import ScoutState


def build_graph(deps: Deps, checkpointer: BaseCheckpointSaver | None = None) -> CompiledStateGraph:
    graph = StateGraph(ScoutState)
    graph.add_node("intake", partial(intake, deps=deps))
    graph.add_node("clarify", clarify)
    graph.add_node("plan", partial(plan, deps=deps))
    graph.add_node("fetch", partial(fetch, deps=deps))

    graph.add_edge(START, "intake")
    graph.add_conditional_edges("intake", route_after_intake, ["clarify", "plan"])
    # Answers go back through intake rather than straight on, so they are read the same
    # way as the request itself and can still lead to a follow-up question.
    graph.add_edge("clarify", "intake")
    graph.add_edge("plan", "fetch")
    graph.add_edge("fetch", END)

    # interrupt() needs a checkpointer: a paused run has to be stored somewhere.
    return graph.compile(checkpointer=checkpointer or InMemorySaver())


def route_after_intake(state: ScoutState) -> str:
    return "clarify" if state["questions"] else "plan"
