import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckIcon, CloseIcon, SpeakerIcon, StopIcon, ThumbDownIcon, ThumbUpIcon } from './icons'
import { KuboGlyph } from './Kubo'
import MessageBox from './MessageBox'
import { Badge, Button, SubjectDot, inputClass } from './ui'
import {
  api,
  ApiError,
  chatChanged,
  TOO_SLOW,
  wasAborted,
  type ChatExchange,
  type ChatMessage,
} from '../lib/api'
import { dueIn, formatDue, typeLabel } from '../lib/labels'
import { mergeLatest, onLive } from '../lib/live'
import type { KuboState } from '../lib/pixelKubo'
import { useDictation } from '../lib/useDictation'
import { useVoiceSettings } from '../lib/useVoiceSettings'
import { canSpeak, speak, spokenText, stopSpeaking } from '../lib/voice'

const STARTERS = [
  "What's due this week?",
  'Open Spotify',
  'Play lofi on YouTube',
  'Search black holes on Wikipedia',
  'Organise my files',
  'What can you do?',
]

// Kubo smiles for a moment after a command worked, and dozes off when left alone.
const HAPPY_FOR_MS = 1600
const SLEEP_AFTER_MS = 2 * 60 * 1000
// After this long Kubo says it is still working (Stop is there from the start).
const SLOW_AFTER_MS = 3000
// The server starts no AI request after 45 s, and one already running may take
// 60 s more: past this, something is stuck, so the turn is stopped.
const CHAT_TIMEOUT_MS = 120_000
// Messages loaded at a time: the latest when the chat opens, older ones on scrolling up.
const PAGE = 200

export type Source = 'typed' | 'voice'
type Rating = 'up' | 'down' | null

