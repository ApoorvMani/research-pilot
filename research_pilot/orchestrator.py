"""
Idea Scout orchestrator — ties all pipeline stages together.

PIPELINE (7 stages from the prompt library):
1. Query Expansion    — domain → expanded search queries
2. Ingestion          — queries → raw papers from all sources (parallel)
3. Deduplication      — raw papers → unique papers
4. Classification     — unique papers → papers with methods/problems/datasets
5. Clustering         — classified papers → topic clusters + trend data
6. Gap Matrix         — clusters → scored gap cells
7. Idea Briefs        — top gaps → IdeaBrief objects with prose

In Option A (current), stages 1, 4, 5, and 7 are handled by Claude in
conversation. The orchestrator:
- Runs stages 2, 3, 6 locally
- Prints Claude prompts for stages 1, 4, 5, 7 at the appropriate stage gates
- Pauses for user input (classification JSON, clustering output, etc.)

In Option C (future), all stages run locally via Claude API calls.
"""

import asyncio
import json
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from .analysis.gap_matrix import GapMatrix
from .analysis.scorer import score_gaps
from .analysis.trends import build_year_distribution, detect_trends
from .config import (
    DB_PATH,
    DEFAULT_MIN_ADJACENT_OCCUPIED,
    DEFAULT_NOVELTY_WEIGHT,
    DEFAULT_FEASIBILITY_WEIGHT,
    DEFAULT_IMPACT_WEIGHT,
    SESSIONS_DIR,
)
from .ingestion.arxiv_adapter import ArxivAdapter
from .ingestion.cve_adapter import CVEAdapter
from .ingestion.semantic_scholar import SemanticScholarAdapter
from .models.paper import Paper
from .models.session import SearchSession
from .output.brief_generator import generate_idea_briefs
from .processing.bibtex import generate_bibtex
from .processing.classifier import CLASSIFICATION_PROMPT, apply_classification_json
from .processing.dedup import deduplicate
from .storage.database import init_db, upsert_papers, get_db_stats
from .storage.session_state import new_session_id, save_session

console = Console()

# === Stage Prompts ===
# These are inserted into the orchestrator output at the appropriate stage gates.
# In Option A, the user copies these into Claude. In Option C, they become API calls.

QUERY_EXPANSION_PROMPT = """
ROLE: You are the Query Expansion module of ResearchPilot.

USER INPUT:
  Domain: {domain}
  Additional terms: {user_terms}
  Time range: last {months} months
  Target domains: {target_domains}

TASK: Generate an expanded set of search queries that will find ALL relevant
papers across academic databases (Semantic Scholar, arXiv, IEEE Xplore).

RULES:
1. Start with the user's exact terms
2. Add synonyms and alternative phrasings for each concept
3. Add related technical terms that papers in this area commonly use
4. Add cross-domain terms if the topic spans multiple fields
5. Include both broad queries (for recall) and narrow queries (for precision)
6. Generate queries suitable for each database's search syntax
7. Maximum 20 queries total — prioritise coverage over exhaustiveness

OUTPUT FORMAT (JSON):
{{
  "original_terms": ["{domain}", ...],
  "expanded_queries": [
    {{
      "query": "the search string",
      "purpose": "why this query exists",
      "expected_source": "which database this targets best",
      "priority": "high|medium|low"
    }}
  ],
  "domain_mapping": {{
    "primary": "the main research field",
    "secondary": ["related fields to also search"],
    "arxiv_categories": ["cs.CR", "cs.AI", ...]
  }}
}}
"""

CLASSIFICATION_PROMPT_TEMPLATE = CLASSIFICATION_PROMPT  # From processing/classifier.py

CLUSTERING_PROMPT = """
ROLE: You are the Topic Clustering module of ResearchPilot.

INPUT: {total_papers} classified papers with methods, problems, and datasets.

Here is the classification data:
{classified_papers_json}

TASK: Group these papers into coherent research clusters. A cluster is a
set of papers that share a common research theme.

RULES:
1. Each paper belongs to exactly ONE primary cluster
2. Cluster names should be descriptive: "Consistency-based hallucination detection"
3. Minimum 2 papers per cluster (singletons merged into nearest)
4. Maximum ~15 clusters (merge smallest if more)
5. Note "bridge papers" connecting two clusters

OUTPUT FORMAT (JSON):
{{
  "clusters": [
    {{
      "id": "cluster_1",
      "name": "Descriptive cluster name",
      "description": "What unifies these papers",
      "paper_count": 12,
      "papers": ["bibtex_key_1", "bibtex_key_2"],
      "core_methods": ["method1", "method2"],
      "core_problems": ["problem1"],
      "key_paper": "bibtex_key_of_most_cited",
      "avg_year": 2024.2,
      "avg_citations": 45.3
    }}
  ],
  "bridge_papers": [
    {{
      "bibtex_key": "...",
      "connects": ["cluster_1", "cluster_3"],
      "why": "Uses methods from cluster 1 on problems from cluster 3"
    }}
  ],
  "unclustered": []
}}
"""

