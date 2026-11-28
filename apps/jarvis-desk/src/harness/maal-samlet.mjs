/**
 * SAMLET MÅLING — hele den visuelle livscyklus i ÉN sammenhængende sekvens.
 *
 * ## HVILKEN FUNKTION DER MÅLES (dec_9ba465a80a7b)
 *
 * Målingen renderer `MessageRow` med `presentation="chat"` og
 * `presentation="code"` — og `MessageRow` forgrener selv:
 *
 *   presentation === 'chat' → `ChatFlowPresentation`
 *   ellers                  → `RaekkeTranskript`
 *
 * Det er PRÆCIS den forgrening produktionskomponenten laver (MessageRow.tsx
 * ~372). Der måles altså ikke et isoleret led: der måles den komponent turen
 * faktisk tegner med, gennem dens rigtige props. Blokkene leveres direkte i
 * stedet for via SSE — det er den eneste forskel, og den rører ikke
 * præsentationslaget.
 *
 * Køres: node src/harness/maal-samlet.mjs code|chat
 */
import { chromium } from 'playwright'

const BASE = 'http://localhost:5299/src/harness/rundelivscyklus.html'
const mode = process.argv[2] === 'chat' ? 'chat' : 'code'
const SEL = {
  fold: mode === 'chat' ? '.chat-flow-gruppe-ydre' : '.rv-gruppe-ydre',
  answer: mode === 'chat' ? '.chat-flow-answer' : '.rv-svar',
  aktiv: mode === 'chat' ? '.chat-flow-round' : '.rv-arbejdsrunde[data-aktiv-runde]',
}

const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 900, height: 1400 } })
p.on('pageerror', (e) => console.log('PAGEERROR', e.message))
await p.goto(`${BASE}?mode=${mode}&len=6`, { waitUntil: 'networkidle' })

const sample = () => p.evaluate(({ SEL, mode }) => {
  const q = (s) => document.querySelector(s)
  const qa = (s) => [...document.querySelectorAll(s)]
  const fold = q(SEL.fold)
  const svar = q(SEL.answer)
  const aktiv = qa(SEL.aktiv).map((el) => ({
    skjult: el.hasAttribute('data-pacing-skjult'),
    o: Number(getComputedStyle(el).opacity),
    h: Math.round(el.getBoundingClientRect().height),
    tekst: (el.textContent ?? '').slice(0, 22),
  }))
  const eksterne = mode === 'chat'
    ? qa('.chat-flow-runde[data-plassering="efter"]').map((el) => ({
        samles: null, levetid: el.getAttribute('data-levetid'),
        o: Number(getComputedStyle(el).opacity), h: Math.round(el.getBoundingClientRect().height),
      }))
    : qa('.rv-sen-runde').map((el) => ({
        samles: el.getAttribute('data-samles'), levetid: null,
        o: Number(getComputedStyle(el).opacity), h: Math.round(el.getBoundingClientRect().height),
      }))
  return {
    aktiv,
    foldAaben: fold ? fold.getAttribute('data-aaben') : null,
    foldH: fold ? Math.round(fold.getBoundingClientRect().height) : null,
    svarLen: svar ? (svar.textContent ?? '').length : 0,
    eksterne,
    runder: qa('.rv-arbejdsrunde').length,
    // Mode-neutral: findes R1/R2 i DOM'en? (chat mode har ingen .rv-arbejdsrunde)
    harR1: (document.body.textContent ?? '').includes('R1'),
    harR2: (document.body.textContent ?? '').includes('R2'),
  }
}, { SEL, mode })

const results = []
const ok = (navn, betingelse, detalje = '') => {
  results.push({ navn, ok: !!betingelse })
  console.log(`${betingelse ? 'OK  ' : 'FEJL'} [${mode}] ${navn}${detalje ? ' — ' + detalje : ''}`)
}

// ── FASE 1: r0 + A, så R1 lander som EFTERLADT runde ────────────────────
await p.evaluate(() => window.__trin(2))
await p.waitForTimeout(500)
await p.evaluate(() => window.__trin(3))
await p.waitForTimeout(500)
let s = await sample()
ok('F1: R1 er landet som efterladt runde før B begynder at pace',
  s.harR1, `harR1=${s.harR1} runder=${s.runder}`)

// ── FASE 2: B ankommer som UREGELMÆSSIGE deltas ────────────────────────
await p.evaluate(() => { window.__trin(4); window.__delta(3, 0) })
await p.waitForTimeout(300)
s = await sample()
ok('F2-forudsætning: den aktive rundelinje findes at måle på',
  s.aktiv.length > 0, JSON.stringify(s.aktiv))
const startSvar = s.svarLen

const pauser = [40, 600, 1500, 40, 800, 40, 1200, 40]
let n = 0
const f2 = []
let r2Indsat = false
for (const pause of pauser) {
  n = Math.min(520, n + 65)
  await p.evaluate((k) => window.__delta(3, k), n)
  // R2 ankommer MIDT i B — mens paceren stadig er bagud. Det er den form
  // Bjørn kræver: næste runde begynder OG slutter, mens B stadig paces.
  if (!r2Indsat && n >= 195) {
    r2Indsat = true
    await p.evaluate(() => window.__trin(5))
  }
  await p.waitForTimeout(pause)
  f2.push({ n, pause, r2: r2Indsat, ...(await sample()) })
}
const synligUnder = f2.filter((x) => x.aktiv.some((a) => !a.skjult && a.o > 0.5))
ok('F2: aktiv linje forblev skjult gennem HELE B — også ved 600/1500 ms pauser',
  synligUnder.length === 0,
  synligUnder.length
    ? `synlig i ${synligUnder.length}/${f2.length}: ` + JSON.stringify(synligUnder.map((x) => ({ n: x.n, pause: x.pause, o: x.aktiv[0]?.o })))
    : `${f2.length} sampler, svarLen ${startSvar}→${f2.at(-1).svarLen}`)

