import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckIcon, CloseIcon, SpeakerIcon, StopIcon } from './icons'
import { KuboGlyph } from './Kubo'
import MessageBox from './MessageBox'
import { Badge, SubjectDot } from './ui'
import { api, chatChanged, type ChatExchange, type ChatMessage } from '../lib/api'
import { dueIn, formatDue, typeLabel } from '../lib/labels'
import type { KuboState } from '../lib/pixelKubo'
import { useDictation } from '../lib/useDictation'
import { useVoiceSettings } from '../lib/useVoiceSettings'
import { canListen, canSpeak, speak, spokenText, stopSpeaking } from '../lib/voice'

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

/** The conversation with Kubo: full page (/chat) and the small panel on other pages. */
export default function ChatPanel({
  compact = false,
  initialText,
}: {
  compact?: boolean
  /** Sent once as soon as the history has loaded (a question asked on Home). */
  initialText?: string
}) {
  const [messages, setMessages] = useState<ChatMessage[] | null>(null)
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [speakingId, setSpeakingId] = useState<number | null>(null)
  const [happy, setHappy] = useState(false)
  const [asleep, setAsleep] = useState(false)
  const [voice, setVoice] = useVoiceSettings()
  const bottom = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const sentInitial = useRef(false)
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
    }
    dictation.toggle()
  }

  useEffect(() => {
    api.get<ChatMessage[]>('/chat').then(setMessages, (e) => setError(String(e)))
  }, [])

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, sending])

  const send = async (said: string) => {
    const t = said.trim()
    if (!t || sending) return
    wake()
    // Sending while the mic is on: send what's in the box and stop listening.
    dictation.cancel()
    setText('')
    setError(null)
    setSending(true)
    // Show the user's message straight away; replace it with the saved one after.
    const pending: ChatMessage = {
      id: -Date.now(), role: 'user', text: t, created_at: new Date().toISOString(),
      actions: [], suggestions: [], by: null, tasks: [], files: [],
    }
    setMessages((m) => [...(m ?? []), pending])
    try {
      const ex = await api.post<ChatExchange>('/chat', { text: t })
      setMessages((m) => [...(m ?? []).filter((x) => x.id !== pending.id), ex.user, ex.reply])
      chatChanged()
      if (ex.reply.actions.length > 0 && ex.reply.actions.every((a) => a.ok)) setHappy(true)
      if (voice.speak) say(ex.reply)
    } catch (e) {
      setError(String(e))
    } finally {
      setSending(false)
      input.current?.focus()
    }
  }

  // A question asked on Home is sent once the history is here.
  const historyLoaded = messages !== null
  useEffect(() => {
    if (!historyLoaded || !initialText || sentInitial.current) return
    sentInitial.current = true
    send(initialText)
  }, [historyLoaded, initialText]) // eslint-disable-line react-hooks/exhaustive-deps

  const clear = async () => {
    await api.del('/chat')
    setMessages([])
    chatChanged()
  }

  const last = messages?.[messages.length - 1]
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
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className={`mx-auto w-full max-w-3xl space-y-6 ${compact ? 'px-3 py-4' : 'px-4 py-8'}`}>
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
                  className={`max-w-[85%] rounded-2xl rounded-br-md bg-stone-200 px-4 py-2.5 whitespace-pre-line dark:bg-stone-800 ${compact ? 'text-sm' : 'text-[15px]'}`}
                >
                  {m.text}
                </div>
              </div>
            ) : (
              <KuboMessage
                key={m.id}
                m={m}
                compact={compact}
                speaking={speakingId === m.id}
                onSpeak={canSpeak() ? () => toggleSpeaking(m) : undefined}
              />
            ),
          )}
          {sending && (
            <div className="flex items-center gap-3">
              <KuboGlyph size={compact ? 24 : 28} />
              <span className="text-sm text-stone-500">
                Kubo is thinking<span className="animate-pulse">...</span>
              </span>
            </div>
          )}
          {error && <p className="text-sm text-red-600">{error}</p>}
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
                onClick={() => send(s)}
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
            }}
            onSend={() => send(text)}
            kubo={kubo}
            inputRef={input}
            sending={sending}
            compact={compact}
            autoFocus={!compact}
            placeholder="Reply to Kubo..."
            dictation={canListen() ? { ...dictation, toggle: toggleMic } : null}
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
  speaking,
  onSpeak,
}: {
  m: ChatMessage
  compact: boolean
  speaking: boolean
  onSpeak?: () => void
}) {
  return (
    <div className="flex gap-3">
      <KuboGlyph size={compact ? 24 : 28} className={`mt-0.5 ${speaking ? 'animate-pulse' : ''}`} />
      <div className="min-w-0 flex-1 space-y-2.5">
        <div className="group flex items-start gap-1">
          <p className={`min-w-0 leading-relaxed whitespace-pre-line ${compact ? 'text-sm' : 'text-[15px]'}`}>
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
      </div>
    </div>
  )
}
