"""
Focused Scout models for targeted paper/idea gap analysis.
"""
from dataclasses import dataclass, field


@dataclass
class FocusedScoutConfig:
    mode: str
    anchor_paper_source: str = ""
    anchor_paper_type: str = ""
    idea_statement: str = ""
    months_back: int = 24
    max_results: int = 20


@dataclass
class FocusedScoutResult:
    mode: str
    anchor: str
    novelty_score: float
    gap_confirmed: bool
    builds_on_papers: list = field(default_factory=list)
    missed_papers: list = field(default_factory=list)
    future_work_papers: list = field(default_factory=list)
    related_papers: list = field(default_factory=list)
    nearest_3: list = field(default_factory=list)
    summary: str = ""
    queries_run: list = field(default_factory=list)
    calls_used: int = 0
    cache_hits: int = 0