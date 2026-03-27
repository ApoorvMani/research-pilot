# Rate-Limited Client — Integration Guide

## The Problem
Your scout pipeline fires ~20+ API calls in rapid succession during classification.
Gemini free tier = 15 RPM per key. Even with 4 keys, back-to-back calls without
spacing = instant 429.

## The Fix
`rate_limited_client.py` adds:
- **Per-key request tracking** — knows exactly when each key was last used
- **Smart key rotation** — picks the key with the most remaining budget
- **Auto-wait** — if all keys are busy, waits for the shortest cooldown instead of failing
- **Exponential backoff** — on 429, doubles the wait each retry + random jitter
- **Batch concurrency control** — `chat_batch()` processes 2 at a time, not 20

## Setup

### 1. Environment Variables
In your `.env` file, use ONE of these formats:

```bash
# Option A: Comma-separated (recommended for multiple keys)
GEMINI_API_KEYS=key1,key2,key3,key4

# Option B: Numbered keys
GEMINI_API_KEY_1=key1
GEMINI_API_KEY_2=key2
GEMINI_API_KEY_3=key3
GEMINI_API_KEY_4=key4

# Option C: Single key (still works)
GEMINI_API_KEY=key1

# Groq (same patterns)
GROQ_API_KEY=groq_key1
```

### 2. In your FastAPI main.py

```python
from rate_limited_client import init_client, client

@app.on_event("startup")
async def startup():
    init_client()  # Loads keys from .env, checks Ollama

@app.on_event("shutdown")
async def shutdown():
    await client.close()
```

### 3. Replace old model_client calls

**Before (no rate limiting):**
```python
from tools.model_client import chat

response, model = await chat("scout", prompt, system)
```

**After (rate-limited):**
```python
from rate_limited_client import client

response, model = await client.chat("scout", prompt, system)
```

### 4. For classification batches (the main 429 culprit)

**Before (fires all at once):**
```python
for batch in paper_batches:
    result = await chat("classifier", classification_prompt.format(papers=batch))
    # 20 calls in 5 seconds = 429 city
```

**After (controlled concurrency):**
```python
prompts = [
    (classification_prompt.format(papers=batch), system_prompt)
    for batch in paper_batches
]
results = await client.chat_batch(
    agent="classifier",
    prompts=prompts,
    max_concurrent=2,  # 2 at a time across 4 keys = safe
)
```

With 4 Gemini keys at 15 RPM each:
- `max_concurrent=2` → ~8 seconds per pair → 20 batches in ~80 seconds
- `max_concurrent=3` → faster but tighter, may still 429
- `max_concurrent=1` → safest, ~160 seconds for 20 batches

### 5. Settings page — show usage stats

```python
@router.get("/api/settings/api-stats")
async def get_api_stats():
    return client.get_stats()

# Returns:
# {
#   "gemini": [
#     {"key_suffix": "...abc123", "rpm_used": 5, "daily_used": 42, "in_cooldown": false},
#     {"key_suffix": "...def456", "rpm_used": 2, "daily_used": 38, "in_cooldown": false},
#   ],
#   "groq": [...]
# }
```

## How It Handles 429s

```
Request comes in
    ↓
Pick best key (least RPM used, not in cooldown)
    ↓
All keys busy? → Wait for shortest cooldown (max 30s)
    ↓
Send request
    ↓
Got 429? → Put THIS key in cooldown (exponential backoff)
         → Pick a DIFFERENT key
         → Retry (up to 4 times for Gemini)
    ↓
All retries failed? → Fall through to next provider (Groq → Ollama)
    ↓
All providers failed? → Raise error with full details
```

## Rate Limit Reference

| Provider | Free Tier RPM | Daily Limit | Token Limit |
|----------|--------------|-------------|-------------|
| Gemini Flash | 15/key | 1500/key | 1M TPM |
| Groq | 30/key | 14400/key | 6000 TPD |
| Ollama | unlimited | unlimited | unlimited |

With 4 Gemini keys: effective 60 RPM, 6000 RPD total.
A full scout with token optimization (~16 AI calls) uses ~16/6000 = 0.3% of daily budget.
