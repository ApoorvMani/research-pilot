# Scout Live Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Apply 3 backend improvements (max_tokens, prompt fixes, paper URLs + query validation + new WS message types) and 4 frontend improvements (pipeline counter, live papers list, live classification stream, live log panel + taxonomy animation + live gap matrix) to make the scout feel like a live research session.

**Architecture:** Backend emits granular WS messages (paper_found, classified, matrix_update, log, pipeline_counter) as the pipeline runs. Frontend renders each incrementally in real-time — papers list grows as papers arrive, matrix cells appear as papers are classified, log streams in terminal-style.

**Tech Stack:** Python asyncio + FastAPI WebSocket (backend), React 18 + TypeScript (frontend), inline CSS-in-JS styling

---

## File Map

**Modified:**
- `research-pilot-gui/backend/tools/model_client.py` — change default max_tokens 4096→2048
- `research-pilot-gui/backend/api/ws.py` — prompts, handlers, new message emitters
- `research-pilot-gui/frontend/src/lib/types.ts` — add new WS message types
- `research-pilot-gui/frontend/src/pages/Discovery.tsx` — all live UI features
- `research-pilot-gui/frontend/src/components/StreamingOutput.tsx` — terminal-style log upgrade

---

## Task 1: Backend — max_tokens + prompt fixes

**Files:**
- Modify: `research-pilot-gui/backend/tools/model_client.py`
- Modify: `research-pilot-gui/backend/api/ws.py:56-145`
- Test: `research-pilot-gui/backend/tests/test_ws_prompts.py`

- [ ] **Step 1: Write failing tests**

```python
# research-pilot-gui/backend/tests/test_ws_prompts.py
import pytest
from api.ws import BATCH_CLASSIFY_PROMPT, TAXONOMY_PROMPT, RECLASSIFY_PROMPT

def test_classify_prompt_no_other():
    """Prompt must not allow 'other' as fallback — it caused 40% unclassified papers."""
    assert "other" not in BATCH_CLASSIFY_PROMPT.lower() or "never" in BATCH_CLASSIFY_PROMPT.lower()
    assert "MUST classify" in BATCH_CLASSIFY_PROMPT

def test_taxonomy_prompt_domain_grounding():
    """Taxonomy must be grounded in the specific domain, not generic AI/ML."""
    filled = TAXONOMY_PROMPT.format(domain="malware detection", n=50, papers_text="sample")
    assert "malware detection" in filled
    assert "Do NOT generate generic" in filled

def test_reclassify_prompt_exists():
    """Re-classification prompt must exist for straggler loop."""
    assert "{title}" in RECLASSIFY_PROMPT
    assert "{abstract}" in RECLASSIFY_PROMPT

def test_model_client_default_max_tokens():
    import inspect
    from tools.model_client import chat
    sig = inspect.signature(chat)
    assert sig.parameters["max_tokens"].default == 2048

def test_stage_max_tokens_values():
    """Stage 1=500, Stage 3=800, Stage 7=1500 — in the correct stage blocks."""
    import inspect, api.ws as ws_module
    src = inspect.getsource(ws_module._handle_scout)
    # Slice source by stage comment markers to verify each value is in the right stage
    s1 = src.find("Stage 1")
    s2 = src.find("Stage 2")
    s3 = src.find("Stage 3")
    s4 = src.find("Stage 4")
    s7 = src.find("Stage 7")
    assert "max_tokens=500" in src[s1:s2], "Stage 1 must use max_tokens=500"
    assert "max_tokens=800" in src[s3:s4], "Stage 3 must use max_tokens=800"
    assert "max_tokens=1500" in src[s7:], "Stage 7 must use max_tokens=1500"
```

- [ ] **Step 2: Run tests to verify they fail**

```
cd research-pilot-gui/backend && .venv/bin/pytest tests/test_ws_prompts.py -v
```
Expected: FAIL — `RECLASSIFY_PROMPT` not found, `max_tokens` still 4096

- [ ] **Step 3: Fix model_client.py — change default max_tokens**

In `research-pilot-gui/backend/tools/model_client.py` line ~30, change:
```python
async def chat(agent: str, prompt: str, system: str = "", max_tokens: int = 4096) -> tuple[str, str]:
```
to:
```python
async def chat(agent: str, prompt: str, system: str = "", max_tokens: int = 2048) -> tuple[str, str]:
```

- [ ] **Step 4: Fix BATCH_CLASSIFY_PROMPT in ws.py — remove "other", add MUST**

Replace lines 98-110 in `ws.py`:
```python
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
```

- [ ] **Step 5: Fix TAXONOMY_PROMPT — add domain grounding**

Replace lines 75-96 in `ws.py`:
```python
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
```

- [ ] **Step 6: Add RECLASSIFY_PROMPT after BATCH_CLASSIFY_PROMPT**

```python
RECLASSIFY_PROMPT = """\
This paper was not classified. Assign it to the SINGLE best method and problem from the lists below.
Do not refuse — choose the closest match even if imperfect.

Available methods: {methods_str}
Available problems: {problems_str}

Paper title: {title}
Paper abstract: {abstract}

Return ONLY valid JSON, no markdown:
{{"method": "exact method from list", "problem": "exact problem from list"}}"""
```

- [ ] **Step 7: Fix per-stage max_tokens in _handle_scout**

In `_handle_scout`:
- Stage 1 query expansion (line ~482): `max_tokens=800` → `max_tokens=500`
  - Also update retry call (line ~490) to `max_tokens=500`
- Stage 3 taxonomy (line ~559): `max_tokens=1000` → `max_tokens=800`
  - Also update retry call (line ~568) to `max_tokens=800`
