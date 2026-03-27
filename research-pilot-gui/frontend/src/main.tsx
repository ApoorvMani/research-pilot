import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './index.css'

// Apply persisted theme before first render so there's no flash
try {
  const stored = JSON.parse(localStorage.getItem('research-pilot-store') || '{}')
  if (stored?.state?.theme === 'light') {
    document.documentElement.className = 'light'
  }
} catch {
  // Ignore parse errors
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
)
