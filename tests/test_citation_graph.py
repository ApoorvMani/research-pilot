"""
Tests for citation graph builder (research_pilot/agents/literature/citation_graph.py).

WHY A SYNTHETIC 5-NODE GRAPH:
A small, hand-crafted graph lets us verify role classification deterministically.
We know exactly which nodes should be foundational/frontier/bridge/orphan
because we control the structure.

GRAPH STRUCTURE USED IN TESTS:
  A (2019, 100 citations) ← B (2022, 20 citations)
  A ← C (2022, 15 citations)
  A ← D (2022, 10 citations)
  A ← E (2023, 5 citations)
  F (2024, 0 citations) — isolated orphan

  A should be foundational (4 incoming edges from B, C, D, E)
  F should be orphan (no edges)
  Recent nodes with no incoming: G (2024, just published)
"""

import unittest
from datetime import datetime, timezone

import networkx as nx

from research_pilot.agents.literature.citation_graph import (
    build_citation_graph,
    classify_node_roles,
    edges_to_citation_edges,
    graph_to_json,
    graph_to_mermaid,
    papers_to_citation_nodes,
)
from research_pilot.models.paper import Domain, Paper


def make_paper(
    title: str,
    s2_id: str,
    year: int,
    cite_count: int = 0,
    bib_key: str | None = None,
) -> Paper:
    """Helper: create a Paper for graph testing."""
    key = bib_key or f"author{year}{title.split()[0].lower()}"
    return Paper(
        title=title,
        authors=["Test Author"],
        year=year,
        semantic_scholar_id=s2_id,
        bibtex_key=key,
        citation_count=cite_count,
        domain=Domain.AI_ML,
    )


def build_test_graph() -> tuple[nx.DiGraph, dict[str, Paper]]:
    """
    Build a synthetic 5-node citation graph for deterministic testing.

    Structure:
      B cites A (A is foundational)
      C cites A
      D cites A
      E cites A
      F is isolated (orphan)

    Returns (graph, papers_by_key).
    """
    current_year = datetime.now(timezone.utc).year
    papers = {
        "A": make_paper("Foundational Paper A", "s2-A", year=2019, cite_count=100, bib_key="pA"),
        "B": make_paper("Paper B", "s2-B", year=2022, cite_count=20, bib_key="pB"),
        "C": make_paper("Paper C", "s2-C", year=2022, cite_count=15, bib_key="pC"),
        "D": make_paper("Paper D", "s2-D", year=2022, cite_count=10, bib_key="pD"),
        "E": make_paper("Paper E", "s2-E", year=2022, cite_count=5, bib_key="pE"),
        "F": make_paper("Orphan Paper F", "s2-F", year=2020, cite_count=0, bib_key="pF"),
        "G": make_paper("Frontier Paper G", "s2-G", year=current_year, cite_count=0, bib_key="pG"),
    }

    graph = build_citation_graph(list(papers.values()))

    # Manually add edges (B, C, D, E all cite A)
    graph.add_edge("pB", "pA", edge_type="cites")
    graph.add_edge("pC", "pA", edge_type="cites")
    graph.add_edge("pD", "pA", edge_type="cites")
    graph.add_edge("pE", "pA", edge_type="cites")
    # Also connect B → C to create a chain
    graph.add_edge("pB", "pC", edge_type="cites")

    return graph, papers


class TestBuildCitationGraph(unittest.TestCase):
    """Tests for build_citation_graph()."""

    def test_nodes_created_for_all_papers(self):
        """Every paper should become a node in the graph."""
        papers = [
            make_paper("Paper 1", "s1", 2022, bib_key="p1"),
            make_paper("Paper 2", "s2", 2022, bib_key="p2"),
        ]
        graph = build_citation_graph(papers)
        assert graph.number_of_nodes() == 2
        assert "p1" in graph.nodes
        assert "p2" in graph.nodes

    def test_node_attributes_set(self):
        """Nodes should have title, year, citation_count, role attributes."""
        papers = [make_paper("Test Paper", "s1", 2023, cite_count=42, bib_key="tp")]
        graph = build_citation_graph(papers)
        attrs = graph.nodes["tp"]
        assert attrs["title"] == "Test Paper"
        assert attrs["year"] == 2023
        assert attrs["citation_count"] == 42
        assert attrs["role"] == "standard"  # default before classification

    def test_directed_graph(self):
        """The citation graph must be a directed graph."""
        graph = build_citation_graph([make_paper("P", "s1", 2022, bib_key="p")])
        assert isinstance(graph, nx.DiGraph)

    def test_empty_papers_returns_empty_graph(self):
        """Empty paper list should produce an empty graph."""
        graph = build_citation_graph([])
        assert graph.number_of_nodes() == 0
        assert graph.number_of_edges() == 0


