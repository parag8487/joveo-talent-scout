"""What the nodes need from outside the graph.

It is handed to them instead of imported, so a test can swap in a scripted model and
made-up postings and still run the real graph.
"""

from dataclasses import dataclass
from functools import cached_property

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from talent_scout.config import Settings
from talent_scout.llm import build_chat_model
from talent_scout.tools.adzuna import JobsSource
from talent_scout.tools.search import make_jobs_source, make_search_tool


@dataclass
class Deps:
    settings: Settings
    model: BaseChatModel
    jobs: JobsSource
    fallback_model: BaseChatModel | None = None

    @cached_property
    def search_tool(self) -> BaseTool:
        return make_search_tool(self.jobs)


def make_deps(settings: Settings) -> Deps:
    fallback = settings.llm_fallback_model
    return Deps(
        settings=settings,
        model=build_chat_model(settings.llm_model, settings),
        jobs=make_jobs_source(settings),
        fallback_model=build_chat_model(fallback, settings) if fallback else None,
    )
