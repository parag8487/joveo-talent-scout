"""Starting a run and answering its pauses. Shared by everything that drives the graph."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from talent_scout.analysis.currency import PER_USD
from talent_scout.nodes.currency import LOCAL, SHARED

# Batches read at the same time. More would trip the rate limit of a new LLM account.
MAX_PARALLEL = 4

# Called with a node's name and one line on what it decided.
OnTrace = Callable[[str, str], None]


@dataclass
class RunStep:
    thread_id: str
    state: dict[str, Any]
    pause: dict | None  # what the run is asking the user, or None once it has finished


def start_run(
    graph: CompiledStateGraph,
    request: str,
    *,
    review: bool = False,
    currency: str | None = None,
    visitor: str = SHARED,
    on_trace: OnTrace | None = None,
) -> RunStep:
    start: dict[str, Any] = {"raw_request": request, "review_plan": review, "visitor": visitor}
    if currency:
        start["currency"] = currency.upper()
        if start["currency"] not in {*PER_USD, LOCAL}:
            raise ValueError(
                f"No exchange rate for {currency}. Use local or one of: {', '.join(PER_USD)}"
            )
    return _advance(graph, uuid.uuid4().hex, start, on_trace)


def resume_run(
    graph: CompiledStateGraph, thread_id: str, answer: Any, *, on_trace: OnTrace | None = None
) -> RunStep:
    return _advance(graph, thread_id, Command(resume=answer), on_trace)


def load_run(graph: CompiledStateGraph, thread_id: str) -> RunStep:
    """Where a saved run stands, without moving it on."""
    snapshot = graph.get_state(_config(thread_id))
    if not snapshot.values:
        raise ValueError(f"No run with the id {thread_id} is saved here.")
    pause = snapshot.interrupts[0].value if snapshot.interrupts else None
    if pause is None and "brief" not in snapshot.values:
        raise ValueError(f"The run {thread_id} was cut off while working. Please start it again.")
    return RunStep(thread_id, snapshot.values, pause)


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}, "max_concurrency": MAX_PARALLEL}


def _advance(
    graph: CompiledStateGraph, thread_id: str, payload: Any, on_trace: OnTrace | None
) -> RunStep:
    """Run to the next pause or to the end, passing on each decision as it is made."""
    for update in graph.stream(payload, _config(thread_id), stream_mode="updates"):
        for node, change in update.items():
            # A pause shows up here too, as "__interrupt__" with a tuple instead of a dict.
            if on_trace and isinstance(change, dict):
                for line in change.get("trace", []):
                    on_trace(node, line)
    return load_run(graph, thread_id)
