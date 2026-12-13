"""Intake: read the request and decide whether it is clear enough to search."""

import re

from langchain_core.messages import HumanMessage, SystemMessage

from talent_scout.analysis.postings import title_matches
from talent_scout.config import COUNTRIES, Settings
from talent_scout.deps import Deps
from talent_scout.llm import StructuredOutputError, structured_call
from talent_scout.prompts import intake as prompts
from talent_scout.schemas.llm_outputs import ParsedRequest
from talent_scout.state import HiringRequest, QAPair, ScoutState

# Levels that employers put in job titles, so that a search by title can find them.
TITLE_LEVELS = ("junior", "senior", "lead", "principal", "staff")

READ_WITHOUT_MODEL = "The model could not read the request, so it was split at the comma."


def intake(state: ScoutState, deps: Deps) -> dict:
    raw, qa = state["raw_request"], state.get("qa", [])
    rounds = state.get("clarify_rounds", 0)
    warnings = []
    try:
        parsed = structured_call(
            deps.model,
            ParsedRequest,
            [
                SystemMessage(prompts.SYSTEM.format(countries=_country_list())),
                HumanMessage(
                    _user_prompt(raw, qa, last=rounds >= deps.settings.max_clarify_rounds)
                ),
            ],
            fallback=deps.fallback_model,
        )
    except StructuredOutputError:
        parsed = split_at_comma(raw, qa)
        warnings.append(READ_WITHOUT_MODEL)

    questions = questions_to_ask(parsed)
    if questions and rounds < deps.settings.max_clarify_rounds:
        return {
            "questions": questions,
            "trace": [f"Not clear enough to search, so asking {len(questions)} question(s)."],
            "warnings": warnings,
        }

    request, assumptions = settle(parsed, raw, deps.settings)
    if questions:
        assumptions.append(
            f"Still unclear after {rounds} rounds of questions, so took the most likely reading."
        )
    place = request["location"] or request["location_scope"]
    return {
        "questions": [],
        "request": request,
        "assumptions": assumptions,
        "trace": [f"Read as {request['role']}, {place} ({request['country'].upper()})."],
        "warnings": warnings,
    }


def _user_prompt(raw: str, qa: list[QAPair], *, last: bool) -> str:
    text = prompts.USER.format(request=raw, qa=_format_qa(qa))
    return text + prompts.LAST_ROUND if last else text


def questions_to_ask(parsed: ParsedRequest) -> list[str]:
    """One question about the role and one about the place, at most. Empty means go ahead.

    The model judges what is ambiguous. Whether something is missing is checked here,
    because without a role, a place and a country there is nothing to search.
    """
    questions = []
    if parsed.role_is_ambiguous or not parsed.role:
        questions.append(parsed.role_question or "Which job title are you hiring for?")

    if parsed.location_is_ambiguous or not parsed.has_place:
        questions.append(
            parsed.location_question
            or "Which city or region should I look at, or the whole country?"
        )
    elif not parsed.country_code:
        questions.append("Which country should I search in?")
    elif parsed.country_code not in COUNTRIES:
        questions.append(
            f"I can only search in {_country_list()}. Which country and city should I use?"
        )
    return questions


def settle(parsed: ParsedRequest, raw: str, settings: Settings) -> tuple[HiringRequest, list[str]]:
    """The request to search for, plus a note for every gap we had to fill."""
    assumptions = list(parsed.assumptions)
    country = parsed.country_code
    if country not in COUNTRIES:
        country = settings.default_country
        assumptions.append(f"No country to go on, so searched {COUNTRIES[country].name}.")
    if not parsed.has_place:
        assumptions.append("No place to go on, so searched the whole country.")

    scope = parsed.location_scope if parsed.has_place else "country"
    role, level_note = _with_level(parsed.role or raw.partition(",")[0].strip(), parsed.seniority)
    assumptions += level_note
    request = HiringRequest(
        role=role,
        # "India" is not a place inside India, so a country-wide search passes none.
        location=parsed.location if scope in ("city", "region") else "",
        location_scope=scope,
        country=country,
        seniority=parsed.seniority,
        work_mode=parsed.work_mode,
        currency=parsed.currency,
    )
    return request, assumptions


def _with_level(role: str, seniority: str | None) -> tuple[str, list[str]]:
    """The title to search for a stated level, or a note if titles do not show that level.

    The model often splits "Senior Data Analyst" in two. Searching only for the second half
    would report the pay of all levels as if it were for seniors.
    """
    if not seniority or title_matches(seniority, role):
        return role, []
    if level := next((x for x in TITLE_LEVELS if title_matches(x, seniority)), None):
        return (role if title_matches(level, role) else f"{level.capitalize()} {role}"), []
    return role, [f"Job titles seldom say '{seniority}', so ads of every level are included."]


def _country_list() -> str:
    return ", ".join(f"{country.name} ({code})" for code, country in COUNTRIES.items())


def _format_qa(qa: list[QAPair]) -> str:
    return "\n".join(f"Q: {p['question']}\nA: {p['answer']}" for p in qa) or "(none)"


# Only used when the model is down, so that a plain "Role, City" still works.
_PLACES = {
    "in": "india|bangalore|bengaluru|mumbai|delhi|hyderabad|pune|chennai",
    "us": "usa|united states|texas|california|new york|austin|seattle|chicago",
    "gb": "uk|united kingdom|england|scotland|london|manchester|birmingham|leeds",
}


def split_at_comma(raw: str, qa: list[QAPair]) -> ParsedRequest:
    role, _, place = (part.strip() for part in raw.partition(","))
    words = " ".join([raw, *(pair["answer"] for pair in qa)]).lower()
    country = next((c for c, names in _PLACES.items() if re.search(rf"\b({names})\b", words)), None)
    return ParsedRequest(
        role=role or None,
        role_is_ambiguous=False,
        role_question=None,
        location=place or None,
        location_scope="city" if place else "missing",
        location_is_ambiguous=False,
        location_question=None,
        country_code=country,
        seniority=None,
        work_mode="any",
        currency=None,
        assumptions=[f"Took '{role}' as the role and '{place}' as the place."],
    )
