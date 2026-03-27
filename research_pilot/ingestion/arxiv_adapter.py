"""
arXiv adapter — preprint source.

WHY arXiv:
- Papers appear here months before peer-reviewed publication.
- Full PDF access for every paper, permanently.
- Category filtering (cs.CR, cs.AI, cs.CL, cs.LG) narrows results to
  relevant subfields without needing complex queries.
- The 'freshest' academic source for cutting-edge work.

LIMITATION:
arXiv has no citation API. For citation counts and snowballing,
papers found here should be looked up by arXiv ID in Semantic Scholar.

RATE LIMIT:
arXiv asks for respectful use. The arxiv library adds delays automatically,
but we still cap at 3 req/sec to be a good citizen.
"""

import arxiv

from ..models.paper import Domain, Paper
from .base import SourceAdapter


class ArxivAdapter(SourceAdapter):
    """Adapter for the arXiv preprint repository."""

    name = "arxiv"
    rate_limit = 3.0   # 3 requests per second — be polite
    requires_api_key = False

    # Map our internal domain names to arXiv category codes.
    # WHY THIS MAP: arXiv categories are the most reliable way to restrict
    # results to a research community without relying on keyword matching alone.
    CATEGORY_MAP: dict[str, list[str]] = {
        "cybersecurity": ["cs.CR"],
        "ai_ml": ["cs.AI", "cs.LG"],
        "nlp": ["cs.CL"],
        "systems": ["cs.DC", "cs.OS"],
        "networks": ["cs.NI"],
    }

    async def search(
        self,
        query: str,
        max_results: int = 50,
        year_from: int | None = None,
    ) -> list[Paper]:
        """
        Search arXiv and return Paper objects.

        The arxiv library is synchronous; we run it in the async context
        without blocking — acceptable for our use case since arXiv searches
        are not the bottleneck.
        """
        await self._rate_limit_wait()

        client = arxiv.Client()
        search_obj = arxiv.Search(
            query=query,
            max_results=max_results,
            sort_by=arxiv.SortCriterion.Relevance,
        )

        papers = []
        for result in client.results(search_obj):
            if year_from and result.published.year < year_from:
                continue
            papers.append(self._to_paper(result))
        return papers

    async def get_paper(self, paper_id: str) -> Paper | None:
        """
        Fetch a single arXiv paper by arXiv ID (e.g. '2303.08774').

        Strips version suffixes (v1, v2) so we always get the latest version.
        """
        await self._rate_limit_wait()

        # Normalise: strip version suffix
        clean_id = paper_id.split("v")[0] if "v" in paper_id else paper_id

        client = arxiv.Client()
        search_obj = arxiv.Search(id_list=[clean_id])
        results = list(client.results(search_obj))
        if not results:
            return None
        return self._to_paper(results[0])

    async def get_citations(self, paper_id: str) -> list[Paper]:
        """
        arXiv does not provide a citations API.

        WHY THIS STUB EXISTS:
        The SourceAdapter ABC requires get_citations(). For arXiv papers,
        use SemanticScholarAdapter.get_citations() with the arXiv ID to
        retrieve citations via Semantic Scholar's graph API instead.
        """
        return []

    def _to_paper(self, result: arxiv.Result) -> Paper:
        """Convert an arxiv.Result to a universal Paper object."""
        arxiv_id = result.entry_id.split("/abs/")[-1]
        # Strip version from ID
        arxiv_id_clean = arxiv_id.split("v")[0] if "v" in arxiv_id else arxiv_id

        authors = [a.name for a in result.authors]

        # Extract arXiv category codes as keywords
        categories = []
        if hasattr(result, "categories"):
            categories = result.categories
        elif hasattr(result, "primary_category"):
            categories = [result.primary_category]

        domain = _infer_domain_from_categories(categories)

        return Paper(
            title=result.title.replace("\n", " ").strip(),
            authors=authors,
            year=result.published.year,
            arxiv_id=arxiv_id_clean,
            abstract=result.summary.replace("\n", " ").strip(),
            venue="arXiv",
            venue_type="preprint",
            url=result.entry_id,
            pdf_url=result.pdf_url,
            keywords=categories,
            domain=domain,
            sources={"arxiv": arxiv_id_clean},
        )


def _infer_domain_from_categories(categories: list[str]) -> Domain:
    """Infer Domain from arXiv category codes."""
    cat_set = set(categories)
    if "cs.CR" in cat_set:
        return Domain.CYBERSECURITY
    if "cs.CL" in cat_set:
        return Domain.NLP
    if {"cs.AI", "cs.LG", "cs.CV", "cs.NE"} & cat_set:
        return Domain.AI_ML
    if {"cs.DC", "cs.OS", "cs.PL"} & cat_set:
        return Domain.SYSTEMS
    if "cs.NI" in cat_set:
        return Domain.NETWORKS
    return Domain.OTHER
