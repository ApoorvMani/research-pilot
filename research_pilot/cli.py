"""
ResearchPilot CLI — Click-based command-line interface.

COMMANDS:
  rp scout "domain"          — Run the Idea Scout discovery pipeline
  rp literature "title"      — Run the Literature Agent
  rp architect               — Run the Experiment Architect
  rp runner                  — Run the Experiment Runner (generates scripts)
  rp scribe                  — Run the Scribe (parses logs, writes lab notebook)
  rp analyse                 — Run the Analyst (stats, figures, tables)
  rp compose                 — Run the Paper Composer (generates IEEE LaTeX)
  rp review                  — Run the Reviewer (checklist + stress test)
  rp project                 — Manage research projects (manifest of all sessions)
  rp status                  — Show database statistics
  rp export-bib              — Export all BibTeX entries
  rp import <file>           — Import Claude classification results
  rp sessions                — List saved discovery sessions

WHY CLICK:
Click's decorator-based API keeps command definitions concise.
Automatic --help generation means researchers don't need to read docs.
Rich handles all terminal formatting outside of Click's control.
"""

import asyncio
import json
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from .config import DB_PATH, SESSIONS_DIR
from .storage.database import init_db, get_db_stats, get_all_bibtex
from .storage.session_state import list_sessions

console = Console()


def _print_focused_result(result, console):
    """Print FocusedScoutResult in a concise, readable format."""
    from rich.table import Table
    from rich.panel import Panel

    if result.gap_confirmed:
        verdict = f"[bold green]✓ GAP CONFIRMED ({result.novelty_score:.2f})[/bold green]"
    else:
        verdict = f"[bold red]✗ ALREADY EXISTS ({result.novelty_score:.2f})[/bold red]"

    console.print(Panel(
        f"[bold]Focused Scout[/bold] — {result.anchor[:80]}\n\n"
        f"Verdict: {verdict}\n\n"
        f"{result.summary}",
        expand=False
    ))

    all_papers = (
        result.builds_on_papers + result.missed_papers +
        result.future_work_papers + result.related_papers
    )
    if all_papers:
        table = Table(title="Papers Found", show_lines=True)
        table.add_column("Category", style="dim", width=12)
        table.add_column("Title", width=50)
        table.add_column("Year", width=6)
        table.add_column("Score", width=7)

        for p in all_papers[:20]:
            table.add_row(
                p.get("category", "related"),
                p.get("title", "")[:48],
                str(p.get("year", "")),
                f"{p.get('score', 0):.2f}" if "score" in p else "-"
            )
        console.print(table)

    console.print(f"\n[dim]Queries run: {len(result.queries_run)} | "
                  f"Model calls: {result.calls_used} | "
                  f"Cache hits: {result.cache_hits}[/dim]")


@click.group()
def cli():
    """ResearchPilot — AI-powered research co-pilot."""


@cli.command()
@click.argument("domain")
@click.option("--months", default=12, show_default=True, help="Look back N months")
@click.option("--top", default=10, show_default=True, help="Number of ideas to generate")
@click.option(
    "--sources",
    default="semantic_scholar,arxiv",
    show_default=True,
    help="Comma-separated source list (semantic_scholar, arxiv, cve)",
)
@click.option("--output", default=None, help="Output JSON file for results")
@click.option("--s2-key", default=None, envvar="S2_API_KEY", help="Semantic Scholar API key")
@click.option("--github-token", default=None, envvar="GITHUB_TOKEN", help="GitHub API token")
@click.option(
    "--novelty-weight", default=0.4, show_default=True,
    help="Weight for novelty in composite score (0-1)"
)
@click.option(
    "--feasibility-weight", default=0.3, show_default=True,
    help="Weight for feasibility in composite score (0-1)"
)
@click.option(
    "--impact-weight", default=0.3, show_default=True,
    help="Weight for impact in composite score (0-1)"
)
@click.option("--focused-paper", default=None,
              help="Anchor to a specific paper (arXiv ID, DOI, or title)")
@click.option("--focused-idea", default=None,
              help="Anchor to a precise idea statement for novelty check")
@click.option("--anchor-type",
              type=click.Choice(["arxiv", "doi", "title"]),
              default="arxiv",
              help="How to interpret --focused-paper value")
