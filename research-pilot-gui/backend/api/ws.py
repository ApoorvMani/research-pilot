"""
ws.py - WebSocket action router for ResearchPilot GUI.

Actions:
  "find"    → paper search (S2 + arXiv)
  "analyze" → PDF text extraction + 9-field AI analysis
  "code"    → generate Python code for a task, execute it, stream output
  "scout"   → query expansion, paper search, classification, gap matrix, ideas
"""
import asyncio
import json
import re
import sys
import tempfile
import uuid
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from config import DATA_DIR, DB_PATH
from research_pilot.processing.bibtex import generate_bibtex
from research_pilot.analysis.gap_matrix import GapMatrix
from research_pilot.analysis.scorer import score_gaps
from research_pilot.analysis.trends import detect_trends
from research_pilot.ingestion.arxiv_adapter import ArxivAdapter
from research_pilot.ingestion.semantic_scholar import SemanticScholarAdapter
from research_pilot.storage.database import init_db, upsert_papers, get_all_papers
from tools.journal import append_event
from tools.model_client import chat
from tools.pdf_analyzer import analyze_pdf
from tools.results import save_result, load_result

router = APIRouter()

# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

CODE_GEN_PROMPT = """Generate complete, runnable Python code for this research task:

{task}

Requirements:
1. Complete script with no TODOs or placeholders
2. Print all metrics as "metric_name: numeric_value" (one per line)
3. Print progress updates as plain text
4. Handle errors gracefully with try/except blocks
5. No interactive input required
6. Use only: standard library, numpy, pandas, scikit-learn, requests, json
7. Print final results clearly

Return ONLY the Python code. No markdown fences, no explanation."""

QUERY_EXPANSION_PROMPT = """\
You are a research librarian specialising in computer science.
The user wants to find PhD-level research gaps in: {domain}
Focus areas: {topics_str}

Generate EXACTLY 12 search queries a researcher would use to find cutting-edge papers.

Structure:
- 3 queries for the CORE topic (direct terminology)
- 3 queries combining PAIRS of focus areas (intersections = where novelty lives)
- 3 queries naming SPECIFIC technical methods (algorithms, frameworks, datasets — not "machine learning")
- 3 queries targeting NEWEST developments (append "2024 2025" to these)

GOOD queries: "SHAP explainability intrusion detection systems", "federated learning SCADA anomaly 2024 2025"
BAD queries: "machine learning security", "deep learning cyber"

Return ONLY a JSON array of exactly 12 strings, nothing else.
No markdown fences, no explanation, no preamble."""

TAXONOMY_PROMPT = """\
You are a senior researcher specializing in {domain}.
You are reviewing {n} papers in this specific field.

CRITICAL: Your taxonomy MUST be grounded in {domain} specifically.
Do NOT generate generic AI/ML categories like "Machine Learning", "Deep Learning", "Neural Networks".
Every category must name a technique or challenge that is specific to {domain}.

Based on ONLY the paper titles and abstracts below, define a precise research taxonomy.
Derive ALL categories from the actual vocabulary in these papers.

Generate EXACTLY:
(a) 6-8 METHOD categories — specific technical approaches actually present in the papers.
    Bad: "Machine Learning", "Deep Learning", "Statistical Analysis"
    Good: "GAN-based synthetic traffic augmentation", "SHAP/LIME post-hoc explanation for IDS",
          "Federated anomaly detection across IoT nodes", "Transformer-based packet sequence detection"

(b) 6-8 PROBLEM categories — specific unsolved challenges found in the papers.
    Bad: "Cyber Attack", "Data Privacy", "Detection"
    Good: "IDS evasion by adversarial traffic perturbation", "Class imbalance in ICS attack datasets",
          "Explainability-accuracy tradeoff in DNN-IDS", "Cross-domain transfer of attack signatures"

Papers (title + abstract):
{papers_text}

Return ONLY valid JSON, no markdown, no explanation, no preamble:
{{"methods": ["method 1", ...], "problems": ["problem 1", ...]}}"""

BATCH_CLASSIFY_PROMPT = """\
Classify each paper into exactly one METHOD and one PROBLEM from the taxonomy lists below.
MUST classify every paper into the closest matching category — never use "other", "unspecified", or leave blank.
Even if the fit is imperfect, choose the closest available category. The goal is exhaustive coverage.

Available methods: {methods_str}
Available problems: {problems_str}

Papers:
{papers_json}

Return ONLY a JSON array, one entry per paper (same order):
[{{"id": 0, "method": "exact method from list", "problem": "exact problem from list"}}, ...]
No markdown, no explanation, no preamble."""

RECLASSIFY_PROMPT = """\
This paper was not classified. Assign it to the SINGLE best method and problem from the lists below.
Do not refuse — choose the closest match even if imperfect.

Available methods: {methods_str}
Available problems: {problems_str}

Paper title: {title}
Paper abstract: {abstract}

Return ONLY valid JSON, no markdown:
{{"method": "exact method from list", "problem": "exact problem from list"}}"""

QUERY_VALIDATE_PROMPT = """\
Is "{domain}" a valid, specific research domain for an academic literature search?
A valid domain: names a real field, sub-field, or technical problem area.
Invalid: too vague ("technology"), nonsensical, gibberish, or single random words.

Return ONLY valid JSON, no markdown:
{{"valid": true, "suggestion": ""}}
or
{{"valid": false, "suggestion": "Did you mean: <specific suggestion>?"}}"""

