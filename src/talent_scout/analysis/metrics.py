"""Every market figure, counted from the analysed ads."""

import re
from collections import Counter, defaultdict
from datetime import date
from statistics import median_low

from talent_scout.analysis.postings import title_matches
from talent_scout.analysis.salary import summarise_pay
from talent_scout.state import Employers, Metrics, PaySummary, Recency, Row, SkillCount, TitleStats

# Enough open ads to show that employers use the title.
MIN_ADS_FOR_TITLE = 30

_LEGAL_FORMS = re.compile(
    r"\b(private|pvt|limited|ltd|llp|llc|inc|incorporated|corp|corporation|plc|gmbh|co)\b"
)


def compute_metrics(
    rows: list[Row], matches: dict[str, int], *, today: date | None = None
) -> Metrics:
    """`matches` holds the titles of the request and how many open ads each one has."""
    senior = sum(row["level"] in ("senior", "lead") for row in rows)
    return Metrics(
        ads=len(rows),
        recency=count_recency(rows, today or date.today()),
        pay=count_pay(rows),
        ads_with_skills=sum(bool(row["skills"]) for row in rows),
        skills=count_skills(rows),
        levels=dict(Counter(row["level"] for row in rows)),
        senior_share=_share(senior, len(rows)),
        employers=count_employers(rows),
        titles=_per_title(rows, matches),
    )


def count_recency(rows: list[Row], today: date) -> Recency:
    ages = [(today - date.fromisoformat(row["created"])).days for row in rows if row["created"]]
    return Recency(
        as_of=today.isoformat(),
        dated=len(ages),
        last_7_days=sum(age <= 7 for age in ages),
        median_days=median_low(ages) if ages else None,
    )


def count_pay(rows: list[Row]) -> PaySummary:
    """An employer that offers the same pay in many ads counts once.

    Large employers publish one pay range for a whole level. Nine Amazon ads with the same
    range once made the bottom of the salary band equal to its median.
    """
    pays, seen, usable = [], set(), 0
    for row in rows:
        if row["pay"]["annual"] is not None:
            usable += 1
            offer = (row["company"].lower() or row["id"], row["pay"]["annual"])
            if offer in seen:
                continue
            seen.add(offer)
        pays.append(row["pay"])
    return summarise_pay(pays) | {"usable": usable}


def count_skills(rows: list[Row]) -> list[SkillCount]:
    """Ads naming each skill, as a share of the ads that name any.

    Adzuna cuts the texts at 500 characters, often before the requirements start. An ad
    without a single skill was most likely cut off, so it says nothing about the others.
    """
    naming_any = sum(bool(row["skills"]) for row in rows)
    counts = Counter(skill for row in rows for skill in row["skills"])
    # Equal counts are ordered by name so that the same ads always give the same list.
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0].lower()))
    return [SkillCount(name=name, ads=ads, share=_share(ads, naming_any)) for name, ads in ranked]


def count_employers(rows: list[Row]) -> Employers:
    names: dict[str, Counter[str]] = defaultdict(Counter)
    for row in rows:
        if key := employer_key(row["company"]):
            names[key][row["company"]] += 1
    sizes = sorted(
        ((counts.most_common(1)[0][0], counts.total()) for counts in names.values()),
        key=lambda item: (-item[1], item[0].lower()),
    )
    with_name = sum(ads for _, ads in sizes)
    return Employers(
        named=len(sizes),
        ads_without_name=len(rows) - with_name,
        top=[{"name": name, "ads": ads} for name, ads in sizes[:5]],
        top5_share=_share(sum(ads for _, ads in sizes[:5]), with_name),
    )


def employer_key(name: str) -> str:
    """What "Acme Pvt. Ltd." and "ACME Private Limited" have in common."""
    words = re.sub(r"[^\w\s]", " ", name.lower())
    return " ".join(_LEGAL_FORMS.sub(" ", words).split())


def _per_title(rows: list[Row], matches: dict[str, int]) -> list[TitleStats]:
    """Each ad counts for one title. "Senior Data Analyst" is closer than "Data Analyst"."""
    groups: dict[str, list[Row]] = {title: [] for title in matches}
    for row in rows:
        matching = [title for title in matches if title_matches(title, row["title"])]
        if matching:
            groups[max(matching, key=lambda title: len(title.split()))].append(row)
    return [
        TitleStats(
            title=title,
            matches=matches[title],
            ads=len(group),
            pay=count_pay(group),
            skills=count_skills(group),
        )
        for title, group in groups.items()
    ]


def _share(part: int, whole: int) -> float:
    return round(part / whole, 4) if whole else 0.0


def best_title(titles: list[TitleStats]) -> TitleStats:
    """The requested title, which comes first, unless employers hardly use it.

    Another title can have more ads because it is a different job. The model is asked to
    leave those out but does not always do so, and a wrong title would spoil the brief.
    """
    requested = titles[0]
    if requested["matches"] >= MIN_ADS_FOR_TITLE:
        return requested
    return max(titles, key=lambda title: title["matches"])