def scout(
    domain, months, top, sources, output,
    s2_key, github_token,
    novelty_weight, feasibility_weight, impact_weight,
    focused_paper, focused_idea, anchor_type,
):
    """
    Run the Idea Scout discovery engine.

    Examples:

    \b
      rp scout "hallucination detection" --months 6 --top 5
      rp scout "LLM security" --sources semantic_scholar,arxiv,cve
      rp scout "federated learning" --novelty-weight 0.5 --output ideas.json
      rp scout "LLM security" --focused-paper 2310.12345 --anchor-type arxiv
      rp scout "new idea" --focused-idea "Use transformers for XSS detection"
    """
    # Focused mode: single paper or idea analysis
    if focused_paper:
        from .models.focused_scout import FocusedScoutConfig
        from .agents.scout.focused_orchestrator import FocusedScoutOrchestrator
        config = FocusedScoutConfig(
            mode="focused_paper",
            anchor_paper_source=focused_paper,
            anchor_paper_type=anchor_type,
        )
        result = asyncio.run(FocusedScoutOrchestrator().run(config))
        _print_focused_result(result, console)
        return

    if focused_idea:
        from .models.focused_scout import FocusedScoutConfig
        from .agents.scout.focused_orchestrator import FocusedScoutOrchestrator
        config = FocusedScoutConfig(
            mode="focused_idea",
            idea_statement=focused_idea,
        )
        result = asyncio.run(FocusedScoutOrchestrator().run(config))
        _print_focused_result(result, console)
        return

    # Broad scout mode (original behavior)
    from .orchestrator import IdeaScoutOrchestrator

    output_path = Path(output) if output else None

    orch = IdeaScoutOrchestrator(
        s2_api_key=s2_key,
        github_token=github_token,
        novelty_weight=novelty_weight,
        feasibility_weight=feasibility_weight,
        impact_weight=impact_weight,
    )

    asyncio.run(orch.run(
        domain=domain,
        months=months,
        top_n=top,
        sources=sources,
        output_path=output_path,
    ))


@cli.command()
def status():
    """Show database statistics — paper count, classification status, sessions."""
    conn = init_db(DB_PATH)
    stats = get_db_stats(conn)
    conn.close()

    sessions = list_sessions(SESSIONS_DIR)

    table = Table(title="ResearchPilot Database Status")
    table.add_column("Metric", style="bold")
    table.add_column("Value", justify="right")

    table.add_row("Total papers", str(stats["total_papers"]))
    table.add_row("Classified", str(stats["classified_papers"]))
    table.add_row("Unclassified", str(stats["unclassified_papers"]))
    table.add_row("Saved sessions", str(stats["sessions"]))

    console.print(table)

    if stats["by_domain"]:
        domain_table = Table(title="Papers by Domain")
        domain_table.add_column("Domain", style="cyan")
        domain_table.add_column("Count", justify="right")
        for domain_name, count in stats["by_domain"].items():
            domain_table.add_row(domain_name, str(count))
        console.print(domain_table)

    if sessions:
        sessions_table = Table(title="Recent Sessions")
        sessions_table.add_column("ID", style="dim")
        sessions_table.add_column("Domain", style="bold")
        sessions_table.add_column("Papers", justify="right")
        sessions_table.add_column("Ideas", justify="right")
        sessions_table.add_column("Date")

        for s in sessions[:10]:
            sessions_table.add_row(
                s["session_id"],
                s["domain"],
                str(s["paper_count"]),
                str(s["idea_count"]),
                s["started_at"][:10] if s["started_at"] else "—",
            )
        console.print(sessions_table)


@cli.command("export-bib")
@click.option("--output", "-o", default="references.bib", show_default=True, help="Output .bib file")
def export_bib(output):
    """
    Export all BibTeX entries from the database to a .bib file.

    Example:

    \b
      rp export-bib -o my_references.bib
    """
    conn = init_db(DB_PATH)
    bibtex_content = get_all_bibtex(conn)
    conn.close()

    if not bibtex_content:
        console.print("[yellow]No BibTeX entries found. Run `rp scout` first.[/yellow]")
        return

    Path(output).write_text(bibtex_content)
    entry_count = bibtex_content.count("@")
    console.print(f"Exported [bold]{entry_count}[/bold] BibTeX entries to [bold]{output}[/bold]")


