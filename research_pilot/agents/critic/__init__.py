"""
Paper Critic agent - analyzes papers for limitations, future work, and competitive landscape.
"""
from .orchestrator import PaperCriticOrchestrator
from .models import (
    ClaimEvidence,
    CriticInput,
    CriticReport,
    MultiAgentReview,
    NoveltyRadar,
    PaperGraph,
    PaperGraphEdge,
    PaperGraphNode,
    RedFlag,
)
from .formatter import format_critic_report_markdown

__all__ = [
    "PaperCriticOrchestrator",
    "CriticInput",
    "CriticReport",
    "format_critic_report_markdown",
    "ClaimEvidence",
    "RedFlag",
    "MultiAgentReview",
    "NoveltyRadar",
    "PaperGraph",
    "PaperGraphNode",
    "PaperGraphEdge",
]