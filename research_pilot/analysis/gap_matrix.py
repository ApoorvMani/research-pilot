"""
3D sparse gap matrix: method × problem × dataset.

WHY A MATRIX, NOT JUST A LIST:
Lists of papers tell you what EXISTS.
A matrix tells you what DOESN'T EXIST — the empty cells.
The empty cells are your research opportunities.

WHY THESE THREE AXES:
- Method: HOW the problem was solved (the technique)
- Problem: WHAT was solved (the research question)
- Dataset: WHERE it was evaluated (the benchmark)

A paper occupies one or more cells. An empty cell where adjacent
cells are occupied = a plausible, novel research direction.

SPARSITY:
The matrix is sparse by design — most method × problem × dataset
combinations have never been explored. The GapMatrix only stores
occupied cells; empty cells are computed on demand in find_gaps().
"""

from collections import defaultdict
from itertools import product as iter_product

from ..models.gap import GapCell
from ..models.paper import Paper


class GapMatrix:
    """
    3D sparse matrix: method × problem × dataset.

    Build it by calling add_paper() for each classified paper.
    Then call find_gaps() to get the empty cells worth investigating.
    """

    def __init__(self) -> None:
        # Sparse cell storage — key is (method, problem, dataset)
        self.cells: dict[tuple[str, str, str], GapCell] = {}

        # All distinct axis values seen so far
        self.methods: set[str] = set()
        self.problems: set[str] = set()
        self.datasets: set[str] = set()

    def add_paper(self, paper: Paper) -> None:
        """
        Place a paper in all cells it belongs to.

        A paper with 2 methods × 3 problems × 2 datasets occupies
        2 × 3 × 2 = 12 cells. This is intentional — the paper is
        evidence for every combination it touches.

        WHY iter_product:
        We want every (method, problem, dataset) combination the paper
        addresses. The Cartesian product is the correct formulation.
        """
        methods = paper.methods if paper.methods else ["unspecified"]
        problems = paper.problems if paper.problems else ["unspecified"]
        datasets = paper.datasets if paper.datasets else ["unspecified"]

        for m, p, d in iter_product(methods, problems, datasets):
            self.methods.add(m)
            self.problems.add(p)
            self.datasets.add(d)

            key = (m, p, d)
            if key not in self.cells:
                self.cells[key] = GapCell(method=m, problem=p, dataset=d)

            cell = self.cells[key]
            cell.papers.append(paper)
            cell.paper_count += 1
            cell.is_occupied = True
            cell.newest_paper_year = max(cell.newest_paper_year, paper.year or 0)

            if cell.papers:
                cell.avg_citation_velocity = (
                    sum(p.citation_velocity for p in cell.papers) / len(cell.papers)
                )

    def find_gaps(self, min_adjacent_occupied: int = 2) -> list[GapCell]:
        """
        Find empty cells with at least N occupied adjacent cells.

        WHY ADJACENCY MATTERS:
        An empty cell where NO adjacent cells are occupied = nobody works
        in that area at all, probably for good reason (not feasible, not useful).

        An empty cell where 2+ adjacent cells are occupied = the method and
        problem are both active, but nobody has combined them. That's a
        publishable gap.

        'Adjacent' means sharing 2 of 3 axes:
        - Same method, different problem (same m, any p2≠p, same d)
        - Same problem, different method (any m2≠m, same p, same d)
        - Same method+problem, different dataset (same m, same p, any d2≠d)

        Args:
            min_adjacent_occupied: Minimum number of occupied adjacent cells
                required to flag an empty cell as a gap. Default 2.

        Returns:
            List of GapCell objects representing gaps, unsorted.
            Call scorer.score_gaps() to rank them.
        """
        all_keys = set(iter_product(self.methods, self.problems, self.datasets))
        occupied_keys = set(self.cells.keys())
        empty_keys = all_keys - occupied_keys

        gaps = []
        for key in empty_keys:
            m, p, d = key
            adjacent_count = 0

            # Same method, different problem (same dataset)
            for p2 in self.problems:
                if p2 != p and (m, p2, d) in occupied_keys:
                    adjacent_count += 1

            # Same problem, different method (same dataset)
            for m2 in self.methods:
                if m2 != m and (m2, p, d) in occupied_keys:
                    adjacent_count += 1

            # Same method+problem, different dataset
            for d2 in self.datasets:
                if d2 != d and (m, p, d2) in occupied_keys:
                    adjacent_count += 1

            if adjacent_count >= min_adjacent_occupied:
                gap = GapCell(method=m, problem=p, dataset=d)
                gap.is_occupied = False
                gaps.append(gap)

        return gaps

    def to_2d_summary(self) -> dict[tuple[str, str], int]:
        """
        Collapse the dataset dimension for a human-readable overview.

        Returns: {(method, problem): total_paper_count}

        WHY COLLAPSE DATASETS:
        A 3D matrix is hard to display. The 2D method × problem view
        highlights the most important structure — where methods have
        been applied and where they haven't. Dataset coverage is a
        secondary concern shown in individual gap cells.
        """
        summary: dict[tuple[str, str], int] = defaultdict(int)
        for (m, p, d), cell in self.cells.items():
            summary[(m, p)] += cell.paper_count
        return dict(summary)

    def to_serialisable(self) -> dict:
        """
        Serialize the 2D summary to a JSON-safe dict for session storage.

        Key format: "method|problem" (pipe-separated for readability).
        """
        summary = self.to_2d_summary()
        return {
            "axes": {
                "methods": sorted(self.methods),
                "problems": sorted(self.problems),
                "datasets": sorted(self.datasets),
            },
            "matrix_2d": {
                f"{m}|{p}": count
                for (m, p), count in summary.items()
            },
            "occupied_cells": len(self.cells),
            "total_possible_cells": len(self.methods) * len(self.problems) * len(self.datasets),
        }
