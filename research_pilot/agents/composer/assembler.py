"""
LaTeX assembler for the Paper Composer agent (Agent 7).

WHY A SEPARATE ASSEMBLER:
The orchestrator handles the prompt loop (collecting sections from Claude).
The assembler is a pure function that takes a complete PaperManuscript and
produces a buildable LaTeX project on disk. Separating these concerns makes
each independently testable and lets us re-assemble without re-running prompts.

WHY COPY FIGURES AND TABLES:
The LaTeX project must be self-contained for submission. Figures and tables
from the Analyst output live in a different directory; the assembler copies
them into the paper's figures/ subfolder so \includegraphics paths work.
"""

import shutil
from pathlib import Path

from .models import PaperManuscript
from .templates import COMPILE_SCRIPT, GITIGNORE_TEMPLATE, render_paper_main


def assemble_paper(
    manuscript: PaperManuscript,
    output_dir: Path,
    bib_source: Path | None = None,
    figures_source_dir: Path | None = None,
    tables_source_dir: Path | None = None,
) -> Path:
    """
    Write a complete, compilable LaTeX project from a PaperManuscript.

    Creates the following structure under output_dir:
        main.tex           — full IEEE paper
        references.bib     — bibliography (copied from bib_source if provided)
        figures/           — PDF figures (copied from figures_source_dir)
        tables/            — .tex table snippets (copied from tables_source_dir)
        compile.sh         — helper compilation script
        .gitignore         — LaTeX artefact ignore rules

    Args:
        manuscript: The PaperManuscript with all sections filled in.
        output_dir: Directory to write the paper project into.
        bib_source: Path to a .bib file; copied to output_dir/references.bib.
        figures_source_dir: Directory containing .pdf figures from the Analyst.
        tables_source_dir: Directory containing .tex tables from the Analyst.

    Returns:
        Path to the output_dir (ready for pdflatex).
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    figs_dir = output_dir / "figures"
    figs_dir.mkdir(exist_ok=True)
    tables_dir = output_dir / "tables"
    tables_dir.mkdir(exist_ok=True)

    # Copy bibliography
    bib_name = "references"
    if bib_source and bib_source.exists():
        shutil.copy2(bib_source, output_dir / "references.bib")
    else:
        # Write an empty .bib so pdflatex doesn't crash
        (output_dir / "references.bib").write_text(
            "% Bibliography — add entries here or run `rp export-bib`\n"
        )

    # Copy figures
    if figures_source_dir and figures_source_dir.exists():
        for pdf in figures_source_dir.glob("*.pdf"):
            shutil.copy2(pdf, figs_dir / pdf.name)

    # Copy tables
    if tables_source_dir and tables_source_dir.exists():
        for tex in tables_source_dir.glob("*.tex"):
            shutil.copy2(tex, tables_dir / tex.name)

    # Render main.tex
    sections = {s.name: s.latex_content for s in manuscript.all_sections()}

    main_tex = render_paper_main(
        title=manuscript.title or "Paper Title",
        authors=manuscript.authors or ["Author Name \\\\\nAffiliation \\\\\nEmail"],
        abstract_content=sections.get("Abstract", "% Abstract pending"),
        keywords=manuscript.keywords or ["keyword1", "keyword2"],
        introduction_content=sections.get("Introduction", "% Introduction pending"),
        related_work_content=sections.get("Related Work", "% Related Work pending"),
        methodology_content=sections.get("Methodology", "% Methodology pending"),
        experimental_setup_content=sections.get("Experimental Setup", "% Experimental Setup pending"),
        results_content=sections.get("Results", "% Results pending"),
        discussion_content=sections.get("Discussion", "% Discussion pending"),
        conclusion_content=sections.get("Conclusion", "% Conclusion pending"),
        future_work_content=sections.get("Future Work", "% Future Work pending"),
        bib_file=bib_name,
    )

    (output_dir / "main.tex").write_text(main_tex)

    # Compile script
    compile_sh = output_dir / "compile.sh"
    compile_sh.write_text(COMPILE_SCRIPT)
    compile_sh.chmod(0o755)

    # .gitignore
    (output_dir / ".gitignore").write_text(GITIGNORE_TEMPLATE)

    return output_dir


def import_section_from_json(manuscript: PaperManuscript, section_name: str, json_data: dict) -> None:
    """
    Import a single section's LaTeX content from a Claude JSON response.

    Updates the manuscript in-place. The section_name must match one of the
    9 defined section names (case-insensitive prefix match is attempted).

    Args:
        manuscript: The PaperManuscript to update.
        section_name: Section name string (e.g. "Abstract", "Introduction").
        json_data: Parsed JSON dict from Claude's response for this section.
    """
    latex = json_data.get("latex_content", "")
    word_count = json_data.get("word_count", 0)

    _SECTION_MAP = {
        "abstract": "abstract",
        "introduction": "introduction",
        "related work": "related_work",
        "related_work": "related_work",
        "methodology": "methodology",
        "experimental setup": "experimental_setup",
        "experimental_setup": "experimental_setup",
        "results": "results",
        "discussion": "discussion",
        "conclusion": "conclusion",
        "future work": "future_work",
        "future_work": "future_work",
    }

    attr = _SECTION_MAP.get(section_name.lower().strip())
    if attr is None:
        raise ValueError(
            f"Unknown section name: {section_name!r}. "
            f"Valid names: {list(_SECTION_MAP.keys())}"
        )

    section = getattr(manuscript, attr)
    section.latex_content = latex
    section.word_count = word_count
    section.status = "draft"

    # Also capture keywords if present (Abstract prompt returns them)
    if "keywords" in json_data and not manuscript.keywords:
        manuscript.keywords = json_data["keywords"]