IDEA_BRIEF_PROMPT = """
ROLE: You are the Idea Brief Generator of ResearchPilot, operating in learning mode.

INPUT:
- Top {top_n} scored gaps
- Relevant papers for context
- User's domain: {domain}

Scored gaps:
{scored_gaps_json}

Relevant papers:
{relevant_papers_json}

TASK: For each top gap, generate a complete idea brief.

FOR EACH IDEA BRIEF, GENERATE:

1. TITLE: A publication-ready paper title
2. ABSTRACT SKETCH: 100-150 word draft abstract (Background → Gap → Method → Results → Significance)
3. NOVELTY ARGUMENT: 2-3 sentences — "Unlike [nearest work] which [what], we [difference]"
4. RESEARCH QUESTIONS: RQ1, RQ2, RQ3
5. WHY THIS IDEA (learning mode): Step-by-step ranking rationale
6. COMMON PITFALL WARNING: What could go wrong
7. TEACH-BACK PROMPT: A question for the user to test understanding

OUTPUT FORMAT (JSON):
{{
  "idea_briefs": [
    {{
      "rank": 1,
      "title": "...",
      "abstract_sketch": "...",
      "novelty_argument": "...",
      "research_questions": ["RQ1: ...", "RQ2: ...", "RQ3: ..."],
      "why_this_idea": "...",
      "common_pitfall": "...",
      "teach_back_prompt": "..."
    }}
  ],
  "recommendation": "Which idea I'd pick and why",
  "comparison_note": "How the top 3 compare in trade-offs"
}}
"""


