"""Facts: the computed figures as sentences, each with its confidence tag."""

from talent_scout.analysis.confidence import rate
from talent_scout.state import Fact, Metrics, PaySummary, Row, SkillCount

FEW_STATE_PAY = 0.2
# A skill in one or two ads may be one employer's own tool.
MIN_ADS_PER_SKILL = 3


def build_facts(
    metrics: Metrics,
    *,
    rows: list[Row],
    place: str,
    currency: str,
    broadened: bool,
    window_days: int,
) -> list[Fact]:
    ads = metrics["ads"]
    if not ads:
        return []
    wider = ["the search was made wider than the request"] if broadened else []

    employers, main = metrics["employers"], metrics["titles"][0]
    facts = [
        _fact(
            "demand",
            f'{main["matches"]} open ads match "{main["title"]}" ({place}). Over all '
            f"searched titles, {ads} relevant ads were analysed. The {ads} analysed ads come from "
            f"{employers['named']} named employers.",
            ads,
            wider,
        )
    ]
    recency = metrics["recency"]
    if recency["dated"]:
        share = recency["last_7_days"] / recency["dated"]
        text = (
            f"{recency['last_7_days']} of {recency['dated']} ads ({share:.0%}) were posted in the "
            f"last 7 days, and the typical ad is {recency['median_days']} days old. The search "
            f"covered the last {window_days} days."
        )
        facts.append(_fact("recency", text, recency["dated"], wider))

    if employers["top"]:
        named_ads = ads - employers["ads_without_name"]
        several = [f"{top['name']} ({top['ads']})" for top in employers["top"] if top["ads"] > 1]
        text = f"None of the {employers['named']} named employers has more than one ad."
        if several:
            text = f"Employers with the most of the {named_ads} ads: {', '.join(several)}."
        if several and employers["named"] > 5:
            text += f" The five largest employers have {employers['top5_share']:.0%} of them."
        facts.append(_fact("employers", text, named_ads, wider))

    pay = metrics["pay"]
    if pay["usable"]:
        share = pay["usable"] / ads
        rarely = ["few ads state pay, and those may not be typical"]
        hidden = "; most do not" if share < 0.5 else ""
        text = f"{pay['usable']} of {ads} ads ({share:.0%}) state usable pay{hidden}. "
        if pay["offers"] < pay["usable"]:
            text += f"They hold {pay['offers']} different salaries, as repeats by one employer "
            text += "count once. "
        text += describe_pay(pay, currency)
        doubts = wider + (rarely if share < FEW_STATE_PAY else [])
        fact = _fact("pay", text, pay["usable"], doubts)
        facts.append(fact | {"confidence": rate(pay["offers"], doubts)})

    if skills := common_skills(metrics["skills"]):
        doubts = list(wider)
        if sum(row["cut_off"] for row in rows) > ads / 2:
            doubts.append("most ad texts are cut off before all skills are named")
        if sum(row["read_by"] == "rules" for row in rows) > ads / 10:
            doubts.append("some ads were read without the model")
        named = ", ".join(f"{s['name']} ({s['share']:.0%})" for s in skills[:6])
        with_skills = metrics["ads_with_skills"]
        text = f"{with_skills} of {ads} ads name a skill in the text we can see. Of those: {named}."
        facts.append(_fact("skills", text, with_skills, doubts))

    mid, entry, unstated = (metrics["levels"].get(k, 0) / ads for k in ("mid", "entry", "unstated"))
    facts.append(
        _fact(
            "seniority",
            f"{metrics['senior_share']:.0%} of ads ask for senior or lead level, {mid:.0%} for mid "
            f"level and {entry:.0%} for entry level. {unstated:.0%} do not say.",
            ads,
            wider,
        )
    )
    if len(metrics["titles"]) > 1:
        used = ", ".join(f'"{t["title"]}" in {t["matches"]}' for t in metrics["titles"])
        open_ads = sum(t["matches"] for t in metrics["titles"])
        facts.append(_fact("titles", f"Open ads by words in the title: {used}.", open_ads, []))
    return facts


def common_skills(skills: list[SkillCount]) -> list[SkillCount]:
    return [skill for skill in skills if skill["ads"] >= MIN_ADS_PER_SKILL]


def describe_pay(pay: PaySummary, currency: str) -> str:
    text = f"The median is {money(pay['median'], currency)} a year"
    if pay["p25"] is None:
        return f"{text}. That is too few salaries for a range."
    low, high = money(pay["p25"], currency), money(pay["p75"], currency)
    return f"{text}, and the middle half is between {low} and {high}."


def money(amount: float, currency: str) -> str:
    """Three significant digits. More would suggest a precision that job ads do not have."""
    return f"{currency} {round_pay(amount):,}"


def round_pay(amount: float) -> int:
    return int(float(f"{amount:.3g}"))


def _fact(id_: str, text: str, ads: int, doubts: list[str]) -> Fact:
    return Fact(id=id_, text=text, ads=ads, confidence=rate(ads, doubts), doubts=doubts)
