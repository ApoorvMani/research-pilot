"""Tests for scout prompt quality — ensures prompts enforce specificity and JSON-only output."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'research-pilot-gui', 'backend'))


def test_query_expansion_prompt_requires_exactly_12():
    from api.ws import QUERY_EXPANSION_PROMPT
    assert "12" in QUERY_EXPANSION_PROMPT, "Must instruct exactly 12 queries"


def test_query_expansion_has_typed_query_structure():
    from api.ws import QUERY_EXPANSION_PROMPT
    # Must mention intersections (where novelty lives)
    text = QUERY_EXPANSION_PROMPT.lower()
    assert "intersection" in text or "pair" in text, "Must mention intersections between topics"


def test_query_expansion_targets_2024_2025():
    from api.ws import QUERY_EXPANSION_PROMPT
    assert "2024" in QUERY_EXPANSION_PROMPT or "2025" in QUERY_EXPANSION_PROMPT


def test_taxonomy_prompt_shows_bad_examples():
    from api.ws import TAXONOMY_PROMPT
    # Must name ML/DL as BAD examples
    assert "Machine Learning" in TAXONOMY_PROMPT or "Deep Learning" in TAXONOMY_PROMPT
    assert "Bad:" in TAXONOMY_PROMPT or "bad:" in TAXONOMY_PROMPT.lower()


def test_taxonomy_prompt_requires_6_to_8_categories():
    from api.ws import TAXONOMY_PROMPT
    assert "6" in TAXONOMY_PROMPT and "8" in TAXONOMY_PROMPT


def test_taxonomy_prompt_uses_paper_context():
    from api.ws import TAXONOMY_PROMPT
    # Taxonomy must be built FROM actual paper titles/abstracts (not thin air)
    assert "{papers_text}" in TAXONOMY_PROMPT


def test_idea_prompt_requires_research_questions():
    from api.ws import IDEA_PROMPT
    assert "research_questions" in IDEA_PROMPT


def test_idea_prompt_requires_method_sketch():
    from api.ws import IDEA_PROMPT
    assert "method_sketch" in IDEA_PROMPT


def test_idea_prompt_requires_score_reasoning():
    from api.ws import IDEA_PROMPT
    assert "reasoning" in IDEA_PROMPT


def test_idea_prompt_requires_main_risk():
    from api.ws import IDEA_PROMPT
    assert "main_risk" in IDEA_PROMPT


def test_idea_prompt_requires_first_experiment():
    from api.ws import IDEA_PROMPT
    assert "first_experiment" in IDEA_PROMPT


def test_idea_prompt_requires_adjacent_papers_injection():
    from api.ws import IDEA_PROMPT
    assert "{adjacent_papers}" in IDEA_PROMPT


def test_all_prompts_end_with_json_only():
    from api.ws import QUERY_EXPANSION_PROMPT, TAXONOMY_PROMPT, BATCH_CLASSIFY_PROMPT, IDEA_PROMPT
    for name, prompt in [
        ("QUERY_EXPANSION", QUERY_EXPANSION_PROMPT),
        ("TAXONOMY", TAXONOMY_PROMPT),
        ("BATCH_CLASSIFY", BATCH_CLASSIFY_PROMPT),
        ("IDEA", IDEA_PROMPT),
    ]:
        assert "JSON" in prompt and "ONLY" in prompt, f"{name} must end with JSON-only instruction"
