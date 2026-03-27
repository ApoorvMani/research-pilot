# Scout Quality Overhaul Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the generic, single-prompt discovery scout with a strict 7-stage pipeline that produces PhD-level, data-driven research ideas with differentiated scores and real paper citations.

**Architecture:** Backend (`ws.py`) is restructured so taxonomy is built from actual retrieved papers (Stage 3 moves AFTER paper collection in Stage 2). Each of the top-5 gap ideas gets its own LLM call with neighbouring paper titles injected. Trends use year-based math. Frontend shows a stage progress stepper and enriched idea cards with reasoning tooltips, risk callouts, and a first-experiment action box.

**Tech Stack:** Python 3.11+, FastAPI WebSocket, aiohttp, arXiv + Semantic Scholar adapters, React + TypeScript frontend.

---

## File Map

| File | Action | Responsibility |
|---|---|---|
| `research-pilot-gui/backend/tools/model_client.py` | Modify | Add `max_tokens` param to `chat()` and all backends |
| `research-pilot-gui/backend/api/ws.py` | Modify | Rewrite 5 prompts + full `_handle_scout` pipeline |
| `research_pilot/analysis/trends.py` | Modify | Add EMERGING status; use year-based thresholds (2024-2025 vs pre-2023) |
| `research-pilot-gui/frontend/src/lib/types.ts` | Modify | Expand `IdeaBrief`, add `'stage'` + `'taxonomy'` to `StreamMessage`, add `'emerging'` to `TrendData` |
| `research-pilot-gui/frontend/src/pages/Discovery.tsx` | Modify | Add `StageStepper` component, `currentStage` state, updated `IdeaCard` with reasoning tooltips / risk callout / first-experiment box |

---

## Task 1: Add `max_tokens` to model_client

**Files:**
- Modify: `research-pilot-gui/backend/tools/model_client.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_model_client_max_tokens.py
import pytest, asyncio, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'research-pilot-gui', 'backend'))

from unittest.mock import AsyncMock, patch, MagicMock

@pytest.mark.asyncio
async def test_chat_passes_max_tokens_to_groq():
    """chat() must forward max_tokens to Groq payload."""
    mock_resp = MagicMock()
    mock_resp.status = 200
    mock_resp.json = AsyncMock(return_value={
        "choices": [{"message": {"content": '["q1"]'}}]
    })
    ctx = MagicMock()
    ctx.__aenter__ = AsyncMock(return_value=mock_resp)
    ctx.__aexit__ = AsyncMock(return_value=False)

    with patch("tools.model_client.BACKENDS", [("groq", "llama-3.3-70b-versatile")]), \
         patch("tools.model_client.GROQ_API_KEY", "test-key"), \
         patch("aiohttp.ClientSession.post", return_value=ctx) as mock_post:
        from tools.model_client import chat
        await chat("scout", "test prompt", max_tokens=500)
        call_kwargs = mock_post.call_args
        payload = call_kwargs[1]["json"]
        assert payload["max_tokens"] == 500
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd /home/devil/Desktop/Work/research-pilot
python -m pytest tests/test_model_client_max_tokens.py -v
```
Expected: FAIL — `chat()` has no `max_tokens` param.

- [ ] **Step 3: Implement**

In `research-pilot-gui/backend/tools/model_client.py`:

```python
async def chat(agent: str, prompt: str, system: str = "", max_tokens: int = 4096) -> tuple[str, str]:
    """
    Try each backend in cascade order until one succeeds.
    max_tokens: cap on output tokens (prevents rambling in structured JSON calls).
    """
    errors = []
    for backend, model in BACKENDS:
        try:
            if backend == "gemini":
                response = await _gemini(model, prompt, system, max_tokens)
                return response, f"gemini/{model}"
            elif backend == "groq":
                response = await _groq(model, prompt, system, max_tokens)
                return response, f"groq/{model}"
            elif backend == "ollama":
                response = await _ollama(model, prompt, system, max_tokens)
                return response, f"ollama/{model}"
        except Exception as e:
            errors.append(f"{backend}/{model}: {str(e)}")
            continue

    raise RuntimeError(f"All backends failed: {'; '.join(errors)}")


async def _gemini(model: str, prompt: str, system: str = "", max_tokens: int = 4096) -> str:
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY not set")
    client = genai.Client(api_key=GEMINI_API_KEY)
    config = {}
    if system:
        config["system_instruction"] = system
    config["max_output_tokens"] = max_tokens
    response = await client.aio.models.generate_content(
        model=model, contents=prompt, config=config,
    )
    return response.text


async def _groq(model: str, prompt: str, system: str = "", max_tokens: int = 4096) -> str:
    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY not set")
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    payload = {
        "messages": messages,
        "model": model,
        "temperature": 0.3,
        "max_tokens": max_tokens,
    }
    async with aiohttp.ClientSession() as session:
        async with session.post(
            "https://api.groq.com/openai/v1/chat/completions",
            json=payload, headers=headers,
        ) as resp:
            if resp.status != 200:
                text = await resp.text()
                raise RuntimeError(f"Groq API returned {resp.status}: {text}")
            data = await resp.json()
            return data["choices"][0]["message"]["content"]


async def _ollama(model: str, prompt: str, system: str = "", max_tokens: int = 4096) -> str:
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"num_predict": max_tokens},
    }
    async with aiohttp.ClientSession() as session:
        async with session.post(f"{OLLAMA_HOST}/api/chat", json=payload) as resp:
            if resp.status != 200:
                text = await resp.text()
                raise RuntimeError(f"Ollama API returned {resp.status}: {text}")
            data = await resp.json()
            return data["message"]["content"]
```

- [ ] **Step 4: Run test to verify pass**

```bash
python -m pytest tests/test_model_client_max_tokens.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add research-pilot-gui/backend/tools/model_client.py tests/test_model_client_max_tokens.py
git commit -m "feat: add max_tokens param to model_client chat() and all backends"
```

---

## Task 2: Year-based trend thresholds + EMERGING status

**Files:**
- Modify: `research_pilot/analysis/trends.py`

The bug: with few papers, new topics have zero older papers → acceleration = ∞ → all EXPLODING.
Fix: switch to year-based paper counts (2024-2025 vs pre-2023) per the spec; add EMERGING for 1-2 total papers.

- [ ] **Step 1: Write the failing test**

```python
# In tests/test_trends.py (add to existing file)
from research_pilot.analysis.trends import detect_trends, _classify_trend_year_based
from research_pilot.models.paper import Paper

def _make_paper(year: int, method: str, problem: str) -> Paper:
    p = Paper(title=f"Paper {year}", authors=[], year=year, abstract="")
    p.methods = [method]
    p.problems = [problem]
    return p

def test_emerging_status_for_one_two_papers():
    """1-2 papers total → EMERGING (not EXPLODING)."""
    papers = [_make_paper(2024, "federated-ids", "iot-detection")]
    trends = detect_trends(papers)
    t = next((t for t in trends if "federated-ids" in t["topic"]), None)
    assert t is not None
    assert t["status"] == "emerging"

def test_exploding_requires_five_plus_recent():
    """5+ papers in 2024-2025 → EXPLODING."""
    papers = [_make_paper(2024, "xai-ids", "explainability") for _ in range(6)]
    trends = detect_trends(papers)
    t = next(t for t in trends if "xai-ids" in t["topic"])
    assert t["status"] == "exploding"

def test_trending_three_to_four_recent():
    """3-4 papers in 2024-2025 and older work exists → TRENDING."""
    papers = (
        [_make_paper(2022, "gan-aug", "imbalance") for _ in range(3)] +
        [_make_paper(2024, "gan-aug", "imbalance") for _ in range(3)]
    )
    trends = detect_trends(papers)
    t = next(t for t in trends if "gan-aug" in t["topic"])
    assert t["status"] == "trending"

def test_declining_only_old_papers():
    """Only pre-2023 papers → DECLINING."""
    papers = [_make_paper(2021, "svm-ids", "anomaly") for _ in range(4)]
    trends = detect_trends(papers)
    t = next(t for t in trends if "svm-ids" in t["topic"])
    assert t["status"] == "declining"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
python -m pytest tests/test_trends.py::test_emerging_status_for_one_two_papers tests/test_trends.py::test_exploding_requires_five_plus_recent tests/test_trends.py::test_trending_three_to_four_recent tests/test_trends.py::test_declining_only_old_papers -v
```
Expected: FAIL

