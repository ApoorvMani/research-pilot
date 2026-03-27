/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        'bg-base': 'var(--bg-base)',
        'base': 'var(--bg-base)',
        'bg-surface': 'var(--bg-surface)',
        'surface': 'var(--bg-surface)',
        'bg-elevated': 'var(--bg-elevated)',
        'elevated': 'var(--bg-elevated)',
        'bg-border': 'var(--bg-border)',
        'border': 'var(--bg-border)',
        'accent-indigo': 'var(--accent-indigo)',
        'accent-amber': 'var(--accent-amber)',
        'accent-green': 'var(--accent-green)',
        'accent-red': 'var(--accent-red)',
        'text-primary': 'var(--text-primary)',
        'primary': 'var(--text-primary)',
        'text-secondary': 'var(--text-secondary)',
        'secondary': 'var(--text-secondary)',
        'text-muted': 'var(--text-muted)',
        'muted': 'var(--text-muted)',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'Consolas', 'monospace'],
      },
    },
  },
  plugins: [],
}
