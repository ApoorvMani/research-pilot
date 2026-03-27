"""
Statistical analysis functions for the Analyst agent.

WHY LOCAL (not Claude):
Statistical computations must be reproducible and auditable. Running them
locally with scipy means: (a) the same code produces the same result every
time, (b) the exact test parameters are logged, (c) results don't depend
on Claude's output. Claude is used only for interpretation, not computation.

WHY WRAP SCIPY:
scipy functions return raw tuples. Our wrappers return StatTestResult objects
with all fields filled in, including effect sizes and learning-mode explanations.
This prevents the orchestrator from having to know scipy's return format.
"""

import math
from pathlib import Path

import numpy as np
from scipy import stats as scipy_stats

from .models import DescriptiveStats, StatTestResult


def descriptive_stats(data: list[float], variable: str, group: str = "all") -> DescriptiveStats:
    """
    Compute descriptive statistics for a list of values.

    WHY SHAPIRO-WILK:
    Shapiro-Wilk is the most powerful normality test for small samples (n<50),
    which is the typical case for research experiments. We use it to decide
    whether to apply parametric or non-parametric tests.

    Note: Shapiro-Wilk requires 3 ≤ n ≤ 5000 in scipy. We skip it outside
    that range and set shapiro_p=None.
    """
    if not data:
        return DescriptiveStats(
            variable=variable, group=group, count=0,
            mean=0.0, median=0.0, std=0.0,
            min=0.0, max=0.0, q1=0.0, q3=0.0,
        )

    arr = np.array(data, dtype=float)
    q1, median, q3 = np.percentile(arr, [25, 50, 75])

    shapiro_p = None
    if 3 <= len(data) <= 5000:
        try:
            _, shapiro_p = scipy_stats.shapiro(arr)
        except Exception:
            shapiro_p = None

    return DescriptiveStats(
        variable=variable,
        group=group,
        count=len(data),
        mean=float(np.mean(arr)),
        median=float(median),
        std=float(np.std(arr, ddof=1)) if len(data) > 1 else 0.0,
        min=float(np.min(arr)),
        max=float(np.max(arr)),
        q1=float(q1),
        q3=float(q3),
        shapiro_p=float(shapiro_p) if shapiro_p is not None else None,
    )


def cohens_d(group1: list[float], group2: list[float]) -> float:
    """
    Compute Cohen's d effect size for two independent groups.

    Uses pooled standard deviation: sqrt((s1² + s2²) / 2).
    Returns 0.0 if either group has fewer than 2 values.
    """
    if len(group1) < 2 or len(group2) < 2:
        return 0.0

    m1, m2 = np.mean(group1), np.mean(group2)
    s1 = np.std(group1, ddof=1)
    s2 = np.std(group2, ddof=1)

    pooled_std = math.sqrt((s1 ** 2 + s2 ** 2) / 2)
    if pooled_std == 0:
        return 0.0

    return abs(float(m1 - m2)) / pooled_std


def interpret_effect_size(d: float) -> str:
    """
    Interpret Cohen's d (or rank-biserial r) as a verbal label.

    Thresholds: Cohen (1988): <0.2 negligible, 0.2-0.5 small, 0.5-0.8 medium, ≥0.8 large.
    """
    d = abs(d)
    if d < 0.2:
        return "negligible"
    if d < 0.5:
        return "small"
    if d < 0.8:
        return "medium"
    return "large"


def eta_squared(f_statistic: float, df_between: int, df_total: int) -> float:
    """
    Compute η² (eta squared) effect size for ANOVA.

    η² = SS_between / SS_total = (F × df_between) / (F × df_between + df_error)
    where df_error = df_total - df_between.
    """
    if df_total <= df_between or f_statistic < 0:
        return 0.0
    df_error = df_total - df_between
    numerator = f_statistic * df_between
    return numerator / (numerator + df_error) if (numerator + df_error) > 0 else 0.0


def bonferroni_correct(alpha: float, n_tests: int) -> float:
    """Return Bonferroni-corrected alpha: alpha / n_tests."""
    if n_tests <= 0:
        return alpha
    return alpha / n_tests


def run_ttest(
    group1: list[float],
    group2: list[float],
    group_names: list[str],
    rq: str,
    alpha: float = 0.05,
) -> StatTestResult:
    """
    Independent samples t-test with Cohen's d effect size.

    WHY T-TEST:
    Use when data is approximately normally distributed (Shapiro-Wilk p>0.05)
    and you are comparing exactly 2 groups.
    """
    t_stat, p_val = scipy_stats.ttest_ind(group1, group2)
    d = cohens_d(group1, group2)

    # 95% CI via bootstrapping approximation (mean difference ± t*SE)
    n1, n2 = len(group1), len(group2)
    se = math.sqrt(np.var(group1, ddof=1) / n1 + np.var(group2, ddof=1) / n2)
    df = n1 + n2 - 2
    t_crit = scipy_stats.t.ppf(0.975, df)
    mean_diff = float(np.mean(group1) - np.mean(group2))
    ci = (mean_diff - t_crit * se, mean_diff + t_crit * se)

    return StatTestResult(
        research_question=rq,
        test_name="independent t-test",
        groups=group_names,
        test_statistic=float(t_stat),
        p_value=float(p_val),
        effect_size=d,
        effect_interpretation=interpret_effect_size(d),
        confidence_interval=ci,
        significant=float(p_val) < alpha,
        why_this_test="Data is approximately normally distributed; t-test is the standard parametric test for 2 independent groups.",
    )


