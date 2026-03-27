"""
SearchSession: tracks one complete discovery engine run.

WHY PERSIST SESSIONS:
A full discovery run (ingestion + classification + gap matrix) can take minutes
and consume API quota. Persisting the session means the user can resume,
re-rank with different weights, or hand off the gap matrix to the Literature
Agent without re-running expensive ingestion.
"""

from dataclasses import dataclass, field
from datetime import datetime

from .idea import IdeaBrief
from .paper import Paper


@dataclass
class SearchSession:
    """One complete discovery engine run."""

    session_id: str
    domain: str                         # User's input domain ("hallucination detection")
    query_terms: list[str]              # Expanded search terms from Stage 1
    started_at: datetime
    completed_at: datetime | None = None

    # Ingested data
    papers: list[Paper] = field(default_factory=list)
    total_raw_results: int = 0          # Paper count before dedup
    total_after_dedup: int = 0          # Paper count after dedup
    sources_searched: list[str] = field(default_factory=list)

    # Analysis results (stored as plain dicts for JSON serialisation)
    clusters: list[dict] = field(default_factory=list)
    gap_matrix: dict = field(default_factory=dict)  # Serialised matrix summary

    # Output
    ideas: list[IdeaBrief] = field(default_factory=list)

    # Config used for this run
    time_range_months: int = 12
    novelty_weight: float = 0.4
    feasibility_weight: float = 0.3
    impact_weight: float = 0.3