# Per-gap idea prompt — called once per gap with injected neighbour paper titles
IDEA_PROMPT = """\
You are a PhD advisor identifying a novel research opportunity.

There is an unexplored gap at the intersection of:
  METHOD: {method}
  PROBLEM: {problem}

Adjacent published work (papers in neighbouring cells of the gap matrix):
{adjacent_papers}

Generate a PhD-level research idea that fills EXACTLY this gap.
Be extremely specific — name the exact technique, dataset, and evaluation metric.
Reference the adjacent papers by title in your novelty_argument to show you know the field.

Return ONLY valid JSON, no markdown, no explanation, no preamble:
{{
  "title": "Specific title max 15 words",
  "research_questions": [
    "RQ1: A specific testable question",
    "RQ2: A specific testable question",
    "RQ3: A specific testable question"
  ],
  "method_sketch": "Exactly what to build in ~100 words. Name the algorithm, dataset, and metric.",
  "novelty_argument": "Why this has not been done. Reference the adjacent papers by title.",
  "feasibility": {{"score": 0, "reasoning": "Why this is achievable or not"}},
  "novelty": {{"score": 0, "reasoning": "What makes this genuinely new"}},
  "impact": {{"score": 0, "reasoning": "Who benefits and how much"}},
  "nearest_papers": ["Actual title from search results 1", "Actual title 2", "Actual title 3"],
  "main_risk": "The single biggest risk to this idea",
  "first_experiment": "The very first thing to build and test — one sentence, concrete."
}}

Scores are integers 0-100. Do not use identical scores across ideas."""

INTERPRET_PROMPT = """A research experiment was run with this task:
{task}

Terminal output (last 50 lines):
{output}

Metrics extracted: {metrics}

Provide a concise 2-3 paragraph analysis:
1. What the results show
2. Whether the approach worked and why
3. Suggested next steps or improvements"""

# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def _score_paper(paper):
    """Heuristic relevance: citation count (60%) + recency (40%)."""
    cite_score = min(paper.citation_count / 200, 1.0) * 0.6
    year_score = (max(0, paper.year - 2018) / 7) * 0.4
    paper.relevance_score = round(min(cite_score + year_score, 1.0), 2)
    return paper


def _paper_dict(paper):
    """Serialize Paper to JSON-safe dict with computed source URLs."""
    d = asdict(paper)
    d["domain"] = paper.domain.value
    d["discovered_at"] = paper.discovered_at.isoformat()
    # Computed source URLs for clickable links in UI
    d["arxiv_url"] = f"https://arxiv.org/abs/{paper.arxiv_id}" if paper.arxiv_id else None
    d["s2_url"] = f"https://www.semanticscholar.org/paper/{paper.semantic_scholar_id}" if paper.semantic_scholar_id else None
    return d


def _parse_json(text: str, fallback):
    """Try to parse JSON from LLM response, falling back to a default value."""
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        start = text.find('[') if isinstance(fallback, list) else text.find('{')
        end = (text.rfind(']') + 1) if isinstance(fallback, list) else (text.rfind('}') + 1)
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end])
            except json.JSONDecodeError:
                pass
    return fallback


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------

@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    await websocket.send_json({"type": "ready"})
    try:
        while True:
            msg = await websocket.receive_json()
            action = msg.get("action")
            if action == "find":
                await _handle_find(websocket, msg.get("query", ""))
            elif action == "analyze":
                await _handle_analyze(websocket, msg.get("filepath", ""))
            elif action == "code":
                await _handle_code(websocket, msg.get("task", ""))
            elif action == "scout":
                await _handle_scout(
                    websocket,
                    msg.get("domain", ""),
                    msg.get("topics", []),
                )
            elif action == "cite":
                await _handle_cite(websocket, msg.get("paper_ids", []))
            elif action == "plan":
                await _handle_plan(websocket, msg.get("scout_id", ""), msg.get("idea_index", 0))
            else:
                await websocket.send_json({"type": "error", "data": f"Unknown action: {action}"})
    except WebSocketDisconnect:
        pass


# ---------------------------------------------------------------------------
# Handler: find (paper search)
# ---------------------------------------------------------------------------

