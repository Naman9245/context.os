import { useEffect, useState } from 'react'
import { Badge, Button, Card, Notice, inputClass } from './ui'
import { api } from '../lib/api'
import { holdHint, keyName } from '../lib/orb'

// The talk settings (F2.2), kept on the server so the desktop app watches the
// same key: backend talk/prefs.py.
export type TalkPrefs = {
  key: string
  hold_ms: number
  live_hold_ms: number
  mode: 'hold' | 'tap'
  barge_in: boolean
  speak: 'all' | 'short'
  chime: boolean
  quick_key: string
}

type TalkStatus = {
  prefs: TalkPrefs
  keys: string[]
  status: {
    phase: string
    shell: boolean
    orb: boolean
    shell_info: {
      version?: string
      autostart?: boolean
      platform?: string
      key_taken?: boolean
      quick_taken?: boolean
    } | null
    mic_enabled: boolean
    paused: boolean
  }
  mic_access: { ok: boolean | null; problem: string | null; fix: string | null }
  ears: { id: string | null; name: string | null; ready: boolean; problem: string | null }
}

const HOLDS = [0, 500, 1000, 1500, 2000, 3000]

const seconds = (ms: number) => (ms === 0 ? 'At once' : `${ms / 1000} s`)

/** Talk from anywhere: the key, how long to hold it, and how Kubo answers. */
export default function TalkSettings() {
  const [data, setData] = useState<TalkStatus | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [quickKey, setQuickKey] = useState('')

  const load = () =>
    api.get<TalkStatus>('/talk').then(
      (d) => {
        setData(d)
        setQuickKey(d.prefs.quick_key)
      },
      (e) => setError(String(e)),
    )

  useEffect(() => {
    void load()
  }, [])

  if (!data) {
    return (
      <section>
        <h2 className="font-semibold">Talk from anywhere</h2>
        {error ? <Notice tone="bad">{error}</Notice> : <p className="mt-2 text-sm text-stone-500">Loading...</p>}
      </section>
    )
  }

  const prefs = data.prefs
  const save = async (patch: Partial<TalkPrefs>) => {
    setError(null)
    try {
      const saved = await api.put<TalkPrefs>('/talk/prefs', { ...prefs, ...patch })
      setData({ ...data, prefs: saved })
      setQuickKey(saved.quick_key)
    } catch (e) {
      setError(String(e))
    }
  }
  const tellShell = async (body: { autostart?: boolean; reset_orb?: boolean }) => {
    setError(null)
    try {
      await api.post('/talk/shell', body)
      window.setTimeout(() => void load(), 500) // the app says back what it did
    } catch (e) {
      setError(String(e))
    }
  }

  const shell = data.status.shell
  const space = prefs.key === 'Space'
  const holds = HOLDS.filter((ms) => !space || ms >= 500)

  return (
    <section id="talk" className="scroll-mt-20 space-y-4">
      <div>
        <h2 className="font-semibold">Talk from anywhere</h2>
        <p className="text-sm text-stone-500">
          In any app, hold a key, talk, and let go. Kubo answers aloud from the corner of the screen.
        </p>
      </div>
      {error && <Notice tone="bad">{error}</Notice>}

      <Card>
        <dl className="grid grid-cols-1 gap-x-6 gap-y-2 text-sm sm:grid-cols-[auto_1fr]">
          <dt className="text-stone-500">Desktop app</dt>
          <dd>
            {shell ? (
              <Badge tone="good">Running{data.status.paused ? ', paused' : ''}</Badge>
            ) : (
              <span className="text-stone-500">
                Not running. Start Kubo from the Start menu (or <code>npm run tauri dev</code> in desktop/).
              </span>
            )}
          </dd>
          <dt className="text-stone-500">Microphone</dt>
          <dd>
            {data.mic_access.ok === false ? (
              <span className="text-red-600">
                {data.mic_access.problem} {data.mic_access.fix}
              </span>
            ) : !data.status.mic_enabled ? (
              <span className="text-amber-700 dark:text-amber-300">Turned off from Kubo's icon in the tray.</span>
            ) : (
              <span>Windows lets Kubo use it. It's on only while you hold the key or Kubo answers.</span>
            )}
          </dd>
          <dt className="text-stone-500">Ears</dt>
          <dd>
            {data.ears.ready ? (
              <span>{data.ears.name}</span>
            ) : (
              <span className="text-amber-700 dark:text-amber-300">{data.ears.problem}</span>
            )}
          </dd>
        </dl>
      </Card>

      <Card>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <label className="flex flex-col gap-1.5 text-sm">
            <span className="font-medium">Talk key</span>
            <select
              className={inputClass}
              value={prefs.key}
              onChange={(e) => {
                const key = e.target.value
                // Space needs a hold, or every space typed would call Kubo.
                void save({ key, hold_ms: key === 'Space' ? Math.max(prefs.hold_ms, 2000) : prefs.hold_ms })
              }}
            >
              {data.keys.map((k) => (
                <option key={k} value={k}>
                  {keyName(k)}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1.5 text-sm">
            <span className="font-medium">Hold it for</span>
            <select
              className={inputClass}
              value={prefs.hold_ms}
              onChange={(e) => void save({ hold_ms: Number(e.target.value) })}
            >
              {holds.map((ms) => (
                <option key={ms} value={ms}>
                  {seconds(ms)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <p className="mt-2 text-sm text-stone-500">
          {holdHint(prefs.key, prefs.hold_ms)}.{' '}
          {space &&
            'A shorter press still types a space, when you let go. Space with another key or a click works as usual, so shortcuts and fast typing are not affected. In a full-screen game or video, Space is left to it.'}
        </p>
        {shell && data.status.shell_info?.key_taken && (
          <div className="mt-2">
            <Notice>
              Another app has {keyName(prefs.key)} as its own shortcut, so holding it may not reach Kubo. Choose another
              key.
            </Notice>
          </div>
        )}

        <fieldset className="mt-4 text-sm">
          <legend className="font-medium">When you talk</legend>
          <label className="mt-2 flex items-start gap-2">
            <input type="radio" name="talk-mode" checked={prefs.mode === 'hold'} onChange={() => void save({ mode: 'hold' })} />
            <span>Talk while holding the key, let go to send</span>
          </label>
          <label className="mt-1 flex items-start gap-2">
            <input type="radio" name="talk-mode" checked={prefs.mode === 'tap'} onChange={() => void save({ mode: 'tap' })} />
            <span>Press once, and Kubo stops listening when you stop talking</span>
          </label>
        </fieldset>

        <fieldset className="mt-4 space-y-1 text-sm">
          <legend className="font-medium">When Kubo answers</legend>
          <label className="mt-2 flex items-start gap-2">
            <input
              type="radio"
              name="talk-speak"
              checked={prefs.speak === 'all'}
              onChange={() => void save({ speak: 'all' })}
            />
            <span>Say every answer in full, cards too</span>
          </label>
          <label className="flex items-start gap-2">
            <input
              type="radio"
              name="talk-speak"
              checked={prefs.speak === 'short'}
              onChange={() => void save({ speak: 'short' })}
            />
            <span>Say the answer; leave the cards on screen</span>
          </label>
          <label className="flex items-start gap-2 pt-2">
            <input type="checkbox" checked={prefs.barge_in} onChange={(e) => void save({ barge_in: e.target.checked })} />
            <span>
              Talk over Kubo to interrupt it (the mic stays on while Kubo answers; the orb shows it). Holding the key
              always works.
            </span>
          </label>
          <label className="flex items-start gap-2">
            <input type="checkbox" checked={prefs.chime} onChange={(e) => void save({ chime: e.target.checked })} />
            <span>A soft sound when Kubo starts listening</span>
          </label>
        </fieldset>

        <form
          className="mt-4 flex flex-wrap items-end gap-2 text-sm"
          onSubmit={(e) => {
            e.preventDefault()
            void save({ quick_key: quickKey })
          }}
        >
          <label className="flex flex-col gap-1.5">
            <span className="font-medium">Quick type key</span>
            <input
              className={`${inputClass} w-44 font-mono`}
              value={quickKey}
              onChange={(e) => setQuickKey(e.target.value)}
              placeholder="Ctrl+Alt+K"
              aria-describedby="quick-key-help"
            />
          </label>
          <Button type="submit" disabled={quickKey === prefs.quick_key}>
            Save
          </Button>
          <p id="quick-key-help" className="w-full text-stone-500">
            Opens a box to type to Kubo when you can't talk. Leave it empty for none.
          </p>
          {shell && prefs.quick_key && data.status.shell_info?.quick_taken && (
            <div className="w-full">
              <Notice>Another app already uses {prefs.quick_key}. Choose another.</Notice>
            </div>
          )}
        </form>

        {shell && (
          <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-stone-200 pt-4 text-sm dark:border-stone-800">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={!!data.status.shell_info?.autostart}
                onChange={(e) => void tellShell({ autostart: e.target.checked })}
              />
              <span>Start Kubo when Windows starts</span>
            </label>
            <Button variant="ghost" onClick={() => void tellShell({ reset_orb: true })}>
              Put the orb back in its corner
            </Button>
          </div>
        )}
      </Card>

      <Notice tone="info">
        Windows doesn't let Kubo hear the talk key while an app run as administrator is in front (Task Manager, some
        installers). Click another window first, then hold the key.
      </Notice>
    </section>
  )
}
