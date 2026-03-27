# ResearchPilot — Full System Specification

## 1. Architecture Decision

**Recommended: Hybrid System**

| Component | Where it lives | Why |
|-----------|---------------|-----|
| Orchestrator + AI agents | Claude Project (this interface) | Leverages your Pro sub, no extra API cost, built-in web search, file generation |
| Local toolkit | Python package on your machine | Runs experiments, compiles LaTeX, heavy scraping, tool automation |
| Paper output | LaTeX (IEEEtran.cls) | Compiles locally via TeXLive or Overleaf |
| Citation DB | Local BibTeX file (.bib) | Managed by the system, editable by you |
| Lab notebook | Markdown files (auto-generated) | Timestamped logs of every decision and result |

**Why not a standalone multi-agent framework (CrewAI/LangGraph)?**
- Requires a separate Claude API key and budget beyond Pro
- More complex setup, harder to iterate on
- You lose the interactive stage-gate workflow
- The Claude interface already provides web search, file creation, code execution

**Why not purely Claude Skills?**
- Can't run Nmap, Metasploit, or PyTorch training locally
- Can't maintain persistent state across sessions easily
- LaTeX compilation needs a local toolchain

**The hybrid gives you:** Claude as the brain (planning, writing, analysis, review) + your local machine as the hands (running experiments, compiling papers, heavy computation).

---

## 2. The Eight Agents

### Agent 1: Idea Scout

**Purpose:** Find research gaps, emerging trends, and novel angles in your chosen domain.

**Data sources (ranked by value):**
- **Semantic Scholar API** (free, 100 req/sec) — citation graphs, influence scores, trend detection
- **arXiv API** (free, unlimited) — latest preprints in cs.CR, cs.AI, cs.LG, cs.CL
- **CVE/NVD API** (free) — new vulnerabilities for security research
- **GitHub Trending** (scrape) — popular repos, emerging tools
- **Google Scholar** (via SerpAPI or scholarly) — broader academic coverage
- **Conference proceedings** (USENIX, IEEE S&P, NeurIPS, ICML, ACL) — scraped from program pages
- **Twitter/X research threads** (via web search) — early signals before papers drop
- **Tech blogs** (Anthropic, OpenAI, Google DeepMind, security firms) — industry research

**How it works:**
1. You give a broad domain: "LLM security" or "federated learning for IoT"
2. The scout searches across all sources for the last 6-12 months
3. It builds a **gap matrix**: what's been done vs. what hasn't
4. It generates 5-10 ranked research ideas with novelty scores
5. For each idea: related work count, feasibility estimate, potential impact

**Output:** A structured idea brief with: title, abstract sketch, key references, novelty argument, estimated effort.

**Stage gate:** You pick the idea (or ask for more).

---

### Agent 2: Literature Agent

**Purpose:** Comprehensive, systematic literature review with proper citation management.

**Capabilities:**
- Search across Semantic Scholar, arXiv, IEEE Xplore, Google Scholar
- Retrieve full paper metadata (title, authors, year, venue, abstract, citation count)
- Download PDFs where openly available
- Generate BibTeX entries in IEEE format
- Create structured summaries (problem, method, results, limitations)
- Build citation network graphs (who cites whom)
- Identify seminal papers vs. incremental work
- Detect methodology patterns across papers

**Workflow:**
1. Takes the chosen research idea from Agent 1
2. Generates optimised search queries (keyword expansion, synonym mapping)
3. Performs systematic search with inclusion/exclusion criteria
4. Deduplicates across databases
5. Ranks by relevance (semantic similarity to your research question)
6. Produces:
   - **Literature review table** (paper, year, method, dataset, key finding)
   - **Taxonomy** of approaches in the field
   - **Running .bib file** with all citations
   - **Gap analysis** confirming your idea is novel

**Local toolkit component:**
```python
# research_pilot/literature.py
class LiteratureAgent:
    def search_semantic_scholar(self, query, limit=100)
    def search_arxiv(self, query, max_results=50)
    def fetch_paper_metadata(self, paper_id)
    def generate_bibtex(self, papers) -> str
    def build_citation_graph(self, seed_papers)
    def summarise_paper(self, pdf_path) -> dict
```

---

### Agent 3: Experiment Architect

**Purpose:** Design rigorous experiments with proper methodology.

