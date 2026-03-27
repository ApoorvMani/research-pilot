"""results.py — Save and load full agent result JSON files."""
import json
from pathlib import Path
from config import RESULTS_DIR


def save_result(category: str, result_id: str, data: dict) -> Path:
    """Write data to RESULTS_DIR/{category}/{result_id}.json, return path."""
    dest = RESULTS_DIR / category / f"{result_id}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(data, indent=2, default=str))
    return dest


def load_result(category: str, result_id: str) -> dict | None:
    """Load a result JSON file or return None."""
    path = RESULTS_DIR / category / f"{result_id}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def list_results(category: str) -> list[dict]:
    """Return all results in a category, sorted newest-first."""
    folder = RESULTS_DIR / category
    if not folder.exists():
        return []
    results = []
    for f in folder.glob("*.json"):
        try:
            results.append(json.loads(f.read_text()))
        except Exception:
            pass
    results.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
    return results
