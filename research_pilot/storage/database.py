"""
SQLite paper database with FTS5 full-text search.

WHY SQLITE:
- No server setup — the DB is a single file in data/papers.db
- FTS5 (Full-Text Search) enables fast keyword search over titles and abstracts
  without needing a separate search index
- Zero dependencies beyond Python stdlib
- The DB persists papers across sessions, so re-running scout on a related
  domain can reuse already-classified papers

WHY FTS5 SPECIFICALLY:
FTS5 is SQLite's built-in full-text search extension. It handles tokenisation,
prefix search, and relevance ranking (BM25). For paper search by title/abstract
keywords, it's faster and more accurate than LIKE '%keyword%' queries.

SCHEMA:
papers table: one row per unique paper (keyed by unique_id)
sessions table: one row per discovery run (JSON blob)
"""

import json
import sqlite3
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from ..models.paper import Domain, Paper


def init_db(db_path: Path) -> sqlite3.Connection:
    """
    Initialise the database and create tables if they don't exist.

    Returns an open connection. Caller is responsible for closing it.
    """
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row  # Allows dict-like access to rows

    conn.executescript("""
        PRAGMA journal_mode=WAL;  -- Write-Ahead Logging for concurrent reads
        PRAGMA foreign_keys=ON;

        CREATE TABLE IF NOT EXISTS papers (
            unique_id       TEXT PRIMARY KEY,
            title           TEXT NOT NULL,
            authors_json    TEXT NOT NULL,
            year            INTEGER,
            doi             TEXT,
            arxiv_id        TEXT,
            s2_id           TEXT,
            abstract        TEXT,
            venue           TEXT,
            venue_type      TEXT,
            url             TEXT,
            pdf_url         TEXT,
            methods_json    TEXT,
            problems_json   TEXT,
            datasets_json   TEXT,
            domain          TEXT,
            keywords_json   TEXT,
            citation_count  INTEGER DEFAULT 0,
            influential_citations INTEGER DEFAULT 0,
            citation_velocity REAL DEFAULT 0.0,
            sources_json    TEXT,
            bibtex_key      TEXT,
            bibtex_entry    TEXT,
            summary         TEXT,
            relevance_score REAL DEFAULT 0.0,
            classification_source TEXT,
            classification_confidence REAL DEFAULT 0.0,
            discovered_at   TEXT
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS papers_fts USING fts5(
            title,
            abstract,
            content='papers',
            content_rowid='rowid'
        );

        CREATE TRIGGER IF NOT EXISTS papers_ai AFTER INSERT ON papers BEGIN
            INSERT INTO papers_fts(rowid, title, abstract)
            VALUES (new.rowid, new.title, new.abstract);
        END;

        CREATE TRIGGER IF NOT EXISTS papers_au AFTER UPDATE ON papers BEGIN
            UPDATE papers_fts SET title = new.title, abstract = new.abstract
            WHERE rowid = new.rowid;
        END;

        CREATE TRIGGER IF NOT EXISTS papers_ad AFTER DELETE ON papers BEGIN
            DELETE FROM papers_fts WHERE rowid = old.rowid;
        END;

        CREATE TABLE IF NOT EXISTS sessions (
            session_id  TEXT PRIMARY KEY,
            domain      TEXT NOT NULL,
            started_at  TEXT NOT NULL,
            completed_at TEXT,
            data_json   TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_papers_year ON papers(year);
        CREATE INDEX IF NOT EXISTS idx_papers_domain ON papers(domain);
        CREATE INDEX IF NOT EXISTS idx_papers_arxiv ON papers(arxiv_id);
        CREATE INDEX IF NOT EXISTS idx_papers_doi ON papers(doi);
    """)
    conn.commit()
    return conn


def upsert_paper(conn: sqlite3.Connection, paper: Paper) -> None:
    """
    Insert or update a paper record.

    Uses unique_id as the primary key. If a paper already exists,
    updates all fields — this handles the case where a re-run adds
    classification data to a previously unclassified paper.
    """
    uid = paper.unique_id()

    conn.execute("""
        INSERT INTO papers (
            unique_id, title, authors_json, year, doi, arxiv_id, s2_id,
            abstract, venue, venue_type, url, pdf_url,
            methods_json, problems_json, datasets_json, domain, keywords_json,
            citation_count, influential_citations, citation_velocity,
            sources_json, bibtex_key, bibtex_entry, summary, relevance_score,
            classification_source, classification_confidence, discovered_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(unique_id) DO UPDATE SET
            citation_count = MAX(excluded.citation_count, citation_count),
            influential_citations = MAX(excluded.influential_citations, influential_citations),
            methods_json = COALESCE(NULLIF(excluded.methods_json, '[]'), methods_json),
            problems_json = COALESCE(NULLIF(excluded.problems_json, '[]'), problems_json),
            datasets_json = COALESCE(NULLIF(excluded.datasets_json, '[]'), datasets_json),
            abstract = COALESCE(NULLIF(excluded.abstract, ''), abstract),
            pdf_url = COALESCE(excluded.pdf_url, pdf_url),
            bibtex_key = COALESCE(NULLIF(excluded.bibtex_key, ''), bibtex_key),
            bibtex_entry = COALESCE(NULLIF(excluded.bibtex_entry, ''), bibtex_entry),
            summary = COALESCE(NULLIF(excluded.summary, ''), summary),
            classification_source = COALESCE(NULLIF(excluded.classification_source, ''), classification_source),
            classification_confidence = MAX(excluded.classification_confidence, classification_confidence)
    """, (
        uid,
        paper.title,
        json.dumps(paper.authors),
        paper.year,
        paper.doi,
        paper.arxiv_id,
        paper.semantic_scholar_id,
        paper.abstract,
        paper.venue,
        paper.venue_type,
        paper.url,
        paper.pdf_url,
        json.dumps(paper.methods),
        json.dumps(paper.problems),
        json.dumps(paper.datasets),
        paper.domain.value,
        json.dumps(paper.keywords),
        paper.citation_count,
        paper.influential_citation_count,
        paper.citation_velocity,
        json.dumps(paper.sources),
        paper.bibtex_key,
        paper.bibtex_entry,
        paper.summary,
        paper.relevance_score,
        paper.classification_source,
        paper.classification_confidence,
        paper.discovered_at.isoformat(),
    ))
    conn.commit()


