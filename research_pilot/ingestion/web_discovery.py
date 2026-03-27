"""
Web Discovery adapter — catches signals that structured databases miss.

WHY WEB DISCOVERY:
Blog posts from Anthropic, OpenAI, DeepMind, and Google signal research
directions before papers appear (often 6-12 months before). Conference
CFPs signal what reviewers want to see. Workshop proceedings capture
very recent work not yet in main databases.

OPTION A vs OPTION C:
- Option A (current): Claude runs web search internally during conversation.
  This adapter returns a formatted prompt telling Claude what to search for.
- Option C (future): Uses a headless browser + BeautifulSoup to scrape
  target sites and extract paper/blog metadata into Paper objects.

In Option A, the orchestrator prints the web_discovery prompt to stdout
and pauses for user input (the discovered papers from the Claude session).
"""

import aiohttp
from bs4 import BeautifulSoup

from ..models.paper import Domain, Paper
from .base import SourceAdapter


# Prompt template for Option A: tells Claude what web searches to run
WEB_DISCOVERY_PROMPT = """
ROLE: You are the Web Discovery module of ResearchPilot.

TASK: Find research signals from the web that structured databases miss.

DOMAIN: {domain}

Run the following searches and extract paper/blog metadata:

1. Google Scholar: "{domain}" site:arxiv.org -site:openreview.net
   → Find recent arXiv papers not yet indexed by Semantic Scholar

2. Lab blogs: search for "{domain}" on:
   - anthropic.com/research
   - openai.com/research
   - deepmind.google/research
   - blog.google/technology/ai
   → Find research directions signalled before papers appear

3. Conference CFPs: search for "{domain} call for papers 2025 2026"
   → Find what conference reviewers are actively soliciting

4. OpenReview: "{domain}" site:openreview.net
   → Find peer-reviewed work from ML conferences not in S2 yet

For each signal found, output JSON:
{{
  "title": "Paper or blog title",
  "url": "URL",
  "authors": ["Author names if available"],
  "year": 2025,
  "abstract": "Summary or excerpt (1-3 sentences)",
  "signal_type": "paper|blog|cfp|preprint",
  "methods": ["method tags if identifiable"],
  "problems": ["problem tags if identifiable"]
}}

Return a JSON array of all signals found.
"""


class WebDiscoveryAdapter(SourceAdapter):
    """
    Adapter for general web discovery.

    Option A: Returns a formatted prompt for Claude to run web search.
    Option C: Implements actual web scraping via aiohttp + BeautifulSoup.
    """

    name = "web_discovery"
    rate_limit = 0.5   # Conservative for general web scraping
    requires_api_key = False

    async def search(
        self,
        query: str,
        max_results: int = 20,
        year_from: int | None = None,
    ) -> list[Paper]:
        """
        Option A: Returns empty list (web discovery happens in Claude conversation).
        Option C: Would implement actual web scraping here.

        WHY RETURN EMPTY IN OPTION A:
        In Option A, the orchestrator prints the WEB_DISCOVERY_PROMPT and
        the user brings back results from their Claude session via `rp import`.
        This adapter's search() is a no-op in that mode.
        """
        return []

    async def get_paper(self, paper_id: str) -> Paper | None:
        """Fetch a web page by URL and extract paper metadata."""
        await self._rate_limit_wait()

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    paper_id,
                    headers={"User-Agent": "ResearchPilot/0.1 (academic research tool)"},
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    if resp.status != 200:
                        return None
                    html = await resp.text()
        except Exception:
            return None

        return _extract_paper_from_html(html, paper_id)

    async def get_citations(self, paper_id: str) -> list[Paper]:
        """Web pages don't have structured citations — return empty list."""
        return []

    def get_discovery_prompt(self, domain: str) -> str:
        """Return the formatted web discovery prompt for Option A use."""
        return WEB_DISCOVERY_PROMPT.format(domain=domain)


def _extract_paper_from_html(html: str, url: str) -> Paper | None:
    """
    Extract basic paper metadata from an HTML page using BeautifulSoup.

    Handles common patterns: arXiv abstract pages, blog posts with
    Open Graph meta tags, and ACL Anthology pages.
    """
    soup = BeautifulSoup(html, "html.parser")

    # Try Open Graph / meta tags first (most reliable)
    og_title = soup.find("meta", property="og:title")
    og_desc = soup.find("meta", property="og:description")

    title = ""
    abstract = ""

    if og_title:
        title = og_title.get("content", "")
    if not title:
        title_tag = soup.find("title")
        title = title_tag.text.strip() if title_tag else ""

    if og_desc:
        abstract = og_desc.get("content", "")

    if not title:
        return None

    return Paper(
        title=title,
        authors=[],
        year=0,
        abstract=abstract,
        url=url,
        venue="Web",
        domain=Domain.OTHER,
        sources={"web_discovery": url},
    )
