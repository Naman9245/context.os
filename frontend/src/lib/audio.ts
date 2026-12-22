// Audio for Kubo's laptop and online voices and ears (F1):
// - playStream plays 16-bit PCM from /api/voice/speak as it arrives, so the
//   first sentence plays while the rest is still being made, and stops at once.
// - openMic records the microphone as 16 kHz 16-bit PCM in 100 ms pieces, for
//   the voice lab and for listening with laptop or online ears (the orb asks for
//   20 ms pieces, so the server hears the student start and stop talking sooner).
// - wavFile wraps recorded pieces in a WAV file to send to the server.

import { ApiError, UNREACHABLE, messageFrom } from './api'

/** Little-endian 16-bit PCM bytes as samples; an odd last byte waits for the next piece. */
export function pcm16ToFloat(bytes: Uint8Array): { samples: Float32Array; rest: Uint8Array } {
  const n = bytes.length >> 1
  const view = new DataView(bytes.buffer, bytes.byteOffset, n * 2)
  const samples = new Float32Array(n)
  for (let i = 0; i < n; i++) samples[i] = view.getInt16(i * 2, true) / 32768
  return { samples, rest: bytes.slice(n * 2) }
}

function joinBytes(a: Uint8Array, b: Uint8Array): Uint8Array {
  const out = new Uint8Array(a.length + b.length)
  out.set(a)
  out.set(b, a.length)
  return out
}

/** Mono 16-bit PCM pieces as a WAV file. */
export function wavFile(pieces: Int16Array[], rate: number): Blob {
  const samples = pieces.reduce((n, p) => n + p.length, 0)
  const buffer = new ArrayBuffer(44 + samples * 2)
  const v = new DataView(buffer)
  const ascii = (at: number, s: string) => {
    for (let i = 0; i < s.length; i++) v.setUint8(at + i, s.charCodeAt(i))
  }
  ascii(0, 'RIFF')
  v.setUint32(4, 36 + samples * 2, true)
  ascii(8, 'WAVE')
  ascii(12, 'fmt ')
  v.setUint32(16, 16, true) // size of the format block
  v.setUint16(20, 1, true) // PCM
  v.setUint16(22, 1, true) // mono
  v.setUint32(24, rate, true)
  v.setUint32(28, rate * 2, true) // bytes per second
  v.setUint16(32, 2, true) // bytes per sample
  v.setUint16(34, 16, true) // bits per sample
  ascii(36, 'data')
  v.setUint32(40, samples * 2, true)
  let at = 44
  for (const piece of pieces) {
    for (let i = 0; i < piece.length; i++, at += 2) v.setInt16(at, piece[i], true)
  }
  return new Blob([buffer], { type: 'audio/wav' })
}

/** How loud a piece is, 0 to 1 (root mean square). */
export function loudness(pcm: Int16Array): number {
  if (!pcm.length) return 0
  let sum = 0
  for (let i = 0; i < pcm.length; i++) sum += pcm[i] * pcm[i]
  return Math.sqrt(sum / pcm.length) / 32768
}

// -- playing ------------------------------------------------------------------------

let context: AudioContext | null = null

function audioContext(): AudioContext {
  if (!context || context.state === 'closed') context = new AudioContext()
  return context
}

export type Playback = {
  stop: () => void
  /** Settles when the last sound has played, or at once after stop(). */
  finished: Promise<void>
}

let current: Playback | null = null

/** Let the sound card rest after Kubo has spoken (the orb's page stays open for days). */
export function idleAudio(): void {
  if (context?.state === 'running') void context.suspend().catch(() => {})
}

/** Silence Kubo's laptop or online voice now. */
export function stopPlayback(): void {
  current?.stop()
  current = null
}

// Small pieces are gathered into this much audio before they are scheduled
// (except at the end), so the player isn't juggling hundreds of tiny buffers.
const GATHER_SECONDS = 0.1

