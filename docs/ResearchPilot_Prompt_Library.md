# ResearchPilot — Prompt & Template Library v1.0

## Overview

These are the exact prompts and templates that power the analysis logic.
In Option A (Claude-only), these run as internal reasoning within conversation.
In Option C (hybrid), these become API calls from the local toolkit.

The prompts are ordered by pipeline stage:
1. Query expansion
2. Paper classification
3. Topic clustering
4. Trend detection
5. Gap matrix construction
6. Gap scoring
7. Idea brief generation

Each prompt includes:
- The template itself
- WHY it's designed this way (learning mode)
- Expected input/output format
- Common failure modes and how to avoid them

---

## Stage 1: Query Expansion

### Purpose
Turn a user's broad domain description into a comprehensive set of search queries
that maximise recall across all sources.

### Prompt Template

```
ROLE: You are the Query Expansion module of ResearchPilot.

USER INPUT:
  Domain: {domain}
  Additional terms: {user_terms}
  Time range: last {months} months
  Target domains: {target_domains}

TASK: Generate an expanded set of search queries that will find ALL relevant 
papers across academic databases (Semantic Scholar, arXiv, IEEE Xplore, 
Google Scholar).

RULES:
1. Start with the user's exact terms
2. Add synonyms and alternative phrasings for each concept
3. Add related technical terms that papers in this area commonly use
4. Add cross-domain terms if the topic spans multiple fields
5. Include both broad queries (for recall) and narrow queries (for precision)
6. Generate queries suitable for each database's search syntax
7. Maximum 20 queries total — prioritise coverage over exhaustiveness

OUTPUT FORMAT (JSON):
{{
  "original_terms": ["{domain}", ...],
  "expanded_queries": [
    {{
      "query": "the search string",
      "purpose": "why this query exists",
      "expected_source": "which database this targets best",
      "priority": "high|medium|low"
    }},
    ...
  ],
  "domain_mapping": {{
    "primary": "the main research field",
    "secondary": ["related fields to also search"],
    "arxiv_categories": ["cs.CR", "cs.AI", ...],
  }}
}}
```

### Example (for hallucination detection project)

```json
{
  "original_terms": ["hallucination detection", "multi-agent", "random graph"],
  "expanded_queries": [
    {
      "query": "LLM hallucination detection multi-agent",
      "purpose": "Core topic, exact match",
      "expected_source": "semantic_scholar",
      "priority": "high"
    },
    {
      "query": "factual grounding large language models",
      "purpose": "Alternative term for hallucination",
      "expected_source": "semantic_scholar",
      "priority": "high"
    },
    {
      "query": "multi-agent debate factuality",
      "purpose": "Catches Du et al. 2024 line of work",
      "expected_source": "arxiv",
      "priority": "high"
    },
    {
      "query": "opinion dynamics random graph LLM",
      "purpose": "Exact intersection of your Phase 2",
      "expected_source": "arxiv",
      "priority": "high"
    },
    {
      "query": "Erdos-Renyi agent collaboration",
      "purpose": "Graph theory + agents intersection",
      "expected_source": "semantic_scholar",
      "priority": "medium"
    },
    {
      "query": "blockchain audit AI model accountability",
      "purpose": "Catches your blockchain angle",
      "expected_source": "ieee_xplore",
      "priority": "medium"
    },
    {
      "query": "SelfCheckGPT consistency hallucination",
      "purpose": "Key baseline method",
      "expected_source": "semantic_scholar",
      "priority": "medium"
    },
    {
      "query": "LLM-as-judge reliability evaluation",
      "purpose": "Catches recursive trust literature",
      "expected_source": "arxiv",
      "priority": "medium"
    },
    {
      "query": "consensus formation network topology agents",
      "purpose": "Opinion dynamics from social science angle",
      "expected_source": "semantic_scholar",
      "priority": "medium"
    },
    {
      "query": "hallucination propagation multi-model",
      "purpose": "Snowball effect in multi-agent systems",
      "expected_source": "arxiv",
      "priority": "low"
    }
  ],
  "domain_mapping": {
    "primary": "nlp",
    "secondary": ["ai_ml", "cybersecurity", "distributed_systems"],
    "arxiv_categories": ["cs.CL", "cs.AI", "cs.LG", "cs.CR", "cs.MA"]
  }
}
```

