import React from 'react';

export interface Column<T> {
  key: string;
  header: string;
  render?: (row: T) => React.ReactNode;
}

interface DataTableProps<T> {
  columns: Column<T>[];
  rows: T[];
  emptyMessage?: string;
  className?: string;
}

export function DataTable<T extends Record<string, any>>({ 
  columns, 
  rows, 
  emptyMessage = "No data available.",
  className = ''
}: DataTableProps<T>) {
  if (rows.length === 0) {
    return (
      <div className={`py-8 text-center text-muted font-mono text-sm border border-bg-border rounded-[6px] ${className}`}>
        {emptyMessage}
      </div>
    );
  }

  return (
    <div className={`overflow-x-auto rounded-[6px] border border-bg-border ${className}`}>
      <table className="w-full text-left border-collapse">
        <thead className="bg-elevated">
          <tr>
            {columns.map((col) => (
              <th 
                key={col.key} 
                className="px-6 py-3 text-xs font-mono font-medium text-muted uppercase tracking-wider"
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="bg-surface divide-y divide-border">
          {rows.map((row, i) => (
            <tr key={i} className="hover:bg-elevated transition-colors duration-150">
              {columns.map((col) => (
                <td 
                  key={col.key} 
                  className="px-6 py-4 text-secondary text-sm align-top whitespace-normal"
                >
                  {col.render ? col.render(row) : row[col.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