**For cybersecurity research, it handles:**
- Threat model definition
- Attack/defence scenario setup
- Dataset selection (CICIDS, NSL-KDD, UNSW-NB15, custom)
- Tool selection (Nmap, Wireshark, Metasploit, Burp Suite)
- Testbed configuration (VMs, Docker containers, network topology)
- Ethical considerations and responsible disclosure plan

**For ML/AI research, it handles:**
- Model architecture selection and justification
- Hyperparameter search strategy
- Dataset splits (train/val/test) with stratification
- Baseline selection (what to compare against)
- Evaluation metrics (accuracy, F1, AUC, BLEU, perplexity, etc.)
- Ablation study design
- Statistical significance testing plan
- Compute budget estimation

**For LLM research, it handles:**
- Prompt engineering methodology
- Benchmark selection (MMLU, HellaSwag, HumanEval, etc.)
- Red-teaming protocols
- Evaluation rubrics for qualitative assessment
- Reproducibility checklist

**Output:** A complete experiment protocol document including:
- Research questions (RQ1, RQ2, ...)
- Hypotheses
- Independent/dependent/control variables
- Step-by-step procedure
- Expected timeline
- Risk mitigation plan

**Stage gate:** You approve or modify the experiment plan.

---

### Agent 4: Experiment Runner

**Purpose:** Execute experiments, collect data, handle errors.

**This is primarily a local toolkit** — Claude generates the code, you run it.

**Local toolkit components:**
```python
# research_pilot/runner.py
class ExperimentRunner:
    def setup_environment(self, config)      # Create venv, install deps
    def run_ml_training(self, config)        # PyTorch/TF training loop
    def run_security_scan(self, target, tools)  # Nmap, Metasploit automation
    def run_benchmark(self, model, dataset)  # Standard benchmark execution
    def collect_results(self, experiment_id) # Gather all outputs
    def checkpoint(self, state)              # Save intermediate state

# research_pilot/tools/
#   nmap_wrapper.py      — automated scanning with output parsing
#   metasploit_wrapper.py — exploit testing automation
#   wireshark_capture.py  — packet capture and analysis
#   ml_trainer.py         — training loop with logging (W&B/MLflow optional)
#   benchmark_runner.py   — standard benchmark execution
```

**Integration with Claude:** After experiments run locally, you paste/upload results back into the Claude project. The Scribe and Analyst agents take over from there.

---

### Agent 5: Scribe

**Purpose:** Continuous documentation throughout the research process.

**What it logs (automatically):**
- Every decision and its rationale
- Experiment configurations and parameters
- Results as they come in
- Failed attempts and why they failed
- Changes to methodology mid-stream
- Timestamps for everything

**Output format:** Timestamped markdown lab notebook.

```markdown
# Lab Notebook — [Project Title]

## 2026-03-15 | Session 1: Project Kickoff
### Decisions
- Selected topic: [topic] based on gap analysis from Idea Scout
- Rationale: [why this over alternatives]

### Literature Review Progress
- Searched: Semantic Scholar (142 results), arXiv (67 results)
- After filtering: 23 highly relevant papers
- Key finding: No existing work combines [X] with [Y]

## 2026-03-16 | Session 2: Experiment Design
### Configuration
- Model: [architecture]
- Dataset: [name, size, source]
- Hyperparameters: [table]
...
```

**Why this matters:** Reviewers ask "why did you choose X over Y?" — the lab notebook has the answer. Also invaluable for writing the methodology section.

---

### Agent 6: Analyst

**Purpose:** Process experimental results into publishable findings.

**Capabilities:**
- Statistical analysis (t-tests, ANOVA, chi-squared, Mann-Whitney U)
- Effect size calculation (Cohen's d, Cramér's V)
- Confidence intervals and significance testing
- Generate publication-quality figures (matplotlib/pgfplots for LaTeX)
- Create comparison tables (your method vs. baselines)
- ROC curves, confusion matrices, precision-recall curves
- Performance benchmarking charts
- Ablation study visualisation

**Output:**
- LaTeX-ready figures (.pdf/.pgf format for direct inclusion)
- LaTeX-ready tables (tabular environment, properly formatted)
- Statistical analysis summary with p-values and effect sizes
- Key findings narrative (feeds directly into Results section)

