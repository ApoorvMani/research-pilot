import sys
import os
# Add backend dir (for tools.*) and project root (for research_pilot.*)
_backend = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_root = os.path.dirname(os.path.dirname(_backend))
for _p in [_backend, _root]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pytest
from datetime import datetime
from research_pilot.models.paper import Domain


def make_paper(arxiv_id="2301.12345", s2_id="abc123"):
    from research_pilot.models.paper import Paper
    return Paper(
        title="Test Paper", authors=["A"], year=2024, abstract="Test",
        arxiv_id=arxiv_id, semantic_scholar_id=s2_id,
        methods=[], problems=[], datasets=[], domain=Domain.OTHER,
        keywords=[], citation_count=0, influential_citation_count=0,
        citation_velocity=0.0, sources={}, bibtex_key="test2024",
        bibtex_entry="", summary="", relevance_score=0.0,
        classification_source="", classification_confidence=0.0,
        discovered_at=datetime.now(),
    )


def test_paper_dict_has_arxiv_url():
    from api.ws import _paper_dict
    paper = make_paper(arxiv_id="2301.12345")
    d = _paper_dict(paper)
    assert d["arxiv_url"] == "https://arxiv.org/abs/2301.12345"


def test_paper_dict_has_s2_url():
    from api.ws import _paper_dict
    paper = make_paper(s2_id="abc123def456")
    d = _paper_dict(paper)
    assert d["s2_url"] == "https://www.semanticscholar.org/paper/abc123def456"


def test_paper_dict_no_url_when_no_ids():
    from api.ws import _paper_dict
    paper = make_paper(arxiv_id=None, s2_id=None)
    d = _paper_dict(paper)
    assert d["arxiv_url"] is None
    assert d["s2_url"] is None


def test_query_validate_prompt_exists():
    from api.ws import QUERY_VALIDATE_PROMPT
    assert "{domain}" in QUERY_VALIDATE_PROMPT
    assert "valid" in QUERY_VALIDATE_PROMPT.lower()


def test_paper_found_type_used_in_scout():
    """Scout Stage 2 must emit paper_found and other new message types."""
    import inspect, api.ws as ws_module
    src = inspect.getsource(ws_module._handle_scout)
    assert '"paper_found"' in src
    assert '"matrix_init"' in src
    assert '"matrix_update"' in src
    assert '"classified"' in src
    assert '"pipeline_counter"' in src
    assert '"log"' in src


def test_raw_counter_pattern():
    """raw_counter list pattern must be present for correct raw count tracking."""
    import inspect, api.ws as ws_module
    src = inspect.getsource(ws_module._handle_scout)
    assert "raw_counter" in src
    assert "raw_counter[0] += 1" in src
