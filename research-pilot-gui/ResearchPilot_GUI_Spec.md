# ResearchPilot GUI — Full Build Specification for Claude Code

## 1. What This Is

A web-based research co-pilot GUI that wraps the existing ResearchOS agent system.
The user has a working Python CLI tool with 7 agents (paper search, PDF reader, experiment runner, LaTeX writer, citation manager, teacher, journal logger). This spec describes the full-stack web application to be built around it.

**The user will give Claude Code this spec + their existing `agents/` and `tools/` directories.**

---

## 2. Architecture Decision

### Keep
- All files in `agents/` — the agent logic is tested and working
- All files in `tools/` — model_client.py, arxiv_search.py, pdf_reader.py, db.py
- SQLite database schema in `tools/db.py`
- Journal system (JSON log + Markdown files)

### Replace
- `research.py` (CLI) → FastAPI backend with WebSocket streaming
- `web/app.py` (Flask + SSE) → FastAPI with proper async + WebSocket
- `web/templates/index.html` (vanilla HTML) → React SPA (Vite + TypeScript)
- Model cascade: was Ollama → Gemini fallback. Now: **Gemini (primary) → Groq (fallback) → Ollama (local fallback)**

### Add
- React frontend with 7 views (see Section 6)
- WebSocket streaming for live agent output
- Groq API integration as second-tier fallback
- Drag-and-drop PDF upload
- Interactive gap matrix visualization
- Citation graph (D3.js or vis.js)
- Dark/light mode
- Export functionality (ZIP download)
- `.env` file for API keys

---

## 3. Tech Stack

### Backend
```
Python 3.10+
FastAPI            — async web framework
uvicorn            — ASGI server
websockets         — WebSocket support (built into FastAPI)
python-multipart   — file upload handling
python-dotenv      — .env file loading
aiohttp            — async HTTP for API calls
```

### Frontend
```
React 18 + TypeScript
Vite               — build tool (fast, no webpack)
React Router v6    — client-side routing
Tailwind CSS       — utility-first styling
Lucide React       — icon library
Recharts           — charts (gap matrix heatmap, progress)
React Markdown     — render AI output as markdown
Monaco Editor      — code editor for experiment runner (optional, use textarea if complex)
xterm.js           — live terminal output for experiment runner
```

### AI Model Cascade
```
Primary:    Gemini API (gemini-2.0-flash or gemini-1.5-pro)
Fallback 1: Groq API (llama-3.3-70b-versatile or mixtral-8x7b-32768)
Fallback 2: Ollama (local, qwen2.5:latest)
```

All calls go through a unified `model_client.py` that tries each backend in order.

---

## 4. Project Structure

