import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// The mic is a stand-in: tests never record anything.
const mic = vi.hoisted(() => ({
  feed: null as null | ((pcm: Int16Array) => void),
  stopped: 0,
  fail: null as null | string,
}))
vi.mock('./audio', async (importOriginal) => {
  const real = await importOriginal<typeof import('./audio')>()
  return {
    ...real,
    openMic: async (onPcm: (pcm: Int16Array) => void) => {
      if (mic.fail) throw new Error(mic.fail)
      mic.feed = onPcm
      return {
        stop: async () => {
          mic.stopped++
          onPcm(new Int16Array([7])) // the last piece arrives as it stops
        },
      }
    },
  }
})

import { listenWithKubo } from './ears'

/** Stands in for the WebSocket to /api/voice/listen. */
class FakeSocket {
  static CONNECTING = 0
  static OPEN = 1
  static CLOSING = 2
  static CLOSED = 3
  static last: FakeSocket
  readyState = 0
  binaryType = ''
  sent: unknown[] = []
  onopen: (() => void) | null = null
  onmessage: ((e: { data: unknown }) => void) | null = null
  onerror: (() => void) | null = null
  onclose: (() => void) | null = null
  url: string
  constructor(url: string) {
    this.url = url
    FakeSocket.last = this
  }
  send(data: unknown) {
    this.sent.push(data)
  }
  close() {
    if (this.readyState === 3) return
    this.readyState = 3
    this.onclose?.()
  }
  open() {
    this.readyState = 1
    this.onopen?.()
  }
  say(msg: object) {
    this.onmessage?.({ data: JSON.stringify(msg) })
  }
  json() {
    return this.sent.filter((s): s is string => typeof s === 'string').map((s) => JSON.parse(s))
  }
}

const settle = () => new Promise((resolve) => setTimeout(resolve, 0))

function start() {
  const texts: string[] = []
  const errors: string[] = []
  const ended: (string | null)[] = []
  const listener = listenWithKubo({
    ears: 'whisper:base',
    onText: (t) => texts.push(t),
    onError: (m) => errors.push(m),
    onEnd: (t) => ended.push(t),
  })
  return { listener, texts, errors, ended, socket: FakeSocket.last }
}

beforeEach(() => {
  mic.feed = null
  mic.stopped = 0
  mic.fail = null
  const g = globalThis as Record<string, unknown>
  g.window = { setTimeout, clearTimeout }
  g.location = { protocol: 'http:', host: '127.0.0.1:8000' }
  g.WebSocket = FakeSocket
})

afterEach(() => {
  const g = globalThis as Record<string, unknown>
  delete g.window
  delete g.location
  delete g.WebSocket
})

describe('listenWithKubo', () => {
  it('streams the mic and adds the text of each utterance', async () => {
    const { listener, texts, ended, socket } = start()
    expect(socket.url).toBe('ws://127.0.0.1:8000/api/voice/listen')
    socket.open()
    expect(socket.json()[0]).toEqual({ type: 'start', rate: 16000, ears: 'whisper:base' })
    socket.say({ type: 'ready', ears: 'whisper:base' })
    await settle()
    mic.feed!(new Int16Array(1600))
    expect(socket.sent.some((s) => s instanceof Int16Array && s.length === 1600)).toBe(true)
    socket.say({ type: 'speech' })
    socket.say({ type: 'text', text: 'kal kya due hai' })
    socket.say({ type: 'text', text: 'aur DBMS ka' })
    expect(texts).toEqual(['kal kya due hai', 'kal kya due hai aur DBMS ka'])

    listener.stop()
    await settle()
    expect(mic.stopped).toBe(1)
    // The last piece went out before "stop", so the end of what was said is heard.
    const lastAudio = socket.sent.findLastIndex((s) => s instanceof Int16Array)
    const stopAt = socket.sent.findIndex((s) => typeof s === 'string' && s.includes('"stop"'))
    expect(lastAudio).toBeLessThan(stopAt)
    expect(ended).toEqual([])
    socket.say({ type: 'text', text: 'assignment' })
    socket.say({ type: 'done' })
    expect(ended).toEqual(['kal kya due hai aur DBMS ka assignment'])
    expect(socket.readyState).toBe(FakeSocket.CLOSED)
  })

  it("says why when the ears can't listen", () => {
    const { errors, ended, socket } = start()
    socket.open()
    socket.say({ type: 'error', message: "Whisper base: This engine isn't downloaded yet." })
    expect(errors).toEqual(["Whisper base: This engine isn't downloaded yet."])
    expect(ended).toEqual([''])
  })

  it('cancel throws the words away and lets go of the mic', async () => {
    const { listener, ended, socket } = start()
    socket.open()
    socket.say({ type: 'ready' })
    await settle()
    socket.say({ type: 'text', text: 'open spotify' })
    listener.cancel()
    expect(ended).toEqual([null])
    expect(mic.stopped).toBe(1)
  })

  it('a refused connection is said, not silent', () => {
    const { errors, ended, socket } = start()
    socket.close()
    expect(errors).toEqual(["Kubo couldn't start listening."])
    expect(ended).toEqual([''])
  })

  it('a mic that will not open ends listening with the reason', async () => {
    mic.fail = "I can't use the microphone. Allow it in the browser's address bar and try again."
    const { errors, ended, socket } = start()
    socket.open()
    socket.say({ type: 'ready' })
    await settle()
    expect(errors).toEqual([mic.fail])
    expect(ended).toEqual([''])
  })

  it('stopping while the mic is still opening stops it as soon as it opens', async () => {
    const { listener, socket, ended } = start()
    socket.open()
    socket.say({ type: 'ready' })
    listener.stop()
    await settle()
    expect(mic.stopped).toBe(1)
    expect(socket.json().at(-1)).toEqual({ type: 'stop' })
    socket.say({ type: 'done' })
    expect(ended).toEqual([''])
  })
})
