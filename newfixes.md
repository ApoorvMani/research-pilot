# ResearchPilot — New Fixes Spec v1.0

## What This Covers

Four interconnected fixes to the Discovery/Scout pipeline:

1. **AI Chatbox** — global sidebar chat + discovery-specific briefing that generates a structured Research Brief before scouting
2. **Validate Mode** — idea-first pipeline skill: user describes an idea → novelty check → decompose → focused gap matrix → strengthen + plan. Cheap (~8-12k tokens). Optionally feeds into a full scout.
3. **Token Optimization** — two-pass classification, compressed inter-stage data, smarter prompts to cut ~67% of token usage
4. **Smarter Query Expansion** — Research Brief-aware queries that hit the user's actual niche instead of scattershot combinations

These are NOT independent features. The chatbox has two skills (explore + validate). Validate mode is cheap and focused. Explore mode uses the token optimizations and smarter queries. Validate can optionally hand off to explore. Build them together.

---

## 1. AI Chatbox

### 1.1 Architecture: Two Layers

The chatbox exists in two forms:

**Global Sidebar Chat** — accessible from any page via a floating button or sidebar toggle. This is for general research conversation: brainstorming ideas, asking about methodology, discussing papers. It maintains a persistent **Research Memory** across sessions — the user's research interests, domain expertise, ongoing projects, preferred venues, etc.

**Discovery Chat** — embedded in the Discovery page, appears BEFORE the scout input. This is a focused pre-scout conversation where the user describes what they're looking for. The output is a structured **Research Brief** JSON that feeds directly into the pipeline.

Both use the same backend chat endpoint, but with different system prompts and different context injection.

### 1.2 Research Memory (Global, Persistent)

Stored in SQLite. Updated after every global chat conversation via a background extraction call.

```python
# backend/models/memory.py

@dataclass
class ResearchMemory:
    """Persistent research context built from chat conversations."""
    
    # Core identity
    research_domains: list[str]        # ["cybersecurity", "AI/ML", "CPS"]
    expertise_level: str               # "msc_student" | "phd" | "postdoc" | "faculty"
    institution: str                   # "Newcastle University"
    
    # Research interests (accumulated over time)
    active_topics: list[dict]          # [{"topic": "LLM adversarial attacks on CPS IDS", "added": "2026-03-20", "priority": "high"}]
    known_papers: list[dict]           # [{"title": "...", "bibtex_key": "...", "relationship": "own_work|key_reference|baseline"}]
    preferred_venues: list[str]        # ["IEEE TDSC", "USENIX Security", "ACM CCS"]
    
    # Constraints
    compute_resources: str             # "local machine, no cloud"
    budget: str                        # "Claude Pro only, no extra API"
    time_constraints: str              # "MSc dissertation timeline"
    tools_familiar: list[str]          # ["Python", "Wireshark", "Metasploit", "NetworkX"]
    
    # Exclusions (things user explicitly doesn't want)
    exclude_topics: list[str]          # ["blockchain consensus", "cryptocurrency"]
    exclude_methods: list[str]         # []
    
    # Updated metadata
    last_updated: str
    conversation_count: int
```

**SQLite schema:**

```sql
CREATE TABLE IF NOT EXISTS research_memory (
    id INTEGER PRIMARY KEY DEFAULT 1,  -- singleton row
    data TEXT NOT NULL,                  -- JSON blob of ResearchMemory
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS chat_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_type TEXT NOT NULL,             -- "global" | "discovery"
    scout_id TEXT,                       -- NULL for global, scout session ID for discovery
    messages TEXT NOT NULL,              -- JSON array of {role, content, timestamp}
    research_brief TEXT,                 -- JSON of ResearchBrief if generated (discovery only)
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### 1.3 Research Brief (Per-Scout, Generated from Discovery Chat)

The key output of the Discovery Chat. This is what makes everything else work.

```python
# backend/models/brief.py

@dataclass
class ResearchBrief:
    """Structured research context generated from Discovery Chat.
    Feeds into query expansion, classification filtering, and all downstream stages."""
    
    # What the user is looking for
    core_topic: str                     # "LLM-generated adversarial traffic to evade CPS IDS"
    specific_niche: str                 # "Using digital twin environments to generate realistic attack patterns"
    key_intersections: list[str]        # ["adversarial ML + CPS security", "XAI + IDS evasion detection"]
    contribution_type: str              # "novel_method" | "benchmark" | "survey" | "framework" | "empirical_study"
    
    # Search guidance
    must_include_terms: list[str]       # ["digital twin", "CPS", "intrusion detection", "adversarial"]
    should_include_terms: list[str]     # ["XAI", "SHAP", "concept drift", "evasion"]
    exclude_terms: list[str]            # ["blockchain", "cryptocurrency", "IoT home devices"]
    known_relevant_papers: list[str]    # Titles or keys of papers user already knows about
    target_year_range: dict             # {"from": 2022, "to": 2026}
    
    # Relevance criteria (for filtering)
    relevance_criteria: str             # Natural language: "Paper must involve EITHER adversarial attacks on network IDS OR XAI explanations of IDS decisions, ideally in CPS/SCADA context"
    
    # User constraints (pulled from Research Memory + chat)
    compute: str
    timeline: str
    target_venues: list[str]
    
    # Metadata
    generated_from_chat: str            # chat_history.id
    confidence: float                   # 0-1, how well the chat converged on a clear brief
```

### 1.4 Backend Endpoints

```python
# backend/routers/chat.py

from fastapi import APIRouter, WebSocket
import json

router = APIRouter(prefix="/api/chat", tags=["chat"])

# --- REST endpoints ---

@router.get("/memory")
async def get_research_memory():
    """Return the current persistent Research Memory."""
    # Returns ResearchMemory JSON from SQLite
    pass

@router.put("/memory")
async def update_research_memory(updates: dict):
    """Manually edit Research Memory fields."""
    # User can directly edit their memory from Settings or chat
    pass

@router.get("/history")
async def get_chat_history(chat_type: str = None, limit: int = 20):
    """List past chat sessions. Filter by type: 'global' or 'discovery'."""
    pass

@router.get("/history/{chat_id}")
async def get_chat_session(chat_id: int):
    """Get full message history for a specific chat session."""
    pass

@router.get("/brief/{scout_id}")
async def get_research_brief(scout_id: str):
    """Get the Research Brief generated for a specific scout run."""
    pass


# --- WebSocket endpoint for live chat ---

@router.websocket("/ws")
async def chat_websocket(websocket: WebSocket):
    """
    Live chat WebSocket. Handles both global and discovery chat.
    
    Client sends:
    {
        "type": "message",
        "chat_type": "global" | "discovery",
        "chat_id": null | int,           # null = new conversation, int = continue existing
        "scout_id": null | str,           # only for discovery chat
        "content": "user message text"
    }
    
    Server streams back:
    {"type": "token", "content": "partial response text"}
    {"type": "done", "content": "full response", "chat_id": 123}
    {"type": "brief_ready", "brief": {...ResearchBrief JSON...}}  # discovery chat only
    {"type": "brief_update", "brief": {...partial brief...}}       # live brief preview
    {"type": "memory_updated", "fields": ["active_topics"]}        # after global chat memory extraction
    {"type": "error", "content": "error message"}
    """
    await websocket.accept()
    
    while True:
        data = json.loads(await websocket.receive_text())
        
        if data["chat_type"] == "global":
            await handle_global_chat(websocket, data)
        elif data["chat_type"] == "discovery":
            await handle_discovery_chat(websocket, data)


async def handle_global_chat(websocket, data):
    """
    General research conversation. After each exchange:
    1. Stream the AI response
    2. In background, extract any new research context → update ResearchMemory
    """
    # Load existing conversation if chat_id provided
    history = load_chat_history(data.get("chat_id"))
    memory = load_research_memory()
    
    system_prompt = GLOBAL_CHAT_SYSTEM_PROMPT.format(
        memory=json.dumps(memory, default=str),
        history_summary=summarize_history(history) if len(history) > 10 else ""
    )
    
    # Add user message to history
    history.append({"role": "user", "content": data["content"]})
    
    # Stream response via AI cascade
    response = await stream_ai_response(
        websocket=websocket,
        system=system_prompt,
        messages=history,
        model_preference="fast"  # Use flash/small model for chat
    )
    
    # Save to history
    history.append({"role": "assistant", "content": response})
    chat_id = save_chat_history("global", history, data.get("chat_id"))
    
    # Background: extract research context updates
    memory_updates = await extract_memory_updates(history[-2:], memory)
    if memory_updates:
        update_research_memory(memory_updates)
        await websocket.send_json({"type": "memory_updated", "fields": list(memory_updates.keys())})
    
    await websocket.send_json({"type": "done", "content": response, "chat_id": chat_id})


