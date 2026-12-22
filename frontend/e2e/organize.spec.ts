// Sorting a student's own folders: choosing them, the plan as folders with a reason for each
// file, correcting one, and the files Kubo leaves where they are. The AI is off throughout.

import { expect, expectHealthy, scan, test } from './fixtures.ts'

test('choose a study folder: Kubo finds it, sorts it by itself and says why', async ({ page, request }) => {
  const { chosen } = await (await request.get('/api/folders')).json()
  await page.goto('/organize')
  // Open by itself until folders have been chosen once.
  if (chosen) await page.getByRole('button', { name: 'Choose folders' }).click()
  const studies = page.getByRole('group', { name: 'Study folders Kubo found' })
  await studies.getByRole('checkbox', { name: /^sem 5/ }).check()
  await studies.getByRole('button', { name: 'Add 1 folder' }).click()

  const list = page.getByRole('list', { name: 'Folders Kubo looks in' })
  await expect(list.getByRole('listitem')).toHaveCount(2)
  await expect(studies).toHaveCount(0) // what is in the list isn't suggested

  // The course is read in the folder's syllabus, and a scan that says nothing goes with the
  // files around it.
  const plan = page.getByRole('region', { name: 'The plan' })
  await expect(plan.getByRole('button', { name: /^Theory of Computation\s*5 files/ })).toBeVisible({ timeout: 30_000 })
  await expect(plan.getByRole('heading', { name: 'Sem 5' })).toBeVisible()
  const row = plan.getByRole('listitem').filter({ hasText: 'scan0007.pdf' })
  await expect(row).toContainText('Why: the other files in “toc”')
  await expect(page.getByText('What Kubo has learned')).toBeVisible()

  // A folder of the plan closes and opens.
  await plan.getByRole('button', { name: /^Theory of Computation/ }).click()
  await expect(row).toHaveCount(0)
  await expectHealthy(page)

  await page.getByRole('button', { name: 'Done' }).click()
  await expect(list).toHaveCount(0)
  await page.reload()
  await expect(page.getByText(/^Looking in Downloads, sem 5/)).toBeVisible()
  await expect(list).toHaveCount(0) // chosen once: it doesn't open by itself again
})

test('Settings: take a folder off the list, and pick one by hand', async ({ page, request }) => {
  const { folders } = await (await request.get('/api/folders')).json()
  await page.goto('/settings')
  const list = page.getByRole('list', { name: 'Folders Kubo looks in' })
  await expect(list.getByRole('listitem')).toHaveCount(folders.length)
  if (folders.length === 1) {
    // This test on its own: put the folder in the list first.
    await page.getByRole('checkbox', { name: /^sem 5/ }).check()
    await page.getByRole('button', { name: 'Add 1 folder' }).click()
  }
  await page.getByRole('button', { name: 'Stop looking in sem 5' }).click()
  await expect(list.getByRole('listitem')).toHaveCount(1)
  // Its files left the plan with it.
  await scan(request)
  const names = async () =>
    (await (await request.get('/api/organize/plan')).json()).map((d: { filename: string }) => d.filename)
  expect(await names()).not.toContain('scan0007.pdf')

  await page.getByRole('button', { name: 'Pick another folder' }).click()
  const browse = page.getByRole('list', { name: 'Folders on this laptop' })
  await browse.getByRole('button', { name: 'Documents', exact: true }).click()
  await browse.getByRole('button', { name: 'Add sem 5' }).click()
  await expect(list.getByRole('listitem')).toHaveCount(2)
  await expect(browse.getByText('in the list')).toBeVisible()
  await scan(request)
  expect(await names()).toContain('scan0007.pdf')
  await expectHealthy(page)
})

test.describe('a folder that is refused', () => {
  test.use({ expectAppErrors: true }) // Chrome logs the refusal

  test('Settings says why the whole computer is too much', async ({ page, request }) => {
    const before = await (await request.get('/api/folders')).json()
    const root = /^([a-z]:)?[\\/]/i.exec(before.library)![0] // "C:\" or "/"
    await page.goto('/settings')
    await page.getByRole('button', { name: 'Pick another folder' }).click()
    await page.getByRole('textbox', { name: "A folder's path" }).fill(root)
    await page.getByRole('textbox', { name: "A folder's path" }).press('Enter')
    await expect(page.getByText(/is too much: choose a folder inside it/)).toBeVisible()
    expect((await (await request.get('/api/folders')).json()).folders).toEqual(before.folders)
    await expectHealthy(page)
  })
})

test('correct a file: it goes where the student says', async ({ page, request }) => {
  await scan(request)
  await page.goto('/organize')
  const row = page.getByRole('listitem').filter({ hasText: 'doc_17.pdf' }).last()
  await row.getByRole('button', { name: /^Edit / }).click()
  await row.getByRole('combobox', { name: 'Subject' }).fill('Operating Systems')
  // The semester follows the subject.
  await expect(row.getByRole('textbox', { name: 'Semester' })).toHaveValue('Sem 3')
  await row.getByRole('textbox', { name: 'Title' }).fill('IA Test 1')
  await row.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText(/^Saved/)).toBeVisible()
  await expect(row).toContainText('IA Test 1')
  await expect(row).toContainText('set by you')
  const plan = await (await request.get('/api/organize/plan')).json()
  expect(plan.find((d: { filename: string }) => d.filename === 'doc_17.pdf').destination).toBe(
    'Sem 3/Operating Systems/Question Papers/IA Test 1.pdf',
  )
  await expectHealthy(page)
})

test('a file Kubo left alone can be brought back, and stays back', async ({ page, request }) => {
  await scan(request)
  await page.goto('/organize')
  const left = page.getByRole('region', { name: 'Files left where they are' })
  await left.getByRole('button', { name: 'Show them' }).click()
  await expect(left).toContainText('looks like a bill, a receipt or a ticket')
  await left.getByRole('button', { name: 'Bring back hostel_fee_receipt.pdf' }).click()
  const box = page.getByRole('checkbox', { name: 'Select Hostel Fee Receipt' })
  await expect(box).toBeVisible()

  // The student's word counts: the next scan leaves it in the plan.
  await scan(request)
  await page.reload()
  await expect(box).toBeVisible()
  // Kubo isn't sure of it, so "the sure ones" are the others.
  await page.getByRole('button', { name: /^Tick the \d+ sure ones$/ }).click()
  await expect(page.getByRole('button', { name: /^Move \d+ to library$/ })).toBeEnabled()
  await expect(box).not.toBeChecked()

  await page.getByRole('checkbox', { name: /^\d+ files for \d+ folders$/ }).check()
  await page.getByRole('checkbox', { name: /^\d+ files for \d+ folders$/ }).uncheck()
  await box.check()
  await page.getByRole('button', { name: 'Leave where they are' }).click()
  await expect(box).toHaveCount(0)
  await left.getByRole('button', { name: 'Show them' }).click()
  await expect(left).toContainText('you left it')
  await expectHealthy(page)
})

test('the switch that keeps files from the AI', async ({ page, request }) => {
  await scan(request)
  // The tests run without an AI: answer as if one were set up.
  await page.route('**/api/organize/sorter', async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), ai: 'gemini' } })
  })
  await page.goto('/organize')
  const ask = page.getByRole('checkbox', { name: /^Ask Gemini about a file/ })
  await expect(ask).toBeChecked()
  await ask.click()
  await expect(ask).not.toBeChecked()
  await page.reload()
  await expect(ask).not.toBeChecked()
  await ask.click()
  await expect(ask).toBeChecked()
  await expectHealthy(page)
})
