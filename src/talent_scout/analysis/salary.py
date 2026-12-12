"""Pay: turn what each ad says into one yearly figure in one currency.

Adzuna sends numbers without saying whether they are hourly or yearly. We use the period
written in the ad if it belongs to that same number, and otherwise judge by its size.
"""

import re
import statistics
from typing import NamedTuple

from talent_scout.analysis.currency import convert
from talent_scout.state import Pay, PaySummary, Period, Posting

PER_YEAR: dict[Period, int] = {"hour": 2080, "day": 260, "week": 52, "month": 12, "year": 1}

# With fewer salaries than this, quartiles say more about chance than about the market.
MIN_FOR_RANGE = 5


class Scale(NamedTuple):
    """How large pay is in one currency. A number below `hour` is read as hourly, and so on.

    Yearly pay outside `lowest` to `highest` is treated as a mistake in the ad.
    """

    hour: float
    day: float
    month: float
    lowest: float
    highest: float


# Each limit sits in the gap between, say, high daily pay and low monthly pay. India's is
# the tightest: 150,000 a month is rare in job ads, and so is 150,000 a year.
SCALES = {
    "AUD": Scale(250, 2_000, 18_000, 10_000, 2_000_000),
    "BRL": Scale(150, 1_200, 30_000, 9_000, 5_000_000),
    "CAD": Scale(200, 1_500, 15_000, 10_000, 1_500_000),
    "CHF": Scale(250, 2_000, 25_000, 15_000, 1_500_000),
    "EUR": Scale(150, 1_000, 10_000, 5_000, 1_000_000),
    "GBP": Scale(150, 1_200, 8_000, 5_000, 1_000_000),
    "INR": Scale(1_000, 5_000, 150_000, 60_000, 50_000_000),
    "MXN": Scale(300, 3_000, 120_000, 40_000, 15_000_000),
    "NZD": Scale(250, 2_000, 18_000, 10_000, 2_000_000),
    "PLN": Scale(200, 2_000, 40_000, 20_000, 4_000_000),
    "SGD": Scale(150, 1_200, 20_000, 8_000, 1_500_000),
    "USD": Scale(200, 1_500, 15_000, 7_500, 1_500_000),
    "ZAR": Scale(500, 3_500, 100_000, 25_000, 15_000_000),
}

_UNITS = {"k": 1_000, "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "lacs": 100_000}
_PERIODS: dict[str, Period] = {
    "hour": "hour", "hr": "hour", "day": "day", "week": "week", "wk": "week",
    "month": "month", "mo": "month", "year": "year", "yr": "year", "annum": "year",
}  # fmt: skip
_SIGN = r"(?:[$£€₹]|\brs\.?|\b[a-z]{3}\b)?\s*"
_AMOUNT = rf"(\d[\d,]*(?:\.\d+)?)\s*({'|'.join(sorted(_UNITS, key=len, reverse=True))})?"
# "£20 - £25 per hour", "5-10 Lacs/annum" and "5 - 10 LPA" (lakhs per annum)
_STATED_PAY = re.compile(
    rf"{_AMOUNT}(?:\s*(?:-|–|to)\s*{_SIGN}{_AMOUNT})?"
    rf"\s*(?:(lpa)\b|(?:per|an?|/)\s*({'|'.join(_PERIODS)})\b)",
    re.I,
)


def read_pay(ad: Posting, report_currency: str) -> Pay:
    """The ad's yearly pay in `report_currency`, or the reason there is none."""
    amounts = sorted(v for v in (ad["salary_min"], ad["salary_max"]) if v and v > 0)
    pay = Pay(
        status="missing",
        low=amounts[0] if amounts else None,
        high=amounts[-1] if amounts else None,
        currency=ad["currency"],
        period=None,
        read_from=None,
        annual=None,
    )
    if not amounts:
        return pay
    if ad["salary_is_predicted"]:
        return pay | {"status": "predicted"}

    low, high = amounts[0], amounts[-1]
    middle = (low + high) / 2
    scale = SCALES[ad["currency"]]
    stated = _stated_period(ad["description"], middle)
    period = stated or _period_by_size(middle, scale)
    yearly = middle * PER_YEAR[period]
    pay |= {"period": period, "read_from": "text" if stated else "size"}

    # A range like 20 to 60,000 mixes two periods, so neither end can be trusted.
    if high > 5 * low or not scale.lowest <= yearly <= scale.highest:
        return pay | {"status": "implausible"}
    return pay | {
        "status": "usable",
        "annual": round(convert(yearly, ad["currency"], report_currency)),
    }


def summarise_pay(pays: list[Pay]) -> PaySummary:
    """Median and middle half of the usable pay, and how many ads had none."""
    annual = sorted(p["annual"] for p in pays if p["annual"] is not None)
    statuses = [p["status"] for p in pays]
    p25 = p75 = None
    if len(annual) >= MIN_FOR_RANGE:
        p25, _, p75 = statistics.quantiles(annual, n=4, method="inclusive")
    return PaySummary(
        median=statistics.median(annual) if annual else None,
        p25=p25,
        p75=p75,
        usable=len(annual),
        offers=len(annual),
        missing=statuses.count("missing"),
        predicted=statuses.count("predicted"),
        implausible=statuses.count("implausible"),
    )


def _stated_period(text: str, amount: float) -> Period | None:
    """The period the ad's text gives for this amount.

    The amount has to match, give or take 10%. Otherwise "£20 per hour" would be applied
    to a figure that Adzuna has already turned into 41,600 a year.
    """
    for low, unit, high, high_unit, lpa, period in _STATED_PAY.findall(text):
        # In "5 - 10 lakh" the unit after the second number counts for both.
        size = 100_000 if lpa else _UNITS.get((high_unit or unit).lower(), 1)
        low_value = float(low.replace(",", "")) * size
        high_value = float(high.replace(",", "")) * size if high else low_value
        if low_value * 0.9 <= amount <= high_value * 1.1:
            return "year" if lpa else _PERIODS[period.lower()]
    return None


def _period_by_size(amount: float, scale: Scale) -> Period:
    if amount < scale.hour:
        return "hour"
    if amount < scale.day:
        return "day"
    return "month" if amount < scale.month else "year"
