"""
Tests for the Reviewer agent (Agent 8).

Tests cover models, reference checkers, and session serialisation.
"""

import textwrap
from pathlib import Path

import pytest

from research_pilot.agents.reviewer.models import (
    ChecklistItem,
    ReviewReport,
    ReviewSession,
    ReferenceCheckResult,
    StressTestChallenge,
)
from research_pilot.agents.reviewer.checkers import (
    check_references,
    check_figure_references,
    check_table_references,
    count_words_in_tex,
    extract_cite_keys_from_tex,
    extract_bib_keys,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

SAMPLE_TEX = textwrap.dedent(r"""
    \documentclass[conference]{ieeetran}
    \begin{document}
    \title{Test Paper}
    \section{Introduction}
    As shown in prior work \cite{smith2023} and \cite{jones2022,lee2021},
    the problem is important.
    \begin{figure}[t]
      \label{fig:overview}
      \caption{Overview}
    \end{figure}
    See Figure~\ref{fig:overview} for details.
    \begin{table}[t]
      \label{tab:results}
      \caption{Results}
    \end{table}
    Results are in Table~\ref{tab:results}.
    \bibliographystyle{IEEEtran}
    \bibliography{references}
    \end{document}
""")

SAMPLE_BIB = textwrap.dedent("""\
    @article{smith2023,
      title={Smith Paper},
      author={Smith, J.},
      year={2023}
    }
    @inproceedings{jones2022,
      title={Jones Paper},
      author={Jones, A.},
      year={2022}
    }
    @article{lee2021,
      title={Lee Paper},
      author={Lee, B.},
      year={2021}
    }
""")

SAMPLE_BIB_WITH_ORPHAN = SAMPLE_BIB + textwrap.dedent("""\
    @article{orphan2020,
      title={Orphan Paper},
      author={Orphan, C.},
      year={2020}
    }
""")


# ---------------------------------------------------------------------------
# extract_cite_keys_from_tex
# ---------------------------------------------------------------------------

class TestExtractCiteKeys:
    def test_single_cite(self):
        keys = extract_cite_keys_from_tex(r"\cite{smith2023}")
        assert "smith2023" in keys

    def test_multi_cite(self):
        keys = extract_cite_keys_from_tex(r"\cite{smith2023,jones2022,lee2021}")
        assert "smith2023" in keys
        assert "jones2022" in keys
        assert "lee2021" in keys

    def test_natbib_citep(self):
        keys = extract_cite_keys_from_tex(r"\citep{smith2023}")
        assert "smith2023" in keys

    def test_natbib_citet(self):
        keys = extract_cite_keys_from_tex(r"\citet{jones2022}")
        assert "jones2022" in keys

    def test_no_cites(self):
        keys = extract_cite_keys_from_tex("This text has no citations.")
        assert len(keys) == 0

    def test_sample_tex(self):
        keys = extract_cite_keys_from_tex(SAMPLE_TEX)
        assert "smith2023" in keys
        assert "jones2022" in keys
        assert "lee2021" in keys


# ---------------------------------------------------------------------------
# extract_bib_keys
# ---------------------------------------------------------------------------

class TestExtractBibKeys:
    def test_article_key(self):
        keys = extract_bib_keys("@article{smith2023, title={Test}, year={2023}}")
        assert "smith2023" in keys

    def test_inproceedings_key(self):
        keys = extract_bib_keys("@inproceedings{jones2022, title={Test}, year={2022}}")
        assert "jones2022" in keys

    def test_multiple_entries(self):
        keys = extract_bib_keys(SAMPLE_BIB)
        assert "smith2023" in keys
        assert "jones2022" in keys
        assert "lee2021" in keys

    def test_empty_bib(self):
        keys = extract_bib_keys("")
        assert len(keys) == 0


# ---------------------------------------------------------------------------
# check_references
# ---------------------------------------------------------------------------

class TestCheckReferences:
    @pytest.fixture
    def paper_files(self, tmp_path):
        tex = tmp_path / "main.tex"
        bib = tmp_path / "references.bib"
        tex.write_text(SAMPLE_TEX)
        bib.write_text(SAMPLE_BIB)
        return tex, bib

    def test_all_cited_keys_in_bib(self, paper_files):
        tex, bib = paper_files
        result = check_references(tex, bib)
        assert result.passed is True
        assert result.missing_from_bib == []

    def test_detects_missing_key(self, tmp_path):
        tex = tmp_path / "main.tex"
        bib = tmp_path / "references.bib"
        tex.write_text(r"\cite{missing_key} hello")
        bib.write_text("@article{smith2023, title={T}, year={2023}}")
        result = check_references(tex, bib)
        assert result.passed is False
        assert "missing_key" in result.missing_from_bib

    def test_detects_uncited_bib_entries(self, tmp_path):
        tex = tmp_path / "main.tex"
        bib = tmp_path / "references.bib"
        tex.write_text(r"\cite{smith2023} hello")
        bib.write_text(SAMPLE_BIB_WITH_ORPHAN)
        result = check_references(tex, bib)
        assert "orphan2020" in result.uncited_bib_entries

    def test_missing_tex_file(self, tmp_path):
        tex = tmp_path / "nonexistent.tex"
        bib = tmp_path / "references.bib"
        bib.write_text("")
        result = check_references(tex, bib)
        assert result.passed is True  # Can't check

    def test_missing_bib_file(self, tmp_path):
        tex = tmp_path / "main.tex"
        bib = tmp_path / "nonexistent.bib"
        tex.write_text(r"\cite{key1} text")
        result = check_references(tex, bib)
        assert result.passed is False
        assert "key1" in result.missing_from_bib

    def test_counts_correct(self, paper_files):
        tex, bib = paper_files
        result = check_references(tex, bib)
        assert result.total_cite_keys == 3
        assert result.total_bib_entries == 3


# ---------------------------------------------------------------------------
# check_figure_references
# ---------------------------------------------------------------------------

class TestCheckFigureReferences:
    def test_all_labels_referenced(self):
        result = check_figure_references(SAMPLE_TEX)
        assert result["passed"] is True
        assert result["missing_labels"] == []

    def test_missing_label(self):
        tex = r"\ref{fig:missing} text"  # ref without label
        result = check_figure_references(tex)
        assert result["passed"] is False
        assert "fig:missing" in result["missing_labels"]

    def test_unreferenced_label(self):
        tex = r"\label{fig:unused} text"  # label without ref
        result = check_figure_references(tex)
        assert "fig:unused" in result["unreferenced_labels"]

    def test_no_figures(self):
        result = check_figure_references("No figures here.")
        assert result["passed"] is True


# ---------------------------------------------------------------------------
# check_table_references
# ---------------------------------------------------------------------------

class TestCheckTableReferences:
    def test_all_labels_referenced(self):
        result = check_table_references(SAMPLE_TEX)
        assert result["passed"] is True

    def test_missing_table_label(self):
        tex = r"\ref{tab:missing} text"
        result = check_table_references(tex)
        assert not result["passed"]
        assert "tab:missing" in result["missing_labels"]


# ---------------------------------------------------------------------------
# count_words_in_tex
# ---------------------------------------------------------------------------

class TestCountWords:
    def test_plain_text(self):
        count = count_words_in_tex("Hello world this is a test")
        assert count == 6

    def test_ignores_commands(self):
        # Commands stripped: \section{Introduction} → count from "Introduction"
        count = count_words_in_tex(r"\section{Introduction} This is text")
        # "Introduction", "This", "is", "text" minus some command stripping
        assert count > 0

    def test_zero_for_empty(self):
        assert count_words_in_tex("") == 0


# ---------------------------------------------------------------------------
# ChecklistItem model
# ---------------------------------------------------------------------------

class TestChecklistItem:
    def test_creation(self):
        item = ChecklistItem(
            category="METHODOLOGY",
            criterion="Baselines are sufficient",
            passed=False,
            comment="Missing SOTA baseline",
            severity="critical",
        )
        assert item.category == "METHODOLOGY"
        assert item.passed is False
        assert item.severity == "critical"

    def test_roundtrip(self):
        item = ChecklistItem(
            category="WRITING",
            criterion="Abstract covers all 5 elements",
            passed=True,
            comment="",
            severity="major",
        )
        d = item.to_dict()
        r = ChecklistItem.from_dict(d)
        assert r.category == "WRITING"
        assert r.passed is True
        assert r.severity == "major"


# ---------------------------------------------------------------------------
# StressTestChallenge model
# ---------------------------------------------------------------------------

class TestStressTestChallenge:
    def test_creation(self):
        c = StressTestChallenge(
            challenge="The authors claim SOTA but don't compare to Smith 2023.",
            target_section="Results",
            suggested_fix="Add Smith 2023 to Table 1.",
            is_fatal=True,
        )
        assert c.is_fatal is True
        assert "Smith" in c.challenge

    def test_roundtrip(self):
        c = StressTestChallenge(
            challenge="Challenge text",
            target_section="Discussion",
            suggested_fix="Fix text",
            is_fatal=False,
        )
        r = StressTestChallenge.from_dict(c.to_dict())
        assert r.challenge == "Challenge text"
        assert r.is_fatal is False


# ---------------------------------------------------------------------------
# ReviewReport
# ---------------------------------------------------------------------------

class TestReviewReport:
    def _make_report(self, round_num=1) -> ReviewReport:
        return ReviewReport(
            round_number=round_num,
            checklist=[
                ChecklistItem("METHODOLOGY", "RQs defined", True, "", "critical"),
                ChecklistItem("METHODOLOGY", "Baselines present", False, "Missing SOTA", "critical"),
                ChecklistItem("WRITING", "Abstract complete", True, "", "major"),
            ],
            stress_test_challenges=[
                StressTestChallenge("Overclaim in abstract", "Abstract", "Tone it down", is_fatal=True),
                StressTestChallenge("Missing ablation", "Methodology", "Add ablation", is_fatal=False),
            ],
            overall_recommendation="major_revision",
            summary="Significant issues found.",
        )

    def test_critical_failures(self):
        r = self._make_report()
        failures = r.critical_failures()
        assert len(failures) == 1
        assert failures[0].criterion == "Baselines present"

    def test_fatal_challenges(self):
        r = self._make_report()
        fatals = r.fatal_challenges()
        assert len(fatals) == 1
        assert "Overclaim" in fatals[0].challenge

    def test_passed_all_critical_false(self):
        r = self._make_report()
        assert r.passed_all_critical() is False

    def test_passed_all_critical_true(self):
        r = ReviewReport(
            round_number=1,
            checklist=[ChecklistItem("METHODOLOGY", "RQs defined", True, "", "critical")],
        )
        assert r.passed_all_critical() is True

    def test_roundtrip(self):
        r = self._make_report()
        d = r.to_dict()
        restored = ReviewReport.from_dict(d)
        assert restored.round_number == 1
        assert len(restored.checklist) == 3
        assert len(restored.stress_test_challenges) == 2
        assert restored.overall_recommendation == "major_revision"


# ---------------------------------------------------------------------------
# ReviewSession
# ---------------------------------------------------------------------------

class TestReviewSession:
    def test_initial_round(self):
        s = ReviewSession(session_id="rev_001")
        assert s.current_round() == 1

    def test_is_complete_false_initially(self):
        s = ReviewSession(session_id="rev_001")
        assert not s.is_complete()

    def test_is_complete_after_max_rounds(self):
        s = ReviewSession(session_id="rev_001", max_rounds=3)
        for i in range(1, 4):
            s.reports.append(ReviewReport(round_number=i))
        assert s.is_complete()

    def test_is_complete_on_accept(self):
        s = ReviewSession(session_id="rev_001")
        s.status = "accepted"
        assert s.is_complete()

    def test_latest_report_none(self):
        s = ReviewSession(session_id="rev_001")
        assert s.latest_report() is None

    def test_latest_report_returns_last(self):
        s = ReviewSession(session_id="rev_001")
        r1 = ReviewReport(round_number=1)
        r2 = ReviewReport(round_number=2)
        s.reports.extend([r1, r2])
        assert s.latest_report().round_number == 2

    def test_roundtrip_serialisation(self):
        s = ReviewSession(
            session_id="rev_001",
            composer_session_id="comp_001",
        )
        s.reports.append(ReviewReport(
            round_number=1,
            checklist=[ChecklistItem("METHODOLOGY", "RQs defined", True, "", "critical")],
            overall_recommendation="major_revision",
        ))
        d = s.to_dict()
        r = ReviewSession.from_dict(d)
        assert r.session_id == "rev_001"
        assert r.composer_session_id == "comp_001"
        assert len(r.reports) == 1
        assert r.reports[0].round_number == 1

    def test_save_and_load(self, tmp_path):
        s = ReviewSession(session_id="rev_save")
        path = tmp_path / "review.json"
        s.save(path)
        loaded = ReviewSession.load(path)
        assert loaded.session_id == "rev_save"
