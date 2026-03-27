import { useState } from 'react'
import { FileText, Upload, Clipboard, Play, Loader2 } from 'lucide-react'
import PaperGraphViz from '../components/PaperGraphViz'
import { Card } from '../components/ui/Card'
import { Accordion } from '../components/ui/Accordion'
import { ScoreBar } from '../components/ui/ScoreBar'
import { DataTable, Column } from '../components/ui/DataTable'
import { StatusBadge, NumericLevel } from '../components/ui/StatusBadge'

interface CriticReport {
  paper_title: string
  paper_year: number
  limitations: { title: string; description: string; category: string; severity: number; evidence: string; suggested_fix: string }[]
  future_work: { idea: string; type: string; expected_impact: number; difficulty: number; rationale: string }[]
  similar_papers: { paper_name: string; what_this_paper_does_better: string; what_it_does_worse: string; missing_ideas_from_other: string; relative_novelty: number }[]
  gap_cells_opened: { opportunity: string; difficulty: number; impact: number }[]
  overall_assessment: string
  improvement_priority: string[]
  novelty_score: number
  calls_used: number
  cache_hits: number
  claims_vs_evidence: { claim: string; evidence: string; confidence: number; verdict: string }[]
  red_flags: { flag_type: string; description: string; severity: number; location: string }[]
  multi_agent_review: { harsh_critic: string; optimistic_reviewer: string; industry_reviewer: string } | null
  novelty_radar: { keyword_overlap_score: number; method_similarity_score: number; dataset_overlap_score: number; uniqueness_score: number; breakdown: { shared_keywords: string[]; unique_keywords: string[] } } | null
  avg_red_flag_severity: number
  max_red_flag_severity: number
  paper_graph: {
    nodes: { paper_id: string; title: string; year: number; role: string }[]
    edges: { source: string; target: string; weight: number; edge_type: string }[]
    most_similar: string
    isolated: string[]
  } | null
}

