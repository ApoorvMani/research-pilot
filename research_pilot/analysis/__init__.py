"""Analysis package — trend detection, gap matrix, and scoring."""

from .gap_matrix import GapMatrix
from .scorer import score_gaps
from .trends import detect_trends, build_year_distribution

__all__ = ["GapMatrix", "score_gaps", "detect_trends", "build_year_distribution"]
