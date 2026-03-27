"""
Tests for citation snowballing (research_pilot/agents/literature/snowball.py).

WHY MOCK THE S2 API:
Snowballing calls the Semantic Scholar API which requires network access.
Unit tests must be fast and offline. We mock the adapter to return
predefined papers and verify the traversal logic (depth, dedup, stats).
"""

import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock

from research_pilot.agents.literature.snowball import (
    SnowballResult,
    snowball,
    snowball_stats,
)
from research_pilot.models.paper import Domain, Paper


def make_paper(title: str, s2_id: str, year: int = 2023, cite_count: int = 10) -> Paper:
    """Helper: create a Paper with minimal required fields."""
    return Paper(
        title=title,
        authors=["Author A"],
        year=year,
        semantic_scholar_id=s2_id,
        bibtex_key=f"author{year}{title.split()[0].lower()}",
        citation_count=cite_count,
        domain=Domain.AI_ML,
    )


class TestSnowball(unittest.IsolatedAsyncioTestCase):
    """Tests for the snowball() function."""

    async def test_backward_snowball_depth1(self):
        """
        Backward snowball at depth 1 should return papers from seed's references.
        """
        seed = make_paper("Seed Paper", "seed-s2-id")
        ref1 = make_paper("Reference One", "ref1-s2-id")
        ref2 = make_paper("Reference Two", "ref2-s2-id")

        mock_s2 = AsyncMock()
        mock_s2.get_references = AsyncMock(return_value=[ref1, ref2])
        mock_s2.get_citations = AsyncMock(return_value=[])

        results = await snowball([seed], mock_s2, max_depth=1, max_per_seed=50)

        assert len(results) == 2
        titles = {r.paper.title for r in results}
        assert "Reference One" in titles
        assert "Reference Two" in titles
        assert all(r.depth == 1 for r in results)

    async def test_forward_snowball_depth1(self):
        """
        Forward snowball at depth 1 should return papers that cite the seed.
        """
        seed = make_paper("Seed Paper", "seed-s2-id")
        citer1 = make_paper("Citing Paper A", "cite1-s2-id", year=2024)

        mock_s2 = AsyncMock()
        mock_s2.get_references = AsyncMock(return_value=[])
        mock_s2.get_citations = AsyncMock(return_value=[citer1])

        results = await snowball([seed], mock_s2, max_depth=1, max_per_seed=50)

        assert len(results) == 1
        assert results[0].paper.title == "Citing Paper A"
        assert "forward" in results[0].found_via

    async def test_depth2_traversal(self):
        """
        Depth-2 snowball follows references of references.
        """
        seed = make_paper("Seed", "seed-id")
        depth1_paper = make_paper("Depth 1", "d1-id")
        depth2_paper = make_paper("Depth 2", "d2-id")

        call_count = {"n": 0}

        async def mock_get_references(paper_id: str):
            call_count["n"] += 1
            if paper_id == "seed-id":
                return [depth1_paper]
            if paper_id == "d1-id":
                return [depth2_paper]
            return []

        mock_s2 = AsyncMock()
        mock_s2.get_references = mock_get_references
        mock_s2.get_citations = AsyncMock(return_value=[])

        results = await snowball([seed], mock_s2, max_depth=2, max_per_seed=50)

        titles = {r.paper.title for r in results}
        assert "Depth 1" in titles
        assert "Depth 2" in titles

        # Depth 1 result should have depth=1
        d1_result = next(r for r in results if r.paper.title == "Depth 1")
        assert d1_result.depth == 1

        # Depth 2 result should have depth=2
        d2_result = next(r for r in results if r.paper.title == "Depth 2")
        assert d2_result.depth == 2

    async def test_seed_papers_excluded(self):
        """
        Seed papers should not appear in snowball results.
        """
        seed = make_paper("Seed Paper", "seed-id")
        # S2 returns the seed itself as one of its references (common in practice)
        mock_s2 = AsyncMock()
        mock_s2.get_references = AsyncMock(return_value=[seed])
        mock_s2.get_citations = AsyncMock(return_value=[])

        results = await snowball([seed], mock_s2, max_depth=1, max_per_seed=50)

        # Seed should be excluded (it's in known_ids from the start)
        titles = {r.paper.title for r in results}
        assert "Seed Paper" not in titles

    async def test_deduplication_across_seeds(self):
        """
        Same paper found via multiple seeds should appear only once.
        """
        seed1 = make_paper("Seed 1", "s1-id")
        seed2 = make_paper("Seed 2", "s2-id")
        shared_ref = make_paper("Shared Reference", "shared-id")

        mock_s2 = AsyncMock()
        mock_s2.get_references = AsyncMock(return_value=[shared_ref])
        mock_s2.get_citations = AsyncMock(return_value=[])

        results = await snowball([seed1, seed2], mock_s2, max_depth=1, max_per_seed=50)

        # Shared reference should appear exactly once
        shared_results = [r for r in results if r.paper.title == "Shared Reference"]
        assert len(shared_results) == 1

    async def test_max_per_seed_limit(self):
        """
        max_per_seed should cap the number of results per seed paper.
        """
        seed = make_paper("Seed", "seed-id")
        many_refs = [make_paper(f"Ref {i}", f"ref{i}-id") for i in range(100)]

        mock_s2 = AsyncMock()
        mock_s2.get_references = AsyncMock(return_value=many_refs)
        mock_s2.get_citations = AsyncMock(return_value=[])

        results = await snowball([seed], mock_s2, max_depth=1, max_per_seed=20)

        # Should not exceed max_per_seed for backward results
        backward_results = [r for r in results if "backward" in r.found_via]
        assert len(backward_results) <= 20

    async def test_api_error_handled_gracefully(self):
        """
        API errors should not crash the snowball — return empty list for that seed.
        """
        seed = make_paper("Seed", "seed-id")

        mock_s2 = AsyncMock()
        mock_s2.get_references = AsyncMock(side_effect=Exception("API error"))
        mock_s2.get_citations = AsyncMock(side_effect=Exception("API error"))

        # Should not raise
        results = await snowball([seed], mock_s2, max_depth=1, max_per_seed=50)
        assert isinstance(results, list)

    async def test_no_s2_id_skipped(self):
        """
        Papers without semantic_scholar_id cannot be snowballed and are skipped.
        """
        seed = Paper(
            title="Seed without S2 ID",
            authors=["Author"],
            year=2023,
            domain=Domain.AI_ML,
            semantic_scholar_id=None,  # No S2 ID
        )

        mock_s2 = AsyncMock()
        mock_s2.get_references = AsyncMock(return_value=[])
        mock_s2.get_citations = AsyncMock(return_value=[])

        results = await snowball([seed], mock_s2, max_depth=2, max_per_seed=50)
        # Should return empty (skipped because no S2 ID)
        assert results == []