```
research-pilot/
├── backend/
│   ├── main.py                    # FastAPI app entry point
│   ├── config.py                  # Settings, model assignments, paths
│   ├── .env                       # API keys (GEMINI_API_KEY, GROQ_API_KEY)
│   ├── requirements.txt
│   │
│   ├── agents/                    # EXISTING — copy from ResearchOS
│   │   ├── __init__.py
│   │   ├── orchestrator.py
│   │   ├── paper_agent.py
│   │   ├── read_agent.py
│   │   ├── code_agent.py
│   │   ├── write_agent.py
│   │   ├── cite_agent.py
│   │   ├── teach_agent.py
│   │   └── journal_agent.py
│   │
│   ├── tools/                     # EXISTING — copy from ResearchOS, modify model_client
│   │   ├── __init__.py
│   │   ├── model_client.py        # MODIFIED — add Groq, reorder cascade
│   │   ├── arxiv_search.py
│   │   ├── pdf_reader.py
│   │   └── db.py
│   │
│   ├── api/                       # NEW — FastAPI route modules
│   │   ├── __init__.py
│   │   ├── projects.py            # CRUD for projects
│   │   ├── papers.py              # Search, list, download, upload PDF
│   │   ├── analysis.py            # Read agent — PDF analysis
│   │   ├── experiments.py         # Code agent — run experiments
│   │   ├── writing.py             # Write agent — LaTeX drafting
│   │   ├── citations.py           # Cite agent — BibTeX
│   │   ├── discovery.py           # Gap matrix, idea scout
│   │   ├── journal.py             # Journal events, log, problems
│   │   └── ws.py                  # WebSocket endpoint for streaming
│   │
│   ├── data/                      # Auto-created at runtime
│   │   ├── papers/
│   │   └── research.db
│   │
│   ├── journal/                   # Auto-created
│   │   ├── research.log
│   │   ├── journal.md
│   │   ├── problems.md
│   │   └── experiments/
│   │
│   └── output/
│       ├── latex/
│       ├── experiments/
│       └── reports/
│
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   ├── tsconfig.json
│   ├── tailwind.config.js
│   ├── index.html
│   │
│   ├── src/
│   │   ├── main.tsx               # React entry
│   │   ├── App.tsx                # Router + layout
│   │   ├── index.css              # Tailwind imports + custom
│   │   │
│   │   ├── components/
│   │   │   ├── Layout.tsx         # Sidebar + header + main content area
│   │   │   ├── Sidebar.tsx        # Navigation sidebar
│   │   │   ├── StreamingOutput.tsx # Live AI output renderer (WebSocket)
│   │   │   ├── PaperCard.tsx      # Paper result card component
│   │   │   ├── HeatmapChart.tsx   # Gap matrix heatmap (Recharts)
│   │   │   ├── CitationGraph.tsx  # Interactive citation network
│   │   │   ├── TerminalView.tsx   # xterm.js wrapper for experiment output
│   │   │   ├── MarkdownRenderer.tsx
│   │   │   ├── FileUpload.tsx     # Drag-and-drop PDF upload
│   │   │   └── ModelBadge.tsx     # Shows which model answered (Gemini/Groq/Ollama)
│   │   │
│   │   ├── pages/
│   │   │   ├── Dashboard.tsx      # Project overview + progress + stats
│   │   │   ├── PaperSearch.tsx    # Search + results table + download
│   │   │   ├── PaperReader.tsx    # Upload PDF + AI analysis panel
│   │   │   ├── ExperimentRunner.tsx # Code input + live terminal output
│   │   │   ├── Discovery.tsx      # Gap matrix + idea briefs + trends
│   │   │   ├── Journal.tsx        # Research log + problems + timeline
│   │   │   ├── Citations.tsx      # BibTeX editor + citation graph
│   │   │   └── Settings.tsx       # API keys, model preferences, theme
│   │   │
│   │   ├── hooks/
│   │   │   ├── useWebSocket.ts    # WebSocket connection + streaming state
│   │   │   ├── useApi.ts          # REST API fetch wrapper
│   │   │   └── useProject.ts     # Current project context
│   │   │
│   │   ├── lib/
│   │   │   ├── api.ts             # API client (fetch wrappers, types)
│   │   │   └── types.ts           # TypeScript interfaces for all data
│   │   │
│   │   └── store/
│   │       └── projectStore.ts    # Zustand store for global state
│   │
│   └── public/
│       └── favicon.svg
│
├── docker-compose.yml             # Optional — containerised deployment
└── README.md
```

---

## 5. Backend API Design

### 5.1 Model Client Update (`tools/model_client.py`)

Replace the existing cascade with:

```python
BACKENDS = [
    ("gemini", "gemini-2.0-flash"),      # Primary — fast, free tier
    ("groq", "llama-3.3-70b-versatile"), # Fallback 1 — fast cloud inference
    ("ollama", "qwen2.5:latest"),        # Fallback 2 — local
]

async def chat(agent: str, prompt: str, system: str = "") -> tuple[str, str]:
    """Try each backend in order. Return (response, "backend/model")."""
    errors = []
    for backend, model in BACKENDS:
        try:
            if backend == "gemini":
                return await _gemini(model, prompt, system), f"gemini/{model}"
            elif backend == "groq":
                return await _groq(model, prompt, system), f"groq/{model}"
            elif backend == "ollama":
                return await _ollama(model, prompt, system), f"ollama/{model}"
        except Exception as e:
            errors.append(f"{backend}/{model}: {e}")
            continue
    raise RuntimeError(f"All backends failed: {'; '.join(errors)}")
```

**Groq integration:**
```python
async def _groq(model: str, prompt: str, system: str = "") -> str:
    """Groq API — OpenAI-compatible endpoint."""
    import aiohttp
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY not set")
    
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system} if system else None,
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.3,
        "max_tokens": 4096,
    }
    payload["messages"] = [m for m in payload["messages"] if m]
    
    async with aiohttp.ClientSession() as session:
        async with session.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers=headers, json=payload
        ) as resp:
            data = await resp.json()
            return data["choices"][0]["message"]["content"]
```

