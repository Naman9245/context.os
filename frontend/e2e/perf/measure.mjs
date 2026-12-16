// F0.9's browser numbers on a big library (10,000 files), in Chrome:
//
//   python backend/scripts/make_big_fixture.py /tmp/big          (once)
//   DATA_DIR=/tmp/big LIBRARY_ROOT=/tmp/big/Library LLM_PROVIDER=none \
//     WATCH_ENABLED=false REMINDERS_ENABLED=false contextos serve --port 8790
//   node e2e/perf/measure.mjs http://127.0.0.1:8790
//
// Prints how long Files takes to open, how soon search results follow the last
// keystroke, and the longest task that blocked the page while scrolling and
// typing. Targets: under 1 s, under 150 ms, none over 100 ms.

import { chromium } from '@playwright/test'

const base = process.argv[2] ?? 'http://127.0.0.1:8790'
const browser = await chromium.launch({ channel: process.env.E2E_CHANNEL ?? 'chrome' })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
await page.addInitScript(() => {
  window.__long = []
  new PerformanceObserver((list) => {
    for (const e of list.getEntries()) window.__long.push({ ms: Math.round(e.duration), at: Math.round(e.startTime) })
  }).observe({ type: 'longtask', buffered: true })
})

const median = (xs) => [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)]
const longest = async (since) =>
  page.evaluate((t) => Math.max(0, ...window.__long.filter((e) => e.at >= t).map((e) => e.ms)), since)
const now = () => page.evaluate(() => performance.now())

await page.goto(`${base}/`)
await page.getByRole('textbox', { name: 'Message Kubo' }).waitFor()

// Open Files from the menu, as a student would: until 10,000 files are counted and drawn.
const opens = []
for (let i = 0; i < 5; i++) {
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Ask Kubo' }).click()
  await page.getByRole('textbox', { name: 'Message Kubo' }).waitFor()
  await page.waitForTimeout(300)
  const ms = await page.evaluate(async () => {
    const start = performance.now()
    document.querySelector('nav a[href="/files"]').click()
    await new Promise((resolve) => {
      const done = () =>
        document.querySelector('[data-testid=file-count]')?.textContent?.startsWith('10,000') &&
        document.querySelectorAll('[data-index]').length > 10
      const watch = new MutationObserver(() => done() && (watch.disconnect(), resolve()))
      watch.observe(document.body, { subtree: true, childList: true, characterData: true })
    })
    return performance.now() - start
  })
  opens.push(Math.round(ms))
}

// Search as you type: from the last keystroke until the list shows that search.
await page.evaluate(() => {
  window.__lastKey = 0
  document.addEventListener('keydown', () => (window.__lastKey = performance.now()), true)
})
const search = page.getByRole('searchbox', { name: 'Search your files' })
const searches = []
for (const word of ['normalization', 'paging', 'deep learning', 'bcs107', 'trees']) {
  await search.fill('')
  await page.locator('[data-testid=file-count][data-showing=""]').waitFor()
  await search.click()
  await page.keyboard.type(word, { delay: 70 })
  const showing = new URLSearchParams({ q: word }).toString()
  const shown = await page.waitForFunction(
    (s) => document.querySelector('[data-testid=file-count]')?.dataset.showing === s && performance.now(),
    showing,
  )
  searches.push(Math.round((await shown.jsonValue()) - (await page.evaluate(() => window.__lastKey))))
}

// Scroll the whole library list, as fast as a flick, and type again.
await search.fill('')
await page.getByTestId('file-count').filter({ hasText: /^10,000/ }).waitFor()
const scrollStart = await now()
for (let i = 0; i < 60; i++) {
  await page.mouse.wheel(0, 1500)
  await page.waitForTimeout(30)
}
await page.waitForTimeout(1500) // let the next pages load and draw
const loaded = await page.evaluate(() => document.querySelectorAll('[data-index]').length)
const scrollLongest = await longest(scrollStart)
await page.evaluate(() => window.scrollTo(0, 0))
const typeStart = await now()
await search.click()
await page.keyboard.type('operating systems notes', { delay: 60 })
await page.waitForTimeout(800)
const typeLongest = await longest(typeStart)

console.log(JSON.stringify({
  openFilesMs: opens,
  openFilesMedian: median(opens),
  searchMs: searches,
  searchMedian: median(searches),
  rowsDrawnAfterScrolling: loaded,
  longestTaskWhileScrollingMs: scrollLongest,
  longestTaskWhileTypingMs: typeLongest,
}, null, 2))
await browser.close()
