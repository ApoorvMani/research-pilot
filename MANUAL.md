# ResearchPilot — User Manual

> **End-to-end AI research co-pilot.** Takes you from a vague research domain to a
> submitted IEEE conference paper. 8 agents, each handling one phase.

---

## Table of Contents

1. [How it works](#1-how-it-works)
2. [Installation](#2-installation)
3. [Core concept: Option A (print-and-paste)](#3-core-concept-option-a-print-and-paste)
4. [Project management](#4-project-management)
5. [Agent 1 — Idea Scout](#5-agent-1--idea-scout)
6. [Agent 2 — Literature Agent](#6-agent-2--literature-agent)
7. [Agent 3 — Experiment Architect](#7-agent-3--experiment-architect)
8. [Agent 4 — Experiment Runner](#8-agent-4--experiment-runner)
9. [Agent 5 — Scribe](#9-agent-5--scribe)
10. [Agent 6 — Analyst](#10-agent-6--analyst)
11. [Agent 7 — Paper Composer](#11-agent-7--paper-composer)
12. [Agent 8 — Reviewer](#12-agent-8--reviewer)
13. [Utility commands](#13-utility-commands)
14. [Complete worked example](#14-complete-worked-example)
15. [File and session reference](#15-file-and-session-reference)
16. [FAQ and troubleshooting](#16-faq-and-troubleshooting)

---

## 1. How it works

ResearchPilot is a hybrid system:

- **Local Python** handles deterministic tasks: web scraping, deduplication, statistical tests, figure generation, LaTeX assembly, reference checking.
- **Claude** (you, pasting prompts) handles reasoning tasks: classifying papers, selecting tests, interpreting results, writing sections, reviewing arguments.

The pipeline is **linear but resumable** — every agent saves a session file, and you can restart or skip any stage.

```
Scout → Literature → Architect → Runner → Scribe → Analyst → Composer → Reviewer
  │          │           │          │        │         │          │          │
  └──────────┴───────────┴──────────┴────────┴─────────┴──────────┴──────────┘
                        All state stored in data/sessions/
```

---

## 2. Installation

```bash
git clone <repo>
cd research-pilot
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .

# Verify
rp --help
rp status
```

**Optional API keys** (set as environment variables or pass per-command):

| Variable | Purpose | Get it at |
|---|---|---|
| `S2_API_KEY` | Semantic Scholar (higher rate limit) | semanticscholar.org/product/api |
| `GITHUB_TOKEN` | GitHub trending + repo search | github.com/settings/tokens |

```bash
export S2_API_KEY="your_key_here"
export GITHUB_TOKEN="your_token_here"
```

Without keys the tools still work — just with lower rate limits.

**For paper compilation** (Agent 7 output):
```bash
# Ubuntu/Debian
sudo apt install texlive-full
# macOS
brew install --cask mactex
```

---

## 3. Core concept: Option A (print-and-paste)

ResearchPilot does **not** call the Claude API directly. Instead:

1. Each `rp` command runs local computation, then **prints a prompt** to your terminal.
2. You **copy that prompt** into Claude (claude.ai or your preferred interface).
3. Claude responds with a **JSON block**.
4. You **save that JSON** to a file, then pass it back to the next command.

**Why?** Full transparency — every prompt and response is visible. You can edit Claude's output before importing it. No API costs, no rate limits, no black boxes.

**Pattern:**
```bash
rp <command> [options]
# → terminal shows a prompt block

# Copy the prompt → paste into Claude → Claude responds with JSON
# Save the JSON to a file, e.g. response.json

rp import response.json          # for Scout classifications
rp compose --import-section ...  # for Composer sections
rp review --import-checklist ... # for Reviewer responses
```

---

## 4. Project management

A **project** is a manifest that stores all 8 agent session IDs under one ID. This lets you run commands with `--project <id>` instead of passing `--session`, `--arch-session`, `--lit-session` etc. everywhere.

### Create a project

```bash
rp project new "Opinion Dynamics for LLM Hallucination" \
    -d "Studying how hallucinations propagate in multi-agent networks"
```

Output:
```
Created project: opinion_dynamics_for_llm_ha_abc123
Use --project opinion_dynamics_for_llm_ha_abc123 with any rp command.
```

### Check progress

```bash
rp project status opinion_dynamics_for_llm_ha_abc123
```

Output:
```
Pipeline Status
┌───────────┬──────────────┬──────────┐
│ Agent     │ Session ID   │ Status   │
├───────────┼──────────────┼──────────┤
│ Scout     │ scout_ab1234 │ complete │
│ Literature│ lit_cd5678   │ complete │
│ Architect │ pending      │ pending  │
│ ...       │ ...          │ ...      │
└───────────┴──────────────┴──────────┘
```

### List all projects

```bash
rp project list
```

### Delete a project

```bash
rp project delete <project_id>
# Asks for confirmation. Does not delete session data files.
```

---

## 5. Agent 1 — Idea Scout

**What it does:** Searches Semantic Scholar, arXiv (and optionally CVE/NVD, GitHub trending) for recent papers, builds a gap matrix (method × problem), scores ideas by novelty/feasibility/impact, and prints a classification prompt.

### Basic usage

```bash
rp scout "hallucination detection in multi-agent LLMs" --months 12 --top 10
```

### All options

```
--months INTEGER        How far back to search (default: 12)
--top INTEGER           How many ideas to surface (default: 10)
--sources TEXT          Comma-separated: semantic_scholar,arxiv,cve,github
                        (default: semantic_scholar,arxiv)
--output TEXT           Save raw results to a JSON file
--s2-key TEXT           Semantic Scholar API key (or set S2_API_KEY env var)
--github-token TEXT     GitHub API token (or set GITHUB_TOKEN env var)
--novelty-weight FLOAT  Weight for novelty score (default: 0.4)
--feasibility-weight    Weight for feasibility (default: 0.3)
--impact-weight         Weight for impact (default: 0.3)
```

### Step-by-step

**Step 1: Run the scout**
```bash
rp scout "federated learning privacy attacks" --months 6 --sources semantic_scholar,arxiv,cve
```

The tool will:
- Search all sources and store papers in `data/papers.db`
- Print a classification prompt (Stage 4 of the Idea Scout pipeline)

**Step 2: Copy the prompt into Claude**

The terminal will show a large prompt block. Copy the entire thing (from `ROLE:` to the closing `}}`). Paste into Claude.

**Step 3: Save Claude's response**

Claude will respond with a JSON array. Save it:
```bash
# Paste Claude's response into a file
nano classified.json
# Paste, save, exit

# OR if you're comfortable with heredoc:
cat > classified.json << 'EOF'
[{"paper_id": "...", "domain": "...", ...}]
EOF
```

**Step 4: Import the classifications**
```bash
rp import classified.json
```

**Step 5: Check results**
```bash
rp status
rp search "federated learning"   # full-text search the local DB
rp export-bib -o references.bib  # export all papers as BibTeX
```

### Tips

- **Re-run with different sources**: `--sources semantic_scholar,arxiv,cve,github` adds CVE vulnerability data and GitHub trending repos — useful for cybersecurity topics.
- **Adjust scoring weights** for your field: for theory papers, raise `--novelty-weight 0.6`. For applied work, raise `--feasibility-weight 0.5`.
- **Narrow the time window**: `--months 3` for very hot topics, `--months 24` for foundational work.

---

## 6. Agent 2 — Literature Agent

**What it does:** Systematic search (8 sources), bidirectional snowballing via Semantic Scholar API, taxonomy building, citation graph (networkx), gap confirmation.

### Basic usage

```bash
rp literature "Opinion dynamics for hallucination detection" \
    --method "random graph" \
    --problem "hallucination propagation" \
    --s2-key $S2_API_KEY
```

### All options

```
TITLE (required)    Title/description of your proposed paper
--method TEXT       The method/technique you're proposing
--problem TEXT      The problem you're solving
--session TEXT      Resume an existing literature session
--s2-key TEXT       Semantic Scholar API key
--output-dir TEXT   Where to write literature_review.md, references.bib etc.
```

### Step-by-step

The Literature agent runs a **7-stage pipeline** — each stage prints a prompt, you paste into Claude, and the agent continues automatically.

**Stage 1 — Search plan** (Claude)
Claude designs a systematic search strategy: which databases, which query strings, which filters.

**Stage 2 — Paper fetch** (local, automatic)
ResearchPilot runs the searches against Semantic Scholar and arXiv using the strategy from Stage 1.

**Stage 3 — Snowballing** (local, automatic)
For each seed paper found, ResearchPilot calls `get_references()` and `get_citations()` on the S2 API, going 2 levels deep. Deduplicates results automatically.

**Stage 4 — Filter and rank** (Claude)
Claude receives all candidate papers (title + abstract) and returns inclusion/exclusion decisions with relevance scores.

**Stage 5 — Summarise** (Claude, batch of 5)
For each included paper, Claude returns a structured summary: contribution, method, limitations, relation to your work.

**Stage 6 — Taxonomy** (Claude)
Claude groups papers into research families and drafts a Related Work section outline.

**Stage 7 — Citation graph** (local, automatic)
ResearchPilot builds a networkx DiGraph of citations, classifies nodes as foundational/frontier/bridge/orphan, outputs `citation_chain.json` and a Mermaid diagram.

**Stage 8 — Gap confirmation** (Claude)
Claude confirms or denies that your proposed gap is genuinely unfilled, and drafts a novelty statement.

**Outputs written to `--output-dir`:**
- `literature_review.md` — structured literature summary
- `references.bib` — BibTeX for all included papers
- `citation_chain.json` — serialised citation graph
- `<session_id>_lit.json` — full session state

### Tips

- **Always set `--method` and `--problem`** — these are embedded in every prompt to keep Claude focused on your specific gap.
- **Resume a session** if you get interrupted: `--session <session_id>` (find IDs with `rp sessions`).
- **The snowball can find 200+ candidates** — Stage 4 filtering is where Claude cuts this to 30-50 relevant papers.

---

## 7. Agent 3 — Experiment Architect

**What it does:** Designs a complete experiment protocol with research questions, hypotheses, variables, statistical plan, baselines, timeline, and domain-specific additions (cybersec/ML/LLM).

### Basic usage

```bash
rp architect \
    --session <lit_session_id> \
    --compute "laptop with 16GB RAM" \
    --weeks 8 \
    --domain llm
```

### All options

```
--session TEXT      Literature session ID (loads context for protocol design)
--compute TEXT      Describe your compute: "laptop", "A100 GPU", "HPC cluster"
--weeks INTEGER     Weeks available (default: 8)
--domain TEXT       general | cybersec | ml | llm | nlp (default: general)
--output-dir TEXT   Where to write protocol.json
```

### Step-by-step

**Step 1: Answer intake questions**

The agent first prints 6 intake questions:
- What compute do you have?
- How many weeks?
- What ethical constraints apply?
- What tools/libraries are available?
- Any existing datasets?
- Any existing code?

Answer them in the terminal when prompted.

**Step 2: Claude generates the protocol**

A large 9-section protocol prompt is printed. Paste into Claude. Claude returns JSON with:
- Research questions (RQ1, RQ2, ...)
- Hypotheses (H1, H2, ...)
- Independent, dependent, and control variables
- Statistical tests to use (pre-specified, before seeing data)
- Baselines to compare against
- Dataset requirements
- Week-by-week timeline
- Ethical considerations

**Step 3: Save Claude's response as `protocol.json`**

```bash
cat > protocol.json << 'EOF'
<paste Claude's JSON here>
EOF
```

**Step 4: Verify**
```bash
cat protocol.json | python -m json.tool   # check it's valid JSON
```

The session is automatically saved. Use the printed session ID in later commands.

### Domain additions

| Domain | Extra sections added |
|---|---|
| `cybersec` | Threat model, testbed setup, toolchain, ethical review |
| `ml` | Model card, hyperparameter search, ablation study, reproducibility checklist |
| `llm` | Prompt design, model selection rationale, temperature tuning, red-teaming |
| `nlp` | Dataset provenance, tokenisation choices, evaluation suite |

---

## 8. Agent 4 — Experiment Runner

**What it does:** Reads your protocol and generates a complete, runnable Python experiment scaffold — all 8 files, ready to execute. Then prints a Claude prompt to fill in your experiment-specific logic.

### Basic usage

```bash
rp runner \
    --protocol protocol.json \
    --output-dir experiments/
```

### All options

```
--session TEXT     Architect session ID (auto-locates protocol.json)
--protocol PATH    Direct path to protocol.json
--output-dir TEXT  Where to write the experiment scaffold (default: experiments/)
```

### Generated files

Running `rp runner` creates:

```
experiments/<experiment_name>/
├── run_experiment.py     ← Main experiment script (fill in execute_single_run)
├── run_baselines.py      ← Baseline comparison script
├── collect_results.py    ← Aggregates raw CSVs into summary
├── config.yaml           ← All parameters in one place
├── requirements.txt      ← Python dependencies
├── setup.sh              ← Creates venv and installs deps
├── utils/
│   ├── logging_utils.py  ← Structured logging (Scribe reads this format)
│   └── checkpoint.py     ← Save/resume state for long runs
└── results/
    ├── raw/              ← Per-run CSV files go here
    └── processed/        ← Aggregated results go here
```

### Step-by-step

**Step 1: Generate scaffold**
```bash
rp runner --protocol protocol.json --output-dir experiments/
```

The scaffold is written immediately. Then a Claude prompt is printed asking Claude to fill in the `execute_single_run()` function body.

**Step 2: Fill in experiment logic**

Paste the prompt into Claude. Claude will return the implementation of `execute_single_run()` based on your protocol. Copy it into `run_experiment.py`.

**Step 3: Set up and run**
```bash
cd experiments/my_experiment/
bash setup.sh                    # creates venv, installs requirements.txt

# Dry run first (verifies config, no actual computation)
python run_experiment.py --dry-run

# Full run
python run_experiment.py

# Run baselines
python run_baselines.py

# Aggregate results
python collect_results.py
```

**Step 4: Check log format for Scribe**

`logging_utils.py` emits structured lines like:
```
2026-03-15 14:30:22 | INFO | Run 1/21 | START  | config: {"lr": 0.001, "epochs": 10}
2026-03-15 15:30:45 | INFO | Run 1/21 | COMPLETE | primary_metric=0.847
```

The Scribe agent parses these automatically. Do not change this format if you want automatic log ingestion.

### Tips

- **Edit `config.yaml`** before running — all hyperparameters live there.
- **Use `--dry-run`** to validate the full pipeline without expensive computation.
- **Checkpoint support is built in** — if a run crashes, re-running picks up from the last checkpoint.
- **The results CSV format** expected by the Analyst is:

  ```csv
  group,primary_metric,run_id
  condition_A,0.823,1
  condition_A,0.841,2
  condition_B,0.756,1
  ```

---

## 9. Agent 5 — Scribe

**What it does:** Parses experiment log files, populates a results table, and writes a timestamped Markdown lab notebook. Also prompts for reflective annotations.

### Basic usage

```bash
rp scribe \
    --logs-dir experiments/my_experiment/ \
    --experiment "Network Topology Study" \
    --output-dir notebooks/
```

### All options

```
--logs-dir TEXT    Directory with .log files from the Runner
--experiment TEXT  Name of the experiment (default: "experiment")
--output-dir TEXT  Where to write lab_notebook.md
--session TEXT     Resume an existing Scribe session
--project TEXT     Register this session against a project ID
```

### Step-by-step

**Step 1: Run the experiment** (Agent 4 output)

Make sure your experiment has completed and produced log files in the expected format.

**Step 2: Run the Scribe**
```bash
rp scribe \
    --logs-dir experiments/network_topology/ \
    --experiment "Network Topology Study" \
    --output-dir notebooks/
```

The Scribe:
1. Scans all `.log` files in `--logs-dir`
2. Extracts every `Run N/M | COMPLETE | primary_metric=X` line
3. Pairs them with config from `START` lines
4. Displays a preview table in the terminal
5. Prints the reflection prompt (3 learning-mode questions)

**Step 3: Answer the reflection questions**

The terminal shows 3 questions:
- What was the most surprising result?
- What would you do differently?
- What open questions remain?

Type your answers directly in the terminal. Press Enter twice when done.

**Step 4: Check the notebook**
```bash
cat notebooks/lab_notebook.md
```

The notebook contains:
- Research log (all recorded events with timestamps)
- Results table (one row per completed run)
- Open questions checklist
- Your reflections

### Recording events manually

You can also record decisions programmatically using the Python API:

```python
from research_pilot.agents.scribe.orchestrator import ScribeOrchestrator

scribe = ScribeOrchestrator("My Project", output_path="notebooks/nb.md")
scribe.record_event(
    phase="design",          # discovery|literature|design|experiment|analysis|writing|review
    agent="user",
    event_type="decision",   # decision|result|failure|observation|reflection
    title="Chose Adam optimiser",
    decision="Using Adam with lr=0.001",
    rationale="Converges faster than SGD on this loss landscape",
    alternatives=["SGD", "AdaGrad"],
)
scribe.generate_notebook()
```

---

## 10. Agent 6 — Analyst

**What it does:** Runs statistical tests locally (scipy), generates publication-quality figures (matplotlib, PDF, grayscale-friendly), and LaTeX tables (booktabs). Then prints Claude prompts for test rationale and findings narrative.

### Basic usage

```bash
rp analyse \
    --data-dir experiments/my_experiment/results/processed/ \
    --metric-col primary_metric \
    --group-col group \
    --output-dir analysis/
```

### All options

```
--data-dir TEXT    Directory with CSV files (or path to single CSV)
--group-col TEXT   Column name for group labels (default: group)
--metric-col TEXT  Column name for the metric (default: primary_metric)
--output-dir TEXT  Where to write figures, tables, session JSON
--session TEXT     Architect session ID (loads protocol for pre-specified tests)
--project TEXT     Register session against project ID
```

### Expected CSV format

```csv
group,primary_metric,run_id
dense_network,0.823,1
dense_network,0.841,2
sparse_network,0.712,1
sparse_network,0.698,2
```

Any number of groups is supported. Additional columns are included in descriptive stats but not in the primary comparison test.

### Step-by-step

**Step 1: Run the Analyst**
```bash
rp analyse \
    --data-dir experiments/results/processed/ \
    --metric-col accuracy \
    --output-dir analysis/
```

Local computation (automatic):
- Descriptive statistics (mean, std, min, max, quartiles, Shapiro-Wilk normality test)
- Selects appropriate test: t-test (2 normal groups), Mann-Whitney U (2 non-normal), ANOVA (3+ normal), Kruskal-Wallis (3+ non-normal)
- Computes Cohen's d / rank-biserial r / η² effect sizes
- Generates bar chart + box plot as PDF in `analysis/figures/`
- Generates main results table + descriptive table as .tex in `analysis/tables/`

**Step 2: Claude selects tests** (if no protocol pre-specifies them)

A prompt is printed with the Shapiro-Wilk results and data characteristics. Claude recommends which tests to use and why. This output is for your records — the tests have already been run locally.

**Step 3: Claude interprets results**

A second prompt is printed with all test statistics. Claude interprets:
- Was the hypothesis supported?
- What does the effect size mean practically?
- Any concerns (borderline p-value, small N, multiple comparison issues)?
- The single most important finding.

**Step 4: Claude writes the findings narrative**

A third prompt produces the Results section prose with exact numbers:
> "RQ1 asked whether network density affects hallucination rate. Results showed a significant effect (Mann-Whitney U=142.0, p=0.003, r=0.71), with dense networks exhibiting substantially lower hallucination rates..."

Save this JSON as `findings.json`.

**Step 5: Check outputs**
```bash
ls analysis/figures/    # bar_chart.pdf, box_plot.pdf
ls analysis/tables/     # main_results.tex, descriptive.tex
```

### Tips

- **Figures are PDF** — vector format, infinitely scalable, directly usable with `\includegraphics` in LaTeX.
- **Figures are grayscale-friendly** — hatch patterns (/, \\, x, o) distinguish bars even when printed in black-and-white.
- **If you have an Architect session**, pass `--session <arch_session_id>` so the Analyst uses the pre-specified statistical tests from your protocol (pre-registration principle — tests chosen before seeing data).

---

## 11. Agent 7 — Paper Composer

**What it does:** Generates all 9 sections of an IEEE conference paper, one at a time, in the optimal writing order. Assembles a compilable LaTeX project.

### Basic usage

```bash
rp compose \
    --title "Network Topology Effects on Hallucination Propagation" \
    --authors "Alice Smith, Bob Jones" \
    --arch-session <architect_session_id> \
    --analyst-session <analyst_session_id> \
    --lit-session <literature_session_id> \
    --output-dir paper/
```

Or using a project:
```bash
rp compose --project <project_id> \
    --title "Network Topology Effects on Hallucination Propagation" \
    --authors "Alice Smith, Bob Jones"
```

### All options

```
--title TEXT            Paper title
--authors TEXT          Comma-separated author names
--session TEXT          Resume existing Composer session
--arch-session TEXT     Architect session ID
--analyst-session TEXT  Analyst session ID
--lit-session TEXT      Literature session ID
--project TEXT          Load all sessions from project ID
--output-dir TEXT       Paper output directory (default: data/paper/)
--assemble              Assemble main.tex when all sections are imported
--import-section TEXT   Name of section to import ("Abstract", "Introduction", etc.)
--section-file PATH     JSON file with Claude's section response
--bib-source PATH       .bib file to copy into the paper project
--figures-dir PATH      Directory with figure PDFs to copy in
--tables-dir PATH       Directory with table .tex files to copy in
```

### Writing order (bottom-up)

The Composer generates prompts in this order (not the final paper order):

1. **Methodology** — write the method first, everything else references it
2. **Experimental Setup** — write how you tested it
3. **Results** — what happened (exact numbers)
4. **Discussion** — what it means
5. **Conclusion** — summary + limitations
6. **Related Work** — position your work in the field
7. **Introduction** — now that you know your contributions, introduce them
8. **Abstract** — summary of everything (write last)
9. **Future Work** — what remains open

### Step-by-step

**Step 1: Start the Composer**
```bash
rp compose \
    --title "My Paper" \
    --authors "Alice Smith" \
    --project my_project_abc123
```

The terminal shows the session ID and prints the first prompt (Methodology).

**Step 2: Generate each section**

For each section, the terminal prints a prompt. Copy it into Claude. Claude returns a JSON block like:

```json
{
  "latex_content": "\\section{Methodology}\nWe propose...",
  "word_count": 720,
  "equations_used": ["eq:objective"]
}
```

Save to a file and import:

```bash
# Save Claude's response
cat > methodology.json << 'EOF'
{"latex_content": "\\section{Methodology}\n...", "word_count": 720}
EOF

# Import it
rp compose --session <composer_session_id> \
    --import-section "Methodology" \
    --section-file methodology.json
```

Repeat for all 9 sections.

**Step 3: Assemble the paper**

```bash
rp compose --session <composer_session_id> \
    --assemble \
    --bib-source references.bib \
    --figures-dir analysis/figures/ \
    --tables-dir analysis/tables/
```

This writes:
```
paper/paper/
├── main.tex        ← Full IEEE paper, ready to compile
├── references.bib  ← Your bibliography
├── figures/        ← Copied from analysis/figures/
├── tables/         ← Copied from analysis/tables/
├── compile.sh      ← Compilation script
└── .gitignore
```

**Step 4: Compile**

```bash
cd paper/paper/
bash compile.sh
# → main.pdf
```

Or manually:
```bash
pdflatex main.tex
bibtex main
pdflatex main.tex
pdflatex main.tex    # third pass resolves cross-references
```

### Section import reference

| Section name | JSON fields returned by Claude |
|---|---|
| `Abstract` | `latex_content`, `word_count`, `keywords` |
| `Introduction` | `latex_content`, `word_count`, `citations_used` |
| `Related Work` | `latex_content`, `word_count`, `citations_used` |
| `Methodology` | `latex_content`, `word_count`, `equations_used` |
| `Experimental Setup` | `latex_content`, `word_count` |
| `Results` | `latex_content`, `word_count`, `tables_referenced`, `figures_referenced` |
| `Discussion` | `latex_content`, `word_count`, `citations_used` |
| `Conclusion` | `latex_content`, `word_count` |
| `Future Work` | `latex_content`, `word_count` |

### Tips

- **Never regenerate all sections at once** — generate one, read it, then generate the next. Each section uses context from your earlier work.
- **You can re-import any section** — just run `--import-section` again with a new file. The old content is overwritten.
- **Check word budget**: Abstract 150–250, Introduction 400–600, Methodology 600–900. IEEE double-column papers are typically 6–8 pages total.
- **LaTeX escaping in JSON**: Backslashes in LaTeX must be doubled in JSON strings: `\\section{...}`, `\\cite{...}`.

---

## 12. Agent 8 — Reviewer

**What it does:** Runs local completeness checks (missing citations, broken figure/table cross-references), then prints two Claude prompts: a structured checklist review and an adversarial stress test. Supports up to 3 revision rounds.

### Basic usage

```bash
rp review \
    --paper-dir paper/paper/ \
    --composer-session <composer_session_id>
```

Or using a project:
```bash
rp review --project <project_id>
```

### All options

```
--paper-dir TEXT         Directory with main.tex (default: data/paper/)
--session TEXT           Resume existing Reviewer session
--composer-session TEXT  Composer session being reviewed
--project TEXT           Load paper dir from project
--import-checklist PATH  Import checklist JSON response
--import-stress PATH     Import stress test JSON response
```

### Step-by-step

**Step 1: Run the Reviewer**
```bash
rp review --paper-dir paper/paper/
```

Local checks run automatically:
- Scans `main.tex` for all `\cite{key}` references
- Scans `references.bib` for all `@article{key}` entries
- Reports: missing from .bib, orphaned .bib entries, broken `\ref{fig:...}`, broken `\ref{tab:...}`
- Approximate word count

Then two prompts are printed.

**Step 2: Checklist review** (Claude)

Copy the checklist prompt into Claude. Claude evaluates 15 criteria across:
- Technical correctness (claims supported, stats correct, effect sizes reported)
- Methodology (RQs defined, hypotheses stated, baselines sufficient, reproducibility)
- Writing (abstract complete, CARS structure, results exact, discussion vs results separated)
- Presentation (tables/figures cited, axes labelled, greyscale-friendly)
- References (all claims cited, seminal papers included)

Claude returns:
```json
{
  "checklist": [
    {"category": "METHODOLOGY", "criterion": "Baselines present",
     "passed": false, "comment": "Missing SOTA baseline (Smith 2023)",
     "severity": "critical"},
    ...
  ],
  "overall_recommendation": "major_revision",
  "summary": "...",
  "revision_instructions": ["Add SOTA baseline", "Report CI for all tests", ...]
}
```

**Step 3: Stress test** (Claude)

Copy the stress test prompt into Claude. Claude acts as a hostile reviewer checking for:
- Overclaiming (abstract says more than results support)
- Missing baselines (obvious competitors not compared)
- Cherry-picking (datasets/metrics chosen to favour your method)
- Ablation gaps (can't tell which component drives results)
- Reproducibility (could someone replicate from the paper alone?)
- External validity (do results generalise?)

**Step 4: Import both responses**

```bash
# Save Claude's responses
cat > checklist.json << 'EOF'
<checklist JSON>
EOF

cat > stress.json << 'EOF'
<stress test JSON>
EOF

# Import
rp review --session <reviewer_session_id> \
    --import-checklist checklist.json \
    --import-stress stress.json
```

The terminal shows:
- Round summary (X/15 checklist items passed)
- Critical failures list
- Fatal stress test issues
- Prioritised revision instructions
- Revision guidance prompt for round 2

**Step 5: Revise and repeat**

Fix the issues in your paper sections, re-import into the Composer, reassemble, then run round 2:

```bash
# After revisions:
rp review --session <reviewer_session_id>
# → prints round 2 prompts
```

Up to 3 rounds total (initial → major revision → minor revision).

### Severity levels

| Level | Meaning | Action |
|---|---|---|
| `critical` | Would cause desk rejection | Fix before submitting |
| `major` | Would cause major revision request | Should fix |
| `minor` | Polish issue | Fix if time permits |

---

## 13. Utility commands

### `rp status`
```bash
rp status
```
Shows: total papers in DB, classified count, by-domain breakdown, recent sessions.

### `rp sessions`
```bash
rp sessions
```
Lists all saved sessions with their session IDs — needed for `--session` flags.

### `rp search`
```bash
rp search "hallucination propagation" --limit 20
```
Full-text search (SQLite FTS5) across paper titles and abstracts in the local DB.

### `rp export-bib`
```bash
rp export-bib -o my_references.bib
```
Exports all papers in the local DB as IEEE-format BibTeX.

### `rp import`
```bash
rp import classified.json
```
Imports Claude's classification response from the Scout stage.

---

## 14. Complete worked example

**Topic:** "Does network topology affect hallucination propagation in multi-agent LLM systems?"

```bash
# ── Setup ──────────────────────────────────────────────────────────────────
cd research-pilot
source .venv/bin/activate
export S2_API_KEY="your_key"

# Create project
rp project new "Network Topology Hallucination Study" \
    -d "Random graph models for hallucination propagation in LLM networks"
# → project ID: network_topology_hallucination_abc123
PROJECT=network_topology_hallucination_abc123

# ── Agent 1: Scout ──────────────────────────────────────────────────────────
rp scout "hallucination propagation multi-agent LLM networks" \
    --months 18 --top 10 --sources semantic_scholar,arxiv
# → copy printed prompt into Claude, save response to classified.json
rp import classified.json
rp status   # verify papers were stored

# ── Agent 2: Literature ─────────────────────────────────────────────────────
rp literature "Network topology effects on LLM hallucination" \
    --method "random graph models" \
    --problem "hallucination propagation" \
    --s2-key $S2_API_KEY \
    --output-dir lit/
# → 7 stage-gate prompts, paste each into Claude in sequence
# → session ID printed at end, e.g. lit_f3a9b2c1

# ── Agent 3: Architect ──────────────────────────────────────────────────────
rp architect \
    --session lit_f3a9b2c1 \
    --compute "laptop 16GB RAM" \
    --weeks 6 \
    --domain llm
# → answer intake questions, then paste protocol prompt into Claude
# → save Claude's JSON as protocol.json
# → session ID: arch_7d4e1f8a

# ── Agent 4: Runner ─────────────────────────────────────────────────────────
rp runner --protocol protocol.json --output-dir experiments/
cd experiments/hallucination_propagation_study/
bash setup.sh

# Edit run_experiment.py: paste Claude's execute_single_run() implementation
python run_experiment.py --dry-run   # verify it works
python run_experiment.py             # run all 30 conditions
python run_baselines.py              # run baselines
python collect_results.py            # aggregate to results/processed/summary.csv
cd ../..

# ── Agent 5: Scribe ─────────────────────────────────────────────────────────
rp scribe \
    --logs-dir experiments/hallucination_propagation_study/ \
    --experiment "Network Topology Study" \
    --output-dir notebooks/ \
    --project $PROJECT
# → answer 3 reflection questions in terminal
# → writes notebooks/lab_notebook.md

# ── Agent 6: Analyst ────────────────────────────────────────────────────────
rp analyse \
    --data-dir experiments/hallucination_propagation_study/results/processed/ \
    --metric-col hallucination_rate \
    --group-col topology \
    --output-dir analysis/ \
    --project $PROJECT
# → paste 3 Claude prompts in sequence (test selection, interpretation, narrative)
# → analysis/figures/: bar_chart.pdf, box_plot.pdf
# → analysis/tables/: main_results.tex, descriptive.tex
# → session ID: analyst_2b6c9e3f

# ── Agent 7: Composer ───────────────────────────────────────────────────────
rp compose \
    --project $PROJECT \
    --title "Network Topology Effects on Hallucination Propagation in Multi-Agent LLM Systems" \
    --authors "Alice Smith, Bob Jones"
# → session ID: composer_8a1d5c7b

# For each of the 9 sections, paste the printed prompt into Claude,
# save response, and import:
for SECTION in "Methodology" "Experimental Setup" "Results" "Discussion" \
               "Conclusion" "Related Work" "Introduction" "Abstract" "Future Work"; do
    # (manually: paste prompt → save to section_name.json → import)
    rp compose \
        --session composer_8a1d5c7b \
        --import-section "$SECTION" \
        --section-file "${SECTION// /_}.json"
done

# Assemble
rp export-bib -o references.bib
rp compose \
    --session composer_8a1d5c7b \
    --assemble \
    --bib-source references.bib \
    --figures-dir analysis/figures/ \
    --tables-dir analysis/tables/

# Compile
cd paper/paper/ && bash compile.sh
# → main.pdf

# ── Agent 8: Reviewer ───────────────────────────────────────────────────────
rp review --project $PROJECT
# → local checks run automatically
# → paste checklist prompt into Claude, save as checklist.json
# → paste stress test prompt into Claude, save as stress.json
rp review \
    --session <reviewer_session_id> \
    --import-checklist checklist.json \
    --import-stress stress.json
# → revision instructions printed
# → fix issues, re-import sections, reassemble, run round 2...

# Check final project status
rp project status $PROJECT
```

---

## 15. File and session reference

### Where things live

```
research-pilot/
├── data/
│   ├── papers.db         ← SQLite paper database (FTS5)
│   ├── sessions/         ← All agent session JSON files
│   ├── projects/         ← Project manifest files
│   ├── notebooks/        ← Scribe output (lab_notebook.md)
│   ├── paper/            ← Composer output (main.tex)
│   └── analysis/         ← Analyst output (figures/, tables/)
├── experiments/          ← Runner scaffold (run_experiment.py etc.)
└── docs/                 ← Spec documents
```

### Session ID format

Each agent generates a session ID automatically:

| Agent | ID format | Example |
|---|---|---|
| Scout | random UUID prefix | `a3f7b2d1` |
| Literature | `lit_` + UUID | `lit_f3a9b2c1` |
| Architect | `arch_` + UUID | `arch_7d4e1f8a` |
| Runner | `runner_` + UUID | `runner_5c2e9b6f` |
| Scribe | `scribe_` + UUID | `scribe_1a4d7c8e` |
| Analyst | UUID | `2b6c9e3f` |
| Composer | `composer_` + UUID | `composer_8a1d5c7b` |
| Reviewer | `reviewer_` + UUID | `reviewer_3f7a2c9d` |

Find all session IDs:
```bash
rp sessions
ls data/sessions/
```

### Key data formats

**Results CSV** (what the Analyst reads):
```csv
group,primary_metric,run_id
condition_A,0.823,1
condition_B,0.712,1
```

**Log format** (what the Scribe reads):
```
2026-03-15 14:30:22 | INFO | Run 1/21 | START    | config: {"lr": 0.001}
2026-03-15 15:30:45 | INFO | Run 1/21 | COMPLETE | primary_metric=0.847
```

---

## 16. FAQ and troubleshooting

**Q: I ran `rp scout` but the prompt is very long. Is that normal?**
Yes. The Scout classification prompt includes all paper titles and abstracts. For 50+ papers it can be 5,000+ words. Claude handles this fine with a large context window.

**Q: Claude returned JSON with extra text around it. What do I save?**
Save only the JSON block (starting with `{` or `[`, ending with `}` or `]`). Strip any introductory sentences Claude adds before or after the JSON.

**Q: `rp analyse` says "No data loaded".**
Check that your CSV files are in `--data-dir` and have the columns specified by `--group-col` and `--metric-col`. Run `head experiments/results/processed/summary.csv` to verify column names.

**Q: `pdflatex main.tex` fails with "File ieeetran.cls not found".**
Install a full LaTeX distribution: `sudo apt install texlive-full` (Linux) or download MacTeX (macOS). The IEEEtran class is included in texlive-publishers.

**Q: `rp literature` stage 3 (snowballing) is slow.**
Snowballing calls the S2 API for every seed paper. Set `S2_API_KEY` to get higher rate limits (100 req/s vs 1 req/s unauthenticated). The progress bar shows remaining requests.

**Q: I want to regenerate one paper section without redoing all 9.**
```bash
rp compose --session <composer_session_id> \
    --import-section "Discussion" \
    --section-file new_discussion.json
```
Then reassemble: `rp compose --session <id> --assemble ...`

**Q: Can I use an existing .bib file from Zotero/Mendeley?**
Yes — pass it to `--bib-source` during assembly:
```bash
rp compose --session <id> --assemble --bib-source ~/Zotero/my_refs.bib
```

**Q: The Reviewer found missing citations but my .bib file has them.**
The checker matches `\cite{key}` against BibTeX `@article{key}`. Check that the exact key string matches — BibTeX keys are case-sensitive.

**Q: How do I run just the statistical tests without the Claude prompts?**
Use the Python API directly:
```python
from research_pilot.agents.analyst.stats import run_ttest, descriptive_stats

group_a = [0.82, 0.84, 0.87, 0.79, 0.81]
group_b = [0.71, 0.68, 0.73, 0.70, 0.69]

result = run_ttest(group_a, group_b, ["Dense", "Sparse"], rq="RQ1")
print(f"p={result.p_value:.3f}, d={result.effect_size:.2f}, {result.effect_interpretation}")
```

**Q: Can I skip an agent?**
Yes — every `--session` flag is optional. If you already have a protocol, skip straight to `rp runner --protocol protocol.json`. If you already have results CSVs, skip straight to `rp analyse`.

**Q: How do I back up everything?**
```bash
tar -czf research_pilot_backup_$(date +%Y%m%d).tar.gz \
    data/ experiments/ paper/ notebooks/ analysis/ references.bib
```

---

*ResearchPilot — built with Python 3.11, Click, Rich, scipy, matplotlib, networkx, sqlite3.*
