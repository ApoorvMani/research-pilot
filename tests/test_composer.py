"""
Tests for the Paper Composer agent (Agent 7).

Tests cover models, assembler, and template rendering.
"""

import json
from pathlib import Path

import pytest

from research_pilot.agents.composer.models import PaperManuscript, PaperSection
from research_pilot.agents.composer.assembler import (
    assemble_paper,
    import_section_from_json,
)
from research_pilot.agents.composer.templates import render_paper_main


# ---------------------------------------------------------------------------
# PaperSection
# ---------------------------------------------------------------------------

class TestPaperSection:
    def test_creation(self):
        s = PaperSection(name="Abstract")
        assert s.name == "Abstract"
        assert s.status == "pending"
        assert s.latex_content == ""

    def test_roundtrip(self):
        s = PaperSection(
            name="Introduction",
            latex_content="\\section{Introduction}\nText here.",
            word_count=150,
            status="draft",
        )
        d = s.to_dict()
        restored = PaperSection.from_dict(d)
        assert restored.name == "Introduction"
        assert restored.latex_content == s.latex_content
        assert restored.word_count == 150
        assert restored.status == "draft"


# ---------------------------------------------------------------------------
# PaperManuscript
# ---------------------------------------------------------------------------

class TestPaperManuscript:
    def test_default_creation(self):
        m = PaperManuscript(session_id="test_001")
        assert m.session_id == "test_001"
        assert len(m.all_sections()) == 9

    def test_section_names(self):
        m = PaperManuscript(session_id="x")
        names = [s.name for s in m.all_sections()]
        assert "Abstract" in names
        assert "Introduction" in names
        assert "Related Work" in names
        assert "Methodology" in names
        assert "Experimental Setup" in names
        assert "Results" in names
        assert "Discussion" in names
        assert "Conclusion" in names
        assert "Future Work" in names

    def test_all_pending_initially(self):
        m = PaperManuscript(session_id="x")
        assert len(m.pending_sections()) == 9
        assert len(m.draft_sections()) == 0

    def test_is_complete_false_initially(self):
        m = PaperManuscript(session_id="x")
        assert not m.is_complete()

    def test_is_complete_true_when_all_draft(self):
        m = PaperManuscript(session_id="x")
        for s in m.all_sections():
            s.status = "draft"
        assert m.is_complete()

    def test_pending_sections_filter(self):
        m = PaperManuscript(session_id="x")
        m.abstract.status = "draft"
        pending = m.pending_sections()
        assert len(pending) == 8
        assert all(s.name != "Abstract" for s in pending)

    def test_roundtrip_serialisation(self):
        m = PaperManuscript(
            session_id="comp_001",
            title="Test Paper",
            authors=["Alice", "Bob"],
            keywords=["ml", "agents"],
        )
        m.abstract.latex_content = "\\begin{abstract}Test.\\end{abstract}"
        m.abstract.status = "draft"
        m.introduction.latex_content = "\\section{Introduction}\nText."
        m.introduction.status = "approved"

        d = m.to_dict()
        r = PaperManuscript.from_dict(d)

        assert r.session_id == "comp_001"
        assert r.title == "Test Paper"
        assert r.authors == ["Alice", "Bob"]
        assert r.keywords == ["ml", "agents"]
        assert r.abstract.latex_content == m.abstract.latex_content
        assert r.abstract.status == "draft"
        assert r.introduction.status == "approved"

    def test_save_and_load(self, tmp_path):
        m = PaperManuscript(session_id="save_test", title="My Paper")
        m.abstract.latex_content = "The abstract."
        m.abstract.status = "draft"

        path = tmp_path / "manuscript.json"
        m.save(path)
        assert path.exists()

        loaded = PaperManuscript.load(path)
        assert loaded.session_id == "save_test"
        assert loaded.title == "My Paper"
        assert loaded.abstract.latex_content == "The abstract."


# ---------------------------------------------------------------------------
# Template rendering
# ---------------------------------------------------------------------------

