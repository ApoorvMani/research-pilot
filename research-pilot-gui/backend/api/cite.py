"""
cite.py - Citation / BibTeX REST API for ResearchPilot GUI.

Endpoints:
  GET  /api/cite/bib       → return current references.bib content
  PUT  /api/cite/save      → overwrite references.bib with new content
  POST /api/cite/generate  → generate BibTeX for selected papers and save
"""
from fastapi import APIRouter
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from config import DATA_DIR, DB_PATH
from research_pilot.storage.database import init_db, get_all_papers
from research_pilot.processing.bibtex import generate_bibtex

router = APIRouter()

OUTPUT_DIR = DATA_DIR / "output"
BIB_FILE = OUTPUT_DIR / "references.bib"


@router.get("/cite/bib", response_class=PlainTextResponse)
async def get_bib():
    """Return contents of the current references.bib file."""
    if not BIB_FILE.exists():
        return ""
    return BIB_FILE.read_text()


class SaveBibBody(BaseModel):
    content: str


@router.put("/cite/save")
async def save_bib(body: SaveBibBody):
    """Overwrite references.bib with the provided content."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    BIB_FILE.write_text(body.content)
    return {"saved": True, "path": str(BIB_FILE)}


class GenerateBody(BaseModel):
    paper_ids: list[str] = []


@router.post("/cite/generate")
async def generate_bib(body: GenerateBody):
    """Generate BibTeX for the given paper IDs (or all papers if empty)."""
    conn = init_db(DB_PATH)
    try:
        papers = get_all_papers(conn)
    finally:
        conn.close()

    if body.paper_ids:
        requested = set(body.paper_ids)
        papers = [p for p in papers if p.unique_id() in requested or p.bibtex_key in requested]

    entries = []
    for paper in papers:
        try:
            entries.append(generate_bibtex(paper))
        except Exception:
            pass

    combined = "\n\n".join(entries)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    BIB_FILE.write_text(combined)
    return {"bibtex": combined, "count": len(entries)}
