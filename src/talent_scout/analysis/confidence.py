"""How far a figure can be trusted, from the number of ads behind it."""

from talent_scout.state import Confidence

# A share seen in 100 ads is off by at most about 10 points either way, in 30 ads by at
# most about 18 (95% margin of error, worst case). Below that a figure is only a hint.
HIGH_FROM = 100
MEDIUM_FROM = 30

_LEVELS: list[Confidence] = ["Low", "Medium", "High"]


def rate(ads: int, doubts: list[str]) -> Confidence:
    """The tag for a figure. Each known problem with the ads costs one level."""
    by_size = 2 if ads >= HIGH_FROM else 1 if ads >= MEDIUM_FROM else 0
    return _LEVELS[max(0, by_size - len(doubts))]
