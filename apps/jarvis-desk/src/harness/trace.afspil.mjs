/**
 * Afspiller en optaget server-trace (sse_v2.jsonl) i Chromium gennem produktionsvejen og skriver DOM-frames som i de øvrige målinger.
 *   node trace.afspil.mjs <sse_v2.jsonl> <ingen|code|h80> <ud.json>      (vite --config vite.proeve.config.ts på port 5392)
 */
import { chromium } from 'playwright'
import { readFileSync, writeFileSync } from 'node:fs'
const [, , fil, pace, ud] = process.argv
const frames = readFileSync(fil, 'utf-8').trim().split('\n').flatMap((l) => {
  const r = JSON.parse(l); const m = /^event:\s*(\S+)\ndata:\s*(.+)/s.exec(r.raw)
  return m && m[1] !== 'ping' ? [{ t: r.t, ev: JSON.parse(m[2]) }] : []
})
const t0 = frames[0].t; frames.forEach((f) => { f.t -= t0 })
const b = await chromium.launch(process.env.CH ? { executablePath: process.env.CH } : {})
const p = await b.newPage({ viewport: { width: 900, height: 800 } })
const fejl = []; p.on('pageerror', (e) => fejl.push(String(e).slice(0, 300)))
await p.goto(`${process.env.KONT_URL ?? 'http://localhost:5392/src/harness/kontinuitet.html'}?pace=${pace}&h=420&hist=1200`, { waitUntil: 'networkidle' })
await p.waitForSelector('#scroll')
await p.evaluate((f) => window.__afspil(f), frames)
const dump = await p.evaluate(() => window.__dump())
writeFileSync(ud, JSON.stringify({ meta: { script: 'server-trace', pace }, spec: 'server-trace', ...dump, fejl }))
console.log('frames', dump.frames.length, 'fejl', fejl.length, fejl.slice(0, 2))
await b.close()
