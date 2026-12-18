import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { CloseIcon, MicIcon } from '../components/icons'
import { PixelKubo } from '../components/Kubo'
import { Readout } from '../components/ui'
import type { ChatMessage } from '../lib/api'
import { forgetChosenVoice } from '../lib/kuboVoice'
import { dueIn } from '../lib/labels'
import { onLive } from '../lib/live'
import {
  IDLE_STATE,
  MIC_LABEL,
  OrbLink,
  announcement,
  headline,
  holdHint,
  isLive,
  keyName,
  kuboFor,
  listeningHint,
  shortText,
  type MicState,
  type OrbState,
} from '../lib/orb'
import { fitOrb, inShell } from '../lib/shell'

/**
 * The orb (F2.3): Kubo in the corner of the screen, outside the browser. Shown by
 * the desktop app while the talk key is held and while Kubo works; it says what
 * Kubo is doing, shows the words heard and the answer, and always shows whether
 * the mic is on. Everything it shows comes from the server (lib/orb.ts).
 */
export default function Orb() {
  const [state, setState] = useState<OrbState>(IDLE_STATE)
  const [connected, setConnected] = useState(false)
  const link = useRef<OrbLink | null>(null)
  const box = useRef<HTMLDivElement>(null)

  // The window around the orb is see-through.
  useLayoutEffect(() => {
    document.documentElement.classList.add('orb')
    document.title = 'Kubo'
    return () => document.documentElement.classList.remove('orb')
  }, [])

  // Idle, the orb's window is hidden: still every animation, so the hidden page
  // draws nothing (the desktop app keeps it running, to answer the key at once).
  const asleep = state.phase === 'idle'
  useLayoutEffect(() => {
    document.documentElement.classList.toggle('orb-asleep', asleep)
  }, [asleep])

  useEffect(() => {
    const l = new OrbLink({ onState: setState, onConnection: setConnected })
    link.current = l
    l.start()
    // A voice chosen again in the app's Settings is used for the next answer.
    const off = onLive((m) => m.type === 'voice_prefs' && forgetChosenVoice())
    return () => {
      off()
      l.stop()
      link.current = null
    }
  }, [])

  // Tell the server when "listening" is on screen: the key-to-listening time.
  useEffect(() => {
    if (state.phase !== 'listening' || !state.turn) return
    const turn = state.turn
    const frame = requestAnimationFrame(() => link.current?.shown('listening', turn))
    return () => cancelAnimationFrame(frame)
  }, [state.phase, state.turn])

  // The window is exactly as big as the orb, so the screen around it stays clickable.
  useLayoutEffect(() => {
    const el = box.current
    if (!el || !inShell()) return
    const fit = () => {
      const r = el.getBoundingClientRect()
      void fitOrb(Math.ceil(r.width), Math.ceil(r.height))
    }
    fit()
    const watcher = new ResizeObserver(fit)
    watcher.observe(el)
    return () => watcher.disconnect()
  }, [])

  const live = isLive(state.phase)
  return (
    <div
      ref={box}
      className="w-[360px] p-2"
      onMouseEnter={() => link.current?.hover(true)}
      onMouseLeave={() => link.current?.hover(false)}
    >
      <div
        role="group"
        aria-label="Kubo"
        data-phase={state.phase}
        className="overflow-hidden rounded-3xl border-[5px] border-stone-300 bg-screen text-stone-100 shadow-xl shadow-black/30 dark:border-stone-700"
      >
        <div className="flex items-start gap-3 px-3 pt-2.5 pb-3">
          {/* Drag Kubo to move the orb; the desktop app remembers where. */}
          <div data-tauri-drag-region className="mt-0.5 cursor-grab rounded-xl active:cursor-grabbing" title="Drag to move">
            <PixelKubo state={kuboFor(state)} scale={3} className="pointer-events-none" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <Readout className="text-glow">{headline(state)}</Readout>
              <MicBadge mic={state.mic} />
              {(live || state.phase !== 'idle') && (
                <button
                  type="button"
                  onClick={() => link.current?.cancel()}
                  aria-label={live ? 'Stop' : 'Close'}
                  title={live ? 'Stop (Esc)' : 'Close'}
                  className="ml-auto -mr-1 flex h-7 w-7 items-center justify-center rounded-full text-stone-300 hover:bg-stone-800 hover:text-stone-50"
                >
                  <CloseIcon className="h-4 w-4" />
                </button>
              )}
            </div>
            <Body state={state} connected={connected} link={link} />
          </div>
        </div>
        {state.phase === 'arming' && state.arming && (
          <ArmingBar key={state.arming.since} since={state.arming.since} holdMs={state.arming.hold_ms} />
        )}
      </div>
      <div role="status" aria-live="polite" className="sr-only">
        {announcement(state)}
      </div>
    </div>
  )
}

