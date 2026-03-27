# CLAUDE.md — ResearchPilot

## Project
AI-powered end-to-end research co-pilot with 8 specialised agents. Helps researchers go from idea discovery through literature review, experiment design, execution, analysis, paper writing, and self-review.

## Architecture
Hybrid system: Claude handles planning, writing, analysis, and review. Local Python toolkit handles experiments, LaTeX compilation, heavy scraping, and tool automation. Currently building Option A (Claude-only) for analysis logic first, then porting to Option C (hybrid with local toolkit) later.

## Key Design Decisions
- Learning mode: full transparency, rationale at every step, teach-back loops
- Semi-autonomous with stage gates (user approves at key phases)
- Paper format: LaTeX with IEEEtran.cls, BibTeX citations
- All data sources must be free (Semantic Scholar, arXiv, CVE/NVD, GitHub, CrossRef, DBLP, Unpaywall)
- User can feed existing work at any phase (code, drafts, CSVs, .bib files)
- Discovery engine must be aggressive — 8+ sources, web scraping, not just database wrappers

## The 8 Agents
1. Idea Scout — gap matrix discovery, trend detection, novelty scoring
2. Literature Agent — systematic search, snowballing, taxonomy, citation chain graph, gap confirmation
3. Experiment Architect — protocol design, RQs, variables, statistical plan
4. Experiment Runner — generates executable experiment scripts for local execution
5. Scribe — continuous timestamped lab notebook documentation
6. Analyst — statistical analysis, publication-quality figures and tables
7. Paper Composer — IEEE-formatted LaTeX paper generation, section by section
8. Reviewer — checklist review + "convince the reviewer" adversarial stress test

## Confirmed Features
- Core: Why buttons (explain every decision), convince-the-reviewer stress test, citation chain graph
- Nice-to-have: auto-generated Related Work draft, reproducibility Docker, multi-paper management, submission checklist

## Tech Stack
- Python 3.11+
- aiohttp (async HTTP for API calls)
- arxiv (arXiv API client)
- thefuzz (fuzzy string matching for dedup)
- bibtexparser (BibTeX parsing/generation)
- pandas, numpy, scipy, scikit-learn (analysis)
- matplotlib, networkx (visualisation, citation graphs)
- click (CLI framework)
- rich (terminal output)
- SQLite (local paper database via sqlite3)

## Project Structure
```
research-pilot/
├── research_pilot/
│   ├── __init__.py
│   ├── cli.py
│   ├── config.py
│   ├── orchestrator.py
│   ├── models/
│   │   ├── paper.py          # Paper dataclass
│   │   ├── gap.py            # GapCell dataclass
│   │   ├── idea.py           # IdeaBrief dataclass
│   │   └── session.py        # SearchSession dataclass
│   ├── ingestion/
│   │   ├── base.py           # SourceAdapter ABC
│   │   ├── semantic_scholar.py
│   │   ├── arxiv_adapter.py
│   │   ├── cve_adapter.py
│   │   ├── github_adapter.py
│   │   ├── ieee_adapter.py
│   │   └── web_discovery.py
│   ├── processing/
│   │   ├── dedup.py          # 3-level fuzzy deduplication
│   │   ├── classifier.py     # Claude-powered classification prompts
│   │   └── bibtex.py         # IEEE BibTeX generation
│   ├── analysis/
│   │   ├── trends.py         # Publication velocity detection
│   │   ├── gap_matrix.py     # 3D sparse method×problem×dataset matrix
│   │   └── scorer.py         # Novelty/feasibility/impact scoring
│   ├── output/
│   │   └── brief_generator.py
│   └── storage/
│       ├── database.py       # SQLite paper DB with FTS5
│       └── session_state.py  # Cross-session persistence
├── data/
├── papers/
├── notebooks/
├── tests/
├── pyproject.toml
└── README.md
```

## Commands
- `pip install -e .` — Install in dev mode
- `rp scout "domain" --months 12` — Run discovery engine
- `rp literature "query"` — Run literature search
- `rp import results.json` — Import Claude classifications
- `rp status` — Show database status
- `rp export-bib -o references.bib` — Export BibTeX
- `pytest tests/` — Run tests

## Coding Conventions
- Python 3.11+ with type hints everywhere
- Dataclasses for all data models (not Pydantic — keep it simple)
- Async/await for all HTTP calls (aiohttp)
- Every function has a docstring explaining WHY, not just WHAT
- Learning mode comments: explain research methodology reasoning in comments
- All adapters implement the SourceAdapter ABC interface
- JSON for all inter-component data exchange
- SQLite for local persistence (no external DB servers)
- Click for CLI, Rich for terminal formatting

## Spec Documents (read these before coding)
The full design is in 6 spec files in this project's knowledge base:
1. ResearchPilot_Spec.md — overall system architecture
2. ResearchPilot_Discovery_Engine_Spec.md — data structures, adapters, gap matrix code
3. ResearchPilot_Hybrid_Coordination_Spec.md — orchestrator, SQLite, CLI
4. ResearchPilot_Prompt_Library.md — 7-stage Idea Scout prompts
5. ResearchPilot_Literature_Agent_Spec.md — search, snowball, taxonomy, citation graph
6. ResearchPilot_Remaining_Agents_Spec.md — agents 3-8 (Architect through Reviewer)

## Build Order
1. models/ — Paper, GapCell, IdeaBrief, SearchSession dataclasses
2. processing/dedup.py — 3-level deduplication (DOI → arXiv ID → fuzzy title)
3. processing/bibtex.py — IEEE BibTeX generator
4. ingestion/base.py + semantic_scholar.py + arxiv_adapter.py — first two adapters
5. analysis/gap_matrix.py — the core gap finder
6. analysis/scorer.py — novelty/feasibility/impact scoring
7. analysis/trends.py — publication velocity detection
8. storage/database.py — SQLite with FTS5
9. orchestrator.py — ties ingestion → processing → analysis
10. cli.py — Click CLI commands
11. Remaining adapters (CVE, GitHub, IEEE, web)
12. output/brief_generator.py

## Testing
- Use pytest
- Test dedup with known duplicate pairs
- Test gap matrix with small synthetic datasets
- Test BibTeX generation against IEEE format rules
- Integration test: mock API responses → full pipeline → verify output
