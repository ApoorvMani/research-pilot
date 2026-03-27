# ResearchPilot Code Review Report

**Date:** 2026-03-27  
**Reviewer:** Senior Software Engineer & Security Reviewer  
**Scope:** Full codebase (Python backend + Frontend)  
**Rating:** 6.5/10

---

## 1. 🔍 OVERVIEW

ResearchPilot is an AI-powered research co-pilot system with a multi-agent architecture. It provides 8 specialized agents that work together to help researchers go from idea discovery through paper writing and review.

### Architecture
- **Cascading API Client**: `RateLimitedClient` with fallback through Gemini → Cerebras → SambaNova → Groq → Mistral → Ollama
- **SQLite-backed Caching**: For both prompts and papers (`cache.py`)
- **Async/await**: Throughout for concurrent operations
- **Dataclass Models**: For all data structures
- **8 Specialized Agents**: Idea Scout, Literature, Architect, Runner, Scribe, Analyst, Composer, Reviewer

---

## 2. ⚠️ CRITICAL ISSUES (HIGH PRIORITY)

### Issue 1: State File Race Condition
**File:** `rate_limited_client.py:100-142`  
**Severity:** HIGH

The `_load_state()` method has a **time-of-check-time-of-use (TOCTOU)** vulnerability. The reset logic runs without holding a lock:

```python
# Line 127-130: No lock protection here
if reset_at <= now:
    key.rpd_count = 0
    key.rpd_reset_at = self._next_midnight_utc()
    any_reset = True
```

**Risk**: Multiple concurrent instances could corrupt the state file. The `_save_state()` call at line 139 could interleave with another process reading.

**Fix**:
```python
# Add lock protection in _load_state()
async with self._lock:
    for key in self.keys:
        # ... reset logic
        if any_reset:
            self._save_state()
```

---

### Issue 2: JSON Injection Risk
**File:** `orchestrator.py:256-258`  
**Severity:** MEDIUM

Prompt template uses `.replace()` directly on user input without sanitization:

```python
# Lines 256-258: User-controlled paper_title goes into prompt
prompt = prompt.replace("{title}", inp.paper_title or "")
prompt = prompt.replace("{text}", text[:8000])
prompt = prompt.replace("{similar_papers_block}", similar_block)
```

While this is passed to an LLM (not executed), a malicious title could break out of JSON structure in the mega-critique output.

**Fix**: Wrap in JSON-safe escaping:
```python
import json
safe_title = json.dumps(inp.paper_title or "")[1:-1]  # Remove quotes
prompt = prompt.replace("{title}", safe_title)
```

---

### Issue 3: Silent Exception Swallowing
**File:** `orchestrator.py:303-304, 367-375`  
**Severity:** MEDIUM

Multiple places catch all exceptions and silently pass:

```python
# Line 303-304
except Exception:
    pass

# Lines 367-375
try:
    novelty_radar = self._compute_novelty_radar(structure, similar_papers)
except Exception:
    novelty_radar = None
```

**Risk**: Bugs are hidden. The novelty_radar failing silently means users don't know why feature is missing.

**Fix**: At minimum log the exception:
```python
import logging
logger = logging.getLogger(__name__)
except Exception as e:
    logger.warning(f"Novelty radar computation failed: {e}", exc_info=True)
    novelty_radar = None
```

---

## 3. 🧠 CODE QUALITY

### Issue 1: Inconsistent Error Handling
**Files:** Multiple

Some places use bare `except Exception: pass`, others use `except Exception as e: raise`. No consistent pattern across the codebase.

---

### Issue 2: Magic Numbers
**File:** `rate_limited_client.py:69-78`

```python
rpm_limit=15, rpd_limit=1500, rpd_reserve=100, min_spacing=4.5
rpm_limit=30, rpd_limit=7200, rpd_reserve=200, min_spacing=2.0
```

Should be constants or a configuration class:

```python
class ProviderConfig:
    GEMINI = {"rpm": 15, "rpd": 1500, "reserve": 100, "spacing": 4.5}
    GROQ = {"rpm": 30, "rpd": 14400, "reserve": 500, "spacing": 2.0}
```

---

### Issue 3: Missing Type Hints
**File:** `cache.py:62, 76`

