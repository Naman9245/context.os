import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError, messageFrom, TOO_SLOW, UNREACHABLE } from './api'

describe('messageFrom', () => {
  it('keeps the server message and the error id', () => {
    expect(messageFrom({ detail: 'Something went wrong (error 7f3a2c). Kubo kept a note.', error_id: '7f3a2c' }, 'x')).toEqual({
      message: 'Something went wrong (error 7f3a2c). Kubo kept a note.',
      errorId: '7f3a2c',
    })
    expect(messageFrom({ detail: 'document not found' }, 'x')).toEqual({ message: 'document not found', errorId: null })
  })

  it('turns a validation list into one sentence', () => {
    const body = {
      detail: [
        { loc: ['body', 'name'], msg: 'Field required' },
        { loc: ['body'], msg: 'Bad body' },
      ],
    }
    expect(messageFrom(body, 'x').message).toBe('name: Field required; Bad body')
  })

  it('falls back when there is nothing readable', () => {
    expect(messageFrom(null, 'Bad Gateway').message).toBe('Bad Gateway')
    expect(messageFrom({ detail: '' }, 'Bad Gateway').message).toBe('Bad Gateway')
  })
})

describe('request errors', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('shows the message alone, without an "Error:" prefix', () => {
    expect(String(new ApiError(404, 'document not found'))).toBe('document not found')
  })

  it('says the server cannot be reached when fetch fails', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(api.get('/health')).rejects.toMatchObject({ status: 0, message: UNREACHABLE })
  })

  it('says it took too long on a timeout', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new DOMException('timed out', 'TimeoutError')))
    await expect(api.get('/health')).rejects.toMatchObject({ message: TOO_SLOW })
  })

  it('lets a deliberate stop through as an abort', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new DOMException('stopped', 'AbortError')))
    await expect(api.post('/chat', { text: 'hi' })).rejects.toMatchObject({ name: 'AbortError' })
  })

  it('reads a server error and its id', async () => {
    const body = { detail: 'Something went wrong (error abc123). Kubo kept a note.', error_id: 'abc123' }
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 500 })))
    const error = await api.get('/tasks').catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 500, errorId: 'abc123', message: body.detail })
  })
})
