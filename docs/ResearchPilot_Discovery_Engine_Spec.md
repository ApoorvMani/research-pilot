# ResearchPilot Discovery Engine — Code Specification v1.0

## 1. Overview

The discovery engine is the first and hardest component of ResearchPilot. It ingests research papers from 8+ sources, normalises them into a common schema, builds a gap matrix across method × problem × dataset dimensions, scores empty cells for novelty/feasibility/impact, and outputs ranked research idea briefs.

**Build strategy:** Start with Claude-in-conversation (Option A) for immediate use, then port heavy ingestion to local Python toolkit (Option C hybrid) for scale.

**This spec covers:**
- Core data structures (shared across all options)
- Ingestion adapters (one per source)
- Processing pipeline (dedup, enrichment, classification)
- Analysis engine (clustering, trend detection, gap matrix)
- Output generator (scoring, idea briefs, BibTeX)
- CLI interface

---

## 2. Core Data Structures

### 2.1 Paper (the universal record)

```python
# research_pilot/models/paper.py
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

class Domain(Enum):
    CYBERSECURITY = "cybersecurity"
    AI_ML = "ai_ml"
    NLP = "nlp"
    SYSTEMS = "systems"
    NETWORKS = "networks"
    OTHER = "other"

@dataclass
class Paper:
    """Universal paper record. Every source adapter must produce this."""
    
    # === Identity (used for deduplication) ===
    title: str
    authors: list[str]
    year: int
    doi: str | None = None
    arxiv_id: str | None = None
    semantic_scholar_id: str | None = None
    
    # === Metadata ===
    abstract: str = ""
    venue: str | None = None           # "IEEE S&P 2024", "NeurIPS 2023"
    venue_type: str | None = None      # "conference" | "journal" | "preprint" | "workshop"
    url: str | None = None             # Link to paper page
    pdf_url: str | None = None         # Direct PDF link (if open access)
    
    # === Classification (extracted by Claude or local NLP) ===
    methods: list[str] = field(default_factory=list)    # ["transformer", "random graph", "NLI"]
    problems: list[str] = field(default_factory=list)   # ["hallucination detection", "opinion formation"]
    datasets: list[str] = field(default_factory=list)   # ["MMLU", "TruthfulQA", "custom"]
    domain: Domain = Domain.OTHER
    keywords: list[str] = field(default_factory=list)   # Author-provided or extracted
    
    # === Citation signals ===
    citation_count: int = 0
    influential_citation_count: int = 0   # Semantic Scholar "influential" citations
    citation_velocity: float = 0.0        # Citations per month over last 12 months
    
    # === Source tracking ===
    sources: dict = field(default_factory=dict)  # {"semantic_scholar": "id", "arxiv": "id"}
    discovered_at: datetime = field(default_factory=datetime.now)
    
    # === Generated outputs ===
    bibtex_key: str = ""                # e.g. "zhang2023hallucination"
    bibtex_entry: str = ""              # Full BibTeX string
    summary: str = ""                   # One-paragraph summary
    relevance_score: float = 0.0        # 0-1, set during search
    
    # === Classification confidence ===
    classification_source: str = ""     # "claude" | "local_nlp" | "manual"
    classification_confidence: float = 0.0  # 0-1
    
    def unique_id(self) -> str:
        """Best available unique identifier."""
        if self.doi:
            return f"doi:{self.doi}"
        if self.arxiv_id:
            return f"arxiv:{self.arxiv_id}"
        if self.semantic_scholar_id:
            return f"s2:{self.semantic_scholar_id}"
        return f"title:{self.title.lower().strip()}"
```

### 2.2 GapCell (one cell in the gap matrix)

```python
# research_pilot/models/gap.py
@dataclass
class GapCell:
    """One cell in the method × problem × dataset matrix."""
    method: str
    problem: str
    dataset: str | None = None  # None = dataset-agnostic
    
    papers: list[Paper] = field(default_factory=list)
    paper_count: int = 0
    
    # Computed scores
    novelty_score: float = 0.0      # Higher = fewer papers = more novel
    feasibility_score: float = 0.0  # Higher = easier to execute
    impact_score: float = 0.0       # Higher = more people care
    composite_score: float = 0.0    # Weighted combination
    
    # Metadata
    is_occupied: bool = False       # True if paper_count > 0
    avg_citation_velocity: float = 0.0  # Trend signal for this cell
    newest_paper_year: int = 0
```

### 2.3 IdeaBrief (output of the discovery engine)