def upsert_papers(conn: sqlite3.Connection, papers: list[Paper]) -> None:
    """Batch upsert — more efficient than calling upsert_paper in a loop."""
    for paper in papers:
        upsert_paper(conn, paper)


def get_all_papers(conn: sqlite3.Connection) -> list[Paper]:
    """Retrieve all papers from the database."""
    rows = conn.execute("SELECT * FROM papers").fetchall()
    return [_row_to_paper(row) for row in rows]


def search_papers(conn: sqlite3.Connection, query: str, limit: int = 50) -> list[Paper]:
    """
    Full-text search over paper titles and abstracts using FTS5.

    WHY FTS5 OVER LIKE:
    FTS5 uses BM25 ranking — results are ordered by relevance, not just
    whether the keyword appears. It also handles multi-word queries
    (implicit AND) and prefix matching efficiently.
    """
    rows = conn.execute("""
        SELECT papers.* FROM papers
        JOIN papers_fts ON papers.rowid = papers_fts.rowid
        WHERE papers_fts MATCH ?
        ORDER BY rank
        LIMIT ?
    """, (query, limit)).fetchall()
    return [_row_to_paper(row) for row in rows]


def get_db_stats(conn: sqlite3.Connection) -> dict:
    """Return summary statistics about the database contents."""
    total = conn.execute("SELECT COUNT(*) FROM papers").fetchone()[0]
    classified = conn.execute(
        "SELECT COUNT(*) FROM papers WHERE classification_source != ''"
    ).fetchone()[0]
    sessions_count = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    domains = conn.execute(
        "SELECT domain, COUNT(*) as n FROM papers GROUP BY domain ORDER BY n DESC"
    ).fetchall()

    return {
        "total_papers": total,
        "classified_papers": classified,
        "unclassified_papers": total - classified,
        "sessions": sessions_count,
        "by_domain": {row["domain"]: row["n"] for row in domains},
    }


def save_session(conn: sqlite3.Connection, session_id: str, domain: str,
                 started_at: datetime, data: dict,
                 completed_at: datetime | None = None) -> None:
    """Persist a discovery session as a JSON blob."""
    conn.execute("""
        INSERT INTO sessions (session_id, domain, started_at, completed_at, data_json)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(session_id) DO UPDATE SET
            completed_at = excluded.completed_at,
            data_json = excluded.data_json
    """, (
        session_id,
        domain,
        started_at.isoformat(),
        completed_at.isoformat() if completed_at else None,
        json.dumps(data),
    ))
    conn.commit()


def get_all_bibtex(conn: sqlite3.Connection) -> str:
    """Return all BibTeX entries concatenated, for `rp export-bib`."""
    rows = conn.execute(
        "SELECT bibtex_entry FROM papers WHERE bibtex_entry != '' ORDER BY year DESC"
    ).fetchall()
    return "\n\n".join(row["bibtex_entry"] for row in rows)


def _row_to_paper(row: sqlite3.Row) -> Paper:
    """Deserialize a database row back into a Paper object."""
    return Paper(
        title=row["title"],
        authors=json.loads(row["authors_json"]),
        year=row["year"] or 0,
        doi=row["doi"],
        arxiv_id=row["arxiv_id"],
        semantic_scholar_id=row["s2_id"],
        abstract=row["abstract"] or "",
        venue=row["venue"],
        venue_type=row["venue_type"],
        url=row["url"],
        pdf_url=row["pdf_url"],
        methods=json.loads(row["methods_json"] or "[]"),
        problems=json.loads(row["problems_json"] or "[]"),
        datasets=json.loads(row["datasets_json"] or "[]"),
        domain=_parse_domain(row["domain"]),
        keywords=json.loads(row["keywords_json"] or "[]"),
        citation_count=row["citation_count"] or 0,
        influential_citation_count=row["influential_citations"] or 0,
        citation_velocity=row["citation_velocity"] or 0.0,
        sources=json.loads(row["sources_json"] or "{}"),
        bibtex_key=row["bibtex_key"] or "",
        bibtex_entry=row["bibtex_entry"] or "",
        summary=row["summary"] or "",
        relevance_score=row["relevance_score"] or 0.0,
        classification_source=row["classification_source"] or "",
        classification_confidence=row["classification_confidence"] or 0.0,
    )


def _parse_domain(domain_str: str | None) -> Domain:
    """Parse domain string to Domain enum, defaulting to OTHER."""
    if not domain_str:
        return Domain.OTHER
    try:
        return Domain(domain_str)
    except ValueError:
        return Domain.OTHER