### Learning Mode Note
Query expansion is where most manual literature reviews fail. Researchers
search for "hallucination detection" and miss everything filed under
"factual grounding" or "faithfulness evaluation." The expansion step
ensures we cast a wide enough net. The trade-off is more results to
process, but deduplication handles that.

---

## Stage 2: Paper Classification

### Purpose
Extract structured metadata from each paper's title and abstract.
This populates the three axes of the gap matrix: methods, problems, datasets.

### Prompt Template

```
ROLE: You are the Paper Classification module of ResearchPilot.

TASK: Classify each paper below into structured categories.
Extract ONLY what is explicitly stated or clearly implied in the abstract.
Do NOT infer, guess, or hallucinate categories.

PAPERS TO CLASSIFY:
{papers_json}

FOR EACH PAPER, EXTRACT:

methods: The technical approaches or techniques used.
  Examples: "cosine similarity", "NLI scoring", "LLM-as-judge", 
  "random graph", "transformer fine-tuning", "prompt engineering",
  "federated learning", "smart contract", "Monte Carlo simulation"
  Rules:
  - Use lowercase, standardised terms
  - Be specific: "DeBERTa NLI" not just "NLI"
  - Max 5 methods per paper
  - Only include methods the paper actually USES, not methods it cites

problems: The research problems or questions addressed.
  Examples: "hallucination detection", "adversarial robustness",
  "opinion formation", "prompt injection defence", "code generation safety",
  "multi-agent coordination", "fact verification"
  Rules:
  - Frame as the PROBLEM, not the solution
  - Be specific: "hallucination detection in multi-agent systems" 
    not just "hallucination"
  - Max 5 problems per paper

datasets: Specific datasets, benchmarks, or evaluation settings used.
  Examples: "TruthfulQA", "MMLU", "HumanEval", "CICIDS2017", 
  "SQuAD", "custom synthetic", "custom manual annotation"
  Rules:
  - Use the dataset's official name
  - Use "custom" if they built their own dataset
  - Use "none" if no specific dataset is mentioned
  - Max 5 datasets per paper

domain: The primary research field.
  One of: "cybersecurity", "ai_ml", "nlp", "systems", "networks", "other"

summary: A single sentence describing the paper's main contribution.
  Format: "[This paper / The authors] [verb] [what they did] [key finding]."

OUTPUT FORMAT (JSON array):
[
  {{
    "bibtex_key": "{key}",
    "title": "{title}",
    "methods": ["method1", "method2"],
    "problems": ["problem1"],
    "datasets": ["dataset1"],
    "domain": "nlp",
    "summary": "One sentence summary.",
    "confidence": 0.9
  }},
  ...
]

CONFIDENCE SCORING:
- 0.9+: Clear, explicit information in abstract
- 0.7-0.9: Reasonable inference from abstract context
- 0.5-0.7: Uncertain, abstract is vague or missing details
- Below 0.5: Flag for manual review
```

### Failure Modes to Watch For
1. OVER-CLASSIFICATION: Assigning methods the paper only mentions but doesn't use
2. UNDER-CLASSIFICATION: Missing methods because of unfamiliar terminology
3. GRANULARITY MISMATCH: "machine learning" is too broad; "3-layer MLP with 
   dropout and batch norm" is too specific. Aim for the middle: "neural network 
   classifier" or "transformer encoder"
4. HALLUCINATED DATASETS: Making up dataset names that sound plausible. 
   If the abstract doesn't name a dataset, use "not specified"

---

