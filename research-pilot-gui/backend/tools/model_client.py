"""
model_client.py - Rate-limited LLM cascade for ResearchPilot GUI

Cascade order: Gemini key1 → key2 → key3 → key4 → Groq → Ollama

Features:
- Per-key rate limiting (respects Gemini's 15 RPM free tier)
- Smart key rotation (picks key with most remaining budget)
- Exponential backoff with jitter on 429s
- Per-key cooldown tracking
- Controlled concurrency for batch calls
"""

import asyncio
import logging
import random
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import date

import aiohttp

from config import GEMINI_API_KEYS, GROQ_API_KEY, OLLAMA_HOST, OLLAMA_MODEL

logger = logging.getLogger("model_client")


# ============================================================
# Exceptions
# ============================================================

class RateLimitError(Exception):
    """HTTP 429 — rate limit exceeded."""
    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class APIError(Exception):
    """Non-429 API error."""
    pass


# ============================================================
# Configuration
# ============================================================

@dataclass
class ProviderConfig:
    """Rate limit config for one API provider."""
    name: str
    rpm: int
    tpm: int
    daily_limit: int
    min_delay_ms: int
    max_retries: int = 3
    base_backoff_s: float = 2.0


# Gemini free tier: 15 RPM, 1M TPM, 1500 RPD per key
GEMINI_CONFIG = ProviderConfig(
    name="gemini",
    rpm=15,
    tpm=1_000_000,
    daily_limit=1500,
    min_delay_ms=4200,  # 60s / 15 RPM = 4s, +200ms buffer
    max_retries=4,
    base_backoff_s=3.0,
)

# Groq free tier: 30 RPM
GROQ_CONFIG = ProviderConfig(
    name="groq",
    rpm=30,
    tpm=6000,
    daily_limit=14400,
    min_delay_ms=2200,
    max_retries=3,
    base_backoff_s=2.0,
)

# Ollama local: no limits
OLLAMA_CONFIG = ProviderConfig(
    name="ollama",
    rpm=9999,
    tpm=0,
    daily_limit=0,
    min_delay_ms=0,
    max_retries=1,
    base_backoff_s=0.5,
)


# ============================================================
# Per-Key Rate Tracker
# ============================================================

@dataclass
class KeyState:
    """Tracks rate limit state for one API key."""
    key: str
    provider: str
    request_timestamps: deque = field(default_factory=lambda: deque(maxlen=100))
    daily_count: int = 0
    daily_reset: str = ""
    last_request_at: float = 0.0
    consecutive_429s: int = 0
    cooldown_until: float = 0.0
    total_tokens_today: int = 0

    def requests_in_last_minute(self) -> int:
        cutoff = time.time() - 60
        while self.request_timestamps and self.request_timestamps[0] < cutoff:
            self.request_timestamps.popleft()
        return len(self.request_timestamps)

    def reset_daily_if_needed(self):
        today = str(date.today())
        if self.daily_reset != today:
            self.daily_count = 0
            self.total_tokens_today = 0
            self.daily_reset = today
            self.consecutive_429s = 0

    def record_request(self):
        now = time.time()
        self.request_timestamps.append(now)
        self.last_request_at = now
        self.daily_count += 1
        self.consecutive_429s = 0

    def record_429(self, backoff_s: float):
        self.consecutive_429s += 1
        self.cooldown_until = time.time() + backoff_s
        logger.warning(
            f"429 on {self.provider} key ...{self.key[-6:]} — "
            f"cooling down {backoff_s:.1f}s (consecutive: {self.consecutive_429s})"
        )

    def is_available(self, config: ProviderConfig) -> bool:
        self.reset_daily_if_needed()
        now = time.time()
        if now < self.cooldown_until:
            return False
        if config.daily_limit > 0 and self.daily_count >= config.daily_limit:
            return False
        if self.requests_in_last_minute() >= config.rpm:
            return False
        if config.min_delay_ms > 0:
            if (now - self.last_request_at) < config.min_delay_ms / 1000.0:
                return False
        return True

    def time_until_available(self, config: ProviderConfig) -> float:
        now = time.time()
        waits = []
        if now < self.cooldown_until:
            waits.append(self.cooldown_until - now)
        if config.min_delay_ms > 0:
            next_ok = self.last_request_at + config.min_delay_ms / 1000.0
            if next_ok > now:
                waits.append(next_ok - now)
        if self.requests_in_last_minute() >= config.rpm and self.request_timestamps:
            waits.append((self.request_timestamps[0] + 60.0) - now)
        return max(waits) if waits else 0.0

    def stats(self) -> dict:
        return {
            "key_suffix": f"...{self.key[-6:]}",
            "provider": self.provider,
            "rpm_used": self.requests_in_last_minute(),
            "daily_used": self.daily_count,
            "tokens_today": self.total_tokens_today,
            "in_cooldown": time.time() < self.cooldown_until,
            "consecutive_429s": self.consecutive_429s,
        }


