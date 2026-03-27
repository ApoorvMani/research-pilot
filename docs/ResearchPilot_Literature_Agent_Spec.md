# ResearchPilot Literature Agent — Full Specification v1.0

## Overview

The Literature Agent takes a chosen research idea (from the Idea Scout) and produces a complete, citable literature review with structured summaries, taxonomy, citation chain graph, gap confirmation, and a running .bib file. It feeds directly into the Paper Composer's Related Work section and the Reviewer's novelty check.

---

## Component 1: Systematic Search

### Purpose
Run targeted, exhaustive queries around the specific chosen idea to find ALL relevant papers — not for discovery (that was the Idea Scout's job), but for completeness. A missed citation = potential rejection.

### Prompt Template

```
ROLE: You are the Literature Agent's Systematic Search module.

The user has chosen this research idea:
  Title: {idea_title}
  Gap location: {method} × {problem}
  Key terms: {key_terms}
  Nearest existing work: {nearest_papers}

TASK: Generate an exhaustive set of search queries that will find EVERY
paper a reviewer might expect to see cited. This is different from the
Idea Scout's broad search — here we need PRECISION and COMPLETENESS.

SEARCH STRATEGY:
1. CORE queries — exact topic match (3-5 queries)
   These must find papers directly on your topic.
   
2. METHOD queries — papers using the same technique on ANY problem (3-5 queries)
   If your method is "Erdős-Rényi random graphs", find every paper that uses 
   this method, even outside hallucination detection.

3. PROBLEM queries — papers addressing the same problem with ANY method (3-5 queries)
   If your problem is "hallucination detection in multi-agent systems", find 
   every approach to this problem, even ones using different methods.

4. ANCESTOR queries — seminal/foundational work that everything builds on (2-3 queries)
   The classic papers every reviewer expects. For hallucination: the original 
   SelfCheckGPT paper. For random graphs: Erdős & Rényi 1959.

5. COMPETITOR queries — most recent work that could overlap (2-3 queries)
   arXiv preprints from the last 3 months. This catches scooping risk.

For each query, specify:
- The exact search string
- Which database to search (Semantic Scholar, arXiv, Google Scholar, IEEE)
- Whether to use web search for non-indexed sources (blogs, proceedings)

OUTPUT FORMAT (JSON):
{{
  "search_plan": [
    {{
      "category": "core|method|problem|ancestor|competitor",
      "query": "search string",
      "target_database": "semantic_scholar|arxiv|ieee|web",
      "expected_papers": "what this should find",
      "priority": "must_find|should_find|nice_to_have"
    }}
  ],
  "seed_papers": [
    "Papers we already know are relevant (from Idea Scout)"
  ],
  "known_seminal": [
    "Foundational papers we must cite regardless of search results"
  ]
}}
```

---

## Component 2: Citation Snowballing

### Purpose
Follow citation chains forward and backward from seed papers to find
work that keyword search misses. This is how you discover papers that
use different terminology for the same concept.

### Logic

```
ROLE: You are the Literature Agent's Citation Snowball module.

SEED PAPERS: {seed_papers_with_ids}

TASK: For each seed paper, trace citations in both directions.

BACKWARD SNOWBALL (who did they cite?):
- Fetch the reference list of each seed paper
- For each reference, check: is it relevant to {method} or {problem}?
- If yes, add to the candidate list
- Recurse one more level on high-relevance finds (max depth = 2)

FORWARD SNOWBALL (who cited them?):
- Fetch the citation list of each seed paper
- For each citing paper, check: is it relevant?
- If yes, add to the candidate list
- Priority: papers from last 12 months (competition check)

STOPPING RULES:
- Max depth: 2 levels (seed → reference → reference's reference)
- Max candidates per seed: 50 (to prevent explosion)
- Stop early if a branch leads to clearly unrelated fields

OUTPUT: A list of newly discovered papers not found in keyword search,
with a note explaining HOW they were found (which seed, which direction,
which level). This audit trail proves thoroughness to reviewers.

OUTPUT FORMAT (JSON):
{{
  "snowball_results": [
    {{
      "paper_title": "...",
      "found_via": "backward from [seed_paper_key]",
      "depth": 1,
      "relevance_reason": "Uses same method on related problem",
      "relevance_score": 0.8
    }}
  ],
  "snowball_stats": {{
    "seeds_processed": 8,
    "backward_candidates": 127,
    "forward_candidates": 89,
    "after_relevance_filter": 34,
    "new_papers_not_in_keyword_search": 12
  }}
}}
```

### Learning Mode Note
Snowballing typically discovers 15-30% more relevant papers than keyword
search alone. These are often the papers that reviewers know about but you'd
miss — because they use different vocabulary or come from adjacent fields.
The audit trail ("found via backward snowball from Du et al.") is also
valuable for your own understanding of how the field is connected.

---

## Component 3: Filter + Rank

### Purpose
Apply inclusion/exclusion criteria and rank papers by relevance.
Not every search result deserves a spot in your Related Work.

### Prompt Template

```
ROLE: You are the Literature Agent's Filter and Ranking module.

CANDIDATE PAPERS: {all_candidates_json}
RESEARCH TOPIC: {idea_title}
GAP LOCATION: {method} × {problem}

TASK: Apply inclusion/exclusion criteria, then rank by relevance.

INCLUSION CRITERIA (paper must meet ALL):
- Written in English
- Published 2019 or later (unless seminal/foundational)
- Has an abstract available
- Addresses at least one of: {method}, {problem}, or a closely related concept

EXCLUSION CRITERIA (paper is excluded if ANY):
- Duplicate of another paper already included
- Extended abstract only (< 4 pages) unless from a top venue
- Retracted or superseded by a newer version
- Blog post or non-peer-reviewed source (unless uniquely important)

RELEVANCE SCORING (0.0 to 1.0):
- 1.0: Directly addresses same method AND same problem (closest competitor)
- 0.8: Addresses same problem with different method OR same method on different problem
- 0.6: Related method or related problem, clear conceptual overlap
- 0.4: Tangentially related, provides useful context or baseline
- 0.2: Background/foundational, necessary for completeness but not directly related

CATEGORISE each paper into one of:
- MUST_CITE: Seminal work, direct competitor, key baseline (relevance >= 0.8)
- SHOULD_CITE: Important context, related approach (relevance 0.5-0.8)
- COULD_CITE: Nice to have, shows breadth (relevance 0.3-0.5)
- EXCLUDE: Below threshold or fails criteria

OUTPUT FORMAT (JSON):
{{
  "included": [
    {{
      "bibtex_key": "...",
      "title": "...",
      "relevance_score": 0.9,
      "category": "must_cite",
      "reason": "Direct competitor — uses multi-agent debate for factuality"
    }}
  ],
  "excluded": [
    {{
      "title": "...",
      "exclusion_reason": "Extended abstract, 2 pages, no experimental results"
    }}
  ],
  "stats": {{
    "total_candidates": 156,
    "included": 42,
    "must_cite": 8,
    "should_cite": 18,
    "could_cite": 16,
    "excluded": 114
  }}
}}
```

---

## Component 4: Structured Summarisation

### Purpose
Extract a consistent, comparable summary from each included paper.
These summaries become the raw material for the Related Work section
and the comparison tables in the paper.

### Prompt Template

```
ROLE: You are the Literature Agent's Summarisation module.

PAPER TO SUMMARISE:
  Title: {title}
  Authors: {authors}
  Year: {year}
  Venue: {venue}
  Abstract: {abstract}

TASK: Extract a structured summary in this exact format.
Use ONLY information from the abstract. Do not infer or guess.

OUTPUT FORMAT (JSON):
{{
  "bibtex_key": "{key}",
  "one_line": "Single sentence: [Authors] [verb] [contribution].",
  
  "problem": "What problem does this paper address? (1-2 sentences)",
  "method": "What technique/approach do they use? (2-3 sentences)",
  "key_results": "What are their main findings? (1-2 sentences)",
  "limitations": "What limitations do they acknowledge? (1 sentence, or 'not stated')",
  "datasets": ["List of datasets/benchmarks used"],
  "metrics": ["List of evaluation metrics"],
  
  "relationship_to_our_work": {{
    "similarity": "How is this paper similar to ours? (1 sentence)",
    "difference": "How does our work differ? (1 sentence)",
    "type": "competitor|baseline|foundational|context|orthogonal"
  }},
  
  "citation_context": "How we would cite this paper in our Related Work. 
    Example: '[Key] proposed X, which achieves Y on Z. However, their 
    approach assumes A, which our work relaxes by B.'"
}}
```

### Learning Mode Note
The `citation_context` field is the most valuable output. It's a 
draft sentence you can drop directly into your Related Work section.
Writing these as you go means your Related Work writes itself — by
the time you've summarised all included papers, you have 30-40 draft
sentences that just need connecting prose.

The `relationship_to_our_work` field forces explicit differentiation.
For every paper you cite, you should be able to articulate in one 
sentence how your work is different. If you can't, that paper might 
be too close — which is either a novelty threat or a key baseline.

---

## Component 5: Taxonomy Builder + Related Work Draft

### Purpose
Group summarised papers into families of approaches and generate a
structured draft of the Related Work section.

### Prompt Template

```
ROLE: You are the Literature Agent's Taxonomy Builder.

SUMMARISED PAPERS: {all_summaries_json}
OUR RESEARCH TOPIC: {idea_title}
OUR METHOD: {method}
OUR PROBLEM: {problem}

TASK: Build a taxonomy of approaches and draft the Related Work section.

STEP 1 — IDENTIFY FAMILIES:
Group papers into coherent research families based on their METHOD 
or their APPROACH to the PROBLEM. Each family should contain 2+ papers.

Typical families for hallucination detection:
- Consistency-based detection (SelfCheckGPT, sampling approaches)
- NLI/entailment-based detection
- LLM-as-judge evaluation
- Multi-agent debate approaches
- Internal state probing
- Graph/network-based approaches
- Blockchain/audit approaches

STEP 2 — ORDER FAMILIES:
Order from most general/foundational to most specific/related to your work.
The last family before your contribution should be the CLOSEST existing work.
This creates a narrative funnel: broad context → narrowing → gap → your work.

STEP 3 — DRAFT RELATED WORK:
For each family, write a paragraph that:
- Opens with what unifies the family
- Summarises 2-4 key papers using the citation_context from summaries
- Notes the family's collective limitation that your work addresses
- Transitions to the next family

End with a GAP PARAGRAPH that explicitly states:
"Despite progress in [families listed], no existing work [your gap].
Our work addresses this by [your contribution]."

OUTPUT FORMAT (JSON):
{{
  "taxonomy": [
    {{
      "family_name": "Consistency-based hallucination detection",
      "papers": ["manakul2023selfcheckgpt", "friel2023chainpoll", ...],
      "description": "What unifies this family",
      "collective_limitation": "What they all miss that you address",
      "order": 1
    }}
  ],
  "related_work_draft": {{
    "paragraphs": [
      {{
        "family": "Consistency-based hallucination detection",
        "text": "The full paragraph text with \\cite{{}} commands...",
        "word_count": 120
      }}
    ],
    "gap_paragraph": "The concluding paragraph stating the gap...",
    "total_word_count": 680
  }},
  "missing_coverage_warning": [
    "Areas where we found few papers — may need additional search"
  ]
}}
```

### Learning Mode Note
The narrative funnel is a deliberate persuasion structure. By ordering
families from broad to narrow, you're subconsciously guiding the reader
to the same conclusion you reached: that the gap exists and is important.
The gap paragraph at the end should feel inevitable, not surprising. If a
reader reaches your gap statement and thinks "yes, obviously nobody has
done that," the Related Work section did its job.

---

## Component 6: Citation Chain Graph

### Purpose
Visualise the intellectual lineage of your research topic. Who cites
whom, which papers are foundational, which are at the frontier, and
where your work fits in the network.

### Design

```
ROLE: You are the Literature Agent's Citation Chain Graph builder.

INCLUDED PAPERS: {included_papers_with_citation_data}

TASK: Build a citation graph and identify the structure of the field.

NODES: Each included paper is a node.
  - Size = citation count (bigger = more influential)
  - Color = taxonomy family (from Component 5)
  - Shape: circle = standard, diamond = your paper's position

EDGES: Paper A → Paper B means A cites B.
  - Only include edges between papers in our included set
  - Edge thickness = number of shared citations (co-citation strength)

IDENTIFY:
1. FOUNDATIONAL NODES: Papers cited by 5+ other included papers
   These are the papers everyone builds on. You MUST cite them.

2. FRONTIER NODES: Papers from last 12 months with no incoming citations
   These are the cutting edge. Citing them shows currency.

3. BRIDGE NODES: Papers connecting two otherwise separate clusters
   These are the interdisciplinary papers that link communities.

4. ORPHAN NODES: Papers with no connections to other included papers
   These might be from a different community — verify relevance.

5. YOUR POSITION: Where your paper would sit in this graph
   Which foundational papers you build on, which frontier papers 
   you extend, and which gap in the graph you fill.

OUTPUT FORMAT (JSON):
{{
  "nodes": [
    {{
      "bibtex_key": "...",
      "title": "...",
      "year": 2024,
      "citations": 145,
      "family": "multi-agent debate",
      "role": "foundational|frontier|bridge|standard|orphan"
    }}
  ],
  "edges": [
    {{
      "from": "du2024improving",
      "to": "manakul2023selfcheckgpt",
      "type": "cites"
    }}
  ],
  "our_position": {{
    "builds_on": ["du2024improving", "chuang2024simulating"],
    "extends": ["huang2025resilience"],
    "fills_gap_between": ["cluster_B", "cluster_C"],
    "differentiated_from": ["chuang2024simulating"]
  }},
  "key_insights": [
    "Du et al. is the most central node — cited by 6 other included papers",
    "No edge exists between blockchain papers and hallucination papers — your work bridges this",
    "Chuang et al. is a frontier node with no followers yet — opportunity to be the first to build on it"
  ]
}}
```

### Visualisation
When rendered in Claude conversation, the citation chain graph is displayed
as an interactive network diagram where:
- Clicking a node shows the paper's summary
- Hovering shows citation count and family
- Your paper's position is highlighted
- Clusters are visually grouped by taxonomy family

---

## Component 7: Gap Confirmation Loop

### Purpose
After exhaustive search, explicitly confirm that the gap still exists.
This is the novelty proof that goes in your Introduction.

### Prompt Template

```
ROLE: You are the Literature Agent's Gap Confirmation module.

SEARCH COMPLETENESS:
  Total databases searched: {databases}
  Total queries executed: {query_count}
  Total raw results: {raw_count}
  After dedup: {dedup_count}
  After filtering: {included_count}
  Snowball seeds: {seed_count}
  Snowball new finds: {snowball_new_count}
  
INCLUDED PAPERS: {included_papers_json}
OUR PROPOSED CONTRIBUTION: {idea_title}
OUR METHOD: {method}
OUR PROBLEM: {problem}

TASK: Confirm or deny that the proposed gap exists.

CHECK 1 — EXACT MATCH:
Does any included paper do EXACTLY what we propose?
If yes: the gap does NOT exist. Alert the user immediately.
If no: proceed to Check 2.

CHECK 2 — NEAR MATCH:
List the 3 closest papers and explain precisely how they differ:
  Paper: [title]
  Similarity: [what overlaps]
  Difference: [what our work does that they don't]
  Threat level: low|medium|high

CHECK 3 — RECENCY CHECK:
Are there any arXiv preprints from the last 30 days that might
fill this gap? If yes: flag as scooping risk.

CHECK 4 — FUTURE WORK CHECK:
Did any included paper explicitly mention our approach in their
Future Work section? If yes: this validates the gap (someone 
recognised the opportunity but didn't pursue it).

OUTPUT FORMAT (JSON):
{{
  "gap_confirmed": true|false,
  "confidence": 0.95,
  "novelty_statement": "To the best of our knowledge, based on systematic
    search across [databases] covering [N] papers, no existing work 
    [specific gap description]. The closest work is [paper], which 
    [difference].",
  "nearest_3_papers": [
    {{
      "bibtex_key": "...",
      "similarity": "...",
      "difference": "...",
      "threat_level": "low"
    }}
  ],
  "scooping_risk": {{
    "detected": false,
    "details": "No preprints in last 30 days address this exact gap"
  }},
  "future_work_mentions": [
    "Chuang et al. (2024) suggest 'extending to hallucination detection' 
     as future work — validates our direction"
  ],
  "audit_trail": {{
    "databases": ["Semantic Scholar", "arXiv", "IEEE Xplore", "Google Scholar"],
    "total_queries": 18,
    "total_raw_results": 847,
    "snowball_seeds": 8,
    "date_of_search": "2026-03-15"
  }}
}}
```

### Learning Mode Note
The audit_trail is critical for academic integrity. When you write 
"to the best of our knowledge," a reviewer can legitimately ask "how 
hard did you look?" The audit trail answers: "we searched 4 databases 
with 18 queries, processed 847 results, and snowballed from 8 seed 
papers." That's a defensible claim of thoroughness.

The scooping_risk check is something most researchers forget until
it's too late. Running this check monthly during your project catches
the nightmare scenario where someone publishes your exact idea while
you're still running experiments.

---

## Full Pipeline: Literature Agent Session Flow

```
USER: "Run literature review for my hallucination detection project"

STEP 1 → Systematic Search
  Claude: "I'm going to search 4 databases with 18 targeted queries.
           Here's the search plan — does this look complete?"
  [Stage gate: user approves search plan]

STEP 2 → Citation Snowballing  
  Claude: "Found 312 papers. Now snowballing from your 8 seed papers.
           Backward search found 127 candidates, forward found 89.
           After filtering: 34 new papers not in keyword results."

STEP 3 → Filter + Rank
  Claude: "Total candidates: 346. After inclusion/exclusion: 42 papers.
           8 must-cite, 18 should-cite, 16 could-cite, 304 excluded.
           Here are the 8 must-cite papers — any I'm missing?"
  [Stage gate: user confirms must-cite list]

STEP 4 → Structured Summarisation
  Claude: "Summarising 42 papers. For each one, I'm extracting:
           problem, method, results, limitations, and how it relates
           to your work. This may take a few turns."

STEP 5 → Taxonomy + Related Work Draft
  Claude: "I've grouped the 42 papers into 6 families:
           1. Consistency-based detection (8 papers)
           2. LLM-as-judge evaluation (6 papers)
           3. Multi-agent debate (5 papers)
           4. Opinion dynamics + LLMs (3 papers)
           5. Multi-agent resilience (4 papers)
           6. Blockchain + AI accountability (2 papers)
           
           Here's a 680-word Related Work draft. Review?"
  [Stage gate: user reviews taxonomy and draft]

STEP 6 → Citation Chain Graph
  Claude: "Here's the citation network. Du et al. is the most central
           node. Your work bridges Cluster 3 and Cluster 4, which have
           no existing connection. Chuang et al. is your nearest 
           competitor — I've highlighted the differentiation."

STEP 7 → Gap Confirmation
  Claude: "GAP CONFIRMED (confidence: 0.95). Based on 4 databases,
           18 queries, 847 raw results, and 8 snowball seeds:
           no existing work combines network topology-based opinion
           formation analysis with hallucination detection. Nearest 
           work: Chuang et al. (2024), which studies opinion dynamics
           but not for hallucination detection.
           
           Novelty statement ready for your Introduction."

OUTPUT FILES:
  - literature_review_table.md (42 papers, sortable)
  - references.bib (42 IEEE-formatted entries)
  - taxonomy.json (6 families, structured)
  - related_work_draft.tex (LaTeX-ready, 680 words)
  - citation_chain.json (graph data for visualisation)
  - gap_confirmation.json (audit trail + novelty statement)
```

---

## Integration Points

| The Literature Agent feeds into... | What it provides |
|---|---|
| Paper Composer (Related Work section) | Taxonomy + draft paragraphs + .bib file |
| Paper Composer (Introduction) | Novelty statement from gap confirmation |
| Reviewer Agent | Must-cite list for completeness check |
| Idea Scout (validation) | Confirms the gap matrix cell is truly empty |
| Citation chain graph (core feature) | Nodes + edges + your position |
| Auto-generated Related Work (nice-to-have) | The taxonomy draft IS this feature |

---

## Key Differences from Idea Scout

| Dimension | Idea Scout | Literature Agent |
|---|---|---|
| Goal | Find what's missing | Find what exists |
| Search breadth | Very broad (8+ sources, all angles) | Focused (one topic, exhaustive) |
| Depth | Surface-level (title + abstract) | Deep (full summary per paper) |
| Output | Ranked gaps + idea briefs | Complete reference list + taxonomy + draft |
| Citation handling | Basic BibTeX for top references | Full .bib for all included papers |
| Novelty role | Identifies the gap | Confirms the gap holds under scrutiny |
| When it runs | Before you pick an idea | After you pick an idea |
| Failure mode | Bad idea selection | Missing citations → reviewer rejection |
