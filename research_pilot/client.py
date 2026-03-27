"""
Singleton client module for ResearchPilot.
Every agent imports from here — never initialises its own API connection.
"""
import os
import logging
from pathlib import Path
from rate_limited_client import RateLimitedClient
from research_pilot.cache import get_cache

logger = logging.getLogger(__name__)

_client: RateLimitedClient | None = None


def _validate_key(key: str, provider: str) -> bool:
    """Validate API key format and log warnings for invalid keys."""
    if not key:
        return False
    if provider == "gemini" and not key.startswith("AI"):
        logger.warning(f"Gemini key doesn't start with 'AI' - may be invalid: {key[:10]}...")
    if len(key) < 20 and provider != "gemini":
        logger.warning(f"Key for {provider} seems too short (len={len(key)})")
    return True


def get_client() -> RateLimitedClient:
    global _client
    if _client is None:
        gemini_keys = []
        legacy = os.environ.get("GEMINI_API_KEY", "").strip()
        if legacy and _validate_key(legacy, "gemini"):
            gemini_keys.append(legacy)
        for i in range(1, 5):
            k = os.environ.get(f"GEMINI_API_KEY_{i}", "").strip()
            if k and k not in gemini_keys and _validate_key(k, "gemini"):
                gemini_keys.append(k)

        cerebras = os.environ.get("CEREBRAS_API_KEY", "").strip()
        sambanova = os.environ.get("SAMBANOVA_API_KEY", "").strip()
        groq = os.environ.get("GROQ_API_KEY", "").strip()
        mistral = os.environ.get("MISTRAL_API_KEY", "").strip()

        if cerebras and not _validate_key(cerebras, "cerebras"):
            cerebras = ""
        if sambanova and not _validate_key(sambanova, "sambanova"):
            sambanova = ""
        if groq and not _validate_key(groq, "groq"):
            groq = ""
        if mistral and not _validate_key(mistral, "mistral"):
            mistral = ""

        _client = RateLimitedClient(
            gemini_keys=gemini_keys,
            cerebras_key=cerebras,
            sambanova_key=sambanova,
            groq_key=groq,
            mistral_key=mistral,
            ollama_base_url=os.environ.get("OLLAMA_URL", "http://localhost:11434"),
            ollama_model=os.environ.get("OLLAMA_MODEL", "gemma2:latest"),
        )
    return _client


def init_client() -> None:
    """Call this at app startup."""
    get_client()


async def cached_call(prompt: str, system: str = "",
                      max_tokens: int = 2000, task_type: str = "general",
                      agent: str = "general") -> tuple[str, str]:
    """
    Call the model with caching - never pays API tokens for the same prompt twice.
    Returns (response, model_info) tuple.
    """
    cache = get_cache()
    cached = cache.get(system, prompt)
    if cached is not None:
        return cached, "cache"

    response, model_info = await get_client().call(
        prompt, system=system, max_tokens=max_tokens, task_type=task_type
    )
    cache.set(system, prompt, response, model=model_info, task_type=task_type)
    return response, model_info