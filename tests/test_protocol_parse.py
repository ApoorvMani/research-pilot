"""
Tests for ExperimentProtocol JSON ↔ dataclass roundtrip.
(research_pilot/agents/architect/models.py)

WHY ROUNDTRIP TESTS:
The protocol flows: Claude JSON → ExperimentProtocol.from_dict() → to_dict() → JSON.
Any loss of information in this cycle means session persistence breaks or
the Experiment Runner gets incomplete data. Roundtrip tests catch this.
"""

import json
import unittest

from research_pilot.agents.architect.models import (
    ExperimentProtocol,
    ResearchQuestion,
    RiskItem,
    StatisticalTest,
    TimelineWeek,
    Variable,
)

# Complete protocol JSON as Claude would return it
SAMPLE_PROTOCOL_JSON = {
    "protocol_name": "opinion_hallucination",
    "idea_title": "Opinion dynamics for hallucination detection",
    "method": "random graph",
    "problem": "hallucination detection",
    "domain": "llm",
    "compute": "RTX 3090",
    "time_budget": "8 weeks",
    "ethical_constraints": "no human subjects",
    "tools_available": ["PyTorch", "Ollama", "NetworkX"],
    "research_questions": [
        {
            "id": "RQ1",
            "question": "Does network topology affect hallucination propagation rate?",
            "hypothesis": "H1: We hypothesise that denser networks reduce hallucination rate.",
            "variables_tested": ["network_density"],
        },
        {
            "id": "RQ2",
            "question": "Does model diversity reduce consensus hallucination?",
            "hypothesis": "H2: We hypothesise that diverse model sets produce lower hallucination.",
            "variables_tested": ["model_diversity", "network_density"],
        },
    ],
    "variables": [
        {
            "name": "network_density",
            "type": "independent",
            "values": ["0.03", "0.07", "0.12"],
            "rationale": "Tests sparse to dense networks",
        },
        {
            "name": "hallucination_rate",
            "type": "dependent",
            "values": [],
            "rationale": "Primary outcome measure",
        },
        {
            "name": "question_set",
            "type": "control",
            "values": ["TruthfulQA subset (100 questions)"],
            "rationale": "Fixed ground truth for comparability",
        },
    ],
    "methodology_steps": [
        "Generate Erdős-Rényi random graph with N=50 nodes at density p",
        "Assign one LLM per node from the pool of available models",
        "Run consensus protocol for 50 rounds on each question",
        "Record majority answer at each round",
        "Compare final answer to ground truth",
    ],
    "baselines": [
        {
            "name": "Single model baseline",
            "why": "Establishes performance without consensus",
            "implementation": "Query one model directly, no network",
        },
        {
            "name": "Random baseline",
            "why": "Lower bound",
            "implementation": "Random choice from answer space",
        },
        {
            "name": "SelfCheckGPT",
            "why": "Best existing consistency-based method",
            "implementation": "Sample 3 outputs per question, majority vote",
        },
    ],
    "primary_metrics": ["hallucination_rate", "accuracy"],
    "secondary_metrics": ["convergence_round", "per_model_breakdown"],
    "statistical_tests": [
        {
            "test_name": "Kruskal-Wallis",
            "reason": "3+ groups (sparse/medium/dense), non-parametric",
            "groups": ["sparse (p=0.03)", "medium (p=0.07)", "dense (p=0.12)"],
            "alpha": 0.05,
            "effect_size_measure": "η²",
        },
        {
            "test_name": "Mann-Whitney U",
            "reason": "Post-hoc pairwise comparisons",
            "groups": ["sparse", "dense"],
            "alpha": 0.0167,  # Bonferroni-corrected
            "effect_size_measure": "Cohen's d",
        },
    ],
    "timeline_weeks": [
        {"week": 1, "tasks": ["Setup environment", "Implement graph generator"], "deliverable": "Working graph scaffold"},
        {"week": 2, "tasks": ["Implement consensus protocol", "Test with small N"], "deliverable": "Pilot results"},
        {"week": 3, "tasks": ["Run full experiments", "Collect baseline results"], "deliverable": "Raw data"},
        {"week": 4, "tasks": ["Statistical analysis", "Generate figures"], "deliverable": "Analysis complete"},
    ],
    "risks": [
        {
            "risk": "API rate limits from Ollama",
            "likelihood": "medium",
            "mitigation": "Batch requests, add delays, cache responses",
        },
        {
            "risk": "Insufficient model diversity (all models agree trivially)",
            "likelihood": "low",
            "mitigation": "Verify inter-model disagreement rate > 20% on pilot set",
        },
    ],
}


