// The orb (F2): Kubo's small always-on-top window in the corner of the screen,
// outside the browser. The desktop shell (desktop/) shows it while the talk key
// is held and while Kubo works; this is the page it shows.
//
// The server decides everything (backend talk/turns.py) and sends the state to
// draw. The page does three things for it: it records the mic while asked to
// (16 kHz PCM in 20 ms pieces), it says the replies in Kubo's voice, and it
// reports what it did and when (epoch milliseconds, the clock the shell and the
// server share), so each turn's timings land in the event log.

import type { ChatMessage } from './api'
import { idleAudio, openMic, type Mic } from './audio'
import { socketUrl } from './live'
import type { KuboState } from './pixelKubo'
import { inShell } from './shell'
import { loadVoiceSettings, speak, spokenText, stopSpeaking } from './voice'

export type OrbPhase = 'idle' | 'arming' | 'listening' | 'thinking' | 'speaking' | 'done' | 'failed' | 'needs_you'
export type MicState = 'closed' | 'opening' | 'open' | 'off'

/** What to do about a problem: open a Windows settings page, or a page of the app. */
export type OrbFix = { label: string; open?: string | null; path?: string | null; text?: string | null }
export type OrbProblem = { kind: string; message?: string | null; fix?: OrbFix | null; error?: boolean }

export type OrbState = {
  phase: OrbPhase
  turn: string | null
  words: string
  reply: ChatMessage | null
  problem: OrbProblem | null
  mic: MicState
  hands_free: boolean
  arming: { since: number; hold_ms: number } | null
  linger_ms: number | null
  speak: 'all' | 'short'
  paused: boolean
  shell: boolean
  key: string
  hold_ms: number
}

export const IDLE_STATE: OrbState = {
  phase: 'idle',
  turn: null,
  words: '',
  reply: null,
  problem: null,
  mic: 'closed',
  hands_free: false,
  arming: null,
  linger_ms: null,
  speak: 'all',
  paused: false,
  shell: false,
  key: 'Space',
  hold_ms: 2000,
}

/** Kubo is answering or about to: the mic and the voice may be busy. */
export const isLive = (phase: OrbPhase) => phase === 'listening' || phase === 'thinking' || phase === 'speaking'

const KEY_NAMES: Record<string, string> = {
  RightCtrl: 'Right Ctrl',
  RightAlt: 'Right Alt',
  RightShift: 'Right Shift',
  CapsLock: 'Caps Lock',
  ScrollLock: 'Scroll Lock',
}

/** A talk key as the keyboard names it: "RightCtrl" -> "Right Ctrl". */
export const keyName = (key: string) => KEY_NAMES[key] ?? key

/** "Hold Space for 2 seconds to talk", "Hold Right Ctrl to talk". */
export function holdHint(key: string, holdMs: number): string {
  if (holdMs <= 0) return `Hold ${keyName(key)} to talk`
  const seconds = holdMs / 1000
  const said = Number.isInteger(seconds) ? String(seconds) : seconds.toFixed(1)
  return `Hold ${keyName(key)} for ${said} second${seconds === 1 ? '' : 's'} to talk`
}

/** Pixel Kubo's face for the orb's state. */
export function kuboFor(s: Pick<OrbState, 'phase' | 'problem'>): KuboState {
  switch (s.phase) {
    case 'arming':
    case 'listening':
      return 'listening'
    case 'thinking':
      return 'working'
    case 'speaking':
      return 'speaking'
    case 'done':
      if (!s.problem || s.problem.kind === 'stopped') return s.problem ? 'idle' : 'happy'
      return 'oops'
    case 'failed':
    case 'needs_you':
      return 'oops'
    default:
      return 'idle'
  }
}

const FAILED: Record<string, string> = {
  nothing_heard: "Didn't catch that",
  lost: 'Stopped',
  ears: 'Ears not ready',
}

/** What the orb shows when the server goes away mid-turn (it restarts by itself, F2.9). */
export function lostState(s: OrbState): OrbState | null {
  if (s.phase !== 'arming' && !isLive(s.phase)) return null
  return {
    ...s,
    phase: 'failed',
    arming: null,
    problem: { kind: 'lost', message: "Kubo's server stopped. It's starting again: try in a moment." },
  }
}