@cli.command("import")
@click.argument("json_file", type=click.Path(exists=True))
def import_results(json_file):
    """
    Import Claude classification results from a JSON file.

    After running the Stage 4 classification prompt in Claude,
    save Claude's JSON response to a file and run this command.

    Example:

    \b
      rp import classified.json
    """
    from .processing.classifier import apply_classification_json
    from .storage.database import init_db, upsert_papers, get_all_papers

    with open(json_file) as f:
        classification_data = json.load(f)

    if not isinstance(classification_data, list):
        console.print("[red]Error: JSON file must contain a list of classification objects.[/red]")
        return

    conn = init_db(DB_PATH)
    papers = get_all_papers(conn)

    updated = apply_classification_json(papers, classification_data)
    classified_count = sum(1 for p in updated if p.classification_source == "claude")
    upsert_papers(conn, updated)
    conn.close()

    console.print(
        f"[green]Imported classifications for [bold]{classified_count}[/bold] papers.[/green]"
    )


@cli.command()
def sessions():
    """List all saved discovery sessions."""
    saved = list_sessions(SESSIONS_DIR)

    if not saved:
        console.print("[dim]No sessions found. Run `rp scout` to start a discovery run.[/dim]")
        return

    table = Table(title="Saved Sessions")
    table.add_column("Session ID", style="dim")
    table.add_column("Domain", style="bold cyan")
    table.add_column("Papers", justify="right")
    table.add_column("Ideas", justify="right")
    table.add_column("Status")
    table.add_column("Date")

    for s in saved:
        status_str = "[green]Complete[/green]" if s["completed_at"] else "[yellow]Partial[/yellow]"
        table.add_row(
            s["session_id"],
            s["domain"],
            str(s["paper_count"]),
            str(s["idea_count"]),
            status_str,
            s["started_at"][:10] if s["started_at"] else "—",
        )

    console.print(table)


@cli.command()
@click.argument("query")
@click.option("--limit", default=20, show_default=True, help="Maximum results to show")
def search(query, limit):
    """
    Search papers in the local database by keyword.

    Uses SQLite FTS5 full-text search over titles and abstracts.

    Example:

    \b
      rp search "hallucination detection"
      rp search "random graph multi-agent" --limit 10
    """
    from .storage.database import search_papers

    conn = init_db(DB_PATH)
    papers = search_papers(conn, query, limit=limit)
    conn.close()

    if not papers:
        console.print(f"[dim]No papers found for: {query}[/dim]")
        return

    table = Table(title=f"Search Results: {query}")
    table.add_column("Title", style="bold", max_width=60)
    table.add_column("Authors", max_width=30)
    table.add_column("Year", justify="right")
    table.add_column("Citations", justify="right")

    for p in papers:
        authors_str = ", ".join(p.authors[:2]) + ("..." if len(p.authors) > 2 else "")
        table.add_row(p.title[:60], authors_str, str(p.year), str(p.citation_count))

    console.print(table)


@cli.command()
@click.argument("title")
@click.option("--method", default="", show_default=True, help="Method component of the gap")
@click.option("--problem", default="", show_default=True, help="Problem component of the gap")
@click.option("--session", "session_id", default=None, help="Session ID to resume")
@click.option("--s2-key", default=None, envvar="S2_API_KEY", help="Semantic Scholar API key")
@click.option("--output-dir", default=".", show_default=True, help="Output directory for review files")
def literature(title, method, problem, session_id, s2_key, output_dir):
    """
    Run the Literature Agent — exhaustive search, snowballing, taxonomy, citation graph.

    Reads papers from the local database and Semantic Scholar API. Prints
    Claude prompts for search plan, filter/rank, summarisation, taxonomy,
    citation graph analysis, and gap confirmation.

    Examples:

    \b
      rp literature "Opinion dynamics for hallucination detection" \\
          --method "random graph" --problem "hallucination detection"
      rp literature "LLM security evaluation" --s2-key $S2_API_KEY
    """
    from .agents.literature.orchestrator import LiteratureOrchestrator

    orch = LiteratureOrchestrator(
        s2_api_key=s2_key,
        output_dir=Path(output_dir),
    )

    asyncio.run(orch.run(
        idea_title=title,
        method=method or title,
        problem=problem or title,
        session_id=session_id,
    ))


