"""Analyse: read the ads in parallel batches, then put the results together."""

import logging

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import Send

from talent_scout.analysis.metrics import best_title, compute_metrics
from talent_scout.analysis.outlook import decide_outlook
from talent_scout.analysis.salary import read_pay
from talent_scout.analysis.skills import find_skills, level_from_title, mentions, merge_skills
from talent_scout.deps import Deps
from talent_scout.llm import StructuredOutputError, structured_call
from talent_scout.prompts import analyse as prompts
from talent_scout.schemas.llm_outputs import AdBatch
from talent_scout.state import BatchTask, Posting, Reading, Row, ScoutState

log = logging.getLogger(__name__)

# Small enough that the model does not start skipping ads near the end of the list.
BATCH_SIZE = 50

# Adzuna's search returns at most this much of an ad's text.
CUT_OFF_AT = 500


def split_into_batches(state: ScoutState) -> list[Send] | str:
    """One parallel `analyse` task per batch. With no ads there is nothing to read."""
    ads, role = state["postings"], state["request"]["role"]
    batches = [ads[i : i + BATCH_SIZE] for i in range(0, len(ads), BATCH_SIZE)]
    return [Send("analyse", BatchTask(batch=batch, role=role)) for batch in batches] or "aggregate"


def analyse(task: BatchTask, deps: Deps) -> dict:
    """Skills and seniority for one batch, from the model where it gives a usable answer."""
    batch, role = task["batch"], task["role"]
    # The ads are numbered because a model copies "7" more reliably than a long id.
    listing = "\n\n".join(
        f"Ad {n}\nTitle: {ad['title']}\nText: {' '.join(ad['description'].split())}"
        for n, ad in enumerate(batch, start=1)
    )
    try:
        answer = structured_call(
            deps.model,
            AdBatch,
            [SystemMessage(prompts.SYSTEM.format(role=role)), HumanMessage(listing)],
            fallback=deps.fallback_model,
        )
        found = {ad.number: ad for ad in answer.ads}
    except StructuredOutputError:
        found = {}

    readings = []
    for number, ad in enumerate(batch, start=1):
        text = f"{ad['title']} {ad['description']}"
        if number in found:
            skills = [s for s in found[number].skills if mentions(text, s)]
            if dropped := set(found[number].skills) - set(skills):
                log.info("not in ad %s, so dropped: %s", ad["id"], ", ".join(sorted(dropped)))
            # The model overlooks some plain cases, such as C++ in a title. In the text our
            # list would add back names the model left out for a good reason.
            skills += [s for s in find_skills(ad["title"]) if s not in skills]
            level, read_by = found[number].level, "model"
        else:
            skills, level, read_by = find_skills(text), "unstated", "rules"
        if level == "unstated":
            level = level_from_title(ad["title"], role)
        readings.append(Reading(id=ad["id"], skills=skills, level=level, read_by=read_by))
    return {"readings": readings}


def aggregate(state: ScoutState) -> dict:
    """One row per ad. Every figure in the brief is counted from these rows."""
    currency = state["currency"]
    by_id = {reading["id"]: reading for reading in state.get("readings", [])}
    ads = state["postings"]
    # Only now, with all batches in, can one spelling be chosen for the whole brief.
    skills = merge_skills([by_id[ad["id"]]["skills"] for ad in ads])
    rows = [
        _row(ad, by_id[ad["id"]], names, currency) for ad, names in zip(ads, skills, strict=True)
    ]

    by_rules = sum(row["read_by"] == "rules" for row in rows)
    warnings = []
    if by_rules:
        warnings.append(
            f"The model did not read {by_rules} of {len(rows)} ads, so their skills come from a "
            "fixed list and less common ones are missed."
        )
    with_pay = sum(row["pay"]["status"] == "usable" for row in rows)
    metrics = compute_metrics(rows, _open_ads_per_title(state))
    requested, best = metrics["titles"][0], best_title(metrics["titles"])
    assumptions = []
    if best is not requested:
        assumptions.append(
            f'Few open ads say "{requested["title"]}" ({requested["matches"]}), so the outlook and '
            f'the advice are about "{best["title"]}" ({best["matches"]}).'
        )
    outlook = decide_outlook(
        state["ads_as_asked"],
        best["matches"],
        metrics["senior_share"],
        api_failed=any(search["error"] for search in state["searches"]),
    )
    return {
        "rows": rows,
        "metrics": metrics,
        "outlook": outlook,
        "trace": [
            f"Read {len(rows)} ads. {with_pay} of them give usable pay.",
            f"Outlook: {outlook['label']}. {outlook['reason']}",
        ],
        "assumptions": assumptions,
        "warnings": warnings,
    }


def _open_ads_per_title(state: ScoutState) -> dict[str, int]:
    """Matches from the search as requested. Broadened searches count other ads as well."""
    plan = state["plan"]
    titles = [title for title in plan["titles"] if title not in plan["broader_titles"]]
    found: dict[str, int] = {}
    for search in state["searches"]:
        found.setdefault(search["title"], search["matches"])
    return {title: found.get(title, 0) for title in titles}


def _row(ad: Posting, reading: Reading, skills: list[str], currency: str) -> Row:
    return Row(
        id=ad["id"],
        title=ad["title"],
        company=ad["company"],
        location=ad["location"],
        created=ad["created"],
        url=ad["url"],
        skills=skills,
        level=reading["level"],
        read_by=reading["read_by"],
        cut_off=len(ad["description"]) >= CUT_OFF_AT or ad["description"].endswith("…"),
        pay=read_pay(ad, currency),
    )
