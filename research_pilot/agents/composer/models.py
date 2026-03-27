"""
Data models for the Paper Composer agent (Agent 7).

WHY PER-SECTION DATACLASSES:
Each section of an IEEE paper has different required fields. Storing them
in typed dataclasses (rather than a flat dict) catches missing content
at parse time and makes it easy for the assembler to validate completeness
before attempting LaTeX compilation.

WHY LATEX_CONTENT VS PROSE:
We store both the raw prose (for re-generation) and the formatted LaTeX
(for assembly). This allows sections to be individually regenerated without
re-running the full pipeline.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class PaperSection:
    """
    A single section of the paper with its LaTeX content.

    Fields:
        name: Human-readable section name ("Abstract", "Introduction", etc.)
        latex_content: Full LaTeX content for this section (may include \\section{}).
        word_count: Approximate word count (for budget tracking).
        status: "pending", "draft", "approved"
    """
    name: str
    latex_content: str = ""
    word_count: int = 0
    status: str = "pending"

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "latex_content": self.latex_content,
            "word_count": self.word_count,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "PaperSection":
        return cls(
            name=d["name"],
            latex_content=d.get("latex_content", ""),
            word_count=d.get("word_count", 0),
            status=d.get("status", "pending"),
        )


@dataclass
class PaperManuscript:
    """
    Complete IEEE paper manuscript — all 9 sections.

    WHY 9 SECTIONS:
    IEEE conference papers follow a fixed structure: Abstract + 8 body sections.
    Having each section typed separately prevents the common mistake of
    generating everything in one shot (which produces mediocre output) and
    instead forces careful section-by-section generation.

    Section order follows IEEEtran.cls conventions.
    """
    session_id: str
    title: str = ""
    authors: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)

    # The 9 sections, in order
    abstract: PaperSection = field(default_factory=lambda: PaperSection("Abstract"))
    introduction: PaperSection = field(default_factory=lambda: PaperSection("Introduction"))
    related_work: PaperSection = field(default_factory=lambda: PaperSection("Related Work"))
    methodology: PaperSection = field(default_factory=lambda: PaperSection("Methodology"))
    experimental_setup: PaperSection = field(default_factory=lambda: PaperSection("Experimental Setup"))
    results: PaperSection = field(default_factory=lambda: PaperSection("Results"))
    discussion: PaperSection = field(default_factory=lambda: PaperSection("Discussion"))
    conclusion: PaperSection = field(default_factory=lambda: PaperSection("Conclusion"))
    future_work: PaperSection = field(default_factory=lambda: PaperSection("Future Work"))

    # Paths written during assembly
    bib_file: str = ""
    output_dir: str = ""

    def all_sections(self) -> list[PaperSection]:
        """Return sections in paper order."""
        return [
            self.abstract,
            self.introduction,
            self.related_work,
            self.methodology,
            self.experimental_setup,
            self.results,
            self.discussion,
            self.conclusion,
            self.future_work,
        ]

    def pending_sections(self) -> list[PaperSection]:
        """Return sections that have not yet been drafted."""
        return [s for s in self.all_sections() if s.status == "pending"]

    def draft_sections(self) -> list[PaperSection]:
        """Return sections that have been drafted but not approved."""
        return [s for s in self.all_sections() if s.status == "draft"]

    def approved_sections(self) -> list[PaperSection]:
        """Return fully approved sections."""
        return [s for s in self.all_sections() if s.status == "approved"]

    def is_complete(self) -> bool:
        """True when all 9 sections have been drafted (at least 'draft' status)."""
        return all(s.status in ("draft", "approved") for s in self.all_sections())

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "title": self.title,
            "authors": self.authors,
            "keywords": self.keywords,
            "abstract": self.abstract.to_dict(),
            "introduction": self.introduction.to_dict(),
            "related_work": self.related_work.to_dict(),
            "methodology": self.methodology.to_dict(),
            "experimental_setup": self.experimental_setup.to_dict(),
            "results": self.results.to_dict(),
            "discussion": self.discussion.to_dict(),
            "conclusion": self.conclusion.to_dict(),
            "future_work": self.future_work.to_dict(),
            "bib_file": self.bib_file,
            "output_dir": self.output_dir,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "PaperManuscript":
        obj = cls(session_id=d["session_id"])
        obj.title = d.get("title", "")
        obj.authors = d.get("authors", [])
        obj.keywords = d.get("keywords", [])
        obj.abstract = PaperSection.from_dict(d.get("abstract", {"name": "Abstract"}))
        obj.introduction = PaperSection.from_dict(d.get("introduction", {"name": "Introduction"}))
        obj.related_work = PaperSection.from_dict(d.get("related_work", {"name": "Related Work"}))
        obj.methodology = PaperSection.from_dict(d.get("methodology", {"name": "Methodology"}))
        obj.experimental_setup = PaperSection.from_dict(d.get("experimental_setup", {"name": "Experimental Setup"}))
        obj.results = PaperSection.from_dict(d.get("results", {"name": "Results"}))
        obj.discussion = PaperSection.from_dict(d.get("discussion", {"name": "Discussion"}))
        obj.conclusion = PaperSection.from_dict(d.get("conclusion", {"name": "Conclusion"}))
        obj.future_work = PaperSection.from_dict(d.get("future_work", {"name": "Future Work"}))
        obj.bib_file = d.get("bib_file", "")
        obj.output_dir = d.get("output_dir", "")
        return obj

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2))

    @classmethod
    def load(cls, path: Path) -> "PaperManuscript":
        return cls.from_dict(json.loads(path.read_text()))