/**
 * Say `text` with Kubo's chosen voice (or `voice`, for comparing voices).
 * Rejects with the server's reason when that voice can't speak, before any
 * sound: the caller can fall back to the browser's voice.
 */
export async function playStream(
  text: string,
  opts: { voice?: string; onStart?: () => void } = {},
): Promise<Playback> {
  stopPlayback()
  const controller = new AbortController()
  let res: Response
  try {
    res = await fetch('/api/voice/speak', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, voice: opts.voice }),
      signal: controller.signal,
    })
  } catch {
    throw new ApiError(0, UNREACHABLE)
  }
  if (!res.ok || !res.body) {
    const body = await res.json().catch(() => null)
    const { message, errorId } = messageFrom(body, `Kubo's voice failed (HTTP ${res.status}).`)
    throw new ApiError(res.status, message, errorId)
  }
  const rate = Number(res.headers.get('X-Sample-Rate')) || 24_000
  const ctx = audioContext()
  if (ctx.state === 'suspended') {
    // Chrome keeps sound off until the page has been clicked or typed in.
    await Promise.race([ctx.resume().catch(() => {}), new Promise((r) => setTimeout(r, 300))])
    if ((ctx.state as AudioContextState) !== 'running') {
      controller.abort()
      throw new ApiError(0, 'The browser keeps sound off until you click or type on the page.')
    }
  }
  const out = ctx.createGain()
  out.connect(ctx.destination)

  const sources = new Set<AudioBufferSourceNode>()
  let stopped = false
  let started = false
  let streamDone = false
  let nextTime = 0
  let settle: () => void = () => {}
  const finished = new Promise<void>((resolve) => (settle = resolve))
  let ended = false
  const end = () => {
    if (ended) return
    ended = true
    out.disconnect()
    settle()
  }
  const stop = () => {
    if (stopped) return
    stopped = true
    controller.abort()
    for (const source of sources) {
      try {
        source.stop()
      } catch {
        // not started yet
      }
    }
    sources.clear()
    end()
  }
  const playback: Playback = { stop, finished }
  current = playback

  const schedule = (samples: Float32Array) => {
    const buffer = ctx.createBuffer(1, samples.length, rate)
    buffer.copyToChannel(samples as Float32Array<ArrayBuffer>, 0)
    const source = ctx.createBufferSource()
    source.buffer = buffer
    source.connect(out)
    const at = Math.max(nextTime, ctx.currentTime + 0.03)
    source.start(at)
    nextTime = at + buffer.duration
    sources.add(source)
    source.onended = () => {
      sources.delete(source)
      if (streamDone && sources.size === 0) end()
    }
    if (!started) {
      started = true
      opts.onStart?.()
    }
  }

  void (async () => {
    const reader = res.body!.getReader()
    let rest: Uint8Array = new Uint8Array(0)
    let gathered: Float32Array[] = []
    let gatheredLength = 0
    const flush = () => {
      if (!gatheredLength) return
      const all = new Float32Array(gatheredLength)
      let at = 0
      for (const g of gathered) {
        all.set(g, at)
        at += g.length
      }
      gathered = []
      gatheredLength = 0
      schedule(all)
    }
    try {
      for (;;) {
        const { done, value } = await reader.read()
        if (done || stopped) break
        const { samples, rest: left } = pcm16ToFloat(rest.length ? joinBytes(rest, value) : value)
        rest = left
        gathered.push(samples)
        gatheredLength += samples.length
        if (gatheredLength >= rate * GATHER_SECONDS) flush()
      }
    } catch {
      // stopped, or the connection dropped: what arrived still plays
    }
    if (!stopped) flush()
    streamDone = true
    if (sources.size === 0) end()
  })()
  return playback
}

// -- recording ------------------------------------------------------------------------

export const EARS_RATE = 16_000

