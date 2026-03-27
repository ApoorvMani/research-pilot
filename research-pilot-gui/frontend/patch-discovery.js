const fs = require('fs');
let content = fs.readFileSync('src/pages/Discovery.tsx', 'utf8');

// Add imports
content = content.replace(
  "import { SkeletonList } from '../components/Skeleton'",
  "import { SkeletonList } from '../components/Skeleton'\nimport { Card } from '../components/ui/Card'\nimport { Badge } from '../components/ui/Badge'\nimport { StatusBadge } from '../components/ui/StatusBadge'"
);

// TrendBadge
content = content.replace(
  /function TrendBadge.*?return \([\s\S]*?\n  \)\n\}/m,
  `function TrendBadge({ status }: { status: string }) {
  const conf: Record<string, { label: string; colorClass: string }> = {
    exploding: { label: 'EXPLODING', colorClass: 'text-accent-amber bg-[rgba(245,158,11,0.1)] border-[#f59e0b]' },
    trending:  { label: 'TRENDING',  colorClass: 'text-accent-green bg-[rgba(16,185,129,0.1)] border-[#10b981]' },
    stable:    { label: 'STABLE',    colorClass: 'text-muted bg-elevated border-bg-border' },
    declining: { label: 'DECLINING', colorClass: 'text-accent-red bg-[rgba(239,68,68,0.1)] border-[#ef4444]' },
    inactive:  { label: 'INACTIVE',  colorClass: 'text-muted bg-base border-bg-border' },
    emerging:  { label: 'EMERGING',  colorClass: 'text-accent-indigo bg-[rgba(99,102,241,0.1)] border-[#6366f1]' },
  }
  const { label, colorClass } = conf[status] ?? { label: status.toUpperCase(), colorClass: 'text-muted bg-elevated border-bg-border' }
  return (
    <span className={\`text-[10px] font-bold px-2 py-0.5 border rounded-[4px] font-mono uppercase tracking-widest \${colorClass}\`}>
      {label}
    </span>
  )
}`
);

// PipelineCounterBar
content = content.replace(
  /function PipelineCounterBar.*?return \([\s\S]*?\n  \)\n\}/m,
  `function PipelineCounterBar({ counter }: { counter: PipelineCounter }) {
  const { raw, unique, classified } = counter
  return (
    <Card className="flex items-center gap-2 text-xs flex-wrap py-2 px-4 shadow-sm">
      <span className="text-muted font-mono">{raw.toLocaleString()} raw</span>
      <span className="text-muted">→</span>
      <span className="text-accent-green font-bold font-mono">{unique.toLocaleString()} unique after dedup</span>
      <span className="text-muted">→</span>
      <span className="text-accent-indigo font-bold font-mono">{classified.toLocaleString()} classified</span>
      {unique > 0 && (
        <div className="flex-1 min-w-[100px] h-1.5 bg-bg-border rounded-full overflow-hidden ml-2">
          <div className="h-full bg-accent-indigo rounded-full transition-all duration-300" style={{ width: \`\${Math.round((classified / unique) * 100)}%\` }} />
        </div>
      )}
    </Card>
  )
}`
);

// ScoreBar Rewrite
content = content.replace(
  /function ScoreBar.*?return \([\s\S]*?\n  \)\n\}/m,
  `function ScoreBar({ label, value, reasoning }: { label: string; value: number; reasoning?: string }) {
  const pct = Math.round(value * 100)
  const color = pct >= 70 ? 'bg-accent-green text-accent-green' : pct >= 40 ? 'bg-accent-amber text-accent-amber' : 'bg-accent-red text-accent-red'
  const [showTip, setShowTip] = useState(false)
  return (
    <div className="relative mb-1.5">
      <div className="flex justify-between items-center text-[11px] mb-1 font-mono uppercase tracking-widest">
        <span
          className={\`text-muted flex items-center gap-1 \${reasoning ? 'cursor-help' : 'cursor-default'}\`}
          onMouseEnter={() => reasoning && setShowTip(true)}
          onMouseLeave={() => setShowTip(false)}
        >
          {label}
          {reasoning && <span className="text-[9px] opacity-60">ⓘ</span>}
        </span>
        <span className={\`font-bold \${color.split(' ')[1]}\`}>{pct}%</span>
      </div>
      <div className="h-1.5 bg-bg-border rounded-full overflow-hidden">
        <div className={\`h-full rounded-full transition-all duration-400 \${color.split(' ')[0]}\`} style={{ width: \`\${pct}%\` }} />
      </div>
      {showTip && reasoning && (
        <div className="absolute bottom-full left-0 right-0 bg-elevated border border-bg-border rounded-[6px] p-2 text-[11px] z-50 text-primary leading-relaxed pointer-events-none mb-1 shadow-md">
          {reasoning}
        </div>
      )}
    </div>
  )
}`
);

// StageStepper
content = content.replace(
  /function StageStepper.*?return \([\s\S]*?\n  \)\n\}/m,
  `function StageStepper({ currentStep }: { currentStep: number }) {
  if (currentStep === 0) return null
  return (
    <Card className="flex items-center gap-0 py-2.5 px-4 overflow-x-auto custom-scrollbar">
      {STAGES.map((label, idx) => {
        const step = idx + 1
        const done = step < currentStep
        const active = step === currentStep
        return (
          <div key={step} className="flex items-center">
            <div className="flex flex-col items-center gap-1.5 min-w-[80px]">
              <div className={\`w-6 h-6 rounded-full flex items-center justify-center text-[11px] font-bold shrink-0 font-mono transition-colors \${
                done ? 'bg-[rgba(16,185,129,0.2)] text-accent-green border border-[rgba(16,185,129,0.4)]' : 
                active ? 'bg-accent-indigo text-white shadow-[0_0_10px_rgba(99,102,241,0.5)]' : 
                'bg-elevated text-muted border border-bg-border'
              }\`}>
                {done ? '✓' : step}
              </div>
              <span className={\`text-[10px] text-center leading-tight font-mono uppercase tracking-widest \${
                active ? 'text-primary font-bold' : 
                done ? 'text-accent-green' : 
                'text-muted'
              }\`}>
                {label}
              </span>
            </div>
            {idx < STAGES.length - 1 && (
              <div className={\`w-5 h-[2px] shrink-0 mb-4 transition-colors \${
                done ? 'bg-accent-green' : 'bg-bg-border'
              }\`} />
            )}
          </div>
        )
      })}
    </Card>
  )
}`
);

// GapMatrix container
content = content.replace(
  /style={{ overflowX: 'auto' }}/,
  'className="overflow-x-auto custom-scrollbar pb-2"'
);

// PlanPanel wrapper
content = content.replace(
  /<div style={{ border: '1px solid var\(--accent\)44', borderRadius: 8, padding: '16px', background: 'var\(--surface\)', display: 'flex', flexDirection: 'column', gap: 14 }}>/,
  '<Card className="border border-[rgba(99,102,241,0.3)] bg-[rgba(99,102,241,0.02)] flex flex-col gap-4 p-5 animate-[fadeSlideIn_200ms_ease-out_forwards]">'
);

fs.writeFileSync('src/pages/Discovery.tsx', content);
console.log('Discovery.tsx patch applied successfully!');
