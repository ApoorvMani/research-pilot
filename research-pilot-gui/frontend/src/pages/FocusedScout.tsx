import { useState } from 'react'
import { Loader2, Compass, Lightbulb } from 'lucide-react'
import { Card } from '../components/ui/Card'
import { DataTable, Column } from '../components/ui/DataTable'
import { ScoreBar } from '../components/ui/ScoreBar'

interface FocusedScoutResult {
  mode: string
  anchor: string
  novelty_score: number
  gap_confirmed: boolean
  builds_on_papers: { title: string; year: number; score: number; category: string; reason: string }[]
  missed_papers: { title: string; year: number; score: number; category: string; reason: string }[]
  future_work_papers: { title: string; year: number; score: number; category: string; reason: string }[]
  related_papers: { title: string; year: number; score: number }[]
  nearest_3: { title: string; year: number; score: number }[]
  summary: string
  queries_run: string[]
  calls_used: number
  cache_hits: number
}

export default function FocusedScout() {
  const [mode, setMode] = useState<'focused_paper' | 'focused_idea'>('focused_paper')
  const [inputValue, setInputValue] = useState('')
  const [anchorType, setAnchorType] = useState<'arxiv' | 'doi' | 'title'>('arxiv')
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<FocusedScoutResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [activeTab, setActiveTab] = useState<'builds' | 'missed' | 'future'>('builds')

  const runScout = async () => {
    setLoading(true)
    setError(null)
    setResult(null)

    try {
      const res = await fetch('/api/scout/focused', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          mode,
          anchor: inputValue,
          anchor_type: mode === 'focused_paper' ? anchorType : undefined,
        }),
      })
      const data = await res.json()
      setResult(data)
    } catch (e: any) {
      setError(e.message || 'Failed to run focused scout')
    } finally {
      setLoading(false)
    }
  }

  const paperCols: Column<any>[] = [
    { key: 'title', header: 'Title', render: r => <span className="font-medium text-primary">{r.title}</span> },
    { key: 'year', header: 'Year', render: r => <span className="text-secondary">{r.year}</span> },
    { key: 'score', header: 'Score', render: r => <div className="w-16"><ScoreBar value={r.score ?? 0} label="" /></div> },
  ];

  return (
    <div className="max-w-[1200px] mx-auto px-6 py-8 pb-32">
      <div className="mb-8 pl-1">
        <h1 className="font-mono text-xl font-bold text-primary tracking-wide">Focused Scout</h1>
        <p className="text-secondary text-sm mt-1">Deep-dive literature search and gap analysis</p>
      </div>

      <Card className="mb-8 animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '0ms' }}>
        <div className="flex gap-4 mb-6">
          <button
            onClick={() => setMode('focused_paper')}
            className={`flex items-center gap-2 px-5 py-2 rounded-full font-mono text-xs font-semibold transition-colors duration-150 ${
              mode === 'focused_paper' 
                ? 'bg-accent-indigo text-white' 
                : 'bg-elevated text-secondary hover:text-primary'
            }`}
          >
            <Compass className="w-4 h-4" />
            ANCHOR TO PAPER
          </button>
          <button
            onClick={() => setMode('focused_idea')}
            className={`flex items-center gap-2 px-5 py-2 rounded-full font-mono text-xs font-semibold transition-colors duration-150 ${
              mode === 'focused_idea' 
                ? 'bg-accent-indigo text-white' 
                : 'bg-elevated text-secondary hover:text-primary'
            }`}
          >
            <Lightbulb className="w-4 h-4" />
            ANCHOR TO IDEA
          </button>
        </div>

        {mode === 'focused_paper' ? (
          <div className="flex flex-col sm:flex-row gap-3">
            <input
              value={inputValue}
              onChange={e => setInputValue(e.target.value)}
              placeholder="e.g. 2401.12345 or 10.1109/..."
              className="flex-1 px-4 py-2.5 rounded-[4px] border border-bg-border bg-base text-primary font-mono text-sm focus:outline-none focus:border-accent-indigo transition-colors placeholder:text-muted"
            />
            <select
              value={anchorType}
              onChange={e => setAnchorType(e.target.value as any)}
              className="px-4 py-2.5 rounded-[4px] border border-bg-border bg-base text-primary font-mono text-sm focus:outline-none focus:border-accent-indigo"
            >
              <option value="arxiv">arXiv</option>
              <option value="doi">DOI</option>
              <option value="title">Title</option>
            </select>
          </div>
        ) : (
          <textarea
            value={inputValue}
            onChange={e => setInputValue(e.target.value)}
            placeholder="Describe your research idea precisely..."
            className="w-full px-4 py-3 rounded-[4px] border border-bg-border bg-base text-primary shadow-inner font-mono text-sm min-h-[100px] focus:outline-none focus:border-accent-indigo transition-colors resize-y placeholder:text-muted"
          />
        )}

        <button
          onClick={runScout}
          disabled={loading || !inputValue.trim()}
          className={`flex items-center gap-2 mt-6 px-6 py-2.5 rounded-[4px] font-mono text-sm font-semibold transition-all duration-150
            ${loading || !inputValue.trim()
              ? 'bg-elevated text-muted cursor-not-allowed'
              : 'bg-accent-indigo text-white hover:brightness-110 active:scale-[0.98]'
            }
          `}
        >
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Compass className="w-4 h-4" />}
          {loading ? 'SEARCHING LITERATURE...' : 'FIND RELATED WORK'}
        </button>
      </Card>

      {error && (
        <Card className="mb-8 border-accent-red bg-[rgba(239,68,68,0.05)] shadow-none">
          <div className="flex flex-col py-1">
            <span className="text-accent-red font-mono text-xs uppercase tracking-widest font-bold mb-2">Error</span>
            <span className="text-accent-red text-sm">{error}</span>
          </div>
        </Card>
      )}

      {result && (
        <div className="flex flex-col gap-6">
          <div className={`p-6 rounded-[6px] border animate-[fadeSlideIn_300ms_ease-out_forwards] ${
            result.gap_confirmed 
              ? 'bg-[rgba(16,185,129,0.1)] border-[#10b981]' 
              : 'bg-[rgba(239,68,68,0.1)] border-[#ef4444]'
          }`} style={{ animationDelay: '100ms', opacity: 0 }}>
            <div className="flex items-center gap-4 mb-4">
              <span className={`text-2xl font-bold font-mono tracking-wide ${
                result.gap_confirmed ? 'text-accent-green' : 'text-accent-red'
              }`}>
                {result.gap_confirmed ? 'GAP CONFIRMED' : 'ALREADY EXISTS'}
              </span>
              <div className="w-48 pt-1">
                <ScoreBar label="NOVELTY SCORE" value={result.novelty_score} />
              </div>
            </div>
            <p className="text-primary leading-relaxed text-sm">{result.summary}</p>
          </div>

          {mode === 'focused_paper' && (result.builds_on_papers.length > 0 || result.missed_papers.length > 0 || result.future_work_papers.length > 0) && (
            <Card className="animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '200ms', opacity: 0 }}>
              <div className="flex gap-6 border-b border-bg-border mb-6">
                {[
                  { key: 'builds', label: 'BUILDS ON', count: result.builds_on_papers.length },
                  { key: 'missed', label: 'MISSED', count: result.missed_papers.length },
                  { key: 'future', label: 'FUTURE WORK', count: result.future_work_papers.length },
                ].map(tab => (
                  <button
                    key={tab.key}
                    onClick={() => setActiveTab(tab.key as any)}
                    className={`pb-3 font-mono text-xs uppercase tracking-widest transition-colors font-semibold border-b-2 ${
                      activeTab === tab.key 
                        ? 'border-accent-indigo text-primary' 
                        : 'border-transparent text-secondary hover:text-primary'
                    }`}
                  >
                    {tab.label} <span className="text-muted">({tab.count})</span>
                  </button>
                ))}
              </div>

              {activeTab === 'builds' && result.builds_on_papers.length > 0 && <DataTable columns={paperCols} rows={result.builds_on_papers} />}
              {activeTab === 'builds' && result.builds_on_papers.length === 0 && <div className="text-center font-mono text-sm text-muted py-8">No papers found for this category.</div>}
              
              {activeTab === 'missed' && result.missed_papers.length > 0 && <DataTable columns={paperCols} rows={result.missed_papers} />}
              {activeTab === 'missed' && result.missed_papers.length === 0 && <div className="text-center font-mono text-sm text-muted py-8">No papers found for this category.</div>}
              
              {activeTab === 'future' && result.future_work_papers.length > 0 && <DataTable columns={paperCols} rows={result.future_work_papers} />}
              {activeTab === 'future' && result.future_work_papers.length === 0 && <div className="text-center font-mono text-sm text-muted py-8">No papers found for this category.</div>}
            </Card>
          )}

          {mode === 'focused_idea' && result.related_papers.length > 0 && (
            <Card className="animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '200ms', opacity: 0 }}>
              <h2 className="font-mono text-sm font-bold text-primary tracking-widest uppercase mb-4">Related Papers</h2>
              <DataTable 
                columns={paperCols} 
                rows={result.related_papers.map(p => ({
                  ...p,
                  highlight: result.nearest_3.some(n => n.title === p.title)
                }))} 
              />
            </Card>
          )}

          <div className="flex items-center justify-center gap-4 text-xs font-mono text-muted mt-8">
            <span>Queries run: <strong className="text-secondary">{result.queries_run.length}</strong></span>
            <span>|</span>
            <span>Model calls: <strong className="text-secondary">{result.calls_used}</strong></span>
            <span>|</span>
            <span>Cache hits: <strong className="text-secondary">{result.cache_hits}</strong></span>
          </div>
        </div>
      )}
    </div>
  )
}