async def _handle_find(ws: WebSocket, query: str):
    """Search S2 + arXiv in parallel, stream each paper as it arrives."""
    if not query.strip():
        await ws.send_json({"type": "error", "data": "Query cannot be empty"})
        await ws.send_json({"type": "done", "data": None})
        return

    await ws.send_json({"type": "status", "data": f"Searching for: {query}"})
    found_papers = []
    seen_ids: set[str] = set()

    async def search_source(name: str, adapter):
        try:
            await ws.send_json({"type": "status", "data": f"Querying {name}..."})
            papers = await adapter.search(query, max_results=30, year_from=2019)
            count = 0
            for p in papers:
                uid = p.unique_id()
                if uid not in seen_ids:
                    seen_ids.add(uid)
                    _score_paper(p)
                    found_papers.append(p)
                    await ws.send_json({"type": "paper", "data": _paper_dict(p)})
                    count += 1
            await ws.send_json({"type": "progress", "data": {"found": count, "source": name}})
        except Exception as e:
            await ws.send_json({"type": "error", "data": f"{name} failed: {e}"})

    await asyncio.gather(
        search_source("Semantic Scholar", SemanticScholarAdapter()),
        search_source("arXiv", ArxivAdapter()),
    )

    if found_papers:
        conn = init_db(DB_PATH)
        try:
            upsert_papers(conn, found_papers)
        finally:
            conn.close()

    event_id = str(uuid.uuid4())[:8]
    result_data = {
        "id": event_id,
        "query": query,
        "timestamp": datetime.now().isoformat(),
        "paper_count": len(found_papers),
        "papers": [_paper_dict(p) for p in found_papers],
    }
    result_path = save_result("searches", event_id, result_data)
    try:
        append_event({
            "id": event_id, "type": "search", "query": query,
            "timestamp": result_data["timestamp"],
            "paper_count": len(found_papers),
            "result_file": str(result_path),
        })
    except Exception:
        pass

    await ws.send_json({"type": "done", "data": {"total": len(found_papers)}})


# ---------------------------------------------------------------------------
# Handler: analyze (PDF analysis)
# ---------------------------------------------------------------------------

async def _handle_analyze(ws: WebSocket, filepath: str):
    """Extract text from PDF, run 9-field AI analysis, stream fields."""
    if not filepath:
        await ws.send_json({"type": "error", "data": "No filepath provided"})
        await ws.send_json({"type": "done", "data": None})
        return

    await ws.send_json({"type": "status", "data": "Extracting text from PDF..."})
    try:
        result = await analyze_pdf(filepath, ws)
        stem = Path(filepath).stem
        result["timestamp"] = datetime.now().isoformat()
        result["filename"] = Path(filepath).name
        save_result("analyses", stem, result)
        await ws.send_json({"type": "result", "data": result})
    except Exception as e:
        await ws.send_json({"type": "error", "data": str(e)})
    await ws.send_json({"type": "done", "data": None})


# ---------------------------------------------------------------------------
# Handler: code (experiment runner)
# ---------------------------------------------------------------------------

async def _handle_code(ws: WebSocket, task: str):
    """Generate Python code for a task, execute it, stream output line by line."""
    if not task.strip():
        await ws.send_json({"type": "error", "data": "Task cannot be empty"})
        await ws.send_json({"type": "done", "data": None})
        return

    # --- Stage 1: Generate code ---
    await ws.send_json({"type": "status", "data": "Generating Python code..."})
    try:
        code, backend = await chat(
            "runner",
            CODE_GEN_PROMPT.format(task=task),
            system="You are a Python expert. Return only valid Python code, no markdown.",
        )
        await ws.send_json({"type": "model", "data": backend})
    except Exception as e:
        await ws.send_json({"type": "error", "data": f"Code generation failed: {e}"})
        await ws.send_json({"type": "done", "data": None})
        return

    # Strip any accidental markdown fences
    code = re.sub(r'^```python\s*', '', code.strip())
    code = re.sub(r'^```\s*', '', code.strip())
    code = re.sub(r'\s*```$', '', code.strip())
    await ws.send_json({"type": "code", "data": code})

    # --- Stage 2: Execute code ---
    await ws.send_json({"type": "status", "data": "Executing..."})
    output_lines: list[str] = []
    metrics: dict[str, float] = {}
    success = False

    with tempfile.NamedTemporaryFile(suffix=".py", mode="w", delete=False, dir=tempfile.gettempdir()) as f:
        f.write(code)
        tmp_path = f.name

    try:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, tmp_path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            cwd=tempfile.gettempdir(),
        )

        async def read_output():
            while True:
                try:
                    raw = await asyncio.wait_for(proc.stdout.readline(), timeout=10.0)
                except asyncio.TimeoutError:
                    continue
                if not raw:
                    break
                line = raw.decode(errors="replace").rstrip()
                output_lines.append(line)
                await ws.send_json({"type": "token", "data": line})
                # Parse "key: value" or "key = value" metric lines
                m = re.match(r'^([A-Za-z][A-Za-z0-9_ ]*?)\s*[:=]\s*([0-9]+\.?[0-9]*)$', line)
                if m:
                    metrics[m.group(1).strip()] = float(m.group(2))

        try:
            await asyncio.wait_for(read_output(), timeout=60.0)
            await proc.wait()
            success = (proc.returncode == 0)
        except asyncio.TimeoutError:
            proc.kill()
            await ws.send_json({"type": "token", "data": "[Execution timeout: 60s exceeded]"})
    except Exception as e:
        await ws.send_json({"type": "token", "data": f"[Execution error: {e}]"})
    finally:
        Path(tmp_path).unlink(missing_ok=True)

    # --- Stage 3: AI interpretation ---
    await ws.send_json({"type": "status", "data": "Interpreting results..."})
    try:
        output_excerpt = "\n".join(output_lines[-50:])
        notes, _ = await chat(
            "analyst",
            INTERPRET_PROMPT.format(
                task=task,
                output=output_excerpt,
                metrics=json.dumps(metrics),
            ),
            system="You are a research analyst. Be concise and insightful.",
        )
    except Exception as e:
        notes = f"Could not generate AI notes: {e}"

    # --- Stage 4: Persist to journal ---
    event = {
        "id": str(uuid.uuid4())[:8],
        "type": "experiment",
        "task": task[:120],
        "timestamp": datetime.now().isoformat(),
        "success": success,
        "metrics": metrics,
        "notes": notes,
    }
    full_result = {
        "id": event["id"], "task": task, "timestamp": event["timestamp"],
        "code": code, "output": output_lines,
        "metrics": metrics, "notes": notes, "success": success,
    }
    result_path = save_result("experiments", event["id"], full_result)
    event["result_file"] = str(result_path)
    try:
        append_event(event)
    except Exception:
        pass

    await ws.send_json({"type": "result", "data": {
        "code": code,
        "metrics": metrics,
        "notes": notes,
        "success": success,
    }})
    await ws.send_json({"type": "done", "data": None})


