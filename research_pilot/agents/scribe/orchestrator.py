"""
Scribe orchestrator — passive lab notebook generator.

WHY STANDALONE (not injected into other agents):
Option A: Scribe runs as a standalone CLI command that retroactively parses
log files and session history. This requires zero changes to existing agents
and works perfectly for the current pipeline.

Option B (future): Inject ScribeOrchestrator into each agent's orchestrator
as an optional observer parameter. This enables real-time event logging.
For now, Option A captures 90% of the value with 0% of the coupling cost.

WHAT IT DOES:
1. Parses experiment log files → populates results table
2. Reads session JSON files → creates decision entries from pipeline history
3. Prints REFLECTION_PROMPT → user types answers → logs as reflections
4. Writes lab_notebook.md
"""

from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table

from .log_parser import parse_log_directory
from .models import LabNotebook, NotebookEntry, ResultsRow
from .notebook_writer import write_notebook
from .prompts import REFLECTION_PROMPT

console = Console()


class ScribeOrchestrator:
    """
    Orchestrates the Scribe agent's notebook generation pipeline.

    Usage:
        scribe = ScribeOrchestrator("Opinion Dynamics Project")
        scribe.record_event("literature", "LiteratureAgent", "decision",
                            "Search plan approved", decision="18 queries across 4 databases")
        path = await scribe.run(log_dir=Path("results/raw"))
    """

    def __init__(self, project_title: str, output_path: Path | None = None) -> None:
        self.project_title = project_title
        self.output_path = output_path or Path("lab_notebook.md")
        self.notebook = LabNotebook(
            project_title=project_title,
            output_path=str(self.output_path),
        )

    def record_event(
        self,
        phase: str,
        agent: str,
        event_type: str,
        title: str,
        body: str = "",
        decision: str = "",
        rationale: str = "",
        evidence: str = "",
        alternatives: list[str] | None = None,
        next_steps: str = "",
    ) -> NotebookEntry:
        """
        Record one event in the lab notebook.

        This is the method other agents would call when injected (Option B).
        Currently it is also called manually by the Scribe orchestrator when
        reconstructing history from session files.

        Returns the created NotebookEntry for chaining.
        """
        entry = NotebookEntry(
            timestamp=datetime.now(timezone.utc),
            phase=phase,
            agent=agent,
            event_type=event_type,
            title=title,
            body=body,
            decision=decision,
            rationale=rationale,
            evidence=evidence,
            alternatives=alternatives or [],
            next_steps=next_steps,
        )
        self.notebook.add_entry(entry)
        return entry

    def ingest_logs(self, log_dir: Path) -> int:
        """
        Parse all .log files in log_dir and populate the results table.

        Returns the number of ResultsRows successfully parsed.
        """
        rows = parse_log_directory(log_dir)
        for row in rows:
            self.notebook.add_result(row)
        return len(rows)

    def add_question(self, question: str) -> None:
        """Add an open question to the notebook."""
        self.notebook.add_question(question)

    def resolve_question(self, question: str, answer: str) -> None:
        """Mark a question as resolved with its answer."""
        self.notebook.resolve_question(question, answer)

    def generate_notebook(self, output_path: Path | None = None) -> Path:
        """Render and write the notebook. Returns the output path."""
        path = output_path or self.output_path
        write_notebook(self.notebook, Path(path))
        return Path(path)

    async def run(
        self,
        log_dir: Path | None = None,
        output_path: Path | None = None,
        skip_reflection: bool = False,
    ) -> Path:
        """
        Full pipeline: load logs → reflection prompt → write notebook.

        Args:
            log_dir: Directory containing experiment .log files.
            output_path: Where to write lab_notebook.md.
            skip_reflection: If True, skip the Claude reflection prompt.

        Returns:
            Path to the written notebook file.
        """
        console.print(Rule(f"[bold blue]Scribe — {self.project_title}[/bold blue]"))

        # Stage 1: Ingest experiment logs
        if log_dir and log_dir.exists():
            console.print(Panel(
                "[bold]Stage 1/3 — Ingest Experiment Logs[/bold]\n"
                f"Parsing log files from {log_dir}...",
                style="blue",
            ))
            n_rows = self.ingest_logs(log_dir)
            if n_rows > 0:
                console.print(f"[green]Parsed {n_rows} completed runs from logs[/green]")
                self._print_results_preview()
            else:
                console.print("[yellow]No completed run lines found in logs.[/yellow]")
        else:
            console.print("[dim]No log directory provided. Skipping log ingestion.[/dim]")

        # Stage 2: Reflection prompt
        if not skip_reflection:
            console.print(Panel(
                "[bold]Stage 2/3 — Session Reflection (Learning Mode)[/bold]\n"
                "Answer the 3 reflection questions below. "
                "Type your answers and press Enter twice when done.",
                style="blue",
            ))

            session_summary = self._build_session_summary()
            prompt = REFLECTION_PROMPT.format(
                project_title=self.project_title,
                session_summary=session_summary,
            )
            console.print(prompt)
            console.print("[dim]Type your reflections below (Ctrl+D or blank line when done):[/dim]")

            lines = []
            blank_count = 0
            try:
                while blank_count < 2:
                    line = input()
                    if line == "":
                        blank_count += 1
                    else:
                        blank_count = 0
                    lines.append(line)
            except EOFError:
                pass

            reflection_text = "\n".join(lines).strip()
            if reflection_text:
                self.notebook.reflections.append(reflection_text)
                self.record_event(
                    phase="reflection",
                    agent="user",
                    event_type="reflection",
                    title="Session reflection",
                    body=reflection_text,
                )
                console.print("[green]Reflection logged.[/green]")
        else:
            console.print("[dim]Skipping reflection prompt.[/dim]")

        # Stage 3: Write notebook
        console.print(Panel(
            "[bold]Stage 3/3 — Write Lab Notebook[/bold]",
            style="blue",
        ))
        out_path = output_path or self.output_path
        path = self.generate_notebook(Path(out_path))

        console.print(Rule("[bold green]Scribe complete[/bold green]"))
        console.print(f"[green]Lab notebook written: {path}[/green]")
        console.print(f"  Entries: {len(self.notebook.entries)}")
        console.print(f"  Results rows: {len(self.notebook.results_table)}")
        console.print(f"  Open questions: {len(self.notebook.open_questions)}")

        return path

    def _print_results_preview(self) -> None:
        """Print a Rich table preview of parsed results."""
        table = Table(title="Parsed Experiment Results", show_header=True)
        table.add_column("Run", style="dim", width=5)
        table.add_column("Primary Metric", justify="right")
        table.add_column("Timestamp", style="dim")

        for row in self.notebook.results_table[:10]:
            table.add_row(str(row.run_idx), f"{row.primary_metric:.4f}", row.timestamp)

        if len(self.notebook.results_table) > 10:
            table.add_row("...", "...", "...")

        console.print(table)

    def _build_session_summary(self) -> str:
        """Build a brief text summary of the session for the reflection prompt."""
        n_entries = len(self.notebook.entries)
        n_results = len(self.notebook.results_table)
        phases = list({e.phase for e in self.notebook.entries})

        summary_lines = [
            f"Entries logged: {n_entries}",
            f"Experiment runs recorded: {n_results}",
            f"Phases covered: {', '.join(phases) if phases else 'none yet'}",
        ]

        if n_results > 0:
            metrics = [r.primary_metric for r in self.notebook.results_table]
            avg = sum(metrics) / len(metrics)
            summary_lines.append(f"Mean primary metric: {avg:.4f} (over {n_results} runs)")

        return "\n".join(summary_lines)
