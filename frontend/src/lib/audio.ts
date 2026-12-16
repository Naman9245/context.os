// Audio for Kubo's laptop and online voices and ears (F1):
// - playStream plays 16-bit PCM from /api/voice/speak as it arrives, so the
//   first sentence plays while the rest is still being made, and stops at once.
// - openMic records the microphone as 16 kHz 16-bit PCM in 100 ms pieces, for
//   the voice lab and for listening with laptop or online ears.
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
// 100 ms pieces of 16-bit PCM. "flush" posts what is left (when recording stops).
const WORKLET = `
class KuboMic extends AudioWorkletProcessor {
  constructor(options) {
    super()
    const rate = options.processorOptions.rate
    this.ratio = sampleRate / rate
    this.sum = 0
    this.count = 0
    this.pos = 0
    this.size = Math.round(rate / 10)
    this.out = new Int16Array(this.size)
    this.i = 0
    this.port.onmessage = () => {
      this.send()
      this.port.postMessage('flushed')
    }
  }
  send() {
    if (!this.i) return
    const piece = this.out.slice(0, this.i)
    this.port.postMessage(piece.buffer, [piece.buffer])
    this.i = 0
  }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0]
    if (!ch) return true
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

/** Record the microphone as 16 kHz PCM. Rejects with a sentence the student can act on. */
export async function openMic(onPcm: (pcm: Int16Array<ArrayBuffer>) => void): Promise<Mic> {
  if (!canRecord()) throw new Error("This browser can't record from the microphone.")
  let stream: MediaStream
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    })
  } catch (e) {
    throw new Error(micProblem(e))
  }
  const ctx = new AudioContext()
  try {
    workletUrl ??= URL.createObjectURL(new Blob([WORKLET], { type: 'text/javascript' }))
    await ctx.audioWorklet.addModule(workletUrl)
  } catch {
    stream.getTracks().forEach((t) => t.stop())
    void ctx.close()
    throw new Error("I couldn't start the microphone.")
  }
  if (ctx.state === 'suspended') await ctx.resume().catch(() => {})
  const source = ctx.createMediaStreamSource(stream)
  const node = new AudioWorkletNode(ctx, 'kubo-mic', { processorOptions: { rate: EARS_RATE } })
  let flushed: (() => void) | null = null
  node.port.onmessage = (e: MessageEvent) => {
    if (e.data === 'flushed') {
      flushed?.()
      return
    }
    const pcm = new Int16Array(e.data as ArrayBuffer)
    if (pcm.length) onPcm(pcm)
  }
  source.connect(node)
  node.connect(ctx.destination) // keeps it running; it outputs silence
  let closed = false
  return {
    stop: async () => {
      if (closed) return
      closed = true
      await new Promise<void>((resolve) => {
        flushed = resolve
        node.port.postMessage('flush')
        window.setTimeout(resolve, 300)
      })
      source.disconnect()
      node.disconnect()
      stream.getTracks().forEach((t) => t.stop())
      await ctx.close().catch(() => {})
    },
  }
}