/** The conversation with Kubo: full page (/chat) and the small panel on other pages. */
export default function ChatPanel({
  compact = false,
  initialText,
  initialSource = 'typed',
}: {
  compact?: boolean
  /** Sent once as soon as the history has loaded (a question asked on Home). */
  initialText?: string
  initialSource?: Source
}) {
  const [messages, setMessages] = useState<ChatMessage[] | null>(null)
  const [hasOlder, setHasOlder] = useState(false)
  const [loadingOlder, setLoadingOlder] = useState(false)
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const [slow, setSlow] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [speakingId, setSpeakingId] = useState<number | null>(null)
  const [happy, setHappy] = useState(false)
  const [asleep, setAsleep] = useState(false)
  const [voice, setVoice] = useVoiceSettings()
  const scroller = useRef<HTMLDivElement>(null)
  const bottom = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const sentInitial = useRef(false)
  // The turn Kubo is working on, so Stop can end it.
  const turn = useRef<{ id: string; controller: AbortController } | null>(null)
  // The words in the box came (at least partly) from the mic.
  const spoken = useRef(false)
  // After older messages are added at the top: how far from the bottom to stay.
  const keepFromBottom = useRef<number | null>(null)
  const lastId = useRef<number | null>(null)
  const lastScrollTop = useRef(0)
  // Ids for messages shown before the server has saved them (negative: never a real id).
  const pendingIds = useRef(0)
  const dictation = useDictation({
    text,
    setText,
    lang: voice.listenLang,
    onError: setError,
    onDone: () => input.current?.focus(),
  })

  // Closing the panel or leaving the page silences Kubo (the mic stops by itself).
  useEffect(() => () => stopSpeaking(), [])

  // Two quiet minutes and Kubo dozes off; typing, talking or sending wakes it (wake()).
  useEffect(() => {
    if (sending || dictation.listening) return
    const t = window.setTimeout(() => setAsleep(true), SLEEP_AFTER_MS)
    return () => window.clearTimeout(t)
  }, [text, sending, dictation.listening, messages])
  const wake = () => setAsleep(false)

  useEffect(() => {
    if (!happy) return
    const t = window.setTimeout(() => setHappy(false), HAPPY_FOR_MS)
    return () => window.clearTimeout(t)
  }, [happy])

  const kubo: KuboState = sending
    ? 'working'
    : dictation.listening
      ? 'listening'
      : happy
        ? 'happy'
        : asleep
          ? 'sleepy'
          : 'idle'

  const say = (m: ChatMessage) =>
    speak(spokenText(m), voice, {
      onStart: () => setSpeakingId(m.id),
      onEnd: () => setSpeakingId((id) => (id === m.id ? null : id)),
    })

  const toggleSpeaking = (m: ChatMessage) => {
    if (speakingId === m.id) {
      stopSpeaking()
      setSpeakingId(null)
    } else {
      say(m)
    }
  }

  const toggleMic = () => {
    wake()
    if (!dictation.listening) {
      setError(null)
      setSpeakingId(null)
      spoken.current = true
    }
    dictation.toggle()
  }

  useEffect(() => {
    api.get<ChatMessage[]>(`/chat?limit=${PAGE}`).then(
      (m) => {
        setMessages(m)
        setHasOlder(m.length === PAGE)
      },
      (e) => setError(String(e)),
    )
  }, [])

  // Something said to the orb (or typed in another window) joins this chat.
  const busy = useRef(false)
  useEffect(() => {
    busy.current = sending
  }, [sending])
  useEffect(
    () =>
      onLive((m) => {
        if (m.type !== 'chat') return
        if (m.cleared) {
          setMessages([])
          setHasOlder(false)
          return
        }
        if (busy.current) return // this panel's own message: it adds the reply itself
        api.get<ChatMessage[]>(`/chat?limit=${PAGE}`).then(
          (latest) => setMessages((now) => mergeLatest(now, latest)),
          () => {},
        )
      }),
    [],
  )

  // New messages at the end: follow them. Older ones added at the top: stay put.
  useLayoutEffect(() => {
    const box = scroller.current
    if (keepFromBottom.current !== null && box) {
      box.scrollTop = box.scrollHeight - keepFromBottom.current
      keepFromBottom.current = null
      return
    }
    const last = messages?.[messages.length - 1]?.id ?? null
    if (last !== lastId.current || sending) {
      // The first time (the history arriving) jump straight there; then glide.
      const first = lastId.current === null
      lastId.current = last
      bottom.current?.scrollIntoView({ behavior: first ? 'auto' : 'smooth', block: 'end' })
    }
  }, [messages, sending])

  const loadOlder = async () => {
    const first = messages?.find((m) => m.id > 0)
    if (!first || loadingOlder || !hasOlder) return
    setLoadingOlder(true)
    try {
      const older = await api.get<ChatMessage[]>(`/chat?limit=${PAGE}&before_id=${first.id}`)
      const box = scroller.current
      if (box) keepFromBottom.current = box.scrollHeight - box.scrollTop
      setMessages((m) => [...older, ...(m ?? [])])
      setHasOlder(older.length === PAGE)
    } catch (e) {
      setError(String(e))
    } finally {
      setLoadingOlder(false)
    }
  }

  const send = async (said: string, source: Source = spoken.current ? 'voice' : 'typed') => {
    const t = said.trim()
    if (!t || sending) return
    wake()
    // Sending while the mic is on: send what's in the box and stop listening.
    dictation.cancel()
    spoken.current = false
    setText('')
    setError(null)
    setSending(true)
    const slowTimer = window.setTimeout(() => setSlow(true), SLOW_AFTER_MS)
    // Show the user's message straight away; replace it with the saved one after.
    const pending: ChatMessage = {
      id: -++pendingIds.current, role: 'user', text: t, created_at: new Date().toISOString(),
      actions: [], suggestions: [], by: null, tasks: [], files: [],
    }
    setMessages((m) => [...(m ?? []), pending])
    const current = { id: crypto.randomUUID(), controller: new AbortController() }
    turn.current = current
    try {
      const ex = await api.post<ChatExchange>(
        '/chat',
        { text: t, turn_id: current.id, source },
        { signal: current.controller.signal, timeoutMs: CHAT_TIMEOUT_MS },
      )
      setMessages((m) => [...(m ?? []).filter((x) => x.id !== pending.id), ex.user, ex.reply])
      chatChanged()
      if (ex.reply.actions.length > 0 && ex.reply.actions.every((a) => a.ok)) setHappy(true)
      if (voice.speak) say(ex.reply)
    } catch (e) {
      // Nothing was kept: take the message back out and put the words back in the box.
      setMessages((m) => (m ?? []).filter((x) => x.id !== pending.id))
      setText((now) => now || t)
      if (wasAborted(e) || (e instanceof ApiError && e.status === 409)) return // Stop
      if (e instanceof ApiError && e.message === TOO_SLOW) {
        void api.post('/chat/stop', { turn_id: current.id }).catch(() => {})
        setError('Kubo took too long to answer, so it stopped. Try again.')
      } else {
        setError(String(e))
      }
    } finally {
      window.clearTimeout(slowTimer)
      if (turn.current === current) turn.current = null
      setSlow(false)
      setSending(false)
      input.current?.focus()
    }
  }

  /** Stop: Kubo ends the turn at its next safe point and keeps nothing. */
  const stop = () => {
    const current = turn.current
    if (!current) return
    void api.post('/chat/stop', { turn_id: current.id }).catch(() => {})
    current.controller.abort()
  }

  const rate = async (m: ChatMessage, body: { rating?: Rating; correction?: string }) => {
    try {
      const updated = await api.post<ChatMessage>(`/chat/${m.id}/feedback`, body)
      setMessages((list) => (list ?? []).map((x) => (x.id === m.id ? updated : x)))
    } catch (e) {
      setError(String(e))
    }
  }

  // "That's not what I meant": remember what they meant, then try again with it.
  const correct = async (m: ChatMessage, meant: string) => {
    await rate(m, { correction: meant })
    await send(meant, 'typed')
  }

  // A question asked on Home is sent once the history is here.
  const historyLoaded = messages !== null
  useEffect(() => {
    if (!historyLoaded || !initialText || sentInitial.current) return
    sentInitial.current = true
    send(initialText, initialSource)
  }, [historyLoaded, initialText]) // eslint-disable-line react-hooks/exhaustive-deps

  const clear = async () => {
    await api.del('/chat')
    setMessages([])
    setHasOlder(false)
    chatChanged()
  }

  const last = messages?.[messages.length - 1]
  const latestReplyId = [...(messages ?? [])].reverse().find((m) => m.role === 'kubo')?.id
  const quickReplies =
    !sending && messages
      ? messages.length === 0
        ? STARTERS
        : last?.role === 'kubo'
          ? last.suggestions
          : []
      : []

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div
        ref={scroller}
        onScroll={() => {
          // Scrolling up near the top loads earlier messages.
          const top = scroller.current?.scrollTop ?? 0
          if (top < lastScrollTop.current && top < 120) void loadOlder()
          lastScrollTop.current = top
        }}
        className="min-h-0 flex-1 overflow-y-auto"
      >
        <div className={`mx-auto w-full max-w-3xl space-y-6 ${compact ? 'px-3 py-4' : 'px-4 py-8'}`}>
          {hasOlder && (
            <div className="text-center">
              <button
                onClick={() => void loadOlder()}
                disabled={loadingOlder}
                className="rounded-full px-3 py-1 text-xs font-semibold text-stone-500 hover:bg-stone-200 disabled:opacity-60 dark:hover:bg-stone-800"
              >
                {loadingOlder ? 'Loading earlier messages...' : 'Show earlier messages'}
              </button>
            </div>
          )}
          {messages?.length === 0 && (
            <div className="flex gap-3">
              <KuboGlyph size={compact ? 24 : 28} className="mt-0.5" />
              <div>
                <p className="font-semibold">Hi! I'm Kubo.</p>
                <p className="mt-1 text-sm text-stone-500">
                  I can sort your files, keep track of assignments, open apps, search the web and
                  play music. Try one of these, or just ask me something.
                </p>
              </div>
            </div>
          )}
          {messages?.map((m) =>
            m.role === 'user' ? (
              <div key={m.id} className="flex justify-end">
                <div
                  className={`max-w-[85%] rounded-2xl rounded-br-md bg-stone-200 px-4 py-2.5 break-words whitespace-pre-line dark:bg-stone-800 ${compact ? 'text-sm' : 'text-[15px]'}`}
                >
                  {m.text}
                </div>
              </div>
            ) : (
              <KuboMessage
                key={m.id}
                m={m}
                compact={compact}
                latest={m.id === latestReplyId}
                busy={sending}
                speaking={speakingId === m.id}
                onSpeak={canSpeak() ? () => toggleSpeaking(m) : undefined}
                onRate={(rating) => void rate(m, { rating })}
                onCorrect={(meant) => void correct(m, meant)}
              />
            ),
          )}
          {sending && (
            <div className="flex items-center gap-3" data-testid="kubo-working">
              <KuboGlyph size={compact ? 24 : 28} />
              <span className="text-sm text-stone-500">
                {slow ? 'Still working on it' : 'Kubo is thinking'}
                <span className="animate-pulse">...</span>
              </span>
              {slow && (
                <button
                  onClick={stop}
                  className="rounded-lg px-2 py-1 text-sm font-semibold text-stone-600 hover:bg-stone-200 dark:text-stone-300 dark:hover:bg-stone-800"
                >
                  Stop
                </button>
              )}
            </div>
          )}
          {error && (
            <p role="alert" className="text-sm text-red-600 dark:text-red-300">
              {error}
            </p>
          )}
          <div ref={bottom} />
        </div>
      </div>

      <div className={`mx-auto w-full max-w-3xl ${compact ? 'px-3 pb-3' : 'px-4 pb-4'}`}>
        {/* Quick replies: the latest suggestions, or starters on an empty chat. Kept
            clear of the corner where Kubo sits. */}
        {quickReplies.length > 0 && (
          <div className="flex flex-wrap gap-2 pr-28 pb-3">
            {quickReplies.map((s) => (
              <button
                key={s}
                onClick={() => send(s, 'typed')}
                className="rounded-full border border-stone-300 bg-stone-50 px-3 py-1 text-xs hover:border-accent hover:text-accent dark:border-stone-700 dark:bg-stone-900"
              >
                {s}
              </button>
            ))}
          </div>
        )}
        <div className={compact ? 'pt-8' : 'pt-12'}>
          <MessageBox
            value={text}
            onChange={(t) => {
              wake()
              setText(t)
              if (!t) spoken.current = false
            }}
            onSend={() => send(text)}
            onStop={stop}
            kubo={kubo}
            inputRef={input}
            sending={sending}
            slow={slow}
            compact={compact}
            autoFocus={!compact}
            placeholder="Reply to Kubo..."
            dictation={dictation.available ? { ...dictation, toggle: toggleMic } : null}
            voice={
              canSpeak()
                ? {
                    on: voice.speak,
                    toggle: () => {
                      if (voice.speak) stopSpeaking()
                      setVoice({ speak: !voice.speak })
                    },
                  }
                : null
            }
            extra={
              !compact && messages && messages.length > 0 ? (
                <button
                  type="button"
                  onClick={clear}
                  className="rounded-lg px-2 py-1.5 text-xs text-stone-500 hover:bg-stone-200 hover:text-stone-900 dark:hover:bg-stone-700 dark:hover:text-stone-100"
                  title="Clear the conversation"
                >
                  Clear
                </button>
              ) : null
            }
          />
        </div>
      </div>
    </div>
  )
}