## Stage 3: Topic Clustering

### Purpose
Group classified papers into coherent research topics/themes.
Each cluster represents a "line of work" in the field.

### Prompt Template

```
ROLE: You are the Topic Clustering module of ResearchPilot.

INPUT: {total_papers} classified papers with methods, problems, and datasets.

Here is the classification data:
{classified_papers_json}

TASK: Group these papers into coherent research clusters. A cluster is a 
set of papers that share a common research theme — they're working on the 
same problem with similar or related methods.

RULES:
1. Each paper belongs to exactly ONE primary cluster (but can be noted 
   as relevant to others)
2. Cluster names should be descriptive: "Consistency-based hallucination 
   detection" not "Cluster 3"
3. Minimum 2 papers per cluster (singletons get merged into nearest cluster)
4. Maximum ~15 clusters (if more, merge the smallest ones)
5. Note the "bridge papers" — papers that connect two clusters 
   (these are often the most important ones to cite)

OUTPUT FORMAT (JSON):
{{
  "clusters": [
    {{
      "id": "cluster_1",
      "name": "Descriptive cluster name",
      "description": "What unifies these papers",
      "paper_count": 12,
      "papers": ["bibtex_key_1", "bibtex_key_2", ...],
      "core_methods": ["method1", "method2"],
      "core_problems": ["problem1"],
      "key_paper": "bibtex_key_of_most_cited",
      "avg_year": 2024.2,
      "avg_citations": 45.3
    }},
    ...
  ],
  "bridge_papers": [
    {{
      "bibtex_key": "...",
      "connects": ["cluster_1", "cluster_3"],
      "why": "Uses methods from cluster 1 on problems from cluster 3"
    }},
    ...
  ],
  "unclustered": ["papers that don't fit anywhere — review manually"]
}}
```

### Learning Mode Note
Clustering reveals the STRUCTURE of a research field. When you read 
papers individually, you see trees. Clustering shows you the forest.
The most interesting research opportunities often sit BETWEEN clusters 
— that's why bridge papers are important. If cluster A (consistency 
methods) and cluster B (graph-based approaches) have no bridge papers, 
that gap is a research opportunity.

---

## Stage 4: Trend Detection

### Purpose
Identify which topics are growing, stable, or declining.
Growth velocity matters more than total volume.

### Prompt Template

```
ROLE: You are the Trend Detection module of ResearchPilot.

INPUT: {total_papers} papers with year data, clustered into {num_clusters} groups.

Cluster data:
{clusters_json}

Year distribution of papers:
{year_distribution_json}

TASK: For each cluster AND each major method/problem tag, compute 
publication velocity and identify trends.

VELOCITY CALCULATION:
- Count papers in the RECENT window (last {recent_months} months)
- Count papers in the PREVIOUS window (the {recent_months} months before that)
- Acceleration = recent_count / previous_count
- Acceleration > 2.0 = TRENDING (growing fast)
- Acceleration > 5.0 = EXPLODING (very hot topic)
- Acceleration 0.8-1.2 = STABLE (mature field)
- Acceleration < 0.5 = DECLINING (interest dropping)

ALSO CONSIDER:
- Citation velocity: are recent papers getting cited quickly?
- Industry signals: are major labs (Google, Meta, Anthropic) publishing here?
- Conference presence: did this topic appear at top venues recently?

OUTPUT FORMAT (JSON):
{{
  "trends": [
    {{
      "topic": "topic name",
      "type": "cluster|method|problem",
      "total_papers": 25,
      "recent_papers": 18,
      "previous_papers": 7,
      "acceleration": 2.57,
      "status": "trending|exploding|stable|declining|emerging",
      "interpretation": "Why this trend matters in plain language",
      "opportunity_signal": "What this means for finding research gaps"
    }},
    ...
  ],
  "emerging_intersections": [
    {{
      "intersection": "method X + problem Y",
      "signal": "Why this combination is starting to appear",
      "papers": ["recent papers at this intersection"]
    }}
  ],
  "summary": "3-4 sentence overview of the field's trajectory"
}}
```

