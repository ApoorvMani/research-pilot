"""Models package — all data structures for ResearchPilot."""

from .paper import Domain, Paper
from .gap import GapCell
from .idea import IdeaBrief
from .session import SearchSession

__all__ = ["Domain", "Paper", "GapCell", "IdeaBrief", "SearchSession"]
