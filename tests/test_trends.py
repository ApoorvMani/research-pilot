"""
Tests for trend detection (research_pilot/analysis/trends.py).

WHY TEST TRENDS:
Trend detection classifies topics into statuses (emerging, trending, exploding, etc).
Using year-based thresholds is more intuitive than acceleration ratios for users.
Tests verify the correct classification for various paper count scenarios.

WHAT WE TEST:
- 1 paper → EMERGING
- 5+ papers in 2024-2025 → EXPLODING
- 3-4 papers in 2024-2025 → TRENDING
- Only pre-2023 papers → DECLINING
- Singletons are included (not skipped)
"""

import unittest
from research_pilot.analysis.trends import detect_trends
from research_pilot.models.paper import Paper


def _make_paper_t2(year: int, method: str, problem: str):
    """Helper: create a minimal Paper with year/method/problem set."""
    p = Paper(title=f"Paper {year} {method}", authors=[], year=year, abstract="")
    p.methods = [method]
    p.problems = [problem]
    return p


class TestYearBasedThresholds(unittest.TestCase):
    """Tests for year-based trend classification."""

    def test_emerging_status_for_one_paper(self):
        """1 paper total → EMERGING (not EXPLODING via acceleration=inf)."""
        papers = [_make_paper_t2(2024, "federated-ids", "iot-detection")]
        trends = detect_trends(papers)
        t = next((t for t in trends if "federated-ids" in t["topic"]), None)
        assert t is not None, "Topic not found in trends"
        assert t["status"] == "emerging", f"Expected 'emerging', got '{t['status']}'"

    def test_exploding_requires_five_plus_in_2024_2025(self):
        """5+ papers in 2024-2025 → EXPLODING."""
        papers = [_make_paper_t2(2024, "xai-ids", "explainability") for _ in range(6)]
        trends = detect_trends(papers)
        t = next((t for t in trends if "xai-ids" in t["topic"]), None)
        assert t is not None
        assert t["status"] == "exploding", f"Expected 'exploding', got '{t['status']}'"

    def test_trending_for_three_recent_with_older_work(self):
        """3 papers in 2024-2025 and 3 older → TRENDING."""
        papers = (
            [_make_paper_t2(2022, "gan-aug", "imbalance") for _ in range(3)] +
            [_make_paper_t2(2024, "gan-aug", "imbalance") for _ in range(3)]
        )
        trends = detect_trends(papers)
        t = next((t for t in trends if "gan-aug" in t["topic"]), None)
        assert t is not None
        assert t["status"] == "trending", f"Expected 'trending', got '{t['status']}'"

    def test_declining_only_pre_2023_papers(self):
        """Only pre-2023 papers → DECLINING."""
        papers = [_make_paper_t2(2021, "svm-ids", "anomaly") for _ in range(4)]
        trends = detect_trends(papers)
        t = next((t for t in trends if "svm-ids" in t["topic"]), None)
        assert t is not None
        assert t["status"] == "declining", f"Expected 'declining', got '{t['status']}'"


if __name__ == "__main__":
    unittest.main()
