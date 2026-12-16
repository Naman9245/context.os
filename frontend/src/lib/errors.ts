// Errors the app hits in the browser. Each gets a short id, is sent to the
// server's log (POST /api/errors, so "error 7f3a2c" can be found later), and is
// shown to the student as one plain sentence - never a stack trace.

import { ApiError, wasAborted } from './api'
import { toast } from './toast'

/** Six hex characters, like the server's error ids. */
export function newErrorId(): string {
  const bytes = new Uint8Array(3)
  crypto.getRandomValues(bytes)
  return [...bytes].map((b) => b.toString(16).padStart(2, '0')).join('')
}

export function asError(value: unknown): Error {
  return value instanceof Error ? value : new Error(String(value))
}

/** Tell the server's log about an error; returns its id. Never throws. */
export function reportError(error: unknown, where: string, extra = ''): string {
  const id = newErrorId()
  const e = asError(error)
  const body = {
    error_id: id,
    where: where.slice(0, 300),
    kind: (e.name || 'Error').slice(0, 120),
    message: e.message.slice(0, 2000),
    stack: `${e.stack ?? ''}\n${extra}`.trim().slice(0, 8000),
  }
  try {
    void fetch('/api/errors', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      keepalive: true,
    }).catch(() => {})
  } catch {
    // no server to tell: the student still sees the message
  }
  return id
}

/** What "Copy details" puts on the clipboard: enough to find the error, nothing personal. */
export function errorDetails(id: string, error: unknown, where: string): string {
  const e = asError(error)
  return [
    `ContextOS error ${id}`,
    `What: ${e.name}: ${e.message}`.slice(0, 500),
    `Where: ${where}`,
    `When: ${new Date().toISOString()}`,
  ].join('\n')
}

export const somethingWentWrong = (id: string) =>
  `Something went wrong (error ${id}). Kubo kept a note.`

/**
 * The safety net for failures no code caught: a button whose request failed, an
 * exception in a click handler. The student sees what happened instead of nothing.
 */
export function installGlobalErrorHandlers(): () => void {
  const onRejection = (event: PromiseRejectionEvent) => {
    const reason = event.reason
    event.preventDefault() // handled here: shown to the student, logged on the server
    if (wasAborted(reason)) return
    if (reason instanceof ApiError) {
      // The server already logged an unexpected error under its own id.
      toast(reason.message)
      return
    }
    if (import.meta.env.DEV) console.error(reason) // keep the stack in front of developers
    toast(somethingWentWrong(reportError(reason, `${location.pathname} (unhandled promise)`)))
  }
  const onError = (event: ErrorEvent) => {
    if (!event.error) return // a resource that failed to load: not ours to report
    event.preventDefault()
    if (import.meta.env.DEV) console.error(event.error)
    toast(somethingWentWrong(reportError(event.error, `${location.pathname} (uncaught)`)))
  }
  window.addEventListener('unhandledrejection', onRejection)
  window.addEventListener('error', onError)
  return () => {
    window.removeEventListener('unhandledrejection', onRejection)
    window.removeEventListener('error', onError)
  }
}
