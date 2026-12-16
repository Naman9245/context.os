import { describe, expect, it } from 'vitest'
import { loudness, pcm16ToFloat, wavFile } from './audio'
import { megabytes } from './voiceApi'

describe('pcm16ToFloat', () => {
  it('reads little-endian samples and keeps an odd last byte for the next piece', () => {
    const { samples, rest } = pcm16ToFloat(new Uint8Array([0x00, 0x80, 0xff, 0x7f, 0x00, 0x00, 0x01]))
    expect(Array.from(samples)).toEqual([-1, 32767 / 32768, 0])
    expect(Array.from(rest)).toEqual([0x01])
  })

  it('works on a view into a bigger buffer', () => {
    const big = new Uint8Array([9, 9, 0x00, 0x40, 9])
    const { samples, rest } = pcm16ToFloat(big.subarray(2, 4))
    expect(Array.from(samples)).toEqual([0.5])
    expect(rest.length).toBe(0)
  })
})

describe('wavFile', () => {
  it('writes a 16 kHz mono 16-bit WAV the server can read', async () => {
    const blob = wavFile([new Int16Array([1, -2]), new Int16Array([32767])], 16000)
    expect(blob.type).toBe('audio/wav')
    const v = new DataView(await blob.arrayBuffer())
    const ascii = (at: number) => String.fromCharCode(...new Uint8Array(v.buffer, at, 4))
    expect([ascii(0), ascii(8), ascii(12), ascii(36)]).toEqual(['RIFF', 'WAVE', 'fmt ', 'data'])
    expect(v.getUint32(4, true)).toBe(36 + 6)
    expect(v.getUint16(20, true)).toBe(1) // PCM
    expect(v.getUint16(22, true)).toBe(1) // mono
    expect(v.getUint32(24, true)).toBe(16000)
    expect(v.getUint16(34, true)).toBe(16)
    expect(v.getUint32(40, true)).toBe(6)
    expect([v.getInt16(44, true), v.getInt16(46, true), v.getInt16(48, true)]).toEqual([1, -2, 32767])
  })
})

describe('loudness', () => {
  it('is 0 for silence and near 1 at full scale', () => {
    expect(loudness(new Int16Array(160))).toBe(0)
    expect(loudness(new Int16Array([32767, -32767, 32767, -32767]))).toBeGreaterThan(0.99)
    expect(loudness(new Int16Array())).toBe(0)
  })
})

describe('megabytes', () => {
  it('says sizes the way the download dialog shows them', () => {
    expect(megabytes(145_217_532)).toBe('145 MB')
    expect(megabytes(1_200_000_000)).toBe('1.2 GB')
    expect(megabytes(900)).toBe('1 KB')
  })
})
