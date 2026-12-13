"""Web page for the agent. It drives the same runner as the command line.

uvicorn --factory talent_scout.ui.app:from_settings
"""

import json
import logging
import math
import time
from collections import deque
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from queue import Queue
from threading import Lock, Thread
from typing import Annotated, Any

from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field, StringConstraints

from talent_scout.config import get_settings, missing_llm_key
from talent_scout.deps import Deps, make_deps
from talent_scout.graph import build_graph
from talent_scout.memory import DEFAULT_FOLDER, open_memory
from talent_scout.nodes.currency import SHARED
from talent_scout.render import to_markdown
from talent_scout.runner import OnTrace, RunStep, load_run, resume_run, start_run
from talent_scout.schemas.brief import Brief

log = logging.getLogger(__name__)
PAGE = Path(__file__).with_name("index.html")


class NewRun(BaseModel):
    request: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=300)]
    review: bool = False
    currency: str | None = None
    # Made up by the page and kept in the browser, so each visitor has their own currency.
    visitor: str = Field(default=SHARED, pattern=r"^[\w-]{1,64}$")


class Answer(BaseModel):
    answer: list[str] | dict[str, Any]


class RunLimit:
    """Caps how many runs start in any hour, because visitors spend the owner's API quota."""

    def __init__(self, per_hour: int | None, clock: Callable[[], float] = time.monotonic) -> None:
        self._per_hour = per_hour
        self._clock = clock
        self._started: deque[float] = deque()
        self._lock = Lock()

    def take(self) -> None:
        if self._per_hour is None:
            return
        with self._lock:
            now = self._clock()
            while self._started and now - self._started[0] >= 3600:
                self._started.popleft()
            if len(self._started) >= self._per_hour:
                minutes = math.ceil((3600 - (now - self._started[0])) / 60)
                raise ValueError(
                    f"This page allows {_count(self._per_hour, 'run')} an hour for all visitors "
                    f"together. Please try again in {_count(minutes, 'minute')}."
                )
            self._started.append(now)


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" + ("" if number == 1 else "s")


def from_settings() -> FastAPI:
    settings = get_settings()
    if name := missing_llm_key(settings.llm_model):
        raise RuntimeError(f"{name} is not set. Add it to .env (see .env.example).")
    return create_app(make_deps(settings))


def create_app(deps: Deps, memory_folder: Path = DEFAULT_FOLDER) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        with open_memory(memory_folder) as (checkpointer, store):
            app.state.graph = build_graph(deps, checkpointer, store)
            yield

    limit = RunLimit(deps.settings.max_runs_per_hour)
    app = FastAPI(title="Talent Market Scout", lifespan=lifespan)

    @app.get("/")
    def page() -> FileResponse:
        return FileResponse(PAGE)

    @app.post("/api/runs")
    def new_run(body: NewRun) -> StreamingResponse:
        def go(on_trace: OnTrace) -> RunStep:
            limit.take()
            return start_run(
                app.state.graph,
                body.request,
                review=body.review,
                currency=body.currency or None,
                visitor=body.visitor,
                on_trace=on_trace,
            )

        return _stream(go)

    @app.post("/api/runs/{thread_id}/answer")
    def answer(thread_id: str, body: Answer) -> StreamingResponse:
        def go(on_trace: OnTrace) -> RunStep:
            load_run(app.state.graph, thread_id)  # a wrong id must not start an empty run
            return resume_run(app.state.graph, thread_id, body.answer, on_trace=on_trace)

        return _stream(go)

    return app


def _stream(run: Callable[[OnTrace], RunStep]) -> StreamingResponse:
    """The run as one JSON object per line: every decision, then a pause, brief or error."""
    events: Queue[dict | None] = Queue()

    def work() -> None:
        try:
            step = run(lambda node, line: events.put({"type": "trace", "node": node, "line": line}))
            events.put(_outcome(step))
        except ValueError as exc:  # our own message about the input
            events.put({"type": "error", "message": str(exc)})
        except Exception:
            log.exception("run failed")
            events.put({"type": "error", "message": "The run failed. The server log says why."})
        events.put(None)

    def lines() -> Iterator[str]:
        Thread(target=work, daemon=True).start()
        while (event := events.get()) is not None:
            yield json.dumps(event) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson")


def _outcome(step: RunStep) -> dict:
    if step.pause:
        return {"type": "pause", "thread_id": step.thread_id, "pause": step.pause}
    brief = Brief.model_validate(step.state["brief"])
    return {"type": "brief", "brief": brief.model_dump(), "markdown": to_markdown(brief)}
