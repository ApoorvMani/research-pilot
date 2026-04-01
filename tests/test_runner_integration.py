"""
Integration tests for the Experiment Runner agent.

Tests the full scaffold generation pipeline using mocked data,
following the patterns established in existing test files.

WHY THESE TESTS:
Integration tests verify that the RunnerOrchestrator correctly:
- Generates all expected scaffold files
- Renders templates with correct protocol data
- Handles edge cases gracefully
"""

import tempfile
from pathlib import Path

import pytest

from research_pilot.agents.architect.models import (
    ExperimentProtocol,
    ResearchQuestion,
    Variable,
    StatisticalTest,
    TimelineWeek,
    RiskItem,
)
from research_pilot.agents.runner.orchestrator import RunnerOrchestrator
from research_pilot.agents.runner.models import GeneratedExperiment, GeneratedFile


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_protocol() -> ExperimentProtocol:
    """A minimal valid protocol for testing the runner."""
    return ExperimentProtocol(
        protocol_name="test_experiment",
        idea_title="Test Idea",
        method="experiment",
        problem="Testing the runner scaffold generation",
        domain="ml",
        research_questions=[
            ResearchQuestion(
                id="RQ1",
                question="Does X improve Y?",
                hypothesis="We hypothesize that X improves Y by 10%",
                variables_tested=["X", "Y"],
            ),
        ],
        variables=[
            Variable(
                name="X",
                type="independent",
                values=["true", "false"],
                rationale="Primary factor under investigation",
            ),
            Variable(
                name="Y",
                type="dependent",
                values=["metric_value"],
                rationale="Outcome we are measuring",
            ),
        ],
        methodology_steps=["Setup environment", "Run experiments", "Collect results"],
        baselines=[
            {"name": "random", "description": "Random baseline"},
            {"name": "existing_sota", "description": "Current best approach"},
        ],
        primary_metrics=["accuracy"],
        secondary_metrics=["latency", "memory_usage"],
        statistical_tests=[
            StatisticalTest(
                test_name="t-test",
                reason="Comparing two groups with normal distribution",
                groups=["treatment", "control"],
                alpha=0.05,
                effect_size_measure="Cohen's d",
            ),
        ],
        timeline_weeks=[
            TimelineWeek(week_number=1, tasks=["Setup"], deliverable="Environment ready"),
            TimelineWeek(week_number=2, tasks=["Run experiments"], deliverable="Raw data"),
        ],
        risks=[
            RiskItem(risk="Data leakage", likelihood="low", mitigation="Use separate datasets"),
        ],
        tools_available=["numpy", "pandas"],
        ethical_constraints="No ethical concerns for synthetic data.",
    )


@pytest.fixture
def output_dir() -> Path:
    """Temporary directory for generated files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


# ---------------------------------------------------------------------------
# Integration Tests - Happy Path
# ---------------------------------------------------------------------------

class TestRunnerOrchestratorIntegration:
    """Integration tests for RunnerOrchestrator scaffold generation."""

    @pytest.mark.asyncio
    async def test_generate_scaffold_creates_directory(self, sample_protocol, output_dir):
        """Runner should create output directory if it doesn't exist."""
        orchestrator = RunnerOrchestrator(output_dir=output_dir)
        
        # Directory shouldn't exist before
        experiment_dir = output_dir / sample_protocol.protocol_name
        assert not experiment_dir.exists()
        
        # Run scaffold generation (skip Claude prompt stage)
        result = await orchestrator._stage_generate_scaffold(sample_protocol, experiment_dir)
        
        # Directory should exist after
        assert experiment_dir.exists()
        assert experiment_dir.is_dir()

    @pytest.mark.asyncio
    async def test_generate_scaffold_creates_expected_files(self, sample_protocol, output_dir):
        """Runner should generate all expected scaffold files."""
        orchestrator = RunnerOrchestrator(output_dir=output_dir)
        experiment_dir = output_dir / sample_protocol.protocol_name
        
        result = await orchestrator._stage_generate_scaffold(sample_protocol, experiment_dir)
        
        # Check that GeneratedExperiment is returned
        assert isinstance(result, GeneratedExperiment)
        assert result.protocol_name == sample_protocol.protocol_name
        
        # Check that expected files are in the result
        expected_files = [
            "run_experiment.py",
            "run_baselines.py",
            "collect_results.py",
            "config.yaml",
            "requirements.txt",
            "setup.sh",
        ]
        result_filenames = [f.filename for f in result.files]
        
        for expected in expected_files:
            assert expected in result_filenames, f"Missing file: {expected}"

    @pytest.mark.asyncio
    async def test_generate_scaffold_creates_utils_directory(self, sample_protocol, output_dir):
        """Runner should create utils/ subdirectory with utility files."""
        orchestrator = RunnerOrchestrator(output_dir=output_dir)
        experiment_dir = output_dir / sample_protocol.protocol_name
        
        await orchestrator._stage_generate_scaffold(sample_protocol, experiment_dir)
        
        # utils/ should exist
        utils_dir = experiment_dir / "utils"
        assert utils_dir.exists()
        assert utils_dir.is_dir()
        
        # __init__.py should exist
        assert (utils_dir / "__init__.py").exists()

    @pytest.mark.asyncio
    async def test_generate_scaffold_creates_results_directories(self, sample_protocol, output_dir):
        """Runner should create results/ subdirectories."""
        orchestrator = RunnerOrchestrator(output_dir=output_dir)
        experiment_dir = output_dir / sample_protocol.protocol_name
        
        await orchestrator._stage_generate_scaffold(sample_protocol, experiment_dir)
        
        # All results subdirectories should exist
        assert (experiment_dir / "results" / "raw").exists()
        assert (experiment_dir / "results" / "processed").exists()
        assert (experiment_dir / "results" / "figures").exists()

    @pytest.mark.asyncio
    async def test_generated_files_have_content(self, sample_protocol, output_dir):
        """All generated files should have non-empty content."""
        orchestrator = RunnerOrchestrator(output_dir=output_dir)
        experiment_dir = output_dir / sample_protocol.protocol_name
        
        result = await orchestrator._stage_generate_scaffold(sample_protocol, experiment_dir)
        
        for file in result.files:
            assert len(file.content) > 0, f"File {file.filename} has empty content"
            assert file.description, f"File {file.filename} missing description"

    @pytest.mark.asyncio
    async def test_config_yaml_contains_protocol_data(self, sample_protocol, output_dir):
        """Generated config.yaml should contain protocol variables."""
        orchestrator = RunnerOrchestrator(output_dir=output_dir)
        experiment_dir = output_dir / sample_protocol.protocol_name
        
        result = await orchestrator._stage_generate_scaffold(sample_protocol, experiment_dir)
        
        config_file = next((f for f in result.files if f.filename == "config.yaml"), None)
        assert config_file is not None
        
        # Config should contain experiment name
        assert sample_protocol.protocol_name in config_file.content
        
        # Config should contain primary metric
        assert "accuracy" in config_file.content

    @pytest.mark.asyncio
    async def test_requirements_txt_contains_tools(self, sample_protocol, output_dir):
        """Generated requirements.txt should contain protocol tools."""
        orchestrator = RunnerOrchestrator(output_dir=output_dir)
        experiment_dir = output_dir / sample_protocol.protocol_name
        
        result = await orchestrator._stage_generate_scaffold(sample_protocol, experiment_dir)
        
        req_file = next((f for f in result.files if f.filename == "requirements.txt"), None)
        assert req_file is not None
        
        # Should contain numpy and pandas from tools_available
        assert "numpy" in req_file.content
        assert "pandas" in req_file.content

    @pytest.mark.asyncio
    async def test_files_are_written_to_disk(self, sample_protocol, output_dir):
        """Generated files should actually be written to the output directory."""
        orchestrator = RunnerOrchestrator(output_dir=output_dir)
        experiment_dir = output_dir / sample_protocol.protocol_name
        
        result = await orchestrator._stage_generate_scaffold(sample_protocol, experiment_dir)
        
        # Check that files exist on disk
        for file in result.files:
            file_path = experiment_dir / file.filename
            assert file_path.exists(), f"File {file.filename} not written to disk"
            
            # Verify content matches
            disk_content = file_path.read_text()
            assert disk_content == file.content, f"Disk content differs for {file.filename}"


