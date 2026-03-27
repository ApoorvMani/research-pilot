"""
CVE/NVD adapter — vulnerability database as a problem-signal source.

WHY CVEs AS RESEARCH INPUT:
New CVEs = real-world problems that nobody has published an academic paper on yet.
A CVE describing a novel attack class with no existing detection mechanism
maps directly to the 'problem' dimension in the gap matrix.

High-impact papers often start from "we noticed CVE-XXXX and there is no
systematic detection approach..." This adapter surfaces those opportunities.

NOTE: CVE entries are converted to 'pseudo-papers' — Paper objects
with the vulnerability description as the abstract. They won't have
citation counts but will populate the 'problem' axis of the gap matrix.

API: https://services.nvd.nist.gov/rest/json/cves/2.0
RATE LIMIT: 5 requests per 30 seconds without API key (0.17/s)
"""

import aiohttp

from ..models.paper import Domain, Paper
from .base import SourceAdapter


class CVEAdapter(SourceAdapter):
    """Adapter for the NIST National Vulnerability Database (NVD)."""

    name = "cve_nvd"
    rate_limit = 0.17   # 5 per 30 seconds without API key
    requires_api_key = False  # Optional NVD API key increases limits

    BASE_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key
        self._headers = {"apiKey": api_key} if api_key else {}

    async def search(
        self,
        query: str,
        max_results: int = 50,
        year_from: int | None = None,
    ) -> list[Paper]:
        """
        Search NVD CVEs by keyword and return them as problem-signal Paper objects.

        Each CVE becomes a Paper with:
        - title = CVE-ID (e.g. "CVE-2024-12345")
        - abstract = CVE description
        - problems = [inferred vulnerability class]
        - domain = CYBERSECURITY
        """
        params: dict = {
            "keywordSearch": query,
            "resultsPerPage": min(max_results, 2000),  # NVD max is 2000
        }
        if year_from:
            params["pubStartDate"] = f"{year_from}-01-01T00:00:00.000"

        await self._rate_limit_wait()

        async with aiohttp.ClientSession(headers=self._headers) as session:
            async with session.get(self.BASE_URL, params=params) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()

        papers = []
        for vuln in data.get("vulnerabilities", [])[:max_results]:
            cve = vuln.get("cve", {})
            paper = self._cve_to_paper(cve)
            if paper:
                papers.append(paper)
        return papers

    async def get_paper(self, paper_id: str) -> Paper | None:
        """Fetch a single CVE by ID (e.g. 'CVE-2024-12345')."""
        await self._rate_limit_wait()

        async with aiohttp.ClientSession(headers=self._headers) as session:
            async with session.get(self.BASE_URL, params={"cveId": paper_id}) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()

        vulns = data.get("vulnerabilities", [])
        if not vulns:
            return None
        return self._cve_to_paper(vulns[0].get("cve", {}))

    async def get_citations(self, paper_id: str) -> list[Paper]:
        """CVEs do not have citations — return empty list."""
        return []

    def _cve_to_paper(self, cve: dict) -> Paper | None:
        """Convert a NVD CVE entry to a problem-signal Paper object."""
        cve_id = cve.get("id")
        if not cve_id:
            return None

        # Extract English description
        descriptions = cve.get("descriptions", [])
        abstract = next(
            (d.get("value", "") for d in descriptions if d.get("lang") == "en"),
            ""
        )
        if not abstract:
            return None

        # Extract publication year from CVE ID (CVE-YYYY-XXXXX)
        year = 0
        parts = cve_id.split("-")
        if len(parts) >= 2 and parts[1].isdigit():
            year = int(parts[1])

        # Infer vulnerability class for gap matrix 'problem' axis
        problems = _infer_vulnerability_class(abstract)

        return Paper(
            title=cve_id,
            authors=["NIST NVD"],
            year=year,
            abstract=abstract,
            domain=Domain.CYBERSECURITY,
            problems=problems,
            url=f"https://nvd.nist.gov/vuln/detail/{cve_id}",
            sources={"cve_nvd": cve_id},
            # CVEs have no citation count — use 0
            citation_count=0,
        )


def _infer_vulnerability_class(description: str) -> list[str]:
    """
    Heuristic: infer vulnerability class from CVE description text.

    WHY HEURISTIC RATHER THAN ML:
    CVE descriptions use consistent terminology (SQL injection, buffer overflow,
    remote code execution) that simple keyword matching handles well enough
    for populating the 'problem' axis. A full classifier is overkill here.
    """
    desc_lower = description.lower()
    classes: list[str] = []

    patterns = [
        ("sql injection", "sql injection"),
        ("buffer overflow", "buffer overflow"),
        ("remote code execution", "remote code execution"),
        ("cross-site scripting", "cross-site scripting (xss)"),
        ("cross site scripting", "cross-site scripting (xss)"),
        ("path traversal", "path traversal"),
        ("command injection", "command injection"),
        ("authentication bypass", "authentication bypass"),
        ("privilege escalation", "privilege escalation"),
        ("denial of service", "denial of service (dos)"),
        ("use after free", "use-after-free"),
        ("integer overflow", "integer overflow"),
        ("heap overflow", "heap overflow"),
        ("stack overflow", "stack overflow"),
        ("xxe", "xml external entity (xxe)"),
        ("ssrf", "server-side request forgery (ssrf)"),
        ("deserialization", "insecure deserialization"),
    ]

    for keyword, label in patterns:
        if keyword in desc_lower:
            classes.append(label)

    return classes[:5] if classes else ["unknown vulnerability class"]
