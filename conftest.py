"""
Root conftest — fix Windows PermissionError on broken symlinks during collection.

The backend directory has a `research_pilot` symlink (→ ../../research_pilot)
that raises WinError 5 when pytest calls entry.is_file() on it.
This patch must live at the root (loaded before directory scanning begins).
"""
import os

try:
    import _pytest.pathlib as _pathlib

    _original_scandir = _pathlib.scandir  # type: ignore[attr-defined]

    def _safe_scandir(path):  # type: ignore[override]
        entries = []
        for entry in os.scandir(path):
            try:
                entry.is_file()   # probe — raises on broken Windows symlinks
                entries.append(entry)
            except (PermissionError, OSError):
                pass  # skip entries we can't stat
        return entries

    _pathlib.scandir = _safe_scandir  # type: ignore[attr-defined]
except Exception:
    pass
