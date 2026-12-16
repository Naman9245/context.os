import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { configDefaults, defineConfig } from 'vitest/config'

// In dev, the FastAPI backend runs on :8000 and Vite proxies /api to it.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
  test: {
    // e2e/ is Playwright's (npm run e2e), not vitest's.
    exclude: [...configDefaults.exclude, 'e2e/**'],
  },
})
