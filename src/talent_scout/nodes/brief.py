"""Brief: the model explains the computed facts, and code checks every number it wrote."""

import re
from datetime import date

from langchain_core.messages import HumanMessage, SystemMessage

from talent_scout.analysis.currency import RATES_SOURCE
from talent_scout.analysis.facts import build_facts, common_skills, describe_pay, round_pay
from talent_scout.analysis.grounding import is_grounded, is_vague
from talent_scout.analysis.metrics import best_title
from talent_scout.config import COUNTRIES
from talent_scout.deps import Deps
from talent_scout.llm import StructuredOutputError, structured_call
from talent_scout.nodes.intake import READ_WITHOUT_MODEL
from talent_scout.prompts import brief as prompts
from talent_scout.schemas.brief import (
    Brief,
    Insight,
    Outlook,
    Recommendation,
    RunNotes,
    SalaryBand,
)
from talent_scout.schemas.llm_outputs import BriefDraft
from talent_scout.state import Fact, Metrics, ScoutState, TitleStats


def brief(state: ScoutState, deps: Deps) -> dict:
    request, metrics, outlook = state["request"], state["metrics"], state["outlook"]
    currency = state["currency"]
    place = _place(state)
    facts = build_facts(
        metrics,
        rows=state["rows"],
        place=place,
        currency=currency,
        broadened=_was_broadened(state),
        window_days=state["plan"]["window_days"],
    )
    best = best_title(metrics["titles"])
    draft, warnings = _write(facts, best["title"], place, state, deps)
    summary, insights, rationale, replaced = _checked(draft, facts, best)
    if replaced:
        warnings.append(
            f"{replaced} sentence(s) by the model had a number or a share we did not compute, so "
            "they were dropped or replaced by the computed one."
        )

    result = Brief(
        request=state["raw_request"],
        role=request["role"],
        place=place,
        currency=currency,
        generated_on=date.today().isoformat(),
        summary=summary or _nothing_to_report(state),
        caveats=_caveats(state, deps.jobs.name),
        insights=insights,
        recommendation=_recommend(best, metrics, currency, rationale),
        outlook=Outlook(**outlook),
        run_notes=RunNotes(
            questions=state.get("qa", []),
            searches=state["searches"],
            counts=state["counts"],
            assumptions=state.get("assumptions", []),
            warnings=state.get("warnings", []) + warnings,
            decisions=state["trace"],
            data_source=deps.jobs.name,
            model=deps.settings.llm_model,
            exchange_rates=RATES_SOURCE,
        ),
        metrics=metrics,
        postings=state["rows"],
    )
    return {
        "brief": result.model_dump(),
        "trace": [f"Wrote the brief with {len(insights)} insights."],
        "warnings": warnings,
    }


def _write(
    facts: list[Fact], title: str, place: str, state: ScoutState, deps: Deps
) -> tuple[BriefDraft, list[str]]:
    nothing = BriefDraft(summary="", insights=[], title_rationale="")
    if not facts:
        return nothing, []
    prompt = prompts.USER.format(
        role=state["request"]["role"],
        place=place,
        facts="\n".join(f"[{fact['id']}] {fact['text']}" for fact in facts),
        title=title,
        outlook=f"{state['outlook']['label']}. {state['outlook']['reason']}",
    )
    try:
        messages = [SystemMessage(prompts.SYSTEM), HumanMessage(prompt)]
        return structured_call(deps.model, BriefDraft, messages, fallback=deps.fallback_model), []
    except StructuredOutputError:
        return nothing, [
            "The model could not write the brief, so it holds only computed sentences."
        ]


