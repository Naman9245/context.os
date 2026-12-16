import { useEffect, useState } from 'react'
import { Button, Card, Notice } from '../ui'
import { Progress } from './ModelList'
import { WHERE, briefly, voiceApi, type LabState, type VoiceStatus } from '../../lib/voiceApi'

type Choice = { id: string; name: string; about: string; where: 'browser' | 'laptop' | 'online'; ready: boolean; problem: string | null }

/** Run the ticked ears on every recording and the ticked voices on every line, timing each. */
export default function BakeOff({
  status,
  lab,
  onChange,
}: {
  status: VoiceStatus
  lab: LabState
  onChange: () => void
}) {
  const ears = status.ears.filter((e) => e.engine !== 'chrome')
  const voices = status.voices.filter((v) => v.engine !== 'browser')
  const [pickedEars, setPickedEars] = useState<string[]>([])
  const [pickedVoices, setPickedVoices] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const run = lab.run

  useEffect(() => {
    if (!run.running) return
    const timer = window.setInterval(onChange, 1000)
    return () => window.clearInterval(timer)
  }, [run.running, onChange])

  const toggle = (list: string[], set: (v: string[]) => void, id: string) =>
    set(list.includes(id) ? list.filter((x) => x !== id) : [...list, id])

  const online = [...ears, ...voices].filter(
    (x) => x.where === 'online' && (pickedEars.includes(x.id) || pickedVoices.includes(x.id)),
  )
  const nothing = !pickedEars.length && !pickedVoices.length
  const noClips = pickedEars.length > 0 && lab.clips.length === 0

  const start = async () => {
    setError(null)
    try {
      await voiceApi.run(pickedEars, pickedVoices)
    } catch (e) {
      setError(String(e))
    }
    onChange()
  }

  const stop = async () => {
    try {
      await voiceApi.stopRun()
    } catch (e) {
      setError(String(e))
    }
    onChange()
  }

  const pct = run.total ? Math.floor((run.done / run.total) * 100) : 0

  return (
    <Card>
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <Choices
          title="Ears"
          note="Chrome's ears were measured while you recorded."
          items={ears}
          picked={pickedEars}
          onToggle={(id) => toggle(pickedEars, setPickedEars, id)}
        />
        <Choices
          title="Voices"
          note="Each says the five lines; Kubo times the first sound."
          items={voices}
          picked={pickedVoices}
          onToggle={(id) => toggle(pickedVoices, setPickedVoices, id)}
        />
      </div>
      {online.length > 0 && (
        <p className="mt-4 text-sm text-amber-800 dark:text-amber-300">
          {online.map((x) => x.name).join(', ')}: {pickedEars.some((id) => online.some((x) => x.id === id))
            ? 'your recordings are sent to the service to be heard, once each.'
            : 'the lines are sent to the service to be spoken.'}
        </p>
      )}
      {noClips && <p className="mt-4 text-sm text-stone-500">Record some commands first (step 2) to compare ears.</p>}
      {error && (
        <div className="mt-4">
          <Notice tone="bad">{error}</Notice>
        </div>
      )}
      <div className="mt-5 flex flex-wrap items-center gap-3">
        {run.running ? (
          <Button onClick={() => void stop()}>Stop</Button>
        ) : (
          <Button variant="primary" disabled={nothing || noClips} onClick={() => void start()}>
            Run the bake-off
          </Button>
        )}
        {!run.running && run.finished_at && (
          <span className="text-sm text-stone-500">
            {run.step === 'Stopped' ? 'Stopped' : 'Finished'} {new Date(run.finished_at).toLocaleString()}
          </span>
        )}
      </div>
      {run.running && <Progress value={pct} label={`${run.done} of ${run.total}: ${run.step}`} />}
      {run.error && (
        <div className="mt-4">
          <Notice tone="bad">{run.error}</Notice>
        </div>
      )}
    </Card>
  )
}

function Choices({
  title,
  note,
  items,
  picked,
  onToggle,
}: {
  title: string
  note: string
  items: Choice[]
  picked: string[]
  onToggle: (id: string) => void
}) {
  return (
    <fieldset>
      <legend className="text-sm font-semibold">{title}</legend>
      <p className="mt-0.5 text-xs text-stone-500">{note}</p>
      <ul className="mt-3 space-y-2">
        {items.map((x) => (
          <li key={x.id}>
            <label className={`flex items-start gap-2 text-sm ${x.ready ? '' : 'text-stone-500'}`}>
              <input
                type="checkbox"
                className="mt-1"
                disabled={!x.ready}
                checked={picked.includes(x.id)}
                onChange={() => onToggle(x.id)}
              />
              <span className="min-w-0">
                {x.name} <span className="text-xs text-stone-500">· {WHERE[x.where]}</span>
                {!x.ready && <span className="text-xs"> · {briefly(x.problem)}</span>}
              </span>
            </label>
          </li>
        ))}
      </ul>
    </fieldset>
  )
}
