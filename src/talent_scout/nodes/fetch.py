"""Fetch: the model calls the job search tool, and code holds it to the plan."""

import json
import logging
import math
import uuid

from langchain_core.messages import HumanMessage, SystemMessage

from talent_scout.analysis.postings import add_new, clean
from talent_scout.config import Settings
from talent_scout.deps import Deps
from talent_scout.prompts import fetch as prompts
from talent_scout.state import Counts, ScoutState, SearchPlan
from talent_scout.tools.adzuna import PAGE_SIZE

log = logging.getLogger(__name__)


def fetch(state: ScoutState, deps: Deps) -> dict:
    plan, settings = state["plan"], deps.settings
    warnings = []
    calls = ask_for_calls(plan, deps)
    if not calls:
        warnings.append("The model made no usable tool calls, so the plan was searched directly.")

    searches, rows, trace = [], [], []
    for args in keep_to_plan(calls, plan, settings):
        message = deps.search_tool.invoke(
            {
                "type": "tool_call",
                "id": uuid.uuid4().hex,
                "name": deps.search_tool.name,
                "args": args,
            }
        )
        searches.append(message.artifact["search"])
        rows += message.artifact["postings"]
        trace.append(message.content)
        if error := message.artifact["search"]["error"]:
            # The client has retried already, so more calls would only keep the user waiting.
            warnings.append(f"The search stopped early. {error}.")
            break

    ads = add_new(state.get("ads", []), rows)
    cleaned = clean(ads, plan["titles"], settings.max_postings)
    fetched = state["counts"]["fetched"] + len(rows) if "counts" in state else len(rows)
    counts = Counts(
        fetched=fetched,
        repeats=fetched - len(ads),
        off_topic=cleaned.off_topic,
        reposts=cleaned.reposts,
        over_cap=cleaned.over_cap,
        analysed=len(cleaned.postings),
    )
    trace.append(
        f"{counts['analysed']} relevant ads out of {fetched} fetched so far ({counts['repeats']} "
        f"returned twice, {counts['off_topic']} off-topic, {counts['reposts']} reposts)."
    )
    return {
        "fetch_attempts": state.get("fetch_attempts", 0) + 1,
        "ads_as_asked": state.get("ads_as_asked", counts["analysed"]),
        "searches": searches,
        "ads": ads,
        "postings": cleaned.postings,
        "counts": counts,
        "trace": trace,
        "warnings": warnings,
    }


def ask_for_calls(plan: SearchPlan, deps: Deps) -> list[dict]:
    """The model's `search_jobs` calls for this plan. None if it fails to make any."""
    shown = {"titles": plan["titles"], **_market(plan)}
    prompt = prompts.USER.format(
        plan=json.dumps(shown, indent=2),
        target=deps.settings.target_postings,
        max_pages=deps.settings.max_pages_per_attempt,
    )
    messages = [SystemMessage(prompts.SYSTEM), HumanMessage(prompt)]
    for model in filter(None, [deps.model, deps.fallback_model]):
        try:
            reply = model.bind_tools([deps.search_tool]).invoke(messages)
        except Exception as exc:  # whatever went wrong, the plan can be searched without it
            log.warning("tool calling failed: %s", exc)
            continue
        if calls := [call for call in reply.tool_calls if call["name"] == deps.search_tool.name]:
            return calls
    return []


def keep_to_plan(calls: list[dict], plan: SearchPlan, settings: Settings) -> list[dict]:
    """Arguments for one search per planned title, taking the page counts from the model.

    The plan is what the user saw, so it wins: a call for another market is corrected, a
    title that is not in the plan is dropped and one the model left out is added.
    """
    asked = {str(c["args"].get("title")).strip().lower(): c["args"].get("pages") for c in calls}
    whole_target = math.ceil(settings.target_postings / PAGE_SIZE)
    even_share = math.ceil(whole_target / len(plan["titles"]))

    searches, budget = [], settings.max_pages_per_attempt
    for position, title in enumerate(plan["titles"], start=1):
        still_to_come = len(plan["titles"]) - position
        pages = asked.get(title.lower())
        if not isinstance(pages, int | float) or pages < 1:
            pages = even_share
        if position == 1:
            # The requested title carries the salary band and the outlook. With one page in one
            # run and three in the next, the same request got two different outlooks.
            pages = max(pages, whole_target)
        pages = max(1, min(int(pages), budget - still_to_come))
        budget -= pages
        searches.append({"title": title, "pages": pages, **_market(plan)})
    return searches


def _market(plan: SearchPlan) -> dict:
    """The part of every search the model has no say in."""
    return {
        "country": plan["country"],
        "location": plan["where"],
        "radius_km": plan["radius_km"],
        "max_days_old": plan["window_days"],
        "keywords": plan["keywords"],
    }