- Stage 4 classification: **already `max_tokens=600` — no change needed**
- Stage 7 idea generation (line ~718): `max_tokens=2000` → `max_tokens=1500`
  - Also update retry call (line ~728) to `max_tokens=1500`

- [ ] **Step 8: Add straggler re-classification loop after Stage 4**

After the classification batch loop (~line 636), before Stage 5, add:

```python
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
                    m = reclass.get("method", "")
                    prob = reclass.get("problem", "")
                    if m and m in methods_list:
                        paper.methods = [m]
                    if prob and prob in problems_list:
                        paper.problems = [prob]
            except Exception:
                pass
```

- [ ] **Step 9: Run tests to verify they pass**

```
cd research-pilot-gui/backend && .venv/bin/pytest tests/test_ws_prompts.py -v
```
Expected: 4/4 PASS

- [ ] **Step 10: Commit**

```bash
cd research-pilot-gui/backend
git add tools/model_client.py api/ws.py tests/test_ws_prompts.py
git commit -m "fix: prompt fixes (no-other classify, domain taxonomy) + max_tokens defaults + straggler reclassify"
```

---

## Task 2: Backend — Paper URLs + query validation + new WS message types

**Files:**
- Modify: `research-pilot-gui/backend/api/ws.py`
- Test: `research-pilot-gui/backend/tests/test_ws_messages.py`

- [ ] **Step 1: Write failing tests**

```python
# research-pilot-gui/backend/tests/test_ws_messages.py
import pytest
from unittest.mock import MagicMock, patch, AsyncMock
from dataclasses import dataclass, field
from datetime import datetime
from research_pilot.models.paper import Domain

def make_paper(arxiv_id="2301.12345", s2_id="abc123"):
    from research_pilot.models.paper import Paper
    return Paper(
        title="Test Paper", authors=["A"], year=2024, abstract="Test",
        arxiv_id=arxiv_id, semantic_scholar_id=s2_id,
        methods=[], problems=[], datasets=[], domain=Domain.CS,
        keywords=[], citation_count=0, influential_citation_count=0,
        citation_velocity=0.0, sources={}, bibtex_key="test2024",
        bibtex_entry="", summary="", relevance_score=0.0,
        classification_source="", classification_confidence=0.0,
        discovered_at=datetime.now(),
    )

def test_paper_dict_has_arxiv_url():
    from api.ws import _paper_dict
    paper = make_paper(arxiv_id="2301.12345")
    d = _paper_dict(paper)
    assert d["arxiv_url"] == "https://arxiv.org/abs/2301.12345"

def test_paper_dict_has_s2_url():
    from api.ws import _paper_dict
    paper = make_paper(s2_id="abc123def456")
    d = _paper_dict(paper)
    assert d["s2_url"] == "https://www.semanticscholar.org/paper/abc123def456"

def test_paper_dict_no_url_when_no_ids():
    from api.ws import _paper_dict
    paper = make_paper(arxiv_id=None, s2_id=None)
    d = _paper_dict(paper)
    assert d["arxiv_url"] is None
    assert d["s2_url"] is None

def test_query_validate_prompt_exists():
    from api.ws import QUERY_VALIDATE_PROMPT
    assert "{domain}" in QUERY_VALIDATE_PROMPT
    assert "valid" in QUERY_VALIDATE_PROMPT.lower()

def test_paper_found_type_used_in_scout():
    """Scout Stage 2 must emit paper_found (not paper) for live list."""
    import inspect, api.ws as ws_module
    src = inspect.getsource(ws_module._handle_scout)
    assert '"paper_found"' in src
    # paper_found should appear, old bare "paper" type should not be in scout handler
    # (it's OK in _handle_find but not in _handle_scout search_query)
    assert '"matrix_init"' in src
    assert '"matrix_update"' in src
    assert '"classified"' in src
    assert '"pipeline_counter"' in src
    assert '"log"' in src

def test_raw_counter_pattern():
    """raw_counter list pattern must be present for correct raw count tracking."""
    import inspect, api.ws as ws_module
    src = inspect.getsource(ws_module._handle_scout)
    assert "raw_counter" in src
    assert "raw_counter[0] += 1" in src
```

- [ ] **Step 2: Run tests to verify they fail**

```
cd research-pilot-gui/backend && .venv/bin/pytest tests/test_ws_messages.py -v
```
Expected: FAIL — arxiv_url/s2_url not in paper dict, QUERY_VALIDATE_PROMPT not found

- [ ] **Step 3: Update _paper_dict to add computed URL fields**

Replace `_paper_dict` in ws.py:
```python
def _paper_dict(paper):
    """Serialize Paper to JSON-safe dict with computed source URLs."""
    d = asdict(paper)
    d["domain"] = paper.domain.value
    d["discovered_at"] = paper.discovered_at.isoformat()
    # Computed source URLs for clickable links in UI
    d["arxiv_url"] = f"https://arxiv.org/abs/{paper.arxiv_id}" if paper.arxiv_id else None
    d["s2_url"] = f"https://www.semanticscholar.org/paper/{paper.semantic_scholar_id}" if paper.semantic_scholar_id else None
    return d
```

- [ ] **Step 4: Add QUERY_VALIDATE_PROMPT before _handle_scout**

Add after the IDEA_PROMPT (line ~145):
```python
QUERY_VALIDATE_PROMPT = """\
Is "{domain}" a valid, specific research domain for an academic literature search?
A valid domain: names a real field, sub-field, or technical problem area.
Invalid: too vague ("technology"), nonsensical, gibberish, or single random words.

Return ONLY valid JSON, no markdown:
{{"valid": true, "suggestion": ""}}
or
{{"valid": false, "suggestion": "Did you mean: <specific suggestion>?"}}"""
```

