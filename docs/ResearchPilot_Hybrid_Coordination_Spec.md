# ResearchPilot Hybrid Coordination Layer — Code Spec v1.0

## 1. The Handoff Protocol

Claude and the local toolkit communicate through three file types:

| Direction | File | Format | Purpose |
|-----------|------|--------|---------|
| Toolkit → Claude | `session_export.json` | JSON | Papers, metadata, dedup results |
| Claude → Toolkit | `classification_results.json` | JSON | Classified papers with methods/problems/datasets |
| Claude → Toolkit | `gap_analysis.json` | JSON | Gap matrix, scored gaps, idea briefs |
| Claude → Toolkit | `references.bib` | BibTeX | All cited papers in IEEE format |
| Both ways | `session_state.json` | JSON | Persistent state across conversations |

The workflow: you run a CLI command locally, it produces a JSON file, you upload it to Claude. Claude analyses it and produces outputs you download and feed back to the toolkit. Each round enriches the data.

---

## 2. Local Toolkit: Orchestrator

```python
# research_pilot/orchestrator.py
"""
Main orchestrator for the local toolkit.
Handles the full ingestion → export → (Claude) → import cycle.

LEARNING MODE NOTE:
This is the 'conductor' that coordinates all the adapters.
It runs them in parallel (async), deduplicates, and exports
a clean JSON file for Claude to classify and analyse.

WHY ASYNC:
Semantic Scholar allows 100 req/sec. arXiv is slower.
CVE/NVD is very slow (5 req/30sec). Running them sequentially
means waiting for the slowest source. Running async means they
all fetch in parallel and the total time = slowest source only.
"""

import asyncio
import json
import time
from datetime import datetime
from pathlib import Path

from .models.paper import Paper
from .models.session import SearchSession
from .ingestion.semantic_scholar import SemanticScholarAdapter
from .ingestion.arxiv_adapter import ArxivAdapter
from .ingestion.cve_adapter import CVEAdapter
from .ingestion.github_adapter import GitHubTrendingAdapter
from .processing.dedup import deduplicate
from .processing.bibtex import generate_bibtex
from .storage.database import PaperDatabase


class Orchestrator:
    
    def __init__(self, data_dir: str = "data"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db = PaperDatabase(self.data_dir / "papers.db")
        
        # Initialize adapters
        self.adapters = [
            SemanticScholarAdapter(),
            ArxivAdapter(),
            CVEAdapter(),
            GitHubTrendingAdapter(),
        ]
    
    async def ingest(self, domain: str, query_terms: list[str],
                     months: int = 12, max_per_source: int = 100) -> SearchSession:
        """
        Run full ingestion across all sources.
        
        This is what happens when you run:
            rp scout "hallucination detection" --months 12
        
        Steps:
        1. Expand query terms (add synonyms, related terms)
        2. Fetch from all sources in parallel
        3. Deduplicate across sources
        4. Store in local database
        5. Export JSON for Claude
        """
        
        session = SearchSession(
            session_id=f"scout_{int(time.time())}",
            domain=domain,
            query_terms=query_terms,
            started_at=datetime.now(),
            time_range_months=months,
        )
        
        # Step 1: Expand queries
        expanded = self._expand_queries(query_terms)
        print(f"Expanded {len(query_terms)} terms → {len(expanded)} queries")
        
        # Step 2: Parallel fetch from all adapters
        all_papers = []
        tasks = []
        for adapter in self.adapters:
            for query in expanded:
                year_from = datetime.now().year - (months // 12) - 1
                tasks.append(
                    self._fetch_with_retry(adapter, query, max_per_source, year_from)
                )
        
        print(f"Launching {len(tasks)} parallel fetch tasks...")
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for result in results:
            if isinstance(result, list):
                all_papers.extend(result)
            elif isinstance(result, Exception):
                print(f"  Warning: fetch failed — {result}")
        
        session.total_raw_results = len(all_papers)
        print(f"Raw results: {len(all_papers)} papers")
        
        # Step 3: Deduplicate
        unique_papers = deduplicate(all_papers)
        session.total_after_dedup = len(unique_papers)
        print(f"After dedup: {len(unique_papers)} unique papers")
        
        # Step 4: Generate BibTeX for each
        for paper in unique_papers:
            generate_bibtex(paper)
        
        # Step 5: Store locally
        self.db.store_papers(unique_papers)
        session.papers = unique_papers
        session.sources_searched = [a.name for a in self.adapters]
        
        return session
    
    def _expand_queries(self, terms: list[str]) -> list[str]:
        """
        Expand user query terms with synonyms and variants.
        
        LEARNING MODE NOTE:
        Query expansion is critical for recall. If you search only
        'hallucination detection', you miss papers that say
        'factual grounding', 'faithfulness evaluation', or
        'factuality checking'. These are the same concept with
        different vocabulary.
        
        The expansion map is domain-specific. For your hallucination
        project, we'd expand:
          'hallucination' → 'hallucination', 'factual grounding', 
                            'faithfulness', 'factuality'
          'multi-agent'   → 'multi-agent', 'multi-model', 'ensemble',
                            'collective intelligence'
          'random graph'  → 'random graph', 'Erdos-Renyi', 
                            'network topology', 'graph theory'
        """
        
        EXPANSION_MAP = {
            "hallucination": [
                "hallucination detection", "factual grounding",
                "faithfulness evaluation", "factuality checking",
                "LLM hallucination", "confabulation"
            ],
            "multi-agent": [
                "multi-agent", "multi-model", "ensemble",
                "collective intelligence", "agent collaboration",
                "multi-agent debate"
            ],
            "random graph": [
                "random graph", "Erdos-Renyi", "network topology",
                "graph theory", "stochastic network",
                "opinion dynamics graph"
            ],
            "opinion formation": [
                "opinion formation", "opinion dynamics",
                "consensus formation", "belief propagation",
                "social influence network"
            ],
            "blockchain": [
                "blockchain audit", "smart contract verification",
                "on-chain reputation", "tamper-evident logging"
            ],
            "LLM security": [
                "LLM security", "prompt injection", "jailbreak",
                "adversarial attacks LLM", "red teaming LLM"
            ],
        }
        
        expanded = set(terms)  # Always include original terms
        for term in terms:
            term_lower = term.lower()
            for key, expansions in EXPANSION_MAP.items():
                if key in term_lower:
                    expanded.update(expansions)
        
        return list(expanded)
    
    async def _fetch_with_retry(self, adapter, query, max_results, year_from,
                                 retries: int = 3) -> list[Paper]:
        """Fetch with exponential backoff retry."""
        for attempt in range(retries):
            try:
                return await adapter.search(query, max_results, year_from)
            except Exception as e:
                if attempt < retries - 1:
                    wait = 2 ** attempt
                    print(f"  Retry {attempt+1} for {adapter.name}: {e}")
                    await asyncio.sleep(wait)
                else:
                    raise
    
    def export_for_claude(self, session: SearchSession, 
                          output_path: str = None) -> str:
        """
        Export session data as JSON for upload to Claude.
        
        This is the HANDOFF POINT: local toolkit → Claude.
        Claude will classify the papers and build the gap matrix.
        
        The export includes:
        - All unique papers with metadata
        - Source statistics
        - Preliminary trend signals
        - Unclassified papers needing Claude's analysis
        """
        
        if output_path is None:
            output_path = str(self.data_dir / f"{session.session_id}_export.json")
        
        export_data = {
            "session_id": session.session_id,
            "domain": session.domain,
            "query_terms": session.query_terms,
            "timestamp": session.started_at.isoformat(),
            "stats": {
                "total_raw": session.total_raw_results,
                "total_after_dedup": session.total_after_dedup,
                "sources_searched": session.sources_searched,
            },
            "papers": [
                {
                    "title": p.title,
                    "authors": p.authors,
                    "year": p.year,
                    "abstract": p.abstract,
                    "venue": p.venue,
                    "doi": p.doi,
                    "arxiv_id": p.arxiv_id,
                    "citation_count": p.citation_count,
                    "influential_citation_count": p.influential_citation_count,
                    "url": p.url,
                    "pdf_url": p.pdf_url,
                    "sources": p.sources,
                    "bibtex_key": p.bibtex_key,
                    "bibtex_entry": p.bibtex_entry,
                    # These are empty — Claude will fill them
                    "methods": p.methods,
                    "problems": p.problems,
                    "datasets": p.datasets,
                    "needs_classification": len(p.methods) == 0,
                }
                for p in session.papers
            ],
        }
        
        with open(output_path, "w") as f:
            json.dump(export_data, f, indent=2)
        
        print(f"Exported {len(session.papers)} papers to {output_path}")
        print(f"  → {sum(1 for p in session.papers if not p.methods)} need classification")
        print(f"  → Upload this file to Claude for analysis")
        
        return output_path
    
    def import_from_claude(self, classification_path: str):
        """
        Import Claude's classification results back into local database.
        
        This is the HANDOFF POINT: Claude → local toolkit.
        Claude returns papers with filled methods/problems/datasets fields.
        
        File format (what Claude outputs):
        {
            "session_id": "...",
            "classified_papers": [
                {
                    "bibtex_key": "zhang2023hallucination",
                    "methods": ["self-consistency", "sampling"],
                    "problems": ["hallucination detection"],
                    "datasets": ["TruthfulQA"],
                    "domain": "nlp",
                    "summary": "..."
                },
                ...
            ],
            "gap_matrix_2d": {
                "self-consistency|hallucination detection": 5,
                "NLI|hallucination detection": 3,
                ...
            },
            "top_gaps": [...],
            "idea_briefs": [...]
        }
        """
        
        with open(classification_path) as f:
            data = json.load(f)
        
        # Update papers in database with Claude's classifications
        for classified in data.get("classified_papers", []):
            self.db.update_classification(
                bibtex_key=classified["bibtex_key"],
                methods=classified["methods"],
                problems=classified["problems"],
                datasets=classified["datasets"],
                domain=classified["domain"],
                summary=classified.get("summary", ""),
            )
        
        # Store gap matrix and idea briefs
        if "gap_matrix_2d" in data:
            matrix_path = self.data_dir / f"{data['session_id']}_matrix.json"
            with open(matrix_path, "w") as f:
                json.dump(data["gap_matrix_2d"], f, indent=2)
        
        if "idea_briefs" in data:
            briefs_path = self.data_dir / f"{data['session_id']}_briefs.json"
            with open(briefs_path, "w") as f:
                json.dump(data["idea_briefs"], f, indent=2)
        
        print(f"Imported {len(data.get('classified_papers', []))} classifications")
        print(f"Gap matrix and briefs saved to {self.data_dir}")
```

