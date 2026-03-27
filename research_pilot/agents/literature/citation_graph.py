"""
Citation chain graph builder using networkx.

WHY NETWORKX:
Already in the dependency list. Provides graph algorithms needed for
role classification (connected components, degree centrality) without
requiring a graph database or external service.

WHY A CITATION GRAPH:
The citation network visualises the intellectual lineage of a research
topic. It answers: who are the foundational papers everyone builds on?
Which papers are at the frontier? Where does our work fit? This is the
"citation chain graph" core feature in the spec.

OUTPUT FORMATS:
- JSON: machine-readable for session persistence and Claude prompt input
- Mermaid: human-readable diagram renderable in terminals and Markdown

WHY MERMAID:
Mermaid diagrams render natively in GitHub, Obsidian, and many markdown
viewers. They give researchers a visual map of the field without needing
a separate visualisation tool.
"""

from datetime import datetime, timezone

import networkx as nx

from .models import CitationEdge, CitationNode


def build_citation_graph(
    papers: list,    # list[Paper]
    summaries: list = None,  # list[PaperSummary]
) -> nx.DiGraph:
    """
    Build a directed citation graph from included papers.

    WHY DIRECTED:
    Citation direction matters: A → B means A cites B, which implies
    B is earlier and likely more foundational. Reversing the edge would
    lose this temporal and influence information.

    Nodes: one per paper, with attrs: year, citation_count, family, role.
    Edges: paper A → paper B if A cites B (inferred from sources metadata).

    Args:
        papers: Included papers from the filter/rank step.
        summaries: Optional PaperSummary objects with taxonomy_family set.

    Returns:
        Directed graph with nodes and edges attributed.
    """
    graph = nx.DiGraph()

    # Build lookup tables for cross-referencing
    paper_by_key: dict = {}
    paper_by_s2_id: dict = {}

    # Build family lookup from summaries
    family_by_key: dict = {}
    if summaries:
        for s in summaries:
            family_by_key[s.bibtex_key] = s.taxonomy_family

    for paper in papers:
        key = paper.bibtex_key or paper.unique_id()
        paper_by_key[key] = paper
        if paper.semantic_scholar_id:
            paper_by_s2_id[paper.semantic_scholar_id] = key

        graph.add_node(
            key,
            title=paper.title,
            year=paper.year or 0,
            citation_count=paper.citation_count or 0,
            family=family_by_key.get(key, ""),
            role="standard",  # will be overwritten by classify_node_roles()
        )

    # Add edges from sources metadata (S2 stores which papers a paper references)
    # Sources dict format: {"semantic_scholar": "s2_paper_id"}
    for paper in papers:
        source_key = paper.bibtex_key or paper.unique_id()
        sources = getattr(paper, "sources", {}) or {}
        # Look for citation links stored during snowballing or ingestion
        cited_ids = sources.get("cites", [])
        for cited_id in cited_ids:
            target_key = paper_by_s2_id.get(cited_id)
            if target_key and target_key != source_key:
                graph.add_edge(source_key, target_key, edge_type="cites")

    return graph


def classify_node_roles(graph: nx.DiGraph) -> dict[str, str]:
    """
    Classify each node in the citation graph by its structural role.

    WHY ROLE CLASSIFICATION:
    - foundational: Papers cited by 5+ others are must-cites. Missing them
      is a red flag for reviewers ("they didn't cite X?!").
    - frontier: Recent papers with no incoming citations are the cutting edge.
      Citing them shows awareness of the latest work.
    - bridge: Papers connecting otherwise separate clusters are interdisciplinary
      contributions — often underappreciated but highly relevant.
    - orphan: Disconnected papers may be from a different community or only
      tangentially relevant — worth flagging for manual review.

    Returns:
        Dict mapping bibtex_key → role string.
    """
    roles: dict[str, str] = {}
    current_year = datetime.now(timezone.utc).year
    twelve_months_ago = current_year - 1

    # Compute in-degree (how many included papers cite each node)
    in_degrees = dict(graph.in_degree())

    # Find clusters (weakly connected components) for bridge detection
    undirected = graph.to_undirected()
    components = list(nx.connected_components(undirected))
    component_map: dict[str, int] = {}
    for idx, component in enumerate(components):
        for node in component:
            component_map[node] = idx

    for node in graph.nodes():
        attrs = graph.nodes[node]
        year = attrs.get("year", 0)
        in_deg = in_degrees.get(node, 0)
        out_deg = graph.out_degree(node)

        # foundational: cited by 5+ other included papers
        if in_deg >= 5:
            roles[node] = "foundational"
            continue

        # frontier: published in the last 12 months AND no incoming citations
        if year >= twelve_months_ago and in_deg == 0:
            roles[node] = "frontier"
            continue

        # bridge: has neighbours in at least 2 different connected components
        neighbours = list(graph.predecessors(node)) + list(graph.successors(node))
        neighbour_components = {component_map.get(n) for n in neighbours}
        if len(neighbour_components) >= 2:
            roles[node] = "bridge"
            continue

        # orphan: no connections to any other included paper
        if in_deg == 0 and out_deg == 0:
            roles[node] = "orphan"
            continue

        roles[node] = "standard"

    # Write roles back into node attributes
    for node, role in roles.items():
        graph.nodes[node]["role"] = role

    return roles


