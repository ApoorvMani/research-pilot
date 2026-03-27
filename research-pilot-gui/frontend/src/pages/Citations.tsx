import { useState, useEffect, useRef, useCallback } from 'react'
import { Copy, Download, Save } from 'lucide-react'
import { getPapers } from '../lib/api'
import { SkeletonList } from '../components/Skeleton'
import { useToast } from '../components/Toast'
import type { Paper } from '../lib/types'

// ---------------------------------------------------------------------------
// Citation graph (force simulation, SVG)
// ---------------------------------------------------------------------------

interface NodePos { x: number; y: number }

function nodeColor(score: number): string {
  if (score >= 0.6) return '#22c55e'
  if (score >= 0.3) return '#f59e0b'
  return '#64748b'
}

function runForce(n: number, adjMatrix: boolean[][]): NodePos[] {
  const cx = 300, cy = 300
  const r0 = Math.min(220, 60 + n * 12)

  // Initialise on circle
  const nodes = Array.from({ length: n }, (_, i) => ({
    x: cx + r0 * Math.cos(2 * Math.PI * i / n),
    y: cy + r0 * Math.sin(2 * Math.PI * i / n),
    vx: 0, vy: 0,
  }))

  for (let iter = 0; iter < 80; iter++) {
    for (let i = 0; i < n; i++) {
      // Gravity toward center
      nodes[i].vx += (cx - nodes[i].x) * 0.008
      nodes[i].vy += (cy - nodes[i].y) * 0.008

      // Repulsion
      for (let j = 0; j < n; j++) {
        if (i === j) continue
        const dx = nodes[i].x - nodes[j].x
        const dy = nodes[i].y - nodes[j].y
        const dist = Math.sqrt(dx * dx + dy * dy) || 1
        const f = 2400 / (dist * dist)
        nodes[i].vx += (dx / dist) * f
        nodes[i].vy += (dy / dist) * f
      }

      // Spring attraction for connected nodes
      for (let j = 0; j < n; j++) {
        if (!adjMatrix[i]?.[j]) continue
        const dx = nodes[j].x - nodes[i].x
        const dy = nodes[j].y - nodes[i].y
        nodes[i].vx += dx * 0.015
        nodes[i].vy += dy * 0.015
      }
    }

    for (const nd of nodes) {
      nd.vx *= 0.75
      nd.vy *= 0.75
      nd.x += nd.vx
      nd.y += nd.vy
    }
  }

  return nodes.map(nd => ({ x: nd.x, y: nd.y }))
}

