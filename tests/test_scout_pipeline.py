"""Integration tests for the _handle_scout pipeline stages."""
import asyncio
import json
import sys
import os
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'research-pilot-gui', 'backend'))

from unittest.mock import AsyncMock, MagicMock, patch


def make_ws():
    ws = MagicMock()
    ws.send_json = AsyncMock()
    return ws


def make_mock_paper(uid="p1", title="Test Paper", method="federated detection", problem="iot evasion", year=2024):
    p = MagicMock()
    p.unique_id.return_value = uid
    p.title = title
    p.abstract = "Test abstract about " + title
    p.year = year
    p.authors = []
    p.citation_count = 5
    p.methods = [method]
    p.problems = [problem]
    return p


@pytest.mark.asyncio
async def test_scout_streams_stage_messages():
    """_handle_scout must stream stage progress messages with {type:'stage'}."""
    ws = make_ws()
    paper = make_mock_paper()

    # Minimal chat mock: returns valid JSON for each call
    async def mock_chat(agent, prompt, system="", max_tokens=4096):
        if "12" in prompt:
            return (json.dumps([f"query {i}" for i in range(12)]), "mock")
        if "papers_text" in prompt or "taxonomy" in system.lower():
            return ('{"methods": ["federated detection"], "problems": ["iot evasion"]}', "mock")
        if "first_experiment" in prompt:
            return ('{"title":"T","research_questions":["RQ1","RQ2","RQ3"],"method_sketch":"m","novelty_argument":"n","feasibility":{"score":70,"reasoning":"r"},"novelty":{"score":80,"reasoning":"r"},"impact":{"score":60,"reasoning":"r"},"nearest_papers":["P1"],"main_risk":"risk","first_experiment":"exp"}', "mock")
        return ('[{"id": 0, "method": "federated detection", "problem": "iot evasion"}]', "mock")

    with patch("api.ws.chat", side_effect=mock_chat), \
         patch("api.ws.SemanticScholarAdapter") as MockS2, \
         patch("api.ws.ArxivAdapter") as MockArxiv, \
         patch("api.ws.save_result", return_value="/tmp/test.json"), \
         patch("api.ws.append_event"), \
         patch("api.ws._paper_dict", return_value={"title": "Test Paper", "id": "p1"}):
        MockS2.return_value.search = AsyncMock(return_value=[paper])
        MockArxiv.return_value.search = AsyncMock(return_value=[])
        from api.ws import _handle_scout
        await _handle_scout(ws, "network intrusion detection", ["federated", "explainability"])

    sent_types = [c.args[0]["type"] for c in ws.send_json.call_args_list]
    assert "stage" in sent_types, f"No 'stage' messages found. Types sent: {set(sent_types)}"


@pytest.mark.asyncio
async def test_scout_searches_all_12_queries():
    """Stage 2 must issue search calls for ALL 12 queries (24 calls: 12 × 2 sources)."""
    ws = make_ws()
    search_calls = []

    async def mock_chat(agent, prompt, system="", max_tokens=4096):
        if "12" in prompt:
            return (json.dumps([f"query {i}" for i in range(12)]), "mock")
        if "papers_text" in prompt or "taxonomy" in system.lower():
            return ('{"methods": ["ml method"], "problems": ["detection problem"]}', "mock")
        if "first_experiment" in prompt:
            return ('{"title":"T","research_questions":["RQ1"],"method_sketch":"m","novelty_argument":"n","feasibility":{"score":70,"reasoning":"r"},"novelty":{"score":80,"reasoning":"r"},"impact":{"score":60,"reasoning":"r"},"nearest_papers":["P1"],"main_risk":"risk","first_experiment":"exp"}', "mock")
        return ('[]', "mock")

    with patch("api.ws.chat", side_effect=mock_chat), \
         patch("api.ws.SemanticScholarAdapter") as MockS2, \
         patch("api.ws.ArxivAdapter") as MockArxiv, \
         patch("api.ws.save_result", return_value="/tmp/test.json"), \
         patch("api.ws.append_event"):
        MockS2.return_value.search = AsyncMock(
            side_effect=lambda q, **kw: search_calls.append(("s2", q)) or []
        )
        MockArxiv.return_value.search = AsyncMock(
            side_effect=lambda q, **kw: search_calls.append(("arxiv", q)) or []
        )
        from api.ws import _handle_scout
        await _handle_scout(ws, "cyber security", [])

    # All 12 queries × 2 sources = 24 search calls
    assert len(search_calls) == 24, f"Expected 24 search calls, got {len(search_calls)}"
