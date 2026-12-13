"""Recount a saved brief from its own list of ads.

This shares no code with the analysis on purpose. A mistake there would otherwise be
repeated here and look like a confirmation.
"""

import json
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

LEGAL_FORMS = set(
    "private pvt limited ltd llp llc inc incorporated corp corporation plc gmbh co".split()
)
HOURS_AND_SO_ON = {"hour": 2080, "day": 260, "week": 52, "month": 12, "year": 1}

Check = tuple[bool, str]


def audit_file(path: Path) -> list[Check]:
    return audit(json.loads(path.read_text(encoding="utf-8")))


def audit(brief: dict) -> list[Check]:
    """(passed, what was compared) for every figure that can be recounted."""
    ads, metrics = brief["postings"], brief["metrics"]
    checks: list[Check] = []

    def same(label: str, stated: float | None, recounted: float | None) -> None:
        both = stated is not None and recounted is not None
        ok = abs(stated - recounted) < 0.01 if both else stated == recounted
        checks.append(
            (ok, f"{label}: brief says {_show(stated)}, recount gives {_show(recounted)}")
        )

    counts = brief["run_notes"]["counts"]
    same("ads analysed", metrics["ads"], len(ads))
    same("ads in the run notes", counts["analysed"], len(ads))
    same("rows fetched", counts["fetched"], sum(n for k, n in counts.items() if k != "fetched"))

    recency = metrics["recency"]
    week_ago = (date.fromisoformat(recency["as_of"]) - timedelta(days=7)).isoformat()
    same(
        "ads of the last 7 days", recency["last_7_days"], sum(a["created"] >= week_ago for a in ads)
    )
    sizes = Counter(name for ad in ads if (name := _employer(ad["company"])))
    stated = [employer["ads"] for employer in metrics["employers"]["top"]]
    largest = [n for _, n in sizes.most_common(5)]
    checks.append((stated == largest, f"largest employers: brief {stated}, recount {largest}"))

    paid = [ad for ad in ads if ad["pay"]["annual"] is not None]
    same("ads with usable pay", metrics["pay"]["usable"], len(paid))
    # The same pay from the same employer counts once. Ads without a name stay apart.
    once = {(ad["company"].lower() or ad["id"], ad["pay"]["annual"]) for ad in paid}
    pay = sorted(annual for _, annual in once)
    same("different salaries", metrics["pay"]["offers"], len(pay))
    same("median pay", metrics["pay"]["median"], _quantile(pay, 0.5) if pay else None)
    if metrics["pay"]["p25"] is not None:
        same("lower quartile", metrics["pay"]["p25"], _quantile(pay, 0.25))
        same("upper quartile", metrics["pay"]["p75"], _quantile(pay, 0.75))
    wrong = _wrong_yearly_pay(ads, brief["currency"])
    checks.append((not wrong, f"yearly pay follows from each ad's own figures: {len(wrong)} wrong"))

    with_skills = sum(bool(ad["skills"]) for ad in ads)
    same("ads that name a skill", metrics["ads_with_skills"], with_skills)
    skills = Counter(skill for ad in ads for skill in set(ad["skills"]))
    wrong = [s["name"] for s in metrics["skills"] if skills[s["name"]] != s["ads"]]
    checks.append((not wrong, f"ads per skill, {len(skills)} skills: {len(wrong)} wrong"))

    senior = sum(ad["level"] in ("senior", "lead") for ad in ads)
    same("senior share", metrics["senior_share"], round(senior / len(ads), 4) if ads else 0)

    if band := brief["recommendation"]["salary_band"]:
        groups = [t["pay"] for t in metrics["titles"]] + [metrics["pay"]]
        known = [
            [_three_digits(g[k]) for k in ("p25", "p75", "median")] for g in groups if g["p25"]
        ]
        checks.append(
            ([band["low"], band["high"], band["median"]] in known, "salary band is a computed one")
        )

    for insight in brief["insights"]:
        if insight["topic"] == "skills":
            stated = re.findall(r"([^,:]+) \((\d+)%\)", insight["evidence"])
            right = all(f"{skills[n.strip()] / with_skills:.0%}" == f"{p}%" for n, p in stated)
            checks.append((right and bool(stated), "skill shares in the text match the ads"))
    return checks


def _wrong_yearly_pay(ads: list[dict], currency: str) -> list[str]:
    """Ads whose yearly pay is not low and high times the period.

    Converted pay has to use one exchange rate for all ads.
    """
    paid = [ad for ad in ads if ad["pay"]["annual"] is not None]
    rates = sorted(_implied_rate(ad["pay"]) for ad in paid if ad["pay"]["currency"] != currency)
    converted = rates[len(rates) // 2] if rates else 1.0
    return [
        ad["id"]
        for ad in paid
        if abs(
            _implied_rate(ad["pay"]) / (1 if ad["pay"]["currency"] == currency else converted) - 1
        )
        > 0.001
    ]


def _implied_rate(pay: dict) -> float:
    return pay["annual"] / ((pay["low"] + pay["high"]) / 2 * HOURS_AND_SO_ON[pay["period"]])


def _employer(name: str) -> str:
    return " ".join(w for w in re.findall(r"\w+", name.lower()) if w not in LEGAL_FORMS)


def _quantile(ordered: list[float], share: float) -> float:
    position = (len(ordered) - 1) * share
    below = int(position)
    above = min(below + 1, len(ordered) - 1)
    return ordered[below] + (ordered[above] - ordered[below]) * (position - below)


def _three_digits(amount: float) -> int:
    return int(float(f"{amount:.3g}"))


def _show(value: float | None) -> str:
    return "none" if value is None else f"{value:,.10g}"
