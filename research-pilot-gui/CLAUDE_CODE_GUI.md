# CLAUDE.md — ResearchPilot GUI

## What to build
A full-stack web app: FastAPI backend + React (Vite + TypeScript) frontend.
This is a research co-pilot GUI wrapping an existing Python agent system.

## Architecture
- Backend: FastAPI + WebSocket streaming + SQLite
- Frontend: React 18 + TypeScript + Tailwind CSS + Recharts
- AI: Gemini API (primary) → Groq API (fallback) → Ollama (local fallback)
- Existing code: `agents/` and `tools/` directories contain working Python agents from the CLI version. Wrap them, don't rewrite them.

## Read first
- `ResearchPilot_GUI_Spec.md` — full specification with every endpoint, every page, every component
- `DOCUMENTATION.md` — existing agent system documentation (how each agent works)

## Model cascade (critical)
All LLM calls go through `tools/model_client.py`. The cascade order is:
1. Gemini (gemini-2.0-flash) — needs GEMINI_API_KEY in .env
2. Groq (llama-3.3-70b-versatile) — needs GROQ_API_KEY in .env, OpenAI-compatible endpoint at api.groq.com
3. Ollama (qwen2.5:latest) — local at localhost:11434, no key needed

If one fails, try the next. Every response includes which model answered.

## Build order
1. Backend FastAPI scaffold + model_client update + .env loading
2. Basic REST endpoints (project, papers list, journal)
3. WebSocket streaming endpoint
4. Frontend Vite + React scaffold + Tailwind + Router
5. Layout (sidebar + pages) + Dashboard
6. Paper Search page + streaming
7. Paper Reader page + PDF upload
8. Experiment Runner + terminal output
9. Discovery / Gap Matrix page
10. Journal page (4 tabs)
11. Citations page + BibTeX editor
12. Settings page + dark/light mode
13. Export ZIP + polish

## Key patterns
- Agents are sync Python functions that print to stdout. Capture stdout via redirect + thread pool executor, stream over WebSocket.
- Every agent action is logged by JournalAgent — maintain this in the web version.
- Frontend uses Zustand for global state (current project, settings, theme).
- All AI streaming uses a reusable `StreamingOutput` React component connected to the WebSocket.

## Design
- Clean, professional (not cyberpunk). Think Notion + VS Code.
- Dark mode default, light mode toggle.
- Inter font for text, JetBrains Mono for code/terminal.
- Indigo (#6366f1) as primary accent.
- Cards with 1px border, 12px radius.
- Sidebar navigation, collapsible.

## Don't
- Don't rewrite the agents — wrap them in API endpoints
- Don't use SSE — use WebSocket (already specified)
- Don't use a CSS framework other than Tailwind
- Don't add authentication (single-user tool)
- Don't use Next.js — this is Vite + React, no SSR needed
