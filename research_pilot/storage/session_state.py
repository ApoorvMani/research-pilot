"""
Cross-session persistence for SearchSession objects.

WHY FILE-BASED PERSISTENCE:
Each SearchSession is saved as a JSON file in data/sessions/.
This makes sessions human-readable, easy to back up, and easy to
share between collaborators. The SQLite DB stores papers;
this module stores the discovery run metadata and idea briefs.

SESSION LIFECYCLE:
1. Orchestrator creates SearchSession, assigns session_id
2. At each pipeline stage, session is updated and saved
3. User can resume, re-rank, or export from a saved session
4. `rp status` lists all sessions with their domain and paper count
"""

import json
import uuid
from datetime import datetime
from pathlib import Path

from ..models.paper import Domain, Paper
from ..models.gap import GapCell
from ..models.idea import IdeaBrief
from ..models.session import SearchSession


def new_session_id() -> str:
    """Generate a short unique session ID (first 8 chars of UUID4)."""
    return str(uuid.uuid4())[:8]


def save_session(session: SearchSession, sessions_dir: Path) -> Path:
    """
    Serialize a SearchSession to a JSON file in sessions_dir.

    Returns the path to the saved file.

    NOTE: Paper objects and IdeaBrief objects are serialized to dicts
    because they contain non-JSON-native types (datetime, Enum).
    """
    sessions_dir.mkdir(parents=True, exist_ok=True)
    path = sessions_dir / f"{session.session_id}.json"

    data = {
        "session_id": session.session_id,
        "domain": session.domain,
        "query_terms": session.query_terms,
        "started_at": session.started_at.isoformat(),
        "completed_at": session.completed_at.isoformat() if session.completed_at else None,
        "total_raw_results": session.total_raw_results,
        "total_after_dedup": session.total_after_dedup,
        "sources_searched": session.sources_searched,
        "time_range_months": session.time_range_months,
        "novelty_weight": session.novelty_weight,
        "feasibility_weight": session.feasibility_weight,
        "impact_weight": session.impact_weight,
        "clusters": session.clusters,
        "gap_matrix": session.gap_matrix,
        # Papers: store only unique_id + key fields (full data in DB)
        "paper_ids": [p.unique_id() for p in session.papers],
        "paper_count": len(session.papers),
        # Ideas: serialize key fields
        "ideas": [_idea_to_dict(idea) for idea in session.ideas],
    }

    path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    return path


def load_session(session_id: str, sessions_dir: Path) -> dict | None:
    """
    Load a session JSON file. Returns raw dict (caller reconstructs objects).

    Returns None if the session file doesn't exist.
    """
    path = sessions_dir / f"{session_id}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text())


def list_sessions(sessions_dir: Path) -> list[dict]:
    """
    List all saved sessions with summary metadata.

    Returns a list of dicts with: session_id, domain, started_at,
    paper_count, idea_count, completed_at.
    """
    sessions_dir.mkdir(parents=True, exist_ok=True)
    sessions = []

    for path in sorted(sessions_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = json.loads(path.read_text())
            sessions.append({
                "session_id": data.get("session_id", path.stem),
                "domain": data.get("domain", "unknown"),
                "started_at": data.get("started_at", ""),
                "completed_at": data.get("completed_at"),
                "paper_count": data.get("paper_count", 0),
                "idea_count": len(data.get("ideas", [])),
            })
        except (json.JSONDecodeError, KeyError):
            continue

    return sessions


def _idea_to_dict(idea: IdeaBrief) -> dict:
    """Serialize an IdeaBrief to a JSON-safe dict."""
    return {
        "rank": idea.rank,
        "title": idea.title,
        "abstract_sketch": idea.abstract_sketch,
        "novelty_argument": idea.novelty_argument,
        "gap": {
            "method": idea.gap.method,
            "problem": idea.gap.problem,
            "dataset": idea.gap.dataset,
            "novelty_score": idea.gap.novelty_score,
            "feasibility_score": idea.gap.feasibility_score,
            "impact_score": idea.gap.impact_score,
            "composite_score": idea.gap.composite_score,
        },
        "required_tools": idea.required_tools,
        "required_datasets": idea.required_datasets,
        "estimated_compute_hours": idea.estimated_compute_hours,
        "estimated_weeks": idea.estimated_weeks,
        "target_venues": idea.target_venues,
        "novelty_score": idea.novelty_score,
        "feasibility_score": idea.feasibility_score,
        "impact_score": idea.impact_score,
        "composite_score": idea.composite_score,
        "research_questions": idea.research_questions,
        "bibtex_entries": idea.bibtex_entries,
        "key_reference_keys": [p.bibtex_key for p in idea.key_references],
        "why_this_idea": idea.why_this_idea,
        "common_pitfall": idea.common_pitfall,
        "teach_back_prompt": idea.teach_back_prompt,
    }