function Body({
  state,
  connected,
  link,
}: {
  state: OrbState
  connected: boolean
  link: React.RefObject<OrbLink | null>
}) {
  const quiet = 'mt-1 text-sm text-stone-300'
  switch (state.phase) {
    case 'idle':
      return (
        <p className={quiet}>
          {!connected
            ? 'Connecting to Kubo...'
            : state.paused
              ? 'Kubo is paused. Turn it back on from its icon in the tray.'
              : holdHint(state.key, state.hold_ms)}
        </p>
      )
    case 'arming':
      return <p className={quiet}>Keep holding {keyName(state.key)}, then talk.</p>
    case 'listening':
      return (
        <>
          <p className={`mt-1 text-[15px] leading-snug ${state.words ? 'text-stone-50' : 'text-stone-400'}`}>
            {state.words || 'Say something...'}
          </p>
          <p className="mt-1 text-xs text-stone-400">{listeningHint(state)}</p>
        </>
      )
    case 'thinking':
      return <p className="mt-1 text-[15px] leading-snug text-stone-300 italic">&ldquo;{state.words}&rdquo;</p>
    case 'speaking':
    case 'done':
      return state.reply ? <Reply message={state.reply} heard={state.words} link={link} /> : null
    case 'failed':
    case 'needs_you':
      return (
        <div className="mt-1 space-y-2">
          <p className="text-sm leading-snug text-stone-100">{state.problem?.message ?? 'Something went wrong.'}</p>
          {state.problem?.fix?.text && <p className="text-xs text-stone-400">{state.problem.fix.text}</p>}
          {state.problem?.fix && (
            <button
              type="button"
              onClick={() => {
                const fix = state.problem?.fix
                if (fix?.open) link.current?.open({ uri: fix.open })
                else if (fix?.path) link.current?.open({ path: fix.path })
              }}
              className="rounded-full bg-glow px-3 py-1 text-xs font-semibold text-stone-950 hover:brightness-95"
            >
              {state.problem.fix.label}
            </button>
          )}
        </div>
      )
  }
}

const CARDS = 3

/** What Kubo heard, its answer, and up to three of the answer's task or file cards. */
function Reply({
  message,
  heard,
  link,
}: {
  message: ChatMessage
  heard: string
  link: React.RefObject<OrbLink | null>
}) {
  const text = shortText(message.text)
  const more = text !== message.text.trim() || message.tasks.length > CARDS || message.files.length > CARDS
  return (
    <div className="mt-1">
      {heard && <p className="truncate text-xs text-stone-400">&ldquo;{heard}&rdquo;</p>}
      <p data-testid="orb-reply" className="text-[15px] leading-snug text-stone-50">
        {text}
      </p>
      {(message.tasks.length > 0 || message.files.length > 0) && (
        <ul className="mt-2 space-y-1">
          {message.tasks.slice(0, CARDS).map((t) => (
            <li key={`t${t.id}`} className="flex items-baseline gap-2 rounded-lg bg-stone-800/70 px-2 py-1 text-xs">
              <span className="min-w-0 flex-1 truncate text-stone-100">{t.title}</span>
              <span className="shrink-0 text-stone-400">{t.due_at ? dueIn(t.days_left) : 'no date'}</span>
            </li>
          ))}
          {message.files.slice(0, CARDS).map((f) => (
            <li key={`f${f.id}`} className="truncate rounded-lg bg-stone-800/70 px-2 py-1 text-xs text-stone-100">
              {f.title ?? f.filename}
            </li>
          ))}
        </ul>
      )}
      {more && (
        <button
          type="button"
          onClick={() => link.current?.open({ path: '/chat' })}
          className="mt-2 text-xs font-semibold text-glow underline-offset-2 hover:underline"
        >
          See it all in the chat
        </button>
      )}
    </div>
  )
}

/** Whether the mic is on, always in sight while the orb shows. */
function MicBadge({ mic }: { mic: MicState }) {
  const on = mic === 'open' || mic === 'opening'
  return (
    <span
      className={`flex items-center gap-1 rounded-full px-1.5 py-0.5 ${on ? 'bg-glow/15 text-glow' : mic === 'off' ? 'text-amber-300' : 'text-stone-400'}`}
      title={MIC_LABEL[mic]}
    >
      {on ? <span className="orb-mic-dot h-1.5 w-1.5 rounded-full bg-glow" /> : <MicIcon className="h-3 w-3" />}
      <Readout>{MIC_LABEL[mic]}</Readout>
    </span>
  )
}

/** The hold filling up: when it's full, Kubo listens. */
function ArmingBar({ since, holdMs }: { since: number; holdMs: number }) {
  // How far along the hold already is when the orb appears (it shows partway through).
  const [elapsed] = useState(() => Math.max(0, Date.now() - since))
  return (
    <div className="mx-4 mb-2 h-1 overflow-hidden rounded-full bg-stone-700" aria-hidden>
      <div
        className="orb-fill h-full rounded-full bg-glow"
        style={{ animationDuration: `${holdMs}ms`, animationDelay: `-${Math.min(elapsed, holdMs)}ms` }}
      />
    </div>
  )
}
