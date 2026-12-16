import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { buttonClass, type Variant } from './buttonStyles'
import { ArrowIcon } from './icons'

export function Button({
  variant = 'secondary',
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return <button className={`${buttonClass[variant]} ${className}`} {...props} />
}

export type Tone = 'card' | 'screen' | 'glow' | 'shell'

// card: the everyday surface. screen: Kubo's black screen in its grey bezel,
// dark in both modes. glow: the mint highlight. shell: a quiet grey panel.
const TONES: Record<Tone, string> = {
  card: 'border border-stone-300/70 bg-stone-50 dark:border-stone-800 dark:bg-stone-900',
  screen: 'border-[6px] border-stone-300 bg-screen text-stone-100 dark:border-stone-700',
  glow: 'bg-glow text-stone-950',
  shell: 'bg-stone-200 text-stone-900 dark:bg-stone-800 dark:text-stone-100',
}

/** A rounded card. `pad={false}` for lists that run edge to edge. */
export function Card({
  children,
  className = '',
  tone = 'card',
  pad = true,
}: {
  children: ReactNode
  className?: string
  tone?: Tone
  pad?: boolean
}) {
  return (
    <div className={`rounded-2xl ${pad ? 'p-5' : ''} ${TONES[tone]} ${className}`}>{children}</div>
  )
}

/** The round arrow that marks something you can open. Decorative: the link carries the words. */
export function ArrowCircle({ light = false }: { light?: boolean }) {
  return (
    <span
      aria-hidden
      className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full transition group-hover:scale-110 ${
        light
          ? 'bg-stone-50 text-stone-900'
          : 'bg-stone-900 text-stone-50 dark:bg-glow dark:text-stone-950'
      }`}
    >
      <ArrowIcon />
    </span>
  )
}

export function Badge({
  children,
  tone = 'neutral',
  title,
}: {
  children: ReactNode
  tone?: 'neutral' | 'good' | 'warn' | 'bad' | 'accent'
  title?: string
}) {
  const tones = {
    neutral: 'bg-stone-200 text-stone-600 dark:bg-stone-800 dark:text-stone-300',
    good: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300',
    warn: 'bg-amber-50 text-amber-800 dark:bg-amber-950 dark:text-amber-300',
    bad: 'bg-red-50 text-red-700 dark:bg-red-950 dark:text-red-300',
    accent: 'bg-glow-soft text-accent',
  }
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap ${tones[tone]}`}
    >
      {children}
    </span>
  )
}

export function Notice({
  tone = 'warn',
  children,
}: {
  tone?: 'warn' | 'bad' | 'info'
  children: ReactNode
}) {
  const tones = {
    warn: 'border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-200',
    bad: 'border-red-200 bg-red-50 text-red-900 dark:border-red-900 dark:bg-red-950 dark:text-red-200',
    info: 'border-stone-300 bg-stone-50 text-stone-600 dark:border-stone-800 dark:bg-stone-900 dark:text-stone-300',
  }
  return <div className={`rounded-xl border px-4 py-3 text-sm ${tones[tone]}`}>{children}</div>
}

/** Small capitals in the mono font, like the text on Kubo's screen. */
export function Readout({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <span className={`font-mono text-[11px] font-medium tracking-[0.08em] uppercase ${className}`}>
      {children}
    </span>
  )
}

export function SubjectDot({ color }: { color: string | null }) {
  return (
    <span
      className="inline-block h-2.5 w-2.5 shrink-0 rounded-full"
      style={{ background: color ?? '#a3a9ae' }}
    />
  )
}

export const inputClass =
  'w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2 text-sm outline-none placeholder:text-stone-400 focus:border-accent focus:ring-2 focus:ring-accent/20 dark:border-stone-700 dark:bg-stone-900'
