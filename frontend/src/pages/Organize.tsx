import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import ErrorBoundary from '../components/ErrorBoundary'
import FolderPicker from '../components/organize/FolderPicker'
import Learned from '../components/organize/Learned'
import LeftFiles from '../components/organize/LeftFiles'
import PlanFolder from '../components/organize/PlanFolder'
import PlanRow from '../components/organize/PlanRow'
import Page from '../components/Page'
import { Button, Card, Notice } from '../components/ui'
import {
  api,
  subjectsChanged,
  type Batch,
  type Doc,
  type Folders,
  type Health,
  type MoveResult,
  type ScanStatus,
  type Subject,
} from '../lib/api'
import { count, timeAgo } from '../lib/labels'
import { isSure, planFolders } from '../lib/plan'

// A plan longer than this starts with its folders closed.
const SHORT_PLAN = 30

type Message = { text: string; batch?: string; tone?: 'bad' }

const fetchPlan = () =>
  Promise.all([
    api.get<Doc[]>('/organize/plan'),
    api.get<Doc[]>('/organize/plan?status=skipped'),
    api.get<Batch[]>('/organize/batches'),
    api.get<Subject[]>('/subjects'),
  ])

export default function Organize() {
  const [status, setStatus] = useState<ScanStatus | null>(null)
  const [plan, setPlan] = useState<Doc[]>([])
  const [left, setLeft] = useState<Doc[]>([])
  const [batches, setBatches] = useState<Batch[]>([])
  const [subjects, setSubjects] = useState<Subject[]>([])
  const [health, setHealth] = useState<Health | null>(null)
  const [folders, setFolders] = useState<Folders | null>(null)
  // Open until the student has chosen folders once, or said "Done".
  const [picking, setPicking] = useState<boolean | null>(null)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [editing, setEditing] = useState<number | null>(null)
  // The folders of the plan opened or closed by hand; the others follow SHORT_PLAN.
  const [opened, setOpened] = useState<Record<string, boolean>>({})
  const [message, setMessage] = useState<Message | null>(null)
  const [busy, setBusy] = useState(false)

  const show = useCallback(([p, l, b, s]: [Doc[], Doc[], Batch[], Subject[]]) => {
    setPlan(p)
    setLeft(l)
    setBatches(b)
    setSubjects(s)
    setSelected((prev) => new Set([...prev].filter((id) => p.some((d) => d.id === id))))
  }, [])
  const reload = useCallback(() => fetchPlan().then(show).then(subjectsChanged), [show])

  useEffect(() => {
    fetchPlan().then(show)
    api.get<Health>('/health').then(setHealth)
    api.get<Folders>('/folders').then(setFolders)
  }, [show])

  // Asks fast while a scan runs, slowly otherwise: the folder watcher, new folders and an
  // edit can start one too. Bumping `follow` asks at once.
  const [follow, setFollow] = useState(0)
  const lastScan = useRef<string | null | undefined>(undefined)
  useEffect(() => {
    let alive = true
    let timer: number
    const tick = async () => {
      let wait = 5000
      try {
        const s = await api.get<ScanStatus>('/organize/status')
        if (!alive) return
        setStatus(s)
        if (s.running) {
          wait = 800
          lastScan.current ??= null
        } else {
          const ended = lastScan.current !== undefined && lastScan.current !== s.finished_at
          lastScan.current = s.finished_at
          if (ended) void reload()
        }
      } catch {
        // the server is away for a moment: ask again
      }
      if (alive) timer = window.setTimeout(tick, wait)
    }
    void tick()
    return () => {
      alive = false
      window.clearTimeout(timer)
    }
  }, [reload, follow])

  const scan = async () => {
    setMessage(null)
    setStatus(await api.post<ScanStatus>('/organize/scan'))
    setFollow((n) => n + 1)
  }

  const move = async (ids: number[]) => {
    setBusy(true)
    try {
      const r = await api.post<MoveResult>('/organize/apply', { document_ids: ids })
      const failed = Object.keys(r.failed).length
      setMessage({
        text:
          `Moved ${count(r.moved.length, 'file')} into your library.` +
          (failed ? ` ${failed} could not be moved.` : ''),
        batch: r.moved.length ? r.batch_id : undefined,
        tone: failed ? 'bad' : undefined,
      })
      setSelected(new Set())
      await reload()
    } finally {
      setBusy(false)
    }
  }

  const undo = async (batchId: string) => {
    setBusy(true)
    try {
      const r = await api.post<MoveResult>(`/organize/undo/${batchId}`)
      setMessage({ text: `Put ${count(r.moved.length, 'file')} back.` })
      await reload()
    } finally {
      setBusy(false)
    }
  }

  const skip = async (ids: number[]) => {
    await api.post('/organize/skip', { document_ids: ids })
    setSelected(new Set())
    await reload()
  }

  const bringBack = async (doc: Doc) => {
    await api.post('/organize/unskip', { document_ids: [doc.id] })
    await reload()
  }

  const select = (ids: number[], on: boolean) =>
    setSelected((prev) => {
      const next = new Set(prev)
      for (const id of ids) {
        if (on) next.add(id)
        else next.delete(id)
      }
      return next
    })

  const groups = useMemo(() => planFolders(plan), [plan])
  const sure = useMemo(() => plan.filter(isSure).map((d) => d.id), [plan])
  const isOpen = (key: string) => opened[key] ?? plan.length <= SHORT_PLAN
  const allOpen = groups.every((g) => isOpen(g.key))
  const running = status?.running ?? false
  const unreadable = plan.filter((d) => d.extraction === 'ocr_unavailable').length
  const choosing = folders !== null && (picking ?? !folders.chosen)

  return (
    <Page
      title="Organize"
      subtitle="Kubo proposes a folder for every new file. Nothing moves until you approve it."
    >
      <div className="space-y-5">
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="primary" onClick={scan} disabled={running}>
            {running ? 'Scanning…' : 'Scan now'}
          </Button>
          <Button onClick={() => setPicking(!choosing)} aria-expanded={choosing} disabled={!folders}>
            Choose folders
          </Button>
          {folders && health && <Looking folders={folders} health={health} />}
        </div>

        {choosing && (
          <ErrorBoundary area="part" label="Organize: choose folders">
            <FolderPicker
              folders={folders}
              onSaved={(f) => {
                setFolders(f)
                setPicking(true) // stay open: there may be more to add
                setFollow((n) => n + 1)
                void reload()
              }}
              onDone={() => setPicking(false)}
            />
          </ErrorBoundary>
        )}

        {running && status && <ScanProgress status={status} />}
        {!running && status?.report && status.finished_at && <ScanSummary status={status} />}
        {status?.error && <Notice tone="bad">The last scan failed: {status.error}</Notice>}

        {message && (
          <Notice tone={message.tone === 'bad' ? 'bad' : 'info'}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>{message.text}</span>
              {message.batch && (
                <Button variant="ghost" onClick={() => undo(message.batch!)} disabled={busy}>
                  Undo
                </Button>
              )}
            </div>
          </Notice>
        )}

        {health && !health.ocr_available && unreadable > 0 && (
          <Notice>
            {unreadable} scanned PDF{unreadable === 1 ? '' : 's'} could not be read, so{' '}
            {unreadable === 1 ? 'it was' : 'they were'} sorted by file name only. Install OCR and
            scan again: <code className="font-mono break-all">{health.ocr_install}</code>
          </Notice>
        )}

        {plan.length === 0 && !running && (
          <Card className="py-10 text-center">
            <p className="font-medium">Nothing waiting to be organised.</p>
            <p className="mt-1 text-sm text-stone-500">
              New files in the folders Kubo looks in show up here by themselves.
            </p>
          </Card>
        )}

        {plan.length > 0 && (
          <section aria-label="The plan" className="space-y-3">
            {/* Stays in sight (under the phone's top bar) while the plan scrolls. */}
            <div className="sticky top-14 z-20 rounded-2xl border border-stone-300/70 bg-stone-50 px-4 py-3 shadow-sm md:top-2 dark:border-stone-800 dark:bg-stone-900">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
                <label className="flex items-center gap-2 text-sm font-medium">
                  <input
                    type="checkbox"
                    checked={selected.size === plan.length}
                    onChange={(e) => setSelected(new Set(e.target.checked ? plan.map((d) => d.id) : []))}
                  />
                  {count(plan.length, 'file')} for {count(groups.length, 'folder')}
                </label>
                {sure.length > 0 && sure.length < plan.length && (
                  <Button variant="ghost" onClick={() => setSelected(new Set(sure))}>
                    Tick the {sure.length} sure {sure.length === 1 ? 'one' : 'ones'}
                  </Button>
                )}
                <div className="flex flex-wrap gap-2 sm:ml-auto">
                  <Button
                    variant="ghost"
                    disabled={selected.size === 0 || busy}
                    onClick={() => skip([...selected])}
                  >
                    Leave where they are
                  </Button>
                  <Button
                    variant="primary"
                    disabled={selected.size === 0 || busy}
                    onClick={() => move([...selected])}
                  >
                    Move {selected.size || ''} to library
                  </Button>
                </div>
              </div>
            </div>

            {groups.map((folder, i) => (
              <div key={folder.key} className="space-y-3">
                {folder.semester !== groups[i - 1]?.semester && (
                  <div className={`flex items-end justify-between ${i > 0 ? 'pt-4' : 'pt-1'}`}>
                    <h2 className="font-display text-xl font-extrabold tracking-tight">{folder.semester}</h2>
                    {i === 0 && groups.length > 1 && (
                      <Button
                        variant="ghost"
                        onClick={() => setOpened(Object.fromEntries(groups.map((g) => [g.key, !allOpen])))}
                      >
                        {allOpen ? 'Close all folders' : 'Open all folders'}
                      </Button>
                    )}
                  </div>
                )}
                <PlanFolder
                  folder={folder}
                  open={isOpen(folder.key)}
                  onOpen={() => setOpened({ ...opened, [folder.key]: !isOpen(folder.key) })}
                  selected={selected}
                  onSelect={select}
                >
                  {folder.docs.map((doc) => (
                    <PlanRow
                      key={doc.id}
                      doc={doc}
                      selected={selected.has(doc.id)}
                      onToggle={() => select([doc.id], !selected.has(doc.id))}
                      editing={editing === doc.id}
                      onEdit={() => setEditing(editing === doc.id ? null : doc.id)}
                      subjects={subjects}
                      onSaved={(d) => {
                        setEditing(null)
                        setMessage({
                          text: d.also
                            ? `Saved. Kubo learned from it and sorted ${count(d.also, 'similar file')} again.`
                            : `Saved: ${d.destination}`,
                        })
                        void reload()
                      }}
                    />
                  ))}
                </PlanFolder>
              </div>
            ))}
          </section>
        )}

        <ErrorBoundary area="part" label="Organize: files left where they are">
          <LeftFiles docs={left} onBack={bringBack} />
        </ErrorBoundary>

        <ErrorBoundary area="part" label="Organize: what Kubo has learned">
          <Learned scanned={status?.finished_at ?? null} />
        </ErrorBoundary>

        {batches.length > 0 && (
          <section>
            <h2 className="mb-2 text-sm font-semibold text-stone-500">Recent moves</h2>
            <Card pad={false}>
              <ul className="divide-y divide-stone-200 text-sm dark:divide-stone-800">
                {batches.map((b) => (
                  <li key={b.batch_id} className="flex items-center gap-3 px-4 py-2">
                    <span>{count(b.count, 'file')}</span>
                    <span className="text-stone-500">{timeAgo(b.moved_at)}</span>
                    <span className="ml-auto">
                      {b.undone ? (
                        <span className="text-xs text-stone-500">undone</span>
                      ) : (
                        <Button variant="ghost" onClick={() => undo(b.batch_id)} disabled={busy}>
                          Undo
                        </Button>
                      )}
                    </span>
                  </li>
                ))}
              </ul>
            </Card>
          </section>
        )}
      </div>
    </Page>
  )
}

