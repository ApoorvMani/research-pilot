"""
Data models for the Experiment Architect agent.

WHY STRUCTURED DATACLASSES:
The experiment protocol is a complex nested document. Using dataclasses
keeps it type-safe, serialisable to JSON (for session persistence), and
readable by both Claude (via prompt) and the Experiment Runner (which
consumes the protocol to generate scripts).

DESIGN DECISIONS:
- ResearchQuestion and Variable are separate dataclasses because they
  appear in different sections of the protocol JSON.
- ExperimentProtocol aggregates all 9 sections from the spec.
- All list fields default to empty lists to avoid mutable default traps.
"""

from dataclasses import dataclass, field


@dataclass
class ResearchQuestion:
    """
    One testable research question from the experiment protocol.

    WHY PAIR WITH HYPOTHESIS:
    Every RQ must have a falsifiable hypothesis — this forces the researcher
    to commit to a specific expected outcome before seeing the data.
    Hypotheses that are written post-hoc are not falsifiable.
    """
    id: str                        # "RQ1", "RQ2", etc.
    question: str                  # The full question text
    hypothesis: str                # Falsifiable hypothesis: "We hypothesise that..."
    variables_tested: list[str] = field(default_factory=list)  # Which variables this RQ tests


@dataclass
class Variable:
    """
    One experimental variable (independent, dependent, or control).

    WHY INCLUDE RATIONALE:
    Every variable choice is a methodological decision that reviewers scrutinise.
    The rationale field forces the researcher to articulate why this variable
    was chosen — which then becomes the methodology justification in the paper.
    """
    name: str
    type: str                      # "independent" | "dependent" | "control"
    values: list[str] = field(default_factory=list)   # Possible values or range
    rationale: str = ""            # Why this variable was included


@dataclass
class StatisticalTest:
    """
    One statistical test specified in the analysis plan.

    WHY SPECIFY TESTS UPFRONT:
    Pre-specifying statistical tests prevents p-hacking (running many tests
    and reporting only the significant ones). Reviewers at top venues now
    check whether statistical analysis was pre-registered or post-hoc.
    """
    test_name: str                  # e.g., "Mann-Whitney U", "one-way ANOVA"
    reason: str                     # Why this test was chosen over alternatives
    groups: list[str] = field(default_factory=list)  # Groups being compared
    alpha: float = 0.05             # Significance threshold
    effect_size_measure: str = ""   # e.g., "Cohen's d", "Cramér's V", "η²"


@dataclass
class TimelineWeek:
    """One week in the experiment timeline."""
    week_number: int
    tasks: list[str] = field(default_factory=list)
    deliverable: str = ""          # What is produced by end of this week


@dataclass
class RiskItem:
    """One identified risk and its mitigation plan."""
    risk: str                      # What could go wrong
    likelihood: str = "medium"     # low | medium | high
    mitigation: str = ""           # How to handle it if it occurs