export default function PaperCritic() {
  const [activeTab, setActiveTab] = useState<'arxiv' | 'pdf' | 'text'>('arxiv')
  const [inputValue, setInputValue] = useState('')
  const [sourceType, setSourceType] = useState<'arxiv' | 'doi'>('arxiv')
  const [uploadedFile, setUploadedFile] = useState<File | null>(null)
  const [loading, setLoading] = useState(false)
  const [report, setReport] = useState<CriticReport | null>(null)
  const [error, setError] = useState<string | null>(null)

  const runCritic = async () => {
    if (!inputValue.trim()) return
    
    setLoading(true)
    setError(null)
    setReport(null)

    try {
      let sourceValue = inputValue
      let sourceTypeFinal = activeTab

      if (activeTab === 'pdf' && uploadedFile) {
        const formData = new FormData()
        formData.append('file', uploadedFile)
        
        const uploadRes = await fetch('/api/critic/upload-pdf', {
          method: 'POST',
          body: formData,
        })
        
        if (!uploadRes.ok) {
          throw new Error('Failed to upload PDF')
        }
        
        const uploadData = await uploadRes.json()
        sourceValue = uploadData.file_path
        sourceTypeFinal = 'pdf'
      }

      const res = await fetch('/api/critic/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          source_type: sourceTypeFinal,
          source_value: sourceValue,
        }),
      })
      
      if (!res.ok) {
        const errData = await res.json()
        throw new Error(errData.detail || 'Failed to run critic')
      }
      
      const data = await res.json()
      setReport(data)
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : 'Failed to run critic'
      setError(msg)
    } finally {
      setLoading(false)
    }
  }

  const redFlagsCols: Column<any>[] = [
    { key: 'severity', header: 'Severity', render: r => <StatusBadge level={r.severity as NumericLevel} /> },
    { key: 'flag_type', header: 'Type', render: r => r.flag_type.replace(/_/g, ' ').replace(/\b\w/g, (c: string) => c.toUpperCase()) },
    { key: 'description', header: 'Description' },
    { key: 'location', header: 'Location' }
  ];

  const limitationsCols: Column<any>[] = [
    { key: 'severity', header: 'Severity', render: r => <StatusBadge level={r.severity as NumericLevel} /> },
    { key: 'category', header: 'Category' },
    { key: 'title', header: 'Title', render: r => <span className="font-medium text-primary">{r.title}</span> },
    { key: 'description', header: 'Description' },
    { key: 'suggested_fix', header: 'Fix' }
  ];

  const futureWorkCols: Column<any>[] = [
    { key: 'impact_diff', header: 'Impact / Difficulty', render: r => <div className="flex gap-2"><StatusBadge level={r.expected_impact as NumericLevel} /><span className="text-border">/</span><StatusBadge level={r.difficulty as NumericLevel} /></div> },
    { key: 'type', header: 'Type', render: r => <span className="font-mono text-xs">{r.type}</span> },
    { key: 'idea', header: 'Idea', render: r => <span className="font-medium text-primary">{r.idea}</span> },
    { key: 'rationale', header: 'Rationale' }
  ];

  const similarPapersCols: Column<any>[] = [
    { key: 'paper', header: 'Paper', render: r => <span className="font-medium text-primary">{r.paper_name}</span> },
    { key: 'better', header: 'Better At', render: r => r.what_this_paper_does_better },
    { key: 'worse', header: 'Worse At', render: r => r.what_it_does_worse },
    { key: 'missing', header: 'Missing Ideas', render: r => r.missing_ideas_from_other },
    { key: 'novelty', header: 'Novelty', render: r => <div className="w-16"><ScoreBar value={r.relative_novelty / 5} label="" /></div> }
  ];

  return (
    <div className="max-w-[1200px] mx-auto px-6 py-8 pb-32">
      <div className="mb-8 pl-1">
        <h1 className="font-mono text-xl font-bold text-primary tracking-wide">Paper Critic</h1>
        <p className="text-secondary text-sm mt-1">Multi-agent critical review of research claims</p>
      </div>

      <Card className="mb-8 animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '0ms' }}>
        <div className="flex gap-6 mb-6 border-b border-bg-border">
          {[
            { key: 'arxiv', label: 'arXiv / DOI', icon: FileText },
            { key: 'pdf', label: 'Upload PDF', icon: Upload },
            { key: 'text', label: 'Paste Text', icon: Clipboard },
          ].map(t => (
            <button
              key={t.key}
              onClick={() => { setActiveTab(t.key as typeof activeTab); setInputValue(''); setUploadedFile(null) }}
              className={`flex items-center gap-2 pb-3 font-mono text-sm transition-colors border-b-2 ${
                activeTab === t.key 
                  ? 'border-accent-indigo text-primary' 
                  : 'border-transparent text-secondary hover:text-primary'
              }`}
            >
              <t.icon className="w-4 h-4" />
              {t.label}
            </button>
          ))}
        </div>

        {activeTab === 'arxiv' && (
          <div className="flex flex-col sm:flex-row gap-3">
            <input
              value={inputValue}
              onChange={e => setInputValue(e.target.value)}
              placeholder="e.g. 2401.12345 or 10.1109/..."
              className="flex-1 px-4 py-2.5 rounded-[4px] border border-bg-border bg-base text-primary font-mono text-sm focus:outline-none focus:border-accent-indigo transition-colors placeholder:text-muted"
            />
            <select
              value={sourceType}
              onChange={e => setSourceType(e.target.value as typeof sourceType)}
              className="px-4 py-2.5 rounded-[4px] border border-bg-border bg-base text-primary font-mono text-sm focus:outline-none focus:border-accent-indigo"
            >
              <option value="arxiv">arXiv</option>
              <option value="doi">DOI</option>
            </select>
          </div>
        )}

        {activeTab === 'pdf' && (
          <div>
            <input
              type="file"
              accept=".pdf"
              id="pdf-upload"
              className="hidden"
              onChange={async (e) => {
                const file = e.target.files?.[0]
                if (file) {
                  setUploadedFile(file)
                  setInputValue(file.name)
                }
              }}
            />
            <label
              htmlFor="pdf-upload"
              className="flex flex-col items-center justify-center p-12 border-2 border-dashed border-bg-border bg-base hover:bg-elevated rounded-[6px] cursor-pointer transition-colors duration-200 group"
            >
              <Upload className="w-8 h-8 text-secondary group-hover:text-primary mb-3 transition-colors" />
              <span className="text-secondary font-mono text-sm group-hover:text-primary transition-colors">
                {uploadedFile ? 'Change PDF' : 'Click to upload PDF'}
              </span>
              {uploadedFile && (
                <span className="text-accent-green font-mono text-xs mt-2 truncate max-w-xs bg-[rgba(16,185,129,0.1)] px-3 py-1 rounded">
                  {uploadedFile.name}
                </span>
              )}
            </label>
          </div>
        )}

        {activeTab === 'text' && (
          <textarea
            value={inputValue}
            onChange={e => setInputValue(e.target.value)}
            placeholder="Paste abstract or full text..."
            className="w-full px-4 py-3 rounded-[4px] border border-bg-border bg-base text-primary shadow-inner font-mono text-sm min-h-[150px] focus:outline-none focus:border-accent-indigo transition-colors resize-y placeholder:text-muted"
          />
        )}

        <button
          onClick={runCritic}
          disabled={loading || (activeTab === 'pdf' ? !uploadedFile : !inputValue.trim())}
          className={`flex items-center gap-2 mt-6 px-6 py-2.5 rounded-[4px] font-mono text-sm font-semibold transition-all duration-150
            ${loading || (activeTab === 'pdf' ? !uploadedFile : !inputValue.trim())
              ? 'bg-elevated text-muted cursor-not-allowed'
              : 'bg-accent-indigo text-white hover:brightness-110 active:scale-[0.98]'
            }
          `}
        >
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
          {loading ? 'ANALYSING...' : 'RUN CRITIC'}
        </button>
      </Card>

      {error && (
        <Card className="mb-8 border-accent-red bg-[rgba(239,68,68,0.05)]! shadow-none">
          <div className="flex flex-col py-1">
            <span className="text-accent-red font-mono text-xs uppercase tracking-widest font-bold mb-2">Error</span>
            <span className="text-accent-red text-sm">{error}</span>
          </div>
        </Card>
      )}

      {report && (
        <div className="flex flex-col">
          <div className="animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '100ms', opacity: 0 }}>
            <Accordion title="Quick Assessment" defaultOpen={true}>
              <div className="flex flex-col md:flex-row md:items-start gap-8 p-1 mb-2">
                <div className="flex-1">
                  <div className="flex items-baseline gap-3 mb-4">
                    <h2 className="text-lg font-bold text-primary font-mono">{report.paper_title}</h2>
                    <span className="text-muted font-mono text-sm">{report.paper_year}</span>
                  </div>
                  <p className="text-secondary leading-relaxed mb-6">{report.overall_assessment}</p>
                  
                  {report.improvement_priority.length > 0 && (
                    <div className="bg-base border border-bg-border rounded-[6px] p-5">
                      <h4 className="font-mono text-xs text-muted uppercase tracking-widest mb-4">Priority Improvements</h4>
                      <ol className="space-y-3 list-none p-0 m-0">
                        {report.improvement_priority.map((p, i) => (
                          <li key={i} className="flex gap-3 text-secondary text-sm">
                            <span className="text-accent-indigo font-mono font-bold shrink-0">{i + 1}.</span>
                            <span className="leading-snug">{p}</span>
                          </li>
                        ))}
                      </ol>
                    </div>
                  )}
                </div>
                
                <div className="w-full md:w-64 shrink-0 bg-base p-5 rounded-[6px] border border-bg-border">
                  <ScoreBar label="NOVELTY SCORE" value={report.novelty_score} className="mb-4" />
                  <div className="text-xs text-muted font-mono pt-4 border-t border-bg-border">
                    <div>Calls: <span className="text-primary">{report.calls_used}</span></div>
                    <div>Cache: <span className="text-primary">{report.cache_hits}</span></div>
                  </div>
                </div>
              </div>
            </Accordion>
          </div>

          {report.claims_vs_evidence && report.claims_vs_evidence.length > 0 && (
            <div className="animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '200ms', opacity: 0 }}>
              <Accordion title="Claims vs Evidence" count={report.claims_vs_evidence.length}>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pb-2 pt-1">
                  {[...report.claims_vs_evidence]
                    .sort((a, b) => {
                      const order: Record<string, number> = { unsupported: 0, partial: 1, supported: 2 }
                      return (order[a.verdict] ?? 3) - (order[b.verdict] ?? 3)
                    })
                    .map((claim, i) => {
                      let borderClass = 'border-l-accent-red';
                      if (claim.verdict === 'supported') borderClass = 'border-l-accent-green';
                      else if (claim.verdict === 'partial') borderClass = 'border-l-accent-amber';
                      
                      return (
                        <div key={i} className={`rounded-[6px] border border-bg-border border-l-[3px] ${borderClass} bg-base overflow-hidden flex flex-col`}>
                          <div className="p-4 flex-1">
                            <div className="font-medium text-primary text-sm mb-3 leading-snug">{claim.claim}</div>
                            <div className="text-xs italic text-secondary bg-elevated p-3 rounded-[4px] border border-bg-border leading-relaxed">
                              "{claim.evidence}"
                            </div>
                          </div>
                          <div className="bg-elevated px-4 py-3 border-t border-bg-border flex items-center justify-between">
                            <StatusBadge verdict={claim.verdict as any} />
                            <div className="w-24">
                              <ScoreBar label="CONF" value={claim.confidence} variant="auto" />
                            </div>
                          </div>
                        </div>
                      )
                    })}
                </div>
              </Accordion>
            </div>
          )}

          {report.red_flags && report.red_flags.length > 0 && (
            <div className="animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '300ms', opacity: 0 }}>
              <Accordion title="Red Flags" count={report.red_flags.length}>
                <div className="mb-3 flex gap-6 px-1">
                  <div className="text-xs font-mono text-muted">AVG SEVERITY: <span className="text-primary">{report.avg_red_flag_severity.toFixed(1)}/5</span></div>
                  <div className="text-xs font-mono text-muted">WORST: <span className="text-accent-red font-bold">{report.max_red_flag_severity}/5</span></div>
                </div>
                <DataTable 
                  columns={redFlagsCols} 
                  rows={[...report.red_flags].sort((a, b) => b.severity - a.severity)} 
                />
              </Accordion>
            </div>
          )}

          {report.multi_agent_review && (
            <div className="animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '400ms', opacity: 0 }}>
              <Accordion title="Multi-Agent Review Panel">
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 pb-2 pt-1">
                  <div className="bg-base border border-bg-border border-l-[3px] border-l-accent-red rounded-[6px] p-5">
                    <h4 className="font-mono text-xs font-bold text-accent-red uppercase tracking-widest mb-4">🔴 Reviewer 2 (Harsh)</h4>
                    <p className="text-secondary text-sm leading-relaxed">{report.multi_agent_review.harsh_critic}</p>
                  </div>
                  <div className="bg-base border border-bg-border border-l-[3px] border-l-accent-green rounded-[6px] p-5">
                    <h4 className="font-mono text-xs font-bold text-accent-green uppercase tracking-widest mb-4">🟢 Champion</h4>
                    <p className="text-secondary text-sm leading-relaxed">{report.multi_agent_review.optimistic_reviewer}</p>
                  </div>
                  <div className="bg-base border border-bg-border border-l-[3px] border-l-muted rounded-[6px] p-5">
                    <h4 className="font-mono text-xs font-bold text-muted uppercase tracking-widest mb-4">🏭 Industry Refereee</h4>
                    <p className="text-secondary text-sm leading-relaxed">{report.multi_agent_review.industry_reviewer}</p>
                  </div>
                </div>
              </Accordion>
            </div>
          )}

          {report.novelty_radar && (
            <div className="animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '500ms', opacity: 0 }}>
              <Accordion title="Novelty Radar">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-8 p-6 bg-base border border-bg-border rounded-[6px]">
                  <div className="flex flex-col gap-6">
                    <ScoreBar label="KEYWORD OVERLAP" value={report.novelty_radar.keyword_overlap_score} variant="warning" />
                    <ScoreBar label="METHOD SIMILARITY" value={report.novelty_radar.method_similarity_score} variant="warning" />
                    <ScoreBar label="DATASET OVERLAP" value={report.novelty_radar.dataset_overlap_score} variant="warning" />
                    <div className="pt-4 mt-2 border-t border-bg-border">
                      <ScoreBar label="OVERALL UNIQUENESS" value={report.novelty_radar.uniqueness_score} variant="success" />
                    </div>
                  </div>
                  <div className="pt-1">
                    <h4 className="font-mono text-xs text-muted uppercase tracking-widest mb-4">Keyword Insight</h4>
                    <div className="mb-5">
                      <div className="text-xs text-primary font-medium mb-3">Unique to this paper:</div>
                      <div className="flex flex-wrap gap-2">
                        {report.novelty_radar.breakdown.unique_keywords.slice(0, 10).map((kw, i) => (
                          <span key={i} className="px-2 py-1 bg-[rgba(16,185,129,0.1)] text-accent-green border border-[rgba(16,185,129,0.2)] rounded-[4px] text-xs font-mono">{kw}</span>
                        ))}
                      </div>
                    </div>
                    <div>
                      <div className="text-xs text-primary font-medium mb-3">Shared with related work:</div>
                      <div className="flex flex-wrap gap-2">
                        {report.novelty_radar.breakdown.shared_keywords.slice(0, 10).map((kw, i) => (
                          <span key={i} className="px-2 py-1 bg-elevated text-secondary border border-bg-border rounded-[4px] text-xs font-mono">{kw}</span>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              </Accordion>
            </div>
          )}

          {report.limitations.length > 0 && (
            <div className="animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '600ms', opacity: 0 }}>
              <Accordion title="Hidden Limitations" count={report.limitations.length}>
                <DataTable 
                  columns={limitationsCols} 
                  rows={[...report.limitations].sort((a, b) => b.severity - a.severity)} 
                />
              </Accordion>
            </div>
          )}

          {report.similar_papers.length > 0 && (
            <div className="animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '700ms', opacity: 0 }}>
              <Accordion title="Comparative Analysis" count={report.similar_papers.length}>
                <DataTable columns={similarPapersCols} rows={report.similar_papers} />
              </Accordion>
            </div>
          )}

          {report.future_work.length > 0 && (
             <div className="animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '800ms', opacity: 0 }}>
              <Accordion title="Future Work & Gaps" count={report.future_work.length}>
                <DataTable columns={futureWorkCols} rows={report.future_work} />
              </Accordion>
            </div>
          )}

          {report.paper_graph && report.paper_graph.nodes.length >= 1 && (
            <div className="animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '900ms', opacity: 0 }}>
              <Accordion title="Paper Similarity Graph">
                {report.paper_graph.nodes.length === 1 ? (
                  <div className="py-12 bg-base border border-bg-border rounded-[6px] text-center">
                    <p className="text-muted text-sm font-mono">
                      No highly similar papers found — sparse area of literature.
                    </p>
                  </div>
                ) : (
                  <div className="h-[500px] w-full bg-base rounded-[6px] border border-bg-border overflow-hidden">
                    <PaperGraphViz data={report.paper_graph} />
                  </div>
                )}
              </Accordion>
            </div>
          )}

        </div>
      )}
    </div>
  )
}