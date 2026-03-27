

export type BadgeVariant = 'success' | 'warning' | 'error' | 'info' | 'neutral';

interface BadgeProps {
  label: string;
  variant?: BadgeVariant;
  className?: string;
}

export function Badge({ label, variant = 'neutral', className = '' }: BadgeProps) {
  const variantStyles = {
    success: 'bg-[rgba(16,185,129,0.15)] text-accent-green',
    warning: 'bg-[rgba(245,158,11,0.15)] text-accent-amber',
    error: 'bg-[rgba(239,68,68,0.15)] text-accent-red',
    info: 'bg-[rgba(99,102,241,0.15)] text-accent-indigo',
    neutral: 'bg-elevated text-secondary border border-bg-border'
  };

  return (
    <span 
      className={`inline-flex items-center px-2 py-0.5 rounded-[4px] text-xs font-mono font-medium ${variantStyles[variant]} ${className}`}
    >
      {label}
    </span>
  );
}