---

## 3. Local Storage Layer

```python
# research_pilot/storage/database.py
"""
SQLite-based local paper database.

WHY SQLITE, NOT POSTGRES OR MONGO:
- Zero setup: it's a single file, ships with Python
- Portable: the entire database is one .db file you can copy/backup
- Fast enough: we're storing thousands of papers, not millions
- Full-text search: SQLite FTS5 handles keyword search natively
- No server process: no daemon to manage, no ports to configure

For your scale (hundreds to low thousands of papers per project),
SQLite is the right choice. You'd only need Postgres if you were
building a shared service for many users.
"""

import sqlite3
import json
from pathlib import Path
from ..models.paper import Paper


class PaperDatabase:
    
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self._create_tables()
    
    def _create_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS papers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                authors TEXT NOT NULL,         -- JSON array
                year INTEGER,
                doi TEXT,
                arxiv_id TEXT,
                semantic_scholar_id TEXT,
                abstract TEXT,
                venue TEXT,
                venue_type TEXT,
                url TEXT,
                pdf_url TEXT,
                
                -- Classification (filled by Claude)
                methods TEXT DEFAULT '[]',      -- JSON array
                problems TEXT DEFAULT '[]',     -- JSON array
                datasets TEXT DEFAULT '[]',     -- JSON array
                domain TEXT DEFAULT 'other',
                keywords TEXT DEFAULT '[]',     -- JSON array
                
                -- Signals
                citation_count INTEGER DEFAULT 0,
                influential_citation_count INTEGER DEFAULT 0,
                citation_velocity REAL DEFAULT 0.0,
                
                -- Source tracking
                sources TEXT DEFAULT '{}',      -- JSON dict
                discovered_at TEXT,
                
                -- Generated
                bibtex_key TEXT UNIQUE,
                bibtex_entry TEXT,
                summary TEXT,
                relevance_score REAL DEFAULT 0.0,
                
                -- Classification metadata
                classification_source TEXT DEFAULT '',
                classification_confidence REAL DEFAULT 0.0,
                is_classified BOOLEAN DEFAULT 0
            );
            
            CREATE INDEX IF NOT EXISTS idx_bibtex_key ON papers(bibtex_key);
            CREATE INDEX IF NOT EXISTS idx_doi ON papers(doi);
            CREATE INDEX IF NOT EXISTS idx_arxiv_id ON papers(arxiv_id);
            CREATE INDEX IF NOT EXISTS idx_year ON papers(year);
            CREATE INDEX IF NOT EXISTS idx_domain ON papers(domain);
            
            -- Full-text search index on title + abstract
            CREATE VIRTUAL TABLE IF NOT EXISTS papers_fts USING fts5(
                title, abstract, content=papers, content_rowid=id
            );
            
            -- Sessions table for tracking discovery runs
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                domain TEXT,
                query_terms TEXT,          -- JSON array
                started_at TEXT,
                completed_at TEXT,
                total_raw INTEGER DEFAULT 0,
                total_after_dedup INTEGER DEFAULT 0,
                sources_searched TEXT,      -- JSON array
                config TEXT                -- JSON dict of settings
            );
            
            -- Gap matrix cache
            CREATE TABLE IF NOT EXISTS gap_matrix (
                session_id TEXT,
                method TEXT,
                problem TEXT,
                dataset TEXT DEFAULT 'any',
                paper_count INTEGER DEFAULT 0,
                paper_ids TEXT DEFAULT '[]',  -- JSON array of paper IDs
                PRIMARY KEY (session_id, method, problem, dataset)
            );
        """)
        self.conn.commit()
    
    def store_papers(self, papers: list[Paper]):
        """Store or update papers in the database."""
        for paper in papers:
            self.conn.execute("""
                INSERT OR REPLACE INTO papers (
                    title, authors, year, doi, arxiv_id, 
                    semantic_scholar_id, abstract, venue, venue_type,
                    url, pdf_url, methods, problems, datasets,
                    domain, keywords, citation_count,
                    influential_citation_count, citation_velocity,
                    sources, discovered_at, bibtex_key, bibtex_entry,
                    summary, relevance_score, classification_source,
                    classification_confidence, is_classified
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
            """, (
                paper.title,
                json.dumps(paper.authors),
                paper.year,
                paper.doi,
                paper.arxiv_id,
                paper.semantic_scholar_id,
                paper.abstract,
                paper.venue,
                paper.venue_type,
                paper.url,
                paper.pdf_url,
                json.dumps(paper.methods),
                json.dumps(paper.problems),
                json.dumps(paper.datasets),
                paper.domain.value if hasattr(paper.domain, 'value') else paper.domain,
                json.dumps(paper.keywords),
                paper.citation_count,
                paper.influential_citation_count,
                paper.citation_velocity,
                json.dumps(paper.sources),
                paper.discovered_at.isoformat(),
                paper.bibtex_key,
                paper.bibtex_entry,
                paper.summary,
                paper.relevance_score,
                paper.classification_source,
                paper.classification_confidence,
                len(paper.methods) > 0,
            ))
        self.conn.commit()
    
    def update_classification(self, bibtex_key: str, methods: list[str],
                              problems: list[str], datasets: list[str],
                              domain: str, summary: str):
        """Update a paper with Claude's classification."""
        self.conn.execute("""
            UPDATE papers SET 
                methods = ?, problems = ?, datasets = ?,
                domain = ?, summary = ?,
                classification_source = 'claude',
                classification_confidence = 0.9,
                is_classified = 1
            WHERE bibtex_key = ?
        """, (
            json.dumps(methods), json.dumps(problems), json.dumps(datasets),
            domain, summary, bibtex_key
        ))
        self.conn.commit()
    
    def get_unclassified(self) -> list[dict]:
        """Get papers that need Claude's classification."""
        rows = self.conn.execute(
            "SELECT bibtex_key, title, abstract FROM papers WHERE is_classified = 0"
        ).fetchall()
        return [dict(row) for row in rows]
    
    def search(self, query: str, limit: int = 50) -> list[dict]:
        """Full-text search across titles and abstracts."""
        rows = self.conn.execute("""
            SELECT papers.* FROM papers_fts 
            JOIN papers ON papers_fts.rowid = papers.id
            WHERE papers_fts MATCH ?
            LIMIT ?
        """, (query, limit)).fetchall()
        return [dict(row) for row in rows]
    
    def export_bib(self, output_path: str = "references.bib"):
        """Export all papers as a .bib file."""
        rows = self.conn.execute(
            "SELECT bibtex_entry FROM papers WHERE bibtex_entry IS NOT NULL"
        ).fetchall()
        
        with open(output_path, "w") as f:
            for row in rows:
                f.write(row["bibtex_entry"])
                f.write("\n\n")
        
        print(f"Exported {len(rows)} BibTeX entries to {output_path}")
```