class TestTemplateRendering:
    def test_render_paper_main_contains_title(self):
        tex = render_paper_main(
            title="My Great Paper",
            authors=["Alice Smith"],
            abstract_content="\\begin{abstract}Abstract text.\\end{abstract}",
            keywords=["kw1", "kw2"],
            introduction_content="\\section{Introduction}\nIntro.",
            related_work_content="\\section{Related Work}\nRelated.",
            methodology_content="\\section{Methodology}\nMethod.",
            experimental_setup_content="\\section{Experimental Setup}\nSetup.",
            results_content="\\section{Results}\nResults.",
            discussion_content="\\section{Discussion}\nDiscussion.",
            conclusion_content="\\section{Conclusion}\nConclusion.",
            future_work_content="\\section{Future Work}\nFuture.",
        )
        assert "My Great Paper" in tex

    def test_render_paper_main_ieeetran_docclass(self):
        tex = render_paper_main(
            title="T", authors=[], abstract_content="", keywords=[],
            introduction_content="", related_work_content="",
            methodology_content="", experimental_setup_content="",
            results_content="", discussion_content="", conclusion_content="",
            future_work_content="",
        )
        assert "documentclass" in tex
        assert "ieeetran" in tex.lower()

    def test_render_paper_main_bibliography(self):
        tex = render_paper_main(
            title="T", authors=[], abstract_content="", keywords=[],
            introduction_content="", related_work_content="",
            methodology_content="", experimental_setup_content="",
            results_content="", discussion_content="", conclusion_content="",
            future_work_content="", bib_file="myrefs",
        )
        assert "myrefs" in tex
        assert "bibliography" in tex.lower()

    def test_render_paper_main_all_sections_present(self):
        sections = {
            "introduction_content": "INTRO_MARKER",
            "related_work_content": "RELATED_MARKER",
            "methodology_content": "METHOD_MARKER",
            "experimental_setup_content": "SETUP_MARKER",
            "results_content": "RESULTS_MARKER",
            "discussion_content": "DISCUSS_MARKER",
            "conclusion_content": "CONCL_MARKER",
            "future_work_content": "FUTURE_MARKER",
        }
        tex = render_paper_main(
            title="T", authors=[], abstract_content="ABS_MARKER",
            keywords=[], **sections,
        )
        for marker in ["ABS_MARKER", "INTRO_MARKER", "RELATED_MARKER",
                       "METHOD_MARKER", "SETUP_MARKER", "RESULTS_MARKER",
                       "DISCUSS_MARKER", "CONCL_MARKER", "FUTURE_MARKER"]:
            assert marker in tex


# ---------------------------------------------------------------------------
# Assembler
# ---------------------------------------------------------------------------

class TestAssembler:
    def _full_manuscript(self, session_id="asm_001") -> PaperManuscript:
        m = PaperManuscript(
            session_id=session_id,
            title="Test Assembly Paper",
            authors=["Author A"],
            keywords=["test"],
        )
        for s in m.all_sections():
            s.latex_content = f"\\section{{{s.name}}}\nContent for {s.name}."
            s.status = "draft"
        return m

    def test_assemble_creates_main_tex(self, tmp_path):
        m = self._full_manuscript()
        out = assemble_paper(m, tmp_path / "paper")
        assert (out / "main.tex").exists()

    def test_assemble_creates_compile_sh(self, tmp_path):
        m = self._full_manuscript()
        out = assemble_paper(m, tmp_path / "paper")
        assert (out / "compile.sh").exists()

    def test_assemble_creates_bib(self, tmp_path):
        m = self._full_manuscript()
        out = assemble_paper(m, tmp_path / "paper")
        assert (out / "references.bib").exists()

    def test_assemble_copies_bib_from_source(self, tmp_path):
        m = self._full_manuscript()
        bib_src = tmp_path / "my_refs.bib"
        bib_src.write_text("@article{key1, title={Test}, year={2023}}")
        out = assemble_paper(m, tmp_path / "paper", bib_source=bib_src)
        content = (out / "references.bib").read_text()
        assert "key1" in content

    def test_assemble_copies_figures(self, tmp_path):
        m = self._full_manuscript()
        figs = tmp_path / "figs"
        figs.mkdir()
        (figs / "bar.pdf").write_bytes(b"%PDF fake")
        (figs / "line.pdf").write_bytes(b"%PDF fake")
        out = assemble_paper(m, tmp_path / "paper", figures_source_dir=figs)
        assert (out / "figures" / "bar.pdf").exists()
        assert (out / "figures" / "line.pdf").exists()

    def test_assemble_main_tex_contains_title(self, tmp_path):
        m = self._full_manuscript()
        out = assemble_paper(m, tmp_path / "paper")
        content = (out / "main.tex").read_text()
        assert "Test Assembly Paper" in content

    def test_import_section_abstract(self):
        m = PaperManuscript(session_id="x")
        json_data = {
            "latex_content": "\\begin{abstract}My abstract.\\end{abstract}",
            "word_count": 120,
            "keywords": ["neural", "networks"],
        }
        import_section_from_json(m, "Abstract", json_data)
        assert m.abstract.latex_content == json_data["latex_content"]
        assert m.abstract.word_count == 120
        assert m.abstract.status == "draft"
        assert m.keywords == ["neural", "networks"]

    def test_import_section_introduction(self):
        m = PaperManuscript(session_id="x")
        json_data = {
            "latex_content": "\\section{Introduction}\nText.",
            "word_count": 500,
        }
        import_section_from_json(m, "Introduction", json_data)
        assert m.introduction.status == "draft"
        assert "Introduction" in m.introduction.latex_content

    def test_import_section_case_insensitive(self):
        m = PaperManuscript(session_id="x")
        import_section_from_json(m, "related work", {"latex_content": "RW", "word_count": 50})
        assert m.related_work.status == "draft"

    def test_import_section_unknown_raises(self):
        m = PaperManuscript(session_id="x")
        with pytest.raises(ValueError):
            import_section_from_json(m, "Acknowledgements", {"latex_content": "ack"})

    def test_import_all_sections(self):
        m = PaperManuscript(session_id="x")
        sections = [
            "Abstract", "Introduction", "Related Work", "Methodology",
            "Experimental Setup", "Results", "Discussion", "Conclusion", "Future Work",
        ]
        for name in sections:
            import_section_from_json(m, name, {"latex_content": f"Content for {name}", "word_count": 100})
        assert m.is_complete()
