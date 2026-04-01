"""
Tests for the Architect agent (Experiment Protocol generation).

Tests cover data models (ResearchQuestion, Variable, StatisticalTest, etc.)
and ExperimentProtocol serialization/deserialization.
"""

import pytest

from research_pilot.agents.architect.models import (
    ExperimentProtocol,
    ResearchQuestion,
    RiskItem,
    StatisticalTest,
    TimelineWeek,
    Variable,
)


# ---------------------------------------------------------------------------
# ResearchQuestion Tests
# ---------------------------------------------------------------------------

class TestResearchQuestion:
    def test_basic_creation(self):
        rq = ResearchQuestion(
            id="RQ1",
            question="Does X affect Y?",
            hypothesis="We hypothesize that X increases Y",
            variables_tested=["X", "Y"],
        )
        assert rq.id == "RQ1"
        assert rq.question == "Does X affect Y?"
        assert rq.hypothesis == "We hypothesize that X increases Y"
        assert rq.variables_tested == ["X", "Y"]

    def test_default_variables_tested(self):
        rq = ResearchQuestion(
            id="RQ2",
            question="What is the effect of Z?",
            hypothesis="Z has no effect",
        )
        assert rq.variables_tested == []

    def test_empty_fields(self):
        rq = ResearchQuestion(id="", question="", hypothesis="")
        assert rq.id == ""
        assert rq.question == ""
        assert rq.hypothesis == ""


# ---------------------------------------------------------------------------
# Variable Tests
# ---------------------------------------------------------------------------

class TestVariable:
    def test_independent_variable(self):
        var = Variable(
            name="temperature",
            type="independent",
            values=["low", "medium", "high"],
            rationale="Temperature affects reaction rate",
        )
        assert var.name == "temperature"
        assert var.type == "independent"
        assert var.values == ["low", "medium", "high"]
        assert var.rationale == "Temperature affects reaction rate"

    def test_dependent_variable(self):
        var = Variable(
            name="accuracy",
            type="dependent",
            values=["0-100%"],
            rationale="Primary outcome measure",
        )
        assert var.type == "dependent"

    def test_control_variable(self):
        var = Variable(
            name="random_seed",
            type="control",
            values=["42"],
            rationale="Ensures reproducibility",
        )
        assert var.type == "control"

    def test_defaults(self):
        var = Variable(name="test_var", type="independent")
        assert var.values == []
        assert var.rationale == ""


# ---------------------------------------------------------------------------
# StatisticalTest Tests
# ---------------------------------------------------------------------------

class TestStatisticalTest:
    def test_mann_whitney(self):
        test = StatisticalTest(
            test_name="Mann-Whitney U",
            reason="Non-parametric test for two independent groups",
            groups=["control", "treatment"],
            alpha=0.05,
            effect_size_measure="Cohen's d",
        )
        assert test.test_name == "Mann-Whitney U"
        assert test.reason == "Non-parametric test for two independent groups"
        assert test.groups == ["control", "treatment"]
        assert test.alpha == 0.05
        assert test.effect_size_measure == "Cohen's d"

    def test_anova(self):
        test = StatisticalTest(
            test_name="one-way ANOVA",
            reason="Parametric test for multiple groups",
            groups=["group_a", "group_b", "group_c"],
            alpha=0.01,
        )
        assert test.test_name == "one-way ANOVA"
        assert test.alpha == 0.01
        assert test.effect_size_measure == ""

    def test_defaults(self):
        test = StatisticalTest(test_name="t-test", reason="Basic comparison")
        assert test.groups == []
        assert test.alpha == 0.05
        assert test.effect_size_measure == ""

    def test_custom_alpha(self):
        test = StatisticalTest(
            test_name="chi-square",
            reason="Test for categorical data",
            alpha=0.001,
        )
        assert test.alpha == 0.001


# ---------------------------------------------------------------------------
# TimelineWeek Tests
# ---------------------------------------------------------------------------