```python
# research_pilot/models/idea.py
@dataclass
class IdeaBrief:
    """A ranked research idea generated from a gap in the matrix."""
    
    rank: int
    title: str                          # Proposed paper title
    abstract_sketch: str                # 100-150 word abstract draft
    
    # Gap location
    gap: GapCell
    
    # Novelty argument
    novelty_argument: str               # Why this hasn't been done
    nearest_papers: list[Paper]         # Closest existing work (for differentiation)
    nearest_distance: float             # How far the nearest work is
    
    # Feasibility
    required_tools: list[str]           # ["Python", "Ollama", "NetworkX"]
    required_datasets: list[str]        # ["TruthfulQA", "custom"]
    estimated_compute_hours: float
    estimated_weeks: float
    
    # Impact
    target_venues: list[str]            # ["IEEE S&P", "USENIX Security"]
    related_paper_count: int            # Size of the parent cluster
    avg_cluster_citations: float
    
    # Scores
    novelty_score: float
    feasibility_score: float
    impact_score: float
    composite_score: float
    
    # References
    key_references: list[Paper]         # 5-10 most important papers to cite
    bibtex_entries: str                 # Pre-formatted for .bib file
```

### 2.4 SearchSession (tracks a discovery run)

```python
# research_pilot/models/session.py
@dataclass
class SearchSession:
    """One complete discovery engine run."""
    
    session_id: str
    domain: str                         # User's input domain
    query_terms: list[str]              # Expanded search terms
    started_at: datetime
    completed_at: datetime | None = None
    
    # Ingested data
    papers: list[Paper] = field(default_factory=list)
    total_raw_results: int = 0          # Before dedup
    total_after_dedup: int = 0          # After dedup
    sources_searched: list[str] = field(default_factory=list)
    
    # Analysis results
    clusters: list[dict] = field(default_factory=list)
    gap_matrix: dict = field(default_factory=dict)  # Serialised matrix
    
    # Output
    ideas: list[IdeaBrief] = field(default_factory=list)
    
    # Config
    time_range_months: int = 12
    novelty_weight: float = 0.4
    feasibility_weight: float = 0.3
    impact_weight: float = 0.3
```

---

## 3. Ingestion Adapters

Each adapter implements the same interface: takes a query, returns a list of Paper objects.

### 3.1 Adapter Interface

```python
# research_pilot/ingestion/base.py
from abc import ABC, abstractmethod

class SourceAdapter(ABC):
    """Base class for all data source adapters."""
    
    name: str                    # "semantic_scholar", "arxiv", etc.
    rate_limit: float            # Requests per second
    requires_api_key: bool       # Whether an API key is needed
    
    @abstractmethod
    async def search(self, query: str, max_results: int = 50,
                     year_from: int | None = None) -> list[Paper]:
        """Search this source and return normalised Paper objects."""
        pass
    
    @abstractmethod
    async def get_paper(self, paper_id: str) -> Paper | None:
        """Fetch a single paper by source-specific ID."""
        pass
    
    @abstractmethod
    async def get_citations(self, paper_id: str) -> list[Paper]:
        """Get papers that cite this paper."""
        pass
    
    def _rate_limit_wait(self):
        """Enforce rate limiting between requests."""
        pass
```

### 3.2 Semantic Scholar Adapter

```python
# research_pilot/ingestion/semantic_scholar.py
import aiohttp
from .base import SourceAdapter

class SemanticScholarAdapter(SourceAdapter):
    """
    Primary academic source. Free API, 100 req/sec.
    Best for: citation graphs, influence scores, trend detection.
    Endpoint: https://api.semanticscholar.org/graph/v1/
    
    WHY THIS SOURCE:
    - Returns 'influentialCitationCount' which no other source provides
    - Citation graph traversal (references + citations) enables chain building
    - 'citationVelocity' field gives trend signal directly
    - Covers ~200M papers across all domains
    """
    
    name = "semantic_scholar"
    rate_limit = 100.0
    requires_api_key = False  # Optional key increases limits
    BASE_URL = "https://api.semanticscholar.org/graph/v1"
    
    FIELDS = (
        "paperId,title,abstract,authors,year,venue,"
        "citationCount,influentialCitationCount,"
        "publicationTypes,externalIds,url,openAccessPdf,"
        "fieldsOfStudy,s2FieldsOfStudy"
    )
    
    async def search(self, query: str, max_results: int = 50,
                     year_from: int | None = None) -> list[Paper]:
        params = {
            "query": query,
            "limit": min(max_results, 100),  # API max is 100
            "fields": self.FIELDS,
        }
        if year_from:
            params["year"] = f"{year_from}-"
        
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{self.BASE_URL}/paper/search", params=params
            ) as resp:
                data = await resp.json()
        
        papers = []
        for item in data.get("data", []):
            paper = self._to_paper(item)
            if paper:
                papers.append(paper)
        return papers
    
    def _to_paper(self, item: dict) -> Paper | None:
        """Convert S2 API response to universal Paper."""
        if not item.get("title"):
            return None
        
        ext_ids = item.get("externalIds", {}) or {}
        authors = [a.get("name", "") for a in item.get("authors", [])]
        
        paper = Paper(
            title=item["title"],
            authors=authors,
            year=item.get("year", 0),
            doi=ext_ids.get("DOI"),
            arxiv_id=ext_ids.get("ArXiv"),
            semantic_scholar_id=item.get("paperId"),
            abstract=item.get("abstract", ""),
            venue=item.get("venue", ""),
            citation_count=item.get("citationCount", 0),
            influential_citation_count=item.get("influentialCitationCount", 0),
            url=item.get("url", ""),
            pdf_url=(item.get("openAccessPdf") or {}).get("url"),
            sources={"semantic_scholar": item.get("paperId")},
        )
        
        # Generate BibTeX key: firstauthor_year_firstword
        if authors and paper.year:
            surname = authors[0].split()[-1].lower()
            first_word = paper.title.split()[0].lower()
            paper.bibtex_key = f"{surname}{paper.year}{first_word}"
        
        return paper
```