/** "Watching Downloads, sem 4 and 6 more · AI: gemini-3.5-flash-lite" */
function Looking({ folders, health }: { folders: Folders; health: Health }) {
  const names = folders.folders.map((f) => f.name)
  const more = names.length - 3
  return (
    <span className="min-w-0 text-xs text-stone-500" title={folders.folders.map((f) => f.path).join('\n')}>
      {names.length === 0 ? (
        'No folders to look in'
      ) : (
        <>
          {health.watching ? 'Watching' : 'Looking in'}{' '}
          <span className="break-words">{names.slice(0, more > 1 ? 3 : 4).join(', ')}</span>
          {more > 1 && ` and ${more} more`}
        </>
      )}
      {' · '}
      {health.llm_provider === 'none'
        ? "Kubo's own sorter (no AI)"
        : `Kubo's own sorter first, then ${health.llm_model ?? health.llm_provider}`}
    </span>
  )
}

function ScanProgress({ status }: { status: ScanStatus }) {
  const pct = status.total ? Math.round((status.done / status.total) * 100) : 0
  const now = `${Math.min(status.done + 1, status.total)} of ${status.total}`
  return (
    <Card>
      <div className="flex justify-between text-sm">
        <span className="shrink-0">
          {!status.total
            ? 'Looking for new files…'
            : status.doing === 'ai'
              ? `Asking the AI about unclear files, ${now}`
              : `Reading ${now}`}
        </span>
        <span className="truncate pl-4 font-mono text-xs text-stone-500">{status.current}</span>
      </div>
      <div className="mt-2 h-1.5 overflow-hidden rounded bg-stone-100 dark:bg-stone-800">
        <div className="bg-accent h-full transition-all" style={{ width: `${pct}%` }} />
      </div>
    </Card>
  )
}

function ScanSummary({ status }: { status: ScanStatus }) {
  const r = status.report!
  const parts = [
    count(r.new, 'new file'),
    r.left > 0 && `${r.left} left where ${r.left === 1 ? 'it is' : 'they are'}`,
    r.again > 0 && `${count(r.again, 'file')} sorted again with what Kubo learned`,
    r.courses > 0 && `${count(r.courses, 'course')} read in a syllabus`,
    r.duplicates.length > 0 && `${count(r.duplicates.length, 'duplicate')} skipped`,
    r.deadlines > 0 && `${count(r.deadlines, 'deadline')} found`,
    r.used_llm > 0 && `AI helped with ${r.used_llm}`,
    r.errors.length > 0 && `${r.errors.length} could not be read`,
  ].filter(Boolean)
  return (
    <p className="text-sm text-stone-500">
      Last scan {timeAgo(status.finished_at!)}: {parts.join(' · ')}.
      {r.llm_errors > 0 && ` The AI was unavailable for ${r.llm_errors}, so Kubo's own answer was used.`}
    </p>
  )
}
