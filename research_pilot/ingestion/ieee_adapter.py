"""
IEEE Xplore adapter — gold standard for peer-reviewed CS publications.

WHY IEEE XPLORE:
IEEE S&P, TDSC, TIFS, and Transactions on Computers are the target venues
for this project. If a paper exists on IEEE Xplore, it's peer-reviewed and
citable. Critical for validating that a gap is truly unpublished.

API KEY:
A free IEEE Xplore API key is available at developer.ieee.org.
Without a key, this adapter is disabled.
Set the IEEE_API_KEY environment variable to enable it.

RATE LIMIT: 200 requests/day on the free tier. We stay well under this.
"""

import aiohttp

from ..models.paper import Domain, Paper
from .base import SourceAdapter


class IEEEXploreAdapter(SourceAdapter):
    """Adapter for the IEEE Xplore Digital Library API."""

    name = "ieee_xplore"
    rate_limit = 1.0   # Conservative — free tier has daily limits
    requires_api_key = True

    BASE_URL = "https://ieeexploreapi.ieee.org/api/v1/search/articles"

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key

    async def search(
        self,
        query: str,
        max_results: int = 25,
        year_from: int | None = None,
    ) -> list[Paper]:
        """
        Search IEEE Xplore for articles matching the query.
        Returns empty list if no API key is set.
        """
        if not self._api_key:
            return []

        params: dict = {
            "apikey": self._api_key,
            "querytext": query,
            "max_records": min(max_results, 200),
            "start_record": 1,
            "sort_order": "desc",
            "sort_field": "article_number",
        }
        if year_from:
            params["start_year"] = year_from

        await self._rate_limit_wait()

        async with aiohttp.ClientSession() as session:
            async with session.get(self.BASE_URL, params=params) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()

        papers = []
        for item in data.get("articles", [])[:max_results]:
            paper = self._to_paper(item)
            if paper:
                papers.append(paper)
        return papers

    async def get_paper(self, paper_id: str) -> Paper | None:
        """Fetch a single IEEE article by article number."""
        if not self._api_key:
            return None

        await self._rate_limit_wait()

        params = {
            "apikey": self._api_key,
            "article_number": paper_id,
        }

        async with aiohttp.ClientSession() as session:
            async with session.get(self.BASE_URL, params=params) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()

        articles = data.get("articles", [])
        if not articles:
            return None
        return self._to_paper(articles[0])

    async def get_citations(self, paper_id: str) -> list[Paper]:
        """IEEE Xplore API does not expose citation data — return empty list."""
        return []

    def _to_paper(self, item: dict) -> Paper | None:
        """Convert an IEEE Xplore API article object to a universal Paper."""
        title = item.get("title", "").strip()
        if not title:
            return None

        authors_raw = item.get("authors", {}).get("authors", [])
        authors = [a.get("full_name", "") for a in authors_raw if a.get("full_name")]

        pub_type = item.get("content_type", "").lower()
        if "conference" in pub_type:
            venue_type = "conference"
        elif "journal" in pub_type or "transactions" in pub_type:
            venue_type = "journal"
        else:
            venue_type = "conference"  # IEEE default

        venue = item.get("publication_title", "")
        doi = item.get("doi", "")
        year_str = item.get("publication_year", "0")
        year = int(year_str) if str(year_str).isdigit() else 0

        return Paper(
            title=title,
            authors=authors,
            year=year,
            doi=doi or None,
            abstract=item.get("abstract", ""),
            venue=venue,
            venue_type=venue_type,
            url=item.get("pdf_url") or item.get("html_url", ""),
            domain=Domain.OTHER,   # IEEE covers all CS domains; Claude classifies later
            citation_count=item.get("citing_paper_count", 0),
            sources={"ieee_xplore": item.get("article_number", "")},
        )
