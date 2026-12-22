import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { loudness, pcm16ToFloat, wavFile } from './audio'
import { megabytes } from './voiceApi'

describe('pcm16ToFloat', () => {
  it('reads little-endian samples and keeps an odd last byte for the next piece', () => {
    const { samples, rest } = pcm16ToFloat(new Uint8Array([0x00, 0x80, 0xff, 0x7f, 0x00, 0x00, 0x01]))
    expect(Array.from(samples)).toEqual([-1, 32767 / 32768, 0])
    expect(Array.from(rest)).toEqual([0x01])
  })

  it('works on a view into a bigger buffer', () => {
    const big = new Uint8Array([9, 9, 0x00, 0x40, 9])
    const { samples, rest } = pcm16ToFloat(big.subarray(2, 4))
    expect(Array.from(samples)).toEqual([0.5])
    expect(rest.length).toBe(0)
  })
})

describe('wavFile', () => {
  it('writes a 16 kHz mono 16-bit WAV the server can read', async () => {
    const blob = wavFile([new Int16Array([1, -2]), new Int16Array([32767])], 16000)
    expect(blob.type).toBe('audio/wav')
    const v = new DataView(await blob.arrayBuffer())
    const ascii = (at: number) => String.fromCharCode(...new Uint8Array(v.buffer, at, 4))
    expect([ascii(0), ascii(8), ascii(12), ascii(36)]).toEqual(['RIFF', 'WAVE', 'fmt ', 'data'])
    expect(v.getUint32(4, true)).toBe(36 + 6)
    expect(v.getUint16(20, true)).toBe(1) // PCM
    expect(v.getUint16(22, true)).toBe(1) // mono
    expect(v.getUint32(24, true)).toBe(16000)
    expect(v.getUint16(34, true)).toBe(16)
    expect(v.getUint32(40, true)).toBe(6)
    expect([v.getInt16(44, true), v.getInt16(46, true), v.getInt16(48, true)]).toEqual([1, -2, 32767])
  })
})

describe('loudness', () => {
  it('is 0 for silence and near 1 at full scale', () => {
    expect(loudness(new Int16Array(160))).toBe(0)
    expect(loudness(new Int16Array([32767, -32767, 32767, -32767]))).toBeGreaterThan(0.99)
    expect(loudness(new Int16Array())).toBe(0)
  })
})

describe('megabytes', () => {
  it('says sizes the way the download dialog shows them', () => {
    expect(megabytes(145_217_532)).toBe('145 MB')
    expect(megabytes(1_200_000_000)).toBe('1.2 GB')
    expect(megabytes(900)).toBe('1 KB')
  })
})

type Handler = (e: { data: unknown }) => void
type Fn = ReturnType<typeof vi.fn>

/** Stand-ins for the browser's mic and audio: tests never record anything. */
function fakeAudio() {
  const made = { contexts: 0, modules: 0, nodes: 0, suspended: 0, closed: 0 }
  const tracks: { stop: Fn; addEventListener: Fn; removeEventListener: Fn }[] = []
  const sources: { connect: Fn; disconnect: Fn }[] = []
  const ports: { take: number; say: (data: unknown) => void }[] = []
  vi.stubGlobal('window', globalThis)
  vi.stubGlobal('navigator', {
    mediaDevices: {
      getUserMedia: vi.fn(async () => {
        const track = { stop: vi.fn(), addEventListener: vi.fn(), removeEventListener: vi.fn() }
        tracks.push(track)
        return { getTracks: () => [track], getAudioTracks: () => [track] }
      }),
    },
  })
  vi.stubGlobal(
    'AudioContext',
    vi.fn(function () {
      made.contexts++
      return {
        state: 'running',
        destination: {},
        audioWorklet: { addModule: vi.fn(async () => void made.modules++) },
        createMediaStreamSource: () => {
          const source = { connect: vi.fn(), disconnect: vi.fn() }
          sources.push(source)
          return source
        },
        resume: vi.fn(async () => {}),
        suspend: vi.fn(async () => void made.suspended++),
        close: vi.fn(async () => void made.closed++),
      }
    }),
  )
  vi.stubGlobal(
    'AudioWorkletNode',
    vi.fn(function () {
      made.nodes++
      const port = {
        onmessage: null as Handler | null,
        take: 0,
        say: (data: unknown) => port.onmessage?.({ data }),
        // The worklet: a take begins, or ends with its last piece and "flushed".
        postMessage: (m: { take?: number; flush?: boolean }) => {
          if (!m.flush) {
            port.take = m.take ?? 0
            return
          }
          port.say({ take: port.take, pcm: new Int16Array([5, 6]).subarray(0, 1) })
          port.say({ take: port.take, flushed: true })
        },
      }
      ports.push(port)
      return { port, connect: vi.fn(), disconnect: vi.fn() }
    }),
  )
  return { made, tracks, sources, ports }
}

describe('openMic', () => {
  beforeEach(() => {
    vi.resetModules() // a fresh recorder for each test
  })
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('records every time through one audio context, and lets go of each recording', async () => {
    const audio = fakeAudio()
    const { openMic } = await import('./audio')
    for (let i = 0; i < 3; i++) {
      const heard: number[][] = []
      const mic = await openMic((pcm) => heard.push(Array.from(pcm)))
      await mic.stop()
      expect(heard).toEqual([[5]]) // the last piece arrives before stop() settles, only its samples
    }
    // WebView2 never frees a context that has had a worklet node: there is one, resting.
    expect(audio.made).toEqual({ contexts: 1, modules: 1, nodes: 1, suspended: 3, closed: 0 })
    audio.tracks.forEach((track, i) => {
      expect(track.stop).toHaveBeenCalled()
      expect(track.removeEventListener).toHaveBeenCalledWith('ended', track.addEventListener.mock.calls[0][1])
      expect(audio.sources[i].disconnect).toHaveBeenCalled()
    })
  })

  it("never gives one recording's late audio to the next", async () => {
    const audio = fakeAudio()
    const { openMic } = await import('./audio')
    const first = await openMic(() => {})
    const firstTake = audio.ports[0].take
    await first.stop()
    const heard: number[][] = []
    const second = await openMic((pcm) => heard.push(Array.from(pcm)))
    audio.ports[0].say({ take: firstTake, pcm: new Int16Array([9]) }) // late, from the first
    audio.ports[0].say({ take: audio.ports[0].take, pcm: new Int16Array([1]) })
    await second.stop()
    expect(heard).toEqual([[1], [5]])
  })

  it('records twice at once with two nodes, and rests only when both stop', async () => {
    const audio = fakeAudio()
    const { openMic } = await import('./audio')
    const a = await openMic(() => {})
    const b = await openMic(() => {})
    expect(audio.made.nodes).toBe(2)
    await a.stop()
    expect(audio.made.suspended).toBe(0)
    await b.stop()
    expect(audio.made.suspended).toBe(1)
    await (await openMic(() => {})).stop()
    expect(audio.made).toMatchObject({ contexts: 1, nodes: 2, closed: 0 })
  })
})
