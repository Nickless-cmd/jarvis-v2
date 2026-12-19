// Række 74: ægte Electron-renderer (Electron 33) mod PWA-Chromium (web-mode, 390px, touch).
// Afgrænsning: Electron-vinduet er et minimalt skal (ingen main.ts/preload/bridge); det måler
// renderer-paritet for samme 22 katalog-payloads, IKKE hele Desk-klienten.
// Kør: ELECTRON_BIN=/sti/til/electron/dist/electron ELECTRON_APP=/sti/til/app xvfb-run -a node --test proeve-electron-paritet.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { chromium, _electron } from 'playwright'
import { createServer } from 'vite'

const BIN = process.env.ELECTRON_BIN, APP = process.env.ELECTRON_APP
const typer = ['box','callout','stats','timeline','comparison','choices','control','keyvalue','progress','quote','code','tabs','table','chart','form','tree','diff','leverance-status','location','tool','html','scene']

async function snapshot(page) {
  const sections = page.locator('section[data-type]')
  assert.deepEqual((await sections.evaluateAll(ss => ss.map(s => s.dataset.type))).sort(), [...typer].sort())
  const r = {}
  for (const s of await sections.all()) {
    const t = await s.getAttribute('data-type')
    const text = await s.innerText(), aria = await s.ariaSnapshot()
    assert.ok(text.trim() && aria.trim(), t)
    const b = await s.boundingBox(); assert.ok(b && b.width > 0 && b.height > 0, t)
    r[t] = { text, aria }
  }
  return r
}
async function medServer(mode, fn) {
  const server = await createServer({ mode, server: { host: '127.0.0.1', port: 0, strictPort: true } })
  try { await server.listen(); return await fn(`http://127.0.0.1:${server.httpServer.address().port}/flade-katalog-proeve.html?alle=1`) }
  finally { await server.close() }
}

test('74: ægte Electron (development) vs PWA Chromium (web) — samme tekst og ARIA', { skip: !BIN && 'ELECTRON_BIN mangler' }, async () => {
  const desk = await medServer('development', async url => {
    const app = await _electron.launch({ executablePath: BIN, args: [APP, '--no-sandbox'], env: { ...process.env, PARITET_URL: url } })
    try {
      const ua = await app.evaluate(() => globalThis.process.versions.electron)
      assert.ok(ua, 'electron-version')
      const page = await app.firstWindow()
      const errors = []; page.on('pageerror', e => errors.push(e.message))
      await page.waitForFunction(() => document.body.dataset.klar === '1')
      assert.match(await page.evaluate(() => navigator.userAgent), /Electron\//)
      assert.equal(await page.locator('body').getAttribute('data-web-build'), 'false')
      const r = await snapshot(page); assert.deepEqual(errors, []); return r
    } finally { await app.close() }
  })
  const web = await medServer('web', async url => {
    const browser = await chromium.launch()
    try {
      const page = await browser.newPage({ viewport: { width: 390, height: 900 }, hasTouch: true })
      const errors = []; page.on('pageerror', e => errors.push(e.message))
      await page.goto(url); await page.waitForFunction(() => document.body.dataset.klar === '1')
      assert.doesNotMatch(await page.evaluate(() => navigator.userAgent), /Electron\//)
      assert.equal(await page.locator('body').getAttribute('data-web-build'), 'true')
      const r = await snapshot(page); assert.deepEqual(errors, []); return r
    } finally { await browser.close() }
  })
  assert.deepEqual(web, desk)
})