async def handle_discovery_chat(websocket, data):
    """
    Pre-scout conversation. Builds a Research Brief progressively.
    After enough context is gathered, offers to generate the brief.
    
    The AI in this mode:
    1. Asks clarifying questions about what the user wants to explore
    2. Suggests intersections and angles
    3. Shows a live-updating brief preview
    4. When ready, generates the final ResearchBrief JSON
    """
    history = load_chat_history(data.get("chat_id"))
    memory = load_research_memory()
    
    # Include any partial brief built so far
    partial_brief = extract_partial_brief(history) if history else None
    
    system_prompt = DISCOVERY_CHAT_SYSTEM_PROMPT.format(
        memory=json.dumps(memory, default=str),
        partial_brief=json.dumps(partial_brief, default=str) if partial_brief else "None yet",
        scout_id=data.get("scout_id", "new")
    )
    
    history.append({"role": "user", "content": data["content"]})
    
    response = await stream_ai_response(
        websocket=websocket,
        system=system_prompt,
        messages=history,
        model_preference="fast"
    )
    
    history.append({"role": "assistant", "content": response})
    chat_id = save_chat_history("discovery", history, data.get("chat_id"), data.get("scout_id"))
    
    # Check if brief is ready (AI includes a JSON block when it thinks it has enough info)
    brief = try_extract_brief(response)
    if brief:
        save_research_brief(data.get("scout_id"), brief)
        await websocket.send_json({"type": "brief_ready", "brief": brief})
    else:
        # Send partial brief preview (best effort from conversation so far)
        partial = await generate_partial_brief(history, memory)
        if partial:
            await websocket.send_json({"type": "brief_update", "brief": partial})
    
    await websocket.send_json({"type": "done", "content": response, "chat_id": chat_id})
```

### 1.5 System Prompts

```python
# backend/prompts/chat_prompts.py

GLOBAL_CHAT_SYSTEM_PROMPT = """You are ResearchPilot's research assistant. You help the user think through 
research ideas, methodology questions, and academic strategy.

RESEARCH MEMORY (what you know about this user):
{memory}

{history_summary}

RULES:
- Be conversational but substantive. This isn't a search engine — think WITH the user.
- If the user mentions new research interests, papers, or constraints, note them naturally.
  The system will extract these into persistent memory automatically.
- If the user is exploring a vague idea, help them sharpen it by asking about:
  1. What specific PROBLEM they want to solve
  2. What METHOD angle they're considering
  3. What makes their approach DIFFERENT from existing work
  4. What CONSTRAINTS they have (compute, data, timeline)
- You can suggest papers, methods, and venues based on your knowledge.
- Keep responses concise. 2-4 paragraphs max unless the user asks for detail.
- Never fabricate paper titles or citations. Say "I think there's work on X but I'd need to verify" 
  rather than inventing a fake reference.
"""

DISCOVERY_CHAT_SYSTEM_PROMPT = """You are ResearchPilot's Discovery Briefing assistant. Your job is to have 
a focused conversation that produces a structured Research Brief for the scout pipeline.

RESEARCH MEMORY (persistent context about this user):
{memory}

CURRENT BRIEF STATE:
{partial_brief}

SCOUT SESSION: {scout_id}

YOUR GOAL:
Turn the user's research interest into a precise, actionable Research Brief that will guide:
- Which search queries to generate (targeted, not scattershot)
- Which papers to keep vs filter out (relevance criteria)
- What kind of gaps to look for (contribution type)
- What constraints to respect (compute, timeline, venues)

CONVERSATION FLOW:
1. If user gives a broad topic ("CPS security"), ask what SPECIFIC angle interests them
2. If user gives an intersection ("LLM attacks on CPS IDS"), ask about:
   - What's the novel contribution? (new attack method? new defense? new explanation approach?)
   - Any specific methods they want to explore? (digital twin, GAN, XAI, etc.)
   - Any known papers they're building on?
   - What should we EXCLUDE? (helps avoid irrelevant results)
3. As you gather info, show a brief preview in your response like:
   
   **Brief preview:**
   - Core: [one line]
   - Niche: [one line]  
   - Key intersections: [list]
   - Include: [terms]
   - Exclude: [terms]

4. When you have enough for a solid brief (core topic + niche + at least 2 intersections + 
   include/exclude terms), say so and ask if the user wants to generate it.

5. When the user confirms, output the COMPLETE brief as a JSON block wrapped in 
   ```research_brief ... ``` markers. The system will extract this automatically.

BRIEF GENERATION RULES:
- core_topic: ONE sentence describing the main research area
- specific_niche: ONE sentence describing the exact angle/gap being explored
- key_intersections: 2-5 field intersections (e.g., "adversarial ML + CPS security")
- contribution_type: one of "novel_method", "benchmark", "survey", "framework", "empirical_study"
- must_include_terms: 4-8 terms that MUST appear in relevant papers
- should_include_terms: 4-8 terms that are nice-to-have
- exclude_terms: terms that indicate a paper is OFF-TOPIC
- relevance_criteria: 1-2 sentences a classifier can use to judge paper relevance

DON'T:
- Don't generate the brief until you have a clear picture
- Don't ask more than 2 questions per message (keep it conversational)
- Don't be overly formal — this is a brainstorming conversation
- Don't suggest running the scout yourself — the user controls when to launch it
"""

MEMORY_EXTRACTION_PROMPT = """Given this recent chat exchange, extract any NEW research context 
that should be remembered for future conversations.

CURRENT MEMORY:
{current_memory}

RECENT EXCHANGE:
{recent_messages}

Extract ONLY genuinely new information. Don't repeat what's already in memory.
If nothing new, return {{}}.

Return JSON with ONLY the fields that have new information:
{{
    "active_topics": [  // new topics mentioned (append, don't replace)
        {{"topic": "...", "priority": "high|medium|low"}}
    ],
    "known_papers": [  // new papers mentioned
        {{"title": "...", "relationship": "own_work|key_reference|baseline"}}
    ],
    "exclude_topics": ["..."],  // things user explicitly doesn't want
    "tools_familiar": ["..."],  // new tools mentioned
    "preferred_venues": ["..."]  // new venue preferences
}}
"""
```

### 1.6 How Chatbox Triggers Scout

Two modes, user chooses per conversation:

**Manual mode (default):**
1. User chats in Discovery Chat → brief is generated
2. Brief appears as a card in the Discovery page above the scout input
3. The scout input auto-fills with the brief's core_topic
4. User clicks "Scout" when ready
5. Pipeline runs with the brief as context

**Auto-launch mode:**
1. User chats in Discovery Chat → brief is generated
2. System asks: "Brief ready — want me to launch the scout now?"
3. If user says yes (or clicks a button), scout auto-starts
4. Brief card + scout progress appear together

Implementation: The `brief_ready` WebSocket message includes a flag `auto_launchable: true`. 
The frontend shows a "Launch Scout" button on the brief card. If user had toggled 
"auto-launch when ready" in settings, it fires automatically.

```python
# In the scout endpoint, accept optional brief
@router.post("/api/discovery/scout")  
async def start_scout(request: ScoutRequest):
    """
    ScoutRequest:
    {
        "domain": "CPS security",
        "topics": ["digital twin", "XAI"],
        "brief_id": "optional - ID of Research Brief to use as context",
        "brief": {... optional inline ResearchBrief JSON ...}
    }
    """
    pass
```

---

### 1.7 Validate Mode (Idea-First Skill)

This is a second skill for the Discovery Chat — not a replacement for the scout, but an **added pipeline** that runs when the user already has an idea. It's cheap (~8-12k tokens total) because it's focused on ONE idea rather than scanning a whole field.

**When it triggers:** The chatbot detects intent from the user's message. If the user says something like "I want to explore gaps in CPS security" → Explore mode (builds a Research Brief, feeds into scout). If the user says "I have an idea — use XAI to explain why an IDS missed an adversarial attack generated by an LLM" → Validate mode.

Detection heuristic (in the system prompt): if the message contains a specific method + specific problem + implies "I want to do this" rather than "find me what to do" → validate mode. When ambiguous, the chatbot asks.

#### 1.7.1 Validate Pipeline (4 steps)

```
User describes idea in chat
    ↓
Step 1: Novelty Search (~2k AI tokens + FREE API calls)
    - Hit Semantic Scholar API with key terms from the idea (free, no AI tokens)
    - Hit arXiv API with key terms (free, no AI tokens)
    - Web search for recent preprints/blog posts on the topic (free via Gemini grounding or scraping)
    - ONE AI call: summarize what was found, assess novelty
    - Output: list of similar papers + novelty assessment (novel / partially novel / already done)
    ↓
Step 2: Decompose Idea (~1.5k tokens)
    - ONE AI call: break the idea into gap matrix dimensions
    - Extract: method(s), problem(s), dataset(s), contribution type
    - Map against found papers: "your method is X, paper A uses X for Y, paper B uses Z for your problem"
    - Output: IdeaDecomposition JSON
    ↓
Step 3: Focused Gap Matrix (~3k tokens)
    - ONE AI call: build a mini matrix around the idea's neighborhood ONLY
    - Only the 3-5 methods and 3-5 problems immediately adjacent to the user's idea
    - Not the entire field — just enough to show where the idea sits
    - Output: mini gap matrix + "your idea fills THIS cell" + nearby occupied cells
    ↓
Step 4: Strengthen + Plan (~3k tokens)
    - ONE AI call: synthesize everything into actionable output
    - Novelty argument: "Unlike [paper A] which does X, your approach does Y"
    - 2-3 Research Questions
    - Method outline (high-level steps, not full experiment design)
    - Rough timeline
    - Key papers to cite
    - Output: ValidateResult JSON
    ↓
[Optional] User clicks "Expand to full scout" → uses ValidateResult as Research Brief for explore mode
```

**Total: 4 AI calls, ~8-12k tokens.** Compare to explore mode at ~50k tokens.

#### 1.7.2 Data Structures

```python
# backend/models/validate.py

