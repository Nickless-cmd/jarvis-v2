import { chromium } from '/tmp/claude-1000/-media-projects-jarvis-v2/3caf21b0-6222-41dc-8efe-b8e50bf7bee8/scratchpad/wt-kandidat/apps/jarvis-desk/node_modules/playwright/index.mjs'
import { writeFileSync } from 'node:fs'
const MAXS = Number(process.argv[2] ?? 1500)
const b = await chromium.connectOverCDP('http://127.0.0.1:9333')
const page = b.contexts().flatMap((c) => c.pages()).find((p) => /index\.html$/.test(p.url()))
await page.evaluate(() => {
  window.__mm = { haendelser: [], samples: [], t0: performance.now() }
  const tur = () => Boolean(document.querySelector('[data-koerer], .streaming-word-tail, .rv-arbejdsrunde[data-aktiv-runde]'))
  const tael = (n, sel) => { let k = 0; if (n.nodeType !== 1) return 0; if (n.matches?.(sel)) k++; k += n.querySelectorAll?.(sel).length ?? 0; return k }
  new MutationObserver((muts) => {
    let runder = 0, beskeder = 0, fjernetRunder = 0, fjernetBeskeder = 0
    for (const m of muts) { for (const n of m.addedNodes) { runder += tael(n, '.rv-arbejdsrunde'); beskeder += tael(n, '.msg-block') } for (const n of m.removedNodes) { fjernetRunder += tael(n, '.rv-arbejdsrunde'); fjernetBeskeder += tael(n, '.msg-block') } }
    if (runder + beskeder + fjernetRunder + fjernetBeskeder === 0) return
    const rk = document.getAnimations().filter((a) => a.animationName === 'rv-code-runde-ind').length
    window.__mm.haendelser.push({ t: Math.round(performance.now() - window.__mm.t0), tur: tur(), tilfoejetRunder: runder, tilfoejetBeskeder: beskeder, fjernetRunder, fjernetBeskeder, kørendeIndAnimationer: rk, totalRunder: document.querySelectorAll('.rv-arbejdsrunde').length, totalBeskeder: document.querySelectorAll('.transcript > .msg-block').length })
  }).observe(document.body, { childList: true, subtree: true })
  setInterval(() => { window.__mm.samples.push({ t: Math.round(performance.now() - window.__mm.t0), tur: tur(), ind: document.getAnimations().filter((a) => a.animationName === 'rv-code-runde-ind').length, runder: document.querySelectorAll('.rv-arbejdsrunde').length }) }, 500)
})
console.log('observer sat — afventer en tur', new Date().toISOString())
const start = Date.now(); let sidstTur = Date.now(), harSetTur = false
while (Date.now() - start < MAXS * 1000) {
  await page.waitForTimeout(1000)
  const s = await page.evaluate(() => window.__mm.samples.at(-1))
  if (s?.tur) { harSetTur = true; sidstTur = Date.now() }
  if (harSetTur && Date.now() - sidstTur > 12000) break      // turen er slut for 12 s siden: afslut
}
const ud = await page.evaluate(() => window.__mm)
writeFileSync('/tmp/claude-1000/prof/genmontering.json', JSON.stringify(ud))
console.log('gemt:', ud.haendelser.length, 'hændelser,', ud.samples.length, 'samples; set tur:', harSetTur)
await b.close()
