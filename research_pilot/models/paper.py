"""
Universal paper record used by every component of ResearchPilot.

WHY A SINGLE DATACLASS:
Every source adapter (Semantic Scholar, arXiv, CVE, GitHub) returns data
in a different format. Normalising everything into one Paper dataclass at
ingestion time means the rest of the pipeline never has to know which
source a paper came from. This is the adapter pattern.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class Domain(Enum):
    """Primary research domain classification."""
    CYBERSECURITY = "cybersecurity"
    AI_ML = "ai_ml"
    NLP = "nlp"
    SYSTEMS = "systems"
    NETWORKS = "networks"
    OTHER = "other"


@dataclass
class Paper:
    """Universal paper record. Every source adapter must produce this."""

    # === Identity (used for deduplication) ===
    title: str
    authors: list[str]
    year: int
    doi: str | None = None
    arxiv_id: str | None = None
    semantic_scholar_id: str | None = None

    # === Metadata ===
    abstract: str = ""
    venue: str | None = None           # "IEEE S&P 2024", "NeurIPS 2023"
    venue_type: str | None = None      # "conference" | "journal" | "preprint" | "workshop"
    url: str | None = None             # Link to paper page
    pdf_url: str | None = None         # Direct PDF link (if open access)

    # === Classification (extracted by Claude or local NLP) ===
    methods: list[str] = field(default_factory=list)    # ["transformer", "random graph", "NLI"]
    problems: list[str] = field(default_factory=list)   # ["hallucination detection", "opinion formation"]
    datasets: list[str] = field(default_factory=list)   # ["MMLU", "TruthfulQA", "custom"]
    domain: Domain = Domain.OTHER
    keywords: list[str] = field(default_factory=list)   # Author-provided or extracted

    # === Citation signals ===
    citation_count: int = 0
    influential_citation_count: int = 0   # Semantic Scholar "influential" citations
    citation_velocity: float = 0.0        # Citations per month over last 12 months

    # === Source tracking ===
    sources: dict = field(default_factory=dict)  # {"semantic_scholar": "id", "arxiv": "id"}
    discovered_at: datetime = field(default_factory=datetime.now)

    # === Generated outputs ===
    bibtex_key: str = ""                # e.g. "zhang2023hallucination"
    bibtex_entry: str = ""              # Full BibTeX string
    summary: str = ""                   # One-paragraph summary
    relevance_score: float = 0.0        # 0-1, set during search

    # === Classification confidence ===
    classification_source: str = ""     # "claude" | "local_nlp" | "manual"
    classification_confidence: float = 0.0  # 0-1

    def unique_id(self) -> str:
        """
        Best available unique identifier for deduplication.

        WHY THIS ORDER:
        DOI is the gold standard — globally unique, stable, assigned by publisher.
        arXiv ID is almost as reliable for CS papers.
        Semantic Scholar ID is reliable but S2-specific.
        Title fallback is fuzzy and should only be used in dedup logic, not as a key.
        """
        if self.doi:
            return f"doi:{self.doi}"
        if self.arxiv_id:
            return f"arxiv:{self.arxiv_id}"
        if self.semantic_scholar_id:
            return f"s2:{self.semantic_scholar_id}"
        return f"title:{self.title.lower().strip()}"