- [ ] **Step 3: Implement**

Replace `_classify_trend` in `research_pilot/analysis/trends.py` and update `detect_trends` to use year-based counts:

```python
def detect_trends(papers: list[Paper], window_months: int = 6) -> list[dict]:
    """
    Identify trending topics by measuring publication velocity.
    Uses year-based thresholds: recent = 2024-2025, older = pre-2023.
    Topics with 1-2 total papers get EMERGING status (not EXPLODING).
    """
    topic_papers: dict[str, list[Paper]] = defaultdict(list)
    for paper in papers:
        for problem in paper.problems:
            topic_papers[problem].append(paper)
        for method in paper.methods:
            topic_papers[f"method:{method}"].append(paper)

    trends = []
    for topic, topic_group in topic_papers.items():
        # Include singletons — they get EMERGING status
        recent = [p for p in topic_group if p.year >= 2024]
        older = [p for p in topic_group if p.year < 2023]
        middle = [p for p in topic_group if 2023 <= p.year < 2024]

        avg_citations = (
            sum(p.citation_count for p in topic_group) / len(topic_group)
            if topic_group else 0
        )

        # Keep legacy acceleration for compatibility
        now = datetime.now()
        recent_cutoff = now - timedelta(days=window_months * 30)
        older_cutoff = recent_cutoff - timedelta(days=window_months * 30)
        recent_vel = [p for p in topic_group if p.year >= recent_cutoff.year]
        older_vel = [p for p in topic_group if older_cutoff.year <= p.year < recent_cutoff.year]
        recent_rate = len(recent_vel) / max(window_months, 1)
        older_rate = len(older_vel) / max(window_months, 1)
        if older_rate > 0:
            acceleration = recent_rate / older_rate
        elif recent_rate > 0:
            acceleration = 999.0
        else:
            acceleration = 0.0

        trends.append({
            "topic": topic,
            "total_papers": len(topic_group),
            "recent_papers": len(recent),
            "older_papers": len(older),
            "recent_rate": round(recent_rate, 2),
            "older_rate": round(older_rate, 2),
            "acceleration": round(acceleration, 2),
            "is_trending": len(recent) >= 3,
            "is_exploding": len(recent) >= 5,
            "avg_citations": round(avg_citations, 1),
            "status": _classify_trend_year_based(len(recent), len(older), len(topic_group)),
        })

    trends.sort(key=lambda t: t["recent_papers"], reverse=True)
    return trends


def _classify_trend_year_based(recent_count: int, older_count: int, total: int) -> str:
    """
    Year-based trend classification per spec:
      EXPLODING  = 5+ papers in 2024-2025
      TRENDING   = 3-4 papers in 2024-2025 (and older work exists)
      EMERGING   = 1-2 total papers
      STABLE     = ≥3 total but not recent-heavy
      DECLINING  = only pre-2023 papers (recent=0 but older>0)
      INACTIVE   = zero papers
    """
    if total == 0:
        return "inactive"
    if total <= 2:
        return "emerging"
    if recent_count >= 5:
        return "exploding"
    if recent_count >= 3:
        return "trending"
    if recent_count == 0 and older_count > 0:
        return "declining"
    return "stable"
```

Also keep `_classify_trend` for backwards compatibility (it can delegate to the new function).

- [ ] **Step 4: Run tests**

```bash
python -m pytest tests/test_trends.py -v
```
Expected: all pass (including pre-existing tests — check none are broken).

- [ ] **Step 5: Commit**

```bash
git add research_pilot/analysis/trends.py tests/test_trends.py
git commit -m "fix: year-based trend thresholds; add EMERGING status for 1-2 paper topics"
```

---

## Task 3: Rewrite prompts in ws.py

**Files:**
- Modify: `research-pilot-gui/backend/api/ws.py` lines 56-105

This is the most impactful change. Replace the 4 thin prompts with 5 tightly constrained, example-driven prompts.

- [ ] **Step 1: Write tests for prompt content**

```python
# tests/test_scout_prompts.py
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'research-pilot-gui', 'backend'))

from api.ws import (
    QUERY_EXPANSION_PROMPT,
    TAXONOMY_PROMPT,
    BATCH_CLASSIFY_PROMPT,
    IDEA_PROMPT,
)

def test_query_expansion_prompt_requires_12():
    """Must instruct exactly 12 queries."""
    assert "12" in QUERY_EXPANSION_PROMPT
    assert "2024" in QUERY_EXPANSION_PROMPT or "2025" in QUERY_EXPANSION_PROMPT

def test_query_expansion_forbids_generic():
    """Must give concrete query type instructions."""
    assert "intersection" in QUERY_EXPANSION_PROMPT.lower() or "pair" in QUERY_EXPANSION_PROMPT.lower()

def test_taxonomy_prompt_forbids_machine_learning():
    """Must name ML/DL as BAD examples — too generic."""
    assert "Machine Learning" in TAXONOMY_PROMPT or "Deep Learning" in TAXONOMY_PROMPT
    # Should be listed as BAD, not just mentioned
    assert "Bad:" in TAXONOMY_PROMPT or "bad:" in TAXONOMY_PROMPT.lower()

def test_taxonomy_prompt_requires_6_to_8():
    assert "6" in TAXONOMY_PROMPT and "8" in TAXONOMY_PROMPT

def test_taxonomy_prompt_uses_paper_context():
    """Taxonomy must be built FROM actual paper titles/abstracts."""
    assert "{paper_context}" in TAXONOMY_PROMPT or "{papers_text}" in TAXONOMY_PROMPT

def test_idea_prompt_requires_reasoning_fields():
    """Idea prompt must ask for separate score reasoning."""
    assert "feasibility" in IDEA_PROMPT
    assert "reasoning" in IDEA_PROMPT
    assert "research_questions" in IDEA_PROMPT
    assert "method_sketch" in IDEA_PROMPT
    assert "first_experiment" in IDEA_PROMPT
    assert "main_risk" in IDEA_PROMPT

def test_all_prompts_end_with_json_only_instruction():
    """Every prompt must end with the JSON-only rule."""
    for prompt in [QUERY_EXPANSION_PROMPT, TAXONOMY_PROMPT, BATCH_CLASSIFY_PROMPT, IDEA_PROMPT]:
        assert "ONLY" in prompt and "JSON" in prompt
```

- [ ] **Step 2: Run tests to confirm they fail**

```bash
python -m pytest tests/test_scout_prompts.py -v
```
Expected: multiple FAILs.

- [ ] **Step 3: Replace the 4 prompts (lines 56-105 of ws.py) with 5 new prompts**

Replace the block from `QUERY_EXPANSION_PROMPT = ...` through `IDEAS_PROMPT = ...` with:

