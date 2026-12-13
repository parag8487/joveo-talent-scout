"""Runtime settings, read once from the environment and `.env`."""

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from dotenv import dotenv_values, find_dotenv


class Country(NamedTuple):
    name: str
    currency: str


# Every country the Adzuna API serves, with the currency its salaries are quoted in.
COUNTRIES: dict[str, Country] = {
    "at": Country("Austria", "EUR"),
    "au": Country("Australia", "AUD"),
    "be": Country("Belgium", "EUR"),
    "br": Country("Brazil", "BRL"),
    "ca": Country("Canada", "CAD"),
    "ch": Country("Switzerland", "CHF"),
    "de": Country("Germany", "EUR"),
    "es": Country("Spain", "EUR"),
    "fr": Country("France", "EUR"),
    "gb": Country("United Kingdom", "GBP"),
    "in": Country("India", "INR"),
    "it": Country("Italy", "EUR"),
    "mx": Country("Mexico", "MXN"),
    "nl": Country("Netherlands", "EUR"),
    "nz": Country("New Zealand", "NZD"),
    "pl": Country("Poland", "PLN"),
    "sg": Country("Singapore", "SGD"),
    "us": Country("United States", "USD"),
    "za": Country("South Africa", "ZAR"),
}

# The names LangChain looks for each provider's key under.
PROVIDER_KEYS: dict[str, tuple[str, ...]] = {
    "anthropic": ("ANTHROPIC_API_KEY",),
    "google_genai": ("GOOGLE_API_KEY", "GEMINI_API_KEY"),
    "openai": ("OPENAI_API_KEY",),
}


@dataclass(frozen=True)
class Settings:
    llm_model: str = "anthropic:claude-opus-5-5"
    llm_fallback_model: str | None = None
    llm_effort: str | None = None

    adzuna_app_id: str | None = None
    adzuna_app_key: str | None = None
    jobs_source: str = "auto"  # auto, adzuna or offline
    default_country: str = "us"

    max_clarify_rounds: int = 2
    max_runs_per_hour: int | None = None  # web page only; None means no limit

    search_radius_km: int = 30  # Adzuna's own default is 5, too small for a metro area
    window_days: int = 30
    target_postings: int = 150
    min_postings: int = 30  # with fewer, broaden the search
    max_broaden: int = 2
    max_postings: int = 400
    max_pages_per_attempt: int = 8  # keeps a whole run within a few dozen API requests

    def __post_init__(self) -> None:
        if self.default_country not in COUNTRIES:
            raise ValueError(
                f"DEFAULT_COUNTRY is '{self.default_country}' but must be one of: "
                + ", ".join(COUNTRIES)
            )

    @property
    def use_offline_jobs(self) -> bool:
        if self.jobs_source == "auto":
            return not (self.adzuna_app_id and self.adzuna_app_key)
        return self.jobs_source == "offline"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    load_env(find_dotenv(usecwd=True))
    return settings_from_env()


def load_env(path: str | Path) -> None:
    """Load `.env`, letting its filled-in values win over the machine's environment.

    python-dotenv does the opposite by default. Then a machine-wide setting meant for
    another tool, such as ANTHROPIC_BASE_URL, silently redirects every model call.
    Blank lines are skipped so a copied .env.example cannot erase a key that is set.
    """
    for name, value in dotenv_values(path).items():
        if value and value.strip():
            os.environ[name] = value.strip()


def settings_from_env() -> Settings:
    return Settings(
        llm_model=_env("LLM_MODEL") or Settings.llm_model,
        llm_fallback_model=_env("LLM_FALLBACK_MODEL"),
        llm_effort=_env("LLM_EFFORT"),
        adzuna_app_id=_env("ADZUNA_APP_ID"),
        adzuna_app_key=_env("ADZUNA_APP_KEY"),
        jobs_source=(_env("JOBS_SOURCE") or "auto").lower(),
        default_country=(_env("DEFAULT_COUNTRY") or "us").lower(),
        max_runs_per_hour=int(_env("MAX_RUNS_PER_HOUR") or 0) or None,
        search_radius_km=int(_env("SEARCH_RADIUS_KM") or Settings.search_radius_km),
        target_postings=int(_env("TARGET_POSTINGS") or Settings.target_postings),
    )


def missing_llm_key(model_id: str) -> str | None:
    """The key variable this model needs, if none of the names it can have is set."""
    names = PROVIDER_KEYS.get(model_id.split(":", 1)[0], ())
    return names[0] if names and not any(_env(name) for name in names) else None


def _env(name: str) -> str | None:
    return os.getenv(name, "").strip() or None
