// Pixel Kubo: the TV-headed robot on a 20 x 16 grid, drawn one row of pixels at
// a time from the 3D model (docs/KUBO.md). Data only, so the frames can be tested.

export type KuboState = 'idle' | 'working' | 'listening' | 'speaking' | 'happy' | 'sleepy' | 'oops'

type Pixel = 'H' | 'D' | 'S' | 'E' | 'M' | 'P' | 'L'
type Extra = [x: number, y: number, c: Pixel]
type Frame = { rows: Record<number, string>; extras: Extra[] }
export type Run = { x: number; y: number; w: number; c: Pixel }

export const GRID = { width: 20, height: 16 } as const

// Kubo's 16 x 14 body: H shell, D shade, S screen, E eye, M mint glow, P blush,
// L laptop. Map rows 1-14 sit on grid rows 2-15; grid rows 0-1 leave room for
// the sleepy Z, and columns 16-19 for the Z and the sound waves.
export const BASE = [
  '...HHHHHHHHHH...',
  '..HHHHHHHHHHHH..',
  '..HHSSSSSSSSHH..',
  '.DHSSSSSSSSSSHD.',
  '.DHSSEESSEESSHD.',
  '.DHSSEESSEESSHD.',
  '.DHSSSSSSSSSSHD.',
  '..HHSSSSSSSSHH..',
  '..HHHHHHHHHHHH..',
  '...DDDDDDDDDD...',
  '......HHHH......',
  '....DHHHHHHD....',
  '.....HHHHHH.....',
  '.....DD..DD.....',
]

const EYES_SHUT = { 5: '.DHSSSSSSSSSSHD.' }
// Working: eyes look down at a tiny laptop held in front.
const TYPING = {
  5: '.DHSSSSSSSSSSHD.',
  6: '.DHSSEESSEESSHD.',
  7: '.DHSSEESSEESSHD.',
  13: '....LLLLLLLL....',
}
const at = (points: number[][], c: Pixel, dy = 0): Extra[] => points.map(([x, y]) => [x, y + dy, c])
const Z = [[16, 0], [17, 0], [18, 0], [19, 0], [18, 1], [17, 2], [16, 3], [17, 3], [18, 3], [19, 3]]

export const FRAMES = {
  open: { rows: {}, extras: [] },
  blink: { rows: EYES_SHUT, extras: [] },
  happy: {
    rows: { 5: '.DHSSESSSSESSHD.', 6: '.DHSESESSESESHD.', 7: '.DHSPSSSSSSPSHD.' },
    extras: [],
  },
  listening: { rows: {}, extras: at([[16, 6], [16, 7], [18, 5], [18, 6], [18, 7], [18, 8]], 'M') },
  work1: {
    rows: { ...TYPING, 8: '..HHSMMMSSSSHH..', 11: '...D..HHHH......', 12: '....LLLMMLLLD...' },
    extras: [],
  },
  work2: {
    rows: { ...TYPING, 8: '..HHSSSSMMMSHH..', 11: '......HHHH..D...', 12: '...DLLLMMLLL....' },
    extras: [],
  },
  // Speaking: a mint mouth under the eyes opens and closes.
  talk1: { rows: { 7: '.DHSSSSMMSSSSHD.' }, extras: [] },
  talk2: { rows: { 7: '.DHSSSMMMMSSSHD.', 8: '..HHSSSMMSSSHH..' }, extras: [] },
  // Oops: worried eyes and a drop of sweat (something went wrong, or Kubo needs you).
  oops: {
    rows: { 5: '.DHSSSESSESSSHD.', 6: '.DHSSESSSSESSHD.' },
    extras: at([[16, 3], [16, 4]], 'E'),
  },
  sleep1: { rows: EYES_SHUT, extras: at(Z, 'E', 2) },
  sleep2: { rows: EYES_SHUT, extras: at(Z, 'E') },
} satisfies Record<string, Frame>

export type FrameName = keyof typeof FRAMES

/** The frame each state shows, and the one it swaps with (null: it holds still). */
export const STATE_FRAMES: Record<KuboState, [FrameName, FrameName | null]> = {
  idle: ['open', 'blink'],
  working: ['work1', 'work2'],
  listening: ['listening', null],
  speaking: ['talk1', 'talk2'],
  happy: ['happy', null],
  sleepy: ['sleep1', 'sleep2'],
  oops: ['oops', null],
}

export const PIXEL_COLOR: Record<Pixel, string> = {
  H: 'var(--kubo-shell)',
  D: 'var(--kubo-shade)',
  S: 'var(--kubo-screen)',
  E: 'var(--kubo-eye)',
  M: 'var(--kubo-glow)',
  P: 'var(--kubo-blush)',
  L: 'var(--kubo-laptop)',
}

/** The rows of a frame, with its changes applied. */
export function rowsOf(name: FrameName): string[] {
  const rows: Record<number, string> = FRAMES[name].rows
  return BASE.map((row, i) => rows[i + 1] ?? row)
}

/** A frame as horizontal runs of one colour: few rectangles, crisp at any size. */
export function runs(name: FrameName): Run[] {
  const out: Run[] = []
  rowsOf(name).forEach((row, i) => {
    let start = 0
    while (start < row.length) {
      const c = row[start]
      let end = start
      while (end + 1 < row.length && row[end + 1] === c) end++
      if (c !== '.') out.push({ x: start, y: i + 2, w: end - start + 1, c: c as Pixel })
      start = end + 1
    }
  })
  const extras: Extra[] = FRAMES[name].extras
  for (const [x, y, c] of extras) out.push({ x, y, w: 1, c })
  return out
}
