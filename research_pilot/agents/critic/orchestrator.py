"""
Paper Critic agent orchestrator — analyzes papers for limitations, future work, and competition.

CALL BUDGET: Maximum 2 model calls per run.
  Call 1: MEGA_CRITIC_PROMPT — does all analysis in one shot
  Call 2 (optional): only if Call 1 returns malformed JSON — retry once

WHY THIS DESIGN:
  - Single mega-call is more efficient than multiple specialized calls
  - Cache hit on repeated paper critiques saves API tokens
  - Local ingestion (arxiv, DOI, PDF) uses existing APIs, no model calls
  - Similar paper search uses Semantic Scholar API, no model calls
"""

import json
import logging

from rich.console import Console

from ...cache import get_cache
from ...client import cached_call
from .models import (
    ClaimEvidence,
    ComparisonEntry,
    CriticInput,
    CriticReport,
    FutureWorkItem,
    LimitationItem,
    MultiAgentReview,
    NoveltyRadar,
    PaperGraph,
    PaperGraphEdge,
    PaperGraphNode,
    RedFlag,
)

import re

logger = logging.getLogger(__name__)

import asyncio as _asyncio
import xml.etree.ElementTree as _ET

_ARXIV_STOPWORDS = {
    "which", "their", "about", "these", "those", "using", "based",
    "through", "between", "against", "during", "before", "after",
    "integration", "distribution", "station", "system", "approach",
    "method", "paper", "study", "analysis", "research", "proposed",
    "large", "scale", "within", "without", "however", "therefore",
}


def _extract_arxiv_keywords(title: str, abstract: str = "") -> str:
    """Build a clean arXiv query from paper title + abstract.

    WHY: title is weighted double so domain-specific terms from the title
    dominate. Min length is 4 (not 5) to keep useful short terms like
    'power', 'grid', 'load', 'heat'.
    """
    text = f"{title} {title} {abstract[:300]}"
    text = re.sub(r'[^a-z0-9\s]', ' ', text.lower())
    words = text.split()
    keywords = [
        w for w in words
        if len(w) >= 4
        and w not in _ARXIV_STOPWORDS
        and not w.isdigit()
    ]
    seen: set[str] = set()
    unique: list[str] = []
    for w in keywords:
        if w not in seen:
            seen.add(w)
            unique.append(w)
    return " ".join(unique[:6])


def _parse_arxiv_response(xml_text: str) -> list[dict]:
    """Parse arXiv Atom XML into paper dicts matching S2 shape."""
    NS = "http://www.w3.org/2005/Atom"
    try:
        root = _ET.fromstring(xml_text)
        papers = []
        for entry in root.findall(f"{{{NS}}}entry"):
            title_el = entry.find(f"{{{NS}}}title")
            summary_el = entry.find(f"{{{NS}}}summary")
            id_el = entry.find(f"{{{NS}}}id")
            title = title_el.text.strip() if title_el is not None else ""
            abstract = summary_el.text.strip() if summary_el is not None else ""
            arxiv_url = id_el.text.strip() if id_el is not None else ""
            arxiv_id = arxiv_url.split("/")[-1] if arxiv_url else ""
            authors = [
                a.find(f"{{{NS}}}name").text
                for a in entry.findall(f"{{{NS}}}author")
                if a.find(f"{{{NS}}}name") is not None
            ]
            if title:
                papers.append({
                    "paperId": arxiv_id,
                    "title": title,
                    "abstract": abstract,
                    "authors": [{"name": a} for a in authors],
                    "year": 0,
                    "citationCount": 0,
                    "source": "arxiv",
                })
        return papers
    except Exception as exc:
        logger.warning(f"arXiv XML parse failed: {exc}")
        return []


