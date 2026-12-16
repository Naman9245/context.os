// Short messages that appear for a few seconds at the top of the screen
// (Toaster draws them). Used when something fails with no other place to say so.

export type Toast = { id: number; text: string; tone: 'bad' | 'info' }

const SHOW_FOR_MS = 8000
const MAX_SHOWN = 3

let toasts: Toast[] = []
let nextId = 1
const listeners = new Set<() => void>()

function emit() {
  for (const fn of listeners) fn()
}

export function toast(text: string, tone: Toast['tone'] = 'bad'): number {
  // The same message twice in a row (a button pressed again) shows once.
  const same = toasts.find((t) => t.text === text)
  if (same) return same.id
  const item = { id: nextId++, text, tone }
  toasts = [...toasts, item].slice(-MAX_SHOWN)
  emit()
  window.setTimeout(() => dismiss(item.id), SHOW_FOR_MS)
  return item.id
}

export function dismiss(id: number) {
  const before = toasts.length
  toasts = toasts.filter((t) => t.id !== id)
  if (toasts.length !== before) emit()
}

// For useSyncExternalStore.
export function subscribe(fn: () => void): () => void {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

export const currentToasts = () => toasts