### 5.2 REST Endpoints

| Method | Endpoint | Purpose | Response |
|--------|----------|---------|----------|
| GET | `/api/project` | Current project info | `{id, name, topic, created_at, stats}` |
| POST | `/api/project` | Create new project | `{id, name}` |
| GET | `/api/papers` | List all saved papers | `[{title, arxiv_id, relevance, ...}]` |
| POST | `/api/papers/search` | Search arXiv | WebSocket stream → final `[papers]` |
| POST | `/api/papers/upload` | Upload PDF | `{filename, status}` |
| POST | `/api/papers/analyze` | Analyze a PDF | WebSocket stream → final `{analysis}` |
| GET | `/api/journal/events` | Journal events (paginated) | `[{type, agent, data, timestamp}]` |
| GET | `/api/journal/markdown` | Journal.md content | `{content: "..."}` |
| GET | `/api/journal/problems` | Problems list | `[{error, agent, resolved}]` |
| POST | `/api/experiment/run` | Run experiment | WebSocket stream → final `{metrics, notes}` |
| POST | `/api/write/{section}` | Draft LaTeX section | WebSocket stream → final `{tex, filepath}` |
| POST | `/api/cite/generate` | Generate BibTeX | `{bib_content, count}` |
| POST | `/api/discovery/scout` | Run idea scout | WebSocket stream → `{gaps, ideas, trends}` |
| POST | `/api/summary` | AI progress report | WebSocket stream → `{report}` |
| GET | `/api/settings` | Current settings | `{models, api_keys_set, theme}` |
| PUT | `/api/settings` | Update settings | `{ok}` |
| GET | `/api/export` | Download everything as ZIP | Binary ZIP file |

### 5.3 WebSocket Streaming

Single WebSocket endpoint: `ws://localhost:8000/ws`

Protocol:
```json
// Client sends:
{"action": "find", "query": "digital twin CPS security"}
{"action": "analyze", "filepath": "data/papers/2401.12345.pdf"}
{"action": "code", "task": "implement ROUGE scoring baseline"}
{"action": "write", "section": "introduction"}
{"action": "scout", "domain": "CPS security", "topics": ["digital twin", "XAI"]}

// Server streams back:
{"type": "token", "data": "Searching arXiv..."}
{"type": "token", "data": "Found 10 results."}
{"type": "status", "data": "ranking_papers"}
{"type": "model", "data": "gemini/gemini-2.0-flash"}  // which model answered
{"type": "result", "data": {... structured JSON result ...}}
{"type": "error", "data": "Groq failed, falling back to Ollama"}
{"type": "done", "data": null}
```

Implementation: capture stdout from agents using a queue + threading (existing pattern from Flask SSE), but now push over WebSocket instead.

---

## 6. Frontend Views

### 6.1 Dashboard (`/`)

The landing page. Shows:
- **Project card**: name, topic, created date
- **Stats row**: papers found, papers read, experiments run, sections drafted, journal events
- **Recent activity**: last 10 journal events as a timeline
- **Quick actions**: 4 large buttons (Find Papers, Read PDF, Run Experiment, Write Section)
- **Progress chart**: Recharts area chart showing activity over time

### 6.2 Paper Search (`/papers`)

Split view:
- **Left panel (40%)**: Search input + filters (date range, relevance threshold). Results as a sortable table: title, authors, year, relevance badge (HIGH/MEDIUM/LOW), arXiv link, download button.
- **Right panel (60%)**: When a paper is selected, show its details: full abstract, AI relevance reasoning, download/read buttons.
- **Streaming**: When search is running, show live output in a collapsible terminal drawer at bottom.

### 6.3 Paper Reader (`/reader`)

- **Drag-and-drop zone** at top: upload a PDF or select from saved papers dropdown
- **Two-column layout**:
  - Left: PDF text preview (first 2000 chars, scrollable)
  - Right: AI analysis panel with 9 structured fields (problem, method, results, contributions, limitations, gaps, relevance, related papers, summary)
- **Streaming**: Analysis appears field-by-field as the AI generates it
- **Actions**: Save to project, Generate BibTeX entry, Add to citations

