"""
IEEE-compatible BibTeX generator.

WHY IEEE FORMAT SPECIFICALLY:
IEEEtran.bst (the bibliography style used with IEEEtran.cls) is strict
about entry types and field ordering. Using the wrong entry type (@misc
for a conference paper) or wrong author format ('Last, First' instead of
'First Last') causes IEEEtran to produce malformed citations.

KEY RULES:
- @inproceedings for conference and workshop papers
- @article for journal papers
- @misc for preprints, tech reports, and everything else
- Author names in 'First Last and First Last' format (never 'Last, First')
- Key format: firstauthorsurname + year + first_content_word
"""

import re

from ..models.paper import Paper


def generate_bibtex(paper: Paper) -> str:
    """
    Generate IEEE-compatible BibTeX entry from a Paper object.

    Sets paper.bibtex_key and paper.bibtex_entry as side effects,
    then returns the BibTeX string for direct use.
    """
    entry_type, venue_field = _entry_type(paper)
    key = _make_key(paper)

    authors_str = " and ".join(paper.authors) if paper.authors else "Unknown"

    lines = [f"@{entry_type}{{{key},"]
    lines.append(f'  author = {{{authors_str}}},')
    lines.append(f'  title = {{{{{paper.title}}}}},')  # double-braced to preserve case

    if paper.venue and venue_field:
        lines.append(f'  {venue_field} = {{{paper.venue}}},')

    lines.append(f'  year = {{{paper.year}}},')

    if paper.doi:
        lines.append(f'  doi = {{{paper.doi}}},')

    if paper.arxiv_id:
        lines.append(f'  note = {{arXiv:{paper.arxiv_id}}},')

    if paper.url and not paper.doi:
        lines.append(f'  url = {{{paper.url}}},')

    lines.append("}")

    bibtex = "\n".join(lines)
    paper.bibtex_key = key
    paper.bibtex_entry = bibtex
    return bibtex


def generate_bibtex_block(papers: list[Paper]) -> str:
    """
    Generate a complete .bib file content for a list of papers.
    Deduplicates by bibtex_key, appending _2 _3 etc. on collision.
    """
    seen_keys: dict[str, int] = {}
    entries: list[str] = []

    for paper in papers:
        entry = generate_bibtex(paper)
        key = paper.bibtex_key

        if key in seen_keys:
            seen_keys[key] += 1
            suffix = seen_keys[key]
            new_key = f"{key}_{suffix}"
            # Replace the key in the entry
            entry = entry.replace(f"{{{key},", f"{{{new_key},", 1)
            paper.bibtex_key = new_key
        else:
            seen_keys[key] = 1

        entries.append(entry)

    return "\n\n".join(entries)


def _entry_type(paper: Paper) -> tuple[str, str]:
    """
    Determine BibTeX entry type and venue field name from venue_type.

    WHY THESE MAPPINGS:
    IEEEtran renders @inproceedings with 'In Proc. ...' prefix.
    @article is for peer-reviewed journals (volume/number fields).
    @misc catches preprints and anything we can't classify confidently.
    """
    vt = paper.venue_type or ""
    if vt in ("conference", "workshop"):
        return "inproceedings", "booktitle"
    elif vt == "journal":
        return "article", "journal"
    else:
        return "misc", "howpublished"


def _make_key(paper: Paper) -> str:
    """
    Generate BibTeX key: firstauthorsurname + year + first_title_word.

    Examples: zhang2023hallucination, manakul2023selfcheckgpt, unknown2024attention
    """
    if paper.authors:
        surname = paper.authors[0].split()[-1].lower()
        surname = re.sub(r'[^a-z0-9]', '', surname)
    else:
        surname = "unknown"

    year = str(paper.year) if paper.year else "0000"

    # First meaningful word of the title (skip articles/prepositions)
    skip = {"a", "an", "the", "on", "in", "of", "for", "and", "or", "with"}
    words = paper.title.lower().split()
    first_word = next(
        (re.sub(r'[^a-z0-9]', '', w) for w in words if w not in skip and re.sub(r'[^a-z0-9]', '', w)),
        "untitled"
    )

    return f"{surname}{year}{first_word}"
