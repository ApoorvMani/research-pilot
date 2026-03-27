"""
Figure generation for the Analyst agent.

WHY AGG BACKEND:
matplotlib.use('Agg') must be called before any other matplotlib import.
Agg is a non-interactive backend that renders to files without requiring
a display server — essential for running on servers, in Docker, or in
headless CI environments.

WHY PDF OUTPUT:
PDF is vector format — infinitely scalable without pixelation. IEEE papers
are printed (and reviewed as PDFs). Raster formats (PNG, JPEG) produce
blurry figures when printed at high DPI. LaTeX's \includegraphics handles
PDF figures natively.

WHY GRAYSCALE-FRIENDLY:
IEEE double-column papers are often read as printouts. Colour-only distinctions
between bars or lines are invisible in greyscale printing. Hatch patterns
('/', '\\\\', 'x', 'o', '.') are perceivable even in greyscale.
"""

import matplotlib
matplotlib.use('Agg')  # Must be before any other matplotlib import

import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path

from .models import FigureSpec

# IEEE single-column width in inches
_SINGLE_COL = (3.5, 2.5)
_DOUBLE_COL = (7.0, 3.0)

# Grayscale-friendly hatch patterns
_HATCHES = ['/', '\\\\', 'x', 'o', '.', '+', '*', 'O']

# Style settings for IEEE-ready figures
plt.rcParams.update({
    'font.size': 8,
    'axes.titlesize': 8,
    'axes.labelsize': 8,
    'xtick.labelsize': 7,
    'ytick.labelsize': 7,
    'legend.fontsize': 7,
    'figure.dpi': 300,
    'pdf.fonttype': 42,  # Embed fonts in PDF (required by some venues)
})


def _latex_includegraphics(filename: str) -> str:
    """Generate the LaTeX \includegraphics command for a figure file."""
    stem = Path(filename).stem
    return (
        f"\\begin{{figure}}[t]\n"
        f"  \\centering\n"
        f"  \\includegraphics[width=\\columnwidth]{{figures/{filename}}}\n"
        f"  \\caption{{CAPTION HERE}}\n"
        f"  \\label{{fig:{stem}}}\n"
        f"\\end{{figure}}"
    )


def bar_chart_comparison(
    data: dict[str, list[float]],
    metric_name: str,
    output_path: Path,
    caption: str = "",
    figsize: tuple = _SINGLE_COL,
) -> FigureSpec:
    """
    Grouped bar chart showing mean ± std for each group.

    WHY ERROR BARS:
    A bar chart without error bars is misleading — it shows means but hides
    variance. Error bars (±1 std) immediately convey distribution spread,
    which is essential for assessing statistical significance at a glance.

    Args:
        data: Dict mapping group label → list of float values.
        metric_name: Y-axis label (with units if applicable).
        output_path: Output .pdf path.
        caption: Figure caption text.
    """
    labels = list(data.keys())
    means = [np.mean(v) for v in data.values()]
    stds = [np.std(v, ddof=1) if len(v) > 1 else 0.0 for v in data.values()]

    fig, ax = plt.subplots(figsize=figsize)
    x_pos = np.arange(len(labels))

    bars = ax.bar(
        x_pos, means, yerr=stds,
        capsize=3, color='white', edgecolor='black',
        error_kw={'linewidth': 0.8},
    )

    # Apply hatch patterns for grayscale friendliness
    for bar, hatch in zip(bars, _HATCHES[:len(bars)]):
        bar.set_hatch(hatch)

    ax.set_xticks(x_pos)
    ax.set_xticklabels(labels, rotation=15 if len(labels) > 3 else 0, ha='right')
    ax.set_ylabel(metric_name)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)

    plt.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(str(output_path), bbox_inches='tight')
    plt.close(fig)

    filename = output_path.name
    return FigureSpec(
        filename=filename,
        figure_type="bar_chart",
        caption=caption,
        latex=_latex_includegraphics(filename),
        data_columns=labels,
    )


