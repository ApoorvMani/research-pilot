"""
Formatter for Paper Critic reports.
"""
from .models import CriticReport


def format_critic_report_markdown(report: CriticReport) -> str:
    """Format a CriticReport as a readable Markdown document."""
    lines = []

    novelty_display = f"{report.novelty_score * 10:.1f}"
    red_flags_count = len(report.red_flags)

    lines.append(f"# Paper Critic Report: {report.paper_title}")
    lines.append(f"- Novelty Score: {novelty_display}/10")
    if red_flags_count > 0:
        lines.append(f"- Red flags: {red_flags_count} ({report.max_red_flag_severity}/5 max severity)")
    lines.append(
        f"- Model calls used: {report.calls_used} | Cache hits: {report.cache_hits}"
    )
    lines.append(f"- Overall: {report.overall_assessment}")
    lines.append("")

    if report.improvement_priority:
        lines.append("## Top Priority Improvements (Severity >= 4)")
        for i, item in enumerate(report.improvement_priority, 1):
            lines.append(f"{i}. {item}")
        lines.append("")

    # Limitations - sorted by severity (descending)
    sorted_limitations = sorted(
        report.limitations, key=lambda x: x.severity, reverse=True
    )

    if sorted_limitations:
        lines.append("## Hidden Limitations")
        lines.append(
            "| # | Severity | Category | Title | Description | Evidence | Suggested Fix |"
        )
        lines.append(
            "|---|----------|----------|-------|-------------|----------|---------------|"
        )
        for i, lim in enumerate(sorted_limitations, 1):
            severity_str = f"{lim.severity}/5"
            emoji = "🔴" if lim.severity >= 4 else "🟡" if lim.severity >= 2 else "🟢"
            lines.append(
                f"| {i} | {emoji} {severity_str} | {lim.category} | {lim.title} | {lim.description[:100]}... | {lim.evidence[:50]}... | {lim.suggested_fix} |"
            )
        lines.append("")

    # Future Work
    if report.future_work:
        lines.append("## Future Work Opportunities")
        for fw in report.future_work:
            lines.append(f"### {fw.idea}")
            lines.append(f"**Type:** {fw.type} | **Impact:** {fw.expected_impact}/5 | **Difficulty:** {fw.difficulty}/5")
            lines.append(f"**Rationale:** {fw.rationale}")
            lines.append("")

    # Comparisons
    if report.similar_papers:
        lines.append("## Comparative Analysis")
        lines.append(
            "| Paper | This Paper Better | This Paper Worse | Missing Ideas | Novelty |"
        )
        lines.append(
            "|-------|-------------------|------------------|----------------|---------|"
        )
        for comp in report.similar_papers:
            lines.append(
                f"| {comp.paper_name} | {comp.what_this_paper_does_better[:60]} | {comp.what_it_does_worse[:60]} | {comp.missing_ideas_from_other[:60]} | {comp.relative_novelty}/5 |"
            )
        lines.append("")

    # Claims vs Evidence - sorted: unsupported, partial, supported
    if report.claims_vs_evidence:
        verdict_order = {"unsupported": 0, "partial": 1, "supported": 2}
        sorted_claims = sorted(
            report.claims_vs_evidence,
            key=lambda x: verdict_order.get(x.verdict, 3)
        )
        
        lines.append("## Claims vs Evidence")
        lines.append("| Claim | Evidence | Confidence | Verdict |")
        lines.append("|-------|----------|------------|---------|")
        for claim in sorted_claims:
            verdict_emoji = "✅" if claim.verdict == "supported" else "⚠️" if claim.verdict == "partial" else "❌"
            conf_pct = int(claim.confidence * 100)
            lines.append(
                f"| {claim.claim[:80]} | {claim.evidence[:60]} | {conf_pct}% | {verdict_emoji} {claim.verdict} |"
            )
        lines.append("")

    # Red Flags - sorted by severity descending
    if report.red_flags:
        sorted_flags = sorted(report.red_flags, key=lambda x: x.severity, reverse=True)
        
        lines.append("## Red Flags")
        lines.append("| Severity | Type | Description | Location |")
        lines.append("|----------|------|-------------|----------|")
        for flag in sorted_flags:
            dots = "●" * flag.severity + "○" * (5 - flag.severity)
            type_formatted = flag.flag_type.replace("_", " ").title()
            lines.append(
                f"| {dots} | {type_formatted} | {flag.description[:80]} | {flag.location} |"
            )
        lines.append(f"Average severity: {report.avg_red_flag_severity}/5 | Worst: {report.max_red_flag_severity}/5")
        lines.append("")

    # Multi-Agent Review
    if report.multi_agent_review:
        mar = report.multi_agent_review
        lines.append("## Multi-Agent Review")
        lines.append("")
        lines.append("### 🔴 Harsh Critic (Reviewer 2)")
        lines.append(f"> {mar.harsh_critic}")
        lines.append("")
        lines.append("### 🟢 Optimistic Reviewer")
        lines.append(f"> {mar.optimistic_reviewer}")
        lines.append("")
        lines.append("### 🏭 Industry Reviewer")
        lines.append(f"> {mar.industry_reviewer}")
        lines.append("")

    # Novelty Radar
    if report.novelty_radar:
        nr = report.novelty_radar
        
        lines.append("## Novelty Radar")
        lines.append("| Dimension | Score | Bar |")
        lines.append("|-----------|-------|-----|")
        
        for label, score in [
            ("Keyword Overlap", nr.keyword_overlap_score),
            ("Method Similarity", nr.method_similarity_score),
            ("Dataset Overlap", nr.dataset_overlap_score),
            ("Uniqueness", nr.uniqueness_score),
        ]:
            bar_len = int(score * 10)
            bar = "█" * bar_len + "░" * (10 - bar_len)
            lines.append(f"| {label} | {score:.3f} | {bar} |")
        
        lines.append("")
        
        shared = ", ".join(nr.breakdown.get("shared_keywords", [])[:15])
        unique = ", ".join(nr.breakdown.get("unique_keywords", [])[:15])
        lines.append(f"**Shared concepts with similar papers:** {shared}")
        lines.append(f"**Unique to this paper:** {unique}")
        lines.append("")

    # Gap cells (for compatibility)
    if report.gap_cells_opened:
        lines.append("## Research Gaps")
        lines.append("| Opportunity | Difficulty | Impact |")
        lines.append("|-------------|------------|---------|")
        for gap in report.gap_cells_opened:
            lines.append(
                f"| {gap.get('opportunity', '')} | {gap.get('difficulty', '')}/5 | {gap.get('impact', '')}/5 |"
            )
        lines.append("")

    return "\n".join(lines)