def graph_to_json(graph: nx.DiGraph) -> dict:
    """
    Serialise the citation graph to a JSON-safe dict.

    WHY JSON SERIALISATION:
    The graph is stored in the LiteratureSession for persistence and
    passed to the CITATION_GRAPH_PROMPT as context for Claude's analysis.
    networkx graphs are not natively JSON-serialisable.
    """
    nodes = []
    for node, attrs in graph.nodes(data=True):
        nodes.append({
            "bibtex_key": node,
            "title": attrs.get("title", ""),
            "year": attrs.get("year", 0),
            "citations": attrs.get("citation_count", 0),
            "family": attrs.get("family", ""),
            "role": attrs.get("role", "standard"),
        })

    edges = []
    for from_key, to_key, attrs in graph.edges(data=True):
        edges.append({
            "from": from_key,
            "to": to_key,
            "type": attrs.get("edge_type", "cites"),
        })

    return {
        "nodes": nodes,
        "edges": edges,
        "stats": {
            "node_count": graph.number_of_nodes(),
            "edge_count": graph.number_of_edges(),
            "foundational": sum(1 for _, d in graph.nodes(data=True) if d.get("role") == "foundational"),
            "frontier": sum(1 for _, d in graph.nodes(data=True) if d.get("role") == "frontier"),
            "bridge": sum(1 for _, d in graph.nodes(data=True) if d.get("role") == "bridge"),
            "orphan": sum(1 for _, d in graph.nodes(data=True) if d.get("role") == "orphan"),
        },
    }


def graph_to_mermaid(graph: nx.DiGraph) -> str:
    """
    Render the citation graph as a Mermaid diagram string.

    WHY MERMAID:
    Mermaid renders in GitHub READMEs, Obsidian, and many markdown viewers.
    It gives researchers a visual map of the citation network without
    requiring a separate visualisation tool or running matplotlib.

    Uses left-to-right layout (LR) because citation graphs are typically
    wider than tall (many papers at the frontier, few foundational roots).
    """
    if graph.number_of_nodes() == 0:
        return "graph LR\n    empty[No papers in graph]"

    lines = ["graph LR"]

    # Role → shape mapping for Mermaid syntax
    role_shapes = {
        "foundational": ("((", "))"),   # circle
        "frontier": ("[", "]"),          # rectangle (default)
        "bridge": ("{", "}"),            # diamond
        "orphan": ("([", "])"),          # stadium
        "standard": ("[", "]"),          # rectangle
    }

    # Sanitise node IDs (Mermaid doesn't like special chars)
    def safe_id(key: str) -> str:
        return key.replace("-", "_").replace(".", "_").replace(" ", "_")[:30]

    # Add nodes with labels showing title snippet + year
    for node, attrs in graph.nodes(data=True):
        nid = safe_id(node)
        title_short = attrs.get("title", node)[:30]
        year = attrs.get("year", "")
        role = attrs.get("role", "standard")
        open_shape, close_shape = role_shapes.get(role, ("[", "]"))
        label = f"{title_short}\\n{year}"
        lines.append(f"    {nid}{open_shape}\"{label}\"{close_shape}")

    # Add edges
    for from_key, to_key in graph.edges():
        lines.append(f"    {safe_id(from_key)} --> {safe_id(to_key)}")

    # Legend
    lines.append("")
    lines.append("    %% Legend:")
    lines.append("    %% (( )) = foundational | [ ] = standard | { } = bridge")
    lines.append("    %% ([ ]) = orphan | frontier nodes have square brackets")

    return "\n".join(lines)


def papers_to_citation_nodes(graph: nx.DiGraph) -> list[CitationNode]:
    """Convert graph nodes to CitationNode dataclass instances for session storage."""
    nodes = []
    for node, attrs in graph.nodes(data=True):
        nodes.append(CitationNode(
            bibtex_key=node,
            title=attrs.get("title", ""),
            year=attrs.get("year", 0),
            citation_count=attrs.get("citation_count", 0),
            family=attrs.get("family", ""),
            role=attrs.get("role", "standard"),
        ))
    return nodes


def edges_to_citation_edges(graph: nx.DiGraph) -> list[CitationEdge]:
    """Convert graph edges to CitationEdge dataclass instances for session storage."""
    edges = []
    for from_key, to_key, attrs in graph.edges(data=True):
        edges.append(CitationEdge(
            from_key=from_key,
            to_key=to_key,
            edge_type=attrs.get("edge_type", "cites"),
        ))
    return edges
