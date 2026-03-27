"""
Data models for the Paper Critic agent.
"""
from dataclasses import dataclass, field


@dataclass
class CriticInput:
    source_type: str
    source_value: str
    paper_title: str = ""
    paper_abstract: str = ""
    paper_fulltext: str = ""


@dataclass
class LimitationItem:
    title: str
    description: str
    category: str
    severity: int
    evidence: str
    suggested_fix: str


@dataclass
class FutureWorkItem:
    idea: str
    type: str
    expected_impact: int
    difficulty: int
    rationale: str


@dataclass
class ComparisonEntry:
    paper_name: str
    what_this_paper_does_better: str
    what_it_does_worse: str
    missing_ideas_from_other: str
    relative_novelty: int


@dataclass
class ClaimEvidence:
    claim: str
    evidence: str
    confidence: float
    verdict: str


@dataclass
class RedFlag:
    flag_type: str
    description: str
    severity: int
    location: str


@dataclass
class MultiAgentReview:
    harsh_critic: str
    optimistic_reviewer: str
    industry_reviewer: str


@dataclass
class NoveltyRadar:
    keyword_overlap_score: float
    method_similarity_score: float
    dataset_overlap_score: float
    uniqueness_score: float
    breakdown: dict


@dataclass
class PaperGraphNode:
    paper_id: str
    title: str
    year: int
    role: str


@dataclass
class PaperGraphEdge:
    source: str
    target: str
    weight: float
    edge_type: str


@dataclass
class PaperGraph:
    nodes: list
    edges: list
    most_similar: str
    isolated: list


@dataclass
class CriticReport:
    paper_title: str
    paper_year: int
    limitations: list[LimitationItem] = field(default_factory=list)
    future_work: list[FutureWorkItem] = field(default_factory=list)
    similar_papers: list[ComparisonEntry] = field(default_factory=list)
    gap_cells_opened: list[dict] = field(default_factory=list)
    overall_assessment: str = ""
    improvement_priority: list[str] = field(default_factory=list)
    novelty_score: float = 0.0
    calls_used: int = 0
    cache_hits: int = 0
    claims_vs_evidence: list = field(default_factory=list)
    red_flags: list = field(default_factory=list)
    multi_agent_review: MultiAgentReview | None = None
    novelty_radar: NoveltyRadar | None = None
    paper_graph: PaperGraph | None = None
    avg_red_flag_severity: float = 0.0
    max_red_flag_severity: int = 0