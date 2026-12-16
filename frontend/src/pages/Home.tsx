import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import ErrorBoundary from '../components/ErrorBoundary'
import { SpeakerIcon, SpeakerOffIcon } from '../components/icons'
import { KuboGlyph } from '../components/Kubo'
import MessageBox from '../components/MessageBox'
import { Readout } from '../components/ui'
import { api, type ChatMessage, type Doc, type Health, type Task } from '../lib/api'
import { dueIn, timeAgo } from '../lib/labels'
import { greetingFor } from '../lib/prefs'
import { useDictation } from '../lib/useDictation'
import { useName } from '../lib/useName'
import { useVoiceSettings } from '../lib/useVoiceSettings'
import { canListen, canSpeak, stopSpeaking } from '../lib/voice'

const PROVIDER = { gemini: 'Gemini', groq: 'Groq' } as const

const CHIP =
  'flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-sm text-stone-500 hover:bg-stone-200 hover:text-stone-900 dark:hover:bg-stone-800 dark:hover:text-stone-100'

/** Home: Kubo's chat-first front page, like the Claude app. */
export default function Home() {
  const navigate = useNavigate()
  const [name] = useName()
  const [voice, setVoice] = useVoiceSettings()
  const [text, setText] = useState('')
  const [error, setError] = useState<string | null>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  // The words in the box came (at least partly) from the mic: the event log says "voice".
  const spoken = useRef(false)
  const dictation = useDictation({
    text,
    setText,
    lang: voice.listenLang,
    onError: setError,
    onDone: () => input.current?.focus(),
  })
  const [health, setHealth] = useState<Health | null>(null)
  const [tasks, setTasks] = useState<Task[] | null>(null)
  const [plan, setPlan] = useState<Doc[] | null>(null)
  const [chat, setChat] = useState<ChatMessage[] | null>(null)

  useEffect(() => {
    api.get<Health>('/health').then(setHealth, () => setHealth(null))
    api.get<Task[]>('/tasks').then(setTasks, () => setTasks([]))
    api.get<Doc[]>('/organize/plan').then(setPlan, () => setPlan([]))
    api.get<ChatMessage[]>('/chat?limit=6').then(setChat, () => setChat([]))
  }, [])

  // Asking here opens the chat, which sends the question.
  const send = () => {
    const t = text.trim()
    if (!t) return
    dictation.cancel()
    navigate('/chat', { state: { send: t, source: spoken.current ? 'voice' : 'typed' } })
  }

  const model = !health
    ? null
    : health.llm_provider === 'none'
      ? 'AI off · rules only'
      : `${PROVIDER[health.llm_provider]} · ${health.llm_model ?? 'default model'}`

  return (
    <div className="relative mx-auto flex min-h-[calc(100dvh-3.5rem)] w-full max-w-3xl flex-col justify-center px-4 pt-10 pb-24 md:min-h-dvh md:pb-10">
      {/* A faint glow behind the greeting, like Kubo's screen lighting the room. */}
      <div
        aria-hidden
        className="pointer-events-none absolute top-[14%] left-1/2 -z-10 h-72 w-[40rem] max-w-full -translate-x-1/2 rounded-full bg-glow/25 blur-3xl dark:bg-glow/10"
      />
      <h1 className="flex flex-wrap items-center justify-center gap-3 text-center font-display text-4xl font-bold tracking-tight sm:text-5xl">
        <KuboGlyph size={46} />
        <span>{greetingFor(new Date(), name)}</span>
      </h1>

      <div className="mt-16">
        <MessageBox
          value={text}
          onChange={setText}
          onSend={send}
          kubo={dictation.listening ? 'listening' : 'idle'}
          inputRef={input}
          autoFocus
          placeholder='Ask Kubo anything, or say "open my DBMS notes"'
          dictation={
            canListen()
              ? {
                  ...dictation,
                  toggle: () => {
                    if (!dictation.listening) spoken.current = true
                    dictation.toggle()
                  },
                }
              : null
          }
        />
      </div>
      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 px-1">
        <Link to="/settings" className={CHIP} title="Change it in Settings">
          {model ?? '...'}
        </Link>
        {canSpeak() && (
          <button
            onClick={() => {
              if (voice.speak) stopSpeaking()
              setVoice({ speak: !voice.speak })
            }}
            aria-pressed={voice.speak}
            className={CHIP}
          >
            {voice.speak ? <SpeakerIcon /> : <SpeakerOffIcon />}
            Voice {voice.speak ? 'on' : 'off'}
          </button>
        )}
      </div>
      {error && <p className="mt-3 px-1 text-sm text-red-600">{error}</p>}

      <section className="mt-14" aria-labelledby="coming-up">
        <div className="mb-3 flex items-center justify-between px-1">
          <h2 id="coming-up" className="text-sm font-semibold text-stone-500">
            Coming up for you
          </h2>
          <Link to="/dashboard" className="text-sm text-stone-500 hover:text-stone-900 dark:hover:text-stone-100">
            Dashboard
          </Link>
        </div>
        {/* Each card stands alone: one that fails to draw leaves the others working. */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <ErrorBoundary area="part" label="Home: next deadline">
            <TaskCard tasks={tasks} />
          </ErrorBoundary>
          <ErrorBoundary area="part" label="Home: files to sort">
            <FilesCard plan={plan} />
          </ErrorBoundary>
          <ErrorBoundary area="part" label="Home: last chat">
            <ChatCard chat={chat} />
          </ErrorBoundary>
        </div>
      </section>
    </div>
  )
}

/** Like "Recent artifacts" in the Claude app: a dark screen preview, then a title row. */
function RecentCard({
  to,
  kind,
  title,
  body,
  footer,
  meta = '',
  late = false,
}: {
  to: string
  kind: string
  title: string
  body: ReactNode
  footer: string
  meta?: string
  late?: boolean
}) {
  return (
    <Link
      to={to}
      className="group flex flex-col overflow-hidden rounded-2xl border border-stone-300/70 bg-stone-50 transition hover:-translate-y-0.5 hover:border-stone-400 dark:border-stone-800 dark:bg-stone-900 dark:hover:border-stone-600"
    >
      <div className="h-36 space-y-1.5 bg-screen px-4 py-3.5 text-stone-100">
        <Readout className="text-glow">{kind}</Readout>
        <p className="truncate text-sm font-semibold">{title}</p>
        <div className="line-clamp-3 text-xs leading-relaxed text-stone-300">{body}</div>
      </div>
      <div className="flex items-center gap-2 px-4 py-3">
        <span className="min-w-0 flex-1 truncate text-sm font-semibold">{footer}</span>
        {meta && <span className={`shrink-0 text-xs ${late ? 'text-red-600' : 'text-stone-500'}`}>{meta}</span>}
      </div>
    </Link>
  )
}

function CardSkeleton() {
  return (
    <div className="h-[11.75rem] animate-pulse rounded-2xl border border-stone-300/70 bg-stone-50 dark:border-stone-800 dark:bg-stone-900" />
  )
}

function TaskCard({ tasks }: { tasks: Task[] | null }) {
  if (tasks === null) return <CardSkeleton />
  const next = tasks
    .filter((t) => t.status === 'todo' && t.due_at)
    .sort((a, b) => (a.due_at ?? '').localeCompare(b.due_at ?? ''))[0]
  const toConfirm = tasks.filter((t) => t.status === 'suggested').length
  if (next) {
    const steps = next.steps.filter((s) => !s.done).slice(0, 3)
    return (
      <RecentCard
        to="/tasks"
        kind="Next deadline"
        title={next.title}
        body={
          steps.length > 0
            ? steps.map((s) => <p key={s.id} className="truncate">○ {s.text}</p>)
            : 'No to-do list yet. Ask Kubo to make one.'
        }
        // A deadline from a notice has no subject; name the page it opens instead.
        footer={next.subject ?? 'Assignments'}
        meta={dueIn(next.days_left)}
        late={next.days_left !== null && next.days_left < 0}
      />
    )
  }
  if (toConfirm > 0) {
    return (
      <RecentCard
        to="/tasks"
        kind="To confirm"
        title={`${toConfirm} deadline${toConfirm === 1 ? '' : 's'} found`}
        body="Kubo spotted dates in your files. Check that they are right."
        footer="Assignments"
        meta="needs you"
      />
    )
  }
  return (
    <RecentCard
      to="/tasks"
      kind="Assignments"
      title="Nothing due yet"
      body="Deadlines Kubo finds in your files show up here."
      footer="Assignments"
    />
  )
}

function FilesCard({ plan }: { plan: Doc[] | null }) {
  if (plan === null) return <CardSkeleton />
  const n = plan.length
  if (n === 0) {
    return (
      <RecentCard
        to="/organize"
        kind="Files"
        title="All sorted"
        body="New files in your watched folders show up here, ready to sort."
        footer="Organize"
      />
    )
  }
  return (
    <RecentCard
      to="/organize"
      kind="Files"
      title={`${n} new file${n === 1 ? '' : 's'} to sort`}
      body={
        <>
          {plan.slice(0, n > 3 ? 2 : 3).map((d) => (
            <p key={d.id} className="truncate">{d.filename}</p>
          ))}
          {n > 3 && <p>and {n - 2} more</p>}
        </>
      }
      footer="Review the plan"
      meta="Organize"
    />
  )
}

function ChatCard({ chat }: { chat: ChatMessage[] | null }) {
  if (chat === null) return <CardSkeleton />
  const latest = [...chat].reverse()
  const reply = latest.find((m) => m.role === 'kubo')
  const ask = latest.find((m) => m.role === 'user')
  if (!reply) {
    return (
      <RecentCard
        to="/chat"
        kind="Chat"
        title="Say hi to Kubo"
        body={'Try "what\'s due this week?", "open my OS notes" or "play lofi on Spotify".'}
        footer="Start a chat"
      />
    )
  }
  return (
    <RecentCard
      to="/chat"
      kind="Chat"
      title={ask?.text ?? 'Last chat'}
      body={reply.text}
      footer="Continue the chat"
      meta={timeAgo(reply.created_at)}
    />
  )
}
