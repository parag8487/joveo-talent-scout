"""The graph state: everything the nodes read and write.

It holds plain JSON data (TypedDicts, not Pydantic objects), so the checkpointer can
save a paused run as it is. Pydantic is used at the edge, where model output is checked.
"""

import operator
from typing import Annotated, Literal

from typing_extensions import TypedDict  # Pydantic needs this one before Python 3.12


class HiringRequest(TypedDict):
    role: str
    location: str  # city or region; "" means the whole country
    location_scope: Literal["city", "region", "country", "remote"]
    country: str  # Adzuna country code, such as "in" or "us"
    seniority: str | None
    work_mode: Literal["remote", "hybrid", "onsite", "any"]
    currency: str | None  # only if the request names one to report pay in


class QAPair(TypedDict):
    question: str
    answer: str


class SearchPlan(TypedDict):
    """What to search for. The user may edit it, so the fetch step keeps to it."""

    titles: list[str]
    broader_titles: list[str]  # held back until too few ads turn up
    rationale: str
    country: str
    where: str  # "" means the whole country
    radius_km: int | None
    keywords: str
    window_days: int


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


Period = Literal["hour", "day", "week", "month", "year"]


class Pay(TypedDict):
    """What an ad says about pay, how we read it, and the yearly figure that gives."""

    status: Literal["usable", "missing", "predicted", "implausible"]
    low: float | None
    high: float | None
    currency: str
    period: Period | None
    read_from: Literal["text", "size"] | None
    annual: int | None  # in the brief's currency


class PaySummary(TypedDict):
    median: float | None
    p25: float | None
    p75: float | None
    usable: int  # ads
    offers: int  # the same without an employer's repeated pay, behind median and range
    missing: int
    predicted: int  # guessed by the job board, so left out
    implausible: int


Confidence = Literal["High", "Medium", "Low"]
OutlookLabel = Literal["Favourable", "Competitive", "Hard to fill", "Unknown"]
Level = Literal["entry", "mid", "senior", "lead", "unstated"]


class BatchTask(TypedDict):
    """What one parallel `analyse` task gets. It does not see the rest of the state."""

    batch: list[Posting]
    role: str


class Reading(TypedDict):
    """What an ad asks for, as read by the model or by our own rules."""

    id: str
    skills: list[str]
    level: Level
    read_by: Literal["model", "rules"]


class Row(TypedDict):
    """One analysed ad. Every figure in a brief is counted from these."""

    id: str
    title: str
    company: str
    location: str
    created: str
    url: str
    skills: list[str]
    level: Level
    read_by: Literal["model", "rules"]
    cut_off: bool  # the jobs API gave only the start of the text
    pay: Pay


class SkillCount(TypedDict):
    name: str
    ads: int
    share: float  # of the ads that name any skill


class Employers(TypedDict):
    named: int
    ads_without_name: int
    top: list[dict]
    top5_share: float  # of the ads that name an employer


class TitleStats(TypedDict):
    title: str
    matches: int  # open ads on the job board, which is what the market uses
    ads: int  # analysed ads, which depends on how many pages we fetched
    pay: PaySummary
    skills: list[SkillCount]


class Recency(TypedDict):
    as_of: str  # the day of the run, so the ages can be recounted later
    dated: int
    last_7_days: int
    median_days: int | None


class Metrics(TypedDict):
    ads: int
    recency: Recency
    pay: PaySummary
    ads_with_skills: int
    skills: list[SkillCount]
    levels: dict[str, int]
    senior_share: float
    employers: Employers
    titles: list[TitleStats]


class Outlook(TypedDict):
    label: OutlookLabel
    reason: str


class Fact(TypedDict):
    """One computed finding as a sentence. The model explains it but does not change it."""

    id: str
    text: str
    ads: int  # ads behind the figures
    confidence: Confidence
    doubts: list[str]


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


class Counts(TypedDict):
    """Where every row the jobs API returned ended up. The rest add up to `fetched`."""

    fetched: int
    repeats: int  # the same ad, returned by more than one search
    off_topic: int
    reposts: int
    over_cap: int
    analysed: int


class ScoutState(TypedDict, total=False):
    raw_request: str
    review_plan: bool  # pause so the user can edit the search plan
    currency: str  # the one pay is reported in
    visitor: str  # whose remembered preferences apply

    # Intake and clarification
    questions: list[str]  # still open; empty once the request is clear enough
    qa: Annotated[list[QAPair], operator.add]
    clarify_rounds: int
    request: HiringRequest

    # Search
    plan: SearchPlan
    fetch_attempts: int
    ads_as_asked: int  # relevant ads from the first attempt, before any broadening
    searches: Annotated[list[Search], operator.add]
    ads: list[Posting]  # every ad fetched so far, each id once
    postings: list[Posting]  # the ones worth analysing
    counts: Counts

    # Analysis
    readings: Annotated[list[Reading], operator.add]  # parallel batches all write here
    rows: list[Row]
    metrics: Metrics
    outlook: Outlook
    brief: dict  # schemas.brief.Brief as plain data

    # Notes every node can add to. The reducer appends instead of overwriting.
    trace: Annotated[list[str], operator.add]  # what the agent decided, and why
    assumptions: Annotated[list[str], operator.add]
    warnings: Annotated[list[str], operator.add]