// Runs on the audio thread: averages the mic's samples down to 16 kHz and posts
// pieces of 16-bit PCM. Each recording ("take") starts with {take, pieceMs}
// (100 ms pieces unless asked); {flush} posts what is left, answers "flushed" and
// rests until the next take. Every message names its take, so a piece that was
// late for one recording never ends up in the next. It allocates nothing as it
// records (a piece is copied into the message): the audio thread rarely collects
// its garbage, and its node serves every recording of a page open for days.
const WORKLET = `
class KuboMic extends AudioWorkletProcessor {
  constructor(options) {
    super()
    this.rate = options.processorOptions.rate
    this.ratio = sampleRate / this.rate
    this.on = false
    this.port.onmessage = (e) => {
      if (e.data.flush) {
        this.send()
        this.on = false
        this.port.postMessage({ take: this.take, flushed: true })
      } else {
        this.begin(e.data.take, e.data.pieceMs)
      }
    }
  }
  begin(take, pieceMs) {
    this.take = take
    const size = Math.round((this.rate * pieceMs) / 1000)
    if (size !== this.size) {
      this.size = size
      this.out = new Int16Array(size)
    }
    this.i = 0
    this.sum = 0
    this.count = 0
    this.pos = 0
    this.on = true
  }
  send() {
    if (!this.i) return
    this.port.postMessage({ take: this.take, pcm: this.out.subarray(0, this.i) })
    this.i = 0
  }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0]
    if (!this.on || !ch) return true
    for (let k = 0; k < ch.length; k++) {
      this.sum += ch[k]
      this.count++
      this.pos++
      if (this.pos >= this.ratio) {
        this.pos -= this.ratio
        const v = this.sum / this.count
        this.sum = 0
        this.count = 0
        this.out[this.i++] = v <= -1 ? -32768 : v >= 1 ? 32767 : Math.round(v * 32767)
        if (this.i === this.size) this.send()
      }
    }
    return true
  }
}
registerProcessor('kubo-mic', KuboMic)
`

let workletUrl: string | null = null

export const canRecord = () =>
  typeof navigator !== 'undefined' &&
  !!navigator.mediaDevices?.getUserMedia &&
  typeof AudioWorkletNode !== 'undefined'

export type Mic = {
  /** Stop recording; the last piece is delivered before this settles. */
  stop: () => Promise<void>
}

function micProblem(e: unknown): string {
  const name = e instanceof DOMException ? e.name : ''
  if (name === 'NotAllowedError' || name === 'SecurityError')
    return "I can't use the microphone. Allow it in the browser's address bar and try again."
  if (name === 'NotFoundError' || name === 'OverconstrainedError') return "I couldn't find a microphone."
  if (name === 'NotReadableError') return 'Another app is using the microphone.'
  return "I couldn't start the microphone."
}

export type MicOptions = {
  /** Size of each piece, 100 ms unless asked. */
  pieceMs?: number
  /** The microphone went away while recording (unplugged, or taken by Windows). */
  onEnded?: () => void
}

/** A worklet node that records, kept for the next recording when one ends. */
type Recorder = {
  node: AudioWorkletNode
  take: number
  onPcm: ((pcm: Int16Array<ArrayBuffer>) => void) | null
  flushed: (() => void) | null
}

type WorkletMessage = { take: number; pcm?: Int16Array; flushed?: boolean }

// One audio context records for the page's whole life, and its worklet nodes are
// used again and again. WebView2 never frees a context that has had a worklet
// node, even closed: when each recording made its own, the orb (which records
// every turn, for days) grew by 0.35 MB a turn. Only the mic's own source node
// is new each time, and that one is freed.
let recording: { ctx: AudioContext; loaded: Promise<void> } | null = null
const spare: Recorder[] = []
let takes = 0
let running = 0

