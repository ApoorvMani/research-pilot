"""
Analyst orchestrator — 6-stage analysis pipeline.

STAGE FLOW:
1. Load data — read CSVs with pandas, display summary
2. Descriptive stats — compute for all numeric columns, print Rich table
3. Statistical tests — run pre-specified tests OR print STAT_TEST_SELECTION_PROMPT
4. Generate figures — bar charts + box plots for primary metric by group
5. Generate tables — main results + descriptive
6. Claude: Interpretation + Findings narrative (two separate prompts)

WHY PRE-SPECIFIED TESTS:
If the Architect agent ran first and specified statistical tests in protocol.json,
we use those directly and skip the STAT_TEST_SELECTION_PROMPT. This is the
preferred workflow — methodological decisions should be made before seeing data,
not after (pre-registration principle).
"""

import json
import uuid
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.syntax import Syntax
from rich.table import Table

from .figures import bar_chart_comparison, box_plot
from .models import AnalysisSession, StatTestResult
from .prompts import FINDINGS_NARRATIVE_PROMPT, INTERPRETATION_PROMPT, STAT_TEST_SELECTION_PROMPT
from .stats import (
    descriptive_stats,
    run_anova,
    run_kruskal,
    run_mannwhitney,
    run_ttest,
)
from .tables import descriptive_table, main_results_table

console = Console()


