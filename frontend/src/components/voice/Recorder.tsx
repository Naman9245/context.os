import { useEffect, useRef, useState } from 'react'
import { Badge, Button, Card, Notice, Readout, inputClass } from '../ui'
import { MicIcon, SpeakerIcon, StopIcon } from '../icons'
import { EARS_RATE, canRecord, loudness, openMic, wavFile, type Mic } from '../../lib/audio'
import { useVoiceSettings } from '../../lib/useVoiceSettings'
import { recogniseOnce } from '../../lib/voice'
import { voiceApi, type ClipPatch, type LabState, type VoiceClip } from '../../lib/voiceApi'

// One command per recording; the server refuses anything over 30 seconds.
const MAX_SECONDS = 25
// After you stop, how long Chrome may take to settle its text by itself.
const CHROME_WAIT_MS = 2500

const LANGUAGES: { value: VoiceClip['language']; label: string }[] = [
  { value: 'hinglish', label: 'Hinglish' },
  { value: 'english', label: 'English' },
  { value: 'hindi', label: 'Hindi' },
]

type Session = {
  mic: Mic | null
  pieces: Int16Array[]
  startedAt: number // when the recording's first sample was heard (performance.now)
  chrome: { stop: () => void; abort: () => void } | null
  chromeText: string
  chromeFinalAt: number | null
}

const waitFor = (ok: () => boolean, ms: number) =>
  new Promise<boolean>((resolve) => {
    const start = Date.now()
    const tick = () => (ok() ? resolve(true) : Date.now() - start > ms ? resolve(false) : window.setTimeout(tick, 50))
    tick()
  })

