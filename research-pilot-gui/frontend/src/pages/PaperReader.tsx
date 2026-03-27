import { useState, useEffect, useRef, DragEvent, ChangeEvent } from 'react'
import { Upload, FileText, Check, Copy } from 'lucide-react'
import { useWebSocket } from '../hooks/useWebSocket'
import StreamingOutput from '../components/StreamingOutput'
import ModelBadge from '../components/ModelBadge'
import { uploadPdf, listUploadedPdfs, listAnalyses, getAnalysis } from '../lib/api'
import { useToast } from '../components/Toast'
import { Accordion } from '../components/ui/Accordion'
import type { UploadedFile, PaperAnalysis, StreamMessage, AnalysisSummary, AnalysisResult } from '../lib/types'

const FIELD_LABELS: Record<string, string> = {
  problem: 'Research Problem',
  method: 'Methodology',
  results: 'Key Results',
  contributions: 'Contributions',
  limitations: 'Limitations',
  gaps: 'Research Gaps',
  relevance: 'Relevance',
  related_papers: 'Related Work',
  summary: 'Summary',
}

const FIELD_ORDER = ['problem', 'method', 'results', 'contributions', 'limitations', 'gaps', 'relevance', 'related_papers', 'summary']

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export default function PaperReader() {
  const [isDragging, setIsDragging] = useState(false)
  const [uploadedFile, setUploadedFile] = useState<UploadedFile | null>(null)
  const [uploading, setUploading] = useState(false)
  const [savedFiles, setSavedFiles] = useState<UploadedFile[]>([])
  const [selectedFilepath, setSelectedFilepath] = useState<string>('')
  const [analysisFields, setAnalysisFields] = useState<Record<string, string>>({})
  const [textPreview, setTextPreview] = useState<string>('')
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [lastModel, setLastModel] = useState('')
  const [analysisHistory, setAnalysisHistory] = useState<AnalysisSummary[]>([])
  const [analysisFilename, setAnalysisFilename] = useState('')
  const [generatedBibtex, setGeneratedBibtex] = useState('')
  const [citationAdded, setCitationAdded] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const { connected, messages, streaming, send } = useWebSocket()
  const { toast: showToast } = useToast()

  useEffect(() => {
    listUploadedPdfs().then(setSavedFiles).catch(() => {})
    listAnalyses().then(setAnalysisHistory).catch(() => {})
  }, [])

  useEffect(() => {
    for (const msg of messages) {
      if (msg.type === 'analysis_field') {
        const { field, content } = msg.data as { field: string; content: string }
        setAnalysisFields(prev => ({ ...prev, [field]: content }))
      }
      if (msg.type === 'model') setLastModel(msg.data as string)
      if (msg.type === 'result') {
        const result = msg.data as PaperAnalysis
        if (result.text_preview) setTextPreview(result.text_preview)
        if (result.filename) setAnalysisFilename(result.filename)
        showToast('Analysis complete — saved to project', 'success')
      }
    }
  }, [messages])

  const handleFile = async (file: File) => {
    if (!file.name.endsWith('.pdf')) {
      showToast('Only PDF files are accepted', 'error')
      return
    }
    setUploading(true)
    try {
      const uploaded = await uploadPdf(file)
      setUploadedFile(uploaded)
      setSelectedFilepath(uploaded.filepath)
      setSavedFiles(prev => {
        const exists = prev.some(f => f.filename === uploaded.filename)
        return exists ? prev : [uploaded, ...prev]
      })
    } catch (e) {
      showToast(`Upload failed: ${e}`, 'error')
    } finally {
      setUploading(false)
    }
  }

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setIsDragging(false)
    const file = e.dataTransfer.files[0]
    if (file) handleFile(file)
  }

  const onFileInput = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file) handleFile(file)
  }

  const loadPastAnalysis = async (filename: string) => {
    if (!filename) return
    const stem = filename.replace(/\.pdf$/i, '')
    try {
      const r = await getAnalysis(stem)
      const fields: Record<string, string> = {}
      for (const key of ['problem', 'method', 'results', 'contributions', 'limitations', 'gaps', 'relevance', 'related_papers', 'summary']) {
        const val = r[key as keyof AnalysisResult]
        if (val) fields[key] = val as string
      }
      setAnalysisFields(fields)
      setTextPreview(r.text_preview || '')
      setLastModel(r.model || '')
    } catch {}
  }

  const handleAnalyze = () => {
    if (!selectedFilepath || streaming) return
    setAnalysisFields({})
    setTextPreview('')
    setGeneratedBibtex('')
    setCitationAdded(false)
    setAnalysisFilename('')
    send({ action: 'analyze', filepath: selectedFilepath })
  }

  const makeBibtex = () => {
    const stem = analysisFilename.replace(/\.pdf$/i, '') || 'paper'
    const year = new Date().getFullYear()
    const key = stem.replace(/[^a-zA-Z0-9]/g, '_').replace(/_+/g, '_').slice(0, 30) + '_' + year
    const title = stem.replace(/[_-]/g, ' ')
    const abstract = (analysisFields.summary || analysisFields.problem || '')
      .replace(/[{}\\]/g, '').slice(0, 400)
    return `@misc{${key},\n  title = {{${title}}},\n  year = {${year}},\n  note = {Analyzed with ResearchPilot},\n  abstract = {${abstract}}\n}`
  }

  const handleGenerateBibtex = () => setGeneratedBibtex(makeBibtex())

  const handleAddToCitations = async () => {
    const entry = generatedBibtex || makeBibtex()
    if (!generatedBibtex) setGeneratedBibtex(entry)
    try {
      const res = await fetch('/api/cite/bib')
      const current = res.ok ? await res.text() : ''
      const combined = current ? `${current.trimEnd()}\n\n${entry}` : entry
      const saveRes = await fetch('/api/cite/save', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content: combined }),
      })
      if (!saveRes.ok) throw new Error()
      setCitationAdded(true)
      showToast('Added to citations', 'success')
    } catch {
      showToast('Failed to add citation', 'error')
    }
  }

  const analysisComplete = messages.some((m: StreamMessage) => m.type === 'done') && Object.keys(analysisFields).length > 0

  return (
    <div className="flex flex-col gap-6 h-full max-w-[1200px] mx-auto px-6 py-8 pb-12 w-full">
      <div className="pl-1 shrink-0">
        <h1 className="font-mono text-xl font-bold text-primary tracking-wide">Paper Reader</h1>
        <p className="text-secondary text-sm mt-1">Deep extraction & structural breakdown of PDFs</p>
      </div>

      <div className="flex flex-col gap-4 shrink-0 animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '0ms' }}>
        <div
          onDragOver={e => { e.preventDefault(); setIsDragging(true) }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={onDrop}
          onClick={() => fileInputRef.current?.click()}
          className={`flex items-center gap-4 p-6 border-2 border-dashed rounded-[6px] cursor-pointer transition-colors duration-200 ${
            isDragging ? 'border-accent-indigo bg-[rgba(99,102,241,0.05)]' : 'border-bg-border bg-base hover:bg-elevated'
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf"
            className="hidden"
            onChange={onFileInput}
          />
          <Upload className="w-5 h-5 text-muted shrink-0" />
          <div className="flex flex-col">
            {uploading ? (
              <span className="text-sm text-secondary font-mono">Uploading...</span>
            ) : uploadedFile ? (
              <div className="flex items-center gap-2">
                <FileText className="w-4 h-4 text-primary" />
                <span className="text-sm font-semibold text-primary font-mono">{uploadedFile.filename}</span>
                <span className="text-xs text-muted font-mono ml-2">{formatBytes(uploadedFile.size)}</span>
                <span className="text-xs text-muted font-mono ml-2 hidden sm:inline">— drop another to replace</span>
              </div>
            ) : (
              <div className="flex items-center gap-2">
                <span className="text-sm text-primary font-mono">Drop a PDF here</span>
                <span className="text-xs text-muted font-mono">or click to browse</span>
              </div>
            )}
          </div>
        </div>

        <div className="flex flex-wrap gap-3 items-center">
          <div 
            className={`w-2 h-2 rounded-full shrink-0 ${connected ? 'bg-accent-green' : 'bg-muted'}`} 
            title={connected ? 'Connected' : 'Disconnected'} 
          />
          
          <select
            value={selectedFilepath}
            onChange={e => setSelectedFilepath(e.target.value)}
            className="flex-1 min-w-[200px] px-3 py-2 bg-base border border-bg-border rounded-[4px] text-primary text-sm font-mono focus:outline-none focus:border-accent-indigo"
          >
            <option value="">Select a saved PDF...</option>
            {savedFiles.map(f => (
              <option key={f.filepath} value={f.filepath}>
                {f.filename} ({formatBytes(f.size)})
              </option>
            ))}
          </select>

          {analysisHistory.length > 0 && (
            <select
              defaultValue=""
              onChange={e => loadPastAnalysis(e.target.value)}
              className="flex-1 min-w-[200px] px-3 py-2 bg-base border border-bg-border rounded-[4px] text-primary text-sm font-mono focus:outline-none focus:border-accent-indigo"
            >
              <option value="">Load previous analysis...</option>
              {analysisHistory.map(a => (
                <option key={a.filename} value={a.filename}>
                  {a.filename}
                </option>
              ))}
            </select>
          )}

          <button
            onClick={handleAnalyze}
            disabled={!selectedFilepath || streaming || !connected}
            className={`px-6 py-2 rounded-[4px] font-mono text-sm font-bold transition-all duration-150 ${
              !selectedFilepath || streaming || !connected
                ? 'bg-elevated text-muted cursor-not-allowed'
                : 'bg-accent-indigo text-white hover:brightness-110 active:scale-[0.98]'
            }`}
          >
            {streaming ? 'ANALYZING...' : 'ANALYZE PAPER'}
          </button>
          
          <button
            onClick={() => setDrawerOpen(o => !o)}
            className="px-4 py-2 bg-elevated border border-bg-border rounded-[4px] text-secondary text-xs font-mono hover:text-primary transition-colors"
          >
            {drawerOpen ? 'Hide Output' : 'Show Output'}
          </button>
          
          {lastModel && <ModelBadge backend={lastModel} />}
        </div>
      </div>

      <StreamingOutput
        messages={messages}
        isOpen={drawerOpen}
        onToggle={() => setDrawerOpen(o => !o)}
        title="Analysis Stream"
      />

      {(textPreview || Object.keys(analysisFields).length > 0 || streaming) && (
        <div className="flex flex-col lg:flex-row gap-6 flex-1 min-h-0 animate-[fadeSlideIn_300ms_ease-out_forwards]" style={{ animationDelay: '100ms', opacity: 0 }}>
          
          {/* Left panel: Extracted Text 45% */}
          <div className="lg:w-[45%] flex flex-col bg-surface border border-bg-border rounded-[6px] overflow-hidden shadow-sm h-[600px] lg:h-auto">
            <div className="px-4 py-2 bg-elevated border-b border-bg-border shrink-0">
              <span className="text-xs font-mono font-bold text-muted uppercase tracking-widest">Extracted Text (Preview)</span>
            </div>
            <div className="flex-1 overflow-auto p-4 custom-scrollbar">
              <pre className="m-0 font-mono text-xs text-secondary whitespace-pre-wrap word-break tracking-tight leading-relaxed">
                {textPreview || (streaming ? 'Extracting text from document...' : 'No text preview available.')}
              </pre>
            </div>
          </div>

          {/* Right panel: Analysis Sections 55% */}
          <div className="lg:w-[55%] flex flex-col h-[600px] lg:h-auto overflow-hidden">
            <div className="flex-1 overflow-auto rounded-[6px] border border-bg-border bg-base custom-scrollbar shadow-sm">
              {FIELD_ORDER.map(field => {
                const content = analysisFields[field]
                if (!content && !streaming) return null
                const label = FIELD_LABELS[field] || field
                return (
                  <Accordion key={field} title={label} defaultOpen={true}>
                    <div className="text-sm text-secondary leading-relaxed pb-4 px-2">
                       {content || <span className="text-muted italic font-mono text-xs">Processing section...</span>}
                    </div>
                  </Accordion>
                )
              })}

              {!analysisComplete && streaming && (
                <div className="p-8 flex items-center justify-center gap-3 text-muted font-mono text-sm">
                  <div className="w-4 h-4 border-2 border-accent-indigo border-b-transparent rounded-full animate-spin" />
                  ANALYZING PAPER...
                </div>
              )}
            </div>

            {/* Action buttons at bottom */}
            {analysisComplete && (
              <div className="mt-4 flex flex-col sm:flex-row gap-3 shrink-0 animate-[fadeSlideIn_300ms_ease-out_forwards]">
                <button
                  disabled
                  className="px-5 py-2.5 bg-[rgba(16,185,129,0.1)] border border-[rgba(16,185,129,0.3)] text-accent-green rounded-[4px] text-xs font-mono font-bold flex items-center justify-center gap-2 cursor-default"
                >
                  <Check className="w-4 h-4" /> SAVED TO PROJECT
                </button>
                
                <button
                  onClick={handleGenerateBibtex}
                  className="px-5 py-2.5 bg-elevated border border-bg-border hover:bg-[var(--bg-surface)] text-primary rounded-[4px] text-xs font-mono font-bold transition-all focus:outline-none flex-1 lg:flex-none"
                >
                  GENERATE BIBTEX
                </button>
                
                <button
                  onClick={handleAddToCitations}
                  disabled={citationAdded}
                  className={`px-5 py-2.5 rounded-[4px] text-xs font-mono font-bold transition-all flex items-center justify-center gap-2 flex-1 lg:flex-none ${
                    citationAdded
                      ? 'bg-elevated text-accent-green border border-[rgba(16,185,129,0.2)] cursor-default'
                      : 'bg-base border border-border text-secondary hover:text-primary hover:border-accent-indigo'
                  }`}
                >
                  {citationAdded ? '✓ ADDED TO CITATIONS' : 'ADD TO CITATIONS'}
                </button>
              </div>
            )}

            {generatedBibtex && (
              <div className="mt-4 relative animate-[fadeSlideIn_300ms_ease-out_forwards]">
                <pre className="m-0 p-4 bg-base border border-bg-border rounded-[4px] text-xs font-mono text-secondary whitespace-pre-wrap break-all custom-scrollbar max-h-48 overflow-auto">
                  {generatedBibtex}
                </pre>
                <button
                  onClick={() => { navigator.clipboard.writeText(generatedBibtex); showToast('Copied to clipboard!') }}
                  className="absolute top-2 right-2 p-1.5 bg-elevated hover:bg-surface text-secondary hover:text-primary rounded border border-bg-border transition-colors"
                  title="Copy BibTeX"
                >
                  <Copy className="w-3.5 h-3.5" />
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Empty state */}
      {!textPreview && Object.keys(analysisFields).length === 0 && !streaming && (
        <div className="flex-1 flex flex-col items-center justify-center border-2 border-dashed border-bg-border rounded-[6px] bg-base min-h-[400px]">
          <FileText className="w-12 h-12 text-muted mb-4 opacity-50" />
          <h3 className="font-mono text-primary mb-2">No Document Loaded</h3>
          <p className="text-sm text-secondary font-mono tracking-tight">Upload or select a PDF, then click ANALYZE PAPER</p>
        </div>
      )}
    </div>
  )
}