**Local toolkit:**
```python
# research_pilot/analyst.py
class Analyst:
    def statistical_tests(self, data, test_type)
    def generate_figure(self, data, fig_type, output_path)  # -> .pdf
    def generate_table(self, data, caption) -> str           # -> LaTeX tabular
    def comparison_table(self, our_results, baselines) -> str
    def ablation_table(self, ablation_results) -> str
    def summarise_findings(self, all_results) -> dict
```

**Stage gate:** You validate the results and interpretation before paper writing begins.

---

### Agent 7: Paper Composer

**Purpose:** Write a complete IEEE-formatted research paper.

**Template:** Official IEEEtran.cls (conference or journal variant).

**Sections it generates:**
1. **Title & Authors** — formatted per IEEE style
2. **Abstract** — structured (background, method, results, conclusion), 150-250 words
3. **Keywords** — IEEE taxonomy terms
4. **Introduction** — context, problem statement, contributions, paper organisation
5. **Related Work** — synthesised from Literature Agent output, properly cited
6. **Methodology / System Design** — from Experiment Architect output
7. **Implementation** — technical details from Experiment Runner logs
8. **Evaluation / Results** — from Analyst output, with figures and tables
9. **Discussion** — interpretation, limitations, implications
10. **Conclusion & Future Work**
11. **References** — BibTeX, IEEE format

**LaTeX project structure generated:**
```
paper/
├── main.tex              # Master document
├── IEEEtran.cls          # IEEE template class
├── sections/
│   ├── abstract.tex
│   ├── introduction.tex
│   ├── related_work.tex
│   ├── methodology.tex
│   ├── implementation.tex
│   ├── evaluation.tex
│   ├── discussion.tex
│   └── conclusion.tex
├── figures/
│   ├── architecture.pdf
│   ├── results_comparison.pdf
│   └── roc_curve.pdf
├── tables/
│   └── comparison.tex
├── references.bib
└── Makefile              # pdflatex + bibtex build
```

**Key features:**
- Proper IEEE citation style (\cite{} with IEEEtran.bst)
- Cross-references (\ref{}, \label{})
- Figure/table placement optimisation
- Page limit awareness (typically 6-8 pages for conference)
- Automated word/page count

---

### Agent 8: Reviewer

**Purpose:** Self-review the paper before submission.

**Review checklist:**
1. **Novelty check** — does the contribution actually differ from existing work?
2. **Logic flow** — does each section follow from the previous?
3. **Claim-evidence alignment** — is every claim backed by data?
4. **Statistical validity** — are the tests appropriate? Sample sizes sufficient?
5. **Reproducibility** — could someone replicate this from the paper alone?
6. **Writing quality** — grammar, clarity, conciseness
7. **IEEE format compliance** — margins, fonts, section structure, citation format
8. **Figure/table quality** — readable, properly captioned, referenced in text
9. **Abstract accuracy** — does it match the actual paper content?
10. **Reference completeness** — all cited works in bibliography, no orphans

**Output:** A structured review with:
- Severity ratings (critical / major / minor)
- Specific locations in the paper
- Suggested fixes
- Overall assessment (ready / needs revision / major rewrite)

**Revision loop:** Feeds back into Paper Composer for iterative improvement.

---

## 3. Local Toolkit — Python Package

### Installation
```bash
# Create the project
mkdir research-pilot && cd research-pilot
python -m venv .venv && source .venv/bin/activate

# Install dependencies
pip install \
    requests \
    beautifulsoup4 \
    scholarly \
    arxiv \
    semanticscholar \
    pandas numpy scipy \
    matplotlib seaborn \
    scikit-learn \
    torch torchvision \
    python-nmap \
    bibtexparser \
    jinja2 \
    rich \
    click
```