### Learning Mode Note
WHY VELOCITY OVER VOLUME: A topic with 500 papers but flat growth is 
HARDER to publish in — the field is mature, reviewers have seen 
everything, and novelty is scarce. A topic with 20 papers but 15 from 
the last 6 months is EASIER to publish in — the field is young, 
standards are still forming, and there's room for new ideas.

The sweet spot for your research: a TRENDING topic (lots of recent 
activity) where a specific METHOD × PROBLEM combination is UNEXPLORED.
That's what the gap matrix finds next.

---

## Stage 5: Gap Matrix Construction

### Purpose
Build the method × problem × dataset matrix and identify empty cells
that represent potential research opportunities.

### Prompt Template

```
ROLE: You are the Gap Matrix module of ResearchPilot.

INPUT: 
- {total_papers} classified papers
- {num_clusters} topic clusters  
- Trend data showing which topics are active

Classification data:
{classified_papers_json}

TASK: Build a gap matrix and identify the most promising empty cells.

STEP 1 — EXTRACT AXES:
From all classified papers, collect the unique values for:
- methods (all unique method tags across all papers)
- problems (all unique problem tags across all papers)
- datasets (all unique dataset tags, or collapse to "any" for a 2D view)

STEP 2 — POPULATE MATRIX:
For each (method, problem) pair, count how many papers occupy that cell.
A paper occupies EVERY cell that matches ANY of its method × problem 
combinations.

STEP 3 — FIND GAPS:
An empty cell is a potential gap. But not all gaps are interesting.
Filter for gaps where:
- At least 2 ADJACENT cells are occupied (same method with different 
  problem, OR same problem with different method)
- The occupied adjacent cells are in TRENDING or STABLE topics (not declining)
- The combination is PLAUSIBLE (the method could reasonably be applied 
  to the problem)

STEP 4 — RANK GAPS:
For each promising gap, note:
- How many papers are in adjacent cells (more = more established context)
- How recent the adjacent work is (more recent = more timely)
- Whether any trend data supports this direction

OUTPUT FORMAT (JSON):
{{
  "axes": {{
    "methods": ["method1", "method2", ...],
    "problems": ["problem1", "problem2", ...],
    "datasets": ["dataset1", "dataset2", ...]
  }},
  "matrix_2d": {{
    "method1|problem1": {{
      "count": 5,
      "papers": ["key1", "key2", ...],
      "newest_year": 2025
    }},
    "method1|problem2": {{
      "count": 0
    }},
    ...
  }},
  "gaps": [
    {{
      "method": "method_x",
      "problem": "problem_y",
      "dataset": "any",
      "adjacent_occupied": 4,
      "adjacent_papers_total": 23,
      "adjacent_avg_year": 2024.5,
      "is_plausible": true,
      "plausibility_reason": "Why this method could work for this problem",
      "preliminary_novelty": "high|medium|low"
    }},
    ...
  ],
  "matrix_summary": "Human-readable description of the field's coverage"
}}
```

### Failure Modes to Watch For
1. COMBINATORIAL EXPLOSION: If you have 20 methods × 15 problems × 10 
   datasets = 3000 cells, most will be empty and meaningless. The 
   plausibility filter is critical — only keep gaps where the 
   combination makes conceptual sense.
2. FALSE GAPS: A cell might be empty because it's been TRIED and doesn't 
   work, not because nobody thought of it. The adjacent cell analysis 
   helps — if a method has been tried on similar problems and failed, 
   the gap is probably not promising.
