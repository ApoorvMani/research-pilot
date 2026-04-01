# ResearchPilot — AI Research Co-Pilot

> End-to-end AI co-pilot for academic research — from gap discovery to IEEE-formatted paper, powered by 9 specialised agents.

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue?style=flat-square)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110-green?style=flat-square)
![React](https://img.shields.io/badge/React-18-61DAFB?style=flat-square&logo=react)
![License: MIT](https://img.shields.io/badge/License-MIT-yellow?style=flat-square)

---

## Screenshots

<table>
<tr>
<td><img src="docs/screenshots/dashboard.png" width="480"/><br/><em>Dashboard — project overview & session management</em></td>
<td><img src="docs/screenshots/discovery.png" width="480"/><br/><em>Discovery — live gap matrix with taxonomy animation</em></td>
</tr>
<tr>
<td><img src="docs/screenshots/chat.png" width="480"/><br/><em>Chat — AI research assistant with memory</em></td>
<td><img src="docs/screenshots/review_loop.png" width="480"/><br/><em>Review Loop — adversarial "convince the reviewer" stress test</em></td>
</tr>
<tr>
<td><img src="docs/screenshots/paper_critic.png" width="480"/><br/><em>Paper Critic — limitations, future work, competitive landscape</em></td>
<td><img src="docs/screenshots/focused_scout.png" width="480"/><br/><em>Focused Scout — anchor to a paper or idea, find gaps</em></td>
</tr>
</table>

---

## What It Does

ResearchPilot automates the full research pipeline. Give it a domain and it returns ranked research gaps, relevant papers, a LaTeX draft, and a peer-review stress test — all from a single web interface.

### The 9 Agents

| # | Agent | Role |
|---|-------|------|
| 1 | **Idea Scout** | Gap matrix discovery, trend detection, novelty/feasibility/impact scoring |
| 2 | **Literature Agent** | Systematic search, citation snowballing, taxonomy, citation graph, BibTeX |
| 3 | **Experiment Architect** | Protocol design, research questions, variables, statistical plan |
| 4 | **Experiment Runner** | Generates executable experiment scripts from protocol |
| 5 | **Scribe** | Timestamped lab notebook in Markdown |
| 6 | **Analyst** | Statistical tests, publication-quality figures, LaTeX tables |
| 7 | **Paper Composer** | IEEE-formatted LaTeX paper generation, section by section |
| 8 | **Reviewer** | Checklist review + adversarial "convince the reviewer" stress test |
| 9 | **Paper Critic** | Analyzes any paper for limitations, future work, competitive gaps |

---

## Architecture

```
Input domain / paper / idea
         │
         ▼
┌─────────────────────────────────────────────────────────┐
│  Idea Scout  →  Literature  →  Architect  →  Runner     │
│       │              │                                   │
│    Gap Matrix    Snowball +                              │
│    Taxonomy      Citation Graph                          │
│       │              │                                   │
│  Scribe (continuous lab notebook)                        │
│       │                                                  │
│  Analyst  →  Paper Composer  →  Reviewer / Critic        │
└─────────────────────────────────────────────────────────┘
         │
         ▼
 IEEE LaTeX paper + BibTeX + review report
```

**AI providers (cascade):** Gemini 2.0 Flash → Cerebras → SambaNova → Groq → Mistral → Ollama (local fallback)

**Data sources (all free):** Semantic Scholar, arXiv, CVE/NVD, GitHub, IEEE Xplore, CrossRef, DBLP, Unpaywall

---

## Tech Stack

**Backend**

| Library | Purpose |
|---------|---------|
| Python 3.11+ | Core language |
| FastAPI + uvicorn | REST API + WebSocket server |
| aiohttp | Async HTTP for all API calls |
| SQLite (FTS5) | Local paper database + prompt cache |
| pandas, scipy, networkx | Analysis, stats, citation graphs |
| bibtexparser, thefuzz | BibTeX generation, fuzzy dedup |
| click, rich | CLI + terminal output |

**Frontend**

| Library | Purpose |
|---------|---------|
| React 18 + TypeScript | UI framework |
| Vite | Dev server + build tool |
| Tailwind CSS | Styling |
| Lucide React | Icons |
| Zustand | State management |

---

## Prerequisites

- Python 3.11+
- Node.js 18+
- At least one API key (Gemini recommended — free tier available)

---

## Installation

```bash
git clone https://github.com/ApoorvMani/research-pilot.git
cd research-pilot

# Python package
pip install -e .

# Frontend dependencies
cd research-pilot-gui/frontend
npm install
```

---

## Running

**Terminal 1 — Backend**
```bash
cd research-pilot-gui/backend
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend**
```bash
cd research-pilot-gui/frontend
npm run dev
```

- Frontend: http://localhost:5173
- Backend API + docs: http://localhost:8000/docs

---

## Environment Variables

Create a `.env` file in `research-pilot-gui/backend/` (or export to shell):

```env
# Required — at least one Gemini key
GEMINI_API_KEY=your_key_here

# Optional — additional Gemini keys for higher throughput (rotated automatically)
GEMINI_API_KEY_2=...
GEMINI_API_KEY_3=...
GEMINI_API_KEY_4=...

# Optional fallback providers
GROQ_API_KEY=...
CEREBRAS_API_KEY=...
SAMBANOVA_API_KEY=...
MISTRAL_API_KEY=...
```

The system cascades through providers automatically when one hits rate limits. Ollama is used as a local fallback if no cloud keys are set.

---

## CLI Usage

The `rp` CLI lets you run agents directly from the terminal:

```bash
# Discovery — find research gaps in a domain
rp scout "adversarial machine learning" --months 12

# Literature search
rp literature "federated learning privacy"

# Paper Critic — analyze any paper for gaps and future work
rp critic 2401.12345 --type arxiv
rp critic paper.pdf --type pdf
rp critic https://doi.org/10.1109/... --type doi

# Focused Scout — find gaps anchored to a specific paper
rp scout --focused-paper 2401.12345 --anchor-type arxiv

# Utilities
rp quota          # Show API quota status across all providers
rp status         # Show database stats
rp export-bib -o references.bib   # Export BibTeX
```

---

## GUI Pages

| Page | Route | Description |
|------|-------|-------------|
| Dashboard | `/` | Project overview, session management |
| Papers | `/papers` | Paper search and library browser |
| Reader | `/reader` | PDF reader with annotation |
| Discovery | `/discovery` | Live gap matrix with taxonomy |
| Experiments | `/experiments` | Experiment Architect agent |
| AutoRun | `/autorun` | Automated experiment execution |
| Journal | `/journal` | Scribe lab notebook |
| Citations | `/citations` | Citation graph explorer |
| Paper Critic | `/critic` | Analyze papers for gaps and limitations |
| Focused Scout | `/scout/focused` | Anchor-based gap discovery |
| Chat | `/chat` | AI research assistant with memory |
| Review Loop | `/review-loop` | Adversarial reviewer stress test |
| Figure Critic | `/figures` | Vision-based figure evaluation |
| Monitor | `/monitor` | Weekly arXiv scooping monitor |
| Settings | `/settings` | API keys, preferences |

---

## Project Structure

```
research-pilot/
├── research_pilot/          # Core Python package
│   ├── agents/              # 9 agent orchestrators
│   │   ├── scout/           # Idea Scout (broad + focused modes)
│   │   ├── literature/      # Snowball, citation graph, taxonomy
│   │   ├── architect/       # Protocol + stats plan
│   │   ├── runner/          # Experiment scaffold generation
│   │   ├── scribe/          # Lab notebook writer
│   │   ├── analyst/         # Stats, figures, tables
│   │   ├── composer/        # LaTeX paper generation
│   │   ├── reviewer/        # Checklist + stress test
│   │   └── critic/          # Paper limitations analysis
│   ├── ingestion/           # Source adapters (S2, arXiv, CVE, GitHub, IEEE, web)
│   ├── processing/          # Dedup (3-level), BibTeX generator, classifier
│   ├── analysis/            # Gap matrix, trend detection, scorer
│   ├── storage/             # SQLite DB (FTS5), session state
│   ├── chat/                # ResearchMemory + ChatAgent
│   ├── autorun/             # AutoRunEngine + ExperimentSpec parser
│   ├── monitor/             # Weekly scooping monitor (APScheduler)
│   └── cli.py               # Click CLI
├── research-pilot-gui/
│   ├── backend/             # FastAPI app, WebSocket, REST endpoints
│   └── frontend/            # React + Vite + Tailwind
├── rate_limited_client.py   # Multi-provider cascade with per-key rate limiting
├── docs/
│   ├── screenshots/         # App screenshots
│   └── index.html           # Pitch landing page
└── tests/                   # 20 test files (pytest)
```

---

## Tests

```bash
pytest tests/
```

20 test files covering: core library (dedup, gap matrix, BibTeX, adapters, agents) and backend WebSocket messages/prompts.

---

## License

MIT — see [LICENSE](LICENSE) for details.
