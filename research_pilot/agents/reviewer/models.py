"""
Data models for the Reviewer agent (Agent 8).

WHY STRUCTURED CHECKLIST:
A flat "review passed/failed" boolean hides which specific criteria failed.
Storing per-item ChecklistItem objects lets the revision loop target only the
failing items, and lets the user see exactly what needs to be fixed.

WHY REVISION ROUNDS:
Research paper revision is iterative. Capping at 3 rounds prevents infinite
loops while reflecting real submission cycles (initial → revision → final).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ChecklistItem:
    """
    A single item on the reviewer checklist.

    Fields:
        category: High-level group ("Methodology", "Writing", "Statistics", etc.)
        criterion: The specific requirement.
        passed: True if this paper satisfies the criterion.
        comment: Reviewer comment if not passed (or note if passed).
        severity: "critical" | "major" | "minor" — affects revision priority.
    """
    category: str
    criterion: str
    passed: bool
    comment: str = ""
    severity: str = "major"  # critical | major | minor

    def to_dict(self) -> dict:
        return {
            "category": self.category,
            "criterion": self.criterion,
            "passed": self.passed,
            "comment": self.comment,
            "severity": self.severity,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "ChecklistItem":
        return cls(
            category=d["category"],
            criterion=d["criterion"],
            passed=d["passed"],
            comment=d.get("comment", ""),
            severity=d.get("severity", "major"),
        )


@dataclass
class StressTestChallenge:
    """
    A single adversarial challenge from the stress test.

    WHY ADVERSARIAL:
    Real reviewers look for: unsupported claims, missing baselines, cherry-picked
    metrics, and insufficient ablations. The stress test simulates these challenges
    so authors can strengthen weak points before submission.
    """
    challenge: str
    target_section: str    # Which section this targets
    suggested_fix: str
    is_fatal: bool = False  # If True, paper should not be submitted without fixing

    def to_dict(self) -> dict:
        return {
            "challenge": self.challenge,
            "target_section": self.target_section,
            "suggested_fix": self.suggested_fix,
            "is_fatal": self.is_fatal,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "StressTestChallenge":
        return cls(
            challenge=d["challenge"],
            target_section=d["target_section"],
            suggested_fix=d["suggested_fix"],
            is_fatal=d.get("is_fatal", False),
        )


@dataclass
class ReferenceCheckResult:
    """
    Result of the local reference completeness check.

    Checks that every \\cite{key} in the LaTeX source has a matching entry
    in the .bib file, and vice versa (no orphaned bib entries).
    """
    total_cite_keys: int
    total_bib_entries: int
    missing_from_bib: list[str]       # cited in text but not in .bib
    uncited_bib_entries: list[str]    # in .bib but never cited
    passed: bool

    def to_dict(self) -> dict:
        return {
            "total_cite_keys": self.total_cite_keys,
            "total_bib_entries": self.total_bib_entries,
            "missing_from_bib": self.missing_from_bib,
            "uncited_bib_entries": self.uncited_bib_entries,
            "passed": self.passed,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "ReferenceCheckResult":
        return cls(
            total_cite_keys=d["total_cite_keys"],
            total_bib_entries=d["total_bib_entries"],
            missing_from_bib=d.get("missing_from_bib", []),
            uncited_bib_entries=d.get("uncited_bib_entries", []),
            passed=d["passed"],
        )


@dataclass
class ReviewReport:
    """
    Complete review report for one round.

    Fields:
        round_number: 1-3 (capped to prevent infinite revision loops).
        checklist: All evaluated checklist items.
        stress_test_challenges: Adversarial challenges raised by the reviewer.
        reference_check: Result of local reference completeness check.
        overall_recommendation: "accept" | "minor_revision" | "major_revision" | "reject"
        summary: 2-3 sentence overall assessment.
        revision_instructions: Prioritised list of things to fix.
    """
    round_number: int
    checklist: list[ChecklistItem] = field(default_factory=list)
    stress_test_challenges: list[StressTestChallenge] = field(default_factory=list)
    reference_check: ReferenceCheckResult | None = None
    overall_recommendation: str = "major_revision"
    summary: str = ""
    revision_instructions: list[str] = field(default_factory=list)

    def critical_failures(self) -> list[ChecklistItem]:
        return [i for i in self.checklist if not i.passed and i.severity == "critical"]

    def fatal_challenges(self) -> list[StressTestChallenge]:
        return [c for c in self.stress_test_challenges if c.is_fatal]

    def passed_all_critical(self) -> bool:
        return len(self.critical_failures()) == 0

    def to_dict(self) -> dict:
        return {
            "round_number": self.round_number,
            "checklist": [i.to_dict() for i in self.checklist],
            "stress_test_challenges": [c.to_dict() for c in self.stress_test_challenges],
            "reference_check": self.reference_check.to_dict() if self.reference_check else None,
            "overall_recommendation": self.overall_recommendation,
            "summary": self.summary,
            "revision_instructions": self.revision_instructions,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "ReviewReport":
        obj = cls(round_number=d["round_number"])
        obj.checklist = [ChecklistItem.from_dict(i) for i in d.get("checklist", [])]
        obj.stress_test_challenges = [
            StressTestChallenge.from_dict(c) for c in d.get("stress_test_challenges", [])
        ]
        rc = d.get("reference_check")
        obj.reference_check = ReferenceCheckResult.from_dict(rc) if rc else None
        obj.overall_recommendation = d.get("overall_recommendation", "major_revision")
        obj.summary = d.get("summary", "")
        obj.revision_instructions = d.get("revision_instructions", [])
        return obj


@dataclass
class ReviewSession:
    """
    Full review session spanning up to 3 rounds.

    WHY MAX 3 ROUNDS:
    Real submission cycles allow at most 1-2 revisions. 3 rounds here maps to:
      Round 1: Initial review (identify all issues)
      Round 2: Major revision review (confirm fixes, find remaining issues)
      Round 3: Minor revision review (final polish)
    After round 3, the paper should be ready for submission.
    """
    session_id: str
    composer_session_id: str = ""
    reports: list[ReviewReport] = field(default_factory=list)
    max_rounds: int = 3
    status: str = "in_progress"  # in_progress | accepted | abandoned

    def current_round(self) -> int:
        return len(self.reports) + 1

    def is_complete(self) -> bool:
        if self.status == "accepted":
            return True
        if len(self.reports) >= self.max_rounds:
            return True
        return False

    def latest_report(self) -> ReviewReport | None:
        return self.reports[-1] if self.reports else None

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "composer_session_id": self.composer_session_id,
            "reports": [r.to_dict() for r in self.reports],
            "max_rounds": self.max_rounds,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "ReviewSession":
        obj = cls(
            session_id=d["session_id"],
            composer_session_id=d.get("composer_session_id", ""),
        )
        obj.reports = [ReviewReport.from_dict(r) for r in d.get("reports", [])]
        obj.max_rounds = d.get("max_rounds", 3)
        obj.status = d.get("status", "in_progress")
        return obj

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2))

    @classmethod
    def load(cls, path: Path) -> "ReviewSession":
        return cls.from_dict(json.loads(path.read_text()))