@dataclass
class IdeaDecomposition:
    """Step 2 output: the idea broken into gap matrix dimensions."""
    
    idea_statement: str                  # User's original idea (cleaned up)
    methods: list[str]                   # ["XAI/SHAP", "LLM adversarial generation"]
    problems: list[str]                  # ["IDS evasion detection", "attack explanation"]
    datasets: list[str]                  # ["CICIDS2017", "custom CPS traffic"]
    contribution_type: str               # "novel_method" | "framework" | "empirical_study"
    
    # Positioning against found papers
    positioning: list[dict]              # [{"paper": "title", "relationship": "same_method_different_problem", "detail": "..."}]


@dataclass
class ValidateResult:
    """Step 4 output: the full validation result."""
    
    # Idea assessment
    idea_statement: str
    novelty_verdict: str                 # "novel" | "partially_novel" | "already_explored"
    novelty_explanation: str             # 2-3 sentences
    
    # Decomposition
    decomposition: IdeaDecomposition
    
    # Mini gap matrix
    mini_matrix: dict                    # Same format as full matrix but smaller
    idea_cell: dict                      # {"method": "...", "problem": "...", "status": "gap"}
    adjacent_cells: list[dict]           # Nearby occupied cells with paper counts
    
    # Strengthened idea
    novelty_argument: str                # "Unlike [X] which..., your approach..."
    research_questions: list[str]        # ["RQ1: ...", "RQ2: ...", "RQ3: ..."]
    method_outline: list[str]            # ["1. Collect CPS traffic data", "2. Train LLM to generate...", ...]
    timeline_weeks: int
    key_references: list[dict]           # [{"title": "...", "role": "seminal|baseline|adjacent"}]
    
    # Similar papers found
    similar_papers: list[dict]           # From novelty search
    similar_paper_count: int
    
    # Bridge to explore mode
    can_expand_to_scout: bool            # True if there's enough context for a full scout
    suggested_scout_domain: str          # Pre-filled domain for scout
    suggested_scout_topics: list[str]    # Pre-filled topics
    
    # Token tracking
    total_tokens_used: int
```

#### 1.7.3 Backend Endpoint

```python
# backend/routers/validate.py

from fastapi import APIRouter, WebSocket

router = APIRouter(prefix="/api/discovery", tags=["validate"])

@router.websocket("/validate/ws")
async def validate_websocket(websocket: WebSocket):
    """
    Run the validate pipeline via WebSocket for streaming progress.
    
    Client sends:
    {
        "action": "validate",
        "idea": "Use XAI to explain why a CPS IDS missed an LLM-generated adversarial attack",
        "additional_context": "optional extra context from chat",
        "memory": "optional research memory reference"
    }
    
    Server streams:
    {"type": "status", "step": 1, "name": "Novelty Search", "status": "running"}
    {"type": "search_result", "source": "semantic_scholar", "papers_found": 12}
    {"type": "search_result", "source": "arxiv", "papers_found": 8}
    {"type": "novelty_assessment", "verdict": "partially_novel", "explanation": "..."}
    {"type": "status", "step": 2, "name": "Decomposing Idea", "status": "running"}
    {"type": "decomposition", "data": {...IdeaDecomposition...}}
    {"type": "status", "step": 3, "name": "Gap Matrix", "status": "running"}
    {"type": "mini_matrix", "data": {...}}
    {"type": "status", "step": 4, "name": "Research Plan", "status": "running"}
    {"type": "result", "data": {...ValidateResult...}}
    {"type": "done"}
    """
    await websocket.accept()
    data = json.loads(await websocket.receive_text())
    await run_validate_pipeline(websocket, data)
```

#### 1.7.4 Validate Pipeline Implementation

```python
# backend/agents/validate.py

import aiohttp
import json

async def run_validate_pipeline(websocket, data):
    """
    The idea-first validation pipeline. 4 steps, ~8-12k tokens total.
    
    KEY DESIGN PRINCIPLE: Use free API calls for search, AI only for synthesis.
    Semantic Scholar API = free, arXiv API = free, web search = free.
    AI tokens only spent on summarizing/synthesizing what the APIs return.
    """
    
    idea = data["idea"]
    context = data.get("additional_context", "")
    memory = data.get("memory", {})
    
    async def emit(msg_type, msg_data):
        await websocket.send_json({"type": msg_type, **msg_data} if isinstance(msg_data, dict) else {"type": msg_type, "data": msg_data})
    
    # ========== STEP 1: Novelty Search ==========
    # Mostly FREE — API calls to Semantic Scholar + arXiv, minimal AI
    
    await emit("status", {"step": 1, "name": "Novelty Search", "status": "running"})
    
    # Extract key terms from the idea (one cheap AI call, ~500 tokens)
    key_terms = await extract_search_terms(idea)
    # Returns: {"terms": ["XAI IDS evasion", "adversarial CPS intrusion detection", "LLM attack generation"], 
    #           "semantic_scholar_queries": [...], "arxiv_queries": [...]}
    
    # Hit Semantic Scholar API (FREE, no AI tokens)
    s2_papers = []
    for query in key_terms["semantic_scholar_queries"]:
        results = await search_semantic_scholar(query, limit=10)
        s2_papers.extend(results)
        await emit("search_result", {"source": "semantic_scholar", "query": query, "found": len(results)})
    
    # Hit arXiv API (FREE, no AI tokens)
    arxiv_papers = []
    for query in key_terms["arxiv_queries"]:
        results = await search_arxiv(query, max_results=10)
        arxiv_papers.extend(results)
        await emit("search_result", {"source": "arxiv", "query": query, "found": len(results)})
    
    # Deduplicate across sources
    all_found = deduplicate_simple(s2_papers + arxiv_papers)
    
    # ONE AI call: assess novelty against found papers (~1.5k tokens)
    novelty = await assess_novelty(idea, all_found)
    # Returns: {"verdict": "partially_novel", "explanation": "...", "closest_papers": [...], "differentiation": "..."}
    
    await emit("novelty_assessment", novelty)
    
    # ========== STEP 2: Decompose Idea ==========
    # ONE AI call (~1.5k tokens)
    
    await emit("status", {"step": 2, "name": "Decomposing Idea", "status": "running"})
    
    decomposition = await decompose_idea(idea, all_found, context)
    
    await emit("decomposition", {"data": decomposition})
    
    # ========== STEP 3: Focused Gap Matrix ==========
    # ONE AI call (~3k tokens) — only the immediate neighborhood
    
    await emit("status", {"step": 3, "name": "Focused Gap Matrix", "status": "running"})
    
    mini_matrix = await build_focused_matrix(decomposition, all_found)
    
    await emit("mini_matrix", {"data": mini_matrix})
    
    # ========== STEP 4: Strengthen + Plan ==========
    # ONE AI call (~3k tokens)
    
    await emit("status", {"step": 4, "name": "Research Plan", "status": "running"})
    
    result = await strengthen_and_plan(
        idea=idea,
        novelty=novelty,
        decomposition=decomposition,
        mini_matrix=mini_matrix,
        memory=memory
    )
    
    # Add bridge info for optional expansion to full scout
    result["can_expand_to_scout"] = True
    result["suggested_scout_domain"] = decomposition.get("primary_domain", "")
    result["suggested_scout_topics"] = decomposition.get("methods", []) + decomposition.get("problems", [])
    
    await emit("result", {"data": result})
    await emit("done", {})


# --- Step helper functions ---

EXTRACT_TERMS_PROMPT = """Extract search terms from this research idea for querying academic databases.

IDEA: {idea}

Return JSON:
{{
    "terms": ["3-5 key phrases, 2-4 words each"],
    "semantic_scholar_queries": ["2-3 queries optimized for Semantic Scholar"],
    "arxiv_queries": ["2-3 queries optimized for arXiv, include cs.XX categories if relevant"]
}}

Keep queries SHORT (3-5 words). Semantic Scholar works best with concept-level terms.
arXiv works best with specific method names + broad problem areas.
"""

NOVELTY_ASSESSMENT_PROMPT = """Assess the novelty of this research idea against existing work found in academic databases.

IDEA: {idea}

PAPERS FOUND ({count} total, showing top {shown}):
{papers_json}

ASSESS:
1. Has this EXACT combination been done before? (method + problem + context)
2. What's the closest existing work? How does it differ?
3. What's the novel contribution this idea would make?

OUTPUT JSON:
{{
    "verdict": "novel|partially_novel|already_explored",
    "explanation": "2-3 sentences explaining the assessment",
    "closest_papers": [
        {{"title": "...", "similarity": "high|medium|low", "how_it_differs": "one sentence"}}
    ],
    "differentiation": "One sentence: what makes this idea different from all found work",
    "risk_of_scooping": "low|medium|high"
}}

Be HONEST. If the idea has been done, say so. The user benefits more from knowing 
this now than after months of work.
"""