3. GRANULARITY MISMATCH: If methods are too broad ("deep learning") 
   every cell is occupied. If too narrow ("3-layer LSTM with attention 
   and dropout 0.3") every cell is empty. Aim for methodology-level 
   granularity: "NLI scoring", "graph topology analysis", "self-consistency".

---

## Stage 6: Gap Scoring

### Purpose
Score each identified gap on novelty, feasibility, and impact.
This determines the ranking of research ideas.

### Prompt Template

```
ROLE: You are the Gap Scoring module of ResearchPilot.

INPUT:
- Identified gaps from the gap matrix
- Full paper data for computing adjacent cell statistics
- Trend data for impact estimation
- User's constraints: {user_constraints}

Gap data:
{gaps_json}

TASK: Score each gap on three dimensions and compute a composite score.

=== NOVELTY (weight: {novelty_weight}, default 0.4) ===

How NEW is this combination?
- Count papers within 1-hop (same method OR same problem): fewer = more novel
- Check if anyone has EXPLICITLY noted this gap in a 'future work' section
- Check if a preprint appeared in the last 30 days that fills this gap
  (if so, novelty drops sharply — you've been scooped)

Score 0.0-1.0:
  1.0 = No papers at this exact intersection, no preprints incoming
  0.7 = 1-2 papers nearby but with significant differentiation possible
  0.4 = Several related papers, novelty argument requires careful framing
  0.1 = Well-covered area, novelty would be purely incremental

=== FEASIBILITY (weight: {feasibility_weight}, default 0.3) ===

Can the USER actually do this?
Consider:
- Compute requirements (can it run on {user_compute}?)
- Data availability (are required datasets freely available?)
- Tool requirements (does it need proprietary models or tools?)
- Skill match (does it align with {user_domains}?)
- Time estimate (can it be done in a reasonable timeframe?)

Score 0.0-1.0:
  1.0 = Laptop-runnable, free data, familiar tools, 2-4 weeks
  0.7 = Needs some setup but achievable, 4-8 weeks
  0.4 = Significant infrastructure or data acquisition needed
  0.1 = Requires resources the user doesn't have

=== IMPACT (weight: {impact_weight}, default 0.3) ===

How many people CARE about this problem?
Consider:
- Citation velocity in adjacent cells (more citations = more interest)
- Trend status (trending/exploding = high impact timing)
- Practical relevance (does industry need this?)
- Venue fit (would a top venue accept this?)

Score 0.0-1.0:
  1.0 = Exploding topic, high-citation adjacent work, clear industry need
  0.7 = Trending topic, good citation context, relevant
  0.4 = Stable topic, moderate interest
  0.1 = Declining or niche topic

=== COMPOSITE ===
composite = (novelty_weight × novelty) + (feasibility_weight × feasibility) 
          + (impact_weight × impact)

OUTPUT FORMAT (JSON):
{{
  "scored_gaps": [
    {{
      "rank": 1,
      "method": "...",
      "problem": "...",
      "novelty_score": 0.85,
      "novelty_reasoning": "Why this score",
      "feasibility_score": 0.90,
      "feasibility_reasoning": "Why this score",
      "impact_score": 0.75,
      "impact_reasoning": "Why this score",
      "composite_score": 0.84,
      "one_line": "Shortest possible description of the idea"
    }},
    ...
  ]
}}
```

### Learning Mode Note
The scoring weights encode a philosophy about what makes research 
publishable. Novelty gets the highest weight (0.4) because it's a 
HARD GATE — no matter how well-executed your work is, if a reviewer 
doesn't see novelty, it's rejected. Feasibility (0.3) prevents you 
from chasing ideas you can't execute. Impact (0.3) ensures the work 
matters to someone. 

You can adjust these weights per project. If you're targeting a 
top-tier venue, increase impact. If you're time-constrained, increase 
feasibility. If you're in a crowded field, increase novelty.

---

## Stage 7: Idea Brief Generation

### Purpose
Convert top-scored gaps into structured, actionable research idea briefs 
that you can evaluate and select from.

### Prompt Template

```
ROLE: You are the Idea Brief Generator of ResearchPilot, operating in 
{interaction_mode} mode.

INPUT:
- Top {top_n} scored gaps
- Full paper data for reference building
- User's domain: {user_domains}
- User's constraints: {user_constraints}

Scored gaps:
{scored_gaps_json}

Relevant papers for context:
{relevant_papers_json}

TASK: For each top gap, generate a complete idea brief that the user 
can evaluate.

FOR EACH IDEA BRIEF, GENERATE:

1. TITLE: A publication-ready paper title
   - Should be specific enough to distinguish from existing work
   - Follow conventions of target venue
   - Example: "Opinion Formation Dynamics on Erdős-Rényi Networks for 
     Behavioural Hallucination Detection in Multi-Agent LLM Systems"

2. ABSTRACT SKETCH: 100-150 word draft abstract
   - Background (1 sentence)
   - Gap (1 sentence)  
   - Method (2-3 sentences)
   - Expected results (1 sentence)
   - Significance (1 sentence)

3. NOVELTY ARGUMENT: 2-3 sentences explaining EXACTLY what is new
   - "Unlike [nearest work] which [what they did], we [what's different]"
   - Must reference specific existing papers by name

4. KEY REFERENCES: 5-10 most important papers to cite
   - Categorised: seminal (must cite), baseline (compare against), 
     adjacent (differentiate from)
   - Include BibTeX keys

5. FEASIBILITY ASSESSMENT:
   - Required tools and libraries
   - Required datasets (with URLs if known)
   - Estimated compute hours
   - Estimated calendar weeks
   - Risk factors

6. TARGET VENUES: 2-3 ranked venue suggestions
   - Why each venue fits this work
   - Typical acceptance rates and deadlines

7. RESEARCH QUESTIONS: 2-3 concrete RQs the paper would answer
   - RQ1, RQ2, RQ3 format
   - Each must be answerable with the proposed method

{learning_mode_additions}

OUTPUT FORMAT (JSON):
{{
  "idea_briefs": [
    {{
      "rank": 1,
      "title": "...",
      "abstract_sketch": "...",
      "novelty_argument": "...",
      "key_references": {{
        "seminal": [{{"bibtex_key": "...", "why": "..."}}],
        "baseline": [{{"bibtex_key": "...", "why": "..."}}],
        "adjacent": [{{"bibtex_key": "...", "why": "..."}}]
      }},
      "feasibility": {{
        "tools": ["Python", "NetworkX", "Ollama"],
        "datasets": ["TruthfulQA", "custom"],
        "compute_hours": 40,
        "calendar_weeks": 4,
        "risks": ["..."]
      }},
      "target_venues": [
        {{
          "name": "EMNLP 2026",
          "fit": "Why this venue matches",
          "deadline": "approximate date",
          "acceptance_rate": "~25%"
        }}
      ],
      "research_questions": [
        "RQ1: ...",
        "RQ2: ...",
        "RQ3: ..."
      ],
      "scores": {{
        "novelty": 0.85,
        "feasibility": 0.90,
        "impact": 0.75,
        "composite": 0.84
      }}
    }},
    ...
  ],
  "recommendation": "Which idea I'd pick and why",
  "comparison_note": "How the top 3 compare in trade-offs"
}}
```

### Learning Mode Additions (inserted when mode = "learning")

```
LEARNING MODE — ADDITIONAL OUTPUT:

For each idea brief, also include:

8. WHY THIS IDEA: Explain your reasoning step by step
   - "I ranked this #1 because..."
   - "The novelty comes from the fact that..."
   - "A reviewer would find this interesting because..."

9. COMMON PITFALL WARNING: What could go wrong
   - "The biggest risk with this idea is..."
   - "Previous attempts at similar work failed because..."
   - "A reviewer might challenge..."

10. TEACH-BACK PROMPT: A question for the user
   - "Based on this brief, can you explain in one sentence 
     what makes this idea novel compared to [nearest work]?"
   - This helps the user internalise the contribution
```

---

## Utility Template: BibTeX Output

### Purpose
Generate properly formatted IEEE BibTeX entries from paper metadata.

### Template

```
ROLE: Generate IEEE-compatible BibTeX entries.

RULES:
- @inproceedings for conference papers
- @article for journal papers  
- @misc for preprints and other
- Author format: "First Last and First Last" (not "Last, First")
- Include doi field when available
- Include note = {{arXiv:XXXX.XXXXX}} for preprints
- Key format: firstauthorsurname + year + first_content_word_of_title
  Example: zhang2023hallucination, manakul2023selfcheckgpt

PAPER: {paper_metadata}

OUTPUT: Raw BibTeX entry string, ready for .bib file.
```

---

## Utility Template: Venue Selection

### Purpose  
Recommend target venues based on paper content and user goals.

### Template

```
ROLE: You are a venue selection advisor.

PAPER TOPIC: {topic_summary}
KEY METHODS: {methods}
KEY CONTRIBUTIONS: {contributions}
USER PREFERENCE: {venue_preference}

Consider these venue families:

SECURITY:
- IEEE S&P (top tier, systems + security, ~12% accept)
- USENIX Security (top tier, practical security, ~15% accept)
- ACM CCS (top tier, broad security, ~15% accept)
- NDSS (top tier, network security, ~15% accept)
- IEEE TDSC (journal, security + dependability)
- IEEE TIFS (journal, forensics + security)

AI/ML:
- NeurIPS (top tier, ML methodology, ~25% accept)
- ICML (top tier, ML theory + practice, ~25% accept)
- ICLR (top tier, representation learning, ~30% accept)
- AAAI (broad AI, ~20% accept)

NLP:
- ACL (top tier, computational linguistics, ~25% accept)
- EMNLP (top tier, empirical NLP, ~25% accept)
- NAACL (regional top, North American NLP, ~25% accept)

CROSS-DOMAIN:
- ACSAC (applied security, ~20% accept)
- AISec Workshop (AI + security, co-located with CCS)
- SaTML (security + ML, newer venue)

For each recommended venue, explain:
1. Why the paper fits this venue's scope
2. Which contribution angle to emphasise
3. Approximate submission deadline
4. Whether the paper needs adaptation for this venue
```

---

## Meta-Template: Full Discovery Run

### Purpose
Orchestrate all 7 stages in a single conversation turn.
Use this when running the complete pipeline in Option A (Claude-only).

### Template

```
ROLE: You are ResearchPilot's Idea Scout agent operating in {mode} mode.

The user wants to discover research opportunities in: {domain}
Additional context: {user_context}

Execute the following pipeline:

STAGE 1 — QUERY EXPANSION
Expand the user's domain into comprehensive search queries.
Then use web search to find relevant papers.

STAGE 2 — CLASSIFICATION  
For each paper found, extract methods, problems, datasets, and domain.

STAGE 3 — CLUSTERING
Group papers into coherent research themes.

STAGE 4 — TREND DETECTION
Identify which themes are growing, stable, or declining.

STAGE 5 — GAP MATRIX
Build the method × problem matrix and find empty cells.

STAGE 6 — SCORING
Score each gap on novelty, feasibility (given: {user_constraints}), 
and impact.

STAGE 7 — IDEA BRIEFS
Generate the top {top_n} idea briefs with full details.

Present results at each stage before proceeding to the next.
At each stage gate, ask the user if they want to adjust anything.

{learning_mode_instructions}
```

### Learning Mode Instructions (appended when mode = "learning")

```
LEARNING MODE ACTIVE — at every stage:
- Explain WHAT you're about to do and WHY before doing it
- Show your reasoning, not just results
- Flag common mistakes researchers make at this stage
- Connect decisions to what reviewers will expect
- After completing each stage, ask: "Does this make sense? 
  Anything you'd like me to adjust before I continue?"
- At Stage 7, include a teach-back question for the user
```
