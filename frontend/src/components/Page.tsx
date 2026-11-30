import type { ReactNode } from 'react'
import { Readout } from './ui'

export default function Page({
  title,
  subtitle,
  children,
}: {
  title: string
  subtitle?: string
  children?: ReactNode
}) {
  return (
    // Extra room at the bottom on phones, where Kubo waits in the corner.
    <section className="mx-auto max-w-6xl px-4 pt-6 pb-28 md:px-8 md:pt-10 md:pb-12">
      <header className="mb-7">
        <h1 className="font-display text-3xl leading-none font-bold tracking-tight sm:text-4xl">
          {title}
        </h1>
        {subtitle && <p className="mt-3 text-stone-500">{subtitle}</p>}
      </header>
      {children}
    </section>
  )
}

// Decorative capsule bars, shaped like the weekly chart the page will show.
const PREVIEW_BARS = [45, 70, 55, 90, 62, 30, 78]

/** A page a later phase builds: what it will do, on Kubo's screen, with a preview of its chart. */
export function ComingSoon({ phase, about }: { phase: string; about: string }) {
  return (
    <div className="overflow-hidden rounded-3xl border-[6px] border-stone-300 bg-screen p-6 text-stone-100 sm:p-8 dark:border-stone-700">
      <Readout className="text-glow">Coming in {phase}</Readout>
      <p className="mt-2 max-w-xl font-display text-2xl leading-tight font-bold sm:text-3xl">
        {about}
      </p>
      <div aria-hidden className="mt-8 flex h-40 items-end gap-2 sm:gap-3">
        {PREVIEW_BARS.map((height, i) => (
          <div
            key={i}
            className={`flex-1 rounded-full ${i === 3 ? 'bg-glow' : 'bg-stone-100/15'}`}
            style={{ height: `${height}%` }}
          />
        ))}
      </div>
    </div>
  )
}