# ---------------------------------------------------------------------------
# Handler: scout (discovery / gap matrix)
# ---------------------------------------------------------------------------

async def _handle_scout(ws: WebSocket, domain: str, topics: list[str]):
    """
    7-stage discovery pipeline — PhD-level research gap finder.

    S1: Query expansion → 12 typed queries via LLM
    S2: Paper collection → all 12 queries × S2 + arXiv, parallel
    S3: Taxonomy → data-driven from real papers (LLM)
    S4: Classification → batch LLM, 10 papers per call
    S5: Gap matrix → math only
    S6: Trend detection → year-based math
    S7: Idea generation → one LLM call per gap (max 5)
    """
    if not domain.strip():
        await ws.send_json({"type": "error", "data": "Domain cannot be empty"})
        await ws.send_json({"type": "done", "data": None})
        return

    # Helper: emit a structured log line for the terminal log panel
    async def _log(level: str, msg: str):
        """level: 'success' | 'info' | 'warn' | 'error' | 'debug'"""
        await ws.send_json({"type": "log", "data": {"level": level, "message": msg}})

    # --- Query validation pre-check ---
    try:
        val_text, _ = await chat(
            "scout",
            QUERY_VALIDATE_PROMPT.format(domain=domain),
            system="Return only valid JSON.",
            max_tokens=200,
        )
        val = _parse_json(val_text, {"valid": True, "suggestion": ""})
        if isinstance(val, dict) and not val.get("valid", True):
            suggestion = val.get("suggestion", "")
            await ws.send_json({"type": "validation_error", "data": {
                "message": f'"{domain}" doesn\'t look like a valid research domain.',
                "suggestion": suggestion,
            }})
            await ws.send_json({"type": "done", "data": None})
            return
    except Exception:
        pass  # Validation failure is non-fatal — proceed anyway

    topics_str = ", ".join(topics) if topics else "general"

    async def _send_stage(step: int, label: str):
        await ws.send_json({"type": "stage", "data": {"step": step, "label": label}})

    # -------------------------------------------------------------------------
    # Stage 1 — Query expansion (12 queries with typed structure)
    # -------------------------------------------------------------------------
    await _send_stage(1, "Query Expansion")
    await ws.send_json({"type": "status", "data": "Expanding search queries..."})

    queries: list[str] = []
    try:
        queries_text, _ = await chat(
            "scout",
            QUERY_EXPANSION_PROMPT.format(domain=domain, topics_str=topics_str),
            system="You are a research search expert. Return only valid JSON.",
            max_tokens=500,
        )
        queries = _parse_json(queries_text, [])
        if not isinstance(queries, list) or len(queries) < 4:
            # Retry once with explicit instruction
            retry_text, _ = await chat(
                "scout",
                "Your previous response was not valid JSON. Return ONLY the JSON array, nothing else.\n\n"
                + QUERY_EXPANSION_PROMPT.format(domain=domain, topics_str=topics_str),
                system="Return only valid JSON.",
                max_tokens=500,
            )
            queries = _parse_json(retry_text, [domain])
    except Exception as e:
        queries = [domain] + topics[:3]
        await ws.send_json({"type": "error", "data": f"Query expansion failed: {e}"})

    queries = [q for q in queries if isinstance(q, str)][:12]
    if not queries:
        queries = [domain]
    await ws.send_json({"type": "queries", "data": queries})
    await _log("info", f"[Stage 1] Expanded to {len(queries)} queries")

    # -------------------------------------------------------------------------
    # Stage 2 — Paper collection (ALL 12 queries × 2 sources, target 100-200)
    # -------------------------------------------------------------------------
    await _send_stage(2, "Collecting Papers")
    await ws.send_json({"type": "status", "data": "Searching papers across all queries..."})
    all_papers: list = []
    seen_ids: set[str] = set()
    raw_counter = [0]  # total papers seen before dedup (includes duplicates)

    async def search_query(q: str, adapter, source_name: str):
        await _log("info", f"[Stage 2] Querying {source_name}: {q[:50]}")
        try:
            papers = await adapter.search(q, max_results=20, year_from=2019)
            added = 0
            for p in papers:
                uid = p.unique_id()
                raw_counter[0] += 1
                if uid not in seen_ids:
                    seen_ids.add(uid)
                    _score_paper(p)
                    all_papers.append(p)
                    await ws.send_json({"type": "paper_found", "data": _paper_dict(p)})
                    await ws.send_json({"type": "pipeline_counter", "data": {
                        "raw": raw_counter[0],
                        "unique": len(all_papers),
                        "classified": 0,
                    }})
                    added += 1
            await ws.send_json({"type": "progress", "data": {
                "found": added, "source": source_name, "query": q,
            }})
            await _log("success", f"[Stage 2] {source_name}: +{added} unique (total: {len(all_papers)})")
        except Exception as e:
            await ws.send_json({"type": "error", "data": f"Search failed ({source_name}/{q[:30]}): {e}"})

    # Search ALL 12 queries × 2 sources in parallel
    search_tasks = []
    for q in queries:
        search_tasks.append(search_query(q, SemanticScholarAdapter(), "Semantic Scholar"))
        search_tasks.append(search_query(q, ArxivAdapter(), "arXiv"))
    await asyncio.gather(*search_tasks)

    await ws.send_json({"type": "status", "data": f"Found {len(all_papers)} unique papers"})

    if not all_papers:
        await ws.send_json({"type": "done", "data": {"total": 0}})
        return

    # -------------------------------------------------------------------------
    # Stage 3 — Taxonomy (TEMPORARY placeholder — Task 5 will replace this)
    # -------------------------------------------------------------------------
    await _send_stage(3, "Building Taxonomy")
    await ws.send_json({"type": "status", "data": "Generating domain taxonomy from papers..."})
    methods_list: list[str] = []
    problems_list: list[str] = []
    try:
        taxonomy_text, _ = await chat(
            "scout",
            TAXONOMY_PROMPT.format(
                n=len(all_papers),
                domain=domain,
                papers_text="\n".join(f"- {p.title}: {p.abstract[:150]}" for p in all_papers[:80]),
            ),
            system="You are a research taxonomy expert. Return only valid JSON.",
            max_tokens=800,
        )
        taxonomy = _parse_json(taxonomy_text, {"methods": [], "problems": []})
        if not isinstance(taxonomy, dict) or not taxonomy.get("methods"):
            retry_text, _ = await chat(
                "scout",
                "Your previous response was not valid JSON. Return ONLY the JSON object, nothing else.\n\n"
                + TAXONOMY_PROMPT.format(
                    n=len(all_papers), domain=domain,
                    papers_text="\n".join(f"- {p.title}: {p.abstract[:150]}" for p in all_papers[:80]),
                ),
                system="Return only valid JSON.",
                max_tokens=800,
            )
            taxonomy = _parse_json(retry_text, {"methods": [], "problems": []})
        methods_list = taxonomy.get("methods", [])[:8]
        problems_list = taxonomy.get("problems", [])[:8]
    except Exception as e:
        methods_list = ["deep learning approach", "statistical detection", "rule-based analysis"]
        problems_list = ["evasion attacks", "false positive reduction", "dataset imbalance"]
        await ws.send_json({"type": "error", "data": f"Taxonomy generation failed: {e}"})

    await ws.send_json({"type": "taxonomy", "data": {"methods": methods_list, "problems": problems_list}})

    # Send empty grid so frontend can start rendering immediately
    await ws.send_json({"type": "matrix_init", "data": {
        "methods": methods_list,
        "problems": problems_list,
    }})
    await _log("success", f"[Stage 3] Taxonomy: {len(methods_list)} methods × {len(problems_list)} problems")

    # Initialize matrix here so Stage 4 builds it incrementally
    live_matrix = GapMatrix()
    live_matrix.methods = set(methods_list)
    live_matrix.problems = set(problems_list)

    # -------------------------------------------------------------------------
    # Stage 4 — Classification (batched, 10 per call, with retry)
    # -------------------------------------------------------------------------
    await _send_stage(4, "Classifying Papers")
    await ws.send_json({"type": "status", "data": "Classifying papers into taxonomy..."})
    methods_str = ", ".join(f'"{m}"' for m in methods_list)
    problems_str = ", ".join(f'"{p}"' for p in problems_list)
    batch_size = 10
    total_classified = 0

    for batch_start in range(0, len(all_papers), batch_size):
        batch = all_papers[batch_start:batch_start + batch_size]
        papers_for_prompt = [
            {"id": i, "title": p.title, "abstract": p.abstract[:300]}
            for i, p in enumerate(batch)
        ]
        classify_prompt = BATCH_CLASSIFY_PROMPT.format(
            methods_str=methods_str,
            problems_str=problems_str,
            papers_json=json.dumps(papers_for_prompt, indent=2),
        )
        try:
            classify_text, _ = await chat(
                "scout", classify_prompt,
                system="You are a research classifier. Return only valid JSON arrays.",
                max_tokens=600,
            )
            classifications = _parse_json(classify_text, [])
            if not isinstance(classifications, list):
                retry_text, _ = await chat(
                    "scout",
                    "Your previous response was not valid JSON. Return ONLY the JSON array, nothing else.\n\n" + classify_prompt,
                    system="Return only valid JSON.",
                    max_tokens=600,
                )
                classifications = _parse_json(retry_text, [])
            if isinstance(classifications, list):
                for item in classifications:
                    idx = int(item.get("id", -1))
                    if 0 <= idx < len(batch):
                        paper = batch[idx]
                        method = str(item.get("method", "")).strip()
                        problem = str(item.get("problem", "")).strip()
                        
                        method_match = next((m for m in methods_list if m.lower() == method.lower()), None)
                        problem_match = next((p for p in problems_list if p.lower() == problem.lower()), None)
                        
                        method_valid = method_match is not None
                        problem_valid = problem_match is not None

                        if method_valid:
                            paper.methods = [method_match]
                        if problem_valid:
                            paper.problems = [problem_match]
                        # Build matrix incrementally — emit matrix_update per classified cell
                        if paper.methods and paper.problems:
                            live_matrix.add_paper(paper)
                            cell_count = live_matrix.to_2d_summary().get(
                                (paper.methods[0], paper.problems[0]), 0
                            )
                            await ws.send_json({"type": "matrix_update", "data": {
                                "method": paper.methods[0],
                                "problem": paper.problems[0],
                                "count": cell_count,
                            }})
                        # Emit classified message for live classification stream
                        await ws.send_json({"type": "classified", "data": {
                            "title": paper.title,
                            "method": method if method_valid else None,
                            "problem": problem if problem_valid else None,
                            "straggler": not method_valid or not problem_valid,
                        }})
        except Exception as e:
            await ws.send_json({"type": "error", "data": f"Classification batch failed: {e}"})

        total_classified += len(batch)
        await ws.send_json({"type": "classification_progress", "data": {
            "done": total_classified, "total": len(all_papers),
        }})
        classified_so_far = sum(1 for p in all_papers[:batch_start + len(batch)] if p.methods and p.problems)
        await ws.send_json({"type": "pipeline_counter", "data": {
            "raw": raw_counter[0],
            "unique": len(all_papers),
            "classified": classified_so_far,
        }})
        await _log("info", f"[Stage 4] Classified {total_classified}/{len(all_papers)} papers")

    # --- Straggler re-classification: papers that got no method/problem ---
    stragglers = [p for p in all_papers if not p.methods or not p.problems]
    if stragglers:
        await ws.send_json({"type": "status", "data": f"Re-classifying {len(stragglers)} stragglers..."})
        for paper in stragglers:
            try:
                reclass_text, _ = await chat(
                    "scout",
                    RECLASSIFY_PROMPT.format(
                        methods_str=methods_str,
                        problems_str=problems_str,
                        title=paper.title,
                        abstract=paper.abstract[:300],
                    ),
                    system="You are a research classifier. Return only valid JSON.",
                    max_tokens=200,
                )
                reclass = _parse_json(reclass_text, {})
                if isinstance(reclass, dict):
                    m = str(reclass.get("method", "")).strip()
                    prob = str(reclass.get("problem", "")).strip()
                    
                    method_match = next((mx for mx in methods_list if mx.lower() == m.lower()), None)
                    problem_match = next((px for px in problems_list if px.lower() == prob.lower()), None)

                    if method_match:
                        paper.methods = [method_match]
                    if problem_match:
                        paper.problems = [problem_match]
            except Exception:
                pass

    # -------------------------------------------------------------------------
    # Stage 5 — Gap matrix (math only)
    # -------------------------------------------------------------------------
    await _send_stage(5, "Gap Matrix")
    await ws.send_json({"type": "status", "data": "Building gap matrix..."})

    # Use matrix built incrementally during Stage 4 (cells already filled in real-time)
    summary_2d = live_matrix.to_2d_summary()
    all_methods = sorted(live_matrix.methods)
    all_problems = sorted(live_matrix.problems)
    matrix = live_matrix  # keep variable name for downstream code

    cells = []
    for method in all_methods:
        for problem in all_problems:
            count = summary_2d.get((method, problem), 0)
            cells.append({"method": method, "problem": problem, "count": count})

    await ws.send_json({"type": "matrix", "data": {
        "methods": all_methods,
        "problems": all_problems,
        "cells": cells,
    }})
    await _log("success", f"[Stage 5] Gap matrix: {len(all_methods)}×{len(all_problems)}, {sum(1 for c in cells if c['count']==0)} gaps found")

    # -------------------------------------------------------------------------
    # Stage 6 — Trend detection (year-based math)
    # -------------------------------------------------------------------------
    await _send_stage(6, "Trend Detection")
    await ws.send_json({"type": "status", "data": "Detecting trends..."})
    trends = detect_trends(all_papers)

    # Build method → sample papers index for trend badge links
    method_papers: dict[str, list[dict]] = {}
    for p in all_papers:
        for m in p.methods:
            method_papers.setdefault(m, [])
            if len(method_papers[m]) < 3:
                method_papers[m].append({
                    "title": p.title,
                    "arxiv_url": f"https://arxiv.org/abs/{p.arxiv_id}" if p.arxiv_id else None,
                    "s2_url": f"https://www.semanticscholar.org/paper/{p.semantic_scholar_id}" if p.semantic_scholar_id else None,
                })

    trend_data = [
        {
            "topic": t["topic"],
            "status": t["status"],
            "acceleration": t["acceleration"],
            "total_papers": t["total_papers"],
            "avg_citations": t["avg_citations"],
            "sample_papers": method_papers.get(t["topic"].replace("method:", ""), []),
        }
        for t in trends[:15]
    ]
    await ws.send_json({"type": "trends", "data": trend_data})
    await _log("success", f"[Stage 6] {len(trend_data)} trends detected")

    # -------------------------------------------------------------------------
    # Stage 7 — Per-gap idea generation (one LLM call per gap, max 5)
    # -------------------------------------------------------------------------
    await _send_stage(7, "Generating Ideas")
    await ws.send_json({"type": "status", "data": "Scoring gaps and generating ideas..."})

    gaps = matrix.find_gaps(min_adjacent_occupied=1)
    scored_gaps = score_gaps(gaps, all_papers, matrix)[:5]

    # Build cell → paper titles index for adjacent paper lookup
    cell_titles: dict[tuple[str, str], list[str]] = {}
    for paper in all_papers:
        for m in paper.methods:
            for prob in paper.problems:
                key = (m, prob)
                cell_titles.setdefault(key, [])
                if paper.title not in cell_titles[key]:
                    cell_titles[key].append(paper.title)

    ideas_raw: list[dict] = []

    for i, gap in enumerate(scored_gaps):
        # Find adjacent paper titles: same method OR same problem, different cell
        adjacent: list[str] = []
        for (m, prob), titles in cell_titles.items():
            if (m == gap.method or prob == gap.problem) and not (m == gap.method and prob == gap.problem):
                adjacent.extend(titles[:2])
        adjacent = list(dict.fromkeys(adjacent))[:5]
        adjacent_str = "\n".join(f"- {t}" for t in adjacent) if adjacent else "- (no adjacent papers found)"

        idea_prompt_text = IDEA_PROMPT.format(
            method=gap.method,
            problem=gap.problem,
            adjacent_papers=adjacent_str,
        )
        try:
            idea_text, _ = await chat(
                "scout", idea_prompt_text,
                system="You are a PhD advisor generating research ideas. Return only valid JSON.",
                max_tokens=1500,
            )
            idea_data = _parse_json(idea_text, {})
            if not isinstance(idea_data, dict) or "title" not in idea_data:
                retry_text, _ = await chat(
                    "scout",
                    "Your previous response was not valid JSON. Return ONLY the JSON object, nothing else.\n\n" + idea_prompt_text,
                    system="Return only valid JSON.",
                    max_tokens=1500,
                )
                idea_data = _parse_json(retry_text, {})

            if isinstance(idea_data, dict) and idea_data:
                nov = idea_data.get("novelty", {})
                feas = idea_data.get("feasibility", {})
                imp = idea_data.get("impact", {})
                nov_score = (nov.get("score", 0) / 100) if isinstance(nov, dict) else 0
                feas_score = (feas.get("score", 0) / 100) if isinstance(feas, dict) else 0
                imp_score = (imp.get("score", 0) / 100) if isinstance(imp, dict) else 0
                composite = round(0.4 * nov_score + 0.35 * imp_score + 0.25 * feas_score, 3)

                idea_data["rank"] = i + 1
                idea_data["method"] = gap.method
                idea_data["problem"] = gap.problem
                idea_data["composite"] = composite
                ideas_raw.append(idea_data)
                await ws.send_json({"type": "idea", "data": idea_data})
        except Exception as e:
            await ws.send_json({"type": "error", "data": f"Idea generation failed for gap {i+1}: {e}"})

    # Sort by composite score, re-rank
    ideas_raw.sort(key=lambda x: x.get("composite", 0), reverse=True)
    for rank, idea in enumerate(ideas_raw, 1):
        idea["rank"] = rank
    await _log("success", f"[Stage 7] Generated {len(ideas_raw)} ideas")

    # --- Persist scout event ---
    event_id = str(uuid.uuid4())[:8]
    scout_result = {
        "id": event_id, "domain": domain, "topics": topics,
        "timestamp": datetime.now().isoformat(),
        "queries": queries,
        "taxonomy": {"methods": methods_list, "problems": problems_list},
        "papers": [_paper_dict(p) for p in all_papers],
        "matrix": {"methods": all_methods, "problems": all_problems, "cells": cells},
        "trends": trend_data,
        "ideas": ideas_raw,
        "paper_count": len(all_papers),
        "gap_count": len(scored_gaps),
    }
    result_path = save_result("scouts", event_id, scout_result)
    try:
        append_event({
            "id": event_id, "type": "scout", "domain": domain, "topics": topics,
            "timestamp": scout_result["timestamp"],
            "paper_count": len(all_papers), "gap_count": len(scored_gaps),
            "idea_count": len(ideas_raw),
            "result_file": str(result_path),
        })
    except Exception:
        pass

    await ws.send_json({"type": "done", "data": {
        "total_papers": len(all_papers),
        "gaps_found": len(scored_gaps),
    }})


