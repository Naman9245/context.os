// Draws Kubo's app and tray icons from the pixel Kubo (frontend/src/lib/pixelKubo.ts,
// BASE and its frames), so they stay pixel-sharp at every size. Run it from the repo
// root after changing the pixel Kubo:
//   node desktop/scripts/make_icons.mjs
// It writes desktop/src-tauri/icons/: icon.ico (16 to 256 px), the PNGs Tauri
// lists in tauri.conf.json, and the tray's three states (ready, live, off).
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { deflateSync } from 'node:zlib'

const OUT = join(dirname(fileURLToPath(import.meta.url)), '..', 'src-tauri', 'icons')

// Kubo's 16 x 14 body (pixelKubo.ts BASE), with an empty row above and below.
const BASE = [
  '................',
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
  '................',
]
// Rows that change, by index in BASE above (pixelKubo.ts numbers them from 1, one less).
const FRAMES = {
  open: {},
  // Eyes shut (blink): the mic is off or Kubo is paused.
  off: { 5: '.DHSSSSSSSSSSHD.' },
  // A mint mouth (talk1): Kubo is listening, thinking or speaking.
  live: { 7: '.DHSSSSMMSSSSHD.' },
}
// The dark theme's shell grey: it reads on light and dark taskbars alike.
const COLOURS = {
  H: [0xcb, 0xd1, 0xd7],
  D: [0x7d, 0x84, 0x8a],
  S: [0x0b, 0x0d, 0x10],
  E: [0xff, 0xff, 0xff],
  M: [0x7c, 0xf9, 0xe1],
}

function pixels(frame, scale) {
  const rows = BASE.map((row, y) => FRAMES[frame][y] ?? row)
  const size = 16 * scale
  const rgba = Buffer.alloc(size * size * 4)
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const c = COLOURS[rows[Math.floor(y / scale)][Math.floor(x / scale)]]
      if (!c) continue
      rgba.set([...c, 255], (y * size + x) * 4)
    }
  }
  return { size, rgba }
}

const CRC = new Uint32Array(256).map((_, n) => {
  let c = n
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1
  return c >>> 0
})
function crc32(buf) {
  let c = 0xffffffff
  for (const b of buf) c = CRC[(c ^ b) & 0xff] ^ (c >>> 8)
  return (c ^ 0xffffffff) >>> 0
}
function chunk(type, data) {
  const head = Buffer.alloc(8)
  head.writeUInt32BE(data.length, 0)
  head.write(type, 4, 'ascii')
  const crc = Buffer.alloc(4)
  crc.writeUInt32BE(crc32(Buffer.concat([head.subarray(4), data])), 0)
  return Buffer.concat([head, data, crc])
}
function png({ size, rgba }) {
  const ihdr = Buffer.alloc(13)
  ihdr.writeUInt32BE(size, 0)
  ihdr.writeUInt32BE(size, 4)
  ihdr.set([8, 6, 0, 0, 0], 8) // 8-bit RGBA
  const raw = Buffer.alloc(size * (size * 4 + 1))
  for (let y = 0; y < size; y++) rgba.copy(raw, y * (size * 4 + 1) + 1, y * size * 4, (y + 1) * size * 4)
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk('IHDR', ihdr),
    chunk('IDAT', deflateSync(raw)),
    chunk('IEND', Buffer.alloc(0)),
  ])
}
// An .ico holding PNGs (Windows Vista and later read them).
function ico(images) {
  const head = Buffer.alloc(6 + 16 * images.length)
  head.writeUInt16LE(1, 2)
  head.writeUInt16LE(images.length, 4)
  let offset = head.length
  images.forEach(({ size, data }, i) => {
    const at = 6 + 16 * i
    head.writeUInt8(size >= 256 ? 0 : size, at)
    head.writeUInt8(size >= 256 ? 0 : size, at + 1)
    head.writeUInt16LE(1, at + 4)
    head.writeUInt16LE(32, at + 6)
    head.writeUInt32LE(data.length, at + 8)
    head.writeUInt32LE(offset, at + 12)
    offset += data.length
  })
  return Buffer.concat([head, ...images.map((i) => i.data)])
}

mkdirSync(OUT, { recursive: true })
const write = (name, data) => writeFileSync(join(OUT, name), data)
write('icon.ico', ico([1, 2, 3, 4, 16].map((s) => ({ size: 16 * s, data: png(pixels('open', s)) }))))
write('32x32.png', png(pixels('open', 2)))
write('128x128.png', png(pixels('open', 8)))
write('128x128@2x.png', png(pixels('open', 16)))
write('icon.png', png(pixels('open', 32)))
for (const frame of ['open', 'live', 'off']) {
  write(frame === 'open' ? 'tray.png' : `tray-${frame}.png`, png(pixels(frame, 2)))
}
console.log(`wrote Kubo's icons to ${OUT}`)