DECOMPOSE_PROMPT = """Break this research idea into structured dimensions for gap matrix analysis.

IDEA: {idea}

SIMILAR PAPERS FOUND:
{similar_papers_summary}

ADDITIONAL CONTEXT: {context}

Extract:
1. Methods: what technical approaches does this idea use? (2-4 items)
2. Problems: what research problems does it address? (2-3 items)  
3. Datasets: what data would be needed? (1-3 items)
4. Contribution type: novel_method | framework | benchmark | empirical_study
5. Positioning: for each similar paper, how does this idea relate?

OUTPUT JSON:
{{
    "methods": ["method1", "method2"],
    "problems": ["problem1", "problem2"],
    "datasets": ["dataset1"],
    "contribution_type": "novel_method",
    "primary_domain": "cybersecurity",
    "positioning": [
        {{"paper": "title", "relationship": "same_method_different_problem|same_problem_different_method|partial_overlap", "detail": "one sentence"}}
    ]
}}
"""

FOCUSED_MATRIX_PROMPT = """Build a focused gap matrix around this specific research idea.

IDEA DECOMPOSITION:
{decomposition_json}

PAPERS FOUND IN THIS NEIGHBORHOOD:
{papers_json}

TASK: Build a SMALL matrix centered on the idea's methods × problems.
Only include methods and problems that are 1-hop away from the idea.
(Same method with nearby problems, or same problem with nearby methods.)

DON'T scan the entire field. Just map the immediate neighborhood.

OUTPUT JSON:
{{
    "methods": ["method1", "method2", "method3"],
    "problems": ["problem1", "problem2", "problem3"],
    "cells": [
        {{"method": "...", "problem": "...", "count": 5, "status": "occupied", "key_paper": "title"}},
        {{"method": "...", "problem": "...", "count": 0, "status": "gap"}}
    ],
    "idea_cell": {{"method": "...", "problem": "...", "status": "gap", "note": "This is where your idea sits"}},
    "insight": "One sentence about what the matrix reveals about this idea's positioning"
}}
"""

STRENGTHEN_AND_PLAN_PROMPT = """Strengthen this research idea and create a lightweight research plan.

IDEA: {idea}

NOVELTY ASSESSMENT:
{novelty_json}

IDEA DECOMPOSITION:
{decomposition_json}

MINI GAP MATRIX:
{matrix_json}

USER CONTEXT:
- Compute: {compute}
- Timeline: {timeline}
- Expertise: {expertise}

TASK: Synthesize everything into an actionable output.

OUTPUT JSON:
{{
    "strengthened_idea": {{
        "title": "Suggested paper title",
        "novelty_argument": "Unlike [paper A] which [X], this work [Y]. The key contribution is [Z].",
        "one_line_pitch": "One sentence elevator pitch"
    }},
    "research_questions": [
        "RQ1: ...",
        "RQ2: ...",
        "RQ3: ..."
    ],
    "method_outline": [
        "Step 1: ...",
        "Step 2: ...",
        "Step 3: ...",
        "Step 4: ...",
        "Step 5: ..."
    ],
    "timeline_weeks": 8,
    "key_references": [
        {{"title": "...", "role": "seminal|baseline|adjacent", "why": "one sentence"}}
    ],
    "risks": ["Risk 1", "Risk 2"],
    "next_steps": ["What to do right now to start"]
}}

Keep this LEAN. This is a quick validation, not a full experiment protocol.
The user can expand to a full scout + literature review + experiment design later.
"""
```

#### 1.7.5 Chatbot Intent Detection

The Discovery Chat system prompt needs to detect whether the user wants explore or validate mode.

Add this to the DISCOVERY_CHAT_SYSTEM_PROMPT from Section 1.5:

```python
DISCOVERY_CHAT_INTENT_ADDITION = """
SKILL DETECTION:
You have TWO skills. Detect which one the user needs:

EXPLORE MODE — user wants to discover gaps in a field:
- "Find me research gaps in CPS security"
- "What's hot in adversarial ML right now?"
- "I need a dissertation topic in XAI for IDS"
- "Scout CPS + digital twin"
- Vague, exploratory, no specific idea yet
→ Build a Research Brief, offer to launch scout

VALIDATE MODE — user already has a specific idea:
- "I have an idea — use XAI to explain IDS evasion"
- "Can you check if this has been done: [specific method + problem]"
- "I want to build a system that generates adversarial CPS traffic using LLMs"
- Specific method + specific problem + intent to execute
→ Run the validate pipeline (novelty search → decompose → gap matrix → plan)

WHEN AMBIGUOUS:
Ask: "It sounds like you have a specific idea in mind. Would you like me to:
(a) Validate this idea — check novelty, map the landscape, and plan the research
(b) Use this as a starting point to explore the broader field for gaps"

IMPORTANT: The user can switch modes mid-conversation. If they start exploring and 
then say "actually, I want to focus on THIS specific idea" → switch to validate.
If they validate and then say "what else is nearby?" → offer to expand to explore.
"""
```

#### 1.7.6 Frontend: Validate Result Card

The validate result renders as a card on the Discovery page, similar to the Research Brief card but with different sections.

```
Component: ValidateResultCard
Props: result: ValidateResult, onExpandToScout: () => void
```

**Card layout:**
```
┌──────────────────────────────────────────────────────┐
│ 🔬 Idea Validation Result                            │
│                                                      │
│ Novelty: ● Partially Novel                           │
│ "Unlike [paper A]..., your approach..."              │
│                                                      │
│ ┌─ Mini Gap Matrix ──────────────────────────────┐   │
│ │      Problem1  Problem2  Problem3              │   │
│ │ M1   ██ (5)    ░░ (0)    ██ (3)               │   │
│ │ M2   ██ (2)    ⭐ YOU    ░░ (0)               │   │
│ │ M3   ░░ (0)    ██ (1)    ██ (4)               │   │
│ └────────────────────────────────────────────────┘   │
│                                                      │
│ Research Questions:                                  │
│ RQ1: ...                                             │
│ RQ2: ...                                             │
│ RQ3: ...                                             │
│                                                      │
│ Method Outline: 5 steps → 8 weeks                    │
│ Key References: 5 papers                             │
│                                                      │
│ ┌──────────────────┐  ┌───────────────────────────┐  │
│ │ 📋 Copy Plan     │  │ 🔭 Expand to Full Scout   │  │
│ └──────────────────┘  └───────────────────────────┘  │
└──────────────────────────────────────────────────────┘
```

The "Expand to Full Scout" button takes the ValidateResult, converts it to a ResearchBrief, 
and pre-fills the scout input. This is the bridge between validate and explore modes.

```typescript
// frontend/src/utils/validateToScout.ts

function convertValidateToScoutBrief(result: ValidateResult): ResearchBrief {
    return {
        core_topic: result.decomposition.problems[0] || result.idea_statement,
        specific_niche: result.strengthened_idea.one_line_pitch,
        key_intersections: result.decomposition.methods.map(m => 
            `${m} + ${result.decomposition.problems[0]}`
        ),
        contribution_type: result.decomposition.contribution_type,
        must_include_terms: [...result.decomposition.methods, ...result.decomposition.problems],
        should_include_terms: result.decomposition.datasets,
        exclude_terms: [],  // User can add these
        known_relevant_papers: result.similar_papers.map(p => p.title),
        target_year_range: { from: 2022, to: 2026 },
        relevance_criteria: result.strengthened_idea.novelty_argument,
        compute: result.method_outline ? "local" : "",
        timeline: `${result.timeline_weeks} weeks`,
        target_venues: [],
        generated_from_chat: "",
        confidence: 0.8
    };
}
```

#### 1.7.7 Token Budget: Validate vs Explore

| Mode | AI Calls | Free API Calls | Total AI Tokens | Total Time |
|------|----------|---------------|-----------------|------------|
| Validate | 4 | ~6-8 (S2, arXiv) | ~8-12k | ~30-60 sec |
| Explore (with brief) | ~16 | ~20-30 (S2, arXiv, web) | ~50k | ~3-5 min |
| Explore (without brief) | ~26 | ~20-30 | ~136k | ~5-10 min |

Validate mode is **6-15x cheaper** than explore. Use it first to check if an idea is worth a full scout.

---

### 2.1 The Problem (Measured)

Current pipeline token usage per scout run on ~200 papers:

| Stage | AI Calls | Input Tokens | Output Tokens | Total | % of Run |
|-------|----------|-------------|---------------|-------|----------|
| 1. Query Expansion | 1 | ~800 | ~700 | ~1.5k | 1% |
| 2. Paper Collection | 0 (API calls) | 0 | 0 | 0 | 0% |
| 3. Classification | ~20 batches | ~60k | ~20k | ~80k | 59% |
| 4. Taxonomy | 1-2 | ~18k | ~7k | ~25k | 18% |
| 5. Trend Detection | 1 | ~5k | ~3k | ~8k | 6% |
| 6. Gap Matrix | 1 | ~8k | ~4k | ~12k | 9% |
| 7. Scoring + Briefs | 1-2 | ~6k | ~4k | ~10k | 7% |
| **TOTAL** | ~26 | ~98k | ~39k | **~136k** | 100% |

Classification is 59% of total spend. With 4 Gemini keys rotating, each key handles ~34k tokens per run — the free tier (1M tokens/day for Flash) can handle it, but multiple runs per day or larger paper sets will hit limits fast. Groq has 6k tokens/minute for free tier, so it's useless for classification batches.

### 2.2 Fix: Two-Pass Classification

Replace the single classification stage with a cheap relevance filter first.

**Pass 1 — Title + Abstract Relevance Filter (CHEAP)**

Send ALL paper titles (and first 50 words of abstract) in ONE batch call. Ask the model to score each 0-3 for relevance to the Research Brief. Keep only papers scoring ≥ 2.

```python
# backend/processing/relevance_filter.py

