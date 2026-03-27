import React, { useState } from 'react';
import { ChevronDown } from 'lucide-react';
import { Badge } from './Badge';

interface AccordionProps {
  title: string;
  children: React.ReactNode;
  defaultOpen?: boolean;
  count?: number;
  className?: string;
}

export function Accordion({ 
  title, 
  children, 
  defaultOpen = false, 
  count,
  className = ''
}: AccordionProps) {
  const [isOpen, setIsOpen] = useState(defaultOpen);

  return (
    <div className={`border-b border-bg-border last:border-b-0 ${className}`}>
      <button
        className="w-full flex items-center justify-between py-4 px-2 hover:bg-elevated transition-colors duration-150 focus:outline-none"
        onClick={() => setIsOpen(!isOpen)}
      >
        <div className="flex items-center gap-3">
          <span className="font-mono text-primary text-sm tracking-wide">
            {title}
          </span>
          {count !== undefined && (
            <Badge label={count.toString()} variant="neutral" />
          )}
        </div>
        <ChevronDown 
          className={`w-4 h-4 text-muted transition-transform duration-300 ${isOpen ? 'rotate-180' : ''}`} 
        />
      </button>
      <div 
        className={`transition-all duration-300 ease-in-out overflow-hidden ${
          isOpen ? 'max-h-[5000px] opacity-100 mb-4' : 'max-h-0 opacity-0'
        }`}
      >
        <div className="px-2 pt-2">
          {children}
        </div>
      </div>
    </div>
  );
}
