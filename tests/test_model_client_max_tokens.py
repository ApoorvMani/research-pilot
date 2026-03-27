import pytest
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'research-pilot-gui', 'backend'))

from unittest.mock import AsyncMock, patch, MagicMock


@pytest.mark.asyncio
async def test_chat_passes_max_tokens_to_groq():
    """chat() must forward max_tokens to Groq payload."""
    mock_resp = MagicMock()
    mock_resp.status = 200
    mock_resp.json = AsyncMock(return_value={
        "choices": [{"message": {"content": '["q1"]'}}]
    })
    ctx = MagicMock()
    ctx.__aenter__ = AsyncMock(return_value=mock_resp)
    ctx.__aexit__ = AsyncMock(return_value=False)

    with patch("tools.model_client.BACKENDS", [("groq", "llama-3.3-70b-versatile")]), \
         patch("tools.model_client.GROQ_API_KEY", "test-key"), \
         patch("aiohttp.ClientSession.post", return_value=ctx) as mock_post:
        import importlib
        import tools.model_client
        importlib.reload(tools.model_client)
        from tools.model_client import chat
        await chat("scout", "test prompt", max_tokens=500)
        call_kwargs = mock_post.call_args
        payload = call_kwargs[1]["json"]
        assert payload["max_tokens"] == 500


@pytest.mark.asyncio
async def test_chat_default_max_tokens_is_4096():
    """Default max_tokens must be 4096."""
    mock_resp = MagicMock()
    mock_resp.status = 200
    mock_resp.json = AsyncMock(return_value={
        "choices": [{"message": {"content": "hello"}}]
    })
    ctx = MagicMock()
    ctx.__aenter__ = AsyncMock(return_value=mock_resp)
    ctx.__aexit__ = AsyncMock(return_value=False)

    with patch("tools.model_client.BACKENDS", [("groq", "llama-3.3-70b-versatile")]), \
         patch("tools.model_client.GROQ_API_KEY", "test-key"), \
         patch("aiohttp.ClientSession.post", return_value=ctx) as mock_post:
        import importlib
        import tools.model_client
        importlib.reload(tools.model_client)
        from tools.model_client import chat
        await chat("scout", "test prompt")
        payload = mock_post.call_args[1]["json"]
        assert payload["max_tokens"] == 4096
