"""Configuration and environment settings for ResearchPilot backend."""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from the same directory as this file, regardless of CWD
load_dotenv(Path(__file__).parent / ".env")

# Paths
BACKEND_DIR = Path(__file__).parent
DB_PATH = BACKEND_DIR / "../../data/papers.db"
PROJECT_FILE = BACKEND_DIR / "data/project.json"
DATA_DIR = BACKEND_DIR / "data"
RESULTS_DIR = DATA_DIR / "results"

# Settings from environment
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_API_KEY_2 = os.getenv("GEMINI_API_KEY_2", "")
GEMINI_API_KEY_3 = os.getenv("GEMINI_API_KEY_3", "")
GEMINI_API_KEY_4 = os.getenv("GEMINI_API_KEY_4", "")
# All non-empty Gemini keys in order — used to build the cascade
GEMINI_API_KEYS = [k for k in [GEMINI_API_KEY, GEMINI_API_KEY_2, GEMINI_API_KEY_3, GEMINI_API_KEY_4] if k]
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma2:latest")