# ---------------------------------------------------------------------------
# Handler: plan (Experiment Architect)
# ---------------------------------------------------------------------------

PLAN_SECTION_ORDER = [
    "research_questions", "hypotheses", "experiment_designs",
    "methodology", "datasets", "threats", "timeline", "reading_list",
]

PLAN_PROMPT = """You are a research planning expert for a dissertation-level project.

Domain: {domain}
Research Gap: {method} applied to {problem}
Idea Title: {title}
Abstract: {abstract_sketch}
Why it matters: {why}
Main pitfall: {pitfall}

Top papers in this research area (for reading list):
{papers_list}

Gap matrix context (top scored gaps):
{gaps_summary}

Generate a comprehensive research plan as ONLY a JSON object with EXACTLY these 8 keys:
{{
  "research_questions": ["RQ1: ...", "RQ2: ...", "RQ3: ..."],
  "hypotheses": [{{"rq_index": 0, "hypothesis": "If X then Y, because Z"}}],
  "experiment_designs": [{{
    "rq_index": 0, "what_to_build": "...", "data": "...",
    "metrics": "...", "baseline": "...", "tools": "...", "time_estimate": "..."
  }}],
  "methodology": {{"approach": "empirical evaluation|case study|design science|comparative study", "reason": "..."}},
  "datasets": [{{"name": "...", "description": "...", "url": "..."}}],
  "threats": ["...", "..."],
  "timeline": [{{"period": "Week 1-2", "task": "..."}}],
  "reading_list": [{{"title": "exact title from paper list above", "reason": "..."}}]
}}

Return ONLY the JSON object, no markdown."""