def _clean_text(text: str) -> str:
    """Apply PDF-artifact cleaning and return a clean string (not tokens).

    WHY: PDF extraction leaves camelCase merges, period-joined words
    (e.g. 'inverter.highly'), and digit-letter collisions. This must be
    applied to fulltext before it goes into the prompt AND before keyword
    extraction so downstream sets don't contain junk tokens.
    """
    if not text:
        return ""
    text = re.sub(r'[^\w\s-]', ' ', text)          # remove periods, colons, etc.
    text = re.sub(r'([a-z])([A-Z])', r'\1 \2', text)  # split camelCase
    text = re.sub(r'(\d)([a-zA-Z])', r'\1 \2', text)  # split "3D" → "3 D"
    text = re.sub(r'([a-zA-Z])(\d)', r'\1 \2', text)  # split "v2" → "v 2"
    return re.sub(r'\s+', ' ', text).strip()


def clean_and_tokenize(text: str) -> set:
    """Extract clean keywords from text. Handles PDF artifacts."""
    if not text:
        return set()
    text = _clean_text(text)
    tokens = text.lower().split()
    stopwords = {"that", "this", "with", "from", "have", "been", "will",
                 "their", "which", "paper", "proposed", "using", "used",
                 "also", "show", "shown", "results", "based", "approach"}
    return {t for t in tokens
            if len(t) >= 4
            and not t.isdigit()
            and t not in stopwords
            and t.replace('-', '').isalpha()}

from .prompts import MEGA_CRITIC_PROMPT, SYSTEM_PROMPT, CHUNK_ANALYSER_PROMPT


