"""
Citation snowballing — local execution, no Claude needed.

WHY LOCAL SNOWBALLING:
Snowballing is a mechanical process: fetch references, fetch citations,
deduplicate, recurse. It requires no judgment — that's Claude's job in
the SNOWBALL_ANALYSIS_PROMPT step. Running it locally is fast, cheap,
and repeatable. The API calls hit Semantic Scholar directly.

WHY DEPTH-2:
Depth-1 finds immediate neighbours. Depth-2 catches the "grandparent"
papers that seminal works cite — the true foundational literature.
Depth-3+ produces diminishing returns and too many irrelevant papers.

SNOWBALL STATS:
The audit trail (seeds processed, backward/forward candidates, new finds)
goes into the Gap Confirmation prompt as evidence of search thoroughness.
"""

import asyncio
from dataclasses import dataclass, field

from ...models.paper import Paper
from ...processing.dedup import deduplicate


@dataclass
class SnowballResult:
    """
    One paper discovered through citation snowballing.

    WHY TRACK PROVENANCE:
    The `found_via` and `depth` fields are the audit trail that proves
    to reviewers the literature search was exhaustive. "Found via backward
    snowball from Du et al. (depth 1)" is a defensible claim of thoroughness.
    """
    paper: Paper
    found_via: str        # e.g. "backward from smith2024key"
    depth: int            # 1 = direct reference/citation, 2 = second hop
    relevance_score: float = 0.0   # filled by Claude in SNOWBALL_ANALYSIS_PROMPT


async def snowball(
    seed_papers: list[Paper],
    s2_adapter,
    max_depth: int = 2,
    max_per_seed: int = 50,
) -> list[SnowballResult]:
    """
    Run bidirectional citation snowballing from seed papers.

    WHY BIDIRECTIONAL:
    - Backward (references): finds the foundational work that seeds cite.
      Papers that predate modern terminology are only findable this way.
    - Forward (citations): finds the cutting-edge work that builds on seeds.
      Recent competitors are more likely here than in keyword search.

    Args:
        seed_papers: Papers already known to be relevant (from Idea Scout).
        s2_adapter: SemanticScholarAdapter instance for API calls.
        max_depth: Maximum recursion depth (1 or 2; default 2).
        max_per_seed: Stop after this many candidates per seed paper.

    Returns:
        List of SnowballResult objects, deduplicated, excluding seed papers.
    """
    seed_ids = {p.unique_id() for p in seed_papers}
    all_results: list[SnowballResult] = []

    for seed in seed_papers:
        seed_key = seed.bibtex_key or seed.unique_id()

        # Backward snowball: what does this seed cite?
        backward = await _snowball_direction(
            seed=seed,
            seed_key=seed_key,
            direction="backward",
            s2_adapter=s2_adapter,
            max_depth=max_depth,
            max_per_seed=max_per_seed,
            known_ids=seed_ids,
        )
        all_results.extend(backward)

        # Forward snowball: who cites this seed?
        forward = await _snowball_direction(
            seed=seed,
            seed_key=seed_key,
            direction="forward",
            s2_adapter=s2_adapter,
            max_depth=max_depth,
            max_per_seed=max_per_seed,
            known_ids=seed_ids,
        )
        all_results.extend(forward)

    # Deduplicate: same paper can appear via multiple snowball paths
    unique_results = _dedup_snowball_results(all_results)

    return unique_results


async def _snowball_direction(
    seed: Paper,
    seed_key: str,
    direction: str,
    s2_adapter,
    max_depth: int,
    max_per_seed: int,
    known_ids: set[str],
) -> list[SnowballResult]:
    """
    Snowball in one direction (backward or forward) from a seed paper.

    WHY SEPARATE DIRECTION FUNCTION:
    Backward and forward snowballing have the same structure but call
    different S2 API endpoints. Separating them keeps the logic clean
    and makes it easy to disable one direction if needed.
    """
    if not seed.semantic_scholar_id:
        return []

    results: list[SnowballResult] = []
    count = 0

    # Depth 1: direct references or citations of the seed
    depth1_papers = await _fetch_direction(seed.semantic_scholar_id, direction, s2_adapter)

    for paper in depth1_papers[:max_per_seed]:
        if paper.unique_id() in known_ids:
            continue
        found_via = f"{direction} from {seed_key}"
        results.append(SnowballResult(paper=paper, found_via=found_via, depth=1))
        known_ids.add(paper.unique_id())
        count += 1

    # Depth 2: references/citations of depth-1 papers
    if max_depth >= 2:
        depth1_with_s2 = [r for r in results if r.paper.semantic_scholar_id]
        # Limit depth-2 traversal to avoid combinatorial explosion
        depth1_sample = depth1_with_s2[:10]

        depth2_tasks = [
            _fetch_direction(r.paper.semantic_scholar_id, direction, s2_adapter)
            for r in depth1_sample
        ]
        depth2_batches = await asyncio.gather(*depth2_tasks, return_exceptions=True)

        for batch_result, depth1_result in zip(depth2_batches, depth1_sample):
            if isinstance(batch_result, Exception):
                continue
            parent_key = depth1_result.paper.bibtex_key or depth1_result.paper.unique_id()
            for paper in batch_result[:5]:  # max 5 per depth-2 seed
                if paper.unique_id() in known_ids:
                    continue
                if count >= max_per_seed:
                    break
                found_via = f"{direction} from {seed_key} → {parent_key}"
                results.append(SnowballResult(paper=paper, found_via=found_via, depth=2))
                known_ids.add(paper.unique_id())
                count += 1

    return results


async def _fetch_direction(paper_id: str, direction: str, s2_adapter) -> list[Paper]:
    """
    Call the appropriate S2 API endpoint for the given direction.

    WHY SEPARATE HELPER:
    Isolating the API call makes it easy to mock in tests and
    to swap the adapter without changing snowball logic.
    """
    try:
        if direction == "backward":
            return await s2_adapter.get_references(paper_id)
        else:
            return await s2_adapter.get_citations(paper_id)
    except Exception:
        return []


def _dedup_snowball_results(results: list[SnowballResult]) -> list[SnowballResult]:
    """
    Deduplicate snowball results, keeping the first occurrence (shallowest depth).

    WHY KEEP SHALLOWEST:
    If a paper appears at both depth 1 and depth 2, the depth-1 path
    is the more direct connection — it's more informative for the audit trail.
    """
    seen_ids: set[str] = set()
    unique: list[SnowballResult] = []

    for result in sorted(results, key=lambda r: r.depth):
        uid = result.paper.unique_id()
        if uid not in seen_ids:
            seen_ids.add(uid)
            unique.append(result)

    return unique


def snowball_stats(
    seed_count: int,
    backward_results: list[SnowballResult],
    forward_results: list[SnowballResult],
    keyword_paper_ids: set[str],
) -> dict:
    """
    Compute snowball statistics for the audit trail.

    WHY TRACK NEW FINDS SEPARATELY:
    Papers found by snowballing but NOT by keyword search are the metric
    that demonstrates snowballing's value. If snowballing finds 0 new papers,
    the keyword search was already exhaustive. If it finds 20+, snowballing
    was crucial.
    """
    all_snowball_ids = {r.paper.unique_id() for r in backward_results + forward_results}
    new_finds = all_snowball_ids - keyword_paper_ids

    return {
        "seeds_processed": seed_count,
        "backward_candidates": len(backward_results),
        "forward_candidates": len(forward_results),
        "total_candidates": len(all_snowball_ids),
        "new_papers_not_in_keyword_search": len(new_finds),
    }
