"""
Analyst agent prompt constants.

WHY THREE PROMPTS (not one):
- STAT_TEST_SELECTION: used only when the protocol doesn't pre-specify tests
  (i.e. user didn't run the Architect first). It asks Claude which tests
  to use given the data characteristics.
- INTERPRETATION: after running tests locally, asks Claude to interpret
  the numbers in plain language and connect to hypotheses.
- FINDINGS_NARRATIVE: generates the Results section prose.

WHY LOCAL TESTS + CLAUDE INTERPRETATION:
Running tests locally (scipy) is reproducible and auditable. Having Claude
interpret them adds the research context that scipy cannot provide:
"This medium effect size means the result is practically significant, not
just statistically significant" is not computable from p-values alone.
"""

STAT_TEST_SELECTION_PROMPT = """\
ROLE: You are the Analyst agent's statistical test selector.

DATA SUMMARY:
{data_summary}

NORMALITY TEST RESULTS (Shapiro-Wilk):
{normality_results}

RESEARCH QUESTIONS:
{rqs_text}

TASK: For each research question, recommend the appropriate statistical test.

Consider:
1. Data type (continuous, ordinal, categorical)
2. Number of groups (2 groups → t-test/Mann-Whitney; 3+ → ANOVA/Kruskal-Wallis)
3. Normality (normal → parametric; non-normal → non-parametric)
4. Independence (independent groups vs paired/repeated measures)
5. Whether Bonferroni correction is needed (3+ tests)

For each recommendation, explain WHY this test over alternatives.

OUTPUT FORMAT (JSON):
{{
  "recommended_tests": [
    {{
      "rq": "RQ1",
      "test": "Mann-Whitney U",
      "reason": "Non-normal distribution (Shapiro-Wilk p=0.002), 2 independent groups",
      "effect_size_measure": "rank-biserial r",
      "bonferroni": false,
      "alpha": 0.05,
      "why_not_ttest": "Data is non-normal; t-test assumes normality"
    }}
  ],
  "global_note": "Any overarching statistical design comment"
}}
"""

INTERPRETATION_PROMPT = """\
ROLE: You are the Analyst agent's interpretation module.

STATISTICAL RESULTS:
{test_results_json}

RESEARCH QUESTIONS:
{rqs_text}

PROTOCOL CONTEXT:
{protocol_summary}

TASK: For each statistical result, interpret the finding.

For each result:
1. Was the hypothesis supported, refuted, or inconclusive?
2. What does the effect size mean in practical terms?
   (Not just "medium effect" — what does d=0.62 mean for THIS experiment?)
3. Are there any concerns? (borderline p-value, small sample, multiple comparisons)
4. Any unexpected findings?

Also identify:
- The single most important finding across all RQs
- Any unexpected results that merit discussion
- Limitations suggested by the data itself

OUTPUT FORMAT (JSON):
{{
  "interpretations": [
    {{
      "rq": "RQ1",
      "finding": "Dense networks significantly reduce hallucination rate (p=0.023, r=0.62).",
      "hypothesis_outcome": "supported",
      "practical_significance": "Medium-large effect — density explains ~38% of variance in hallucination rate.",
      "concerns": ["Only 21 runs — borderline power for this effect size"],
      "why_this_test_explanation": "Mann-Whitney U was chosen because hallucination rates are non-normally distributed."
    }}
  ],
  "key_finding": "Network density is the strongest predictor of hallucination suppression.",
  "unexpected_results": ["Model diversity had no significant effect (contrary to H2)"],
  "data_limitations": ["Small N (21 runs) limits generalisability", "Single question set (TruthfulQA)"]
}}
"""

FINDINGS_NARRATIVE_PROMPT = """\
ROLE: You are the Analyst agent's findings narrator.

RESEARCH QUESTIONS:
{rqs_text}

STATISTICAL RESULTS WITH INTERPRETATIONS:
{full_results_json}

EXPERIMENT DESCRIPTION:
{protocol_summary}

TASK: Write the findings narrative for the Results section of the paper.

For each RQ, write 2-3 sentences:
  "RQ{{n}} asked whether [X]. Our results show [finding]
  ([test](df/N)=[stat], p=[value], [effect_size_type]=[value]),
  [interpretation in context]."

Connect each finding to its hypothesis explicitly.
Note unexpected results honestly (reviewers respect transparency).

RULES:
- Use past tense ("we observed", "results showed")
- Report exact numbers with appropriate precision (p=0.023, not p<0.05)
- Do NOT interpret in this section — just state what was found (discussion is separate)
- 350-500 words total

OUTPUT FORMAT (JSON):
{{
  "findings_per_rq": [
    {{
      "rq": "RQ1",
      "narrative": "RQ1 asked whether network topology affects hallucination propagation rate..."
    }}
  ],
  "overall_narrative": "Taken together, these results demonstrate...",
  "word_count": 380
}}
"""
