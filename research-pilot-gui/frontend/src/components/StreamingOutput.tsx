import { useEffect, useRef } from 'react'
import type { StreamMessage, LogEntry } from '../lib/types'

interface Props {
  messages: StreamMessage[]
  logEntries?: LogEntry[]
  isOpen: boolean
  onToggle: () => void
  title?: string
}

function logColor(level: string): string {
  switch (level) {
    case 'success': return '#22c55e'
    case 'warn': return '#f59e0b'
    case 'error': return '#f87171'
    case 'info': return '#22d3ee'
    case 'debug': return '#64748b'
    default: return '#94a3b8'
  }
}

function msgColor(type: string): string {
  switch (type) {
    case 'error': return '#f87171'
    case 'done': return '#22c55e'
    case 'model': return '#a78bfa'
    default: return '#64748b'
  }
}

export default function StreamingOutput({ messages, logEntries = [], isOpen, onToggle, title = 'Live Output' }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (isOpen) bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, logEntries, isOpen])

  // Show log entries if present; fall back to filtered WS messages
  const hasLog = logEntries.length > 0
  const fallbackMessages = messages.filter(m => ['status', 'progress', 'error', 'model', 'done'].includes(m.type))

  return (
    <div style={{ border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden' }}>
      <button
        onClick={onToggle}
        style={{
          width: '100%', padding: '8px 14px', background: '#0f172a', border: 'none',
          cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          color: '#94a3b8', fontSize: 12, fontWeight: 600, fontFamily: 'JetBrains Mono, monospace',
        }}
      >
        <span>$ {title} [{hasLog ? logEntries.length : fallbackMessages.length} lines]</span>
        <span>{isOpen ? '▲' : '▼'}</span>
      </button>
      {isOpen && (
        <div style={{
          background: '#0a0f1e', padding: '10px 14px', maxHeight: 260, overflowY: 'auto',
          fontFamily: 'JetBrains Mono, monospace', fontSize: 11, lineHeight: 1.6,
        }}>
          {hasLog ? (
            logEntries.length === 0
              ? <span style={{ color: '#334155' }}>waiting for output...</span>
              : logEntries.map((entry, i) => (
                  <div key={i} style={{ color: logColor(entry.level), marginBottom: 1 }}>
                    <span style={{ color: '#334155' }}>[{entry.level.toUpperCase().padEnd(7)}] </span>
                    {entry.message}
                  </div>
                ))
          ) : (
            fallbackMessages.length === 0
              ? <span style={{ color: '#334155' }}>waiting for output...</span>
              : fallbackMessages.map((m, i) => (
                  <div key={i} style={{ color: msgColor(m.type), marginBottom: 1 }}>
                    <span style={{ color: '#334155' }}>[{m.type.padEnd(8)}] </span>
                    {typeof m.data === 'object' ? JSON.stringify(m.data) : String(m.data ?? '')}
                  </div>
                ))
          )}
          <div ref={bottomRef} />
        </div>
      )}
    </div>
  )
}
