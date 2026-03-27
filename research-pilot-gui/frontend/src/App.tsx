import { BrowserRouter, Routes, Route } from 'react-router-dom'
import Layout from './components/Layout'
import Dashboard from './pages/Dashboard'
import Settings from './pages/Settings'
import PaperSearch from './pages/PaperSearch'
import PaperReader from './pages/PaperReader'
import Experiments from './pages/Experiments'
import Discovery from './pages/Discovery'
import Journal from './pages/Journal'
import Citations from './pages/Citations'
import PaperCritic from './pages/PaperCritic'
import FocusedScout from './pages/FocusedScout'
import { ToastProvider } from './components/Toast'

export default function App() {
  return (
    <ToastProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Layout />}>
            <Route index element={<Dashboard />} />
            <Route path="settings" element={<Settings />} />
            <Route path="papers" element={<PaperSearch />} />
            <Route path="reader" element={<PaperReader />} />
            <Route path="experiments" element={<Experiments />} />
            <Route path="discovery" element={<Discovery />} />
            <Route path="journal" element={<Journal />} />
            <Route path="citations" element={<Citations />} />
            <Route path="critic" element={<PaperCritic />} />
            <Route path="scout/focused" element={<FocusedScout />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ToastProvider>
  )
}
