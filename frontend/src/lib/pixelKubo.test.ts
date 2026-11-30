import { describe, expect, it } from 'vitest'
import { BASE, FRAMES, GRID, PIXEL_COLOR, STATE_FRAMES, rowsOf, runs, type FrameName } from './pixelKubo'

const names = Object.keys(FRAMES) as FrameName[]

describe('pixel Kubo', () => {
  it('draws every frame on the same 16-wide body', () => {
    for (const name of names) {
      const rows = rowsOf(name)
      expect(rows).toHaveLength(BASE.length)
      for (const row of rows) expect(row, `${name}: ${row}`).toHaveLength(16)
    }
  })

  it('keeps every pixel inside the grid, in a known colour', () => {
    for (const name of names) {
      for (const r of runs(name)) {
        expect(r.x).toBeGreaterThanOrEqual(0)
        expect(r.x + r.w).toBeLessThanOrEqual(GRID.width)
        expect(r.y).toBeGreaterThanOrEqual(0)
        expect(r.y).toBeLessThan(GRID.height)
        expect(PIXEL_COLOR[r.c]).toMatch(/^var\(--kubo-/)
      }
    }
  })

  it('only changes the eyes to blink', () => {
    const open = rowsOf('open')
    const blink = rowsOf('blink')
    const changed = open.map((row, i) => row !== blink[i]).flatMap((d, i) => (d ? [i] : []))
    expect(changed).toEqual([4])
  })

  it('types with the arms in turn, and the laptop stays put', () => {
    const [a, b] = [rowsOf('work1'), rowsOf('work2')]
    expect(a[10]).not.toEqual(b[10]) // arm up on one side, then the other
    expect(a[12]).toEqual(b[12]) // the laptop
    expect(a[7]).not.toEqual(b[7]) // mint code moves along the screen
  })

  it('has two frames for the states that move, one for the ones that hold still', () => {
    expect(STATE_FRAMES.idle[1]).toBe('blink')
    expect(STATE_FRAMES.working[1]).toBe('work2')
    expect(STATE_FRAMES.sleepy[1]).toBe('sleep2')
    expect(STATE_FRAMES.happy[1]).toBeNull()
    expect(STATE_FRAMES.listening[1]).toBeNull()
  })
})