@cli.command()
@click.option("--session", "lit_session_id", default=None, help="Literature session ID to load as context")
@click.option("--compute", default="", help="Compute description (e.g. 'laptop CPU', 'A100 GPU')")
@click.option("--weeks", default=8, show_default=True, help="Weeks available for experiments")
@click.option(
    "--domain",
    default="general",
    show_default=True,
    type=click.Choice(["general", "cybersec", "ml", "llm", "nlp"], case_sensitive=False),
    help="Research domain for domain-specific protocol sections",
)
@click.option("--output-dir", default=".", show_default=True, help="Directory to write protocol.json")
def architect(lit_session_id, compute, weeks, domain, output_dir):
    """
    Run the Experiment Architect — designs a complete experiment protocol.

    Prints intake questions, then prints a 9-section protocol generation prompt
    for Claude. Import Claude's JSON response to get a typed ExperimentProtocol.

    Examples:

    \b
      rp architect --compute "laptop" --weeks 8 --domain llm
      rp architect --session abc12345 --compute "A100 GPU" --weeks 4 --domain ml
    """
    from .agents.architect.orchestrator import ArchitectOrchestrator

    lit_session = None
    if lit_session_id:
        from .storage.session_state import load_session
        from .config import SESSIONS_DIR
        session_data = load_session(lit_session_id, SESSIONS_DIR)
        if session_data:
            console.print(f"[dim]Loaded literature session: {lit_session_id}[/dim]")
            lit_session = session_data
        else:
            console.print(f"[yellow]Literature session {lit_session_id} not found. Continuing without it.[/yellow]")

    # We need idea_title / method / problem from lit session or user
    idea_title = "Research Experiment"
    method = ""
    problem = ""
    if lit_session and isinstance(lit_session, dict):
        idea_title = lit_session.get("idea_title", idea_title)
        method = lit_session.get("method", method)
        problem = lit_session.get("problem", problem)

    orch = ArchitectOrchestrator()

    asyncio.run(orch.run(
        idea_title=idea_title,
        method=method,
        problem=problem,
        compute=compute,
        time_weeks=weeks,
        domain=domain,
        literature_session=lit_session,
        output_dir=Path(output_dir),
    ))


@cli.command()
@click.option("--session", "arch_session_id", default=None, help="Architect session ID (loads protocol.json from session dir)")
@click.option("--protocol", "protocol_file", default=None, type=click.Path(exists=True), help="Path to protocol.json")
@click.option("--output-dir", default="experiments/", show_default=True, help="Directory to write experiment scaffold")
def runner(arch_session_id, protocol_file, output_dir):
    """
    Run the Experiment Runner — generates executable experiment scripts.

    Reads the experiment protocol (from --session or --protocol) and generates
    a complete runnable scaffold in the output directory. Then prints a Claude
    prompt to fill in the experiment-specific code.

    Examples:

    \b
      rp runner --session abc12345 --output-dir experiments/
      rp runner --protocol protocol.json --output-dir my_experiment/
    """
    import json as _json
    from .agents.runner.orchestrator import RunnerOrchestrator
    from .agents.architect.models import ExperimentProtocol

    protocol = None

    if protocol_file:
        data = _json.loads(Path(protocol_file).read_text())
        protocol = ExperimentProtocol.from_dict(data)
    elif arch_session_id:
        # Look for protocol.json in session directory
        from .config import SESSIONS_DIR
        session_dir = SESSIONS_DIR
        protocol_path = session_dir / f"{arch_session_id}_protocol.json"
        if not protocol_path.exists():
            # Try the output dir
            protocol_path = Path(output_dir) / "protocol.json"
        if protocol_path.exists():
            data = _json.loads(protocol_path.read_text())
            protocol = ExperimentProtocol.from_dict(data)
        else:
            console.print(
                f"[yellow]Could not find protocol.json for session {arch_session_id}. "
                "Try --protocol path/to/protocol.json[/yellow]"
            )
            return

    if protocol is None:
        # Create a minimal placeholder so the scaffold can still be generated
        console.print("[yellow]No protocol found. Creating a placeholder scaffold.[/yellow]")
        protocol = ExperimentProtocol(
            protocol_name="my_experiment",
            idea_title="My Research Experiment",
            method="",
            problem="",
        )

    orch = RunnerOrchestrator(output_dir=Path(output_dir))

    asyncio.run(orch.run(
        protocol=protocol,
        output_dir=Path(output_dir) / protocol.protocol_name,
    ))