class TestSnowballStats(unittest.TestCase):
    """Tests for the snowball_stats() helper."""

    def test_new_finds_calculation(self):
        """Papers not in keyword search should be counted as new finds."""
        keyword_paper = make_paper("Keyword Paper", "kw-id")
        keyword_ids = {keyword_paper.unique_id()}

        new_paper = make_paper("New Paper", "new-id")
        backward_results = [
            SnowballResult(paper=new_paper, found_via="backward from seed", depth=1),
        ]
        forward_results = []

        stats = snowball_stats(1, backward_results, forward_results, keyword_ids)

        assert stats["new_papers_not_in_keyword_search"] == 1
        assert stats["backward_candidates"] == 1
        assert stats["forward_candidates"] == 0
        assert stats["seeds_processed"] == 1

    def test_paper_in_keyword_search_not_new(self):
        """Papers already found by keyword search should not be counted as new."""
        existing = make_paper("Already Found", "existing-id")
        keyword_ids = {existing.unique_id()}

        backward_results = [
            SnowballResult(paper=existing, found_via="backward from seed", depth=1),
        ]

        stats = snowball_stats(1, backward_results, [], keyword_ids)
        assert stats["new_papers_not_in_keyword_search"] == 0


if __name__ == "__main__":
    unittest.main()
