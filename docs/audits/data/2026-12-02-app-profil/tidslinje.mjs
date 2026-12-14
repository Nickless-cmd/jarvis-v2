/**
 * Optager runtime-hændelser (fetch-tee af SSE-strømmen) og den aktive rundelinjes DOM på ÉT ur i den rigtige Electron-app, og analyserer med
 * `livscyklus.analyse.mjs` (samme dommere som harnessen). Brug: node tidslinje.mjs <ud.json> [maxSek=900]
 */
import { chromium } from '/tmp/claude-1000/-media-projects-jarvis-v2/3caf21b0-6222-41dc-8efe-b8e50bf7bee8/scratchpad/wt-kandidat/apps/jarvis-desk/node_modules/playwright/index.mjs'
import { writeFileSync } from 'node:fs'
const [, , ud, maxS = '900'] = process.argv
const b = await chromium.connectOverCDP('http://127.0.0.1:9333')
const page = b.contexts().flatMap((c) => c.pages()).find((p) => /index\.html$/.test(p.url()))
await page.evaluate(() => {
  if (window.__tlInstalleret) return; window.__tlInstalleret = true
  window.__tl = { log: [], frames: [], t0: performance.now(), tur: false }
  const log = (o) => window.__tl.log.push({ t: performance.now(), ...o })
  // 1) fetch-tee af SSE-strømmen
  const orig = window.fetch.bind(window)
  window.fetch = async (...a) => {
    const res = await orig(...a)
    try {
      const ct = res.headers.get('content-type') || ''
      if (ct.includes('text/event-stream') && res.body) {
        log({ mark: 'tur-start', url: String(a[0]?.url ?? a[0]).slice(0, 80) })
        const c = res.clone(); const r = c.body.getReader(); const d = new TextDecoder(); let buf = ''
        ;(async () => { for (;;) { const { value, done } = await r.read(); if (done) { log({ mark: 'stroem-slut' }); break }
          buf += d.decode(value, { stream: true }); let i
          while ((i = buf.indexOf('\n\n')) >= 0) { const raw = buf.slice(0, i); buf = buf.slice(i + 2)
            let ev = null; for (const l of raw.split('\n')) { if (l.startsWith('data:')) { try { ev = JSON.parse(l.slice(5)) } catch {} } }
            if (!ev) continue
            const rk = ev.round_key ?? ev.content_block?.round_key ?? ev.payload?.round_key ?? null
            if (ev.type === 'content_block_start') log({ kind: 'blok:' + ev.content_block?.type, rk, name: ev.content_block?.name ?? null, idx: ev.index })
            else if (ev.type === 'content_block_delta') { log({ kind: 'delta:' + (ev.delta?.type ?? '?'), idx: ev.index, n: (ev.delta?.text ?? ev.delta?.thinking ?? ev.delta?.partial_json ?? '').length }) }
            else if (ev.type === 'system_event') log({ kind: 'system:' + ev.kind, rk, tool: ev.payload?.tool_id ?? null, status: ev.payload?.status ?? null })
            else if (ev.type === 'message_stop') log({ mark: 'message_stop' })
            else log({ kind: ev.type })
          } } })()
      }
    } catch (e) { log({ kind: 'tee-fejl', fejl: String(e).slice(0, 80) }) }
    return res
  }
  // 2) DOM-sampler pr. billede, kun ved ændring
  let sidste = ''
  const loop = () => {
    const live = [...document.querySelectorAll('.transcript > .msg-block')].at(-1)
    const items = []
    if (live) {
      let n = 0
      for (const el of live.querySelectorAll('.rv-arbejdsrunde, .rv-mellem, .rv-svar-tekst')) {
        n++
        if (el.classList.contains('rv-arbejdsrunde')) items.push({ k: 'runde', id: n, rid: el.getAttribute('data-round-id'), aktiv: el.hasAttribute('data-aktiv-runde'), state: el.getAttribute('data-round-state'), lab: (el.querySelector('.rv-arbejdsfortaelling')?.textContent ?? '').slice(0, 40), h: Math.round(el.getBoundingClientRect().height), ur: Boolean(el.querySelector('.rv-rundeur')), o: Number(getComputedStyle(el).opacity) })
        else items.push({ k: el.classList.contains('rv-mellem') ? 'syntese' : 'svar', id: n, len: (el.textContent ?? '').length })
      }
    }
    const sig = JSON.stringify(items.map((i) => [i.k, i.id, i.aktiv, i.state, i.len, i.h, i.lab]))
    if (sig !== sidste) { sidste = sig; window.__tl.frames.push({ t: performance.now(), items }) }
    requestAnimationFrame(loop)
  }
  requestAnimationFrame(loop)
})
console.log('recorder installeret — send en besked i appen', new Date().toISOString())
const t0 = Date.now(); let set = false
for (;;) {
  await page.waitForTimeout(1500)
  const s = await page.evaluate(() => ({ log: window.__tl.log.length, stop: window.__tl.log.some((l) => l.mark === 'message_stop'), start: window.__tl.log.some((l) => l.mark === 'tur-start'), frames: window.__tl.frames.length })).catch(() => null)
  if (s?.start) set = true
  if (set && s.stop) { await page.waitForTimeout(15000); break }   // 15 s til pacing og fold er landet
  if (Date.now() - t0 > Number(maxS) * 1000) break
}
const d = await page.evaluate(() => ({ t0: window.__tl.log.find((l) => l.mark === 'tur-start')?.t ?? window.__tl.t0, log: window.__tl.log, frames: window.__tl.frames }))
writeFileSync(ud, JSON.stringify(d))
console.log('gemt', d.log.length, 'hændelser,', d.frames.length, 'billeder; tur set:', set)
await b.close()
