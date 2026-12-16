import { useEffect, useState } from 'react'
import { Link, Outlet, useLocation } from 'react-router-dom'
import ChatPanel from './ChatPanel'
import ErrorBoundary from './ErrorBoundary'
import { CloseIcon, PanelIcon, PlusIcon } from './icons'
import { KuboGlyph, PixelKubo } from './Kubo'
import Sidebar from './Sidebar'
import Toaster from './Toaster'
import UpdateBanner from './UpdateBanner'

export default function Layout() {
  const { pathname } = useLocation()
  // The drawer and the chat panel remember the page they were opened on, so
  // going to another page closes them.
  const [drawerOn, setDrawerOn] = useState<string | null>(null)
  const [chatOn, setChatOn] = useState<string | null>(null)
  const drawer = drawerOn === pathname
  const chatOpen = chatOn === pathname
  const setDrawer = (open: boolean) => setDrawerOn(open ? pathname : null)
  const setChatOpen = (open: boolean) => setChatOn(open ? pathname : null)
  // Kubo sits on the message box on Home and Chat; elsewhere it waits in the corner.
  const kuboInCorner = pathname !== '/' && pathname !== '/chat'

  useEffect(() => {
    if (!drawer) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setDrawerOn(null)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [drawer])

  return (
    <div className="min-h-dvh md:flex">
      <UpdateBanner />
      <Toaster />
      {/* Wide screens: the sidebar. Phones: a top bar, and the same sidebar as a drawer. */}
      <aside className="hidden md:sticky md:top-0 md:block md:h-dvh md:w-72 md:shrink-0">
        <ErrorBoundary area="panel" label="Sidebar" resetKey={pathname}>
          <Sidebar />
        </ErrorBoundary>
      </aside>
      <header className="sticky top-0 z-30 flex h-14 items-center gap-1 border-b border-stone-300/70 bg-stone-100/90 px-2 backdrop-blur md:hidden dark:border-stone-800 dark:bg-stone-950/90">
        <button
          onClick={() => setDrawer(true)}
          aria-label="Open menu"
          aria-expanded={drawer}
          className="flex h-10 w-10 items-center justify-center rounded-lg text-stone-500 hover:bg-stone-200 dark:hover:bg-stone-800"
        >
          <PanelIcon />
        </button>
        <Link to="/" className="flex flex-1 items-center justify-center gap-2 font-display text-lg font-extrabold tracking-tight">
          <KuboGlyph size={22} />
          <span>
            context<span className="text-accent">.os</span>
          </span>
        </Link>
        <Link
          to="/"
          aria-label="Ask Kubo"
          className="flex h-10 w-10 items-center justify-center rounded-lg text-stone-500 hover:bg-stone-200 dark:hover:bg-stone-800"
        >
          <PlusIcon />
        </Link>
      </header>
      {drawer && (
        <div className="fixed inset-0 z-50 md:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <div className="absolute inset-0 bg-stone-950/50" onClick={() => setDrawer(false)} />
          <div className="absolute inset-y-0 left-0 w-[86%] max-w-xs shadow-2xl motion-safe:animate-slide-in">
            <ErrorBoundary area="panel" label="Menu">
              <Sidebar onClose={() => setDrawer(false)} />
            </ErrorBoundary>
          </div>
        </div>
      )}

      <main className="min-w-0 flex-1">
        {/* One page failing shows its error card; the sidebar and other pages still work. */}
        <ErrorBoundary area="page" label={`page ${pathname}`} resetKey={pathname}>
          <Outlet />
        </ErrorBoundary>
      </main>

      {kuboInCorner && (
        <>
          {chatOpen && (
            <div className="fixed inset-0 z-40 flex flex-col bg-stone-100 sm:inset-auto sm:right-5 sm:bottom-24 sm:h-[600px] sm:max-h-[calc(100dvh-8rem)] sm:w-[420px] sm:overflow-hidden sm:rounded-2xl sm:border sm:border-stone-300 sm:shadow-2xl sm:shadow-stone-900/15 dark:bg-stone-950 sm:dark:border-stone-800">
              <div className="flex items-center gap-2.5 border-b border-stone-300/70 px-4 py-3 dark:border-stone-800">
                <KuboGlyph size={24} />
                <span className="font-semibold">Kubo</span>
                <Link
                  to="/chat"
                  className="ml-auto rounded-lg px-2.5 py-1 text-xs font-semibold text-stone-500 hover:bg-stone-200 dark:hover:bg-stone-800"
                >
                  Open chat
                </Link>
                <button
                  onClick={() => setChatOpen(false)}
                  aria-label="Close chat"
                  className="flex h-8 w-8 items-center justify-center rounded-lg text-stone-500 hover:bg-stone-200 dark:hover:bg-stone-800"
                >
                  <CloseIcon />
                </button>
              </div>
              <div className="min-h-0 flex-1">
                <ErrorBoundary area="panel" label="Kubo's corner panel">
                  <ChatPanel compact />
                </ErrorBoundary>
              </div>
            </div>
          )}
          <button
            onClick={() => setChatOpen(!chatOpen)}
            aria-label={chatOpen ? 'Close Kubo' : 'Talk to Kubo'}
            title="Talk to Kubo"
            className={`fixed right-5 bottom-5 z-50 h-16 w-16 items-center justify-center rounded-2xl border border-stone-300 bg-stone-50 shadow-lg shadow-stone-900/10 transition hover:-translate-y-0.5 dark:border-stone-700 dark:bg-stone-800 ${
              chatOpen ? 'hidden sm:flex' : 'flex'
            }`}
          >
            <PixelKubo state={chatOpen ? 'happy' : 'idle'} scale={2} />
          </button>
        </>
      )}
    </div>
  )
}