def box_plot(
    data: dict[str, list[float]],
    metric_name: str,
    output_path: Path,
    caption: str = "",
    figsize: tuple = _SINGLE_COL,
) -> FigureSpec:
    """
    Box plot comparing distributions across groups.

    WHY BOX PLOTS:
    Bar charts + error bars assume normal distribution. Box plots show the
    actual distribution shape (median, IQR, outliers) without assumptions.
    They are more informative for non-normal data, which is common in
    experiments with LLMs and human-in-the-loop components.
    """
    labels = list(data.keys())
    values = list(data.values())

    fig, ax = plt.subplots(figsize=figsize)
    bp = ax.boxplot(values, labels=labels, patch_artist=True,
                    medianprops={'color': 'black', 'linewidth': 1.5})

    for patch, hatch in zip(bp['boxes'], _HATCHES[:len(bp['boxes'])]):
        patch.set_facecolor('white')
        patch.set_hatch(hatch)

    ax.set_ylabel(metric_name)
    if len(labels) > 3:
        ax.set_xticklabels(labels, rotation=15, ha='right')
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)

    plt.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(str(output_path), bbox_inches='tight')
    plt.close(fig)

    filename = output_path.name
    return FigureSpec(
        filename=filename,
        figure_type="box_plot",
        caption=caption,
        latex=_latex_includegraphics(filename),
        data_columns=labels,
    )


def line_plot(
    x_values: list,
    y_series: dict[str, list[float]],
    x_label: str,
    y_label: str,
    output_path: Path,
    caption: str = "",
    figsize: tuple = _SINGLE_COL,
) -> FigureSpec:
    """
    Line plot for time-series data (performance over rounds/epochs).

    WHY DIFFERENT LINE STYLES:
    In greyscale printing, colour-only line distinctions disappear.
    Using solid/dashed/dotted/dash-dot styles ensures readability regardless
    of printing conditions.
    """
    line_styles = ['-', '--', ':', '-.', (0, (3, 1, 1, 1))]
    markers = ['o', 's', '^', 'D', 'v']

    fig, ax = plt.subplots(figsize=figsize)

    for idx, (label, y_vals) in enumerate(y_series.items()):
        ax.plot(
            x_values[:len(y_vals)], y_vals,
            linestyle=line_styles[idx % len(line_styles)],
            marker=markers[idx % len(markers)],
            markersize=3,
            color='black',
            alpha=0.7 - 0.1 * idx,
            label=label,
        )

    ax.set_xlabel(x_label)
    ax.set_ylabel(y_label)
    if len(y_series) > 1:
        ax.legend(loc='best', framealpha=0.9)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)

    plt.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(str(output_path), bbox_inches='tight')
    plt.close(fig)

    filename = output_path.name
    return FigureSpec(
        filename=filename,
        figure_type="line_plot",
        caption=caption,
        latex=_latex_includegraphics(filename),
        data_columns=list(y_series.keys()),
    )


def heatmap(
    matrix: list[list[float]],
    row_labels: list[str],
    col_labels: list[str],
    output_path: Path,
    caption: str = "",
    figsize: tuple = _SINGLE_COL,
) -> FigureSpec:
    """
    Heatmap for multi-dimensional results.

    WHY ANNOTATE VALUES:
    Heatmap colour scales are hard to read precisely. Annotating each cell
    with its value makes the figure self-contained — readers don't need to
    consult a colour scale to get the exact number.
    """
    mat = np.array(matrix)
    fig, ax = plt.subplots(figsize=figsize)
    im = ax.imshow(mat, cmap='Greys', aspect='auto', vmin=mat.min(), vmax=mat.max())

    ax.set_xticks(np.arange(len(col_labels)))
    ax.set_yticks(np.arange(len(row_labels)))
    ax.set_xticklabels(col_labels, rotation=45, ha='right')
    ax.set_yticklabels(row_labels)

    # Annotate cells
    for i in range(len(row_labels)):
        for j in range(len(col_labels)):
            val = mat[i, j]
            text_color = 'white' if val > (mat.max() + mat.min()) / 2 else 'black'
            ax.text(j, i, f"{val:.3f}", ha='center', va='center',
                    color=text_color, fontsize=6)

    plt.colorbar(im, ax=ax, shrink=0.8)
    plt.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(str(output_path), bbox_inches='tight')
    plt.close(fig)

    filename = output_path.name
    return FigureSpec(
        filename=filename,
        figure_type="heatmap",
        caption=caption,
        latex=_latex_includegraphics(filename),
        data_columns=col_labels,
    )