- [ ] **Step 5: Add query validation at start of _handle_scout, add `log` helper**

At the top of `_handle_scout`, after the empty check, add:

```python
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
```

- [ ] **Step 6: Change Stage 2 `paper` → `paper_found` + emit `pipeline_counter`**

Before the `search_tasks` gather in Stage 2, initialize a raw counter (shared via list for mutation inside async closure):
```python
    raw_counter = [0]  # total papers seen before dedup (includes duplicates)
```

In `search_query` function inside `_handle_scout`, change:
```python
await ws.send_json({"type": "paper", "data": _paper_dict(p)})
added += 1
```
to:
```python
raw_counter[0] += 1
if uid not in seen_ids:
    seen_ids.add(uid)
    _score_paper(p)
    all_papers.append(p)
    await ws.send_json({"type": "paper_found", "data": _paper_dict(p)})
    await ws.send_json({"type": "pipeline_counter", "data": {
        "raw": raw_counter[0],      # total returned by sources (incl. duplicates)
        "unique": len(all_papers),  # unique after dedup
        "classified": 0,
    }})
    added += 1
```

Note: The entire `for p in papers:` loop in `search_query` must be replaced with the above pattern so `raw_counter` is incremented for every paper (including duplicates filtered by `seen_ids`).

Also add log calls:
```python
# At start of search_query:
await _log("info", f"[Stage 2] Querying {source_name}: {q[:50]}")
# After papers found:
await _log("success", f"[Stage 2] {source_name}: +{added} unique (total: {len(all_papers)})")
```

- [ ] **Step 7: After taxonomy (Stage 3), emit `matrix_init` and init live_matrix**

After `await ws.send_json({"type": "taxonomy", ...})` in Stage 3, add:
```python
    # Send empty grid so frontend can start rendering the matrix immediately
    await ws.send_json({"type": "matrix_init", "data": {
        "methods": methods_list,
        "problems": problems_list,
    }})
    await _log("success", f"[Stage 3] Taxonomy: {len(methods_list)} methods × {len(problems_list)} problems")

    # Initialize matrix here so Stage 4 builds it incrementally (cells fill in real-time)
    live_matrix = GapMatrix()
```

- [ ] **Step 8: Emit `classified` + `matrix_update` + `pipeline_counter` in Stage 4**

Stage 4 builds the matrix incrementally. Inside the `if isinstance(classifications, list):` block, replace the existing method/problem assignment:
```python
                    method_valid = method in methods_list
                    problem_valid = problem in problems_list
                    if method_valid:
                        paper.methods = [method]
                    if problem_valid:
                        paper.problems = [problem]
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
```

After each batch completes, update pipeline_counter:
```python
        classified_so_far = sum(1 for p in all_papers[:batch_start+len(batch)] if p.methods and p.problems)
        await ws.send_json({"type": "pipeline_counter", "data": {
            "raw": raw_counter[0],
            "unique": len(all_papers),
            "classified": classified_so_far,
        }})
        await _log("info", f"[Stage 4] Classified {total_classified}/{len(all_papers)} papers")
```

- [ ] **Step 9: Stage 5 reuses live_matrix (no rebuild)**

Replace the Stage 5 GapMatrix construction with:
```python
    # Stage 5 — use matrix already built incrementally during Stage 4
    summary_2d = live_matrix.to_2d_summary()
    all_methods = sorted(live_matrix.methods)
    all_problems = sorted(live_matrix.problems)

    cells = []
    for method in all_methods:
        for problem in all_problems:
            count = summary_2d.get((method, problem), 0)
            cells.append({"method": method, "problem": problem, "count": count})

    matrix = live_matrix  # use for gap finding in Stage 5

    await _log("success", f"[Stage 5] Gap matrix: {len(all_methods)}×{len(all_problems)}, {sum(1 for c in cells if c['count']==0)} gaps found")
```

Remove the old `matrix = GapMatrix()` + `for paper in all_papers: matrix.add_paper(paper)` block.

- [ ] **Step 10: Add log calls at key stages**

```python
# Stage 1:
await _log("info", f"[Stage 1] Expanded to {len(queries)} queries")

# Stage 6 trends:
await _log("success", f"[Stage 6] {len(trend_data)} trends detected")

# Stage 7 ideas:
await _log("success", f"[Stage 7] Generated {len(ideas_raw)} ideas")
```

- [ ] **Step 11: Add `sample_papers` to trend_data for clickable links (Req 5)**

In Stage 6, after `trends = detect_trends(all_papers)`, enrich each trend entry with top-3 papers that match the trend topic:

```python
    # Build method → papers index for trend badge links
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
            # Extract method name from "method:XXX" topic format
            "sample_papers": method_papers.get(t["topic"].replace("method:", ""), []),
        }
        for t in trends[:15]
    ]
```

Update `TrendData` type in `types.ts` to include `sample_papers?: Array<{title: string; arxiv_url?: string | null; s2_url?: string | null}>`.

- [ ] **Step 12: Run tests**

```
cd research-pilot-gui/backend && .venv/bin/pytest tests/test_ws_messages.py -v
```
Expected: all PASS

- [ ] **Step 13: Commit**

```bash
git add api/ws.py tests/test_ws_messages.py
git commit -m "feat: paper URLs, query validation, paper_found/classified/matrix_update/log WS messages + trend paper links"
```

