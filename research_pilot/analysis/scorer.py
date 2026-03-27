"""
Novelty, feasibility, and impact scorer for gap cells.

SCORING PHILOSOPHY (Learning mode):

Novelty (default weight: 0.4):
  Without novelty you cannot publish. Period. Reviewers check 'what is new?'
  first. This gets the highest weight because it's a hard gate — low novelty
  = instant reject regardless of how well you execute.

Feasibility (default weight: 0.3):
  A brilliant idea requiring 1000 A100 GPU-hours is useless if you have a
  laptop. Feasibility checks: do you have the tools, data, compute, and time?

Impact (default weight: 0.3):
  How many people care? Measured by citation activity in adjacent cells.
  If the parent problem cluster has high citation velocity, your paper
  will get noticed when published.

WHY THESE WEIGHTS:
Novelty > Feasibility = Impact because publication is the goal.
A low-novelty paper with high feasibility still gets rejected.
A high-novelty paper with moderate feasibility can still be published.
"""

from ..models.gap import GapCell
from ..models.paper import Paper
from .gap_matrix import GapMatrix


def score_gaps(
    gaps: list[GapCell],
    all_papers: list[Paper],
    matrix: GapMatrix,
    weights: dict[str, float] | None = None,
) -> list[GapCell]:
    """
    Score each gap on novelty, feasibility, and impact.
    Sorts gaps by composite score descending (best opportunities first).

    Args:
        gaps: Empty cells from GapMatrix.find_gaps()
        all_papers: All classified papers (for computing adjacent statistics)
        matrix: The GapMatrix (for structural adjacency information)
        weights: Optional override of {novelty, feasibility, impact} weights.
                 Defaults to {novelty: 0.4, feasibility: 0.3, impact: 0.3}.

    Returns:
        The same gaps list, with scores populated, sorted best-first.
    """
    if weights is None:
        weights = {"novelty": 0.4, "feasibility": 0.3, "impact": 0.3}

    for gap in gaps:
        gap.novelty_score = _score_novelty(gap, all_papers)
        gap.feasibility_score = _estimate_feasibility(gap)
        gap.impact_score = _score_impact(gap, all_papers)

        gap.composite_score = (
            weights["novelty"] * gap.novelty_score
            + weights["feasibility"] * gap.feasibility_score
            + weights["impact"] * gap.impact_score
        )

    gaps.sort(key=lambda g: g.composite_score, reverse=True)
    return gaps


def _score_novelty(gap: GapCell, all_papers: list[Paper]) -> float:
    """
    Estimate novelty by counting papers within 1 hop of the gap cell.

    WHY COUNT 1-HOP PAPERS:
    Papers sharing the method OR the problem represent near-miss work —
    they're the closest existing research to the proposed idea. Fewer
    near-miss papers = more novel. We count 1-hop instead of exact-match
    because an exact match means the cell is occupied (not a gap).

    SCORING CURVE:
    0 nearby papers → 1.0 (completely novel, but verify no gap is filled mid-run)
    10 nearby papers → 0.5 (moderate novelty — differentiation argument needed)
    20+ nearby papers → 0.1 (crowded area — hard novelty argument required)
    Never reaches 0.0 — there's always some risk the novelty claim holds.
    """
    nearby_count = sum(
        1 for paper in all_papers
        if gap.method in paper.methods or gap.problem in paper.problems
    )
    return max(0.1, 1.0 - (nearby_count / 20.0))


def _score_impact(gap: GapCell, all_papers: list[Paper]) -> float:
    """
    Estimate impact by measuring citation activity in the parent problem cluster.

    WHY CITATION ACTIVITY IN ADJACENT CELLS:
    Papers in the same problem cluster tell us how many people care about this
    problem. High citation counts mean the problem is important. High recency
    (recent papers getting cited) means the field is growing.

    SCORING:
    0.6 weight → normalised avg citations (capped at 1.0 for 100+ citations)
    0.4 weight → fraction of cluster papers published in 2024+
    """
    problem_papers = [p for p in all_papers if gap.problem in p.problems]
    if not problem_papers:
        return 0.1  # No papers in this problem cluster → unknown impact

    avg_citations = sum(p.citation_count for p in problem_papers) / len(problem_papers)
    current_year = 2026  # Matches today's date in CLAUDE.md
    recency = sum(1 for p in problem_papers if (p.year or 0) >= current_year - 2) / len(problem_papers)

    return 0.6 * min(avg_citations / 100.0, 1.0) + 0.4 * recency


def _estimate_feasibility(gap: GapCell) -> float:
    """
    Heuristic feasibility estimation based on method name.

    WHY HEURISTIC:
    In Option A (Claude), Claude reasons about feasibility directly using
    the gap context and user constraints. This function provides a fast
    programmatic estimate for ranking before Claude's detailed assessment.

    HEAVY METHODS (0.3): Require large GPU clusters, large datasets,
    months of training. Most researchers can't run these independently.

    LIGHT METHODS (0.9): Can run on a laptop with open-source tools
    in days to weeks. Low barrier to entry = high feasibility.

    UNKNOWN (0.6): Moderate estimate — we don't have enough context
    to say definitively. Claude's Stage 6 scoring will refine this.
    """
    method_lower = gap.method.lower()

    heavy_methods = {
        "large language model training",
        "pretraining",
        "reinforcement learning from human feedback",
        "rlhf",
        "distributed training",
        "neural architecture search",
    }

    light_methods = {
        "cosine similarity",
        "nli",
        "nli scoring",
        "random graph",
        "smart contract",
        "prompt engineering",
        "fine-tuning",
        "zero-shot prompting",
        "few-shot prompting",
        "retrieval augmented generation",
        "rag",
        "graph topology analysis",
        "self-consistency",
    }

    for heavy in heavy_methods:
        if heavy in method_lower:
            return 0.3

    for light in light_methods:
        if light in method_lower:
            return 0.9

    return 0.6  # Unknown method → moderate feasibility
