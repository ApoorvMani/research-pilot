"""
Paper Composer orchestrator (Agent 7).

WHY SECTION-BY-SECTION:
Generating all 9 sections in one prompt produces generic, repetitive output.
Each section is generated separately with tailored context — only the inputs
that section actually needs are passed. Results improve dramatically.

WHY OPTION A (print-and-paste):
The Composer uses the same pattern as all other agents: print a prompt,
user pastes into Claude, imports the JSON response. This keeps the system
fully transparent — every writing decision is visible and auditable.

SECTION ORDER:
We generate in a specific order so later sections can reference earlier ones:
  Abstract (last to write, but listed first in paper)
  Methodology → Experimental Setup → Results → Discussion → Conclusion
  → Related Work → Introduction → Abstract → Future Work
This is how experienced researchers write: bottom-up, not top-down.
"""

from __future__ import annotations

import json
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ...storage.session_state import new_session_id, save_session
from .assembler import assemble_paper, import_section_from_json
from .models import PaperManuscript
from .prompts import (
    ABSTRACT_PROMPT,
    CONCLUSION_PROMPT,
    DISCUSSION_PROMPT,
    EXPERIMENTAL_SETUP_PROMPT,
    FUTURE_WORK_PROMPT,
    INTRODUCTION_PROMPT,
    METHODOLOGY_PROMPT,
    RELATED_WORK_PROMPT,
    RESULTS_PROMPT,
)

console = Console()

# Writing order: generate methodology first so results/discussion can reference it.
# Abstract is written last (it summarises everything).
_WRITING_ORDER = [
    "Methodology",
    "Experimental Setup",
    "Results",
    "Discussion",
    "Conclusion",
    "Related Work",
    "Introduction",
    "Abstract",
    "Future Work",
]

_SECTION_PROMPTS = {
    "Abstract": ABSTRACT_PROMPT,
    "Introduction": INTRODUCTION_PROMPT,
    "Related Work": RELATED_WORK_PROMPT,
    "Methodology": METHODOLOGY_PROMPT,
    "Experimental Setup": EXPERIMENTAL_SETUP_PROMPT,
    "Results": RESULTS_PROMPT,
    "Discussion": DISCUSSION_PROMPT,
    "Conclusion": CONCLUSION_PROMPT,
    "Future Work": FUTURE_WORK_PROMPT,
}


