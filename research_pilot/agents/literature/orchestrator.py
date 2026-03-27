"""
Literature Agent orchestrator — 7-stage pipeline.

WHY THIS DESIGN:
The Literature Agent follows the same Option A pattern as the Idea Scout:
Claude prompts are printed to the terminal for the user to run in Claude,
results are imported back. Local stages (snowballing, citation graph) run
automatically using real API calls and networkx — no Claude needed.

STAGE FLOW:
  1. Print SYSTEMATIC_SEARCH_PROMPT → user pastes into Claude → imports search plan
  2. Run actual S2 + arXiv searches locally against the search plan
  3. Run snowball() locally against S2 API
  4. Print FILTER_RANK_PROMPT → pause for Claude
  5. Print SUMMARISE_PROMPT (batches of 5 papers) → pause for Claude
  6. Print TAXONOMY_PROMPT → pause for Claude
  7. Build citation graph locally with networkx
  8. Print CITATION_GRAPH_PROMPT → pause for Claude
  9. Print GAP_CONFIRMATION_PROMPT → pause for Claude

WHY STAGE GATES:
Each gate is a natural quality checkpoint where the user reviews Claude's
output before the pipeline continues. This prevents errors from propagating
through expensive later stages.
"""

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.rule import Rule
from rich.syntax import Syntax

from ...ingestion.arxiv_adapter import ArxivAdapter
from ...ingestion.semantic_scholar import SemanticScholarAdapter
from ...models.idea import IdeaBrief
from ...processing.bibtex import generate_bibtex_block
from ...processing.dedup import deduplicate
from ..literature.citation_graph import (
    build_citation_graph,
    classify_node_roles,
    edges_to_citation_edges,
    graph_to_json,
    graph_to_mermaid,
    papers_to_citation_nodes,
)
from ..literature.prompts import (
    CITATION_GRAPH_PROMPT,
    FILTER_RANK_PROMPT,
    GAP_CONFIRMATION_PROMPT,
    SNOWBALL_ANALYSIS_PROMPT,
    SUMMARISE_PROMPT,
    SYSTEMATIC_SEARCH_PROMPT,
    TAXONOMY_PROMPT,
)
from ..literature.snowball import snowball, snowball_stats
from .models import LiteratureSession

console = Console()

# Number of papers per summarisation batch
# WHY 5: Claude handles 5 paper abstracts comfortably in one context window.
# Larger batches risk truncation or reduced quality.
SUMMARISE_BATCH_SIZE = 5


