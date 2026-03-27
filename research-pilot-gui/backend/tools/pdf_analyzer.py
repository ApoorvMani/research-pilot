"""
pdf_analyzer.py - PDF text extraction and structured AI analysis

Extracts text with PyMuPDF (fitz), then asks the LLM to return a
9-field JSON analysis: problem, method, results, contributions,
limitations, gaps, relevance, related_papers, summary.
"""
import json
import fitz  # PyMuPDF
from tools.model_client import chat

ANALYSIS_PROMPT = """Analyze this research paper and return ONLY a valid JSON object with exactly these 9 fields:

{{
  "problem": "The core research problem or challenge addressed",
  "method": "The technical approach, algorithm, or methodology used",
  "results": "Key quantitative results, benchmarks, or findings",
  "contributions": "Main novel contributions (bullet points as a string)",
  "limitations": "Acknowledged limitations or weaknesses",
  "gaps": "Research gaps this paper leaves open or doesn't address",
  "relevance": "Relevance to cybersecurity/AI/ML research (HIGH/MEDIUM/LOW with reason)",
  "related_papers": "Key related papers or fields mentioned",
  "summary": "One-paragraph plain English summary"
}}

Paper text (first 3000 chars):
{text}

Return ONLY the JSON object, no markdown, no explanation."""


async def analyze_pdf(filepath: str, ws=None) -> dict:
    """Extract text from PDF and return structured 9-field analysis."""
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {filepath}")

    # Extract text with PyMuPDF
    doc = fitz.open(str(path))
    text = ""
    for page in doc:
        text += page.get_text()
        if len(text) > 4000:
            break
    doc.close()

    text_preview = text[:3000].strip()
    if not text_preview:
        raise ValueError("Could not extract text from PDF")

    prompt = ANALYSIS_PROMPT.format(text=text_preview)
    if ws:
        await ws.send_json({"type": "status", "data": "Running AI analysis..."})

    backend = "unknown"
    try:
        response_text, backend = await chat(
            "pdf_analyzer", prompt, system="You are a research paper analyst. Return only valid JSON."
        )
        if ws:
            await ws.send_json({"type": "model", "data": backend})
    except Exception as e:
        # Return partial result rather than crashing
        return {
            "problem": f"Analysis failed: {str(e)}",
            "method": "",
            "results": "",
            "contributions": "",
            "limitations": "",
            "gaps": "",
            "relevance": "",
            "related_papers": "",
            "summary": f"Error during analysis: {str(e)}",
            "model": "error",
            "text_preview": text_preview[:2000] if text_preview else "",
            "filepath": filepath
        }

    # Parse JSON — try strict parse first, fall back to extracting JSON block
    result = {}
    try:
        result = json.loads(response_text.strip())
    except json.JSONDecodeError:
        start = response_text.find('{')
        end = response_text.rfind('}') + 1
        if start >= 0 and end > start:
            try:
                result = json.loads(response_text[start:end])
            except json.JSONDecodeError:
                pass
    
    # Ensure all 9 fields exist
    required_fields = ["problem", "method", "results", "contributions", "limitations", "gaps", "relevance", "related_papers", "summary"]
    for field in required_fields:
        if field not in result:
            result[field] = ""
    
    # Stream each field as it's extracted
    if ws:
        for field, content in result.items():
            if field in required_fields:
                await ws.send_json({"type": "analysis_field", "data": {"field": field, "content": str(content)}})

    result["model"] = backend
    result["text_preview"] = text_preview[:2000]
    result["filepath"] = filepath
    return result
