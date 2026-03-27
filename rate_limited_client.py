"""
Rate-limited API client with multi-provider cascade.
Manages Gemini, Cerebras, SambaNova, Groq, Mistral, and Ollama.
"""

import os
import asyncio
import time
import random
import json
import logging
import aiohttp
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger("rate_limited_client")


# ============================================================
# Configuration
# ============================================================

@dataclass
class ProviderLimits:
    """Typed configuration for provider rate limits."""
    rpm: int
    rpd: int
    rpd_reserve: int
    min_spacing: float


# Named constants for each provider
GEMINI_LIMITS = ProviderLimits(rpm=15, rpd=1500, rpd_reserve=100, min_spacing=4.5)
CEREBRAS_LIMITS = ProviderLimits(rpm=30, rpd=7200, rpd_reserve=200, min_spacing=2.0)
SAMBANOVA_LIMITS = ProviderLimits(rpm=10, rpd=5000, rpd_reserve=200, min_spacing=6.5)
GROQ_LIMITS = ProviderLimits(rpm=30, rpd=14400, rpd_reserve=500, min_spacing=2.0)
MISTRAL_LIMITS = ProviderLimits(rpm=5, rpd=1000, rpd_reserve=100, min_spacing=12.5)
OLLAMA_LIMITS = ProviderLimits(rpm=9999, rpd=9999999, rpd_reserve=0, min_spacing=0.0)


@dataclass
class ProviderKey:
    provider: str
    key_index: int
    api_key: str
    model_name: str
    rpm_limit: int
    rpd_limit: int
    rpd_reserve: int
    min_spacing: float = 1.0
    rpm_count: int = 0
    rpm_window_start: float = field(default_factory=time.time)
    rpd_count: int = 0
    rpd_reset_at: float = 0.0
    last_call_at: float = 0.0
    consecutive_429s: int = 0
    skip_until: float = 0.0


