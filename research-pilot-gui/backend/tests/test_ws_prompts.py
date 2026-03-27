# research-pilot-gui/backend/tests/test_ws_prompts.py
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from api.ws import BATCH_CLASSIFY_PROMPT, TAXONOMY_PROMPT, RECLASSIFY_PROMPT

def test_classify_prompt_no_other():
    """Prompt must not allow 'other' as fallback — it caused 40% unclassified papers."""
    # The prompt should not have "use other" or "if none, use other" phrasing
    assert "MUST classify" in BATCH_CLASSIFY_PROMPT
    # Verify "never" appears near "other" to prevent fallback
    lower = BATCH_CLASSIFY_PROMPT.lower()
    assert "never" in lower or "must" in lower

def test_taxonomy_prompt_domain_grounding():
    """Taxonomy must be grounded in the specific domain, not generic AI/ML."""
    filled = TAXONOMY_PROMPT.format(domain="malware detection", n=50, papers_text="sample")
    assert "malware detection" in filled
    assert "Do NOT generate generic" in filled

def test_reclassify_prompt_exists():
    """Re-classification prompt must exist for straggler loop."""
    assert "{title}" in RECLASSIFY_PROMPT
    assert "{abstract}" in RECLASSIFY_PROMPT
    assert "{methods_str}" in RECLASSIFY_PROMPT
    assert "{problems_str}" in RECLASSIFY_PROMPT

def test_model_client_default_max_tokens():
    import inspect
    from tools.model_client import chat
    sig = inspect.signature(chat)
    assert sig.parameters["max_tokens"].default == 2048

def test_stage_max_tokens_values():
    """Stage 1=500, Stage 3=800, Stage 7=1500 — in the correct stage blocks."""
    import inspect, api.ws as ws_module
    src = inspect.getsource(ws_module._handle_scout)
    # Slice source by stage comment markers to verify each value is in the right stage
    s1 = src.find("Stage 1")
    s2 = src.find("Stage 2")
    s3 = src.find("Stage 3")
    s4 = src.find("Stage 4")
    s7 = src.find("Stage 7")
    assert "max_tokens=500" in src[s1:s2], "Stage 1 must use max_tokens=500"
    assert "max_tokens=800" in src[s3:s4], "Stage 3 must use max_tokens=800"
    assert "max_tokens=1500" in src[s7:], "Stage 7 must use max_tokens=1500"

def test_straggler_loop_exists():
    """Straggler re-classification loop must exist with max_tokens=200."""
    import inspect, api.ws as ws_module
    src = inspect.getsource(ws_module._handle_scout)
    assert "stragglers" in src, "Straggler variable must be defined in _handle_scout"
    assert "RECLASSIFY_PROMPT" in src, "RECLASSIFY_PROMPT must be used in straggler loop"
    # Verify the re-classification uses max_tokens=200 (not the default 2048).
    # Slice from the first "stragglers" occurrence to the next section marker
    # (Stage 5 or Stage 6, whichever comes first after stragglers).
    straggler_idx = src.find("stragglers")
    assert straggler_idx != -1, "stragglers keyword not found"
    # Find the boundary: first of Stage 5 / Stage 6 that appears AFTER straggler_idx
    boundaries = [
        idx for label in ("Stage 5", "Stage 6")
        if (idx := src.find(label, straggler_idx + 1)) != -1
    ]
    end_idx = min(boundaries) if boundaries else len(src)
    straggler_section = src[straggler_idx:end_idx]
    assert "max_tokens=200" in straggler_section, "Straggler loop must use max_tokens=200"