async function recordingContext(): Promise<AudioContext> {
  if (!recording || recording.ctx.state === 'closed') {
    const ctx = new AudioContext()
    workletUrl ??= URL.createObjectURL(new Blob([WORKLET], { type: 'text/javascript' }))
    recording = { ctx, loaded: ctx.audioWorklet.addModule(workletUrl) }
    spare.length = 0 // the nodes of a closed context can't record
  }
  const { ctx, loaded } = recording
  try {
    await loaded
  } catch (e) {
    if (recording?.ctx === ctx) recording = null // try a new one next time
    void ctx.close().catch(() => {})
    throw e
  }
  return ctx
}

function newRecorder(ctx: AudioContext): Recorder {
  const node = new AudioWorkletNode(ctx, 'kubo-mic', { processorOptions: { rate: EARS_RATE } })
  const rec: Recorder = { node, take: 0, onPcm: null, flushed: null }
  node.port.onmessage = (e: MessageEvent<WorkletMessage>) => {
    if (e.data.take !== rec.take) return
    if (e.data.flushed) {
      rec.flushed?.()
      return
    }
    // A copy cloned from the worklet's piece: its own buffer, exactly the samples.
    const pcm = Int16Array.from(e.data.pcm!)
    if (pcm.length) rec.onPcm?.(pcm)
  }
  node.connect(ctx.destination) // keeps it running; it outputs silence
  return rec
}

/** A recording is over: its node waits for the next one, and the context rests when none is left. */
function release(rec: Recorder, ctx: AudioContext): Promise<void> {
  rec.take = 0 // anything still on its way belongs to no recording
  rec.onPcm = null
  rec.flushed = null
  if (recording?.ctx === ctx) spare.push(rec)
  running--
  return running === 0 ? ctx.suspend().catch(() => {}) : Promise.resolve()
}

/** Wakes the context (it may be resting after the last recording, or about to), never waiting long. */
function wake(ctx: AudioContext): Promise<void> {
  return new Promise((resolve) => {
    const timer = window.setTimeout(resolve, 1000)
    void ctx
      .resume()
      .catch(() => {})
      .finally(() => {
        window.clearTimeout(timer)
        resolve()
      })
  })
}

/**
 * Record the microphone as 16 kHz PCM. Rejects with a sentence the student can
 * act on; the browser's own reason (NotAllowedError, NotFoundError...) is its `cause`.
 */
export async function openMic(onPcm: (pcm: Int16Array<ArrayBuffer>) => void, opts: MicOptions = {}): Promise<Mic> {
  if (!canRecord()) throw new Error("This browser can't record from the microphone.")
  let stream: MediaStream
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    })
  } catch (e) {
    throw new Error(micProblem(e), { cause: e })
  }
  let ctx: AudioContext
  let rec: Recorder
  try {
    ctx = await recordingContext()
    rec = spare.pop() ?? newRecorder(ctx)
  } catch {
    stream.getTracks().forEach((t) => t.stop())
    throw new Error("I couldn't start the microphone.")
  }
  running++
  rec.take = ++takes
  rec.onPcm = onPcm
  let source: MediaStreamAudioSourceNode
  try {
    await wake(ctx)
    rec.node.port.postMessage({ take: rec.take, pieceMs: opts.pieceMs ?? 100 })
    source = ctx.createMediaStreamSource(stream)
    source.connect(rec.node)
  } catch {
    void release(rec, ctx)
    stream.getTracks().forEach((t) => t.stop())
    throw new Error("I couldn't start the microphone.")
  }
  let closed = false
  const ended = () => !closed && opts.onEnded?.()
  const tracks = stream.getAudioTracks()
  tracks.forEach((t) => t.addEventListener('ended', ended))
  return {
    stop: async () => {
      if (closed) return
      closed = true
      await new Promise<void>((resolve) => {
        const timer = window.setTimeout(resolve, 300)
        rec.flushed = () => {
          window.clearTimeout(timer)
          resolve()
        }
        rec.node.port.postMessage({ flush: true })
      })
      tracks.forEach((t) => t.removeEventListener('ended', ended))
      source.disconnect()
      stream.getTracks().forEach((t) => t.stop())
      await release(rec, ctx)
    },
  }
}