### Project Structure
```
research-pilot/
├── research_pilot/
│   ├── __init__.py
│   ├── config.py            # API keys, paths, settings
│   ├── cli.py               # Command-line interface
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── scout.py          # Idea Scout - trend discovery
│   │   ├── literature.py     # Literature Agent - paper search
│   │   ├── architect.py      # Experiment design templates
│   │   ├── runner.py         # Experiment execution
│   │   ├── scribe.py         # Lab notebook logging
│   │   ├── analyst.py        # Statistical analysis + figures
│   │   └── reviewer.py       # Paper quality checks
│   ├── scrapers/
│   │   ├── arxiv_scraper.py
│   │   ├── scholar_scraper.py
│   │   ├── ieee_scraper.py
│   │   ├── github_trending.py
│   │   ├── cve_scraper.py
│   │   └── web_discovery.py   # General web scraping for latest news
│   ├── latex/
│   │   ├── ieee_template/     # IEEEtran.cls + .bst files
│   │   ├── generator.py       # LaTeX document generation
│   │   └── bibtex_manager.py  # Citation management
│   ├── tools/
│   │   ├── nmap_wrapper.py
│   │   ├── metasploit_wrapper.py
│   │   ├── wireshark_capture.py
│   │   ├── ml_trainer.py
│   │   └── benchmark_runner.py
│   └── utils/
│       ├── pdf_reader.py
│       ├── data_processor.py
│       └── figure_generator.py
├── notebooks/                 # Lab notebooks (auto-generated)
├── experiments/               # Experiment data and results
├── papers/                    # Generated LaTeX papers
├── data/                      # Datasets
├── tests/
├── pyproject.toml
└── README.md
```

### CLI Interface
```bash
# Discovery
rp scout --domain "LLM security" --months 6

# Literature review
rp literature --query "adversarial attacks on LLMs" --databases semantic,arxiv,ieee

# Run experiments
rp run --config experiments/config.yaml

# Analyse results
rp analyse --experiment-dir experiments/exp_001/

# Generate paper
rp paper --template ieee-conference --sections all

# Review paper
rp review --paper papers/draft_v1/main.tex
```

---

## 4. API Keys & Free Services

| Service | Cost | Rate Limit | What it provides |
|---------|------|------------|-----------------|
| Semantic Scholar API | Free | 100 req/sec | Paper metadata, citations, abstracts |
| arXiv API | Free | Unlimited (be polite) | Preprints, metadata, PDF links |
| NVD/CVE API | Free | 5 req/30sec | Vulnerability data |
| GitHub API | Free (60/hr unauth) | 5000/hr with token | Trending repos, code search |
| CrossRef API | Free | 50 req/sec | DOI resolution, metadata |
| DBLP API | Free | Reasonable | CS publication metadata |
| Unpaywall API | Free | 100k/day | Open access PDF links |

**No paid APIs required.** Everything above is free. Claude Pro handles the AI processing.

---

## 5. Workflow: End-to-End Example

**Scenario:** You want to publish a paper on adversarial attacks against LLM-based code generation.

### Phase 1: Discovery (Claude + Scout)
```
You: "I want to research LLM security, specifically around code generation"
Scout: [searches arXiv, Semantic Scholar, CVE, GitHub]
Scout: "Here are 7 research gaps I found..."
       Gap #3: No systematic study of prompt injection attacks
       on code-generating LLMs that bypass safety filters
       Novelty score: 8.5/10
       Related papers: 12 (none cover this exact angle)
You: "Let's go with gap #3"
```

### Phase 2: Literature Review (Claude + Literature Agent)
```
Literature Agent: [searches 500+ papers, filters to 45 relevant]
Output:
  - literature_review_table.md (45 papers categorised)
  - taxonomy.md (attack types, defence types, evaluation methods)
  - references.bib (45 entries, IEEE format)
  - gap_confirmation.md (proves novelty)
```

### Phase 3: Experiment Design (Claude + Architect)
```
Architect outputs experiment_protocol.md:
  RQ1: Can prompt injection bypass code safety filters in [models]?
  RQ2: What categories of unsafe code can be generated?
  RQ3: How effective are existing defences?
  
  Method: Systematic red-teaming of 5 code LLMs
  Dataset: 200 attack prompts across 10 categories
  Metrics: Attack success rate, code risk severity, defence bypass rate
  Timeline: 2 weeks
```

### Phase 4: Execution (Local toolkit)
```bash
rp run --config experiments/llm_redteam/config.yaml
# Runs attack prompts against each model
# Logs all responses
# Classifies outcomes
# Scribe documents everything automatically
```

### Phase 5: Analysis (Claude + Analyst)
```
You: [upload results CSV to Claude]
Analyst: [generates comparison tables, success rate charts, 
          statistical significance tests]
Output: 6 figures (.pdf), 3 tables (.tex), findings summary
```