@cli.command()
@click.option("--logs-dir", default=None, help="Directory containing .log files from the Runner")
@click.option("--experiment", "experiment_name", default="experiment", show_default=True, help="Experiment name for the notebook")
@click.option("--output-dir", default=None, help="Where to write notebook.md (default: --logs-dir or ./notebooks/)")
@click.option("--session", "scribe_session_id", default=None, help="Resume existing Scribe session")
@click.option("--project", "project_id", default=None, help="Project ID to register session against")
def scribe(logs_dir, experiment_name, output_dir, scribe_session_id, project_id):
    """
    Run the Scribe — parses experiment logs and writes a lab notebook.

    The Scribe retroactively processes structured log files produced by the
    Runner's logging_utils.py. It extracts run results, failed runs, and
    config parameters, then prints a Claude prompt for reflective annotation.

    Examples:

    \b
      rp scribe --logs-dir experiments/my_exp/ --experiment "Network Topology Study"
      rp scribe --logs-dir experiments/ --output-dir notebooks/
    """
    from .agents.scribe.orchestrator import ScribeOrchestrator
    from .config import NOTEBOOKS_DIR

    resolved_output = Path(output_dir) if output_dir else (
        Path(logs_dir) if logs_dir else NOTEBOOKS_DIR
    )

    orch = ScribeOrchestrator(
        experiment_name=experiment_name,
        output_dir=resolved_output,
    )

    if logs_dir:
        orch.ingest_logs(Path(logs_dir))

    notebook_path = orch.generate_notebook()
    console.print(f"[green]Lab notebook written to: {notebook_path}[/green]")

    if project_id:
        from .storage.project_state import load_project, save_project
        proj = load_project(project_id)
        if proj:
            proj.set_session("scribe", orch.session_id)
            proj.notebooks_dir = str(resolved_output)
            save_project(proj)
            console.print(f"[dim]Registered scribe session with project {project_id}[/dim]")


@cli.command()
@click.option("--data-dir", default=None, help="Directory containing experiment CSVs")
@click.option("--group-col", default="group", show_default=True, help="CSV column for group labels")
@click.option("--metric-col", default="primary_metric", show_default=True, help="CSV column for metric values")
@click.option("--output-dir", default=None, help="Directory for figures and tables")
@click.option("--session", "arch_session_id", default=None, help="Architect session ID (loads protocol)")
@click.option("--project", "project_id", default=None, help="Project ID to register session against")
def analyse(data_dir, group_col, metric_col, output_dir, arch_session_id, project_id):
    """
    Run the Analyst — statistical analysis, figures, and tables.

    Runs scipy statistics locally, generates publication-quality matplotlib
    figures (PDF, greyscale-friendly), and booktabs LaTeX tables. Then prints
    Claude prompts for test selection rationale and findings narrative.

    Examples:

    \b
      rp analyse --data-dir experiments/results/ --metric-col accuracy
      rp analyse --session abc12345 --output-dir analysis/
    """
    from .agents.analyst.orchestrator import AnalystOrchestrator
    from .config import ANALYSIS_DIR

    resolved_output = Path(output_dir) if output_dir else ANALYSIS_DIR

    protocol = None
    if arch_session_id:
        from .storage.session_state import load_session
        from .config import SESSIONS_DIR
        session_data = load_session(arch_session_id, SESSIONS_DIR)
        if session_data and isinstance(session_data, dict):
            try:
                from .agents.architect.models import ExperimentProtocol
                protocol = ExperimentProtocol.from_dict(session_data)
            except Exception:
                pass

    orch = AnalystOrchestrator(output_dir=resolved_output)

    # Collect CSV files from data_dir
    data_files = []
    if data_dir:
        p = Path(data_dir)
        if p.is_file():
            data_files = [p]
        elif p.is_dir():
            data_files = list(p.glob("*.csv"))

    result_session = asyncio.run(orch.run(
        data_files=data_files,
        protocol=protocol,
        output_dir=resolved_output,
    ))

    if project_id and result_session:
        from .storage.project_state import load_project, save_project
        proj = load_project(project_id)
        if proj:
            proj.set_session("analyst", result_session.session_id)
            proj.analysis_dir = str(resolved_output)
            save_project(proj)
            console.print(f"[dim]Registered analyst session with project {project_id}[/dim]")


