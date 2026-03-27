"""
Data models for the Analyst agent.

WHY STRUCTURED RESULTS:
Statistical results (test name, statistic, p-value, effect size) must be
stored in a consistent format because they flow into three downstream
consumers: the findings narrative (Claude), the LaTeX tables (local), and
the Paper Composer's Evaluation section (Claude). A unified dataclass
ensures all three get the same numbers.

WHY INCLUDE WHY_THIS_TEST:
The learning-mode field `why_this_test` forces the researcher to articulate
the methodological reason for each test choice. A reviewer who asks "why
Mann-Whitney and not a t-test?" deserves a one-sentence answer, not silence.
"""

from dataclasses import dataclass, field


@dataclass
class DescriptiveStats:
    """Descriptive statistics for one variable in one group."""
    variable: str
    group: str
    count: int
    mean: float
    median: float
    std: float
    min: float
    max: float
    q1: float
    q3: float
    shapiro_p: float | None = None  # None if not computed (too few or too many samples)


@dataclass
class StatTestResult:
    """Result of one statistical test for one research question."""
    research_question: str      # "RQ1"
    test_name: str              # "Mann-Whitney U"
    groups: list[str] = field(default_factory=list)
    test_statistic: float = 0.0
    p_value: float = 1.0
    effect_size: float = 0.0
    effect_interpretation: str = "negligible"  # "negligible"|"small"|"medium"|"large"
    confidence_interval: tuple[float, float] = (0.0, 0.0)
    significant: bool = False
    interpretation: str = ""    # Plain-language interpretation (filled by Claude)
    why_this_test: str = ""     # WHY this test was chosen (learning mode)


@dataclass
class FigureSpec:
    """Specification for one generated figure."""
    filename: str               # e.g., "fig_hallucination_by_density.pdf"
    figure_type: str            # "bar_chart"|"line_plot"|"box_plot"|"heatmap"
    caption: str = ""
    latex: str = ""             # \includegraphics line for LaTeX
    data_columns: list[str] = field(default_factory=list)  # Which CSV columns used


@dataclass
class TableSpec:
    """Specification for one generated LaTeX table."""
    filename: str               # e.g., "tab_main_results.tex"
    caption: str = ""
    latex_content: str = ""     # Full \begin{tabular}...\end{tabular}


@dataclass
class AnalysisSession:
    """Complete state of one Analyst run."""
    session_id: str
    data_files: list[str] = field(default_factory=list)
    research_questions: list[str] = field(default_factory=list)
    descriptive: list[DescriptiveStats] = field(default_factory=list)
    tests: list[StatTestResult] = field(default_factory=list)
    figures: list[FigureSpec] = field(default_factory=list)
    tables: list[TableSpec] = field(default_factory=list)
    findings_narrative: str = ""
    limitations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "data_files": self.data_files,
            "research_questions": self.research_questions,
            "descriptive": [
                {"variable": s.variable, "group": s.group, "count": s.count,
                 "mean": s.mean, "median": s.median, "std": s.std,
                 "min": s.min, "max": s.max, "q1": s.q1, "q3": s.q3,
                 "shapiro_p": s.shapiro_p}
                for s in self.descriptive
            ],
            "tests": [
                {"research_question": t.research_question, "test_name": t.test_name,
                 "groups": t.groups, "test_statistic": t.test_statistic,
                 "p_value": t.p_value, "effect_size": t.effect_size,
                 "effect_interpretation": t.effect_interpretation,
                 "confidence_interval": list(t.confidence_interval),
                 "significant": t.significant, "interpretation": t.interpretation,
                 "why_this_test": t.why_this_test}
                for t in self.tests
            ],
            "figures": [
                {"filename": f.filename, "figure_type": f.figure_type,
                 "caption": f.caption, "latex": f.latex,
                 "data_columns": f.data_columns}
                for f in self.figures
            ],
            "tables": [
                {"filename": t.filename, "caption": t.caption,
                 "latex_content": t.latex_content}
                for t in self.tables
            ],
            "findings_narrative": self.findings_narrative,
            "limitations": self.limitations,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AnalysisSession":
        session = cls(session_id=data.get("session_id", ""))
        session.data_files = data.get("data_files", [])
        session.research_questions = data.get("research_questions", [])
        session.findings_narrative = data.get("findings_narrative", "")
        session.limitations = data.get("limitations", [])

        for d in data.get("descriptive", []):
            session.descriptive.append(DescriptiveStats(
                variable=d.get("variable", ""), group=d.get("group", ""),
                count=d.get("count", 0), mean=d.get("mean", 0.0),
                median=d.get("median", 0.0), std=d.get("std", 0.0),
                min=d.get("min", 0.0), max=d.get("max", 0.0),
                q1=d.get("q1", 0.0), q3=d.get("q3", 0.0),
                shapiro_p=d.get("shapiro_p"),
            ))
        for t in data.get("tests", []):
            ci = t.get("confidence_interval", [0.0, 0.0])
            session.tests.append(StatTestResult(
                research_question=t.get("research_question", ""),
                test_name=t.get("test_name", ""),
                groups=t.get("groups", []),
                test_statistic=t.get("test_statistic", 0.0),
                p_value=t.get("p_value", 1.0),
                effect_size=t.get("effect_size", 0.0),
                effect_interpretation=t.get("effect_interpretation", "negligible"),
                confidence_interval=(ci[0], ci[1]),
                significant=t.get("significant", False),
                interpretation=t.get("interpretation", ""),
                why_this_test=t.get("why_this_test", ""),
            ))
        for f in data.get("figures", []):
            session.figures.append(FigureSpec(
                filename=f.get("filename", ""), figure_type=f.get("figure_type", ""),
                caption=f.get("caption", ""), latex=f.get("latex", ""),
                data_columns=f.get("data_columns", []),
            ))
        for t in data.get("tables", []):
            session.tables.append(TableSpec(
                filename=t.get("filename", ""), caption=t.get("caption", ""),
                latex_content=t.get("latex_content", ""),
            ))
        return session
