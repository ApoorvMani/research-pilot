"""
Data models for the Scribe agent.

WHY THESE MODELS:
The Scribe records two types of information: structured decisions (NotebookEntry)
and numerical results (ResultsRow). Separating them lets the notebook writer
render them with different Markdown formats — decision entries use prose fields,
results use a table.

LabNotebook is the container for a full research project's documentation.
It is designed to be written to incrementally (not all at once) — researchers
add entries as they make decisions, not in retrospect.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class NotebookEntry:
    """
    One timestamped entry in the lab notebook.

    WHY STRUCTURED FIELDS:
    Free-form text is useful for humans but useless for automated processing.
    Structured fields (decision, rationale, evidence) map directly onto the
    good-decision documentation format used in systematic reviews.
    """
    timestamp: datetime
    phase: str          # "discovery" | "literature" | "design" | "experiment" | "analysis" | "writing" | "review"
    agent: str          # Which agent generated this entry (or "user" for human decisions)
    event_type: str     # "decision" | "result" | "failure" | "observation" | "reflection"
    title: str          # Short heading for this entry

    body: str = ""                                  # Full Markdown body (free text)
    decision: str = ""                              # What was decided
    rationale: str = ""                             # Why this over alternatives
    evidence: str = ""                              # Data supporting the decision
    alternatives: list[str] = field(default_factory=list)  # Other options considered
    next_steps: str = ""                            # What happens next


@dataclass
class ResultsRow:
    """
    One row in the results table — one completed experimental run.

    WHY PARSED FROM LOGS:
    The Runner's logging_utils.py template emits structured log lines that
    encode run index, config, and primary metric. Parsing these automatically
    means the researcher doesn't have to manually enter results.
    """
    run_idx: int
    config: dict = field(default_factory=dict)
    primary_metric: float = 0.0
    notes: str = ""
    timestamp: str = ""


@dataclass
class OpenQuestion:
    """A research question that is open (unresolved) or has been answered."""
    question: str
    resolved: bool = False
    answer: str = ""    # Empty if unresolved


@dataclass
class LabNotebook:
    """
    The full lab notebook for one research project.

    WHY A RUNNING DOCUMENT:
    Unlike a final report, the lab notebook is written continuously throughout
    the project. It captures the research process (decisions, failures, pivots)
    not just the outcome. This is what makes the Discussion section credible —
    the researcher can point to documented evidence of methodological choices.
    """
    project_title: str
    entries: list[NotebookEntry] = field(default_factory=list)
    results_table: list[ResultsRow] = field(default_factory=list)
    open_questions: list[OpenQuestion] = field(default_factory=list)
    reflections: list[str] = field(default_factory=list)
    output_path: str = ""

    def add_entry(self, entry: NotebookEntry) -> None:
        """Append a notebook entry (newest entries are appended to the end)."""
        self.entries.append(entry)

    def add_result(self, row: ResultsRow) -> None:
        """Append a results row."""
        self.results_table.append(row)

    def add_question(self, question: str) -> None:
        """Add an open question to the notebook."""
        self.open_questions.append(OpenQuestion(question=question))

    def resolve_question(self, question: str, answer: str) -> bool:
        """Mark a question as resolved. Returns True if found and resolved."""
        for q in self.open_questions:
            if q.question == question:
                q.resolved = True
                q.answer = answer
                return True
        return False