---

## 4. CLI Commands for the Hybrid Workflow

```python
# research_pilot/cli.py (extended for hybrid)
import click
import asyncio
from .orchestrator import Orchestrator

@click.group()
@click.pass_context
def cli(ctx):
    """ResearchPilot — AI-powered research co-pilot."""
    ctx.ensure_object(dict)
    ctx.obj["orchestrator"] = Orchestrator()

@cli.command()
@click.argument("domain")
@click.option("--terms", "-t", multiple=True, help="Additional search terms")
@click.option("--months", default=12, help="Look back N months")
@click.option("--max-per-source", default=100, help="Max results per source per query")
@click.pass_context
def scout(ctx, domain, terms, months, max_per_source):
    """
    Run discovery engine ingestion.
    
    Example:
        rp scout "hallucination detection" -t "multi-agent" -t "random graph"
        rp scout "LLM security" --months 6
    
    This fetches papers from all sources, deduplicates, and exports
    a JSON file for you to upload to Claude.
    
    WORKFLOW:
    1. Run this command → produces session_export.json
    2. Upload session_export.json to Claude
    3. Claude classifies papers and builds gap matrix
    4. Download Claude's output as classification_results.json
    5. Run: rp import classification_results.json
    """
    
    orch = ctx.obj["orchestrator"]
    query_terms = [domain] + list(terms)
    
    click.echo(f"Starting discovery for: {domain}")
    click.echo(f"Search terms: {query_terms}")
    click.echo(f"Looking back {months} months")
    click.echo()
    
    session = asyncio.run(
        orch.ingest(domain, query_terms, months, max_per_source)
    )
    
    export_path = orch.export_for_claude(session)
    
    click.echo()
    click.echo("=== Next Steps ===")
    click.echo(f"1. Upload {export_path} to Claude")
    click.echo("2. Ask Claude: 'Classify these papers and build the gap matrix'")
    click.echo("3. Download Claude's response as classification_results.json")
    click.echo("4. Run: rp import classification_results.json")


@cli.command("import")
@click.argument("filepath")
@click.pass_context
def import_classifications(ctx, filepath):
    """
    Import Claude's classification results.
    
    Example:
        rp import classification_results.json
    """
    orch = ctx.obj["orchestrator"]
    orch.import_from_claude(filepath)
    click.echo("Classifications imported successfully.")
    click.echo("Run 'rp status' to see the current state.")


@cli.command()
@click.pass_context
def status(ctx):
    """
    Show current database status.
    
    Example:
        rp status
    """
    orch = ctx.obj["orchestrator"]
    
    total = orch.db.conn.execute("SELECT COUNT(*) FROM papers").fetchone()[0]
    classified = orch.db.conn.execute(
        "SELECT COUNT(*) FROM papers WHERE is_classified = 1"
    ).fetchone()[0]
    unclassified = total - classified
    
    sessions = orch.db.conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    
    click.echo(f"Papers in database: {total}")
    click.echo(f"  Classified: {classified}")
    click.echo(f"  Needs classification: {unclassified}")
    click.echo(f"Discovery sessions: {sessions}")
    
    if unclassified > 0:
        click.echo()
        click.echo(f"Run 'rp export-unclassified' to get papers for Claude")


@cli.command()
@click.option("--output", "-o", default="references.bib")
@click.pass_context
def export_bib(ctx, output):
    """
    Export all papers as a BibTeX file.
    
    Example:
        rp export-bib -o paper/references.bib
    """
    orch = ctx.obj["orchestrator"]
    orch.db.export_bib(output)


@cli.command()
@click.pass_context
def export_unclassified(ctx):
    """
    Export unclassified papers for Claude.
    
    Example:
        rp export-unclassified
    """
    orch = ctx.obj["orchestrator"]
    papers = orch.db.get_unclassified()
    
    output_path = "data/unclassified_for_claude.json"
    with open(output_path, "w") as f:
        import json
        json.dump({"papers": papers}, f, indent=2)
    
    click.echo(f"Exported {len(papers)} unclassified papers to {output_path}")
    click.echo("Upload this to Claude for classification.")
```