RELEVANCE_FILTER_PROMPT = """You are a research paper relevance filter.

RESEARCH BRIEF:
{brief_json}

TASK: Score each paper's relevance to this research brief. 
Use ONLY the title and abstract snippet provided. Be aggressive — filter out anything 
that doesn't clearly relate to the brief's core topic or key intersections.

SCORING:
0 = Irrelevant (different field, different problem, no connection)
1 = Tangentially related (same broad field but different focus)
2 = Related (addresses a similar problem or uses a relevant method)
3 = Highly relevant (directly addresses the brief's core topic or key intersections)

PAPERS:
{papers_list}

OUTPUT: JSON array of objects with "id" and "score" fields ONLY.
[{{"id": "paper_id", "score": 2}}, ...]

IMPORTANT: 
- Be strict. When in doubt, score lower. It's better to miss a tangential paper than 
  waste tokens classifying irrelevant ones.
- Papers matching exclude_terms from the brief should always get 0.
- Papers matching must_include_terms should get 2+.
"""


async def relevance_filter(papers: list[dict], brief: dict, batch_size: int = 50) -> list[dict]:
    """
    Pass 1: Cheap relevance filter using titles + abstract snippets.
    
    Token cost: ~3-5k total for 200 papers (vs ~80k for full classification)
    
    WHY THIS WORKS:
    - Titles are ~10 words each. 200 titles = ~2000 words = ~2.5k tokens input
    - Abstract snippets (first 50 words) add ~10k tokens for 200 papers
    - Even with the brief context (~500 tokens), total input is ~13k
    - One or two batch calls at most
    - Typically filters 200 → 60-80 papers (60-70% reduction)
    """
    
    # Format papers as compact list: just ID, title, and first 50 words of abstract
    papers_compact = []
    for p in papers:
        abstract_snippet = " ".join(p.get("abstract", "").split()[:50])
        papers_compact.append({
            "id": p["unique_id"],
            "title": p["title"],
            "snippet": abstract_snippet
        })
    
    # Batch into chunks of batch_size
    relevant_ids = set()
    for i in range(0, len(papers_compact), batch_size):
        batch = papers_compact[i:i + batch_size]
        
        prompt = RELEVANCE_FILTER_PROMPT.format(
            brief_json=json.dumps(brief, indent=2),
            papers_list=json.dumps(batch, indent=1)
        )
        
        response = await call_ai(prompt, model_preference="fast")
        scores = json.loads(response)
        
        for item in scores:
            if item["score"] >= 2:
                relevant_ids.add(item["id"])
    
    # Return only relevant papers
    return [p for p in papers if p["unique_id"] in relevant_ids]
```

**Pass 2 — Full Classification (only on filtered papers)**

Same prompt as current Stage 2, but now running on ~60-80 papers instead of ~200.

```python
# backend/processing/classifier.py (MODIFIED)

async def classify_papers_optimized(papers: list[dict], brief: dict, batch_size: int = 10) -> list[dict]:
    """
    Pass 2: Full classification on pre-filtered papers only.
    
    CHANGES FROM CURRENT:
    1. Only processes papers that passed relevance filter
    2. Includes Research Brief context so classification is domain-aware
    3. Batch size stays at 10 (optimal for output quality)
    4. Sends title + full abstract (not truncated) for kept papers
    
    Token cost: ~25k for 70 papers (vs ~80k for 200)
    """
    
    # MODIFICATION: Include brief context in the classification prompt
    # This makes classification more accurate — the model knows what dimensions matter
    brief_context = f"""
    RESEARCH CONTEXT (use this to guide classification granularity):
    Core topic: {brief['core_topic']}
    Key intersections: {', '.join(brief['key_intersections'])}
    Focus methods on: {', '.join(brief.get('should_include_terms', []))}
    """
    
    classified = []
    for i in range(0, len(papers), batch_size):
        batch = papers[i:i + batch_size]
        
        papers_json = json.dumps([{
            "bibtex_key": p.get("bibtex_key", ""),
            "title": p["title"],
            "abstract": p["abstract"]
        } for p in batch], indent=2)
        
        prompt = CLASSIFICATION_PROMPT.format(
            papers_json=papers_json,
            brief_context=brief_context  # NEW: inject brief context
        )
        
        response = await call_ai(prompt, model_preference="smart")  # Use better model for classification
        batch_classified = json.loads(response)
        classified.extend(batch_classified)
    
    return classified
```

### 2.3 Fix: Compressed Inter-Stage Data

Stages 3-7 currently receive the FULL paper data including abstracts. They don't need it.

**Rule: After classification, downstream stages get TAGS ONLY.**

```python
# backend/processing/stage_data.py

def compress_for_downstream(classified_papers: list[dict]) -> list[dict]:
    """
    Compress classified paper data for Stages 3-7.
    
    KEEPS: bibtex_key, title, year, methods, problems, datasets, domain, 
           citation_count, summary (1 sentence), venue
    DROPS: abstract, authors, full URL, PDF URL, sources dict, 
           classification_confidence, bibtex_entry
    
    Token savings: ~40% reduction in input tokens for stages 3-7
    A typical paper entry goes from ~300 tokens to ~80 tokens.
    """
    compressed = []
    for p in classified_papers:
        compressed.append({
            "key": p.get("bibtex_key", p.get("title", "")[:30]),
            "title": p["title"],
            "year": p.get("year", 0),
            "methods": p.get("methods", []),
            "problems": p.get("problems", []),
            "datasets": p.get("datasets", []),
            "domain": p.get("domain", "other"),
            "citations": p.get("citation_count", 0),
            "summary": p.get("summary", ""),
            "venue": p.get("venue", "")
        })
    return compressed
```

### 2.4 Fix: Merge Stages 3+4 and 5+6

Currently 7 separate AI calls. Some can be merged to cut round-trip overhead and repeated context.

**Merge Taxonomy + Trend Detection (Stages 3+4) into one call:**

Both need the full classified papers list. Running them separately means sending that list twice.

```python
# backend/prompts/merged_prompts.py

TAXONOMY_AND_TRENDS_PROMPT = """You are the Topic Analysis module of ResearchPilot.

RESEARCH BRIEF:
{brief_json}

CLASSIFIED PAPERS ({total_papers} papers, compressed):
{compressed_papers_json}

TASK: Perform BOTH clustering AND trend detection in one pass.

PART 1 — CLUSTERING:
Group papers into coherent research clusters (a set of papers sharing a common theme).
Rules:
- Each paper belongs to exactly ONE primary cluster
- Cluster names should be descriptive (e.g., "Consistency-based hallucination detection")
- Min 2 papers per cluster, max ~12 clusters
- Note bridge papers connecting two clusters

PART 2 — TREND DETECTION:
For each cluster, compute publication velocity.
- Count papers from last 12 months vs previous 12 months
- Acceleration > 2.0 = TRENDING, > 5.0 = EXPLODING, 0.8-1.2 = STABLE, < 0.5 = DECLINING
- Note emerging intersections (new combinations of method + problem)

OUTPUT FORMAT (JSON):
{{
    "clusters": [
        {{
            "id": "cluster_1",
            "name": "Descriptive name",
            "description": "What unifies these papers",
            "paper_count": 12,
            "papers": ["key1", "key2"],
            "core_methods": ["method1"],
            "core_problems": ["problem1"],
            "key_paper": "most_cited_key",
            "trend": {{
                "recent_count": 8,
                "previous_count": 4,
                "acceleration": 2.0,
                "status": "trending"
            }}
        }}
    ],
    "bridge_papers": [
        {{"key": "...", "connects": ["cluster_1", "cluster_3"], "why": "..."}}
    ],
    "emerging_intersections": [
        {{"intersection": "method X + problem Y", "signal": "why this is appearing", "papers": ["key1"]}}
    ],
    "field_summary": "3-4 sentence overview of the field"
}}
"""

# SIMILARLY merge Gap Matrix + Scoring (Stages 5+6):

