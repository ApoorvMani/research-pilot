"""
Tests for experiment scaffold templates (research_pilot/agents/runner/templates.py).

WHY TEST TEMPLATES:
Templates have format() placeholders. A missing key causes a KeyError at
runtime, not at import time. Tests that render each template catch these
errors before the researcher tries to generate their experiment scaffold.

WHAT WE TEST:
- Each template renders without errors (no missing keys)
- Required sections are present in each rendered file
- render_all_templates() produces the expected set of files
"""

import unittest
from datetime import datetime

from research_pilot.agents.runner.templates import (
    CHECKPOINT_TEMPLATE,
    COLLECT_RESULTS_TEMPLATE,
    CONFIG_YAML_TEMPLATE,
    LOGGING_UTILS_TEMPLATE,
    METRICS_TEMPLATE,
    REQUIREMENTS_TEMPLATE,
    RUN_BASELINES_TEMPLATE,
    RUN_EXPERIMENT_TEMPLATE,
    SETUP_SH_TEMPLATE,
    DEFAULT_METRIC_FUNCTIONS,
    render_all_templates,
)

# Standard render parameters for all tests
RENDER_PARAMS = {
    "experiment_name": "test_experiment",
    "description": "A test experiment for unit testing",
    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    "primary_metric": "hallucination_rate",
}


class TestRunExperimentTemplate(unittest.TestCase):
    """Tests for RUN_EXPERIMENT_TEMPLATE."""

    def test_renders_without_error(self):
        """Template should render with standard parameters."""
        content = RUN_EXPERIMENT_TEMPLATE.format(**RENDER_PARAMS)
        assert content  # non-empty

    def test_has_argparse(self):
        """Generated script must use argparse for CLI parameters."""
        content = RUN_EXPERIMENT_TEMPLATE.format(**RENDER_PARAMS)
        assert "argparse" in content

    def test_has_dry_run(self):
        """Generated script must support --dry-run flag."""
        content = RUN_EXPERIMENT_TEMPLATE.format(**RENDER_PARAMS)
        assert "--dry-run" in content or "dry_run" in content

    def test_has_resume(self):
        """Generated script must support --resume flag for checkpointing."""
        content = RUN_EXPERIMENT_TEMPLATE.format(**RENDER_PARAMS)
        assert "--resume" in content or "resume" in content

    def test_has_execute_single_run(self):
        """Generated script must have execute_single_run() stub."""
        content = RUN_EXPERIMENT_TEMPLATE.format(**RENDER_PARAMS)
        assert "execute_single_run" in content

    def test_has_checkpointing(self):
        """Generated script must import and use checkpoint functions."""
        content = RUN_EXPERIMENT_TEMPLATE.format(**RENDER_PARAMS)
        assert "checkpoint" in content.lower()

    def test_has_logging(self):
        """Generated script must set up logging."""
        content = RUN_EXPERIMENT_TEMPLATE.format(**RENDER_PARAMS)
        assert "logging" in content or "setup_logging" in content

    def test_has_error_handling(self):
        """Generated script must handle exceptions in the run loop."""
        content = RUN_EXPERIMENT_TEMPLATE.format(**RENDER_PARAMS)
        assert "except" in content

    def test_has_main_guard(self):
        """Generated script must have if __name__ == '__main__' guard."""
        content = RUN_EXPERIMENT_TEMPLATE.format(**RENDER_PARAMS)
        assert '__name__' in content


class TestRunBaselinesTemplate(unittest.TestCase):
    """Tests for RUN_BASELINES_TEMPLATE."""

    def test_renders_without_error(self):
        content = RUN_BASELINES_TEMPLATE.format(
            nearest_competitor="existing state-of-the-art", **RENDER_PARAMS
        )
        assert content

    def test_has_random_baseline(self):
        """Must include a random baseline as the minimum comparison."""
        content = RUN_BASELINES_TEMPLATE.format(
            nearest_competitor="BestPaper2024", **RENDER_PARAMS
        )
        assert "random" in content.lower()

    def test_has_naive_baseline(self):
        """Must include a naive baseline."""
        content = RUN_BASELINES_TEMPLATE.format(
            nearest_competitor="BestPaper2024", **RENDER_PARAMS
        )
        assert "naive" in content.lower()

    def test_nearest_competitor_injected(self):
        """The nearest competitor name should appear in the SotA baseline."""
        content = RUN_BASELINES_TEMPLATE.format(
            nearest_competitor="Du2024MultiAgent", **RENDER_PARAMS
        )
        assert "Du2024MultiAgent" in content


