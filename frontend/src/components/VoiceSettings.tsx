import { useEffect, useId, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowCircle, Button, Card, Notice, inputClass } from './ui'
import { EARS_RATE, canRecord, openMic, wavFile } from '../lib/audio'
import { chooseVoice, modeChoice } from '../lib/kuboVoice'
import { useVoiceSettings } from '../lib/useVoiceSettings'
import {
  LISTEN_LANGUAGES,
  canListen,
  canSpeak,
  getVoices,
  pickVoice,
  recogniseOnce,
  speakWith,
  stopSpeaking,
} from '../lib/voice'
import { briefly, voiceApi, type EarsInfo, type VoiceInfo, type VoicePrefs, type VoiceStatus, type Where } from '../lib/voiceApi'

const WHERE_LABEL: Record<Where, string> = {
  browser: 'In this browser',
  laptop: 'On this laptop',
  online: 'Best quality (online)',
}
const MODES: Where[] = ['browser', 'laptop', 'online']
const TEST_LINE = "Hi! I'm Kubo. Your DBMS assignment is due on Sat, Dec 5, 2026. Haan, ho gaya!"
const TEST_MIC_SECONDS = 4

function Choice<T extends VoiceInfo | EarsInfo>({
  label,
  items,
  value,
  onChange,
  none,
}: {
  label: string
  items: T[]
  value: string
  onChange: (id: string) => void
  none?: string
}) {
  const chosen = items.find((x) => x.id === value)
  const id = useId()
  return (
    <div className="text-xs text-stone-500">
      <label htmlFor={id}>{label}</label>
      <select
        id={id}
        className={inputClass}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-describedby={chosen ? `${id}-about` : undefined}
      >
        {none !== undefined && <option value="">{none}</option>}
        {MODES.map((w) => {
          const list = items.filter((x) => x.where === w)
          if (!list.length) return null
          return (
            <optgroup key={w} label={WHERE_LABEL[w]}>
              {list.map((x) => (
                <option key={x.id} value={x.id} disabled={!x.ready && x.id !== value}>
                  {x.name}
                  {x.ready ? '' : ` (${briefly(x.problem)})`}
                </option>
              ))}
            </optgroup>
          )
        })}
      </select>
      {chosen && (
        <span id={`${id}-about`} className="mt-1 block">
          {chosen.about}
        </span>
      )}
    </div>
  )
}

