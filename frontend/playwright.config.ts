import { defineConfig } from '@playwright/test'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

// End-to-end tests: Playwright drives the built app (run `npm run build` first),
// served by the backend on throwaway demo files (backend/scripts/e2e_server.py)
// with the AI off. Each of the four projects - light and dark, at 375 and 1440
// px - gets a server and data of its own, so a test that changes things never
// meets another project's changes. The Chrome already installed on the computer
// is used (channel 'chrome'): nothing to download.

const here = path.dirname(fileURLToPath(import.meta.url))
const python =
  process.env.E2E_PYTHON ??
  path.join(here, '..', 'backend', '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
const server = path.join(here, '..', 'backend', 'scripts', 'e2e_server.py')

const PROJECTS = [
  { name: 'phone-light', width: 375, height: 812, colorScheme: 'light', port: 8771 },
  { name: 'phone-dark', width: 375, height: 812, colorScheme: 'dark', port: 8772 },
  { name: 'desktop-light', width: 1440, height: 900, colorScheme: 'light', port: 8773 },
  { name: 'desktop-dark', width: 1440, height: 900, colorScheme: 'dark', port: 8774 },
] as const

// E2E_PROJECT=phone-dark runs one of them, with its own server and results folder, so
// several can run next to each other.
const only = process.env.E2E_PROJECT
const projects = PROJECTS.filter((p) => !only || p.name === only)

export default defineConfig({
  testDir: './e2e',
  outputDir: only ? `./test-results/${only}` : './test-results',
  // One test at a time: the tests of a project share its server.
  workers: 1,
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  timeout: 45_000,
  expect: { timeout: 10_000 },
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    channel: process.env.E2E_CHANNEL ?? 'chrome',
    trace: 'retain-on-failure',
    // Chrome's own test microphone (a beeping tone) and sound without a click:
    // the voice tests never touch a real mic or speaker settings.
    launchOptions: {
      args: [
        '--use-fake-device-for-media-stream',
        '--use-fake-ui-for-media-stream',
        '--autoplay-policy=no-user-gesture-required',
      ],
    },
  },
  projects: projects.map((p) => ({
    name: p.name,
    use: {
      baseURL: `http://127.0.0.1:${p.port}`,
      viewport: { width: p.width, height: p.height },
      colorScheme: p.colorScheme,
    },
  })),
  webServer: projects.map((p) => ({
    command: `"${python}" "${server}" ${p.port}`,
    url: `http://127.0.0.1:${p.port}/api/health`,
    reuseExistingServer: false,
    timeout: 90_000,
    stdout: 'ignore' as const,
    stderr: 'pipe' as const,
  })),
})
