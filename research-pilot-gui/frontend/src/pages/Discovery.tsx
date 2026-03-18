import { useState, useEffect, useRef, KeyboardEvent } from 'react'
import { X, ChevronDown, ChevronUp } from 'lucide-react'
import { useWebSocket } from '../hooks/useWebSocket'
import StreamingOutput from '../components/StreamingOutput'
import { useToast } from '../components/Toast'
import { listScouts, getScout, listPlans, getPlan } from '../lib/api'
import type { StreamMessage, MatrixData, TrendData, IdeaBrief, IdeaScore, ScoutSummary, ResearchPlan, Paper, PipelineCounter, ClassifiedEntry, LogEntry } from '../lib/types'

// ---------------------------------------------------------------------------
// Cell color based on paper count
// ---------------------------------------------------------------------------

function cellColor(count: number): string {
  if (count === 0) return '#ef4444'
  if (count <= 3) return '#f59e0b'
  if (count <= 10) return '#86efac'
  return '#22c55e'
}

// ---------------------------------------------------------------------------
// Trend badge
// ---------------------------------------------------------------------------

function TrendBadge({ status }: { status: string }) {
  const conf: Record<string, { label: string; color: string }> = {
    exploding: { label: 'EXPLODING', color: '#f97316' },
    trending: { label: 'TRENDING', color: '#22c55e' },
    stable: { label: 'STABLE', color: '#94a3b8' },
    declining: { label: 'DECLINING', color: '#f87171' },
    inactive: { label: 'INACTIVE', color: '#475569' },
    emerging: { label: 'EMERGING', color: '#a78bfa' },
  }
  const { label, color } = conf[status] ?? { label: status.toUpperCase(), color: '#94a3b8' }
  return (
    <span style={{
      fontSize: 10, fontWeight: 700, color, background: color + '22',
      border: `1px solid ${color}44`, borderRadius: 4, padding: '2px 6px',
    }}>{label}</span>
  )
}

// ---------------------------------------------------------------------------
// Score bar
// ---------------------------------------------------------------------------

