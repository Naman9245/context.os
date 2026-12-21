import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import Page from '../components/Page'
import { Badge, Button, Card, Notice } from '../components/ui'
import { api, type Diagnostics as Info } from '../lib/api'

const utc = (iso: string) => (iso.endsWith('Z') || /[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`)
const when = (iso: string | null) =>
  iso
    ? new Date(utc(iso)).toLocaleString(undefined, {
        day: 'numeric',
        month: 'short',
        hour: 'numeric',
        minute: '2-digit',
      })
    : '-'
const ms = (v: number | null) => (v === null ? '-' : `${Math.round(v).toLocaleString()} ms`)
const size = (bytes: number | null) =>
  bytes === null ? '-' : bytes >= 1e6 ? `${(bytes / 1e6).toFixed(1)} MB` : `${Math.round(bytes / 1e3)} KB`

/** Settings → Diagnostics: is everything healthy, and a report to copy (no file contents, no keys). */
export default function Diagnostics() {
  const [info, setInfo] = useState<Info | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const [check, setCheck] = useState<{ ok: boolean; message: string } | null>(null)
  const [checking, setChecking] = useState(false)

  const load = () =>
    api.get<Info>('/diagnostics').then(
      (d) => {
        setInfo(d)
        setError(null)
      },
      (e) => setError(String(e)),
    )

  useEffect(() => {
    api.get<Info>('/diagnostics').then(setInfo, (e) => setError(String(e)))
  }, [])

  const copy = async () => {
    if (!info) return
    try {
      await navigator.clipboard.writeText(info.report)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      window.prompt('Copy the report:', info.report)
    }
  }

  const checkAi = async () => {
    setChecking(true)
    try {
      setCheck(await api.post<{ ok: boolean; message: string }>('/diagnostics/check-ai', undefined, { timeoutMs: 180_000 }))
      void load()
    } catch (e) {
      setCheck({ ok: false, message: String(e) })
    } finally {
      setChecking(false)
    }
  }

  return (
    <Page title="Diagnostics" subtitle="Is everything healthy? The report has no file contents and no keys.">
      <div className="space-y-6">
        <div className="flex flex-wrap gap-2">
          <Button variant="primary" onClick={copy} disabled={!info}>
            {copied ? 'Copied' : 'Copy report'}
          </Button>
          <Button onClick={() => void load()}>Refresh</Button>
          <Link to="/settings" className="ml-auto self-center text-sm text-stone-500 hover:text-stone-900 dark:hover:text-stone-100">
            Back to Settings
          </Link>
        </div>
        {error && <Notice tone="bad">{error}</Notice>}
        {info && (
          <>
            {!info.database.ok && (
              <Notice tone="bad">
                The database failed SQLite's check ({info.database.detail}). Daily backups are paused so the
                good copies stay; they are in the backups folder next to the log.
              </Notice>
            )}
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Section title="ContextOS">
                <Facts
                  rows={[
                    ['Version', `${info.version}${info.build ? ` · build ${info.build}` : ''}`],
                    ['System', info.system],
                    ['Python', info.python],
                    ['Port', String(info.port)],
                    ['Running since', when(info.started_at)],
                    ['Log file', <span key="log" className="font-mono text-xs break-all">{info.log_file}</span>],
                  ]}
                />
              </Section>

              <Section title="AI">
                <Facts
                  rows={[
                    ['Provider', info.ai.provider === 'none' ? `Off - rules only${info.ai.problem ? `. ${info.ai.problem}` : ''}` : `${info.ai.provider} · ${info.ai.model}`],
                    ['Last answer', info.ai.last_answer ? `${info.ai.last_answer.model}, ${when(info.ai.last_answer.at)}` : '-'],
                  ]}
                />
                {info.ai.models.length > 0 && (
                  <ul className="mt-3 space-y-1.5 text-sm">
                    {info.ai.models.map((m) => (
                      <li key={m.model} className="flex flex-wrap items-center gap-2">
                        <span className="min-w-0 font-mono text-xs break-all">{m.model}</span>
                        <Badge tone={m.state === 'ready' ? 'good' : m.state === 'busy' ? 'warn' : 'bad'}>
                          {m.state}
                          {m.seconds_left ? ` · ${Math.ceil(m.seconds_left / 60)} min` : ''}
                        </Badge>
                        {info.ai.quota[m.model] && (
                          <span className="text-xs text-stone-500">
                            {info.ai.quota[m.model].requests_left.toLocaleString()} requests left today
                          </span>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
                {info.ai.provider !== 'none' && Object.keys(info.ai.quota).length === 0 && (
                  <p className="mt-2 text-xs text-stone-500">The provider doesn't say how much quota is left.</p>
                )}
                {info.ai.provider !== 'none' && (
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <Button onClick={checkAi} disabled={checking}>
                      {checking ? 'Asking...' : 'Check the AI'}
                    </Button>
                    <span className="text-xs text-stone-500">Uses one request of your quota.</span>
                  </div>
                )}
                {check && (
                  <p className={`mt-2 text-sm ${check.ok ? 'text-accent' : 'text-red-600 dark:text-red-300'}`} role="status">
                    {check.message}
                  </p>
                )}
              </Section>

              <Section title="Database">
                <Facts
                  rows={[
                    ['Check', info.database.ok ? <Badge key="ok" tone="good">ok</Badge> : <Badge key="bad" tone="bad">failed</Badge>],
                    ['Size', size(info.database.size_bytes)],
                    ['Backups', `${info.database.backups.length}${info.database.backups[0] ? `, newest ${info.database.backups[0].name}` : ''}`],
                    ['Event log', `${info.events.count.toLocaleString()} entries`],
                  ]}
                />
              </Section>

              <Section title="Speed">
                <Facts
                  rows={[
                    ['Requests timed', info.requests.count.toLocaleString()],
                    ['Typical (p50)', ms(info.requests.p50_ms)],
                    ['Slow end (p95)', ms(info.requests.p95_ms)],
                  ]}
                />
                <p className="mt-3 text-xs font-semibold tracking-wide text-stone-500 uppercase">Slowest today</p>
                {info.requests.slowest_today.length === 0 ? (
                  <p className="mt-1 text-sm text-stone-500">None yet.</p>
                ) : (
                  <ul className="mt-1 space-y-1 text-sm">
                    {info.requests.slowest_today.map((t, i) => (
                      <li key={i} className="flex flex-wrap items-baseline gap-x-2">
                        <span className="w-20 shrink-0 text-right font-mono text-xs">{ms(t.ms)}</span>
                        <span className="min-w-0 font-mono text-xs break-all">
                          {t.method} {t.route}
                        </span>
                        <span className="text-xs text-stone-500">
                          {t.status} · {when(t.at)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </Section>
            </div>

            <Section title={`Errors (${info.errors.length})`}>
              {info.errors.length === 0 ? (
                <p className="text-sm text-stone-500">No errors recorded.</p>
              ) : (
                <ul className="-mx-5 divide-y divide-stone-200 dark:divide-stone-800">
                  {info.errors.map((e) => (
                    <li key={`${e.error_id}-${e.at}`} className="px-5 py-2.5 text-sm">
                      <div className="flex flex-wrap items-center gap-2">
                        <code className="font-mono text-xs font-semibold">{e.error_id}</code>
                        <Badge>{e.source === 'app' ? 'app' : 'server'}</Badge>
                        <span className="text-xs text-stone-500">{when(e.at)}</span>
                      </div>
                      <p className="mt-1 font-mono text-xs break-all">{e.where}</p>
                      <p className="mt-0.5 text-xs break-words text-stone-600 dark:text-stone-300">
                        {e.kind}
                        {e.message ? `: ${e.message}` : ''}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </Section>
          </>
        )}
      </div>
    </Page>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h2 className="mb-2 font-semibold">{title}</h2>
      <Card>{children}</Card>
    </section>
  )
}

function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-1.5 text-sm sm:grid-cols-[auto_1fr]">
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-stone-500">{k}</dt>
          <dd className="min-w-0 break-words">{v}</dd>
        </div>
      ))}
    </dl>
  )
}
