import { useEffect, useRef, useState } from 'react'
import { Badge, Button, Card, Notice } from '../ui'
import { megabytes, voiceApi, type ModelInfo } from '../../lib/voiceApi'

const host = (url: string) => {
  try {
    return new URL(url).host
  } catch {
    return url
  }
}

const linkClass = 'underline underline-offset-2 hover:text-stone-900 dark:hover:text-stone-100'

export function Progress({ value, label }: { value: number; label: string }) {
  return (
    <div className="mt-2">
      <div
        className="h-2 overflow-hidden rounded-full bg-stone-200 dark:bg-stone-800"
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={value}
      >
        <div className="h-full rounded-full bg-stone-900 transition-[width] dark:bg-glow" style={{ width: `${value}%` }} />
      </div>
      <p className="mt-1 text-xs text-stone-500">{label}</p>
    </div>
  )
}

/** F1.10: every model, what it is, and Download only after you agree to its name, size, source and licence. */
export default function ModelList({ models, onChange }: { models: ModelInfo[]; onChange: () => void }) {
  const [asking, setAsking] = useState<ModelInfo | null>(null)
  const [error, setError] = useState<string | null>(null)
  const busy = models.some((m) => m.state === 'downloading')

  // While anything downloads, show its progress every second.
  useEffect(() => {
    if (!busy) return
    const timer = window.setInterval(onChange, 1000)
    return () => window.clearInterval(timer)
  }, [busy, onChange])

  const act = async (fn: () => Promise<unknown>) => {
    setError(null)
    try {
      await fn()
    } catch (e) {
      setError(String(e))
    }
    onChange()
  }

  const remove = (m: ModelInfo) => {
    const what = m.state === 'ready' ? `It frees ${megabytes(m.size)}` : 'The part downloaded so far is deleted'
    if (window.confirm(`Remove ${m.title}? ${what}; you can download it again later.`))
      void act(() => voiceApi.remove(m.id))
  }

  const groups: [string, ModelInfo[]][] = [
    ['Ears: turn your voice into text', models.filter((m) => m.kind === 'ears')],
    ['Voices: how Kubo sounds', models.filter((m) => m.kind === 'voice')],
  ]

  return (
    <div className="space-y-4">
      {models.some((m) => !m.installed) && (
        <Notice tone="info">
          Downloaded models run once the voice engines are installed: in <code>backend/</code>, run{' '}
          <code className="break-all">pip install -e ".[voice]"</code>, then restart ContextOS.
        </Notice>
      )}
      {error && <Notice tone="bad">{error}</Notice>}
      {groups.map(([title, list]) => (
        <Card key={title} pad={false}>
          <h3 className="px-5 pt-4 pb-1 text-sm font-semibold">{title}</h3>
          <ul className="divide-y divide-stone-200 dark:divide-stone-800">
            {list.map((m) => (
              <ModelRow
                key={m.id}
                m={m}
                onDownload={() => (m.done > 0 ? void act(() => voiceApi.download(m.id)) : setAsking(m))}
                onPause={() => void act(() => voiceApi.cancel(m.id))}
                onRemove={() => remove(m)}
              />
            ))}
          </ul>
        </Card>
      ))}
      <ConsentDialog
        model={asking}
        onClose={() => setAsking(null)}
        onAgree={(m) => {
          setAsking(null)
          void act(() => voiceApi.download(m.id))
        }}
      />
    </div>
  )
}

function ModelRow({
  m,
  onDownload,
  onPause,
  onRemove,
}: {
  m: ModelInfo
  onDownload: () => void
  onPause: () => void
  onRemove: () => void
}) {
  const pct = m.total ? Math.floor((m.done / m.total) * 100) : 0
  return (
    <li className="grid grid-cols-1 gap-3 px-5 py-4 sm:grid-cols-[1fr_auto] sm:items-start">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium">{m.title}</span>
          <Badge>{megabytes(m.size)}</Badge>
          {m.state === 'ready' && <Badge tone="good">Downloaded</Badge>}
          {m.state === 'failed' && <Badge tone="bad">Stopped</Badge>}
          {(m.state === 'paused' || m.state === 'cancelled') && <Badge tone="warn">Paused at {pct}%</Badge>}
        </div>
        <p className="mt-1 text-sm text-stone-500">{m.note}</p>
        <p className="mt-1 text-xs text-stone-500">
          <a className={linkClass} href={m.licence_url} target="_blank" rel="noreferrer">
            {m.licence}
          </a>
          {' · from '}
          <a className={linkClass} href={m.source} target="_blank" rel="noreferrer">
            {host(m.source)}
          </a>
        </p>
        {m.state === 'downloading' && (
          <Progress value={pct} label={`${megabytes(m.done)} of ${megabytes(m.total)} downloaded`} />
        )}
        {m.error && m.state !== 'downloading' && (
          <p className="mt-1 text-sm text-red-600 dark:text-red-300">{m.error}</p>
        )}
      </div>
      <div className="flex flex-wrap gap-2 sm:justify-end">
        {m.state === 'downloading' ? (
          <Button onClick={onPause}>Pause</Button>
        ) : m.state === 'ready' ? (
          <Button variant="danger" onClick={onRemove}>
            Remove
          </Button>
        ) : (
          <>
            <Button onClick={onDownload}>{m.done > 0 ? 'Carry on' : 'Download...'}</Button>
            {m.done > 0 && (
              <Button variant="danger" onClick={onRemove}>
                Remove
              </Button>
            )}
          </>
        )}
      </div>
    </li>
  )
}

function ConsentDialog({
  model,
  onClose,
  onAgree,
}: {
  model: ModelInfo | null
  onClose: () => void
  onAgree: (m: ModelInfo) => void
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    if (model && !dialog.open) dialog.showModal()
    if (!model && dialog.open) dialog.close()
  }, [model])

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      aria-labelledby="consent-title"
      className="m-auto w-[min(34rem,calc(100vw-2rem))] rounded-2xl border border-stone-300 bg-stone-50 p-0 text-stone-900 backdrop:bg-stone-950/60 dark:border-stone-700 dark:bg-stone-900 dark:text-stone-100"
    >
      {model && (
        <div className="p-6">
          <h2 id="consent-title" className="font-display text-xl font-bold">
            Download {model.title}?
          </h2>
          <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
            <dt className="text-stone-500">Size</dt>
            <dd>{megabytes(model.size)}</dd>
            <dt className="text-stone-500">From</dt>
            <dd className="min-w-0 break-all">
              <a className={linkClass} href={model.source} target="_blank" rel="noreferrer">
                {model.source}
              </a>
            </dd>
            <dt className="text-stone-500">Licence</dt>
            <dd>
              <a className={linkClass} href={model.licence_url} target="_blank" rel="noreferrer">
                {model.licence}
              </a>
            </dd>
            <dt className="text-stone-500">Runs with</dt>
            <dd>{model.package}</dd>
          </dl>
          <p className="mt-4 text-sm text-stone-500">{model.note}</p>
          <p className="mt-2 text-sm text-stone-500">
            It is saved in ContextOS's data folder and stays on this laptop. Every file is checked against its known
            fingerprint before Kubo uses it, and a dropped download carries on where it stopped. Remove it here any
            time.
          </p>
          <div className="mt-6 flex flex-wrap justify-end gap-2">
            <Button onClick={onClose}>Not now</Button>
            <Button variant="primary" onClick={() => onAgree(model)}>
              Download {megabytes(model.size)}
            </Button>
          </div>
        </div>
      )}
    </dialog>
  )
}
