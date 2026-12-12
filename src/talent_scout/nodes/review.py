"""Review: an optional second pause, to approve or edit the plan before any search."""

from langgraph.types import interrupt

from talent_scout.state import ScoutState, SearchPlan

MAX_TITLES = 6


def review(state: ScoutState) -> dict:
    plan = state["plan"]
    edited = apply_edits(plan, interrupt({"type": "plan_review", "plan": plan}))
    if edited == plan:
        return {"trace": ["The user approved the search plan."]}

    place = edited["where"] or "the whole country"
    note = (
        f"The user changed the plan to: {', '.join(edited['titles'])} in {place}, "
        f"ads up to {edited['window_days']} days old."
    )
    # The brief names the place it is about, so the request has to follow the edit.
    scope = state["request"]["location_scope"]
    if edited["where"] != plan["where"]:
        scope = "city" if edited["where"] else "country"
    request = state["request"] | {"location": edited["where"], "location_scope": scope}
    return {"plan": edited, "request": request, "trace": [note], "assumptions": [note]}


def apply_edits(plan: SearchPlan, answer: object) -> SearchPlan:
    """The plan with the user's changes. Anything missing or unusable is left as it was."""
    if not isinstance(answer, dict):
        return plan
    edited = dict(plan)
    titles = answer.get("titles")
    if isinstance(titles, list) and (named := [str(t).strip() for t in titles if str(t).strip()]):
        edited["titles"] = list(dict.fromkeys(named))[:MAX_TITLES]
        edited["broader_titles"] = [t for t in plan["broader_titles"] if t not in named]
    if isinstance(answer.get("where"), str):
        edited["where"] = answer["where"].strip()
        if not edited["where"]:
            edited["radius_km"] = None
    days = answer.get("window_days")
    if isinstance(days, int) and 1 <= days <= 90:
        edited["window_days"] = days
    return edited