### 3.3 arXiv Adapter

```python
# research_pilot/ingestion/arxiv_adapter.py
import arxiv  # pip install arxiv

class ArxivAdapter(SourceAdapter):
    """
    Preprint source. Free, unlimited (be respectful).
    Best for: cutting-edge work 6-12 months before journal publication.
    
    WHY THIS SOURCE:
    - Papers appear here months before peer review
    - Full PDF access for every paper
    - Category filtering (cs.CR, cs.AI, cs.CL, cs.LG)
    - The 'freshest' academic source available
    """
    
    name = "arxiv"
    rate_limit = 3.0  # Be polite: 3 req/sec max
    requires_api_key = False
    
    CATEGORY_MAP = {
        "cybersecurity": ["cs.CR"],
        "ai_ml": ["cs.AI", "cs.LG"],
        "nlp": ["cs.CL"],
        "systems": ["cs.DC", "cs.OS"],
    }
    
    async def search(self, query: str, max_results: int = 50,
                     year_from: int | None = None) -> list[Paper]:
        client = arxiv.Client()
        search = arxiv.Search(
            query=query,
            max_results=max_results,
            sort_by=arxiv.SortCriterion.Relevance,
        )
        
        papers = []
        for result in client.results(search):
            if year_from and result.published.year < year_from:
                continue
            papers.append(self._to_paper(result))
        return papers
    
    def _to_paper(self, result) -> Paper:
        arxiv_id = result.entry_id.split("/abs/")[-1]
        authors = [a.name for a in result.authors]
        
        return Paper(
            title=result.title,
            authors=authors,
            year=result.published.year,
            arxiv_id=arxiv_id,
            abstract=result.summary,
            venue="arXiv",
            venue_type="preprint",
            url=result.entry_id,
            pdf_url=result.pdf_url,
            keywords=[c.term for c in result.categories] if hasattr(result, 'categories') else [],
            sources={"arxiv": arxiv_id},
        )
```

### 3.4 CVE/NVD Adapter

```python
# research_pilot/ingestion/cve_adapter.py

class CVEAdapter(SourceAdapter):
    """
    Vulnerability database. Free, 5 req/30sec.
    Best for: cybersecurity research — finding unstudied vulnerability classes.
    
    WHY THIS SOURCE:
    - New CVEs = real-world problems nobody has published on yet
    - Maps directly to 'problem' dimension in gap matrix
    - High-impact papers often start from "we noticed CVE-XXXX and..."
    - Bridges academic research with industry relevance
    
    NOTE: This adapter returns 'pseudo-papers' — CVE entries formatted
    as Paper objects with the vulnerability description as abstract.
    They won't have citations but will populate the 'problem' axis.
    """
    
    name = "cve_nvd"
    rate_limit = 0.17  # 5 per 30 seconds
    requires_api_key = False
    BASE_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
    
    async def search(self, query: str, max_results: int = 50,
                     year_from: int | None = None) -> list[Paper]:
        params = {
            "keywordSearch": query,
            "resultsPerPage": min(max_results, 100),
        }
        if year_from:
            params["pubStartDate"] = f"{year_from}-01-01T00:00:00.000"
        
        # Fetch and convert CVE entries to Paper objects
        # Each CVE becomes a 'problem signal' in the gap matrix
        pass  # Implementation follows same pattern as above
```

### 3.5 Additional Adapters (stubs — same interface)

```python
# research_pilot/ingestion/github_adapter.py
class GitHubTrendingAdapter(SourceAdapter):
    """
    WHY: Popular repos signal unsolved problems. A repo with 5k stars
    for 'LLM hallucination detection' means practitioners need solutions.
    Maps to both 'method' and 'problem' axes.
    """
    name = "github_trending"
    rate_limit = 1.0  # 60/hr unauthenticated

# research_pilot/ingestion/ieee_adapter.py  
class IEEEXploreAdapter(SourceAdapter):
    """
    WHY: Gold standard venue for your target publications.
    If a paper exists on IEEE Xplore, it's peer-reviewed and citable.
    Critical for 'venue' metadata and identifying what's been published
    vs. what's only on arXiv.
    """
    name = "ieee_xplore"
    rate_limit = 1.0

# research_pilot/ingestion/web_discovery.py
class WebDiscoveryAdapter(SourceAdapter):
    """
    WHY: Catches signals that structured databases miss.
    Blog posts from Anthropic/OpenAI/DeepMind signal research directions
    before papers appear. Conference CFPs signal what reviewers want.
    Implemented via Claude web search in Option A.
    """
    name = "web_discovery"
    rate_limit = 0.5
```

