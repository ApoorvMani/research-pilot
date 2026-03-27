import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { Project } from '../lib/types'

interface ProjectStore {
  project: Project | null
  theme: 'dark' | 'light'
  setProject: (p: Project) => void
  toggleTheme: () => void
}

export const useProjectStore = create<ProjectStore>()(
  persist(
    (set, get) => ({
      project: null,
      theme: 'dark',
      setProject: (p) => set({ project: p }),
      toggleTheme: () => {
        const newTheme = get().theme === 'dark' ? 'light' : 'dark'
        set({ theme: newTheme })
        // Apply theme class to html element
        document.documentElement.className = newTheme === 'light' ? 'light' : ''
      },
    }),
    {
      name: 'research-pilot-store',
    }
  )
)