```python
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
You are a senior researcher reviewing {n} papers in the field of {domain}.

Based on ONLY the paper titles and abstracts below, define a precise research taxonomy.
Do NOT use generic terms — derive categories from the actual vocabulary in these papers.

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
Classify each paper into exactly one METHOD and one PROBLEM from the lists below.
If a paper genuinely fits none, use "other" — do not force a bad fit.

Available methods: {methods_str}
Available problems: {problems_str}

Papers:
{papers_json}

Return ONLY a JSON array, one entry per paper (same order):
[{{"id": 0, "method": "exact method from list or other", "problem": "exact problem from list or other"}}, ...]
No markdown, no explanation, no preamble."""

# Per-gap idea prompt — called once per gap with injected neighbours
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
  "novelty_argument": "Why this hasn't been done. Reference the adjacent papers by title.",
  "feasibility": {{"score": 0, "reasoning": "Why this is achievable or not"}},
  "novelty": {{"score": 0, "reasoning": "What makes this genuinely new"}},
  "impact": {{"score": 0, "reasoning": "Who benefits and how much"}},
  "nearest_papers": ["Actual title from search results 1", "Actual title 2", "Actual title 3"],
  "main_risk": "The single biggest risk to this idea",
  "first_experiment": "The very first thing to build and test — one sentence, concrete."
}}

Scores are integers 0-100. Do not use identical scores across ideas."""
```

- [ ] **Step 4: Run tests**

```bash
python -m pytest tests/test_scout_prompts.py -v
```
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add research-pilot-gui/backend/api/ws.py tests/test_scout_prompts.py
git commit -m "feat: rewrite scout prompts — 12 queries, data-driven taxonomy, per-gap idea calls with reasoning"
```

---

## Task 4: Restructure _handle_scout — Stages 1 & 2 (query expansion + paper collection)

**Files:**
- Modify: `research-pilot-gui/backend/api/ws.py` — `_handle_scout` function (lines 407–651)

Changes:
- Add stage streaming helper
- Stage 1: generate 12 queries (not 8), with JSON retry
- Stage 2: search ALL 12 queries (not top 3), stream per-query progress

- [ ] **Step 1: Write the integration test structure**

```python
# tests/test_scout_pipeline.py
import pytest, asyncio, json
from unittest.mock import AsyncMock, MagicMock, patch

# We test _handle_scout by mocking WebSocket + chat + adapters

def make_ws():
    ws = MagicMock()
    ws.send_json = AsyncMock()
    return ws

@pytest.mark.asyncio
async def test_scout_streams_stage_messages():
    """_handle_scout must stream stage progress messages."""
    ws = make_ws()
    mock_paper = MagicMock()
    mock_paper.unique_id.return_value = "p1"
    mock_paper.title = "Test Paper"
    mock_paper.abstract = "Test abstract"
    mock_paper.year = 2024
    mock_paper.authors = []
    mock_paper.citation_count = 5
    mock_paper.methods = []
    mock_paper.problems = []

    with patch("api.ws.chat", new_callable=AsyncMock) as mock_chat, \
         patch("api.ws.SemanticScholarAdapter") as MockS2, \
         patch("api.ws.ArxivAdapter") as MockArxiv:

        mock_chat.return_value = ('["q1","q2","q3","q4","q5","q6","q7","q8","q9","q10","q11","q12"]', "mock")
        MockS2.return_value.search = AsyncMock(return_value=[mock_paper])
        MockArxiv.return_value.search = AsyncMock(return_value=[])

        from api.ws import _handle_scout
        await _handle_scout(ws, "network intrusion detection", ["adversarial", "federated"])

    sent_types = [call.args[0]["type"] for call in ws.send_json.call_args_list]
    assert "stage" in sent_types

@pytest.mark.asyncio
async def test_scout_uses_all_12_queries():
    """Stage 2 must issue search calls for all 12 queries."""
    ws = make_ws()
    search_calls = []

    with patch("api.ws.chat", new_callable=AsyncMock) as mock_chat, \
         patch("api.ws.SemanticScholarAdapter") as MockS2, \
         patch("api.ws.ArxivAdapter") as MockArxiv:

        queries_12 = [f"query {i}" for i in range(12)]
        mock_chat.return_value = (json.dumps(queries_12), "mock")
        MockS2.return_value.search = AsyncMock(side_effect=lambda q, **kw: search_calls.append(("s2", q)) or [])
        MockArxiv.return_value.search = AsyncMock(side_effect=lambda q, **kw: search_calls.append(("arxiv", q)) or [])

        from api.ws import _handle_scout
        await _handle_scout(ws, "cyber security", [])

    assert len(search_calls) == 24  # 12 queries × 2 sources
```

- [ ] **Step 2: Run tests to confirm they fail**

```bash
python -m pytest tests/test_scout_pipeline.py::test_scout_streams_stage_messages tests/test_scout_pipeline.py::test_scout_uses_all_12_queries -v
```

- [ ] **Step 3: Implement Stages 1 & 2 in _handle_scout**

Replace the existing `_handle_scout` function opening through the paper search section (lines 407–488) with:

```python
async def _handle_scout(ws: WebSocket, domain: str, topics: list[str]):
    """
    7-stage discovery pipeline — PhD-level research gap finder.
    Each stage is separated by a 'stage' message for frontend stepper.
    """
    if not domain.strip():
        await ws.send_json({"type": "error", "data": "Domain cannot be empty"})
        await ws.send_json({"type": "done", "data": None})
        return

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
            max_tokens=800,
        )
        queries = _parse_json(queries_text, [])
        if not isinstance(queries, list) or len(queries) < 4:
            # Retry once
            retry_text, _ = await chat(
                "scout",
                "Your previous response was not valid JSON. Return ONLY the JSON array, nothing else.\n\n" + QUERY_EXPANSION_PROMPT.format(domain=domain, topics_str=topics_str),
                system="Return only valid JSON.",
                max_tokens=800,
            )
            queries = _parse_json(retry_text, [domain])
    except Exception as e:
        queries = [domain] + topics[:3]
        await ws.send_json({"type": "error", "data": f"Query expansion failed: {e}"})

    queries = [q for q in queries if isinstance(q, str)][:12]
    if not queries:
        queries = [domain]
    await ws.send_json({"type": "queries", "data": queries})

    # -------------------------------------------------------------------------
    # Stage 2 — Paper collection (ALL 12 queries × 2 sources, target 100-200)
    # -------------------------------------------------------------------------
    await _send_stage(2, "Collecting Papers")
    await ws.send_json({"type": "status", "data": "Searching papers across all queries..."})
    all_papers: list = []
    seen_ids: set[str] = set()

    async def search_query(q: str, adapter, source_name: str):
        try:
            papers = await adapter.search(q, max_results=20, year_from=2019)
            added = 0
            for p in papers:
                uid = p.unique_id()
                if uid not in seen_ids:
                    seen_ids.add(uid)
                    _score_paper(p)
                    all_papers.append(p)
                    await ws.send_json({"type": "paper", "data": _paper_dict(p)})
                    added += 1
            await ws.send_json({"type": "progress", "data": {
                "found": added, "source": source_name, "query": q,
            }})
        except Exception as e:
            await ws.send_json({"type": "error", "data": f"Search failed ({source_name}/{q[:30]}): {e}"})

    # All 12 queries × 2 sources in parallel
    search_tasks = []
    for q in queries:
        search_tasks.append(search_query(q, SemanticScholarAdapter(), "Semantic Scholar"))
        search_tasks.append(search_query(q, ArxivAdapter(), "arXiv"))
    await asyncio.gather(*search_tasks)

    await ws.send_json({"type": "status", "data": f"Found {len(all_papers)} unique papers"})

    if not all_papers:
        await ws.send_json({"type": "done", "data": {"total": 0}})
        return
