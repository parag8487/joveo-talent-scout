import json
import re

import pytest

from talent_scout.analysis.skills import find_skills, level_from_title
from talent_scout.config import Settings
from talent_scout.deps import Deps
from talent_scout.tools.offline import OfflineJobs
from tests.fakes import ScriptedModel


def parsed(**changes) -> dict:
    """What the intake model returns for "Data Analyst, Bangalore", with changes."""
    return {
        "role": "Data Analyst",
        "role_is_ambiguous": False,
        "role_question": None,
        "location": "Bangalore",
        "location_scope": "city",
        "location_is_ambiguous": False,
        "location_question": None,
        "country_code": "in",
        "seniority": None,
        "currency": None,
        "work_mode": "any",
        "assumptions": [],
    } | changes


ENGINEER_TEXAS = parsed(
    role="Engineer",
    role_is_ambiguous=True,
    role_question="Software, civil or mechanical engineering?",
    location="Texas",
    location_scope="region",
    location_is_ambiguous=True,
    location_question="All of Texas, or one metro area such as Austin or Houston?",
    country_code="us",
)


PLAN_DRAFT = {
    "other_titles": ["BI Analyst"],
    "broader_titles": ["Business Analyst"],
    "rationale": "The usual titles for this job in India.",
}


def call_per_title(messages, pages=2) -> list[dict]:
    """Act like a model that follows the search plan it was shown."""
    plan = json.loads(re.search(r"\{.*\}", messages[-1].content, re.S).group())
    titles = plan.pop("titles")
    return [{"name": "search_jobs", "args": {"title": t, "pages": pages, **plan}} for t in titles]


def read_ads(messages) -> dict:
    """Act like a model that reads the ads correctly."""
    ads = re.findall(r"Ad (\d+)\nTitle: (.*)\nText: (.*)", messages[-1].content)
    return {
        "ads": [
            {"number": int(n), "skills": find_skills(text), "level": level_from_title(title, "")}
            for n, title, text in ads
        ]
    }


def write_brief(messages) -> dict:
    """Act like a model that writes one plain sentence per fact."""
    facts = re.findall(r"^\[(\w+)\]", messages[-1].content, re.M)
    return {
        "summary": "Employers are hiring steadily. Few of them state pay.",
        "insights": [{"fact": f, "text": "Worth knowing before you post."} for f in facts],
        "title_rationale": "It is the title most employers use.",
    }


def script(**changes) -> dict:
    """Answers for a whole run on "Data Analyst, Bangalore", with changes."""
    return {
        "ParsedRequest": [parsed()],
        "SearchPlanDraft": [PLAN_DRAFT],
        "tools": [call_per_title],
        "AdBatch": [read_ads],
        "BriefDraft": [write_brief],
    } | changes


@pytest.fixture
def make_deps():
    def make(script: dict, **settings) -> Deps:
        return Deps(settings=Settings(**settings), model=ScriptedModel(script), jobs=OfflineJobs())

    return make
