export interface Paper {
  unique_id?: string
  title: string
  authors: string[]
  year: number
  doi?: string | null
  arxiv_id?: string | null
  semantic_scholar_id?: string | null
  abstract: string
  venue?: string | null
  venue_type?: string | null
  url?: string | null
  pdf_url?: string | null
  arxiv_url?: string | null
  s2_url?: string | null
  methods: string[]
  problems: string[]
  datasets: string[]
  domain: string
  keywords: string[]
  citation_count: number
  influential_citation_count: number
  citation_velocity: number
  sources: Record<string, string>
  bibtex_key: string
  bibtex_entry: string
  summary: string
  relevance_score: number
  classification_source: string
  classification_confidence: number
  discovered_at: string
}

export interface ProjectStats {
  total_papers: number
  classified_papers: number
  unclassified_papers: number
  sessions: number
  by_domain: Record<string, number>
}

export interface Project {
  id: string
  name: string
  topic: string
  created_at: string
  stats: ProjectStats
}

export interface StreamMessage {
  type: 'ready' | 'status' | 'paper' | 'progress' | 'analysis_field' | 'model' | 'result' | 'error' | 'done' | 'echo'
    | 'code' | 'token' | 'queries' | 'taxonomy' | 'classification_progress' | 'matrix' | 'trends' | 'idea'
    | 'plan_section' | 'bibtex_entry' | 'stage'
    | 'paper_found' | 'classified' | 'matrix_init' | 'matrix_update' | 'log' | 'pipeline_counter' | 'validation_error'
  data: unknown
}

export interface ExperimentEvent {
  id: string
  type: 'experiment'
  task: string
  timestamp: string
  success: boolean
  metrics: Record<string, number>
  notes: string
}

export interface MatrixData {
  methods: string[]
  problems: string[]
  cells: Array<{ method: string; problem: string; count: number }>
}

export interface TrendData {
  topic: string
  status: 'exploding' | 'trending' | 'stable' | 'emerging' | 'declining' | 'inactive'
  acceleration: number
  total_papers: number
  avg_citations: number
  sample_papers?: Array<{ title: string; arxiv_url?: string | null; s2_url?: string | null }>
}

export interface IdeaScore {
  score: number
  reasoning: string
}

export interface IdeaBrief {
  rank: number
  method: string
  problem: string
  title: string
  // Rich fields from new per-gap pipeline
  research_questions?: string[]
  method_sketch?: string
  novelty_argument?: string
  nearest_papers: string[]
  main_risk?: string
  first_experiment?: string
  // Scores — new pipeline returns objects, old history returns numbers
  novelty: IdeaScore | number
  feasibility: IdeaScore | number
  impact: IdeaScore | number
  composite: number
  // Legacy fields (kept for history compatibility)
  abstract_sketch?: string
  why?: string
  pitfall?: string
}

export interface PaperAnalysis {
  problem: string
  method: string
  results: string
  contributions: string
  limitations: string
  gaps: string
  relevance: string
  related_papers: string
  summary: string
  text_preview: string
  filepath: string
  filename?: string
}

export interface UploadedFile {
  filename: string
  filepath: string
  size: number
}

// Result summaries (list endpoints)
export interface ScoutSummary {
  id: string
  domain: string
  topics: string[]
  timestamp: string
  paper_count: number
  gap_count: number
}

export interface SearchSummary {
  id: string
  query: string
  timestamp: string
  paper_count: number
}

export interface ExperimentSummary {
  id: string
  task: string
  timestamp: string
  success: boolean
  metrics: Record<string, number>
}

export interface AnalysisSummary {
  filename: string
  timestamp: string
  model: string
  problem: string
}

// Full results (detail endpoints)
export interface ScoutResult extends ScoutSummary {
  queries: string[]
  taxonomy: { methods: string[]; problems: string[] }
  papers: Paper[]
  matrix: MatrixData
  trends: TrendData[]
  ideas: IdeaBrief[]
}

export interface SearchResult extends SearchSummary {
  papers: Paper[]
}

export interface ExperimentResult extends ExperimentSummary {
  code: string
  output: string[]
  notes: string
}

export interface AnalysisResult extends PaperAnalysis {
  filename: string
  timestamp: string
  model: string
}

// Research plan
export interface ResearchPlan {
  id: string
  scout_id: string
  idea_index: number
  idea_title: string
  timestamp: string
  research_questions: string[]
  hypotheses: Array<{ rq_index: number; hypothesis: string }>
  experiment_designs: Array<{
    rq_index: number
    what_to_build: string
    data: string
    metrics: string
    baseline: string
    tools: string
    time_estimate: string
  }>
  methodology: { approach: string; reason: string }
  datasets: Array<{ name: string; description: string; url: string }>
  threats: string[]
  timeline: Array<{ period: string; task: string }>
  reading_list: Array<{ title: string; reason: string }>
}

export interface LogEntry {
  level: 'success' | 'info' | 'warn' | 'error' | 'debug'
  message: string
}

export interface PipelineCounter {
  raw: number
  unique: number
  classified: number
}

export interface ClassifiedEntry {
  title: string
  method: string | null
  problem: string | null
  straggler: boolean
}

export interface MatrixCell {
  method: string
  problem: string
  count: number
}
