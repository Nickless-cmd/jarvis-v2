/** Raekke 49: MAALER i aegte Chromium at logout (stopAllLiveSubscriptions) aborterer et
 *  aktivt SSE-abonnement. Server holder streamen aaben; vi maaler at serveren ser
 *  forbindelsen lukke ('close') efter logout, og IKKE foer. Koerer desk- og mobil-kopien. */
import { chromium } from 'playwright'
import { build } from 'esbuild'
import http from 'node:http'
import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const dir = mkdtempSync(join(tmpdir(), 'r49-'))
const entry = join(dir, 'entry.ts')
const abs = p => new URL(p, import.meta.url).pathname
writeFileSync(entry, `
import * as d from '${abs('./src/lib/widgetLive.ts')}'
import * as dr from '${abs('./src/lib/liveSubscriptions.ts')}'
import * as m from '${abs('../mobile/src/lib/widgetLive.ts')}'
import * as mr from '${abs('../mobile/src/lib/liveSubscriptions.ts')}'
;(window as any).kopier = { desk: [d, dr], mobil: [m, mr] }
`)
const out = join(dir, 'bundle.js')
await build({ entryPoints: [entry], bundle: true, outfile: out, format: 'iife', platform: 'browser', logLevel: 'error' })
const js = (await import('node:fs')).readFileSync(out, 'utf8')

const state = { open: 0, closed: 0, opened: [] }
const srv = http.createServer((req, res) => {
  res.setHeader('Access-Control-Allow-Origin', '*')
  res.setHeader('Access-Control-Allow-Headers', '*')
  if (req.method === 'OPTIONS') { res.writeHead(204); return res.end() }
  if (req.url.startsWith('/widgets/live/')) {
    state.open++; state.opened.push(req.url)
    res.writeHead(200, { 'Content-Type': 'text/event-stream' })
    res.write(': hej\n\n')
    res.on('close', () => { state.closed++ })
    return
  }
  res.writeHead(200, { 'Content-Type': 'text/html' }); res.end('<html><body>r49</body></html>')
})
await new Promise(r => srv.listen(0, '127.0.0.1', r))
const base = `http://127.0.0.1:${srv.address().port}`
const sleep = ms => new Promise(r => setTimeout(r, ms))

const browser = await chromium.launch()
const resultat = {}
let ok = true
for (const navn of ['desk', 'mobil']) {
  state.open = 0; state.closed = 0
  const page = await browser.newPage()
  await page.goto(base + '/')
  await page.addScriptTag({ content: js })
  await page.evaluate(([navn, base]) => {
    const [w, r] = window.kopier[navn]
    window.__r = r; window.__frames = 0
    window.__s = [1, 2].map(i => w.streamWidgetLive({ apiBaseUrl: base, authToken: 't' }, 'kilde' + i, 'inst' + i, () => { window.__frames++ }))
  }, [navn, base])
  await sleep(600)
  const foer = { serverAabne: state.open, serverLukket: state.closed, klientAktive: await page.evaluate(() => window.__r.activeLiveSubscriptionCount()) }
  const antal = await page.evaluate(() => window.__r.stopAllLiveSubscriptions())
  await sleep(600)
  const efter = { serverLukket: state.closed, klientAktive: await page.evaluate(() => window.__r.activeLiveSubscriptionCount()), aborteret: antal }
  const bestaaet = foer.serverAabne === 2 && foer.serverLukket === 0 && foer.klientAktive === 2 && efter.serverLukket === 2 && efter.klientAktive === 0 && antal === 2
  resultat[navn] = { foer, efter, bestaaet }
  ok = ok && bestaaet
  await page.close()
}
await browser.close(); srv.close()
console.log(JSON.stringify(resultat, null, 1))
console.log(ok ? 'R49 BROWSER: BESTAAET' : 'R49 BROWSER: FEJLET')
process.exit(ok ? 0 : 1)
