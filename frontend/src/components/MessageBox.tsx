import { useLayoutEffect, type ReactNode, type RefObject } from 'react'
import type { KuboState } from '../lib/pixelKubo'
import { MicIcon, SendIcon, SpeakerIcon, SpeakerOffIcon, StopIcon } from './icons'
import { PixelKubo } from './Kubo'

/**
 * The one big message box, with pixel Kubo sitting on its top edge.
 * Enter sends, Shift+Enter starts a new line. The box grows with what you type
 * or say, and follows the newest words while you dictate. While Kubo works,
 * Send becomes Stop (when the page passes `onStop`).
 */
export default function MessageBox({
  value,
  onChange,
  onSend,
  onStop,
  kubo,
  inputRef,
  sending = false,
  slow = false,
  dictation = null,
  voice = null,
  placeholder = 'Ask Kubo anything...',
  compact = false,
  autoFocus = false,
  extra,
}: {
  value: string
  onChange: (text: string) => void
  onSend: () => void
  /** Stop the turn Kubo is working on. */
  onStop?: () => void
  kubo: KuboState
  inputRef: RefObject<HTMLTextAreaElement | null>
  sending?: boolean
  /** Kubo has been working for a while: say so. */
  slow?: boolean
  dictation?: { listening: boolean; seconds: number; toggle: () => void } | null
  voice?: { on: boolean; toggle: () => void } | null
  placeholder?: string
  compact?: boolean
  autoFocus?: boolean
  extra?: ReactNode
}) {
  const listening = dictation?.listening ?? false

  useLayoutEffect(() => {
    const box = inputRef.current
    if (!box) return
    const fit = () => {
      const max = compact ? 120 : 220
      box.style.height = 'auto'
      box.style.height = `${Math.min(box.scrollHeight, max)}px`
      box.style.overflowY = box.scrollHeight > max ? 'auto' : 'hidden'
      if (listening) box.scrollTop = box.scrollHeight
    }
    fit()
    // A new width re-wraps the text (panel opened, window resized). Our own
    // height changes are ignored, so this can't loop.
    let width = box.clientWidth
    const watch = new ResizeObserver(() => {
      if (box.clientWidth !== width) {
        width = box.clientWidth
        fit()
      }
    })
    watch.observe(box)
    return () => watch.disconnect()
  }, [value, listening, compact, inputRef])

  const seconds = dictation?.seconds ?? 0
  const clock = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
  const status = listening
    ? compact
      ? `● Listening ${clock}`
      : `● Listening ${clock} · tap the mic when you're done, then send`
    : sending
      ? slow
        ? '● Still working'
        : '● Kubo is working'
      : ''

  return (
    <div className="relative">
      <PixelKubo
        state={kubo}
        scale={compact ? 2 : 3}
        className={`pointer-events-none absolute ${compact ? 'right-6 -top-[31px]' : 'right-10 -top-[46px]'}`}
      />
      <form
        onSubmit={(e) => {
          e.preventDefault()
          onSend()
        }}
        className={`rounded-2xl border bg-stone-50/95 shadow-lg shadow-stone-900/5 backdrop-blur transition dark:bg-stone-800/90 dark:shadow-black/30 ${
          listening
            ? 'border-glow ring-2 ring-glow/30'
            : 'border-stone-300 focus-within:border-stone-500 dark:border-stone-700 dark:focus-within:border-stone-500'
        }`}
      >
        <textarea
          ref={inputRef}
          rows={1}
          autoFocus={autoFocus}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              onSend()
            }
          }}
          placeholder={listening ? 'Listening... tap the mic when you are done' : placeholder}
          aria-label="Message Kubo"
          className={`block w-full resize-none bg-transparent px-4 leading-6 outline-none placeholder:text-stone-400 ${
            compact ? 'pt-3 text-sm' : 'pt-4 text-[15px]'
          }`}
        />
        <div className={`flex items-center gap-1 ${compact ? 'px-2 pb-2' : 'px-2.5 pb-2.5'}`}>
          {voice && (
            <button
              type="button"
              onClick={voice.toggle}
              aria-label={voice.on ? 'Mute Kubo' : 'Let Kubo speak'}
              aria-pressed={voice.on}
              title={voice.on ? 'Kubo reads replies aloud (click to mute)' : 'Kubo is muted'}
              className={`flex h-9 w-9 items-center justify-center rounded-lg hover:bg-stone-200 dark:hover:bg-stone-700 ${
                voice.on ? 'text-accent' : 'text-stone-400'
              }`}
            >
              {voice.on ? <SpeakerIcon /> : <SpeakerOffIcon />}
            </button>
          )}
          <p role="status" className="min-w-0 flex-1 truncate px-1 font-mono text-[11px] font-medium tracking-[0.08em] text-accent uppercase">
            {status}
          </p>
          {extra}
          {dictation && (
            <button
              type="button"
              onClick={dictation.toggle}
              disabled={sending}
              aria-label={listening ? 'Stop listening' : 'Talk to Kubo'}
              aria-pressed={listening}
              title={listening ? 'Stop listening (your words stay in the box)' : 'Talk to Kubo'}
              className={`flex h-9 w-9 items-center justify-center rounded-lg disabled:opacity-40 ${
                listening
                  ? 'bg-glow-soft text-accent'
                  : 'text-stone-500 hover:bg-stone-200 hover:text-stone-900 dark:hover:bg-stone-700 dark:hover:text-stone-100'
              }`}
            >
              {listening ? <StopIcon /> : <MicIcon />}
            </button>
          )}
          {sending && onStop ? (
            <button
              type="button"
              onClick={onStop}
              aria-label="Stop"
              title="Stop Kubo"
              className="flex h-9 w-9 items-center justify-center rounded-full bg-stone-900 text-stone-50 transition hover:bg-stone-700 dark:bg-stone-100 dark:text-stone-900 dark:hover:bg-stone-300"
            >
              <StopIcon />
            </button>
          ) : (
            <button
              type="submit"
              disabled={!value.trim() || sending}
              aria-label="Send"
              title="Send (Enter)"
              className="flex h-9 w-9 items-center justify-center rounded-full bg-glow text-stone-950 transition hover:bg-glow/85 disabled:bg-stone-200 disabled:text-stone-400 dark:disabled:bg-stone-700 dark:disabled:text-stone-500"
            >
              <SendIcon />
            </button>
          )}
        </div>
      </form>
    </div>
  )
}
