"""
LaTeX table generation for the Analyst agent.

WHY BOOKTABS:
The booktabs package (\\toprule, \\midrule, \\bottomrule) produces professional
tables without vertical lines. IEEE and most top venues require this style —
vertical lines are considered outdated typographic practice. Reviewers notice.

WHY LOCAL GENERATION:
LaTeX table syntax is mechanical and error-prone. Generating it locally from
a Python data structure eliminates manual transcription errors (wrong column
count, mismatched & counts, missing \\\\ line endings).
"""

from pathlib import Path

from .models import DescriptiveStats, TableSpec


def significance_marker(p_value: float) -> str:
    """
    Return a significance marker string based on p-value.

    Convention: * p<0.05, ** p<0.01, *** p<0.001 (standard in academic papers).
    """
    if p_value < 0.001:
        return "***"
    if p_value < 0.01:
        return "**"
    if p_value < 0.05:
        return "*"
    return ""


def _latex_value(mean: float, std: float, is_best: bool = False) -> str:
    """Format mean ± std, bolded if this is the best result."""
    value = f"{mean:.3f} $\\pm$ {std:.3f}"
    if is_best:
        return f"\\textbf{{{value}}}"
    return value


def main_results_table(
    method_results: dict[str, dict],
    primary_metric: str,
    output_path: Path,
    caption: str = "Comparison of methods on primary metric.",
    higher_is_better: bool = True,
) -> TableSpec:
    """
    Generate a LaTeX comparison table (methods × metrics).

    Args:
        method_results: {method_name: {"mean": float, "std": float, "p_value": float}}
        primary_metric: Name of the metric column.
        output_path: Where to write the .tex file.
        caption: Table caption.
        higher_is_better: If True, bold the highest mean; else bold the lowest.

    Returns:
        TableSpec with full LaTeX content.
    """
    if not method_results:
        latex = "% No results to display\n"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(latex)
        return TableSpec(filename=output_path.name, caption=caption, latex_content=latex)

    methods = list(method_results.keys())
    means = [method_results[m].get("mean", 0.0) for m in methods]
    best_mean = max(means) if higher_is_better else min(means)

    label = Path(output_path).stem

    lines = [
        "\\begin{table}[t]",
        "\\centering",
        f"\\caption{{{caption}}}",
        f"\\label{{tab:{label}}}",
        "\\begin{tabular}{lcc}",
        "\\toprule",
        f"Method & {primary_metric} & Sig. \\\\",
        "\\midrule",
    ]

    for method in methods:
        r = method_results[method]
        mean = r.get("mean", 0.0)
        std = r.get("std", 0.0)
        p_val = r.get("p_value", 1.0)
        sig = significance_marker(p_val)
        is_best = (mean == best_mean)
        val_str = _latex_value(mean, std, is_best)
        lines.append(f"{method} & {val_str} & {sig} \\\\")

    lines += [
        "\\bottomrule",
        "\\end{tabular}",
        "\\footnotesize{* $p<0.05$, ** $p<0.01$, *** $p<0.001$ (vs.~baseline)}",
        "\\end{table}",
    ]

    latex = "\n".join(lines) + "\n"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(latex)

    return TableSpec(
        filename=output_path.name,
        caption=caption,
        latex_content=latex,
    )


def descriptive_table(
    stats_list: list[DescriptiveStats],
    output_path: Path,
    caption: str = "Descriptive statistics for experimental variables.",
) -> TableSpec:
    """
    Generate a descriptive statistics table.

    Columns: Variable, Group, N, Mean, Std, Min, Max, Median.
    """
    label = Path(output_path).stem

    lines = [
        "\\begin{table}[t]",
        "\\centering",
        f"\\caption{{{caption}}}",
        f"\\label{{tab:{label}}}",
        "\\begin{tabular}{llccccc}",
        "\\toprule",
        "Variable & Group & $N$ & Mean & Std & Min & Max \\\\",
        "\\midrule",
    ]

    for s in stats_list:
        lines.append(
            f"{s.variable} & {s.group} & {s.count} & "
            f"{s.mean:.3f} & {s.std:.3f} & {s.min:.3f} & {s.max:.3f} \\\\"
        )

    lines += [
        "\\bottomrule",
        "\\end{tabular}",
        "\\end{table}",
    ]

    latex = "\n".join(lines) + "\n"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(latex)

    return TableSpec(
        filename=output_path.name,
        caption=caption,
        latex_content=latex,
    )
