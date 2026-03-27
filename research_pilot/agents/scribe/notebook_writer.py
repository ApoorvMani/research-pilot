"""
Markdown notebook writer for the Scribe agent.

WHY MARKDOWN:
Markdown is the universal format for research notes — it renders in GitHub,
Obsidian, VS Code, Jupyter, and plain text editors. It is human-readable
even without a renderer, and easily converted to PDF or HTML.

WHY SKIP EMPTY FIELDS:
A notebook entry with decision="" and rationale="" is just noise. Skipping
empty fields keeps the notebook readable without gaps or "N/A" placeholders.
"""

from datetime import datetime
from pathlib import Path

from .models import LabNotebook, NotebookEntry, OpenQuestion, ResultsRow


def render_entry(entry: NotebookEntry) -> str:
    """
    Render one NotebookEntry as a Markdown block.

    WHY BOLD LABELS:
    **Decision:** format is scannable — a researcher can skim the notebook
    looking for specific entry types without reading every word.
    """
    lines = []

    ts_str = entry.timestamp.strftime("%Y-%m-%d %H:%M") if isinstance(entry.timestamp, datetime) else str(entry.timestamp)
    lines.append(f"### {entry.title}")
    lines.append(f"*{ts_str} | Phase: {entry.phase} | Agent: {entry.agent} | Type: {entry.event_type}*")
    lines.append("")

    if entry.body:
        lines.append(entry.body)
        lines.append("")

    if entry.decision:
        lines.append(f"**Decision:** {entry.decision}")
    if entry.rationale:
        lines.append(f"**Rationale:** {entry.rationale}")
    if entry.evidence:
        lines.append(f"**Evidence:** {entry.evidence}")
    if entry.alternatives:
        alts = "; ".join(entry.alternatives)
        lines.append(f"**Alternatives considered:** {alts}")
    if entry.next_steps:
        lines.append(f"**Next steps:** {entry.next_steps}")

    lines.append("")
    lines.append("---")
    lines.append("")

    return "\n".join(lines)


def render_results_table(rows: list[ResultsRow]) -> str:
    """
    Render a list of ResultsRows as a Markdown table.

    WHY INCLUDE CONFIG:
    The config column is what distinguishes one run from another. Without it,
    the table just shows "run 1: 0.34, run 2: 0.31" with no explanation of
    what changed between runs.
    """
    if not rows:
        return "*No results logged yet.*\n"

    lines = [
        "| Run | Config | Primary Metric | Notes |",
        "|-----|--------|----------------|-------|",
    ]

    for row in rows:
        # Abbreviate config for readability
        config_str = ", ".join(f"{k}={v}" for k, v in list(row.config.items())[:3])
        if len(row.config) > 3:
            config_str += "..."
        config_str = config_str or "—"
        notes = row.notes or "—"
        lines.append(f"| {row.run_idx} | {config_str} | {row.primary_metric:.4f} | {notes} |")

    return "\n".join(lines) + "\n"


def render_open_questions(questions: list[OpenQuestion]) -> str:
    """
    Render open questions as a Markdown checklist.

    Unresolved: `- [ ] question`
    Resolved: `- [x] question (answer)`
    """
    if not questions:
        return "*No open questions.*\n"

    lines = []
    for q in questions:
        if q.resolved:
            answer_note = f" *(Resolved: {q.answer})*" if q.answer else " *(Resolved)*"
            lines.append(f"- [x] {q.question}{answer_note}")
        else:
            lines.append(f"- [ ] {q.question}")

    return "\n".join(lines) + "\n"


def render_notebook(notebook: LabNotebook) -> str:
    """
    Assemble the full lab notebook Markdown document.

    Structure:
    1. Title + metadata
    2. All entries (chronological)
    3. Results table (if any)
    4. Open questions
    5. Reflections
    """
    today = datetime.now().strftime("%Y-%m-%d")
    lines = [
        f"# Lab Notebook — {notebook.project_title}",
        f"*Generated: {today} | {len(notebook.entries)} entries | {len(notebook.results_table)} runs logged*",
        "",
        "---",
        "",
    ]

    # All entries
    if notebook.entries:
        lines.append("## Research Log")
        lines.append("")
        for entry in notebook.entries:
            lines.append(render_entry(entry))
    else:
        lines.append("## Research Log")
        lines.append("")
        lines.append("*No entries yet.*")
        lines.append("")

    # Results table
    lines.append("## Results")
    lines.append("")
    lines.append(render_results_table(notebook.results_table))
    lines.append("")

    # Open questions
    lines.append("## Open Questions")
    lines.append("")
    lines.append(render_open_questions(notebook.open_questions))
    lines.append("")

    # Reflections
    if notebook.reflections:
        lines.append("## Reflections")
        lines.append("")
        for i, reflection in enumerate(notebook.reflections, 1):
            lines.append(f"### Reflection {i}")
            lines.append(reflection)
            lines.append("")

    return "\n".join(lines)


def write_notebook(notebook: LabNotebook, output_path: Path) -> None:
    """Write the rendered notebook to a Markdown file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_notebook(notebook), encoding="utf-8")
    notebook.output_path = str(output_path)
