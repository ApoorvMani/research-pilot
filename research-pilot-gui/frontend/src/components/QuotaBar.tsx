import { useEffect, useState } from 'react';

interface ProviderQuota {
  name: string;
  rpm_used: number;
  rpm_limit: number;
  rpd_used: number;
  rpd_limit: number;
  status: 'ok' | 'warning' | 'exhausted';
}

interface QuotaStatus {
  providers: ProviderQuota[];
  total_calls_today: number;
}

interface QuotaBarProps {
  collapsed?: boolean;
}

export default function QuotaBar({ collapsed = false }: QuotaBarProps) {
  const [status, setStatus] = useState<QuotaStatus | null>(null);

  useEffect(() => {
    const fetchQuota = async () => {
      try {
        const res = await fetch('/api/quota/status');
        if (!res.ok) {
          console.warn(`Quota fetch failed: ${res.status}`);
          return;
        }
        const contentType = res.headers.get('content-type');
        if (!contentType || !contentType.includes('application/json')) {
          console.warn('Quota endpoint returned non-JSON response');
          return;
        }
        const data = await res.json();
        setStatus(data);
      } catch (e) {
        console.warn('Failed to fetch quota:', e);
      }
    };

    fetchQuota();
    const interval = setInterval(fetchQuota, 30000);
    return () => clearInterval(interval);
  }, []);

  if (!status) {
    return (
      <div className="px-4 py-3 text-xs text-muted font-mono tracking-tight shrink-0">
        {!collapsed && 'Loading quota...'}
      </div>
    );
  }

  const dotColor = (p: ProviderQuota) => {
    if (p.status === 'exhausted') return 'bg-accent-red';
    if (p.status === 'warning') return 'bg-accent-amber';
    return 'bg-accent-green';
  };

  const barColor = (p: ProviderQuota) => {
    if (p.status === 'exhausted') return 'bg-accent-red';
    if (p.status === 'warning') return 'bg-accent-amber';
    return 'bg-accent-green';
  };

  const renderProviderRow = (p: ProviderQuota) => {
    const pct = p.rpd_limit > 0 ? Math.min((p.rpd_used / p.rpd_limit) * 100, 100) : 0;

    return (
      <div
        key={p.name}
        className="mb-2 last:mb-0"
        title={`${p.name}: RPM ${p.rpm_used}/${p.rpm_limit} | RPD ${p.rpd_used}/${p.rpd_limit}`}
      >
        {!collapsed && (
          <div className="flex items-center justify-between mb-0.5">
            <div className="flex items-center gap-1.5">
              <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${dotColor(p)}`} />
              <span className="text-[10px] text-muted font-mono truncate">{p.name}</span>
            </div>
            <span className="text-[10px] text-muted font-mono">
              {p.rpd_used}/{p.rpd_limit}
            </span>
          </div>
        )}
        <div className={`h-1 bg-bg-border rounded-full overflow-hidden ${collapsed ? 'w-full' : ''}`}>
          <div
            className={`h-full ${barColor(p)} transition-all duration-500 ease-out`}
            style={{ width: `${pct}%` }}
          />
        </div>
        {!collapsed && p.rpm_limit > 0 && (
          <div className="text-[9px] text-muted font-mono mt-0.5 text-right">
            rpm {p.rpm_used}/{p.rpm_limit}
          </div>
        )}
      </div>
    );
  };

  const allExhausted = status.providers.length > 0 &&
    status.providers.every(p => p.status === 'exhausted');

  return (
    <div className={`px-4 py-3 border-t border-bg-border shrink-0 bg-base ${collapsed ? 'px-2 items-center' : ''}`}>
      <div className="flex flex-col">
        {status.providers.map(renderProviderRow)}
      </div>

      {!collapsed && (
        <div className="mt-2 text-[10px] text-muted font-mono tracking-tight flex justify-between items-center">
          <span>{status.total_calls_today} APIS</span>
        </div>
      )}

      {!collapsed && allExhausted && (
        <div className="mt-1.5 text-[10px] font-mono text-accent-red leading-tight">
          ⚠ All providers exhausted
        </div>
      )}
    </div>
  );
}
