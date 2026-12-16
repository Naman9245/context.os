import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type Health } from '../lib/api'

const CHECK_EVERY_MS = 30_000

/**
 * Two things worth interrupting for, found by checking /api/health now and then:
 * - "ContextOS was updated - Reload". A page keeps running the code it loaded,
 *   so after a rebuild it must be reloaded to get the new version.
 * - The database failed SQLite's check when the server started.
 */
export default function UpdateBanner() {
  const [updated, setUpdated] = useState(false)
  const [dbBad, setDbBad] = useState(false)

  useEffect(() => {
    let loadedBuild: string | null | undefined
    let timer: number | undefined
    const check = async () => {
      window.clearTimeout(timer)
      try {
        const { build, db_ok } = await api.get<Health>('/health')
        setDbBad(db_ok === false)
        // The dev server reloads by itself; only a built app needs telling.
        if (import.meta.env.PROD) {
          if (loadedBuild === undefined) loadedBuild = build
          else if (build && build !== loadedBuild) return setUpdated(true)
        }
      } catch {
        // the server is restarting - try again later
      }
      timer = window.setTimeout(check, CHECK_EVERY_MS)
    }
    // Coming back to the tab is exactly when an update matters.
    const onVisible = () => document.visibilityState === 'visible' && check()
    check()
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [])

  if (updated) {
    return (
      <div
        role="status"
        className="fixed top-3 left-1/2 z-[60] flex -translate-x-1/2 items-center gap-3 rounded-full bg-stone-900 px-4 py-2 text-sm text-white shadow-lg dark:bg-stone-50 dark:text-stone-900"
      >
        ContextOS was updated.
        <button
          onClick={() => window.location.reload()}
          className="bg-accent rounded-full px-3 py-1 font-medium text-white"
        >
          Reload
        </button>
      </div>
    )
  }
  if (dbBad) {
    return (
      <div
        role="alert"
        className="fixed top-3 left-1/2 z-[60] flex w-[calc(100%-2rem)] max-w-xl -translate-x-1/2 flex-wrap items-center gap-x-3 gap-y-1 rounded-2xl bg-red-700 px-4 py-2 text-sm text-white shadow-lg"
      >
        <span className="min-w-0 flex-1">ContextOS's database failed its check at start.</span>
        <Link to="/settings/diagnostics" className="rounded-full bg-white/15 px-3 py-1 font-medium hover:bg-white/25">
          See Diagnostics
        </Link>
      </div>
    )
  }
  return null
}
