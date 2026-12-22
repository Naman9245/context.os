import { describe, expect, it } from 'vitest'
import type { ChatMessage } from './api'
import { mergeLatest } from './live'
import {
  IDLE_STATE,
  announcement,
  headline,
  holdHint,
  isLive,
  keyName,
  kuboFor,
  listeningHint,
  lostState,
  shortText,
  type OrbState,
} from './orb'
import { BASE, FRAMES, STATE_FRAMES, rowsOf } from './pixelKubo'

const state = (patch: Partial<OrbState>): OrbState => ({ ...IDLE_STATE, ...patch })

describe('the orb', () => {
  it('says how to call Kubo with the chosen key', () => {
    expect(holdHint('Space', 2000)).toBe('Hold Space for 2 seconds to talk')
    expect(holdHint('Space', 1500)).toBe('Hold Space for 1.5 seconds to talk')
    expect(holdHint('Space', 1000)).toBe('Hold Space for 1 second to talk')
    expect(holdHint('RightCtrl', 0)).toBe('Hold Right Ctrl to talk')
    expect(keyName('F8')).toBe('F8')
  })

  it("shows Kubo's face for each phase", () => {
    expect(kuboFor(state({ phase: 'arming' }))).toBe('listening')
    expect(kuboFor(state({ phase: 'listening' }))).toBe('listening')
    expect(kuboFor(state({ phase: 'thinking' }))).toBe('working')
    expect(kuboFor(state({ phase: 'speaking' }))).toBe('speaking')
    expect(kuboFor(state({ phase: 'done' }))).toBe('happy')
    expect(kuboFor(state({ phase: 'done', problem: { kind: 'stopped' } }))).toBe('idle')
    expect(kuboFor(state({ phase: 'done', problem: { kind: 'failed' } }))).toBe('oops')
    expect(kuboFor(state({ phase: 'needs_you', problem: { kind: 'mic_off' } }))).toBe('oops')
    expect(kuboFor(state({ phase: 'failed', problem: { kind: 'error' } }))).toBe('oops')
  })

  it('names what is happening in a few words', () => {
    expect(headline(state({ phase: 'listening' }))).toBe('Listening')
    expect(headline(state({ phase: 'done', problem: { kind: 'unclear' } }))).toBe('Not sure')
    expect(headline(state({ phase: 'failed', problem: { kind: 'nothing_heard' } }))).toBe("Didn't catch that")
    expect(headline(state({ phase: 'failed', problem: { kind: 'error' } }))).toBe('Something went wrong')
    expect(listeningHint({ hands_free: true })).toBe("I'll stop when you stop talking")
    expect(listeningHint({ hands_free: false })).toBe("Let go when you're done")
    expect(isLive('speaking')).toBe(true)
    expect(isLive('done')).toBe(false)
  })

  it('shortens long answers at a sentence or a word', () => {
    expect(shortText('Short.')).toBe('Short.')
    const long = `${'Your DBMS assignment is due on Friday. '.repeat(3)}And more words follow here.`
    expect(shortText(long, 90)).toBe('Your DBMS assignment is due on Friday. Your DBMS assignment is due on Friday.')
    expect(shortText('word '.repeat(60), 40).endsWith('…')).toBe(true)
    expect(shortText('word '.repeat(60), 40)).not.toMatch(/wor…$/)
  })

  it('tells a screen reader what changed', () => {
    expect(announcement(state({ phase: 'listening' }))).toBe('Kubo is listening.')
    expect(announcement(state({ phase: 'thinking', words: 'open spotify' }))).toBe(
      'Kubo heard: open spotify. Working on it.',
    )
    expect(announcement(state({ phase: 'needs_you', problem: { kind: 'mic_off', message: 'The mic is off.' } }))).toBe(
      'The mic is off.',
    )
    expect(announcement(state({ phase: 'idle' }))).toBe('')
  })

  it('says so when the server stops mid-turn, and keeps quiet otherwise', () => {
    const lost = lostState(state({ phase: 'thinking', words: 'open spotify' }))
    expect(lost?.phase).toBe('failed')
    expect(lost?.words).toBe('open spotify')
    expect(headline(lost!)).toBe('Stopped')
    expect(lost?.problem?.message).toMatch(/starting again/)
    expect(lostState(state({ phase: 'arming' }))?.arming).toBeNull()
    expect(lostState(state({ phase: 'idle' }))).toBeNull()
    expect(lostState(state({ phase: 'done' }))).toBeNull()
  })
})

describe('pixel Kubo talking and in trouble', () => {
  it('has whole rows for the new frames', () => {
    for (const name of ['talk1', 'talk2', 'oops'] as const) {
      expect(rowsOf(name)).toHaveLength(BASE.length)
      for (const row of rowsOf(name)) expect(row).toHaveLength(16)
      for (const [x, y] of FRAMES[name].extras) {
        expect(x).toBeLessThan(20)
        expect(y).toBeLessThan(16)
      }
    }
    expect(STATE_FRAMES.speaking).toEqual(['talk1', 'talk2'])
    expect(STATE_FRAMES.oops).toEqual(['oops', null])
  })
})

describe('one conversation with the orb', () => {
  const msg = (id: number): ChatMessage => ({
    id,
    role: id % 2 ? 'user' : 'kubo',
    text: `m${id}`,
    created_at: '2026-12-17T10:00:00Z',
    actions: [],
    suggestions: [],
    by: null,
    tasks: [],
    files: [],
  })

  it('adds what was said to the orb after the older messages already shown', () => {
    const now = [msg(1), msg(2), msg(3), msg(4)]
    expect(mergeLatest(now, [msg(3), msg(4), msg(5), msg(6)]).map((m) => m.id)).toEqual([1, 2, 3, 4, 5, 6])
    // A message still being sent (negative id) is replaced by the saved one.
    expect(mergeLatest([msg(1), { ...msg(2), id: -1 }], [msg(1), msg(2)]).map((m) => m.id)).toEqual([1, 2])
    expect(mergeLatest(null, []).length).toBe(0)
  })
})
