import type { LucideIcon } from 'lucide-react'

interface Props {
  title: string
  description: string
  icon: LucideIcon
  phase?: string
}

export default function ComingSoon({ title, description, icon: Icon, phase = 'Phase 2' }: Props) {
  return (
    <div className="flex flex-col items-center justify-center h-[60vh] gap-4 text-center animate-[fadeSlideIn_300ms_ease-out_forwards]">
      <div className="w-16 h-16 rounded-[8px] bg-surface border border-bg-border flex items-center justify-center">
        <Icon className="w-7 h-7 text-accent-indigo opacity-70" />
      </div>
      <div className="flex flex-col items-center">
        <h2 className="m-0 mb-2 text-xl font-bold font-mono text-primary tracking-tight">{title}</h2>
        <p className="m-0 mb-4 text-sm text-secondary max-w-[360px] leading-relaxed">{description}</p>
        <span className="text-[11px] font-bold font-mono uppercase tracking-widest px-3 py-1 bg-[rgba(99,102,241,0.1)] border border-[rgba(99,102,241,0.3)] rounded-[4px] text-accent-indigo">
          Coming in {phase}
        </span>
      </div>
    </div>
  )
}
