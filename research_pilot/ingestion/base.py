"""
Abstract base class for all source adapters.

WHY AN ABC:
Every source adapter (Semantic Scholar, arXiv, CVE, GitHub, IEEE) works
differently under the hood, but the orchestrator just calls search() on each.
The ABC enforces this contract at class definition time so a missing method
is caught immediately, not at runtime when the orchestrator tries to call it.
"""

import asyncio
from abc import ABC, abstractmethod

from ..models.paper import Paper


class SourceAdapter(ABC):
    """Base class for all data source adapters."""

    name: str                   # "semantic_scholar", "arxiv", etc.
    rate_limit: float           # Maximum requests per second
    requires_api_key: bool      # Whether an API key is needed to use this source

    @abstractmethod
    async def search(
        self,
        query: str,
        max_results: int = 50,
        year_from: int | None = None,
    ) -> list[Paper]:
        """
        Search this source and return normalised Paper objects.

        Args:
            query: Search string (plain text, not source-specific syntax)
            max_results: Maximum papers to return
            year_from: If set, only return papers published >= this year

        Returns:
            List of Paper objects with all available fields populated.
        """

    @abstractmethod
    async def get_paper(self, paper_id: str) -> Paper | None:
        """
        Fetch a single paper by source-specific ID.

        Args:
            paper_id: Source-specific identifier (DOI, arXiv ID, S2 paper ID, etc.)

        Returns:
            Paper object if found, None if not found.
        """

    @abstractmethod
    async def get_citations(self, paper_id: str) -> list[Paper]:
        """
        Get papers that cite this paper (forward citations).

        WHY FORWARD CITATIONS MATTER:
        Papers that cite a key work represent the active frontier of that line
        of research. Snowballing through citations is how systematic literature
        reviews find papers that keyword search misses.

        Args:
            paper_id: Source-specific identifier

        Returns:
            List of Paper objects that cite the given paper.
        """

    async def _rate_limit_wait(self) -> None:
        """
        Enforce rate limiting between requests.

        WHY THIS MATTERS:
        Hammering a free API endpoint gets your IP banned. Semantic Scholar
        explicitly documents their rate limits. arXiv asks politely in their
        ToS. This sleep is the difference between a working tool and a blocked one.
        """
        if self.rate_limit > 0:
            await asyncio.sleep(1.0 / self.rate_limit)
