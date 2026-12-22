// The main flows, each run in light and dark mode at 375 and 1440 px (see
// playwright.config.ts). Every test also fails on a console error.

import { expect, expectHealthy, openFromMenu, scan, test } from './fixtures.ts'

test('ask on Home and the reply shows on Chat, then rate it', async ({ page }) => {
  await page.goto('/')
  const box = page.getByRole('textbox', { name: 'Message Kubo' })
  await box.fill('what time is it')
  await box.press('Enter')
  await expect(page).toHaveURL(/\/chat$/)
  await expect(page.getByText(/^It's \d{1,2}:\d{2}/)).toBeVisible()
  // Reloading does not send the question again.
  await page.reload()
  await expect(page.getByText(/^It's \d{1,2}:\d{2}/)).toHaveCount(1)

  const good = page.getByRole('button', { name: 'Good answer' }).last()
  await good.click()
  await expect(good).toHaveAttribute('aria-pressed', 'true')
  await expectHealthy(page)
})

test('Organize: scan, approve a file, undo', async ({ page }) => {
  await page.goto('/organize')
  await page.getByRole('button', { name: 'Scan now' }).click()
  const rows = page.getByRole('checkbox', { name: /^Select / })
  await expect(rows.first()).toBeVisible({ timeout: 30_000 })
  const before = await rows.count()

  await rows.first().check()
  await page.getByRole('button', { name: /^Move 1 to library$/ }).click()
  await expect(page.getByText('Moved 1 file into your library.')).toBeVisible()
  await expect(rows).toHaveCount(before - 1)

  await page.getByRole('button', { name: 'Undo' }).first().click()
  await expect(page.getByText('Put 1 file back.')).toBeVisible()
  await expect(rows).toHaveCount(before)
  await expectHealthy(page)
})

test('Assignments: answer a question about a deadline', async ({ page, request }) => {
  await scan(request)
  await page.goto('/tasks')
  await expect(page.getByText('Kubo has a few questions')).toBeVisible()
  const confirm = page.getByRole('button', { name: 'Yes, add it' })
  const questions = await confirm.count()
  expect(questions).toBeGreaterThan(0)
  await confirm.first().click()
  await expect(confirm).toHaveCount(questions - 1)
  await expectHealthy(page)
})

test('Files: filter by subject and search', async ({ page, request }) => {
  await scan(request)
  const plan = await (await request.get('/api/organize/plan')).json()
  const dbms = plan.filter((d: { subject: string | null }) => d.subject === 'Database Management Systems')
  expect(dbms.length).toBeGreaterThan(0)
  await request.post('/api/organize/apply', { data: { document_ids: dbms.map((d: { id: number }) => d.id) } })

  await page.goto('/')
  await openFromMenu(page, 'Files')
  await expect(page.getByTestId('file-count')).toBeVisible()
  await page.getByRole('combobox', { name: 'Subject' }).selectOption('Database Management Systems')
  await expect(page).toHaveURL(/subject=Database/)
  await expect(page.getByTestId('file-count')).toHaveText(`${dbms.length} ${dbms.length === 1 ? 'file' : 'files'} match`)

  await page.getByRole('searchbox', { name: 'Search your files' }).fill('normal')
  await expect(page.getByTestId('file-count')).toHaveText(/^\d+ files? match$/)
  await expect(page.getByRole('button', { name: /Normali[sz]ation/i }).first()).toBeVisible()
  await page.getByRole('searchbox', { name: 'Search your files' }).fill('no such file anywhere')
  await expect(page.getByText('No files match.')).toBeVisible()
  await expectHealthy(page)
})

test('Settings: add a subject, then remove it', async ({ page }) => {
  await page.goto('/settings')
  const name = 'Robotics Lab'
  await page.getByPlaceholder('Database Management Systems').fill(name)
  await page.getByPlaceholder('BCS403').fill('RBL101')
  await page.getByRole('button', { name: 'Add', exact: true }).click()
  const row = page.getByRole('listitem').filter({ hasText: name })
  await expect(row).toBeVisible()
  await expect(row.getByText('RBL101')).toBeVisible()

  page.once('dialog', (d) => d.accept())
  await row.getByRole('button', { name: 'Remove' }).click()
  await expect(row).toHaveCount(0)
  await expectHealthy(page)
})

test('Settings: the event log shows what was asked, and Delete all empties it', async ({ page }) => {
  await page.goto('/chat')
  const box = page.getByRole('textbox', { name: 'Message Kubo' })
  await box.fill("what's due this week")
  // Wait for this turn's own reply: an older reply's buttons may already show.
  const replied = page.waitForResponse(
    (r) => r.url().endsWith('/api/chat') && r.request().method() === 'POST' && r.ok(),
  )
  await box.press('Enter')
  await replied

  await page.goto('/settings')
  await expect(page.getByTestId('event-count')).toHaveText(/^[1-9]\d* entr(y|ies)/)
  await page.getByRole('button', { name: 'Show entries' }).click()
  await expect(page.getByText('“what\'s due this week”').first()).toBeVisible()

  page.once('dialog', (d) => d.accept())
  await page.getByRole('button', { name: 'Delete all' }).click()
  await expect(page.getByTestId('event-count')).toHaveText('0 entries')
  await expectHealthy(page)
})

test('Settings says why the AI is off when its key is missing', async ({ page }) => {
  const why = 'The Gemini key is missing: GEMINI_API_KEY in backend/.env is empty.'
  await page.route('**/api/health', async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), llm_problem: why } })
  })
  await page.goto('/settings')
  await expect(page.getByText(why)).toBeVisible()
  await expect(page.getByText('Off - files are sorted by rules only')).toBeVisible()
  await expectHealthy(page)
})

test('Diagnostics shows the report to copy', async ({ page }) => {
  await page.goto('/settings')
  await page.getByRole('link', { name: /Is everything healthy/ }).click()
  await expect(page.getByRole('heading', { name: 'Diagnostics' })).toBeVisible()
  await expect(page.getByText('Requests timed')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Copy report' })).toBeEnabled()
  await expectHealthy(page)
})

test.describe('a part that fails', () => {
  test.use({ expectAppErrors: true })

  test('shows its error card while the rest of the app works', async ({ page }) => {
    // A broken reply from the server makes Home's deadline card fail to draw.
    await page.route('**/api/tasks', (route) => route.fulfill({ json: {} }))
    await page.goto('/')
    const card = page.getByTestId('error-boundary')
    await expect(card).toHaveCount(1)
    await expect(card).toContainText("This part didn't load.")
    await expect(card).toContainText(/error [0-9a-f]{6}/)
    await expect(page.getByRole('textbox', { name: 'Message Kubo' })).toBeVisible()
    await expect(page.getByText('Say hi to Kubo').or(page.getByText('Continue the chat'))).toBeVisible()

    // The menu and the other pages still work.
    await page.unroute('**/api/tasks')
    await openFromMenu(page, 'Files')
    await expect(page.getByRole('heading', { name: 'Files' })).toBeVisible()
    await expect(page.getByTestId('error-boundary')).toHaveCount(0)
  })
})