---

## Task 3: Frontend — New types

**Files:**
- Modify: `research-pilot-gui/frontend/src/lib/types.ts`

- [ ] **Step 1: Add new message types to StreamMessage union**

In `types.ts`, replace line 49-53:
```typescript
export interface StreamMessage {
  type: 'ready' | 'status' | 'paper' | 'progress' | 'analysis_field' | 'model' | 'result' | 'error' | 'done' | 'echo'
    | 'code' | 'token' | 'queries' | 'taxonomy' | 'classification_progress' | 'matrix' | 'trends' | 'idea'
    | 'plan_section' | 'bibtex_entry' | 'stage'
    | 'paper_found' | 'classified' | 'matrix_init' | 'matrix_update' | 'log' | 'pipeline_counter' | 'validation_error'
  data: unknown
}
```

- [ ] **Step 2: Add typed interfaces for new messages**

Append before the final closing of types.ts:
```typescript
export interface LogEntry {
  level: 'success' | 'info' | 'warn' | 'error' | 'debug'
  message: string
}

export interface PipelineCounter {
  raw: number
  unique: number
  classified: number
}

export interface ClassifiedEntry {
  title: string
  method: string | null
  problem: string | null
  straggler: boolean
}

export interface MatrixCell {
  method: string
  problem: string
  count: number
}
```

- [ ] **Step 3: Update Paper type to include computed URL fields**

Add to Paper interface:
```typescript
  arxiv_url?: string | null
  s2_url?: string | null
```

- [ ] **Step 4: Verify TypeScript compiles**

```bash
cd research-pilot-gui/frontend && npx tsc --noEmit
```
Expected: 0 errors

- [ ] **Step 5: Commit**

```bash
git add src/lib/types.ts
git commit -m "feat: add paper_found/classified/matrix_update/log/pipeline_counter WS types"
```

---

## Task 4: Frontend — Live papers list + pipeline counter

**Files:**
- Modify: `research-pilot-gui/frontend/src/pages/Discovery.tsx`

- [ ] **Step 1: Add new state variables in Discovery component**

In the Discovery component state section (after line ~646):
```typescript
  // Live pipeline state
  const [livePapers, setLivePapers] = useState<Paper[]>([])
  const [pipelineCounter, setPipelineCounter] = useState<PipelineCounter | null>(null)
  const [paperFilter, setPaperFilter] = useState('')
  const [papersExpanded, setPapersExpanded] = useState(false)
```

Import `Paper`, `PipelineCounter` from types.

- [ ] **Step 2: Handle `paper_found` and `pipeline_counter` in useEffect**

In the messages useEffect (around line 686), add:
```typescript
      if (msg.type === 'paper_found') {
        setLivePapers(prev => [msg.data as Paper, ...prev])
      }
      if (msg.type === 'pipeline_counter') {
        setPipelineCounter(msg.data as PipelineCounter)
      }
      if (msg.type === 'validation_error') {
        const { message, suggestion } = msg.data as { message: string; suggestion: string }
        toast(suggestion ? `${message} ${suggestion}` : message, 'error')
      }
```

Also reset in `handleScout`:
```typescript
    setLivePapers([])
    setPipelineCounter(null)
    setPaperFilter('')
    setPapersExpanded(false)
```

- [ ] **Step 3: Add PipelineCounter component**

Add before the main Discovery component:
```typescript
function PipelineCounterBar({ counter }: { counter: PipelineCounter }) {
  const { raw, unique, classified } = counter
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 8, fontSize: 12,
      padding: '8px 14px', border: '1px solid var(--border)',
      borderRadius: 6, background: 'var(--surface)', flexWrap: 'wrap',
    }}>
      <span style={{ color: 'var(--text-muted)' }}>{raw.toLocaleString()} raw</span>
      <span style={{ color: 'var(--text-muted)' }}>→</span>
      <span style={{ color: '#22c55e', fontWeight: 600 }}>{unique.toLocaleString()} unique after dedup</span>
      <span style={{ color: 'var(--text-muted)' }}>→</span>
      <span style={{ color: 'var(--accent)', fontWeight: 600 }}>{classified.toLocaleString()} classified</span>
      {unique > 0 && (
        <div style={{ flex: 1, minWidth: 100, height: 4, background: 'var(--border)', borderRadius: 2 }}>
          <div style={{
            height: '100%', borderRadius: 2, background: 'var(--accent)',
            width: `${Math.round((classified / unique) * 100)}%`,
            transition: 'width 0.3s',
          }} />
        </div>
      )}
    </div>
  )
}
```

- [ ] **Step 4: Add LivePapersList component**

