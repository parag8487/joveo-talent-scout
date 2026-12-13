from datetime import date

import pytest

from talent_scout.analysis.confidence import rate
from talent_scout.analysis.metrics import compute_metrics, employer_key
from talent_scout.analysis.outlook import decide_outlook


def row(
    n,
    title="Data Analyst",
    company=None,
    skills=("SQL",),
    level="unstated",
    annual=None,
    created="2026-12-01",
):
    status = "missing" if annual is None else "usable"
    return {
        "id": str(n),
        "title": title,
        "company": f"Company {n}" if company is None else company,
        "skills": list(skills),
        "level": level,
        "created": created,
        "read_by": "model",
        "cut_off": False,
        "pay": {"status": status, "annual": annual, "currency": "INR"},
    }


TITLES = {"Data Analyst": 400, "BI Analyst": 90}  # open ads on the job board, per title


def test_skills_are_shares_of_the_ads_that_name_any():
    rows = [row(1), row(2, skills=["SQL", "Python"]), row(3, skills=[]), row(4, skills=[])]

    metrics = compute_metrics(rows, TITLES)

    # The other two are cut off before they get to skills, so they say nothing about SQL.
    assert metrics["ads_with_skills"] == 2
    assert metrics["skills"] == [
        {"name": "SQL", "ads": 2, "share": 1.0},
        {"name": "Python", "ads": 1, "share": 0.5},
    ]


def test_one_employer_under_two_legal_names_counts_once():
    assert employer_key("Acme Pvt. Ltd.") == employer_key("ACME Private Limited") == "acme"
    assert employer_key("Acme Foods") != employer_key("Acme")

    rows = [row(1, company="Acme Ltd"), row(2, company="Acme"), row(3, company="Globex")]
    employers = compute_metrics(rows, TITLES)["employers"]

    assert employers["named"] == 2
    assert employers["top"][0] == {"name": "Acme Ltd", "ads": 2}


def test_recency_counts_the_ads_that_have_a_date():
    days = ("2026-12-13", "2026-12-06", "2026-12-05", "2026-11-20", "")
    rows = [row(n, created=day) for n, day in enumerate(days)]

    recency = compute_metrics(rows, TITLES, today=date(2026, 12, 13))["recency"]

    assert recency == {"as_of": "2026-12-13", "dated": 4, "last_7_days": 2, "median_days": 7}


def test_ads_without_a_company_are_not_one_big_employer():
    employers = compute_metrics([row(1, company=""), row(2, company="")], TITLES)["employers"]

    assert employers == {"named": 0, "ads_without_name": 2, "top": [], "top5_share": 0.0}


def test_each_searched_title_gets_its_own_figures():
    rows = [row(n, annual=600_000 + n * 100_000) for n in range(5)]
    rows += [row(9, title="BI Analyst", skills=["Tableau"])]

    first, second = compute_metrics(rows, TITLES)["titles"]

    assert (first["title"], first["ads"], first["pay"]["median"]) == ("Data Analyst", 5, 800_000)
    assert (second["title"], second["ads"], second["pay"]["median"]) == ("BI Analyst", 1, None)
    assert second["skills"][0]["name"] == "Tableau"
    assert (first["matches"], second["matches"]) == (400, 90)


def test_one_employers_repeated_pay_counts_once():
    grid = [row(n, company="Amazon", annual=169_000) for n in range(6)]
    others = [row(10 + n, annual=annual) for n, annual in enumerate((100_000, 120_000, 130_000))]
    unnamed = [row(20 + n, company="", annual=110_000) for n in range(2)]

    pay = compute_metrics(grid + others + unnamed, TITLES)["pay"]

    assert (pay["usable"], pay["offers"]) == (11, 6)
    assert pay["median"] == 115_000


def test_no_ads_gives_empty_figures_not_a_crash():
    metrics = compute_metrics([], TITLES)

    assert metrics["ads"] == 0
    assert metrics["pay"]["median"] is None
    assert metrics["senior_share"] == 0


@pytest.mark.parametrize(
    "ads, doubts, tag",
    [
        (100, [], "High"),
        (99, [], "Medium"),
        (30, [], "Medium"),
        (29, [], "Low"),
        (150, ["texts are cut off"], "Medium"),
        (150, ["texts are cut off", "wider area"], "Low"),
        (10, ["wider area"], "Low"),
    ],
)
def test_confidence_comes_from_sample_size_less_one_level_per_doubt(ads, doubts, tag):
    assert rate(ads, doubts) == tag


@pytest.mark.parametrize(
    "ads_as_asked, matches, senior_share, label",
    [
        (12, 12, 0.0, "Hard to fill"),
        (150, 600, 0.6, "Hard to fill"),
        (150, 600, 0.2, "Competitive"),
        (80, 90, 0.5, "Competitive"),
        (80, 90, 0.2, "Favourable"),
    ],
)
def test_outlook_rule(ads_as_asked, matches, senior_share, label):
    outlook = decide_outlook(ads_as_asked, matches, senior_share, api_failed=False)

    assert outlook["label"] == label
    assert outlook["reason"].count(".") == 1


def test_no_senior_ads_is_said_in_words():
    reason = decide_outlook(80, 90, 0.0, api_failed=False)["reason"]

    assert "none of the ads ask" in reason and "0%" not in reason


def test_no_ads_at_all_is_not_called_a_small_market():
    reason = decide_outlook(0, 0, 0.0, api_failed=False)["reason"]

    assert "another title" in reason and "specialised" not in reason


def test_no_outlook_from_an_outage():
    assert decide_outlook(0, 0, 0.0, api_failed=True)["label"] == "Unknown"
    assert decide_outlook(150, 600, 0.2, api_failed=True)["label"] == "Competitive"


def test_an_ad_counts_for_the_closest_title_only():
    rows = [row(1, title="Senior Data Analyst"), row(2, title="Data Analyst")]

    stats = compute_metrics(rows, {"Senior Data Analyst": 2, "Data Analyst": 5})["titles"]

    assert [t["ads"] for t in stats] == [1, 1]
