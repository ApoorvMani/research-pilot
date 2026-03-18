"""
model_client.py - unified LLM cascade for ResearchPilot GUI

Tries backends in order: Gemini → Groq → Ollama.
Returns (response_text, "backend/model") so callers know which model answered.
"""

import aiohttp
from google import genai
from config import GEMINI_API_KEY, GROQ_API_KEY, OLLAMA_HOST

# Cascade definition: primary → fallback 1 → fallback 2
BACKENDS = [
    ("gemini", "gemini-2.0-flash"),
    ("groq", "llama-3.3-70b-versatile"),
    ("ollama", "qwen2.5:14b"),
]


async def chat(agent: str, prompt: str, system: str = "", max_tokens: int = 2048) -> tuple[str, str]:
    """
    Try each backend in cascade order until one succeeds.

    Args:
        agent: Agent identifier (for future routing/logging, unused in Phase 1)
        prompt: User prompt/query
        system: System instruction/context (optional)
        max_tokens: Maximum output tokens — caps LLM response length to prevent rambling
                    on structured JSON calls. Default 2048.

    Returns:
        Tuple of (response_text, "backend/model") indicating which backend answered

    Raises:
        RuntimeError: If all backends fail
    """
    errors = []
    for backend, model in BACKENDS:
        try:
            if backend == "gemini":
                response = await _gemini(model, prompt, system, max_tokens)
                return response, f"gemini/{model}"
            elif backend == "groq":
                response = await _groq(model, prompt, system, max_tokens)
                return response, f"groq/{model}"
            elif backend == "ollama":
                response = await _ollama(model, prompt, system, max_tokens)
                return response, f"ollama/{model}"
        except Exception as e:
            errors.append(f"{backend}/{model}: {str(e)}")
            continue

    raise RuntimeError(f"All backends failed: {'; '.join(errors)}")


async def _gemini(model: str, prompt: str, system: str = "", max_tokens: int = 4096) -> str:
    """
    Query Gemini API for a response.

    Args:
        model: Gemini model identifier
        prompt: User prompt
        system: System instruction (optional)
        max_tokens: Maximum output tokens

    Returns:
        Response text from Gemini

    Raises:
        ValueError: If GEMINI_API_KEY is not set
    """
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY not set")

    client = genai.Client(api_key=GEMINI_API_KEY)
    config = {"max_output_tokens": max_tokens}
    if system:
        config["system_instruction"] = system
    response = await client.aio.models.generate_content(
        model=model,
        contents=prompt,
        config=config,
    )
    return response.text


async def _groq(model: str, prompt: str, system: str = "", max_tokens: int = 4096) -> str:
    """
    Query Groq API (OpenAI-compatible) for a response.

    Args:
        model: Groq model identifier
        prompt: User prompt
        system: System instruction (optional)
        max_tokens: Maximum output tokens

    Returns:
        Response text from Groq

    Raises:
        ValueError: If GROQ_API_KEY is not set
    """
    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY not set")

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }

    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "messages": messages,
        "model": model,
        "temperature": 0.3,
        "max_tokens": max_tokens,
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(
            "https://api.groq.com/openai/v1/chat/completions",
            json=payload,
            headers=headers,
        ) as resp:
            if resp.status != 200:
                text = await resp.text()
                raise RuntimeError(f"Groq API returned {resp.status}: {text}")
            data = await resp.json()
            return data["choices"][0]["message"]["content"]


async def _ollama(model: str, prompt: str, system: str = "", max_tokens: int = 4096) -> str:
    """
    Query Ollama API (local) for a response.

    Args:
        model: Ollama model identifier
        prompt: User prompt
        system: System instruction (optional)
        max_tokens: Maximum output tokens (passed as num_predict)

    Returns:
        Response text from Ollama

    Raises:
        RuntimeError: If Ollama is unreachable or returns an error
    """
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"num_predict": max_tokens},
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(
            f"{OLLAMA_HOST}/api/chat",
            json=payload,
        ) as resp:
            if resp.status != 200:
                text = await resp.text()
                raise RuntimeError(f"Ollama API returned {resp.status}: {text}")
            data = await resp.json()
            return data["message"]["content"]