# ============================================================
# Rate-Limited Client
# ============================================================

class RateLimitedClient:
    def __init__(self):
        self.gemini_keys: list[KeyState] = []
        self.groq_keys: list[KeyState] = []
        self._lock = asyncio.Lock()
        self._session: aiohttp.ClientSession | None = None

    def add_gemini_keys(self, keys: list[str]):
        for k in keys:
            if k and k.strip():
                self.gemini_keys.append(KeyState(key=k.strip(), provider="gemini"))
        logger.info(f"Loaded {len(self.gemini_keys)} Gemini API key(s)")

    def add_groq_keys(self, keys: list[str]):
        for k in keys:
            if k and k.strip():
                self.groq_keys.append(KeyState(key=k.strip(), provider="groq"))
        logger.info(f"Loaded {len(self.groq_keys)} Groq API key(s)")

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=120)
            )
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    async def _pick_key(self, keys: list[KeyState], config: ProviderConfig) -> KeyState | None:
        """Pick least-used available key, waiting up to 30s if all are busy."""
        async with self._lock:
            available = [k for k in keys if k.is_available(config)]
            if available:
                return min(available, key=lambda k: k.requests_in_last_minute())

            if not keys:
                return None

            waits = sorted([(k, k.time_until_available(config)) for k in keys], key=lambda x: x[1])
            best_key, wait_time = waits[0]

            if wait_time > 30:
                logger.warning(f"All {config.name} keys need >{wait_time:.0f}s — falling through")
                return None

            logger.info(f"All {config.name} keys busy — waiting {wait_time:.1f}s for key ...{best_key.key[-6:]}")
            await asyncio.sleep(wait_time + random.uniform(0.1, 0.5))
            return best_key

    async def _call_gemini(self, key_state: KeyState, model: str, prompt: str, system: str, max_tokens: int) -> str:
        session = await self._get_session()
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}"
            f":generateContent?key={key_state.key}"
        )
        contents = []
        if system:
            contents.append({"role": "user", "parts": [{"text": system}]})
            contents.append({"role": "model", "parts": [{"text": "Understood."}]})
        contents.append({"role": "user", "parts": [{"text": prompt}]})

        payload = {
            "contents": contents,
            "generationConfig": {
                "temperature": 0.3,
                "maxOutputTokens": max_tokens,
            },
        }

        async with session.post(url, json=payload) as resp:
            if resp.status == 429:
                retry_after = resp.headers.get("Retry-After")
                body = await resp.text()
                raise RateLimitError(
                    f"Gemini 429: {body[:200]}",
                    retry_after=float(retry_after) if retry_after else None,
                )
            if resp.status != 200:
                body = await resp.text()
                raise APIError(f"Gemini {resp.status}: {body[:300]}")

            data = await resp.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            tokens_used = data.get("usageMetadata", {}).get("totalTokenCount", 0)
            key_state.total_tokens_today += tokens_used
            return text

    async def _call_groq(self, key_state: KeyState, model: str, prompt: str, system: str, max_tokens: int) -> str:
        session = await self._get_session()
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = {"model": model, "messages": messages, "temperature": 0.3, "max_tokens": max_tokens}

        async with session.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key_state.key}", "Content-Type": "application/json"},
            json=payload,
        ) as resp:
            if resp.status == 429:
                retry_after = resp.headers.get("Retry-After")
                body = await resp.text()
                raise RateLimitError(
                    f"Groq 429: {body[:200]}",
                    retry_after=float(retry_after) if retry_after else None,
                )
            if resp.status != 200:
                body = await resp.text()
                raise APIError(f"Groq {resp.status}: {body[:300]}")

            data = await resp.json()
            tokens_used = data.get("usage", {}).get("total_tokens", 0)
            key_state.total_tokens_today += tokens_used
            return data["choices"][0]["message"]["content"]

    async def _call_ollama(self, prompt: str, system: str, max_tokens: int) -> str:
        session = await self._get_session()
        payload = {
            "model": OLLAMA_MODEL,
            "prompt": prompt,
            "system": system,
            "stream": False,
            "options": {"num_predict": max_tokens},
        }
        try:
            async with session.post(
                f"{OLLAMA_HOST}/api/generate",
                json=payload,
                timeout=aiohttp.ClientTimeout(total=300),
            ) as resp:
                if resp.status != 200:
                    body = await resp.text()
                    raise APIError(f"Ollama {resp.status}: {body[:300]}")
                data = await resp.json()
                return data["response"]
        except aiohttp.ClientConnectorError:
            raise APIError(f"Ollama not running at {OLLAMA_HOST}")

    async def chat(
        self,
        agent: str,
        prompt: str,
        system: str = "",
        max_tokens: int = 2048,
    ) -> tuple[str, str]:
        """
        Send a request through the cascade: Gemini keys → Groq → Ollama.
        Handles 429s with backoff and key rotation automatically.
        """
        errors = []

        # --- Gemini keys ---
        if self.gemini_keys:
            for attempt in range(GEMINI_CONFIG.max_retries):
                key_state = await self._pick_key(self.gemini_keys, GEMINI_CONFIG)
                if key_state is None:
                    errors.append("gemini: all keys exhausted/cooling down")
                    break
                try:
                    result = await self._call_gemini(key_state, "gemini-2.0-flash", prompt, system, max_tokens)
                    key_state.record_request()
                    logger.info(
                        f"[{agent}] → gemini (key ...{key_state.key[-6:]}, "
                        f"RPM: {key_state.requests_in_last_minute()}/{GEMINI_CONFIG.rpm})"
                    )
                    return result, f"gemini/gemini-2.0-flash (key ...{key_state.key[-6:]})"
                except RateLimitError as e:
                    backoff = e.retry_after or (GEMINI_CONFIG.base_backoff_s * (2 ** attempt) + random.uniform(0.5, 2.0))
                    key_state.record_429(backoff)
                    errors.append(f"gemini ...{key_state.key[-6:]} 429 (attempt {attempt+1}, backoff {backoff:.1f}s)")
                    if attempt < GEMINI_CONFIG.max_retries - 1:
                        await asyncio.sleep(min(backoff, 10))
                except APIError as e:
                    errors.append(f"gemini: {e}")
                    break
                except Exception as e:
                    errors.append(f"gemini: {type(e).__name__}: {e}")
                    break
        else:
            errors.append("gemini: no API keys configured")

        # --- Groq ---
        if self.groq_keys:
            for attempt in range(GROQ_CONFIG.max_retries):
                key_state = await self._pick_key(self.groq_keys, GROQ_CONFIG)
                if key_state is None:
                    errors.append("groq: key exhausted/cooling down")
                    break
                try:
                    result = await self._call_groq(key_state, "llama-3.3-70b-versatile", prompt, system, max_tokens)
                    key_state.record_request()
                    logger.info(f"[{agent}] → groq (key ...{key_state.key[-6:]})")
                    return result, "groq/llama-3.3-70b-versatile"
                except RateLimitError as e:
                    backoff = e.retry_after or (GROQ_CONFIG.base_backoff_s * (2 ** attempt) + random.uniform(0.5, 2.0))
                    key_state.record_429(backoff)
                    errors.append(f"groq 429 (attempt {attempt+1}, backoff {backoff:.1f}s)")
                    if attempt < GROQ_CONFIG.max_retries - 1:
                        await asyncio.sleep(min(backoff, 10))
                except APIError as e:
                    errors.append(f"groq: {e}")
                    break
                except Exception as e:
                    errors.append(f"groq: {type(e).__name__}: {e}")
                    break
        else:
            errors.append("groq: no API key configured")

        # --- Ollama ---
        try:
            result = await self._call_ollama(prompt, system, max_tokens)
            logger.info(f"[{agent}] → ollama/{OLLAMA_MODEL}")
            return result, f"ollama/{OLLAMA_MODEL}"
        except Exception as e:
            errors.append(f"ollama: {e}")

        raise RuntimeError(
            f"All providers failed for [{agent}]:\n" + "\n".join(f"  - {e}" for e in errors)
        )

    async def chat_batch(
        self,
        agent: str,
        prompts: list[tuple[str, str]],
        max_tokens: int = 2048,
        max_concurrent: int = 2,
    ) -> list[tuple[str, str]]:
        """Process multiple prompts with controlled concurrency (safe for free-tier keys)."""
        semaphore = asyncio.Semaphore(max_concurrent)
        results: list[tuple[str, str] | None] = [None] * len(prompts)

        async def process_one(idx: int, prompt: str, system: str):
            async with semaphore:
                results[idx] = await self.chat(agent, prompt, system, max_tokens)

        await asyncio.gather(*[
            process_one(i, p, s) for i, (p, s) in enumerate(prompts)
        ])
        return results  # type: ignore[return-value]

    def get_stats(self) -> dict:
        stats = {"gemini": [], "groq": []}
        for ks in self.gemini_keys:
            ks.reset_daily_if_needed()
            stats["gemini"].append(ks.stats())
        for ks in self.groq_keys:
            ks.reset_daily_if_needed()
            stats["groq"].append(ks.stats())
        return stats


# ============================================================
# Global singleton
# ============================================================

client = RateLimitedClient()


def init_client():
    """Call once at app startup to load keys from config."""
    client.add_gemini_keys(GEMINI_API_KEYS)
    if GROQ_API_KEY:
        client.add_groq_keys([GROQ_API_KEY])


# ============================================================
# Public interface — drop-in replacement for old chat()
# ============================================================

async def chat(agent: str, prompt: str, system: str = "", max_tokens: int = 2048) -> tuple[str, str]:
    return await client.chat(agent, prompt, system, max_tokens)