class TestClassifyNodeRoles(unittest.TestCase):
    """Tests for classify_node_roles()."""

    def setUp(self):
        self.graph, self.papers = build_test_graph()

    def test_foundational_node(self):
        """
        Paper A is cited by B, C, D, E (4 incoming edges).
        WHY 5+: spec says foundational = cited by 5+ included papers.
        With only 4, A should be standard unless we lower the threshold.

        We add one more citing paper to push it over 5.
        """
        # Add a 5th citer to make A truly foundational
        h = make_paper("Paper H", "s2-H", year=2021, cite_count=8, bib_key="pH")
        self.graph.add_node("pH", title="Paper H", year=2021, citation_count=8, family="", role="standard")
        self.graph.add_edge("pH", "pA", edge_type="cites")

        roles = classify_node_roles(self.graph)
        assert roles["pA"] == "foundational", f"Expected foundational, got {roles['pA']}"

    def test_orphan_node(self):
        """Paper F has no edges — should be classified as orphan."""
        roles = classify_node_roles(self.graph)
        assert roles["pF"] == "orphan", f"Expected orphan, got {roles['pF']}"

    def test_frontier_node(self):
        """Paper G was published this year with no incoming edges — frontier."""
        roles = classify_node_roles(self.graph)
        assert roles["pG"] == "frontier", f"Expected frontier, got {roles['pG']}"

    def test_roles_written_to_node_attrs(self):
        """classify_node_roles should update node attributes in-place."""
        classify_node_roles(self.graph)
        for node, attrs in self.graph.nodes(data=True):
            assert "role" in attrs, f"Node {node} missing 'role' attribute"
            assert attrs["role"] in {"foundational", "frontier", "bridge", "orphan", "standard"}


class TestGraphToJson(unittest.TestCase):
    """Tests for graph_to_json()."""

    def test_json_has_required_keys(self):
        """JSON output must have nodes, edges, and stats keys."""
        graph, _ = build_test_graph()
        data = graph_to_json(graph)
        assert "nodes" in data
        assert "edges" in data
        assert "stats" in data

    def test_node_count_correct(self):
        """Stats node_count should match actual graph node count."""
        graph, papers = build_test_graph()
        data = graph_to_json(graph)
        assert data["stats"]["node_count"] == len(papers)

    def test_all_nodes_have_bibtex_key(self):
        """Every node in JSON output should have a bibtex_key."""
        graph, _ = build_test_graph()
        data = graph_to_json(graph)
        for node in data["nodes"]:
            assert "bibtex_key" in node
            assert node["bibtex_key"]


class TestGraphToMermaid(unittest.TestCase):
    """Tests for graph_to_mermaid()."""

    def test_mermaid_starts_with_graph_lr(self):
        """Mermaid output must start with 'graph LR' for left-right layout."""
        graph, _ = build_test_graph()
        mermaid = graph_to_mermaid(graph)
        assert mermaid.startswith("graph LR")

    def test_mermaid_contains_arrows_for_edges(self):
        """Edges should be rendered as '-->' in Mermaid syntax."""
        graph, _ = build_test_graph()
        graph.add_edge("pB", "pA", edge_type="cites")
        mermaid = graph_to_mermaid(graph)
        assert "-->" in mermaid

    def test_empty_graph_returns_valid_mermaid(self):
        """Empty graph should return valid Mermaid without errors."""
        empty_graph = nx.DiGraph()
        mermaid = graph_to_mermaid(empty_graph)
        assert "graph LR" in mermaid


class TestDataclassConversion(unittest.TestCase):
    """Tests for papers_to_citation_nodes and edges_to_citation_edges."""

    def test_citation_nodes_from_graph(self):
        """papers_to_citation_nodes should return one CitationNode per graph node."""
        graph, papers = build_test_graph()
        classify_node_roles(graph)
        nodes = papers_to_citation_nodes(graph)
        assert len(nodes) == len(papers)
        for node in nodes:
            assert node.bibtex_key
            assert node.role in {"foundational", "frontier", "bridge", "orphan", "standard"}

    def test_citation_edges_from_graph(self):
        """edges_to_citation_edges should return CitationEdge for each graph edge."""
        graph, _ = build_test_graph()
        edges = edges_to_citation_edges(graph)
        assert len(edges) == graph.number_of_edges()
        for edge in edges:
            assert edge.from_key
            assert edge.to_key
            assert edge.edge_type == "cites"


if __name__ == "__main__":
    unittest.main()