def _checked(
    draft: BriefDraft, facts: list[Fact], best: TitleStats
) -> tuple[str, list[Insight], str, int]:
    """The model's text with every ungrounded sentence taken out, and how many there were."""
    written = {insight.fact: insight.text.strip() for insight in draft.insights}
    everything = " ".join(fact["text"] for fact in facts)
    replaced = 0

    insights = []
    for fact in facts:
        text = written.get(fact["id"], "")
        if text and not is_grounded(text, fact["text"]):
            replaced, text = replaced + 1, ""
        insights.append(
            Insight(
                topic=fact["id"],
                text=text or fact["text"],
                evidence=fact["text"],
                ads=fact["ads"],
                confidence=fact["confidence"],
                doubts=fact["doubts"],
            )
        )

    sentences = _sentences(draft.summary)
    # The summary draws on all facts at once, so a "most" in one could excuse it in another.
    kept = [s for s in sentences if is_grounded(s, everything) and not is_vague(s)]
    replaced += len(sentences) - len(kept)
    if len(kept) < 2 and facts:
        kept += _sentences(facts[0]["text"])
    summary = " ".join(kept[:3])

    computed = f"{best['matches']} open ads have these words in the title."
    rationale = draft.title_rationale.strip()
    if rationale and not is_grounded(rationale, everything):
        replaced, rationale = replaced + 1, ""
    return summary, insights, f"{computed} {rationale}".strip(), replaced


def _nothing_to_report(state: ScoutState) -> str:
    if any(search["error"] for search in state["searches"]):
        return "The job search failed, so there is nothing to report. Please try again later."
    return "No relevant ads were found, so there is nothing to report."


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def _recommend(best: TitleStats, metrics: Metrics, currency: str, rationale: str) -> Recommendation:
    """Pay for this title if enough ads state it, otherwise for all analysed ads."""
    pay, basis = best["pay"], f'ads titled "{best["title"]}"'
    if pay["p25"] is None:
        pay, basis = metrics["pay"], "all analysed ads"
    band = None
    if pay["p25"] is not None:
        band = SalaryBand(
            currency=currency,
            low=round_pay(pay["p25"]),
            high=round_pay(pay["p75"]),
            median=round_pay(pay["median"]),
            basis=f"the middle half of {pay['offers']} salaries from {basis}",
        )
        note = "Offers below the band are lower than three in four ads that state pay."
    elif pay["usable"]:
        note = f"No band from only {pay['offers']} salaries. {describe_pay(pay, currency)}"
    elif metrics["ads"]:
        note = "No band, because none of the ads state usable pay."
    else:
        note = "No band, because there are no ads to take pay from."
    skills = common_skills(best["skills"]) or common_skills(metrics["skills"])
    return Recommendation(
        title=best["title"],
        title_rationale=rationale,
        salary_band=band,
        salary_note=note,
        top_skills=[s["name"] for s in skills[:5]],
    )


def _caveats(state: ScoutState, source: str) -> list[str]:
    """What the reader has to know before trusting the figures."""
    caveats = []
    if source == "offline":
        caveats.append("Built from made-up postings, not from real job ads.")
    if READ_WITHOUT_MODEL in state.get("warnings", []):
        caveats.append(
            "The language model was not available, so simple rules read the request. Check that "
            "the role and the place above are what you meant."
        )
    if failed := [s["error"] for s in state["searches"] if s["error"]]:
        caveats.append(f"The job search failed part of the way: {failed[-1]}.")
    if _was_broadened(state) and not state["rows"]:
        caveats.append("No relevant ads were found, even in a wider search.")
    elif _was_broadened(state):
        caveats.append(
            f"Only {state['ads_as_asked']} relevant ads matched the request as asked, so the "
            "figures also cover a wider search (see the run notes)."
        )
    if state["rows"]:
        caveats.append("Job ads show what employers ask for, not how many candidates there are.")
    return caveats


def _was_broadened(state: ScoutState) -> bool:
    return state["fetch_attempts"] > 1


def _place(state: ScoutState) -> str:
    request = state["request"]
    country = COUNTRIES[request["country"]].name
    if request["location_scope"] == "remote":
        return f"remote, {country}"
    return f"{request['location']}, {country}" if request["location"] else country
