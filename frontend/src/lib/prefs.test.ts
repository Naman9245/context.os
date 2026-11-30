import { describe, expect, it } from 'vitest'
import { greetingFor } from './prefs'

const at = (hour: number) => new Date(2026, 11, 1, hour, 30)

describe('greetingFor', () => {
  it('follows the time of day, like the briefing', () => {
    expect(greetingFor(at(8), 'Naman')).toBe('Good morning, Naman')
    expect(greetingFor(at(14), 'Naman')).toBe('Good afternoon, Naman')
    expect(greetingFor(at(20), 'Naman')).toBe('Good evening, Naman')
    expect(greetingFor(at(2), 'Naman')).toBe('Still up, Naman?')
  })

  it('reads well without a name', () => {
    expect(greetingFor(at(14), '')).toBe('Good afternoon!')
    expect(greetingFor(at(2), '  ')).toBe('Still up?')
  })
})
