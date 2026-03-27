"""
Focused Scout orchestrator — targeted paper/idea gap analysis.

CALL BUDGETS:
  focused_paper mode: max 4 model calls
  focused_idea mode: max 3 model calls
"""

import json

from rich.console import Console
from rich import print as rprint

from ...cache import get_cache
from ...client import cached_call, get_client
from ...local_tools import deduplicate_papers
from ...models.focused_scout import FocusedScoutConfig, FocusedScoutResult


PAPER_QUERY_GEN_PROMPT = """
Given this research paper:
Title: {title}
Abstract: {abstract}

Generate search queries in three categories. Return ONLY JSON:
{{
  "builds_on": ["query1", "query2", "query3"],
  "missed": ["query1", "query2", "query3"],
  "future": ["query1", "query2"]
}}
builds_on: papers that cite or extend this work
missed: papers on same problem this paper didn't cite
future: papers that implemented this paper's stated future work
"""

PAPER_SCORE_PROMPT = """
Anchor paper: {anchor_title}
Anchor abstract: {anchor_abstract}

Rate each candidate paper's relevance to the anchor (0.0-1.0).
Return ONLY JSON array:
[{{"title": "...", "score": 0.0, "category": "builds_on|missed|future", "reason": "..."}}]

Candidates:
{candidates_block}
"""

IDEA_PARSE_PROMPT = """
Parse this research idea into search terms. Return ONLY JSON:
{{
  "method_terms": ["term1", "term2"],
  "problem_terms": ["term1", "term2"],
  "queries": ["query1", "query2", "query3", "query4"],
  "novelty_hypothesis": "one sentence prediction of how novel this is"
}}

Idea: {idea_statement}
"""

NOVELTY_CONFIRM_PROMPT = """
Research idea: {idea_statement}

Top similar papers found:
{papers_block}

Assess novelty. Return ONLY JSON:
{{
  "novelty_score": 0.0,
  "gap_confirmed": true,
  "summary": "2-3 sentence verdict",
  "nearest_paper": "title of most similar paper",
  "key_difference": "what makes this idea different from existing work"
}}
"""

SYSTEM_PROMPT = "You are a research literature expert. Return only valid JSON."


