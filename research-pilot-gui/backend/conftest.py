"""
conftest.py — fix Windows PermissionError on the research_pilot symlink.

The backend directory has a `research_pilot` symlink (→ ../../research_pilot)
that raises WinError 5 when pytest tries to call entry.is_file() on it.
This patch wraps the internal pytest scandir helper so the bad entry is
silently skipped instead of crashing the collection phase.
"""
import os
import sys
from pathlib import Path

# Add backend dir and project root so both `tools.*` and `research_pilot.*` resolve
_backend = str(Path(__file__).parent)
_root = str(Path(__file__).parent.parent.parent)
if _backend not in sys.path:
    sys.path.insert(0, _backend)
if _root not in sys.path:
    sys.path.insert(0, _root)

# ---------------------------------------------------------------------------
# Patch pytest's internal scandir to tolerate PermissionError on symlinks
# ---------------------------------------------------------------------------
try:
    import _pytest.pathlib as _pathlib

    _original_scandir = _pathlib.scandir

    def _safe_scandir(path):  # type: ignore[override]
        entries = []
        for entry in os.scandir(path):
            try:
                entry.is_file()   # probe — raises on broken Windows symlinks
                entries.append(entry)
            except PermissionError:
                pass  # skip entries we can't stat (e.g. broken symlinks)
        return entries

    _pathlib.scandir = _safe_scandir  # type: ignore[attr-defined]
except Exception:
    pass  # if the internals change, fail gracefully
