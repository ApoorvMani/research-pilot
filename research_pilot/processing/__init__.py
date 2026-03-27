"""Processing package — deduplication, classification, and BibTeX generation."""

from .dedup import deduplicate
from .bibtex import generate_bibtex, generate_bibtex_block
from .classifier import CLASSIFICATION_PROMPT, apply_classification_json

__all__ = [
    "deduplicate",
    "generate_bibtex",
    "generate_bibtex_block",
    "CLASSIFICATION_PROMPT",
    "apply_classification_json",
]
