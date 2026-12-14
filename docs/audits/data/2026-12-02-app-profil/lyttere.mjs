import { chromium } from '/tmp/claude-1000/-media-projects-jarvis-v2/3caf21b0-6222-41dc-8efe-b8e50bf7bee8/scratchpad/wt-kandidat/apps/jarvis-desk/node_modules/playwright/index.mjs'
const b = await chromium.connectOverCDP('http://127.0.0.1:9333')
const page = b.contexts().flatMap((c) => c.pages()).find((p) => /index\.html$/.test(p.url()))
const cdp = await page.context().newCDPSession(page)
await cdp.send('Performance.enable')
const m = Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map((x) => [x.name, x.value]))
console.log('JSEventListeners (metrik):', m.JSEventListeners, ' Nodes:', m.Nodes)
// tæl pr. type og pr. element via DevTools' getEventListeners
const r = await cdp.send('Runtime.evaluate', { includeCommandLineAPI: true, returnByValue: true, expression: `(() => {
  const per = {}, perKlasse = {}, perEl = []
  let total = 0
  const alle = [document, window, ...document.querySelectorAll('*')]
  for (const el of alle) {
    let l; try { l = getEventListeners(el) } catch { continue }
    let n = 0
    for (const [t, arr] of Object.entries(l)) { per[t] = (per[t] ?? 0) + arr.length; n += arr.length }
    if (!n) continue
    total += n
    const k = el === document ? '#document' : el === window ? '#window' : (el.tagName.toLowerCase() + '.' + String(el.className?.baseVal ?? el.className).split(/\\s+/).filter(Boolean).slice(0, 2).join('.'))
    perKlasse[k] = (perKlasse[k] ?? 0) + n
    perEl.push(n)
  }
  perEl.sort((a, b) => b - a)
  return { total, elementerMedLyttere: perEl.length, flestPrElement: perEl.slice(0, 5), pr_type: Object.entries(per).sort((a, b) => b[1] - a[1]).slice(0, 14), pr_klasse: Object.entries(perKlasse).sort((a, b) => b[1] - a[1]).slice(0, 14), noder: document.querySelectorAll('*').length }
})()` })
console.log(JSON.stringify(r.result.value, null, 1))
await b.close()
