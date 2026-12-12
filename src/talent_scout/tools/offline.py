"""Made-up postings, so the whole agent can run without Adzuna keys.

For development, tests and demos only, and a brief built from them says so. They copy
the shape and the mess of real results: hourly and monthly pay, salaries guessed by the
job board, missing pay, reposts under a new id, several spellings of the same skill.
"""

import random
import re
from datetime import date, timedelta

from talent_scout.config import COUNTRIES
from talent_scout.state import Posting
from talent_scout.tools.adzuna import PAGE_SIZE, JobQuery, SearchResult

COMMON_ROLES = re.compile(r"analyst|engineer|developer|nurse|manager|designer|accountant|sales")

SKILLS = {
    "data|analyst": "SQL, Python, Excel, Power BI, PowerBI, Tableau, Postgres, PostgreSQL, "
    "statistics, pandas, Looker, A/B testing, ETL, Google Analytics, dbt, Snowflake",
    "software|developer|stack": "Python, Java, JavaScript, TypeScript, React, ReactJS, Node.js, "
    "NodeJS, AWS, Docker, Kubernetes, k8s, SQL, PostgreSQL, Postgres, CI/CD, REST APIs",
    "civil|structural": "AutoCAD, Civil 3D, structural analysis, STAAD Pro, Revit, OSHA, "
    "project management, site supervision, PE license, drainage design, MS Project",
    "nurse": "RN license, BLS, ACLS, patient care, EMR, medication administration, ICU, triage",
    "": "Excel, MS Office, project management, stakeholder management, reporting, CRM, Salesforce",
}
# Fictional on purpose: these must never be mistaken for real employers' ads.
COMPANIES = (
    "Acme, Globex, Initech, Hooli, Contoso, Fabrikam, Northwind, Umbrella, Vandelay, Soylent, "
    "Wonka, Tyrell, Cyberdyne, Aperture, Massive Dynamic, Stark Industries, Wayne Enterprises"
).split(", ")

ANNUAL_PAY = {"INR": (400_000, 2_500_000), "USD": (55_000, 160_000), "GBP": (30_000, 85_000)}
SYMBOLS = {"INR": "₹", "USD": "$", "GBP": "£", "EUR": "€"}


class OfflineJobs:
    """A fake jobs API. The same search always returns the same postings."""

    name = "offline"

    def search(self, query: JobQuery) -> SearchResult:
        last_30_days = 230 if COMMON_ROLES.search(query.title.lower()) else 6
        if not query.where:
            last_30_days *= 3
        total = last_30_days if query.max_days_old <= 30 else last_30_days * 3 // 2

        start = (query.page - 1) * PAGE_SIZE
        numbers = range(start, min(start + PAGE_SIZE, total))
        return SearchResult(total, [_ad(query, n, n >= last_30_days) for n in numbers])


def _ad(query: JobQuery, number: int, is_older: bool) -> Posting:
    key = f"{query.country} {query.title} {query.where}".lower()
    # About one ad in twenty repeats the one before it under a new id.
    is_repost = number > 0 and random.Random(f"{key} repost {number}").random() < 0.05
    rng = random.Random(f"{key} {number - is_repost}")

    level = rng.choice(["", "", "", "Senior ", "Junior ", "Lead "])
    title = level + query.title
    company = rng.choice(COMPANIES)
    city = query.where or rng.choice(["Capital City", "Northport", "Eastville"])
    pool = next(s for words, s in SKILLS.items() if re.search(words, query.title.lower()))
    skills = rng.sample(pool.split(", "), k=rng.randint(3, 6))
    currency = COUNTRIES[query.country].currency
    pay, pay_text = _pay(rng, currency)
    age = rng.randint(31, query.max_days_old) if is_older else rng.randint(0, 30)

    return Posting(
        id=f"offline {key} {number}".replace(" ", "-"),
        title=title,
        company=company,
        location=city,
        created=(date.today() - timedelta(days=age)).isoformat(),
        description=f"{company} is hiring a {title} in {city}. You will work with "
        f"{', '.join(skills)}. {rng.randint(1, 8)}+ years of experience.{pay_text}",
        url="",
        currency=currency,
        **pay,
    )


def _pay(rng: random.Random, currency: str) -> tuple[dict, str]:
    low, high = ANNUAL_PAY.get(currency, (35_000, 90_000))
    yearly = round(rng.uniform(low, high), -3)
    symbol = SYMBOLS.get(currency, currency + " ")
    kind = rng.random()

    if kind < 0.40:
        return _salary(yearly, round(yearly * 1.2, -3)), ""
    if kind < 0.50:
        monthly = round(yearly / 12, -2)
        return _salary(monthly, monthly), f" Pay: {symbol}{monthly:,.0f} per month."
    if kind < 0.60:
        hourly = round(yearly / 2080)
        # Half of these arrive already turned into a yearly figure, as real ads can.
        factor = rng.choice([1, 2080])
        return _salary(hourly * factor, hourly * factor), f" Pay: {symbol}{hourly} per hour."
    if kind < 0.70:
        return _salary(yearly, yearly, predicted=True), ""
    return _salary(None, None), ""


def _salary(low: float | None, high: float | None, predicted: bool = False) -> dict:
    return {"salary_min": low, "salary_max": high, "salary_is_predicted": predicted}