function KuboMessage({
  m,
  compact,
  latest,
  busy,
  speaking,
  onSpeak,
  onRate,
  onCorrect,
}: {
  m: ChatMessage
  compact: boolean
  /** The newest reply always shows its feedback buttons; older ones on hover. */
  latest: boolean
  busy: boolean
  speaking: boolean
  onSpeak?: () => void
  onRate: (rating: Rating) => void
  onCorrect: (meant: string) => void
}) {
  return (
    <div className="group/reply flex gap-3">
      <KuboGlyph size={compact ? 24 : 28} className={`mt-0.5 ${speaking ? 'animate-pulse' : ''}`} />
      <div className="min-w-0 flex-1 space-y-2.5">
        <div className="group flex items-start gap-1">
          <p className={`min-w-0 leading-relaxed break-words whitespace-pre-line ${compact ? 'text-sm' : 'text-[15px]'}`}>
            {m.text}
          </p>
          {onSpeak && (
            <button
              onClick={onSpeak}
              aria-label={speaking ? 'Stop reading' : 'Read this aloud'}
              title={speaking ? 'Stop' : 'Read aloud'}
              className={`shrink-0 rounded-lg p-1 ${speaking ? 'text-accent' : 'text-stone-400 opacity-0 group-hover:opacity-100 focus:opacity-100'} hover:bg-stone-200 dark:hover:bg-stone-800`}
            >
              {speaking ? <StopIcon /> : <SpeakerIcon />}
            </button>
          )}
        </div>

        {/* What Kubo actually did. */}
        {m.actions.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {m.actions.map((a, i) => (
              <span
                key={i}
                className="inline-flex max-w-full items-center gap-1.5 rounded-lg border border-stone-300/70 bg-stone-50 px-2.5 py-1 text-xs text-stone-500 dark:border-stone-800 dark:bg-stone-900"
              >
                {a.ok ? (
                  <CheckIcon className="h-3.5 w-3.5 shrink-0 text-accent" />
                ) : (
                  <CloseIcon className="h-3.5 w-3.5 shrink-0 text-red-600" />
                )}
                <span className="sr-only">{a.ok ? 'Done: ' : 'Failed: '}</span>
                {a.url ? (
                  <a href={a.url} target="_blank" rel="noreferrer" className="truncate hover:underline">
                    {a.label}
                  </a>
                ) : (
                  <span className="truncate">{a.label}</span>
                )}
              </span>
            ))}
          </div>
        )}

        {m.tasks.length > 0 && (
          <ul className="divide-y divide-stone-200 overflow-hidden rounded-xl border border-stone-300/70 bg-stone-50 text-sm dark:divide-stone-800 dark:border-stone-800 dark:bg-stone-900">
            {m.tasks.map((t) => (
              <li key={t.id}>
                <Link to="/tasks" className="flex items-center gap-2 px-3 py-2 hover:bg-stone-100 dark:hover:bg-stone-800">
                  <SubjectDot color={t.subject_color} />
                  <span className={`min-w-0 flex-1 truncate ${t.status === 'done' ? 'text-stone-400 line-through' : ''}`}>
                    {t.title}
                  </span>
                  <span
                    className={`shrink-0 text-xs ${t.days_left !== null && t.days_left < 0 ? 'text-red-600' : 'text-stone-500'}`}
                  >
                    {t.status === 'done'
                      ? 'finished'
                      : t.due_at
                        ? `${formatDue(t.due_at)} · ${dueIn(t.days_left)}`
                        : 'no deadline'}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}

        {m.files.length > 0 && (
          <ul className="divide-y divide-stone-200 overflow-hidden rounded-xl border border-stone-300/70 bg-stone-50 text-sm dark:divide-stone-800 dark:border-stone-800 dark:bg-stone-900">
            {m.files.map((f) => (
              <li key={f.id}>
                <button
                  // A failure (the file was moved away) is shown by the app's safety net.
                  onClick={() => api.post(`/files/${f.id}/open`)}
                  title={`Open ${f.filename}`}
                  className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-stone-100 dark:hover:bg-stone-800"
                >
                  <Badge>{typeLabel(f.doc_type)}</Badge>
                  <span className="min-w-0 flex-1 truncate">{f.title ?? f.filename}</span>
                  <span className="shrink-0 text-xs text-stone-500">{f.subject}</span>
                </button>
              </li>
            ))}
          </ul>
        )}

        <Feedback m={m} latest={latest} busy={busy} onRate={onRate} onCorrect={onCorrect} />
      </div>
    </div>
  )
}

/** Thumbs up or down, and "That's not what I meant" with a one-line answer. Kubo learns from these. */
function Feedback({
  m,
  latest,
  busy,
  onRate,
  onCorrect,
}: {
  m: ChatMessage
  latest: boolean
  busy: boolean
  onRate: (rating: Rating) => void
  onCorrect: (meant: string) => void
}) {
  const [asking, setAsking] = useState(false)
  const [meant, setMeant] = useState('')
  const rated = m.feedback ?? null
  const visible = latest || rated !== null || asking
  const thumb = (on: boolean) =>
    `flex h-7 w-7 items-center justify-center rounded-lg ${
      on ? 'bg-glow-soft text-accent' : 'text-stone-400 hover:bg-stone-200 hover:text-stone-700 dark:hover:bg-stone-800 dark:hover:text-stone-200'
    }`
  const submit = () => {
    const t = meant.trim()
    if (!t || busy) return
    onCorrect(t)
    setAsking(false)
    setMeant('')
  }
  return (
    <div
      className={`${visible ? 'flex' : 'hidden group-focus-within/reply:flex group-hover/reply:flex'} flex-wrap items-center gap-1`}
    >
      <button
        onClick={() => onRate(rated === 'up' ? null : 'up')}
        aria-label="Good answer"
        aria-pressed={rated === 'up'}
        title="Good answer"
        className={thumb(rated === 'up')}
      >
        <ThumbUpIcon className="h-4 w-4" />
      </button>
      <button
        onClick={() => onRate(rated === 'down' ? null : 'down')}
        aria-label="Bad answer"
        aria-pressed={rated === 'down'}
        title="Bad answer"
        className={thumb(rated === 'down')}
      >
        <ThumbDownIcon className="h-4 w-4" />
      </button>
      <button
        onClick={() => setAsking((a) => !a)}
        aria-expanded={asking}
        className="rounded-lg px-2 py-1 text-xs text-stone-500 hover:bg-stone-200 hover:text-stone-800 dark:hover:bg-stone-800 dark:hover:text-stone-200"
      >
        That's not what I meant
      </button>
      {m.correction && !asking && (
        <span className="min-w-0 truncate text-xs text-stone-500">You meant: “{m.correction}”</span>
      )}
      {asking && (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            submit()
          }}
          className="mt-1 flex w-full gap-2"
        >
          <input
            autoFocus
            value={meant}
            maxLength={500}
            onChange={(e) => setMeant(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') setAsking(false)
            }}
            placeholder="What did you mean? Kubo will try again"
            aria-label="What did you mean?"
            className={inputClass}
          />
          <Button type="submit" variant="primary" disabled={!meant.trim() || busy}>
            Send
          </Button>
        </form>
      )}
    </div>
  )
}

