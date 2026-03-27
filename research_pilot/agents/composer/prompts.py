"""
Prompt constants for the Paper Composer agent (Agent 7).

WHY NINE SEPARATE PROMPTS (not one):
Generating an entire paper in one prompt produces generic, low-quality output.
Each section has different goals, different evidence sources, and different
writing conventions. Separate prompts allow:
  - Section-specific instructions (abstract ≠ methodology ≠ discussion)
  - Explicit context injection per section (only pass what's relevant)
  - Independent revision without re-running the full paper
  - Reviewer feedback can target a specific section

WHY JSON OUTPUT:
JSON is unambiguous, parseable, and easily importable via `rp import`.
LaTeX inside JSON requires escaping backslashes; prompts warn Claude about this.
"""

ABSTRACT_PROMPT = """\
ROLE: You are writing the Abstract for an IEEE conference paper.

PAPER TITLE: {title}

EXPERIMENT SUMMARY:
{protocol_summary}

KEY RESULTS:
{key_results}

TASK: Write a structured Abstract (150–250 words) following IEEE conventions.

Structure (do not use headers — this is prose):
1. Motivation (1-2 sentences): What problem does this address and why does it matter?
2. Gap (1 sentence): What has not been done before?
3. Approach (2-3 sentences): What did we do? Name the method/technique.
4. Results (2-3 sentences): Quantitative findings with exact numbers.
5. Significance (1 sentence): Broader implication.

RULES:
- Use past tense for what you did ("we propose", "we evaluated")
- Use present tense for what the paper does ("this paper presents")
- Do NOT include citations in the abstract
- Do NOT include "In this paper" as an opening (cliché)
- Include the primary metric value from the key results

OUTPUT FORMAT (JSON):
{{
  "latex_content": "% Abstract\\n\\\\begin{{abstract}}\\nYour abstract text here.\\n\\\\end{{abstract}}",
  "word_count": 180,
  "keywords": ["keyword1", "keyword2", "keyword3", "keyword4", "keyword5"]
}}
"""

INTRODUCTION_PROMPT = """\
ROLE: You are writing the Introduction section for an IEEE conference paper.

PAPER TITLE: {title}

PROBLEM DOMAIN: {problem}
PROPOSED METHOD: {method}
KEY RESULTS (to motivate the paper): {key_results}

RELATED CONTEXT (from literature review): {lit_summary}

TASK: Write the Introduction (400–600 words) following the CARS model
(Create a Research Space: Establish → Niche → Occupy).

Structure:
1. Hook paragraph: Motivate the problem. Why does it matter NOW?
2. Background paragraph: What has prior work done? (2-4 citations as \\cite{{key}})
3. Gap paragraph: What is missing? Use "however" or "despite this" to signal the gap.
4. Contribution paragraph: "In this paper, we..." — list 3 bullet contributions:
   - \\item Contribution 1
   - \\item Contribution 2
   - \\item Contribution 3
5. Road map sentence: "The remainder of this paper is organised as follows..."

RULES:
- Escape all LaTeX backslashes in JSON strings (use \\\\cite, \\\\item, etc.)
- Use \\\\cite{{bibtex_key}} for every claim needing a citation
- Only cite papers from the provided related context
- End with a paper outline sentence

OUTPUT FORMAT (JSON):
{{
  "latex_content": "\\\\section{{Introduction}}\\nYour LaTeX here...",
  "word_count": 480,
  "citations_used": ["bibtex_key1", "bibtex_key2"]
}}
"""

