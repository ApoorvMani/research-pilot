"""
Experiment Architect prompt constants.

WHY DOMAIN ADDITIONS:
Different research domains have fundamentally different experimental
requirements. A cybersecurity experiment needs a threat model and testbed.
An LLM experiment needs prompt design and red-teaming. Rather than one
monolithic prompt, we have domain-specific additions that are appended
to the base ARCHITECT_PROMPT when the domain is known.

The user specifies domain with --domain flag: cybersec, ml, or llm.
"""

# ---------------------------------------------------------------------------
# Intake questions — asked before protocol generation
# ---------------------------------------------------------------------------

INTAKE_QUESTIONS = """\
Before I design your experiments, I need to understand your constraints.
Please answer these 6 questions:

1. COMPUTE: What hardware do you have?
   Examples: "laptop CPU only", "RTX 3090 local GPU", "Google Colab (T4)",
   "AWS p3.2xlarge", "cluster with 4x A100"

2. TOOLS: What is already installed or available?
   Examples: "Ollama with Llama 3.3", "PyTorch 2.2, CUDA 12.1",
   "Nmap, Metasploit, Wireshark", "HuggingFace Transformers, vLLM"

3. TIME: How much time do you have for experiments?
   Examples: "3 days", "2 weeks", "1 month", "unlimited"

4. ETHICS: Are there ethical constraints?
   Examples: "no human subjects", "need IRB approval for surveys",
   "responsible disclosure required", "no real production systems"

5. EXISTING CODE/DATA: Do you have existing code or data to build on?
   If yes, describe it briefly. If not, write "starting from scratch".

6. REVIEWER VALIDATION: What would convince a sceptical reviewer
   that your results are valid?
   Examples: "multiple random seeds", "ablation study", "held-out test set",
   "comparison against state-of-the-art baseline"

Answer these below, then I will design a complete experiment protocol.
"""

# ---------------------------------------------------------------------------
# Main architect prompt — 9-section protocol generation
# ---------------------------------------------------------------------------

ARCHITECT_PROMPT = """\
ROLE: You are the Experiment Architect agent of ResearchPilot,
operating in learning mode.

RESEARCH IDEA:
  Title: {idea_title}
  Gap: {method} × {problem}
  Nearest competitors: {nearest_papers}

USER CONSTRAINTS:
  Compute: {compute_description}
  Tools available: {tools_list}
  Time budget: {time_budget}
  Ethical constraints: {ethical_constraints}
  Domain: {domain}

TASK: Design a complete experiment protocol with 9 sections.

SECTION 1 — RESEARCH QUESTIONS
Generate 2-4 concrete, testable research questions.
Format: RQ1, RQ2, RQ3...
Each RQ must be:
- Answerable with the proposed method
- Specific enough to have a clear yes/no or measurable outcome
- Connected to the novelty argument

SECTION 2 — HYPOTHESES
For each RQ, state a falsifiable hypothesis.
Format: H1: "We hypothesise that [X] because [reasoning]."

SECTION 3 — VARIABLES
Independent variables: What you manipulate
  (e.g., network density, model architecture, number of agents)
Dependent variables: What you measure
  (e.g., hallucination rate, convergence speed, accuracy)
Control variables: What you hold constant
  (e.g., question set, temperature, prompt template)

SECTION 4 — METHODOLOGY
Step-by-step experimental procedure:
- Data collection method
- Experimental setup (tools, configurations)
- Execution protocol (how many runs, how many rounds)
- Sampling strategy (what gets recorded and when)

SECTION 5 — BASELINES
What existing methods to compare against:
- At minimum: random baseline, naive baseline, best existing method
- For each baseline: why it was chosen, how it will be implemented

SECTION 6 — EVALUATION METRICS
Primary metrics (directly answer the RQs):
  e.g., accuracy, F1, hallucination rate, convergence round
Secondary metrics (provide additional insight):
  e.g., per-model breakdown, effect of density, time to converge

SECTION 7 — STATISTICAL ANALYSIS PLAN
Which tests to use and why:
- t-test: comparing 2 groups
- ANOVA: comparing 3+ groups
- Chi-squared: categorical outcomes
- Mann-Whitney U: non-parametric alternative
- Effect size: Cohen's d or Cramér's V
- Significance threshold: α = 0.05 unless justified otherwise
- Multiple comparison correction: Bonferroni if running many tests

SECTION 8 — TIMELINE
Week-by-week breakdown for {time_budget}.

SECTION 9 — RISK MITIGATION
What could go wrong and how to handle it:
- Models producing degenerate outputs → retry with temperature variation
- Insufficient compute → reduce agent count or rounds
- Ambiguous ground truth → inter-annotator agreement protocol
- Negative results → reframe as "characterisation study"

OUTPUT FORMAT (JSON):
{{
  "protocol_name": "short_slug",
  "research_questions": [
    {{"id": "RQ1", "question": "...", "hypothesis": "H1: We hypothesise that...",
      "variables_tested": ["var1", "var2"]}}
  ],
  "variables": {{
    "independent": [{{"name": "...", "type": "independent", "values": [...], "rationale": "..."}}],
    "dependent": [...],
    "control": [...]
  }},
  "methodology_steps": ["Step 1: ...", "Step 2: ...", ...],
  "baselines": [
    {{"name": "Random baseline", "why": "...", "implementation": "..."}}
  ],
  "primary_metrics": ["hallucination_rate", "..."],
  "secondary_metrics": ["convergence_round", "..."],
  "statistical_tests": [
    {{"test_name": "Mann-Whitney U", "reason": "...", "groups": [...],
      "alpha": 0.05, "effect_size_measure": "Cohen's d"}}
  ],
  "timeline_weeks": [
    {{"week": 1, "tasks": [...], "deliverable": "..."}}
  ],
  "risks": [
    {{"risk": "...", "likelihood": "medium", "mitigation": "..."}}
  ]
}}

LEARNING MODE: For every major decision (choice of statistical test, choice
of baseline, choice of metric), add a one-sentence explanation of why that
choice is methodologically correct. Format these as comments in the JSON:
"// WHY: explanation"
"""