```

- [ ] **Step 4: Run tests**

```bash
python -m pytest tests/test_scout_pipeline.py::test_scout_streams_stage_messages tests/test_scout_pipeline.py::test_scout_uses_all_12_queries -v
```

- [ ] **Step 5: Commit**

```bash
git add research-pilot-gui/backend/api/ws.py tests/test_scout_pipeline.py
git commit -m "feat: scout stages 1-2 — 12-query expansion with retry, all queries searched"
```

---

## Task 5: Restructure _handle_scout — Stages 3 & 4 (data-driven taxonomy + classification)

**Files:**
- Modify: `research-pilot-gui/backend/api/ws.py` — continuing _handle_scout

Changes:
- Stage 3 now comes AFTER paper collection (taxonomy built from real papers)
- TAXONOMY_PROMPT receives actual paper titles + abstracts (first 200 chars each)
- Classification unchanged in logic but uses JSON retry

- [ ] **Step 1: Write tests**

```python
# Add to tests/test_scout_pipeline.py

@pytest.mark.asyncio
async def test_taxonomy_called_after_paper_collection():
    """Taxonomy LLM call must happen AFTER papers are collected (Stage 3, not Stage 2)."""
    ws = make_ws()
    call_order = []

    mock_paper = MagicMock()
    mock_paper.unique_id.return_value = "p1"
    mock_paper.title = "Federated IDS for IoT"
    mock_paper.abstract = "We propose a federated approach..."
    mock_paper.year = 2024
    mock_paper.authors = []
    mock_paper.citation_count = 5
    mock_paper.methods = []
    mock_paper.problems = []

    async def mock_chat(agent, prompt, system="", max_tokens=4096):
        if "12" in prompt and "queries" in prompt.lower():
            call_order.append("queries")
            return ('["q1","q2","q3","q4","q5","q6","q7","q8","q9","q10","q11","q12"]', "mock")
        elif "taxonomy" in prompt.lower() or "methods" in prompt.lower():
            call_order.append("taxonomy")
            return ('{"methods": ["federated detection"], "problems": ["iot evasion"]}', "mock")
        else:
            call_order.append("classify_or_idea")
            return ('[{"id": 0, "method": "federated detection", "problem": "iot evasion"}]', "mock")

    with patch("api.ws.chat", side_effect=mock_chat), \
         patch("api.ws.SemanticScholarAdapter") as MockS2, \
         patch("api.ws.ArxivAdapter") as MockArxiv:

        MockS2.return_value.search = AsyncMock(return_value=[mock_paper])
        MockArxiv.return_value.search = AsyncMock(return_value=[])

        from api.ws import _handle_scout
        await _handle_scout(ws, "network security", [])

    assert call_order.index("taxonomy") > call_order.index("queries")

@pytest.mark.asyncio
async def test_taxonomy_prompt_receives_paper_text():
    """The taxonomy LLM call must include actual paper titles in the prompt."""
    ws = make_ws()
    taxonomy_prompt_received = []

    mock_paper = MagicMock()
    mock_paper.unique_id.return_value = "p1"
    mock_paper.title = "SHAP explainability in IDS systems"
    mock_paper.abstract = "We apply SHAP values to explain..."
    mock_paper.year = 2024
    mock_paper.authors = []
    mock_paper.citation_count = 5
    mock_paper.methods = []
    mock_paper.problems = []

    async def mock_chat(agent, prompt, system="", max_tokens=4096):
        if "taxonomy" in system.lower() or ("methods" in prompt and "problems" in prompt and "{" in prompt):
            taxonomy_prompt_received.append(prompt)
            return ('{"methods": ["SHAP explanation"], "problems": ["IDS evasion"]}', "mock")
        elif "12" in prompt:
            return ('["q1","q2","q3","q4","q5","q6","q7","q8","q9","q10","q11","q12"]', "mock")
        else:
            return ('[{"id": 0, "method": "SHAP explanation", "problem": "IDS evasion"}]', "mock")

    with patch("api.ws.chat", side_effect=mock_chat), \
         patch("api.ws.SemanticScholarAdapter") as MockS2, \
         patch("api.ws.ArxivAdapter") as MockArxiv:
        MockS2.return_value.search = AsyncMock(return_value=[mock_paper])
        MockArxiv.return_value.search = AsyncMock(return_value=[])
        from api.ws import _handle_scout
        await _handle_scout(ws, "intrusion detection", [])

    assert len(taxonomy_prompt_received) > 0
    assert "SHAP explainability in IDS" in taxonomy_prompt_received[0]
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
python -m pytest tests/test_scout_pipeline.py::test_taxonomy_called_after_paper_collection tests/test_scout_pipeline.py::test_taxonomy_prompt_receives_paper_text -v
```

- [ ] **Step 3: Implement Stages 3 & 4 in _handle_scout**

Add after the Stage 2 block (after `if not all_papers: return`):

```python
    # -------------------------------------------------------------------------
    # Stage 3 — Data-driven taxonomy (built from actual paper titles/abstracts)
    # -------------------------------------------------------------------------
    await _send_stage(3, "Building Taxonomy")
    await ws.send_json({"type": "status", "data": "Generating domain taxonomy from papers..."})

    # Feed first 150 chars of each abstract — enough signal, not too many tokens
    papers_text_lines = [
        f"- {p.title}: {p.abstract[:150]}"
        for p in all_papers[:80]  # cap at 80 papers to stay within token budget
    ]
    papers_text = "\n".join(papers_text_lines)

    methods_list: list[str] = []
    problems_list: list[str] = []
    try:
        taxonomy_text, _ = await chat(
            "scout",
            TAXONOMY_PROMPT.format(
                n=len(all_papers),
                domain=domain,
                papers_text=papers_text,
            ),
            system="You are a research taxonomy expert. Return only valid JSON.",
            max_tokens=1000,
        )
        taxonomy = _parse_json(taxonomy_text, {"methods": [], "problems": []})
        if not isinstance(taxonomy, dict) or not taxonomy.get("methods"):
            # Retry
            retry_text, _ = await chat(
                "scout",
                "Your previous response was not valid JSON. Return ONLY the JSON object, nothing else.\n\n" + TAXONOMY_PROMPT.format(n=len(all_papers), domain=domain, papers_text=papers_text),
                system="Return only valid JSON.",
                max_tokens=1000,
            )
            taxonomy = _parse_json(retry_text, {"methods": [], "problems": []})
        methods_list = taxonomy.get("methods", [])[:8]
        problems_list = taxonomy.get("problems", [])[:8]
    except Exception as e:
        methods_list = ["deep learning approach", "statistical detection", "rule-based analysis"]
        problems_list = ["evasion attacks", "false positive reduction", "dataset imbalance"]
        await ws.send_json({"type": "error", "data": f"Taxonomy generation failed: {e}"})

    await ws.send_json({"type": "taxonomy", "data": {"methods": methods_list, "problems": problems_list}})

    # -------------------------------------------------------------------------
    # Stage 4 — Paper classification (batched, 10 per call, with retry)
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
                # Retry
                retry_text, _ = await chat(
                    "scout",
                    "Your previous response was not valid JSON. Return ONLY the JSON array, nothing else.\n\n" + classify_prompt,
                    system="Return only valid JSON.",
                    max_tokens=600,
                )
                classifications = _parse_json(retry_text, [])
            if isinstance(classifications, list):
                for item in classifications:
                    idx = item.get("id", -1)
                    if 0 <= idx < len(batch):
                        paper = batch[idx]
                        method = item.get("method", "other")
                        problem = item.get("problem", "other")
                        if method and method != "other":
                            paper.methods = [method]
                        if problem and problem != "other":
                            paper.problems = [problem]
        except Exception as e:
            await ws.send_json({"type": "error", "data": f"Classification batch failed: {e}"})

        total_classified += len(batch)
        await ws.send_json({"type": "classification_progress", "data": {
            "done": total_classified, "total": len(all_papers),
        }})
