import { useState, useEffect, useRef } from 'react'
import ReactMarkdown from 'react-markdown'
import { useWebSocket } from '../hooks/useWebSocket'
import StreamingOutput from '../components/StreamingOutput'
import { useToast } from '../components/Toast'
import { getExperiment } from '../lib/api'
import type { ExperimentEvent, StreamMessage } from '../lib/types'

// ---------------------------------------------------------------------------
// Minimal Python syntax highlighter (tokenizer approach)
// ---------------------------------------------------------------------------

const TOKEN_RULES: Array<{ type: string; re: RegExp; color: string }> = [
  { type: 'comment', re: /^#[^\n]*/, color: '#6a9955' },
  { type: 'string', re: /^(?:"""[\s\S]*?"""|'''[\s\S]*?'''|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')/, color: '#ce9178' },
  { type: 'keyword', re: /^(?:import|from|def|class|return|if|elif|else|for|while|in|not|and|or|True|False|None|try|except|finally|with|as|pass|break|continue|async|await|lambda|yield|raise)\b/, color: '#569cd6' },
  { type: 'builtin', re: /^(?:print|len|range|str|int|float|list|dict|set|tuple|open|enumerate|zip|map|filter|sorted|any|all|min|max|sum)\b/, color: '#dcdcaa' },
  { type: 'number', re: /^\d+\.?\d*/, color: '#b5cea8' },
]

function buildHighlightedHtml(code: string): string {
  const parts: string[] = []
  let i = 0
  while (i < code.length) {
    let matched = false
    for (const { re, color } of TOKEN_RULES) {
      const m = code.slice(i).match(re)
      if (m) {
        const escaped = m[0]
          .replace(/&/g, '&amp;')
          .replace(/</g, '&lt;')
          .replace(/>/g, '&gt;')
        parts.push(`<span style="color:${color}">${escaped}</span>`)
        i += m[0].length
        matched = true
        break
      }
    }
    if (!matched) {
      const c = code[i]
      parts.push(c === '&' ? '&amp;' : c === '<' ? '&lt;' : c === '>' ? '&gt;' : c)
      i++
    }
  }
  return parts.join('')
}

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

function StatusBadge({ success }: { success: boolean | null }) {
  if (success === null) return null
  const bg = success ? 'bg-[rgba(16,185,129,0.1)]' : 'bg-[rgba(239,68,68,0.1)]'
  const border = success ? 'border-[rgba(16,185,129,0.3)]' : 'border-[rgba(239,68,68,0.3)]'
  const text = success ? 'text-accent-green' : 'text-accent-red'
  const label = success ? 'SUCCESS' : 'FAILED'
  return (
    <span className={`text-[10px] font-bold ${text} ${bg} border ${border} rounded-[4px] px-2 py-0.5 font-mono uppercase tracking-widest`}>
      {label}
    </span>
  )
}

function MetricsTable({ metrics }: { metrics: Record<string, number> }) {
  const entries = Object.entries(metrics)
  if (entries.length === 0) return null
  return (
    <table className="w-full border-collapse text-xs">
      <thead>
        <tr>
          <th className="text-left px-3 py-2 text-[10px] text-muted border-b border-bg-border font-bold font-mono uppercase tracking-widest">Metric</th>
          <th className="text-right px-3 py-2 text-[10px] text-muted border-b border-bg-border font-bold font-mono uppercase tracking-widest">Value</th>
        </tr>
      </thead>
      <tbody>
        {entries.map(([k, v]) => (
          <tr key={k} className="border-b border-bg-border hover:bg-elevated transition-colors">
            <td className="px-3 py-2 text-primary font-mono">{k}</td>
            <td className="px-3 py-2 text-accent-indigo text-right font-mono font-bold">
              {typeof v === 'number' ? (Number.isInteger(v) ? v : v.toFixed(4)) : v}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

// ---------------------------------------------------------------------------
// Main component
// ---------------------------------------------------------------------------

export default function Experiments() {
  const [task, setTask] = useState('')
  const [code, setCode] = useState('')
  const [terminalLines, setTerminalLines] = useState<string[]>([])
  const [metrics, setMetrics] = useState<Record<string, number>>({})
  const [notes, setNotes] = useState('')
  const [success, setSuccess] = useState<boolean | null>(null)
  const [pastExperiments, setPastExperiments] = useState<ExperimentEvent[]>([])
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [selectedPast, setSelectedPast] = useState<ExperimentEvent | null>(null)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const terminalRef = useRef<HTMLPreElement>(null)
  const { connected, messages, streaming, send } = useWebSocket()
  const { toast } = useToast()

  // Load past experiments from journal
  useEffect(() => {
    fetch('/api/journal/events?type=experiment')
      .then(r => r.json())
      .then(setPastExperiments)
      .catch(() => {})
  }, [])

  // Process incoming WS messages
  useEffect(() => {
    for (const msg of messages as StreamMessage[]) {
      if (msg.type === 'code') setCode(msg.data as string)
      if (msg.type === 'token') setTerminalLines(prev => [...prev, msg.data as string])
      if (msg.type === 'result') {
        const r = msg.data as { code: string; metrics: Record<string, number>; notes: string; success: boolean }
        if (r.metrics) setMetrics(r.metrics)
        if (r.notes) setNotes(r.notes)
        setSuccess(r.success)
      }
    }
  }, [messages])

  // Auto-scroll terminal
  useEffect(() => {
    if (terminalRef.current) {
      terminalRef.current.scrollTop = terminalRef.current.scrollHeight
    }
  }, [terminalLines])

  const handleRun = () => {
    if (!task.trim() || streaming || !connected) return
    setCode('')
    setTerminalLines([])
    setMetrics({})
    setNotes('')
    setSuccess(null)
    setSelectedPast(null)
    send({ action: 'code', task })
  }

  const handleSelectPast = async (exp: ExperimentEvent) => {
    setSelectedPast(exp)
    setMetrics(exp.metrics || {})
    setNotes(exp.notes || '')
    setSuccess(exp.success)
    try {
      const full = await getExperiment(exp.id)
      setCode(full.code || '')
      setTerminalLines(full.output || [])
    } catch {
      setCode('')
      setTerminalLines([])
    }
  }

  // Reload journal after a run completes and show toast
  const runDone = messages.some((m: StreamMessage) => m.type === 'done')
  useEffect(() => {
    if (runDone) {
      fetch('/api/journal/events?type=experiment')
        .then(r => r.json())
        .then(setPastExperiments)
        .catch(() => {})
      if (success !== null) {
        toast(success ? 'Experiment completed successfully' : 'Experiment finished with errors', success ? 'success' : 'error')
      }
    }
  }, [runDone])

  const displayCode = code
  const displayMetrics = selectedPast ? selectedPast.metrics : metrics
  const displayNotes = selectedPast ? selectedPast.notes : notes
  const displaySuccess = selectedPast ? selectedPast.success : success

  return (
    <div className="flex h-full overflow-hidden bg-base w-full">
      {/* Main area */}
      <div className="flex-1 flex flex-col gap-5 overflow-hidden p-6 lg:p-8">

        {/* Task input */}
        <div className="flex gap-4 items-start">
          <div className={`w-2 h-2 rounded-full mt-3 shrink-0 ${connected ? 'bg-accent-green shadow-[0_0_8px_rgba(16,185,129,0.5)]' : 'bg-muted'}`} title={connected ? 'Connected' : 'Disconnected'} />
          <textarea
            value={task}
            onChange={e => setTask(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && e.ctrlKey && handleRun()}
            placeholder={"Describe the experiment, e.g. 'implement ROUGE scoring baseline for text comparison'"}
            rows={3}
            className="flex-1 px-4 py-3 bg-surface border border-bg-border rounded-[6px] text-primary text-sm resize-y outline-none focus:ring-1 focus:ring-accent-indigo transition-shadow font-mono custom-scrollbar"
          />
          <div className="flex flex-col gap-2 shrink-0">
            <button
              onClick={handleRun}
              disabled={!task.trim() || streaming || !connected}
              className={`px-5 py-2.5 bg-accent-indigo text-white border-none rounded-[6px] text-sm font-bold font-mono uppercase tracking-widest transition-all whitespace-nowrap ${(!task.trim() || streaming || !connected) ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer hover:brightness-110 shadow-sm'}`}
            >
              {streaming ? 'Running...' : 'Run Experiment'}
            </button>
            <button
              onClick={() => setDrawerOpen(o => !o)}
              className="px-4 py-2 bg-surface border border-bg-border rounded-[6px] text-muted text-xs cursor-pointer hover:text-primary hover:bg-elevated transition-colors font-mono uppercase tracking-widest font-bold"
            >
              {drawerOpen ? 'Hide Log' : 'Show Log'}
            </button>
          </div>
        </div>

        {/* Streaming log drawer */}
        <StreamingOutput
          messages={messages}
          isOpen={drawerOpen}
          onToggle={() => setDrawerOpen(o => !o)}
          title="Execution Log"
        />

        {/* Split view: code + terminal */}
        {(displayCode || terminalLines.length > 0 || streaming) && (
          <div className="flex gap-4 flex-1 min-h-0 overflow-hidden animate-[fadeSlideIn_200ms_ease-out_forwards]">
            {/* Left: syntax-highlighted code */}
            <div className="flex-1 flex flex-col border border-bg-border rounded-[6px] overflow-hidden bg-surface">
              <div className="px-4 py-2.5 bg-surface border-b border-bg-border text-[11px] font-bold text-muted uppercase tracking-widest font-mono">
                Generated Code
              </div>
              <div
                className="flex-1 overflow-auto bg-base p-4 font-mono text-xs leading-relaxed whitespace-pre custom-scrollbar"
                dangerouslySetInnerHTML={{ __html: displayCode ? buildHighlightedHtml(displayCode) : '<span className="text-muted">Generating code...</span>' }}
              />
            </div>

            {/* Right: terminal output */}
            <div className="flex-1 flex flex-col border border-bg-border border-l-[#1a1a2e] rounded-[6px] overflow-hidden bg-[#0A0A0F]">
              <div className="px-4 py-2.5 bg-[#111118] border-b border-[#222230] text-[11px] font-bold text-accent-green uppercase tracking-widest font-mono flex justify-between items-center">
                <span>Terminal</span>
                {displaySuccess !== null && <StatusBadge success={displaySuccess} />}
              </div>
              <pre
                ref={terminalRef}
                className="flex-1 overflow-auto bg-[#0A0A0F] p-4 m-0 font-mono text-xs leading-relaxed text-accent-green custom-scrollbar"
              >
                {terminalLines.length === 0
                  ? <span className="text-[#2d4a2d]">$ waiting for execution...</span>
                  : terminalLines.map((line, i) => {
                      const isErr = /error|exception|traceback|failed/i.test(line)
                      return (
                        <div key={i} className={`${isErr ? 'text-accent-red font-bold' : 'text-accent-green'}`}>
                          {line || '\u00A0'}
                        </div>
                      )
                    })
                }
                {streaming && <span className="text-accent-green animate-pulse inline-block w-2 bg-accent-green ml-1">▌</span>}
              </pre>
            </div>
          </div>
        )}

        {/* Metrics + AI Notes */}
        {(Object.keys(displayMetrics).length > 0 || displayNotes) && (
          <div className="flex gap-4 shrink-0 animate-[fadeSlideIn_200ms_ease-out_forwards]">
            {Object.keys(displayMetrics).length > 0 && (
              <div className="w-[38%] border border-bg-border rounded-[6px] overflow-hidden bg-surface">
                <div className="px-4 py-2.5 bg-surface border-b border-bg-border text-[11px] font-bold text-muted uppercase tracking-widest font-mono">
                  Metrics
                </div>
                <div className="p-2 bg-base min-h-[100px]">
                  <MetricsTable metrics={displayMetrics} />
                </div>
              </div>
            )}
            {displayNotes && (
              <div className="flex-1 border border-bg-border rounded-[6px] overflow-hidden bg-surface">
                <div className="px-4 py-2.5 bg-surface border-b border-bg-border text-[11px] font-bold text-muted uppercase tracking-widest font-mono">
                  AI Notes
                </div>
                <div className="px-5 py-4 text-sm leading-relaxed text-primary max-h-[220px] overflow-y-auto bg-base custom-scrollbar prose prose-invert prose-sm">
                  <ReactMarkdown>{displayNotes}</ReactMarkdown>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Empty state */}
        {!code && terminalLines.length === 0 && !streaming && !selectedPast && (
          <div className="flex-1 flex items-center justify-center text-muted text-sm min-h-[200px] font-mono animate-[fadeSlideIn_300ms_ease-out_forwards]">
            Describe a task above and click Run Experiment
          </div>
        )}
      </div>

      {/* Past experiments sidebar */}
      <div 
        className={`shrink-0 overflow-hidden flex flex-col border-l border-bg-border bg-surface transition-all duration-300 ease-in-out ${sidebarOpen ? 'w-[280px]' : 'w-0 border-none'}`}
      >
        <div className="px-4 py-3 flex justify-between items-center border-b border-bg-border text-[11px] font-bold text-muted font-mono tracking-widest uppercase">
          <span>Past Experiments</span>
          <button
            onClick={() => setSidebarOpen(false)}
            className="bg-transparent border-none cursor-pointer text-muted hover:text-primary transition-colors flex items-center justify-center p-1"
            title="Close sidebar"
          >
            ×
          </button>
        </div>
        <div className="flex-1 overflow-y-auto custom-scrollbar">
          {pastExperiments.length === 0 ? (
            <div className="p-4 text-xs text-muted font-mono">No experiments yet</div>
          ) : (
            pastExperiments.map(exp => (
              <div
                key={exp.id}
                onClick={() => handleSelectPast(exp)}
                className={`px-4 py-3 cursor-pointer border-b border-bg-border transition-colors group ${selectedPast?.id === exp.id ? 'bg-[rgba(99,102,241,0.08)]' : 'hover:bg-elevated'}`}
              >
                <div className={`text-xs font-bold mb-1 overflow-hidden text-ellipsis whitespace-nowrap transition-colors ${selectedPast?.id === exp.id ? 'text-accent-indigo' : 'text-primary'}`}>
                  {exp.task}
                </div>
                <div className="flex gap-2 items-center">
                  <StatusBadge success={exp.success} />
                  <span className="text-[10px] text-muted font-mono tracking-widest">
                    {new Date(exp.timestamp).toLocaleDateString()}
                  </span>
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Toggle sidebar button when closed */}
      {!sidebarOpen && (
        <button
          onClick={() => setSidebarOpen(true)}
          className="absolute right-5 top-20 px-3 py-2 bg-surface text-muted border border-bg-border rounded-[4px] cursor-pointer hover:bg-elevated hover:text-primary transition-colors text-[10px] font-bold font-mono tracking-widest uppercase shadow-sm z-10"
        >
          History
        </button>
      )}
    </div>
  )
}
