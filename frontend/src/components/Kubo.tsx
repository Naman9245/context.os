import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type Briefing } from '../lib/api'
import { GRID, PIXEL_COLOR, STATE_FRAMES, runs, type KuboState } from '../lib/pixelKubo'
import { Readout } from './ui'

/** Kubo's flat head: the logo, and the mark beside Kubo's replies. */
export function KuboGlyph({ size = 28, className = '' }: { size?: number; className?: string }) {
  return (
    <svg aria-hidden viewBox="0 0 32 32" width={size} height={size} className={`shrink-0 ${className}`}>
      <rect x="1" y="11" width="3" height="9" rx="1.5" fill="var(--kubo-shade)" />
      <rect x="28" y="11" width="3" height="9" rx="1.5" fill="var(--kubo-shade)" />
      <rect x="3" y="4" width="26" height="23" rx="8" fill="var(--kubo-shell)" />
      <rect x="6" y="7.5" width="20" height="15.5" rx="5" fill="var(--kubo-screen)" />
      <rect x="11.5" y="11.5" width="3.5" height="6" rx="1.2" fill="var(--kubo-eye)" />
      <rect x="17" y="11.5" width="3.5" height="6" rx="1.2" fill="var(--kubo-eye)" />
    </svg>
  )
}

/**
 * Pixel Kubo, the desk pet: blinks while idle, types on a tiny laptop while it
 * works, shows sound waves while it listens, snores when left alone. Pure SVG;
 * the frame swaps are CSS (index.css) and stop for reduced motion.
 */
export function PixelKubo({
  state = 'idle',
  scale = 3,
  className = '',
  title,
}: {
  state?: KuboState
  scale?: number
  className?: string
  title?: string
}) {
  const [first, second] = STATE_FRAMES[state]
  const a = useMemo(() => runs(first), [first])
  const b = useMemo(() => (second ? runs(second) : null), [second])
  const rect = (r: (typeof a)[number], i: number) => (
    <rect
      key={i}
      x={r.x}
      y={r.y}
      width={r.w}
      height={1}
      fill={PIXEL_COLOR[r.c]}
      className={state === 'listening' && r.c === 'M' ? 'kubo-wave' : undefined}
    />
  )
  return (
    <svg
      viewBox={`0 0 ${GRID.width} ${GRID.height}`}
      width={GRID.width * scale}
      height={GRID.height * scale}
      shapeRendering="crispEdges"
      className={`kubo-pixel shrink-0 ${className}`}
      data-state={state}
      role={title ? 'img' : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
    >
      <g className="frame-a">{a.map(rect)}</g>
      {b && <g className="frame-b">{b.map(rect)}</g>}
    </svg>
  )
}

// Briefing lines on Kubo's screen, which is dark in both modes.
const SCREEN_TONE = {
  info: 'text-stone-100',
  warn: 'text-amber-300',
  good: 'text-emerald-300',
}

/** "Kubo says": the briefing on Kubo's screen. `refreshKey` reloads it after changes. */
export default function KuboCard({ refreshKey = 0 }: { refreshKey?: number }) {
  const [b, setB] = useState<Briefing | null>(null)

  useEffect(() => {
    api.get<Briefing>('/kubo/briefing').then(setB, () => setB(null))
  }, [refreshKey])

  if (!b) return null
  return (
    <div className="flex items-start gap-4 rounded-3xl border-[6px] border-stone-300 bg-screen px-5 py-4 text-stone-100 dark:border-stone-700">
      <PixelKubo className="mt-1" />
      <div className="min-w-0 flex-1">
        <Readout className="text-glow">Kubo says</Readout>
        <p className="mt-1 font-display text-lg font-bold">{b.greeting}</p>
        <ul className="mt-1.5 space-y-1 text-sm">
          {b.lines.map((line, i) => (
            <li key={i} className={SCREEN_TONE[line.tone]}>
              {line.link ? (
                <Link to={line.link} className="font-semibold underline-offset-2 hover:underline">
                  {line.text}
                </Link>
              ) : (
                line.text
              )}
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
