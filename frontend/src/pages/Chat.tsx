import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import ChatPanel, { type Source } from '../components/ChatPanel'
import { KuboGlyph } from '../components/Kubo'

export default function Chat() {
  const location = useLocation()
  const navigate = useNavigate()
  // A question asked on Home arrives here once. It is dropped from the browser
  // history straight away, so reloading the page does not send it again.
  const [initial] = useState(() => location.state as { send?: string; source?: Source } | null)
  useEffect(() => {
    if (initial?.send) navigate(location.pathname, { replace: true, state: null })
  }, [initial, navigate, location.pathname])

  return (
    <section className="flex h-[calc(100dvh-3.5rem)] flex-col md:h-dvh">
      <header className="flex h-14 shrink-0 items-center gap-3 border-b border-stone-300/70 px-4 md:px-6 dark:border-stone-800">
        <KuboGlyph size={24} />
        <h1 className="font-semibold">Chat with Kubo</h1>
      </header>
      <div className="min-h-0 flex-1">
        <ChatPanel initialText={initial?.send} initialSource={initial?.source} />
      </div>
    </section>
  )
}
