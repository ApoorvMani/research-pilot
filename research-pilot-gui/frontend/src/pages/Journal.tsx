import { useState, useEffect, Fragment } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { SkeletonList } from '../components/Skeleton'
import { Card } from '../components/ui/Card'
import { ChevronDown, ChevronUp, FileCode2, BookOpen, AlertTriangle, FlaskConical, History } from 'lucide-react'

function timeAgo(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime()
  const secs = Math.floor(diff / 1000)
  if (secs < 60) return `${secs}s ago`
  const mins = Math.floor(secs / 60)
  if (mins < 60) return `${mins}m ago`
  const hrs = Math.floor(mins / 60)
  if (hrs < 24) return `${hrs}h ago`
  const days = Math.floor(hrs / 24)
  return `${days}d ago`
}

const EVENT_TYPE_STYLES: Record<string, { label: string; color: string; bg: string }> = {
  action:     { label: 'ACTION',     color: 'text-accent-indigo', bg: 'bg-[rgba(99,102,241,0.1)] border-[rgba(99,102,241,0.2)]' },
  problem:    { label: 'PROBLEM',    color: 'text-accent-red',    bg: 'bg-[rgba(239,68,68,0.1)] border-[rgba(239,68,68,0.2)]' },
  decision:   { label: 'DECISION',   color: 'text-accent-amber',  bg: 'bg-[rgba(245,158,11,0.1)] border-[rgba(245,158,11,0.2)]' },
  experiment: { label: 'EXPERIMENT', color: 'text-accent-green',  bg: 'bg-[rgba(16,185,129,0.1)] border-[rgba(16,185,129,0.2)]' },
  scout:      { label: 'SCOUT',      color: 'text-accent-green',  bg: 'bg-[rgba(16,185,129,0.1)] border-[rgba(16,185,129,0.2)]' },
  paper:      { label: 'PAPER',      color: 'text-accent-indigo', bg: 'bg-[rgba(99,102,241,0.1)] border-[rgba(99,102,241,0.2)]' },
  writing:    { label: 'WRITING',    color: 'text-accent-amber',  bg: 'bg-[rgba(245,158,11,0.1)] border-[rgba(245,158,11,0.2)]' },
}

function TypeBadge({ type }: { type: string }) {
  const { label, color, bg } = EVENT_TYPE_STYLES[type] ?? { label: type.toUpperCase(), color: 'text-muted', bg: 'bg-elevated border-bg-border' }
  return (
    <span className={`font-mono text-[10px] font-bold px-2 py-0.5 border rounded-[4px] uppercase tracking-widest ${color} ${bg}`}>
      {label}
    </span>
  )
}

