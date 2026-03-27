"""
Configuration for ResearchPilot.

WHY A CENTRAL CONFIG:
Keeps paths, weights, and rate limits in one place so changing the
data directory or scoring philosophy doesn't require hunting through
multiple files. All defaults here can be overridden via CLI flags.
"""

from pathlib import Path

# === Paths ===
# Project root is two levels up from this file (research_pilot/config.py)
PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "papers.db"
SESSIONS_DIR = DATA_DIR / "sessions"

# Output directories for agents 5-8
NOTEBOOKS_DIR = DATA_DIR / "notebooks"
PAPER_DIR = DATA_DIR / "paper"
ANALYSIS_DIR = DATA_DIR / "analysis"
EXPERIMENTS_DIR = PROJECT_ROOT / "experiments"

# Ensure data directories exist at import time
DATA_DIR.mkdir(exist_ok=True)
SESSIONS_DIR.mkdir(exist_ok=True)
NOTEBOOKS_DIR.mkdir(exist_ok=True)
PAPER_DIR.mkdir(exist_ok=True)
ANALYSIS_DIR.mkdir(exist_ok=True)

# === Scoring Weights ===
# These are the default weights for the composite gap score.
# WHY THESE VALUES: Novelty gets 0.4 because it's a hard gate at review.
# Feasibility and impact share 0.6 equally — both matter but neither is gating.
DEFAULT_NOVELTY_WEIGHT: float = 0.4
DEFAULT_FEASIBILITY_WEIGHT: float = 0.3
DEFAULT_IMPACT_WEIGHT: float = 0.3

# === Rate Limits (requests per second) ===
RATE_LIMITS: dict[str, float] = {
    "semantic_scholar": 100.0,   # Free tier; key raises to 100/s
    "arxiv": 3.0,                # Be polite: arXiv asks for ≤3/s
    "cve_nvd": 0.17,             # NVD: 5 per 30 seconds without API key
    "github_trending": 1.0,      # 60/hr unauthenticated
    "ieee_xplore": 1.0,          # Reasonable default for free tier
    "web_discovery": 0.5,        # Conservative for general web scraping
}

# === Ingestion Defaults ===
DEFAULT_MAX_RESULTS_PER_SOURCE: int = 50
DEFAULT_TIME_RANGE_MONTHS: int = 12
DEFAULT_TOP_IDEAS: int = 10
DEFAULT_MIN_ADJACENT_OCCUPIED: int = 2   # Min adjacent cells to flag a gap
