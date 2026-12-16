// Kubo's voice and ears on the server (F1): what there is, what is chosen, the
// models to download and the voice lab. See backend/src/contextos/api/voice.py.

import { api } from './api'

export type Where = 'browser' | 'laptop' | 'online'

export const WHERE: Record<Where, string> = {
  browser: 'In this browser',
  laptop: 'On this laptop',
  online: 'Online',
}

export type VoiceInfo = {
  id: string
  engine: string
  name: string
  about: string
  lang: 'en' | 'hi'
  where: Where
  models: string[]
  hinglish: boolean
  ready: boolean
  /** Why it can't speak now: not downloaded, no key, engines not installed. */
  problem: string | null
}

export type EarsInfo = {
  id: string
  engine: string
  name: string
  about: string
  where: Where
  models: string[]
  ready: boolean
  problem: string | null
}

export type ModelState = 'absent' | 'paused' | 'downloading' | 'ready' | 'failed' | 'cancelled'

export type ModelInfo = {
  id: string
  title: string
  kind: 'voice' | 'ears'
  engine: string
  size: number
  licence: string
  licence_url: string
  source: string
  note: string
  /** The Python package that runs it (the `voice` extra installs it). */
  package: string
  installed: boolean
  state: ModelState
  done: number
  total: number
  error: string | null
}

export type VoicePrefs = {
  voice: string
  hindi_voice: string | null
  ears: string
  ears_lang: 'auto' | 'en' | 'hi'
  speed: number
  pronunciations: Record<string, string>
  vad_threshold: number
  vad_silence_ms: number
}

export type VoiceStatus = {
  prefs: VoicePrefs
  voices: VoiceInfo[]
  ears: EarsInfo[]
  models: ModelInfo[]
}

export type VoiceClip = {
  id: number
  created_at: string
  said: string
  meant: string
  language: 'hinglish' | 'english' | 'hindi'
  noisy: boolean
  duration_ms: number
  speech_end_ms: number | null
  chrome_text: string | null
  chrome_ms: number | null
}

export type ClipPatch = Partial<Pick<VoiceClip, 'said' | 'meant' | 'language' | 'noisy' | 'chrome_text'>> & {
  /** When Chrome's final text arrived, in ms from the start of the recording. */
  chrome_final_ms?: number
}

export type EarsRow = {
  id: string
  name: string
  clips: number
  words_right: number | null
  understood: number | null
  understood_count: number
  by_language: { hinglish: number | null; english: number | null }
  noisy: number | null
  ms: number | null
  ms_p90: number | null
  cpu: number | null
  errors: number
}

export type VoiceRow = {
  id: string
  name: string
  first_sound_ms: number | null
  first_sound_p90: number | null
  real_time: number | null
  cpu: number | null
  english: number | null
  hinglish: number | null
  errors: number
}

export type RunStatus = {
  running: boolean
  done: number
  total: number
  step: string
  error: string | null
  finished_at: string | null
}

export type VadResult = {
  scorer: string
  best: { threshold: number; silence_ms: number; cut_off: number; kept_listening: number; delay_ms: number | null }
  clips: number
  noisy_clips: number
}

export type LabState = {
  clips: VoiceClip[]
  commands: { said: string; meant: string; language: VoiceClip['language'] }[]
  lines: { text: string; kind: 'english' | 'hinglish' }[]
  ratings: { voice_id: string; kind: 'english' | 'hinglish'; rating: number }[]
  table: { ears: EarsRow[]; voices: VoiceRow[] }
  suggested: { ears: string | null; ears_laptop: string | null; voice: string | null; voice_laptop: string | null }
  vad: VadResult | null
  run: RunStatus
  /** clip id -> ears id -> what those ears heard */
  heard: Record<string, Record<string, string>>
}

export type Heard = {
  text: string
  /** Before names were corrected from your vocabulary. */
  heard: string
  ears: string
  ms: number
  language: string | null
  confidence: number | null
}

export const voiceApi = {
  status: () => api.get<VoiceStatus>('/voice'),
  savePrefs: (prefs: VoicePrefs) => api.put<VoicePrefs>('/voice/prefs', prefs),
  sayText: (text: string) =>
    api.post<{ text: string; sentences: string[] }>('/voice/say-text', { text }, { timeoutMs: 5000 }),
  transcribe: (wav: Blob, ears?: string) =>
    api.upload<Heard>(`/voice/transcribe${ears ? `?ears=${encodeURIComponent(ears)}` : ''}`, wav, {
      timeoutMs: 120_000,
    }),
  models: () => api.get<ModelInfo[]>('/voice/models'),
  download: (id: string) => api.post<ModelInfo>(`/voice/models/${id}/download`, { agree: true }),
  cancel: (id: string) => api.post<ModelInfo>(`/voice/models/${id}/cancel`),
  remove: (id: string) => api.del<void>(`/voice/models/${id}`),
  lab: () => api.get<LabState>('/voice/lab'),
  addClip: (wav: Blob) => api.upload<VoiceClip>('/voice/lab/clips', wav),
  editClip: (id: number, patch: ClipPatch) => api.patch<VoiceClip>(`/voice/lab/clips/${id}`, patch),
  deleteClip: (id: number) => api.del<void>(`/voice/lab/clips/${id}`),
  deleteAll: () => api.del<{ deleted: number }>('/voice/lab/clips'),
  rate: (voice_id: string, kind: 'english' | 'hinglish', rating: number) =>
    api.post<void>('/voice/lab/ratings', { voice_id, kind, rating }),
  run: (ears: string[], voices: string[]) => api.post<RunStatus>('/voice/lab/run', { ears, voices }),
  stopRun: () => api.post<RunStatus>('/voice/lab/run/stop'),
  report: () => api.text('/voice/lab/report'),
}

/** Why a voice or ears can't be used, in a few words for a list. */
export function briefly(problem: string | null): string {
  if (!problem) return ''
  if (/downloaded/i.test(problem)) return 'not downloaded'
  if (/API key/i.test(problem)) return 'needs a key'
  if (/voice engines/i.test(problem)) return 'needs the voice engines'
  return 'not available'
}

/** "463 MB", "60 MB", "900 KB" */
export function megabytes(bytes: number): string {
  if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(1)} GB`
  if (bytes >= 1e6) return `${Math.round(bytes / 1e6)} MB`
  return `${Math.max(1, Math.round(bytes / 1e3))} KB`
}
