"""
GitHub Trending adapter — popular repositories as method/problem signals.

WHY GITHUB REPOS AS RESEARCH INPUT:
A repo with 5k stars for 'LLM hallucination detection' means practitioners
urgently need solutions and are building workarounds. This is a signal that:
1. The PROBLEM is real and unsolved (gap matrix 'problem' axis)
2. The METHOD being used is worth studying (gap matrix 'method' axis)
3. There may be no peer-reviewed paper yet — pure gap opportunity

WHY NOT JUST PAPERS:
Academic databases lag real-world practice by 12-24 months.
GitHub captures the current frontier of what practitioners actually build.

API: GitHub Search API (unauthenticated: 60 req/hr)
     Set GITHUB_TOKEN env var to increase to 5000 req/hr.
"""

import aiohttp

from ..models.paper import Domain, Paper
from .base import SourceAdapter


class GitHubTrendingAdapter(SourceAdapter):
    """Adapter for GitHub repository search as a signal source."""

    name = "github_trending"
    rate_limit = 1.0   # 60/hr unauthenticated = ~1/min; 1/sec is safe with token
    requires_api_key = False  # Optional — set GITHUB_TOKEN for higher limits

    BASE_URL = "https://api.github.com/search/repositories"

    def __init__(self, token: str | None = None) -> None:
        self._token = token
        self._headers: dict = {"Accept": "application/vnd.github.v3+json"}
        if token:
            self._headers["Authorization"] = f"Bearer {token}"

    async def search(
        self,
        query: str,
        max_results: int = 30,
        year_from: int | None = None,
    ) -> list[Paper]:
        """
        Search GitHub for repositories matching the query.

        Sorts by stars (popularity) as a proxy for problem importance.
        Returns repos as Paper objects with problems/methods inferred from
        repo description and topics.
        """
        q = f"{query} language:python"
        if year_from:
            q += f" created:>={year_from}-01-01"

        params = {
            "q": q,
            "sort": "stars",
            "order": "desc",
            "per_page": min(max_results, 100),
        }

        await self._rate_limit_wait()

        async with aiohttp.ClientSession(headers=self._headers) as session:
            async with session.get(self.BASE_URL, params=params) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()

        papers = []
        for item in data.get("items", [])[:max_results]:
            paper = self._repo_to_paper(item)
            if paper:
                papers.append(paper)
        return papers

    async def get_paper(self, paper_id: str) -> Paper | None:
        """Fetch a single GitHub repo by 'owner/repo' identifier."""
        await self._rate_limit_wait()

        async with aiohttp.ClientSession(headers=self._headers) as session:
            async with session.get(
                f"https://api.github.com/repos/{paper_id}"
            ) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()

        return self._repo_to_paper(data)

    async def get_citations(self, paper_id: str) -> list[Paper]:
        """GitHub repos don't have citations — return empty list."""
        return []

    def _repo_to_paper(self, item: dict) -> Paper | None:
        """
        Convert a GitHub API repository object to a problem-signal Paper.

        Uses star count as a proxy for impact/importance.
        Repo description and topics populate the methods/problems axes.
        """
        name = item.get("full_name", "")
        description = item.get("description") or ""
        if not name or not description:
            return None

        stars = item.get("stargazers_count", 0)
        created_at = item.get("created_at", "")
        year = int(created_at[:4]) if created_at else 0

        topics = item.get("topics") or []

        return Paper(
            title=f"[GitHub] {name}: {description[:100]}",
            authors=[item.get("owner", {}).get("login", "unknown")],
            year=year,
            abstract=description,
            venue="GitHub",
            venue_type=None,
            url=item.get("html_url", ""),
            keywords=topics,
            # Use star count as a proxy for community interest / citation impact
            citation_count=stars,
            sources={"github": name},
        )