class TestTimelineWeek:
    def test_week_one(self):
        week = TimelineWeek(
            week_number=1,
            tasks=["Setup environment", "Write protocol"],
            deliverable="Environment ready",
        )
        assert week.week_number == 1
        assert week.tasks == ["Setup environment", "Write protocol"]
        assert week.deliverable == "Environment ready"

    def test_week_with_empty_tasks(self):
        week = TimelineWeek(week_number=5, deliverable="Final report")
        assert week.tasks == []
        assert week.deliverable == "Final report"

    def test_defaults(self):
        week = TimelineWeek(week_number=3)
        assert week.tasks == []
        assert week.deliverable == ""


# ---------------------------------------------------------------------------
# RiskItem Tests
# ---------------------------------------------------------------------------

class TestRiskItem:
    def test_high_likelihood_risk(self):
        risk = RiskItem(
            risk="Insufficient compute resources",
            likelihood="high",
            mitigation="Use cloud computing or reduce experiment scale",
        )
        assert risk.risk == "Insufficient compute resources"
        assert risk.likelihood == "high"
        assert risk.mitigation == "Use cloud computing or reduce experiment scale"

    def test_medium_likelihood_risk(self):
        risk = RiskItem(
            risk="Data quality issues",
            likelihood="medium",
            mitigation="Implement data validation pipeline",
        )
        assert risk.likelihood == "medium"

    def test_low_likelihood_risk(self):
        risk = RiskItem(
            risk="Hardware failure",
            likelihood="low",
            mitigation="Regular backups",
        )
        assert risk.likelihood == "low"

    def test_defaults(self):
        risk = RiskItem(risk="Unknown risk")
        assert risk.likelihood == "medium"
        assert risk.mitigation == ""


# ---------------------------------------------------------------------------
# ExperimentProtocol Tests
# ---------------------------------------------------------------------------

class TestExperimentProtocol:
    def test_minimal_protocol(self):
        protocol = ExperimentProtocol(
            protocol_name="test_protocol",
            idea_title="Test Idea",
            method="test_method",
            problem="test_problem",
        )
        assert protocol.protocol_name == "test_protocol"
        assert protocol.idea_title == "Test Idea"
        assert protocol.method == "test_method"
        assert protocol.problem == "test_problem"
        assert protocol.domain == ""
        assert protocol.research_questions == []
        assert protocol.variables == []

    def test_protocol_with_research_questions(self):
        rq1 = ResearchQuestion(id="RQ1", question="Q1", hypothesis="H1")
        rq2 = ResearchQuestion(id="RQ2", question="Q2", hypothesis="H2")
        protocol = ExperimentProtocol(
            protocol_name="rq_test",
            idea_title="Test",
            method="m",
            problem="p",
            research_questions=[rq1, rq2],
        )
        assert len(protocol.research_questions) == 2
        assert protocol.research_questions[0].id == "RQ1"
        assert protocol.research_questions[1].id == "RQ2"

    def test_protocol_with_variables(self):
        var1 = Variable(name="var1", type="independent", values=["a", "b"])
        var2 = Variable(name="var2", type="dependent", values=["0-100"])
        protocol = ExperimentProtocol(
            protocol_name="var_test",
            idea_title="Test",
            method="m",
            problem="p",
            variables=[var1, var2],
        )
        assert len(protocol.variables) == 2
        assert protocol.variables[0].type == "independent"
        assert protocol.variables[1].type == "dependent"

    def test_protocol_with_timeline(self):
        week1 = TimelineWeek(week_number=1, tasks=["Setup"], deliverable="Ready")
        week2 = TimelineWeek(week_number=2, tasks=["Run"], deliverable="Results")
        protocol = ExperimentProtocol(
            protocol_name="timeline_test",
            idea_title="Test",
            method="m",
            problem="p",
            timeline_weeks=[week1, week2],
        )
        assert len(protocol.timeline_weeks) == 2
        assert protocol.timeline_weeks[0].week_number == 1
        assert protocol.timeline_weeks[1].week_number == 2

    def test_protocol_with_risks(self):
        risk1 = RiskItem(risk="Risk1", likelihood="high", mitigation="M1")
        risk2 = RiskItem(risk="Risk2", likelihood="low", mitigation="M2")
        protocol = ExperimentProtocol(
            protocol_name="risk_test",
            idea_title="Test",
            method="m",
            problem="p",
            risks=[risk1, risk2],
        )
        assert len(protocol.risks) == 2
        assert protocol.risks[0].likelihood == "high"
        assert protocol.risks[1].likelihood == "low"


