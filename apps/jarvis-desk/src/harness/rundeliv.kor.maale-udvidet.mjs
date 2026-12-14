/**
 * MÅLING: rundens livscyklus mod dens visuelle fremkomst, med thinking-blokke og runder der afsluttes mekanisk før
 * den foregående syntese er vist. Ingen løsning — kun en optagelse af hvad der sker, med `pace=ingen` som reference
 * (ingen pacing: runtime-livscyklussen uden pacerens projektion).
 *
 *   node rundeliv.kor.mjs <script> <ingen|code|h80|chat> <ud.json>
 *
 * Miljø: KONT_URL (standard http://localhost:5392/src/harness/kontinuitet.html), KONT_H, KONT_HIST, CH.
 * Scripts er data (hændelsesforløb), ikke kode; `traengt`-lignende hurtig levering gør at teksten ligger bag serveren.
 */
import { chromium } from 'playwright'
import { writeFileSync } from 'node:fs'

const hurtig = (ord) => ({ text: { ord, pakOrd: 30, pakMs: 100 } }) // ~190 tegn pr. 100 ms: serveren er langt foran
const tanke = (ms, navn) => ({ thinking: { ms, delta: 12, pakMs: 100, ...(navn ? { navn } : {}) } })
const vaerktoej = (toolMs = 500, extra = {}) => ({ tool: { toolMs, ...extra } })
const finale = { final: { ord: 160, pakOrd: 40, pakMs: 100 } }
export const SCRIPTS = {
  // Tænkning FØR hvert kald (modellen tænker, kalder, skriver en syntese).
  'tanke-foer': [
    tanke(1200),
    vaerktoej(),
    hurtig(110),
    tanke(1200),
    vaerktoej(),
    hurtig(110),
    tanke(1200),
    vaerktoej(),
    hurtig(90),
    tanke(1500),
    finale,
  ],
  // Tænkning MELLEM: efter round_complete, før syntesen.
  'tanke-mellem': [vaerktoej(), tanke(1500), hurtig(110), vaerktoej(), tanke(1500), hurtig(110), vaerktoej(), tanke(1500), hurtig(90), finale],
  // Tænkning mellem en syntese og næste kald (tænkeblokken står EFTER teksten, FØR værktøjskaldet).
  'tanke-efter-tekst': [vaerktoej(), hurtig(110), tanke(2000), vaerktoej(), hurtig(110), tanke(2000), vaerktoej(), hurtig(90), finale],
  // Tænkning efter sidste kald, før slutsvaret.
  'tanke-foer-svar': [vaerktoej(), hurtig(110), vaerktoej(), hurtig(90), tanke(2500), finale],
  // To runder UDEN tekst imellem (rundeidentitet uden syntese som skillelinje).
  'to-runder': [tanke(1000), vaerktoej(600), vaerktoej(600), hurtig(110), vaerktoej(600), tanke(1000), vaerktoej(600), hurtig(90), finale],
  // Runden afsluttes mekanisk mens den foregående syntese stadig rulles ind.
  'mekanisk-foer-visuel': [hurtig(220), vaerktoej(300), hurtig(220), vaerktoej(300), hurtig(160), vaerktoej(300), hurtig(120), finale],
  // Tænkning uden værktøj: tænkning → syntese → tænkning → syntese.
  'kun-tanke': [tanke(1500), hurtig(110), tanke(1500), hurtig(110), finale],
  // Aktiv linje synlig LÆNGE før syntesen ankommer: runden kører 1,5 s (linjen
  // står som aktiv og synlig), derpå syntese med efterslæb. Måler om afviklingen
  // sker ved modtagelse eller ved første synlige tegn.
  'aktiv-foer-syntese': [vaerktoej(1500), hurtig(220), vaerktoej(1500), hurtig(160), finale],
  // EFTERSLÆB mens en runde er aktiv: en stor syntese S0 bygger efterslæb op i
  // paceren, derpå kører R1 (aktiv linje), og S1 ankommer mens paceren stadig er
  // bagud. Måler om R1's linje forlader ved S1's modtagelse eller dens synlighed.
  'efterslaeb-aktiv': [hurtig(400), vaerktoej(1200), hurtig(220), finale],
}

const [, , navn, pace, ud, rkArg] = process.argv // 5. argument `rk` = autoritativ rundeidentitet (se kontinuitet.tsx)
if (!SCRIPTS[navn] || !['ingen', 'code', 'h80', 'chat'].includes(pace) || !ud) {
  console.error('brug: rundeliv.kor.mjs <' + Object.keys(SCRIPTS).join('|') + '> <ingen|code|h80|chat> <ud.json>')
  process.exit(2)
}
const url = process.env.KONT_URL ?? 'http://localhost:5392/src/harness/kontinuitet.html'
const b = await chromium.launch(process.env.CH ? { executablePath: process.env.CH } : {})
const p = await b.newPage({ viewport: { width: 900, height: 800 } })
const fejl = []
p.on('pageerror', (e) => fejl.push(String(e).slice(0, 300)))
await p.goto(`${url}?pace=${pace}${rkArg === 'rk' ? '&rk=1' : ''}&h=${process.env.KONT_H ?? 420}&hist=${process.env.KONT_HIST ?? 1200}`, { waitUntil: 'networkidle' })
await p.waitForSelector('#scroll')
await p.evaluate((s) => window.__spil(s), SCRIPTS[navn])
const dump = await p.evaluate(() => window.__dump())
writeFileSync(ud, JSON.stringify({ meta: { script: navn, pace, rk: rkArg === 'rk', maalt: new Date().toISOString() }, spec: navn, ...dump, fejl }))
console.log(navn, pace, 'frames', dump.frames.length, 'fejl', fejl.length, fejl.slice(0, 2))
await b.close()