### Phase 6: Paper Writing (Claude + Composer)
```
Composer: [generates complete LaTeX project]
Output: paper/ directory with all sections, figures, tables, refs
You: pdflatex main.tex && bibtex main && pdflatex main.tex x2
```

### Phase 7: Review (Claude + Reviewer)
```
Reviewer: [reads the compiled paper]
Output: 3 critical issues, 7 major, 12 minor
        + suggested rewrites for each
Composer: [revises based on review]
```

---

## 6. Implementation Roadmap

### Sprint 1 (Week 1-2): Foundation
- [ ] Set up Python project structure
- [ ] Implement Semantic Scholar + arXiv scrapers
- [ ] Build BibTeX manager
- [ ] Create IEEE LaTeX template with all sections
- [ ] Build CLI skeleton

### Sprint 2 (Week 3-4): Discovery & Literature
- [ ] Implement Idea Scout (multi-source search + gap analysis)
- [ ] Implement Literature Agent (search, summarise, deduplicate)
- [ ] Build citation graph visualisation
- [ ] Add GitHub trending + CVE scrapers
- [ ] Create Claude Project with custom instructions for each agent

### Sprint 3 (Week 5-6): Experiment Infrastructure
- [ ] Build experiment runner framework
- [ ] Implement tool wrappers (Nmap, ML trainer, benchmark runner)
- [ ] Build Scribe (automated lab notebook logging)
- [ ] Create experiment config schema (YAML)

### Sprint 4 (Week 7-8): Analysis & Writing
- [ ] Implement Analyst (stats, figures, tables)
- [ ] Build Paper Composer (LaTeX generation from templates)
- [ ] Implement Reviewer (checklist-based quality assessment)
- [ ] End-to-end integration test with your real project

### Sprint 5 (Week 9-10): Polish & Test
- [ ] Run full pipeline on your test project
- [ ] Iterate on paper quality
- [ ] Add web discovery (latest news, blog scraping)
- [ ] Documentation and README

---

## 7. Claude Project Configuration

Create a Claude Project called "ResearchPilot" with this system prompt:

```
You are ResearchPilot, an AI research co-pilot operating in semi-autonomous 
mode. You have 8 specialised agent modes that you switch between based on the 
current research phase.

Current research phases and your role in each:

1. IDEA SCOUT: Search for research gaps using web search. Generate ranked 
   ideas with novelty scores. Always cite sources.

2. LITERATURE AGENT: Perform systematic literature review. Output structured 
   summaries and BibTeX entries. Build taxonomy of existing approaches.

3. EXPERIMENT ARCHITECT: Design rigorous experiments. Output formal protocol 
   documents with RQs, hypotheses, variables, procedures.

4. EXPERIMENT RUNNER: Generate executable code for experiments. Output scripts 
   the user runs locally. Include error handling and logging.

5. SCRIBE: Document all decisions, results, and rationale in timestamped 
   markdown format. Maintain the lab notebook.

6. ANALYST: Perform statistical analysis on uploaded results. Generate 
   LaTeX-ready figures and tables. Interpret findings.

7. PAPER COMPOSER: Write complete IEEE-formatted LaTeX papers. Follow 
   IEEEtran style guide strictly. Generate all sections.

8. REVIEWER: Review the paper against a comprehensive checklist. Output 
   severity-rated issues with specific fixes.

RULES:
- Always state which agent mode you're operating in
- At stage gates, stop and wait for user approval
- When generating LaTeX, use \cite{} with BibTeX keys
- When generating code, include logging for the Scribe
- Keep a running list of all BibTeX entries discussed
- Be specific about statistical methods and justify choices
- Flag when something needs to run locally vs. in Claude
```

---

## 8. What to Build First

Given you have a project ready to test on, here's what I recommend:

**Start with the Literature Agent + Paper Composer.**

Why? These give you the most immediate value. You can:
1. Do a proper literature review for your current project right now
2. Generate a paper skeleton with IEEE formatting
3. Fill in sections as you complete experiments

We can build the discovery and experiment automation layers on top once the core writing pipeline works.

**Next step:** Tell me about your current project, and we'll start the Idea Scout + Literature Agent on it immediately, right here in this conversation.
