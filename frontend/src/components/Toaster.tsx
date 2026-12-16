import { useSyncExternalStore } from 'react'
import { currentToasts, dismiss, subscribe } from '../lib/toast'
import { CloseIcon } from './icons'

/** Draws the toasts from lib/toast.ts, top centre, above everything but dialogs. */
export default function Toaster() {
  const toasts = useSyncExternalStore(subscribe, currentToasts)
  if (toasts.length === 0) return null
  return (
    <div className="pointer-events-none fixed inset-x-0 top-3 z-[70] flex flex-col items-center gap-2 px-4">
      {toasts.map((t) => (
        <div
          key={t.id}
          role={t.tone === 'bad' ? 'alert' : 'status'}
          className={`pointer-events-auto flex w-full max-w-md items-start gap-3 rounded-xl border px-4 py-3 text-sm shadow-lg ${
            t.tone === 'bad'
              ? 'border-red-200 bg-red-50 text-red-900 dark:border-red-900 dark:bg-red-950 dark:text-red-200'
              : 'border-stone-300 bg-stone-50 text-stone-700 dark:border-stone-700 dark:bg-stone-900 dark:text-stone-200'
          }`}
        >
          <p className="min-w-0 flex-1 break-words">{t.text}</p>
          <button
            onClick={() => dismiss(t.id)}
            aria-label="Dismiss"
            className="-m-1 shrink-0 rounded-lg p-1 opacity-70 hover:opacity-100"
          >
            <CloseIcon className="h-4 w-4" />
          </button>
        </div>
      ))}
    </div>
  )
}
