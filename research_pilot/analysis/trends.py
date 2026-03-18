"""
Publication velocity detection for trend analysis.

WHY VELOCITY OVER VOLUME:
A topic with 500 papers total but flat growth = mature field (hard to publish in).
A topic with 20 papers but 15 from the last 6 months = emerging frontier.
We want the second kind.

The key insight: reviewers are looking for work on OPEN problems.
If a field is mature (flat growth), reviewers have high standards because
they've seen many approaches. If a field is emerging (high acceleration),
reviewers are excited and standards are still forming.

HOW IT WORKS:
1. Group papers by extracted 'problem' and 'method' tags
2. For each group, count papers-per-month in the recent window
3. Compare to papers-per-month in the window before that
4. Acceleration = recent_rate / older_rate
5. Acceleration > 2.0 = trending. > 5.0 = exploding.
"""

from collections import defaultdict
from datetime import datetime, timedelta

from ..models.paper import Paper


def detect_trends(papers: list[Paper], window_months: int = 6) -> list[dict]:
    """
    Identify trending topics by measuring publication velocity.

    Args:
        papers: Classified papers (must have .problems and .methods populated)
        window_months: Size of the comparison window in months

    Returns:
        List of trend dicts sorted by year-based recent_papers descending.
        Each dict has: topic, total_papers, recent_papers, older_papers,
        recent_rate, acceleration, is_trending, is_exploding, avg_citations,
        status, recent_papers_year.
    """
    now = datetime.now()
    recent_cutoff = now - timedelta(days=window_months * 30)
    older_cutoff = recent_cutoff - timedelta(days=window_months * 30)

    recent_year = recent_cutoff.year
    older_year = older_cutoff.year

    # Group papers by problem and method tags
    # Method topics are prefixed with "method:" to distinguish from problem topics
    topic_papers: dict[str, list[Paper]] = defaultdict(list)
    for paper in papers:
        for problem in paper.problems:
            topic_papers[problem].append(paper)
        for method in paper.methods:
            topic_papers[f"method:{method}"].append(paper)

    trends = []
    for topic, topic_group in topic_papers.items():
        # Count papers by year thresholds
        recent_2024_2025 = [p for p in topic_group if p.year >= 2024]
        older_pre_2023 = [p for p in topic_group if p.year < 2023]

        # For backwards compatibility, also compute window-based counts
        recent = [p for p in topic_group if p.year >= recent_year]
        older = [
            p for p in topic_group
            if older_year <= p.year < recent_year
        ]

        recent_rate = len(recent) / max(window_months, 1)
        older_rate = len(older) / max(window_months, 1)

        if older_rate > 0:
            acceleration = recent_rate / older_rate
        elif recent_rate > 0:
            # New topic with no prior work — treat as maximally accelerating
            acceleration = float('inf')
        else:
            acceleration = 0.0

        avg_citations = (
            sum(p.citation_count for p in topic_group) / len(topic_group)
            if topic_group else 0
        )

        # Year-based classification
        status = _classify_trend_year_based(
            len(recent_2024_2025),
            len(older_pre_2023),
            len(topic_group)
        )

        trends.append({
            "topic": topic,
            "total_papers": len(topic_group),
            "recent_papers": len(recent),
            "older_papers": len(older),
            "recent_rate": round(recent_rate, 2),
            "older_rate": round(older_rate, 2),
            "acceleration": round(acceleration, 2) if acceleration != float('inf') else 999.0,
            "is_trending": len(recent_2024_2025) >= 3,
            "is_exploding": len(recent_2024_2025) >= 5,
            "avg_citations": round(avg_citations, 1),
            "status": status,
            "recent_papers_year": len(recent_2024_2025),
        })

    # Sort by recent_papers_year (year-based count) descending
    trends.sort(key=lambda t: t["recent_papers_year"], reverse=True)
    return trends


def build_year_distribution(papers: list[Paper]) -> dict[int, int]:
    """
    Count papers per publication year.

    Used by the trend detection prompt in orchestrator.py to give Claude
    a quick view of how the field has grown over time.
    """
    dist: dict[int, int] = defaultdict(int)
    for paper in papers:
        if paper.year > 0:
            dist[paper.year] += 1
    return dict(sorted(dist.items()))


def _classify_trend_year_based(recent_count: int, older_count: int, total: int) -> str:
    """
    Classify trend status using year-based thresholds.

    WHY YEAR-BASED:
    Acceleration ratios fail when older_rate=0 (returns infinity).
    Year counts are intuitive: "5+ papers in 2024-2025" is easier to understand
    than "acceleration > 5.0".

    Rules:
    - 5+ papers in 2024-2025 → EXPLODING
    - 3-4 papers in 2024-2025 → TRENDING
    - 1-2 papers total (any year) → EMERGING
    - Only pre-2023 papers (recent=0, older>0) → DECLINING
    - Other (has papers but not recent-heavy) → STABLE
    - Zero papers → INACTIVE

    Args:
        recent_count: Papers with year >= 2024
        older_count: Papers with year < 2023
        total: Total papers in topic

    Returns:
        Status string: exploding, trending, emerging, declining, stable, or inactive
    """
    if total == 0:
        return "inactive"

    if recent_count >= 5:
        return "exploding"
    elif recent_count >= 3:
        return "trending"
    elif total <= 2:
        # 1-2 papers total, regardless of year
        return "emerging"
    elif recent_count == 0 and older_count > 0:
        # Only pre-2023 papers
        return "declining"
    else:
        # Has papers but not recent-heavy
        return "stable"


def _classify_trend(acceleration: float) -> str:
    """
    Map acceleration ratio to a human-readable status label.

    WHY THESE THRESHOLDS:
    >5.0 = field is doubling every window — reviewers are actively soliciting work.
    2.0-5.0 = healthy growth — publishable but competition is increasing.
    0.8-2.0 = stable — mature field, novelty is harder to demonstrate.
    <0.8 = declining — reviewers may question relevance.
    """
    if acceleration >= 5.0 or acceleration == 999.0:
        return "exploding"
    elif acceleration >= 2.0:
        return "trending"
    elif acceleration >= 0.8:
        return "stable"
    elif acceleration > 0:
        return "declining"
    else:
        return "inactive"
