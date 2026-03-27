

interface SpinnerProps {
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

export function Spinner({ size = 'md', className = '' }: SpinnerProps) {
  const sizeClasses = {
    sm: 'w-4 h-4 border-2',
    md: 'w-6 h-6 border-[3px]',
    lg: 'w-8 h-8 border-[3px]'
  };

  return (
    <div className={`inline-flex items-center justify-center ${className}`}>
      <div 
        className={`rounded-full border-t-accent-indigo border-r-accent-indigo border-b-transparent border-l-transparent animate-[spinRing_1s_linear_infinite] ${sizeClasses[size]}`}
      />
    </div>
  );
}