/** F1.1, F1.2: record your commands one by one, with what Chrome heard at the same time. */
export default function Recorder({
  lab,
  names,
  onChange,
}: {
  lab: LabState
  /** ears id -> name, for what each heard under a recording */
  names: Record<string, string>
  onChange: () => void
}) {
  const [voice] = useVoiceSettings()
  const [recording, setRecording] = useState(false)
  const [saving, setSaving] = useState(false)
  const [level, setLevel] = useState(0)
  const [seconds, setSeconds] = useState(0)
  const [chromeText, setChromeText] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [skip, setSkip] = useState(0)
  const session = useRef<Session | null>(null)
  const autoStop = useRef<() => void>(() => {})

  const recorded = new Set(lab.clips.map((c) => c.said.trim().toLowerCase()))
  const todo = lab.commands.filter((c) => !recorded.has(c.said.toLowerCase()))
  const next = todo.length ? todo[skip % todo.length] : null

  // Leaving the page stops the mic and throws the unfinished recording away.
  useEffect(
    () => () => {
      const s = session.current
      session.current = null
      s?.chrome?.abort()
      void s?.mic?.stop()
    },
    [],
  )

  // The seconds so far; it stops by itself before the server's 30-second limit.
  useEffect(() => {
    if (!recording) return
    const started = Date.now()
    const timer = window.setInterval(() => {
      const elapsed = Math.floor((Date.now() - started) / 1000)
      setSeconds(elapsed)
      if (elapsed >= MAX_SECONDS) autoStop.current()
    }, 250)
    return () => window.clearInterval(timer)
  }, [recording])

  const start = async () => {
    setError(null)
    setChromeText('')
    setSeconds(0)
    const s: Session = {
      mic: null,
      pieces: [],
      startedAt: 0,
      chrome: null,
      chromeText: '',
      chromeFinalAt: null,
    }
    try {
      s.mic = await openMic((pcm) => {
        // Each piece is 100 ms: the recording began that long before the first arrived.
        if (!s.startedAt) s.startedAt = performance.now() - (pcm.length / EARS_RATE) * 1000
        s.pieces.push(pcm)
        setLevel(loudness(pcm))
      })
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      return
    }
    s.chrome = recogniseOnce(voice.listenLang, (text, final) => {
      s.chromeText = text
      setChromeText(text)
      if (final && s.chromeFinalAt === null) s.chromeFinalAt = performance.now()
    })
    session.current = s
    autoStop.current = () => void stop()
    setRecording(true)
  }

  const stop = async () => {
    const s = session.current
    if (!s) return
    session.current = null
    setRecording(false)
    setSaving(true)
    setLevel(0)
    await s.mic?.stop()
    try {
      const clip = await voiceApi.addClip(wavFile(s.pieces, EARS_RATE))
      const patch: ClipPatch = {
        said: next?.said ?? '',
        meant: next?.meant ?? '',
        language: next?.language ?? 'hinglish',
      }
      if (s.chrome) {
        // Chrome's time only counts when it settled the text by itself.
        const byItself = await waitFor(() => s.chromeFinalAt !== null, CHROME_WAIT_MS)
        if (!byItself) {
          s.chrome.stop()
          await waitFor(() => s.chromeFinalAt !== null, 800)
        }
        patch.chrome_text = s.chromeText
        if (byItself && s.chromeFinalAt !== null && s.startedAt)
          patch.chrome_final_ms = Math.max(0, s.chromeFinalAt - s.startedAt)
      }
      await voiceApi.editClip(clip.id, patch)
    } catch (e) {
      setError(String(e))
    } finally {
      setSaving(false)
      onChange()
    }
  }

  const deleteAll = async () => {
    if (!window.confirm(`Delete all ${lab.clips.length} recordings, and everything the ears heard in them?`)) return
    try {
      await voiceApi.deleteAll()
    } catch (e) {
      setError(String(e))
    }
    onChange()
  }

  if (!canRecord())
    return <Notice tone="warn">This browser can't record from the microphone. Try Google Chrome.</Notice>

  return (
    <div className="space-y-4">
      <Card tone="screen">
        <Readout className="text-stone-400">
          {lab.clips.length} of about {lab.commands.length} recorded
        </Readout>
        {next ? (
          <>
            <p className="mt-3 text-sm text-stone-400">Say it your own way:</p>
            <p className="mt-1 font-display text-2xl leading-tight font-bold">"{next.said}"</p>
            <p className="mt-1 text-sm text-stone-400">meaning: {next.meant}</p>
          </>
        ) : (
          <p className="mt-3">Every suggestion is recorded. Record more of your own if you like.</p>
        )}
        <div className="mt-5 flex flex-wrap items-center gap-3">
          {recording ? (
            <button
              type="button"
              onClick={() => void stop()}
              className="inline-flex items-center gap-2 rounded-full bg-glow px-5 py-2.5 font-semibold text-stone-950"
            >
              <StopIcon className="h-4 w-4" /> Stop ({seconds}s)
            </button>
          ) : (
            <button
              type="button"
              onClick={() => void start()}
              disabled={saving}
              className="inline-flex items-center gap-2 rounded-full bg-glow px-5 py-2.5 font-semibold text-stone-950 disabled:opacity-50"
            >
              <MicIcon className="h-4 w-4" /> {saving ? 'Saving...' : 'Record'}
            </button>
          )}
          {next && !recording && todo.length > 1 && (
            <button
              type="button"
              onClick={() => setSkip((n) => n + 1)}
              className="rounded-full px-3 py-2 text-sm text-stone-300 hover:bg-stone-800"
            >
              Another one
            </button>
          )}
          {recording && (
            <span className="flex h-2 w-32 overflow-hidden rounded-full bg-stone-800" aria-hidden>
              <span className="bg-glow transition-[width]" style={{ width: `${Math.min(100, level * 400)}%` }} />
            </span>
          )}
        </div>
        {(recording || chromeText) && (
          <p className="mt-3 text-sm text-stone-400" aria-live="polite">
            Chrome hears: {chromeText || '...'}
          </p>
        )}
      </Card>
      <p className="text-sm text-stone-500">
        Record each command once, in a quiet room and a few in a noisy one (tick "Noisy"). Then fix the words under each
        recording to what you actually said. Recordings stay on this laptop.
      </p>
      {error && <Notice tone="bad">{error}</Notice>}
      {lab.clips.length > 0 && (
        <Card pad={false}>
          <ul className="divide-y divide-stone-200 dark:divide-stone-800">
            {[...lab.clips].reverse().map((c) => (
              <ClipRow
                key={`${c.id}:${c.said}:${c.meant}`}
                clip={c}
                heard={lab.heard[String(c.id)] ?? {}}
                names={names}
                onChange={onChange}
                onError={setError}
              />
            ))}
          </ul>
          <div className="flex justify-end border-t border-stone-200 px-5 py-3 dark:border-stone-800">
            <Button variant="danger" onClick={() => void deleteAll()}>
              Delete all recordings
            </Button>
          </div>
        </Card>
      )}
    </div>
  )
}

