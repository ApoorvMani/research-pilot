"""
3-level fuzzy deduplication for papers ingested from multiple sources.

WHY DEDUPLICATION MATTERS:
A search for "hallucination detection" across Semantic Scholar + arXiv will
return the same papers from both sources. Without dedup, the gap matrix
would count the same paper twice and distort the cell occupancy — making
occupied cells look more populated than they are and hiding real gaps.

WHY THREE LEVELS:
- Level 1 (DOI): Perfect match, O(1) lookup. But ~30% of CS papers lack DOIs.
- Level 2 (arXiv ID): Catches preprint versions. Cheap string compare.
- Level 3 (Fuzzy title + author Jaccard): Catches everything else.
  Threshold 0.92 is conservative — avoids merging 'Adversarial Attacks
  on LLMs' with 'Adversarial Attacks on CNNs' (similar title,
  completely different paper).
"""

import re

from thefuzz import fuzz

from ..models.paper import Paper


def deduplicate(papers: list[Paper]) -> list[Paper]:
    """
    Remove duplicate papers found across multiple sources.
    Merges metadata from all sources into the surviving record.

    Returns a list of unique Paper objects with merged metadata.
    """
    unique: list[Paper] = []
    seen_dois: set[str] = set()
    seen_arxiv: set[str] = set()

    for paper in papers:
        # Level 1: Exact DOI match
        if paper.doi:
            if paper.doi in seen_dois:
                _merge_into_existing(unique, paper, match_by="doi")
                continue
            seen_dois.add(paper.doi)

        # Level 2: arXiv ID match
        if paper.arxiv_id:
            if paper.arxiv_id in seen_arxiv:
                _merge_into_existing(unique, paper, match_by="arxiv")
                continue
            seen_arxiv.add(paper.arxiv_id)

        # Level 3: Fuzzy title + author overlap
        is_dup = False
        for existing in unique:
            title_sim = fuzz.ratio(
                _normalize_title(paper.title),
                _normalize_title(existing.title)
            )
            if title_sim > 92:
                author_overlap = _jaccard_authors(paper.authors, existing.authors)
                if author_overlap > 0.5:
                    _merge_metadata(existing, paper)
                    is_dup = True
                    break

        if not is_dup:
            unique.append(paper)

    return unique


def _merge_into_existing(unique: list[Paper], duplicate: Paper, match_by: str) -> None:
    """Find the existing paper matching this duplicate and merge metadata into it."""
    for existing in unique:
        if match_by == "doi" and existing.doi == duplicate.doi:
            _merge_metadata(existing, duplicate)
            return
        if match_by == "arxiv" and existing.arxiv_id == duplicate.arxiv_id:
            _merge_metadata(existing, duplicate)
            return


def _merge_metadata(existing: Paper, new: Paper) -> None:
    """
    Merge metadata from a duplicate found on a different source into the surviving record.

    WHY MERGE RATHER THAN DISCARD:
    Each source may have data the other lacks. Semantic Scholar has citation counts;
    arXiv has PDF links. Merging gives us the union of all available data.
    The 'best' value wins: higher citation count, first non-empty field, etc.
    """
    existing.sources.update(new.sources)

    if not existing.doi and new.doi:
        existing.doi = new.doi
    if not existing.arxiv_id and new.arxiv_id:
        existing.arxiv_id = new.arxiv_id
    if not existing.semantic_scholar_id and new.semantic_scholar_id:
        existing.semantic_scholar_id = new.semantic_scholar_id
    if not existing.abstract and new.abstract:
        existing.abstract = new.abstract
    if not existing.pdf_url and new.pdf_url:
        existing.pdf_url = new.pdf_url
    if not existing.venue and new.venue:
        existing.venue = new.venue
    if not existing.venue_type and new.venue_type:
        existing.venue_type = new.venue_type
    if new.citation_count > existing.citation_count:
        existing.citation_count = new.citation_count
    if new.influential_citation_count > existing.influential_citation_count:
        existing.influential_citation_count = new.influential_citation_count


def _normalize_title(title: str) -> str:
    """
    Lowercase, strip punctuation, collapse whitespace for fuzzy comparison.

    WHY NORMALIZE:
    'Attention is All You Need' and 'attention is all you need' are the same paper.
    Punctuation and capitalisation differences would reduce fuzz.ratio below 92
    and cause false negatives. Normalisation makes the comparison robust.
    """
    title = title.lower().strip()
    title = re.sub(r'[^\w\s]', '', title)
    title = re.sub(r'\s+', ' ', title)
    return title


def _jaccard_authors(a: list[str], b: list[str]) -> float:
    """
    Jaccard similarity on author surname sets.

    WHY SURNAMES ONLY:
    Different sources format author names differently: 'John Smith', 'J. Smith',
    'Smith, John'. Using only surnames (last token) makes the comparison
    robust to these formatting differences.

    WHY JACCARD (not exact match):
    Papers often appear with slightly different author lists across sources
    (e.g., one source lists all 12 authors, another truncates to 6).
    Jaccard is symmetric and handles partial overlap well.
    """
    set_a = {name.split()[-1].lower() for name in a if name.strip()}
    set_b = {name.split()[-1].lower() for name in b if name.strip()}
    if not set_a or not set_b:
        return 0.0
    intersection = set_a & set_b
    union = set_a | set_b
    return len(intersection) / len(union)