# ---------------------------------------------------------------------------
# Serialization Tests (to_dict)
# ---------------------------------------------------------------------------

class TestExperimentProtocolSerialization:
    def test_to_dict_minimal(self):
        protocol = ExperimentProtocol(
            protocol_name="serialize_test",
            idea_title="Test",
            method="m",
            problem="p",
        )
        data = protocol.to_dict()
        assert data["protocol_name"] == "serialize_test"
        assert data["idea_title"] == "Test"
        assert data["method"] == "m"
        assert data["problem"] == "p"
        assert data["research_questions"] == []
        assert data["variables"] == []

    def test_to_dict_with_research_questions(self):
        rq = ResearchQuestion(
            id="RQ1",
            question="Test question?",
            hypothesis="Test hypothesis",
            variables_tested=["X"],
        )
        protocol = ExperimentProtocol(
            protocol_name="rq_serialize",
            idea_title="Test",
            method="m",
            problem="p",
            research_questions=[rq],
        )
        data = protocol.to_dict()
        assert len(data["research_questions"]) == 1
        assert data["research_questions"][0]["id"] == "RQ1"
        assert data["research_questions"][0]["question"] == "Test question?"
        assert data["research_questions"][0]["hypothesis"] == "Test hypothesis"
        assert data["research_questions"][0]["variables_tested"] == ["X"]

    def test_to_dict_with_variables(self):
        var = Variable(
            name="temperature",
            type="independent",
            values=["low", "high"],
            rationale="Test rationale",
        )
        protocol = ExperimentProtocol(
            protocol_name="var_serialize",
            idea_title="Test",
            method="m",
            problem="p",
            variables=[var],
        )
        data = protocol.to_dict()
        assert len(data["variables"]) == 1
        assert data["variables"][0]["name"] == "temperature"
        assert data["variables"][0]["type"] == "independent"
        assert data["variables"][0]["values"] == ["low", "high"]
        assert data["variables"][0]["rationale"] == "Test rationale"

    def test_to_dict_with_statistical_tests(self):
        test = StatisticalTest(
            test_name="t-test",
            reason="Compare groups",
            groups=["A", "B"],
            alpha=0.05,
            effect_size_measure="Cohen's d",
        )
        protocol = ExperimentProtocol(
            protocol_name="test_serialize",
            idea_title="Test",
            method="m",
            problem="p",
            statistical_tests=[test],
        )
        data = protocol.to_dict()
        assert len(data["statistical_tests"]) == 1
        assert data["statistical_tests"][0]["test_name"] == "t-test"
        assert data["statistical_tests"][0]["alpha"] == 0.05

    def test_to_dict_with_timeline(self):
        week = TimelineWeek(
            week_number=1,
            tasks=["Task1", "Task2"],
            deliverable="Deliverable1",
        )
        protocol = ExperimentProtocol(
            protocol_name="timeline_serialize",
            idea_title="Test",
            method="m",
            problem="p",
            timeline_weeks=[week],
        )
        data = protocol.to_dict()
        assert len(data["timeline_weeks"]) == 1
        assert data["timeline_weeks"][0]["week"] == 1
        assert data["timeline_weeks"][0]["tasks"] == ["Task1", "Task2"]

    def test_to_dict_with_risks(self):
        risk = RiskItem(
            risk="Test risk",
            likelihood="high",
            mitigation="Test mitigation",
        )
        protocol = ExperimentProtocol(
            protocol_name="risk_serialize",
            idea_title="Test",
            method="m",
            problem="p",
            risks=[risk],
        )
        data = protocol.to_dict()
        assert len(data["risks"]) == 1
        assert data["risks"][0]["risk"] == "Test risk"
        assert data["risks"][0]["likelihood"] == "high"

    def test_to_dict_full_protocol(self):
        protocol = ExperimentProtocol(
            protocol_name="full_test",
            idea_title="Full Test",
            method="full_method",
            problem="full_problem",
            domain="ml",
            compute="laptop",
            time_budget="8 weeks",
            ethical_constraints="standard",
            methodology_steps=["Step1", "Step2"],
            baselines=[{"name": "baseline1", "why": "reason1", "implementation": "impl1"}],
            primary_metrics=["accuracy"],
            secondary_metrics=["speed"],
        )
        data = protocol.to_dict()
        assert data["domain"] == "ml"
        assert data["compute"] == "laptop"
        assert data["time_budget"] == "8 weeks"
        assert data["ethical_constraints"] == "standard"
        assert data["methodology_steps"] == ["Step1", "Step2"]
        assert len(data["baselines"]) == 1
        assert data["primary_metrics"] == ["accuracy"]
        assert data["secondary_metrics"] == ["speed"]