/** The small screen readout above the words. */
export function headline(s: Pick<OrbState, 'phase' | 'problem' | 'hands_free'>): string {
  switch (s.phase) {
    case 'arming':
      return 'Keep holding'
    case 'listening':
      return 'Listening'
    case 'thinking':
      return 'Working on it'
    case 'speaking':
      return 'Kubo says'
    case 'done':
      if (!s.problem) return 'Done'
      return { stopped: 'Stopped', failed: "Couldn't do it", unclear: 'Not sure' }[s.problem.kind] ?? 'Done'
    case 'failed':
      return FAILED[s.problem?.kind ?? ''] ?? 'Something went wrong'
    case 'needs_you':
      return 'Needs you'
    default:
      return 'Kubo'
  }
}

/** What to say under the words while listening. */
export function listeningHint(s: Pick<OrbState, 'hands_free'>): string {
  return s.hands_free ? "I'll stop when you stop talking" : "Let go when you're done"
}

/** Up to `max` characters, cut after a sentence or a word, never mid-word. */
export function shortText(text: string, max = 180): string {
  const t = text.trim()
  if (t.length <= max) return t
  const cut = t.slice(0, max)
  const sentence = Math.max(cut.lastIndexOf('. '), cut.lastIndexOf('! '), cut.lastIndexOf('? '))
  if (sentence > max * 0.5) return cut.slice(0, sentence + 1)
  const word = cut.lastIndexOf(' ')
  return `${(word > max * 0.5 ? cut.slice(0, word) : cut).replace(/[\s,;:]+$/, '')}…`
}

export const MIC_LABEL: Record<MicState, string> = {
  open: 'Mic on',
  opening: 'Mic on',
  closed: 'Mic off',
  off: 'Mic turned off',
}

/** What a screen reader hears when the orb changes. */
export function announcement(s: OrbState): string {
  switch (s.phase) {
    case 'listening':
      return 'Kubo is listening.'
    case 'thinking':
      return s.words ? `Kubo heard: ${s.words}. Working on it.` : 'Working on it.'
    case 'speaking':
    case 'done':
      return s.reply?.text ?? headline(s)
    case 'failed':
    case 'needs_you':
      return s.problem?.message ?? headline(s)
    default:
      return ''
  }
}

// -- the server's messages ----------------------------------------------------------

type ServerMessage =
  | ({ type: 'state' } & OrbState)
  | { type: 'mic'; open: boolean }
  | { type: 'speak'; turn: string; message: ChatMessage; speak: 'all' | 'short' }
  | { type: 'stop_voice' }
  | { type: 'chime' }
  | { type: 'pong' }

type Handlers = {
  onState: (s: OrbState) => void
  onConnection?: (connected: boolean) => void
}

/** The orb's connection to the server, the mic it records and the voice it speaks with. */
export class OrbLink {
  private ws: WebSocket | null = null
  private mic: Mic | null = null
  private micWanted = false
  private opening = false
  private retryMs = 250
  private timer: number | undefined
  private stopped = true
  private readonly handlers: Handlers
  private readonly url: string
  private last: OrbState | null = null

  constructor(handlers: Handlers, url = socketUrl('/api/talk/orb')) {
    this.handlers = handlers
    this.url = url
  }

  start(): void {
    this.stopped = false
    this.connect()
  }

  stop(): void {
    this.stopped = true
    window.clearTimeout(this.timer)
    const ws = this.ws
    this.ws = null
    ws?.close()
    void this.closeMic()
    stopSpeaking()
  }

  private connect(): void {
    const ws = new WebSocket(this.url)
    ws.binaryType = 'arraybuffer'
    this.ws = ws
    ws.onopen = () => {
      this.retryMs = 250
      this.send({ type: 'hello', shell: inShell() })
      this.handlers.onConnection?.(true)
    }
    ws.onmessage = (e) => {
      if (typeof e.data !== 'string') return
      try {
        this.handle(JSON.parse(e.data) as ServerMessage)
      } catch (err) {
        console.warn('The orb got a message it could not read:', String(err))
      }
    }
    ws.onclose = () => {
      if (this.ws !== ws) return
      this.ws = null
      this.handlers.onConnection?.(false)
      // Nobody to send to: never keep the mic open or keep talking.
      void this.closeMic()
      stopSpeaking()
      const lost = this.last && lostState(this.last)
      if (lost) {
        this.last = lost
        this.handlers.onState(lost)
      }
      if (this.stopped) return
      this.timer = window.setTimeout(() => this.connect(), this.retryMs)
      this.retryMs = Math.min(this.retryMs * 2, 5000)
    }
  }