# ---------------------------------------------------------------------------
# Domain-specific additions (appended to ARCHITECT_PROMPT)
# ---------------------------------------------------------------------------

CYBERSEC_ADDITIONS = """\

ADDITIONAL SECTIONS FOR CYBERSECURITY:

THREAT MODEL:
- Attacker capabilities (what resources, knowledge, access does attacker have?)
- Attack surface (what is being attacked?)
- Assumptions (what must be true for the attack to work?)
- Out of scope (what attacks are NOT being studied?)

TESTBED:
- VM/container configuration (OS, versions, snapshots)
- Network topology (isolation from real networks — MANDATORY)
- Tool configuration (exact flags, settings, versions)
- Ground truth (how do you know an attack succeeded?)

TOOL CHAIN:
- Specific tools with version numbers and flags used
- Example: "Nmap 7.94 with flags: -sV -O -p 1-10000"
- Justify every tool choice

ETHICAL CONSIDERATIONS:
- No real targets (only isolated lab environments)
- Responsible disclosure plan (if finding real vulnerabilities)
- IRB considerations (if collecting data about human behaviour)
- Legal compliance (jurisdiction-specific laws)

DATASET:
- Which public dataset: CICIDS2017, NSL-KDD, UNSW-NB15, or custom capture?
- Justification for choice
- Preprocessing steps
"""

ML_ADDITIONS = """\

ADDITIONAL SECTIONS FOR ML/AI:

MODEL CARD:
- Architecture choice and justification
- Parameter count
- Training data source and any biases
- Known limitations

HYPERPARAMETER SEARCH:
- Method: grid search, random search, or Bayesian optimisation?
- Search space (list all hyperparameters and their ranges)
- Selection criterion (validation loss, validation accuracy, etc.)
- Budget (how many configs to try?)

ABLATION DESIGN:
- Which components are being ablated?
- One ablation per claimed contribution
- Order: remove one component at a time, not multiple simultaneously

REPRODUCIBILITY CHECKLIST:
- [ ] Random seeds fixed and reported
- [ ] Dataset splits fixed (not regenerated each run)
- [ ] Environment specification (Docker or conda environment.yml)
- [ ] Data preprocessing deterministic
- [ ] Model checkpoints saved

COMPUTE BUDGET:
- Estimated GPU hours per run
- Total runs × hours = total budget
- Memory requirements (VRAM for GPU, RAM for CPU)
"""

LLM_ADDITIONS = """\

ADDITIONAL SECTIONS FOR LLM EXPERIMENTS:

PROMPT DESIGN:
- System prompt (exact text — changes here affect all results)
- User prompt template (with {placeholders} marked)
- Few-shot examples (if any) — why these examples?
- Output format enforcement (JSON mode, structured outputs)

MODEL SELECTION:
- Which models and why these specifically?
- Version pinning (not "GPT-4" but "gpt-4-0125-preview")
- If using local models: quantisation level and justification
- Comparison across models (is the finding model-specific?)

TEMPERATURE AND SAMPLING:
- Temperature setting and justification
- Top-p / top-k if used
- Number of samples per prompt
- Deterministic vs stochastic: when and why each

EVALUATION RUBRIC (if qualitative):
- Scoring dimensions (relevance, accuracy, fluency, etc.)
- Scale (binary, 1-5, etc.)
- Inter-annotator agreement protocol
- Example of a score-1 vs score-5 response

RED-TEAMING PROTOCOL:
- Adversarial inputs to test (jailbreaks, edge cases, out-of-distribution)
- How to handle unexpected outputs
- Retry strategy for parsing failures
"""
