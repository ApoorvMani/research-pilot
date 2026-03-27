import { useState, useEffect, useRef } from 'react'
import { ExternalLink, Search as SearchIcon, Database } from 'lucide-react'
import { useWebSocket } from '../hooks/useWebSocket'
import StreamingOutput from '../components/StreamingOutput'
import { getPapers, listSearches, getSearch } from '../lib/api'
import { useToast } from '../components/Toast'

import { StatusBadge } from '../components/ui/StatusBadge'
import type { Paper, StreamMessage, SearchSummary } from '../lib/types'

type SortKey = 'relevance_score' | 'year' | 'citation_count' | 'title'
type SortDir = 'asc' | 'desc'

function RelevanceBadge({ score }: { score: number }) {
  if (score >= 0.6) return <StatusBadge level={3} /> // High (green)
  if (score >= 0.3) return <StatusBadge level={2} /> // Med (amber)
  return <StatusBadge level={1} /> // Low (muted)
}

export default function PaperSearch() {
  const [query, setQuery] = useState('')
  const [papers, setPapers] = useState<Paper[]>([])
  const [selected, setSelected] = useState<Paper | null>(null)
  const [sortKey, setSortKey] = useState<SortKey>('relevance_score')
  const [sortDir, setSortDir] = useState<SortDir>('desc')
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [searchHistory, setSearchHistory] = useState<SearchSummary[]>([])
  const inputRef = useRef<HTMLInputElement>(null)
  const { toast } = useToast()
  const { connected, messages, streaming, send } = useWebSocket()

  // Pre-populate from DB on mount
  useEffect(() => {
    getPapers().then(setPapers).catch(() => {})
    listSearches().then(setSearchHistory).catch(() => {})

    // Keyboard shortcut: / focuses search, Escape closes drawer
    const onKey = (e: KeyboardEvent) => {
      if (e.key === '/' && document.activeElement?.tagName !== 'INPUT' && document.activeElement?.tagName !== 'TEXTAREA') {
        e.preventDefault()
        inputRef.current?.focus()
      }
      if (e.key === 'Escape') setDrawerOpen(false)
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])

  // Add papers streamed via WebSocket
  useEffect(() => {
    const paperMsgs = messages.filter((m: StreamMessage) => m.type === 'paper')
    if (paperMsgs.length === 0) return
    const latest = paperMsgs[paperMsgs.length - 1].data as Paper
    setPapers(prev => {
      const exists = prev.some(p => p.title === latest.title)
      return exists ? prev : [latest, ...prev]
    })
  }, [messages])

  const handleSearch = () => {
    if (!query.trim() || streaming) return
    setPapers([])
    setSelected(null)
    send({ action: 'find', query })
  }

  const loadPastSearch = async (id: string) => {
    if (!id) return
    try {
      const r = await getSearch(id)
      setPapers(r.papers)
      setQuery(r.query)
    } catch {}
  }

  // Show toast when search completes
  useEffect(() => {
    const done = messages.find((m: StreamMessage) => m.type === 'done')
    if (done && papers.length > 0) toast(`Found ${papers.length} papers`, 'success')
  }, [messages.length])

  const sorted = [...papers].sort((a, b) => {
    const av = a[sortKey] ?? 0
    const bv = b[sortKey] ?? 0
    if (typeof av === 'string' && typeof bv === 'string') {
      return sortDir === 'asc' ? av.localeCompare(bv) : bv.localeCompare(av)
    }
    return sortDir === 'asc' ? (av as number) - (bv as number) : (bv as number) - (av as number)
  })

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir(d => d === 'asc' ? 'desc' : 'asc')
    } else {
      setSortKey(key)
      setSortDir('desc')
    }
  }

  const getColClass = (key: SortKey) => {
    return `px-4 py-3 text-left font-mono text-xs uppercase tracking-widest cursor-pointer select-none transition-colors border-b border-bg-border bg-base hover:bg-elevated ${
      sortKey === key ? 'text-accent-indigo font-bold border-b-2 border-b-accent-indigo' : 'text-muted'
    }`
  }

  return (
    <div className="flex flex-col gap-6 h-full max-w-[1400px] mx-auto px-6 py-8 pb-12 w-full">
      
      <div className="shrink-0 flex justify-between items-end pl-1 mb-2">
        <div>
          <h1 className="font-mono text-xl font-bold text-primary tracking-wide">Literature Database</h1>
          <p className="text-secondary text-sm mt-1">Search arXiv and Semantic Scholar</p>
        </div>
        
        {searchHistory.length > 0 && (
          <select
            defaultValue=""
            onChange={e => loadPastSearch(e.target.value)}
            className="px-4 py-2 bg-base border border-bg-border rounded-[4px] text-primary text-sm font-mono focus:outline-none focus:border-accent-indigo min-w-[200px]"
          >
            <option value="">Recent searches…</option>
            {searchHistory.map(s => (
              <option key={s.id} value={s.id}>
                {s.query} ({s.paper_count} papers)
              </option>
            ))}
          </select>
        )}
      </div>

      <div className="shrink-0 animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '0ms' }}>
        <div className="flex gap-4 items-center">
          <div 
            className={`w-2 h-2 rounded-full shrink-0 ${connected ? 'bg-accent-green shadow-[0_0_8px_rgba(16,185,129,0.5)]' : 'bg-muted'}`} 
            title={connected ? 'Connected' : 'Disconnected'} 
          />
          <div className="flex-1 relative">
            <SearchIcon className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-muted" />
            <input
              ref={inputRef}
              value={query}
              onChange={e => setQuery(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleSearch()}
              placeholder="Search concepts, methods, or authors... (press / to focus)"
              className="w-full pl-11 pr-4 py-3 bg-base border border-bg-border rounded-[4px] text-primary text-sm font-mono focus:outline-none focus:border-accent-indigo transition-all placeholder:text-muted"
            />
          </div>
          <button
            onClick={handleSearch}
            disabled={streaming || !connected}
            className={`px-8 py-3 rounded-[4px] font-mono text-sm font-bold transition-all duration-150 ${
              streaming || !connected
                ? 'bg-elevated text-muted cursor-not-allowed border border-bg-border'
                : 'bg-accent-indigo text-white hover:brightness-110 active:scale-[0.98]'
            }`}
          >
            {streaming ? 'SEARCHING...' : 'SEARCH'}
          </button>
          <button
            onClick={() => setDrawerOpen(o => !o)}
            className="px-4 py-3 bg-elevated border border-bg-border rounded-[4px] text-secondary text-xs font-mono hover:text-primary transition-colors hover:border-accent-indigo"
          >
            {drawerOpen ? 'Hide Output' : 'Show Output'}
          </button>
        </div>
      </div>

      <StreamingOutput
        messages={messages}
        isOpen={drawerOpen}
        onToggle={() => setDrawerOpen(o => !o)}
        title="Search Stream"
      />

      <div className="flex gap-6 flex-1 min-h-0 animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '100ms', opacity: 0 }}>
        {/* Left: Results Table (42%) */}
        <div className="w-[42%] flex flex-col bg-surface border border-bg-border rounded-[6px] overflow-hidden shadow-sm">
          <div className="px-4 py-3 bg-elevated border-b border-bg-border shrink-0 flex items-center justify-between">
            <span className="font-mono text-xs font-bold text-primary uppercase tracking-widest">{papers.length} Papers Found</span>
            <Database className="w-4 h-4 text-muted" />
          </div>
          <div className="flex-1 overflow-auto custom-scrollbar">
            <table className="w-full border-collapse">
              <thead className="sticky top-0 z-10">
                <tr>
                  <th className={getColClass('title')} onClick={() => toggleSort('title')}>
                    Title {sortKey === 'title' ? (sortDir === 'asc' ? '↑' : '↓') : ''}
                  </th>
                  <th className={`${getColClass('year')} w-[60px] text-center`} onClick={() => toggleSort('year')}>
                    Year {sortKey === 'year' ? (sortDir === 'asc' ? '↑' : '↓') : ''}
                  </th>
                  <th className={`${getColClass('citation_count')} w-[60px] text-center`} onClick={() => toggleSort('citation_count')}>
                    Cit. {sortKey === 'citation_count' ? (sortDir === 'asc' ? '↑' : '↓') : ''}
                  </th>
                  <th className={`${getColClass('relevance_score')} w-[72px] text-center`} onClick={() => toggleSort('relevance_score')}>
                    Rel. {sortKey === 'relevance_score' ? (sortDir === 'asc' ? '↑' : '↓') : ''}
                  </th>
                  <th className={`${getColClass('title')} w-[40px] text-center border-l border-bg-border`}>↗</th>
                </tr>
              </thead>
              <tbody>
                {sorted.map((p, i) => (
                  <tr
                    key={i}
                    onClick={() => setSelected(p)}
                    className={`cursor-pointer border-b border-bg-border transition-colors hover:bg-elevated ${
                      selected?.title === p.title ? 'bg-[rgba(99,102,241,0.08)]' : ''
                    }`}
                  >
                    <td className="px-4 py-3 max-w-[200px]">
                      <div className="truncate font-medium text-sm text-primary" title={p.title}>
                        {p.title}
                      </div>
                      <div className="truncate text-xs text-muted font-mono mt-1">
                        {p.authors?.slice(0, 2).join(', ')}{(p.authors?.length ?? 0) > 2 ? ' et al.' : ''}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-muted font-mono text-center">{p.year}</td>
                    <td className="px-4 py-3 text-xs text-muted font-mono text-center">{p.citation_count}</td>
                    <td className="px-4 py-3 text-center">
                      <div className="flex justify-center"><RelevanceBadge score={p.relevance_score} /></div>
                    </td>
                    <td className="px-4 py-3 text-center border-l border-bg-border">
                      {(p.url || p.arxiv_id) && (
                        <a
                          href={p.url || `https://arxiv.org/abs/${p.arxiv_id}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          onClick={e => e.stopPropagation()}
                          className="text-accent-indigo hover:text-accent-amber transition-colors flex justify-center"
                        >
                          <ExternalLink className="w-4 h-4" />
                        </a>
                      )}
                    </td>
                  </tr>
                ))}
                {papers.length === 0 && (
                  <tr>
                    <td colSpan={5} className="p-12 text-center text-muted font-mono text-sm border-b border-bg-border">
                      {streaming ? 'FETCHING RESULTS...' : 'SEARCH TO FIND PAPERS'}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Right: Detail Panel (58%) */}
        <div className="flex-1 overflow-auto bg-base border border-bg-border rounded-[6px] custom-scrollbar">
          {selected ? (
            <div className="p-8 flex flex-col gap-6 animate-[fadeSlideIn_200ms_ease-out_forwards]">
              <div className="flex justify-between items-start gap-6">
                <h2 className="text-xl font-bold text-primary font-mono leading-tight">
                  {selected.title}
                </h2>
                <div className="pt-1"><RelevanceBadge score={selected.relevance_score} /></div>
              </div>

              <div className="text-sm font-mono text-secondary px-4 py-3 bg-surface border border-bg-border rounded-[4px] leading-relaxed">
                {selected.authors?.join(', ')}
              </div>

              <div className="flex flex-wrap gap-2">
                {selected.venue && (
                  <span className="px-3 py-1 bg-elevated border border-bg-border rounded-[4px] text-xs font-mono text-primary uppercase tracking-widest">{selected.venue}</span>
                )}
                <span className="px-3 py-1 bg-elevated border border-bg-border rounded-[4px] text-xs font-mono text-primary">YEAR: {selected.year}</span>
                <span className="px-3 py-1 bg-elevated border border-bg-border rounded-[4px] text-xs font-mono text-primary">CITED: {selected.citation_count}</span>
                <span className="px-3 py-1 bg-[rgba(99,102,241,0.1)] border border-[rgba(99,102,241,0.3)] rounded-[4px] text-xs font-mono text-accent-indigo uppercase">{selected.domain}</span>
              </div>

              {selected.abstract && (
                <div className="mt-2">
                  <h3 className="font-mono text-xs font-bold text-muted uppercase tracking-widest mb-3">Abstract</h3>
                  <p className="text-sm leading-relaxed text-secondary p-5 bg-surface border border-bg-border rounded-[6px]">
                    {selected.abstract}
                  </p>
                </div>
              )}

              {(selected.url || selected.arxiv_id) && (
                <a
                  href={selected.url || `https://arxiv.org/abs/${selected.arxiv_id}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-4 flex items-center justify-center gap-3 w-max px-6 py-2.5 border border-accent-indigo text-accent-indigo hover:bg-[rgba(99,102,241,0.05)] rounded-[4px] font-mono text-xs font-bold uppercase transition-colors"
                >
                  <ExternalLink className="w-4 h-4" />
                  VIEW ON {selected.arxiv_id ? 'ARXIV' : 'SOURCE'}
                </a>
              )}
            </div>
          ) : (
            <div className="flex flex-col items-center justify-center h-full text-muted p-12 text-center">
              <Database className="w-12 h-12 mb-4 opacity-50" />
              <div className="font-mono text-sm tracking-widest uppercase">Select a paper to view details</div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