---

## 4. Processing Pipeline

### 4.1 Deduplication

```python
# research_pilot/processing/dedup.py
from thefuzz import fuzz  # pip install thefuzz

def deduplicate(papers: list[Paper]) -> list[Paper]:
    """
    Remove duplicate papers found across multiple sources.
    Merges metadata from all sources into a single record.
    
    WHY THREE LEVELS:
    - Level 1 (DOI): Perfect match, fastest. But ~30% of papers lack DOIs.
    - Level 2 (arXiv ID): Catches preprint versions. Cheap string compare.
    - Level 3 (Fuzzy title + author): Catches everything else.
      Threshold 0.92 is conservative — avoids merging 'Adversarial Attacks 
      on LLMs' with 'Adversarial Attacks on CNNs' (similar title, 
      completely different paper).
    """
    
    unique: list[Paper] = []
    seen_dois: set[str] = set()
    seen_arxiv: set[str] = set()
    
    for paper in papers:
        # Level 1: Exact DOI match
        if paper.doi:
            if paper.doi in seen_dois:
                _merge_into_existing(unique, paper)
                continue
            seen_dois.add(paper.doi)
        
        # Level 2: arXiv ID match
        if paper.arxiv_id:
            if paper.arxiv_id in seen_arxiv:
                _merge_into_existing(unique, paper)
                continue
            seen_arxiv.add(paper.arxiv_id)
        
        # Level 3: Fuzzy title + author overlap
        is_dup = False
        for existing in unique:
            title_sim = fuzz.ratio(
                _normalize_title(paper.title),
                _normalize_title(existing.title)
            )
            if title_sim > 92:
                author_overlap = _jaccard_authors(paper.authors, existing.authors)
                if author_overlap > 0.5:
                    _merge_metadata(existing, paper)
                    is_dup = True
                    break
        
        if not is_dup:
            unique.append(paper)
    
    return unique


def _normalize_title(title: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace."""
    import re
    title = title.lower().strip()
    title = re.sub(r'[^\w\s]', '', title)
    title = re.sub(r'\s+', ' ', title)
    return title


def _jaccard_authors(a: list[str], b: list[str]) -> float:
    """Jaccard similarity on author surname sets."""
    set_a = {name.split()[-1].lower() for name in a}
    set_b = {name.split()[-1].lower() for name in b}
    if not set_a or not set_b:
        return 0.0
    intersection = set_a & set_b
    union = set_a | set_b
    return len(intersection) / len(union)


def _merge_metadata(existing: Paper, new: Paper):
    """Merge metadata from duplicate found on different source."""
    existing.sources.update(new.sources)
    if not existing.doi and new.doi:
        existing.doi = new.doi
    if not existing.arxiv_id and new.arxiv_id:
        existing.arxiv_id = new.arxiv_id
    if not existing.abstract and new.abstract:
        existing.abstract = new.abstract
    if new.citation_count > existing.citation_count:
        existing.citation_count = new.citation_count
    if new.pdf_url and not existing.pdf_url:
        existing.pdf_url = new.pdf_url
```

### 4.2 Classification (Claude-powered)

```python
# research_pilot/processing/classifier.py

# This is the prompt template used when Claude classifies papers.
# In Option A, Claude runs this internally during conversation.
# In Option C, this is sent via the Claude API from local code.

CLASSIFICATION_PROMPT = """
Classify this research paper into structured categories.
Extract ONLY what is explicitly stated or clearly implied in the abstract.
Do not infer or guess.

Title: {title}
Abstract: {abstract}

Respond in this exact JSON format:
{{
    "methods": ["method1", "method2"],
    "problems": ["problem1", "problem2"],
    "datasets": ["dataset1", "dataset2"],
    "domain": "cybersecurity|ai_ml|nlp|systems|networks|other",
    "summary": "One paragraph summary of the paper's contribution."
}}

RULES:
- methods: techniques used (e.g., "cosine similarity", "random graph", 
  "transformer", "NLI", "smart contract", "federated learning")
- problems: what problem is being addressed (e.g., "hallucination detection",
  "adversarial robustness", "opinion formation", "prompt injection")
- datasets: specific datasets or benchmarks used (e.g., "TruthfulQA", 
  "MMLU", "CICIDS2017", "custom"). Use "custom" if they built their own.
- Use standardised terms: lowercase, no abbreviations unless universal
- Max 5 items per field
- If a field has no clear entries, use an empty list []
"""


def classify_papers_batch(papers: list[Paper], batch_size: int = 10) -> list[Paper]:
    """
    Classify a batch of papers using Claude.
    
    WHY BATCH:
    In Option A (Claude in conversation), we process papers as we find them.
    In Option C (local toolkit), we batch API calls to reduce cost.
    Batching 10 papers per prompt uses ~2k tokens input, ~1k output.
    At Pro subscription rates, this is effectively free within usage limits.
    """
    # Implementation depends on Option A vs C
    pass
```