GAP_MATRIX_AND_SCORING_PROMPT = """You are the Gap Analysis module of ResearchPilot.

RESEARCH BRIEF:
{brief_json}

CLUSTER + TREND DATA:
{clusters_json}

COMPRESSED PAPER DATA:
{compressed_papers_json}

TASK: Build the gap matrix AND score gaps in one pass.

PART 1 — GAP MATRIX:
- Extract unique methods and problems from all papers
- For each (method, problem) pair, count occupying papers
- Find empty cells where at least 2 adjacent cells are occupied
- Filter for plausible combinations only

PART 2 — GAP SCORING:
For each promising gap, score on:
- Novelty (0-1): How unexplored is this exact intersection?
- Feasibility (0-1): Can the user do this? (consider: {user_constraints})
- Impact (0-1): How much does the community care? (use trend data)
- Composite = 0.4×novelty + 0.3×feasibility + 0.3×impact

OUTPUT FORMAT (JSON):
{{
    "axes": {{
        "methods": ["method1", "method2"],
        "problems": ["problem1", "problem2"]
    }},
    "matrix": [
        {{"method": "...", "problem": "...", "count": 5, "papers": ["key1"], "newest_year": 2025}},
        {{"method": "...", "problem": "...", "count": 0}}
    ],
    "scored_gaps": [
        {{
            "rank": 1,
            "method": "...",
            "problem": "...",
            "novelty": 0.85,
            "novelty_reason": "...",
            "feasibility": 0.90,
            "feasibility_reason": "...",
            "impact": 0.75,
            "impact_reason": "...",
            "composite": 0.84,
            "one_line": "Short description of the research idea"
        }}
    ]
}}
"""
```

### 2.5 Updated Token Budget (After All Fixes)

| Stage | AI Calls | Input Tokens | Output Tokens | Total | Savings |
|-------|----------|-------------|---------------|-------|---------|
| 0. Discovery Chat | 2-5 | ~3k | ~2k | ~5k | NEW (but valuable) |
| 1. Query Expansion (brief-aware) | 1 | ~1.2k | ~600 | ~1.8k | same |
| 2a. Relevance Filter | 2-3 | ~13k | ~2k | ~15k | NEW (replaces bulk of old Stage 2) |
| 2b. Full Classification (filtered) | 7 | ~18k | ~7k | ~25k | was 80k → 25k |
| 3+4. Taxonomy + Trends (merged) | 1 | ~8k | ~4k | ~12k | was 33k → 12k |
| 5+6. Gap Matrix + Scoring (merged) | 1 | ~6k | ~3k | ~9k | was 20k → 9k |
| 7. Idea Briefs | 1 | ~5k | ~4k | ~9k | was 10k → 9k |
| **TOTAL** | **~16** | **~54k** | **~23k** | **~77k** | **~43% of original** |

With the Research Brief context improving query precision, the paper count should be lower too 
(~120-150 instead of 222), which further reduces classification tokens.

Realistic estimate with better queries: **~45-55k tokens per run**.

### 2.6 API Key Rotation

The current 4 Gemini key rotation is fine, but add smarter assignment:

```python
# backend/tools/model_client.py (additions)

class TokenBudgetManager:
    """Track token usage per API key and assign calls to least-used key."""
    
    def __init__(self, api_keys: list[str]):
        self.keys = api_keys
        self.usage = {key: {"tokens_today": 0, "calls_today": 0, "last_reset": date.today()} 
                      for key in api_keys}
    
    def get_best_key(self, estimated_tokens: int) -> str:
        """Return the API key with the most remaining budget."""
        today = date.today()
        for key in self.keys:
            if self.usage[key]["last_reset"] < today:
                self.usage[key] = {"tokens_today": 0, "calls_today": 0, "last_reset": today}
        
        # Sort by least used today
        available = sorted(self.keys, key=lambda k: self.usage[k]["tokens_today"])
        return available[0]
    
    def record_usage(self, key: str, tokens_used: int):
        self.usage[key]["tokens_today"] += tokens_used
        self.usage[key]["calls_today"] += 1
    
    def get_stats(self) -> dict:
        """For the Settings page — show token usage per key."""
        return {k: v for k, v in self.usage.items()}


# Model selection by task type
MODEL_ASSIGNMENTS = {
    "chat_fast": "gemini-2.0-flash",           # Global/Discovery chat
    "relevance_filter": "gemini-2.0-flash",     # Cheap, fast, bulk filter
    "classification": "gemini-2.0-flash",       # Full classification (still flash, but fewer papers)
    "analysis": "gemini-2.0-flash",             # Taxonomy, gaps, scoring
    "brief_generation": "gemini-2.0-flash",     # Idea briefs (could use pro for quality)
}
# Groq fallback for chat (fast, low latency):
GROQ_MODELS = {
    "chat_fast": "llama-3.3-70b-versatile",
    "relevance_filter": "llama-3.3-70b-versatile",
}
# Ollama local fallback for everything:
OLLAMA_MODELS = {
    "default": "qwen2.5:latest"
}
```

---

## 3. Smarter Query Expansion

### 3.1 Brief-Aware Query Expansion Prompt

Replace the current generic expansion prompt with one that uses the Research Brief.

```python
# backend/prompts/query_prompts.py

BRIEF_AWARE_EXPANSION_PROMPT = """You are the Query Expansion module of ResearchPilot.

RESEARCH BRIEF:
{brief_json}

RESEARCH MEMORY (user context):
- Domains: {user_domains}
- Known papers: {known_papers}
- Exclude: {exclude_terms}

TASK: Generate targeted search queries that will find papers relevant to this 
SPECIFIC research brief. Quality over quantity — every query should have a clear 
reason to exist.

RULES:
1. Start with the brief's must_include_terms as the core of each query
2. Combine must_include terms with should_include terms to create intersection queries
3. Add 1-2 queries using known paper titles/authors for citation chasing
4. Add 1-2 queries with year filters for recency (2024-2026)
5. NEVER generate queries that match the brief's exclude_terms
6. Maximum 8 queries — each must target a DIFFERENT angle of the brief
7. Each query should be 3-6 words (API search engines work best with short queries)

QUERY DESIGN PRINCIPLES:
- Semantic Scholar/arXiv work best with conceptual terms: "adversarial CPS intrusion detection"
- IEEE Xplore works best with specific method + domain: "digital twin SCADA security"
- Shorter queries get more results (higher recall), longer queries get more precise results
- At least 2 queries should target the brief's key_intersections directly
- At least 1 query should be broad enough to catch adjacent work we might miss

OUTPUT FORMAT (JSON):
{{
    "queries": [
        {{
            "query": "3-6 word search string",
            "targets": ["semantic_scholar", "arxiv"],
            "purpose": "Why this query exists (one line)",
            "priority": "high|medium"
        }}
    ],
    "arxiv_categories": ["cs.CR", "cs.AI"],
    "year_filter": {{"from": 2022, "to": 2026}}
}}

ANTI-PATTERNS (DO NOT generate these):
- Random buzzword combinations: "SHAP explainability federated learning" (unless the brief specifically asks for this intersection)
- Overly broad: "machine learning security" (too many results, mostly irrelevant)
- Overly narrow: "AttackLLM XAI closed-loop SCADA DT evasion" (won't match anything)
- Queries that are just the brief's core_topic rephrased 5 ways
"""
```

### 3.2 Query Validation

Before executing queries, validate them against the brief:

```python
# backend/processing/query_validator.py

def validate_queries(queries: list[dict], brief: dict) -> list[dict]:
    """
    Post-generation sanity check on expanded queries.
    
    Catches:
    - Queries containing exclude terms
    - Duplicate or near-duplicate queries
    - Queries with no must_include terms at all
    - More than 10 queries (force prioritization)
    """
    validated = []
    seen_terms = set()
    
    exclude_set = set(t.lower() for t in brief.get("exclude_terms", []))
    must_set = set(t.lower() for t in brief.get("must_include_terms", []))
    
    for q in queries:
        query_lower = q["query"].lower()
        
        # Check for exclude terms
        if any(term in query_lower for term in exclude_set):
            continue
        
        # Check for near-duplicate (>70% word overlap with existing query)
        query_words = frozenset(query_lower.split())
        is_dupe = False
        for seen in seen_terms:
            overlap = len(query_words & seen) / max(len(query_words | seen), 1)
            if overlap > 0.7:
                is_dupe = True
                break
        if is_dupe:
            continue
        
        seen_terms.add(query_words)
        
        # Check at least one must_include term is present
        has_must = any(term in query_lower for term in must_set)
        if not has_must and q.get("priority") != "high":
            q["priority"] = "low"  # Downgrade, don't remove — might catch adjacent work
        
        validated.append(q)
    
    # Cap at 8 queries, prioritize high > medium > low
    priority_order = {"high": 0, "medium": 1, "low": 2}
    validated.sort(key=lambda q: priority_order.get(q.get("priority", "medium"), 1))
    
    return validated[:8]