### 6.4 Experiment Runner (`/experiments`)

- **Top**: Task description input (textarea) + Run button
- **Main area**: Split view
  - Left: Generated Python code in a syntax-highlighted editor (read-only or editable)
  - Right: Live terminal output (xterm.js or styled pre) showing execution, errors, auto-fix attempts
- **Bottom bar**: Parsed metrics table (key-value pairs extracted from stdout), AI notes on results
- **History**: Collapsible sidebar listing past experiments with status badges (success/failed/fixed)

### 6.5 Discovery / Idea Scout (`/discovery`)

This is the new view — the ResearchPilot gap matrix.

- **Input**: Domain text field + optional topic tags + "Scout" button
- **Output** (appears progressively as AI works):
  1. **Query expansion**: shows the expanded search queries
  2. **Paper classification**: progress bar as papers are classified
  3. **Gap matrix heatmap**: Recharts heatmap where X = problems, Y = methods, cell color = paper count (green = occupied, red = empty gap)
  4. **Trend indicators**: badges showing TRENDING / EXPLODING / STABLE / DECLINING
  5. **Ranked idea briefs**: cards with title, novelty/feasibility/impact scores, abstract sketch, key references
- **Interactive**: Click a gap cell → see which papers are adjacent. Click an idea brief → expand to full detail.

### 6.6 Journal (`/journal`)

- **Tab bar**: Events | Lab Notebook | Problems | Experiments
- **Events tab**: Filterable table of all journal events (type, agent, timestamp, summary). Filter chips: action, problem, decision, experiment, paper, writing.
- **Lab Notebook tab**: Rendered Markdown of journal.md
- **Problems tab**: List of errors/blockers with status (open/resolved), agent, timestamp
- **Experiments tab**: List of experiment reports, click to expand full markdown report

### 6.7 Citations (`/citations`)

- **Left panel**: List of all saved papers with BibTeX keys
- **Right panel**: BibTeX editor (Monaco or textarea) showing `references.bib` content, editable
- **Actions**: Generate BibTeX (triggers cite agent), Copy to clipboard, Download .bib
- **Citation graph** (bottom): Interactive network graph (vis.js or D3 force layout) showing which papers cite which. Nodes = papers, edges = citation relationships. Click a node = highlight paper in left panel.

### 6.8 Settings (`/settings`)

- **API Keys**: Input fields for GEMINI_API_KEY, GROQ_API_KEY (masked, with show/hide toggle). Save button writes to `.env`.
- **Model preferences**: Dropdown per agent to override default model. Show current cascade order.
- **Theme**: Dark/Light toggle (persisted in localStorage)
- **Data management**: Export all data as ZIP. Clear project. Database stats.
- **Backend status**: Live ping to Gemini, Groq, Ollama — green/red indicators showing which are reachable.

---

## 7. Design System

### Theme: Clean Research Tool (not cyberpunk)

The v0.2.0 had a cybersecurity aesthetic. The new version should feel like a professional research tool — think Notion meets VS Code.

**Colors (dark mode default, light mode available):**
```
Background:     #0f0f0f (dark) / #ffffff (light)
Surface:        #1a1a2e (dark) / #f8f9fa (light)
Card:           #16213e (dark) / #ffffff (light)
Primary:        #6366f1 (indigo — actions, selected state)
Secondary:      #22d3ee (cyan — info, model badges)
Success:        #22c55e
Warning:        #f59e0b
Danger:         #ef4444
Text primary:   #f1f5f9 (dark) / #1e293b (light)
Text secondary: #94a3b8 (dark) / #64748b (light)
Border:         #334155 (dark) / #e2e8f0 (light)
```

**Typography:**
```
Headings: Inter (weight 600)
Body: Inter (weight 400)
Code/Terminal: JetBrains Mono
```

**Component patterns:**
- Cards with subtle border, 12px radius, 1px border
- Buttons: solid primary for main actions, outline for secondary
- Badges: small pills with background color for status (HIGH = green, MEDIUM = amber, LOW = gray)
- Tables: alternating row backgrounds, sticky header, sortable columns
- Streaming output: monospace font, auto-scroll, green-on-dark for terminal feel
- Sidebar: fixed left, 250px wide, collapsible to 64px (icons only)
- Toasts: bottom-right, auto-dismiss after 5s

