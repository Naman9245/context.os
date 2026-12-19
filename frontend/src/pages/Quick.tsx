import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { KuboGlyph } from '../components/Kubo'
import { api } from '../lib/api'
import { hideQuick } from '../lib/shell'

/**
 * Quick type (F2.10): a one-line box the desktop app opens over any app with
 * Ctrl+Alt+K (changeable in Settings), for when talking isn't possible. Kubo
 * answers in the orb, like a spoken command, and in the chat.
 */
export default function Quick() {
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const input = useRef<HTMLInputElement>(null)

  useLayoutEffect(() => {
    document.documentElement.classList.add('orb')
    document.title = 'Ask Kubo'
    return () => document.documentElement.classList.remove('orb')
  }, [])

  // The box is shown again and again: each time, the cursor is ready in it.
  useEffect(() => {
    const focus = () => input.current?.focus()
    focus()
    window.addEventListener('focus', focus)
    return () => window.removeEventListener('focus', focus)
  }, [])

  const close = () => {
    setError(null)
    void hideQuick()
  }

  const send = async () => {
    const said = text.trim()
    if (!said || sending) return
    setSending(true)
    setError(null)
    try {
      await api.post('/talk/type', { text: said })
      setText('')
      void hideQuick()
    } catch (e) {
      setError(String(e))
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="p-2">
      <form
        onSubmit={(e) => {
          e.preventDefault()
          void send()
        }}
        className="rounded-3xl border-[5px] border-stone-300 bg-screen px-4 py-3 text-stone-100 shadow-xl shadow-black/30 dark:border-stone-700"
      >
        <div className="flex items-center gap-3">
          <KuboGlyph size={28} />
          <input
            ref={input}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => e.key === 'Escape' && close()}
            maxLength={2000}
            aria-label="Ask Kubo"
            placeholder="Ask Kubo anything..."
            className="min-w-0 flex-1 bg-transparent text-base text-stone-50 outline-none placeholder:text-stone-400"
          />
          {/* Mint on Kubo's screen in both modes, like Send in the dark theme. */}
          <button
            type="submit"
            disabled={!text.trim() || sending}
            className="rounded-lg bg-glow px-3.5 py-2 text-sm font-semibold text-stone-950 transition hover:bg-glow/85 disabled:opacity-40"
          >
            Send
          </button>
        </div>
        {error && (
          <p role="alert" className="mt-2 text-sm text-red-300">
            {error}
          </p>
        )}
      </form>
    </div>
  )
}
