"""
Local utilities for ResearchPilot — zero API calls.
Handles mechanical tasks: BibTeX generation, deduplication, trends, citation graphs.
"""
import json
from collections import Counter
from pathlib import Path

import bibtexparser
import networkx as nx
import pandas as pd
from bibtexparser.bibdatabase import BibDatabase
from bibtexparser.bwriter import BibTexWriter
from thefuzz import fuzz


# ==============================================================================
# SECTION 1: BibTeX generation (zero API calls)
# ==============================================================================

def generate_bibtex(papers: list[dict]) -> str:
    """
    Generate a .bib file string from a list of paper dicts.
    Each dict should have: title, authors (list), year, venue, arxiv_id, doi, url

    Produces a valid .bib entry for each paper.
    Zero model calls — pure formatting.
    """
    db = BibDatabase()
    for paper in papers:
        authors = paper.get("authors", ["Unknown"])
        first_author = authors[0].split()[-1].lower() if authors else "unknown"
        year = str(paper.get("year", "0000"))
        title_word = paper.get("title", "untitled").split()[0].lower()
        title_word = "".join(c for c in title_word if c.isalpha())
        citekey = f"{first_author}{year}{title_word}"

        entry = {
            "ENTRYTYPE": "article",
            "ID": citekey,
            "title": paper.get("title", ""),
            "author": " and ".join(paper.get("authors", [])),
            "year": year,
            "journal": paper.get("venue", "arXiv preprint"),
        }
        if paper.get("arxiv_id"):
            entry["eprint"] = paper["arxiv_id"]
            entry["archivePrefix"] = "arXiv"
        if paper.get("doi"):
            entry["doi"] = paper["doi"]
        if paper.get("url"):
            entry["url"] = paper["url"]

        db.entries.append(entry)

    writer = BibTexWriter()
    return bibtexparser.dumps(db, writer)


def save_bibtex(papers: list[dict], output_path: str) -> str:
    """Write .bib file and return the path."""
    bib_str = generate_bibtex(papers)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(bib_str)
    return output_path


# ==============================================================================
# SECTION 2: Deduplication (zero API calls)
# ==============================================================================

def deduplicate_papers(papers: list[dict], threshold: int = 88) -> list[dict]:
    """
    Remove duplicate papers using fuzzy title matching.
    threshold=88 means 88% string similarity = same paper.

    Prefers the entry with more metadata (abstract, DOI, etc.).
    Zero model calls.
    """
    if not papers:
        return []

    seen: list[dict] = []
    for paper in papers:
        title = paper.get("title", "").lower().strip()
        is_dup = False
        for existing in seen:
            existing_title = existing.get("title", "").lower().strip()
            score = fuzz.ratio(title, existing_title)
            if score >= threshold:
                if _richness(paper) > _richness(existing):
                    seen[seen.index(existing)] = paper
                is_dup = True
                break
        if not is_dup:
            seen.append(paper)
    return seen


def _richness(paper: dict) -> int:
    """Score a paper dict by how much metadata it has."""
    score = 0
    if paper.get("abstract"):
        score += 3
    if paper.get("doi"):
        score += 2
    if paper.get("year"):
        score += 1
    if paper.get("authors"):
        score += 1
    if paper.get("venue"):
        score += 1
    return score


# ==============================================================================
# SECTION 3: Trend detection (zero API calls)
# ==============================================================================

def detect_publication_trends(papers: list[dict]) -> dict:
    """
    Analyse publication date distribution.
    Returns: papers_per_year, peak_year, recent_surge (bool),
             top_venues, median_citations
    Zero model calls — pure pandas.
    """
    if not papers:
        return {}

    years = [p.get("year") for p in papers if p.get("year")]
    venues = [p.get("venue") for p in papers if p.get("venue")]
    citations = [p.get("citation_count", 0) for p in papers]

    year_counts = Counter(years)
    recent_years = sorted(year_counts.keys())[-3:] if year_counts else []
    older_years = sorted(year_counts.keys())[:-3] if len(year_counts) > 3 else []

    recent_avg = sum(year_counts[y] for y in recent_years) / max(len(recent_years), 1)
    older_avg = sum(year_counts[y] for y in older_years) / max(len(older_years), 1)
    recent_surge = recent_avg > (older_avg * 1.5) if older_avg > 0 else False

    return {
        "papers_per_year": dict(sorted(year_counts.items())),
        "peak_year": max(year_counts, key=year_counts.get) if year_counts else None,
        "recent_surge": recent_surge,
        "top_venues": [v for v, _ in Counter(venues).most_common(5)],
        "median_citations": sorted(citations)[len(citations) // 2] if citations else 0,
        "total_papers": len(papers),
    }


# ==============================================================================
# SECTION 4: Citation graph (zero API calls)
# ==============================================================================

def build_citation_graph(papers: list[dict],
                         citation_edges: list[tuple[str, str]]) -> dict:
    """
    Build a citation graph from paper IDs and edge pairs.
    papers: list of dicts with 'paper_id' and 'title'
    citation_edges: list of (citing_id, cited_id) tuples

    Returns a dict with:
      - most_cited: paper_id of highest in-degree node
      - frontier: paper_ids with no successors (newest work)
      - bridges: paper_ids that connect otherwise disconnected clusters
      - graph_json: serialisable dict for storage
    Zero model calls — pure networkx.
    """
    G = nx.DiGraph()
    for paper in papers:
        G.add_node(paper["paper_id"], title=paper.get("title", ""))
    for src, dst in citation_edges:
        G.add_edge(src, dst)

    most_cited = max(G.nodes(), key=lambda n: G.in_degree(n)) if G.nodes() else None

    frontier = [n for n in G.nodes() if G.out_degree(n) == 0]

    G_undirected = G.to_undirected()
    try:
        bridge_nodes = list(nx.articulation_points(G_undirected))
    except Exception:
        bridge_nodes = []

    return {
        "most_cited": most_cited,
        "frontier_papers": frontier[:10],
        "bridge_papers": bridge_nodes[:5],
        "node_count": G.number_of_nodes(),
        "edge_count": G.number_of_edges(),
        "graph_json": nx.node_link_data(G),
    }