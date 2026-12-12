"""Client for the Adzuna job search API.

Only the raw search endpoint is used. Adzuna also sells ready-made answers (salary
histograms, top companies, history). Those are never called: every market figure in a
brief is worked out from individual ads by our own code.
"""

import html
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import parse_qsl, urlencode, urlsplit

import httpx

from talent_scout.config import COUNTRIES
from talent_scout.state import Posting

log = logging.getLogger(__name__)
# httpx logs the full URL of every request at INFO, and ours carry the API key.
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://api.adzuna.com/v1/api/jobs"
PAGE_SIZE = 50  # the most Adzuna returns per page
TIMEOUT_S = 15

RETRYABLE = {429, 500, 502, 503, 504}
RETRY_WAITS = (1, 2, 4, 8)
# Adzuna counts requests per minute, so a short wait after a 429 only earns another one.
RATE_LIMIT_WAITS = (5, 15, 30, 30)


class JobsAPIError(RuntimeError):
    """The jobs API failed in a way the run should report, not crash on."""


@dataclass(frozen=True)
class JobQuery:
    country: str
    title: str
    where: str = ""  # "" searches the whole country
    radius_km: int | None = None
    keywords: str = ""  # words that must appear somewhere in the ad, such as "remote"
    max_days_old: int = 30
    page: int = 1


@dataclass
class SearchResult:
    total: int  # ads that match, which can be far more than the page returned
    postings: list[Posting]


class JobsSource(Protocol):
    name: str

    def search(self, query: JobQuery) -> SearchResult: ...


class AdzunaClient:
    name = "adzuna"

    def __init__(
        self,
        app_id: str,
        app_key: str,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._auth = {"app_id": app_id, "app_key": app_key}
        self._http = httpx.Client(timeout=TIMEOUT_S, transport=transport)
        self._sleep = sleep

    def search(self, query: JobQuery) -> SearchResult:
        params: dict[str, str | int] = {
            **self._auth,
            # Not `what`: that also matches ads which only mention the title in their
            # text, which wastes requests and inflates the match count.
            "title_only": query.title,
            "max_days_old": query.max_days_old,
            "results_per_page": PAGE_SIZE,
            # Never `date`: a sample of only the newest ads would look like a hiring rush.
            "sort_by": "relevance",
            "content-type": "application/json",
        }
        if query.keywords:
            params["what_and"] = query.keywords
        if query.where:
            params["where"] = query.where
            if query.radius_km:
                params["distance"] = query.radius_km

        data = self._get(f"{BASE_URL}/{query.country}/search/{query.page}", params)
        currency = COUNTRIES[query.country].currency
        return SearchResult(
            total=int(data.get("count") or 0),
            postings=[_to_posting(ad, currency) for ad in data.get("results") or []],
        )

    def _get(self, url: str, params: dict[str, str | int]) -> dict:
        """One page as JSON, retrying timeouts, rate limits and server errors."""
        attempts = len(RETRY_WAITS) + 1
        for attempt in range(attempts):
            response = None
            try:
                response = self._http.get(url, params=params)
                problem = f"HTTP {response.status_code}"
            except httpx.TimeoutException:
                problem = "timed out"
            except httpx.HTTPError as exc:
                problem = f"network error ({type(exc).__name__})"

            if response is not None:
                if response.status_code == 200:
                    return _json(response)
                if response.status_code in (401, 403):
                    raise JobsAPIError(
                        "Adzuna refused the request: check ADZUNA_APP_ID and ADZUNA_APP_KEY, "
                        "and whether the account's daily limit is used up"
                    )
                if response.status_code not in RETRYABLE:
                    raise JobsAPIError(f"Adzuna returned {problem}")

            if attempt < len(RETRY_WAITS):
                wait = _wait_before_retry(attempt, response)
                log.warning("Adzuna: %s, trying again in %g s", problem, wait)
                self._sleep(wait)

        raise JobsAPIError(f"Adzuna failed {attempts} times: {problem}")


def _wait_before_retry(attempt: int, response: httpx.Response | None) -> float:
    if response is None or response.status_code != 429:
        return RETRY_WAITS[attempt]
    try:
        # Capped so that a wrong header cannot stall the run.
        return min(float(response.headers["Retry-After"]), 30)
    except (KeyError, ValueError):
        return RATE_LIMIT_WAITS[attempt]


def _json(response: httpx.Response) -> dict:
    try:
        return response.json()
    except ValueError as exc:
        raise JobsAPIError("Adzuna's answer was not JSON") from exc


def _to_posting(ad: dict, currency: str) -> Posting:
    return Posting(
        id=str(ad.get("id") or ""),
        title=_text(ad.get("title")),
        company=_text((ad.get("company") or {}).get("display_name")),
        location=_text((ad.get("location") or {}).get("display_name")),
        created=(ad.get("created") or "")[:10],
        description=_text(ad.get("description")),
        url=_shareable(ad.get("redirect_url") or ""),
        salary_min=_number(ad.get("salary_min")),
        salary_max=_number(ad.get("salary_max")),
        # "1" means Adzuna's own model guessed the salary, so it is not employer data.
        salary_is_predicted=str(ad.get("salary_is_predicted")) == "1",
        currency=currency,
    )


def _text(value: str | None) -> str:
    """Plain text. Adzuna can wrap matched words in <strong> tags."""
    return html.unescape(re.sub(r"<[^>]+>", "", value or "")).strip()


def _shareable(url: str) -> str:
    """The ad's link without `utm_source`, which carries our app id."""
    parts = urlsplit(url)
    kept = [(k, v) for k, v in parse_qsl(parts.query) if k != "utm_source"]
    return parts._replace(query=urlencode(kept)).geturl()


def _number(value: object) -> float | None:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
