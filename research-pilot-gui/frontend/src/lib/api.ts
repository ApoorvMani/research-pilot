import type {
  Paper, Project, UploadedFile,
  ScoutSummary, ScoutResult,
  SearchSummary, SearchResult,
  ExperimentSummary, ExperimentResult,
  AnalysisSummary, AnalysisResult,
  ResearchPlan,
} from './types'

const BASE = '/api'

export async function getProject(): Promise<Project> {
  const res = await fetch(`${BASE}/project`)
  if (!res.ok) throw new Error(`Failed to fetch project: ${res.statusText}`)
  return res.json()
}

export async function createProject(name: string, topic: string): Promise<Project> {
  const res = await fetch(`${BASE}/project`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, topic }),
  })
  if (!res.ok) throw new Error(`Failed to create project: ${res.statusText}`)
  return res.json()
}

export async function getPapers(query?: string): Promise<Paper[]> {
  const url = query ? `${BASE}/papers?q=${encodeURIComponent(query)}` : `${BASE}/papers`
  const res = await fetch(url)
  if (!res.ok) throw new Error(`Failed to fetch papers: ${res.statusText}`)
  return res.json()
}

export async function uploadPdf(file: File): Promise<UploadedFile> {
  const form = new FormData()
  form.append('file', file)
  const res = await fetch(`${BASE}/papers/upload`, { method: 'POST', body: form })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function listUploadedPdfs(): Promise<UploadedFile[]> {
  const res = await fetch(`${BASE}/papers/files`)
  if (!res.ok) throw new Error(res.statusText)
  return res.json()
}

async function listResults<T>(category: string): Promise<T[]> {
  const res = await fetch(`${BASE}/results/${category}`)
  if (!res.ok) throw new Error(res.statusText)
  return res.json()
}

async function getResult<T>(category: string, id: string): Promise<T> {
  const res = await fetch(`${BASE}/results/${category}/${encodeURIComponent(id)}`)
  if (!res.ok) throw new Error(res.statusText)
  return res.json()
}

export const listScouts    = () => listResults<ScoutSummary>('scouts')
export const getScout      = (id: string) => getResult<ScoutResult>('scouts', id)
export const listSearches  = () => listResults<SearchSummary>('searches')
export const getSearch     = (id: string) => getResult<SearchResult>('searches', id)
export const listExperiments = () => listResults<ExperimentSummary>('experiments')
export const getExperiment = (id: string) => getResult<ExperimentResult>('experiments', id)
export const listAnalyses  = () => listResults<AnalysisSummary>('analyses')
export const getAnalysis   = (stem: string) => getResult<AnalysisResult>('analyses', stem)
export const listPlans     = () => listResults<ResearchPlan>('plans')
export const getPlan       = (id: string) => getResult<ResearchPlan>('plans', id)
