import { useEffect, useState } from 'react'
import { Badge, Button, Card, Notice } from '../ui'
import { useVoiceSettings } from '../../lib/useVoiceSettings'
import { speakWith, stopSpeaking } from '../../lib/voice'
import { WHERE, voiceApi, type LabState, type VoiceInfo } from '../../lib/voiceApi'

type Kind = 'english' | 'hinglish'

/** F1.1: every voice that can speak says the same lines; you rate each from 1 to 5. */
export default function CompareVoices({
  voices,
  lab,
  onRated,
}: {
  voices: VoiceInfo[]
  lab: LabState
  onRated: () => void
}) {
  const [local] = useVoiceSettings()
  const [playing, setPlaying] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const ready = voices.filter((v) => v.ready)
  const waiting = voices.filter((v) => !v.ready && v.where === 'laptop').length

  useEffect(() => () => stopSpeaking(), [])

  const play = async (v: VoiceInfo, line: number) => {
    const key = `${v.id}:${line}`
    if (playing === key) {
      stopSpeaking()
      setPlaying(null)
      return
    }
    setError(null)
    setPlaying(key)
    const done = () => setPlaying((p) => (p === key ? null : p))
    try {
      await speakWith(v.id, lab.lines[line].text, local, { onEnd: done })
    } catch (e) {
      setError(`${v.name}: ${String(e)}`)
      done()
    }
  }

  const rate = async (voiceId: string, kind: Kind, rating: number) => {
    try {
      await voiceApi.rate(voiceId, kind, rating)
      onRated()
    } catch (e) {
      setError(String(e))
    }
  }

  const rating = (voiceId: string, kind: Kind) =>
    lab.ratings.find((r) => r.voice_id === voiceId && r.kind === kind)?.rating ?? 0

  return (
    <div className="space-y-4">
      <Card>
        <ol className="space-y-1.5 text-sm">
          {lab.lines.map((l, i) => (
            <li key={l.text} className="flex gap-2">
              <span className="w-5 shrink-0 font-mono text-stone-500">{i + 1}</span>
              <span className="min-w-0">
                {l.text} <Badge>{l.kind === 'hinglish' ? 'Hinglish' : 'English'}</Badge>
              </span>
            </li>
          ))}
        </ol>
      </Card>
      {error && <Notice tone="bad">{error}</Notice>}
      {waiting > 0 && (
        <p className="text-sm text-stone-500">
          {waiting} more {waiting === 1 ? 'voice runs' : 'voices run'} on this laptop once downloaded (step 1). Online
          voices need their API key in <code>backend/.env</code>.
        </p>
      )}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {ready.map((v) => (
          <Card key={v.id}>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold">{v.name}</span>
              <Badge tone={v.where === 'online' ? 'warn' : 'neutral'}>{WHERE[v.where]}</Badge>
            </div>
            <p className="mt-1 text-sm text-stone-500">{v.about}</p>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {lab.lines.map((_, i) => {
                const on = playing === `${v.id}:${i}`
                return (
                  <Button
                    key={i}
                    variant={on ? 'primary' : 'secondary'}
                    onClick={() => void play(v, i)}
                    aria-label={on ? `Stop ${v.name}` : `${v.name} says line ${i + 1}`}
                  >
                    {on ? 'Stop' : `Line ${i + 1}`}
                  </Button>
                )
              })}
            </div>
            <div className="mt-4 space-y-2">
              <Stars label="English" value={rating(v.id, 'english')} onRate={(n) => void rate(v.id, 'english', n)} />
              <Stars label="Hinglish" value={rating(v.id, 'hinglish')} onRate={(n) => void rate(v.id, 'hinglish', n)} />
            </div>
          </Card>
        ))}
      </div>
    </div>
  )
}

function Stars({ label, value, onRate }: { label: string; value: number; onRate: (n: number) => void }) {
  return (
    <div className="flex items-center gap-3" role="group" aria-label={`${label}: how natural, 1 to 5`}>
      <span className="w-16 text-sm text-stone-500">{label}</span>
      <div className="flex gap-1">
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            aria-pressed={value === n}
            aria-label={`${label} ${n} of 5`}
            onClick={() => onRate(n)}
            className={`h-8 w-8 rounded-full text-sm font-semibold transition ${
              n <= value
                ? 'bg-stone-900 text-stone-50 dark:bg-glow dark:text-stone-950'
                : 'border border-stone-300 text-stone-500 hover:border-stone-500 dark:border-stone-700'
            }`}
          >
            {n}
          </button>
        ))}
      </div>
    </div>
  )
}