class TestCollectResultsTemplate(unittest.TestCase):
    """Tests for COLLECT_RESULTS_TEMPLATE."""

    def test_renders_without_error(self):
        content = COLLECT_RESULTS_TEMPLATE.format(**RENDER_PARAMS)
        assert content

    def test_loads_raw_csvs(self):
        """Must load from results/raw/ directory."""
        content = COLLECT_RESULTS_TEMPLATE.format(**RENDER_PARAMS)
        assert "results/raw" in content

    def test_writes_processed_output(self):
        """Must write to results/processed/ directory."""
        content = COLLECT_RESULTS_TEMPLATE.format(**RENDER_PARAMS)
        assert "results/processed" in content or "processed_dir" in content

    def test_primary_metric_used(self):
        """The primary metric name should appear in the aggregation logic."""
        content = COLLECT_RESULTS_TEMPLATE.format(**RENDER_PARAMS)
        assert "hallucination_rate" in content


class TestConfigYamlTemplate(unittest.TestCase):
    """Tests for CONFIG_YAML_TEMPLATE."""

    def test_renders_without_error(self):
        content = CONFIG_YAML_TEMPLATE.format(
            config_vars="variables:\n  factor: [0.1, 0.5, 0.9]",
            secondary_metrics='["convergence_round"]',
            **RENDER_PARAMS,
        )
        assert content

    def test_has_random_seed(self):
        """Config must include random_seed for reproducibility."""
        content = CONFIG_YAML_TEMPLATE.format(
            config_vars="",
            secondary_metrics="[]",
            **RENDER_PARAMS,
        )
        assert "random_seed" in content

    def test_has_total_runs(self):
        """Config must include total_runs parameter."""
        content = CONFIG_YAML_TEMPLATE.format(
            config_vars="",
            secondary_metrics="[]",
            **RENDER_PARAMS,
        )
        assert "total_runs" in content

    def test_experiment_name_in_config(self):
        """Experiment name should be embedded in the config."""
        content = CONFIG_YAML_TEMPLATE.format(
            config_vars="",
            secondary_metrics="[]",
            **RENDER_PARAMS,
        )
        assert "test_experiment" in content


class TestRequirementsTemplate(unittest.TestCase):
    """Tests for REQUIREMENTS_TEMPLATE."""

    def test_renders_without_error(self):
        content = REQUIREMENTS_TEMPLATE.format(
            experiment_requirements="torch>=2.0", **RENDER_PARAMS
        )
        assert content

    def test_has_numpy(self):
        """numpy is always required."""
        content = REQUIREMENTS_TEMPLATE.format(
            experiment_requirements="", **RENDER_PARAMS
        )
        assert "numpy" in content

    def test_has_pyyaml(self):
        """pyyaml is required because config.yaml is used."""
        content = REQUIREMENTS_TEMPLATE.format(
            experiment_requirements="", **RENDER_PARAMS
        )
        assert "pyyaml" in content.lower() or "yaml" in content.lower()


class TestSetupShTemplate(unittest.TestCase):
    """Tests for SETUP_SH_TEMPLATE."""

    def test_renders_without_error(self):
        content = SETUP_SH_TEMPLATE.format(**RENDER_PARAMS)
        assert content

    def test_has_shebang(self):
        """Shell script must start with #!/bin/bash."""
        content = SETUP_SH_TEMPLATE.format(**RENDER_PARAMS)
        assert content.startswith("#!/bin/bash")

    def test_creates_venv(self):
        """Setup script must create a virtual environment."""
        content = SETUP_SH_TEMPLATE.format(**RENDER_PARAMS)
        assert "venv" in content

    def test_installs_requirements(self):
        """Setup script must install from requirements.txt."""
        content = SETUP_SH_TEMPLATE.format(**RENDER_PARAMS)
        assert "requirements.txt" in content


