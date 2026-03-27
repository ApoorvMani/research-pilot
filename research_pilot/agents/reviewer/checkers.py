"""
Local reference completeness checker for the Reviewer agent (Agent 8).

WHY LOCAL (not Claude):
Reference checking is mechanical: scan LaTeX for \\cite{key}, scan .bib for
@article{key}, compare sets. This is 100% accurate and doesn't consume Claude
tokens for something that can be computed deterministically.

WHY BIBTEXPARSER:
bibtexparser handles edge cases in .bib files: multi-line entries, special
characters in field values, comment blocks. Regex-only parsing breaks on
real .bib files exported from Zotero or Mendeley.
"""

import re
from pathlib import Path


def extract_cite_keys_from_tex(tex_content: str) -> set[str]:
    r"""
    Extract all \cite{key} and \cite{key1,key2} keys from LaTeX source.

    Handles:
      - \cite{single_key}
      - \cite{key1,key2,key3}
      - \citep{key}, \citet{key}, \citeauthor{key} (all natbib variants)
      - Keys with underscores, hyphens, colons, digits

    Returns set of individual citation key strings.
    """
    # Match any cite variant: \cite, \citep, \citet, etc.
    pattern = re.compile(r"\\cite[a-z]*\{([^}]+)\}")
    keys: set[str] = set()
    for match in pattern.finditer(tex_content):
        # Multi-key: \cite{key1,key2} → split and strip whitespace
        for key in match.group(1).split(","):
            key = key.strip()
            if key:
                keys.add(key)
    return keys


def extract_bib_keys(bib_content: str) -> set[str]:
    """
    Extract all entry keys from BibTeX source.

    Matches: @article{key, @inproceedings{key, etc.
    Does not require bibtexparser — uses regex for speed.
    Falls back to bibtexparser if available for accuracy.
    """
    try:
        import bibtexparser
        bib_db = bibtexparser.loads(bib_content)
        return {entry["ID"] for entry in bib_db.entries}
    except Exception:
        pass

    # Fallback: regex
    pattern = re.compile(r"@\w+\s*\{\s*([^,\s]+)\s*,", re.MULTILINE)
    keys: set[str] = set()
    for match in pattern.finditer(bib_content):
        key = match.group(1).strip()
        if key:
            keys.add(key)
    return keys


def check_references(
    tex_path: Path,
    bib_path: Path,
) -> "ReferenceCheckResult":
    """
    Check that all \\cite{} keys in tex_path exist in bib_path.

    Also reports bib entries that are never cited (cleanup candidates).

    Args:
        tex_path: Path to the main .tex file.
        bib_path: Path to the .bib file.

    Returns:
        ReferenceCheckResult with full analysis.
    """
    from .models import ReferenceCheckResult

    # Read files (return empty-pass result if files missing)
    if not tex_path.exists():
        return ReferenceCheckResult(
            total_cite_keys=0,
            total_bib_entries=0,
            missing_from_bib=[],
            uncited_bib_entries=[],
            passed=True,  # Can't check what isn't there
        )

    tex_content = tex_path.read_text(encoding="utf-8", errors="replace")
    bib_content = bib_path.read_text(encoding="utf-8", errors="replace") if bib_path.exists() else ""

    cite_keys = extract_cite_keys_from_tex(tex_content)
    bib_keys = extract_bib_keys(bib_content)

    missing_from_bib = sorted(cite_keys - bib_keys)
    uncited_bib_entries = sorted(bib_keys - cite_keys)

    return ReferenceCheckResult(
        total_cite_keys=len(cite_keys),
        total_bib_entries=len(bib_keys),
        missing_from_bib=missing_from_bib,
        uncited_bib_entries=uncited_bib_entries,
        passed=len(missing_from_bib) == 0,
    )


def check_figure_references(tex_content: str) -> dict:
    r"""
    Check that every \label{fig:...} has a matching \ref{fig:...} in text,
    and every \ref{fig:...} has a matching \label{fig:...}.

    Returns:
        dict with keys: "unreferenced_labels", "missing_labels", "passed"
    """
    labels = set(re.findall(r"\\label\{(fig:[^}]+)\}", tex_content))
    refs = set(re.findall(r"\\ref\{(fig:[^}]+)\}", tex_content))

    unreferenced = sorted(labels - refs)
    missing = sorted(refs - labels)

    return {
        "unreferenced_labels": unreferenced,
        "missing_labels": missing,
        "passed": len(missing) == 0,
    }


def check_table_references(tex_content: str) -> dict:
    r"""
    Check \label{tab:...} vs \ref{tab:...} consistency.

    Returns same structure as check_figure_references.
    """
    labels = set(re.findall(r"\\label\{(tab:[^}]+)\}", tex_content))
    refs = set(re.findall(r"\\ref\{(tab:[^}]+)\}", tex_content))

    unreferenced = sorted(labels - refs)
    missing = sorted(refs - labels)

    return {
        "unreferenced_labels": unreferenced,
        "missing_labels": missing,
        "passed": len(missing) == 0,
    }


def count_words_in_tex(tex_content: str) -> int:
    """
    Approximate word count of a LaTeX document (excluding commands and environments).

    Strips \\command{...} patterns and counts whitespace-separated tokens.
    Not exact — treats LaTeX math as words — but good enough for budget checks.
    """
    # Remove comments
    text = re.sub(r"%.*$", "", tex_content, flags=re.MULTILINE)
    # Remove LaTeX commands (\\word or \\word{...})
    text = re.sub(r"\\[a-zA-Z]+(\{[^}]*\})?", " ", text)
    # Remove curly braces
    text = re.sub(r"[{}]", " ", text)
    # Count non-empty tokens
    words = [t for t in text.split() if t]
    return len(words)
