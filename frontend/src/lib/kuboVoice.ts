// The voice and ears chosen in Settings (F1.11), kept on the server so the
// desktop app (F2) uses the same ones. Loaded once and shared by every page.

import { useEffect, useState } from 'react'
import { voiceApi, type EarsInfo, type VoiceInfo, type VoicePrefs, type VoiceStatus, type Where } from './voiceApi'

const EVENT = 'contextos-kubo-voice'

// Picked first when a mode is chosen in Settings; the voice lab says which really suit
// you. On this laptop Piper Alba starts speaking in about 150 ms (Kokoro: 1 to 3 s) and
// its English sounded best to the student; Kokoro's Hindi voices said the Hinglish lines
// best (17 Dec 2026, docs/prd/F1-voice.md).
export const VOICE_FIRST = ['piper:en_GB-alba-medium', 'piper:en_GB-cori-medium']
export const HINDI_FIRST = ['kokoro:hf_alpha', 'kokoro:hf_beta']
export const EARS_FIRST = ['whisper:base', 'whisper:small', 'whisper:tiny', 'groq:whisper-large-v3-turbo']

/** The best ready one for a mode: those named in `first`, in that order, then the rest as listed. */
function best<T extends VoiceInfo | EarsInfo>(items: T[], where: Where, first: string[]): T | undefined {
  const rank = (id: string) => (first.includes(id) ? first.indexOf(id) : first.length)
  return items.filter((x) => x.where === where && x.ready).sort((a, b) => rank(a.id) - rank(b.id))[0]
}

/**
 * What choosing a mode in Settings saves; null when nothing there is ready. The main
 * voice is an English one when one is ready. On the laptop, Hinglish goes to a laptop
 * Hindi voice, or with none downloaded the main voice reads it as written, so nothing
 * Kubo says leaves the laptop.
 */
export function modeChoice(status: Pick<VoiceStatus, 'voices' | 'ears'>, where: Where): Partial<VoicePrefs> | null {
  if (where === 'browser') return { voice: 'browser', ears: 'chrome' }
  const english = status.voices.filter((v) => v.lang !== 'hi')
  const voice = best(english, where, VOICE_FIRST) ?? best(status.voices, where, VOICE_FIRST)
  const ears = best(status.ears, where, EARS_FIRST)
  if (!voice && !ears) return null
  const choice: Partial<VoicePrefs> = {}
  if (voice) choice.voice = voice.id
  if (ears) choice.ears = ears.id
  if (voice && where === 'laptop') {
    const needsHindi = voice.lang !== 'hi' && !voice.hinglish
    const hindi = needsHindi ? best(status.voices.filter((v) => v.lang === 'hi'), where, HINDI_FIRST) : undefined
    choice.hindi_voice = hindi?.id ?? null
  }
  return choice
}

let cached: VoicePrefs | null = null
let loading: Promise<VoicePrefs | null> | null = null

/** The chosen voice and ears; null when the server can't say (then the browser's own are used). */
export function chosenVoice(): Promise<VoicePrefs | null> {
  if (cached) return Promise.resolve(cached)
  loading ??= voiceApi
    .status()
    .then(
      (s) => (cached = s.prefs),
      () => null,
    )
    .finally(() => (loading = null))
  return loading
}

/**
 * Forget the choice loaded earlier: the orb's window stays open for days, and the
 * voice may be chosen again in the app (the server says so on /api/live).
 */
export function forgetChosenVoice(): void {
  cached = null
}

/** Save a new choice and tell every open page. */
export async function chooseVoice(prefs: VoicePrefs): Promise<VoicePrefs> {
  const saved = await voiceApi.savePrefs(prefs)
  cached = saved
  window.dispatchEvent(new CustomEvent(EVENT, { detail: saved }))
  return saved
}

export function useChosenVoice(): VoicePrefs | null {
  const [prefs, setPrefs] = useState<VoicePrefs | null>(cached)
  useEffect(() => {
    let live = true
    void chosenVoice().then((p) => live && setPrefs(p))
    const handler = (e: Event) => setPrefs((e as CustomEvent<VoicePrefs>).detail)
    window.addEventListener(EVENT, handler)
    return () => {
      live = false
      window.removeEventListener(EVENT, handler)
    }
  }, [])
  return prefs
}

/** True when Kubo listens with laptop or online ears instead of Chrome's recogniser. */
export const usesKuboEars = (prefs: VoicePrefs | null) => !!prefs && prefs.ears !== 'chrome'