def run_mannwhitney(
    group1: list[float],
    group2: list[float],
    group_names: list[str],
    rq: str,
    alpha: float = 0.05,
) -> StatTestResult:
    """
    Mann-Whitney U test with rank-biserial correlation r effect size.

    WHY MANN-WHITNEY:
    Use when data is non-normally distributed. It tests whether one group
    tends to have higher values than the other without assuming normality.
    r = 1 - (2U) / (n1*n2); interpret using Cohen's d thresholds for |r|.
    """
    u_stat, p_val = scipy_stats.mannwhitneyu(group1, group2, alternative="two-sided")
    n1, n2 = len(group1), len(group2)
    r = abs(1 - (2 * u_stat) / (n1 * n2)) if (n1 * n2) > 0 else 0.0

    return StatTestResult(
        research_question=rq,
        test_name="Mann-Whitney U",
        groups=group_names,
        test_statistic=float(u_stat),
        p_value=float(p_val),
        effect_size=r,
        effect_interpretation=interpret_effect_size(r),
        confidence_interval=(0.0, 0.0),  # CI not standard for Mann-Whitney
        significant=float(p_val) < alpha,
        why_this_test="Data is non-normally distributed; Mann-Whitney U is the non-parametric alternative to the t-test.",
    )


def run_anova(
    groups: list[list[float]],
    group_names: list[str],
    rq: str,
    alpha: float = 0.05,
) -> StatTestResult:
    """
    One-way ANOVA with η² effect size.

    WHY ANOVA:
    Use when comparing 3+ groups and data meets normality assumption.
    ANOVA tests whether at least one group mean differs significantly.
    """
    f_stat, p_val = scipy_stats.f_oneway(*groups)
    all_values = [v for g in groups for v in g]
    n_total = len(all_values)
    df_between = len(groups) - 1
    eta2 = eta_squared(float(f_stat), df_between, n_total - 1)

    return StatTestResult(
        research_question=rq,
        test_name="one-way ANOVA",
        groups=group_names,
        test_statistic=float(f_stat),
        p_value=float(p_val),
        effect_size=eta2,
        effect_interpretation=interpret_effect_size(math.sqrt(eta2)),  # convert η² to f-like
        confidence_interval=(0.0, 0.0),
        significant=float(p_val) < alpha,
        why_this_test="3+ groups with approximately normal distributions; one-way ANOVA tests for any group difference.",
    )


def run_kruskal(
    groups: list[list[float]],
    group_names: list[str],
    rq: str,
    alpha: float = 0.05,
) -> StatTestResult:
    """
    Kruskal-Wallis H test with η² approximation for effect size.

    WHY KRUSKAL-WALLIS:
    Non-parametric equivalent of one-way ANOVA. Use when comparing 3+ groups
    and normality cannot be assumed.
    """
    h_stat, p_val = scipy_stats.kruskal(*groups)
    all_values = [v for g in groups for v in g]
    n_total = len(all_values)
    # η² approximation for Kruskal-Wallis: (H - k + 1) / (n - k) where k = groups
    k = len(groups)
    eta2 = max(0.0, (float(h_stat) - k + 1) / (n_total - k)) if n_total > k else 0.0

    return StatTestResult(
        research_question=rq,
        test_name="Kruskal-Wallis",
        groups=group_names,
        test_statistic=float(h_stat),
        p_value=float(p_val),
        effect_size=eta2,
        effect_interpretation=interpret_effect_size(math.sqrt(max(0.0, eta2))),
        confidence_interval=(0.0, 0.0),
        significant=float(p_val) < alpha,
        why_this_test="3+ groups with non-normal distributions; Kruskal-Wallis is the non-parametric equivalent of one-way ANOVA.",
    )


def load_csv_groups(csv_path: Path, group_col: str, metric_col: str) -> dict[str, list[float]]:
    """
    Load a CSV and split metric values by group column.

    Returns dict mapping group label → list of float values.
    Uses pandas for robust CSV parsing (handles quoting, missing values).
    """
    import pandas as pd
    df = pd.read_csv(csv_path)
    groups: dict[str, list[float]] = {}
    for group_label, sub_df in df.groupby(group_col):
        values = sub_df[metric_col].dropna().astype(float).tolist()
        groups[str(group_label)] = values
    return groups
