"""
Semantic Scholar adapter — primary academic source.

WHY SEMANTIC SCHOLAR:
- Returns 'influentialCitationCount' which no other free source provides.
  Influential citations are a proxy for papers that changed how the field works.
- Citation graph traversal (references + citations) enables snowballing.
- 'citationVelocity' field gives trend signal directly.
- Covers ~200M papers across all domains, free with no account required.
- Optional API key increases rate limit from ~100 to 1000/s.

API DOCS: https://api.semanticscholar.org/graph/v1/
"""

import aiohttp

from ..models.paper import Domain, Paper
from .base import SourceAdapter


class SemanticScholarAdapter(SourceAdapter):
    """Adapter for the Semantic Scholar Graph API."""

    name = "semantic_scholar"
    rate_limit = 100.0
    requires_api_key = False  # Optional — set S2_API_KEY env var to unlock higher limits

    BASE_URL = "https://api.semanticscholar.org/graph/v1"

    # Fields to request in every paper query.
    # WHY THESE FIELDS: They cover all Paper dataclass fields we can populate from S2.
    # Requesting unnecessary fields wastes bandwidth and increases response size.
    FIELDS = (
        "paperId,title,abstract,authors,year,venue,"
        "citationCount,influentialCitationCount,"
        "publicationTypes,externalIds,url,openAccessPdf,"
        "fieldsOfStudy,s2FieldsOfStudy"
    )

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key
        self._headers = {"x-api-key": api_key} if api_key else {}

    async def search(
        self,
        query: str,
        max_results: int = 50,
        year_from: int | None = None,
    ) -> list[Paper]:
        """Search Semantic Scholar and return Paper objects."""
        params: dict = {
            "query": query,
            "limit": min(max_results, 100),  # S2 API cap is 100 per request
            "fields": self.FIELDS,
        }
        if year_from:
            params["year"] = f"{year_from}-"

        await self._rate_limit_wait()

        async with aiohttp.ClientSession(headers=self._headers) as session:
            async with session.get(
                f"{self.BASE_URL}/paper/search", params=params
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()

        papers = []
        for item in data.get("data", []):
            paper = self._to_paper(item)
            if paper:
                papers.append(paper)
        return papers

    async def get_paper(self, paper_id: str) -> Paper | None:
        """Fetch a single paper by Semantic Scholar paper ID."""
        await self._rate_limit_wait()

        async with aiohttp.ClientSession(headers=self._headers) as session:
            async with session.get(
                f"{self.BASE_URL}/paper/{paper_id}",
                params={"fields": self.FIELDS},
            ) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()

        return self._to_paper(data)

    async def get_citations(self, paper_id: str) -> list[Paper]:
        """
        Get papers that cite this paper (forward citations).

        WHY FORWARD CITATIONS FOR SNOWBALLING:
        Starting from a known key paper, forward citations find the
        work that built on it — the cutting edge of that research thread.
        Combined with backward citations (references), this maps the
        full citation neighbourhood.
        """
        await self._rate_limit_wait()

        async with aiohttp.ClientSession(headers=self._headers) as session:
            async with session.get(
                f"{self.BASE_URL}/paper/{paper_id}/citations",
                params={"fields": self.FIELDS, "limit": 100},
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()

        papers = []
        for item in data.get("data", []):
            # The citations endpoint wraps papers in a "citingPaper" field
            citing = item.get("citingPaper", item)
            paper = self._to_paper(citing)
            if paper:
                papers.append(paper)
        return papers

    async def get_references(self, paper_id: str) -> list[Paper]:
        """
        Get papers this paper cites (backward citations / references).

        WHY BACKWARD CITATIONS:
        A paper's reference list is curated by its authors as the canonical
        prior work. Snowballing backward finds seminal papers that keyword
        search misses because they predate modern terminology.
        """
        await self._rate_limit_wait()

        async with aiohttp.ClientSession(headers=self._headers) as session:
            async with session.get(
                f"{self.BASE_URL}/paper/{paper_id}/references",
                params={"fields": self.FIELDS, "limit": 100},
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()

        papers = []
        for item in data.get("data", []):
            referenced = item.get("citedPaper", item)
            paper = self._to_paper(referenced)
            if paper:
                papers.append(paper)
        return papers

    def _to_paper(self, item: dict) -> Paper | None:
        """
        Convert a Semantic Scholar API response item to a universal Paper object.

        Returns None if the item is missing a title (unusable for our purposes).
        """
        if not item.get("title"):
            return None

        ext_ids = item.get("externalIds") or {}
        authors = [a.get("name", "") for a in (item.get("authors") or [])]

        # Map S2 publication types to our venue_type taxonomy
        pub_types = item.get("publicationTypes") or []
        venue_type = _map_venue_type(pub_types)

        # Infer domain from S2 fields of study
        fields = [f.get("category", "") for f in (item.get("s2FieldsOfStudy") or [])]
        domain = _infer_domain(fields)

        paper = Paper(
            title=item["title"],
            authors=authors,
            year=item.get("year") or 0,
            doi=ext_ids.get("DOI"),
            arxiv_id=ext_ids.get("ArXiv"),
            semantic_scholar_id=item.get("paperId"),
            abstract=item.get("abstract") or "",
            venue=item.get("venue") or "",
            venue_type=venue_type,
            citation_count=item.get("citationCount") or 0,
            influential_citation_count=item.get("influentialCitationCount") or 0,
            url=item.get("url") or "",
            pdf_url=(item.get("openAccessPdf") or {}).get("url"),
            domain=domain,
            sources={"semantic_scholar": item.get("paperId")},
        )

        # Generate a provisional BibTeX key (may be overwritten by bibtex.py)
        if authors and paper.year:
            surname = authors[0].split()[-1].lower()
            first_word = paper.title.split()[0].lower() if paper.title else "untitled"
            paper.bibtex_key = f"{surname}{paper.year}{first_word}"

        return paper


def _map_venue_type(pub_types: list[str]) -> str:
    """Map Semantic Scholar publicationTypes list to our venue_type string."""
    types_lower = {t.lower() for t in pub_types}
    if "conference" in types_lower:
        return "conference"
    if "journal" in types_lower or "journalarticle" in types_lower:
        return "journal"
    if "workshop" in types_lower:
        return "workshop"
    return "preprint"


def _infer_domain(s2_fields: list[str]) -> Domain:
    """Infer Domain enum from Semantic Scholar fields of study."""
    fields_lower = {f.lower() for f in s2_fields}
    if "computer security" in fields_lower or "cybersecurity" in fields_lower:
        return Domain.CYBERSECURITY
    if "natural language processing" in fields_lower or "computational linguistics" in fields_lower:
        return Domain.NLP
    if "machine learning" in fields_lower or "artificial intelligence" in fields_lower:
        return Domain.AI_ML
    if "computer networks" in fields_lower:
        return Domain.NETWORKS
    if "operating systems" in fields_lower or "distributed computing" in fields_lower:
        return Domain.SYSTEMS
    return Domain.OTHER
