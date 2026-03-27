"""
Reviewer orchestrator (Agent 8).

WHY BOUNDED REVISION LOOP:
Without a cap, the revision loop could run forever. 3 rounds maps to
the real submission cycle: initial submission → major revision → minor revision.
After 3 rounds, the paper should either be ready to submit or the authors
need to make a bigger decision about scope.

WHY LOCAL FIRST:
Reference completeness, figure/table cross-references, and word count can
all be checked locally without Claude. Running these first means Claude's
review focuses on substantive issues, not mechanical ones that a script
can catch.

WHY ADVERSARIAL:
The stress test asks Claude to be hostile — to find every weakness a
reviewer could possibly raise. Authors who do this before submission
consistently get better outcomes than those who don't.
"""

from __future__ import annotations

import json
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ...storage.session_state import new_session_id, save_session
from .checkers import (
    check_figure_references,
    check_references,
    check_table_references,
    count_words_in_tex,
)
from .models import (
    ChecklistItem,
    ReviewReport,
    ReviewSession,
    StressTestChallenge,
)
from .prompts import CHECKLIST_REVIEW_PROMPT, REVISION_GUIDANCE_PROMPT, STRESS_TEST_PROMPT

console = Console()

_MAX_ROUNDS = 3


class ReviewerOrchestrator:
    """
    Orchestrates the multi-round review + revision loop.

    Usage:
        orch = ReviewerOrchestrator(paper_dir=Path("paper/"))
        await orch.run(composer_session_id="composer_001")
    """

    def __init__(self, paper_dir: Path):
        self.paper_dir = Path(paper_dir)
        self.session_id = new_session_id("reviewer")
        self.review_session: ReviewSession | None = None

    async def run(
        self,
        composer_session_id: str = "",
        resume_session_id: str | None = None,
    ) -> ReviewSession:
        """
        Run the review loop.

        Each round:
          1. Local checks (references, figure refs, table refs, word count)
          2. Print CHECKLIST_REVIEW_PROMPT → pause for Claude
          3. Import checklist JSON → parse into ReviewReport
          4. Print STRESS_TEST_PROMPT → pause for Claude
          5. Import stress test JSON → append to ReviewReport
          6. Show summary and revision instructions
          7. If accepted or max rounds reached → exit

        Args:
            composer_session_id: Session ID of the Composer run being reviewed.
            resume_session_id: If set, loads existing review session.

        Returns:
            Completed ReviewSession.
        """
        # Load or initialise session
        if resume_session_id:
            session_path = self.paper_dir / f"{resume_session_id}_review.json"
            if session_path.exists():
                self.review_session = ReviewSession.load(session_path)
                console.print(f"[green]Resumed review session from {session_path}[/green]")
            else:
                self.review_session = ReviewSession(
                    session_id=self.session_id,
                    composer_session_id=composer_session_id,
                )
        else:
            self.review_session = ReviewSession(
                session_id=self.session_id,
                composer_session_id=composer_session_id,
            )

        console.print(
            Panel(
                f"[bold cyan]Reviewer — Agent 8[/bold cyan]\n"
                f"Session: {self.session_id}\n"
                f"Max rounds: {_MAX_ROUNDS}\n\n"
                f"This agent runs a structured review + adversarial stress test.\n"
                f"For each round, copy each prompt into Claude, then import the JSON.",
                title="Paper Reviewer",
            )
        )

        while not self.review_session.is_complete():
            round_num = self.review_session.current_round()
            console.print(f"\n[bold yellow]═══ REVIEW ROUND {round_num}/{_MAX_ROUNDS} ═══[/bold yellow]")

            # Stage 1: Local checks
            local_result = self._run_local_checks()
            self._print_local_check_summary(local_result)

            # Stage 2: Checklist review prompt
            self._print_checklist_prompt(round_num)

            # Stage 3: Stress test prompt
            self._print_stress_test_prompt(round_num)

            console.print(
                f"\n[bold]After importing both responses, run:[/bold]\n"
                f"  [bold cyan]rp review --import-checklist checklist.json "
                f"--import-stress stress.json --session {self.session_id}[/bold cyan]\n"
                f"to record this round and proceed to revision guidance."
            )

            # In automation mode we break here and wait for import.
            # The CLI's import handler calls add_round() to continue.
            break

        self._save_session()
        return self.review_session

    def add_round(
        self,
        checklist_json: dict,
        stress_test_json: dict,
        round_number: int | None = None,
    ) -> ReviewReport:
        """
        Record a completed review round from Claude's JSON responses.

        Called by the CLI after the user imports both checklist and stress test JSONs.
        """
        if self.review_session is None:
            raise RuntimeError("No review session loaded.")

        rn = round_number or self.review_session.current_round()

        # Parse checklist
        checklist = [
            ChecklistItem.from_dict(item)
            for item in checklist_json.get("checklist", [])
        ]

        # Parse stress test
        stress_challenges = [
            StressTestChallenge.from_dict(c)
            for c in stress_test_json.get("stress_test_challenges", [])
        ]

        report = ReviewReport(
            round_number=rn,
            checklist=checklist,
            stress_test_challenges=stress_challenges,
            overall_recommendation=checklist_json.get("overall_recommendation", "major_revision"),
            summary=checklist_json.get("summary", ""),
            revision_instructions=checklist_json.get("revision_instructions", []),
        )

        # Run local reference check
        tex_path = self.paper_dir / "paper" / "main.tex"
        bib_path = self.paper_dir / "paper" / "references.bib"
        report.reference_check = check_references(tex_path, bib_path)

        self.review_session.reports.append(report)

        # Update status
        if report.overall_recommendation == "accept":
            self.review_session.status = "accepted"
        elif rn >= _MAX_ROUNDS:
            self.review_session.status = "in_progress"  # Will show final summary

        self._print_round_summary(report)
        self._save_session()

        # If more rounds needed, print revision guidance prompt
        if (
            self.review_session.status != "accepted"
            and rn < _MAX_ROUNDS
        ):
            self._print_revision_guidance_prompt(report)

        return report

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _run_local_checks(self) -> dict:
        """Run all local (non-Claude) checks on the paper."""
        tex_path = self.paper_dir / "paper" / "main.tex"
        bib_path = self.paper_dir / "paper" / "references.bib"

        result = {
            "tex_exists": tex_path.exists(),
            "bib_exists": bib_path.exists(),
        }

        if tex_path.exists():
            tex_content = tex_path.read_text(encoding="utf-8", errors="replace")
            result["word_count"] = count_words_in_tex(tex_content)
            result["figure_refs"] = check_figure_references(tex_content)
            result["table_refs"] = check_table_references(tex_content)

        if tex_path.exists() and bib_path.exists():
            ref_check = check_references(tex_path, bib_path)
            result["reference_check"] = ref_check.to_dict()

        return result

    def _print_local_check_summary(self, result: dict) -> None:
        """Display local check results as a Rich table."""
        table = Table(title="Local Checks", show_header=True)
        table.add_column("Check", style="cyan")
        table.add_column("Status")
        table.add_column("Details")

        if not result.get("tex_exists"):
            table.add_row("main.tex", "[red]MISSING[/red]", str(self.paper_dir / "paper" / "main.tex"))
        else:
            table.add_row(
                "main.tex",
                "[green]EXISTS[/green]",
                f"~{result.get('word_count', 0)} words",
            )

        if not result.get("bib_exists"):
            table.add_row("references.bib", "[yellow]MISSING[/yellow]", "No .bib file found")

        ref = result.get("reference_check", {})
        if ref:
            missing = ref.get("missing_from_bib", [])
            status = "[green]PASS[/green]" if ref.get("passed") else "[red]FAIL[/red]"
            detail = f"Missing from .bib: {missing}" if missing else f"{ref.get('total_cite_keys', 0)} cite keys found"
            table.add_row("Reference completeness", status, detail)

        fig_refs = result.get("figure_refs", {})
        if fig_refs:
            missing = fig_refs.get("missing_labels", [])
            status = "[green]PASS[/green]" if fig_refs.get("passed") else "[red]FAIL[/red]"
            detail = f"Missing labels: {missing}" if missing else "All fig refs OK"
            table.add_row("Figure references", status, detail)

        tab_refs = result.get("table_refs", {})
        if tab_refs:
            missing = tab_refs.get("missing_labels", [])
            status = "[green]PASS[/green]" if tab_refs.get("passed") else "[red]FAIL[/red]"
            detail = f"Missing labels: {missing}" if missing else "All table refs OK"
            table.add_row("Table references", status, detail)

        console.print(table)

    def _get_paper_content(self) -> str:
        """Read the paper's main.tex, truncated for prompt context."""
        tex_path = self.paper_dir / "paper" / "main.tex"
        if not tex_path.exists():
            return "[main.tex not found — assemble paper first with `rp compose --assemble`]"
        content = tex_path.read_text(encoding="utf-8", errors="replace")
        # Truncate to ~8000 chars to fit in prompt context
        if len(content) > 8000:
            content = content[:8000] + "\n... [truncated for context window] ..."
        return content

    def _get_title(self) -> str:
        """Extract title from main.tex."""
        tex_path = self.paper_dir / "paper" / "main.tex"
        if not tex_path.exists():
            return "Unknown Title"
        import re
        content = tex_path.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"\\title\{([^}]+)\}", content)
        return m.group(1) if m else "Unknown Title"

    def _print_checklist_prompt(self, round_num: int) -> None:
        """Print the checklist review prompt."""
        title = self._get_title()
        paper_content = self._get_paper_content()

        prompt = CHECKLIST_REVIEW_PROMPT.format(
            round_number=round_num,
            max_rounds=_MAX_ROUNDS,
            title=title,
            paper_content=paper_content,
        )
        console.print(
            Panel(
                prompt,
                title=f"[bold yellow]CHECKLIST REVIEW — Round {round_num}[/bold yellow]",
                subtitle="Copy this prompt into Claude",
            )
        )

    def _print_stress_test_prompt(self, round_num: int) -> None:
        """Print the adversarial stress test prompt."""
        title = self._get_title()
        paper_content = self._get_paper_content()

        # Get checklist summary from current round (may not exist yet)
        latest = self.review_session.latest_report() if self.review_session else None
        checklist_summary = ""
        if latest:
            failing = [i for i in latest.checklist if not i.passed]
            checklist_summary = "\n".join(
                f"- [{i.severity.upper()}] {i.criterion}: {i.comment}"
                for i in failing[:10]
            )

        prompt = STRESS_TEST_PROMPT.format(
            round_number=round_num,
            title=title,
            checklist_summary=checklist_summary or "No checklist results yet — generate independently.",
            paper_content=paper_content,
        )
        console.print(
            Panel(
                prompt,
                title=f"[bold red]ADVERSARIAL STRESS TEST — Round {round_num}[/bold red]",
                subtitle="Copy this prompt into Claude",
            )
        )

    def _print_revision_guidance_prompt(self, report: ReviewReport) -> None:
        """Print the revision guidance prompt for the next round."""
        title = self._get_title()
        paper_content = self._get_paper_content()

        failing = [
            f"- [{i.severity.upper()}] {i.criterion}: {i.comment}"
            for i in report.checklist if not i.passed
        ]
        previous_issues = "\n".join(failing[:10])

        fatal = [
            f"- {c.challenge}"
            for c in report.stress_test_challenges if c.is_fatal
        ]
        non_fatal = [
            f"- {c.challenge}"
            for c in report.stress_test_challenges if not c.is_fatal
        ]
        previous_challenges = "\n".join(fatal[:5] + non_fatal[:5])

        prompt = REVISION_GUIDANCE_PROMPT.format(
            round_number=report.round_number,
            previous_issues=previous_issues,
            previous_challenges=previous_challenges,
            updated_paper_content=paper_content,
        )
        console.print(
            Panel(
                prompt,
                title=f"[bold green]REVISION GUIDANCE — After Round {report.round_number}[/bold green]",
                subtitle="Copy this prompt into Claude after revising the paper",
            )
        )

    def _print_round_summary(self, report: ReviewReport) -> None:
        """Display a summary of a completed review round."""
        critical = report.critical_failures()
        fatals = report.fatal_challenges()

        table = Table(title=f"Round {report.round_number} Summary", show_header=True)
        table.add_column("Metric", style="cyan")
        table.add_column("Value")

        total = len(report.checklist)
        passed = sum(1 for i in report.checklist if i.passed)
        table.add_row("Checklist items passed", f"{passed}/{total}")
        table.add_row("Critical failures", str(len(critical)))
        table.add_row("Fatal stress test issues", str(len(fatals)))
        table.add_row("Overall recommendation", report.overall_recommendation.upper())

        console.print(table)

        if report.revision_instructions:
            console.print("\n[bold]Revision instructions (priority order):[/bold]")
            for i, instr in enumerate(report.revision_instructions, 1):
                console.print(f"  {i}. {instr}")

    def _save_session(self) -> None:
        """Persist the review session."""
        if self.review_session is None:
            return
        path = self.paper_dir / f"{self.review_session.session_id}_review.json"
        self.review_session.save(path)
        save_session(self.session_id, self.review_session.to_dict(), "reviewer")