function ClipRow({
  clip,
  heard,
  names,
  onChange,
  onError,
}: {
  clip: VoiceClip
  heard: Record<string, string>
  names: Record<string, string>
  onChange: () => void
  onError: (message: string) => void
}) {
  const [said, setSaid] = useState(clip.said)
  const [meant, setMeant] = useState(clip.meant)

  const save = async (patch: ClipPatch) => {
    try {
      await voiceApi.editClip(clip.id, patch)
    } catch (e) {
      onError(String(e))
    }
    onChange()
  }
  const remove = async () => {
    try {
      await voiceApi.deleteClip(clip.id)
    } catch (e) {
      onError(String(e))
    }
    onChange()
  }
  const play = () => void new Audio(`/api/voice/lab/clips/${clip.id}/audio`).play().catch(() => {})
  const others = Object.entries(heard)

  return (
    <li className="space-y-2 px-5 py-4">
      <div className="grid grid-cols-1 gap-3 md:grid-cols-[auto_1fr_1fr] md:items-end">
        <Button variant="ghost" onClick={play} aria-label={`Play recording ${clip.id}`} className="self-end">
          <SpeakerIcon className="h-4 w-4" /> {(clip.duration_ms / 1000).toFixed(1)}s
        </Button>
        <label className="text-xs text-stone-500">
          You said
          <input
            className={inputClass}
            value={said}
            onChange={(e) => setSaid(e.target.value)}
            onBlur={() => said !== clip.said && void save({ said })}
          />
        </label>
        <label className="text-xs text-stone-500">
          You meant
          <input
            className={inputClass}
            value={meant}
            onChange={(e) => setMeant(e.target.value)}
            onBlur={() => meant !== clip.meant && void save({ meant })}
          />
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <select
          aria-label="Language"
          className={`${inputClass} w-auto`}
          value={clip.language}
          onChange={(e) => void save({ language: e.target.value as VoiceClip['language'] })}
        >
          {LANGUAGES.map((l) => (
            <option key={l.value} value={l.value}>
              {l.label}
            </option>
          ))}
        </select>
        <label className="flex items-center gap-1.5">
          <input type="checkbox" checked={clip.noisy} onChange={(e) => void save({ noisy: e.target.checked })} />
          Noisy room
        </label>
        <Button variant="danger" className="ml-auto" onClick={() => void remove()}>
          Delete
        </Button>
      </div>
      {(clip.chrome_text !== null || others.length > 0) && (
        <ul className="space-y-0.5 text-xs text-stone-500">
          {clip.chrome_text !== null && (
            <li>
              <Badge>Chrome's recogniser</Badge> {clip.chrome_text || '(nothing)'}
              {clip.chrome_ms !== null && ` · ${Math.round(clip.chrome_ms)} ms after your last word`}
            </li>
          )}
          {others.map(([ears, text]) => (
            <li key={ears}>
              <Badge>{names[ears] ?? ears}</Badge> {text || '(nothing)'}
            </li>
          ))}
        </ul>
      )}
    </li>
  )
}