```python
def get(self, system: str, prompt: str) -> str | None:  # Good
def set(self, system: str, prompt: str, response: str,
        model: str = "unknown", task_type: str = "general"):  # Missing return type
```

---

### Issue 4: Long Functions
**File:** `orchestrator.py:287-410`

`_assemble_report()` is 120+ lines with nested loops. Should be broken into smaller methods.

---

## 4. 🔐 SECURITY REVIEW

### Issue 1: API Keys in Environment Variables
**File:** `client.py:16-23`

Keys read from `os.environ` with no validation or bounds checking:

```python
# Line 17-22: No validation that keys are valid format
legacy = os.environ.get("GEMINI_API_KEY", "").strip()
if legacy:
    gemini_keys.append(legacy)
```

**Risk**: Empty strings passed to client, silent failures later.

**Fix**: Validate key format on startup:
```python
def _validate_key(key: str, provider: str) -> bool:
    if not key:
        return False
    if provider == "gemini" and not key.startswith("AI"):
        logger.warning(f"Invalid Gemini key format")
        return False
    return True
```

---

### Issue 2: No Rate Limiting on Public Endpoints
**Severity:** MEDIUM

No evidence of API rate limiting on HTTP endpoints. Could allow DoS via bulk requests.

---

### Issue 3: SQL Injection
**File:** `cache.py:88-91`

While using parameterized queries (good), the paper_id comes from user input without validation.

---

## 5. ⚡ PERFORMANCE ANALYSIS

### Issue 1: O(n²) Paper Graph
**File:** `orchestrator.py:520-532`

Nested loop compares every paper to every other — won't scale for large similar paper sets.

---

### Issue 2: No Connection Pooling
**File:** `rate_limited_client.py:299, 319`

Creates new `aiohttp.ClientSession()` for every request instead of reusing.

---

### Issue 3: Cache Hash Collision Potential
**File:** `cache.py:58-60`

SHA-256 is fine, but the string format could have edge cases. Consider using a delimiter that's less likely in content.

---

## 6. 🧪 TESTING

### Gaps
- No tests for critical path in `rate_limited_client.py`
- No tests for JSON parsing retry logic
- No integration tests for full pipelines (arXiv → critic → output)
- No tests for PDF upload → extraction → analysis

---

## 7. 🛠️ RECOMMENDED IMPROVEMENTS

### 1. Add Circuit Breaker Pattern

```python
class CircuitBreaker:
    def __init__(self, failure_threshold=5, reset_timeout=60):
        self.failure_count = 0
        self.failure_threshold = failure_threshold
        self.state = "closed"
```

### 2. Structured Logging

Replace `logger.info()` with structured logging for better debugging.

### 3. Configuration Class

Replace magic numbers with typed config:

```python
@dataclass
class ProviderLimits:
    rpm: int
    rpd: int
    rpd_reserve: int
    min_spacing: float
```

### 4. Health Check Endpoint

Add `/health` that returns provider status, cache stats, and uptime.

---

## 8. 📊 VERDICT

### Rating: 6.5/10

### Production-Ready: NO

The core functionality works, but there are enough gaps in error handling, testing, and security to be cautious.

### Top 3 Things to Fix Immediately:

1. **Add lock to `_load_state()`** — Race condition can corrupt state file
2. **Log exceptions instead of silent `pass`** — Currently hiding critical bugs
3. **Validate API keys on startup** — Silent failures are confusing to debug

---

## Files Reviewed

| File | Status | Issues |
|------|--------|--------|
| `rate_limited_client.py` | ⚠️ Needs Work | Race condition, no connection pooling |
| `research_pilot/agents/critic/orchestrator.py` | ⚠️ Needs Work | Silent exceptions, JSON injection |
| `research_pilot/client.py` | ⚠️ Needs Work | No API key validation |
| `research_pilot/cache.py` | ✓ Acceptable | Minor issues |
| `research_pilot/agents/critic/prompts.py` | ✓ Acceptable | - |
| `research_pilot-gui/backend/main.py` | ✓ Acceptable | - |
| `research_pilot-gui/frontend/src/pages/PaperCritic.tsx` | ✓ Acceptable | - |

---

*End of Code Review Report*