@dataclass
class ExperimentProtocol:
    """
    Complete 9-section experiment protocol from the Architect agent.

    WHY 9 SECTIONS:
    These sections map directly to the methodology and evaluation sections
    of an IEEE paper. Writing the protocol in this format means the Paper
    Composer can directly consume it when generating those sections.

    SECTION MAP → PAPER SECTIONS:
    - research_questions + hypotheses → Introduction (contributions)
    - variables + methodology → Methodology section
    - baselines → Evaluation (comparison table)
    - metrics → Evaluation (metrics description)
    - statistical_tests → Evaluation (statistical analysis)
    - timeline_weeks → not in paper (internal planning only)
    - risks → Discussion (limitations and threats to validity)
    """
    protocol_name: str
    idea_title: str
    method: str
    problem: str
    domain: str = ""               # "cybersecurity" | "ml" | "llm" | "general"

    # Section 1 + 2
    research_questions: list[ResearchQuestion] = field(default_factory=list)

    # Section 3
    variables: list[Variable] = field(default_factory=list)

    # Section 4
    methodology_steps: list[str] = field(default_factory=list)

    # Section 5
    baselines: list[dict] = field(default_factory=list)  # [{name, why, implementation}]

    # Section 6
    primary_metrics: list[str] = field(default_factory=list)
    secondary_metrics: list[str] = field(default_factory=list)

    # Section 7
    statistical_tests: list[StatisticalTest] = field(default_factory=list)

    # Section 8
    timeline_weeks: list[TimelineWeek] = field(default_factory=list)

    # Section 9
    risks: list[RiskItem] = field(default_factory=list)

    # Domain-specific additions (filled by domain prompt additions)
    domain_additions: dict = field(default_factory=dict)

    # User constraints (captured in intake questions)
    compute: str = ""
    tools_available: list[str] = field(default_factory=list)
    time_budget: str = ""
    ethical_constraints: str = ""

    def to_dict(self) -> dict:
        """Serialise to a JSON-safe dict for session persistence and prompt use."""
        return {
            "protocol_name": self.protocol_name,
            "idea_title": self.idea_title,
            "method": self.method,
            "problem": self.problem,
            "domain": self.domain,
            "research_questions": [
                {
                    "id": rq.id,
                    "question": rq.question,
                    "hypothesis": rq.hypothesis,
                    "variables_tested": rq.variables_tested,
                }
                for rq in self.research_questions
            ],
            "variables": [
                {
                    "name": v.name,
                    "type": v.type,
                    "values": v.values,
                    "rationale": v.rationale,
                }
                for v in self.variables
            ],
            "methodology_steps": self.methodology_steps,
            "baselines": self.baselines,
            "primary_metrics": self.primary_metrics,
            "secondary_metrics": self.secondary_metrics,
            "statistical_tests": [
                {
                    "test_name": t.test_name,
                    "reason": t.reason,
                    "groups": t.groups,
                    "alpha": t.alpha,
                    "effect_size_measure": t.effect_size_measure,
                }
                for t in self.statistical_tests
            ],
            "timeline_weeks": [
                {
                    "week": w.week_number,
                    "tasks": w.tasks,
                    "deliverable": w.deliverable,
                }
                for w in self.timeline_weeks
            ],
            "risks": [
                {
                    "risk": r.risk,
                    "likelihood": r.likelihood,
                    "mitigation": r.mitigation,
                }
                for r in self.risks
            ],
            "domain_additions": self.domain_additions,
            "compute": self.compute,
            "tools_available": self.tools_available,
            "time_budget": self.time_budget,
            "ethical_constraints": self.ethical_constraints,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ExperimentProtocol":
        """Deserialise from the JSON dict returned by Claude or loaded from session."""
        protocol = cls(
            protocol_name=data.get("protocol_name", "experiment"),
            idea_title=data.get("idea_title", ""),
            method=data.get("method", ""),
            problem=data.get("problem", ""),
            domain=data.get("domain", ""),
            compute=data.get("compute", ""),
            time_budget=data.get("time_budget", ""),
            ethical_constraints=data.get("ethical_constraints", ""),
            tools_available=data.get("tools_available", []),
            domain_additions=data.get("domain_additions", {}),
        )

        for rq_data in data.get("research_questions", []):
            protocol.research_questions.append(ResearchQuestion(
                id=rq_data.get("id", "RQ?"),
                question=rq_data.get("question", ""),
                hypothesis=rq_data.get("hypothesis", ""),
                variables_tested=rq_data.get("variables_tested", []),
            ))

        for v_data in data.get("variables", []):
            protocol.variables.append(Variable(
                name=v_data.get("name", ""),
                type=v_data.get("type", ""),
                values=v_data.get("values", []),
                rationale=v_data.get("rationale", ""),
            ))

        protocol.methodology_steps = data.get("methodology_steps", [])
        protocol.baselines = data.get("baselines", [])
        protocol.primary_metrics = data.get("primary_metrics", [])
        protocol.secondary_metrics = data.get("secondary_metrics", [])

        for t_data in data.get("statistical_tests", []):
            protocol.statistical_tests.append(StatisticalTest(
                test_name=t_data.get("test_name", ""),
                reason=t_data.get("reason", ""),
                groups=t_data.get("groups", []),
                alpha=t_data.get("alpha", 0.05),
                effect_size_measure=t_data.get("effect_size_measure", ""),
            ))

        for w_data in data.get("timeline_weeks", []):
            protocol.timeline_weeks.append(TimelineWeek(
                week_number=w_data.get("week", 0),
                tasks=w_data.get("tasks", []),
                deliverable=w_data.get("deliverable", ""),
            ))

        for r_data in data.get("risks", []):
            protocol.risks.append(RiskItem(
                risk=r_data.get("risk", ""),
                likelihood=r_data.get("likelihood", "medium"),
                mitigation=r_data.get("mitigation", ""),
            ))

        return protocol
