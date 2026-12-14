/**
 * MÅLING — «næste arbejdsrunde begynder OG afsluttes mens den foregående
 * syntese stadig paces» (Bjørn 28/11-2026).
 *
 * Kontrakten der måles, i den rækkefølge Bjørn beskrev den:
 *
 *   aktiv rundelinje fader ud → efterladt runde lander → syntesen paces
 *   færdig → næste aktive rundelinje fader ind
 *
 * Målingen driver SYNTESE-B som deltas, og midt i den ankomst lægges R2 ind
 * (næste runde) — allerede afsluttet. Det er den form der afgør sagen: hvis
 * gaten læser «der kom en ny bloktype» eller «der kom en ny runde» som bevis
 * for at syntesen er færdig, vender linjen tilbage midt i teksten.
 *
 * Fejler med eksplicit forudsætningsfejl hvis den aktive linje ikke findes.
 */
import { chromium } from 'playwright'

const BASE = 'http://localhost:5299/src/harness/rundelivscyklus.html'
const mode = process.argv[2] === 'chat' ? 'chat' : 'code'

const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 900, height: 1000 } })
p.on('pageerror', (e) => console.log('PAGEERROR', e.message))
await p.goto(`${BASE}?mode=${mode}&len=6`, { waitUntil: 'networkidle' })

const sample = () => p.evaluate(() => {
  const kode = [...document.querySelectorAll('.rv-arbejdsrunde')]
  const alle = kode.length ? kode : [...document.querySelectorAll('.chat-flow-activity')]
  const r = alle.map((el) => ({
    skjult: el.hasAttribute('data-pacing-skjult'),
    o: Number(getComputedStyle(el).opacity),
    h: Math.round(el.getBoundingClientRect().height),
    aktiv: el.getAttribute('data-aktiv-runde'),
    tekst: (el.textContent ?? '').slice(0, 28),
  }))
  return { r, svar: (document.querySelector('.rv-svar')?.textContent ?? '').length, alle: alle.map((el, i) => ({ i, skjult: el.hasAttribute('data-pacing-skjult'), aktiv: el.getAttribute('data-aktiv-runde') !== null, o: Number(getComputedStyle(el).opacity) })) }
})

// trin 4 = r0, SYNTESE-A, R1, SYNTESE-B. B klippes til 0 og vokser som deltas.
await p.evaluate(() => { window.__trin(4); window.__delta(3, 0) })
await p.waitForTimeout(500)

const foer = await sample()
if (!foer.r.some((x) => x.aktiv !== null)) {
  console.log(`FORUDSÆTNING FEJL [${mode}]: ingen aktiv rundelinje at måle`)
  await b.close(); process.exit(1)
}

console.log(`===== ${mode.toUpperCase()} — næste runde midt i en syntese der paces =====`)
console.log(`start: ${JSON.stringify(foer.r)}`)

const MÅL = 520
const styk = 40
let n = 0
let r2Indsat = false
const t0 = Date.now()
const log = []

while (n < MÅL) {
  n = Math.min(MÅL, n + styk)
  await p.evaluate((k) => window.__delta(3, k), n)
  // Midt i ankomsten: næste runde lægges ind — den er allerede afsluttet, så
  // den «begynder og slutter» på én gang mens B stadig paces.
  if (!r2Indsat && n >= MÅL / 2) {
    r2Indsat = true
    await p.evaluate(() => window.__trin(5))
  }
  await p.waitForTimeout(110)
  log.push({ t: Date.now() - t0, n, r2: r2Indsat, ...(await sample()) })
}

// Efter sidste delta: pacen skal indhente, og FØRST der må linjen vende tilbage.
for (let i = 0; i < 26; i++) {
  await p.waitForTimeout(60)
  log.push({ t: Date.now() - t0, n, slut: true, ...(await sample()) })
}

console.log('--- tidslinje (t, tegn, R2 inde?, antal linjer, aktiv linje) ---')
for (const x of log) {
  const a = x.r.find((y) => y.aktiv !== null) ?? x.r[0]
  console.log(
    `t=${String(x.t).padStart(4)} n=${String(x.n).padStart(3)} r2=${x.r2 ? 'J' : 'N'} ` +
    `linjer=${x.r.length} | ` +
    (a ? `skjult=${a.skjult ? 'J' : 'N'} o=${a.o.toFixed(2)} h=${a.h} «${a.tekst.trim()}»` : 'ingen-linje'),
  )
}

// ── D1: den AKTIVE linje må ikke være synlig mens B stadig ankommer ──────
//
// Målt 28/11-2026: her faldt jeg tilbage på `x.r[0]` når ingen linje havde
// `data-aktiv-runde`, og målte derfor den EFTERLADTE runde — hvis landing er
// præcis det kontrakten kræver. Det er samme fejlklasse som resten af dagen:
// apparatet målte noget andet end det det påstod. Checken kræver nu eksplicit
// en linje med `aktiv=true`.
const underVekst = log.filter((x) => !x.slut)
const aktiveSynlige = []
for (const x of underVekst) {
  for (const l of x.alle) {
    if (l.aktiv && l.o > 0.05) aktiveSynlige.push({ t: x.t, n: x.n, o: l.o, r2: x.r2 })
  }
}
console.log()
if (aktiveSynlige.length === 0) {
  console.log(`OK [${mode}] D1 — den AKTIVE linje var skjult gennem hele B (R2 inklusive)`)
} else {
  console.log(`FEJL [${mode}] D1 — den aktive linje var synlig ${aktiveSynlige.length} frames mens B blev pacet: ${JSON.stringify(aktiveSynlige.slice(0, 3))}`)
}

// ── D1b: den EFTERLADTE runde SKAL lande (ellers er D1 opfyldt ved at skjule alt)
const efterladtSynlig = underVekst.some((x) => x.alle.some((l) => !l.aktiv && l.o > 0.9))
console.log(efterladtSynlig
  ? `OK [${mode}] D1b — den efterladte runde landede synligt paa sin plads`
  : `FEJL [${mode}] D1b — ingen efterladt runde blev synlig; saa er D1 tom`)

// ── D2: den aktive linje SKAL vende tilbage naar pacen er slut ────────────
const slutFrames = log.filter((x) => x.slut)
const aktivTilbage = slutFrames.filter((x) => x.alle.some((l) => l.aktiv && l.o > 0.9))
if (aktivTilbage.length > 0) {
  console.log(`OK [${mode}] D2 — den aktive linje vendte tilbage da pacen var slut (${aktivTilbage.length} frames)`)
} else {
  console.log(`FEJL [${mode}] D2 — den aktive linje kom ikke tilbage: ${JSON.stringify(slutFrames.slice(-1))}`)
}

// ── D3: R2 skal staa som sin EGEN linje, ikke smelte ind i R1 ────────────
const efterR2 = log.filter((x) => x.r2)
const maxLinjer = Math.max(...efterR2.map((x) => x.alle.length), 0)
console.log(maxLinjer >= 2
  ? `OK [${mode}] D3 — R2 staar som egen linje (${maxLinjer} rundelinjer)`
  : `FEJL [${mode}] D3 — R2 blev ikke en egen linje (maks ${maxLinjer})`)

await b.close()
