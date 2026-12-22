import { expect, expectHealthy, test } from './fixtures.ts'

// F1. The test server adds a test voice (a soft tone) and test ears (they always
// hear "open spotify") next to the real engines, which need downloads; Chrome's
// own fake microphone stands in for the mic. Nothing is downloaded or recorded.

test('Settings: choose a voice, hear it, teach it a word, go back to the browser voice', async ({ page, request }) => {
  await page.goto('/settings')
  const voice = page.getByRole('combobox', { name: 'Voice', exact: true })
  await expect(voice).toHaveValue('browser')
  // The real laptop voices can't be picked until they are downloaded.
  await expect(voice.locator('option', { hasText: 'Kokoro Heart' })).toBeDisabled()

  const saved = page.waitForResponse((r) => r.url().endsWith('/api/voice/prefs') && r.ok())
  await voice.selectOption('fake:en')
  await saved
  await expect(page.getByText('A soft tone as long as the words')).toBeVisible()

  const spoken = page.waitForResponse((r) => r.url().endsWith('/api/voice/speak'))
  await page.getByRole('button', { name: 'Test voice' }).click()
  const answer = await spoken
  expect(answer.status()).toBe(200)
  expect(answer.headers()['x-sample-rate']).toBe('24000')
  // The tone plays to the end, then the button is ready again.
  await expect(page.getByRole('button', { name: 'Test voice' })).toBeVisible({ timeout: 15_000 })

  await page.getByRole('textbox', { name: 'Word' }).fill('Kubo')
  await page.getByRole('textbox', { name: 'Say it as' }).fill('Koobo')
  await page.getByRole('button', { name: 'Add word' }).click()
  await expect(page.getByText('is said Koobo')).toBeVisible()
  const said = await (await request.post('/api/voice/say-text', { data: { text: 'Hi Kubo, BCS403 is due.' } })).json()
  expect(said.text).toBe('Hi Koobo, B C S four zero three is due.')

  await page.getByRole('radio', { name: /On this laptop/ }).click()
  await expect(page.getByRole('radio', { name: /On this laptop/ })).toHaveAttribute('aria-checked', 'true')
  await expect(page.getByRole('combobox', { name: 'Ears', exact: true })).toHaveValue('fake:ears')
  // On the laptop, Hinglish goes to a laptop Hindi voice too, so nothing leaves it.
  await expect(voice).toHaveValue('fake:en')
  await expect(page.getByRole('combobox', { name: 'For Hinglish sentences' })).toHaveValue('fake:hi')
  await expectHealthy(page)

  await page.getByRole('button', { name: 'Forget how to say Kubo' }).click()
  await page.getByRole('radio', { name: /In this browser/ }).click()
  await expect(voice).toHaveValue('browser')
  await expect(page.getByRole('combobox', { name: 'Ears', exact: true })).toHaveValue('chrome')
})

test('Voice lab: record a command, run the bake-off, copy the results, delete the recordings', async ({
  page,
  context,
}) => {
  await context.grantPermissions(['microphone'])
  await page.goto('/settings/voice-lab')
  await expect(page.getByText('0 of about 40 recorded')).toBeVisible()
  await expect(page.getByText('DBMS ke notes kholo')).toBeVisible()

  // A download always asks first; "Not now" downloads nothing.
  await page.getByRole('button', { name: 'Download...' }).first().click()
  const dialog = page.getByRole('dialog', { name: /Download Whisper tiny/ })
  await expect(dialog).toBeVisible()
  await expect(dialog.getByText('huggingface.co/Systran/faster-whisper-tiny')).toBeVisible()
  await dialog.getByRole('button', { name: 'Not now' }).click()
  await expect(dialog).toBeHidden()

  await page.getByRole('button', { name: 'Record' }).click()
  await expect(page.getByRole('button', { name: /^Stop/ })).toBeVisible()
  await page.waitForTimeout(1500)
  await page.getByRole('button', { name: /^Stop/ }).click()
  await expect(page.getByText('1 of about 40 recorded')).toBeVisible({ timeout: 20_000 })
  await expect(page.getByRole('textbox', { name: 'You said' })).toHaveValue('DBMS ke notes kholo')

  await page.getByRole('checkbox', { name: /^Test ears/ }).check()
  await page.getByRole('checkbox', { name: /^Test voice/ }).check()
  await page.getByRole('button', { name: 'Run the bake-off' }).click()
  const ears = page.getByRole('table', { name: 'Ears' })
  await expect(ears.getByRole('rowheader', { name: 'Test ears' })).toBeVisible({ timeout: 30_000 })
  await expect(page.getByRole('table', { name: 'Voices' }).getByRole('rowheader', { name: 'Test voice' })).toBeVisible()
  // What the test ears heard, under the clip (the sidebar's Recent may list it too).
  await expect(page.getByRole('main').getByText('open spotify')).toBeVisible()
  await expectHealthy(page)

  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  await page.getByRole('button', { name: 'Copy as Markdown' }).click()
  await expect(page.getByRole('button', { name: 'Copied' })).toBeVisible()
  const markdown = await page.evaluate(() => navigator.clipboard.readText())
  expect(markdown).toContain('| Test ears |')

  page.once('dialog', (d) => void d.accept())
  await page.getByRole('button', { name: 'Delete all recordings' }).click()
  await expect(page.getByText('0 of about 40 recorded')).toBeVisible()
})
