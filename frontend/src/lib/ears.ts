// Listening with Kubo's laptop or online ears (F1.3, F1.5): the mic's audio goes
// to /api/voice/listen as it is recorded; the server notices where each
// utterance ends and answers with its text. Same contract as Chrome's listen():
// the mic stays on until stop(), and the words only ever fill the message box.

import { openMic, EARS_RATE, type Mic } from './audio'
import { joinSpeech, stopSpeaking, type Listener } from './voice'

// After stop(), how long to wait for the last utterance's text.
const LAST_WORDS_MS = 20_000

export function listenWithKubo(opts: {
  ears: string
  onText: (text: string) => void
  onError: (message: string) => void
  onEnd: (text: string | null) => void
}): Listener {
  let heard = ''
  let mic: Mic | null = null
  let ws: WebSocket | null = null
  let ready = false
  let finished = false
  let cancelled = false
  let stopping = false
  let sentStop = false
  let timer: number | undefined

  const finish = () => {
    if (finished) return
    finished = true
    window.clearTimeout(timer)
    void mic?.stop()
    if (ws && ws.readyState <= WebSocket.OPEN) ws.close()
    opts.onEnd(cancelled ? null : heard)
  }
  const fail = (message: string) => {
    if (finished) return
    opts.onError(message)
    finish()
  }

  stopSpeaking() // don't let Kubo talk over you
  try {
    const scheme = location.protocol === 'https:' ? 'wss' : 'ws'
    ws = new WebSocket(`${scheme}://${location.host}/api/voice/listen`)
  } catch {
    fail("I couldn't reach ContextOS to listen.")
    return { stop: () => {}, cancel: () => {} }
  }
  ws.binaryType = 'arraybuffer'
  ws.onopen = () => ws?.send(JSON.stringify({ type: 'start', rate: EARS_RATE, ears: opts.ears }))
  ws.onmessage = (e: MessageEvent) => {
    if (typeof e.data !== 'string') return
    const msg = JSON.parse(e.data) as { type: string; text?: string; message?: string }
    if (msg.type === 'ready') {
      ready = true
      openMic((pcm) => {
        if (ws?.readyState === WebSocket.OPEN && !sentStop) ws.send(pcm)
      }).then(
        (m) => {
          mic = m
          if (finished || stopping) void stopNow()
        },
        (err: unknown) => fail(err instanceof Error ? err.message : String(err)),
      )
    } else if (msg.type === 'text') {
      if (msg.text) {
        heard = joinSpeech(heard, msg.text)
        opts.onText(heard)
      }
    } else if (msg.type === 'error') {
      fail(msg.message ?? "Kubo's ears stopped.")
    } else if (msg.type === 'done') {
      finish()
    }
  }
  ws.onerror = () => fail(ready ? 'Lost the connection to ContextOS while listening.' : "Kubo couldn't start listening.")
  ws.onclose = () => (ready ? finish() : fail("Kubo couldn't start listening."))

  // The last piece of audio reaches the server before "stop", so nothing said is lost.
  const stopNow = async () => {
    await mic?.stop()
    if (ws?.readyState === WebSocket.OPEN) {
      sentStop = true
      ws.send(JSON.stringify({ type: 'stop' }))
    } else {
      finish()
    }
  }

  return {
    stop: () => {
      if (finished || stopping) return
      stopping = true
      timer = window.setTimeout(finish, LAST_WORDS_MS)
      if (mic || !ready) void stopNow()
    },
    cancel: () => {
      cancelled = true
      finish()
    },
  }
}