class TestExperimentProtocolFromDict(unittest.TestCase):
    """Tests for ExperimentProtocol.from_dict()."""

    def setUp(self):
        self.protocol = ExperimentProtocol.from_dict(SAMPLE_PROTOCOL_JSON)

    def test_top_level_fields(self):
        """Basic string fields should be parsed correctly."""
        assert self.protocol.protocol_name == "opinion_hallucination"
        assert self.protocol.idea_title == "Opinion dynamics for hallucination detection"
        assert self.protocol.method == "random graph"
        assert self.protocol.problem == "hallucination detection"
        assert self.protocol.domain == "llm"
        assert self.protocol.compute == "RTX 3090"
        assert self.protocol.time_budget == "8 weeks"

    def test_research_questions(self):
        """Research questions should be parsed into ResearchQuestion dataclasses."""
        assert len(self.protocol.research_questions) == 2

        rq1 = self.protocol.research_questions[0]
        assert isinstance(rq1, ResearchQuestion)
        assert rq1.id == "RQ1"
        assert "topology" in rq1.question
        assert "H1:" in rq1.hypothesis
        assert "network_density" in rq1.variables_tested

    def test_variables(self):
        """Variables should be parsed into Variable dataclasses with correct types."""
        assert len(self.protocol.variables) == 3

        independent = [v for v in self.protocol.variables if v.type == "independent"]
        dependent = [v for v in self.protocol.variables if v.type == "dependent"]
        control = [v for v in self.protocol.variables if v.type == "control"]

        assert len(independent) == 1
        assert len(dependent) == 1
        assert len(control) == 1

        density_var = independent[0]
        assert isinstance(density_var, Variable)
        assert density_var.name == "network_density"
        assert "0.03" in density_var.values

    def test_methodology_steps(self):
        """Methodology steps should be a list of strings."""
        assert len(self.protocol.methodology_steps) == 5
        assert all(isinstance(s, str) for s in self.protocol.methodology_steps)
        assert "Erdős-Rényi" in self.protocol.methodology_steps[0]

    def test_baselines(self):
        """Baselines should be preserved as dicts with name, why, implementation."""
        assert len(self.protocol.baselines) == 3
        baseline_names = [b["name"] for b in self.protocol.baselines]
        assert "Random baseline" in baseline_names
        assert "SelfCheckGPT" in baseline_names

    def test_metrics(self):
        """Primary and secondary metrics should be lists of strings."""
        assert "hallucination_rate" in self.protocol.primary_metrics
        assert "accuracy" in self.protocol.primary_metrics
        assert "convergence_round" in self.protocol.secondary_metrics

    def test_statistical_tests(self):
        """Statistical tests should be parsed into StatisticalTest dataclasses."""
        assert len(self.protocol.statistical_tests) == 2

        kw_test = self.protocol.statistical_tests[0]
        assert isinstance(kw_test, StatisticalTest)
        assert kw_test.test_name == "Kruskal-Wallis"
        assert kw_test.alpha == 0.05
        assert kw_test.effect_size_measure == "η²"
        assert len(kw_test.groups) == 3

        mw_test = self.protocol.statistical_tests[1]
        assert mw_test.test_name == "Mann-Whitney U"
        assert mw_test.alpha == pytest_approx_or_close(0.0167)

    def test_timeline(self):
        """Timeline weeks should be parsed into TimelineWeek dataclasses."""
        assert len(self.protocol.timeline_weeks) == 4

        week1 = self.protocol.timeline_weeks[0]
        assert isinstance(week1, TimelineWeek)
        assert week1.week_number == 1
        assert "Setup environment" in week1.tasks
        assert "Working graph scaffold" in week1.deliverable

    def test_risks(self):
        """Risks should be parsed into RiskItem dataclasses."""
        assert len(self.protocol.risks) == 2

        risk1 = self.protocol.risks[0]
        assert isinstance(risk1, RiskItem)
        assert "API" in risk1.risk or "rate" in risk1.risk.lower()
        assert risk1.likelihood == "medium"
        assert risk1.mitigation

    def test_tools_available(self):
        """Tools list should be preserved."""
        assert "PyTorch" in self.protocol.tools_available
        assert "Ollama" in self.protocol.tools_available