@cli.command()
@click.option("--title", default="", help="Paper title")
@click.option("--authors", default="", help="Comma-separated author names")
@click.option("--session", "composer_session_id", default=None, help="Resume existing Composer session")
@click.option("--arch-session", default=None, help="Architect session ID")
@click.option("--analyst-session", default=None, help="Analyst session ID")
@click.option("--lit-session", default=None, help="Literature session ID")
@click.option("--project", "project_id", default=None, help="Load all sessions from project ID")
@click.option("--output-dir", default=None, help="Paper output directory")
@click.option("--assemble", is_flag=True, default=False, help="Assemble main.tex from imported sections")
@click.option("--import-section", "import_section_name", default=None, help="Import a section JSON response")
@click.option("--section-file", default=None, type=click.Path(exists=True), help="JSON file with section content")
@click.option("--bib-source", default=None, type=click.Path(), help="Path to .bib file for assembly")
@click.option("--figures-dir", default=None, type=click.Path(), help="Directory with figure PDFs for assembly")
@click.option("--tables-dir", default=None, type=click.Path(), help="Directory with table .tex files for assembly")
def compose(
    title, authors, composer_session_id,
    arch_session, analyst_session, lit_session, project_id,
    output_dir, assemble, import_section_name, section_file,
    bib_source, figures_dir, tables_dir,
):
    """
    Run the Paper Composer — generates IEEE-format LaTeX paper section by section.

    Prints Claude prompts for each section in bottom-up writing order.
    Import Claude's JSON responses with --import-section to build up the manuscript.
    Use --assemble to produce the final main.tex when all sections are ready.

    Examples:

    \b
      rp compose --title "My Paper" --arch-session abc123 --analyst-session def456
      rp compose --project my_project_001
      rp compose --session comp_001 --import-section "Abstract" --section-file abs.json
      rp compose --session comp_001 --assemble --bib-source references.bib
    """
    from .agents.composer.orchestrator import ComposerOrchestrator
    from .config import PAPER_DIR

    resolved_output = Path(output_dir) if output_dir else PAPER_DIR

    # Load sessions from project if --project specified
    if project_id:
        from .storage.project_state import load_project
        proj = load_project(project_id)
        if proj:
            arch_session = arch_session or proj.get_session("architect")
            analyst_session = analyst_session or proj.get_session("analyst")
            lit_session = lit_session or proj.get_session("literature")
            if not composer_session_id:
                composer_session_id = proj.get_session("composer") or None

    # Load context sessions
    protocol = {}
    analysis_data = None
    lit_data = None

    if arch_session:
        from .storage.session_state import load_session
        from .config import SESSIONS_DIR
        d = load_session(arch_session, SESSIONS_DIR)
        if d:
            protocol = d

    if analyst_session:
        from .storage.session_state import load_session
        from .config import SESSIONS_DIR
        d = load_session(analyst_session, SESSIONS_DIR)
        if d:
            analysis_data = d

    if lit_session:
        from .storage.session_state import load_session
        from .config import SESSIONS_DIR
        d = load_session(lit_session, SESSIONS_DIR)
        if d:
            lit_data = d

    orch = ComposerOrchestrator(output_dir=resolved_output)

    # Resume existing session if specified
    if composer_session_id:
        session_path = resolved_output / f"{composer_session_id}_manuscript.json"
        if session_path.exists():
            from .agents.composer.models import PaperManuscript
            orch.manuscript = PaperManuscript.load(session_path)
            orch.session_id = composer_session_id
            console.print(f"[green]Resumed composer session: {composer_session_id}[/green]")

    # Handle --import-section
    if import_section_name and section_file:
        if orch.manuscript is None:
            console.print("[red]No manuscript loaded. Provide --session to import into.[/red]")
            return
        with open(section_file) as f:
            section_json = json.load(f)
        orch.import_section(import_section_name, section_json)
        return

    # Handle --assemble
    if assemble:
        if orch.manuscript is None:
            console.print("[red]No manuscript loaded. Provide --session.[/red]")
            return
        bib = Path(bib_source) if bib_source else None
        figs = Path(figures_dir) if figures_dir else None
        tabs = Path(tables_dir) if tables_dir else None
        paper_dir = orch.assemble(bib_source=bib, figures_source_dir=figs, tables_source_dir=tabs)
        console.print(f"[green]Paper assembled: {paper_dir}[/green]")
        return

    # Full run: generate all prompts
    parsed_authors = [a.strip() for a in authors.split(",") if a.strip()] if authors else []

    asyncio.run(orch.run(
        protocol=protocol,
        analysis_session=analysis_data,
        literature_session=lit_data,
        title=title,
        authors=parsed_authors,
        resume_session_id=composer_session_id,
    ))

    if project_id:
        from .storage.project_state import load_project, save_project
        proj = load_project(project_id)
        if proj:
            proj.set_session("composer", orch.session_id)
            proj.paper_dir = str(resolved_output / "paper")
            save_project(proj)
            console.print(f"[dim]Registered composer session with project {project_id}[/dim]")