```typescript
function LivePapersList({ papers, filter, onFilterChange, expanded, onToggle }: {
  papers: Paper[]
  filter: string
  onFilterChange: (v: string) => void
  expanded: boolean
  onToggle: () => void
}) {
  const filtered = filter
    ? papers.filter(p => p.title.toLowerCase().includes(filter.toLowerCase()))
    : papers

  return (
    <div style={{ border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden' }}>
      <button
        onClick={onToggle}
        style={{
          width: '100%', padding: '8px 14px', background: 'var(--surface)', border: 'none',
          cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          color: 'var(--text)', fontSize: 12, fontWeight: 600,
        }}
      >
        <span>Papers Found ({papers.length})</span>
        <span>{expanded ? '▲' : '▼'}</span>
      </button>
      {expanded && (
        <div style={{ background: 'var(--surface)' }}>
          <input
            value={filter}
            onChange={e => onFilterChange(e.target.value)}
            placeholder="Filter papers..."
            style={{
              width: '100%', padding: '6px 14px', background: 'var(--bg)',
              border: 'none', borderTop: '1px solid var(--border)',
              borderBottom: '1px solid var(--border)',
              color: 'var(--text)', fontSize: 12, outline: 'none', boxSizing: 'border-box',
            }}
          />
          <div style={{ maxHeight: 300, overflowY: 'auto' }}>
            {filtered.slice(0, 200).map((p, i) => (
              <div key={i} style={{
                padding: '6px 14px', borderBottom: '1px solid var(--border)',
                display: 'flex', flexDirection: 'column', gap: 3,
              }}>
                <div style={{ fontSize: 12, color: 'var(--text)', fontWeight: 500 }}>
                  {p.arxiv_url ? (
                    <a href={p.arxiv_url} target="_blank" rel="noopener noreferrer"
                      style={{ color: 'var(--accent)', textDecoration: 'none' }}>
                      {p.title}
                    </a>
                  ) : p.s2_url ? (
                    <a href={p.s2_url} target="_blank" rel="noopener noreferrer"
                      style={{ color: 'var(--accent)', textDecoration: 'none' }}>
                      {p.title}
                    </a>
                  ) : p.title}
                </div>
                <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                  {p.authors.slice(0, 2).map((a, ai) => (
                    <span key={ai} style={{ fontSize: 10, color: 'var(--text-muted)' }}>{a}</span>
                  ))}
                  {p.year > 0 && <span style={{ fontSize: 10, color: 'var(--text-muted)' }}>{p.year}</span>}
                  {p.arxiv_id && (
                    <span style={{
                      fontSize: 10, padding: '1px 5px', borderRadius: 3,
                      background: '#b45309'+'22', color: '#b45309', fontWeight: 600,
                    }}>arXiv</span>
                  )}
                  {p.semantic_scholar_id && !p.arxiv_id && (
                    <span style={{
                      fontSize: 10, padding: '1px 5px', borderRadius: 3,
                      background: '#0369a1'+'22', color: '#0369a1', fontWeight: 600,
                    }}>S2</span>
                  )}
                </div>
              </div>
            ))}
            {filtered.length > 200 && (
              <div style={{ padding: '6px 14px', fontSize: 11, color: 'var(--text-muted)' }}>
                Showing 200 of {filtered.length} — refine your filter
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
```

- [ ] **Step 5: Render PipelineCounterBar and LivePapersList in Discovery**

Replace the current progress indicators section (~lines 910-930):
```typescript
        {/* Pipeline counter — replaces old paper count badges */}
        {pipelineCounter && (
          <PipelineCounterBar counter={pipelineCounter} />
        )}

        {/* Live papers list */}
        {(livePapers.length > 0 || streaming) && (
          <LivePapersList
            papers={livePapers}
            filter={paperFilter}
            onFilterChange={setPaperFilter}
            expanded={papersExpanded}
            onToggle={() => setPapersExpanded(o => !o)}
          />
        )}
```

Remove the old `{(streaming || classProgress) && ...}` badge block.

- [ ] **Step 6: Verify TypeScript compiles**

```bash
cd research-pilot-gui/frontend && npx tsc --noEmit
```
Expected: 0 errors

- [ ] **Step 7: Commit**

```bash
git add src/pages/Discovery.tsx
git commit -m "feat: live papers list + pipeline counter (raw→unique→classified)"
```

---

## Task 5: Frontend — Live classification stream + log panel

**Files:**
- Modify: `research-pilot-gui/frontend/src/pages/Discovery.tsx`
- Modify: `research-pilot-gui/frontend/src/components/StreamingOutput.tsx`

- [ ] **Step 1: Add state for class stream and log**

```typescript
  const [classStream, setClassStream] = useState<ClassifiedEntry[]>([])
  const [logEntries, setLogEntries] = useState<LogEntry[]>([])
  const [classStreamExpanded, setClassStreamExpanded] = useState(false)
```

Import `ClassifiedEntry`, `LogEntry` from types.

- [ ] **Step 2: Handle `classified` and `log` messages in useEffect**

```typescript
      if (msg.type === 'classified') {
        setClassStream(prev => [...prev, msg.data as ClassifiedEntry])
      }
      if (msg.type === 'log') {
        setLogEntries(prev => [...prev, msg.data as LogEntry])
      }
```

Reset in `handleScout`:
```typescript
    setClassStream([])
    setLogEntries([])
    setClassStreamExpanded(false)
```

- [ ] **Step 3: Add ClassificationStream component**