---

## 8. Key Implementation Details

### 8.1 Streaming Architecture

The existing ResearchOS agents print to stdout. The web backend needs to capture this.

**Pattern:**
```python
import asyncio
from io import StringIO
from contextlib import redirect_stdout

async def stream_agent_output(websocket, agent_fn, *args):
    """Run an agent function, capture stdout, stream over WebSocket."""
    output_queue = asyncio.Queue()
    
    def run_in_thread():
        buffer = StringIO()
        with redirect_stdout(buffer):
            result = agent_fn(*args)
        return result, buffer.getvalue()
    
    # Run agent in thread pool (agents are sync)
    loop = asyncio.get_event_loop()
    result, output = await loop.run_in_executor(None, run_in_thread)
    
    # Stream the captured output line by line
    for line in output.split('\n'):
        if line.strip():
            await websocket.send_json({"type": "token", "data": line})
    
    # Send final structured result
    await websocket.send_json({"type": "result", "data": result})
    await websocket.send_json({"type": "done"})
```

**Better approach (line-by-line streaming):**
Modify agents to accept an optional callback function. When provided, the agent calls `callback(line)` instead of `print(line)`. This allows real-time streaming without buffering.

### 8.2 File Upload

```python
from fastapi import UploadFile

@router.post("/papers/upload")
async def upload_pdf(file: UploadFile):
    if not file.filename.endswith('.pdf'):
        raise HTTPException(400, "Only PDF files accepted")
    
    filepath = f"data/papers/{file.filename}"
    with open(filepath, "wb") as f:
        content = await file.read()
        f.write(content)
    
    return {"filename": file.filename, "path": filepath, "size": len(content)}
```

### 8.3 Gap Matrix Data Structure

The discovery endpoint should return data the frontend can render as a heatmap:

```json
{
  "methods": ["digital twin", "GAN", "XAI/SHAP", "diffusion model", "LLM"],
  "problems": ["CPS anomaly detection", "forensic readiness", "IDS class imbalance", "IDS explainability"],
  "matrix": [
    {"method": "digital twin", "problem": "CPS anomaly detection", "count": 40, "status": "occupied"},
    {"method": "digital twin", "problem": "forensic readiness", "count": 3, "status": "sparse"},
    {"method": "XAI/SHAP", "problem": "forensic readiness", "count": 0, "status": "gap"},
    ...
  ],
  "ideas": [
    {
      "rank": 1,
      "title": "Forensic-ready digital twins for CPS",
      "scores": {"novelty": 0.95, "feasibility": 0.80, "impact": 0.92, "composite": 0.91},
      "abstract_sketch": "...",
      "nearest_papers": [...]
    }
  ],
  "trends": [
    {"topic": "digital twin security", "acceleration": 3.2, "status": "trending"},
    ...
  ]
}
```

### 8.4 Export as ZIP

```python
import zipfile, io

@router.get("/export")
async def export_all():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        # Add all papers
        for pdf in Path("data/papers").glob("*.pdf"):
            zf.write(pdf, f"papers/{pdf.name}")
        # Add all LaTeX
        for tex in Path("output/latex").glob("*.tex"):
            zf.write(tex, f"latex/{tex.name}")
        # Add BibTeX
        bib = Path("output/references.bib")
        if bib.exists():
            zf.write(bib, "references.bib")
        # Add journal
        for f in Path("journal").glob("*"):
            if f.is_file():
                zf.write(f, f"journal/{f.name}")
        # Add database
        zf.write("data/research.db", "research.db")
    
    buffer.seek(0)
    return StreamingResponse(buffer, media_type="application/zip",
                            headers={"Content-Disposition": "attachment; filename=research-pilot-export.zip"})
```

---

## 9. Claude Code Build Order

### Phase 1: Backend foundation (Day 1)
1. Set up FastAPI project structure
2. Copy existing `agents/` and `tools/` from ResearchOS
3. Update `model_client.py` with Gemini → Groq → Ollama cascade
4. Create `.env` loading with python-dotenv
5. Implement REST endpoints for: project, papers (list), journal (events, markdown)
6. Implement WebSocket endpoint with basic streaming
7. Test: `uvicorn main:app --reload` + curl endpoints

