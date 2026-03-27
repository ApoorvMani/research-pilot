interface Props {
  backend: string  // e.g. "gemini/gemini-2.0-flash" or "groq/llama-3.3-70b-versatile"
}

const PROVIDER_COLORS: Record<string, string> = {
  gemini: '#6366f1',
  groq: '#22d3ee',
  ollama: '#22c55e',
}

export default function ModelBadge({ backend }: Props) {
  if (!backend) return null
  const slash = backend.indexOf('/')
  const provider = slash !== -1 ? backend.slice(0, slash).toLowerCase() : backend.toLowerCase()
  const model = slash !== -1 ? backend.slice(slash + 1) : ''
  const color = PROVIDER_COLORS[provider] ?? '#94a3b8'
  const display = model.length > 22 ? model.slice(0, 21) + '…' : model || provider

  return (
    <span title={backend} style={{
      fontSize: 10, fontWeight: 600, color,
      background: color + '18', border: `1px solid ${color}33`,
      borderRadius: 4, padding: '2px 7px',
      fontFamily: 'JetBrains Mono, monospace',
      whiteSpace: 'nowrap',
    }}>
      {provider}/{display}
    </span>
  )
}
