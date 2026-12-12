"""The graph: nodes, edges, routing and the checkpointer."""

from functools import partial

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.store.base import BaseStore
from langgraph.store.memory import InMemoryStore
from langgraph.types import Send

from talent_scout.config import Settings
from talent_scout.deps import Deps
from talent_scout.nodes.analyse import aggregate, analyse, split_into_batches
from talent_scout.nodes.brief import brief
from talent_scout.nodes.broaden import broaden
from talent_scout.nodes.clarify import clarify
from talent_scout.nodes.currency import choose_currency
from talent_scout.nodes.fetch import fetch
from talent_scout.nodes.intake import intake
from talent_scout.nodes.plan import plan
from talent_scout.nodes.review import review
from talent_scout.state import ScoutState


def build_graph(
    deps: Deps, checkpointer: BaseCheckpointSaver | None = None, store: BaseStore | None = None
) -> CompiledStateGraph:
    graph = StateGraph(ScoutState)
    graph.add_node("intake", partial(intake, deps=deps))
    graph.add_node("clarify", clarify)
    graph.add_node("currency_choice", choose_currency)
    graph.add_node("plan", partial(plan, deps=deps))
    graph.add_node("review", review)
    graph.add_node("fetch", partial(fetch, deps=deps))
    graph.add_node("broaden", broaden)
    graph.add_node("analyse", partial(analyse, deps=deps))
    graph.add_node("aggregate", aggregate)
    # Not "brief": LangGraph does not let a node share its name with a state field.
    graph.add_node("write", partial(brief, deps=deps))

    graph.add_edge(START, "intake")
    graph.add_conditional_edges("intake", route_after_intake, ["clarify", "currency_choice"])
    # Answers go back through intake rather than straight on, so they are read the same
    # way as the request itself and can still lead to a follow-up question.
    graph.add_edge("clarify", "intake")
    graph.add_edge("currency_choice", "plan")
    graph.add_conditional_edges("plan", route_after_plan, ["review", "fetch"])
    graph.add_edge("review", "fetch")
    graph.add_conditional_edges(
        "fetch",
        partial(fan_out_or_broaden, settings=deps.settings),
        ["broaden", "analyse", "aggregate"],
    )
    graph.add_edge("broaden", "fetch")
    # `aggregate` runs once, when the last of the parallel `analyse` tasks is done.
    graph.add_edge("analyse", "aggregate")
    graph.add_edge("aggregate", "write")
    graph.add_edge("write", END)

    # interrupt() needs a checkpointer: a paused run has to be stored somewhere.
    return graph.compile(
        checkpointer=checkpointer or InMemorySaver(), store=store or InMemoryStore()
    )


def route_after_intake(state: ScoutState) -> str:
    return "clarify" if state["questions"] else "currency_choice"


def route_after_plan(state: ScoutState) -> str:
    return "review" if state.get("review_plan") else "fetch"


def route_after_fetch(state: ScoutState, settings: Settings) -> str:
    """Enough ads, or search again? At most `max_broaden` times."""
    enough = state["counts"]["analysed"] >= settings.min_postings
    tried_everything = state["fetch_attempts"] > settings.max_broaden
    # A failing API says nothing about the market, and a wider search would fail too.
    api_is_failing = state["searches"][-1]["error"] is not None
    return "analyse" if enough or tried_everything or api_is_failing else "broaden"


def fan_out_or_broaden(state: ScoutState, settings: Settings) -> str | list[Send]:
    if route_after_fetch(state, settings) == "broaden":
        return "broaden"
    return split_into_batches(state)