```typescript
const METHOD_COLORS = ['#3b82f6', '#8b5cf6', '#ec4899', '#f97316', '#10b981', '#06b6d4', '#84cc16', '#f59e0b']

function ClassificationStream({ entries, expanded, onToggle }: {
  entries: ClassifiedEntry[]
  expanded: boolean
  onToggle: () => void
}) {
  const bottomRef = useRef<HTMLDivElement>(null)

  // Category tallies
  const methodCounts: Record<string, number> = {}
  const problemCounts: Record<string, number> = {}
  const stragglers = entries.filter(e => e.straggler).length
  for (const e of entries) {
    if (e.method) methodCounts[e.method] = (methodCounts[e.method] ?? 0) + 1
    if (e.problem) problemCounts[e.problem] = (problemCounts[e.problem] ?? 0) + 1
  }
  const topMethods = Object.entries(methodCounts).sort((a, b) => b[1] - a[1]).slice(0, 4)

  useEffect(() => {
    if (expanded) bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [entries, expanded])

  return (
    <div style={{ border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden' }}>
      <button
        onClick={onToggle}
        style={{
          width: '100%', padding: '8px 14px', background: 'var(--surface)', border: 'none',
          cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          color: 'var(--text)', fontSize: 12, fontWeight: 600,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span>Classification Stream ({entries.length} classified)</span>
          {stragglers > 0 && (
            <span style={{ fontSize: 10, padding: '1px 6px', borderRadius: 3, background: '#f59e0b22', color: '#f59e0b' }}>
              {stragglers} stragglers
            </span>
          )}
        </div>
        <span>{expanded ? '▲' : '▼'}</span>
      </button>
      {expanded && (
        <div style={{ background: 'var(--surface)' }}>
          {/* Category tallies */}
          {topMethods.length > 0 && (
            <div style={{
              display: 'flex', gap: 6, flexWrap: 'wrap', padding: '8px 14px',
              borderBottom: '1px solid var(--border)',
            }}>
              {topMethods.map(([m, c], i) => (
                <span key={m} style={{
                  fontSize: 10, padding: '2px 8px', borderRadius: 12,
                  background: METHOD_COLORS[i % METHOD_COLORS.length] + '22',
                  color: METHOD_COLORS[i % METHOD_COLORS.length],
                  border: `1px solid ${METHOD_COLORS[i % METHOD_COLORS.length]}44`,
                }}>
                  {m.slice(0, 25)} ({c})
                </span>
              ))}
            </div>
          )}
          {/* Per-paper stream */}
          <div style={{ maxHeight: 240, overflowY: 'auto' }}>
            {entries.slice(-100).map((e, i) => (
              <div
                key={i}
                style={{
                  padding: '4px 14px', borderBottom: '1px solid var(--border)',
                  display: 'flex', gap: 8, alignItems: 'center', fontSize: 11,
                  background: e.straggler ? '#f59e0b08' : 'transparent',
                  animation: 'fadeIn 0.2s ease',
                }}
              >
                <span style={{ color: 'var(--text)', flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {e.title}
                </span>
                {e.method && <span style={{ color: '#3b82f6', flexShrink: 0, fontSize: 10 }}>{e.method.slice(0, 20)}</span>}
                {e.problem && <span style={{ color: '#8b5cf6', flexShrink: 0, fontSize: 10 }}>{e.problem.slice(0, 20)}</span>}
                {e.straggler && <span style={{ color: '#f59e0b', fontSize: 10, flexShrink: 0 }}>⚠</span>}
              </div>
            ))}
            <div ref={bottomRef} />
          </div>
        </div>
      )}
    </div>
  )
}
```

- [ ] **Step 4: Upgrade StreamingOutput.tsx to terminal-style with `log` support**

Replace `StreamingOutput.tsx` entirely:
```typescript
import { useEffect, useRef } from 'react'
import type { StreamMessage, LogEntry } from '../lib/types'

interface Props {
  messages: StreamMessage[]
  logEntries?: LogEntry[]
  isOpen: boolean
  onToggle: () => void
  title?: string
}

function logColor(level: string): string {
  switch (level) {
    case 'success': return '#22c55e'
    case 'warn': return '#f59e0b'
    case 'error': return '#f87171'
    case 'info': return '#22d3ee'
    case 'debug': return '#64748b'
    default: return '#94a3b8'
  }
}

function msgColor(type: string): string {
  switch (type) {
    case 'error': return '#f87171'
    case 'done': return '#22c55e'
    case 'model': return '#a78bfa'
    default: return '#64748b'
  }
}

export default function StreamingOutput({ messages, logEntries = [], isOpen, onToggle, title = 'Live Output' }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (isOpen) bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, logEntries, isOpen])

  // Show log entries if present; fall back to filtered WS messages
  const hasLog = logEntries.length > 0
  const fallbackMessages = messages.filter(m => ['status', 'progress', 'error', 'model', 'done'].includes(m.type))

  return (
    <div style={{ border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden' }}>
      <button
        onClick={onToggle}
        style={{
          width: '100%', padding: '8px 14px', background: '#0f172a', border: 'none',
          cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          color: '#94a3b8', fontSize: 12, fontWeight: 600, fontFamily: 'JetBrains Mono, monospace',
        }}
      >
        <span>$ {title} [{hasLog ? logEntries.length : fallbackMessages.length} lines]</span>
        <span>{isOpen ? '▲' : '▼'}</span>
      </button>
      {isOpen && (
        <div style={{
          background: '#0a0f1e', padding: '10px 14px', maxHeight: 260, overflowY: 'auto',
          fontFamily: 'JetBrains Mono, monospace', fontSize: 11, lineHeight: 1.6,
        }}>
          {hasLog ? (
            logEntries.length === 0
              ? <span style={{ color: '#334155' }}>waiting for output...</span>
              : logEntries.map((entry, i) => (
                  <div key={i} style={{ color: logColor(entry.level), marginBottom: 1 }}>
                    <span style={{ color: '#334155' }}>[{entry.level.toUpperCase().padEnd(7)}] </span>
                    {entry.message}
                  </div>
                ))
          ) : (
            fallbackMessages.length === 0
              ? <span style={{ color: '#334155' }}>waiting for output...</span>
              : fallbackMessages.map((m, i) => (
                  <div key={i} style={{ color: msgColor(m.type), marginBottom: 1 }}>
                    <span style={{ color: '#334155' }}>[{m.type.padEnd(8)}] </span>
                    {typeof m.data === 'object' ? JSON.stringify(m.data) : String(m.data ?? '')}
                  </div>
                ))
          )}
          <div ref={bottomRef} />
        </div>
      )}
    </div>
  )
}
```