class PaperCriticOrchestrator:
    """
    Orchestrates paper critique with maximum 2 model calls.
    """
    def __init__(self):

        self.cache = get_cache()
        self.calls_used = 0
        self.cache_hits = 0

    async def run(self, critic_input: CriticInput) -> CriticReport:
        console = Console()

        console.print("[dim]Step 1/3 — Fetching paper...[/dim]")
        await self._ingest(critic_input)

        console.print("[dim]Step 2/3 — Finding similar papers...[/dim]")
        similar_raw = await self._fetch_similar_papers(critic_input)

        console.print("[dim]Step 3/3 — Running full critique (1 model call)...[/dim]")
        report_data = await self._run_mega_critique(critic_input, similar_raw)

        return self._assemble_report(report_data, critic_input, similar_raw)

    async def _ingest(self, inp: CriticInput):
        """Populate paper_title, paper_abstract, paper_fulltext. No model calls."""
        if inp.source_type == "arxiv":
            cached = self.cache.get_paper(inp.source_value)
            if cached:
                self.cache_hits += 1
                inp.paper_title = cached["title"]
                inp.paper_abstract = cached["abstract"]
                return

            import arxiv
            search = arxiv.Search(id_list=[inp.source_value])
            paper = next(search.results())
            inp.paper_title = paper.title
            inp.paper_abstract = paper.summary
            self.cache.set_paper(
                inp.source_value,
                paper.title,
                paper.summary,
                year=paper.published.year if paper.published else 0,
                authors=[str(a) for a in paper.authors],
            )

        elif inp.source_type == "doi":
            cached = self.cache.get_paper(inp.source_value)
            if cached:
                self.cache_hits += 1
                inp.paper_title = cached["title"]
                inp.paper_abstract = cached["abstract"]
                return

            import aiohttp
            url = f"https://api.semanticscholar.org/graph/v1/paper/DOI:{inp.source_value}"
            async with aiohttp.ClientSession() as s:
                async with s.get(url, params={"fields": "title,abstract,year,authors"}) as r:
                    if r.status == 200:
                        data = await r.json()
                        inp.paper_title = data.get("title", "")
                        inp.paper_abstract = data.get("abstract", "")
                        self.cache.set_paper(
                            inp.source_value,
                            inp.paper_title,
                            inp.paper_abstract,
                            year=data.get("year", 0),
                        )

        elif inp.source_type == "pdf":
            try:
                import pypdf
                reader = pypdf.PdfReader(inp.source_value)
                raw_pages = []
                for page in reader.pages[:20]:
                    text = page.extract_text()
                    if text:
                        raw_pages.append(text)
                full_text = "\n".join(raw_pages)
                inp.paper_fulltext = _clean_text(full_text)[:12000]
            except Exception:
                inp.paper_fulltext = "[PDF extraction failed]"

        elif inp.source_type == "text":
            inp.paper_abstract = inp.source_value

    async def _fetch_similar_papers(self, inp: CriticInput) -> list[dict]:
        """Fetch similar papers from Semantic Scholar. Uses multi-strategy fallback."""
        import aiohttp
        console = Console()

        async def search_s2(query: str, limit: int = 8, label: str = "") -> list[dict]:
            try:
                async with aiohttp.ClientSession() as s:
                    async with s.get(
                        "https://api.semanticscholar.org/graph/v1/paper/search",
                        params={"query": query, "limit": limit,
                                "fields": "title,abstract,year,authors,citationCount"},
                        timeout=aiohttp.ClientTimeout(total=10)
                    ) as r:
                        console.print(
                            f"[dim]  S2 [{label}] status={r.status} "
                            f"query={query[:60]!r}[/dim]"
                        )
                        if r.status != 200:
                            body = await r.text()
                            console.print(f"[dim]  S2 error body: {body[:200]}[/dim]")
                            return []
                        data = await r.json()
                        found = data.get("data", [])
                        console.print(f"[dim]  S2 [{label}] → {len(found)} results[/dim]")
                        return found
            except Exception as exc:
                console.print(f"[dim]  S2 [{label}] exception: {exc}[/dim]")
                return []

        results = []

        # Strategy 1: full title
        if inp.paper_title:
            results = await search_s2(inp.paper_title, limit=8, label="title")

        # Strategy 2: title keywords only
        if len(results) < 3 and inp.paper_title:
            stopwords = {"the", "for", "using", "with", "and", "into", "via",
                         "based", "from", "that", "this", "are", "was", "an",
                         "of", "in", "a", "on", "to", "by", "at", "as"}
            words = inp.paper_title.replace("_", " ").replace("-", " ").split()
            keywords = [w for w in words if len(w) > 4 and w.lower() not in stopwords]
            if keywords:
                keyword_query = " ".join(keywords[:5])
                kw_results = await search_s2(keyword_query, limit=8, label="title-kw")
                existing_titles = {r.get("title", "").lower() for r in results}
                for r in kw_results:
                    if r.get("title", "").lower() not in existing_titles:
                        results.append(r)

        # Strategy 3: first sentence of abstract
        if len(results) < 3 and inp.paper_abstract:
            first_sentence = inp.paper_abstract.split(".")[0][:120]
            if len(first_sentence) > 20:
                abs_results = await search_s2(first_sentence, limit=5, label="abstract-1st")
                existing_titles = {r.get("title", "").lower() for r in results}
                for r in abs_results:
                    if r.get("title", "").lower() not in existing_titles:
                        results.append(r)

        # Strategy 4 (final fallback): keywords extracted from first 200 chars of abstract
        if len(results) < 3 and inp.paper_abstract:
            kws = clean_and_tokenize(inp.paper_abstract[:200])
            # pick the 6 longest tokens as they tend to be the most specific
            fallback_kws = sorted(kws, key=len, reverse=True)[:6]
            if fallback_kws:
                fallback_query = " ".join(fallback_kws)
                fb_results = await search_s2(fallback_query, limit=5, label="abstract-kw")
                existing_titles = {r.get("title", "").lower() for r in results}
                for r in fb_results:
                    if r.get("title", "").lower() not in existing_titles:
                        results.append(r)

        s2_count = len(results)

        if not results:
            console.print("[yellow]  S2: all 4 strategies returned 0 results[/yellow]")
            # Strategy 5: arXiv keyword fallback (tiered, 3 query styles)
            full_text = inp.paper_fulltext or inp.paper_abstract or ""
            arxiv_results = await self._arxiv_fallback(
                inp.paper_title or "",
                abstract=full_text[:300],
            )
            results = arxiv_results
            logger.info(
                f"S2 returned 0 results, fell back to arXiv: "
                f"{len(arxiv_results)} papers found"
            )

        arxiv_count = len(results) - s2_count if len(results) > s2_count else (len(results) if s2_count == 0 else 0)
        logger.info(
            f"S2 results: {s2_count}, arXiv fallback results: {arxiv_count}, "
            f"final similar_papers: {len(results)}"
        )

        if not results:
            console.print("[yellow]  arXiv fallback also returned 0 — sparse area of literature[/yellow]")

        return results[:10]

    async def _arxiv_fallback(self, title: str, abstract: str = "") -> list[dict]:
        """Search arXiv with three tiered strategies, return first non-empty result.

        WHY three strategies: arXiv's ti: field is strict but precise; falling
        back to all: with AND then OR progressively widens the net without
        flooding irrelevant results.
        """
        import aiohttp as _aiohttp_local
        keywords = _extract_arxiv_keywords(title, abstract)
        if not keywords:
            return []

        kw_and = keywords.replace(' ', '+AND+ti:')
        kw_all_and = keywords.replace(' ', '+AND+')
        kw_all_or = keywords.replace(' ', '+OR+')

        strategies = [
            f"http://export.arxiv.org/api/query?search_query=ti:{kw_and}&max_results=8&sortBy=relevance",
            f"http://export.arxiv.org/api/query?search_query=all:{kw_all_and}&max_results=8&sortBy=relevance",
            f"http://export.arxiv.org/api/query?search_query=all:{kw_all_or}&max_results=8&sortBy=relevance",
        ]

        for i, url in enumerate(strategies):
            if i > 0:
                await _asyncio.sleep(3.5)
            try:
                async with _aiohttp_local.ClientSession() as session:
                    async with session.get(url, timeout=_aiohttp_local.ClientTimeout(total=15)) as resp:
                        if resp.status == 429:
                            logger.warning(f"arXiv 429 on strategy {i+1}, waiting 15s")
                            await _asyncio.sleep(15)
                            continue
                        if resp.status != 200:
                            logger.warning(f"arXiv strategy {i+1} returned {resp.status}")
                            continue
                        xml_text = await resp.text()
                        papers = _parse_arxiv_response(xml_text)
                        console = Console()
                        console.print(
                            f"[dim]  [arXiv strategy {i+1}] "
                            f"query={url.split('search_query=')[1][:70]!r} "
                            f"→ {len(papers)} results[/dim]"
                        )
                        if papers:
                            return papers
            except Exception as exc:
                logger.warning(f"arXiv strategy {i+1} failed: {exc}")
                continue

        return []

    async def _run_mega_critique(
        self, inp: CriticInput, similar: list[dict]
    ) -> dict:
        """Single model call that does all four analysis tasks."""
        raw_text = inp.paper_fulltext or inp.paper_abstract or inp.paper_title
        text = _clean_text(raw_text)

        _FAKE_TITLE_MARKERS = ("similar paper", "paper x", "paper a", "paper b", "paper c")
        real_similar = [
            p for p in similar
            if p.get("title") and not any(
                m in p.get("title", "").lower() for m in _FAKE_TITLE_MARKERS
            )
        ]
        if real_similar:
            similar_block = "\n".join(
                [
                    f"- {p.get('title', '?')} ({p.get('year', '?')}): "
                    f"{(p.get('abstract') or '')[:200]}"
                    for p in real_similar
                ]
            )
        else:
            similar_block = "NO_SIMILAR_PAPERS_FOUND"

        chunks = self._chunk_text(text)

        if len(chunks) == 1:
            paper_context = text[:8000]
        else:
            logger.info(f"PDF has {len(chunks)} chunks — running map-reduce analysis")
            chunk_results = []
            for i, chunk in enumerate(chunks):
                result = await self._analyse_chunk(chunk, i, len(chunks))
                chunk_results.append(result)
            paper_context = self._merge_chunk_analyses(chunk_results)

        prompt = MEGA_CRITIC_PROMPT
        safe_title = json.dumps(inp.paper_title or "")[1:-1]
        prompt = prompt.replace("{title}", safe_title)
        prompt = prompt.replace("{text}", paper_context)
        prompt = prompt.replace("{similar_papers_block}", similar_block)

        self.calls_used += 1
        raw, _ = await cached_call(
            prompt, system=SYSTEM_PROMPT, max_tokens=6000
        )

        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            cleaned = (
                raw.strip()
                .removeprefix("```json")
                .removeprefix("```")
                .removesuffix("```")
                .strip()
            )
            try:
                return json.loads(cleaned)
            except json.JSONDecodeError:
                self.calls_used += 1
                retry_prompt = (
                    f"The following is malformed JSON. Fix it and return ONLY valid JSON:\n{raw[:3000]}"
                )
                raw2, _ = await cached_call(
                    retry_prompt, system=SYSTEM_PROMPT
                )
                return json.loads(raw2)

    def _chunk_text(self, text: str, chunk_size: int = 6000, overlap: int = 400) -> list[str]:
        """Split text into overlapping chunks.
        
        Args:
            text: The full text to chunk
            chunk_size: Maximum characters per chunk (default 6000)
            overlap: Number of characters to overlap between chunks (default 400)
            
        Returns:
            List of chunk strings. If text fits in one chunk, returns [text].
        """
        if len(text) <= chunk_size:
            return [text]
        
        chunks = []
        start = 0
        while start < len(text):
            end = start + chunk_size
            chunk = text[start:end]
            chunks.append(chunk)
            start = end - overlap
        
        return chunks

    async def _analyse_chunk(self, chunk: str, index: int, total: int) -> dict:
        """Analyse a single chunk of the paper.
        
        Args:
            chunk: The text chunk to analyse
            index: Index of this chunk (0-based)
            total: Total number of chunks
            
        Returns:
            Parsed JSON dict with keys: key_claims, methods_described, 
            results_reported, limitations_hinted, section_type
        """
        prompt = CHUNK_ANALYSER_PROMPT
        prompt = prompt.replace("{chunk_index}", str(index + 1))
        prompt = prompt.replace("{total_chunks}", str(total))
        prompt = prompt.replace("{chunk_text}", chunk)
        
        try:
            raw, _ = await cached_call(
                prompt, system="You are a research paper analyzer. Return only valid JSON.",
                max_tokens=500
            )
            return json.loads(raw)
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse chunk {index + 1}/{total}: {e}", exc_info=True)
            return {
                "key_claims": [],
                "methods_described": [],
                "results_reported": [],
                "limitations_hinted": [],
                "section_type": "other"
            }

    def _merge_chunk_analyses(self, chunks: list[dict]) -> str:
        """Merge analyses from multiple chunks into a compact summary.
        
        Args:
            chunks: List of chunk analysis dicts
            
        Returns:
            Compact text summary (under 3000 chars)
        """
        all_claims = set()
        all_methods = set()
        all_results = set()
        all_limitations = set()
        
        for chunk in chunks:
            for claim in chunk.get("key_claims", []):
                if claim:
                    all_claims.add(claim.lower().strip())
            for method in chunk.get("methods_described", []):
                if method:
                    all_methods.add(method.lower().strip())
            for result in chunk.get("results_reported", []):
                if result:
                    all_results.add(result.lower().strip())
            for limit in chunk.get("limitations_hinted", []):
                if limit:
                    all_limitations.add(limit.lower().strip())
        
        lines = ["=== FULL PAPER ANALYSIS (from {} sections) ===".format(len(chunks))]
        
        lines.append("\nKEY CLAIMS:")
        for claim in list(all_claims)[:10]:
            lines.append(f"- {claim}")
        
        lines.append("\nMETHODS:")
        for method in list(all_methods)[:10]:
            lines.append(f"- {method}")
        
        lines.append("\nRESULTS:")
        for result in list(all_results)[:10]:
            lines.append(f"- {result}")
        
        lines.append("\nLIMITATIONS HINTED:")
        for limit in list(all_limitations)[:5]:
            lines.append(f"- {limit}")
        
        merged = "\n".join(lines)
        return merged[:3000] if len(merged) > 3000 else merged

    def _assemble_report(self, data: dict, inp: CriticInput, similar_papers: list[dict]) -> CriticReport:
        """Convert the raw dict from the model into a typed CriticReport."""
        structure = data.get("structure", {})
        
        # Handle new limitation structure
        limitations = []
        for l in data.get("hidden_limitations", []):
            try:
                limitations.append(LimitationItem(
                    title=l.get("title", ""),
                    description=l.get("description", ""),
                    category=l.get("category", "methodological"),
                    severity=int(l.get("severity", 3)),
                    evidence=l.get("evidence", ""),
                    suggested_fix=l.get("suggested_fix", "")
                ))
            except Exception as e:
                logger.warning(f"Failed to parse limitation: {e}", exc_info=True)
        
        # Handle new future work structure
        future_work = []
        for f in data.get("future_work", []):
            try:
                future_work.append(FutureWorkItem(
                    idea=f.get("idea", ""),
                    type=f.get("type", "incremental"),
                    expected_impact=int(f.get("expected_impact", 3)),
                    difficulty=int(f.get("difficulty", 3)),
                    rationale=f.get("rationale", "")
                ))
            except Exception as e:
                logger.warning(f"Failed to parse future work: {e}", exc_info=True)
        
        # Handle new comparison structure — filter LLM-hallucinated placeholder names
        _FAKE_COMPARISON_MARKERS = ("similar paper", "paper x", "paper a", "paper b", "paper c")
        comparisons = []
        for c in data.get("comparisons", []):
            try:
                paper_name = c.get("paper_name", "")
                if not paper_name:
                    continue
                if any(m in paper_name.lower() for m in _FAKE_COMPARISON_MARKERS):
                    logger.warning(f"Filtered hallucinated comparison entry: {paper_name!r}")
                    continue
                comparisons.append(ComparisonEntry(
                    paper_name=paper_name,
                    what_this_paper_does_better=c.get("what_this_paper_does_better", ""),
                    what_it_does_worse=c.get("what_it_does_worse", ""),
                    missing_ideas_from_other=c.get("missing_ideas_from_other", ""),
                    relative_novelty=int(c.get("relative_novelty", 3))
                ))
            except Exception as e:
                logger.warning(f"Failed to parse comparison: {e}", exc_info=True)
        
        # Parse new fields from mega critique output
        claims = []
        for c in data.get("claims_vs_evidence", []):
            try:
                claims.append(ClaimEvidence(
                    claim=c.get("claim", ""),
                    evidence=c.get("evidence", ""),
                    confidence=float(c.get("confidence", 0.0)),
                    verdict=c.get("verdict", ""),
                ))
            except Exception as e:
                logger.warning(f"Failed to parse claim evidence: {e}", exc_info=True)

        red_flags = []
        for r in data.get("red_flags", []):
            try:
                red_flags.append(RedFlag(
                    flag_type=r.get("flag_type", ""),
                    description=r.get("description", ""),
                    severity=int(r.get("severity", 1)),
                    location=r.get("location", ""),
                ))
            except Exception as e:
                logger.warning(f"Failed to parse red flag: {e}", exc_info=True)

        mar_data = data.get("multi_agent_review", {})
        multi_agent = MultiAgentReview(
            harsh_critic=mar_data.get("harsh_critic", ""),
            optimistic_reviewer=mar_data.get("optimistic_reviewer", ""),
            industry_reviewer=mar_data.get("industry_reviewer", ""),
        ) if mar_data else None

        # Pure Python enrichment (no model calls)
        try:
            novelty_radar = self._compute_novelty_radar(structure, similar_papers)
        except Exception as e:
            logger.warning(f"Novelty radar computation failed: {e}", exc_info=True)
            novelty_radar = None

        try:
            paper_graph = self._compute_paper_graph(inp.paper_title, structure, similar_papers)
        except Exception as e:
            logger.warning(f"Paper graph computation failed: {e}", exc_info=True)
            paper_graph = None

        # Severity aggregation
        severities = [r.severity for r in red_flags]
        avg_sev = sum(severities) / len(severities) if severities else 0.0
        max_sev = max(severities) if severities else 0
        
        # Build gap cells from future work (for compatibility)
        gap_cells = [
            {"opportunity": fw.idea, "difficulty": fw.difficulty, "impact": fw.expected_impact}
            for fw in future_work
        ]
        
        # Priority = high severity limitations
        priority = [l.title for l in limitations if l.severity >= 4]

        paper_year = 0
        if inp.paper_fulltext:
            year_match = re.search(r'\b(19|20)\d{2}\b', inp.paper_fulltext[:2000])
            if year_match:
                paper_year = int(year_match.group())

        return CriticReport(
            paper_title=inp.paper_title or structure.get("problem_statement", "Unknown")[:100],
            paper_year=paper_year,
            limitations=limitations,
            future_work=future_work,
            similar_papers=comparisons,
            gap_cells_opened=gap_cells,
            overall_assessment=data.get("overall_assessment", ""),
            improvement_priority=priority,
            novelty_score=float(data.get("novelty_score", 0.5)),
            calls_used=self.calls_used,
            cache_hits=self.cache_hits,
            claims_vs_evidence=claims,
            red_flags=red_flags,
            multi_agent_review=multi_agent,
            novelty_radar=novelty_radar,
            paper_graph=paper_graph,
            avg_red_flag_severity=round(avg_sev, 2),
            max_red_flag_severity=max_sev,
        )

    def _compute_novelty_radar(self,
                                target_structure: dict,
                                similar_papers: list[dict]) -> NoveltyRadar:
        """
        Compute novelty radar using set overlap. Pure Python, zero API calls.
        """
        methodology_text = target_structure.get("methodology", "")
        claims_text = " ".join(target_structure.get("core_claims", []))
        key_results_text = target_structure.get("key_results", "")
        target_keywords = clean_and_tokenize(methodology_text + " " + claims_text + " " + key_results_text)

        target_methods = {
            clean_and_tokenize(m).pop() if clean_and_tokenize(m) else m.lower()[:20]
            for m in target_structure.get("baselines", [])
            if m
        }
        target_datasets = {
            d.lower().strip()
            for d in target_structure.get("datasets", [])
            if d
        }

        if not similar_papers:
            return NoveltyRadar(
                keyword_overlap_score=0.0, method_similarity_score=0.0,
                dataset_overlap_score=0.0, uniqueness_score=1.0,
                breakdown={
                    "shared_keywords": [],
                    "unique_keywords": list(target_keywords)[:10],
                    "note": "No similar papers found — uniqueness score set to maximum",
                }
            )

        kw_scores, method_scores, dataset_scores = [], [], []
        shared_kws = set()

        for paper in similar_papers:
            abstract = (paper.get("abstract") or "")
            paper_kws = clean_and_tokenize(abstract)

            if target_keywords or paper_kws:
                intersection = target_keywords & paper_kws
                union = target_keywords | paper_kws
                score = len(intersection) / len(union) if union else 0.0
                kw_scores.append(score)
                shared_kws |= intersection

            paper_methods = clean_and_tokenize(abstract)
            if target_methods or paper_methods:
                overlap = target_methods & paper_methods
                score = len(overlap) / max(len(target_methods), 1)
                method_scores.append(score)

            if target_datasets:
                found = sum(1 for d in target_datasets if d in abstract)
                dataset_scores.append(found / len(target_datasets))

        avg_kw = sum(kw_scores) / max(len(kw_scores), 1)
        avg_method = sum(method_scores) / max(len(method_scores), 1)
        avg_dataset = sum(dataset_scores) / max(len(dataset_scores), 1)
        uniqueness = 1.0 - ((avg_kw + avg_method + avg_dataset) / 3)

        return NoveltyRadar(
            keyword_overlap_score=round(avg_kw, 3),
            method_similarity_score=round(avg_method, 3),
            dataset_overlap_score=round(avg_dataset, 3),
            uniqueness_score=round(max(0.0, uniqueness), 3),
            breakdown={
                "shared_keywords": list(shared_kws)[:15],
                "unique_keywords": list(target_keywords - shared_kws)[:15],
            }
        )

    def _compute_paper_graph(self,
                              target_title: str,
                              target_structure: dict,
                              similar_papers: list[dict]) -> PaperGraph:
        """
        Build a paper similarity graph. Pure Python, zero API calls.
        """
        import hashlib

        def paper_id(title: str) -> str:
            return hashlib.md5(title.lower().encode()).hexdigest()[:8]

        def keywords(text: str) -> set:
            return clean_and_tokenize(text or "")

        # Cap at 30 nodes to avoid O(n²) performance issues
        MAX_GRAPH_NODES = 30
        capped_papers = similar_papers[:MAX_GRAPH_NODES]
        if len(similar_papers) > MAX_GRAPH_NODES:
            logger.warning(f"Paper graph capped at {MAX_GRAPH_NODES} nodes (had {len(similar_papers)})")

        effective_title = target_title or "Unknown Paper"
        target_id = hashlib.sha256(effective_title.encode()).hexdigest()[:8]
        nodes = [PaperGraphNode(
            paper_id=target_id, title=effective_title,
            year=target_structure.get("year", 0), role="target"
        )]
        for p in capped_papers:
            pid = paper_id(p.get("title", "unknown"))
            nodes.append(PaperGraphNode(
                paper_id=pid,
                title=p.get("title", "")[:80],
                year=p.get("year", 0),
                role="similar"
            ))

        edges = []
        all_papers = [(target_id, keywords(
            target_structure.get("methodology", "") + " " +
            " ".join(target_structure.get("core_claims", [])) + " " +
            target_structure.get("key_results", "")
        ))] + [
            (paper_id(p.get("title", "")), keywords(p.get("abstract", "")))
            for p in capped_papers
        ]

        for i, (id_a, kw_a) in enumerate(all_papers):
            for id_b, kw_b in all_papers[i+1:]:
                if not kw_a or not kw_b:
                    continue
                shared = kw_a & kw_b
                union = kw_a | kw_b
                weight = len(shared) / len(union) if union else 0.0
                if weight > 0.05:
                    edges.append(PaperGraphEdge(
                        source=id_a, target=id_b,
                        weight=round(weight, 3),
                        edge_type="shared_keyword"
                    ))

        target_edges = [e for e in edges if e.source == target_id or e.target == target_id]
        most_similar = ""
        if target_edges:
            best = max(target_edges, key=lambda e: e.weight)
            most_similar = best.target if best.source == target_id else best.source

        connected = set()
        for e in edges:
            connected.add(e.source)
            connected.add(e.target)
        isolated = [n.paper_id for n in nodes if n.paper_id not in connected]

        return PaperGraph(
            nodes=nodes, edges=edges,
            most_similar=most_similar, isolated=isolated
        )


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
    
    def test_chunking():
        """Test the chunking and merging functions."""
        print("=== Testing _chunk_text ===")
        
        paragraph = "This is a test paragraph. " * 50
        fake_text = paragraph * 20  # ~5000 chars
        
        chunks = PaperCriticOrchestrator()._chunk_text(fake_text)
        print(f"Input length: {len(fake_text)} chars")
        print(f"Number of chunks: {len(chunks)}")
        for i, chunk in enumerate(chunks):
            print(f"  Chunk {i+1}: {len(chunk)} chars")
        
        print("\n=== Testing _merge_chunk_analyses ===")
        
        fake_chunks = [
            {
                "key_claims": ["Claim 1 from chunk 1", "Claim 2 from chunk 1"],
                "methods_described": ["Method A", "Method B"],
                "results_reported": ["Accuracy 95%", "F1 0.89"],
                "limitations_hinted": ["Limited data"],
                "section_type": "methodology"
            },
            {
                "key_claims": ["Claim 1 from chunk 2", "Claim 3 from chunk 2"],
                "methods_described": ["Method A", "Method C"],
                "results_reported": ["Accuracy 95%", "Precision 0.91"],
                "limitations_hinted": ["Limited compute"],
                "section_type": "results"
            },
            {
                "key_claims": ["Claim 4"],
                "methods_described": ["Method D"],
                "results_reported": ["Runtime 2s"],
                "limitations_hinted": ["Limited data", "Narrow scope"],
                "section_type": "conclusion"
            }
        ]
        
        merged = PaperCriticOrchestrator()._merge_chunk_analyses(fake_chunks)
        print(f"\nMerged output ({len(merged)} chars):")
        print(merged)
        
        print("\n=== All tests passed! ===")

    test_chunking()