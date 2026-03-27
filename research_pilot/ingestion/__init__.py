"""Ingestion package — source adapters for academic paper databases."""

from .base import SourceAdapter
from .semantic_scholar import SemanticScholarAdapter
from .arxiv_adapter import ArxivAdapter
from .cve_adapter import CVEAdapter
from .github_adapter import GitHubTrendingAdapter
from .ieee_adapter import IEEEXploreAdapter
from .web_discovery import WebDiscoveryAdapter

__all__ = [
    "SourceAdapter",
    "SemanticScholarAdapter",
    "ArxivAdapter",
    "CVEAdapter",
    "GitHubTrendingAdapter",
    "IEEEXploreAdapter",
    "WebDiscoveryAdapter",
]