### 4.3 BibTeX Generator

```python
# research_pilot/processing/bibtex.py

def generate_bibtex(paper: Paper) -> str:
    """
    Generate IEEE-compatible BibTeX entry.
    
    WHY IEEE FORMAT SPECIFICALLY:
    - Uses @inproceedings for conferences, @article for journals
    - Requires specific field ordering
    - Author names in 'First Last' format (not 'Last, First')
    - IEEEtran.bst handles abbreviation and formatting
    """
    
    # Determine entry type
    if paper.venue_type == "conference" or paper.venue_type == "workshop":
        entry_type = "inproceedings"
        venue_field = "booktitle"
    elif paper.venue_type == "journal":
        entry_type = "article"
        venue_field = "journal"
    else:
        entry_type = "misc"
        venue_field = "howpublished"
    
    # Generate key: firstauthor_year_firsttitleword
    if paper.authors:
        surname = paper.authors[0].split()[-1].lower()
        # Remove non-alphanumeric characters
        surname = ''.join(c for c in surname if c.isalnum())
    else:
        surname = "unknown"
    
    first_word = paper.title.split()[0].lower()
    first_word = ''.join(c for c in first_word if c.isalnum())
    key = f"{surname}{paper.year}{first_word}"
    
    # Build entry
    authors_str = " and ".join(paper.authors)
    
    lines = [f"@{entry_type}{{{key},"]
    lines.append(f'  author = {{{authors_str}}},')
    lines.append(f'  title = {{{paper.title}}},')
    
    if paper.venue and venue_field:
        lines.append(f'  {venue_field} = {{{paper.venue}}},')
    
    lines.append(f'  year = {{{paper.year}}},')
    
    if paper.doi:
        lines.append(f'  doi = {{{paper.doi}}},')
    
    if paper.arxiv_id:
        lines.append(f'  note = {{arXiv:{paper.arxiv_id}}},')
    
    if paper.url:
        lines.append(f'  url = {{{paper.url}}},')
    
    lines.append("}")
    
    paper.bibtex_key = key
    paper.bibtex_entry = "\n".join(lines)
    
    return paper.bibtex_entry
```

---

## 5. Analysis Engine

### 5.1 Trend Detection

```python
# research_pilot/analysis/trends.py
from collections import defaultdict, Counter

def detect_trends(papers: list[Paper], window_months: int = 6) -> list[dict]:
    """
    Identify trending topics by measuring publication velocity.
    
    WHY VELOCITY OVER VOLUME:
    A topic with 500 papers total but flat growth = mature field (hard to publish).
    A topic with 20 papers but 15 from the last 6 months = emerging frontier.
    We want the second kind.
    
    HOW IT WORKS:
    1. Group papers by extracted 'problem' and 'method' tags
    2. For each group, compute papers-per-month in recent window
    3. Compare to papers-per-month in the window before that
    4. Acceleration = recent_rate / older_rate
    5. Acceleration > 2.0 = trending. > 5.0 = exploding.
    """
    
    from datetime import datetime, timedelta
    
    now = datetime.now()
    recent_cutoff = now - timedelta(days=window_months * 30)
    older_cutoff = recent_cutoff - timedelta(days=window_months * 30)
    
    # Group by problem tags
    topic_papers = defaultdict(list)
    for paper in papers:
        for problem in paper.problems:
            topic_papers[problem].append(paper)
        for method in paper.methods:
            topic_papers[f"method:{method}"].append(paper)
    
    trends = []
    for topic, topic_group in topic_papers.items():
        recent = [p for p in topic_group if p.year >= recent_cutoff.year]
        older = [p for p in topic_group 
                 if older_cutoff.year <= p.year < recent_cutoff.year]
        
        recent_rate = len(recent) / max(window_months, 1)
        older_rate = len(older) / max(window_months, 1)
        
        if older_rate > 0:
            acceleration = recent_rate / older_rate
        elif recent_rate > 0:
            acceleration = float('inf')  # New topic, no prior work
        else:
            acceleration = 0.0
        
        trends.append({
            "topic": topic,
            "total_papers": len(topic_group),
            "recent_papers": len(recent),
            "older_papers": len(older),
            "recent_rate": round(recent_rate, 2),
            "acceleration": round(acceleration, 2),
            "is_trending": acceleration > 2.0,
            "is_exploding": acceleration > 5.0,
            "avg_citations": (
                sum(p.citation_count for p in topic_group) / len(topic_group)
                if topic_group else 0
            ),
        })
    
    # Sort by acceleration (most explosive first)
    trends.sort(key=lambda t: t["acceleration"], reverse=True)
    return trends
```

### 5.2 Gap Matrix Builder

