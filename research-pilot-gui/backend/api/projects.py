"""
projects.py - project state API for ResearchPilot GUI

Single-project model: one active project stored as JSON.
Stats come from the existing papers.db via research_pilot package.
"""
from fastapi import APIRouter
from pydantic import BaseModel
from research_pilot.storage.database import init_db, get_db_stats
from config import PROJECT_FILE, DB_PATH
import json
import uuid
from datetime import datetime
from pathlib import Path

router = APIRouter()


class ProjectCreate(BaseModel):
    """Request body for creating a new project."""
    name: str
    topic: str = ""


@router.get("/project")
async def get_project():
    """
    Get the current project state.

    If no project exists, returns a default project.
    Includes stats from the database.
    """
    # Fetch stats from database
    conn = init_db(DB_PATH)
    try:
        stats = get_db_stats(conn)
    finally:
        conn.close()

    # Try to read existing project
    if PROJECT_FILE.exists():
        with open(PROJECT_FILE, "r") as f:
            project = json.load(f)
            project["stats"] = stats
            return project

    # Return default project
    return {
        "id": "default",
        "name": "My Research Project",
        "topic": "",
        "created_at": datetime.now().isoformat(),
        "stats": stats,
    }


@router.post("/project")
async def create_project(body: ProjectCreate):
    """
    Create a new project.

    Accepts JSON body with name and optional topic.
    Writes to PROJECT_FILE as JSON with generated uuid, name, topic, and timestamp.
    """
    project = {
        "id": str(uuid.uuid4()),
        "name": body.name,
        "topic": body.topic,
        "created_at": datetime.now().isoformat(),
    }

    # Ensure data directory exists
    PROJECT_FILE.parent.mkdir(parents=True, exist_ok=True)

    # Write project file
    with open(PROJECT_FILE, "w") as f:
        json.dump(project, f, indent=2)

    return project