- [ ] **Step 5: Wire ClassificationStream into Discovery + pass logEntries to StreamingOutput**

In Discovery JSX, replace the StreamingOutput call:
```tsx
        <StreamingOutput
          messages={messages}
          logEntries={logEntries}
          isOpen={drawerOpen}
          onToggle={() => setDrawerOpen(o => !o)}
          title="Scout Log"
        />
```

Add ClassificationStream after the live papers list:
```tsx
        {/* Live classification stream */}
        {classStream.length > 0 && (
          <ClassificationStream
            entries={classStream}
            expanded={classStreamExpanded}
            onToggle={() => setClassStreamExpanded(o => !o)}
          />
        )}
```

- [ ] **Step 6: Compile check**

```bash
cd research-pilot-gui/frontend && npx tsc --noEmit
```
Expected: 0 errors

- [ ] **Step 7: Commit**

```bash
git add src/pages/Discovery.tsx src/components/StreamingOutput.tsx
git commit -m "feat: live classification stream + terminal-style log panel"
```

---

## Task 6: Frontend — Taxonomy animation + live gap matrix

**Files:**
- Modify: `research-pilot-gui/frontend/src/pages/Discovery.tsx`

- [ ] **Step 1: Add state for animated taxonomy and live matrix**

```typescript
  const [animatedMethods, setAnimatedMethods] = useState<string[]>([])
  const [animatedProblems, setAnimatedProblems] = useState<string[]>([])
  const [liveMatrix, setLiveMatrix] = useState<MatrixData | null>(null)
  const [liveMatrixCells, setLiveMatrixCells] = useState<Record<string, number>>({})
```

- [ ] **Step 2: Handle `matrix_init` and `matrix_update` in useEffect**

```typescript
      if (msg.type === 'taxonomy') {
        const { methods, problems } = msg.data as { methods: string[]; problems: string[] }
        // Animate taxonomy categories appearing one by one
        setAnimatedMethods([])
        setAnimatedProblems([])
        methods.forEach((m, i) => setTimeout(() => setAnimatedMethods(prev => [...prev, m]), i * 80))
        problems.forEach((p, i) => setTimeout(() => setAnimatedProblems(prev => [...prev, p]), i * 80))
      }
      if (msg.type === 'matrix_init') {
        const { methods, problems } = msg.data as { methods: string[]; problems: string[] }
        setLiveMatrix({ methods, problems, cells: [] })
        setLiveMatrixCells({})
      }
      if (msg.type === 'matrix_update') {
        const { method, problem, count } = msg.data as MatrixCell
        setLiveMatrixCells(prev => ({ ...prev, [`${method}||${problem}`]: count }))
      }
```

Reset in `handleScout`:
```typescript
    setAnimatedMethods([])
    setAnimatedProblems([])
    setLiveMatrix(null)
    setLiveMatrixCells({})
```

- [ ] **Step 3: Add AnimatedTaxonomy component**

```typescript
function AnimatedTaxonomy({ methods, problems }: { methods: string[]; problems: string[] }) {
  if (!methods.length && !problems.length) return null
  return (
    <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: '14px 16px' }}>
      <div style={{ fontSize: 13, fontWeight: 700, marginBottom: 12, color: 'var(--text)' }}>
        Domain Taxonomy
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
        <div>
          <div style={{ fontSize: 10, fontWeight: 700, color: '#3b82f6', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 8 }}>
            Methods ({methods.length})
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            {methods.map((m, i) => (
              <div key={i} style={{
                fontSize: 11, padding: '4px 8px', borderRadius: 4,
                background: '#3b82f622', border: '1px solid #3b82f644', color: '#93c5fd',
                animation: 'slideIn 0.2s ease',
              }}>
                {m}
              </div>
            ))}
          </div>
        </div>
        <div>
          <div style={{ fontSize: 10, fontWeight: 700, color: '#8b5cf6', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 8 }}>
            Problems ({problems.length})
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            {problems.map((p, i) => (
              <div key={i} style={{
                fontSize: 11, padding: '4px 8px', borderRadius: 4,
                background: '#8b5cf622', border: '1px solid #8b5cf644', color: '#c4b5fd',
                animation: 'slideIn 0.2s ease',
              }}>
                {p}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
```

Add the CSS animation to `index.css` or via a `<style>` tag in the component:
```css
@keyframes slideIn {
  from { opacity: 0; transform: translateX(-8px); }
  to   { opacity: 1; transform: translateX(0); }
}
```

- [ ] **Step 4: Add LiveGapMatrix component (wraps GapMatrix with live cell overlay)**

The `liveMatrix` + `liveMatrixCells` drive a live version of the matrix. We need a component that shows the grid skeleton from `matrix_init` and fills cells from `matrix_update` events.

Modify the existing `GapMatrix` component to accept an optional `liveCells` override:
```typescript
function GapMatrix({ data, liveCells }: { data: MatrixData; liveCells?: Record<string, number> }) {
  const [tooltip, setTooltip] = useState<{ method: string; problem: string; count: number; arxivUrl?: string; s2Url?: string } | null>(null)

  if (!data.methods.length || !data.problems.length) return null

  // If liveCells provided, use it; otherwise use data.cells
  const countMap: Record<string, number> = {}
  if (liveCells) {
    Object.assign(countMap, liveCells)
  } else {
    for (const cell of data.cells) {
      countMap[`${cell.method}||${cell.problem}`] = cell.count
    }
  }

  // ... rest of existing GapMatrix code unchanged ...
```

- [ ] **Step 5: Render animated taxonomy and live matrix in Discovery**