function ScoreBar({ label, value, reasoning }: { label: string; value: number; reasoning?: string }) {
  const pct = Math.round(value * 100)
  const color = pct >= 70 ? '#22c55e' : pct >= 40 ? '#f59e0b' : '#ef4444'
  const [showTip, setShowTip] = useState(false)
  return (
    <div style={{ marginBottom: 6, position: 'relative' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, marginBottom: 3, alignItems: 'center' }}>
        <span
          style={{ color: 'var(--text-muted)', cursor: reasoning ? 'help' : 'default', display: 'flex', alignItems: 'center', gap: 3 }}
          onMouseEnter={() => reasoning && setShowTip(true)}
          onMouseLeave={() => setShowTip(false)}
        >
          {label}
          {reasoning && <span style={{ fontSize: 9, opacity: 0.6 }}>ⓘ</span>}
        </span>
        <span style={{ color, fontWeight: 600 }}>{pct}%</span>
      </div>
      <div style={{ height: 5, background: 'var(--border)', borderRadius: 3 }}>
        <div style={{ height: '100%', width: `${pct}%`, background: color, borderRadius: 3, transition: 'width 0.4s' }} />
      </div>
      {showTip && reasoning && (
        <div style={{
          position: 'absolute', bottom: '110%', left: 0, right: 0,
          background: '#1e293b', border: '1px solid var(--border)',
          borderRadius: 6, padding: '6px 10px', fontSize: 11, zIndex: 200,
          color: 'var(--text)', lineHeight: 1.4, pointerEvents: 'none',
        }}>
          {reasoning}
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Stage stepper
// ---------------------------------------------------------------------------

const STAGES = [
  'Query Expansion',
  'Collecting Papers',
  'Building Taxonomy',
  'Classifying',
  'Gap Matrix',
  'Trend Detection',
  'Generating Ideas',
]

function StageStepper({ currentStep }: { currentStep: number }) {
  if (currentStep === 0) return null
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 0,
      padding: '10px 16px', border: '1px solid var(--border)',
      borderRadius: 8, background: 'var(--surface)', overflowX: 'auto',
    }}>
      {STAGES.map((label, idx) => {
        const step = idx + 1
        const done = step < currentStep
        const active = step === currentStep
        return (
          <div key={step} style={{ display: 'flex', alignItems: 'center' }}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 4, minWidth: 80 }}>
              <div style={{
                width: 24, height: 24, borderRadius: '50%', display: 'flex',
                alignItems: 'center', justifyContent: 'center', fontSize: 11, fontWeight: 700,
                background: done ? '#22c55e' : active ? 'var(--accent)' : 'var(--border)',
                color: done || active ? '#fff' : 'var(--text-muted)',
                flexShrink: 0,
              }}>
                {done ? '✓' : step}
              </div>
              <span style={{
                fontSize: 10, color: active ? 'var(--accent)' : done ? '#22c55e' : 'var(--text-muted)',
                fontWeight: active ? 700 : 400, textAlign: 'center', lineHeight: 1.2,
              }}>
                {label}
              </span>
            </div>
            {idx < STAGES.length - 1 && (
              <div style={{
                width: 20, height: 2, flexShrink: 0, marginBottom: 16,
                background: done ? '#22c55e' : 'var(--border)',
              }} />
            )}
          </div>
        )
      })}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Idea card
// ---------------------------------------------------------------------------

function IdeaCard({ idea, rank, onPlan }: { idea: IdeaBrief; rank: number; onPlan: () => void }) {
  const [open, setOpen] = useState(false)

  // Support both legacy (number) and new (IdeaScore object) score shapes
  const getScore = (s: IdeaScore | number | undefined): number => {
    if (s == null) return 0
    if (typeof s === 'number') return s
    return (s.score ?? 0) / 100
  }
  const getReasoning = (s: IdeaScore | number | undefined): string | undefined => {
    if (typeof s === 'object' && s !== null && 'reasoning' in s) return s.reasoning
    return undefined
  }

  return (
    <div style={{ border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden' }}>
      {/* Header — always visible */}
      <button
        onClick={() => setOpen(o => !o)}
        style={{
          width: '100%', padding: '12px 16px', background: 'var(--surface)',
          border: 'none', cursor: 'pointer', display: 'flex', alignItems: 'flex-start',
          gap: 12, textAlign: 'left',
        }}
      >
        <span style={{
          flexShrink: 0, width: 24, height: 24, borderRadius: '50%',
          background: 'var(--accent)', color: '#fff', display: 'flex',
          alignItems: 'center', justifyContent: 'center', fontSize: 12, fontWeight: 700,
        }}>
          {rank}
        </span>
        <div style={{ flex: 1 }}>
          <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--text)', marginBottom: 4 }}>
            {idea.title}
          </div>
          <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
            {idea.method} → {idea.problem}
          </div>
        </div>
        {open ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
      </button>

      {open && (
        <div style={{ padding: '12px 16px', borderTop: '1px solid var(--border)', display: 'flex', flexDirection: 'column', gap: 14 }}>

          {/* Score bars with reasoning tooltips */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 10 }}>
            <ScoreBar label="Novelty" value={getScore(idea.novelty)} reasoning={getReasoning(idea.novelty)} />
            <ScoreBar label="Feasibility" value={getScore(idea.feasibility)} reasoning={getReasoning(idea.feasibility)} />
            <ScoreBar label="Impact" value={getScore(idea.impact)} reasoning={getReasoning(idea.impact)} />
          </div>

          {/* Research Questions */}
          {idea.research_questions && idea.research_questions.length > 0 && (
            <div>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--accent)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 6 }}>
                Research Questions
              </div>
              <ol style={{ margin: 0, paddingLeft: 18, display: 'flex', flexDirection: 'column', gap: 4 }}>
                {idea.research_questions.map((q, i) => (
                  <li key={i} style={{ fontSize: 13, color: 'var(--text)', lineHeight: 1.5 }}>{q}</li>
                ))}
              </ol>
            </div>
          )}

          {/* Method sketch (new) or Abstract sketch (legacy fallback) */}
          {idea.method_sketch ? (
            <div>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 5 }}>
                Method Sketch
              </div>
              <p style={{ fontSize: 13, lineHeight: 1.6, color: 'var(--text)', margin: 0 }}>
                {idea.method_sketch}
              </p>
            </div>
          ) : idea.abstract_sketch ? (
            <div>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--accent)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 5 }}>
                Abstract Sketch
              </div>
              <p style={{ fontSize: 13, lineHeight: 1.6, color: 'var(--text)', margin: 0 }}>{idea.abstract_sketch}</p>
            </div>
          ) : null}

          {/* Novelty argument */}
          {idea.novelty_argument && (
            <div>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 5 }}>
                Why This Is Novel
              </div>
              <p style={{ fontSize: 13, lineHeight: 1.6, color: 'var(--text)', margin: 0 }}>
                {idea.novelty_argument}
              </p>
            </div>
          )}

          {/* Nearest papers as clickable chips */}
          {idea.nearest_papers && idea.nearest_papers.length > 0 && (
            <div>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 6 }}>
                Related Work
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                {idea.nearest_papers.map((p, i) => (
                  <a
                    key={i}
                    href={`https://scholar.google.com/scholar?q=${encodeURIComponent(p)}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    style={{
                      fontSize: 11, padding: '2px 8px', borderRadius: 4,
                      background: 'var(--surface)', border: '1px solid var(--border)',
                      color: 'var(--accent)', textDecoration: 'none',
                    }}
                  >
                    {p}
                  </a>
                ))}
              </div>
            </div>
          )}

          {/* Legacy why/pitfall (only shown if no main_risk) */}
          {!idea.main_risk && (idea.why || idea.pitfall) && (
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
              {idea.why && (
                <div>
                  <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 4 }}>Why This Matters</div>
                  <p style={{ fontSize: 12, lineHeight: 1.5, color: 'var(--text)', margin: 0 }}>{idea.why}</p>
                </div>
              )}
              {idea.pitfall && (
                <div>
                  <div style={{ fontSize: 11, fontWeight: 700, color: '#f59e0b', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 4 }}>Main Pitfall</div>
                  <p style={{ fontSize: 12, lineHeight: 1.5, color: 'var(--text)', margin: 0 }}>{idea.pitfall}</p>
                </div>
              )}
            </div>
          )}

          {/* Main risk callout */}
          {idea.main_risk && (
            <div style={{
              padding: '10px 14px', borderRadius: 6,
              background: '#f59e0b18', border: '1px solid #f59e0b44',
              display: 'flex', gap: 10, alignItems: 'flex-start',
            }}>
              <span style={{ fontSize: 16, flexShrink: 0 }}>⚠️</span>
              <div>
                <div style={{ fontSize: 11, fontWeight: 700, color: '#f59e0b', marginBottom: 3 }}>MAIN RISK</div>
                <p style={{ fontSize: 13, color: 'var(--text)', margin: 0, lineHeight: 1.5 }}>{idea.main_risk}</p>
              </div>
            </div>
          )}

          {/* First experiment action box */}
          {idea.first_experiment && (
            <div style={{
              padding: '10px 14px', borderRadius: 6,
              background: 'var(--accent)12', border: '1px solid var(--accent)44',
            }}>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--accent)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 4 }}>
                First Experiment
              </div>
              <p style={{ fontSize: 13, color: 'var(--text)', margin: 0, lineHeight: 1.5, fontStyle: 'italic' }}>
                {idea.first_experiment}
              </p>
            </div>
          )}

          <button
            onClick={e => { e.stopPropagation(); onPlan() }}
            style={{
              alignSelf: 'flex-start', padding: '6px 14px',
              background: 'var(--accent)', color: '#fff', border: 'none',
              borderRadius: 6, cursor: 'pointer', fontSize: 12, fontWeight: 600,
            }}
          >
            Plan Research →
          </button>
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Animated taxonomy panel
// ---------------------------------------------------------------------------

function AnimatedTaxonomy({ methods, problems }: { methods: string[]; problems: string[] }) {
  if (!methods.length && !problems.length) return null
  return (
    <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: '14px 16px' }}>
      <div style={{ fontSize: 13, fontWeight: 700, marginBottom: 12, color: 'var(--text)' }}>
        Domain Taxonomy
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
        <div>
          <div style={{ fontSize: 10, fontWeight: 700, color: '#3b82f6', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 8 }}>
            Methods ({methods.length})
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            {methods.map((m, i) => (
              <div key={i} style={{
                fontSize: 11, padding: '4px 8px', borderRadius: 4,
                background: '#3b82f622', border: '1px solid #3b82f644', color: '#93c5fd',
                animation: 'slideIn 0.2s ease',
              }}>
                {m}
              </div>
            ))}
          </div>
        </div>
        <div>
          <div style={{ fontSize: 10, fontWeight: 700, color: '#8b5cf6', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 8 }}>
            Problems ({problems.length})
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            {problems.map((p, i) => (
              <div key={i} style={{
                fontSize: 11, padding: '4px 8px', borderRadius: 4,
                background: '#8b5cf622', border: '1px solid #8b5cf644', color: '#c4b5fd',
                animation: 'slideIn 0.2s ease',
              }}>
                {p}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Gap matrix heatmap (CSS grid)
// ---------------------------------------------------------------------------

function GapMatrix({ data, liveCells }: { data: MatrixData; liveCells?: Record<string, number> }) {
  const [tooltip, setTooltip] = useState<{ method: string; problem: string; count: number } | null>(null)

  if (!data.methods.length || !data.problems.length) return null

  const countMap: Record<string, number> = {}
  if (liveCells) {
    Object.assign(countMap, liveCells)
  } else {
    for (const cell of data.cells) {
      countMap[`${cell.method}||${cell.problem}`] = cell.count
    }
  }

  const CELL = 38
  const LABEL_W = 160
  const LABEL_H = 40

  return (
    <div style={{ overflowX: 'auto' }}>
      <div style={{ display: 'inline-block', position: 'relative', paddingLeft: LABEL_W, paddingTop: LABEL_H }}>
        {/* Problem labels (X-axis, top) */}
        {data.problems.map((prob, pi) => (
          <div key={prob} style={{
            position: 'absolute', top: 0, left: LABEL_W + pi * CELL,
            width: CELL, height: LABEL_H,
            display: 'flex', alignItems: 'flex-end', justifyContent: 'center',
            fontSize: 9, color: 'var(--text-muted)', overflow: 'hidden',
            writingMode: 'vertical-rl', transform: 'rotate(180deg)',
            paddingBottom: 4, textAlign: 'center',
          }} title={prob}>
            {prob.length > 14 ? prob.slice(0, 13) + '…' : prob}
          </div>
        ))}

        {/* Rows: one per method */}
        {data.methods.map((method) => (
          <div key={method} style={{ display: 'flex', height: CELL }}>
            {/* Method label (Y-axis, left) */}
            <div style={{
              position: 'absolute', left: 0, width: LABEL_W, height: CELL,
              display: 'flex', alignItems: 'center', paddingRight: 8,
              fontSize: 10, color: 'var(--text-muted)', overflow: 'hidden',
              textOverflow: 'ellipsis', whiteSpace: 'nowrap', justifyContent: 'flex-end',
            }} title={method}>
              {method.length > 20 ? method.slice(0, 19) + '…' : method}
            </div>

            {/* Cells */}
            {data.problems.map((prob) => {
              const count = countMap[`${method}||${prob}`] ?? 0
              const color = cellColor(count)
              return (
                <div
                  key={prob}
                  title={`${method} × ${prob}: ${count} paper${count !== 1 ? 's' : ''}`}
                  onMouseEnter={() => setTooltip({ method, problem: prob, count })}
                  onMouseLeave={() => setTooltip(null)}
                  style={{
                    width: CELL, height: CELL,
                    background: color,
                    opacity: count === 0 ? 0.25 : 0.85,
                    border: '1px solid var(--bg)',
                    cursor: 'pointer',
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    fontSize: 9, color: '#000', fontWeight: 700,
                    transition: 'opacity 0.15s',
                  }}
                  onMouseOver={e => (e.currentTarget.style.opacity = '1')}
                  onMouseOut={e => (e.currentTarget.style.opacity = count === 0 ? '0.25' : '0.85')}
                >
                  {count > 0 ? count : ''}
                </div>
              )
            })}
          </div>
        ))}

        {/* Hover tooltip */}
        {tooltip && (
          <div style={{
            position: 'fixed', bottom: 24, right: 24,
            background: '#1e293b', border: '1px solid var(--border)',
            borderRadius: 6, padding: '8px 12px', fontSize: 12, zIndex: 100,
            color: 'var(--text)', pointerEvents: 'none',
          }}>
            <strong>{tooltip.method}</strong> × <strong>{tooltip.problem}</strong>
            <br />
            <span style={{ color: cellColor(tooltip.count) }}>
              {tooltip.count} paper{tooltip.count !== 1 ? 's' : ''}
              {tooltip.count === 0 ? ' — unexplored gap' : ''}
            </span>
          </div>
        )}
      </div>

      {/* Legend */}
      <div style={{ display: 'flex', gap: 14, marginTop: 10, fontSize: 11, color: 'var(--text-muted)' }}>
        {[['#ef4444', '0 — gap'], ['#f59e0b', '1-3 papers'], ['#86efac', '4-10 papers'], ['#22c55e', '10+ papers']].map(([color, label]) => (
          <div key={label} style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
            <div style={{ width: 14, height: 14, background: color, borderRadius: 2 }} />
            <span>{label}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Plan panel
// ---------------------------------------------------------------------------

const PLAN_SECTION_LABELS: Record<string, string> = {
  research_questions: 'Research Questions',
  hypotheses: 'Hypotheses',
  experiment_designs: 'Experiment Designs',
  methodology: 'Methodology',
  datasets: 'Datasets',
  threats: 'Threats to Validity',
  timeline: 'Timeline',
  reading_list: 'Reading List',
}

function PlanPanel({ sections, plan }: { sections: Record<string, unknown>; plan: ResearchPlan | null }) {
  const downloadMarkdown = () => {
    if (!plan) return
    const lines = [
      `# Research Plan: ${plan.idea_title}`,
      `Generated: ${new Date(plan.timestamp).toLocaleDateString()}`,
      `\n## Research Questions`,
      ...(plan.research_questions ?? []).map((q, i) => `${i + 1}. ${q}`),
      `\n## Hypotheses`,
      ...(plan.hypotheses ?? []).map(h => `- RQ${h.rq_index + 1}: ${h.hypothesis}`),
      `\n## Experiment Designs`,
      ...(plan.experiment_designs ?? []).map(e => `\n### RQ${e.rq_index + 1}\n- **Build:** ${e.what_to_build}\n- **Data:** ${e.data}\n- **Metrics:** ${e.metrics}\n- **Baseline:** ${e.baseline}\n- **Tools:** ${e.tools}\n- **Time:** ${e.time_estimate}`),
      `\n## Methodology\n**${plan.methodology?.approach}**: ${plan.methodology?.reason}`,
      `\n## Datasets`,
      ...(plan.datasets ?? []).map(d => `- **${d.name}**: ${d.description} — ${d.url}`),
      `\n## Threats to Validity`,
      ...(plan.threats ?? []).map(t => `- ⚠ ${t}`),
      `\n## Timeline`,
      ...(plan.timeline ?? []).map(t => `- **${t.period}**: ${t.task}`),
      `\n## Reading List`,
      ...(plan.reading_list ?? []).map(r => `- ${r.title} — ${r.reason}`),
    ]
    const blob = new Blob([lines.join('\n')], { type: 'text/markdown' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `research-plan-${plan.id}.md`
    a.click()
  }

  const sectionOrder = ['research_questions', 'hypotheses', 'experiment_designs', 'methodology', 'datasets', 'threats', 'timeline', 'reading_list']

  return (
    <div style={{ border: '1px solid var(--accent)44', borderRadius: 8, padding: '16px', background: 'var(--surface)', display: 'flex', flexDirection: 'column', gap: 14 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={{ fontSize: 14, fontWeight: 700, color: 'var(--accent)' }}>Research Plan</div>
        {plan && (
          <button
            onClick={downloadMarkdown}
            style={{ padding: '5px 12px', background: 'var(--accent)', color: '#fff', border: 'none', borderRadius: 5, cursor: 'pointer', fontSize: 12 }}
          >
            Download .md
          </button>
        )}
      </div>

      {sectionOrder.map(key => {
        const content = sections[key]
        if (!content) return null
        const label = PLAN_SECTION_LABELS[key] || key

        return (
          <div key={key}>
            <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--accent)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 8 }}>
              {label}
            </div>

            {key === 'research_questions' && (
              <ol style={{ margin: 0, paddingLeft: 18, fontSize: 13, lineHeight: 1.6, color: 'var(--text)' }}>
                {(content as string[]).map((q, i) => <li key={i} style={{ marginBottom: 4 }}>{q}</li>)}
              </ol>
            )}

            {key === 'hypotheses' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                {(content as Array<{ rq_index: number; hypothesis: string }>).map((h, i) => (
                  <div key={i} style={{ fontSize: 13, color: 'var(--text)', fontStyle: 'italic' }}>
                    <strong style={{ fontStyle: 'normal', color: 'var(--text-muted)' }}>RQ{h.rq_index + 1}:</strong> {h.hypothesis}
                  </div>
                ))}
              </div>
            )}

            {key === 'experiment_designs' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {(content as Array<Record<string, string>>).map((e, i) => (
                  <div key={i} style={{ border: '1px solid var(--border)', borderRadius: 6, padding: '10px 14px', fontSize: 13 }}>
                    <div style={{ fontWeight: 600, marginBottom: 8, color: 'var(--text)' }}>RQ{(e.rq_index as unknown as number) + 1}</div>
                    {[['what_to_build', 'Build'], ['data', 'Data'], ['metrics', 'Metrics'], ['baseline', 'Baseline'], ['tools', 'Tools'], ['time_estimate', 'Time']].map(([field, label]) => (
                      e[field] && <div key={field} style={{ marginBottom: 4 }}>
                        <span style={{ color: 'var(--text-muted)', fontWeight: 600 }}>{label}: </span>
                        <span style={{ color: 'var(--text)' }}>{e[field]}</span>
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            )}

            {key === 'methodology' && (() => {
              const m = content as { approach: string; reason: string }
              return (
                <div style={{ background: 'var(--accent)11', border: '1px solid var(--accent)33', borderRadius: 6, padding: '10px 14px', fontSize: 13 }}>
                  <strong style={{ color: 'var(--accent)' }}>{m.approach}</strong>
                  <p style={{ margin: '6px 0 0', color: 'var(--text)', lineHeight: 1.5 }}>{m.reason}</p>
                </div>
              )
            })()}

            {key === 'datasets' && (
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                <thead>
                  <tr>
                    {['Name', 'Description', 'URL'].map(h => (
                      <th key={h} style={{ textAlign: 'left', padding: '4px 8px', color: 'var(--text-muted)', fontSize: 11, borderBottom: '1px solid var(--border)', fontWeight: 600 }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(content as Array<{ name: string; description: string; url: string }>).map((d, i) => (
                    <tr key={i} style={{ borderBottom: '1px solid var(--border)' }}>
                      <td style={{ padding: '5px 8px', color: 'var(--text)', fontWeight: 600 }}>{d.name}</td>
                      <td style={{ padding: '5px 8px', color: 'var(--text)' }}>{d.description}</td>
                      <td style={{ padding: '5px 8px' }}>
                        {d.url ? <a href={d.url} target="_blank" rel="noopener noreferrer" style={{ color: 'var(--accent)', fontSize: 12 }}>{d.url.length > 40 ? d.url.slice(0, 40) + '…' : d.url}</a> : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            {key === 'threats' && (
              <ul style={{ margin: 0, paddingLeft: 0, listStyle: 'none', display: 'flex', flexDirection: 'column', gap: 5 }}>
                {(content as string[]).map((t, i) => (
                  <li key={i} style={{ fontSize: 13, color: 'var(--text)', display: 'flex', gap: 8 }}>
                    <span style={{ color: '#f59e0b' }}>⚠</span> {t}
                  </li>
                ))}
              </ul>
            )}

            {key === 'timeline' && (
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                <thead>
                  <tr>
                    {['Period', 'Task'].map(h => (
                      <th key={h} style={{ textAlign: 'left', padding: '4px 8px', color: 'var(--text-muted)', fontSize: 11, borderBottom: '1px solid var(--border)', fontWeight: 600 }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(content as Array<{ period: string; task: string }>).map((t, i) => (
                    <tr key={i} style={{ borderBottom: '1px solid var(--border)' }}>
                      <td style={{ padding: '5px 8px', color: 'var(--accent)', fontWeight: 600, whiteSpace: 'nowrap' }}>{t.period}</td>
                      <td style={{ padding: '5px 8px', color: 'var(--text)' }}>{t.task}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            {key === 'reading_list' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {(content as Array<{ title: string; reason: string }>).map((r, i) => (
                  <div key={i} style={{ fontSize: 13, borderBottom: '1px solid var(--border)', paddingBottom: 8 }}>
                    <div style={{ fontWeight: 600, color: 'var(--text)', marginBottom: 3 }}>{r.title}</div>
                    <div style={{ color: 'var(--text-muted)', fontSize: 12 }}>{r.reason}</div>
                    <a
                      href={`https://arxiv.org/search/?query=${encodeURIComponent(r.title)}&searchtype=all`}
                      target="_blank"
                      rel="noopener noreferrer"
                      style={{ fontSize: 11, color: 'var(--accent)', textDecoration: 'none' }}
                    >
                      Find on arXiv →
                    </a>
                  </div>
                ))}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Pipeline counter bar
// ---------------------------------------------------------------------------

function PipelineCounterBar({ counter }: { counter: PipelineCounter }) {
  const { raw, unique, classified } = counter
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 8, fontSize: 12,
      padding: '8px 14px', border: '1px solid var(--border)',
      borderRadius: 6, background: 'var(--surface)', flexWrap: 'wrap',
    }}>
      <span style={{ color: 'var(--text-muted)' }}>{raw.toLocaleString()} raw</span>
      <span style={{ color: 'var(--text-muted)' }}>→</span>
      <span style={{ color: '#22c55e', fontWeight: 600 }}>{unique.toLocaleString()} unique after dedup</span>
      <span style={{ color: 'var(--text-muted)' }}>→</span>
      <span style={{ color: 'var(--accent)', fontWeight: 600 }}>{classified.toLocaleString()} classified</span>
      {unique > 0 && (
        <div style={{ flex: 1, minWidth: 100, height: 4, background: 'var(--border)', borderRadius: 2 }}>
          <div style={{
            height: '100%', borderRadius: 2, background: 'var(--accent)',
            width: `${Math.round((classified / unique) * 100)}%`,
            transition: 'width 0.3s',
          }} />
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Live papers list
// ---------------------------------------------------------------------------

function LivePapersList({ papers, filter, onFilterChange, expanded, onToggle }: {
  papers: Paper[]
  filter: string
  onFilterChange: (v: string) => void
  expanded: boolean
  onToggle: () => void
}) {
  const filtered = filter
    ? papers.filter(p => p.title.toLowerCase().includes(filter.toLowerCase()))
    : papers

  return (
    <div style={{ border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden' }}>
      <button
        onClick={onToggle}
        style={{
          width: '100%', padding: '8px 14px', background: 'var(--surface)', border: 'none',
          cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          color: 'var(--text)', fontSize: 12, fontWeight: 600,
        }}
      >
        <span>Papers Found ({papers.length})</span>
        <span>{expanded ? '▲' : '▼'}</span>
      </button>
      {expanded && (
        <div style={{ background: 'var(--surface)' }}>
          <input
            value={filter}
            onChange={e => onFilterChange(e.target.value)}
            placeholder="Filter papers..."
            style={{
              width: '100%', padding: '6px 14px', background: 'var(--bg)',
              border: 'none', borderTop: '1px solid var(--border)',
              borderBottom: '1px solid var(--border)',
              color: 'var(--text)', fontSize: 12, outline: 'none', boxSizing: 'border-box',
            }}
          />
          <div style={{ maxHeight: 300, overflowY: 'auto' }}>
            {filtered.slice(0, 200).map((p, i) => (
              <div key={i} style={{
                padding: '6px 14px', borderBottom: '1px solid var(--border)',
                display: 'flex', flexDirection: 'column', gap: 3,
              }}>
                <div style={{ fontSize: 12, color: 'var(--text)', fontWeight: 500 }}>
                  {p.arxiv_url ? (
                    <a href={p.arxiv_url} target="_blank" rel="noopener noreferrer"
                      style={{ color: 'var(--accent)', textDecoration: 'none' }}>
                      {p.title}
                    </a>
                  ) : p.s2_url ? (
                    <a href={p.s2_url} target="_blank" rel="noopener noreferrer"
                      style={{ color: 'var(--accent)', textDecoration: 'none' }}>
                      {p.title}
                    </a>
                  ) : p.title}
                </div>
                <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                  {p.authors.slice(0, 2).map((a, ai) => (
                    <span key={ai} style={{ fontSize: 10, color: 'var(--text-muted)' }}>{a}</span>
                  ))}
                  {p.year > 0 && <span style={{ fontSize: 10, color: 'var(--text-muted)' }}>{p.year}</span>}
                  {p.arxiv_id && (
                    <span style={{
                      fontSize: 10, padding: '1px 5px', borderRadius: 3,
                      background: '#b4530922', color: '#b45309', fontWeight: 600,
                    }}>arXiv</span>
                  )}
                  {p.semantic_scholar_id && !p.arxiv_id && (
                    <span style={{
                      fontSize: 10, padding: '1px 5px', borderRadius: 3,
                      background: '#0369a122', color: '#0369a1', fontWeight: 600,
                    }}>S2</span>
                  )}
                </div>
              </div>
            ))}
            {filtered.length > 200 && (
              <div style={{ padding: '6px 14px', fontSize: 11, color: 'var(--text-muted)' }}>
                Showing 200 of {filtered.length} — refine your filter
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Classification stream
// ---------------------------------------------------------------------------

const METHOD_COLORS = ['#3b82f6', '#8b5cf6', '#ec4899', '#f97316', '#10b981', '#06b6d4', '#84cc16', '#f59e0b']

function ClassificationStream({ entries, expanded, onToggle }: {
  entries: ClassifiedEntry[]
  expanded: boolean
  onToggle: () => void
}) {
  const bottomRef = useRef<HTMLDivElement>(null)

  // Category tallies
  const methodCounts: Record<string, number> = {}
  const stragglers = entries.filter(e => e.straggler).length
  for (const e of entries) {
    if (e.method) methodCounts[e.method] = (methodCounts[e.method] ?? 0) + 1
  }
  const topMethods = Object.entries(methodCounts).sort((a, b) => b[1] - a[1]).slice(0, 4)

  useEffect(() => {
    if (expanded) bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [entries, expanded])

  return (
    <div style={{ border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden' }}>
      <button
        onClick={onToggle}
        style={{
          width: '100%', padding: '8px 14px', background: 'var(--surface)', border: 'none',
          cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          color: 'var(--text)', fontSize: 12, fontWeight: 600,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span>Classification Stream ({entries.length} classified)</span>
          {stragglers > 0 && (
            <span style={{ fontSize: 10, padding: '1px 6px', borderRadius: 3, background: '#f59e0b22', color: '#f59e0b' }}>
              {stragglers} stragglers
            </span>
          )}
        </div>
        <span>{expanded ? '▲' : '▼'}</span>
      </button>
      {expanded && (
        <div style={{ background: 'var(--surface)' }}>
          {/* Category tallies */}
          {topMethods.length > 0 && (
            <div style={{
              display: 'flex', gap: 6, flexWrap: 'wrap', padding: '8px 14px',
              borderBottom: '1px solid var(--border)',
            }}>
              {topMethods.map(([m, c], i) => (
                <span key={m} style={{
                  fontSize: 10, padding: '2px 8px', borderRadius: 12,
                  background: METHOD_COLORS[i % METHOD_COLORS.length] + '22',
                  color: METHOD_COLORS[i % METHOD_COLORS.length],
                  border: `1px solid ${METHOD_COLORS[i % METHOD_COLORS.length]}44`,
                }}>
                  {m.slice(0, 25)} ({c})
                </span>
              ))}
            </div>
          )}
          {/* Per-paper stream */}
          <div style={{ maxHeight: 240, overflowY: 'auto' }}>
            {entries.slice(-100).map((e, i) => (
              <div
                key={i}
                style={{
                  padding: '4px 14px', borderBottom: '1px solid var(--border)',
                  display: 'flex', gap: 8, alignItems: 'center', fontSize: 11,
                  background: e.straggler ? '#f59e0b08' : 'transparent',
                }}
              >
                <span style={{ color: 'var(--text)', flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {e.title}
                </span>
                {e.method && <span style={{ color: '#3b82f6', flexShrink: 0, fontSize: 10 }}>{e.method.slice(0, 20)}</span>}
                {e.problem && <span style={{ color: '#8b5cf6', flexShrink: 0, fontSize: 10 }}>{e.problem.slice(0, 20)}</span>}
                {e.straggler && <span style={{ color: '#f59e0b', fontSize: 10, flexShrink: 0 }}>⚠</span>}
              </div>
            ))}
            <div ref={bottomRef} />
          </div>
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Trend row (expandable with sample paper links)
// ---------------------------------------------------------------------------

function TrendRow({ trend }: { trend: TrendData }) {
  const [expanded, setExpanded] = useState(false)
  const papers = trend.sample_papers ?? []
  return (
    <div style={{ borderRadius: 6, border: '1px solid var(--border)', overflow: 'hidden' }}>
      <button
        onClick={() => papers.length > 0 && setExpanded(o => !o)}
        style={{
          width: '100%', padding: '6px 12px', background: 'var(--surface)', border: 'none',
          cursor: papers.length > 0 ? 'pointer' : 'default',
          display: 'flex', alignItems: 'center', gap: 8, textAlign: 'left',
        }}
      >
        <TrendBadge status={trend.status} />
        <span style={{ fontSize: 12, color: 'var(--text)', flex: 1 }}>
          {trend.topic.replace('method:', '')}
        </span>
        <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>{trend.total_papers}p</span>
        {papers.length > 0 && <span style={{ fontSize: 10, color: 'var(--text-muted)' }}>{expanded ? '▲' : '▼'}</span>}
      </button>
      {expanded && papers.length > 0 && (
        <div style={{ padding: '6px 12px', borderTop: '1px solid var(--border)', display: 'flex', flexDirection: 'column', gap: 4 }}>
          {papers.map((p, i) => {
            const url = p.arxiv_url ?? p.s2_url
            return (
              <div key={i} style={{ fontSize: 11, color: 'var(--text)' }}>
                {url ? (
                  <a href={url} target="_blank" rel="noopener noreferrer" style={{ color: 'var(--accent)', textDecoration: 'none' }}>
                    {p.title}
                  </a>
                ) : p.title}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Main component
// ---------------------------------------------------------------------------

export default function Discovery() {
  const [domain, setDomain] = useState('')
  const [topicInput, setTopicInput] = useState('')
  const [topics, setTopics] = useState<string[]>([])
  const [queries, setQueries] = useState<string[]>([])
  const [matrix, setMatrix] = useState<MatrixData | null>(null)
  const [trends, setTrends] = useState<TrendData[]>([])
  const [ideas, setIdeas] = useState<IdeaBrief[]>([])
  const [_paperCount, setPaperCount] = useState(0)
  const [_classProgress, setClassProgress] = useState<{ done: number; total: number } | null>(null)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [currentStage, setCurrentStage] = useState(0)

  // Animated taxonomy + live gap matrix state
  const [animatedMethods, setAnimatedMethods] = useState<string[]>([])
  const [animatedProblems, setAnimatedProblems] = useState<string[]>([])
  const [liveMatrix, setLiveMatrix] = useState<MatrixData | null>(null)
  const [liveMatrixCells, setLiveMatrixCells] = useState<Record<string, number>>({})

  // Live pipeline state
  const [livePapers, setLivePapers] = useState<Paper[]>([])
  const [pipelineCounter, setPipelineCounter] = useState<PipelineCounter | null>(null)
  const [paperFilter, setPaperFilter] = useState('')
  const [papersExpanded, setPapersExpanded] = useState(false)
  const [classStream, setClassStream] = useState<ClassifiedEntry[]>([])
  const [logEntries, setLogEntries] = useState<LogEntry[]>([])
  const [classStreamExpanded, setClassStreamExpanded] = useState(false)

  // History + plan state
  const [scoutHistory, setScoutHistory] = useState<ScoutSummary[]>([])
  const [activeScoutId, setActiveScoutId] = useState<string | null>(null)
  const [planningIdeaIndex, setPlanningIdeaIndex] = useState<number | null>(null)
  const [planSections, setPlanSections] = useState<Record<string, unknown>>({})
  const [activePlan, setActivePlan] = useState<ResearchPlan | null>(null)

  const { connected, messages, streaming, send } = useWebSocket()
  const { toast } = useToast()

  // Load scout history on mount, auto-load latest
  useEffect(() => {
    listScouts().then(history => {
      setScoutHistory(history)
      if (history.length > 0) loadScout(history[0].id)
    }).catch(() => {})
  }, [])

  const loadScout = async (id: string) => {
    try {
      const r = await getScout(id)
      setActiveScoutId(id)
      setQueries(r.queries ?? [])
      setMatrix(r.matrix ?? null)
      setTrends(r.trends ?? [])
      setIdeas(r.ideas ?? [])
      setPaperCount(r.paper_count ?? 0)
      setClassProgress(null)
      // Check for associated plan
      listPlans().then(plans => {
        const match = plans.find(p => p.scout_id === id)
        if (match) getPlan(match.id).then(setActivePlan).catch(() => {})
        else setActivePlan(null)
      }).catch(() => {})
    } catch {}
  }

  // Process incoming WS messages
  useEffect(() => {
    for (const msg of messages as StreamMessage[]) {
      if (msg.type === 'stage') {
        const { step } = msg.data as { step: number; label: string }
        setCurrentStage(step)
      }
      if (msg.type === 'queries') setQueries(msg.data as string[])
      if (msg.type === 'paper') setPaperCount(c => c + 1)
      if (msg.type === 'classification_progress') setClassProgress(msg.data as { done: number; total: number })
      if (msg.type === 'matrix') setMatrix(msg.data as MatrixData)
      if (msg.type === 'trends') setTrends(msg.data as TrendData[])
      if (msg.type === 'idea') setIdeas(prev => [...prev, msg.data as IdeaBrief])
      if (msg.type === 'plan_section') {
        const { section, content } = msg.data as { section: string; content: unknown }
        setPlanSections(prev => ({ ...prev, [section]: content }))
      }
      if (msg.type === 'result' && planningIdeaIndex !== null) {
        setActivePlan(msg.data as ResearchPlan)
      }
      if (msg.type === 'paper_found') {
        setLivePapers(prev => [msg.data as Paper, ...prev])
      }
      if (msg.type === 'pipeline_counter') {
        setPipelineCounter(msg.data as PipelineCounter)
      }
      if (msg.type === 'classified') {
        setClassStream(prev => [...prev, msg.data as ClassifiedEntry])
      }
      if (msg.type === 'log') {
        setLogEntries(prev => [...prev, msg.data as LogEntry])
      }
      if (msg.type === 'taxonomy') {
        const { methods, problems } = msg.data as { methods: string[]; problems: string[] }
        // Animate categories appearing one by one
        setAnimatedMethods([])
        setAnimatedProblems([])
        methods.forEach((m, i) => setTimeout(() => setAnimatedMethods(prev => [...prev, m]), i * 80))
        problems.forEach((p, i) => setTimeout(() => setAnimatedProblems(prev => [...prev, p]), i * 80))
      }
      if (msg.type === 'matrix_init') {
        const { methods, problems } = msg.data as { methods: string[]; problems: string[] }
        setLiveMatrix({ methods, problems, cells: [] })
        setLiveMatrixCells({})
      }
      if (msg.type === 'matrix_update') {
        const { method, problem, count } = msg.data as { method: string; problem: string; count: number }
        setLiveMatrixCells(prev => ({ ...prev, [`${method}||${problem}`]: count }))
      }
      if (msg.type === 'validation_error') {
        const { message, suggestion } = msg.data as { message: string; suggestion: string }
        toast(suggestion ? `${message} ${suggestion}` : message, 'error')
      }
      if (msg.type === 'done') {
        if (planningIdeaIndex === null) {
          toast('Discovery complete', 'success')
          // Refresh scout history after scout completes
          listScouts().then(setScoutHistory).catch(() => {})
        }
      }
    }
  }, [messages])

  const handleTopicKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if ((e.key === 'Enter' || e.key === ',') && topicInput.trim()) {
      e.preventDefault()
      setTopics(prev => [...prev, topicInput.trim()])
      setTopicInput('')
    }
  }

  const removeTopic = (i: number) => setTopics(prev => prev.filter((_, idx) => idx !== i))

  const handleScout = () => {
    if (!domain.trim() || streaming || !connected) return
    setQueries([])
    setMatrix(null)
    setTrends([])
    setIdeas([])
    setPaperCount(0)
    setClassProgress(null)
    setActiveScoutId(null)
    setPlanningIdeaIndex(null)
    setPlanSections({})
    setActivePlan(null)
    setCurrentStage(0)
    setLivePapers([])
    setPipelineCounter(null)
    setPaperFilter('')
    setPapersExpanded(false)
    setClassStream([])
    setLogEntries([])
    setClassStreamExpanded(false)
    setAnimatedMethods([])
    setAnimatedProblems([])
    setLiveMatrix(null)
    setLiveMatrixCells({})
    send({ action: 'scout', domain, topics })
  }

  const handlePlanIdea = (ideaIndex: number) => {
    if (!activeScoutId || streaming || !connected) return
    setPlanningIdeaIndex(ideaIndex)
    setPlanSections({})
    setActivePlan(null)
    send({ action: 'plan', scout_id: activeScoutId, idea_index: ideaIndex })
  }

  const allTrends = trends.slice(0, 12)

  return (
    <div style={{ display: 'flex', gap: 0, height: '100%', overflow: 'hidden' }}>
      <style>{`
        @keyframes slideIn {
          from { opacity: 0; transform: translateX(-8px); }
          to { opacity: 1; transform: translateX(0); }
        }
        @keyframes fadeIn {
          from { opacity: 0; }
          to { opacity: 1; }
        }
      `}</style>
      {/* History sidebar */}
      {scoutHistory.length > 0 && (
        <div style={{
          width: 220, flexShrink: 0, borderRight: '1px solid var(--border)',
          display: 'flex', flexDirection: 'column', overflow: 'hidden',
        }}>
          <div style={{ padding: '8px 12px', borderBottom: '1px solid var(--border)', fontSize: 12, fontWeight: 600, color: 'var(--text-muted)' }}>
            Past Scouts
          </div>
          <button
            onClick={() => {
              setActiveScoutId(null)
              setQueries([])
              setMatrix(null)
              setTrends([])
              setIdeas([])
              setPaperCount(0)
              setClassProgress(null)
              setPlanningIdeaIndex(null)
              setPlanSections({})
              setActivePlan(null)
            }}
            style={{
              margin: 8, padding: '6px 10px', background: 'var(--accent)', color: '#fff',
              border: 'none', borderRadius: 5, cursor: 'pointer', fontSize: 12, fontWeight: 600,
            }}
          >
            + New Scout
          </button>
          <div style={{ flex: 1, overflowY: 'auto' }}>
            {scoutHistory.map(s => (
              <div
                key={s.id}
                onClick={() => loadScout(s.id)}
                style={{
                  padding: '8px 12px', cursor: 'pointer', borderBottom: '1px solid var(--border)',
                  background: activeScoutId === s.id ? 'var(--accent)11' : 'transparent',
                }}
              >
                <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text)', marginBottom: 3, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {s.domain}
                </div>
                <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>
                  {new Date(s.timestamp).toLocaleDateString()} · {s.paper_count}p · {s.gap_count} gaps
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Main content */}
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 16, overflowY: 'auto', padding: scoutHistory.length > 0 ? '0 0 0 16px' : 0 }}>
        {/* Input section */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <div style={{
              width: 8, height: 8, borderRadius: '50%', flexShrink: 0,
              background: connected ? '#22c55e' : '#64748b',
            }} title={connected ? 'Connected' : 'Disconnected'} />
            <input
              value={domain}
              onChange={e => setDomain(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleScout()}
              placeholder="e.g. cyber-physical system security"
              style={{
                flex: 1, padding: '8px 12px', background: 'var(--surface)',
                border: '1px solid var(--border)', borderRadius: 6,
                color: 'var(--text)', fontSize: 14, outline: 'none',
              }}
            />
            <button
              onClick={handleScout}
              disabled={!domain.trim() || streaming || !connected}
              style={{
                padding: '8px 20px', background: 'var(--accent)', color: '#fff',
                border: 'none', borderRadius: 6, cursor: (!domain.trim() || streaming) ? 'not-allowed' : 'pointer',
                fontSize: 14, fontWeight: 600, opacity: (!domain.trim() || streaming) ? 0.6 : 1,
              }}
            >
              {streaming && planningIdeaIndex === null ? 'Scouting...' : streaming ? 'Planning...' : 'Scout'}
            </button>
            <button
              onClick={() => setDrawerOpen(o => !o)}
              style={{
                padding: '8px 12px', background: 'var(--surface)',
                border: '1px solid var(--border)', borderRadius: 6,
                color: 'var(--text-muted)', fontSize: 12, cursor: 'pointer',
              }}
            >
              {drawerOpen ? 'Hide Log' : 'Show Log'}
            </button>
          </div>

          {/* Topic chips */}
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
            {topics.map((t, i) => (
              <span key={i} style={{
                display: 'inline-flex', alignItems: 'center', gap: 4,
                fontSize: 12, padding: '3px 8px', background: 'var(--accent)22',
                border: '1px solid var(--accent)44', borderRadius: 4, color: 'var(--text)',
              }}>
                {t}
                <button
                  onClick={() => removeTopic(i)}
                  style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 0, color: 'var(--text-muted)', display: 'flex' }}
                >
                  <X size={11} />
                </button>
              </span>
            ))}
            <input
              value={topicInput}
              onChange={e => setTopicInput(e.target.value)}
              onKeyDown={handleTopicKey}
              placeholder="Add subtopic (Enter)…"
              style={{
                flex: 1, minWidth: 150, padding: '4px 8px', background: 'transparent',
                border: '1px dashed var(--border)', borderRadius: 4,
                color: 'var(--text)', fontSize: 12, outline: 'none',
              }}
            />
          </div>
        </div>

        {/* Log drawer */}
        <StreamingOutput
          messages={messages}
          logEntries={logEntries}
          isOpen={drawerOpen}
          onToggle={() => setDrawerOpen(o => !o)}
          title="Scout Log"
        />

        {/* Stage progress stepper */}
        {(streaming && planningIdeaIndex === null) && (
          <StageStepper currentStep={currentStage} />
        )}

        {/* Query expansion */}
        {queries.length > 0 && (
          <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: '12px 16px' }}>
            <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 10 }}>
              Query Expansion
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
              {queries.map((q, i) => (
                <span key={i} style={{
                  fontSize: 12, padding: '4px 10px', borderRadius: 20,
                  background: 'var(--surface)', border: '1px solid var(--border)',
                  color: 'var(--text)',
                }}>
                  {q}
                </span>
              ))}
            </div>
          </div>
        )}

        {/* Pipeline counter — replaces old paper count badges */}
        {pipelineCounter && (
          <PipelineCounterBar counter={pipelineCounter} />
        )}

        {/* Live papers list */}
        {(livePapers.length > 0) && (
          <LivePapersList
            papers={livePapers}
            filter={paperFilter}
            onFilterChange={setPaperFilter}
            expanded={papersExpanded}
            onToggle={() => setPapersExpanded(o => !o)}
          />
        )}

        {/* Live classification stream */}
        {classStream.length > 0 && (
          <ClassificationStream
            entries={classStream}
            expanded={classStreamExpanded}
            onToggle={() => setClassStreamExpanded(o => !o)}
          />
        )}

        {/* Animated taxonomy — shows during/after Stage 3, hidden once final matrix arrives */}
        {(animatedMethods.length > 0 || animatedProblems.length > 0) && !matrix && (
          <AnimatedTaxonomy methods={animatedMethods} problems={animatedProblems} />
        )}

        {/* Live gap matrix — shows empty grid during Stage 4, fills in real-time */}
        {liveMatrix && !matrix && (
          <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: '14px 16px' }}>
            <div style={{ fontSize: 13, fontWeight: 700, marginBottom: 14, color: 'var(--text)' }}>
              Gap Matrix (building...)
              <span style={{ fontSize: 11, fontWeight: 400, color: 'var(--text-muted)', marginLeft: 8 }}>
                {liveMatrix.methods.length} methods × {liveMatrix.problems.length} problems
              </span>
            </div>
            <GapMatrix data={liveMatrix} liveCells={liveMatrixCells} />
          </div>
        )}

        {/* Gap matrix */}
        {matrix && (
          <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: '14px 16px' }}>
            <div style={{ fontSize: 13, fontWeight: 700, marginBottom: 14, color: 'var(--text)' }}>
              Gap Matrix
              <span style={{ fontSize: 11, fontWeight: 400, color: 'var(--text-muted)', marginLeft: 8 }}>
                {matrix.methods.length} methods × {matrix.problems.length} problems
              </span>
            </div>
            <GapMatrix data={matrix} />
          </div>
        )}

        {/* Trends */}
        {allTrends.length > 0 && (
          <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: '14px 16px' }}>
            <div style={{ fontSize: 13, fontWeight: 700, marginBottom: 12, color: 'var(--text)' }}>
              Trend Detection
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              {allTrends.map((t, i) => (
                <TrendRow key={i} trend={t} />
              ))}
            </div>
          </div>
        )}

        {/* Idea briefs */}
        {ideas.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div style={{ fontSize: 13, fontWeight: 700, color: 'var(--text)' }}>
              Research Ideas ({ideas.length})
            </div>
            {ideas.map((idea, i) => (
              <IdeaCard
                key={i}
                idea={idea}
                rank={idea.rank ?? i + 1}
                onPlan={() => handlePlanIdea(i)}
              />
            ))}
          </div>
        )}

        {/* Plan panel */}
        {(planningIdeaIndex !== null || activePlan) && (
          <PlanPanel sections={planSections} plan={activePlan} />
        )}

        {/* Empty state */}
        {!streaming && queries.length === 0 && (
          <div style={{
            flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center',
            color: 'var(--text-muted)', fontSize: 14, minHeight: 200,
          }}>
            Enter a research domain and click Scout to discover gaps
          </div>
        )}
      </div>
    </div>
  )
}