---

## 5. Claude-Side: System Prompt for Classification

When you upload the JSON export to Claude, use this prompt structure:

```
I'm uploading a batch of research papers from my ResearchPilot discovery 
engine. Please classify each paper and build a gap matrix.

For each paper, extract:
- methods: techniques used (e.g., "cosine similarity", "random graph", "NLI")
- problems: what problem is addressed (e.g., "hallucination detection")
- datasets: benchmarks or datasets used (e.g., "TruthfulQA", "custom")
- domain: cybersecurity | ai_ml | nlp | systems | other
- summary: one-sentence contribution summary

Then build a 2D gap matrix (method × problem) showing paper counts.
Identify the top 5 empty cells with the highest novelty potential.
For each gap, write a brief explaining why it's interesting.

Output as JSON matching this schema:
{
  "session_id": "...",
  "classified_papers": [...],
  "gap_matrix_2d": {...},
  "top_gaps": [...],
  "idea_briefs": [...]
}
```

---

## 6. Typical Hybrid Workflow (End-to-End)

```bash
# Terminal: Run ingestion locally
$ rp scout "hallucination detection multi-agent" \
    -t "opinion dynamics" -t "random graph LLM" \
    --months 12

# Output:
# Expanded 3 terms → 18 queries
# Launching 72 parallel fetch tasks...
# Raw results: 847 papers
# After dedup: 312 unique papers
# Exported 312 papers to data/scout_1710531200_export.json
#   → 312 need classification
#   → Upload this file to Claude for analysis

# Claude: Upload the JSON file and ask for classification
# Claude returns: classification_results.json

# Terminal: Import Claude's results
$ rp import classification_results.json
# Imported 312 classifications
# Gap matrix and briefs saved to data/

# Terminal: Export the bibliography
$ rp export-bib -o paper/references.bib
# Exported 312 BibTeX entries to paper/references.bib

# Terminal: Check status
$ rp status
# Papers in database: 312
#   Classified: 312
#   Needs classification: 0
# Discovery sessions: 1
```

