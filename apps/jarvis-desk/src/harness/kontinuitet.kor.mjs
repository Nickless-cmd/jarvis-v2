/**
 * Kører ÉN tur gennem kontinuitets-harnessen og skriver de rå data som JSON.
 *
 *   npx vite --port 5391 --strictPort &
 *   node src/harness/kontinuitet.kor.mjs <roeg|kort|lang> <code|chat> <ud.json>
 *
 * Miljø (alle valgfri):
 *   KONT_VIEW  præsentation chat|code (standard code uanset pacing)
 *   KONT_URL   harnessens url            (standard http://localhost:5391/src/harness/kontinuitet.html)
 *   KONT_H     scroll-containerens højde (standard 420 — lavt, så indholdet scroller)
 *   KONT_HIST  historik-afstandsholder   (standard 1200 — Chromiums scroll-anker virker ikke ved scrollTop 0)
 *   CH         sti til en Chromium-binær (standard: Playwrights egen)
 *
 * Exit-kode er 0 uanset hvad der måles. Det er en BASELINE-måling, ikke en accepttest:
 * den erklærer ikke oplevelsen korrekt, den registrerer den. Kun et sammenbrud i selve
 * kørslen (browser, side, timeout) giver exit 1.
 */
import { chromium } from 'playwright'
import { execSync } from 'node:child_process'
import { readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const [, , scenarie, pace, ud] = process.argv

/** Scenarierne er data, ikke kode. `pakOrd`/`pakMs` = ord pr. SSE-delta og ms mellem deltas. */
export const SCENARIER = {
  // Røgtest: to korte runder. Bruges til at tjekke at rørføringen virker, ikke til målinger.
  roeg: { navn: 'roeg', runder: [
    { tool: 'bash', toolMs: 800, latencyMs: 1500, synOrd: 25, pakOrd: 10, pakMs: 500 },
    { tool: 'bash', toolMs: 800, latencyMs: 1500, synOrd: 25, pakOrd: 10, pakMs: 500 }],
    finaleLatencyMs: 1500, finaleOrd: 40, pakOrd: 12, pakMs: 500 },
  // Korte synteser, korte-til-mellemlange værktøjer, varierende serverlatens (som video 1, 1/12-2026).
  kort: { navn: 'kort', runder: [
    { tool: 'bash', toolMs: 500, latencyMs: 8000, synOrd: 22, pakOrd: 22, pakMs: 500 },
    { tool: 'bash', toolMs: 5000, latencyMs: 3000, synOrd: 18, pakOrd: 18, pakMs: 500 },
    { tool: 'bash', toolMs: 700, latencyMs: 3000, synOrd: 25, pakOrd: 13, pakMs: 500 },
    { tool: 'bash', toolMs: 1200, latencyMs: 1500, synOrd: 20, pakOrd: 20, pakMs: 500 },
    { tool: 'bash', toolMs: 600, latencyMs: 2500, synOrd: 30, pakOrd: 15, pakMs: 500 }],
    finaleLatencyMs: 4000, finaleOrd: 140, pakOrd: 15, pakMs: 500 },
  // Lange synteser og lange værktøjer, hurtigere pakker (som video 2, 1/12-2026).
  lang: { navn: 'lang', runder: [
    { tool: 'bash', toolMs: 9000, latencyMs: 2000, synOrd: 120, pakOrd: 12, pakMs: 400 },
    { tool: 'bash', toolMs: 3000, latencyMs: 7000, synOrd: 150, pakOrd: 15, pakMs: 500 },
    { tool: 'bash', toolMs: 1000, latencyMs: 4000, synOrd: 90, pakOrd: 6, pakMs: 150 }],
    finaleLatencyMs: 5000, finaleOrd: 220, pakOrd: 15, pakMs: 500 },
}

// Efterslæb: synteser leveres hurtigere end de vises, så næste værktøjsrække, runde_complete og svaret
// ankommer mens teksten stadig rulles ind — rundelinjer og efterladte runder står altså på skærmen under pacingen.
SCENARIER.traengt = { navn: 'traengt', runder: [
  { tool: 'bash', toolMs: 400, latencyMs: 600, synOrd: 150, pakOrd: 30, pakMs: 100 },
  { tool: 'bash', toolMs: 2500, latencyMs: 400, synOrd: 120, pakOrd: 30, pakMs: 100 },
  { tool: 'bash', toolMs: 400, latencyMs: 300, synOrd: 100, pakOrd: 25, pakMs: 100 },
  { tool: 'bash', toolMs: 600, latencyMs: 300, synOrd: 90, pakOrd: 30, pakMs: 100 }],
  finaleLatencyMs: 500, finaleOrd: 220, pakOrd: 40, pakMs: 100 }

if (!SCENARIER[scenarie] || !['code', 'chat', 'h80'].includes(pace) || !ud) {
  console.error('brug: kontinuitet.kor.mjs <' + Object.keys(SCENARIER).join('|') + '> <code|chat|h80> <ud.json>')
  process.exit(2)
}

const url = new URL(process.env.KONT_URL ?? 'http://localhost:5391/src/harness/kontinuitet.html')
const view = process.env.KONT_VIEW ?? url.searchParams.get('view') ?? 'code'
if (!['chat', 'code'].includes(view)) {
  console.error('KONT_VIEW skal være chat eller code')
  process.exit(2)
}
const H = process.env.KONT_H ?? 420
const HIST = process.env.KONT_HIST ?? 1200
const git = (a) => { try { return execSync(`git ${a}`, { encoding: 'utf-8', cwd: dirname(fileURLToPath(import.meta.url)) }).trim() } catch { return null } }
const pkg = JSON.parse(readFileSync(resolve(dirname(fileURLToPath(import.meta.url)), '../../package.json'), 'utf-8'))

const b = await chromium.launch(process.env.CH ? { executablePath: process.env.CH } : {})
const p = await b.newPage({ viewport: { width: 900, height: 800 } })
const fejl = []
p.on('pageerror', (e) => fejl.push(String(e).slice(0, 300)))
p.on('console', (m) => { if (m.type() === 'error') fejl.push('console: ' + m.text().slice(0, 200)) })
for (const [k, v] of Object.entries({ view, pace, h: H, hist: HIST })) url.searchParams.set(k, String(v))
await p.goto(url.href, { waitUntil: 'networkidle' })
await p.waitForSelector('#scroll')
await p.evaluate((s) => window.__run(s), SCENARIER[scenarie])
const dump = await p.evaluate(() => window.__dump())
const meta = {
  scenarie, view, pace, maalt: new Date().toISOString(),
  commit: git('rev-parse HEAD'), commitDirty: !!git('status --porcelain -- ../'),
  klientVersion: pkg.version, viewport: { h: Number(H), hist: Number(HIST) },
  browser: b.version(),
}
writeFileSync(ud, JSON.stringify({ meta, spec: scenarie, ...dump, fejl }))
console.log(scenarie, pace, 'frames', dump.frames.length, 'log', dump.log.length, 'fejl', fejl.length, fejl.slice(0, 3))
await b.close()
