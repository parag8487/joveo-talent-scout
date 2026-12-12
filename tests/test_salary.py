import pytest

from talent_scout.analysis.currency import convert
from talent_scout.analysis.salary import read_pay, summarise_pay


def ad(low, high=None, currency="GBP", text="", predicted=False):
    return {
        "salary_min": low,
        "salary_max": high if high is not None else low,
        "salary_is_predicted": predicted,
        "currency": currency,
        "description": text,
    }


@pytest.mark.parametrize(
    "low, high, currency, period, annual",
    [
        (20, 20, "GBP", "hour", 41_600),
        (400, 400, "GBP", "day", 104_000),
        (3_000, 3_000, "GBP", "month", 36_000),
        (30_000, 40_000, "GBP", "year", 35_000),
        (50_000, 50_000, "INR", "month", 600_000),
        (240_000, 240_000, "INR", "year", 240_000),
    ],
)
def test_the_period_is_judged_by_size_when_the_ad_does_not_say(low, high, currency, period, annual):
    pay = read_pay(ad(low, high, currency), currency)

    assert (pay["status"], pay["period"], pay["read_from"]) == ("usable", period, "size")
    assert pay["annual"] == annual


def test_the_period_in_the_text_wins_over_size():
    pay = read_pay(ad(1_000, text="Pay: £1,000 per week."), "GBP")

    assert (pay["period"], pay["read_from"], pay["annual"]) == ("week", "text", 52_000)


def test_a_figure_that_is_already_yearly_is_not_multiplied_again():
    pay = read_pay(ad(41_600, text="Pay: £20 per hour."), "GBP")

    assert (pay["period"], pay["annual"]) == ("year", 41_600)


@pytest.mark.parametrize(
    "low, high, text",
    [
        (500_000, 1_000_000, "5 - 10 LPA"),
        (500_000, 1_000_000, "Salary 5 - 10 Lacs/Annum"),
        (500_000, 1_000_000, "₹5,00,000 to ₹10,00,000 per annum"),
        (500_000, 1_000_000, "INR 500k-1000k a year"),
    ],
)
def test_reads_the_ways_indian_ads_write_yearly_pay(low, high, text):
    pay = read_pay(ad(low, high, "INR", text), "INR")

    assert (pay["period"], pay["read_from"], pay["annual"]) == ("year", "text", 750_000)


def test_a_bonus_or_working_hours_are_not_the_pay():
    text = "40 hours per week. £500 per month car allowance."

    assert read_pay(ad(35_000, text=text), "GBP")["period"] == "year"


@pytest.mark.parametrize(
    "posting, status",
    [
        (ad(None), "missing"),
        (ad(0, 0), "missing"),
        (ad(50_000, predicted=True), "predicted"),
        (ad(1), "implausible"),
        (ad(90_000_000), "implausible"),
        (ad(20, 60_000), "implausible"),
    ],
)
def test_pay_we_cannot_trust_is_set_aside_with_the_reason(posting, status):
    pay = read_pay(posting, "GBP")

    assert pay["status"] == status
    assert pay["annual"] is None


def test_one_sided_and_reversed_ranges():
    assert read_pay(ad(0, 40_000), "GBP")["annual"] == 40_000
    assert read_pay(ad(40_000, 30_000), "GBP")["annual"] == 35_000


def test_pay_is_converted_to_the_report_currency():
    assert read_pay(ad(50_000), "GBP")["annual"] == 50_000
    assert read_pay(ad(50_000), "USD")["annual"] == pytest.approx(64_786, abs=1)
    assert convert(100, "USD", "USD") == 100


def test_summary_counts_every_ad_once():
    ads = [ad(v) for v in (30_000, 35_000, 40_000, 45_000, 50_000, None, 1)]
    pays = [read_pay(a, "GBP") for a in [*ads, ad(60_000, predicted=True)]]

    summary = summarise_pay(pays)

    assert (summary["median"], summary["p25"], summary["p75"]) == (40_000, 35_000, 45_000)
    assert (summary["usable"], summary["missing"]) == (5, 1)
    assert (summary["predicted"], summary["implausible"]) == (1, 1)


def test_no_range_from_a_handful_of_salaries():
    summary = summarise_pay([read_pay(ad(v), "GBP") for v in (30_000, 50_000)])

    assert summary["median"] == 40_000
    assert summary["p25"] is None and summary["p75"] is None
    assert summarise_pay([])["median"] is None