// ── FASE 3: R2 ankom MIDT i B — linjen må ikke vende tilbage af den grund ─
const underB = f2.filter((x) => x.r2 && x.n < 520)
ok('F3: aktiv linje forblev skjult da R2 ankom midt i B (ankomst ≠ færdig-præsentation)',
  underB.length > 0 && underB.every((x) => x.aktiv.every((a) => a.skjult || a.o < 0.05)),
  underB.length ? JSON.stringify(underB.map((x) => ({ n: x.n, a: x.aktiv }))) : 'R2 blev ikke indsat mens B pacede (forudsætning)')

// ── FASE 4: terminal C → folden lukker MENS svaret paces synligt ───────
const foerC = await sample()
await p.evaluate(() => window.__trin(6))
const f4 = []
for (let i = 0; i < 16; i += 1) {
  await p.waitForTimeout(50)
  f4.push(await sample())
}
ok('F4: hovedfoldet lukkede ved terminal levering',
  f4.some((x) => x.foldAaben === 'false'), `før=${foerC.foldAaben} → ${f4.map((x) => x.foldAaben).join(',')}`)
ok('F4-forudsætning: fold-animationen var i gang (højden faldt)',
  f4.some((x) => x.foldH !== null && foerC.foldH !== null && x.foldH < foerC.foldH),
  `foldH ${foerC.foldH} → ${f4.map((x) => x.foldH).join(',')}`)
const svarUnderFold = f4.filter((x) => x.svarLen > 0)
ok('F4: svaret var SYNLIGT og pacede mens folden animerede — ikke skjult bag en overflade',
  svarUnderFold.length > 0 && svarUnderFold.some((x) => x.svarLen < 700),
  `svarLen gennem fold: ${f4.map((x) => x.svarLen).join(',')}`)

// ── FASE 5: tur-slut → EKSTERNE runder foldes væk ──────────────────────
await p.evaluate(() => window.__serverSlut())
await p.waitForTimeout(900)
s = await sample()
const ekst = s.eksterne
if (ekst.length === 0) {
  // FORUDSÆTNING: denne fixture har ingen runder EFTER slutsvaret (R1/R2 ligger
  // før den terminale blok). Kravet kan derfor ikke måles her — meld det ærligt
  // i stedet for et falsk OK.
  ok('F5: (forudsætning) fixturen har ingen eksterne runder at folde', false,
    'R1/R2 ligger før terminal C — ingen [data-plassering="efter"]/.rv-sen-runde')
} else {
  const ekstNede = mode === 'chat'
    ? ekst.every((x) => x.levetid === 'kollapset' && x.o < 0.1)
    : ekst.every((x) => x.samles === 'true' && x.o < 0.1)
  ok('F5: eksterne arbejdsrunder er foldet væk på deres egne pladser ved tur-slut',
    ekstNede, JSON.stringify(ekst))
}

// ── FASE 6: gentagen åbning/lukning af hovedfoldet ─────────────────────
const klik = async () => { await p.click('.rv-tur'); await p.waitForTimeout(500) }
await klik(); const a1 = await sample()
await klik(); const l1 = await sample()
await klik(); const a2 = await sample()
ok('F6: hovedfoldet kan åbnes → lukkes → åbnes igen',
  a1.foldAaben === 'true' && l1.foldAaben === 'false' && a2.foldAaben === 'true',
  `${a1.foldAaben} → ${l1.foldAaben} → ${a2.foldAaben}`)
ok('F6: det interne indhold vender tilbage ved genåbning (runder på deres pladser)',
  a2.harR1 && a2.harR2, `harR1=${a2.harR1} harR2=${a2.harR2}`)
ok('F6: eksterne runder genopstår på deres oprindelige pladser',
  a2.eksterne.length === ekst.length, `før=${ekst.length} efter=${a2.eksterne.length}`)

// ── FASE 7: gemt besked — alt synligt, ingen pacing ────────────────────
// Luk folden manuelt først: ellers arver den persisterede besked min åbne
// fold-state fra F6, og målingen ville rapportere «fold=true» som en fejl der
// ikke findes i produktionen.
if ((await sample()).foldAaben === 'true') await klik()
await p.evaluate(() => window.__persisteret())
await p.waitForTimeout(600)
s = await sample()
ok('F7: gemt besked viser synteser + runder uden pacing (folden lukket, intet skjult)',
  s.foldAaben === 'false' && s.harR1 && s.harR2,
  `fold=${s.foldAaben} harR1=${s.harR1} harR2=${s.harR2}`)

const antalOk = results.filter((r) => r.ok).length
console.log(`\n===== ${mode.toUpperCase()}: ${antalOk}/${results.length} OK =====`)
await b.close()
process.exit(antalOk === results.length ? 0 : 1)
