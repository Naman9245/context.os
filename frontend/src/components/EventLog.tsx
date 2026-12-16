import { useEffect, useState } from 'react'
import { buttonClass } from './buttonStyles'
import { Badge, Button, Card, Notice } from './ui'
import { api, type EventPage, type KuboEvent } from '../lib/api'

const OUTCOME: Record<KuboEvent['outcome'], { label: string; tone: 'good' | 'warn' | 'bad' | 'neutral' }> = {
  ok: { label: 'done', tone: 'good' },
  failed: { label: 'failed', tone: 'bad' },
  unclear: { label: 'not understood', tone: 'warn' },
  stopped: { label: 'stopped', tone: 'neutral' },
  error: { label: 'error', tone: 'bad' },
}

const when = (iso: string) =>
  new Date(iso.endsWith('Z') || iso.includes('+') ? iso : `${iso}Z`).toLocaleString(undefined, {
    day: 'numeric',
    month: 'short',
    hour: 'numeric',
    minute: '2-digit',
  })

/** Settings: the event log - what Kubo was asked and how it went. See it, export it, delete it. */
export default function EventLog() {
  const [page, setPage] = useState<EventPage | null>(null)
  const [items, setItems] = useState<KuboEvent[]>([])
  const [shown, setShown] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.get<EventPage>('/events?limit=20').then(
      (p) => {
        setPage(p)
        setItems(p.items)
      },
      (e) => setError(String(e)),
    )
  }, [])

  const more = async () => {
    const last = items[items.length - 1]
    if (!last) return
    try {
      const p = await api.get<EventPage>(`/events?limit=50&before_id=${last.id}`)
      setItems((now) => [...now, ...p.items])
    } catch (e) {
      setError(String(e))
    }
  }

  const deleteAll = async () => {
    if (!page) return
    const n = page.total.toLocaleString()
    if (!window.confirm(`Delete all ${n} entries of Kubo's event log? This can't be undone. Your chat stays.`)) return
    try {
      await api.del('/events')
      setPage({ ...page, total: 0, oldest: null, items: [] })
      setItems([])
      setShown(false)
    } catch (e) {
      setError(String(e))
    }
  }

  return (
    <section id="event-log" className="scroll-mt-20">
      <h2 className="font-semibold">What Kubo remembers</h2>
      <p className="mb-3 text-sm text-stone-500">
        Kubo keeps a log of what you ask and how it went (how long each step took, and your thumbs
        up or down) so it can learn what you mean. It stays on this laptop and is never sent
        anywhere.
        {page && ` Entries are kept ${page.keep_days} days, at most ${page.max_rows.toLocaleString()}.`}
      </p>
      <Card>
        {error && (
          <div className="mb-3">
            <Notice tone="bad">{error}</Notice>
          </div>
        )}
        {page && !page.enabled && (
          <div className="mb-3">
            <Notice tone="info">
              The event log is off (<code className="font-mono">EVENT_LOG_ENABLED=false</code>).
            </Notice>
          </div>
        )}
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="mr-auto" data-testid="event-count">
            {page === null
              ? 'Loading...'
              : `${page.total.toLocaleString()} ${page.total === 1 ? 'entry' : 'entries'}${
                  page.oldest ? ` since ${when(page.oldest)}` : ''
                }`}
          </span>
          <Button onClick={() => setShown(!shown)} disabled={!page?.total} aria-expanded={shown}>
            {shown ? 'Hide' : 'Show'} entries
          </Button>
          <a
            href="/api/events/export"
            download
            className={`${buttonClass.secondary} ${page?.total ? '' : 'pointer-events-none opacity-50'}`}
            aria-disabled={!page?.total}
          >
            Export (JSON)
          </a>
          <Button variant="danger" onClick={deleteAll} disabled={!page?.total}>
            Delete all
          </Button>
        </div>
        {shown && items.length > 0 && (
          <ul className="-mx-5 mt-4 divide-y divide-stone-200 border-t border-stone-200 dark:divide-stone-800 dark:border-stone-800">
            {items.map((e) => (
              <li key={e.id} className="px-5 py-2.5 text-sm">
                <div className="flex items-start gap-2">
                  <span className="min-w-0 flex-1 break-words">“{e.text}”</span>
                  <Badge tone={OUTCOME[e.outcome]?.tone ?? 'neutral'}>{OUTCOME[e.outcome]?.label ?? e.outcome}</Badge>
                </div>
                <p className="mt-0.5 text-xs break-words text-stone-500">
                  {when(e.at)} · {e.source} · {e.route === 'ai' ? 'AI' : 'rules'}
                  {e.intent ? ` · ${e.intent}` : ''} · {Math.round(e.total_ms).toLocaleString()} ms
                  {e.ai_requests > 0 ? ` · ${e.ai_requests} AI request${e.ai_requests === 1 ? '' : 's'}` : ''}
                  {e.feedback ? ` · you said ${e.feedback === 'up' ? 'good answer' : 'bad answer'}` : ''}
                  {e.error_id ? ` · error ${e.error_id}` : ''}
                </p>
                {e.correction && <p className="text-xs text-stone-500">You meant: “{e.correction}”</p>}
              </li>
            ))}
            {page && items.length < page.total && (
              <li className="px-5 pt-2.5 text-center">
                <Button variant="ghost" onClick={more}>
                  Show older
                </Button>
              </li>
            )}
          </ul>
        )}
      </Card>
    </section>
  )
}
