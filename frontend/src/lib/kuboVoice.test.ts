import { describe, expect, it } from 'vitest'
import { modeChoice } from './kuboVoice'
import type { EarsInfo, VoiceInfo, Where } from './voiceApi'

const voice = (id: string, where: Where, lang: 'en' | 'hi' = 'en', hinglish = false): VoiceInfo => ({
  id,
  engine: id.split(':')[0],
  name: id,
  about: '',
  lang,
  where,
  models: [],
  hinglish,
  ready: false,
  problem: 'Not downloaded yet.',
})
const ears = (id: string, where: Where): EarsInfo => ({
  id,
  engine: id.split(':')[0],
  name: id,
  about: '',
  where,
  models: [],
  ready: false,
  problem: 'Not downloaded yet.',
})

// In the order the server lists them (voice/tts.py and voice/stt.py).
const VOICES = [
  voice('browser', 'browser'),
  voice('kokoro:af_heart', 'laptop'),
  voice('kokoro:bf_emma', 'laptop'),
  voice('kokoro:hf_alpha', 'laptop', 'hi'),
  voice('kokoro:hf_beta', 'laptop', 'hi'),
  voice('piper:en_GB-alba-medium', 'laptop'),
  voice('piper:en_GB-cori-medium', 'laptop'),
  voice('piper:hi_IN-priyamvada-medium', 'laptop', 'hi'),
  voice('piper:hi_IN-rohan-medium', 'laptop', 'hi'),
  voice('gemini:Kore', 'online', 'en', true),
  voice('sarvam:priya', 'online', 'en', true),
]
const EARS = [
  ears('chrome', 'browser'),
  ears('whisper:tiny', 'laptop'),
  ears('whisper:base', 'laptop'),
  ears('whisper:small', 'laptop'),
  ears('groq:whisper-large-v3-turbo', 'online'),
]
const KOKORO = ['kokoro:af_heart', 'kokoro:bf_emma', 'kokoro:hf_alpha', 'kokoro:hf_beta']
const ALBA = 'piper:en_GB-alba-medium'

/** The catalogue with these ready (the browser's own always are). */
function status(...ready: string[]) {
  const mark = <T extends VoiceInfo | EarsInfo>(x: T): T => {
    const ok = x.where === 'browser' || ready.includes(x.id)
    return { ...x, ready: ok, problem: ok ? null : x.problem }
  }
  return { voices: VOICES.map(mark), ears: EARS.map(mark) }
}

describe('modeChoice', () => {
  it('picks Piper Alba on the laptop, with Kokoro saying the Hinglish', () => {
    expect(modeChoice(status(...KOKORO, ALBA, 'whisper:base'), 'laptop')).toStrictEqual({
      voice: ALBA,
      ears: 'whisper:base',
      hindi_voice: 'kokoro:hf_alpha',
    })
  })

  it('falls back to Kokoro, or to Alba reading Hinglish as written', () => {
    expect(modeChoice(status(...KOKORO, 'whisper:base'), 'laptop')).toStrictEqual({
      voice: 'kokoro:af_heart',
      ears: 'whisper:base',
      hindi_voice: 'kokoro:hf_alpha',
    })
    // No laptop Hindi voice: none at all, so Hinglish never goes online in this mode.
    expect(modeChoice(status(ALBA, 'whisper:tiny', 'whisper:small', 'sarvam:priya'), 'laptop')).toStrictEqual({
      voice: ALBA,
      ears: 'whisper:small',
      hindi_voice: null,
    })
  })

  it('keeps a Hindi voice for Hinglish while an English one is ready', () => {
    expect(modeChoice(status('piper:hi_IN-rohan-medium', 'piper:en_GB-cori-medium'), 'laptop')).toStrictEqual({
      voice: 'piper:en_GB-cori-medium',
      hindi_voice: 'piper:hi_IN-rohan-medium',
    })
    expect(modeChoice(status('piper:hi_IN-rohan-medium'), 'laptop')).toStrictEqual({
      voice: 'piper:hi_IN-rohan-medium',
      hindi_voice: null,
    })
  })

  it('leaves the Hinglish voice alone online and in the browser', () => {
    expect(modeChoice(status('gemini:Kore', 'groq:whisper-large-v3-turbo'), 'online')).toStrictEqual({
      voice: 'gemini:Kore',
      ears: 'groq:whisper-large-v3-turbo',
    })
    expect(modeChoice(status(), 'browser')).toStrictEqual({ voice: 'browser', ears: 'chrome' })
  })

  it('says when nothing is ready', () => {
    expect(modeChoice(status(), 'laptop')).toBeNull()
    expect(modeChoice(status(...KOKORO), 'online')).toBeNull()
  })
})
