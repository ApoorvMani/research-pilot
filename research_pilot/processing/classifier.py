"""
Claude-powered paper classification.

WHY CLAUDE FOR CLASSIFICATION:
Rule-based classifiers (regex, keyword lists) struggle with the synonymy
and paraphrase in research abstracts. 'Hallucination detection', 'factual
grounding', and 'faithfulness evaluation' all refer to the same problem
class. Claude understands this; a regex doesn't.

OPTION A vs OPTION C:
- Option A (current): Claude runs classification internally during conversation.
  The user pastes the CLASSIFICATION_PROMPT with paper data into the chat.
- Option C (future): The local toolkit calls the Claude API, passing batches
  of papers and receiving structured JSON back. The prompt template below
  is identical in both options.

WHY BATCH SIZE 10:
Batching 10 papers per prompt uses ~2k tokens input, ~1k output.
Single-paper prompts have high per-paper overhead from system instructions.
Batches > 20 risk the model losing track of individual papers in the JSON array.
"""

from ..models.paper import Paper

CLASSIFICATION_PROMPT = """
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
"""


def classify_papers_batch(papers: list[Paper], batch_size: int = 10) -> list[Paper]:
    """
    Classify a batch of papers using Claude.

    OPTION A (current): Returns the formatted prompt string for the user to
    paste into Claude. Claude's response is then imported via `rp import`.

    OPTION C (future): This function will call the Claude API directly,
    parse the JSON response, and update paper.methods, paper.problems,
    paper.datasets, paper.domain, paper.summary in-place.

    Returns papers unchanged in Option A (classification happens externally).
    """
    # Option A: print the prompt for each batch and let the user run it in Claude.
    # Option C: iterate batches, call API, parse JSON, update papers.
    pass


def apply_classification_json(papers: list[Paper], classification_json: list[dict]) -> list[Paper]:
    """
    Apply Claude's classification results (parsed from JSON) back to Paper objects.

    Used after the user imports Claude's output via `rp import results.json`.
    Matches by bibtex_key or title, updates methods/problems/datasets/domain/summary.
    """
    index: dict[str, Paper] = {}
    for paper in papers:
        if paper.bibtex_key:
            index[paper.bibtex_key] = paper
        index[paper.title.lower().strip()] = paper

    for result in classification_json:
        paper = index.get(result.get("bibtex_key", "")) or index.get(
            result.get("title", "").lower().strip()
        )
        if paper is None:
            continue

        from ..models.paper import Domain
        paper.methods = result.get("methods", [])
        paper.problems = result.get("problems", [])
        paper.datasets = result.get("datasets", [])
        paper.summary = result.get("summary", "")
        paper.classification_confidence = result.get("confidence", 0.0)
        paper.classification_source = "claude"

        domain_str = result.get("domain", "other")
        try:
            paper.domain = Domain(domain_str)
        except ValueError:
            paper.domain = Domain.OTHER

    return papers
