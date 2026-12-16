import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
// Bundled with the app, so the fonts work offline and nothing is fetched from Google.
import '@fontsource-variable/figtree'
import '@fontsource-variable/gabarito'
import '@fontsource-variable/jetbrains-mono'
import './index.css'
import App from './App.tsx'
import { installGlobalErrorHandlers } from './lib/errors'

// Failures no code caught (a button whose request failed, say) are shown and logged.
installGlobalErrorHandlers()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