class IdeaScoutOrchestrator:
    """
    Orchestrates the full Idea Scout discovery pipeline.

    Usage:
        orch = IdeaScoutOrchestrator()
        session = await orch.run("hallucination detection", months=12, top_n=5)
    """

    def __init__(
        self,
        s2_api_key: str | None = None,
        github_token: str | None = None,
        ieee_api_key: str | None = None,
        novelty_weight: float = DEFAULT_NOVELTY_WEIGHT,
        feasibility_weight: float = DEFAULT_FEASIBILITY_WEIGHT,
        impact_weight: float = DEFAULT_IMPACT_WEIGHT,
    ) -> None:
        self.s2 = SemanticScholarAdapter(api_key=s2_api_key)
        self.arxiv = ArxivAdapter()
        self.cve = CVEAdapter()
        self.weights = {
            "novelty": novelty_weight,
            "feasibility": feasibility_weight,
            "impact": impact_weight,
        }
        self.db_conn = init_db(DB_PATH)

    async def run(
        self,
        domain: str,
        months: int = 12,
        top_n: int = 10,
        sources: str = "semantic_scholar,arxiv",
        output_path: Path | None = None,
    ) -> SearchSession:
        """
        Run the full Idea Scout pipeline for a given domain.

        Args:
            domain: Research domain (e.g. "hallucination detection")
            months: How far back to search
            top_n: Number of idea briefs to generate
            sources: Comma-separated list of sources to use
            output_path: If set, save results JSON here

        Returns:
            Completed SearchSession with ideas populated.
        """
        session = SearchSession(
            session_id=new_session_id(),
            domain=domain,
            query_terms=[domain],
            started_at=datetime.now(),
            time_range_months=months,
            novelty_weight=self.weights["novelty"],
            feasibility_weight=self.weights["feasibility"],
            impact_weight=self.weights["impact"],
        )

        year_from = datetime.now().year - (months // 12) if months >= 12 else datetime.now().year - 1

        # ── STAGE 1: Query Expansion (Claude) ─────────────────────────────────
        console.print(Panel(
            "[bold cyan]STAGE 1: Query Expansion[/bold cyan]\n\n"
            "Copy the prompt below into Claude to expand your search queries.\n"
            "Then paste the JSON output back when prompted.\n\n"
            + QUERY_EXPANSION_PROMPT.format(
                domain=domain,
                user_terms=domain,
                months=months,
                target_domains="cybersecurity, ai_ml, nlp",
            ),
            title="[Stage 1/7] Query Expansion",
            border_style="cyan",
        ))

        # For now, use the domain directly as the query (user can refine)
        queries = [domain]
        session.query_terms = queries

        # ── STAGE 2: Ingestion ─────────────────────────────────────────────────
        console.print(Panel(
            f"[bold green]STAGE 2: Ingestion[/bold green]\n"
            f"Searching {sources} for: [italic]{domain}[/italic]",
            title="[Stage 2/7] Ingestion",
            border_style="green",
        ))

        source_list = [s.strip() for s in sources.split(",")]
        all_raw: list[Paper] = []

        with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as progress:
            tasks = []
            if "semantic_scholar" in source_list:
                tasks.append(self.s2.search(domain, max_results=50, year_from=year_from))
            if "arxiv" in source_list:
                tasks.append(self.arxiv.search(domain, max_results=50, year_from=year_from))
            if "cve" in source_list or "cve_nvd" in source_list:
                tasks.append(self.cve.search(domain, max_results=20, year_from=year_from))

            task_id = progress.add_task(f"Fetching from {len(tasks)} source(s)...", total=None)
            results = await asyncio.gather(*tasks, return_exceptions=True)

            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    console.print(f"  [yellow]Warning: source {i} failed: {result}[/yellow]")
                elif isinstance(result, list):
                    all_raw.extend(result)

        session.total_raw_results = len(all_raw)
        session.sources_searched = source_list
        console.print(f"  Fetched [bold]{len(all_raw)}[/bold] raw papers")

        # ── STAGE 3: Deduplication ─────────────────────────────────────────────
        unique_papers = deduplicate(all_raw)
        session.total_after_dedup = len(unique_papers)
        console.print(f"  After dedup: [bold]{len(unique_papers)}[/bold] unique papers "
                      f"([dim]{len(all_raw) - len(unique_papers)} duplicates removed[/dim])")

        # Generate BibTeX for all papers
        for paper in unique_papers:
            if not paper.bibtex_key:
                generate_bibtex(paper)

        # Save to DB
        upsert_papers(self.db_conn, unique_papers)
        session.papers = unique_papers

        # ── STAGE 4: Classification (Claude) ──────────────────────────────────
        classified_papers = [p for p in unique_papers if p.methods or p.problems]
        unclassified = [p for p in unique_papers if not p.methods and not p.problems]

        if unclassified:
            papers_json = json.dumps([
                {"bibtex_key": p.bibtex_key, "title": p.title, "abstract": p.abstract[:500]}
                for p in unclassified[:30]  # Batch 30 at a time
            ], indent=2)

            console.print(Panel(
                "[bold yellow]STAGE 4: Paper Classification[/bold yellow]\n\n"
                f"{len(unclassified)} papers need classification. "
                "Copy the prompt below into Claude:\n\n"
                + CLASSIFICATION_PROMPT.format(papers_json=papers_json)
                + "\n\nAfter Claude responds, save the JSON as 'classified.json' "
                "and run: [bold]rp import classified.json[/bold]",
                title="[Stage 4/7] Classification — ACTION REQUIRED",
                border_style="yellow",
            ))
            console.print(f"  [dim]{len(classified_papers)} papers already classified, "
                          f"{len(unclassified)} need classification[/dim]")
        else:
            console.print(f"  All {len(classified_papers)} papers already classified")

        # Use whatever is classified (even partial) to proceed
        working_papers = [p for p in unique_papers if p.methods or p.problems] or unique_papers

        # ── STAGE 5: Trend Detection ───────────────────────────────────────────
        trends = detect_trends(working_papers, window_months=min(months, 12))
        year_dist = build_year_distribution(working_papers)

        console.print(Panel(
            f"[bold blue]STAGE 5: Trend Detection[/bold blue]\n\n"
            f"Top trending topics:\n" +
            "\n".join(
                f"  • {t['topic']} — acceleration={t['acceleration']}x ({t['status']})"
                for t in trends[:5]
            ),
            title="[Stage 5/7] Trends",
            border_style="blue",
        ))

        # ── STAGE 6: Gap Matrix ────────────────────────────────────────────────
        matrix = GapMatrix()
        for paper in working_papers:
            matrix.add_paper(paper)

        gaps = matrix.find_gaps(min_adjacent_occupied=DEFAULT_MIN_ADJACENT_OCCUPIED)
        scored_gaps = score_gaps(gaps, working_papers, matrix, weights=self.weights)

        session.gap_matrix = matrix.to_serialisable()

        console.print(Panel(
            f"[bold magenta]STAGE 6: Gap Matrix[/bold magenta]\n\n"
            f"Matrix dimensions: {len(matrix.methods)} methods × "
            f"{len(matrix.problems)} problems × {len(matrix.datasets)} datasets\n"
            f"Occupied cells: {len(matrix.cells)}\n"
            f"Gap candidates: {len(gaps)}\n"
            f"Top gap: {scored_gaps[0].method} × {scored_gaps[0].problem} "
            f"(score={scored_gaps[0].composite_score:.2f})" if scored_gaps else
            f"No gaps found — try broader queries or more sources.",
            title="[Stage 6/7] Gap Matrix",
            border_style="magenta",
        ))

        # ── STAGE 7: Idea Briefs ───────────────────────────────────────────────
        briefs = generate_idea_briefs(scored_gaps, working_papers, matrix, top_n=top_n)
        session.ideas = briefs

        # Prepare Stage 7 Claude prompt
        scored_gaps_json = json.dumps([
            {
                "rank": i + 1,
                "method": g.method,
                "problem": g.problem,
                "dataset": g.dataset,
                "novelty_score": round(g.novelty_score, 2),
                "feasibility_score": round(g.feasibility_score, 2),
                "impact_score": round(g.impact_score, 2),
                "composite_score": round(g.composite_score, 2),
            }
            for i, g in enumerate(scored_gaps[:top_n])
        ], indent=2)

        relevant_papers_json = json.dumps([
            {
                "bibtex_key": p.bibtex_key,
                "title": p.title,
                "year": p.year,
                "methods": p.methods,
                "problems": p.problems,
                "citation_count": p.citation_count,
                "abstract": p.abstract[:300],
            }
            for p in sorted(working_papers, key=lambda x: x.citation_count, reverse=True)[:20]
        ], indent=2)

        console.print(Panel(
            "[bold red]STAGE 7: Idea Brief Generation[/bold red]\n\n"
            "Copy the prompt below into Claude to generate full idea briefs:\n\n"
            + IDEA_BRIEF_PROMPT.format(
                top_n=top_n,
                domain=domain,
                scored_gaps_json=scored_gaps_json,
                relevant_papers_json=relevant_papers_json,
            ),
            title="[Stage 7/7] Idea Briefs — ACTION REQUIRED",
            border_style="red",
        ))

        # ── Finalise ──────────────────────────────────────────────────────────
        session.completed_at = datetime.now()

        # Save session
        session_path = save_session(session, SESSIONS_DIR)
        console.print(f"\n  Session saved: [dim]{session_path}[/dim]")

        # Print summary table
        _print_summary(session, briefs)

        # Optionally write JSON output
        if output_path:
            _write_output_json(briefs, output_path)
            console.print(f"  Results written to: [bold]{output_path}[/bold]")

        return session


def _print_summary(session: SearchSession, briefs: list) -> None:
    """Print a Rich summary table of the top idea briefs."""
    table = Table(title=f"Top Ideas for: {session.domain}", show_lines=True)
    table.add_column("Rank", style="bold", width=4)
    table.add_column("Method × Problem", style="cyan")
    table.add_column("Novelty", justify="right")
    table.add_column("Feasibility", justify="right")
    table.add_column("Impact", justify="right")
    table.add_column("Composite", justify="right", style="bold green")

    for brief in briefs[:10]:
        table.add_row(
            str(brief.rank),
            f"{brief.gap.method}\n× {brief.gap.problem}",
            f"{brief.novelty_score:.2f}",
            f"{brief.feasibility_score:.2f}",
            f"{brief.impact_score:.2f}",
            f"{brief.composite_score:.2f}",
        )

    console.print(table)
    console.print(
        f"\n[dim]Searched {session.total_raw_results} papers → "
        f"{session.total_after_dedup} unique → "
        f"{len(session.ideas)} ideas generated[/dim]"
    )


def _write_output_json(briefs: list, path: Path) -> None:
    """Write idea briefs to a JSON file."""
    data = []
    for brief in briefs:
        data.append({
            "rank": brief.rank,
            "gap_method": brief.gap.method,
            "gap_problem": brief.gap.problem,
            "gap_dataset": brief.gap.dataset,
            "novelty_score": brief.novelty_score,
            "feasibility_score": brief.feasibility_score,
            "impact_score": brief.impact_score,
            "composite_score": brief.composite_score,
            "required_tools": brief.required_tools,
            "required_datasets": brief.required_datasets,
            "estimated_compute_hours": brief.estimated_compute_hours,
            "estimated_weeks": brief.estimated_weeks,
            "target_venues": brief.target_venues,
            "key_references": [p.bibtex_key for p in brief.key_references],
            "bibtex_entries": brief.bibtex_entries,
        })
    path.write_text(json.dumps(data, indent=2))
