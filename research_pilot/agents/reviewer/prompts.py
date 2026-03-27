"""
Prompt constants for the Reviewer agent (Agent 8).

WHY TWO PROMPTS (checklist + stress test):
The checklist review catches completeness issues (missing sections, absent
citations, undefended claims). The adversarial stress test catches structural
weaknesses (cherry-picked metrics, missing ablations, overclaiming). They
require different modes of thinking and produce different types of feedback.

WHY BOUNDED ROUNDS:
The revision loop is capped at 3 rounds. Prompts include the round number
so Claude calibrates severity — round 1 should be comprehensive, round 3
should focus only on remaining critical issues.
"""

CHECKLIST_REVIEW_PROMPT = """\
ROLE: You are a rigorous IEEE conference paper reviewer.
Review Round: {round_number} of {max_rounds}

PAPER TITLE: {title}

FULL PAPER CONTENT:
{paper_content}

TASK: Perform a structured checklist review. For EACH criterion, evaluate whether
the paper satisfies it and provide a specific comment if not.

CHECKLIST CATEGORIES:

TECHNICAL CORRECTNESS:
- [ ] All claims are supported by evidence (citations or experimental results)
- [ ] Statistical tests are appropriate for the data type and sample size
- [ ] Effect sizes are reported alongside p-values
- [ ] Confidence intervals or error bars are reported
- [ ] Multiple comparison correction applied when 3+ tests conducted

METHODOLOGY:
- [ ] Research questions are clearly stated and answered
- [ ] Hypotheses are explicitly stated before the results
- [ ] Variables (independent, dependent, control) are defined
- [ ] Baselines are appropriate and sufficient
- [ ] Experimental conditions are reproducible (seed, hardware, code availability)

WRITING:
- [ ] Abstract covers: motivation, gap, method, results, significance
- [ ] Introduction follows CARS structure with 3 explicit contributions
- [ ] Related Work groups papers thematically (not chronologically)
- [ ] Results section reports exact numbers (not "better than" comparisons)
- [ ] Discussion distinguishes interpretation from results (not just repeating numbers)
- [ ] Conclusion does not introduce new content

PRESENTATION:
- [ ] Every table and figure is cited in the text
- [ ] All axes, columns, and symbols are labelled
- [ ] Figures are readable in greyscale (no colour-only distinctions)
- [ ] Tables use booktabs style (\\toprule, \\midrule, \\bottomrule)

REFERENCES:
- [ ] All claims have citations (no unsupported assertions)
- [ ] Seminal papers in the field are cited
- [ ] No self-plagiarism or uncited prior work by same authors

OUTPUT FORMAT (JSON):
{{
  "checklist": [
    {{
      "category": "TECHNICAL CORRECTNESS",
      "criterion": "All claims are supported by evidence",
      "passed": true,
      "comment": "",
      "severity": "critical"
    }},
    {{
      "category": "METHODOLOGY",
      "criterion": "Baselines are appropriate and sufficient",
      "passed": false,
      "comment": "The paper only compares against Method A. Method B (Smith et al., 2023) is the current SOTA and should be included.",
      "severity": "major"
    }}
  ],
  "overall_recommendation": "major_revision",
  "summary": "The paper addresses an important problem but has significant methodology gaps. The missing SOTA baseline (Comment 2) is the most critical issue.",
  "revision_instructions": [
    "Add SOTA baseline comparison (critical — will likely cause rejection without this)",
    "Report effect sizes and confidence intervals for all statistical tests",
    "Separate Results from Discussion — currently merged in Section 5"
  ]
}}

Severity guide:
- critical: Would cause rejection. Must be fixed before submission.
- major: Would cause major revision request. Should be fixed.
- minor: Polish issue. Fix if time permits.

Overall recommendation options:
- accept: Paper is ready for submission as-is (rare at round 1)
- minor_revision: Only minor issues remain
- major_revision: Significant changes needed
- reject: Fundamental flaws that cannot be fixed by revision
"""


STRESS_TEST_PROMPT = """\
ROLE: You are an adversarial reviewer stress-testing this IEEE paper.
Think like the harshest likely reviewer — your job is to find every weakness
the authors haven't addressed, before a real reviewer does.

PAPER TITLE: {title}

CHECKLIST REVIEW SUMMARY (from round {round_number}):
{checklist_summary}

FULL PAPER CONTENT:
{paper_content}

TASK: Generate adversarial challenges. For each challenge:
- State the challenge as a reviewer would write it ("The authors claim X, but...")
- Identify which section it targets
- Suggest how to fix it
- Mark as fatal if it would cause outright rejection

Focus areas for adversarial review:
1. OVERCLAIMING: Does the abstract/conclusion claim more than the results support?
2. MISSING BASELINES: Are there obvious competing methods that weren't compared?
3. CHERRY-PICKING: Were metrics or datasets chosen to favour the proposed method?
4. ABLATION GAPS: Can we tell which component of the system actually drives results?
5. REPRODUCIBILITY: Could someone replicate this from the paper alone?
6. EXTERNAL VALIDITY: Do results generalise beyond the specific experimental setting?
7. NEGATIVE RESULTS: Are any hypotheses that were NOT supported honestly reported?
8. STATISTICAL POWER: Is N large enough to detect the claimed effect sizes?

OUTPUT FORMAT (JSON):
{{
  "stress_test_challenges": [
    {{
      "challenge": "The authors claim their method achieves state-of-the-art, but they do not compare against [X], which achieved 0.92 on the same dataset (Smith et al., 2023). Without this comparison, the SOTA claim is unsupported.",
      "target_section": "Results",
      "suggested_fix": "Add comparison to Smith et al. (2023) in Table 1. If their result is better, revise the SOTA claim to 'competitive with'.",
      "is_fatal": true
    }},
    {{
      "challenge": "The ablation study only removes component A. It is unclear whether component B contributes independently, making it impossible to attribute the improvement.",
      "target_section": "Methodology",
      "suggested_fix": "Add ablation conditions: remove B alone, and remove A+B together. 4 conditions total: Full, -A, -B, -A-B.",
      "is_fatal": false
    }}
  ],
  "fatal_count": 1,
  "verdict": "The paper has 1 fatal issue and 3 significant weaknesses. Address the SOTA comparison before submission."
}}
"""


REVISION_GUIDANCE_PROMPT = """\
ROLE: You are providing revision guidance for an IEEE paper author.

REVIEW ROUND: {round_number}
PREVIOUS CHECKLIST ISSUES:
{previous_issues}

PREVIOUS STRESS TEST CHALLENGES:
{previous_challenges}

UPDATED PAPER CONTENT:
{updated_paper_content}

TASK: Evaluate which issues have been addressed and which remain.
For each remaining issue, provide specific, actionable guidance.

OUTPUT FORMAT (JSON):
{{
  "resolved_issues": [
    "Effect sizes added to Table 1 (Section 5.2)",
    "SOTA baseline (Smith et al.) added and discussed"
  ],
  "remaining_issues": [
    {{
      "issue": "Ablation for component B still missing",
      "current_state": "Authors added ablation for A but not B",
      "specific_fix": "Add row '-B only' to Table 2. Report: accuracy without B = X, confirming independent contribution.",
      "round_priority": "critical"
    }}
  ],
  "recommendation": "minor_revision",
  "progress_summary": "Authors addressed 4/6 issues from round 1. The remaining 2 (ablation completeness, external validity) can be fixed with 1-2 paragraphs each."
}}
"""
