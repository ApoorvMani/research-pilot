"""FastAPI backend for ResearchPilot GUI."""
import sys
import json
import shutil
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import dataclasses
from fastapi import FastAPI, UploadFile, File, Request
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

# Import config early to catch errors
from config import DATA_DIR, DB_PATH

# Import routers
from api import projects, papers, ws, journal, cite, export, results

# Rate limiter setup
limiter = Limiter(key_func=get_remote_address)

# Import client components (optional - may fail if packages missing)
try:
    from research_pilot.client import init_client, get_client
    HAS_CLIENT = True
except ImportError:
    HAS_CLIENT = False
    print("Warning: research_pilot.client not available")

try:
    from research_pilot.agents.critic import PaperCriticOrchestrator, CriticInput
    from research_pilot.agents.scout.focused_orchestrator import FocusedScoutOrchestrator
    from research_pilot.models.focused_scout import FocusedScoutConfig
    HAS_AGENTS = True
except ImportError:
    HAS_AGENTS = False
    print("Warning: research_pilot agents not available")

# Startup event handler
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if HAS_CLIENT:
        try:
            init_client()
        except Exception as e:
            print(f"Warning: Failed to init client: {e}")
    yield
    # Shutdown
    if HAS_CLIENT:
        try:
            client = get_client()
            if hasattr(client, 'close'):
                await client.close()
        except Exception:
            pass

# Create FastAPI app
app = FastAPI(
    title="ResearchPilot Backend",
    description="FastAPI backend for ResearchPilot GUI",
    version="1.0.0",
    lifespan=lifespan
)

# Add rate limiter
app.state.limiter = limiter

@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return {"error": "Rate limit exceeded. Please try again later."}

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"]
)

# Register routers
app.include_router(projects.router, prefix="/api")
app.include_router(papers.router, prefix="/api")
app.include_router(ws.router)
app.include_router(journal.router, prefix="/api")
app.include_router(cite.router, prefix="/api")
app.include_router(export.router, prefix="/api")
app.include_router(results.router, prefix="/api")

# Root endpoint
@app.get("/")
async def root():
    """Health check endpoint."""
    return {"status": "ok", "version": "1.0.0"}


@app.get("/api/quota/status")
@limiter.limit("200/minute")
async def quota_status(request: Request):
    """Return current API quota status shaped for QuotaBar component."""
    state_file = Path.home() / ".researchpilot" / "quota_state.json"

    if not state_file.exists():
        return {"providers": [], "total_calls_today": 0}

    try:
        data = json.loads(state_file.read_text())
    except Exception:
        return {"providers": [], "total_calls_today": 0}

    # Known RPM/RPD limits per provider (matches rate_limited_client.py constants)
    _LIMITS = {
        "gemini":    {"rpm": 15,  "rpd": 1500},
        "cerebras":  {"rpm": 30,  "rpd": 7200},
        "sambanova": {"rpm": 10,  "rpd": 5000},
        "groq":      {"rpm": 30,  "rpd": 14400},
        "mistral":   {"rpm": 5,   "rpd": 1000},
    }

    # Aggregate rpd_count by provider (file keys are like "gemini_0", "groq_0")
    aggregated: dict[str, int] = {}
    for k_id, v in data.items():
        parts = k_id.rsplit("_", 1)
        if len(parts) != 2:
            continue
        provider = parts[0]
        rpd_count = v.get("rpd_count", 0)
        aggregated[provider] = aggregated.get(provider, 0) + rpd_count

    providers = []
    total_calls_today = 0

    for provider, rpd_used in aggregated.items():
        limits = _LIMITS.get(provider, {"rpm": 0, "rpd": 0})
        rpd_limit = limits["rpd"]
        rpm_limit = limits["rpm"]

        if rpd_limit > 0 and rpd_used >= rpd_limit:
            status = "exhausted"
        elif rpd_limit > 0 and rpd_used >= 0.8 * rpd_limit:
            status = "warning"
        else:
            status = "ok"

        providers.append({
            "name": provider,
            "rpm_used": 0,  # rpm counts are not persisted to disk
            "rpm_limit": rpm_limit,
            "rpd_used": rpd_used,
            "rpd_limit": rpd_limit,
            "status": status,
        })
        total_calls_today += rpd_used

    return {"providers": providers, "total_calls_today": total_calls_today}


@app.post("/api/critic/run")
@limiter.limit("60/minute")
async def run_critic(request: Request, body: dict):
    """Run paper critic analysis."""
    if not HAS_AGENTS:
        return {"error": "Agents not available"}
    try:
        inp = CriticInput(
            source_type=body["source_type"],
            source_value=body["source_value"]
        )
        report = await PaperCriticOrchestrator().run(inp)
        return dataclasses.asdict(report)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"error": str(e)}


@app.post("/api/critic/upload-pdf")
@limiter.limit("60/minute")
async def upload_pdf(request: Request, file: UploadFile = File(...)):
    """Upload a PDF and return its file path."""
    suffix = ".pdf"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        shutil.copyfileobj(file.file, tmp)
        return {"file_path": tmp.name}


@app.post("/api/scout/focused")
@limiter.limit("60/minute")
async def focused_scout(request: Request, body: dict):
    """Run focused scout."""
    config = FocusedScoutConfig(
        mode=body["mode"],
        anchor_paper_source=body.get("anchor", ""),
        anchor_paper_type=body.get("anchor_type", "arxiv"),
        idea_statement=body.get("anchor", ""),
    )
    result = await FocusedScoutOrchestrator().run(config)
    return dataclasses.asdict(result)
