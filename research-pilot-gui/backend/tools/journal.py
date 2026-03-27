"""
journal.py - Journal event persistence utility.

Shared by api/ws.py (write) and api/journal.py (read).
Stores events as a JSON array in DATA_DIR/journal.json.
"""
import json
from pathlib import Path
from config import DATA_DIR

JOURNAL_FILE = DATA_DIR / "journal.json"


def load_events() -> list[dict]:
    """Load all journal events from disk."""
    if not JOURNAL_FILE.exists():
        return []
    try:
        return json.loads(JOURNAL_FILE.read_text())
    except Exception:
        return []


def append_event(event: dict) -> None:
    """Append a single event to the journal file."""
    JOURNAL_FILE.parent.mkdir(parents=True, exist_ok=True)
    events = load_events()
    events.append(event)
    JOURNAL_FILE.write_text(json.dumps(events, indent=2))