class TestLoggingUtilsTemplate(unittest.TestCase):
    """Tests for LOGGING_UTILS_TEMPLATE."""

    def test_renders_without_error(self):
        content = LOGGING_UTILS_TEMPLATE.format(**RENDER_PARAMS)
        assert content

    def test_has_log_run_start(self):
        """Must have log_run_start() for Scribe parsing."""
        content = LOGGING_UTILS_TEMPLATE.format(**RENDER_PARAMS)
        assert "log_run_start" in content

    def test_has_log_run_complete(self):
        """Must have log_run_complete() for Scribe parsing."""
        content = LOGGING_UTILS_TEMPLATE.format(**RENDER_PARAMS)
        assert "log_run_complete" in content

    def test_has_file_handler(self):
        """Logging must write to a file (not just console)."""
        content = LOGGING_UTILS_TEMPLATE.format(**RENDER_PARAMS)
        assert "FileHandler" in content


class TestCheckpointTemplate(unittest.TestCase):
    """Tests for CHECKPOINT_TEMPLATE."""

    def test_renders_without_error(self):
        content = CHECKPOINT_TEMPLATE.format(**RENDER_PARAMS)
        assert content

    def test_has_save_checkpoint(self):
        content = CHECKPOINT_TEMPLATE.format(**RENDER_PARAMS)
        assert "save_checkpoint" in content

    def test_has_load_checkpoint(self):
        content = CHECKPOINT_TEMPLATE.format(**RENDER_PARAMS)
        assert "load_checkpoint" in content

    def test_uses_json(self):
        """Checkpoints must be JSON for human readability and inspectability."""
        content = CHECKPOINT_TEMPLATE.format(**RENDER_PARAMS)
        assert "json" in content.lower()


class TestMetricsTemplate(unittest.TestCase):
    """Tests for METRICS_TEMPLATE."""

    def test_renders_without_error(self):
        content = METRICS_TEMPLATE.format(
            metric_functions=DEFAULT_METRIC_FUNCTIONS, **RENDER_PARAMS
        )
        assert content

    def test_has_compute_metrics(self):
        content = METRICS_TEMPLATE.format(
            metric_functions=DEFAULT_METRIC_FUNCTIONS, **RENDER_PARAMS
        )
        assert "compute_metrics" in content


class TestRenderAllTemplates(unittest.TestCase):
    """Tests for render_all_templates() — renders all files at once."""

    def setUp(self):
        self.rendered = render_all_templates(
            experiment_name="test_exp",
            description="Test description",
            config_vars="variables:\n  alpha: [0.1, 0.5, 0.9]",
            primary_metric="accuracy",
            secondary_metrics=["f1_score", "auc"],
            experiment_requirements="torch>=2.0\ntransformers>=4.40",
            nearest_competitor="BestMethod2024",
        )

    def test_produces_expected_files(self):
        """render_all_templates should produce all 9 required files."""
        expected_files = {
            "run_experiment.py",
            "run_baselines.py",
            "collect_results.py",
            "config.yaml",
            "requirements.txt",
            "setup.sh",
            "utils/logging_utils.py",
            "utils/checkpoint.py",
            "utils/metrics.py",
        }
        assert set(self.rendered.keys()) == expected_files

    def test_all_files_non_empty(self):
        """Every generated file should have content."""
        for filename, content in self.rendered.items():
            assert content, f"{filename} is empty"
            assert len(content) > 50, f"{filename} is suspiciously short ({len(content)} chars)"

    def test_consistent_experiment_name(self):
        """The experiment name should appear in all major files."""
        for filename in ["run_experiment.py", "config.yaml", "requirements.txt"]:
            assert "test_exp" in self.rendered[filename], \
                f"experiment_name not found in {filename}"

    def test_primary_metric_in_collect_results(self):
        """Primary metric name should be in the aggregation script."""
        assert "accuracy" in self.rendered["collect_results.py"]

    def test_secondary_metrics_in_config(self):
        """Secondary metrics should appear in config.yaml."""
        assert "f1_score" in self.rendered["config.yaml"] or \
               "f1" in self.rendered["config.yaml"]


if __name__ == "__main__":
    unittest.main()
