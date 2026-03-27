"""
Experiment Runner orchestrator — 2-stage pipeline.

STAGE 1: Generate scaffold locally from templates (all files except
         `execute_single_run()` body). No Claude needed.

STAGE 2: Print RUNNER_PROMPT with protocol context → Claude fills in
         the experiment-specific logic (execute_single_run body).

WHY THIS SPLIT:
The boilerplate (argument parsing, logging, checkpointing, config loading,
CSV output) is identical for every experiment. Generating it locally is
fast and reliable. Only the experiment-specific logic differs — and that's
what Claude is good at: understanding the research protocol and writing
the computation that implements it.

WHY NOT GENERATE EVERYTHING WITH CLAUDE:
Claude-generated code for boilerplate is inconsistent and sometimes introduces
bugs (wrong import paths, missing error handling). Templates produce
predictable, tested code. Claude's code is used only where its understanding
of research methodology is needed.
"""

import json
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.syntax import Syntax
from rich.table import Table

from ..architect.models import ExperimentProtocol
from ..runner.models import GeneratedExperiment, GeneratedFile
from ..runner.prompts import RUNNER_PROMPT
from ..runner.templates import render_all_templates

console = Console()


class RunnerOrchestrator:
    """
    Orchestrates the Experiment Runner's 2-stage pipeline.

    Usage:
        orch = RunnerOrchestrator(output_dir=Path("experiments/"))
        experiment = await orch.run(protocol, output_dir=Path("experiments/"))
    """

    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = output_dir or Path("experiments")

    async def run(
        self,
        protocol: ExperimentProtocol,
        output_dir: Path | None = None,
    ) -> GeneratedExperiment:
        """
        Run the Experiment Runner pipeline.

        Args:
            protocol: ExperimentProtocol from the Architect agent.
            output_dir: Directory to write experiment files. Defaults to
                        experiments/{protocol_name}/.

        Returns:
            GeneratedExperiment with all generated files and run command.
        """
        output_dir = output_dir or (self.output_dir / protocol.protocol_name)
        output_dir.mkdir(parents=True, exist_ok=True)

        console.print(Rule(f"[bold blue]Experiment Runner — {protocol.protocol_name}[/bold blue]"))

        # ------------------------------------------------------------------
        # Stage 1: Generate scaffold locally
        # ------------------------------------------------------------------
        generated = await self._stage_generate_scaffold(protocol, output_dir)

        # ------------------------------------------------------------------
        # Stage 2: Print RUNNER_PROMPT for Claude to fill in experiment logic
        # ------------------------------------------------------------------
        await self._stage_fill_experiment_logic(protocol, generated)

        console.print(Rule("[bold green]Experiment Runner complete[/bold green]"))
        self._print_scaffold_summary(generated, output_dir)

        return generated

    # ------------------------------------------------------------------
    # Stage implementations
    # ------------------------------------------------------------------

    async def _stage_generate_scaffold(
        self, protocol: ExperimentProtocol, output_dir: Path
    ) -> GeneratedExperiment:
        """Stage 1: Render templates and write all scaffold files locally."""
        console.print(Panel(
            "[bold]Stage 1/2 — Generate Scaffold (local)[/bold]\n"
            "Generating boilerplate experiment files from templates...",
            style="blue",
        ))

        # Build config_vars YAML block from protocol independent variables
        config_vars = _protocol_to_config_vars(protocol)

        # Get nearest competitor from baselines
        nearest_competitor = "existing state-of-the-art"
        if protocol.baselines:
            # Find the non-trivial baseline
            sota = [b for b in protocol.baselines if b.get("name", "").lower() not in ("random", "naive")]
            if sota:
                nearest_competitor = sota[0].get("name", nearest_competitor)

        # Get experiment requirements (tool names → pip packages)
        experiment_requirements = _protocol_to_requirements(protocol)

        # Render all templates
        rendered = render_all_templates(
            experiment_name=protocol.protocol_name,
            description=protocol.idea_title,
            config_vars=config_vars,
            primary_metric=protocol.primary_metrics[0] if protocol.primary_metrics else "primary_metric",
            secondary_metrics=protocol.secondary_metrics,
            experiment_requirements=experiment_requirements,
            nearest_competitor=nearest_competitor,
        )

        # Create utils/ subdirectory
        (output_dir / "utils").mkdir(parents=True, exist_ok=True)
        (output_dir / "results" / "raw").mkdir(parents=True, exist_ok=True)
        (output_dir / "results" / "processed").mkdir(parents=True, exist_ok=True)
        (output_dir / "results" / "figures").mkdir(parents=True, exist_ok=True)

        # Write __init__.py for utils
        (output_dir / "utils" / "__init__.py").write_text("# utils package\n")

        # Write all generated files
        generated_files = []
        file_descriptions = {
            "run_experiment.py": "Main experiment loop with checkpointing",
            "run_baselines.py": "Baseline comparison scripts",
            "collect_results.py": "Aggregates raw CSVs into processed summary",
            "config.yaml": "All experiment parameters in one place",
            "requirements.txt": "Python dependencies",
            "setup.sh": "Environment setup (venv + pip install)",
            "utils/logging_utils.py": "Scribe-compatible structured logging",
            "utils/checkpoint.py": "Save/resume checkpoint functions",
            "utils/metrics.py": "Evaluation metric functions",
        }

        for filename, content in rendered.items():
            file_path = output_dir / filename
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.write_text(content)

            generated_files.append(GeneratedFile(
                filename=filename,
                content=content,
                description=file_descriptions.get(filename, ""),
            ))
            console.print(f"  [green]✓[/green] {filename}")

        # Make setup.sh executable
        import os
        setup_sh = output_dir / "setup.sh"
        if setup_sh.exists():
            os.chmod(setup_sh, 0o755)

        generated = GeneratedExperiment(
            protocol_name=protocol.protocol_name,
            output_dir=str(output_dir),
            files=generated_files,
            run_command="python run_experiment.py",
            setup_command="bash setup.sh",
        )

        console.print(f"\n[green]Generated {len(generated_files)} files in {output_dir}[/green]")
        return generated

    async def _stage_fill_experiment_logic(
        self, protocol: ExperimentProtocol, generated: GeneratedExperiment
    ) -> None:
        """Stage 2: Print RUNNER_PROMPT for Claude to fill execute_single_run()."""
        console.print(Panel(
            "[bold]Stage 2/2 — Fill Experiment Logic (Claude)[/bold]\n"
            "The scaffold is ready. Now paste this prompt into Claude to get "
            "the experiment-specific code for [cyan]execute_single_run()[/cyan].\n\n"
            "After Claude responds, paste its code into [cyan]run_experiment.py[/cyan] "
            "and [cyan]run_baselines.py[/cyan] at the marked TODO sections.",
            style="blue",
        ))

        # Build prompt context from protocol
        rqs_text = "\n".join(
            f"  {rq.id}: {rq.question}\n  Hypothesis: {rq.hypothesis}"
            for rq in protocol.research_questions
        ) or "  (No RQs defined — add from protocol)"

        independent_vars = "\n".join(
            f"  - {v.name}: {v.values} ({v.rationale})"
            for v in protocol.variables
            if v.type == "independent"
        ) or "  (None defined)"

        dependent_vars = "\n".join(
            f"  - {v.name} ({v.rationale})"
            for v in protocol.variables
            if v.type == "dependent"
        ) or "  (None defined)"

        methodology_text = "\n".join(
            f"  {i+1}. {step}"
            for i, step in enumerate(protocol.methodology_steps)
        ) or "  (No steps defined — add from protocol)"

        protocol_summary = f"""\
Name: {protocol.protocol_name}
Idea: {protocol.idea_title}
Method: {protocol.method}
Problem: {protocol.problem}
Domain: {protocol.domain}
Compute: {protocol.compute}
Baselines: {[b.get('name', '') for b in protocol.baselines]}
Primary metrics: {protocol.primary_metrics}"""

        prompt = RUNNER_PROMPT.format(
            protocol_summary=protocol_summary,
            rqs_text=rqs_text,
            independent_vars=independent_vars,
            dependent_vars=dependent_vars,
            methodology_steps=methodology_text,
            compute_description=protocol.compute or "standard Python environment",
        )

        console.print(Syntax(prompt, "text", theme="monokai", word_wrap=True))
        console.print("\n[dim]Press Enter after you have updated the generated files with Claude's code...[/dim]")
        try:
            input()
        except EOFError:
            pass

    def _print_scaffold_summary(self, generated: GeneratedExperiment, output_dir: Path) -> None:
        """Print a summary table of all generated files."""
        console.print("\n[bold]Generated experiment scaffold:[/bold]")
        console.print(generated.file_listing())

        console.print("\n[bold]Next steps:[/bold]")
        console.print(f"  1. [cyan]cd {output_dir}[/cyan]")
        console.print(f"  2. [cyan]{generated.setup_command}[/cyan]   ← install deps")
        console.print(f"  3. [cyan]source .venv/bin/activate[/cyan]")
        console.print(f"  4. [cyan]python run_experiment.py --dry-run[/cyan]   ← validate")
        console.print(f"  5. [cyan]{generated.run_command}[/cyan]   ← run experiment")
        console.print(f"  6. [cyan]python run_baselines.py[/cyan]")
        console.print(f"  7. [cyan]python collect_results.py --verbose[/cyan]")