function EventsTab() {
  const [events, setEvents] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [activeFilters, setActiveFilters] = useState<Set<string>>(new Set())
  const [expanded, setExpanded] = useState<string | null>(null)

  useEffect(() => {
    fetch('/api/journal/events')
      .then(r => r.json())
      .then(data => { setEvents(data); setLoading(false) })
      .catch(() => setLoading(false))
  }, [])

  const allTypes = [...new Set(events.map(e => e.type))]

  const toggleFilter = (t: string) =>
    setActiveFilters(prev => {
      const next = new Set(prev)
      next.has(t) ? next.delete(t) : next.add(t)
      return next
    })

  const filtered = activeFilters.size > 0
    ? events.filter(e => activeFilters.has(e.type))
    : events

  if (loading) return <SkeletonList rows={8} rowHeight={44} />

  return (
    <div className="flex flex-col gap-6 animate-[fadeSlideIn_200ms_ease-out_forwards]">
      {allTypes.length > 0 && (
        <div className="flex gap-2 flex-wrap items-center bg-surface px-4 py-3 rounded-[6px] border border-bg-border">
          <span className="text-secondary font-mono text-xs uppercase tracking-widest mr-2">Filter By:</span>
          {allTypes.map(t => {
            const active = activeFilters.has(t)
            return (
              <button
                key={t}
                onClick={() => toggleFilter(t)}
                className={`px-3 py-1 text-xs font-mono font-bold uppercase tracking-widest rounded-full transition-all border ${
                  active 
                    ? 'border-accent-indigo bg-[rgba(99,102,241,0.1)] text-accent-indigo' 
                    : 'border-bg-border bg-transparent text-muted hover:text-primary hover:border-muted'
                }`}
              >
                {t}
              </button>
            )
          })}
          {activeFilters.size > 0 && (
            <button
              onClick={() => setActiveFilters(new Set())}
              className="px-3 py-1 text-xs font-mono font-bold uppercase tracking-widest text-accent-red hover:underline ml-auto"
            >
              Clear
            </button>
          )}
        </div>
      )}

      {filtered.length === 0 ? (
        <Card className="flex flex-col items-center justify-center p-12 text-center border-dashed">
          <History className="w-10 h-10 text-muted mb-4 opacity-50" />
          <p className="text-sm font-mono text-secondary">No events matching filters. Run interactions to generate logs.</p>
        </Card>
      ) : (
        <Card className="p-0 overflow-hidden">
          <table className="w-full border-collapse">
            <thead className="bg-elevated border-b border-bg-border">
              <tr>
                {['Time', 'Type', 'Summary'].map(h => (
                  <th key={h} className="px-4 py-3 text-left text-xs font-mono font-semibold text-muted uppercase tracking-widest">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filtered.map((e) => {
                const summary = e.task || e.domain || e.summary || JSON.stringify(e).slice(0, 80)
                const isOpen = expanded === e.id
                return (
                  <Fragment key={e.id}>
                    <tr
                      onClick={() => setExpanded(isOpen ? null : e.id)}
                      className={`cursor-pointer border-b border-bg-border transition-colors ${
                        isOpen ? 'bg-[rgba(99,102,241,0.05)]' : 'hover:bg-elevated bg-base'
                      }`}
                    >
                      <td className="px-4 py-3 text-xs font-mono text-muted whitespace-nowrap">
                        {timeAgo(e.timestamp)}
                      </td>
                      <td className="px-4 py-3">
                        <TypeBadge type={e.type} />
                      </td>
                      <td className="px-4 py-3 text-sm text-primary max-w-[400px] truncate">
                        {summary}
                      </td>
                    </tr>
                    {isOpen && (
                      <tr className="bg-surface border-b border-bg-border">
                        <td colSpan={3} className="px-6 py-4">
                          <pre className="m-0 text-xs font-mono text-secondary whitespace-pre-wrap break-all max-h-[300px] overflow-auto custom-scrollbar">
                            {JSON.stringify(e, null, 2)}
                          </pre>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                )
              })}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  )
}

function NotebookTab() {
  const [content, setContent] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    fetch('/api/journal/markdown')
      .then(r => r.text())
      .then(t => { setContent(t); setLoading(false) })
      .catch(() => { setContent(''); setLoading(false) })
  }, [])

  if (loading) return <SkeletonList rows={10} rowHeight={20} />

  if (!content) {
    return (
      <Card className="flex flex-col items-center justify-center p-16 text-center border-dashed">
        <BookOpen className="w-12 h-12 text-muted mb-4 opacity-50" />
        <p className="text-sm font-mono text-secondary">No lab notebook yet. The Scribe agent writes here during research sessions.</p>
      </Card>
    )
  }

  return (
    <Card className="max-w-[900px] mx-auto p-8 animate-[fadeSlideIn_200ms_ease-out_forwards]">
      <div className="prose prose-invert prose-p:text-secondary prose-headings:text-primary prose-a:text-accent-indigo prose-code:text-accent-amber prose-code:bg-elevated prose-code:px-1 prose-code:py-0.5 prose-code:rounded max-w-none text-sm leading-relaxed">
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
      </div>
    </Card>
  )
}

function ProblemsTab() {
  const [problems, setProblems] = useState<any[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    fetch('/api/journal/events?type=problem')
      .then(r => r.json())
      .then(d => { setProblems(d); setLoading(false) })
      .catch(() => setLoading(false))
  }, [])

  if (loading) return <SkeletonList rows={5} rowHeight={80} />

  if (problems.length === 0) {
    return (
      <Card className="flex flex-col items-center justify-center p-16 text-center border-dashed border-accent-green bg-[rgba(16,185,129,0.05)]">
        <div className="w-12 h-12 rounded-full border-2 border-accent-green text-accent-green flex items-center justify-center text-xl mb-4 font-bold font-mono">✓</div>
        <p className="text-sm font-mono text-accent-green">No problems logged — system operating normally.</p>
      </Card>
    )
  }

  return (
    <div className="flex flex-col gap-4 animate-[fadeSlideIn_200ms_ease-out_forwards]">
      {problems.map((p, i) => (
        <Card key={i} className="border-l-[3px] border-l-accent-red">
          <div className="text-sm font-bold text-accent-red mb-4 break-words">
            {p.error || p.message || p.task || 'Unspecified error'}
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm text-secondary">
            {p.agent && <div><span className="font-mono text-xs uppercase tracking-widest text-muted block mb-1">Agent</span> {p.agent}</div>}
            {p.tried && <div><span className="font-mono text-xs uppercase tracking-widest text-muted block mb-1">Tried</span> {p.tried}</div>}
            {p.fix && <div><span className="font-mono text-xs uppercase tracking-widest text-muted block mb-1">Fix</span> {p.fix}</div>}
            <div>
              <span className="font-mono text-xs uppercase tracking-widest text-muted block mb-1">Status</span>
              {p.resolved ? <span className="text-accent-green font-bold text-xs uppercase tracking-wider">✓ Resolved</span> : <span className="text-accent-red font-bold text-xs uppercase tracking-wider">✗ Unresolved</span>}
            </div>
          </div>
          <div className="text-xs font-mono text-muted mt-4 pt-4 border-t border-bg-border">
            {timeAgo(p.timestamp)}
          </div>
        </Card>
      ))}
    </div>
  )
}

function ExperimentsTab() {
  const [experiments, setExperiments] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [expanded, setExpanded] = useState<string | null>(null)

  useEffect(() => {
    fetch('/api/journal/events?type=experiment')
      .then(r => r.json())
      .then(d => { setExperiments(d); setLoading(false) })
      .catch(() => setLoading(false))
  }, [])

  if (loading) return <SkeletonList rows={6} rowHeight={60} />

  if (experiments.length === 0) {
    return (
      <Card className="flex flex-col items-center justify-center p-16 text-center border-dashed">
        <FlaskConical className="w-12 h-12 text-muted mb-4 opacity-50" />
        <p className="text-sm font-mono text-secondary">No experiments yet. Run an experiment on the BUILD dashboard.</p>
      </Card>
    )
  }

  return (
    <div className="flex flex-col gap-4 animate-[fadeSlideIn_200ms_ease-out_forwards]">
      {experiments.map((e) => {
        const isOpen = expanded === e.id
        const isSuccess = e.success
        
        return (
          <Card key={e.id} className="p-0 overflow-hidden">
            <button
              onClick={() => setExpanded(isOpen ? null : e.id)}
              className="w-full px-5 py-4 bg-base hover:bg-elevated border-none cursor-pointer flex items-center gap-4 text-left transition-colors"
            >
              <div className={`shrink-0 px-2 py-1 text-[10px] font-mono font-bold rounded-[4px] uppercase tracking-widest border ${
                isSuccess 
                  ? 'bg-[rgba(16,185,129,0.1)] text-accent-green border-[rgba(16,185,129,0.3)]' 
                  : 'bg-[rgba(239,68,68,0.1)] text-accent-red border-[rgba(239,68,68,0.3)]'
              }`}>
                {isSuccess ? 'SUCCESS' : 'FAILED'}
              </div>
              <span className="flex-1 text-sm font-semibold text-primary truncate">
                {e.task}
              </span>
              <span className="text-xs font-mono text-muted shrink-0 whitespace-nowrap hidden sm:block">
                {timeAgo(e.timestamp)}
              </span>
              {isOpen ? <ChevronUp className="w-4 h-4 text-muted" /> : <ChevronDown className="w-4 h-4 text-muted" />}
            </button>

            {isOpen && (
              <div className="px-5 py-4 border-t border-bg-border bg-surface flex flex-col gap-6">
                {e.metrics && Object.keys(e.metrics).length > 0 && (
                  <div>
                    <div className="text-xs font-mono font-bold text-muted uppercase tracking-widest mb-3">Metrics</div>
                    <div className="flex flex-wrap gap-3">
                      {Object.entries(e.metrics).map(([k, v]) => (
                        <div key={k} className="px-3 py-2 bg-base border border-bg-border rounded-[4px] text-xs flex items-center gap-2">
                          <span className="text-muted font-mono uppercase">{k}:</span>
                          <span className="text-accent-indigo font-mono font-bold">
                            {typeof v === 'number' ? (Number.isInteger(v as number) ? v : (v as number).toFixed(4)) : String(v)}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                {e.notes && (
                  <div>
                    <div className="text-xs font-mono font-bold text-muted uppercase tracking-widest mb-3">AI Notes</div>
                    <p className="text-sm font-mono leading-relaxed text-secondary p-4 bg-base border border-bg-border rounded-[4px] m-0">
                      {e.notes}
                    </p>
                  </div>
                )}
              </div>
            )}
          </Card>
        )
      })}
    </div>
  )
}

const TABS = [
  { id: 'Events', label: 'EVENT LOG', icon: FileCode2 },
  { id: 'Lab Notebook', label: 'LAB NOTEBOOK', icon: BookOpen },
  { id: 'Problems', label: 'PROBLEMS', icon: AlertTriangle },
  { id: 'Experiments', label: 'EXPERIMENTS', icon: FlaskConical }
] as const

type Tab = typeof TABS[number]['id']

export default function Journal() {
  const [activeTab, setActiveTab] = useState<Tab>('Events')

  return (
    <div className="flex flex-col gap-6 h-full max-w-[1200px] mx-auto px-6 py-8 pb-12 w-full">
      <div className="shrink-0 flex justify-between items-end pl-1 mb-2">
        <div>
          <h1 className="font-mono text-xl font-bold text-primary tracking-wide">Journal</h1>
          <p className="text-secondary text-sm mt-1">Audit log and agent notebook</p>
        </div>
      </div>

      <div className="flex bg-surface border-b border-bg-border overflow-x-auto custom-scrollbar shrink-0">
        {TABS.map(tab => {
          const Icon = tab.icon
          const isActive = activeTab === tab.id
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center gap-2 px-6 py-4 border-none cursor-pointer bg-transparent text-xs font-mono uppercase tracking-widest transition-colors font-bold whitespace-nowrap border-b-[3px] ${
                isActive 
                  ? 'text-accent-indigo border-b-accent-indigo' 
                  : 'text-muted border-b-transparent hover:text-primary'
              }`}
            >
              <Icon className="w-4 h-4" />
              {tab.label}
            </button>
          )
        })}
      </div>

      <div className="flex-1 overflow-auto custom-scrollbar pt-2 pr-1">
        {activeTab === 'Events' && <EventsTab />}
        {activeTab === 'Lab Notebook' && <NotebookTab />}
        {activeTab === 'Problems' && <ProblemsTab />}
        {activeTab === 'Experiments' && <ExperimentsTab />}
      </div>
    </div>
  )
}