Replace the taxonomy section (currently no dedicated section, taxonomy is consumed into the matrix):

Insert before the Gap Matrix section (~line 932):
```tsx
        {/* Animated taxonomy — shows during/after Stage 3 */}
        {(animatedMethods.length > 0 || animatedProblems.length > 0) && !matrix && (
          <AnimatedTaxonomy methods={animatedMethods} problems={animatedProblems} />
        )}

        {/* Live gap matrix — shows empty grid during Stage 4, fills in real-time */}
        {liveMatrix && !matrix && (
          <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: '14px 16px' }}>
            <div style={{ fontSize: 13, fontWeight: 700, marginBottom: 14, color: 'var(--text)' }}>
              Gap Matrix (building...)
              <span style={{ fontSize: 11, fontWeight: 400, color: 'var(--text-muted)', marginLeft: 8 }}>
                {liveMatrix.methods.length} methods × {liveMatrix.problems.length} problems
              </span>
            </div>
            <GapMatrix data={liveMatrix} liveCells={liveMatrixCells} />
          </div>
        )}
```

The existing `{matrix && ...}` block stays for when the final `matrix` message arrives (history loads).

- [ ] **Step 6: Make TrendBadge expandable with paper links (Req 5)**

Update `TrendData` in `types.ts`:
```typescript
export interface TrendData {
  topic: string
  status: 'exploding' | 'trending' | 'stable' | 'emerging' | 'declining' | 'inactive'
  acceleration: number
  total_papers: number
  avg_citations: number
  sample_papers?: Array<{ title: string; arxiv_url?: string | null; s2_url?: string | null }>
}
```

Replace the trend section in Discovery JSX (~lines 945-969) with expandable trend rows:
```tsx
        {allTrends.length > 0 && (
          <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: '14px 16px' }}>
            <div style={{ fontSize: 13, fontWeight: 700, marginBottom: 12, color: 'var(--text)' }}>
              Trend Detection
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              {allTrends.map((t, i) => (
                <TrendRow key={i} trend={t} />
              ))}
            </div>
          </div>
        )}
```

Add `TrendRow` component:
```typescript
function TrendRow({ trend }: { trend: TrendData }) {
  const [expanded, setExpanded] = useState(false)
  const papers = trend.sample_papers ?? []
  return (
    <div style={{ borderRadius: 6, border: '1px solid var(--border)', overflow: 'hidden' }}>
      <button
        onClick={() => papers.length > 0 && setExpanded(o => !o)}
        style={{
          width: '100%', padding: '6px 12px', background: 'var(--surface)', border: 'none',
          cursor: papers.length > 0 ? 'pointer' : 'default',
          display: 'flex', alignItems: 'center', gap: 8, textAlign: 'left',
        }}
      >
        <TrendBadge status={trend.status} />
        <span style={{ fontSize: 12, color: 'var(--text)', flex: 1 }}>
          {trend.topic.replace('method:', '')}
        </span>
        <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>{trend.total_papers}p</span>
        {papers.length > 0 && <span style={{ fontSize: 10, color: 'var(--text-muted)' }}>{expanded ? '▲' : '▼'}</span>}
      </button>
      {expanded && papers.length > 0 && (
        <div style={{ padding: '6px 12px', borderTop: '1px solid var(--border)', display: 'flex', flexDirection: 'column', gap: 4 }}>
          {papers.map((p, i) => {
            const url = p.arxiv_url ?? p.s2_url
            return (
              <div key={i} style={{ fontSize: 11, color: 'var(--text)' }}>
                {url ? (
                  <a href={url} target="_blank" rel="noopener noreferrer" style={{ color: 'var(--accent)', textDecoration: 'none' }}>
                    {p.title}
                  </a>
                ) : p.title}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
```

Note: `nearest_papers` in IdeaCard are plain title strings with no URLs — keep Google Scholar search links as-is (already implemented).

- [ ] **Step 7: Add slideIn keyframe animation**

In `Discovery.tsx`, add a style tag at the top of the JSX return:
```tsx
      <style>{`
        @keyframes slideIn {
          from { opacity: 0; transform: translateX(-8px); }
          to { opacity: 1; transform: translateX(0); }
        }
        @keyframes fadeIn {
          from { opacity: 0; }
          to { opacity: 1; }
        }
      `}</style>
```

- [ ] **Step 8: Compile check**

```bash
cd research-pilot-gui/frontend && npx tsc --noEmit
```
Expected: 0 errors

- [ ] **Step 9: Run backend tests to verify no regressions**

```bash
cd research-pilot-gui/backend && .venv/bin/pytest tests/ -v --tb=short
```
Expected: all previously-passing tests still pass

- [ ] **Step 10: Commit**

```bash
git add src/pages/Discovery.tsx src/components/StreamingOutput.tsx
git commit -m "feat: taxonomy animation, live gap matrix cell-by-cell building"
```

---

## Verification

After all tasks complete, run the full test suite:

```bash
cd research-pilot-gui/backend && .venv/bin/pytest tests/ -v --tb=short
cd research-pilot-gui/frontend && npx tsc --noEmit
```

Manual smoke test: start the backend, open Discovery, run a scout, verify:
1. Validation error toast fires for "asdf" domain
2. Papers appear in live list as they arrive
3. Pipeline counter shows raw→unique→classified
4. Taxonomy animates in two columns
5. Matrix grid appears empty then fills cell by cell
6. Classification stream shows per-paper entries with amber for stragglers
7. Log panel shows color-coded terminal output
8. Final matrix matches the live-built matrix
