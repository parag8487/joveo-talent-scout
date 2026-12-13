import json

import pytest

from talent_scout.analysis.facts import build_facts, money
from talent_scout.graph import build_graph
from talent_scout.render import to_markdown
from talent_scout.runner import start_run
from talent_scout.schemas.brief import Brief
from talent_scout.tools.adzuna import JobsAPIError, SearchResult
from talent_scout.tools.offline import OfflineJobs
from tests.conftest import parsed, script, write_brief


@pytest.fixture
def run(make_deps):
    def go(jobs=None, request="Data Analyst, Bangalore", **changes):
        deps = make_deps(script(**changes))
        deps.jobs = jobs or deps.jobs
        return start_run(build_graph(deps), request).state

    return go


def draft(summary="Employers are hiring steadily. Pay is rarely stated.", text="A safe sentence."):
    """A model that writes `text` for every fact it is given."""
    return lambda messages: (
        write_brief(messages)
        | {
            "summary": summary,
            "insights": [i | {"text": text} for i in write_brief(messages)["insights"]],
        }
    )


def test_the_brief_has_every_part(run):
    brief = Brief.model_validate(run()["brief"])

    assert 2 <= brief.summary.count(". ") + 1 <= 3
    assert len(brief.insights) >= 4
    assert all(i.confidence and i.ads > 0 and i.evidence for i in brief.insights)
    assert brief.recommendation.title == "Data Analyst"
    assert brief.recommendation.salary_band.currency == "INR"
    assert len(brief.recommendation.top_skills) == 5
    assert brief.outlook.label in ("Favourable", "Competitive", "Hard to fill")
    assert brief.run_notes.counts["analysed"] == len(brief.postings)


def test_an_invented_number_is_replaced_by_the_computed_sentence(run):
    brief = run(BriefDraft=[draft(text="Demand grew 57% this year.")])["brief"]

    assert all(i["text"] == i["evidence"] for i in brief["insights"])
    assert "57%" not in json.dumps(brief["insights"])
    assert any("did not compute" in w for w in brief["run_notes"]["warnings"])


def test_the_summary_is_checked_sentence_by_sentence(run):
    summary = "Hiring is steady. Pay rose by a third. Employers seldom state pay."
    brief = run(BriefDraft=[draft(summary=summary)])["brief"]

    assert brief["summary"] == "Hiring is steady. Employers seldom state pay."


def test_the_summary_has_to_say_how_many_and_not_most(run):
    summary = "Hiring is steady. Most roles need experience. Employers seldom state pay."
    brief = run(BriefDraft=[draft(summary=summary)])["brief"]

    assert brief["summary"] == "Hiring is steady. Employers seldom state pay."


def test_without_the_model_the_brief_is_made_of_computed_sentences(run):
    brief = run(BriefDraft=[ConnectionError("down")])["brief"]

    assert brief["summary"]
    assert all(i["text"] == i["evidence"] for i in brief["insights"])
    assert any("could not write" in w for w in brief["run_notes"]["warnings"])


def test_a_request_read_without_the_model_is_flagged_at_the_top(run):
    brief = run(ParsedRequest=[ConnectionError("quota used up")])["brief"]

    assert any("model was not available" in caveat for caveat in brief["caveats"])


def test_an_outage_gives_an_honest_empty_brief(run):
    class Down(OfflineJobs):
        def search(self, query):
            raise JobsAPIError("Adzuna failed 4 times: HTTP 503")

    brief = run(jobs=Down())["brief"]

    assert brief["insights"] == []
    assert brief["summary"].startswith("The job search failed")
    assert brief["outlook"]["label"] == "Unknown"
    assert brief["recommendation"]["salary_band"] is None
    assert "HTTP 503" in to_markdown(Brief.model_validate(brief))


def test_no_ads_anywhere_is_said_plainly(run):
    class Nothing(OfflineJobs):
        def search(self, query):
            return SearchResult(0, [])

    brief = run(jobs=Nothing())["brief"]

    assert brief["caveats"][-1] == "No relevant ads were found, even in a wider search."
    assert "no ads" in brief["recommendation"]["salary_note"]


def test_a_broader_title_is_never_recommended(run):
    class FewButManyBroader(OfflineJobs):
        def search(self, query):
            result = super().search(query)
            if query.title != "Business Analyst":
                result.postings, result.total = result.postings[:5], 5
            return result

    state = run(jobs=FewButManyBroader())

    assert state["fetch_attempts"] > 1
    assert state["brief"]["recommendation"]["title"] in ("Data Analyst", "BI Analyst")
    assert any("wider" in caveat for caveat in state["brief"]["caveats"])


def test_the_title_is_chosen_by_the_market_not_by_our_sample(run):
    class DataAnalystIsCommoner(OfflineJobs):
        def search(self, query):
            result = super().search(query)
            result.total = 900 if query.title == "Data Analyst" else 100
            return result

    # The model fetches more pages for the rarer title than for the common one.
    pages = [{"name": "search_jobs", "args": {"title": "Data Analyst", "pages": 1}},
             {"name": "search_jobs", "args": {"title": "BI Analyst", "pages": 5}}]  # fmt: skip
    state = run(jobs=DataAnalystIsCommoner(), tools=[pages])

    assert state["metrics"]["titles"][0]["ads"] < state["metrics"]["titles"][1]["ads"]
    assert state["brief"]["recommendation"]["title"] == "Data Analyst"


