"""The market brief, as saved to JSON."""

from typing import Literal

from pydantic import BaseModel, Field

from talent_scout.state import Confidence, Metrics, OutlookLabel, QAPair, Row, Search


class Insight(BaseModel):
    topic: str
    text: str = Field(description="What it means, written by the model.")
    evidence: str = Field(description="The computed figures behind it.")
    ads: int = Field(description="Ads the figures are based on.")
    confidence: Confidence
    doubts: list[str] = Field(description="Why the confidence is lower than the count allows.")


class SalaryBand(BaseModel):
    currency: str
    low: int
    high: int
    median: int
    basis: str


class Recommendation(BaseModel):
    title: str
    title_rationale: str
    salary_band: SalaryBand | None
    salary_note: str
    top_skills: list[str]


class Outlook(BaseModel):
    label: OutlookLabel
    reason: str


class RunNotes(BaseModel):
    questions: list[QAPair]
    searches: list[Search]
    counts: dict[str, int]
    assumptions: list[str]
    warnings: list[str]
    decisions: list[str]
    data_source: Literal["adzuna", "offline"]
    model: str
    exchange_rates: str


class Brief(BaseModel):
    request: str
    role: str
    place: str
    currency: str = Field(description="Every `annual` figure is in this currency.")
    generated_on: str
    summary: str
    caveats: list[str]
    insights: list[Insight]
    recommendation: Recommendation
    outlook: Outlook
    run_notes: RunNotes
    metrics: Metrics
    postings: list[Row] = Field(description="Every analysed ad, so each figure can be recounted.")
