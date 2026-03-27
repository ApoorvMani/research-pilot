import React from 'react';

interface ScoreBarProps {
  label: string;
  value: number; // 0 to 1
  variant?: 'auto' | 'success' | 'warning' | 'error';
  className?: string;
}

export function ScoreBar({ label, value, variant = 'auto', className = '' }: ScoreBarProps) {
  const clampedValue = Math.max(0, Math.min(1, value));
  const percentage = Math.round(clampedValue * 100);
  
  let colorClass = 'bg-accent-indigo';
  if (variant === 'auto') {
    if (clampedValue > 0.6) colorClass = 'bg-accent-green';
    else if (clampedValue >= 0.3) colorClass = 'bg-accent-amber';
    else colorClass = 'bg-accent-red';
  } else {
    if (variant === 'success') colorClass = 'bg-accent-green';
    else if (variant === 'warning') colorClass = 'bg-accent-amber';
    else if (variant === 'error') colorClass = 'bg-accent-red';
  }

  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <div className="flex justify-between items-center text-xs font-mono">
        <span className="text-muted">{label}</span>
        <span className="text-secondary">{percentage}%</span>
      </div>
      <div className="h-[6px] bg-elevated rounded-full overflow-hidden w-full">
        <div 
          className={`h-full ${colorClass} rounded-full`}
          style={{ 
            '--bar-width': `${percentage}%`,
            animation: 'barFill 600ms ease-out both' 
          } as React.CSSProperties}
        />
      </div>
    </div>
  );
}
