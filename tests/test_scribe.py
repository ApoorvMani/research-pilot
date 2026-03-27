"""
Tests for the Scribe agent (Agent 5).

Tests cover log parsing, notebook rendering, and orchestrator logic.
"""

import textwrap
from datetime import datetime, timezone
from pathlib import Path

import pytest

from research_pilot.agents.scribe.models import (
    LabNotebook,
    NotebookEntry,
    OpenQuestion,
    ResultsRow,
)
from research_pilot.agents.scribe.log_parser import (
    extract_config_from_log_line,
    parse_log_directory,
    parse_log_file,
)
from research_pilot.agents.scribe.notebook_writer import (
    render_entry,
    render_notebook,
    render_open_questions,
    render_results_table,
    write_notebook,
)


# ---------------------------------------------------------------------------
# Log format used by the Runner template
# ---------------------------------------------------------------------------

SAMPLE_LOG = textwrap.dedent("""\
    2024-01-15 09:00:00 | INFO | Run 1/5 | START | config: {"lr": 0.001, "batch_size": 32}
    2024-01-15 09:01:00 | INFO | Run 1/5 | COMPLETE | primary_metric=0.823
    2024-01-15 09:02:00 | INFO | Run 2/5 | START | config: {"lr": 0.01, "batch_size": 64}
    2024-01-15 09:03:00 | INFO | Run 2/5 | COMPLETE | primary_metric=0.841
    2024-01-15 09:04:00 | INFO | Run 3/5 | START | config: {"lr": 0.001, "batch_size": 16}
    2024-01-15 09:05:00 | INFO | Run 3/5 | COMPLETE | primary_metric=0.857
    2024-01-15 09:06:00 | INFO | Run 4/5 | START | config: {}
    2024-01-15 09:07:00 | INFO | Run 4/5 | COMPLETE | primary_metric=0.831
    2024-01-15 09:08:00 | INFO | Run 5/5 | START | config: {}
    2024-01-15 09:09:00 | INFO | Run 5/5 | COMPLETE | primary_metric=0.799
""")


@pytest.fixture
def log_file(tmp_path) -> Path:
    p = tmp_path / "experiment.log"
    p.write_text(SAMPLE_LOG)
    return p


def _make_entry(title="Test event", event_type="decision", phase="experiment") -> NotebookEntry:
    return NotebookEntry(
        timestamp=datetime(2024, 1, 15, 9, 0, 0, tzinfo=timezone.utc),
        phase=phase,
        agent="ScribeOrchestrator",
        event_type=event_type,
        title=title,
        decision="Used Adam optimiser",
        rationale="Lower LR convergence",
    )


# ---------------------------------------------------------------------------
# Log parser tests
# ---------------------------------------------------------------------------

class TestLogParser:
    def test_parse_returns_results_rows(self, log_file):
        rows = parse_log_file(log_file)
        assert all(isinstance(r, ResultsRow) for r in rows)

    def test_parse_five_complete_runs(self, log_file):
        rows = parse_log_file(log_file)
        assert len(rows) == 5

    def test_parse_run_indices(self, log_file):
        rows = parse_log_file(log_file)
        indices = sorted(r.run_idx for r in rows)
        assert indices == [1, 2, 3, 4, 5]

    def test_parse_metric_values(self, log_file):
        rows = parse_log_file(log_file)
        metrics = {r.run_idx: r.primary_metric for r in rows}
        assert metrics[1] == pytest.approx(0.823)
        assert metrics[3] == pytest.approx(0.857)

    def test_parse_config_from_start_line(self, log_file):
        rows = parse_log_file(log_file)
        row1 = next(r for r in rows if r.run_idx == 1)
        assert row1.config.get("lr") == pytest.approx(0.001)
        assert row1.config.get("batch_size") == 32

    def test_parse_empty_file(self, tmp_path):
        empty = tmp_path / "empty.log"
        empty.write_text("")
        rows = parse_log_file(empty)
        assert rows == []

    def test_parse_nonexistent_file(self, tmp_path):
        rows = parse_log_file(tmp_path / "missing.log")
        assert rows == []

    def test_parse_log_directory(self, tmp_path):
        (tmp_path / "a.log").write_text(
            "2024-01-15 09:00:00 | INFO | Run 1/2 | COMPLETE | primary_metric=0.8\n"
            "2024-01-15 09:01:00 | INFO | Run 2/2 | COMPLETE | primary_metric=0.9\n"
        )
        (tmp_path / "b.log").write_text(
            "2024-01-15 10:00:00 | INFO | Run 3/3 | COMPLETE | primary_metric=0.7\n"
        )
        (tmp_path / "not_a_log.txt").write_text("ignored")

        rows = parse_log_directory(tmp_path)
        assert len(rows) == 3

    def test_parse_directory_deduplicates_by_run_idx(self, tmp_path):
        # Same run_idx in two files → last file wins
        (tmp_path / "a.log").write_text(
            "2024-01-15 09:00:00 | INFO | Run 1/1 | COMPLETE | primary_metric=0.8\n"
        )
        (tmp_path / "b.log").write_text(
            "2024-01-15 10:00:00 | INFO | Run 1/1 | COMPLETE | primary_metric=0.9\n"
        )
        rows = parse_log_directory(tmp_path)
        assert len(rows) == 1

    def test_parse_empty_directory(self, tmp_path):
        rows = parse_log_directory(tmp_path)
        assert rows == []

    def test_parse_nonexistent_directory(self, tmp_path):
        rows = parse_log_directory(tmp_path / "missing_dir")
        assert rows == []


