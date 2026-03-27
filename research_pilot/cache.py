"""
Prompt/response cache for ResearchPilot.
Never pays API tokens for the same prompt twice.
"""
import hashlib
import json
import sqlite3
import time
from pathlib import Path

DB_PATH = Path.home() / ".researchpilot" / "cache.db"


class PromptCache:
    """
    SQLite-backed cache for model responses.
    Key = SHA-256 of (system_prompt + user_prompt).
    Entries never expire — research content is stable.
    """

    def __init__(self, db_path: Path = DB_PATH):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._init_db()

    def _init_db(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS prompt_cache (
                prompt_hash  TEXT PRIMARY KEY,
                response     TEXT NOT NULL,
                model        TEXT NOT NULL,
                created_at   REAL NOT NULL,
                hit_count    INTEGER DEFAULT 0,
                task_type    TEXT DEFAULT 'general'
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS paper_cache (
                paper_id     TEXT PRIMARY KEY,
                title        TEXT,
                abstract     TEXT,
                year         INTEGER,
                venue        TEXT,
                authors      TEXT,
                fetched_at   REAL NOT NULL
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS classification_cache (
                paper_id     TEXT PRIMARY KEY,
                method_tags  TEXT,
                problem_tags TEXT,
                classified_at REAL NOT NULL
            )
        """)
        self.conn.commit()

    def _hash(self, system: str, prompt: str) -> str:
        content = f"SYSTEM:{system}\nPROMPT:{prompt}"
        return hashlib.sha256(content.encode()).hexdigest()

    def get(self, system: str, prompt: str) -> str | None:
        """Return cached response or None."""
        h = self._hash(system, prompt)
        row = self.conn.execute(
            "SELECT response FROM prompt_cache WHERE prompt_hash = ?", (h,)
        ).fetchone()
        if row:
            self.conn.execute(
                "UPDATE prompt_cache SET hit_count = hit_count + 1 WHERE prompt_hash = ?", (h,)
            )
            self.conn.commit()
            return row[0]
        return None

    def set(self, system: str, prompt: str, response: str,
            model: str = "unknown", task_type: str = "general") -> None:
        """Store a response in the cache."""
        h = self._hash(system, prompt)
        self.conn.execute("""
            INSERT OR REPLACE INTO prompt_cache 
            (prompt_hash, response, model, created_at, task_type)
            VALUES (?, ?, ?, ?, ?)
        """, (h, response, model, time.time(), task_type))
        self.conn.commit()

    def get_paper(self, paper_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT title, abstract, year, venue, authors FROM paper_cache WHERE paper_id = ?",
            (paper_id,)
        ).fetchone()
        if row:
            return {
                "title": row[0], "abstract": row[1], "year": row[2],
                "venue": row[3], "authors": json.loads(row[4] or "[]")
            }
        return None

    def set_paper(self, paper_id: str, title: str, abstract: str,
                  year: int = 0, venue: str = "", authors: list = None):
        self.conn.execute("""
            INSERT OR REPLACE INTO paper_cache
            (paper_id, title, abstract, year, venue, authors, fetched_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (paper_id, title, abstract, year, venue,
              json.dumps(authors or []), time.time()))
        self.conn.commit()

    def get_classification(self, paper_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT method_tags, problem_tags FROM classification_cache WHERE paper_id = ?",
            (paper_id,)
        ).fetchone()
        if row:
            return {
                "method_tags": json.loads(row[0] or "[]"),
                "problem_tags": json.loads(row[1] or "[]")
            }
        return None

    def set_classification(self, paper_id: str, method_tags: list, problem_tags: list):
        self.conn.execute("""
            INSERT OR REPLACE INTO classification_cache
            (paper_id, method_tags, problem_tags, classified_at)
            VALUES (?, ?, ?, ?)
        """, (paper_id, json.dumps(method_tags), json.dumps(problem_tags), time.time()))
        self.conn.commit()

    def stats(self) -> dict:
        total = self.conn.execute("SELECT COUNT(*) FROM prompt_cache").fetchone()[0]
        hits = self.conn.execute("SELECT SUM(hit_count) FROM prompt_cache").fetchone()[0] or 0
        papers = self.conn.execute("SELECT COUNT(*) FROM paper_cache").fetchone()[0]
        return {"cached_prompts": total, "total_cache_hits": hits, "cached_papers": papers}


_cache: PromptCache | None = None


def get_cache() -> PromptCache:
    global _cache
    if _cache is None:
        _cache = PromptCache()
    return _cache