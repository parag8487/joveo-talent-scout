"""Broaden: loosen the search when too few ads turned up, one step at a time."""

from talent_scout.state import ScoutState


def broaden(state: ScoutState) -> dict:
    """Stay with the same job for as long as possible: older ads, then the whole country.

    Neighbouring jobs come last. They often have far more ads than a rare role, so the
    skills and pay in the brief would mostly be theirs.
    """
    plan = dict(state["plan"])
    if state["fetch_attempts"] == 1:
        plan["window_days"] = 60
        change = "searched for ads up to 60 days old"
    elif plan["where"]:
        change = f"searched the whole country instead of {plan['where']}"
        plan["where"], plan["radius_km"] = "", None
    elif plan["broader_titles"]:
        change = f"also searched for {', '.join(plan['broader_titles'])}"
        plan["titles"] = plan["titles"] + plan["broader_titles"]
    else:
        plan["window_days"] = 90
        change = "searched for ads up to 90 days old"

    found = state["counts"]["analysed"]
    note = f"{f'Only {found}' if found else 'No'} relevant ads so far, so {change}."
    return {"plan": plan, "trace": [note], "assumptions": [note]}