  private send(message: Record<string, unknown>): void {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(message))
  }

  private handle(m: ServerMessage): void {
    switch (m.type) {
      case 'state': {
        const { type: _type, ...state } = m
        this.last = state
        this.handlers.onState(state)
        break
      }
      case 'mic':
        if (m.open) void this.openMic()
        else void this.closeMic()
        break
      case 'speak':
        this.say(m.message, m.speak)
        break
      case 'stop_voice':
        stopSpeaking()
        break
      case 'chime':
        chime()
        break
    }
  }

  // -- the mic --------------------------------------------------------------------

  private async openMic(): Promise<void> {
    this.micWanted = true
    if (this.mic) {
      this.send({ type: 'mic', event: 'opened', at: Date.now() })
      return
    }
    if (this.opening) return
    this.opening = true
    try {
      const mic = await openMic(
        (pcm) => {
          if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(pcm.buffer)
        },
        {
          pieceMs: 20,
          onEnded: () => {
            this.mic = null
            this.send({ type: 'mic', event: 'ended' })
          },
        },
      )
      if (!this.micWanted) {
        await mic.stop() // closed again while it was opening
        return
      }
      this.mic = mic
      this.send({ type: 'mic', event: 'opened', at: Date.now() })
    } catch (e) {
      const cause = (e as Error).cause
      this.send({
        type: 'mic',
        event: 'error',
        name: cause instanceof DOMException ? cause.name : '',
        message: (e as Error).message,
      })
    } finally {
      this.opening = false
    }
  }

  private async closeMic(): Promise<void> {
    this.micWanted = false
    const mic = this.mic
    this.mic = null
    if (!mic) return
    await mic.stop()
    this.send({ type: 'mic', event: 'closed' })
  }

  // -- the voice ------------------------------------------------------------------

  private say(message: ChatMessage, how: 'all' | 'short'): void {
    const text = how === 'all' ? spokenText(message) : message.text
    speak(text, loadVoiceSettings(), {
      onStart: (by) => this.send({ type: 'voice', event: 'start', at: Date.now(), by }),
      onEnd: () => {
        this.send({ type: 'voice', event: 'end', at: Date.now() })
        idleAudio()
      },
    }).catch(() => this.send({ type: 'voice', event: 'error', at: Date.now() }))
  }

  // -- what the student did on the orb --------------------------------------------

  /** "listening" is on screen for this turn: how long the key took to show it. */
  shown(phase: OrbPhase, turn: string): void {
    this.send({ type: 'shown', phase, turn, at: Date.now() })
  }

  /** The close button: stop whatever Kubo is doing. */
  cancel(): void {
    this.send({ type: 'cancel' })
  }

  /** The pointer is on the orb: it stays while the student reads. */
  hover(on: boolean): void {
    this.send({ type: 'hover', on })
  }

  /** Open a page of the app, or Windows' microphone settings (the shell decides). */
  open(target: { path?: string; uri?: string }): void {
    this.send({ type: 'open', ...target })
  }
}

// -- the chime ----------------------------------------------------------------------

let chimeContext: AudioContext | null = null
let quietTimer: number | undefined

/** Two soft rising notes: Kubo is listening. */
export function chime(): void {
  try {
    chimeContext ??= new AudioContext()
    const ctx = chimeContext
    if (ctx.state === 'suspended') void ctx.resume()
    const t = ctx.currentTime + 0.01
    ;[660, 880].forEach((freq, i) => {
      const at = t + i * 0.07
      const osc = ctx.createOscillator()
      const gain = ctx.createGain()
      osc.frequency.value = freq
      gain.gain.setValueAtTime(0, at)
      gain.gain.linearRampToValueAtTime(0.06, at + 0.01)
      gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.12)
      osc.connect(gain).connect(ctx.destination)
      osc.start(at)
      osc.stop(at + 0.13)
    })
    // A running audio context keeps the sound card busy: rest it afterwards.
    window.clearTimeout(quietTimer)
    quietTimer = window.setTimeout(() => void ctx.suspend().catch(() => {}), 400)
  } catch {
    // no sound: never mind
  }
}
