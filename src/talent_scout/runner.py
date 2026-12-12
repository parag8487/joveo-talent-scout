"""Starting a run and answering its pauses. Shared by everything that drives the graph."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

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
    graph: CompiledStateGraph, request: str, *, on_trace: OnTrace | None = None
) -> RunStep:
    return _advance(graph, uuid.uuid4().hex, {"raw_request": request}, on_trace)


def resume_run(
    graph: CompiledStateGraph, thread_id: str, answer: Any, *, on_trace: OnTrace | None = None
) -> RunStep:
    return _advance(graph, thread_id, Command(resume=answer), on_trace)


def _advance(
    graph: CompiledStateGraph, thread_id: str, payload: Any, on_trace: OnTrace | None
) -> RunStep:
    """Run to the next pause or to the end, passing on each decision as it is made."""
    config = {"configurable": {"thread_id": thread_id}, "max_concurrency": MAX_PARALLEL}
    for update in graph.stream(payload, config, stream_mode="updates"):
        for node, change in update.items():
            # A pause shows up here too, as "__interrupt__" with a tuple instead of a dict.
            if on_trace and isinstance(change, dict):
                for line in change.get("trace", []):
                    on_trace(node, line)

    snapshot = graph.get_state(config)
    pause = snapshot.interrupts[0].value if snapshot.interrupts else None
    return RunStep(thread_id, snapshot.values, pause)