```

---

## 4. Frontend Components

### 4.1 Global Chat Sidebar

```
Component: ChatSidebar
Location: Layout-level component (always available)
Trigger: Floating button (bottom-right) or sidebar icon
State: Zustand store — chatSidebarOpen, activeChatId, chatMessages, researchMemory
```

**Behavior:**
- Slides in from right side, 400px wide, overlays content (doesn't push)
- Shows current conversation or starts new one
- Has a "Research Memory" tab showing the persistent memory as editable cards
- Memory cards are clickable to edit (inline text fields)
- Chat messages stream in token-by-token via WebSocket
- After each exchange, if memory was updated, show a subtle notification: "Memory updated: added 'digital twin security' to active topics"

**UI structure:**
```
┌──────────────────────────────────┐
│ ☰ Research Chat           [✕]    │
│ ┌──────────┐ ┌──────────────┐    │
│ │   Chat   │ │   Memory     │    │
│ └──────────┘ └──────────────┘    │
│                                  │
│ [Chat messages scroll area]      │
│                                  │
│ ┌────────────────────────────┐   │
│ │ Type a message...      [↑] │   │
│ └────────────────────────────┘   │
└──────────────────────────────────┘
```

### 4.2 Discovery Chat Panel

```
Component: DiscoveryChat
Location: Discovery page, above the scout input area
State: Zustand store — discoveryChat, currentBrief, briefReady
```

**Behavior:**
- Appears as a collapsible panel at the top of the Discovery page
- Default state: collapsed with a "Brief your research" prompt
- When expanded: full chat interface with Research Brief preview on the right
- Brief preview updates live as the conversation progresses
- When brief is ready: brief card appears with a "Launch Scout" button
- User can also manually edit the brief card fields before launching
- If user toggles "auto-launch" in settings, scout starts immediately on brief_ready

**UI structure:**
```
┌─────────────────────────────────────────────────────────┐
│ 💬 Research Briefing                          [collapse] │
│ ┌─────────────────────────┐ ┌─────────────────────────┐ │
│ │ Chat                    │ │ Brief Preview           │ │
│ │                         │ │                         │ │
│ │ AI: What specific angle │ │ Core: [auto-fills]      │ │
│ │ are you exploring?      │ │ Niche: [auto-fills]     │ │
│ │                         │ │ Include: [editable tags] │ │
│ │ You: I want to look at  │ │ Exclude: [editable tags] │ │
│ │ how LLM-generated...    │ │ Intersections: [chips]  │ │
│ │                         │ │                         │ │
│ │ AI: Great angle! Let me │ │ ┌─────────────────────┐ │ │
│ │ clarify a few things... │ │ │ 🚀 Launch Scout     │ │ │
│ │                         │ │ └─────────────────────┘ │ │
│ ├─────────────────────────┤ │ □ Auto-launch when ready│ │
│ │ Type a message...   [↑] │ │                         │ │
│ └─────────────────────────┘ └─────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
│                                                         │
│ [Normal Discovery page: scout input, pipeline stages,   │
│  query expansion, papers found, gap matrix, etc.]       │
```

### 4.3 Brief Card Component

```
Component: ResearchBriefCard
Props: brief: ResearchBrief, onLaunch: () => void, onEdit: (field, value) => void
```

Renders the brief as an editable card:
- Core topic + niche as text (click to edit)
- Include/exclude terms as tag chips (click X to remove, + to add)
- Key intersections as colored pills
- "Launch Scout" primary button
- "Edit in Chat" secondary button (reopens Discovery Chat)
- Confidence indicator (green/amber/red based on brief.confidence)

### 4.4 Zustand Store Additions

```typescript
// frontend/src/stores/chatStore.ts

interface ChatState {
    // Global sidebar
    sidebarOpen: boolean;
    globalChatId: number | null;
    globalMessages: ChatMessage[];
    
    // Research Memory
    researchMemory: ResearchMemory | null;
    memoryLoading: boolean;
    
    // Discovery chat
    discoveryChatId: number | null;
    discoveryMessages: ChatMessage[];
    currentBrief: ResearchBrief | null;
    briefReady: boolean;
    autoLaunch: boolean;
    
    // Actions
    toggleSidebar: () => void;
    sendGlobalMessage: (content: string) => void;
    sendDiscoveryMessage: (content: string) => void;
    updateBrief: (field: string, value: any) => void;
    launchScoutWithBrief: () => void;
    loadMemory: () => void;
    updateMemory: (updates: Partial<ResearchMemory>) => void;
}

interface ChatMessage {
    role: "user" | "assistant";
    content: string;
    timestamp: string;
    metadata?: {
        brief_update?: Partial<ResearchBrief>;
        memory_update?: string[];
    };
}
```

### 4.5 WebSocket Integration

```typescript
// frontend/src/services/chatWebSocket.ts

class ChatWebSocketService {
    private ws: WebSocket | null = null;
    private onToken: (text: string) => void;
    private onDone: (response: string, chatId: number) => void;
    private onBriefReady: (brief: ResearchBrief) => void;
    private onBriefUpdate: (brief: Partial<ResearchBrief>) => void;
    private onMemoryUpdated: (fields: string[]) => void;
    
    connect() {
        this.ws = new WebSocket("ws://localhost:8000/api/chat/ws");
        
        this.ws.onmessage = (event) => {
            const data = JSON.parse(event.data);
            
            switch (data.type) {
                case "token":
                    this.onToken(data.content);
                    break;
                case "done":
                    this.onDone(data.content, data.chat_id);
                    break;
                case "brief_ready":
                    this.onBriefReady(data.brief);
                    break;
                case "brief_update":
                    this.onBriefUpdate(data.brief);
                    break;
                case "memory_updated":
                    this.onMemoryUpdated(data.fields);
                    break;
                case "error":
                    console.error("Chat error:", data.content);
                    break;
            }
        };
    }
    
    send(chatType: "global" | "discovery", content: string, chatId?: number, scoutId?: string) {
        this.ws?.send(JSON.stringify({
            type: "message",
            chat_type: chatType,
            chat_id: chatId || null,
            scout_id: scoutId || null,
            content: content
        }));
    }
}
```

---

## 5. Modified Scout Pipeline

### 5.1 New Pipeline Flow

```
OLD FLOW (7 stages, ~136k tokens):
  Query Expansion → Collect → Classify ALL → Taxonomy → Trends → Gap Matrix → Scoring → Briefs

NEW FLOW (5 stages + chat, ~50k tokens):
  [Discovery Chat → Research Brief]
  ↓
  Brief-Aware Query Expansion (6-8 queries)
  ↓
  Collect Papers (~120-150 raw, ~100 after dedup)
  ↓
  Pass 1: Relevance Filter (~100 → ~60 papers, ~15k tokens)
  ↓
  Pass 2: Full Classification (~60 papers, ~25k tokens)
  ↓
  Taxonomy + Trends MERGED (~12k tokens)
  ↓
  Gap Matrix + Scoring MERGED (~9k tokens)
  ↓
  Idea Briefs (~9k tokens)
```

### 5.2 Pipeline Orchestrator Update

```python
# backend/agents/discovery.py (MODIFIED)

async def run_scout_pipeline(
    domain: str,
    topics: list[str],
    brief: dict | None = None,
    memory: dict | None = None,
    websocket: WebSocket | None = None,
    callback=None
):
    """
    Full scout pipeline with token optimization.
    
    CHANGES:
    - Accepts optional Research Brief for context-aware operation
    - Two-pass classification with relevance filter
    - Merged stages 3+4 and 5+6
    - Compressed inter-stage data
    - Streams progress over WebSocket
    """
    
    async def emit(msg_type: str, data):
        if websocket:
            await websocket.send_json({"type": msg_type, "data": data})
        if callback:
            callback(msg_type, data)
    
    # --- STAGE 1: Query Expansion ---
    await emit("status", {"stage": 1, "name": "Query Expansion", "status": "running"})
    
    if brief:
        # Use brief-aware expansion
        queries = await expand_queries_with_brief(domain, topics, brief, memory)
    else:
        # Fallback to original expansion (no brief available)
        queries = await expand_queries_generic(domain, topics)
    
    # Validate queries
    if brief:
        queries = validate_queries(queries, brief)
    
    await emit("stage_complete", {"stage": 1, "queries": queries})
    
    # --- STAGE 2: Paper Collection ---
    await emit("status", {"stage": 2, "name": "Collecting Papers", "status": "running"})
    
    raw_papers = await collect_papers(queries)
    unique_papers = deduplicate(raw_papers)
    
    await emit("stage_complete", {
        "stage": 2,
        "raw_count": len(raw_papers),
        "unique_count": len(unique_papers)
    })
    
    # --- STAGE 2a: Relevance Filter (NEW) ---
    if brief:
        await emit("status", {"stage": "2a", "name": "Relevance Filter", "status": "running"})
        
        filtered_papers = await relevance_filter(unique_papers, brief)
        
        await emit("stage_complete", {
            "stage": "2a",
            "before": len(unique_papers),
            "after": len(filtered_papers),
            "filtered_out": len(unique_papers) - len(filtered_papers)
        })
    else:
        filtered_papers = unique_papers
    
    # --- STAGE 3: Full Classification ---
    await emit("status", {"stage": 3, "name": "Classifying Papers", "status": "running"})
    
    classified = await classify_papers_optimized(filtered_papers, brief or {})
    
    # Compress for downstream stages
    compressed = compress_for_downstream(classified)
    
    await emit("stage_complete", {"stage": 3, "classified_count": len(classified)})
    
    # --- STAGE 4: Taxonomy + Trends (MERGED) ---
    await emit("status", {"stage": 4, "name": "Building Taxonomy", "status": "running"})
    
    taxonomy_and_trends = await run_taxonomy_and_trends(compressed, brief or {})
    
    await emit("stage_complete", {
        "stage": 4,
        "clusters": len(taxonomy_and_trends["clusters"]),
        "trends": taxonomy_and_trends.get("emerging_intersections", [])
    })
    
    # --- STAGE 5: Gap Matrix + Scoring (MERGED) ---
    await emit("status", {"stage": 5, "name": "Gap Matrix", "status": "running"})
    
    user_constraints = ""
    if memory:
        user_constraints = f"Compute: {memory.get('compute_resources', 'local')}. Timeline: {memory.get('time_constraints', 'flexible')}."
    
    gaps_and_scores = await run_gap_matrix_and_scoring(
        compressed, taxonomy_and_trends, brief or {}, user_constraints
    )
    
    await emit("stage_complete", {
        "stage": 5,
        "gaps_found": len(gaps_and_scores.get("scored_gaps", [])),
        "matrix": gaps_and_scores.get("matrix", [])
    })
    
    # --- STAGE 6: Idea Briefs ---
    top_gaps = gaps_and_scores.get("scored_gaps", [])[:5]
    
    if top_gaps:
        await emit("status", {"stage": 6, "name": "Generating Ideas", "status": "running"})
        
        ideas = await generate_idea_briefs(
            top_gaps, compressed, taxonomy_and_trends, brief or {}, memory or {}
        )
        
        await emit("stage_complete", {"stage": 6, "ideas": ideas})
    
    # --- DONE ---
    final_result = {
        "queries": queries,
        "papers_raw": len(raw_papers),
        "papers_unique": len(unique_papers),
        "papers_filtered": len(filtered_papers),
        "papers_classified": len(classified),
        "clusters": taxonomy_and_trends["clusters"],
        "trends": taxonomy_and_trends.get("emerging_intersections", []),
        "matrix": gaps_and_scores,
        "ideas": ideas if top_gaps else [],
        "brief_used": brief is not None,
        "estimated_tokens_used": "~50k"  # rough tracking
    }
    
    await emit("result", final_result)
    await emit("done", None)
    
    return final_result
