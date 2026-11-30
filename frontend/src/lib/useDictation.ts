import { useEffect, useRef, useState } from 'react'
import { joinSpeech, listen, type Listener } from './voice'

/**
 * The mic for a message box. It stays on through pauses until you tap it again;
 * what you said lands in the box after anything already typed, and nothing is
 * sent until you press Send.
 */
export function useDictation(opts: {
  text: string
  setText: (text: string) => void
  lang: string
  onError: (message: string) => void
  onDone?: () => void
}) {
  const [listening, setListening] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const listener = useRef<Listener | null>(null)

  // Leaving the page turns the mic off.
  useEffect(() => () => listener.current?.cancel(), [])

  useEffect(() => {
    if (!listening) return
    const startedAt = Date.now()
    const tick = window.setInterval(
      () => setSeconds(Math.floor((Date.now() - startedAt) / 1000)),
      1000,
    )
    return () => {
      window.clearInterval(tick)
      setSeconds(0)
    }
  }, [listening])

  const toggle = () => {
    if (listening) {
      listener.current?.stop()
      return
    }
    setListening(true)
    const before = opts.text // speech is added after anything already typed
    listener.current = listen({
      lang: opts.lang,
      onText: (heard) => opts.setText(joinSpeech(before, heard)),
      onError: opts.onError,
      onEnd: (heard) => {
        setListening(false)
        listener.current = null
        if (heard !== null) {
          opts.setText(joinSpeech(before, heard))
          opts.onDone?.()
        }
      },
    })
  }

  /** Throw away what is still being heard (the message was just sent). */
  const cancel = () => listener.current?.cancel()

  return { listening, seconds, toggle, cancel }
}