# ---------------------------------------------------------------------------
# Helper functions for template parameter generation
# ---------------------------------------------------------------------------

def _protocol_to_config_vars(protocol: ExperimentProtocol) -> str:
    """
    Convert protocol independent variables to a YAML config block.

    WHY YAML BLOCK:
    The config.yaml file needs proper YAML indentation. We build it here
    rather than in the template to keep the template readable.
    """
    lines = ["variables:"]

    independent = [v for v in protocol.variables if v.type == "independent"]
    if independent:
        for v in independent:
            lines.append(f"  {v.name.lower().replace(' ', '_')}:")
            if v.values:
                # If values look numeric, format without quotes
                lines.append(f"    values: {v.values}")
                lines.append(f"    # {v.rationale}")
            else:
                lines.append(f"    values: []  # {v.rationale}")
    else:
        lines.append("  # Add independent variables from your protocol")
        lines.append("  factor_1:")
        lines.append("    values: [0.1, 0.5, 0.9]")

    return "\n".join(lines)


def _protocol_to_requirements(protocol: ExperimentProtocol) -> str:
    """
    Infer pip requirements from protocol domain and tool mentions.

    WHY KEYWORD MATCHING:
    The protocol's compute and domain fields often mention specific tools.
    Mapping these to pip packages saves the researcher from manually
    figuring out package names.
    """
    reqs = set()

    domain = protocol.domain.lower()
    if "llm" in domain or "nlp" in domain or "language" in domain:
        reqs.update(["transformers>=4.40", "torch>=2.0", "openai>=1.0"])
    if "ml" in domain or "ai" in domain:
        reqs.update(["torch>=2.0", "scikit-learn>=1.3"])
    if "cybersec" in domain or "security" in domain:
        reqs.update(["requests>=2.31", "python-nmap>=0.7"])
    if "graph" in domain or "network" in domain:
        reqs.update(["networkx>=3.0"])

    # Check tools mentioned in protocol
    tools_str = " ".join(protocol.tools_available or []).lower()
    if "ollama" in tools_str:
        reqs.add("ollama>=0.1")
    if "vllm" in tools_str:
        reqs.add("vllm>=0.4")
    if "hugging" in tools_str or "transformers" in tools_str:
        reqs.add("transformers>=4.40")

    return "\n".join(sorted(reqs)) or "# Add experiment-specific packages here"
