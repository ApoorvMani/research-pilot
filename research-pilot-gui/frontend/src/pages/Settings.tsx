import { useState } from 'react'
import { Sun, Moon, Download, Key, LayoutTemplate, Database } from 'lucide-react'
import { useProjectStore } from '../store/projectStore'
import { createProject } from '../lib/api'
import { useToast } from '../components/Toast'
import { Card } from '../components/ui/Card'

const cascade = [
  { name: 'Gemini', model: 'gemini-2.0-flash', status: 'primary', colorClass: 'text-accent-indigo bg-[rgba(99,102,241,0.1)] border border-[rgba(99,102,241,0.3)]' },
  { name: 'Groq', model: 'llama-3.3-70b-versatile', status: 'fallback', colorClass: 'text-accent-amber bg-[rgba(245,158,11,0.1)] border border-[rgba(245,158,11,0.3)]' },
  { name: 'Ollama', model: 'qwen2.5:14b', status: 'local', colorClass: 'text-accent-green bg-[rgba(16,185,129,0.1)] border border-[rgba(16,185,129,0.3)]' },
]

export default function Settings() {
  const { theme, toggleTheme, setProject } = useProjectStore()
  const { toast } = useToast()
  const [projectName, setProjectName] = useState('')
  const [projectTopic, setProjectTopic] = useState('')
  const [saving, setSaving] = useState(false)
  const [exporting, setExporting] = useState(false)

  async function handleCreateProject(e: React.FormEvent) {
    e.preventDefault()
    if (!projectName.trim()) return
    setSaving(true)
    try {
      const p = await createProject(projectName.trim(), projectTopic.trim())
      setProject({ ...p, stats: { total_papers: 0, classified_papers: 0, unclassified_papers: 0, sessions: 0, by_domain: {} } })
      toast('Project created', 'success')
      setProjectName('')
      setProjectTopic('')
    } catch {
      toast('Failed to create project', 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleExport = async () => {
    setExporting(true)
    try {
      const res = await fetch('/api/export')
      if (!res.ok) throw new Error()
      const blob = await res.blob()
      const a = document.createElement('a')
      a.href = URL.createObjectURL(blob)
      a.download = 'research-pilot-export.zip'
      a.click()
      URL.revokeObjectURL(a.href)
      toast('Export downloaded', 'success')
    } catch {
      toast('Export failed', 'error')
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="max-w-[800px] mx-auto px-6 py-8 pb-32">
      <div className="mb-8 pl-1">
        <h1 className="font-mono text-xl font-bold text-primary tracking-wide">Settings</h1>
        <p className="text-secondary text-sm mt-1">Workspace configuration and system preferences</p>
      </div>

      <div className="grid grid-cols-1 gap-6 text-primary">
        
        {/* New Project */}
        <Card className="animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '0ms' }}>
          <div className="flex items-center gap-3 mb-6 pb-4 border-b border-bg-border text-primary">
            <LayoutTemplate className="w-5 h-5 text-accent-indigo" />
            <span className="font-mono text-xs font-bold uppercase tracking-widest">New Workspace</span>
          </div>
          <form onSubmit={handleCreateProject} className="flex flex-col gap-5">
            <div>
              <label className="block font-mono text-xs text-secondary mb-2 uppercase tracking-wide">Project Name</label>
              <input 
                type="text" 
                value={projectName} 
                onChange={e => setProjectName(e.target.value)} 
                placeholder="e.g. LLM Security Research"
                className="w-full px-4 py-2.5 bg-base border border-bg-border rounded-[4px] text-primary text-sm font-mono focus:outline-none focus:border-accent-indigo transition-colors placeholder:text-muted" 
              />
            </div>
            <div>
              <label className="block font-mono text-xs text-secondary mb-2 uppercase tracking-wide">Topic / Domain</label>
              <input 
                type="text" 
                value={projectTopic} 
                onChange={e => setProjectTopic(e.target.value)} 
                placeholder="e.g. prompt injection, jailbreaks"
                className="w-full px-4 py-2.5 bg-base border border-bg-border rounded-[4px] text-primary text-sm font-mono focus:outline-none focus:border-accent-indigo transition-colors placeholder:text-muted" 
              />
            </div>
            <button 
              type="submit" 
              disabled={saving || !projectName.trim()}
              className={`self-start px-6 py-2.5 rounded-[4px] font-mono text-sm font-bold transition-all duration-150 ${
                saving || !projectName.trim() 
                  ? 'bg-elevated text-muted cursor-not-allowed' 
                  : 'bg-accent-indigo text-white hover:brightness-110 active:scale-[0.98]'
              }`}
            >
              {saving ? 'CREATING...' : 'CREATE WORKSPACE'}
            </button>
          </form>
        </Card>

        {/* API Keys */}
        <Card className="animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '100ms', opacity: 0 }}>
          <div className="flex items-center gap-3 mb-6 pb-4 border-b border-bg-border text-primary">
            <Key className="w-5 h-5 text-accent-amber" />
            <span className="font-mono text-xs font-bold uppercase tracking-widest">API Configuration</span>
          </div>
          <div className="bg-base rounded-[6px] border border-bg-border p-5">
            <div className="text-secondary text-sm mb-4">
              Set your API keys via environment variables in <code className="bg-elevated px-2 py-1 rounded-[4px] font-mono text-xs text-primary border border-bg-border">research-pilot-gui/backend/.env</code>
            </div>
            <pre className="m-0 p-4 bg-elevated rounded-[4px] border border-bg-border text-xs font-mono text-secondary leading-relaxed overflow-x-auto">
{`GEMINI_API_KEY_1=your_key_here
GEMINI_API_KEY_2=optional_second_key
GROQ_API_KEY=your_groq_key`}
            </pre>
            <div className="text-muted text-xs font-mono mt-4 flex items-center gap-2">
              <div className="w-1.5 h-1.5 rounded-full bg-accent-amber" />
              Restart the backend server for environment changes to apply.
            </div>
          </div>
        </Card>

        {/* Model Cascade */}
        <Card className="animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '200ms', opacity: 0 }}>
          <div className="flex items-center gap-3 mb-6 pb-4 border-b border-bg-border text-primary">
            <Database className="w-5 h-5 text-accent-green" />
            <span className="font-mono text-xs font-bold uppercase tracking-widest">Model Fallback Chain</span>
          </div>
          <div className="flex flex-col gap-3">
            {cascade.map(({ name, model, status, colorClass }, i) => (
              <div key={name} className="flex items-center justify-between p-4 bg-base border border-bg-border rounded-[6px]">
                <div className="flex items-center gap-4">
                  <div className={`w-6 h-6 rounded-full flex items-center justify-center font-mono text-xs font-bold ${colorClass.split(' ')[0]}`}>
                    {i + 1}
                  </div>
                  <div>
                    <div className="font-semibold text-primary text-sm">{name}</div>
                    <div className="font-mono text-xs text-muted">{model}</div>
                  </div>
                </div>
                <div className={`px-3 py-1 text-xs font-mono rounded-[4px] uppercase tracking-wider font-bold ${colorClass}`}>
                  {status}
                </div>
              </div>
            ))}
          </div>
        </Card>

        {/* Appearance & Export */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '300ms', opacity: 0 }}>
          
          <Card className="flex flex-col justify-between">
            <div>
              <div className="flex items-center gap-3 mb-4 pb-4 border-b border-bg-border text-primary">
                <Sun className="w-5 h-5 text-[#f59e0b]" />
                <span className="font-mono text-xs font-bold uppercase tracking-widest">Appearance</span>
              </div>
              <div className="text-sm font-semibold text-primary mb-1">Theme</div>
              <div className="text-xs text-muted font-mono mb-6">Currently: {theme === 'dark' ? 'Dark Mode' : 'Light Mode'}</div>
            </div>
            
            <button
              onClick={() => { toggleTheme(); toast(`Switched to ${theme === 'dark' ? 'light' : 'dark'} mode`, 'success') }}
              className="flex items-center justify-center gap-3 w-full py-2.5 bg-base border border-bg-border hover:bg-elevated rounded-[4px] text-primary font-mono text-sm font-semibold transition-colors"
            >
              {theme === 'dark' ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
              {theme === 'dark' ? 'SWITCH TO LIGHT' : 'SWITCH TO DARK'}
            </button>
          </Card>

          <Card className="flex flex-col justify-between">
            <div>
              <div className="flex items-center gap-3 mb-4 pb-4 border-b border-bg-border text-primary">
                <Download className="w-5 h-5 text-accent-indigo" />
                <span className="font-mono text-xs font-bold uppercase tracking-widest">Data Export</span>
              </div>
              <div className="text-sm font-semibold text-primary mb-1">Export Project ZIP</div>
              <div className="text-xs text-muted font-mono mb-6 leading-relaxed">
                Includes papers database, journal entries, BibTeX citations, and uploaded PDFs.
              </div>
            </div>

            <button
              onClick={handleExport}
              disabled={exporting}
              className={`flex items-center justify-center gap-3 w-full py-2.5 rounded-[4px] font-mono text-sm font-semibold transition-colors ${
                exporting 
                  ? 'bg-elevated text-muted cursor-not-allowed border border-bg-border' 
                  : 'bg-base border border-bg-border hover:border-accent-indigo text-primary'
              }`}
            >
              <Download className="w-4 h-4" />
              {exporting ? 'EXPORTING...' : 'DOWNLOAD ZIP'}
            </button>
          </Card>

        </div>
      </div>
    </div>
  )
}
