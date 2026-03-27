"""
GapCell: one cell in the method × problem × dataset matrix.

WHY A SEPARATE DATACLASS:
The gap matrix stores both occupied cells (papers exist) and candidate
gap cells (no papers). Having a single dataclass for both makes the
scoring and ranking logic uniform — it doesn't need to know whether
it's looking at an occupied cell or a gap.
"""

from dataclasses import dataclass, field

from .paper import Paper


@dataclass
class GapCell:
    """One cell in the method × problem × dataset matrix."""

    method: str
    problem: str
    dataset: str | None = None  # None = dataset-agnostic gap

    papers: list[Paper] = field(default_factory=list)
    paper_count: int = 0

    # Computed scores (filled by scorer.py)
    novelty_score: float = 0.0      # Higher = fewer papers = more novel
    feasibility_score: float = 0.0  # Higher = easier to execute
    impact_score: float = 0.0       # Higher = more people care
    composite_score: float = 0.0    # Weighted combination of the three above

    # Metadata
    is_occupied: bool = False       # True if paper_count > 0
    avg_citation_velocity: float = 0.0  # Trend signal: cites/month for papers in cell
    newest_paper_year: int = 0      # Year of most recent paper (0 if empty)
