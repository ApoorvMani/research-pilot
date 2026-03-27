"""
Experiment Runner prompt constants.

WHY ONLY ONE PROMPT:
The Runner's local scaffold generation handles everything except the
experiment-specific logic inside `execute_single_run()`. That one function
body is the only thing Claude needs to fill in — it knows the protocol
(RQs, variables, methodology steps) and generates the actual computation.

The prompt is deliberately focused: we give Claude the full protocol context
and ask for only the function body. This produces tight, correct code
rather than a generic experiment script.
"""

# ---------------------------------------------------------------------------
# Runner Prompt — tells Claude what experiment logic to fill in
# ---------------------------------------------------------------------------

RUNNER_PROMPT = """\
ROLE: You are the Experiment Runner agent of ResearchPilot.

EXPERIMENT PROTOCOL:
{protocol_summary}

RESEARCH QUESTIONS:
{rqs_text}

INDEPENDENT VARIABLES:
{independent_vars}

DEPENDENT VARIABLES (to measure):
{dependent_vars}

METHODOLOGY STEPS:
{methodology_steps}

COMPUTE ENVIRONMENT: {compute_description}

EXISTING SCAFFOLD:
The following files have already been generated:
  run_experiment.py     — main loop with checkpointing and logging
  run_baselines.py      — baseline comparison scripts (stubs)
  collect_results.py    — result aggregation
  config.yaml           — all parameters
  requirements.txt      — dependencies
  setup.sh              — environment setup
  utils/logging_utils.py
  utils/checkpoint.py
  utils/metrics.py

TASK: Fill in the `execute_single_run()` function body in run_experiment.py.

The function signature is:
  def execute_single_run(config: dict, run_idx: int) -> dict:

RULES:
1. The function must return a dict with at least:
   {{"primary_metric": float, "run_idx": int, "timestamp": str}}
2. All parameters must come from `config` (not hardcoded)
3. The function must handle a single run (outer loop handles repetition)
4. Include print/log statements for progress within the run
5. Handle errors within the function — don't let exceptions propagate
6. If using models or APIs, include timeout handling

ALSO FILL IN (in run_baselines.py):
  run_sota_baseline() — the state-of-the-art baseline implementation

OUTPUT FORMAT:
Provide two code blocks:

```python
# execute_single_run() — paste into run_experiment.py
def execute_single_run(config: dict, run_idx: int) -> dict:
    # ... your implementation here
```

```python
# run_sota_baseline() — paste into run_baselines.py
def run_sota_baseline(config: dict, n_runs: int) -> list[dict]:
    # ... your implementation here
```

LEARNING MODE: After each code block, explain:
- WHY this implementation approach (not just what it does)
- What the most common error is when running this type of experiment
- How to verify the implementation is working correctly
"""
