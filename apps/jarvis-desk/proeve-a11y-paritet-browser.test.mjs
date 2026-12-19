// Række 71/74: produktionskomponenter og CSS, uden API eller runtime-state.
// Kør fra apps/jarvis-desk: node --test proeve-a11y-paritet-browser.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { chromium } from 'playwright'
import { createServer } from 'vite'

async function medKatalog(mode, width, maal) {
  const server = await createServer({ mode, server: { host: '127.0.0.1', port: 0, strictPort: true } })
  try {
    await server.listen()
    const browser = await chromium.launch()
    try {
      const page = await browser.newPage({ viewport: { width, height: 900 }, hasTouch: mode === 'web' })
      const errors = []
      page.on('pageerror', error => errors.push(error.message))
      const { port } = server.httpServer.address()
      await page.goto(`http://127.0.0.1:${port}/flade-katalog-proeve.html?alle=1`)
      await page.waitForFunction(() => document.body.dataset.klar === '1')
      assert.equal(await page.locator('body').getAttribute('data-web-build'), String(mode === 'web'))
      const result = await maal(page)
      assert.deepEqual(errors, [])
      return result
    } finally {
      await browser.close()
    }
  } finally {
    await server.close()
  }
}

const typer = ['box', 'callout', 'stats', 'timeline', 'comparison', 'choices', 'control', 'keyvalue', 'progress', 'quote', 'code', 'tabs', 'table', 'chart', 'form', 'tree', 'diff', 'leverance-status', 'location', 'tool', 'html', 'scene']

test('74: Desk og PWA web-mode viser samme tekst og ARIA for alle 22 payloads', async () => {
  async function snapshot(page) {
    const sections = page.locator('section[data-type]')
    assert.deepEqual((await sections.evaluateAll(ss => ss.map(s => s.dataset.type))).sort(), [...typer].sort())
    const result = {}
    for (const section of await sections.all()) {
      const type = await section.getAttribute('data-type')
      const text = await section.innerText()
      const aria = await section.ariaSnapshot()
      assert.ok(text.trim() && aria.trim(), type)
      const box = await section.boundingBox()
      assert.ok(box && box.width > 0 && box.height > 0, type)
      result[type] = { text, aria }
    }
    return result
  }
  const desk = await medKatalog('development', 1280, snapshot)
  const web = await medKatalog('web', 390, snapshot)
  assert.deepEqual(web, desk)
})

test('71: Chromium accessibility-træ, piletaster, Tab, Enter og fokus', async () => {
  await medKatalog('development', 1280, async page => {
    const client = await page.context().newCDPSession(page)
    const { nodes } = await client.send('Accessibility.getFullAXTree')
    const controls = nodes.filter(n => !n.ignored && ['button', 'tab', 'slider', 'combobox', 'switch'].includes(n.role?.value))
    assert.ok(controls.length > 0)
    for (const control of controls) assert.ok(control.name?.value?.trim(), JSON.stringify(control.role))
    const tabs = page.getByRole('tablist', { name: 'Faner' })
    const first = tabs.getByRole('tab', { name: 'Et' })
    const second = tabs.getByRole('tab', { name: 'To' })
    await first.focus()
    await page.keyboard.press('ArrowRight')
    assert.ok(await second.evaluate(e => e === document.activeElement))
    assert.equal(await second.getAttribute('aria-selected'), 'true')
    assert.ok(await page.getByRole('tabpanel', { name: 'To' }).isVisible())
    await page.keyboard.press('Shift+Tab')
    assert.ok(!await tabs.evaluate(e => e.contains(document.activeElement)))
    await page.keyboard.press('Tab')
    assert.ok(await second.evaluate(e => e === document.activeElement))
    await page.getByRole('button', { name: 'Ja', exact: true }).focus()
    await page.keyboard.press('Enter')
    assert.deepEqual(await page.evaluate(() => window.__prompts), ['[fra valgkort] ja tak'])
    const slider = page.getByRole('slider', { name: 'Effekt' })
    await slider.focus()
    await page.keyboard.press('ArrowRight')
    assert.equal(await slider.inputValue(), '45')
    assert.ok(await slider.evaluate(e => e === document.activeElement))
  })
})
