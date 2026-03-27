"""
Experiment Architect orchestrator — 3-stage pipeline.

WHY 3 STAGES:
1. Intake questions collect user constraints (compute, time, ethics, tools).
   Without these, the protocol would be generic and unhelpful.
2. The architect prompt (+ domain additions) generates the full protocol.
3. The user imports Claude's JSON response → parsed into ExperimentProtocol.

WHY DOMAIN ADDITIONS:
Cybersecurity, ML, and LLM experiments have fundamentally different
methodological requirements. The additions system is more composable than
one huge monolithic prompt — the user can also request combinations
(e.g., "LLM-based cybersecurity experiment").

SESSION CONTINUITY:
The architect reads the LiteratureSession if provided, so it can include
nearest competitors and relevant baselines in the prompt context.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.syntax import Syntax

from ..architect.models import ExperimentProtocol
from ..architect.prompts import (
    ARCHITECT_PROMPT,
    CYBERSEC_ADDITIONS,
    INTAKE_QUESTIONS,
    LLM_ADDITIONS,
    ML_ADDITIONS,
)

console = Console()

# Domain → addition mapping
DOMAIN_ADDITIONS = {
    "cybersec": CYBERSEC_ADDITIONS,
    "cybersecurity": CYBERSEC_ADDITIONS,
    "ml": ML_ADDITIONS,
    "ai": ML_ADDITIONS,
    "llm": LLM_ADDITIONS,
    "nlp": LLM_ADDITIONS,
}


class ArchitectOrchestrator:
    """
    Orchestrates the Experiment Architect's 3-stage pipeline.

    Usage:
        orch = ArchitectOrchestrator()
        protocol = await orch.run(
            idea_title="Opinion dynamics for hallucination detection",
            method="random graph",
            problem="hallucination detection",
            compute="laptop",
            time_weeks=8,
            domain="llm",
        )
    """

    def __init__(self) -> None:
        pass

    async def run(
        self,
        idea_title: str,
        method: str,
        problem: str,
        compute: str = "",
        time_weeks: int = 8,
        domain: str = "general",
        literature_session=None,
        output_dir: Path | None = None,
    ) -> ExperimentProtocol:
        """
        Run the Experiment Architect pipeline.

        Args:
            idea_title: Title of the chosen research idea.
            method: Method component of the gap.
            problem: Problem component of the gap.
            compute: Compute resources available (from --compute flag).
            time_weeks: Weeks available for experiments (from --weeks flag).
            domain: Research domain for additions (cybersec/ml/llm/general).
            literature_session: Optional LiteratureSession for context.
            output_dir: Where to write protocol.json.

        Returns:
            ExperimentProtocol parsed from Claude's JSON response.
        """
        output_dir = output_dir or Path(".")
        output_dir.mkdir(parents=True, exist_ok=True)

        console.print(Rule(f"[bold blue]Experiment Architect — {idea_title}[/bold blue]"))

        # ------------------------------------------------------------------
        # Stage 1: Intake questions
        # ------------------------------------------------------------------
        user_constraints = await self._stage_intake(compute, time_weeks)

        # ------------------------------------------------------------------
        # Stage 2: Generate protocol (Claude)
        # ------------------------------------------------------------------
        await self._stage_generate_protocol(
            idea_title=idea_title,
            method=method,
            problem=problem,
            domain=domain,
            user_constraints=user_constraints,
            literature_session=literature_session,
        )

        # ------------------------------------------------------------------
        # Stage 3: Import and parse JSON protocol
        # ------------------------------------------------------------------
        protocol = await self._stage_import_protocol(
            idea_title=idea_title,
            method=method,
            problem=problem,
            domain=domain,
            user_constraints=user_constraints,
            output_dir=output_dir,
        )

        console.print(Rule("[bold green]Experiment Architect complete[/bold green]"))
        console.print(f"[green]Protocol saved to: {output_dir}/protocol.json[/green]")
        self._print_protocol_summary(protocol)

        return protocol

    # ------------------------------------------------------------------
    # Stage implementations
    # ------------------------------------------------------------------

    async def _stage_intake(self, compute: str, time_weeks: int) -> dict:
        """Stage 1: Collect user constraints via intake questions."""
        console.print(Panel(
            "[bold]Stage 1/3 — Intake Questions[/bold]\n"
            "Answer these questions so the protocol is tailored to your constraints.",
            style="blue",
        ))
        console.print(INTAKE_QUESTIONS)

        # Pre-populate from CLI flags if provided
        constraints = {
            "compute": compute or "",
            "tools": [],
            "time_budget": f"{time_weeks} weeks" if time_weeks else "",
            "ethical_constraints": "",
            "existing_code": "starting from scratch",
            "reviewer_validation": "",
        }

        if compute:
            console.print(f"[dim]Compute pre-filled from --compute flag: {compute}[/dim]")
        if time_weeks:
            console.print(f"[dim]Time budget pre-filled from --weeks flag: {time_weeks} weeks[/dim]")

        console.print(
            "\n[dim]Answer any unanswered questions above, "
            "then press Enter to continue...[/dim]"
        )
        try:
            user_answers = input().strip()
            if user_answers:
                # Simple parsing: if user provided answers, store as raw text
                constraints["raw_answers"] = user_answers
        except EOFError:
            pass

        return constraints

    async def _stage_generate_protocol(
        self,
        idea_title: str,
        method: str,
        problem: str,
        domain: str,
        user_constraints: dict,
        literature_session=None,
    ) -> None:
        """Stage 2: Print architect prompt for Claude."""
        console.print(Panel(
            "[bold]Stage 2/3 — Protocol Generation[/bold]\n"
            "Paste the prompt below into Claude. Claude will generate a complete "
            "9-section experiment protocol in JSON format.",
            style="blue",
        ))

        # Get nearest competitors from literature session if available
        nearest_papers = "None (run Literature Agent first for context)"
        if literature_session:
            must_cite = getattr(literature_session, "must_cite", [])
            if must_cite:
                nearest_papers = ", ".join(must_cite[:5])

        # Build the tools list from constraints
        tools_list = user_constraints.get("tools", [])
        tools_str = ", ".join(tools_list) if tools_list else user_constraints.get("compute", "standard Python stack")

        # Build base prompt
        prompt = ARCHITECT_PROMPT.format(
            idea_title=idea_title,
            method=method,
            problem=problem,
            nearest_papers=nearest_papers,
            compute_description=user_constraints.get("compute", "not specified"),
            tools_list=tools_str,
            time_budget=user_constraints.get("time_budget", "8 weeks"),
            ethical_constraints=user_constraints.get("ethical_constraints", "standard"),
            domain=domain,
        )

        # Append domain-specific additions
        domain_addition = DOMAIN_ADDITIONS.get(domain.lower(), "")
        if domain_addition:
            prompt += f"\n\n{domain_addition}"

        console.print(Syntax(prompt, "text", theme="monokai", word_wrap=True))
        console.print("\n[dim]Press Enter after copying the prompt to Claude...[/dim]")
        try:
            input()
        except EOFError:
            pass

    async def _stage_import_protocol(
        self,
        idea_title: str,
        method: str,
        problem: str,
        domain: str,
        user_constraints: dict,
        output_dir: Path,
    ) -> ExperimentProtocol:
        """Stage 3: Import Claude's JSON response and parse into ExperimentProtocol."""
        console.print(Panel(
            "[bold]Stage 3/3 — Import Protocol JSON[/bold]\n"
            "Paste Claude's JSON response below, or provide the path to a JSON file.\n"
            "Type [cyan]file:/path/to/protocol.json[/cyan] to load from file, "
            "or paste JSON directly and press [cyan]Ctrl+D[/cyan] (EOF) when done.",
            style="blue",
        ))

        protocol_data = {}

        console.print("[dim]Paste JSON here (Ctrl+D when done):[/dim]")
        lines = []
        try:
            while True:
                line = input()
                if line.startswith("file:"):
                    # Load from file
                    file_path = Path(line[5:].strip())
                    if file_path.exists():
                        protocol_data = json.loads(file_path.read_text())
                    else:
                        console.print(f"[red]File not found: {file_path}[/red]")
                    break
                lines.append(line)
        except EOFError:
            raw = "\n".join(lines).strip()
            if raw:
                try:
                    protocol_data = json.loads(raw)
                except json.JSONDecodeError as e:
                    console.print(f"[yellow]JSON parse error: {e}. Using empty protocol.[/yellow]")

        if not protocol_data:
            # Create a minimal placeholder protocol
            console.print("[yellow]No protocol data provided — creating placeholder.[/yellow]")
            protocol_data = {
                "protocol_name": idea_title.lower().replace(" ", "_")[:30],
                "research_questions": [{"id": "RQ1", "question": "TBD", "hypothesis": "H1: TBD", "variables_tested": []}],
                "variables": {"independent": [], "dependent": [], "control": []},
                "methodology_steps": ["Steps to be filled from Claude's response"],
                "baselines": [{"name": "Random baseline", "why": "Lower bound", "implementation": "TBD"}],
                "primary_metrics": ["accuracy"],
                "secondary_metrics": [],
                "statistical_tests": [{"test_name": "Mann-Whitney U", "reason": "Non-parametric", "groups": [], "alpha": 0.05, "effect_size_measure": "Cohen's d"}],
                "timeline_weeks": [{"week": 1, "tasks": ["Setup"], "deliverable": "Environment ready"}],
                "risks": [{"risk": "Insufficient compute", "likelihood": "medium", "mitigation": "Reduce scale"}],
            }

        # Inject metadata not in Claude's JSON
        protocol_data["idea_title"] = idea_title
        protocol_data["method"] = method
        protocol_data["problem"] = problem
        protocol_data["domain"] = domain
        protocol_data["compute"] = user_constraints.get("compute", "")
        protocol_data["time_budget"] = user_constraints.get("time_budget", "")

        # Flatten variables dict to list
        if isinstance(protocol_data.get("variables"), dict):
            variables_list = []
            for var_type, vars_in_type in protocol_data["variables"].items():
                for v in vars_in_type:
                    if isinstance(v, dict):
                        v["type"] = var_type
                        variables_list.append(v)
            protocol_data["variables"] = variables_list

        protocol = ExperimentProtocol.from_dict(protocol_data)

        # Save protocol.json
        protocol_path = output_dir / "protocol.json"
        protocol_path.write_text(json.dumps(protocol.to_dict(), indent=2))
        console.print(f"[green]Protocol written to {protocol_path}[/green]")

        return protocol

    def _print_protocol_summary(self, protocol: ExperimentProtocol) -> None:
        """Print a concise summary of the generated protocol."""
        console.print("\n[bold]Protocol Summary:[/bold]")
        console.print(f"  Name:   {protocol.protocol_name}")
        console.print(f"  Domain: {protocol.domain}")
        console.print(f"  RQs:    {len(protocol.research_questions)}")
        console.print(f"  Vars:   {len(protocol.variables)} ({len([v for v in protocol.variables if v.type == 'independent'])} independent)")
        console.print(f"  Baselines: {len(protocol.baselines)}")
        console.print(f"  Timeline: {len(protocol.timeline_weeks)} weeks")
        console.print(f"  Risks: {len(protocol.risks)}")

        if protocol.research_questions:
            console.print("\n[bold]Research Questions:[/bold]")
            for rq in protocol.research_questions:
                console.print(f"  {rq.id}: {rq.question}")