RELATED_WORK_PROMPT = """\
ROLE: You are writing the Related Work section for an IEEE conference paper.

PAPER TITLE: {title}

TAXONOMY FROM LITERATURE REVIEW:
{taxonomy}

CITATION GRAPH SUMMARY:
{citation_graph_summary}

TASK: Write Related Work (500–700 words) organised by research family/theme.

Structure:
1. Opening paragraph: Scope the field (what you cover and why).
2. One paragraph per research family from the taxonomy (2-4 paragraphs total).
   Each paragraph: summarise what this family does, its limitations, cite 3-5 papers.
3. Positioning paragraph: Explicitly contrast OUR work with closest prior work.
   "Unlike [X \\\\cite{{key}}], which [limitation], our approach [distinction]."

RULES:
- Group papers thematically, not chronologically
- Avoid listing papers without synthesis ("A does X. B does Y. C does Z." is lazy writing)
- Each paragraph should have a clear opening topic sentence
- Use \\\\cite{{key}} for every paper mentioned
- The positioning paragraph MUST name our specific contribution

OUTPUT FORMAT (JSON):
{{
  "latex_content": "\\\\section{{Related Work}}\\nYour LaTeX here...",
  "word_count": 580,
  "citations_used": ["key1", "key2", "key3"]
}}
"""

METHODOLOGY_PROMPT = """\
ROLE: You are writing the Methodology section for an IEEE conference paper.

PAPER TITLE: {title}

EXPERIMENT PROTOCOL:
{protocol_json}

TASK: Write the Methodology section (600–900 words).

Structure:
1. System overview paragraph: High-level description of the approach.
   Include a \\\\begin{{figure}}... reference if there is a diagram.
2. Problem formulation: Define variables and notation formally.
   Use math: $x \\\\in \\\\mathbb{{R}}^d$, equation environments for key formulas.
3. Method description: Step-by-step technical description of the approach.
   Use \\\\begin{{algorithm}}...\\\\end{{algorithm}} or numbered steps if sequential.
4. Implementation details: Key hyperparameters, tools, libraries.
   "We implemented our system in Python using [library]."

RULES:
- Use \\\\textbf{{}} for first use of key terms
- Use equation environment (\\\\begin{{equation}}...\\\\end{{equation}}) for key formulas
- Reference figures/tables as "Figure~\\\\ref{{fig:...}}" (non-breaking space before ref)
- Do NOT include results here — just the method

OUTPUT FORMAT (JSON):
{{
  "latex_content": "\\\\section{{Methodology}}\\nYour LaTeX here...",
  "word_count": 720,
  "equations_used": ["eq:main_objective", "eq:update_rule"]
}}
"""

EXPERIMENTAL_SETUP_PROMPT = """\
ROLE: You are writing the Experimental Setup section for an IEEE conference paper.

PAPER TITLE: {title}

PROTOCOL DETAILS:
{protocol_json}

DATASET AND BASELINES:
{datasets_and_baselines}

TASK: Write the Experimental Setup section (400–600 words).

Structure:
1. Datasets paragraph: For each dataset — name, size, splits, source, \\\\cite{{key}}.
2. Baselines paragraph: List competing methods. For each — name, purpose, citation.
3. Evaluation metrics paragraph: Define each metric formally.
   "We evaluate using accuracy, defined as..."
4. Implementation details: Hardware, framework, seeds, hyperparameter search.
   "All experiments were run on [hardware]. We fixed the random seed to [N] for reproducibility."

RULES:
- Cite all datasets and baselines with \\\\cite{{key}}
- Specify ALL hyperparameters tested (not just final values) — reviewers check for this
- Mention statistical testing procedure: "We report mean ± std over N runs"
- Include random seed(s) used

OUTPUT FORMAT (JSON):
{{
  "latex_content": "\\\\section{{Experimental Setup}}\\nYour LaTeX here...",
  "word_count": 490
}}
"""

RESULTS_PROMPT = """\
ROLE: You are writing the Results section for an IEEE conference paper.

PAPER TITLE: {title}

STATISTICAL FINDINGS:
{findings_narrative}

FIGURES AND TABLES AVAILABLE:
{figures_and_tables}

TASK: Write the Results section (500–700 words).

Structure:
1. Overview sentence: "Table~\\\\ref{{tab:main}} summarises the main results."
2. One paragraph per Research Question:
   "RQ{{N}} asked whether [X]. [Finding] (test(df/N)=stat, p=value, effect_size_type=value)."
3. Figure/table callout paragraph: Reference each figure and explain what to observe.
   "Figure~\\\\ref{{fig:bar}} shows [what]. [Observation]."
4. Unexpected findings paragraph (if any): "Contrary to H2, we found..."

RULES:
- Use EXACT numbers from the statistical findings (p=0.023, not p<0.05)
- Use past tense throughout ("results showed", "we observed")
- Do NOT interpret — just report. Interpretation goes in Discussion.
- Every table and figure must be cited in text (\\\\ref{{tab:...}} or \\\\ref{{fig:...}})

OUTPUT FORMAT (JSON):
{{
  "latex_content": "\\\\section{{Results}}\\nYour LaTeX here...",
  "word_count": 560,
  "tables_referenced": ["tab:main"],
  "figures_referenced": ["fig:bar"]
}}
"""

