
import { Check, AlertTriangle, X } from 'lucide-react';

type Verdict = 'supported' | 'partial' | 'unsupported';
export type NumericLevel = 1 | 2 | 3 | 4 | 5;

interface StatusBadgeProps {
  level?: NumericLevel;
  verdict?: Verdict;
  className?: string;
}

export function StatusBadge({ level, verdict, className = '' }: StatusBadgeProps) {
  if (verdict) {
    const config = {
      supported: { icon: Check, color: 'text-accent-green', bg: 'bg-[rgba(16,185,129,0.15)]' },
      partial: { icon: AlertTriangle, color: 'text-accent-amber', bg: 'bg-[rgba(245,158,11,0.15)]' },
      unsupported: { icon: X, color: 'text-accent-red', bg: 'bg-[rgba(239,68,68,0.15)]' },
    };
    const { icon: Icon, color, bg } = config[verdict];
    
    return (
      <div className={`inline-flex items-center gap-1.5 px-2.5 py-1 text-sm font-medium rounded-[4px] border border-transparent ${bg} ${color} ${className}`}>
        <Icon className="w-4 h-4" />
        <span className="capitalize">{verdict}</span>
      </div>
    );
  }

  if (level !== undefined) {
    const dots = [1, 2, 3, 4, 5];
    let colorClass = 'text-accent-green';
    if (level >= 4) colorClass = 'text-accent-red';
    else if (level === 3) colorClass = 'text-accent-amber';

    return (
      <div className={`inline-flex items-center gap-[2px] ${colorClass} ${className}`}>
        {dots.map(d => (
          <span key={d} className="text-[10px]">
            {d <= level ? '●' : '○'}
          </span>
        ))}
      </div>
    );
  }

  return null;
}