async def _handle_plan(ws: WebSocket, scout_id: str, idea_index: int):
    """Generate an 8-section research plan for a scout idea."""
    scout = load_result("scouts", scout_id)
    if not scout:
        await ws.send_json({"type": "error", "data": f"Scout '{scout_id}' not found"})
        await ws.send_json({"type": "done", "data": None})
        return

    ideas = scout.get("ideas", [])
    if not ideas or idea_index >= len(ideas):
        await ws.send_json({"type": "error", "data": "Invalid idea index"})
        await ws.send_json({"type": "done", "data": None})
        return

    idea = ideas[idea_index]
    top_papers = sorted(scout["papers"], key=lambda p: p.get("relevance_score", 0), reverse=True)[:20]
    papers_list = "\n".join(
        f"- {p['title']} ({p.get('year', '')}) — {p.get('abstract', '')[:150]}"
        for p in top_papers
    )
    gaps_summary = json.dumps(
        [{"method": g.get("method"), "problem": g.get("problem")} for g in ideas[:5]],
        indent=2,
    )

    await ws.send_json({"type": "status", "data": "Generating research plan..."})
    try:
        plan_text, backend = await chat(
            "architect",
            PLAN_PROMPT.format(
                domain=scout["domain"],
                method=idea.get("method", ""),
                problem=idea.get("problem", ""),
                title=idea.get("title", ""),
                abstract_sketch=idea.get("abstract_sketch", ""),
                why=idea.get("why", ""),
                pitfall=idea.get("pitfall", ""),
                papers_list=papers_list,
                gaps_summary=gaps_summary,
            ),
            system="You are a research planning expert. Return only valid JSON.",
        )
        await ws.send_json({"type": "model", "data": backend})
    except Exception as e:
        await ws.send_json({"type": "error", "data": f"Plan generation failed: {e}"})
        await ws.send_json({"type": "done", "data": None})
        return

    plan_data = _parse_json(plan_text, {})
    for section_key in PLAN_SECTION_ORDER:
        content = plan_data.get(section_key)
        if content is not None:
            await ws.send_json({"type": "plan_section", "data": {"section": section_key, "content": content}})

    result_id = f"{scout_id}_idea{idea_index}"
    full_plan = {
        "id": result_id, "scout_id": scout_id, "idea_index": idea_index,
        "idea_title": idea.get("title", ""),
        "timestamp": datetime.now().isoformat(),
        **plan_data,
    }
    save_result("plans", result_id, full_plan)
    await ws.send_json({"type": "result", "data": full_plan})
    await ws.send_json({"type": "done", "data": None})


