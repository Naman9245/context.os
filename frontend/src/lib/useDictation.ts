import { useEffect, useRef, useState } from 'react'
import { canRecord } from './audio'
import { listenWithKubo } from './ears'
import { useChosenVoice, usesKuboEars } from './kuboVoice'
import { canListen, joinSpeech, listen, type Listener } from './voice'

/**
 * The mic for a message box. It stays on through pauses until you tap it again;
 * what you said lands in the box after anything already typed, and nothing is
 * sent until you press Send. It listens with the ears chosen in Settings:
 * Chrome's recogniser, or Kubo's own on this laptop or online.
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
  const chosen = useChosenVoice()
  const kuboEars = usesKuboEars(chosen)
  // Chrome's recogniser is Chrome-only; Kubo's ears work wherever the mic can record.
  const available = kuboEars ? canRecord() : canListen()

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
    const handlers = {
      onText: (heard: string) => opts.setText(joinSpeech(before, heard)),
      onError: opts.onError,
      onEnd: (heard: string | null) => {
        setListening(false)
        listener.current = null
        if (heard !== null) {
          opts.setText(joinSpeech(before, heard))
          opts.onDone?.()
        }
      },
    }
    listener.current =
      kuboEars && chosen ? listenWithKubo({ ears: chosen.ears, ...handlers }) : listen({ lang: opts.lang, ...handlers })
  }

  /** Throw away what is still being heard (the message was just sent). */
  const cancel = () => listener.current?.cancel()

  return { listening, seconds, toggle, cancel, available }
}