### Phase 2: Frontend scaffold (Day 1-2)
1. `npm create vite@latest frontend -- --template react-ts`
2. Install Tailwind, React Router, Lucide, Recharts, Zustand
3. Build Layout component (sidebar + header + content)
4. Build Dashboard page with mock data
5. Build Settings page with API key inputs
6. Proxy `/api` to FastAPI backend in vite.config.ts

### Phase 3: Paper search + reader (Day 2)
1. Backend: `/api/papers/search` endpoint with WebSocket streaming
2. Backend: `/api/papers/upload` + `/api/papers/analyze`
3. Frontend: PaperSearch page with search, results table, streaming drawer
4. Frontend: PaperReader page with drag-drop upload + analysis panel
5. Frontend: StreamingOutput component (reusable)

### Phase 4: Experiment runner (Day 3)
1. Backend: `/api/experiment/run` with WebSocket streaming + stdout capture
2. Frontend: ExperimentRunner page with code display + live terminal
3. Frontend: TerminalView component (xterm.js or styled pre with auto-scroll)
4. Test with a real experiment task

### Phase 5: Discovery / Gap matrix (Day 3-4)
1. Backend: `/api/discovery/scout` — runs web search + classification + gap matrix
2. Frontend: Discovery page with heatmap, trend badges, idea brief cards
3. Frontend: HeatmapChart component (Recharts)
4. This is the hardest view — the AI needs to do multi-step analysis

### Phase 6: Journal + Citations (Day 4)
1. Backend: full journal endpoints (events, problems, experiments)
2. Frontend: Journal page with 4 tabs
3. Backend: citation endpoints
4. Frontend: Citations page with BibTeX editor + citation graph
5. Frontend: CitationGraph component (D3 force layout or vis.js)

### Phase 7: Polish (Day 5)
1. Dark/light mode toggle
2. Export ZIP endpoint + UI
3. Backend status pings on Settings page
4. Error handling and loading states everywhere
5. Keyboard shortcuts
6. Mobile responsive sidebar collapse
7. Toast notifications for actions

---

## 10. Environment Setup

### .env file
```
GEMINI_API_KEY=your_gemini_key
GROQ_API_KEY=your_groq_key
OLLAMA_HOST=http://localhost:11434
DEFAULT_MODEL_CASCADE=gemini,groq,ollama
```

### Backend requirements.txt
```
fastapi>=0.109
uvicorn[standard]>=0.27
websockets>=12.0
python-multipart>=0.0.6
python-dotenv>=1.0
aiohttp>=3.9
httpx>=0.27
rich>=13.7
pymupdf>=1.23
requests>=2.31
google-generativeai>=0.8
arxiv>=2.1
```

### Frontend package.json (key deps)
```json
{
  "dependencies": {
    "react": "^18.2",
    "react-dom": "^18.2",
    "react-router-dom": "^6.22",
    "recharts": "^2.12",
    "lucide-react": "^0.344",
    "react-markdown": "^9.0",
    "zustand": "^4.5",
    "@xterm/xterm": "^5.4",
    "remark-gfm": "^4.0"
  },
  "devDependencies": {
    "@types/react": "^18.2",
    "tailwindcss": "^3.4",
    "autoprefixer": "^10.4",
    "postcss": "^8.4",
    "typescript": "^5.3",
    "vite": "^5.1"
  }
}
```

---

## 11. Improvement Ideas Already Included

1. **Multi-model cascade with badges** — every AI response shows which model answered (Gemini/Groq/Ollama badge)
2. **WebSocket streaming** — real token-by-token output, not polling
3. **Drag-and-drop PDF** — instant upload and analysis
4. **Gap matrix visualization** — interactive heatmap, not just text
5. **Citation graph** — click nodes to navigate papers
6. **Export as ZIP** — one-click download of everything
7. **Dark/light mode** — toggle in settings
8. **Backend health indicators** — see which APIs are reachable
9. **Session persistence** — SQLite + journal means nothing is lost
10. **Structured AI output** — JSON parsing so UI renders tables/charts, not raw text

## 12. Ideas NOT included (future roadmap)

- ChromaDB vector search across papers (semantic similarity)
- LaTeX live preview (would need a LaTeX compiler or KaTeX)
- Multi-project switching
- Collaboration (multi-user)
- Mobile app
- Voice input for commands
- Auto-generated Related Work section from paper summaries
- Reproducibility Docker container generator