class TestExperimentProtocolRoundtrip(unittest.TestCase):
    """Tests for Protocol → dict → Protocol roundtrip."""

    def test_to_dict_keys(self):
        """to_dict() should produce all expected top-level keys."""
        protocol = ExperimentProtocol.from_dict(SAMPLE_PROTOCOL_JSON)
        d = protocol.to_dict()

        required_keys = {
            "protocol_name", "idea_title", "method", "problem", "domain",
            "research_questions", "variables", "methodology_steps", "baselines",
            "primary_metrics", "secondary_metrics", "statistical_tests",
            "timeline_weeks", "risks", "compute", "time_budget",
        }
        assert required_keys.issubset(set(d.keys()))

    def test_roundtrip_preserves_rq_count(self):
        """Number of RQs should be preserved through to_dict() → from_dict()."""
        protocol = ExperimentProtocol.from_dict(SAMPLE_PROTOCOL_JSON)
        reconstructed = ExperimentProtocol.from_dict(protocol.to_dict())
        assert len(reconstructed.research_questions) == 2

    def test_roundtrip_preserves_hypothesis(self):
        """Hypothesis text should be preserved exactly through roundtrip."""
        protocol = ExperimentProtocol.from_dict(SAMPLE_PROTOCOL_JSON)
        reconstructed = ExperimentProtocol.from_dict(protocol.to_dict())
        assert reconstructed.research_questions[0].hypothesis == \
               "H1: We hypothesise that denser networks reduce hallucination rate."

    def test_roundtrip_preserves_statistical_tests(self):
        """Statistical test parameters should survive roundtrip."""
        protocol = ExperimentProtocol.from_dict(SAMPLE_PROTOCOL_JSON)
        reconstructed = ExperimentProtocol.from_dict(protocol.to_dict())
        assert len(reconstructed.statistical_tests) == 2
        assert reconstructed.statistical_tests[0].test_name == "Kruskal-Wallis"
        assert reconstructed.statistical_tests[1].alpha == pytest_approx_or_close(0.0167)

    def test_roundtrip_json_serialisable(self):
        """to_dict() output must be JSON-serialisable (no datetime, enum, etc.)."""
        protocol = ExperimentProtocol.from_dict(SAMPLE_PROTOCOL_JSON)
        d = protocol.to_dict()
        # Should not raise
        json_str = json.dumps(d)
        assert json_str


class TestExperimentProtocolEmpty(unittest.TestCase):
    """Tests for edge cases: empty/minimal protocol."""

    def test_minimal_protocol_from_dict(self):
        """Minimal dict should produce a valid protocol with empty lists."""
        minimal = {
            "protocol_name": "test",
            "idea_title": "Test",
            "method": "",
            "problem": "",
        }
        protocol = ExperimentProtocol.from_dict(minimal)
        assert protocol.protocol_name == "test"
        assert protocol.research_questions == []
        assert protocol.variables == []
        assert protocol.statistical_tests == []

    def test_constructor_defaults(self):
        """Direct construction should produce all empty list defaults."""
        protocol = ExperimentProtocol(
            protocol_name="p",
            idea_title="t",
            method="m",
            problem="p2",
        )
        assert isinstance(protocol.research_questions, list)
        assert isinstance(protocol.variables, list)
        assert isinstance(protocol.baselines, list)
        assert isinstance(protocol.statistical_tests, list)
        assert isinstance(protocol.timeline_weeks, list)
        assert isinstance(protocol.risks, list)


def pytest_approx_or_close(expected: float, rel: float = 1e-3) -> float:
    """
    Return a value that compares approximately equal to expected.
    Works without pytest.approx — just returns the expected value,
    relying on assertEqual with relative tolerance via manual check.
    """
    # For unittest compatibility, we just return the value and let the test
    # use assertAlmostEqual or direct == (floats from JSON are exact).
    return expected


if __name__ == "__main__":
    unittest.main()