# ---------------------------------------------------------------------------
# Deserialization Tests (from_dict)
# ---------------------------------------------------------------------------

class TestExperimentProtocolDeserialization:
    def test_from_dict_minimal(self):
        data = {
            "protocol_name": "deserialize_test",
            "idea_title": "Test",
            "method": "m",
            "problem": "p",
        }
        protocol = ExperimentProtocol.from_dict(data)
        assert protocol.protocol_name == "deserialize_test"
        assert protocol.idea_title == "Test"
        assert protocol.method == "m"
        assert protocol.problem == "p"

    def test_from_dict_with_research_questions(self):
        data = {
            "protocol_name": "rq_deserialize",
            "idea_title": "Test",
            "method": "m",
            "problem": "p",
            "research_questions": [
                {
                    "id": "RQ1",
                    "question": "Question?",
                    "hypothesis": "Hypothesis",
                    "variables_tested": ["X", "Y"],
                },
            ],
        }
        protocol = ExperimentProtocol.from_dict(data)
        assert len(protocol.research_questions) == 1
        assert protocol.research_questions[0].id == "RQ1"
        assert protocol.research_questions[0].question == "Question?"
        assert protocol.research_questions[0].variables_tested == ["X", "Y"]

    def test_from_dict_with_variables(self):
        data = {
            "protocol_name": "var_deserialize",
            "idea_title": "Test",
            "method": "m",
            "problem": "p",
            "variables": [
                {
                    "name": "var1",
                    "type": "independent",
                    "values": ["a", "b"],
                    "rationale": "reason",
                },
            ],
        }
        protocol = ExperimentProtocol.from_dict(data)
        assert len(protocol.variables) == 1
        assert protocol.variables[0].name == "var1"
        assert protocol.variables[0].type == "independent"
        assert protocol.variables[0].values == ["a", "b"]

    def test_from_dict_with_statistical_tests(self):
        data = {
            "protocol_name": "test_deserialize",
            "idea_title": "Test",
            "method": "m",
            "problem": "p",
            "statistical_tests": [
                {
                    "test_name": "ANOVA",
                    "reason": "Multiple groups",
                    "groups": ["A", "B", "C"],
                    "alpha": 0.01,
                    "effect_size_measure": "eta-squared",
                },
            ],
        }
        protocol = ExperimentProtocol.from_dict(data)
        assert len(protocol.statistical_tests) == 1
        assert protocol.statistical_tests[0].test_name == "ANOVA"
        assert protocol.statistical_tests[0].alpha == 0.01
        assert protocol.statistical_tests[0].effect_size_measure == "eta-squared"

    def test_from_dict_with_timeline(self):
        data = {
            "protocol_name": "timeline_deserialize",
            "idea_title": "Test",
            "method": "m",
            "problem": "p",
            "timeline_weeks": [
                {"week": 1, "tasks": ["Setup"], "deliverable": "Ready"},
                {"week": 2, "tasks": ["Run"], "deliverable": "Results"},
            ],
        }
        protocol = ExperimentProtocol.from_dict(data)
        assert len(protocol.timeline_weeks) == 2
        assert protocol.timeline_weeks[0].week_number == 1
        assert protocol.timeline_weeks[0].tasks == ["Setup"]
        assert protocol.timeline_weeks[1].week_number == 2

    def test_from_dict_with_risks(self):
        data = {
            "protocol_name": "risk_deserialize",
            "idea_title": "Test",
            "method": "m",
            "problem": "p",
            "risks": [
                {"risk": "Risk1", "likelihood": "high", "mitigation": "M1"},
                {"risk": "Risk2", "likelihood": "low", "mitigation": "M2"},
            ],
        }
        protocol = ExperimentProtocol.from_dict(data)
        assert len(protocol.risks) == 2
        assert protocol.risks[0].risk == "Risk1"
        assert protocol.risks[0].likelihood == "high"
        assert protocol.risks[1].likelihood == "low"

    def test_from_dict_empty_data(self):
        data = {}
        protocol = ExperimentProtocol.from_dict(data)
        assert protocol.protocol_name == "experiment"
        assert protocol.idea_title == ""
        assert protocol.method == ""
        assert protocol.problem == ""
        assert protocol.research_questions == []
        assert protocol.variables == []


