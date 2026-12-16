import { test as base, expect, type APIRequestContext, type Page } from '@playwright/test'

type Options = {
  /** A test that makes a part fail on purpose: React reports the error it caught. */
  expectAppErrors: boolean
}

/**
 * Every test fails on any console error or page error (unless it expects one),
 * and `expectHealthy` checks there is no sideways scrolling and no error card.
 */
export const test = base.extend<Options & { guard: void }>({
  expectAppErrors: [false, { option: true }],
  guard: [
    async ({ page, expectAppErrors }, use) => {
      const problems: string[] = []
      page.on('console', (m) => {
        if (m.type() === 'error') problems.push(`console error: ${m.text()}`)
      })
      page.on('pageerror', (e) => problems.push(`page error: ${e.message}`))
      await use()
      if (!expectAppErrors) expect(problems, problems.join('\n')).toEqual([])
    },
    { auto: true },
  ],
})

export { expect }

/** No sideways scrolling, and no part of the page showing its error card. */
export async function expectHealthy(page: Page) {
  await expect(page.getByTestId('error-boundary')).toHaveCount(0)
  const { scroll, width } = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    width: document.documentElement.clientWidth,
  }))
  expect(scroll, 'the page scrolls sideways').toBeLessThanOrEqual(width)
}

/** Go to a page through the app's own menu (a drawer on phones), as a student would. */
export async function openFromMenu(page: Page, name: string) {
  const menu = page.getByRole('button', { name: 'Open menu' })
  if (await menu.isVisible()) await menu.click()
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name, exact: true }).click()
}

/** Scan the demo downloads (through the API) and wait for it to finish. */
export async function scan(request: APIRequestContext) {
  await request.post('/api/organize/scan', { data: {} })
  await expect
    .poll(async () => (await (await request.get('/api/organize/status')).json()).running, { timeout: 30_000 })
    .toBe(false)
}
