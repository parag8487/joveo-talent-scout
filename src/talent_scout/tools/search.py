"""Job search as a LangChain tool the model can call."""

from langchain_core.tools import BaseTool, tool

from talent_scout.config import COUNTRIES, Settings
from talent_scout.state import Posting, Search
from talent_scout.tools.adzuna import PAGE_SIZE, AdzunaClient, JobQuery, JobsAPIError, JobsSource
from talent_scout.tools.offline import OfflineJobs


def make_jobs_source(settings: Settings) -> JobsSource:
    if settings.use_offline_jobs:
        return OfflineJobs()
    return AdzunaClient(settings.adzuna_app_id or "", settings.adzuna_app_key or "")


def make_search_tool(source: JobsSource) -> BaseTool:
    """Build `search_jobs` around a jobs source.

    The tool answers with one line of text, which is all a model needs to read, and
    hands the postings over as an artifact, which only our code sees. Otherwise a few
    hundred ads would go through the model's context for nothing.
    """

    @tool(response_format="content_and_artifact")
    def search_jobs(
        title: str,
        country: str,
        location: str = "",
        pages: int = 1,
        max_days_old: int = 30,
        radius_km: int | None = None,
        keywords: str = "",
    ) -> tuple[str, dict]:
        """Search live job ads whose title contains the given job title.

        Args:
            title: One job title, such as "Data Analyst". Make one call per title.
            country: Two-letter country code, such as "in", "us" or "gb".
            location: City or region, such as "Bangalore" or "Texas". Empty for the whole country.
            pages: How many pages of 50 ads to fetch. More pages suit common titles.
            max_days_old: Ignore ads older than this many days.
            radius_km: How far around the location to look.
            keywords: Words that must appear somewhere in the ad, such as "remote".
        """
        search = Search(
            title=title,
            country=country,
            where=location,
            radius_km=radius_km,
            keywords=keywords,
            window_days=max_days_old,
            matches=0,
            rows=0,
            error=None,
        )
        postings: list[Posting] = []
        try:
            if country not in COUNTRIES:
                raise JobsAPIError(f"Adzuna has no data for '{country}'")
            for page in range(1, pages + 1):
                result = source.search(
                    JobQuery(
                        country=country,
                        title=title,
                        where=location,
                        radius_km=radius_km,
                        keywords=keywords,
                        max_days_old=max_days_old,
                        page=page,
                    )
                )
                search["matches"] = result.total
                postings += result.postings
                if len(result.postings) < PAGE_SIZE:
                    break
        except JobsAPIError as exc:
            # Keep what earlier pages returned and let the caller decide what to do.
            search["error"] = str(exc)

        search["rows"] = len(postings)
        place = f"{location} ({country.upper()})" if location else country.upper()
        summary = f"'{title}' in {place}: {search['matches']} ads match, fetched {len(postings)}."
        if search["error"]:
            summary += f" Error: {search['error']}"
        return summary, {"search": search, "postings": postings}

    return search_jobs