@cli.command()
@click.option("--paper-dir", default=None, help="Directory containing the assembled paper (main.tex)")
@click.option("--session", "reviewer_session_id", default=None, help="Resume existing Reviewer session")
@click.option("--composer-session", default=None, help="Composer session ID being reviewed")
@click.option("--project", "project_id", default=None, help="Load paper dir from project ID")
@click.option("--import-checklist", "checklist_file", default=None, type=click.Path(exists=True), help="Import checklist JSON response")
@click.option("--import-stress", "stress_file", default=None, type=click.Path(exists=True), help="Import stress test JSON response")
def review(
    paper_dir, reviewer_session_id, composer_session,
    project_id, checklist_file, stress_file,
):
    """
    Run the Reviewer — structured checklist + adversarial stress test.

    Runs local reference/figure/table completeness checks first, then prints
    Claude prompts for the checklist review and adversarial stress test.
    Import Claude's JSON responses to record a review round and get revision guidance.
    Capped at 3 rounds (initial → major revision → minor revision).

    Examples:

    \b
      rp review --paper-dir paper/ --composer-session comp_001
      rp review --project my_project_001
      rp review --session rev_001 --import-checklist checklist.json --import-stress stress.json
    """
    from .agents.reviewer.orchestrator import ReviewerOrchestrator
    from .config import PAPER_DIR

    # Load from project if specified
    resolved_paper_dir = None
    if project_id:
        from .storage.project_state import load_project
        proj = load_project(project_id)
        if proj:
            resolved_paper_dir = Path(proj.paper_dir) if proj.paper_dir else None
            composer_session = composer_session or proj.get_session("composer")
            if not reviewer_session_id:
                reviewer_session_id = proj.get_session("reviewer") or None

    resolved_paper_dir = Path(paper_dir) if paper_dir else (resolved_paper_dir or PAPER_DIR)

    orch = ReviewerOrchestrator(paper_dir=resolved_paper_dir)

    # Resume existing session
    if reviewer_session_id:
        session_path = resolved_paper_dir / f"{reviewer_session_id}_review.json"
        if session_path.exists():
            from .agents.reviewer.models import ReviewSession
            orch.review_session = ReviewSession.load(session_path)
            orch.session_id = reviewer_session_id
            console.print(f"[green]Resumed reviewer session: {reviewer_session_id}[/green]")

    # Handle importing a completed round
    if checklist_file and stress_file:
        if orch.review_session is None:
            from .agents.reviewer.models import ReviewSession
            orch.review_session = ReviewSession(
                session_id=orch.session_id,
                composer_session_id=composer_session or "",
            )
        with open(checklist_file) as f:
            checklist_json = json.load(f)
        with open(stress_file) as f:
            stress_json = json.load(f)
        orch.add_round(checklist_json, stress_json)
        return

    # Full run: print prompts for next round
    asyncio.run(orch.run(
        composer_session_id=composer_session or "",
        resume_session_id=reviewer_session_id,
    ))

    if project_id:
        from .storage.project_state import load_project, save_project
        proj = load_project(project_id)
        if proj:
            proj.set_session("reviewer", orch.session_id)
            save_project(proj)
            console.print(f"[dim]Registered reviewer session with project {project_id}[/dim]")


@cli.command()
@click.argument("source")
@click.option("--type", "source_type",
              type=click.Choice(["pdf", "arxiv", "doi", "text"]),
              default="arxiv")
@click.option("--output", "-o", default=None,
              help="Save report to this path (.md). Default: auto-named in current dir.")
def critic(source, source_type, output):
    """Analyse a paper and generate an improvement report.

    SOURCE is an arXiv ID, DOI, PDF file path, or raw abstract text.

    \b
    Examples:
      rp critic 2401.12345
      rp critic 2401.12345 --type arxiv --output report.md
      rp critic paper.pdf --type pdf
      rp critic 10.1109/SP.2024.001 --type doi
    """
    from rich.panel import Panel
    from .agents.critic import (
        PaperCriticOrchestrator, CriticInput, format_critic_report_markdown
    )

    console.print(Panel(f"[bold]Paper Critic[/bold]\nSource: {source} ({source_type})",
                        expand=False))

    inp = CriticInput(source_type=source_type, source_value=source)
    report = asyncio.run(PaperCriticOrchestrator().run(inp))

    md = format_critic_report_markdown(report)

    if output is None:
        safe_title = "".join(c for c in report.paper_title[:40] if c.isalnum() or c in " _-")
        output = f"critic_{safe_title.replace(' ','_')}.md"

    with open(output, "w", encoding="utf-8") as f:
        f.write(md)

    console.print(f"\n[green]✓ Report saved to {output}[/green]")
    console.print(f"  Model calls: {report.calls_used} | Cache hits: {report.cache_hits}")
    console.print(f"  Novelty score: {report.novelty_score:.2f}/1.0")
    console.print(f"  Critical limitations found: "
                  f"{sum(1 for l in report.limitations if l.severity == 'critical')}")