# ---------------------------------------------------------------------------
# extract_config_from_log_line
# ---------------------------------------------------------------------------

class TestExtractConfig:
    def test_json_config(self):
        config = extract_config_from_log_line('{"lr": 0.001, "batch_size": 32}')
        assert config["lr"] == pytest.approx(0.001)
        assert config["batch_size"] == 32

    def test_empty_config(self):
        config = extract_config_from_log_line("")
        assert config == {}

    def test_invalid_falls_back_to_raw(self):
        config = extract_config_from_log_line("not json at all")
        assert isinstance(config, dict)

    def test_python_repr_style(self):
        config = extract_config_from_log_line("{'lr': 0.01, 'epochs': 10}")
        assert config.get("lr") == pytest.approx(0.01) or "lr" in config or "raw" in config


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class TestNotebookEntry:
    def test_creation(self):
        entry = _make_entry()
        assert entry.event_type == "decision"
        assert entry.phase == "experiment"
        assert entry.decision == "Used Adam optimiser"

    def test_defaults(self):
        entry = NotebookEntry(
            timestamp=datetime.now(timezone.utc),
            phase="design",
            agent="user",
            event_type="observation",
            title="Observed anomaly",
        )
        assert entry.body == ""
        assert entry.alternatives == []


class TestResultsRow:
    def test_creation(self):
        row = ResultsRow(run_idx=3, config={"lr": 0.001}, primary_metric=0.9)
        assert row.run_idx == 3
        assert row.primary_metric == 0.9
        assert row.config["lr"] == 0.001

    def test_defaults(self):
        row = ResultsRow(run_idx=1)
        assert row.primary_metric == 0.0
        assert row.config == {}
        assert row.notes == ""


class TestOpenQuestion:
    def test_creation(self):
        q = OpenQuestion(question="Why is accuracy lower on test set?")
        assert not q.resolved
        assert q.answer == ""

    def test_resolve(self):
        q = OpenQuestion(question="Why X?")
        q.resolved = True
        q.answer = "Because Y"
        assert q.resolved
        assert q.answer == "Because Y"


class TestLabNotebook:
    def test_add_entry(self):
        nb = LabNotebook(project_title="Test")
        nb.add_entry(_make_entry())
        assert len(nb.entries) == 1

    def test_add_result(self):
        nb = LabNotebook(project_title="Test")
        nb.add_result(ResultsRow(run_idx=1, primary_metric=0.8))
        assert len(nb.results_table) == 1

    def test_add_question(self):
        nb = LabNotebook(project_title="Test")
        nb.add_question("Why does X happen?")
        assert len(nb.open_questions) == 1
        assert nb.open_questions[0].question == "Why does X happen?"

    def test_resolve_question(self):
        nb = LabNotebook(project_title="Test")
        nb.add_question("Why X?")
        found = nb.resolve_question("Why X?", "Because Y")
        assert found is True
        assert nb.open_questions[0].resolved

    def test_resolve_nonexistent_question(self):
        nb = LabNotebook(project_title="Test")
        found = nb.resolve_question("Nonexistent question", "Answer")
        assert found is False


# ---------------------------------------------------------------------------
# Notebook writer
# ---------------------------------------------------------------------------

class TestRenderEntry:
    def test_contains_title(self):
        entry = _make_entry(title="My Decision")
        text = render_entry(entry)
        assert "My Decision" in text

    def test_contains_phase_agent(self):
        entry = _make_entry(phase="analysis")
        text = render_entry(entry)
        assert "analysis" in text
        assert "ScribeOrchestrator" in text

    def test_contains_decision(self):
        entry = _make_entry()
        text = render_entry(entry)
        assert "Adam" in text

    def test_skips_empty_rationale(self):
        entry = _make_entry()
        entry.rationale = ""
        text = render_entry(entry)
        assert "**Rationale:**" not in text