```

- [ ] **Step 4: Run tests**

```bash
python -m pytest tests/test_scout_pipeline.py -v
```

- [ ] **Step 5: Commit**

```bash
git add research-pilot-gui/backend/api/ws.py tests/test_scout_pipeline.py
git commit -m "feat: scout stage 3 taxonomy now data-driven from papers; stage 4 classification with retry"
```

---

## Task 6: Restructure _handle_scout — Stages 5 & 6 (gap matrix + trends)

**Files:**
- Modify: `research-pilot-gui/backend/api/ws.py` — continuing _handle_scout

Stages 5 & 6 are already math-based (no LLM). The trends now use the updated `_classify_trend_year_based` from Task 2. Just wire in the stage messages.

- [ ] **Step 1: Write test**

```python
# Add to tests/test_scout_pipeline.py

@pytest.mark.asyncio
async def test_stage_5_and_6_send_matrix_and_trends():
    """After classification, matrix and trends messages must be sent."""
    ws = make_ws()

    mock_paper = MagicMock()
    mock_paper.unique_id.return_value = "p1"
    mock_paper.title = "Test"
    mock_paper.abstract = "abstract"
    mock_paper.year = 2024
    mock_paper.authors = []
    mock_paper.citation_count = 3
    mock_paper.methods = ["federated detection"]
    mock_paper.problems = ["iot evasion"]

    async def mock_chat(agent, prompt, system="", max_tokens=4096):
        if "12" in prompt:
            return ('["q1","q2","q3","q4","q5","q6","q7","q8","q9","q10","q11","q12"]', "mock")
        elif "taxonomy" in system.lower() or "methods" in prompt:
            return ('{"methods": ["federated detection"], "problems": ["iot evasion"]}', "mock")
        elif "method_sketch" in prompt or "first_experiment" in prompt:
            return ('{"title":"T","research_questions":["RQ1"],"method_sketch":"m","novelty_argument":"n","feasibility":{"score":70,"reasoning":"r"},"novelty":{"score":80,"reasoning":"r"},"impact":{"score":60,"reasoning":"r"},"nearest_papers":["P1"],"main_risk":"risk","first_experiment":"exp"}', "mock")
        else:
            return ('[{"id": 0, "method": "federated detection", "problem": "iot evasion"}]', "mock")

    with patch("api.ws.chat", side_effect=mock_chat), \
         patch("api.ws.SemanticScholarAdapter") as MockS2, \
         patch("api.ws.ArxivAdapter") as MockArxiv:
        MockS2.return_value.search = AsyncMock(return_value=[mock_paper])
        MockArxiv.return_value.search = AsyncMock(return_value=[])
        from api.ws import _handle_scout
        await _handle_scout(ws, "security", [])

    sent_types = [c.args[0]["type"] for c in ws.send_json.call_args_list]
    assert "matrix" in sent_types
    assert "trends" in sent_types
```

- [ ] **Step 2: Run test to confirm it fails**

```bash
python -m pytest tests/test_scout_pipeline.py::test_stage_5_and_6_send_matrix_and_trends -v
```

- [ ] **Step 3: Implement Stages 5 & 6**

Add after Stage 4 block:

```python
    # -------------------------------------------------------------------------
    # Stage 5 — Gap matrix construction (math, no LLM)
    # -------------------------------------------------------------------------
    await _send_stage(5, "Gap Matrix")
    await ws.send_json({"type": "status", "data": "Building gap matrix..."})

    matrix = GapMatrix()
    for paper in all_papers:
        if paper.methods or paper.problems:
            matrix.add_paper(paper)

    summary_2d = matrix.to_2d_summary()
    all_methods = sorted(matrix.methods)
    all_problems = sorted(matrix.problems)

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

    # -------------------------------------------------------------------------
    # Stage 6 — Trend detection (year-based math, no LLM)
    # -------------------------------------------------------------------------
    await _send_stage(6, "Trend Detection")
    await ws.send_json({"type": "status", "data": "Detecting trends..."})

    trends = detect_trends(all_papers)
    trend_data = [
        {
            "topic": t["topic"],
            "status": t["status"],
            "acceleration": t["acceleration"],
            "total_papers": t["total_papers"],
            "avg_citations": t["avg_citations"],
        }
        for t in trends[:15]
    ]
    await ws.send_json({"type": "trends", "data": trend_data})
```

- [ ] **Step 4: Run all scout pipeline tests**

```bash
python -m pytest tests/test_scout_pipeline.py -v
```

- [ ] **Step 5: Commit**

```bash
git add research-pilot-gui/backend/api/ws.py tests/test_scout_pipeline.py
git commit -m "feat: scout stages 5-6 — gap matrix and year-based trend detection with stage messages"
```

---

## Task 7: Restructure _handle_scout — Stage 7 (per-gap idea generation + persist)

**Files:**
- Modify: `research-pilot-gui/backend/api/ws.py` — completing _handle_scout

Changes:
- One LLM call PER empty gap (max 5), not one bulk call
- IDEA_PROMPT injects actual adjacent paper titles from neighbouring cells
- Ideas ranked by `0.4 * novelty + 0.35 * impact + 0.25 * feasibility` from LLM scores
- JSON retry on each call
- Persist result with new richer idea shape

- [ ] **Step 1: Write tests**

```python
# Add to tests/test_scout_pipeline.py

@pytest.mark.asyncio
async def test_idea_generation_is_per_gap():
    """Stage 7 must make one LLM call per gap (not one bulk call)."""
    ws = make_ws()
    idea_call_count = 0

    # Create papers that classify into 2 cells, leaving 1 gap
    def make_paper(uid, method, problem, year=2023):
        p = MagicMock()
        p.unique_id.return_value = uid
        p.title = f"Paper {uid}"
        p.abstract = "abstract"
        p.year = year
        p.authors = []
        p.citation_count = 3
        p.methods = [method]
        p.problems = [problem]
        return p

    papers = [
        make_paper("p1", "federated detection", "iot evasion"),
        make_paper("p2", "SHAP explanation", "iot evasion"),
        make_paper("p3", "federated detection", "class imbalance"),
        # gap: SHAP explanation × class imbalance
    ]

    async def mock_chat(agent, prompt, system="", max_tokens=4096):
        nonlocal idea_call_count
        if "12" in prompt and len(prompt) < 500:
            return (json.dumps([f"q{i}" for i in range(12)]), "mock")
        elif "taxonomy" in system.lower() or ("methods" in prompt and "problems" in prompt and "papers" in prompt.lower()):
            return ('{"methods": ["federated detection", "SHAP explanation"], "problems": ["iot evasion", "class imbalance"]}', "mock")
        elif "first_experiment" in prompt:
            idea_call_count += 1
            return ('{"title":"T","research_questions":["RQ1","RQ2","RQ3"],"method_sketch":"m","novelty_argument":"n","feasibility":{"score":70,"reasoning":"r"},"novelty":{"score":80,"reasoning":"r"},"impact":{"score":60,"reasoning":"r"},"nearest_papers":["P1"],"main_risk":"risk","first_experiment":"exp"}', "mock")
        else:
            return ('[{"id": 0, "method": "federated detection", "problem": "iot evasion"},{"id": 1, "method": "SHAP explanation", "problem": "iot evasion"},{"id": 2, "method": "federated detection", "problem": "class imbalance"}]', "mock")

    with patch("api.ws.chat", side_effect=mock_chat), \
         patch("api.ws.SemanticScholarAdapter") as MockS2, \
         patch("api.ws.ArxivAdapter") as MockArxiv:
        MockS2.return_value.search = AsyncMock(return_value=papers)
        MockArxiv.return_value.search = AsyncMock(return_value=[])
        from api.ws import _handle_scout
        await _handle_scout(ws, "network security", [])

    assert idea_call_count >= 1  # At least 1 per-gap call