function CitationGraph({ papers, onClickNode }: { papers: Paper[]; onClickNode: (i: number) => void }) {
  const [positions, setPositions] = useState<NodePos[]>([])
  const [hovered, setHovered] = useState<number | null>(null)

  // Build adjacency: connect papers sharing the same domain
  const adjMatrix: boolean[][] = Array.from({ length: papers.length }, () =>
    Array(papers.length).fill(false)
  )
  for (let i = 0; i < papers.length; i++) {
    for (let j = i + 1; j < papers.length; j++) {
      if (papers[i].domain === papers[j].domain) {
        adjMatrix[i][j] = true
        adjMatrix[j][i] = true
      }
    }
  }

  useEffect(() => {
    if (papers.length === 0) return
    // Run in a microtask so UI doesn't block
    Promise.resolve().then(() => setPositions(runForce(papers.length, adjMatrix)))
  }, [papers.length])

  if (papers.length === 0 || positions.length !== papers.length) return null

  return (
    <div style={{ border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden', marginTop: 16 }}>
      <div style={{
        padding: '8px 14px', background: 'var(--surface)', borderBottom: '1px solid var(--border)',
        fontSize: 11, fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em',
      }}>
        Citation Graph
        <span style={{ fontWeight: 400, marginLeft: 8 }}>
          (nodes = papers, edges = same domain, color = relevance)
        </span>
      </div>
      <div style={{ background: 'var(--bg)', padding: 8, overflowX: 'auto' }}>
        <svg viewBox="0 0 600 600" width={600} height={600} style={{ display: 'block' }}>
          {/* Edges */}
          {papers.map((_, i) =>
            papers.map((_, j) => {
              if (j <= i || !adjMatrix[i][j]) return null
              const isHighlit = hovered === i || hovered === j
              return (
                <line
                  key={`${i}-${j}`}
                  x1={positions[i].x} y1={positions[i].y}
                  x2={positions[j].x} y2={positions[j].y}
                  stroke={isHighlit ? '#6366f1' : '#334155'}
                  strokeWidth={isHighlit ? 1.5 : 0.8}
                  strokeOpacity={isHighlit ? 0.8 : 0.3}
                />
              )
            })
          )}

          {/* Nodes */}
          {papers.map((p, i) => {
            const pos = positions[i]
            const color = nodeColor(p.relevance_score)
            const isH = hovered === i
            return (
              <g
                key={i}
                style={{ cursor: 'pointer' }}
                onClick={() => onClickNode(i)}
                onMouseEnter={() => setHovered(i)}
                onMouseLeave={() => setHovered(null)}
              >
                <circle
                  cx={pos.x} cy={pos.y} r={isH ? 10 : 7}
                  fill={color} fillOpacity={0.85}
                  stroke={isH ? '#fff' : color}
                  strokeWidth={isH ? 2 : 0.5}
                />
                {isH && (
                  <text
                    x={pos.x} y={pos.y + 20}
                    textAnchor="middle" fontSize={9} fill="#f1f5f9"
                    style={{ pointerEvents: 'none' }}
                  >
                    {p.title.length > 22 ? p.title.slice(0, 21) + '…' : p.title}
                  </text>
                )}
                {!isH && (
                  <text
                    x={pos.x} y={pos.y + 17}
                    textAnchor="middle" fontSize={7} fill="#64748b"
                    style={{ pointerEvents: 'none' }}
                  >
                    {p.title.length > 14 ? p.title.slice(0, 13) + '…' : p.title}
                  </text>
                )}
              </g>
            )
          })}
        </svg>

        {/* Legend */}
        <div style={{ display: 'flex', gap: 14, padding: '4px 8px 8px', fontSize: 10, color: 'var(--text-muted)' }}>
          {[['#22c55e', 'HIGH relevance'], ['#f59e0b', 'MEDIUM'], ['#64748b', 'LOW']].map(([c, l]) => (
            <div key={l} style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
              <div style={{ width: 8, height: 8, borderRadius: '50%', background: c }} />
              <span>{l}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Main component
// ---------------------------------------------------------------------------

export default function Citations() {
  const { toast } = useToast()
  const [papers, setPapers] = useState<Paper[]>([])
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [bibContent, setBibContent] = useState('')
  const [generating, setGenerating] = useState(false)
  const [saving, setSaving] = useState(false)
  const paperRefs = useRef<Record<number, HTMLDivElement | null>>({})

  useEffect(() => {
    Promise.all([
      getPapers(),
      fetch('/api/cite/bib').then(r => r.text()),
    ]).then(([pList, bib]) => {
      setPapers(pList)
      setBibContent(bib)
      setLoading(false)
    }).catch(() => setLoading(false))
  }, [])

  const toggleSelect = (id: string) =>
    setSelected(prev => {
      const next = new Set(prev)
      next.has(id) ? next.delete(id) : next.add(id)
      return next
    })

  const selectAll = () => setSelected(new Set(papers.map(p => p.arxiv_id || p.title)))
  const clearAll = () => setSelected(new Set())

  const handleGenerate = async () => {
    setGenerating(true)
    try {
      const ids = selected.size > 0 ? [...selected] : []
      const res = await fetch('/api/cite/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ paper_ids: ids }),
      })
      const data = await res.json()
      setBibContent(data.bibtex)
      toast(`Generated ${data.count} BibTeX entries`, 'success')
    } catch (e) {
      toast('BibTeX generation failed', 'error')
    } finally {
      setGenerating(false)
    }
  }

  const handleSave = async () => {
    setSaving(true)
    try {
      await fetch('/api/cite/save', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content: bibContent }),
      })
      toast('references.bib saved', 'success')
    } catch {
      toast('Save failed', 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleCopy = () => {
    navigator.clipboard.writeText(bibContent)
    toast('Copied to clipboard', 'success')
  }

  const handleDownload = () => {
    const blob = new Blob([bibContent], { type: 'text/plain' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = 'references.bib'
    a.click()
    URL.revokeObjectURL(a.href)
  }

  const scrollToPaper = useCallback((i: number) => {
    paperRefs.current[i]?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [])

  if (loading) return (
    <div style={{ display: 'flex', gap: 16, height: '100%' }}>
      <div style={{ flex: '0 0 40%' }}><SkeletonList rows={12} rowHeight={48} /></div>
      <div style={{ flex: 1 }}><SkeletonList rows={6} rowHeight={80} /></div>
    </div>
  )

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 0, height: '100%', overflow: 'hidden' }}>
      <div style={{ display: 'flex', gap: 16, flex: 1, minHeight: 0, overflow: 'hidden' }}>
        {/* Left panel: paper list */}
        <div style={{
          flex: '0 0 40%', display: 'flex', flexDirection: 'column',
          border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden',
        }}>
          {/* Header */}
          <div style={{
            padding: '8px 12px', background: 'var(--surface)',
            borderBottom: '1px solid var(--border)', display: 'flex', gap: 8, alignItems: 'center',
          }}>
            <button
              onClick={handleGenerate}
              disabled={generating}
              style={{
                padding: '6px 14px', background: 'var(--accent)', color: '#fff',
                border: 'none', borderRadius: 5, cursor: generating ? 'not-allowed' : 'pointer',
                fontSize: 12, fontWeight: 600, opacity: generating ? 0.6 : 1,
              }}
            >
              {generating ? 'Generating…' : 'Generate BibTeX'}
            </button>
            <button onClick={selectAll} style={{ fontSize: 11, padding: '4px 8px', background: 'transparent', border: '1px solid var(--border)', borderRadius: 4, cursor: 'pointer', color: 'var(--text-muted)' }}>All</button>
            <button onClick={clearAll} style={{ fontSize: 11, padding: '4px 8px', background: 'transparent', border: '1px solid var(--border)', borderRadius: 4, cursor: 'pointer', color: 'var(--text-muted)' }}>None</button>
            <span style={{ fontSize: 11, color: 'var(--text-muted)', marginLeft: 'auto' }}>
              {selected.size > 0 ? `${selected.size} selected` : `${papers.length} papers`}
            </span>
          </div>

          {/* Paper list */}
          <div style={{ flex: 1, overflowY: 'auto' }}>
            {papers.length === 0 ? (
              <div style={{ padding: '40px 16px', textAlign: 'center', color: 'var(--text-muted)', fontSize: 13 }}>
                No papers in database — search for papers first
              </div>
            ) : papers.map((p, i) => {
              const id = p.arxiv_id || p.title
              const isChecked = selected.has(id)
              return (
                <div
                  key={i}
                  ref={el => { paperRefs.current[i] = el }}
                  onClick={() => toggleSelect(id)}
                  style={{
                    padding: '8px 12px', cursor: 'pointer', borderBottom: '1px solid var(--border)',
                    background: isChecked ? 'var(--accent)0d' : 'transparent',
                    display: 'flex', gap: 8, alignItems: 'flex-start',
                  }}
                >
                  <input
                    type="checkbox"
                    checked={isChecked}
                    onChange={() => toggleSelect(id)}
                    onClick={e => e.stopPropagation()}
                    style={{ marginTop: 3, flexShrink: 0, accentColor: 'var(--accent)' }}
                  />
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{
                      fontSize: 12, color: 'var(--text)', overflow: 'hidden',
                      textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                    }} title={p.title}>{p.title}</div>
                    <div style={{ fontSize: 10, color: 'var(--text-muted)', display: 'flex', gap: 8, marginTop: 2 }}>
                      <span style={{ fontFamily: 'monospace' }}>
                        {p.bibtex_key || (p.authors?.[0]?.split(' ').pop()?.toLowerCase() ?? 'unknown') + p.year}
                      </span>
                      <span>{p.year}</span>
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        </div>

        {/* Right panel: BibTeX editor */}
        <div style={{
          flex: 1, display: 'flex', flexDirection: 'column',
          border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden',
        }}>
          <div style={{
            padding: '8px 12px', background: 'var(--surface)',
            borderBottom: '1px solid var(--border)', display: 'flex', gap: 6, alignItems: 'center',
          }}>
            <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-muted)', marginRight: 4 }}>
              references.bib
            </span>
            <button
              onClick={handleSave}
              disabled={saving}
              style={{
                display: 'flex', alignItems: 'center', gap: 5,
                padding: '5px 10px', background: '#22c55e', color: '#fff',
                border: 'none', borderRadius: 4, cursor: 'pointer', fontSize: 11, fontWeight: 600,
              }}
            >
              <Save size={12} /> {saving ? 'Saving…' : 'Save'}
            </button>
            <button
              onClick={handleCopy}
              style={{
                display: 'flex', alignItems: 'center', gap: 5,
                padding: '5px 10px', background: 'var(--surface)', color: 'var(--text-muted)',
                border: '1px solid var(--border)', borderRadius: 4, cursor: 'pointer', fontSize: 11,
              }}
            >
              <Copy size={12} /> Copy
            </button>
            <button
              onClick={handleDownload}
              style={{
                display: 'flex', alignItems: 'center', gap: 5,
                padding: '5px 10px', background: 'var(--surface)', color: 'var(--text-muted)',
                border: '1px solid var(--border)', borderRadius: 4, cursor: 'pointer', fontSize: 11,
              }}
            >
              <Download size={12} /> Download .bib
            </button>
          </div>
          <textarea
            value={bibContent}
            onChange={e => setBibContent(e.target.value)}
            spellCheck={false}
            style={{
              flex: 1, width: '100%', padding: 14, margin: 0,
              background: '#0d1117', color: '#e6edf3',
              fontFamily: 'JetBrains Mono, monospace', fontSize: 12,
              lineHeight: 1.6, border: 'none', outline: 'none', resize: 'none',
            }}
            placeholder={"@article{...}\n\nGenerate BibTeX from the paper list or paste manually."}
          />
        </div>
      </div>

      {/* Citation graph */}
      {papers.length > 0 && (
        <CitationGraph papers={papers} onClickNode={scrollToPaper} />
      )}
    </div>
  )
}
