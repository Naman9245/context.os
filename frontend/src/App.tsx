import { BrowserRouter, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import Page, { ComingSoon } from './components/Page'
import Chat from './pages/Chat'
import Dashboard from './pages/Dashboard'
import Diagnostics from './pages/Diagnostics'
import Files from './pages/Files'
import Home from './pages/Home'
import Orb from './pages/Orb'
import Organize from './pages/Organize'
import Quick from './pages/Quick'
import Settings from './pages/Settings'
import Tasks from './pages/Tasks'
import VoiceLab from './pages/VoiceLab'

// Pages that do not exist yet render a placeholder naming the phase that builds them.
const PLACEHOLDERS = [
  {
    path: 'progress',
    title: 'Progress',
    subtitle: 'How your week went.',
    phase: 'Phase 4',
    about: "A study timer, a chart of where your hours went, and Kubo's take on your week.",
  },
]

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* The desktop app's own windows (F2): no sidebar, a see-through background. */}
        <Route path="orb" element={<Orb />} />
        <Route path="quick" element={<Quick />} />
        <Route element={<Layout />}>
          {/* Home is chat-first, like the Claude app; the Dashboard is one page among the others. */}
          <Route index element={<Home />} />
          <Route path="dashboard" element={<Dashboard />} />
          <Route path="organize" element={<Organize />} />
          <Route path="files" element={<Files />} />
          <Route path="settings" element={<Settings />} />
          <Route path="settings/diagnostics" element={<Diagnostics />} />
          <Route path="settings/voice-lab" element={<VoiceLab />} />
          <Route path="tasks" element={<Tasks />} />
          <Route path="chat" element={<Chat />} />
          {PLACEHOLDERS.map((p) => (
            <Route
              key={p.path}
              path={p.path}
              element={
                <Page title={p.title} subtitle={p.subtitle}>
                  <ComingSoon phase={p.phase} about={p.about} />
                </Page>
              }
            />
          ))}
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