@cli.command()
def quota():
    """Show current API quota status across all providers."""
    from .client import get_client

    status = get_client().status()
    table = Table(title="API Quota Status", show_lines=True)
    table.add_column("Provider", style="bold")
    table.add_column("Model", style="dim")
    table.add_column("Used today")
    table.add_column("Remaining")
    table.add_column("Available now")

    for p in status["providers"]:
        if not p["configured"]:
            continue
        available_str = "[green]✓[/green]" if p["available"] else "[red]✗[/red]"
        table.add_row(
            f"{p['provider']} [{p['key_index']}]",
            p["model"],
            str(p["rpd_used"]),
            str(p["rpd_remaining"]),
            available_str,
        )

    console.print(table)
    console.print(f"\nTotal calls today: {status['total_calls_today']}")


# ---------------------------------------------------------------------------
# Project management commands
# ---------------------------------------------------------------------------

@cli.group()
def project():
    """Manage research projects — a manifest mapping all agent session IDs."""


@project.command("new")
@click.argument("name")
@click.option("--description", "-d", default="", help="Project description")
def project_new(name, description):
    """Create a new project.

    Example:

    \b
      rp project new "Opinion Dynamics for LLMs" -d "Hallucination propagation study"
    """
    from .storage.project_state import create_project
    proj = create_project(name, description)
    console.print(f"[green]Created project:[/green] [bold]{proj.project_id}[/bold]")
    console.print(f"Use [bold]--project {proj.project_id}[/bold] with any rp command.")


@project.command("list")
def project_list():
    """List all projects."""
    from .storage.project_state import list_projects
    projects = list_projects()
    if not projects:
        console.print("[dim]No projects found. Run `rp project new` to create one.[/dim]")
        return

    table = Table(title="Research Projects")
    table.add_column("ID", style="dim")
    table.add_column("Name", style="bold cyan")
    table.add_column("Created")
    table.add_column("Pipeline Progress")

    for p in projects:
        status = p.pipeline_status()
        completed = sum(1 for v in status.values() if v != "pending")
        progress = f"{completed}/8"
        table.add_row(
            p.project_id,
            p.name,
            p.created_at[:10] if p.created_at else "—",
            progress,
        )
    console.print(table)


@project.command("status")
@click.argument("project_id")
def project_status(project_id):
    """Show detailed status of a project."""
    from .storage.project_state import load_project
    proj = load_project(project_id)
    if not proj:
        console.print(f"[red]Project {project_id} not found.[/red]")
        return

    console.print(f"\n[bold cyan]{proj.name}[/bold cyan] ({proj.project_id})")
    if proj.description:
        console.print(f"[dim]{proj.description}[/dim]")

    table = Table(title="Pipeline Status")
    table.add_column("Agent", style="bold")
    table.add_column("Session ID")
    table.add_column("Status")

    for agent, session_id in proj.pipeline_status().items():
        if session_id == "pending":
            status_str = "[dim]pending[/dim]"
        else:
            status_str = "[green]complete[/green]"
        table.add_row(agent.title(), session_id, status_str)

    console.print(table)


@project.command("delete")
@click.argument("project_id")
@click.option("--yes", is_flag=True, help="Skip confirmation")
def project_delete(project_id, yes):
    """Delete a project (does not delete session data)."""
    from .storage.project_state import delete_project, load_project
    proj = load_project(project_id)
    if not proj:
        console.print(f"[red]Project {project_id} not found.[/red]")
        return
    if not yes:
        click.confirm(f"Delete project '{proj.name}' ({project_id})?", abort=True)
    delete_project(project_id)
    console.print(f"[green]Deleted project {project_id}.[/green]")


if __name__ == "__main__":
    cli()