# ---------------------------------------------------------------------------
# Integration Tests - Error Path
# ---------------------------------------------------------------------------

class TestRunnerOrchestratorErrors:
    """Error handling tests for RunnerOrchestrator."""

    @pytest.mark.asyncio
    async def test_empty_protocol_name_still_generates(self, output_dir):
        """Runner should handle empty protocol name gracefully."""
        # Create minimal protocol with empty name (edge case)
        protocol = ExperimentProtocol(
            protocol_name="",
            idea_title="Test",
            method="test",
            problem="Testing empty name handling",
            research_questions=[],
            variables=[],
            methodology_steps=[],
            baselines=[],
            primary_metrics=["metric"],
            secondary_metrics=[],
            statistical_tests=[],
            timeline_weeks=[],
            risks=[],
            ethical_constraints="",
        )
        
        orchestrator = RunnerOrchestrator(output_dir=output_dir)
        
        # Should still generate files (though naming may be odd)
        result = await orchestrator._stage_generate_scaffold(
            protocol, 
            output_dir / "empty_name_test"  # Use a valid directory name
        )
        
        # Files should still be generated
        assert len(result.files) > 0

    @pytest.mark.asyncio
    async def test_no_primary_metrics_generates_default(self, output_dir):
        """Runner should handle missing primary metrics."""
        protocol = ExperimentProtocol(
            protocol_name="no_metrics_test",
            idea_title="Test",
            method="test",
            problem="Testing empty metrics handling",
            research_questions=[],
            variables=[],
            methodology_steps=[],
            baselines=[],
            primary_metrics=[],  # Empty
            secondary_metrics=[],
            statistical_tests=[],
            timeline_weeks=[],
            risks=[],
            ethical_constraints="",
        )
        
        orchestrator = RunnerOrchestrator(output_dir=output_dir)
        experiment_dir = output_dir / protocol.protocol_name
        
        result = await orchestrator._stage_generate_scaffold(protocol, experiment_dir)
        
        # Should still generate config.yaml with a default metric placeholder
        config_file = next((f for f in result.files if f.filename == "config.yaml"), None)
        assert config_file is not None

    @pytest.mark.asyncio
    async def test_output_dir_permissions_preserved(self, sample_protocol, output_dir):
        """Runner should not change output_dir permissions."""
        orchestrator = RunnerOrchestrator(output_dir=output_dir)
        experiment_dir = output_dir / sample_protocol.protocol_name
        
        original_mode = output_dir.stat().st_mode
        
        await orchestrator._stage_generate_scaffold(sample_protocol, experiment_dir)
        
        # Parent directory permissions should remain unchanged
        assert output_dir.stat().st_mode == original_mode