```python
# research_pilot/analysis/gap_matrix.py
from itertools import product as iter_product

class GapMatrix:
    """
    3D sparse matrix: method × problem × dataset.
    
    WHY A MATRIX, NOT JUST A LIST:
    Lists of papers tell you what exists.
    A matrix tells you what DOESN'T exist — the empty cells.
    The empty cells are your research opportunities.
    
    WHY THESE THREE AXES:
    - Method: HOW the problem was solved (the technique)
    - Problem: WHAT was solved (the research question)
    - Dataset: WHERE it was evaluated (the benchmark)
    
    A paper occupies one or more cells. An empty cell where adjacent
    cells are occupied = a plausible, novel research direction.
    """
    
    def __init__(self):
        self.cells: dict[tuple[str, str, str], GapCell] = {}
        self.methods: set[str] = set()
        self.problems: set[str] = set()
        self.datasets: set[str] = set()
    
    def add_paper(self, paper: Paper):
        """Place a paper in all cells it belongs to."""
        methods = paper.methods or ["unspecified"]
        problems = paper.problems or ["unspecified"]
        datasets = paper.datasets or ["unspecified"]
        
        for m, p, d in iter_product(methods, problems, datasets):
            self.methods.add(m)
            self.problems.add(p)
            self.datasets.add(d)
            
            key = (m, p, d)
            if key not in self.cells:
                self.cells[key] = GapCell(method=m, problem=p, dataset=d)
            
            cell = self.cells[key]
            cell.papers.append(paper)
            cell.paper_count += 1
            cell.is_occupied = True
            cell.newest_paper_year = max(cell.newest_paper_year, paper.year)
            
            if cell.papers:
                cell.avg_citation_velocity = (
                    sum(p.citation_velocity for p in cell.papers) / len(cell.papers)
                )
    
    def find_gaps(self, min_adjacent_occupied: int = 2) -> list[GapCell]:
        """
        Find empty cells with at least N occupied adjacent cells.
        
        WHY ADJACENCY MATTERS:
        An empty cell where NO adjacent cells are occupied means nobody 
        works in that area at all — probably for good reason.
        An empty cell where 2+ adjacent cells are occupied means the 
        method and problem are both active, but nobody has combined them.
        That's a publishable gap.
        
        'Adjacent' means: same method different problem, same problem 
        different method, or same method+problem different dataset.
        """
        
        all_keys = set(iter_product(self.methods, self.problems, self.datasets))
        occupied_keys = set(self.cells.keys())
        empty_keys = all_keys - occupied_keys
        
        gaps = []
        for key in empty_keys:
            m, p, d = key
            
            # Count adjacent occupied cells
            adjacent_count = 0
            
            # Same method, different problem
            for p2 in self.problems:
                if p2 != p and (m, p2, d) in occupied_keys:
                    adjacent_count += 1
            
            # Same problem, different method
            for m2 in self.methods:
                if m2 != m and (m2, p, d) in occupied_keys:
                    adjacent_count += 1
            
            # Same method+problem, different dataset
            for d2 in self.datasets:
                if d2 != d and (m, p, d2) in occupied_keys:
                    adjacent_count += 1
            
            if adjacent_count >= min_adjacent_occupied:
                gap = GapCell(method=m, problem=p, dataset=d)
                gap.is_occupied = False
                gaps.append(gap)
        
        return gaps
    
    def to_2d_summary(self) -> dict:
        """
        Collapse dataset dimension for human-readable overview.
        Returns: {(method, problem): paper_count}
        """
        summary = defaultdict(int)
        for (m, p, d), cell in self.cells.items():
            summary[(m, p)] += cell.paper_count
        return dict(summary)
```

### 5.3 Novelty Scorer

