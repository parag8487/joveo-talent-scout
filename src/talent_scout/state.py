"""The graph state: everything the nodes read and write.

It holds plain JSON data (TypedDicts, not Pydantic objects), so the checkpointer can
save a paused run as it is. Pydantic is used at the edge, where model output is checked.
"""

import operator
from typing import Annotated, Literal, TypedDict


class HiringRequest(TypedDict):
    role: str
    location: str  # city or region; "" means the whole country
    location_scope: Literal["city", "region", "country", "remote"]
    country: str  # Adzuna country code, such as "in" or "us"
    seniority: str | None
    work_mode: Literal["remote", "hybrid", "onsite", "any"]


class QAPair(TypedDict):
    question: str
    answer: str


class Posting(TypedDict):
    id: str
    title: str
    company: str
    location: str
    created: str  # YYYY-MM-DD
    description: str
    url: str
    salary_min: float | None
    salary_max: float | None
    salary_is_predicted: bool
    currency: str


class Search(TypedDict):
    """One `search_jobs` call: what we asked for and what came back."""

    title: str
    country: str
    where: str
    radius_km: int | None
    keywords: str
    window_days: int
    matches: int  # ads the jobs API says match
    rows: int  # ads it returned to us
    error: str | None


class ScoutState(TypedDict, total=False):
    raw_request: str

    # Intake and clarification
    questions: list[str]  # still open; empty once the request is clear enough
    qa: Annotated[list[QAPair], operator.add]
    clarify_rounds: int
    request: HiringRequest

    postings: list[Posting]

    # Notes every node can add to. The reducer appends instead of overwriting.
    trace: Annotated[list[str], operator.add]  # what the agent decided, and why
    assumptions: Annotated[list[str], operator.add]
    warnings: Annotated[list[str], operator.add]
