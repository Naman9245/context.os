// What Kubo calls you: kept in this browser only (a convenience, safe to lose).

const NAME_KEY = 'contextos.name'
const EVENT = 'contextos-name'

export function loadName(): string {
  try {
    return localStorage.getItem(NAME_KEY) ?? ''
  } catch {
    return '' // private mode or blocked storage
  }
}

export function saveName(name: string): void {
  const clean = name.trim().slice(0, 40)
  try {
    if (clean) localStorage.setItem(NAME_KEY, clean)
    else localStorage.removeItem(NAME_KEY)
  } catch {
    // not persisted, but still applied for this page
  }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: clean }))
}

export function onName(fn: (name: string) => void): () => void {
  const handler = (e: Event) => fn((e as CustomEvent<string>).detail)
  window.addEventListener(EVENT, handler)
  return () => window.removeEventListener(EVENT, handler)
}

/** "Good afternoon, Naman" - the same hours as Kubo's briefing greeting. */
export function greetingFor(now: Date, name: string): string {
  const who = name.trim()
  const h = now.getHours()
  if (h < 5) return who ? `Still up, ${who}?` : 'Still up?'
  const part = h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'
  return who ? `${part}, ${who}` : `${part}!`
}