```python
# research_pilot/analysis/scorer.py

def score_gaps(gaps: list[GapCell], 
               all_papers: list[Paper],
               matrix: GapMatrix,
               weights: dict = None) -> list[GapCell]:
    """
    Score each gap on novelty, feasibility, and impact.
    
    SCORING PHILOSOPHY (Learning mode):
    
    Novelty (default 0.4): 
      Without novelty you cannot publish. Period. Reviewers check 
      'what is new?' first. This gets the highest weight because 
      it's a hard gate — low novelty = instant reject regardless 
      of how well you execute.
    
    Feasibility (default 0.3):
      A brilliant idea requiring 1000 A100 GPU-hours is useless 
      if you have a laptop. Feasibility checks: do you have the 
      tools, data, compute, and time?
    
    Impact (default 0.3):
      How many people care? Measured by the citation activity in 
      adjacent cells. If the parent problem cluster has high 
      citation velocity, your paper will get noticed.
    """
    
    if weights is None:
        weights = {"novelty": 0.4, "feasibility": 0.3, "impact": 0.3}
    
    for gap in gaps:
        # === Novelty Score ===
        # Count papers within 1 hop (same method OR same problem)
        nearby_count = 0
        for paper in all_papers:
            if gap.method in paper.methods or gap.problem in paper.problems:
                nearby_count += 1
        
        # Fewer nearby papers = higher novelty
        # 0 nearby = 1.0, 20+ = 0.1 (never 0 — there's always some risk)
        gap.novelty_score = max(0.1, 1.0 - (nearby_count / 20))
        
        # === Feasibility Score ===
        gap.feasibility_score = _estimate_feasibility(gap)
        
        # === Impact Score ===
        # Citation velocity in the parent problem cluster
        problem_papers = [p for p in all_papers if gap.problem in p.problems]
        if problem_papers:
            avg_citations = sum(p.citation_count for p in problem_papers) / len(problem_papers)
            recency = sum(1 for p in problem_papers if p.year >= 2024) / len(problem_papers)
            gap.impact_score = 0.6 * min(avg_citations / 100, 1.0) + 0.4 * recency
        else:
            gap.impact_score = 0.1
        
        # === Composite Score ===
        gap.composite_score = (
            weights["novelty"] * gap.novelty_score +
            weights["feasibility"] * gap.feasibility_score +
            weights["impact"] * gap.impact_score
        )
    
    # Sort by composite score, descending
    gaps.sort(key=lambda g: g.composite_score, reverse=True)
    return gaps


def _estimate_feasibility(gap: GapCell) -> float:
    """
    Heuristic feasibility estimation.
    
    In Option A (Claude), this is done by Claude reasoning about the gap.
    In Option C (local), this uses a lookup table of method requirements.
    """
    
    # Methods that need heavy compute score lower
    heavy_methods = {"large language model training", "pretraining", 
                     "reinforcement learning from human feedback"}
    light_methods = {"cosine similarity", "NLI", "random graph",
                     "smart contract", "prompt engineering", "fine-tuning"}
    
    if gap.method in heavy_methods:
        return 0.3
    elif gap.method in light_methods:
        return 0.9
    else:
        return 0.6  # Unknown method = moderate feasibility
```

---

## 6. Output Generator

### 6.1 Idea Brief Generator

```python
# research_pilot/output/brief_generator.py

def generate_idea_briefs(gaps: list[GapCell], 
                         all_papers: list[Paper],
                         matrix: GapMatrix,
                         top_n: int = 10) -> list[IdeaBrief]:
    """
    Convert top-scored gaps into structured idea briefs.
    
    In Option A: Claude generates these directly in conversation.
    In Option C: The local toolkit prepares the data, Claude writes the prose.
    """
    
    briefs = []
    for rank, gap in enumerate(gaps[:top_n], 1):
        
        # Find nearest occupied cells (for differentiation argument)
        nearest = _find_nearest_papers(gap, all_papers)
        
        # Find key references (most-cited papers in adjacent cells)
        key_refs = _find_key_references(gap, all_papers, max_refs=8)
        
        brief = IdeaBrief(
            rank=rank,
            title="",               # Generated by Claude
            abstract_sketch="",     # Generated by Claude
            gap=gap,
            novelty_argument="",    # Generated by Claude
            nearest_papers=nearest[:5],
            nearest_distance=0.0,   # Computed from embedding similarity
            required_tools=_infer_tools(gap),
            required_datasets=_infer_datasets(gap, all_papers),
            estimated_compute_hours=_estimate_compute(gap),
            estimated_weeks=_estimate_weeks(gap),
            target_venues=_suggest_venues(gap),
            related_paper_count=len([p for p in all_papers 
                                     if gap.problem in p.problems]),
            avg_cluster_citations=gap.impact_score * 100,
            novelty_score=gap.novelty_score,
            feasibility_score=gap.feasibility_score,
            impact_score=gap.impact_score,
            composite_score=gap.composite_score,
            key_references=key_refs,
            bibtex_entries="\n\n".join(p.bibtex_entry for p in key_refs),
        )
        
        briefs.append(brief)
    
    return briefs


def _suggest_venues(gap: GapCell) -> list[str]:
    """
    Suggest target venues based on domain and method.
    
    LEARNING MODE NOTE:
    Venue selection matters more than most students think.
    A good paper at the wrong venue = reject.
    IEEE S&P wants systems + security.
    NeurIPS wants ML methodology.
    EMNLP wants NLP/language.
    Matching your contribution to the venue's focus is critical.
    """
    
    venues = {
        "cybersecurity": [
            "IEEE S&P", "USENIX Security", "ACM CCS", 
            "NDSS", "IEEE TDSC", "IEEE TIFS"
        ],
        "ai_ml": [
            "NeurIPS", "ICML", "ICLR", "AAAI", 
            "IEEE TPAMI", "JMLR"
        ],
        "nlp": [
            "ACL", "EMNLP", "NAACL", "EACL",
            "TACL", "Computational Linguistics"
        ],
    }
    
    # Cross-domain work can target multiple venue families
    domain_key = gap.problem  # Simplified; real version checks all axes
    
    # Default recommendations for hallucination detection work
    return [
        "EMNLP (NLP focus)", 
        "ACL (broader NLP)", 
        "AAAI (AI general)",
        "IEEE S&P Workshop (if security angle emphasized)"
    ]
```