```

### 5.3 WebSocket Protocol Update

Add new message types for the chatbox and brief:

```json
// Client sends (additions to existing protocol):
{"action": "chat", "chat_type": "global", "content": "What's the state of XAI for IDS?"}
{"action": "chat", "chat_type": "discovery", "content": "I want to explore adversarial CPS attacks", "scout_id": "scout_123"}
{"action": "scout", "domain": "CPS security", "topics": ["digital twin", "XAI"], "brief_id": "brief_456"}

// Server streams back (additions):
{"type": "chat_token", "content": "partial text..."}
{"type": "chat_done", "content": "full response", "chat_id": 123}
{"type": "brief_update", "brief": {"core_topic": "...", "confidence": 0.6}}
{"type": "brief_ready", "brief": {... full ResearchBrief ...}}
{"type": "memory_updated", "fields": ["active_topics"]}
{"type": "filter_stats", "data": {"before": 222, "after": 68, "filtered_out": 154}}
{"type": "token_usage", "data": {"stage": "classification", "tokens": 25000, "budget_remaining": 75000}}
```

---

## 6. Build Order

Build in this order — each step is testable independently:

### Phase 1: Backend Chat Infrastructure (do first)
1. `backend/models/memory.py` — ResearchMemory and ResearchBrief dataclasses
2. `backend/models/brief.py` — ResearchBrief dataclass
3. `backend/models/validate.py` — IdeaDecomposition and ValidateResult dataclasses
4. SQLite schema additions (research_memory, chat_history tables)
5. `backend/prompts/chat_prompts.py` — all chat system prompts (including intent detection)
6. `backend/routers/chat.py` — REST + WebSocket endpoints for chat
7. Test: can you chat via WebSocket and get streaming responses?

### Phase 2: Validate Mode (do second — cheapest to test)
8. `backend/prompts/validate_prompts.py` — 5 prompts (extract terms, novelty, decompose, matrix, plan)
9. `backend/agents/validate.py` — 4-step validate pipeline
10. `backend/routers/validate.py` — WebSocket endpoint for validate
11. Wire intent detection in Discovery Chat → trigger validate when idea detected
12. Test: describe an idea → get novelty check + mini matrix + plan in ~8-12k tokens

### Phase 3: Token Optimization (do third)
13. `backend/processing/relevance_filter.py` — two-pass filter with prompt
14. `backend/processing/stage_data.py` — compress_for_downstream function
15. `backend/prompts/merged_prompts.py` — merged taxonomy+trends and gap+scoring prompts
16. `backend/tools/model_client.py` — add TokenBudgetManager
17. Modify `backend/agents/discovery.py` — new pipeline flow
18. Test: run a scout with brief context, verify token count is ~50k not ~136k

### Phase 4: Smarter Queries (do fourth)
19. `backend/prompts/query_prompts.py` — brief-aware expansion prompt
20. `backend/processing/query_validator.py` — validation logic
21. Wire brief into query expansion in the pipeline
22. Test: generate queries with and without a brief, compare quality

### Phase 5: Frontend (do last)
23. `ChatSidebar` component (global chat)
24. `DiscoveryChat` component (discovery page — intent detection + briefing + validate)
25. `ResearchBriefCard` component (editable brief display)
26. `ValidateResultCard` component (novelty verdict + mini matrix + plan)
27. `validateToScout.ts` utility (bridge validate result → scout brief)
28. Zustand chat store additions (validate state, intent mode)
29. WebSocket services for chat + validate
30. Wire Discovery page: chat → detect intent → brief OR validate → optional scout
31. Settings: add auto-launch toggle, token usage display
32. Test: full flow for both paths (explore: chat → brief → scout, validate: chat → idea → plan → optional scout)

---

## 7. Files to Create / Modify

### New Files
```
backend/
├── models/
│   ├── memory.py              # ResearchMemory dataclass
│   ├── brief.py               # ResearchBrief dataclass
│   └── validate.py            # IdeaDecomposition + ValidateResult dataclasses
├── routers/
│   ├── chat.py                # Chat REST + WebSocket endpoints
│   └── validate.py            # Validate pipeline WebSocket endpoint
├── prompts/
│   ├── chat_prompts.py        # Global + Discovery chat system prompts (incl. intent detection)
│   ├── validate_prompts.py    # 5 validate prompts (extract terms, novelty, decompose, matrix, plan)
│   ├── query_prompts.py       # Brief-aware query expansion prompt
│   └── merged_prompts.py      # Merged stage prompts (taxonomy+trends, gap+scoring)
├── agents/
│   └── validate.py            # 4-step validate pipeline orchestrator
├── processing/
│   ├── relevance_filter.py    # Two-pass relevance filter
│   ├── query_validator.py     # Query validation against brief
│   └── stage_data.py          # Inter-stage data compression

frontend/src/
├── components/
│   ├── chat/
│   │   ├── ChatSidebar.tsx    # Global chat sidebar
│   │   ├── DiscoveryChat.tsx  # Discovery page briefing + validate panel
│   │   ├── ChatMessage.tsx    # Single message component
│   │   ├── BriefPreview.tsx   # Live-updating brief preview
│   │   ├── ResearchBriefCard.tsx  # Editable brief card with Launch button
│   │   └── ValidateResultCard.tsx # Validation result with mini matrix + plan
│   └── common/
│       └── FloatingChatButton.tsx  # Bottom-right chat trigger
├── stores/
│   └── chatStore.ts           # Zustand store for chat + validate state
├── services/
│   ├── chatWebSocket.ts       # Chat WebSocket service
│   └── validateWebSocket.ts   # Validate pipeline WebSocket service
├── utils/
│   └── validateToScout.ts     # Convert ValidateResult → ResearchBrief for scout handoff
```

### Modified Files
```
backend/
├── agents/discovery.py        # New pipeline flow with brief + filter + merged stages
├── tools/model_client.py      # Add TokenBudgetManager, model assignments per task
├── main.py                    # Register chat + validate routers, add WebSocket routes
├── config.py                  # Add chat-related config (memory path, auto-launch default)

frontend/src/
├── App.tsx                    # Add ChatSidebar to layout
├── pages/Discovery.tsx        # Add DiscoveryChat panel (explore + validate) above scout input
├── stores/settingsStore.ts    # Add autoLaunch, tokenBudget settings
```

---

## 8. Testing Checklist

After building, verify these:

**Chat Infrastructure:**
- [ ] Global chat: can send messages and get streaming responses
- [ ] Global chat: Research Memory updates after mentioning new topics
- [ ] Global chat: Memory persists across browser refresh
- [ ] Discovery chat: intent detection correctly identifies explore vs validate
- [ ] Discovery chat: can switch modes mid-conversation

**Explore Mode (brief → scout):**
- [ ] Discovery chat: conversation leads to brief generation
- [ ] Discovery chat: brief preview updates live during conversation
- [ ] Discovery chat: generated brief contains all required fields
- [ ] Brief card: all fields are editable inline
- [ ] Brief card: "Launch Scout" triggers scout with brief context

**Validate Mode (idea → plan):**
- [ ] Validate: describing a specific idea triggers validate pipeline
- [ ] Validate Step 1: Semantic Scholar + arXiv APIs return papers (no AI tokens spent on search)
- [ ] Validate Step 1: novelty assessment is honest (says "already done" when appropriate)
- [ ] Validate Step 2: idea correctly decomposed into methods × problems × datasets
- [ ] Validate Step 3: mini gap matrix shows only the idea's neighborhood (not whole field)
- [ ] Validate Step 4: research plan includes RQs, method outline, timeline, key refs
- [ ] Validate: total tokens used is <12k per run
- [ ] Validate: "Expand to Full Scout" correctly converts result to ResearchBrief and pre-fills scout
- [ ] ValidateResultCard: mini matrix renders correctly with idea cell highlighted

**Token Optimization (explore mode):**
- [ ] Query expansion: with brief, generates 6-8 targeted queries (not 12+ scattershot)
- [ ] Query expansion: no queries contain exclude_terms from brief
- [ ] Relevance filter: reduces paper count by 50-70%
- [ ] Relevance filter: doesn't filter out obviously relevant papers
- [ ] Classification: runs on filtered set only (check token count)
- [ ] Merged stages: taxonomy+trends produces same quality as separate calls
- [ ] Merged stages: gap+scoring produces same quality as separate calls
- [ ] Full explore pipeline: total tokens per run is <60k (down from ~136k)
- [ ] Token budget: Settings page shows per-key usage stats

**General:**
- [ ] Fallback: explore pipeline still works without a brief (original generic mode)
- [ ] Auto-launch: when enabled, scout starts immediately on brief_ready
- [ ] Both modes accessible from same Discovery Chat UI
