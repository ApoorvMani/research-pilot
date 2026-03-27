"""
Literature Agent prompt constants.

WHY PROMPT CONSTANTS:
All Claude prompts are defined here as string constants so they can be
printed to the terminal for the user to copy into a Claude conversation
(Option A pattern). Keeping them in one file makes them easy to audit,
version, and eventually migrate to direct API calls (Option C).

Each prompt uses {placeholder} variables that the orchestrator fills in
with f-strings before printing.
"""

# ---------------------------------------------------------------------------
# Component 1: Systematic Search Plan
# ---------------------------------------------------------------------------

SYSTEMATIC_SEARCH_PROMPT = """\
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
"""

# ---------------------------------------------------------------------------
# Component 2: Snowball Analysis (Claude-assisted relevance filtering)
# ---------------------------------------------------------------------------

SNOWBALL_ANALYSIS_PROMPT = """\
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

I have already run the API calls and found these candidates:
{snowball_candidates_json}

OUTPUT: For each candidate, assess relevance and provide:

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
"""

# ---------------------------------------------------------------------------
# Component 3: Filter + Rank
# ---------------------------------------------------------------------------

FILTER_RANK_PROMPT = """\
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
"""

# ---------------------------------------------------------------------------
# Component 4: Structured Summarisation (run in batches of 5)
# ---------------------------------------------------------------------------

SUMMARISE_PROMPT = """\
ROLE: You are the Literature Agent's Summarisation module.

PAPERS TO SUMMARISE (batch {batch_num} of {total_batches}):
{papers_json}

OUR RESEARCH TOPIC: {idea_title}
OUR METHOD: {method}
OUR PROBLEM: {problem}

TASK: Extract a structured summary for each paper.
Use ONLY information from the abstract. Do not infer or guess.

For each paper, output:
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

OUTPUT FORMAT (JSON):
{{
  "summaries": [ ... list of summary objects above ... ]
}}
"""

# ---------------------------------------------------------------------------
# Component 5: Taxonomy Builder + Related Work Draft
# ---------------------------------------------------------------------------

TAXONOMY_PROMPT = """\
ROLE: You are the Literature Agent's Taxonomy Builder.

SUMMARISED PAPERS: {all_summaries_json}
OUR RESEARCH TOPIC: {idea_title}
OUR METHOD: {method}
OUR PROBLEM: {problem}

TASK: Build a taxonomy of approaches and draft the Related Work section.

STEP 1 — IDENTIFY FAMILIES:
Group papers into coherent research families based on their METHOD
or their APPROACH to the PROBLEM. Each family should contain 2+ papers.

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
      "papers": ["manakul2023selfcheckgpt", "friel2023chainpoll"],
      "description": "What unifies this family",
      "collective_limitation": "What they all miss that you address",
      "order": 1
    }}
  ],
  "related_work_draft": {{
    "paragraphs": [
      {{
        "family": "Consistency-based hallucination detection",
        "text": "The full paragraph text with \\\\cite{{}} commands...",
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
"""

# ---------------------------------------------------------------------------
# Component 6: Citation Chain Graph Analysis
# ---------------------------------------------------------------------------

CITATION_GRAPH_PROMPT = """\
ROLE: You are the Literature Agent's Citation Chain Graph builder.

INCLUDED PAPERS: {included_papers_with_citation_data}
CITATION GRAPH (built locally from metadata):
{graph_json}

TASK: Analyse the citation network and identify the structure of the field.

Based on the graph data above, identify and explain:

1. FOUNDATIONAL NODES: Papers cited by 5+ other included papers
   These are the papers everyone builds on. You MUST cite them.

2. FRONTIER NODES: Papers from last 12 months with no incoming edges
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
  "our_position": {{
    "builds_on": ["bibtex_key1", "bibtex_key2"],
    "extends": ["bibtex_key3"],
    "fills_gap_between": ["cluster_A", "cluster_B"],
    "differentiated_from": ["bibtex_key4"]
  }},
  "key_insights": [
    "Du et al. is the most central node — cited by 6 other included papers",
    "No edge exists between blockchain papers and hallucination papers — your work bridges this",
    "Chuang et al. is a frontier node with no followers yet — opportunity to be the first to build on it"
  ],
  "mermaid_improvements": "Any corrections to the auto-generated graph structure"
}}
"""

# ---------------------------------------------------------------------------
# Component 7: Gap Confirmation
# ---------------------------------------------------------------------------

GAP_CONFIRMATION_PROMPT = """\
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
  "gap_confirmed": true,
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
    "databases": ["Semantic Scholar", "arXiv", "IEEE Xplore"],
    "total_queries": 18,
    "total_raw_results": 847,
    "snowball_seeds": 8,
    "date_of_search": "{date_of_search}"
  }}
}}
"""