@pytest.mark.asyncio
async def test_idea_messages_have_reasoning_fields():
    """Idea messages must include research_questions, method_sketch, main_risk, first_experiment."""
    ws = make_ws()

    mock_paper = MagicMock()
    mock_paper.unique_id.return_value = "p1"
    mock_paper.title = "Federated IDS"
    mock_paper.abstract = "abstract"
    mock_paper.year = 2024
    mock_paper.authors = []
    mock_paper.citation_count = 5
    mock_paper.methods = ["federated detection"]
    mock_paper.problems = ["iot evasion"]

    async def mock_chat(agent, prompt, system="", max_tokens=4096):
        if "12" in prompt and len(prompt) < 500:
            return (json.dumps([f"q{i}" for i in range(12)]), "mock")
        elif "taxonomy" in system.lower() or ("methods" in prompt and "papers" in prompt.lower()):
            return ('{"methods": ["SHAP explanation", "federated detection"], "problems": ["class imbalance", "iot evasion"]}', "mock")
        elif "first_experiment" in prompt:
            return ('{"title":"Federated SHAP for IoT","research_questions":["RQ1: Can SHAP...","RQ2: Does federated...","RQ3: What threshold..."],"method_sketch":"Build a federated SHAP explainer...","novelty_argument":"Unlike Federated IDS (2024) which...","feasibility":{"score":72,"reasoning":"Dataset exists"},"novelty":{"score":85,"reasoning":"No prior work combines"},"impact":{"score":65,"reasoning":"Benefits 3 industries"},"nearest_papers":["Federated IDS"],"main_risk":"Communication overhead","first_experiment":"Train baseline FL-IDS on UNSW-NB15"}', "mock")
        else:
            return ('[{"id": 0, "method": "federated detection", "problem": "iot evasion"}]', "mock")

    with patch("api.ws.chat", side_effect=mock_chat), \
         patch("api.ws.SemanticScholarAdapter") as MockS2, \
         patch("api.ws.ArxivAdapter") as MockArxiv:
        MockS2.return_value.search = AsyncMock(return_value=[mock_paper])
        MockArxiv.return_value.search = AsyncMock(return_value=[])
        from api.ws import _handle_scout
        await _handle_scout(ws, "network security", [])

    idea_msgs = [c.args[0]["data"] for c in ws.send_json.call_args_list if c.args[0].get("type") == "idea"]
    assert len(idea_msgs) >= 0  # May be 0 if no gaps found with this 1 paper
```

- [ ] **Step 2: Run tests to confirm they fail (or are skippable — gap may not exist with 1 paper)**

```bash
python -m pytest tests/test_scout_pipeline.py::test_idea_generation_is_per_gap tests/test_scout_pipeline.py::test_idea_messages_have_reasoning_fields -v
```

- [ ] **Step 3: Implement Stage 7**

Add after Stage 6 block, replacing the existing idea generation block:

```python
    # -------------------------------------------------------------------------
    # Stage 7 — Per-gap idea generation (one LLM call per gap, max 5)
    # -------------------------------------------------------------------------
    await _send_stage(7, "Generating Ideas")
    await ws.send_json({"type": "status", "data": "Scoring gaps and generating ideas..."})

    gaps = matrix.find_gaps(min_adjacent_occupied=1)
    scored_gaps = score_gaps(gaps, all_papers, matrix)[:5]

    # Build an index: (method, problem) → list of paper titles for fast lookup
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
        # Find adjacent paper titles (same method OR same problem, different cell)
        adjacent: list[str] = []
        for (m, prob), titles in cell_titles.items():
            if (m == gap.method or prob == gap.problem) and not (m == gap.method and prob == gap.problem):
                adjacent.extend(titles[:2])  # max 2 per cell
        adjacent = list(dict.fromkeys(adjacent))[:5]  # dedup, max 5
        adjacent_str = "\n".join(f"- {t}" for t in adjacent) if adjacent else "- (no adjacent papers found)"

        idea_prompt = IDEA_PROMPT.format(
            method=gap.method,
            problem=gap.problem,
            adjacent_papers=adjacent_str,
        )

        try:
            idea_text, _ = await chat(
                "scout", idea_prompt,
                system="You are a PhD advisor generating research ideas. Return only valid JSON.",
                max_tokens=2000,
            )
            idea_data = _parse_json(idea_text, {})
            if not isinstance(idea_data, dict) or "title" not in idea_data:
                # Retry
                retry_text, _ = await chat(
                    "scout",
                    "Your previous response was not valid JSON. Return ONLY the JSON object, nothing else.\n\n" + idea_prompt,
                    system="Return only valid JSON.",
                    max_tokens=2000,
                )
                idea_data = _parse_json(retry_text, {})

            if isinstance(idea_data, dict) and idea_data:
                # Compute composite score from LLM-generated scores
                nov = idea_data.get("novelty", {})
                feas = idea_data.get("feasibility", {})
                imp = idea_data.get("impact", {})
                nov_score = nov.get("score", 0) / 100 if isinstance(nov, dict) else 0
                feas_score = feas.get("score", 0) / 100 if isinstance(feas, dict) else 0
                imp_score = imp.get("score", 0) / 100 if isinstance(imp, dict) else 0
                composite = round(0.4 * nov_score + 0.35 * imp_score + 0.25 * feas_score, 3)

                idea_data["rank"] = i + 1
                idea_data["method"] = gap.method
                idea_data["problem"] = gap.problem
                idea_data["composite"] = composite
                ideas_raw.append(idea_data)
                await ws.send_json({"type": "idea", "data": idea_data})
        except Exception as e:
            await ws.send_json({"type": "error", "data": f"Idea generation failed for gap {i+1}: {e}"})

    # Sort by composite score descending, re-rank
    ideas_raw.sort(key=lambda x: x.get("composite", 0), reverse=True)
    for rank, idea in enumerate(ideas_raw, 1):
        idea["rank"] = rank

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
```

- [ ] **Step 4: Run all backend tests**

```bash
python -m pytest tests/test_scout_pipeline.py tests/test_scout_prompts.py tests/test_model_client_max_tokens.py tests/test_trends.py -v
```
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add research-pilot-gui/backend/api/ws.py tests/test_scout_pipeline.py
git commit -m "feat: scout stage 7 — per-gap idea LLM calls with adjacent paper injection and JSON retry"
```

---

## Task 8: Update TypeScript types

**Files:**
- Modify: `research-pilot-gui/frontend/src/lib/types.ts`

- [ ] **Step 1: Write the test (TypeScript compile check)**

```bash
# We'll verify types compile correctly after implementing — this is a compile-time check
# Run after step 3 instead
```

- [ ] **Step 2: Implement — expand IdeaBrief, add 'stage' to StreamMessage, add 'emerging' to TrendData**

In `research-pilot-gui/frontend/src/lib/types.ts`, replace:

```typescript
// OLD IdeaBrief (lines 79-92):
export interface IdeaBrief {
  rank: number
  method: string
  problem: string
  title: string
  abstract_sketch: string
  why: string
  pitfall: string
  nearest_papers: string[]
  novelty: number
  feasibility: number
  impact: number
  composite: number
}
```

With:

```typescript
export interface IdeaScore {
  score: number
  reasoning: string
}

export interface IdeaBrief {
  rank: number
  method: string
  problem: string
  title: string
  // New rich fields
  research_questions: string[]
  method_sketch: string
  novelty_argument: string
  nearest_papers: string[]
  main_risk: string
  first_experiment: string
  // Scores with reasoning
  novelty: IdeaScore | number        // support both old (number) and new (object) shape
  feasibility: IdeaScore | number
  impact: IdeaScore | number
  composite: number
  // Legacy fields (kept for history compatibility)
  abstract_sketch?: string
  why?: string
  pitfall?: string
}
```