class AnalystOrchestrator:
    """
    Orchestrates the Analyst's 6-stage analysis pipeline.

    Usage:
        orch = AnalystOrchestrator(output_dir=Path("analysis/"))
        session = await orch.run(
            data_files=[Path("results/raw/results.csv")],
            protocol=protocol,
        )
    """

    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = output_dir or Path("analysis")

    async def run(
        self,
        data_files: list[Path],
        protocol=None,           # ExperimentProtocol | None
        research_questions: list[str] | None = None,
        output_dir: Path | None = None,
        local_only: bool = False,
    ) -> AnalysisSession:
        """
        Run the full analysis pipeline.

        Args:
            data_files: Paths to input CSV files.
            protocol: ExperimentProtocol from the Architect (optional).
            research_questions: Override RQs if no protocol provided.
            output_dir: Where to write figures, tables, session JSON.
            local_only: If True, skip all Claude prompts.

        Returns:
            AnalysisSession with all computed results.
        """
        output_dir = output_dir or self.output_dir
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "figures").mkdir(exist_ok=True)
        (output_dir / "tables").mkdir(exist_ok=True)

        session_id = str(uuid.uuid4())[:8]
        rqs = research_questions or []
        if protocol:
            rqs = rqs or [rq.question for rq in getattr(protocol, 'research_questions', [])]

        session = AnalysisSession(
            session_id=session_id,
            data_files=[str(f) for f in data_files],
            research_questions=rqs,
        )

        console.print(Rule(f"[bold blue]Analyst — Session {session_id}[/bold blue]"))

        # ------------------------------------------------------------------
        # Stage 1: Load data
        # ------------------------------------------------------------------
        all_data = self._stage_load_data(data_files)
        if not all_data:
            console.print("[red]No data loaded. Check file paths.[/red]")
            return session

        # ------------------------------------------------------------------
        # Stage 2: Descriptive statistics
        # ------------------------------------------------------------------
        self._stage_descriptive(session, all_data, output_dir)

        # ------------------------------------------------------------------
        # Stage 3: Statistical tests
        # ------------------------------------------------------------------
        await self._stage_statistical_tests(
            session, all_data, protocol, rqs, output_dir, local_only
        )

        # ------------------------------------------------------------------
        # Stage 4: Figures
        # ------------------------------------------------------------------
        self._stage_figures(session, all_data, protocol, output_dir)

        # ------------------------------------------------------------------
        # Stage 5: Tables
        # ------------------------------------------------------------------
        self._stage_tables(session, output_dir)

        # ------------------------------------------------------------------
        # Stage 6: Claude interpretation + narrative
        # ------------------------------------------------------------------
        if not local_only:
            await self._stage_narrative(session, rqs, protocol)

        # Save session
        session_path = output_dir / f"analysis_session_{session_id}.json"
        session_path.write_text(json.dumps(session.to_dict(), indent=2))

        console.print(Rule("[bold green]Analyst complete[/bold green]"))
        console.print(f"[green]Session saved: {session_path}[/green]")
        console.print(f"  Figures: {len(session.figures)}")
        console.print(f"  Tables:  {len(session.tables)}")
        console.print(f"  Tests:   {len(session.tests)}")

        return session

    # ------------------------------------------------------------------
    # Stage implementations
    # ------------------------------------------------------------------

    def _stage_load_data(self, data_files: list[Path]) -> dict:
        """Stage 1: Load CSV files into a dict of DataFrames."""
        import pandas as pd

        console.print(Panel(
            "[bold]Stage 1/6 — Load Data[/bold]",
            style="blue",
        ))

        all_data = {}
        for path in data_files:
            try:
                df = pd.read_csv(path)
                all_data[path.name] = df
                console.print(f"  [green]✓[/green] {path.name}: {len(df)} rows × {len(df.columns)} cols")
                # Show numeric columns
                num_cols = df.select_dtypes(include='number').columns.tolist()
                console.print(f"    Numeric: {', '.join(num_cols[:6])}")
            except Exception as e:
                console.print(f"  [red]✗[/red] {path.name}: {e}")

        return all_data

    def _stage_descriptive(self, session: AnalysisSession, all_data: dict, output_dir: Path) -> None:
        """Stage 2: Compute and display descriptive statistics."""
        console.print(Panel(
            "[bold]Stage 2/6 — Descriptive Statistics[/bold]",
            style="blue",
        ))

        table = Table(title="Descriptive Statistics", show_header=True)
        table.add_column("Variable")
        table.add_column("N", justify="right")
        table.add_column("Mean", justify="right")
        table.add_column("Std", justify="right")
        table.add_column("Min", justify="right")
        table.add_column("Max", justify="right")
        table.add_column("Normal?", justify="center")

        for df_name, df in all_data.items():
            for col in df.select_dtypes(include='number').columns:
                values = df[col].dropna().tolist()
                if not values:
                    continue
                stats = descriptive_stats(values, col, "all")
                session.descriptive.append(stats)

                normal_str = ""
                if stats.shapiro_p is not None:
                    normal_str = "[green]Yes[/green]" if stats.shapiro_p > 0.05 else "[yellow]No[/yellow]"

                table.add_row(
                    col, str(stats.count),
                    f"{stats.mean:.4f}", f"{stats.std:.4f}",
                    f"{stats.min:.4f}", f"{stats.max:.4f}",
                    normal_str,
                )

        console.print(table)

    async def _stage_statistical_tests(
        self, session, all_data, protocol, rqs, output_dir, local_only
    ) -> None:
        """Stage 3: Run statistical tests (pre-specified or Claude-selected)."""
        console.print(Panel(
            "[bold]Stage 3/6 — Statistical Tests[/bold]",
            style="blue",
        ))

        # Check if protocol has pre-specified tests
        pre_specified = []
        if protocol:
            pre_specified = getattr(protocol, 'statistical_tests', [])

        if pre_specified:
            console.print("[dim]Using pre-specified tests from protocol...[/dim]")
            # Run each pre-specified test
            for test_spec in pre_specified:
                result = self._run_prespecified_test(test_spec, all_data)
                if result:
                    session.tests.append(result)
                    console.print(f"  [green]✓[/green] {test_spec.test_name}: p={result.p_value:.4f}, effect={result.effect_size:.3f}")
        elif not local_only:
            # Print STAT_TEST_SELECTION_PROMPT for Claude
            data_summary = self._build_data_summary(all_data)
            normality_summary = self._build_normality_summary(session.descriptive)
            rqs_text = "\n".join(f"  {rq}" for rq in rqs) if rqs else "  (No RQs specified)"

            prompt = STAT_TEST_SELECTION_PROMPT.format(
                data_summary=data_summary,
                normality_results=normality_summary,
                rqs_text=rqs_text,
            )
            console.print(Syntax(prompt, "text", theme="monokai", word_wrap=True))
            console.print("\n[dim]Press Enter after importing test selection results (or 's' to skip)...[/dim]")
            try:
                user_in = input().strip().lower()
                if user_in != 's':
                    # Try to parse JSON from stdin
                    lines = []
                    try:
                        while True:
                            line = input()
                            if not line:
                                break
                            lines.append(line)
                    except EOFError:
                        pass
                    # Would parse here in full implementation
            except EOFError:
                pass
        else:
            console.print("[dim]local_only=True, skipping statistical test selection.[/dim]")

    def _run_prespecified_test(self, test_spec, all_data) -> StatTestResult | None:
        """Run one pre-specified statistical test against the loaded data."""
        # Find the first DataFrame with enough numeric columns
        for df_name, df in all_data.items():
            num_cols = df.select_dtypes(include='number').columns.tolist()
            if len(num_cols) < 1:
                continue

            # Primary metric column (first numeric that looks like a result)
            metric_col = num_cols[0]

            # Try to get group column
            group_cols = [c for c in df.columns if c not in num_cols]

            try:
                if group_cols:
                    groups_dict: dict = {}
                    for grp_label, sub_df in df.groupby(group_cols[0]):
                        vals = sub_df[metric_col].dropna().tolist()
                        if vals:
                            groups_dict[str(grp_label)] = vals

                    if len(groups_dict) < 2:
                        continue

                    group_names = list(groups_dict.keys())
                    groups = list(groups_dict.values())

                    test_name = test_spec.test_name.lower()
                    rq = getattr(test_spec, 'research_question', '') or test_spec.test_name
                    alpha = getattr(test_spec, 'alpha', 0.05)

                    if "mann" in test_name or "whitney" in test_name:
                        return run_mannwhitney(groups[0], groups[1], group_names[:2], rq, alpha)
                    elif "t-test" in test_name or "ttest" in test_name:
                        return run_ttest(groups[0], groups[1], group_names[:2], rq, alpha)
                    elif "kruskal" in test_name:
                        return run_kruskal(groups, group_names, rq, alpha)
                    elif "anova" in test_name:
                        return run_anova(groups, group_names, rq, alpha)
            except Exception as e:
                console.print(f"[yellow]Warning: Could not run {test_spec.test_name}: {e}[/yellow]")

        return None

    def _stage_figures(self, session, all_data, protocol, output_dir: Path) -> None:
        """Stage 4: Generate bar charts and box plots."""
        console.print(Panel(
            "[bold]Stage 4/6 — Generate Figures[/bold]",
            style="blue",
        ))

        figures_dir = output_dir / "figures"

        for df_name, df in all_data.items():
            num_cols = df.select_dtypes(include='number').columns.tolist()
            cat_cols = [c for c in df.columns if c not in num_cols]

            if not num_cols:
                continue

            metric_col = num_cols[0]  # primary metric

            if cat_cols:
                group_col = cat_cols[0]
                groups_dict: dict = {}
                for label, sub_df in df.groupby(group_col):
                    vals = sub_df[metric_col].dropna().tolist()
                    if vals:
                        groups_dict[str(label)] = vals

                if len(groups_dict) >= 2:
                    # Bar chart
                    bar_path = figures_dir / f"fig_bar_{metric_col}.pdf"
                    fig_spec = bar_chart_comparison(
                        groups_dict, metric_col, bar_path,
                        caption=f"Mean {metric_col} by {group_col} (error bars: ±1 std).",
                    )
                    session.figures.append(fig_spec)
                    console.print(f"  [green]✓[/green] {bar_path.name}")

                    # Box plot
                    box_path = figures_dir / f"fig_box_{metric_col}.pdf"
                    box_spec = box_plot(
                        groups_dict, metric_col, box_path,
                        caption=f"Distribution of {metric_col} by {group_col}.",
                    )
                    session.figures.append(box_spec)
                    console.print(f"  [green]✓[/green] {box_path.name}")

        if not session.figures:
            console.print("[dim]No group column found — skipping grouped figures.[/dim]")

    def _stage_tables(self, session, output_dir: Path) -> None:
        """Stage 5: Generate LaTeX tables."""
        console.print(Panel(
            "[bold]Stage 5/6 — Generate Tables[/bold]",
            style="blue",
        ))

        tables_dir = output_dir / "tables"

        # Descriptive stats table
        if session.descriptive:
            desc_path = tables_dir / "tab_descriptive.tex"
            table_spec = descriptive_table(session.descriptive, desc_path)
            session.tables.append(table_spec)
            console.print(f"  [green]✓[/green] {desc_path.name}")

        # Main results table from test results
        if session.tests:
            method_results = {}
            for t in session.tests:
                method_results[t.test_name] = {
                    "mean": t.test_statistic,
                    "std": 0.0,
                    "p_value": t.p_value,
                }

            results_path = tables_dir / "tab_main_results.tex"
            table_spec = main_results_table(
                method_results, "test statistic", results_path,
                caption="Statistical test results for each research question.",
            )
            session.tables.append(table_spec)
            console.print(f"  [green]✓[/green] {results_path.name}")

    async def _stage_narrative(self, session, rqs, protocol) -> None:
        """Stage 6: Print interpretation + findings narrative prompts for Claude."""
        console.print(Panel(
            "[bold]Stage 6/6 — Interpretation + Findings Narrative (Claude)[/bold]",
            style="blue",
        ))

        rqs_text = "\n".join(f"  {rq}" for rq in rqs) if rqs else "  (No RQs specified)"
        protocol_summary = ""
        if protocol:
            protocol_summary = f"Method: {getattr(protocol, 'method', '')}, Problem: {getattr(protocol, 'problem', '')}"

        test_results_json = json.dumps([
            {"rq": t.research_question, "test": t.test_name, "p": t.p_value,
             "effect": t.effect_size, "significant": t.significant}
            for t in session.tests
        ], indent=2) if session.tests else "[]"

        # Interpretation prompt
        prompt1 = INTERPRETATION_PROMPT.format(
            test_results_json=test_results_json,
            rqs_text=rqs_text,
            protocol_summary=protocol_summary,
        )
        console.print("[bold]Prompt A — Interpretation:[/bold]")
        console.print(Syntax(prompt1, "text", theme="monokai", word_wrap=True))
        console.print("\n[dim]Press Enter after importing interpretation results...[/dim]")
        try:
            input()
        except EOFError:
            pass

        # Findings narrative prompt
        prompt2 = FINDINGS_NARRATIVE_PROMPT.format(
            rqs_text=rqs_text,
            full_results_json=test_results_json,
            protocol_summary=protocol_summary,
        )
        console.print("\n[bold]Prompt B — Findings Narrative:[/bold]")
        console.print(Syntax(prompt2, "text", theme="monokai", word_wrap=True))
        console.print("\n[dim]Press Enter after importing findings narrative...[/dim]")
        try:
            input()
        except EOFError:
            pass

    def _build_data_summary(self, all_data: dict) -> str:
        """Build a text summary of loaded data for the test selection prompt."""
        lines = []
        for name, df in all_data.items():
            num_cols = df.select_dtypes(include='number').columns.tolist()
            cat_cols = [c for c in df.columns if c not in num_cols]
            lines.append(f"File: {name} ({len(df)} rows)")
            lines.append(f"  Numeric columns: {', '.join(num_cols)}")
            lines.append(f"  Categorical columns: {', '.join(cat_cols)}")
            if cat_cols:
                for col in cat_cols[:2]:
                    groups = df[col].value_counts().to_dict()
                    lines.append(f"  {col} groups: {dict(list(groups.items())[:5])}")
        return "\n".join(lines)

    def _build_normality_summary(self, descriptive) -> str:
        """Build normality test summary for the test selection prompt."""
        lines = []
        for s in descriptive:
            if s.shapiro_p is not None:
                normal = "normal" if s.shapiro_p > 0.05 else "non-normal"
                lines.append(f"  {s.variable} ({s.group}): Shapiro-Wilk p={s.shapiro_p:.4f} ({normal})")
        return "\n".join(lines) if lines else "  Normality tests not computed."
