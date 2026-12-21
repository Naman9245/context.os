import { useEffect, useState, type ReactNode } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import {
  ChartIcon,
  ChatIcon,
  ChecklistIcon,
  CloseIcon,
  FolderIcon,
  GearIcon,
  HomeIcon,
  PlusIcon,
  SortIcon,
} from './icons'
import { KuboGlyph } from './Kubo'
import { SubjectDot } from './ui'
import { api, onChatChanged, onSubjectsChanged, type ChatMessage, type Subject } from '../lib/api'
import { useName } from '../lib/useName'

const PAGES = [
  { to: '/dashboard', label: 'Dashboard', icon: HomeIcon },
  { to: '/organize', label: 'Organize', icon: SortIcon },
  { to: '/files', label: 'Files', icon: FolderIcon },
  { to: '/tasks', label: 'Assignments', icon: ChecklistIcon },
  { to: '/progress', label: 'Progress', icon: ChartIcon },
]

const ROW = 'flex items-center gap-3 rounded-lg px-2.5 py-2 text-sm transition'
const IDLE_ROW =
  'text-stone-500 hover:bg-stone-50/70 hover:text-stone-900 dark:hover:bg-stone-800/70 dark:hover:text-stone-100'
const rowClass = ({ isActive }: { isActive: boolean }) =>
  `${ROW} ${
    isActive
      ? 'bg-stone-50 font-semibold text-stone-900 shadow-sm dark:bg-stone-800 dark:text-stone-100 dark:shadow-none'
      : IDLE_ROW
  }`

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="mt-5">
      <p className="px-2.5 pb-1.5 font-mono text-[11px] font-medium tracking-[0.08em] text-stone-400 uppercase">
        {title}
      </p>
      <div className="space-y-0.5">{children}</div>
    </div>
  )
}

/** The Claude-style sidebar: ask, chat, the app's pages, your subjects, your recent asks, you. */
export default function Sidebar({ onClose }: { onClose?: () => void }) {
  const [subjects, setSubjects] = useState<Subject[]>([])
  const [recent, setRecent] = useState<ChatMessage[]>([])
  const [name] = useName()
  const { pathname } = useLocation()

  // Subjects can be added in Settings or found by the organiser: reload on every page.
  useEffect(() => {
    const load = () => api.get<Subject[]>('/subjects').then(setSubjects, () => setSubjects([]))
    void load()
    return onSubjectsChanged(load)
  }, [pathname])

  useEffect(() => {
    const loadRecent = () =>
      api
        .get<ChatMessage[]>('/chat')
        .then((m) => setRecent(m.filter((x) => x.role === 'user').slice(-4).reverse()), () => setRecent([]))
    loadRecent()
    return onChatChanged(loadRecent)
  }, [])

  return (
    <nav
      aria-label="Main"
      // In the phone drawer, following any link closes it (even to the page you are on).
      onClick={(e) => {
        if (onClose && (e.target as HTMLElement).closest('a')) onClose()
      }}
      className="flex h-full flex-col overflow-y-auto border-r border-stone-300/70 bg-sidebar px-3 pt-3.5 pb-3 dark:border-stone-800"
    >
      <div className="flex items-center gap-1 pb-4">
        <Link to="/" className="flex min-w-0 flex-1 items-center gap-2.5 rounded-lg px-2 py-1">
          <KuboGlyph size={26} />
          <span className="font-display text-lg font-extrabold tracking-tight">
            context<span className="text-accent">.os</span>
          </span>
        </Link>
        {onClose && (
          <button
            onClick={onClose}
            aria-label="Close menu"
            className="flex h-9 w-9 items-center justify-center rounded-lg text-stone-500 hover:bg-stone-50/70 dark:hover:bg-stone-800"
          >
            <CloseIcon />
          </button>
        )}
      </div>

      <div className="space-y-0.5">
        <NavLink to="/" end className={rowClass}>
          <PlusIcon /> Ask Kubo
        </NavLink>
        <NavLink to="/chat" className={rowClass}>
          <ChatIcon /> Chat
        </NavLink>
      </div>

      <div className="mt-4 space-y-0.5">
        {PAGES.map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} className={rowClass}>
            <Icon /> {label}
          </NavLink>
        ))}
      </div>

      {subjects.length > 0 && (
        <Section title="Subjects">
          {subjects.slice(0, 8).map((s) => (
            <Link key={s.id} to={`/files?subject=${encodeURIComponent(s.name)}`} className={`${ROW} ${IDLE_ROW}`}>
              <span className="flex h-[18px] w-[18px] shrink-0 items-center justify-center">
                <SubjectDot color={s.color} />
              </span>
              <span className="truncate">{s.name}</span>
            </Link>
          ))}
        </Section>
      )}

      {recent.length > 0 && (
        <Section title="Recent">
          {recent.map((m) => (
            <Link key={m.id} to="/chat" className={`${ROW} ${IDLE_ROW}`} title={m.text}>
              <span className="truncate">{m.text}</span>
            </Link>
          ))}
        </Section>
      )}

      <div className="mt-auto flex items-center gap-1 border-t border-stone-300/70 pt-3 dark:border-stone-800">
        <Link
          to="/settings#you"
          className="flex min-w-0 flex-1 items-center gap-2.5 rounded-lg px-1.5 py-1.5 hover:bg-stone-50/70 dark:hover:bg-stone-800/70"
        >
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-glow text-sm font-bold text-stone-950">
            {name ? name[0].toUpperCase() : '?'}
          </span>
          <span className="min-w-0">
            <span className="block truncate text-sm font-semibold">{name || 'Add your name'}</span>
            <span className="block truncate text-xs text-stone-500">Runs on this laptop</span>
          </span>
        </Link>
        <NavLink
          to="/settings"
          aria-label="Settings"
          title="Settings"
          className={({ isActive }) =>
            `flex h-9 w-9 items-center justify-center rounded-lg ${
              isActive
                ? 'bg-stone-50 text-stone-900 dark:bg-stone-800 dark:text-stone-100'
                : 'text-stone-500 hover:bg-stone-50/70 hover:text-stone-900 dark:hover:bg-stone-800/70 dark:hover:text-stone-100'
            }`
          }
        >
          <GearIcon />
        </NavLink>
      </div>
    </nav>
  )
}