# ---------------------------------------------------------------------------
# Handler: cite (BibTeX generation)
# ---------------------------------------------------------------------------

async def _handle_cite(ws: WebSocket, paper_ids: list[str]):
    """Generate BibTeX for selected papers and stream back the combined result."""
    await ws.send_json({"type": "status", "data": "Loading papers from database..."})

    conn = init_db(DB_PATH)
    try:
        papers = get_all_papers(conn)
    finally:
        conn.close()

    if paper_ids:
        requested = set(paper_ids)
        papers = [p for p in papers if p.unique_id() in requested or p.bibtex_key in requested]

    if not papers:
        await ws.send_json({"type": "error", "data": "No matching papers found"})
        await ws.send_json({"type": "done", "data": None})
        return

    await ws.send_json({"type": "status", "data": f"Generating BibTeX for {len(papers)} papers..."})
    entries = []
    for paper in papers:
        try:
            bibtex = generate_bibtex(paper)
            entries.append(bibtex)
            await ws.send_json({"type": "bibtex_entry", "data": bibtex})
        except Exception as e:
            await ws.send_json({"type": "error", "data": f"Failed for '{paper.title[:40]}': {e}"})

    combined = "\n\n".join(entries)

    # Auto-save to output/references.bib
    output_dir = DATA_DIR / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "references.bib").write_text(combined)

    await ws.send_json({"type": "result", "data": {"bibtex": combined, "count": len(entries)}})
    await ws.send_json({"type": "done", "data": None})
