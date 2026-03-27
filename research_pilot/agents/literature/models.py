"""
Data models for the Literature Agent.

WHY SEPARATE MODELS:
The Literature Agent produces richer per-paper data than the Idea Scout.
While the Idea Scout uses Paper + brief classification, the Literature Agent
needs structured summaries, citation relationships, taxonomy assignments,
and gap confirmation artefacts. These models carry that extra data.
"""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class PaperSummary:
    """
    Structured summary of one paper produced by the Summarisation component.
    These summaries become the raw material for Related Work paragraphs.
    """
    bibtex_key: str
    title: str
    authors: list[str]
    year: int
    venue: str

    # Extracted by the summarisation prompt
    one_line: str = ""                  # "Authors verb contribution."
    problem: str = ""                   # What problem the paper addresses
    method: str = ""                    # What technique they use
    key_results: str = ""               # Main findings
    limitations: str = "not stated"    # Acknowledged limitations
    datasets: list[str] = field(default_factory=list)
    metrics: list[str] = field(default_factory=list)

    # Relationship to the proposed paper (filled by summarisation prompt)
    similarity: str = ""                # How this paper is similar to ours
    difference: str = ""                # How our work differs
    relationship_type: str = ""         # competitor|baseline|foundational|context|orthogonal

    # Draft citation sentence for Related Work
    citation_context: str = ""          # "[Key] proposed X, which achieves Y. However..."

    # Filter/rank metadata
    relevance_score: float = 0.0        # 0-1
    category: str = ""                  # must_cite|should_cite|could_cite|exclude
    category_reason: str = ""

    # Taxonomy assignment (set by taxonomy builder)
    taxonomy_family: str = ""


@dataclass
class TaxonomyFamily:
    """One cluster of related approaches in the taxonomy."""
    family_name: str
    description: str                    # What unifies this family
    collective_limitation: str          # What they all miss that our work addresses
    papers: list[str] = field(default_factory=list)   # bibtex_keys
    order: int = 0                      # Position in the Related Work narrative funnel

    # Generated Related Work paragraph for this family
    paragraph: str = ""
    word_count: int = 0


@dataclass
class CitationNode:
    """One node in the citation chain graph."""
    bibtex_key: str
    title: str
    year: int
    citation_count: int
    family: str
    role: str = "standard"             # foundational|frontier|bridge|orphan|standard


@dataclass
class CitationEdge:
    """One directed edge in the citation chain graph (from_paper cites to_paper)."""
    from_key: str
    to_key: str
    edge_type: str = "cites"           # cites|co_citation


@dataclass
class GapConfirmation:
    """Result of the Gap Confirmation component — the novelty proof."""
    gap_confirmed: bool
    confidence: float                   # 0-1
    novelty_statement: str             # "To the best of our knowledge..."

    nearest_papers: list[dict] = field(default_factory=list)  # [{bibtex_key, similarity, difference, threat_level}]
    scooping_risk: bool = False
    scooping_details: str = ""
    future_work_mentions: list[str] = field(default_factory=list)

    # Audit trail
    databases_searched: list[str] = field(default_factory=list)
    total_queries: int = 0
    total_raw_results: int = 0
    snowball_seeds: int = 0
    snowball_new_finds: int = 0
    date_of_search: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))


@dataclass
class LiteratureSession:
    """Complete state of one Literature Agent run."""
    session_id: str
    idea_title: str
    method: str
    problem: str
    started_at: datetime

    # Pipeline outputs
    search_plan: dict = field(default_factory=dict)
    all_papers_found: int = 0
    snowball_new_papers: int = 0

    summaries: list[PaperSummary] = field(default_factory=list)
    must_cite: list[str] = field(default_factory=list)     # bibtex_keys
    should_cite: list[str] = field(default_factory=list)
    could_cite: list[str] = field(default_factory=list)

    taxonomy: list[TaxonomyFamily] = field(default_factory=list)
    related_work_draft: str = ""        # Full LaTeX-ready Related Work section
    gap_paragraph: str = ""             # Concluding gap statement

    citation_nodes: list[CitationNode] = field(default_factory=list)
    citation_edges: list[CitationEdge] = field(default_factory=list)
    our_position: dict = field(default_factory=dict)

    gap_confirmation: GapConfirmation | None = None

    # Output file paths
    bib_path: str = ""
    related_work_path: str = ""
    graph_path: str = ""
    completed_at: datetime | None = None
