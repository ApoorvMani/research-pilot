"""
Project manifest — maps one project ID to all 8 agent session IDs.

WHY A MANIFEST:
Without a manifest, the user must pass 5+ --session flags to `rp compose`:
  rp compose --lit-session lit_001 --arch-session arch_001 --analyst-session ...

The manifest stores all session IDs under a single project ID, so commands
simplify to:
  rp compose --project my_project

WHY NOT IN SESSION_STATE:
session_state.py manages per-session JSON blobs. The manifest is a higher-level
index (one project → many sessions). Keeping them separate prevents the session
store from having special-cased "manifest" entries mixed with agent sessions.

WHY SQLITE VS JSON:
JSON is simpler and sufficient — we'll never have enough projects to need
indexed queries. A flat JSON file is also easier to inspect manually.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ..config import DATA_DIR

_PROJECTS_DIR = DATA_DIR / "projects"


@dataclass
class ProjectState:
    """
    Maps a project ID to all its agent session IDs.

    Each field stores the session ID of the corresponding agent run.
    Empty string = agent hasn't been run yet for this project.
    """
    project_id: str
    name: str = ""
    description: str = ""
    created_at: str = ""

    # Agent session IDs (in pipeline order)
    scout_session_id: str = ""
    literature_session_id: str = ""
    architect_session_id: str = ""
    runner_session_id: str = ""
    scribe_session_id: str = ""
    analyst_session_id: str = ""
    composer_session_id: str = ""
    reviewer_session_id: str = ""

    # Output directories
    paper_dir: str = ""
    experiments_dir: str = ""
    notebooks_dir: str = ""
    analysis_dir: str = ""

    def set_session(self, agent_name: str, session_id: str) -> None:
        """
        Register a session ID for an agent.

        agent_name: one of scout, literature, architect, runner,
                    scribe, analyst, composer, reviewer
        """
        field_name = f"{agent_name.lower()}_session_id"
        if hasattr(self, field_name):
            setattr(self, field_name, session_id)
        else:
            raise ValueError(
                f"Unknown agent name: {agent_name!r}. "
                f"Valid names: scout, literature, architect, runner, "
                f"scribe, analyst, composer, reviewer"
            )

    def get_session(self, agent_name: str) -> str:
        """Return the session ID for an agent, or empty string if not run."""
        field_name = f"{agent_name.lower()}_session_id"
        return getattr(self, field_name, "")

    def pipeline_status(self) -> dict[str, str]:
        """Return dict of agent → session_id (or 'pending' if not run)."""
        agents = [
            "scout", "literature", "architect", "runner",
            "scribe", "analyst", "composer", "reviewer",
        ]
        return {
            a: (self.get_session(a) or "pending")
            for a in agents
        }

    def to_dict(self) -> dict:
        return {
            "project_id": self.project_id,
            "name": self.name,
            "description": self.description,
            "created_at": self.created_at,
            "scout_session_id": self.scout_session_id,
            "literature_session_id": self.literature_session_id,
            "architect_session_id": self.architect_session_id,
            "runner_session_id": self.runner_session_id,
            "scribe_session_id": self.scribe_session_id,
            "analyst_session_id": self.analyst_session_id,
            "composer_session_id": self.composer_session_id,
            "reviewer_session_id": self.reviewer_session_id,
            "paper_dir": self.paper_dir,
            "experiments_dir": self.experiments_dir,
            "notebooks_dir": self.notebooks_dir,
            "analysis_dir": self.analysis_dir,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "ProjectState":
        obj = cls(project_id=d["project_id"])
        obj.name = d.get("name", "")
        obj.description = d.get("description", "")
        obj.created_at = d.get("created_at", "")
        obj.scout_session_id = d.get("scout_session_id", "")
        obj.literature_session_id = d.get("literature_session_id", "")
        obj.architect_session_id = d.get("architect_session_id", "")
        obj.runner_session_id = d.get("runner_session_id", "")
        obj.scribe_session_id = d.get("scribe_session_id", "")
        obj.analyst_session_id = d.get("analyst_session_id", "")
        obj.composer_session_id = d.get("composer_session_id", "")
        obj.reviewer_session_id = d.get("reviewer_session_id", "")
        obj.paper_dir = d.get("paper_dir", "")
        obj.experiments_dir = d.get("experiments_dir", "")
        obj.notebooks_dir = d.get("notebooks_dir", "")
        obj.analysis_dir = d.get("analysis_dir", "")
        return obj


# ---------------------------------------------------------------------------
# CRUD helpers
# ---------------------------------------------------------------------------

def _project_path(project_id: str) -> Path:
    _PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return _PROJECTS_DIR / f"{project_id}.json"


def create_project(name: str, description: str = "") -> ProjectState:
    """
    Create a new project and save it to disk.

    Generates a unique project_id from the name (slugified + timestamp suffix).
    """
    import re
    import time

    slug = re.sub(r"[^a-zA-Z0-9]+", "_", name.lower()).strip("_")[:40]
    suffix = str(int(time.time()))[-6:]
    project_id = f"{slug}_{suffix}"

    from datetime import datetime
    state = ProjectState(
        project_id=project_id,
        name=name,
        description=description,
        created_at=datetime.utcnow().isoformat(),
    )
    save_project(state)
    return state


def save_project(state: ProjectState) -> None:
    """Persist a ProjectState to disk."""
    path = _project_path(state.project_id)
    path.write_text(json.dumps(state.to_dict(), indent=2))


def load_project(project_id: str) -> ProjectState | None:
    """Load a ProjectState by ID. Returns None if not found."""
    path = _project_path(project_id)
    if not path.exists():
        return None
    return ProjectState.from_dict(json.loads(path.read_text()))


def list_projects() -> list[ProjectState]:
    """Return all projects sorted by creation time (newest first)."""
    _PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    projects = []
    for p in _PROJECTS_DIR.glob("*.json"):
        try:
            projects.append(ProjectState.from_dict(json.loads(p.read_text())))
        except Exception:
            continue
    return sorted(projects, key=lambda s: s.created_at, reverse=True)


def delete_project(project_id: str) -> bool:
    """Delete a project file. Returns True if deleted, False if not found."""
    path = _project_path(project_id)
    if path.exists():
        path.unlink()
        return True
    return False