---

## 7. Session State Persistence

```python
# research_pilot/storage/session_state.py
"""
Persists the full project state so Claude can pick up where you left off.

WHEN YOU OPEN A NEW CLAUDE CONVERSATION:
Upload session_state.json and say 'Resume ResearchPilot from checkpoint.'
Claude reads the state and knows exactly where you are in the pipeline.
"""

import json
from datetime import datetime
from pathlib import Path


class SessionState:
    
    def __init__(self, state_dir: str = "data"):
        self.state_path = Path(state_dir) / "session_state.json"
        self.state = self._load()
    
    def _load(self) -> dict:
        if self.state_path.exists():
            with open(self.state_path) as f:
                return json.load(f)
        return {
            "project_name": "",
            "current_phase": "idle",  # idle, scouting, literature, design, running, analysis, writing, review
            "domain": "",
            "selected_idea": None,
            "papers_count": 0,
            "classified_count": 0,
            "gap_matrix_built": False,
            "ideas_generated": 0,
            "selected_idea_rank": None,
            "experiment_status": "not_started",
            "paper_sections_complete": [],
            "last_updated": datetime.now().isoformat(),
            "conversation_log": [],  # Key decisions for Claude's context
        }
    
    def save(self):
        self.state["last_updated"] = datetime.now().isoformat()
        with open(self.state_path, "w") as f:
            json.dump(self.state, f, indent=2)
    
    def log_decision(self, decision: str, rationale: str):
        """Log a key decision for Claude's context."""
        self.state["conversation_log"].append({
            "timestamp": datetime.now().isoformat(),
            "decision": decision,
            "rationale": rationale,
        })
        self.save()
    
    def advance_phase(self, new_phase: str):
        """Move to the next pipeline phase."""
        self.state["current_phase"] = new_phase
        self.save()
    
    def export_for_claude(self) -> str:
        """
        Generate a context summary for Claude.
        Upload this at the start of a new conversation.
        """
        return json.dumps(self.state, indent=2)
```