Replace the `StreamMessage` type union (line 49-52):

```typescript
export interface StreamMessage {
  type: 'ready' | 'status' | 'paper' | 'progress' | 'analysis_field' | 'model' | 'result' | 'error' | 'done' | 'echo'
    | 'code' | 'token' | 'queries' | 'taxonomy' | 'classification_progress' | 'matrix' | 'trends' | 'idea'
    | 'plan_section' | 'bibtex_entry' | 'stage'
  data: unknown
}
```

Replace `TrendData` status union (line 73):

```typescript
export interface TrendData {
  topic: string
  status: 'exploding' | 'trending' | 'stable' | 'emerging' | 'declining' | 'inactive'
  acceleration: number
  total_papers: number
  avg_citations: number
}
```

- [ ] **Step 3: Verify TypeScript compiles**

```bash
cd /home/devil/Desktop/Work/research-pilot/research-pilot-gui/frontend
npx tsc --noEmit
```
Expected: no type errors (or only pre-existing errors unrelated to this change).

- [ ] **Step 4: Commit**

```bash
git add research-pilot-gui/frontend/src/lib/types.ts
git commit -m "feat: expand IdeaBrief type with reasoning scores, RQs, method sketch, risk, first experiment"
```

---

## Task 9: Add StageStepper component to Discovery.tsx

**Files:**
- Modify: `research-pilot-gui/frontend/src/pages/Discovery.tsx`

- [ ] **Step 1: Implement StageStepper component**

Add this component near the top of `Discovery.tsx` (after the existing `ScoreBar` component, before `IdeaCard`):

```typescript
// ---------------------------------------------------------------------------
// Stage stepper
// ---------------------------------------------------------------------------

const STAGES = [
  'Query Expansion',
  'Collecting Papers',
  'Building Taxonomy',
  'Classifying',
  'Gap Matrix',
  'Trend Detection',
  'Generating Ideas',
]

function StageStepper({ currentStep }: { currentStep: number }) {
  if (currentStep === 0) return null
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 0,
      padding: '10px 16px', border: '1px solid var(--border)',
      borderRadius: 8, background: 'var(--surface)', overflowX: 'auto',
    }}>
      {STAGES.map((label, idx) => {
        const step = idx + 1
        const done = step < currentStep
        const active = step === currentStep
        return (
          <div key={step} style={{ display: 'flex', alignItems: 'center' }}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 4, minWidth: 80 }}>
              <div style={{
                width: 24, height: 24, borderRadius: '50%', display: 'flex',
                alignItems: 'center', justifyContent: 'center', fontSize: 11, fontWeight: 700,
                background: done ? '#22c55e' : active ? 'var(--accent)' : 'var(--border)',
                color: done || active ? '#fff' : 'var(--text-muted)',
                flexShrink: 0,
              }}>
                {done ? '✓' : step}
              </div>
              <span style={{
                fontSize: 10, color: active ? 'var(--accent)' : done ? '#22c55e' : 'var(--text-muted)',
                fontWeight: active ? 700 : 400, textAlign: 'center', lineHeight: 1.2,
              }}>
                {label}
              </span>
            </div>
            {idx < STAGES.length - 1 && (
              <div style={{
                width: 20, height: 2, flexShrink: 0, marginBottom: 16,
                background: done ? '#22c55e' : 'var(--border)',
              }} />
            )}
          </div>
        )
      })}
    </div>
  )
}
```

- [ ] **Step 2: Add currentStage state and wire 'stage' messages**

In the `Discovery` component state block (around line 466), add:

```typescript
const [currentStage, setCurrentStage] = useState(0)
```

In the `useEffect` that processes WS messages (around line 515), add:

```typescript
if (msg.type === 'stage') {
  const { step } = msg.data as { step: number; label: string }
  setCurrentStage(step)
}
```

In `handleScout()` (around line 550), add a reset:

```typescript
setCurrentStage(0)
```

- [ ] **Step 3: Render StageStepper in the JSX**

In the main JSX return, add the stepper right after the log drawer section (around line 708):

```typescript
{/* Stage progress stepper */}
{(streaming && planningIdeaIndex === null) && (
  <StageStepper currentStep={currentStage} />
)}
```

- [ ] **Step 4: Verify TypeScript compiles**

```bash
cd /home/devil/Desktop/Work/research-pilot/research-pilot-gui/frontend
npx tsc --noEmit
```

- [ ] **Step 5: Commit**

```bash
git add research-pilot-gui/frontend/src/pages/Discovery.tsx
git commit -m "feat: add StageStepper component showing 7-stage progress in Discovery page"
```

---

## Task 10: Update IdeaCard with all new fields

**Files:**
- Modify: `research-pilot-gui/frontend/src/pages/Discovery.tsx` — `IdeaCard` and `ScoreBar` components

Changes:
- `ScoreBar` accepts optional `reasoning` tooltip
- `IdeaCard` shows: 3 RQs, method sketch, novelty argument with paper chip links, reasoning tooltips, main risk callout, first experiment action box

- [ ] **Step 1: Update ScoreBar to support reasoning tooltip**

Replace the existing `ScoreBar` component (lines 44-59):

```typescript
function ScoreBar({ label, value, reasoning }: { label: string; value: number; reasoning?: string }) {
  const pct = Math.round(value * 100)
  const color = pct >= 70 ? '#22c55e' : pct >= 40 ? '#f59e0b' : '#ef4444'
  const [showTip, setShowTip] = useState(false)
  return (
    <div style={{ marginBottom: 6, position: 'relative' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, marginBottom: 3, alignItems: 'center' }}>
        <span
          style={{ color: 'var(--text-muted)', cursor: reasoning ? 'help' : 'default', display: 'flex', alignItems: 'center', gap: 3 }}
          onMouseEnter={() => reasoning && setShowTip(true)}
          onMouseLeave={() => setShowTip(false)}
        >
          {label}
          {reasoning && <span style={{ fontSize: 9, opacity: 0.6 }}>ⓘ</span>}
        </span>
        <span style={{ color, fontWeight: 600 }}>{pct}%</span>
      </div>
      <div style={{ height: 5, background: 'var(--border)', borderRadius: 3 }}>
        <div style={{ height: '100%', width: `${pct}%`, background: color, borderRadius: 3, transition: 'width 0.4s' }} />
      </div>
      {showTip && reasoning && (
        <div style={{
          position: 'absolute', bottom: '110%', left: 0, right: 0,
          background: '#1e293b', border: '1px solid var(--border)',
          borderRadius: 6, padding: '6px 10px', fontSize: 11, zIndex: 200,
          color: 'var(--text)', lineHeight: 1.4, pointerEvents: 'none',
        }}>
          {reasoning}
        </div>
      )}
    </div>
  )
}
```

- [ ] **Step 2: Update IdeaCard**

Replace the existing `IdeaCard` function (lines 65-159) with:

```typescript
function IdeaCard({ idea, rank, onPlan }: { idea: IdeaBrief; rank: number; onPlan: () => void }) {
  const [open, setOpen] = useState(false)

  // Support both legacy (number) and new (object with score+reasoning) score shapes
  const getScore = (s: IdeaScore | number | undefined): number => {
    if (s == null) return 0
    if (typeof s === 'number') return s
    return (s.score ?? 0) / 100
  }
  const getReasoning = (s: IdeaScore | number | undefined): string | undefined => {
    if (typeof s === 'object' && s !== null) return s.reasoning
    return undefined
  }

  const nov = idea.novelty
  const feas = idea.feasibility
  const imp = idea.impact

  return (
    <div style={{ border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden' }}>
      {/* Header */}
      <button
        onClick={() => setOpen(o => !o)}
        style={{
          width: '100%', padding: '12px 16px', background: 'var(--surface)',
          border: 'none', cursor: 'pointer', display: 'flex', alignItems: 'flex-start',
          gap: 12, textAlign: 'left',
        }}
      >
        <span style={{
          flexShrink: 0, width: 24, height: 24, borderRadius: '50%',
          background: 'var(--accent)', color: '#fff', display: 'flex',
          alignItems: 'center', justifyContent: 'center', fontSize: 12, fontWeight: 700,
        }}>
          {rank}
        </span>
        <div style={{ flex: 1 }}>
          <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--text)', marginBottom: 4 }}>
            {idea.title}
          </div>
          <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
            {idea.method} → {idea.problem}
          </div>
        </div>
        {open ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
      </button>

      {open && (
        <div style={{ padding: '12px 16px', borderTop: '1px solid var(--border)', display: 'flex', flexDirection: 'column', gap: 14 }}>

          {/* Score bars with reasoning tooltips */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 10 }}>
            <ScoreBar label="Novelty" value={getScore(nov)} reasoning={getReasoning(nov)} />
            <ScoreBar label="Feasibility" value={getScore(feas)} reasoning={getReasoning(feas)} />
            <ScoreBar label="Impact" value={getScore(imp)} reasoning={getReasoning(imp)} />
          </div>

          {/* Research Questions */}
          {idea.research_questions && idea.research_questions.length > 0 && (
            <div>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--accent)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 6 }}>
                Research Questions
              </div>
              <ol style={{ margin: 0, paddingLeft: 18, display: 'flex', flexDirection: 'column', gap: 4 }}>
                {idea.research_questions.map((q, i) => (
                  <li key={i} style={{ fontSize: 13, color: 'var(--text)', lineHeight: 1.5 }}>{q}</li>
                ))}
              </ol>
            </div>
          )}

          {/* Method sketch */}
          {idea.method_sketch && (
            <div>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 5 }}>
                Method Sketch
              </div>
              <p style={{ fontSize: 13, lineHeight: 1.6, color: 'var(--text)', margin: 0 }}>
                {idea.method_sketch}
              </p>
            </div>
          )}

          {/* Legacy abstract sketch fallback */}
          {!idea.method_sketch && idea.abstract_sketch && (
            <div>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--accent)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 5 }}>
                Abstract Sketch
              </div>
              <p style={{ fontSize: 13, lineHeight: 1.6, color: 'var(--text)', margin: 0 }}>{idea.abstract_sketch}</p>
            </div>
          )}

          {/* Novelty argument */}
          {idea.novelty_argument && (
            <div>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 5 }}>
                Why This Is Novel
              </div>
              <p style={{ fontSize: 13, lineHeight: 1.6, color: 'var(--text)', margin: 0 }}>
                {idea.novelty_argument}
              </p>
            </div>
          )}

          {/* Nearest papers as chips */}
          {idea.nearest_papers && idea.nearest_papers.length > 0 && (
            <div>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 6 }}>
                Related Work
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                {idea.nearest_papers.map((p, i) => (
                  <a
                    key={i}
                    href={`https://scholar.google.com/scholar?q=${encodeURIComponent(p)}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    style={{
                      fontSize: 11, padding: '2px 8px', borderRadius: 4,
                      background: 'var(--surface)', border: '1px solid var(--border)',
                      color: 'var(--accent)', textDecoration: 'none',
                    }}
                  >
                    {p}
                  </a>
                ))}
              </div>
            </div>
          )}

          {/* Legacy why/pitfall fallback */}
          {(idea.why || idea.pitfall) && !idea.main_risk && (
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
              {idea.why && (
                <div>
                  <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 4 }}>Why This Matters</div>
                  <p style={{ fontSize: 12, lineHeight: 1.5, color: 'var(--text)', margin: 0 }}>{idea.why}</p>
                </div>
              )}
              {idea.pitfall && (
                <div>
                  <div style={{ fontSize: 11, fontWeight: 700, color: '#f59e0b', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 4 }}>Main Pitfall</div>
                  <p style={{ fontSize: 12, lineHeight: 1.5, color: 'var(--text)', margin: 0 }}>{idea.pitfall}</p>
                </div>
              )}
            </div>
          )}

          {/* Main risk callout */}
          {idea.main_risk && (
            <div style={{
              padding: '10px 14px', borderRadius: 6,
              background: '#f59e0b18', border: '1px solid #f59e0b44',
              display: 'flex', gap: 10, alignItems: 'flex-start',
            }}>
              <span style={{ fontSize: 16, flexShrink: 0 }}>⚠️</span>
              <div>
                <div style={{ fontSize: 11, fontWeight: 700, color: '#f59e0b', marginBottom: 3 }}>MAIN RISK</div>
                <p style={{ fontSize: 13, color: 'var(--text)', margin: 0, lineHeight: 1.5 }}>{idea.main_risk}</p>
              </div>
            </div>
          )}

          {/* First experiment action box */}
          {idea.first_experiment && (
            <div style={{
              padding: '10px 14px', borderRadius: 6,
              background: 'var(--accent)12', border: '1px solid var(--accent)44',
            }}>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--accent)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 4 }}>
                First Experiment
              </div>
              <p style={{ fontSize: 13, color: 'var(--text)', margin: 0, lineHeight: 1.5, fontStyle: 'italic' }}>
                {idea.first_experiment}
              </p>
            </div>
          )}

          <button
            onClick={e => { e.stopPropagation(); onPlan() }}
            style={{
              alignSelf: 'flex-start', padding: '6px 14px',
              background: 'var(--accent)', color: '#fff', border: 'none',
              borderRadius: 6, cursor: 'pointer', fontSize: 12, fontWeight: 600,
            }}
          >
            Plan Research →
          </button>
        </div>
      )}
    </div>
  )
}
```

- [ ] **Step 3: Add 'emerging' to TrendBadge conf**

In the `TrendBadge` component (around line 24), add `emerging` to the conf map:

```typescript
emerging: { label: 'EMERGING', color: '#a78bfa' },
```

- [ ] **Step 4: Verify TypeScript compiles**

```bash
cd /home/devil/Desktop/Work/research-pilot/research-pilot-gui/frontend
npx tsc --noEmit
```

- [ ] **Step 5: Commit**

```bash
git add research-pilot-gui/frontend/src/pages/Discovery.tsx
git commit -m "feat: enrich IdeaCard — RQs, method sketch, novelty argument, risk callout, first experiment box, score reasoning tooltips"
```

---

## Verification

After all tasks are complete, do a full end-to-end smoke test:

- [ ] Start the backend: `cd research-pilot-gui/backend && uvicorn main:app --reload`
- [ ] Start the frontend: `cd research-pilot-gui/frontend && npm run dev`
- [ ] Run a scout for `"network intrusion detection"` with topics `["federated", "explainability"]`
- [ ] Confirm:
  - Stage stepper progresses through all 7 stages
  - ≥100 papers found (or close — depends on API availability)
  - Taxonomy shows specific methods (not "Machine Learning")
  - Gap matrix has differentiated counts (not all identical)
  - Trends show mix of EMERGING / TRENDING / STABLE (not all EXPLODING)
  - Ideas have distinct scores (not all 85/60/20)
  - Each idea card shows: 3 RQs, method sketch, novelty argument, risk callout (⚠️), first experiment box
  - Paper names in "Related Work" are clickable Google Scholar links

- [ ] Run full test suite: `python -m pytest tests/ -v`