# ---------------------------------------------------------------------------
# Round-trip Tests (to_dict -> from_dict)
# ---------------------------------------------------------------------------

class TestExperimentProtocolRoundTrip:
    def test_roundtrip_minimal(self):
        original = ExperimentProtocol(
            protocol_name="roundtrip",
            idea_title="Test",
            method="m",
            problem="p",
        )
        data = original.to_dict()
        restored = ExperimentProtocol.from_dict(data)
        assert restored.protocol_name == original.protocol_name
        assert restored.idea_title == original.idea_title
        assert restored.method == original.method
        assert restored.problem == original.problem

    def test_roundtrip_full(self):
        original = ExperimentProtocol(
            protocol_name="full_roundtrip",
            idea_title="Full Test",
            method="full_method",
            problem="full_problem",
            domain="llm",
            compute="gpu",
            time_budget="4 weeks",
            ethical_constraints="privacy-first",
            research_questions=[
                ResearchQuestion(
                    id="RQ1",
                    question="Does X work?",
                    hypothesis="X works better",
                    variables_tested=["X"],
                ),
            ],
            variables=[
                Variable(
                    name="model_size",
                    type="independent",
                    values=["small", "large"],
                    rationale="Test different sizes",
                ),
            ],
            methodology_steps=["Setup", "Train", "Evaluate"],
            baselines=[{"name": "baseline", "why": "comparison", "implementation": "standard"}],
            primary_metrics=["accuracy"],
            secondary_metrics=["latency"],
            statistical_tests=[
                StatisticalTest(
                    test_name="t-test",
                    reason="Pairwise comparison",
                    groups=["model_a", "model_b"],
                    alpha=0.05,
                    effect_size_measure="Cohen's d",
                ),
            ],
            timeline_weeks=[
                TimelineWeek(week_number=1, tasks=["Setup"], deliverable="Ready"),
            ],
            risks=[
                RiskItem(risk="OOM", likelihood="medium", mitigation="Reduce batch size"),
            ],
        )
        data = original.to_dict()
        restored = ExperimentProtocol.from_dict(data)

        # Verify all fields match
        assert restored.protocol_name == original.protocol_name
        assert restored.idea_title == original.idea_title
        assert restored.domain == original.domain
        assert restored.compute == original.compute
        assert len(restored.research_questions) == len(original.research_questions)
        assert restored.research_questions[0].id == original.research_questions[0].id
        assert len(restored.variables) == len(original.variables)
        assert restored.variables[0].name == original.variables[0].name
        assert len(restored.statistical_tests) == len(original.statistical_tests)
        assert restored.statistical_tests[0].test_name == original.statistical_tests[0].test_name
        assert len(restored.timeline_weeks) == len(original.timeline_weeks)
        assert len(restored.risks) == len(original.risks)