class TestRenderResultsTable:
    def test_empty_returns_placeholder(self):
        text = render_results_table([])
        assert "No results" in text

    def test_contains_metric_values(self):
        rows = [
            ResultsRow(run_idx=1, primary_metric=0.9),
            ResultsRow(run_idx=2, primary_metric=0.85),
        ]
        text = render_results_table(rows)
        assert "0.9000" in text or "0.90" in text
        assert "0.8500" in text or "0.85" in text

    def test_table_format(self):
        rows = [ResultsRow(run_idx=1, primary_metric=0.7)]
        text = render_results_table(rows)
        assert "|" in text  # Markdown table


class TestRenderOpenQuestions:
    def test_empty_returns_placeholder(self):
        text = render_open_questions([])
        assert "No open questions" in text

    def test_unresolved_checkbox(self):
        q = OpenQuestion(question="Why X?")
        text = render_open_questions([q])
        assert "- [ ]" in text
        assert "Why X?" in text

    def test_resolved_checkbox(self):
        q = OpenQuestion(question="Why X?", resolved=True, answer="Because Y")
        text = render_open_questions([q])
        assert "- [x]" in text
        assert "Because Y" in text


class TestRenderNotebook:
    def _make_notebook(self) -> LabNotebook:
        nb = LabNotebook(project_title="Opinion Dynamics Study")
        nb.add_entry(_make_entry(title="Setup complete", phase="design"))
        nb.add_result(ResultsRow(run_idx=1, primary_metric=0.85))
        nb.add_question("Does network density affect hallucination rate?")
        return nb

    def test_contains_project_title(self):
        text = render_notebook(self._make_notebook())
        assert "Opinion Dynamics Study" in text

    def test_contains_results_section(self):
        text = render_notebook(self._make_notebook())
        assert "## Results" in text

    def test_contains_open_questions_section(self):
        text = render_notebook(self._make_notebook())
        assert "## Open Questions" in text
        assert "network density" in text.lower() or "hallucination" in text

    def test_contains_research_log_section(self):
        text = render_notebook(self._make_notebook())
        assert "Research Log" in text
        assert "Setup complete" in text


class TestWriteNotebook:
    def test_creates_file(self, tmp_path):
        nb = LabNotebook(project_title="Test")
        out = tmp_path / "notebook.md"
        write_notebook(nb, out)
        assert out.exists()
        assert len(out.read_text()) > 20

    def test_creates_parent_dirs(self, tmp_path):
        nb = LabNotebook(project_title="Test")
        out = tmp_path / "subdir" / "deep" / "notebook.md"
        write_notebook(nb, out)
        assert out.exists()

    def test_updates_output_path(self, tmp_path):
        nb = LabNotebook(project_title="Test")
        out = tmp_path / "nb.md"
        write_notebook(nb, out)
        assert nb.output_path == str(out)


# ---------------------------------------------------------------------------
# Orchestrator tests
# ---------------------------------------------------------------------------

class TestScribeOrchestrator:
    def test_record_event(self):
        from research_pilot.agents.scribe.orchestrator import ScribeOrchestrator
        orch = ScribeOrchestrator(project_title="Unit Test Project")
        orch.record_event("experiment", "runner", "decision", "Using Adam")
        assert len(orch.notebook.entries) == 1
        assert orch.notebook.entries[0].event_type == "decision"
        assert orch.notebook.entries[0].agent == "runner"

    def test_record_multiple_events(self):
        from research_pilot.agents.scribe.orchestrator import ScribeOrchestrator
        orch = ScribeOrchestrator(project_title="Unit Test Project")
        orch.record_event("design", "architect", "decision", "10 runs per condition")
        orch.record_event("experiment", "runner", "result", "Run 1 complete")
        orch.record_event("analysis", "analyst", "observation", "P<0.05")
        assert len(orch.notebook.entries) == 3

    def test_ingest_logs(self, log_file):
        from research_pilot.agents.scribe.orchestrator import ScribeOrchestrator
        orch = ScribeOrchestrator(project_title="Test", output_path=log_file.parent / "nb.md")
        n = orch.ingest_logs(log_file.parent)
        assert n == 5
        assert len(orch.notebook.results_table) == 5

    def test_generate_notebook_creates_file(self, tmp_path):
        from research_pilot.agents.scribe.orchestrator import ScribeOrchestrator
        orch = ScribeOrchestrator(
            project_title="Test",
            output_path=tmp_path / "nb.md",
        )
        orch.record_event("design", "user", "decision", "Defined RQs")
        path = orch.generate_notebook()
        assert path.exists()

    def test_add_and_resolve_question(self):
        from research_pilot.agents.scribe.orchestrator import ScribeOrchestrator
        orch = ScribeOrchestrator(project_title="Test")
        orch.add_question("Why does run 3 OOM?")
        assert len(orch.notebook.open_questions) == 1
        orch.resolve_question("Why does run 3 OOM?", "GPU not enough memory for batch_size=64")
        assert orch.notebook.open_questions[0].resolved