---

## 7. CLI Interface

```python
# research_pilot/cli.py
import click

@click.group()
def cli():
    """ResearchPilot — AI-powered research co-pilot."""
    pass

@cli.command()
@click.argument("domain")
@click.option("--months", default=12, help="Look back N months")
@click.option("--top", default=10, help="Number of ideas to generate")
@click.option("--sources", default="all", help="Comma-separated source list")
@click.option("--output", default="ideas.json", help="Output file")
def scout(domain, months, top, sources, output):
    """
    Run the Idea Scout discovery engine.
    
    Example:
        rp scout "hallucination detection" --months 6 --top 5
        rp scout "LLM security" --sources semantic_scholar,arxiv
    """
    click.echo(f"Scouting for research gaps in: {domain}")
    click.echo(f"Looking back {months} months across {sources}")
    # Implementation: runs ingestion → processing → analysis → output
    pass

@cli.command()
@click.argument("query")
@click.option("--databases", default="semantic_scholar,arxiv,ieee")
@click.option("--max-papers", default=100)
@click.option("--output-bib", default="references.bib")
def literature(query, databases, max_papers, output_bib):
    """
    Run systematic literature search.
    
    Example:
        rp literature "multi-agent hallucination random graph"
        rp literature "opinion formation LLM" --databases arxiv
    """
    pass

@cli.command()
@click.argument("paper_tex")
def review(paper_tex):
    """
    Review a paper against the quality checklist.
    
    Example:
        rp review papers/draft_v1/main.tex
    """
    pass

if __name__ == "__main__":
    cli()
```

---

## 8. File Structure (Final)

```
research-pilot/
├── research_pilot/
│   ├── __init__.py
│   ├── cli.py                    # Click CLI
│   ├── config.py                 # Settings, paths, API keys
│   │
│   ├── models/                   # Data structures
│   │   ├── __init__.py
│   │   ├── paper.py              # Paper dataclass
│   │   ├── gap.py                # GapCell dataclass
│   │   ├── idea.py               # IdeaBrief dataclass
│   │   └── session.py            # SearchSession dataclass
│   │
│   ├── ingestion/                # Source adapters
│   │   ├── __init__.py
│   │   ├── base.py               # SourceAdapter ABC
│   │   ├── semantic_scholar.py
│   │   ├── arxiv_adapter.py
│   │   ├── cve_adapter.py
│   │   ├── github_adapter.py
│   │   ├── ieee_adapter.py
│   │   └── web_discovery.py
│   │
│   ├── processing/               # Data pipeline
│   │   ├── __init__.py
│   │   ├── dedup.py              # Fuzzy deduplication
│   │   ├── classifier.py         # Claude-powered classification
│   │   └── bibtex.py             # BibTeX generation
│   │
│   ├── analysis/                 # Intelligence layer
│   │   ├── __init__.py
│   │   ├── trends.py             # Velocity / acceleration detection
│   │   ├── gap_matrix.py         # 3D sparse matrix
│   │   └── scorer.py             # Novelty/feasibility/impact scoring
│   │
│   └── output/                   # Results generation
│       ├── __init__.py
│       └── brief_generator.py    # IdeaBrief generation
│
├── data/                         # Local data storage
│   ├── papers.db                 # SQLite cache of ingested papers
│   └── sessions/                 # Saved search sessions
│
├── papers/                       # Generated LaTeX papers
│   └── ieee_template/            # IEEEtran.cls + .bst
│
├── notebooks/                    # Lab notebooks (auto-generated)
├── tests/
├── pyproject.toml
└── README.md
```

---

## 9. Dependencies

```toml
# pyproject.toml
[project]
name = "research-pilot"
version = "0.1.0"
requires-python = ">=3.11"

dependencies = [
    # Ingestion
    "aiohttp>=3.9",           # Async HTTP for API calls
    "arxiv>=2.1",             # arXiv API client
    "scholarly>=1.7",         # Google Scholar (use cautiously)
    "beautifulsoup4>=4.12",   # Web scraping
    
    # Processing
    "thefuzz>=0.22",          # Fuzzy string matching (dedup)
    "bibtexparser>=1.4",      # BibTeX parsing and generation
    
    # Analysis
    "numpy>=1.26",
    "pandas>=2.2",
    "scikit-learn>=1.4",      # TF-IDF, clustering
    "scipy>=1.12",            # Statistical tests
    
    # Visualisation
    "matplotlib>=3.8",
    "networkx>=3.2",          # Citation graph + topology
    
    # CLI + Utils
    "click>=8.1",             # CLI framework
    "rich>=13.7",             # Pretty terminal output
    "pyyaml>=6.0",            # Config files
]

[project.scripts]
rp = "research_pilot.cli:cli"
```
