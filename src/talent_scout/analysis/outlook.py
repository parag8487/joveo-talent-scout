"""How hard the role will be to fill, judged by a fixed rule and not by the model.

Ads show how much competition there is for candidates. They do not show how many
candidates there are, so this is one side of the picture and the brief says so.
"""

from talent_scout.state import Outlook

THIN_MARKET = 30  # the same count that makes the search broaden
CROWDED_MARKET = 200  # open ads for the same title, about 7 new ones a day
SENIOR_HEAVY = 0.5


def decide_outlook(
    ads_as_asked: int, matches: int, senior_share: float, *, api_failed: bool
) -> Outlook:
    """`ads_as_asked` and `matches` are from the search as requested, before broadening."""
    if ads_as_asked < THIN_MARKET:
        if api_failed:
            return Outlook(
                label="Unknown", reason="The job search failed, so there is too little to judge by."
            )
        if not ads_as_asked:
            return Outlook(
                label="Hard to fill",
                reason="No ads match the request as asked, so either employers here rarely hire "
                "for this or they use another title.",
            )
        return Outlook(
            label="Hard to fill",
            reason=f"Only {ads_as_asked} relevant ads match the request as asked, which points to "
            "a small and specialised market.",
        )

    crowded, senior = matches >= CROWDED_MARKET, senior_share >= SENIOR_HEAVY
    competition = f"{matches} open ads compete for the same title"
    asks = "ask for senior or lead level"
    seniority = f"{senior_share:.0%} of the ads {asks}"
    if crowded and senior:
        return Outlook(label="Hard to fill", reason=f"{competition} and {seniority}.")
    if crowded or senior:
        reason = competition if crowded else seniority
        return Outlook(label="Competitive", reason=f"{reason}.")
    few = f"only {seniority}" if round(senior_share, 2) else f"none of the ads {asks}"
    return Outlook(
        label="Favourable", reason=f"{matches} open ads is moderate competition, and {few}."
    )
