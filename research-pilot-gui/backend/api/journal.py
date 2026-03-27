"""
journal.py - Journal/event log REST API for ResearchPilot GUI.

Events are persisted to DATA_DIR/journal.json as a JSON array.
Each event has a type field (e.g. "experiment", "scout") for filtering.
The markdown endpoint serves journal/journal.md for the Lab Notebook tab.
"""
from fastapi import APIRouter, Query
from fastapi.responses import PlainTextResponse
from config import DATA_DIR
from tools.journal import load_events

router = APIRouter()

JOURNAL_MD = DATA_DIR / "journal.md"


@router.get("/journal/events")
async def get_journal_events(type: str = Query(default=None)):
    """Return journal events, newest first. Optionally filter by type."""
    events = load_events()
    if type:
        events = [e for e in events if e.get("type") == type]
    return list(reversed(events))


@router.get("/journal/markdown", response_class=PlainTextResponse)
async def get_journal_markdown():
    """Return the contents of journal.md for the Lab Notebook tab."""
    if not JOURNAL_MD.exists():
        return ""
    return JOURNAL_MD.read_text()