class FocusedScoutOrchestrator:
    """
    Targeted gap analysis for a specific paper or idea.
    """

    def __init__(self):
        self.cached_call = cached_call
        self.cache = get_cache()
        self.calls_used = 0
        self.cache_hits = 0

    async def run(self, config: FocusedScoutConfig) -> FocusedScoutResult:
        console = Console()

        status = get_client().status()
        gemini_available = sum(
            1
            for p in status["providers"]
            if p["provider"] == "gemini" and p["available"]
        )
        rprint(
            f"""[bold]Quota Status[/bold]
  Gemini keys available: {gemini_available}/4
  Total calls today: {status['total_calls_today']}
  Est. calls this run: ~{3 if config.mode == 'focused_idea' else 4}"""
        )

        if config.mode == "focused_paper":
            return await self._run_paper_mode(config, console)
        else:
            return await self._run_idea_mode(config, console)

    async def _run_paper_mode(
        self, config: FocusedScoutConfig, console: Console
    ) -> FocusedScoutResult:
        console.print("[dim]Step 1/4 — Fetching anchor paper...[/dim]")
        anchor = await self._fetch_anchor_paper(config)

        console.print(
            "[dim]Step 2/4 — Generating targeted queries (1 model call)...[/dim]"
        )
        self.calls_used += 1
        raw, _ = await self.cached_call(
            PAPER_QUERY_GEN_PROMPT.format(
                title=anchor["title"], abstract=anchor["abstract"][:1000]
            ),
            system=SYSTEM_PROMPT,
        )
        queries = json.loads(self._clean_json(raw))

        console.print("[dim]Step 3/4 — Searching Semantic Scholar...[/dim]")
        all_queries = (
            queries.get("builds_on", [])
            + queries.get("missed", [])
            + queries.get("future", [])
        )
        candidates = await self._search_semantic_scholar(all_queries, config.max_results)

        console.print("[dim]Step 4/4 — Scoring results (1 model call)...[/dim]")
        candidates_block = "\n".join(
            [
                f"- {p.get('title','')} ({p.get('year','')}): {(p.get('abstract') or '')[:150]}"
                for p in candidates[:20]
            ]
        )
        self.calls_used += 1
        raw2, _ = await self.cached_call(
            PAPER_SCORE_PROMPT.format(
                anchor_title=anchor["title"],
                anchor_abstract=anchor["abstract"][:500],
                candidates_block=candidates_block,
            ),
            system=SYSTEM_PROMPT,
        )
        scored = json.loads(self._clean_json(raw2))

        builds_on = [
            p for p in scored if p.get("category") == "builds_on" and p.get("score", 0) >= 0.5
        ]
        missed = [
            p for p in scored if p.get("category") == "missed" and p.get("score", 0) >= 0.5
        ]
        future_w = [
            p for p in scored if p.get("category") == "future" and p.get("score", 0) >= 0.5
        ]
        top_scores = sorted(scored, key=lambda x: x.get("score", 0), reverse=True)
        novelty = 1.0 - (top_scores[0].get("score", 0) if top_scores else 0)

        summary = (
            f"Found {len(builds_on)} papers that build on '{anchor['title']}', "
            f"{len(missed)} it likely missed, and {len(future_w)} implementing its future work."
        )

        return FocusedScoutResult(
            mode="focused_paper",
            anchor=anchor["title"],
            novelty_score=round(novelty, 2),
            gap_confirmed=novelty > 0.5,
            builds_on_papers=builds_on,
            missed_papers=missed,
            future_work_papers=future_w,
            summary=summary,
            queries_run=all_queries,
            calls_used=self.calls_used,
            cache_hits=self.cache_hits,
        )

    async def _run_idea_mode(
        self, config: FocusedScoutConfig, console: Console
    ) -> FocusedScoutResult:
        console.print("[dim]Step 1/3 — Parsing idea statement (1 model call)...[/dim]")
        self.calls_used += 1
        raw, _ = await self.cached_call(
            IDEA_PARSE_PROMPT.format(idea_statement=config.idea_statement),
            system=SYSTEM_PROMPT,
        )
        parsed = json.loads(self._clean_json(raw))

        console.print("[dim]Step 2/3 — Searching Semantic Scholar...[/dim]")
        queries = parsed.get("queries", [config.idea_statement])
        candidates = await self._search_semantic_scholar(queries, config.max_results)

        console.print("[dim]Step 3/3 — Confirming novelty (1 model call)...[/dim]")
        papers_block = "\n".join(
            [
                f"- {p.get('title','')} ({p.get('year','')}): {(p.get('abstract') or '')[:150]}"
                for p in candidates[:15]
            ]
        )
        self.calls_used += 1
        raw2, _ = await self.cached_call(
            NOVELTY_CONFIRM_PROMPT.format(
                idea_statement=config.idea_statement, papers_block=papers_block
            ),
            system=SYSTEM_PROMPT,
        )
        verdict = json.loads(self._clean_json(raw2))

        nearest = [
            p for p in candidates if p.get("title") == verdict.get("nearest_paper")
        ][:3]

        return FocusedScoutResult(
            mode="focused_idea",
            anchor=config.idea_statement,
            novelty_score=float(verdict.get("novelty_score", 0.5)),
            gap_confirmed=bool(verdict.get("gap_confirmed", False)),
            related_papers=candidates[:10],
            nearest_3=nearest,
            summary=verdict.get("summary", ""),
            queries_run=queries,
            calls_used=self.calls_used,
            cache_hits=self.cache_hits,
        )

    async def _fetch_anchor_paper(self, config: FocusedScoutConfig) -> dict:
        """Fetch anchor paper metadata. Uses paper cache."""
        import aiohttp

        cache_key = config.anchor_paper_source
        cached = self.cache.get_paper(cache_key)
        if cached:
            self.cache_hits += 1
            return cached

        if config.anchor_paper_type == "arxiv":
            import arxiv

            search = arxiv.Search(id_list=[config.anchor_paper_source])
            paper = next(search.results())
            result = {
                "title": paper.title,
                "abstract": paper.summary,
                "year": paper.published.year if paper.published else 0,
            }
        else:
            async with aiohttp.ClientSession() as s:
                if config.anchor_paper_type == "doi":
                    url = f"https://api.semanticscholar.org/graph/v1/paper/DOI:{config.anchor_paper_source}"
                    params = {"fields": "title,abstract,year"}
                else:
                    url = "https://api.semanticscholar.org/graph/v1/paper/search"
                    params = {
                        "query": config.anchor_paper_source,
                        "limit": 1,
                        "fields": "title,abstract,year",
                    }
                async with s.get(url, params=params) as r:
                    data = await r.json()
                if config.anchor_paper_type == "title":
                    data = (data.get("data") or [{}])[0]
                result = {
                    "title": data.get("title", ""),
                    "abstract": data.get("abstract", ""),
                    "year": data.get("year", 0),
                }

        self.cache.set_paper(cache_key, result["title"], result["abstract"], year=result["year"])
        return result

    async def _search_semantic_scholar(
        self, queries: list[str], max_results: int
    ) -> list[dict]:
        """Run queries against Semantic Scholar. Deduplicates results."""
        import aiohttp

        all_results = []
        async with aiohttp.ClientSession() as session:
            for q in queries[:6]:
                try:
                    async with session.get(
                        "https://api.semanticscholar.org/graph/v1/paper/search",
                        params={
                            "query": q,
                            "limit": 10,
                            "fields": "title,abstract,year,authors,citationCount",
                        },
                    ) as r:
                        data = await r.json()
                        all_results.extend(data.get("data", []))
                except Exception:
                    continue

        return deduplicate_papers(all_results)[:max_results]

    def _clean_json(self, raw: str) -> str:
        """Strip markdown fences from model output."""
        return (
            raw.strip()
            .removeprefix("```json")
            .removeprefix("```")
            .removesuffix("```")
            .strip()
        )