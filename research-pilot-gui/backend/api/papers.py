"""
papers.py - papers API for ResearchPilot GUI

Wraps research_pilot.storage.database functions for REST access.
Supports optional FTS5 full-text search via ?q= parameter.
"""
from fastapi import APIRouter, Query, UploadFile, File, HTTPException
from research_pilot.storage.database import init_db, get_all_papers, search_papers
from config import DB_PATH, DATA_DIR
from dataclasses import asdict
import shutil

router = APIRouter()


def paper_to_dict(p):
    """
    Convert a Paper dataclass to a JSON-serializable dictionary.

    Handles special serialization for Domain enum and datetime fields.
    """
    d = asdict(p)
    d["domain"] = p.domain.value  # enum to string
    d["discovered_at"] = p.discovered_at.isoformat()  # datetime to string
    return d


PAPERS_DIR = DATA_DIR / "papers"


@router.get("/papers")
async def list_papers(q: str = Query(default=None)):
    """
    List all papers or search papers by keyword.

    Optionally accepts a ?q= query parameter for full-text search.
    Returns papers as JSON array.
    """
    conn = init_db(DB_PATH)
    try:
        if q:
            papers = search_papers(conn, q)
        else:
            papers = get_all_papers(conn)
        return [paper_to_dict(p) for p in papers]
    finally:
        conn.close()


@router.post("/papers/upload")
async def upload_pdf(file: UploadFile = File(...)):
    """Accept a PDF upload and save it to the papers data directory."""
    if not file.filename or not file.filename.endswith('.pdf'):
        raise HTTPException(400, "Only PDF files accepted")
    PAPERS_DIR.mkdir(parents=True, exist_ok=True)
    dest = PAPERS_DIR / file.filename
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    return {"filename": file.filename, "filepath": str(dest), "size": dest.stat().st_size}


@router.get("/papers/files")
async def list_uploaded_pdfs():
    """List all uploaded PDFs available for analysis."""
    PAPERS_DIR.mkdir(parents=True, exist_ok=True)
    files = [
        {"filename": f.name, "filepath": str(f), "size": f.stat().st_size}
        for f in sorted(PAPERS_DIR.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
    ]
    return files
