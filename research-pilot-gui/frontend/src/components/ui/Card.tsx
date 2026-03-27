import React, { useState } from 'react';
import { ChevronDown } from 'lucide-react';

interface CardProps {
  children: React.ReactNode;
  title?: string;
  badge?: React.ReactNode;
  collapsible?: boolean;
  defaultOpen?: boolean;
  className?: string;
  style?: React.CSSProperties;
}

export function Card({
  children,
  title,
  badge,
  collapsible = false,
  defaultOpen = true,
  className = '',
  style
}: CardProps) {
  const [isOpen, setIsOpen] = useState(defaultOpen);

  return (
    <div 
      className={`bg-surface border border-bg-border rounded-[6px] shadow-sm overflow-hidden ${className}`}
      style={style || { animation: 'fadeSlideIn 300ms ease-out both' }}
    >
      {(title || collapsible) && (
        <div 
          className={`px-6 py-4 flex items-center justify-between ${collapsible ? 'cursor-pointer hover:bg-elevated transition-colors duration-200' : ''}`}
          onClick={() => collapsible && setIsOpen(!isOpen)}
        >
          <div className="flex items-center gap-3">
            {title && (
              <h3 className="font-mono text-xs text-muted uppercase tracking-widest m-0">
                {title}
              </h3>
            )}
            {badge && <div>{badge}</div>}
          </div>
          {collapsible && (
            <ChevronDown 
              className={`w-4 h-4 text-muted transition-transform duration-200 ${isOpen ? 'rotate-180' : ''}`} 
            />
          )}
        </div>
      )}
      
      <div 
        className={`transition-all duration-300 ease-in-out ${collapsible ? (isOpen ? 'max-h-[5000px] opacity-100' : 'max-h-0 opacity-0 overflow-hidden') : ''}`}
      >
        <div className={`px-6 pb-6 ${(title || collapsible) ? 'pt-2' : 'pt-6'}`}>
          {children}
        </div>
      </div>
    </div>
  );
}