class LiteratureOrchestrator:
    """
    Orchestrates the 7-stage Literature Agent pipeline.

    WHY SEPARATE ORCHESTRATOR:
    The orchestrator ties together local computation (search, snowball,
    citation graph) with Claude prompts (search plan, filter, summarise,
    taxonomy, gap confirmation). Separating it from the models and prompts
    keeps each layer testable in isolation.
    """

    def __init__(
        self,
        s2_api_key: str | None = None,
        output_dir: Path | None = None,
    ) -> None:
        self.s2 = SemanticScholarAdapter(api_key=s2_api_key)
        self.arxiv = ArxivAdapter()
        self.output_dir = output_dir or Path(".")

    async def run(
        self,
        idea_title: str,
        method: str,
        problem: str,
        session_id: str | None = None,
        seed_papers: list | None = None,
    ) -> LiteratureSession:
        """
        Run the full Literature Agent pipeline.

        Args:
            idea_title: Title of the chosen research idea.
            method: The method component of the gap (e.g. "random graph").
            problem: The problem component of the gap (e.g. "hallucination detection").
            session_id: Optional session ID (generated if not provided).
            seed_papers: Papers already known to be relevant (from Idea Scout).

        Returns:
            LiteratureSession containing all pipeline outputs.
        """
        import uuid

        if not session_id:
            session_id = str(uuid.uuid4())[:8]

        session = LiteratureSession(
            session_id=session_id,
            idea_title=idea_title,
            method=method,
            problem=problem,
            started_at=datetime.now(timezone.utc),
        )

        seed_papers = seed_papers or []

        console.print(Rule(f"[bold blue]Literature Agent — {idea_title}[/bold blue]"))
        console.print(f"[dim]Session ID: {session_id}[/dim]\n")

        # ------------------------------------------------------------------
        # Stage 1: Systematic Search Plan (Claude)
        # ------------------------------------------------------------------
        session = await self._stage_search_plan(session, idea_title, method, problem, seed_papers)

        # ------------------------------------------------------------------
        # Stage 2: Local Search (S2 + arXiv)
        # ------------------------------------------------------------------
        all_papers = await self._stage_local_search(session, method, problem)
        all_papers = deduplicate(all_papers)

        # ------------------------------------------------------------------
        # Stage 3: Citation Snowballing (local S2 API)
        # ------------------------------------------------------------------
        snowball_results, all_papers = await self._stage_snowball(
            session, all_papers, seed_papers, method, problem, idea_title
        )

        # ------------------------------------------------------------------
        # Stage 4: Filter + Rank (Claude)
        # ------------------------------------------------------------------
        all_papers = await self._stage_filter_rank(session, all_papers, idea_title, method, problem)

        # ------------------------------------------------------------------
        # Stage 5: Summarisation (Claude, batched)
        # ------------------------------------------------------------------
        await self._stage_summarise(session, all_papers, idea_title, method, problem)

        # ------------------------------------------------------------------
        # Stage 6: Taxonomy + Related Work (Claude)
        # ------------------------------------------------------------------
        await self._stage_taxonomy(session, idea_title, method, problem)

        # ------------------------------------------------------------------
        # Stage 7: Citation Graph (local networkx)
        # ------------------------------------------------------------------
        self._stage_citation_graph(session, all_papers)

        # ------------------------------------------------------------------
        # Stage 8: Citation Graph Analysis (Claude)
        # ------------------------------------------------------------------
        await self._stage_graph_analysis(session, all_papers, idea_title, method, problem)

        # ------------------------------------------------------------------
        # Stage 9: Gap Confirmation (Claude)
        # ------------------------------------------------------------------
        await self._stage_gap_confirmation(session, all_papers, idea_title, method, problem)

        # ------------------------------------------------------------------
        # Write output files
        # ------------------------------------------------------------------
        self._write_outputs(session, all_papers)

        session.completed_at = datetime.now(timezone.utc)

        console.print(Rule("[bold green]Literature Agent complete[/bold green]"))
        console.print(f"[green]Session saved: {session_id}[/green]")
        console.print(f"  .bib file:     {session.bib_path}")
        console.print(f"  Related Work:  {session.related_work_path}")
        console.print(f"  Citation graph:{session.graph_path}")

        return session

    # ------------------------------------------------------------------
    # Stage implementations
    # ------------------------------------------------------------------

    async def _stage_search_plan(
        self, session, idea_title, method, problem, seed_papers
    ):
        """Stage 1: Print systematic search prompt, wait for user to import results."""
        console.print(Panel(
            "[bold]Stage 1/9 — Systematic Search Plan[/bold]\n"
            "Paste the prompt below into Claude. Claude will generate a structured "
            "search plan. Bring the JSON response back with [cyan]rp import[/cyan].",
            style="blue",
        ))

        seed_summaries = []
        for p in seed_papers[:5]:
            authors_str = ", ".join(p.authors[:2]) if p.authors else "Unknown"
            seed_summaries.append(f"{authors_str} ({p.year}) — {p.title}")
        nearest_str = "\n  ".join(seed_summaries) if seed_summaries else "None provided"

        key_terms = f"{method}, {problem}"

        prompt = SYSTEMATIC_SEARCH_PROMPT.format(
            idea_title=idea_title,
            method=method,
            problem=problem,
            key_terms=key_terms,
            nearest_papers=nearest_str,
        )

        console.print(Syntax(prompt, "text", theme="monokai", word_wrap=True))
        console.print("\n[dim]Press Enter when you have imported the search plan JSON...[/dim]")

        try:
            input()
        except EOFError:
            pass

        return session

    async def _stage_local_search(self, session, method, problem):
        """Stage 2: Run S2 + arXiv searches locally."""
        console.print(Panel(
            "[bold]Stage 2/9 — Local Database Search[/bold]\n"
            "Searching Semantic Scholar and arXiv for relevant papers...",
            style="blue",
        ))

        queries = [
            f"{method} {problem}",
            problem,
            method,
        ]

        all_papers = []
        with Progress(SpinnerColumn(), TextColumn("{task.description}")) as progress:
            for query in queries:
                task = progress.add_task(f"Searching: {query[:50]}...", total=None)
                try:
                    s2_results = await self.s2.search(query, max_results=50)
                    arxiv_results = await self.arxiv.search(query, max_results=20)
                    all_papers.extend(s2_results)
                    all_papers.extend(arxiv_results)
                    progress.update(task, description=f"[green]Found {len(s2_results)+len(arxiv_results)} papers for: {query[:40]}[/green]")
                except Exception as e:
                    progress.update(task, description=f"[red]Error searching {query}: {e}[/red]")

        console.print(f"[green]Found {len(all_papers)} raw papers (before dedup)[/green]")
        session.all_papers_found = len(all_papers)
        return all_papers

    async def _stage_snowball(
        self, session, all_papers, seed_papers, method, problem, idea_title
    ):
        """Stage 3: Run citation snowballing locally."""
        console.print(Panel(
            "[bold]Stage 3/9 — Citation Snowballing[/bold]\n"
            "Tracing citation chains forward and backward from seed papers...",
            style="blue",
        ))

        # Use top-cited papers as seeds if no seeds provided
        seeds = seed_papers if seed_papers else sorted(
            all_papers, key=lambda p: p.citation_count or 0, reverse=True
        )[:8]

        keyword_ids = {p.unique_id() for p in all_papers}

        with Progress(SpinnerColumn(), TextColumn("{task.description}")) as progress:
            task = progress.add_task("Running snowball traversal...", total=None)
            snowball_finds = await snowball(seeds, self.s2, max_depth=2, max_per_seed=50)
            progress.update(task, description=f"[green]Snowball complete — {len(snowball_finds)} candidates[/green]")

        stats = snowball_stats(
            seed_count=len(seeds),
            backward_results=[r for r in snowball_finds if "backward" in r.found_via],
            forward_results=[r for r in snowball_finds if "forward" in r.found_via],
            keyword_paper_ids=keyword_ids,
        )

        new_papers = [r.paper for r in snowball_finds if r.paper.unique_id() not in keyword_ids]
        session.snowball_new_papers = len(new_papers)

        console.print(f"[green]Snowball found {stats['new_papers_not_in_keyword_search']} new papers "
                      f"not in keyword search (total candidates: {stats['total_candidates']})[/green]")

        # Print snowball analysis prompt for Claude to assess relevance
        if snowball_finds:
            candidates_preview = [
                {"title": r.paper.title, "found_via": r.found_via, "depth": r.depth, "year": r.paper.year}
                for r in snowball_finds[:30]
            ]
            prompt = SNOWBALL_ANALYSIS_PROMPT.format(
                seed_papers_with_ids="\n".join(f"  - {s.bibtex_key or s.title}" for s in seeds[:5]),
                method=method,
                problem=problem,
                snowball_candidates_json=json.dumps(candidates_preview, indent=2),
            )
            console.print(Syntax(prompt, "text", theme="monokai", word_wrap=True))
            console.print("\n[dim]Press Enter to continue (or import snowball relevance results first)...[/dim]")
            try:
                input()
            except EOFError:
                pass

        combined = deduplicate(all_papers + new_papers)
        return snowball_finds, combined

    async def _stage_filter_rank(self, session, all_papers, idea_title, method, problem):
        """Stage 4: Print filter+rank prompt for Claude."""
        console.print(Panel(
            "[bold]Stage 4/9 — Filter and Rank[/bold]\n"
            "Apply inclusion/exclusion criteria to identify must-cite, "
            "should-cite, and could-cite papers.",
            style="blue",
        ))

        candidates_preview = [
            {
                "bibtex_key": p.bibtex_key or p.unique_id()[:12],
                "title": p.title,
                "year": p.year,
                "abstract": (p.abstract or "")[:200],
                "citation_count": p.citation_count,
            }
            for p in all_papers[:100]  # limit for context window
        ]

        prompt = FILTER_RANK_PROMPT.format(
            all_candidates_json=json.dumps(candidates_preview, indent=2),
            idea_title=idea_title,
            method=method,
            problem=problem,
        )

        console.print(Syntax(prompt, "text", theme="monokai", word_wrap=True))
        console.print(f"\n[dim]Total candidates to filter: {len(all_papers)}[/dim]")
        console.print("[dim]Press Enter after importing filter results...[/dim]")
        try:
            input()
        except EOFError:
            pass

        return all_papers

    async def _stage_summarise(self, session, all_papers, idea_title, method, problem):
        """Stage 5: Print summarisation prompts in batches of 5."""
        console.print(Panel(
            "[bold]Stage 5/9 — Structured Summarisation[/bold]\n"
            f"Summarising papers in batches of {SUMMARISE_BATCH_SIZE}. "
            "Each batch produces structured summaries for Related Work.",
            style="blue",
        ))

        # Only summarise the included (non-excluded) papers — assume all for now
        papers_to_summarise = all_papers[:50]  # cap at 50 for session
        total_batches = (len(papers_to_summarise) + SUMMARISE_BATCH_SIZE - 1) // SUMMARISE_BATCH_SIZE

        for batch_idx in range(total_batches):
            start = batch_idx * SUMMARISE_BATCH_SIZE
            batch = papers_to_summarise[start:start + SUMMARISE_BATCH_SIZE]

            batch_data = [
                {
                    "bibtex_key": p.bibtex_key or p.unique_id()[:12],
                    "title": p.title,
                    "authors": p.authors[:3],
                    "year": p.year,
                    "venue": p.venue,
                    "abstract": p.abstract or "",
                }
                for p in batch
            ]

            prompt = SUMMARISE_PROMPT.format(
                batch_num=batch_idx + 1,
                total_batches=total_batches,
                papers_json=json.dumps(batch_data, indent=2),
                idea_title=idea_title,
                method=method,
                problem=problem,
                key="{key}",  # keep as template variable in output
            )

            console.print(f"\n[bold]Batch {batch_idx + 1}/{total_batches}[/bold]")
            console.print(Syntax(prompt, "text", theme="monokai", word_wrap=True))
            console.print(f"[dim]Press Enter for batch {batch_idx + 2}/{total_batches} "
                          f"(or 's' to skip remaining batches)...[/dim]")
            try:
                user_input = input().strip().lower()
                if user_input == "s":
                    break
            except EOFError:
                break

    async def _stage_taxonomy(self, session, idea_title, method, problem):
        """Stage 6: Print taxonomy prompt for Claude."""
        console.print(Panel(
            "[bold]Stage 6/9 — Taxonomy + Related Work Draft[/bold]\n"
            "Group papers into research families and generate a Related Work draft.",
            style="blue",
        ))

        # Summaries are stored in session after Claude import; use placeholder for now
        summaries_placeholder = (
            "[Paste the summaries JSON from Stage 5 here, or import them first with `rp import`]"
        )

        prompt = TAXONOMY_PROMPT.format(
            all_summaries_json=summaries_placeholder,
            idea_title=idea_title,
            method=method,
            problem=problem,
        )

        console.print(Syntax(prompt, "text", theme="monokai", word_wrap=True))
        console.print("\n[dim]Press Enter after importing taxonomy results...[/dim]")
        try:
            input()
        except EOFError:
            pass

    def _stage_citation_graph(self, session, all_papers):
        """Stage 7: Build citation graph locally with networkx."""
        console.print(Panel(
            "[bold]Stage 7/9 — Citation Graph (local)[/bold]\n"
            "Building citation network from paper metadata...",
            style="blue",
        ))

        graph = build_citation_graph(all_papers)
        roles = classify_node_roles(graph)

        graph_data = graph_to_json(graph)
        mermaid = graph_to_mermaid(graph)

        # Store in session
        session.citation_nodes = papers_to_citation_nodes(graph)
        session.citation_edges = edges_to_citation_edges(graph)

        stats = graph_data["stats"]
        console.print(f"[green]Citation graph: {stats['node_count']} nodes, "
                      f"{stats['edge_count']} edges[/green]")
        console.print(f"  Foundational: {stats['foundational']} | "
                      f"Frontier: {stats['frontier']} | "
                      f"Bridge: {stats['bridge']} | "
                      f"Orphan: {stats['orphan']}")

        console.print("\n[bold]Mermaid diagram:[/bold]")
        console.print(Syntax(mermaid, "markdown", theme="monokai"))

        # Save graph data for next stage
        session._graph_data = graph_data  # temporary storage for next stage

    async def _stage_graph_analysis(self, session, all_papers, idea_title, method, problem):
        """Stage 8: Print citation graph analysis prompt for Claude."""
        console.print(Panel(
            "[bold]Stage 8/9 — Citation Graph Analysis (Claude)[/bold]\n"
            "Claude will identify your paper's position in the citation network "
            "and surface key insights about the field structure.",
            style="blue",
        ))

        papers_preview = [
            {
                "bibtex_key": p.bibtex_key or p.unique_id()[:12],
                "title": p.title,
                "year": p.year,
                "citation_count": p.citation_count,
            }
            for p in all_papers[:50]
        ]

        graph_data = getattr(session, "_graph_data", {"nodes": [], "edges": []})

        prompt = CITATION_GRAPH_PROMPT.format(
            included_papers_with_citation_data=json.dumps(papers_preview, indent=2),
            graph_json=json.dumps(graph_data, indent=2),
        )

        console.print(Syntax(prompt, "text", theme="monokai", word_wrap=True))
        console.print("\n[dim]Press Enter after importing citation graph analysis...[/dim]")
        try:
            input()
        except EOFError:
            pass

    async def _stage_gap_confirmation(
        self, session, all_papers, idea_title, method, problem
    ):
        """Stage 9: Print gap confirmation prompt for Claude."""
        console.print(Panel(
            "[bold]Stage 9/9 — Gap Confirmation[/bold]\n"
            "Claude will confirm the research gap exists and generate "
            "a novelty statement for the Introduction.",
            style="blue",
        ))

        graph_data = getattr(session, "_graph_data", {})
        stats = graph_data.get("stats", {})

        papers_preview = [
            {
                "bibtex_key": p.bibtex_key or p.unique_id()[:12],
                "title": p.title,
                "year": p.year,
                "abstract": (p.abstract or "")[:300],
            }
            for p in all_papers[:50]
        ]

        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        prompt = GAP_CONFIRMATION_PROMPT.format(
            databases="Semantic Scholar, arXiv",
            query_count=session.search_plan.get("total_queries", "~15"),
            raw_count=session.all_papers_found,
            dedup_count=len(all_papers),
            included_count=len(all_papers),
            seed_count=min(8, len(all_papers)),
            snowball_new_count=session.snowball_new_papers,
            included_papers_json=json.dumps(papers_preview, indent=2),
            idea_title=idea_title,
            method=method,
            problem=problem,
            date_of_search=today,
        )

        console.print(Syntax(prompt, "text", theme="monokai", word_wrap=True))
        console.print("\n[dim]Press Enter after importing gap confirmation results...[/dim]")
        try:
            input()
        except EOFError:
            pass

    def _write_outputs(self, session: LiteratureSession, all_papers: list) -> None:
        """Write literature review files to the output directory."""
        self.output_dir.mkdir(parents=True, exist_ok=True)
        sid = session.session_id

        # BibTeX
        bib_path = self.output_dir / f"references_{sid}.bib"
        bib_content = generate_bibtex_block(all_papers)
        bib_path.write_text(bib_content)
        session.bib_path = str(bib_path)

        # Placeholder for Related Work (filled after Claude import)
        rw_path = self.output_dir / f"related_work_{sid}.tex"
        if not rw_path.exists():
            rw_path.write_text(
                "% Related Work draft — paste Claude's LaTeX output here\n"
                f"% Session: {sid}\n"
                f"% Topic: {session.idea_title}\n"
            )
        session.related_work_path = str(rw_path)

        # Citation graph JSON
        graph_data = getattr(session, "_graph_data", {})
        graph_path = self.output_dir / f"citation_chain_{sid}.json"
        graph_path.write_text(json.dumps(graph_data, indent=2))
        session.graph_path = str(graph_path)

        # Literature review table (Markdown)
        table_path = self.output_dir / f"literature_review_{sid}.md"
        table_path.write_text(self._build_review_table(all_papers, session))

        console.print(f"\n[green]Output files written to {self.output_dir}[/green]")

    def _build_review_table(self, papers: list, session: LiteratureSession) -> str:
        """Generate a Markdown table of all included papers."""
        lines = [
            f"# Literature Review — {session.idea_title}",
            f"Session: {session.session_id} | Method: {session.method} | Problem: {session.problem}",
            "",
            "| # | Title | Authors | Year | Venue | Citations | BibTeX Key |",
            "|---|-------|---------|------|-------|-----------|------------|",
        ]
        for idx, p in enumerate(papers, 1):
            authors_str = ", ".join(p.authors[:2]) + ("..." if len(p.authors) > 2 else "")
            title_short = p.title[:60] if p.title else "Unknown"
            venue_short = (p.venue or "")[:30]
            key = p.bibtex_key or "—"
            lines.append(
                f"| {idx} | {title_short} | {authors_str} | {p.year} | {venue_short} | {p.citation_count} | {key} |"
            )
        return "\n".join(lines)