class ComposerOrchestrator:
    """
    Orchestrates the section-by-section paper generation pipeline.

    Usage:
        orch = ComposerOrchestrator(output_dir=Path("paper/"))
        await orch.run(protocol, analysis_session, literature_session)
    """

    def __init__(self, output_dir: Path):
        self.output_dir = Path(output_dir)
        self.session_id = new_session_id("composer")
        self.manuscript: PaperManuscript | None = None

    async def run(
        self,
        protocol: dict,
        analysis_session: dict | None = None,
        literature_session: dict | None = None,
        title: str = "",
        authors: list[str] | None = None,
        resume_session_id: str | None = None,
    ) -> PaperManuscript:
        """
        Run the Composer pipeline.

        If resume_session_id is provided, loads the existing manuscript and
        continues from where it left off (re-prompts only pending sections).

        Args:
            protocol: ExperimentProtocol.to_dict() from the Architect.
            analysis_session: AnalysisSession.to_dict() from the Analyst.
            literature_session: LiteratureSession dict from the Literature agent.
            title: Paper title (can be set later via import).
            authors: List of author name strings.
            resume_session_id: If set, loads existing manuscript and continues.

        Returns:
            Completed PaperManuscript.
        """
        # Load or initialise manuscript
        if resume_session_id:
            session_path = self.output_dir / f"{resume_session_id}_manuscript.json"
            if session_path.exists():
                self.manuscript = PaperManuscript.load(session_path)
                console.print(f"[green]Resumed manuscript from {session_path}[/green]")
            else:
                console.print(f"[yellow]Session {resume_session_id} not found; starting fresh.[/yellow]")
                self.manuscript = PaperManuscript(
                    session_id=self.session_id,
                    title=title,
                    authors=authors or [],
                )
        else:
            self.manuscript = PaperManuscript(
                session_id=self.session_id,
                title=title,
                authors=authors or [],
            )

        console.print(
            Panel(
                f"[bold cyan]Paper Composer — Agent 7[/bold cyan]\n"
                f"Session: {self.session_id}\n"
                f"Pending sections: {len(self.manuscript.pending_sections())}/9\n\n"
                f"This agent generates each section separately.\n"
                f"For each section, copy the prompt into Claude, then run:\n"
                f"  [bold]rp import <section_name> <response.json>[/bold]",
                title="Paper Composer",
            )
        )

        # Build shared context from protocol + analysis
        context = self._build_context(protocol, analysis_session, literature_session)

        # Generate each pending section in writing order
        pending_names = {s.name for s in self.manuscript.pending_sections()}
        for section_name in _WRITING_ORDER:
            if section_name not in pending_names:
                console.print(f"[dim]  ✓ {section_name} already drafted[/dim]")
                continue

            self._print_section_prompt(section_name, context)
            self._save_manuscript()

        # Final assembly
        console.print("\n[bold green]All section prompts generated.[/bold green]")
        console.print(
            "Once all sections are imported, run:\n"
            "  [bold]rp compose --assemble --session {session_id}[/bold]\n"
            "to assemble the final main.tex".format(session_id=self.session_id)
        )

        return self.manuscript

    def import_section(self, section_name: str, json_response: dict) -> None:
        """
        Import a Claude JSON response for a section into the manuscript.

        Call this after the user pastes a section response back:
            rp import --section "Abstract" response.json

        Args:
            section_name: Section name string.
            json_response: Parsed dict from Claude's JSON response.
        """
        if self.manuscript is None:
            raise RuntimeError("No manuscript loaded. Run `run()` first.")

        import_section_from_json(self.manuscript, section_name, json_response)
        console.print(f"[green]✓ Imported: {section_name}[/green]")
        self._save_manuscript()

    def assemble(
        self,
        bib_source: Path | None = None,
        figures_source_dir: Path | None = None,
        tables_source_dir: Path | None = None,
    ) -> Path:
        """
        Assemble the final LaTeX project from the current manuscript.

        Returns path to the paper output directory.
        """
        if self.manuscript is None:
            raise RuntimeError("No manuscript loaded.")

        paper_dir = self.output_dir / "paper"
        assemble_paper(
            self.manuscript,
            paper_dir,
            bib_source=bib_source,
            figures_source_dir=figures_source_dir,
            tables_source_dir=tables_source_dir,
        )

        self.manuscript.output_dir = str(paper_dir)
        self._save_manuscript()

        console.print(
            Panel(
                f"[bold green]Paper assembled at: {paper_dir}[/bold green]\n\n"
                f"To compile:\n"
                f"  cd {paper_dir} && bash compile.sh\n\n"
                f"Output: {paper_dir}/main.pdf",
                title="Assembly Complete",
            )
        )
        return paper_dir

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _build_context(
        self,
        protocol: dict,
        analysis_session: dict | None,
        literature_session: dict | None,
    ) -> dict:
        """Build a shared context dict for prompt formatting."""
        context = {
            "title": self.manuscript.title if self.manuscript else "",
            "protocol_summary": "",
            "protocol_json": "",
            "problem": "",
            "method": "",
            "key_results": "See analysis session.",
            "lit_summary": "",
            "taxonomy": "",
            "citation_graph_summary": "",
            "datasets_and_baselines": "",
            "findings_narrative": "",
            "figures_and_tables": "",
            "results_summary": "",
            "rqs_and_hypotheses": "",
            "key_finding": "",
            "contributions": "",
            "data_limitations": "",
            "unexpected_results": "",
            "open_questions": "",
        }

        if protocol:
            context["protocol_json"] = json.dumps(protocol, indent=2)[:3000]
            context["protocol_summary"] = str(protocol.get("overview", ""))[:500]
            context["problem"] = str(protocol.get("problem_statement", ""))[:200]
            context["method"] = str(protocol.get("proposed_method", ""))[:200]
            rqs = protocol.get("research_questions", [])
            context["rqs_and_hypotheses"] = json.dumps(rqs, indent=2)[:1000]
            baselines = protocol.get("baselines", [])
            datasets = protocol.get("datasets", [])
            context["datasets_and_baselines"] = (
                f"Datasets: {json.dumps(datasets)[:500]}\n"
                f"Baselines: {json.dumps(baselines)[:500]}"
            )

        if analysis_session:
            findings = analysis_session.get("findings_narrative", {})
            context["findings_narrative"] = json.dumps(findings, indent=2)[:2000]
            key_finding = analysis_session.get("key_finding", "")
            context["key_finding"] = key_finding
            test_results = analysis_session.get("test_results", [])
            context["key_results"] = json.dumps(test_results[:3], indent=2)[:1500]
            context["results_summary"] = context["key_results"]
            data_limitations = analysis_session.get("data_limitations", [])
            context["data_limitations"] = "\n".join(f"- {l}" for l in data_limitations)
            unexpected = analysis_session.get("unexpected_results", [])
            context["unexpected_results"] = "\n".join(f"- {u}" for u in unexpected)
            figures = analysis_session.get("figures", [])
            tables = analysis_session.get("tables", [])
            context["figures_and_tables"] = (
                f"Figures: {json.dumps([f.get('filename') for f in figures])}\n"
                f"Tables: {json.dumps([t.get('filename') for t in tables])}"
            )

        if literature_session:
            taxonomy = literature_session.get("taxonomy", {})
            context["taxonomy"] = json.dumps(taxonomy, indent=2)[:2000]
            lit_summary = literature_session.get("gap_statement", "")
            context["lit_summary"] = lit_summary[:500]
            cg = literature_session.get("citation_graph", {})
            roles = cg.get("roles", {}) if isinstance(cg, dict) else {}
            context["citation_graph_summary"] = f"Node roles: {json.dumps(roles)[:500]}"
            open_qs = literature_session.get("open_questions", [])
            context["open_questions"] = "\n".join(f"- {q}" for q in open_qs[:5])

        return context

    def _print_section_prompt(self, section_name: str, context: dict) -> None:
        """Print the prompt for a section and display instructions."""
        prompt_template = _SECTION_PROMPTS[section_name]

        # Some prompts use fields not in context; provide safe fallbacks
        safe_context = {
            "title": context.get("title", ""),
            "protocol_summary": context.get("protocol_summary", ""),
            "protocol_json": context.get("protocol_json", ""),
            "problem": context.get("problem", ""),
            "method": context.get("method", ""),
            "key_results": context.get("key_results", ""),
            "lit_summary": context.get("lit_summary", ""),
            "taxonomy": context.get("taxonomy", ""),
            "citation_graph_summary": context.get("citation_graph_summary", ""),
            "datasets_and_baselines": context.get("datasets_and_baselines", ""),
            "findings_narrative": context.get("findings_narrative", ""),
            "figures_and_tables": context.get("figures_and_tables", ""),
            "results_summary": context.get("results_summary", ""),
            "rqs_and_hypotheses": context.get("rqs_and_hypotheses", ""),
            "key_finding": context.get("key_finding", ""),
            "contributions": context.get("contributions", ""),
            "data_limitations": context.get("data_limitations", ""),
            "unexpected_results": context.get("unexpected_results", ""),
            "open_questions": context.get("open_questions", ""),
        }

        try:
            prompt = prompt_template.format(**safe_context)
        except KeyError as e:
            prompt = f"[PROMPT FORMATTING ERROR: missing key {e}]\n\n{prompt_template}"

        console.print(
            Panel(
                prompt,
                title=f"[bold yellow]SECTION: {section_name}[/bold yellow]",
                subtitle="Copy this prompt into Claude",
            )
        )
        console.print(
            f"After Claude responds, import with:\n"
            f"  [bold]rp compose --import-section \"{section_name}\" "
            f"--session {self.session_id} response.json[/bold]\n"
        )

    def _save_manuscript(self) -> None:
        """Persist the current manuscript state."""
        if self.manuscript is None:
            return
        path = self.output_dir / f"{self.manuscript.session_id}_manuscript.json"
        self.manuscript.save(path)
        save_session(self.session_id, self.manuscript.to_dict(), "composer")