@pytest.mark.parametrize("asked_for, best", [(65, "Data Analyst"), (12, "BI Analyst")])
def test_another_title_is_recommended_only_if_the_requested_one_is_rare(run, asked_for, best):
    class Matches(OfflineJobs):
        def search(self, query):
            result = super().search(query)
            result.total = asked_for if query.title == "Data Analyst" else 139
            return result

    brief = run(jobs=Matches())["brief"]

    assert brief["recommendation"]["title"] == best
    # The outlook is about the same title, or it would call a busy market quiet.
    assert brief["outlook"]["reason"].startswith("65 " if best == "Data Analyst" else "139 ")
    assert any("BI Analyst" in a for a in brief["run_notes"]["assumptions"]) == (asked_for < 30)


def test_made_up_postings_are_flagged_at_the_top(run):
    brief = run()["brief"]

    assert "made-up" in brief["caveats"][0]
    assert "made-up" in to_markdown(Brief.model_validate(brief)).split("##")[0]


def test_low_disclosure_lowers_the_confidence_of_pay():
    metrics = {
        "ads": 150,
        "ads_with_skills": 0,
        "pay": {"median": 900_000, "p25": 700_000, "p75": 1_200_000, "usable": 20, "offers": 20},
        "skills": [], "levels": {}, "senior_share": 0,
        "titles": [{"title": "X", "matches": 150}],
        "recency": {"as_of": "2026-12-13", "dated": 0, "last_7_days": 0, "median_days": None},
        "employers": {"named": 0, "ads_without_name": 150, "top": [], "top5_share": 0},
    }  # fmt: skip
    facts = build_facts(metrics, rows=[], place="Y", currency="INR",
                        broadened=False, window_days=30)  # fmt: skip

    (pay,) = [f for f in facts if f["id"] == "pay"]
    assert pay["ads"] == 20
    assert pay["confidence"] == "Low"
    assert pay["doubts"]


def facts_for(**changes):
    metrics = {
        "ads": 64,
        "ads_with_skills": 14,
        "pay": {"median": None, "p25": None, "p75": None, "usable": 0, "offers": 0},
        "skills": [], "levels": {}, "senior_share": 0,
        "titles": [{"title": "X", "matches": 64}],
        "employers": {"named": 0, "ads_without_name": 64, "top": [], "top5_share": 0},
        "recency": {"as_of": "2026-12-13", "dated": 0, "last_7_days": 0, "median_days": None},
    } | changes  # fmt: skip
    facts = build_facts(
        metrics, rows=[], place="Y", currency="INR", broadened=False, window_days=30
    )
    return {fact["id"]: fact for fact in facts}


def test_a_skill_in_two_ads_is_not_a_finding():
    skills = [
        {"name": "SQL", "ads": 6, "share": 0.43},
        {"name": "Planview", "ads": 2, "share": 0.1},
    ]

    fact = facts_for(skills=skills)["skills"]

    assert "SQL (43%)" in fact["text"] and "Planview" not in fact["text"]
    assert (fact["ads"], fact["confidence"]) == (14, "Low")


def test_the_brief_says_how_recent_the_ads_are():
    recency = {"as_of": "2026-12-13", "dated": 50, "last_7_days": 20, "median_days": 11}

    fact = facts_for(recency=recency)["recency"]

    assert "20 of 50 ads (40%) were posted in the last 7 days" in fact["text"]
    assert "11 days old" in fact["text"] and "30 days" in fact["text"]
    assert fact["ads"] == 50


def test_the_employer_count_is_tied_to_the_analysed_ads():
    employers = {"named": 41, "ads_without_name": 0, "top": [], "top5_share": 0.0}

    text = facts_for(employers=employers)["demand"]["text"]

    assert "The 64 analysed ads come from 41 named employers." in text


def test_the_largest_employers_are_named_with_their_ads():
    top = [{"name": "Acme", "ads": 9}, {"name": "Globex", "ads": 4}, {"name": "Hooli", "ads": 1}]
    employers = {"named": 3, "ads_without_name": 0, "top": top, "top5_share": 1.0}

    text = facts_for(employers=employers)["employers"]["text"]

    assert "Acme (9), Globex (4)" in text and "Hooli" not in text


def test_employers_with_one_ad_each_are_not_ranked():
    top = [{"name": "Acme", "ads": 1}, {"name": "Globex", "ads": 1}]
    employers = {"named": 2, "ads_without_name": 62, "top": top, "top5_share": 1.0}

    text = facts_for(employers=employers)["employers"]["text"]

    assert text == "None of the 2 named employers has more than one ad."


def test_ads_that_do_not_state_a_level_are_counted_as_such():
    levels = {"senior": 18, "lead": 5, "mid": 3, "unstated": 38}

    text = facts_for(levels=levels, senior_share=23 / 64)["seniority"]["text"]

    assert "36% of ads ask for senior or lead level" in text
    assert "5% for mid level" in text
    assert "59% do not say" in text


def test_repeated_pay_is_explained_and_lowers_the_confidence():
    pay = {"median": 169_000, "p25": 135_000, "p75": 200_000, "usable": 40, "offers": 17}

    fact = facts_for(pay=pay)["pay"]

    assert "40 of 64 ads" in fact["text"]
    assert "17 different salaries" in fact["text"]
    assert (fact["ads"], fact["confidence"]) == (40, "Low")


def test_money_is_rounded_to_what_the_data_supports():
    assert money(951_234, "INR") == "INR 951,000"
    assert money(1_234_567, "USD") == "USD 1,230,000"


def test_markdown_shows_questions_answers_and_evidence(run):
    text = to_markdown(Brief.model_validate(run()["brief"]))

    for heading in ("## Insights", "## Recommendation", "## Hiring outlook", "## Run notes"):
        assert heading in text
    assert "High confidence" in text or "Medium confidence" in text
    assert "No questions were needed" in text


def test_remote_is_named_as_the_place(run):
    remote = parsed(location=None, location_scope="remote")

    brief = run(ParsedRequest=[remote])["brief"]

    assert "remote" in brief["insights"][0]["evidence"]
