// Række 74 (prod-gren): 22 katalog-payloads, innerText + ariaSnapshot.
//  A) Electron: BYGGET dist-electron/main.js, NODE_ENV=production => file://dist/flade-katalog-proeve.html + nonce-CSP (ingen unsafe-inline)
//  B) Web: `vite build --mode web` (+ sw.js) serveret statisk, service worker kontrollerende.
// Forudsætning: npm run build:electron; vite build --config vite.paritet-bygget.config.ts (-> dist/);
//   vite build --mode web --config vite.paritet-bygget.config.ts && node scripts/build-service-worker.mjs (-> dist-web/)
// Kør: Xvfb :99 -extension GLX & DISPLAY=:99 node maal-paritet-prod.mjs
import { chromium, _electron } from 'playwright'
import http from 'node:http'
import { readFileSync, existsSync } from 'node:fs'
import { extname, join } from 'node:path'
import assert from 'node:assert/strict'

const typer = ['box','callout','stats','timeline','comparison','choices','control','keyvalue','progress','quote','code','tabs','table','chart','form','tree','diff','leverance-status','location','tool','html','scene']
const MIME = { '.html':'text/html', '.js':'text/javascript', '.css':'text/css', '.svg':'image/svg+xml', '.json':'application/json', '.webmanifest':'application/manifest+json', '.map':'application/json', '.wasm':'application/wasm' }

async function snapshot(page) {
  const sections = page.locator('section[data-type]')
  assert.deepEqual((await sections.evaluateAll(ss => ss.map(s => s.dataset.type))).sort(), [...typer].sort())
  const r = {}
  for (const s of await sections.all()) {
    const t = await s.getAttribute('data-type')
    r[t] = { text: await s.innerText(), aria: await s.ariaSnapshot() }
    assert.ok(r[t].text.trim() && r[t].aria.trim(), t)
  }
  return r
}

// --- A: Electron med bygget main.js i PROD-grenen (NODE_ENV=production): file://, nonce-CSP uden unsafe-inline, ingen vite dev-server
import { pathToFileURL } from 'node:url'
let desk, deskInfo = {}
const app = await _electron.launch({
  executablePath: 'node_modules/electron/dist/electron',
  args: ['.', '--no-sandbox', '--disable-gpu'],
  env: { ...process.env, NODE_ENV: 'production' },
})
try {
  const page = await app.firstWindow()
  const errors = []; page.on('pageerror', e => errors.push(e.message))
  const csp = []; page.on('console', m => { if (/Content Security Policy|Refused to/i.test(m.text())) csp.push(m.text().slice(0, 300)) })
  await page.addInitScript(() => { window.__viol = []; document.addEventListener('securitypolicyviolation', e => window.__viol.push(e.violatedDirective + ' ' + (e.blockedURI || '').slice(0, 80))) })
  const url = pathToFileURL(join(process.cwd(), 'dist/flade-katalog-proeve.html')).href + '?alle=1'
  await page.goto(url)
  await page.waitForFunction(() => document.body.dataset.klar === '1', null, { timeout: 60000 })
  deskInfo = {
    url: page.url(),
    ua: await page.evaluate(() => navigator.userAgent),
    preload: await page.evaluate(() => Object.keys(window).filter(k => /jarvis|desk/i.test(k))),
    overtraedelserVedIndlaesning: await page.evaluate(() => window.__viol),
    // Prod-CSP-beviser: inline-script skal blokeres (ingen unsafe-inline i script-src), ekstern iframe afvises (frame-src).
    inlineScriptBlokeret: await page.evaluate(() => new Promise(res => {
      document.addEventListener('securitypolicyviolation', e => res(e.violatedDirective), { once: true })
      const sc = document.createElement('script'); sc.textContent = 'window.__inl=1'; document.body.appendChild(sc)
      setTimeout(() => res('ingen-overtraedelse'), 3000)
    })),
    cspAktiv: await page.evaluate(() => new Promise(res => {
      document.addEventListener('securitypolicyviolation', e => res(e.violatedDirective), { once: true })
      const f = document.createElement('iframe'); f.src = 'https://example.com/'; document.body.appendChild(f)
      setTimeout(() => res('ingen-overtraedelse'), 4000)
    })),
    webBuild: await page.locator('body').getAttribute('data-web-build'),
    errors, csp,
  }
  desk = await snapshot(page)
} catch (e) { console.log('DESK-FEJL', e.message.slice(0,800)); process.exitCode = 2 } finally { await app.close().catch(() => {}) }
if (!desk) process.exit(2)

// --- B: web-build + service worker
const rod = 'dist-web'
const srv = http.createServer((q, s) => {
  let p = decodeURIComponent(new URL(q.url, 'http://x').pathname); if (p === '/') p = '/index.html'
  const f = join(rod, p)
  if (!existsSync(f)) { s.writeHead(404); return s.end() }
  s.writeHead(200, { 'content-type': MIME[extname(f)] || 'application/octet-stream', ...(p === '/sw.js' ? { 'service-worker-allowed': '/' } : {}) }); s.end(readFileSync(f))
})
await new Promise(r => srv.listen(0, '127.0.0.1', r))
const base = `http://127.0.0.1:${srv.address().port}`
let web, webInfo = {}
const browser = await chromium.launch({ args: ['--no-sandbox'] })
try {
  const page = await browser.newPage({ viewport: { width: 390, height: 900 }, hasTouch: true })
  const errors = []; page.on('pageerror', e => errors.push(e.message))
  await page.goto(`${base}/flade-katalog-proeve.html?alle=1`)
  await page.evaluate(async () => { await navigator.serviceWorker.register('/sw.js', { scope: '/' }); await navigator.serviceWorker.ready })
  await page.reload()
  await page.waitForFunction(() => document.body.dataset.klar === '1', null, { timeout: 60000 })
  webInfo = {
    ua: await page.evaluate(() => navigator.userAgent),
    swControlled: await page.evaluate(() => !!navigator.serviceWorker.controller),
    swState: await page.evaluate(async () => (await navigator.serviceWorker.getRegistration())?.active?.state),
    webBuild: await page.locator('body').getAttribute('data-web-build'), errors,
  }
  web = await snapshot(page)
} finally { await browser.close(); srv.close() }

const diff = typer.filter(t => JSON.stringify(web[t]) !== JSON.stringify(desk[t]))
const ensText = typer.filter(t => web[t].text === desk[t].text).length
const ensAria = typer.filter(t => web[t].aria === desk[t].aria).length
console.log(JSON.stringify({ deskInfo, webInfo, payloads: typer.length, ensText, ensAria, afvigende: diff }, null, 1))
for (const t of diff) { console.log('--- afvigelse', t); console.log('DESK', JSON.stringify(desk[t]).slice(0, 600)); console.log('WEB ', JSON.stringify(web[t]).slice(0, 600)) }
process.exit(diff.length || webInfo.errors.length || deskInfo.errors.length ? 1 : 0)
