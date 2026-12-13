"""What we ask the model to return.

The field descriptions are part of the prompt: the model gets them with the schema.
No field has a default, so the model has to answer every one.
"""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from talent_scout.state import Level


class ParsedRequest(BaseModel):
    role: str | None = Field(
        description="Job title to search for, such as 'Data Analyst'. Null if none is given."
    )
    role_is_ambiguous: bool = Field(
        description="True if the title could mean jobs with different pay and skills."
    )
    role_question: str | None = Field(
        description="If the role is missing or ambiguous: one short question that settles it "
        "and names the likely options. Otherwise null."
    )
    location: str | None = Field(
        description="City or region to search, in its usual English spelling. Null if there is "
        "none, or if the request is for a whole country or for remote work."
    )
    location_scope: Literal["city", "region", "country", "remote", "missing"]
    location_is_ambiguous: bool = Field(
        description="True if the place is too large or too unclear to search well."
    )
    location_question: str | None = Field(
        description="If the place is missing or ambiguous: one short question that settles it "
        "and names the likely options. Otherwise null."
    )
    country_code: str | None = Field(
        description="Two-letter ISO code of the country, such as 'in' or 'gb'. Null if the "
        "request does not settle it."
    )
    seniority: str | None = Field(description="Seniority, only if the request states one.")
    work_mode: Literal["remote", "hybrid", "onsite", "any"] = Field(
        description="'any' unless the request states one."
    )
    currency: str | None = Field(
        description="Three-letter code of the currency to report pay in, such as 'USD', only if "
        "the request or an answer asks for one. Otherwise null."
    )
    assumptions: list[str] = Field(
        description="Anything you filled in that the request and the answers do not say."
    )

    @field_validator("country_code")
    @classmethod
    def _lower_case(cls, value: str | None) -> str | None:
        return value.strip().lower() or None if value else None

    @field_validator("currency")
    @classmethod
    def _upper_case(cls, value: str | None) -> str | None:
        return value.strip().upper() or None if value else None

    @property
    def has_place(self) -> bool:
        if self.location_scope in ("city", "region"):
            return bool(self.location)
        return self.location_scope != "missing"


class SearchPlanDraft(BaseModel):
    other_titles: list[str] = Field(
        max_length=3,
        description="Up to 3 other titles employers in this country use for the same job.",
    )
    broader_titles: list[str] = Field(
        max_length=3,
        description="Up to 3 broader or neighbouring titles, for when too few ads turn up.",
    )
    rationale: str = Field(description="One sentence on why these titles.")


class AdReading(BaseModel):
    number: int = Field(description="The ad's number in the list.")
    skills: list[str]
    level: Level


class AdBatch(BaseModel):
    ads: list[AdReading] = Field(description="One entry for every ad in the list.")


class InsightDraft(BaseModel):
    fact: str = Field(description="The id of the fact this is about, such as 'pay'.")
    text: str = Field(description="One or two sentences on what the fact means for hiring.")


class BriefDraft(BaseModel):
    summary: str = Field(description="Two or three sentences for a busy recruiter.")
    insights: list[InsightDraft] = Field(description="One entry per fact, most useful first.")
    title_rationale: str = Field(description="One sentence on why to advertise this title.")
