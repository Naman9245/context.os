// The desktop shell (desktop/, Tauri 2) around Kubo's windows: the orb and the
// quick-type box call it to fit their window to what they show, and to hide.
// In a browser there is no shell: every call does nothing, so the same pages
// work in both, and in the end-to-end tests.

type Internals = { invoke: (cmd: string, args?: Record<string, unknown>) => Promise<unknown> }

function internals(): Internals | null {
  if (typeof window === 'undefined') return null
  return (window as unknown as { __TAURI_INTERNALS__?: Internals }).__TAURI_INTERNALS__ ?? null
}

/** True inside the desktop app's windows. */
export const inShell = () => internals() !== null

async function call(cmd: string, args: Record<string, unknown> = {}): Promise<void> {
  const shell = internals()
  if (!shell) return
  try {
    await shell.invoke(cmd, args)
  } catch (e) {
    console.warn(`The desktop app couldn't ${cmd}:`, String(e))
  }
}

/** Size the orb's window to the orb, in CSS pixels: the rest of the screen stays clickable. */
export const fitOrb = (width: number, height: number) => call('orb_layout', { width, height })

/** Hide the quick-type box (sent, or Esc). */
export const hideQuick = () => call('quick_hide')
