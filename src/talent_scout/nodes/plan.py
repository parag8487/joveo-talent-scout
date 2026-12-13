"""Plan: decide which job titles to search, and where."""

import json

from langchain_core.messages import HumanMessage, SystemMessage

from talent_scout.analysis.postings import title_matches
from talent_scout.deps import Deps
from talent_scout.llm import StructuredOutputError, structured_call
from talent_scout.prompts import plan as prompts
from talent_scout.schemas.llm_outputs import SearchPlanDraft
from talent_scout.state import ScoutState, SearchPlan


def plan(state: ScoutState, deps: Deps) -> dict:
    request = state["request"]
    qa = "\n".join(f"{p['question']} {p['answer']}" for p in state.get("qa", []))
    assumptions, warnings = [], []
    try:
        draft = structured_call(
            deps.model,
            SearchPlanDraft,
            [
                SystemMessage(prompts.SYSTEM),
                HumanMessage(prompts.USER.format(request=json.dumps(request), qa=qa or "(none)")),
            ],
            fallback=deps.fallback_model,
        )
        other, broader, rationale = draft.other_titles, draft.broader_titles, draft.rationale
    except StructuredOutputError:
        other, broader = [], []
        rationale = "The model could not plan the search, so only the requested title is used."
        warnings.append(rationale)

    is_remote = "remote" in (request["location_scope"], request["work_mode"])
    if is_remote:
        assumptions.append(
            "Remote jobs were found by the word remote in the ad, so ads that say it another way "
            "are missing."
        )
    if request["work_mode"] in ("hybrid", "onsite"):
        assumptions.append(
            f"Job ads cannot be filtered for {request['work_mode']} work, so all are included."
        )

    role = request["role"]
    # "Data Analyst" would find every "Senior Data Analyst" ad and many more besides.
    shortened = [title for title in other if title_matches(title, role)]
    titles = _unique([role, *(title for title in other if title not in shortened)])
    search_plan = SearchPlan(
        titles=titles,
        broader_titles=_unique(titles + shortened + broader)[len(titles) :],
        rationale=rationale,
        # The market comes from the request, never from the model. It can suggest a wrong
        # title, which the user can see, but it cannot quietly study the wrong city.
        country=request["country"],
        where=request["location"],
        radius_km=deps.settings.search_radius_km if request["location_scope"] == "city" else None,
        keywords="remote" if is_remote else "",
        window_days=deps.settings.window_days,
    )
    return {
        "plan": search_plan,
        "trace": [f"Searching for {', '.join(titles)}. {rationale}"],
        "assumptions": assumptions,
        "warnings": warnings,
    }


def _unique(titles: list[str]) -> list[str]:
    """The titles in order, without blanks and without repeats that differ only in capitals."""
    unique: dict[str, str] = {}
    for title in titles:
        if title.strip():
            unique.setdefault(title.strip().lower(), title.strip())
    return list(unique.values())