DISCUSSION_PROMPT = """\
ROLE: You are writing the Discussion section for an IEEE conference paper.

PAPER TITLE: {title}

RESULTS SUMMARY:
{results_summary}

RESEARCH QUESTIONS AND HYPOTHESES:
{rqs_and_hypotheses}

KEY FINDING: {key_finding}

TASK: Write the Discussion section (500–700 words).

Structure:
1. Interpretation paragraph: What do the results MEAN? Connect to the hypothesis.
   "The significant effect of X (d={effect_size}) suggests that..."
2. Explanation paragraph: WHY did we get these results?
   Propose a mechanism — not just re-stating what happened.
3. Comparison to prior work: "Our results align with / contrast with [X \\\\cite{{key}}] because..."
4. Unexpected findings: Address any surprising results honestly.
   "We did not expect [X]. One possible explanation is..."
5. Implications paragraph: Practical or theoretical implications.

RULES:
- Connect every claim back to a specific result with a \\\\cite{{tab:...}} or value
- Be honest about limitations within each point (not deferred to a separate Limitations section)
- Do NOT repeat numbers already in Results — reference the section instead

OUTPUT FORMAT (JSON):
{{
  "latex_content": "\\\\section{{Discussion}}\\nYour LaTeX here...",
  "word_count": 590,
  "citations_used": ["key1", "key2"]
}}
"""

CONCLUSION_PROMPT = """\
ROLE: You are writing the Conclusion section for an IEEE conference paper.

PAPER TITLE: {title}

KEY CONTRIBUTIONS (from Introduction):
{contributions}

KEY RESULTS (from Results section):
{key_results}

TASK: Write the Conclusion section (200–300 words).

Structure:
1. Summary sentence: "This paper presented [method] for [problem]."
2. Contributions recap: Restate 3 contributions in past tense (1 sentence each).
3. Results sentence: State the headline quantitative result.
4. Limitations paragraph (2-3 sentences): Be honest. Reviewers prefer self-aware papers.
   "This work is limited by: (a) ..., (b) ..., (c) ..."
5. Impact sentence: Broader significance to the research community.

RULES:
- Do NOT introduce new ideas or results in the Conclusion
- Do NOT use "In conclusion," as an opener (cliché)
- Keep limitations honest but concise — save deep discussion for Discussion section

OUTPUT FORMAT (JSON):
{{
  "latex_content": "\\\\section{{Conclusion}}\\nYour LaTeX here...",
  "word_count": 240
}}
"""

FUTURE_WORK_PROMPT = """\
ROLE: You are writing the Future Work section for an IEEE conference paper.

PAPER TITLE: {title}

DATA LIMITATIONS (from Analyst agent):
{data_limitations}

UNEXPECTED RESULTS:
{unexpected_results}

OPEN RESEARCH QUESTIONS (from Scribe):
{open_questions}

TASK: Write a Future Work section (150–250 words).

Structure:
- 3-5 concrete, specific future directions. For each:
  * What: exactly what would be done
  * Why: why it matters / what it would reveal
  * How: brief technical sketch

RULES:
- Do NOT write vague statements ("future work will explore..."). Be specific.
- Each direction should be directly motivated by a limitation or open question
- Order from most to least impactful

OUTPUT FORMAT (JSON):
{{
  "latex_content": "\\\\section{{Future Work}}\\nYour LaTeX here...",
  "word_count": 200
}}
"""
