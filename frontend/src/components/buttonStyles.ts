// The buttons' looks, shared by Button and by links that act as buttons (a download).

export type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'

// The main action is ink on light and Kubo's mint glow on dark, like Send.
const VARIANTS: Record<Variant, string> = {
  primary:
    'bg-stone-900 text-stone-50 hover:bg-stone-700 disabled:opacity-40 dark:bg-glow dark:text-stone-950 dark:hover:bg-glow/85',
  secondary:
    'border border-stone-300 bg-stone-50 hover:border-stone-500 disabled:opacity-50 dark:border-stone-700 dark:bg-stone-800 dark:hover:border-stone-500',
  ghost:
    'text-stone-500 hover:bg-stone-200 hover:text-stone-900 disabled:opacity-50 dark:hover:bg-stone-800 dark:hover:text-stone-100',
  danger: 'text-red-600 hover:bg-red-50 disabled:opacity-50 dark:text-red-300 dark:hover:bg-red-950',
}

const BUTTON =
  'inline-flex items-center justify-center gap-1.5 rounded-lg px-3.5 py-2 text-sm font-semibold transition active:scale-[0.98] disabled:cursor-not-allowed disabled:active:scale-100'

/** A button's look by variant, for a link that acts like one (a download, say). */
export const buttonClass: Record<Variant, string> = {
  primary: `${BUTTON} ${VARIANTS.primary}`,
  secondary: `${BUTTON} ${VARIANTS.secondary}`,
  ghost: `${BUTTON} ${VARIANTS.ghost}`,
  danger: `${BUTTON} ${VARIANTS.danger}`,
}