class RateLimitedClient:
    """
    Single entry point for all model calls in ResearchPilot.
    Never raises RateLimitError — sleeps and retries instead.
    Skips any provider whose API key is empty/missing.
    """

    def __init__(self,
                 gemini_keys: list[str],
                 cerebras_key: str = "",
                 sambanova_key: str = "",
                 groq_key: str = "",
                 mistral_key: str = "",
                 ollama_base_url: str = "http://localhost:11434",
                 ollama_model: str = "gemma2:latest"):

        self.keys: list[ProviderKey] = []
        self.ollama_url = ollama_base_url
        self.ollama_model = ollama_model
        self._lock = asyncio.Lock()
        self._state_file = Path.home() / ".researchpilot" / "quota_state.json"
        self._session: aiohttp.ClientSession | None = None

        # Register Gemini keys
        for i, k in enumerate(gemini_keys):
            if k.strip():
                self.keys.append(ProviderKey(
                    provider="gemini", key_index=i, api_key=k.strip(),
                    model_name="gemini-1.5-flash",
                    rpm_limit=GEMINI_LIMITS.rpm,
                    rpd_limit=GEMINI_LIMITS.rpd,
                    rpd_reserve=GEMINI_LIMITS.rpd_reserve,
                    min_spacing=GEMINI_LIMITS.min_spacing
                ))

        # Register single-key providers only if key is non-empty
        single_providers = [
            ("cerebras", cerebras_key, "llama-3.3-70b", CEREBRAS_LIMITS),
            ("sambanova", sambanova_key, "Meta-Llama-3.1-70B-Instruct", SAMBANOVA_LIMITS),
            ("groq", groq_key, "llama-3.3-70b-versatile", GROQ_LIMITS),
            ("mistral", mistral_key, "mistral-small-latest", MISTRAL_LIMITS),
        ]
        for provider, key, model, limits in single_providers:
            if key.strip():
                self.keys.append(ProviderKey(
                    provider=provider, key_index=0, api_key=key.strip(),
                    model_name=model,
                    rpm_limit=limits.rpm, rpd_limit=limits.rpd,
                    rpd_reserve=limits.rpd_reserve, min_spacing=limits.min_spacing
                ))

        # Always add Ollama as final fallback
        self.keys.append(ProviderKey(
            provider="ollama", key_index=0, api_key="",
            model_name=ollama_model,
            rpm_limit=OLLAMA_LIMITS.rpm, rpd_limit=OLLAMA_LIMITS.rpd,
            rpd_reserve=OLLAMA_LIMITS.rpd_reserve, min_spacing=OLLAMA_LIMITS.min_spacing
        ))

        self._load_state()
        logger.info(f"RateLimitedClient initialized with {len(self.keys)} providers")

    async def _get_session(self) -> aiohttp.ClientSession:
        """Lazily create and return a shared aiohttp session."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        return self._session

    async def close(self):
        """Close the shared aiohttp session."""
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None

    def _load_state(self):
        """Load persisted RPD counts from disk. Called on init.

        WHY save after reset: if any key's reset_at has passed we zero its
        count in memory but the old file would still show the stale reset_at.
        Saving here ensures the next app start reads a clean file rather than
        re-entering the reset branch every single time.
        """
        self._state_file.parent.mkdir(parents=True, exist_ok=True)
        if not self._state_file.exists():
            self._init_fresh_state()
            return
        try:
            data = json.loads(self._state_file.read_text())
            now = time.time()
            any_reset = False
            for key in self.keys:
                if key.provider == "ollama":
                    continue
                k_id = f"{key.provider}_{key.key_index}"
                if k_id not in data:
                    key.rpd_count = 0
                    key.rpd_reset_at = self._next_midnight_utc()
                    any_reset = True
                    continue
                saved = data[k_id]
                reset_at = saved.get("rpd_reset_at", 0)
                if reset_at <= now:
                    key.rpd_count = 0
                    key.rpd_reset_at = self._next_midnight_utc()
                    any_reset = True
                    logger.info(
                        f"[quota] {k_id} daily count reset "
                        f"(reset_at={reset_at:.0f} was in the past)"
                    )
                else:
                    key.rpd_count = saved.get("rpd_count", 0)
                    key.rpd_reset_at = reset_at
            if any_reset:
                self._save_state()
        except Exception:
            self._state_file.unlink(missing_ok=True)
            self._init_fresh_state()

    def _init_fresh_state(self):
        """Set all keys to zero counts with correct reset time."""
        midnight = self._next_midnight_utc()
        for key in self.keys:
            key.rpd_count = 0
            key.rpd_reset_at = midnight
        self._save_state()

    def _save_state(self):
        """Persist RPD counts to disk after every call."""
        data = {}
        for key in self.keys:
            data[f"{key.provider}_{key.key_index}"] = {
                "rpd_count": key.rpd_count,
                "rpd_reset_at": key.rpd_reset_at,
            }
        self._state_file.write_text(json.dumps(data, indent=2))

    def _next_midnight_utc(self) -> float:
        """Unix timestamp of next UTC midnight."""
        import datetime
        now = datetime.datetime.utcnow()
        tomorrow = (now + datetime.timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0)
        return tomorrow.timestamp()

    def _is_key_available(self, key: ProviderKey) -> bool:
        """Return True if this key can accept a call right now."""
        now = time.time()

        if key.rpd_reset_at > 0 and now >= key.rpd_reset_at:
            key.rpd_count = 0
            key.rpd_reset_at = self._next_midnight_utc()

        if key.skip_until > now:
            return False

        if key.rpd_count >= (key.rpd_limit - key.rpd_reserve):
            return False

        if now - key.rpm_window_start >= 60.0:
            key.rpm_count = 0
            key.rpm_window_start = now

        if key.rpm_count >= key.rpm_limit:
            return False

        return True

    def _pick_key(self) -> tuple[ProviderKey | None, float]:
        """Pick the best available key. Returns (key, wait_seconds)."""
        now = time.time()
        available = [k for k in self.keys if self._is_key_available(k)]

        if available:
            non_ollama = [k for k in available if k.provider != "ollama"]
            ollama = [k for k in available if k.provider == "ollama"]
            ordered = sorted(non_ollama, key=lambda k: k.rpd_count) + ollama
            return ordered[0], 0.0

        min_wait = 999999.0
        for key in self.keys:
            if key.provider == "ollama":
                return key, 0.0
            rpm_wait = max(0.0, 60.0 - (now - key.rpm_window_start))
            skip_wait = max(0.0, key.skip_until - now)
            min_wait = min(min_wait, max(rpm_wait, skip_wait))

        return None, min_wait

    async def call(self, prompt: str, system: str = "",
                   max_tokens: int = 2000, task_type: str = "general") -> tuple[str, str]:
        """Make a model call. Returns (response, model_info). Will wait rather than fail."""
        while True:
            async with self._lock:
                key, wait = self._pick_key()

            if key is None:
                await asyncio.sleep(wait + 0.5)
                continue

            elapsed = time.time() - key.last_call_at
            if elapsed < key.min_spacing:
                await asyncio.sleep(key.min_spacing - elapsed)

            try:
                response = await self._make_request(key, prompt, system, max_tokens)

                async with self._lock:
                    key.rpm_count += 1
                    key.rpd_count += 1
                    key.last_call_at = time.time()
                    key.consecutive_429s = 0
                    if key.rpd_reset_at == 0:
                        key.rpd_reset_at = self._next_midnight_utc()
                    self._save_state()

                logger.info(f"[{key.provider}] → {key.model_name}")
                return response, f"{key.provider}/{key.model_name}"

            except Exception as e:
                err_str = str(e).lower()
                if "429" in err_str or "rate" in err_str or "quota" in err_str:
                    async with self._lock:
                        key.consecutive_429s += 1
                        if key.consecutive_429s >= 3:
                            key.skip_until = time.time() + 300
                    continue
                raise

    async def call_batch(self, prompts: list[str], system: str = "",
                         max_concurrent: int = 2) -> list[tuple[str, str]]:
        """Process a list of prompts with controlled concurrency. Returns list of (response, model)."""
        semaphore = asyncio.Semaphore(max_concurrent)
        async def _one(p):
            async with semaphore:
                return await self.call(p, system=system)
        results = await asyncio.gather(*[_one(p) for p in prompts])
        return list(results)

    async def _make_request(self, key: ProviderKey, prompt: str,
                             system: str, max_tokens: int) -> str:
        """Route to the correct provider API."""
        if key.provider == "gemini":
            import google.generativeai as genai
            genai.configure(api_key=key.api_key)
            model = genai.GenerativeModel(
                key.model_name,
                system_instruction=system if system else None
            )
            resp = model.generate_content(prompt)
            return resp.text

        elif key.provider in ("cerebras", "sambanova", "groq", "mistral"):
            base_urls = {
                "cerebras":  "https://api.cerebras.ai/v1",
                "sambanova": "https://api.sambanova.ai/v1",
                "groq":      "https://api.groq.com/openai/v1",
                "mistral":   "https://api.mistral.ai/v1",
            }
            headers = {
                "Authorization": f"Bearer {key.api_key}",
                "Content-Type": "application/json"
            }
            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": prompt})
            payload = {
                "model": key.model_name,
                "messages": messages,
                "max_tokens": max_tokens
            }
            session = await self._get_session()
            async with session.post(
                f"{base_urls[key.provider]}/chat/completions",
                headers=headers,
                json=payload
            ) as resp:
                if resp.status == 429:
                    raise Exception("429 rate limited")
                if resp.status != 200:
                    text = await resp.text()
                    raise Exception(f"HTTP {resp.status}: {text}")
                data = await resp.json()
                return data["choices"][0]["message"]["content"]

        elif key.provider == "ollama":
            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": prompt})
            payload = {"model": key.model_name, "messages": messages, "stream": False}
            session = await self._get_session()
            async with session.post(
                f"{self.ollama_url}/api/chat",
                json=payload
            ) as resp:
                data = await resp.json()
                return data["message"]["content"]

        raise ValueError(f"Unknown provider: {key.provider}")

    def status(self) -> dict:
        """Return current quota status."""
        result = {"providers": [], "total_calls_today": 0}
        for key in self.keys:
            budget_left = max(0, key.rpd_limit - key.rpd_reserve - key.rpd_count)
            result["providers"].append({
                "provider": key.provider,
                "key_index": key.key_index,
                "model": key.model_name,
                "rpd_used": key.rpd_count,
                "rpd_limit": key.rpd_limit,
                "rpd_remaining": budget_left,
                "available": self._is_key_available(key),
                "configured": key.api_key != "" or key.provider == "ollama"
            })
            result["total_calls_today"] += key.rpd_count
        return result