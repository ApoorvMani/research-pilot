"""
Tests for the Analyst agent (Agent 6).

Tests cover statistical functions, figure generation, table generation, and models.
"""

import math
from pathlib import Path

import numpy as np
import pytest

from research_pilot.agents.analyst.models import (
    AnalysisSession,
    DescriptiveStats,
    FigureSpec,
    StatTestResult,
    TableSpec,
)
from research_pilot.agents.analyst.stats import (
    bonferroni_correct,
    cohens_d,
    descriptive_stats,
    eta_squared,
    interpret_effect_size,
    run_anova,
    run_kruskal,
    run_mannwhitney,
    run_ttest,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def normal_group_a() -> list[float]:
    """Normally distributed group with mean ~1.0."""
    rng = np.random.default_rng(42)
    return rng.normal(loc=1.0, scale=0.2, size=30).tolist()


@pytest.fixture
def normal_group_b() -> list[float]:
    """Normally distributed group with mean ~1.5 (different from A)."""
    rng = np.random.default_rng(43)
    return rng.normal(loc=1.5, scale=0.2, size=30).tolist()


@pytest.fixture
def normal_group_c() -> list[float]:
    """Normally distributed group with mean ~2.0."""
    rng = np.random.default_rng(44)
    return rng.normal(loc=2.0, scale=0.2, size=30).tolist()


# ---------------------------------------------------------------------------
# descriptive_stats
# ---------------------------------------------------------------------------

class TestDescriptiveStats:
    def test_basic_stats(self, normal_group_a):
        ds = descriptive_stats(normal_group_a, "metric", "group_a")
        assert ds.count == 30
        assert ds.variable == "metric"
        assert ds.group == "group_a"
        assert ds.mean == pytest.approx(np.mean(normal_group_a), abs=1e-9)
        assert ds.std == pytest.approx(np.std(normal_group_a, ddof=1), abs=1e-9)

    def test_min_max(self, normal_group_a):
        ds = descriptive_stats(normal_group_a, "v", "g")
        assert ds.min == pytest.approx(min(normal_group_a), abs=1e-9)
        assert ds.max == pytest.approx(max(normal_group_a), abs=1e-9)

    def test_empty_data(self):
        ds = descriptive_stats([], "metric", "empty")
        assert ds.count == 0
        assert ds.mean == 0.0

    def test_single_value(self):
        ds = descriptive_stats([5.0], "v", "g")
        assert ds.count == 1
        assert ds.mean == 5.0
        assert ds.std == 0.0

    def test_shapiro_p_present_for_valid_sample(self, normal_group_a):
        ds = descriptive_stats(normal_group_a, "v", "g")
        # 30 samples → Shapiro-Wilk should run
        assert ds.shapiro_p is not None
        assert 0.0 <= ds.shapiro_p <= 1.0

    def test_shapiro_p_none_for_too_small(self):
        ds = descriptive_stats([1.0, 2.0], "v", "g")
        assert ds.shapiro_p is None

    def test_quartiles(self):
        data = list(range(1, 101))  # 1..100
        ds = descriptive_stats(data, "v", "g")
        assert ds.q1 == pytest.approx(25.75, abs=0.1)
        assert ds.median == pytest.approx(50.5, abs=0.1)
        assert ds.q3 == pytest.approx(75.25, abs=0.1)


# ---------------------------------------------------------------------------
# cohens_d
# ---------------------------------------------------------------------------

class TestCohensD:
    def test_identical_groups(self, normal_group_a):
        d = cohens_d(normal_group_a, normal_group_a)
        assert d == pytest.approx(0.0, abs=1e-9)

    def test_large_difference(self, normal_group_a, normal_group_b):
        # mean difference ~0.5, std ~0.2 → d ≈ 2.5 (large)
        d = cohens_d(normal_group_a, normal_group_b)
        assert d > 0.8  # should be large

    def test_single_element_groups(self):
        d = cohens_d([1.0], [2.0])
        assert d == 0.0  # not enough data

    def test_non_negative(self, normal_group_a, normal_group_b):
        d = cohens_d(normal_group_a, normal_group_b)
        assert d >= 0.0


# ---------------------------------------------------------------------------
# interpret_effect_size
# ---------------------------------------------------------------------------

class TestInterpretEffectSize:
    def test_negligible(self):
        assert interpret_effect_size(0.1) == "negligible"

    def test_small(self):
        assert interpret_effect_size(0.3) == "small"

    def test_medium(self):
        assert interpret_effect_size(0.6) == "medium"

    def test_large(self):
        assert interpret_effect_size(1.0) == "large"

    def test_negative_input(self):
        # Should handle negative by taking abs
        assert interpret_effect_size(-0.6) == "medium"


# ---------------------------------------------------------------------------
# eta_squared
# ---------------------------------------------------------------------------

class TestEtaSquared:
    def test_zero_f_stat(self):
        eta2 = eta_squared(0.0, 2, 29)
        assert eta2 == 0.0

    def test_typical_value(self):
        # F=10, df_between=2, df_total=59 → df_error=57
        # η² = (10*2) / (10*2 + 57) = 20/77 ≈ 0.26
        eta2 = eta_squared(10.0, 2, 59)
        assert eta2 == pytest.approx(20 / 77, abs=1e-4)

    def test_invalid_df(self):
        eta2 = eta_squared(5.0, 5, 3)  # df_total < df_between
        assert eta2 == 0.0


# ---------------------------------------------------------------------------
# bonferroni_correct
# ---------------------------------------------------------------------------

class TestBonferroniCorrect:
    def test_single_test(self):
        assert bonferroni_correct(0.05, 1) == pytest.approx(0.05)

    def test_three_tests(self):
        assert bonferroni_correct(0.05, 3) == pytest.approx(0.05 / 3)

    def test_zero_tests(self):
        assert bonferroni_correct(0.05, 0) == pytest.approx(0.05)


# ---------------------------------------------------------------------------
# run_ttest
# ---------------------------------------------------------------------------

class TestRunTTest:
    def test_significant_difference(self, normal_group_a, normal_group_b):
        result = run_ttest(normal_group_a, normal_group_b, ["A", "B"], "RQ1")
        assert result.test_name == "independent t-test"
        assert result.significant is True
        assert result.p_value < 0.05

    def test_no_difference(self, normal_group_a):
        # Compare a group to itself — should not be significant
        result = run_ttest(normal_group_a, normal_group_a, ["A", "A2"], "RQ_same")
        assert result.p_value == pytest.approx(1.0, abs=0.01) or not result.significant

    def test_effect_size_present(self, normal_group_a, normal_group_b):
        result = run_ttest(normal_group_a, normal_group_b, ["A", "B"], "RQ1")
        assert result.effect_size > 0.0
        assert result.effect_interpretation in ("small", "medium", "large", "negligible")

    def test_confidence_interval_straddles_difference(self, normal_group_a, normal_group_b):
        result = run_ttest(normal_group_a, normal_group_b, ["A", "B"], "RQ1")
        ci_lo, ci_hi = result.confidence_interval
        mean_diff = np.mean(normal_group_a) - np.mean(normal_group_b)
        assert ci_lo <= mean_diff <= ci_hi

    def test_groups_stored(self, normal_group_a, normal_group_b):
        result = run_ttest(normal_group_a, normal_group_b, ["GroupA", "GroupB"], "RQ1")
        assert "GroupA" in result.groups
        assert "GroupB" in result.groups


# ---------------------------------------------------------------------------
# run_mannwhitney
# ---------------------------------------------------------------------------

class TestRunMannWhitney:
    def test_significant_difference(self, normal_group_a, normal_group_b):
        result = run_mannwhitney(normal_group_a, normal_group_b, ["A", "B"], "RQ1")
        assert result.test_name == "Mann-Whitney U"
        assert result.significant is True

    def test_effect_size_range(self, normal_group_a, normal_group_b):
        result = run_mannwhitney(normal_group_a, normal_group_b, ["A", "B"], "RQ1")
        assert 0.0 <= result.effect_size <= 1.0

    def test_research_question_stored(self, normal_group_a, normal_group_b):
        result = run_mannwhitney(normal_group_a, normal_group_b, ["A", "B"], "My RQ")
        assert result.research_question == "My RQ"


# ---------------------------------------------------------------------------
# run_anova
# ---------------------------------------------------------------------------

class TestRunAnova:
    def test_significant_three_groups(self, normal_group_a, normal_group_b, normal_group_c):
        result = run_anova(
            [normal_group_a, normal_group_b, normal_group_c],
            ["A", "B", "C"],
            "RQ_anova",
        )
        assert result.test_name == "one-way ANOVA"
        assert result.significant is True

    def test_identical_groups_not_significant(self, normal_group_a):
        result = run_anova(
            [normal_group_a, normal_group_a, normal_group_a],
            ["A", "B", "C"],
            "RQ_same",
        )
        assert not result.significant

    def test_effect_size_non_negative(self, normal_group_a, normal_group_b, normal_group_c):
        result = run_anova(
            [normal_group_a, normal_group_b, normal_group_c],
            ["A", "B", "C"],
            "RQ1",
        )
        assert result.effect_size >= 0.0


# ---------------------------------------------------------------------------
# run_kruskal
# ---------------------------------------------------------------------------

class TestRunKruskal:
    def test_significant_three_groups(self, normal_group_a, normal_group_b, normal_group_c):
        result = run_kruskal(
            [normal_group_a, normal_group_b, normal_group_c],
            ["A", "B", "C"],
            "RQ_kruskal",
        )
        assert result.test_name == "Kruskal-Wallis"
        assert result.significant is True

    def test_effect_size_non_negative(self, normal_group_a, normal_group_b, normal_group_c):
        result = run_kruskal(
            [normal_group_a, normal_group_b, normal_group_c],
            ["A", "B", "C"],
            "RQ1",
        )
        assert result.effect_size >= 0.0


# ---------------------------------------------------------------------------
# Figure generation
# ---------------------------------------------------------------------------

class TestFigures:
    @pytest.fixture(autouse=True)
    def output_dir(self, tmp_path):
        self._out = tmp_path
        return tmp_path

    def test_bar_chart_creates_pdf(self, normal_group_a, normal_group_b):
        from research_pilot.agents.analyst.figures import bar_chart_comparison
        out = self._out / "bar.pdf"
        spec = bar_chart_comparison(
            {"Group A": normal_group_a, "Group B": normal_group_b},
            "Accuracy",
            out,
        )
        assert out.exists()
        assert spec.figure_type == "bar_chart"
        assert spec.filename == "bar.pdf"
        assert "\\includegraphics" in spec.latex

    def test_box_plot_creates_pdf(self, normal_group_a, normal_group_b):
        from research_pilot.agents.analyst.figures import box_plot
        out = self._out / "box.pdf"
        spec = box_plot(
            {"A": normal_group_a, "B": normal_group_b},
            "Score",
            out,
        )
        assert out.exists()
        assert spec.figure_type == "box_plot"

    def test_line_plot_creates_pdf(self):
        from research_pilot.agents.analyst.figures import line_plot
        out = self._out / "line.pdf"
        x = list(range(10))
        y_series = {
            "Method A": [0.5 + 0.05 * i for i in range(10)],
            "Method B": [0.4 + 0.04 * i for i in range(10)],
        }
        spec = line_plot(x, y_series, "Epoch", "Accuracy", out)
        assert out.exists()
        assert spec.figure_type == "line_plot"
        assert spec.data_columns == ["Method A", "Method B"]

    def test_heatmap_creates_pdf(self):
        from research_pilot.agents.analyst.figures import heatmap
        out = self._out / "heat.pdf"
        matrix = [[0.9, 0.7], [0.6, 0.8], [0.5, 0.4]]
        spec = heatmap(matrix, ["Row1", "Row2", "Row3"], ["Col1", "Col2"], out)
        assert out.exists()
        assert spec.figure_type == "heatmap"

    def test_figure_spec_latex_includes_filename(self, normal_group_a):
        from research_pilot.agents.analyst.figures import bar_chart_comparison
        out = self._out / "mybar.pdf"
        spec = bar_chart_comparison({"A": normal_group_a}, "Metric", out)
        assert "mybar.pdf" in spec.latex

    def test_bar_chart_data_columns(self, normal_group_a, normal_group_b, normal_group_c):
        from research_pilot.agents.analyst.figures import bar_chart_comparison
        out = self._out / "three_bars.pdf"
        spec = bar_chart_comparison(
            {"A": normal_group_a, "B": normal_group_b, "C": normal_group_c},
            "Score",
            out,
        )
        assert spec.data_columns == ["A", "B", "C"]


# ---------------------------------------------------------------------------
# Table generation
# ---------------------------------------------------------------------------

class TestTables:
    @pytest.fixture(autouse=True)
    def output_dir(self, tmp_path):
        self._out = tmp_path

    def test_main_results_table_creates_tex(self):
        from research_pilot.agents.analyst.tables import main_results_table
        method_results = {
            "Method A": {"mean": 0.85, "std": 0.02, "p_value": 0.003},
            "Method B": {"mean": 0.78, "std": 0.03, "p_value": 0.12},
        }
        out = self._out / "results.tex"
        spec = main_results_table(method_results, "Accuracy", out)
        assert out.exists()
        assert spec.filename == "results.tex"

    def test_main_results_table_booktabs(self):
        from research_pilot.agents.analyst.tables import main_results_table
        method_results = {
            "A": {"mean": 0.9, "std": 0.01, "p_value": 0.01},
        }
        out = self._out / "bt.tex"
        spec = main_results_table(method_results, "Score", out)
        assert "\\toprule" in spec.latex_content
        assert "\\midrule" in spec.latex_content
        assert "\\bottomrule" in spec.latex_content

    def test_main_results_table_bold_best(self):
        from research_pilot.agents.analyst.tables import main_results_table
        method_results = {
            "Winner": {"mean": 0.95, "std": 0.01, "p_value": 0.001},
            "Loser": {"mean": 0.70, "std": 0.05, "p_value": 0.2},
        }
        out = self._out / "bold.tex"
        spec = main_results_table(method_results, "Acc", out, higher_is_better=True)
        assert "\\textbf" in spec.latex_content

    def test_main_results_table_significance_markers(self):
        from research_pilot.agents.analyst.tables import main_results_table, significance_marker
        assert significance_marker(0.0005) == "***"
        assert significance_marker(0.005) == "**"
        assert significance_marker(0.03) == "*"
        assert significance_marker(0.1) == ""

    def test_main_results_table_empty(self):
        from research_pilot.agents.analyst.tables import main_results_table
        out = self._out / "empty.tex"
        spec = main_results_table({}, "Score", out)
        assert out.exists()
        assert "No results" in spec.latex_content

    def test_descriptive_table_creates_tex(self):
        from research_pilot.agents.analyst.tables import descriptive_table
        stats_list = [
            DescriptiveStats(
                variable="Accuracy", group="Train",
                count=100, mean=0.9, median=0.91, std=0.02,
                min=0.85, max=0.95, q1=0.88, q3=0.92,
            ),
            DescriptiveStats(
                variable="Accuracy", group="Test",
                count=20, mean=0.87, median=0.88, std=0.03,
                min=0.82, max=0.91, q1=0.85, q3=0.90,
            ),
        ]
        out = self._out / "desc.tex"
        spec = descriptive_table(stats_list, out)
        assert out.exists()
        assert "\\begin{table}" in spec.latex_content
        assert "Accuracy" in spec.latex_content


# ---------------------------------------------------------------------------
# Model serialisation
# ---------------------------------------------------------------------------

class TestAnalysisSessionSerialisation:
    def test_roundtrip(self, tmp_path):
        session = AnalysisSession(
            session_id="analyst_001",
            figures=[
                FigureSpec(
                    filename="bar.pdf",
                    figure_type="bar_chart",
                    caption="A bar chart",
                    latex="\\includegraphics{bar.pdf}",
                    data_columns=["A", "B"],
                )
            ],
            tables=[
                TableSpec(
                    filename="results.tex",
                    caption="Results",
                    latex_content="\\begin{table}...\\end{table}",
                )
            ],
            tests=[
                StatTestResult(
                    research_question="RQ1",
                    test_name="independent t-test",
                    groups=["A", "B"],
                    test_statistic=3.4,
                    p_value=0.001,
                    effect_size=0.7,
                    effect_interpretation="medium",
                    confidence_interval=(0.1, 0.5),
                    significant=True,
                    why_this_test="Normal data, 2 groups",
                )
            ],
        )
        d = session.to_dict()
        restored = AnalysisSession.from_dict(d)

        assert restored.session_id == "analyst_001"
        assert len(restored.figures) == 1
        assert restored.figures[0].filename == "bar.pdf"
        assert len(restored.tables) == 1
        assert len(restored.tests) == 1
        assert restored.tests[0].p_value == pytest.approx(0.001)
        assert restored.tests[0].significant is True
