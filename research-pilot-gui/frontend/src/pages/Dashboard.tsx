import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getProject } from '../lib/api'
import { useProjectStore } from '../store/projectStore'
import type { Project } from '../lib/types'
import { Search, FileText, FlaskConical, PenLine, TrendingUp, Activity } from 'lucide-react'
import { Card } from '../components/ui/Card'
import { Spinner } from '../components/ui/Spinner'

function StatCard({ label, value, trend }: { label: string; value: number; trend?: string }) {
  return (
    <Card className="flex flex-col justify-center items-center py-8 bg-base hover:-translate-y-1 transition-transform duration-200">
      <div className="font-mono text-4xl font-bold text-primary mb-2">
        {value}
      </div>
      <div className="text-secondary text-sm font-medium tracking-wide">
        {label}
      </div>
      {trend && (
        <div className="flex items-center gap-1 mt-3 text-accent-green font-mono text-xs">
          <TrendingUp className="w-3 h-3" />
          {trend}
        </div>
      )}
    </Card>
  )
}

const quickActions = [
  { icon: Search, label: 'Find Papers', hoverColor: 'hover:border-accent-indigo hover:text-accent-indigo', to: '/papers' },
  { icon: FileText, label: 'Read PDF', hoverColor: 'hover:border-accent-green hover:text-accent-green', to: '/reader' },
  { icon: FlaskConical, label: 'Run Experiment', hoverColor: 'hover:border-accent-amber hover:text-accent-amber', to: '/experiments' },
  { icon: PenLine, label: 'Paper Critic', hoverColor: 'hover:border-accent-red hover:text-accent-red', to: '/critic' },
]

export default function Dashboard() {
  const navigate = useNavigate()
  const { setProject } = useProjectStore()
  const [project, setLocalProject] = useState<Project | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getProject()
      .then((data) => {
        setLocalProject(data)
        setProject(data)
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : 'Failed to load project')
      })
      .finally(() => setLoading(false))
  }, [setProject])

  return (
    <div className="max-w-[1200px] mx-auto px-6 py-8 pb-32">
      <div className="flex justify-between items-end mb-8 pl-1">
        <div>
          <h1 className="font-mono text-xl font-bold text-primary tracking-wide">Dashboard</h1>
          {project ? (
            <p className="text-secondary text-sm mt-1 font-mono">
              Workspace: <span className="text-primary font-bold">{project.name}</span>
            </p>
          ) : (
            <p className="text-secondary text-sm mt-1">{loading ? 'Loading workspace...' : 'No active workspace'}</p>
          )}
        </div>
      </div>

      {error && (
        <Card className="mb-8 border-accent-red bg-[rgba(239,68,68,0.05)] shadow-none">
          <div className="flex flex-col py-1">
            <span className="text-accent-red font-mono text-xs uppercase tracking-widest font-bold mb-2">Error Loading Project</span>
            <span className="text-accent-red text-sm">{error}</span>
          </div>
        </Card>
      )}

      {/* 3-column stats row */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-10 animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '0ms' }}>
        {loading ? (
          <>
            <Card className="h-40 flex items-center justify-center"><Spinner size="lg" /></Card>
            <Card className="h-40 flex items-center justify-center"><Spinner size="lg" /></Card>
            <Card className="h-40 flex items-center justify-center"><Spinner size="lg" /></Card>
          </>
        ) : (
          <>
            <StatCard 
              label="Total Papers" 
              value={project?.stats.total_papers || 0} 
              trend="+2 this week"
            />
            <StatCard 
              label="Gaps Found" 
              value={project?.stats.classified_papers || 0} 
              trend="1 high-priority"
            />
            <StatCard 
              label="Analyses Run" 
              value={project?.stats.sessions || 0} 
              trend="latest 2h ago"
            />
          </>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Main Content: Recent Activity Feed */}
        <div className="lg:col-span-2 animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '100ms', opacity: 0 }}>
          <h2 className="font-mono text-xs text-muted uppercase tracking-widest mb-4 pl-1">Recent Activity Feed</h2>
          <Card className="min-h-[300px] flex flex-col">
            {loading ? (
              <div className="flex-1 flex items-center justify-center">
                <Spinner />
              </div>
            ) : project && (project as any).recent_activity && (project as any).recent_activity.length > 0 ? (
              <div className="divide-y divide-bg-border">
                {/* Fallback rendering if recent activity actually exists in the project obj */}
                {(project as any).recent_activity.slice(0, 5).map((act: any, i: number) => (
                  <div key={i} className="px-6 py-4 flex gap-4 items-start hover:bg-elevated transition-colors">
                    <div className="p-2 rounded-full bg-elevated border border-bg-border shrink-0 text-accent-indigo">
                      <Activity className="w-4 h-4" />
                    </div>
                    <div>
                      <p className="text-sm text-primary font-medium">{act.description}</p>
                      <p className="text-xs text-muted font-mono mt-1">{act.timestamp || 'Just now'}</p>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="flex-1 flex flex-col items-center justify-center text-center p-8">
                <Activity className="w-10 h-10 text-muted mb-4 opacity-50" />
                <p className="font-mono text-sm text-secondary">
                  No research sessions yet. Run <code className="text-accent-indigo">rp scout</code> to begin.
                </p>
              </div>
            )}
          </Card>
        </div>

        {/* Sidebar Actions */}
        <div className="animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '200ms', opacity: 0 }}>
          <h2 className="font-mono text-xs text-muted uppercase tracking-widest mb-4 pl-1">Quick Launch</h2>
          <div className="flex flex-col gap-3">
            {quickActions.map(({ icon: Icon, label, hoverColor, to }) => (
              <button
                key={label}
                onClick={() => navigate(to)}
                className={`flex items-center gap-4 px-5 py-4 bg-base border border-bg-border rounded-[6px] text-secondary transition-all duration-200 group ${hoverColor} hover:bg-elevated hover:-translate-y-0.5`}
              >
                <Icon className="w-5 h-5 shrink-0 transition-colors" />
                <span className="font-mono text-sm font-semibold tracking-wide transition-colors">{label}</span>
              </button>
            ))}
          </div>
        </div>
      </div>

    </div>
  )
}
