// /api/live: the server tells open pages that something changed somewhere else
// (F2.6), so the app and the orb stay one conversation: a message said to the
// orb appears in the open chat, and a voice chosen in Settings reaches the orb.
// One socket per page, opened while something listens, reconnecting by itself.

import type { ChatMessage } from './api'

export type LiveMessage =
  | { type: 'chat'; source?: string; id?: number; cleared?: boolean }
  | { type: 'voice_prefs' }

type Listener = (m: LiveMessage) => void

const listeners = new Set<Listener>()
let socket: WebSocket | null = null
let retryMs = 500
let timer: number | undefined

/** ws://this-host/path, for the API's sockets (the dev server proxies them). */
export function socketUrl(path: string): string {
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${location.host}${path}`
}

function connect() {
  const ws = new WebSocket(socketUrl('/api/live'))
  socket = ws
  ws.onopen = () => (retryMs = 500)
  ws.onmessage = (e) => {
    let message: LiveMessage
    try {
      message = JSON.parse(String(e.data))
    } catch {
      return
    }
    for (const fn of [...listeners]) fn(message)
  }
  ws.onclose = () => {
    if (socket !== ws) return
    socket = null
    if (!listeners.size) return
    timer = window.setTimeout(() => {
      timer = undefined
      connect()
    }, retryMs)
    retryMs = Math.min(retryMs * 2, 10_000)
  }
}

/** Hear what changed elsewhere; returns a function that stops listening. */
export function onLive(fn: Listener): () => void {
  listeners.add(fn)
  if (!socket && timer === undefined && typeof WebSocket !== 'undefined') connect()
  return () => {
    listeners.delete(fn)
    if (listeners.size) return
    window.clearTimeout(timer)
    timer = undefined
    const ws = socket
    socket = null
    ws?.close()
  }
}

/** The latest page of the chat after the older messages already loaded (a page that
 * was scrolled up keeps them); messages not yet saved (negative ids) are dropped,
 * as the latest page has them. */
export function mergeLatest(now: ChatMessage[] | null, latest: ChatMessage[]): ChatMessage[] {
  if (!latest.length) return now ?? []
  const first = latest[0].id
  return [...(now ?? []).filter((m) => m.id > 0 && m.id < first), ...latest]
}
