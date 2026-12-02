import { chromium } from '/tmp/claude-1000/-media-projects-jarvis-v2/3caf21b0-6222-41dc-8efe-b8e50bf7bee8/scratchpad/wt-kandidat/apps/jarvis-desk/node_modules/playwright/index.mjs'
import { PNG } from '/tmp/claude-1000/-media-projects-jarvis-v2/3caf21b0-6222-41dc-8efe-b8e50bf7bee8/scratchpad/wt-kandidat/apps/jarvis-desk/node_modules/pngjs/lib/png.js'
import { writeFileSync } from 'node:fs'
const b = await chromium.connectOverCDP('http://127.0.0.1:9333')
const page = b.contexts().flatMap((c) => c.pages()).find((p) => /index\.html$/.test(p.url()))
const cdp = await page.context().newCDPSession(page)
console.log('armeret — afventer en aktiv rundelinje', new Date().toISOString())
const sel = '.rv-arbejdsrunde[data-aktiv-runde] .rv-titelGlidInd'
let har = false
for (let i = 0; i < 3000 && !har; i++) { har = await page.evaluate((s) => Boolean(document.querySelector(s + ' > .shimmer-v')), sel).catch(() => false); if (!har) await page.waitForTimeout(500) }
if (!har) { console.log('ingen aktiv linje set'); process.exit(2) }
console.log('aktiv linje med lyskopi set', new Date().toISOString())
const info = await page.evaluate((s) => { const t = document.querySelector(s); const v = t.querySelector('.shimmer-v'); const i = t.querySelector('.shimmer-i'); const cv = getComputedStyle(v), ci = getComputedStyle(i); return { tekst: t.textContent, dataT: i.getAttribute('data-t'), vBredde: cv.width, vAnim: cv.animationName, iBredde: ci.width, iAnim: ci.animationName, tBredde: t.getBoundingClientRect().width } }, sel)
console.log('INFO', JSON.stringify(info))
const bb = () => page.evaluate((s) => { const r = document.querySelector(s)?.getBoundingClientRect(); return r ? { x: r.x, y: r.y - 2, w: r.width, h: r.height + 4 } : null }, sel)
const skud = async () => { const c = await bb(); if (!c) return null; return PNG.sync.read(Buffer.from((await cdp.send('Page.captureScreenshot', { clip: { x: c.x, y: c.y, width: c.w, height: c.h, scale: 1 } })).data, 'base64')) }
// basis: uden lyskopien
const h = await page.addStyleTag({ content: '.shimmer-v { display: none !important; }' }); await page.waitForTimeout(200)
const basis = await skud(); await h.evaluate((e) => e.remove()); await page.waitForTimeout(200)
const erTekst = (x, y) => { for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) { const X = x + dx, Y = y + dy; if (X < 0 || Y < 0 || X >= basis.width || Y >= basis.height) continue; if (basis.data[(Y * basis.width + X) * 4] > 60) return true } return false }
let lyse = 0, udenfor = 0, mx = 0, n = 0
for (let q = 0; q < 50; q++) {
  const png = await skud(); if (!png || png.width !== basis.width || png.height !== basis.height) { await page.waitForTimeout(100); continue }
  n++; let l = 0
  for (let y = 0; y < png.height; y++) for (let x = 0; x < png.width; x++) { const k = (y * png.width + x) * 4; if (png.data[k] > 200 && png.data[k + 1] > 215) { l++; lyse++; if (!erTekst(x, y)) udenfor++ } }
  if (l > mx) { mx = l; writeFileSync('/tmp/claude-1000/prof/aktiv2-max.png', PNG.sync.write(png)) }
  await page.waitForTimeout(90)
}
console.log('billeder:', n, ' lyse pixels i alt:', lyse, ' UDEN FOR glyffer:', udenfor, ' maks pr. billede:', mx)
console.log(udenfor === 0 && lyse > 30 ? 'BESTÅET: højlyset står kun på glyffer' : 'IKKE BESTÅET')
await b.close()
