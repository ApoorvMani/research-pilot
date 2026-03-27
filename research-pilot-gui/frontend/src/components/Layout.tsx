import { Outlet } from 'react-router-dom'
import Sidebar from './Sidebar'
import { useProjectStore } from '../store/projectStore'

export default function Layout() {
  const { project } = useProjectStore()

  return (
    <div style={{ display: 'flex', height: '100vh', background: 'var(--bg)', color: 'var(--text)' }}>
      <Sidebar />
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
        {/* Header */}
        <header
          style={{
            padding: '0 24px',
            height: 56,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            borderBottom: '1px solid var(--border)',
            background: 'var(--surface)',
            flexShrink: 0,
          }}
        >
          <span style={{ fontWeight: 600, fontSize: 18 }}>ResearchPilot</span>
          {project && (
            <span
              style={{
                fontSize: 13,
                color: 'var(--text)',
                opacity: 0.6,
                background: 'var(--card)',
                border: '1px solid var(--border)',
                borderRadius: 6,
                padding: '4px 10px',
              }}
            >
              {project.name}
            </span>
          )}
        </header>
        {/* Main content */}
        <main style={{ flex: 1, overflow: 'auto', padding: 24 }}>
          <Outlet />
        </main>
      </div>
    </div>
  )
}
