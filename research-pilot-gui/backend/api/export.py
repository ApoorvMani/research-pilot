"""
export.py - ZIP export endpoint for ResearchPilot GUI.

GET /api/export returns a ZIP archive containing:
  papers.db, journal/journal.json, journal/journal.md, output/ (bib, latex, etc.)
"""
import io
import zipfile
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from config import DATA_DIR, DB_PATH

router = APIRouter()


@router.get("/export")
async def export_zip():
    """Create and return a ZIP of all project data."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # Database
        if DB_PATH.exists():
            zf.write(DB_PATH, "papers.db")

        # Journal files
        journal_json = DATA_DIR / "journal.json"
        if journal_json.exists():
            zf.write(journal_json, "journal/journal.json")

        journal_md = DATA_DIR / "journal.md"
        if journal_md.exists():
            zf.write(journal_md, "journal/journal.md")

        # Output directory (bib, latex, figures, etc.)
        output_dir = DATA_DIR / "output"
        if output_dir.exists():
            for f in output_dir.rglob("*"):
                if f.is_file():
                    zf.write(f, f"output/{f.relative_to(output_dir)}")

        # Uploaded PDFs
        papers_dir = DATA_DIR / "papers"
        if papers_dir.exists():
            for f in papers_dir.glob("*.pdf"):
                zf.write(f, f"papers/{f.name}")

        # Results JSON files
        results_dir = DATA_DIR / "results"
        if results_dir.exists():
            for f in results_dir.rglob("*.json"):
                zf.write(f, f"results/{f.relative_to(results_dir)}")

    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=research-pilot-export.zip"},
    )