/** F1.11: where Kubo's voice and ears run, tests for both, and words to say differently. */
export default function VoiceSettings() {
  const [local, setLocal] = useVoiceSettings()
  const [status, setStatus] = useState<VoiceStatus | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [browserVoices, setBrowserVoices] = useState<SpeechSynthesisVoice[]>([])
  const [testing, setTesting] = useState(false)
  const [speed, setSpeed] = useState<number | null>(null)
  const speedTimer = useRef<number | undefined>(undefined)

  useEffect(() => {
    void getVoices().then(setBrowserVoices)
    voiceApi.status().then(setStatus, (e) => setError(String(e)))
    return () => {
      stopSpeaking()
      window.clearTimeout(speedTimer.current)
    }
  }, [])

  const prefs = status?.prefs ?? null

  const save = async (patch: Partial<VoicePrefs>) => {
    if (!prefs) return
    setError(null)
    try {
      const saved = await chooseVoice({ ...prefs, ...patch })
      setStatus((s) => (s ? { ...s, prefs: saved } : s))
    } catch (e) {
      setError(String(e))
    }
  }

  if (!status || !prefs)
    return (
      <section>
        <h2 className="font-semibold">Kubo's voice</h2>
        {error ? <Notice tone="bad">{error}</Notice> : <p className="mt-2 text-sm text-stone-500">Loading...</p>}
      </section>
    )

  const voice = status.voices.find((v) => v.id === prefs.voice) ?? status.voices[0]
  const ears = status.ears.find((e) => e.id === prefs.ears) ?? status.ears[0]
  const mode: Where | null = voice.where === ears.where ? voice.where : null

  const pickMode = (where: Where) => {
    const choice = modeChoice(status, where)
    if (!choice) {
      setError(
        where === 'laptop'
          ? 'Nothing is downloaded yet. Open the voice lab below to download a voice and ears.'
          : 'Online voices and ears need an API key in backend/.env (GEMINI_API_KEY, GROQ_API_KEY or SARVAM_API_KEY).',
      )
      return
    }
    void save(choice)
  }

  const testVoice = async () => {
    if (testing) {
      stopSpeaking()
      setTesting(false)
      return
    }
    setError(null)
    setTesting(true)
    try {
      await speakWith(prefs.voice, TEST_LINE, local, { onEnd: () => setTesting(false) })
    } catch (e) {
      setError(`${voice.name}: ${String(e)}`)
      setTesting(false)
    }
  }

  const changeSpeed = (value: number) => {
    setSpeed(value)
    window.clearTimeout(speedTimer.current)
    speedTimer.current = window.setTimeout(() => void save({ speed: value }), 400)
  }

  const englishBrowserVoices = browserVoices.filter((v) => v.lang.toLowerCase().startsWith('en'))
  const browserOptions = englishBrowserVoices.length ? englishBrowserVoices : browserVoices
  const browserVoice = pickVoice(browserVoices, local.voiceName)
  const hindiVoices = status.voices.filter((v) => v.lang === 'hi' || (v.hinglish && v.id !== voice.id))

  return (
    <section className="space-y-4">
      <div>
        <h2 className="font-semibold">Kubo's voice and ears</h2>
        <p className="text-sm text-stone-500">
          How Kubo reads replies aloud, and how it hears you when you tap the mic.
        </p>
      </div>
      {error && <Notice tone="bad">{error}</Notice>}

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-3" role="radiogroup" aria-label="Where Kubo's voice runs">
        {MODES.map((w) => (
          <button
            key={w}
            type="button"
            role="radio"
            aria-checked={mode === w}
            onClick={() => pickMode(w)}
            className={`rounded-2xl border p-4 text-left transition ${
              mode === w
                ? 'border-stone-900 bg-stone-900 text-stone-50 dark:border-glow dark:bg-glow dark:text-stone-950'
                : 'border-stone-300/70 bg-stone-50 hover:border-stone-400 dark:border-stone-800 dark:bg-stone-900 dark:hover:border-stone-600'
            }`}
          >
            <span className="block font-semibold">{WHERE_LABEL[w]}</span>
            <span className={`mt-1 block text-xs ${mode === w ? 'opacity-80' : 'text-stone-500'}`}>
              {w === 'browser'
                ? "Today's voice and Chrome's recogniser. Nothing to download."
                : w === 'laptop'
                  ? 'Private and offline once downloaded. Uses the laptop a little.'
                  : 'The most natural, needs the internet and an API key.'}
            </span>
          </button>
        ))}
      </div>

      <Card>
        <label className="mb-4 flex items-center gap-2 text-sm">
          <input type="checkbox" checked={local.speak} onChange={(e) => setLocal({ speak: e.target.checked })} />
          Read Kubo's replies aloud
        </label>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Choice label="Voice" items={status.voices} value={prefs.voice} onChange={(id) => void save({ voice: id })} />
          {voice.engine === 'browser' ? (
            canSpeak() ? (
              <label className="text-xs text-stone-500">
                The browser's voice
                <select
                  className={inputClass}
                  value={browserVoice?.name ?? ''}
                  onChange={(e) => setLocal({ voiceName: e.target.value || null })}
                >
                  {browserOptions.map((v) => (
                    <option key={v.name} value={v.name}>
                      {v.name} ({v.lang}){v.localService ? '' : ' - online'}
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              <p className="text-sm text-stone-500">This browser can't speak. Try Google Chrome, or a laptop voice.</p>
            )
          ) : (
            !voice.hinglish && (
              <Choice
                label="For Hinglish sentences"
                items={hindiVoices}
                value={prefs.hindi_voice ?? ''}
                none="The same voice, as written"
                onChange={(id) => void save({ hindi_voice: id || null })}
              />
            )
          )}
          <label className="text-xs text-stone-500">
            Speed: {(voice.engine === 'browser' ? local.rate : (speed ?? prefs.speed)).toFixed(1)}×
            {voice.engine === 'browser' ? (
              <input
                type="range"
                min={0.7}
                max={1.4}
                step={0.1}
                value={local.rate}
                onChange={(e) => setLocal({ rate: Number(e.target.value) })}
                className="mt-2 w-full"
              />
            ) : (
              <input
                type="range"
                min={0.5}
                max={2}
                step={0.1}
                value={speed ?? prefs.speed}
                onChange={(e) => changeSpeed(Number(e.target.value))}
                className="mt-2 w-full"
              />
            )}
          </label>
          <div className="flex items-end">
            <Button onClick={() => void testVoice()}>{testing ? 'Stop' : 'Test voice'}</Button>
          </div>
        </div>
        {!voice.ready && (
          <div className="mt-4">
            <Notice tone="warn">
              {voice.name} can't speak now: {voice.problem} Until it can, Kubo uses the browser's voice.
            </Notice>
          </div>
        )}
        {voice.where === 'online' && (
          <p className="mt-3 text-xs text-stone-500">
            What Kubo says is sent to {voice.engine === 'gemini' ? 'Google' : 'Sarvam'} to be spoken.
            {voice.engine === 'gemini' && " On Gemini's free tier, Google may use it to improve its products."}
          </p>
        )}
      </Card>

      <Card>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Choice label="Ears" items={status.ears} value={prefs.ears} onChange={(id) => void save({ ears: id })} />
          {ears.engine === 'chrome' ? (
            <label className="text-xs text-stone-500">
              Language you speak in
              <select
                className={inputClass}
                value={local.listenLang}
                onChange={(e) => setLocal({ listenLang: e.target.value })}
              >
                {LISTEN_LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.label}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <label className="text-xs text-stone-500">
              Language you speak in
              <select
                className={inputClass}
                value={prefs.ears_lang}
                onChange={(e) => void save({ ears_lang: e.target.value as VoicePrefs['ears_lang'] })}
              >
                <option value="en">English and Hinglish</option>
                <option value="hi">Mostly Hindi</option>
                <option value="auto">Let the ears tell</option>
              </select>
            </label>
          )}
        </div>
        <p className="mt-3 text-xs text-stone-500">
          {ears.engine === 'chrome'
            ? canListen()
              ? "Chrome's recogniser sends your voice to Google to turn it into text."
              : "Chrome's recogniser needs Google Chrome. Laptop ears work in any browser."
            : ears.where === 'online'
              ? `Your voice is sent to ${ears.engine === 'groq' ? 'Groq' : 'Sarvam'} to be turned into text.`
              : 'Your voice is turned into text on this laptop; nothing is sent anywhere.'}
        </p>
        {!ears.ready && (
          <div className="mt-3">
            <Notice tone="warn">
              {ears.name} can't listen now: {ears.problem}
            </Notice>
          </div>
        )}
        <TestMic ears={ears} lang={local.listenLang} />
      </Card>

      <Pronunciations prefs={prefs} onSave={save} />

      <Link
        to="/settings/voice-lab"
        className="group flex items-center gap-4 rounded-2xl border border-stone-300/70 bg-stone-50 p-5 transition hover:border-stone-400 dark:border-stone-800 dark:bg-stone-900 dark:hover:border-stone-600"
      >
        <span className="min-w-0 flex-1">
          <span className="block font-medium">Voice lab</span>
          <span className="mt-1 block text-sm text-stone-500">
            Download voices and ears, record your own commands, and see which hear you best and sound most natural on
            this laptop.
          </span>
        </span>
        <ArrowCircle />
      </Link>
    </section>
  )
}

function TestMic({ ears, lang }: { ears: EarsInfo; lang: string }) {
  const [state, setState] = useState<'idle' | 'listening' | 'thinking'>('idle')
  const [heard, setHeard] = useState<string | null>(null)
  const [problem, setProblem] = useState<string | null>(null)

  const chrome = ears.engine === 'chrome'
  const possible = chrome ? canListen() : canRecord() && ears.ready

  const test = async () => {
    setHeard(null)
    setProblem(null)
    setState('listening')
    if (chrome) {
      let text = ''
      let settled = false
      const rec = recogniseOnce(lang, (t, final) => {
        text = t
        setHeard(t)
        if (final) settled = true
      })
      if (!rec) {
        setProblem("Chrome's recogniser couldn't start.")
        setState('idle')
        return
      }
      const started = Date.now()
      while (!settled && Date.now() - started < (TEST_MIC_SECONDS + 2) * 1000)
        await new Promise((r) => window.setTimeout(r, 100))
      rec.abort()
      setHeard(text)
      setState('idle')
      return
    }
    const pieces: Int16Array[] = []
    try {
      const mic = await openMic((pcm) => pieces.push(pcm))
      await new Promise((r) => window.setTimeout(r, TEST_MIC_SECONDS * 1000))
      await mic.stop()
      setState('thinking')
      const result = await voiceApi.transcribe(wavFile(pieces, EARS_RATE), ears.id)
      setHeard(`${result.text || '(nothing)'} · ${result.ms} ms`)
    } catch (e) {
      setProblem(e instanceof Error ? e.message : String(e))
    }
    setState('idle')
  }

  return (
    <div className="mt-4 flex flex-wrap items-center gap-3">
      <Button onClick={() => void test()} disabled={!possible || state !== 'idle'}>
        {state === 'listening' ? `Say something (${TEST_MIC_SECONDS}s)...` : state === 'thinking' ? 'Listening...' : 'Test mic'}
      </Button>
      {heard !== null && (
        <span className="text-sm" role="status">
          Kubo heard: {heard || '(nothing)'}
        </span>
      )}
      {problem && <span className="text-sm text-red-600 dark:text-red-300">{problem}</span>}
    </div>
  )
}

function Pronunciations({ prefs, onSave }: { prefs: VoicePrefs; onSave: (patch: Partial<VoicePrefs>) => Promise<void> }) {
  const [word, setWord] = useState('')
  const [sayAs, setSayAs] = useState('')
  const entries = Object.entries(prefs.pronunciations)

  const add = async () => {
    if (!word.trim() || !sayAs.trim()) return
    await onSave({ pronunciations: { ...prefs.pronunciations, [word.trim()]: sayAs.trim() } })
    setWord('')
    setSayAs('')
  }
  const remove = (key: string) => {
    const next = { ...prefs.pronunciations }
    delete next[key]
    void onSave({ pronunciations: next })
  }

  return (
    <Card>
      <h3 className="font-semibold">Words Kubo says wrong</h3>
      <p className="mt-1 text-sm text-stone-500">
        Write how a word should sound: a teacher's name, a subject, an app. Every voice uses it.
      </p>
      {entries.length > 0 && (
        <ul className="mt-3 divide-y divide-stone-200 text-sm dark:divide-stone-800">
          {entries.map(([w, s]) => (
            <li key={w} className="flex items-center gap-3 py-2">
              <span className="min-w-0 flex-1 break-words">
                {w} <span className="text-stone-500">is said</span> {s}
              </span>
              <Button variant="danger" onClick={() => remove(w)} aria-label={`Forget how to say ${w}`}>
                Remove
              </Button>
            </li>
          ))}
        </ul>
      )}
      <form
        className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-[1fr_1fr_auto]"
        onSubmit={(e) => {
          e.preventDefault()
          void add()
        }}
      >
        <input
          className={inputClass}
          placeholder="Word, e.g. Dr. Iyer"
          aria-label="Word"
          value={word}
          onChange={(e) => setWord(e.target.value)}
        />
        <input
          className={inputClass}
          placeholder="Say it as, e.g. Doctor Eye-er"
          aria-label="Say it as"
          value={sayAs}
          onChange={(e) => setSayAs(e.target.value)}
        />
        <Button type="submit" disabled={!word.trim() || !sayAs.trim()}>
          Add word
        </Button>
      </form>
    </Card>
  )
}