# ---------------------------------------------------------------------------
# Edge Cases and Error Handling
# ---------------------------------------------------------------------------

class TestEdgeCases:
    def test_empty_lists_are_safe(self):
        """Verify that default empty lists don't cause mutation issues."""
        protocol1 = ExperimentProtocol(
            protocol_name="test1",
            idea_title="T",
            method="M",
            problem="P",
        )
        protocol2 = ExperimentProtocol(
            protocol_name="test2",
            idea_title="T",
            method="M",
            problem="P",
        )
        # Modify one protocol's list
        protocol1.research_questions.append(
            ResearchQuestion(id="RQ1", question="Q", hypothesis="H")
        )
        # Verify the other protocol's list is still empty (not mutated)
        assert len(protocol2.research_questions) == 0

    def test_from_dict_missing_fields(self):
        """Verify from_dict handles missing optional fields gracefully."""
        data = {
            "protocol_name": "partial",
            "research_questions": [{"id": "RQ1"}],  # Missing question/hypothesis
        }
        protocol = ExperimentProtocol.from_dict(data)
        assert protocol.protocol_name == "partial"
        assert len(protocol.research_questions) == 1
        assert protocol.research_questions[0].id == "RQ1"
        assert protocol.research_questions[0].question == ""
        assert protocol.research_questions[0].hypothesis == ""

    def test_from_dict_invalid_likelihood(self):
        """Verify from_dict accepts any likelihood value (no validation)."""
        data = {
            "protocol_name": "risk_test",
            "risks": [{"risk": "Test", "likelihood": "invalid_value"}],
        }
        protocol = ExperimentProtocol.from_dict(data)
        assert protocol.risks[0].likelihood == "invalid_value"

    def test_to_dict_empty_strings(self):
        """Verify to_dict handles empty string fields."""
        protocol = ExperimentProtocol(
            protocol_name="empty_test",
            idea_title="",
            method="",
            problem="",
            domain="",
            compute="",
        )
        data = protocol.to_dict()
        assert data["idea_title"] == ""
        assert data["method"] == ""
        assert data["domain"] == ""

    def test_large_protocol(self):
        """Test protocol with many elements."""
        protocol = ExperimentProtocol(
            protocol_name="large_test",
            idea_title="Large Test",
            method="m",
            problem="p",
            research_questions=[
                ResearchQuestion(id=f"RQ{i}", question=f"Q{i}", hypothesis=f"H{i}")
                for i in range(10)
            ],
            variables=[
                Variable(name=f"var{i}", type="independent", values=[str(i)])
                for i in range(20)
            ],
            timeline_weeks=[
                TimelineWeek(week_number=i, tasks=[f"Task{i}"])
                for i in range(1, 13)
            ],
            risks=[
                RiskItem(risk=f"Risk{i}", likelihood="medium")
                for i in range(15)
            ],
        )
        assert len(protocol.research_questions) == 10
        assert len(protocol.variables) == 20
        assert len(protocol.timeline_weeks) == 12
        assert len(protocol.risks) == 15

        # Verify serialization works for large protocol
        data = protocol.to_dict()
        assert len(data["research_questions"]) == 10
        assert len(data["variables"]) == 20