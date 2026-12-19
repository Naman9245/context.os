import type { Page } from '@playwright/test'
import { expect, expectHealthy, test } from './fixtures.ts'

// F2. The orb's page, driven like the desktop app drives it: a second page plays
// the desktop shell (it holds the talk key over the shell's WebSocket), Chrome's
// fake microphone is the mic, and the test ears and test voice do the hearing
// and speaking. The test server counts every sound as speech, so the turn ends
// when the "key" comes up; nothing is opened for real (e2e_server.py).

type Json = Record<string, unknown>

/** A pretend desktop shell on the server's shell socket, run inside `page`. */
async function pretendShell(page: Page) {
  await page.goto('/api/health')
  await page.evaluate(
    () =>
      new Promise<void>((resolve, reject) => {
        const ws = new WebSocket(`ws://${location.host}/api/talk/shell`)
        const w = window as unknown as { shell: WebSocket; heard: unknown[] }
        w.shell = ws
        w.heard = []
        ws.onmessage = (e) => w.heard.push(JSON.parse(String(e.data)))
        ws.onopen = () => {
          ws.send(JSON.stringify({ type: 'hello', version: 'e2e', mic: true, paused: false }))
          resolve()
        }
        ws.onerror = () => reject(new Error('the shell socket failed'))
      }),
  )
  const say = (message: Json) =>
    page.evaluate((m) => (window as unknown as { shell: WebSocket }).shell.send(JSON.stringify(m)), message)
  return {
    key: (phase: string) => say({ type: 'key', phase, at: Date.now() }),
    heard: () => page.evaluate(() => (window as unknown as { heard: Json[] }).heard),
  }
}

test('The orb: hold the key, talk, let go; Kubo answers in the orb and in the chat', async ({
  page,
  context,
  request,
}) => {
  await context.grantPermissions(['microphone'])
  // The test voice speaks (a tone, played by the page), the test ears hear "open spotify".
  const voice = await (await request.get('/api/voice')).json()
  const talk = await (await request.get('/api/talk')).json()
  await request.put('/api/voice/prefs', { data: { ...voice.prefs, voice: 'fake:en', ears: 'fake:ears' } })
  // Every sound counts as speech here, so talking over Kubo would stop it at once.
  await request.put('/api/talk/prefs', { data: { ...talk.prefs, barge_in: false } })
  try {
    await page.goto('/orb')
    const orb = page.getByRole('group', { name: 'Kubo' })
    await expect(orb.getByText('Hold Space for 2 seconds to talk')).toBeVisible()
    await expect(orb.getByText('Mic off')).toBeVisible()
    await expectHealthy(page)

    const shell = await pretendShell(await context.newPage())
    await shell.key('arming')
    await expect(orb.getByText('Keep holding', { exact: true })).toBeVisible()
    await shell.key('prepare') // the mic opens just before the hold is reached
    await expect(orb.getByText('Mic on')).toBeVisible()
    await shell.key('start')
    await expect(orb.getByText('Listening', { exact: true })).toBeVisible()
    await expect(orb.getByText("Let go when you're done")).toBeVisible()
    await page.waitForTimeout(800) // talking (Chrome's fake mic)
    await shell.key('end')

    // What Kubo heard, and its answer under it.
    await expect(orb.getByText('“open spotify”')).toBeVisible()
    await expect(orb.getByText(/^(Kubo says|Done)$/)).toBeVisible()
    await expect(orb.getByTestId('orb-reply')).toContainText('Spotify')
    await expectHealthy(page)

    // The shell was told to show the orb while it worked, and to hide it after.
    await expect.poll(async () => (await shell.heard()).some((m) => m.type === 'state' && m.live === true)).toBe(true)
    await expect
      .poll(async () => {
        const states = (await shell.heard()).filter((m) => m.type === 'state')
        return states[states.length - 1]?.visible
      }, { timeout: 15_000 })
      .toBe(false)

    // Every stage of the turn is in the event log, with how long it took.
    const events = await (await request.get('/api/events?limit=5')).json()
    const turn = events.items.find((e: Json) => e.source === 'orb')
    expect(turn.text).toBe('open Spotify') // the ears' vocabulary spells the app's name
    const stages = (turn.stages as Json[]).map((s) => s.stage)
    for (const stage of ['key', 'listen', 'ears', 'voice']) expect(stages).toContain(stage)
    // The hold reached to the orb listening on screen with the mic ready: under 200 ms (F2).
    const keyMs = (turn.stages as Json[]).find((s) => s.stage === 'key')?.ms
    test.info().annotations.push({ type: 'key to listening', description: `${keyMs} ms` })
    expect(keyMs).toBeLessThan(200)

    // One conversation: the chat shows what was said to the orb.
    await page.goto('/chat')
    await expect(page.getByRole('main').getByText('open Spotify', { exact: true })).toBeVisible()
    await expectHealthy(page)
  } finally {
    await request.put('/api/voice/prefs', { data: voice.prefs })
    await request.put('/api/talk/prefs', { data: talk.prefs })
  }
})

test('The orb says what it needs: no laptop ears yet', async ({ page, context, request }) => {
  await context.grantPermissions(['microphone'])
  await page.goto('/orb')
  const orb = page.getByRole('group', { name: 'Kubo' })
  await expect(orb.getByText('Hold Space for 2 seconds to talk')).toBeVisible()
  const shell = await pretendShell(await context.newPage())
  await shell.key('arming')
  await shell.key('start')
  // Chrome's recogniser (the default ears) doesn't exist outside Chrome: Kubo says what to get.
  await expect(orb.getByText('Needs you')).toBeVisible()
  await expect(orb.getByText(/download Whisper base/)).toBeVisible()
  await expect(orb.getByRole('button', { name: "Choose Kubo's ears" })).toBeVisible()
  await expect(orb.getByText('Mic off')).toBeVisible()
  await expectHealthy(page)
  expect((await (await request.get('/api/talk')).json()).ears.ready).toBe(false)
})
