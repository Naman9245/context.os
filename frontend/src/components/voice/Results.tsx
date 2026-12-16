import { useState, type ReactNode } from 'react'
import { Button, Card, Notice } from '../ui'
import { chooseVoice } from '../../lib/kuboVoice'
import { voiceApi, type LabState, type VoicePrefs, type VoiceStatus } from '../../lib/voiceApi'

const pct = (x: number | null) => (x === null ? '-' : `${Math.round(x * 100)}%`)
const ms = (x: number | null) => (x === null ? '-' : `${Math.round(x).toLocaleString()} ms`)
const score = (x: number | null) => (x === null ? '-' : x.toFixed(1))
const timing = (median: number | null, p90: number | null) =>
  median === null ? '-' : p90 === null ? ms(median) : `${ms(median)} · p90 ${ms(p90)}`

/** The table the defaults are picked from, and the Markdown for docs/ASSISTANT.md. */
export default function Results({
  lab,
  status,
  onUsed,
}: {
  lab: LabState
  status: VoiceStatus
  onUsed: () => void
}) {
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [used, setUsed] = useState<string | null>(null)
  const { ears, voices } = lab.table
  const name = (id: string | null) =>
    id === null
      ? null
      : (status.voices.find((v) => v.id === id)?.name ?? status.ears.find((e) => e.id === id)?.name ?? id)

  const copy = async () => {
    setError(null)
    try {
      const md = await voiceApi.report()
      try {
        await navigator.clipboard.writeText(md)
        setCopied(true)
        window.setTimeout(() => setCopied(false), 2000)
      } catch {
        window.prompt('Copy the results:', md)
      }
    } catch (e) {
      setError(String(e))
    }
  }

  const use = async (patch: Partial<VoicePrefs>, what: string) => {
    setError(null)
    try {
      await chooseVoice({ ...status.prefs, ...patch })
      setUsed(what)
      onUsed()
    } catch (e) {
      setError(String(e))
    }
  }

  const s = lab.suggested
  const picks = [
    ['Ears', s.ears, s.ears_laptop],
    ['Voice', s.voice, s.voice_laptop],
  ] as const
  const vad = lab.vad

  if (!ears.length && !voices.length)
    return (
      <p className="text-sm text-stone-500">
        Nothing yet. Record a few commands, rate the voices and run the bake-off: the table fills in here.
      </p>
    )

  return (
    <div className="space-y-4">
      {error && <Notice tone="bad">{error}</Notice>}
      {(s.ears || s.voice) && (
        <Card tone="shell">
          <h3 className="font-semibold">What the table points to</h3>
          <ul className="mt-2 space-y-1 text-sm">
            {picks.map(([label, best, laptop]) => (
              <li key={label}>
                {label}: <strong>{name(best) ?? 'not enough results yet'}</strong>
                {laptop && laptop !== best && <> · on this laptop only: {name(laptop)}</>}
              </li>
            ))}
          </ul>
          <p className="mt-1 text-xs text-stone-600 dark:text-stone-400">
            The best ears that turn a command into text within a second, and the best-rated voice that starts within
            half a second.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            {(s.ears || s.voice) && (
              <Button
                variant="primary"
                onClick={() =>
                  void use(
                    { ...(s.ears ? { ears: s.ears } : {}), ...(s.voice ? { voice: s.voice } : {}) },
                    'the suggested ears and voice',
                  )
                }
              >
                Use these
              </Button>
            )}
            {(s.ears_laptop || s.voice_laptop) && (
              <Button
                onClick={() =>
                  void use(
                    {
                      ...(s.ears_laptop ? { ears: s.ears_laptop } : {}),
                      ...(s.voice_laptop ? { voice: s.voice_laptop } : {}),
                    },
                    'the laptop-only ears and voice',
                  )
                }
              >
                Use the laptop-only ones
              </Button>
            )}
          </div>
          {used && (
            <p className="mt-2 text-sm text-accent" role="status">
              Kubo now uses {used}.
            </p>
          )}
        </Card>
      )}

      {ears.length > 0 && (
        <Table
          caption="Ears"
          head={['Ears', 'Words right', 'Commands understood', 'Hinglish', 'English', 'Noisy room', 'Last word to text', 'CPU']}
          rows={ears.map((r) => [
            r.name,
            pct(r.words_right),
            `${pct(r.understood)} (${r.understood_count} of ${r.clips})`,
            pct(r.by_language.hinglish),
            pct(r.by_language.english),
            pct(r.noisy),
            timing(r.ms, r.ms_p90),
            r.errors ? `${pct(r.cpu)} · ${r.errors} failed` : pct(r.cpu),
          ])}
        />
      )}
      {voices.length > 0 && (
        <Table
          caption="Voices"
          head={['Voice', 'English', 'Hinglish', 'First sound', 'Make / play', 'CPU']}
          rows={voices.map((r) => [
            r.name,
            score(r.english),
            score(r.hinglish),
            timing(r.first_sound_ms, r.first_sound_p90),
            r.real_time === null ? '-' : `${r.real_time.toFixed(2)}×`,
            r.errors ? `${pct(r.cpu)} · ${r.errors} failed` : pct(r.cpu),
          ])}
        />
      )}

      {vad && (
        <Card>
          <h3 className="font-semibold">Noticing when you stop talking</h3>
          <p className="mt-1 text-sm text-stone-500">
            Best on your {vad.clips} recordings: {vad.best.silence_ms} ms of quiet at threshold {vad.best.threshold}.{' '}
            {vad.best.cut_off} cut you off, {vad.best.kept_listening} kept listening after you stopped
            {vad.best.delay_ms !== null && <>, noticed {Math.round(vad.best.delay_ms)} ms after your last word</>}.
            {vad.scorer === 'energy' && ' (Measured by loudness: install the voice engines for Silero.)'}
          </p>
          {(vad.best.silence_ms !== status.prefs.vad_silence_ms || vad.best.threshold !== status.prefs.vad_threshold) && (
            <Button
              className="mt-3"
              onClick={() =>
                void use(
                  { vad_silence_ms: vad.best.silence_ms, vad_threshold: vad.best.threshold },
                  `${vad.best.silence_ms} ms of quiet to notice you stopped`,
                )
              }
            >
              Use these
            </Button>
          )}
        </Card>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={() => void copy()}>{copied ? 'Copied' : 'Copy as Markdown'}</Button>
        <span className="text-xs text-stone-500">For the results table in docs/ASSISTANT.md.</span>
      </div>
    </div>
  )
}

function Table({ caption, head, rows }: { caption: string; head: string[]; rows: ReactNode[][] }) {
  return (
    <Card pad={false} className="overflow-x-auto">
      <table className="w-full min-w-[40rem] text-left text-sm">
        <caption className="px-5 pt-4 text-left font-semibold">{caption}</caption>
        <thead>
          <tr className="text-xs text-stone-500">
            {head.map((h) => (
              <th key={h} scope="col" className="px-5 py-2 font-medium">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-stone-200 dark:divide-stone-800">
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((cell, j) =>
                j === 0 ? (
                  <th key={j} scope="row" className="px-5 py-2.5 font-medium">
                    {cell}
                  </th>
                ) : (
                  <td key={j} className="px-5 py-2.5 whitespace-nowrap tabular-nums">
                    {cell}
                  </td>
                ),
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}
