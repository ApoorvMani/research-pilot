# ResearchPilot — Project Summary

## Overview

ResearchPilot is an AI-powered end-to-end research co-pilot with 8 specialised agents that helps researchers go from idea discovery through literature review, experiment design, execution, analysis, paper writing, and self-review.

## Current Architecture

```
research-pilot/
├── research_pilot/           # Core Python package
│   ├── agents/              # 9 fully implemented agents
│   │   ├── scout/           # Idea Scout - gap discovery
│   │   │   └── focused_orchestrator.py  # Focused paper/idea analysis
│   │   ├── literature/       # Literature Agent - search, snowball, taxonomy
│   │   ├── architect/        # Experiment Architect - protocol design
│   │   ├── runner/           # Experiment Runner - code generation
│   │   ├── scribe/           # Scribe - lab notebook documentation
│   │   ├── analyst/          # Analyst - statistical analysis, figures
│   │   ├── composer/         # Paper Composer - LaTeX paper generation
│   │   ├── reviewer/         # Reviewer - checklist review, stress test
│   │   └── critic/           # Paper Critic - limitation/future work analysis
│   ├── models/               # Data models (Paper, GapCell, IdeaBrief, FocusedScout)
│   ├── ingestion/            # Data source adapters
│   ├── processing/            # Deduplication, classification, BibTeX
│   ├── analysis/             # Trends, gap matrix, scoring
│   ├── storage/              # Database and session state
│   ├── client.py             # Singleton client with cached_call
│   ├── cache.py              # SQLite-backed prompt cache
│   ├── local_tools.py        # Zero-API tools (BibTeX, dedup, trends, graphs)
│   └── cli.py                # CLI interface
├── research-pilot-gui/       # Full-stack web interface
│   ├── backend/              # FastAPI + WebSocket
│   └── frontend/             # React + TypeScript + Tailwind
├── rate_limited_client.py    # Multi-provider rate-limited API client
└── tests/                    # Test suite
```

## The 9 Agents

### 1. Idea Scout
- Gap matrix discovery, trend detection, novelty scoring
- Multi-source ingestion (Semantic Scholar, arXiv, CVE, GitHub, IEEE)
- **New**: Focused mode for single paper/idea analysis

### 2. Literature Agent (9-stage pipeline)
1. Systematic Search Plan (Claude)
2. Local Database Search (S2 + arXiv)
3. Citation Snowballing (local S2 API)
4. Filter + Rank (Claude)
5. Structured Summarisation (Claude, batched)
6. Taxonomy + Related Work Draft (Claude)
7. Citation Graph (local networkx) + Analysis
8. Gap Confirmation (Claude)
9. BibTeX Generation

### 3. Experiment Architect
- Intake questions → Protocol generation → Import JSON

### 4. Experiment Runner
- Scaffold generation (templates) → Claude fills logic

### 5. Scribe
- Timestamped lab notebook in Markdown

### 6. Analyst
- Statistical tests, publication-quality figures, LaTeX tables

### 7. Paper Composer
- IEEE-formatted LaTeX generation

### 8. Reviewer
- Checklist + "Convince the Reviewer" stress test

### 9. Paper Critic (NEW)
- Analyzes papers for limitations, future work, competitive landscape
- Max 2 model calls per run
- Caches results for repeated analysis

## Core Modules Added

### rate_limited_client.py
Multi-provider cascade with smart rate limiting:
- **Gemini**: 4 keys, 15 RPM, 1500 RPD each
- **Cerebras**: 30 RPM, 7200 RPD
- **SambaNova**: 10 RPM, 5000 RPD
- **Groq**: 30 RPM, 14400 RPD
- **Mistral**: 5 RPM, 1000 RPD
- **Ollama**: Local fallback (no limits)

### research_pilot/client.py
Singleton with `cached_call()` - checks cache before API calls

### research_pilot/cache.py
SQLite-backed cache for:
- Prompt/response pairs (SHA-256 keyed)
- Paper metadata
- Classification results

### research_pilot/local_tools.py
Zero-API local utilities:
- `generate_bibtex()` - BibTeX generation
- `deduplicate_papers()` - Fuzzy title matching
- `detect_publication_trends()` - Pandas analysis
- `build_citation_graph()` - Networkx graphs

## New CLI Commands

```bash
rp critic <source>              # Paper Critic analysis
  --type [pdf|arxiv|doi|text]  # Input type
  -o, --output                 # Save report to file

rp scout <domain>              # Original broad scout
  --focused-paper <id>        # Focused paper mode
  --focused-idea <statement>  # Focused idea mode
  --anchor-type [arxiv|doi|title]

rp quota                       # Show API quota status
```

## GUI Pages Added

### Paper Critic Page (`/critic`)
- Input modes: arXiv/DOI, PDF path, paste text
- Report sections: Quick Assessment, Limitations, Future Work, Comparisons, Gaps

### Focused Scout Page (`/scout/focused`)
- Modes: Anchor to Paper, Anchor to Idea
- Verdict banner, papers table by category, stats footer

### QuotaBar Component
- Polls /quota/status every 30 seconds
- Color-coded usage bars (green/amber/red)
- Warning messages when providers exhausted

## Tech Stack

### Backend
- Python 3.11+, FastAPI, aiohttp, arxiv
- thefuzz, bibtexparser, pandas, scipy, networkx
- click, rich, SQLite

### Frontend
- React 18 + TypeScript + Tailwind CSS
- Lucide icons, Zustand state

### AI Providers (Cascade)
1. Gemini (gemini-1.5-flash) — 4 keys, primary
2. Cerebras, SambaNova, Groq, Mistral — fallbacks
3. Ollama — local fallback

## How to Run

```bash
# Install
pip install -e .
cd research-pilot-gui/frontend && npm install

# Backend
cd research-pilot-gui/backend
python -m uvicorn main:app --host 127.0.0.1 --port 8000

# Frontend (separate terminal)
cd research-pilot-gui/frontend
npm run dev
```

### Access
- Frontend: http://localhost:5173
- Backend: http://localhost:8000

### New Pages
- Paper Critic: http://localhost:5173/critic
- Focused Scout: http://localhost:5173/scout/focused
- Quota bar in sidebar