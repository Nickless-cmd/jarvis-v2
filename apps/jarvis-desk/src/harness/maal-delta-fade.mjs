/**
 * MÅLING — den aktive rundelinjes fade gennem en syntese der ankommer som DELTAS.
 *
 * Harnessen leverede før syntesen som én færdig blok, så paceren kørte én gang
 * og gaten faldt præcis ved afslutning. Serveren sender deltas: paceren indhenter
 * i pausen mellem dem. Denne måling driver ankomsten som serveren gør og sampler
 * den aktive rundelinje hvert 30 ms.
 *
 * Fejler med eksplicit forudsætningsfejl hvis den aktive linje ikke findes eller
 * syntesen ikke bliver pacet — ellers måler vi en verden der ikke findes.
 */
import { chromium } from 'playwright'

const BASE = 'http://localhost:5299/src/harness/rundelivscyklus.html'
const mode = process.argv[2] === 'chat' ? 'chat' : 'code'

const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 900, height: 900 } })
p.on('pageerror', (e) => console.log('PAGEERROR', e.message))
await p.goto(`${BASE}?mode=${mode}&len=6`, { waitUntil: 'networkidle' })

const sample = () => p.evaluate(() => {
  // Code mode tegner rundelinjen som `.rv-arbejdsrunde`; chat mode tegner den
  // som `.chat-flow-activity`. Begge bærer `data-pacing-skjult` når gaten
  // holder, så målingen vælger den der findes i den kørende mode.
  const kode = [...document.querySelectorAll('.rv-arbejdsrunde')]
  const aktive = kode.length ? kode : [...document.querySelectorAll('.chat-flow-activity')]
  const r = aktive.map((el) => ({
    skjult: el.hasAttribute('data-pacing-skjult'),
    o: Number(getComputedStyle(el).opacity),
    h: Math.round(el.getBoundingClientRect().height),
    aktiv: el.getAttribute('data-aktiv-runde'),
    cls: el.className,
  }))
  const tekst = (document.querySelector('.rv-svar')?.textContent ?? '').length
  const alt = (document.body.textContent ?? '').length
  return { r, tekst, alt }
})

// TRIN 4 = r0, A, R1, B — B er den syntese der skal paces.
// Vi klipper B til 0 og lader den vokse som serveren gør.
await p.evaluate(() => { window.__trin(4); window.__delta(3, 0) })
await p.waitForTimeout(400)

const foer = await sample()
if (!foer.r.some((x) => x.aktiv !== null)) {
  console.log(`FORUDSÆTNING FEJL [${mode}]: ingen aktiv rundelinje at måle`)
  await b.close(); process.exit(1)
}
if (foer.alt === 0) {
  console.log(`FORUDSÆTNING FEJL [${mode}]: ingen indhold i DOM'en`)
  await b.close(); process.exit(1)
}

console.log(`===== ${mode.toUpperCase()} — syntese B ankommer som deltas =====`)
console.log(`start: ${JSON.stringify(foer)}`)

const MÅL = 560
const styk = 40
let n = 0
const t0 = Date.now()
const log = []
while (n < MÅL) {
  n = Math.min(MÅL, n + styk)
  await p.evaluate((k) => window.__delta(3, k), n)
  // Pause mellem deltas — det er her paceren indhenter og gaten kan slippe.
  await p.waitForTimeout(120)
  const s = await sample()
  log.push({ t: Date.now() - t0, n, ...s })
}

// Efter sidste delta: lad paceren indhente og se om linjen kommer tilbage.
for (let i = 0; i < 20; i++) {
  await p.waitForTimeout(60)
  const s = await sample()
  log.push({ t: Date.now() - t0, n, slut: true, ...s })
}

console.log('--- tidslinje (t, tegn sendt, aktiv linje, tekst i svar) ---')
for (const x of log) {
  const a = x.r.find((y) => y.aktiv !== null) ?? x.r[0]
  console.log(
    `t=${String(x.t).padStart(4)} n=${String(x.n).padStart(3)} | ` +
    (a ? `skjult=${a.skjult ? 'J' : 'N'} o=${a.o.toFixed(2)} h=${a.h}` : 'ingen-linje') +
    ` | alt=${x.alt}`,
  )
}

// ── DOM ────────────────────────────────────────────────────────────────
// Gaten skal holde gennem HELE syntesen. Fade-UD er den korrekte animation og
// må ikke tælle som en fejl — det er en GENOPTRÆDEN der er fejlen: opacity der
// stiger igen efter linjen er blevet skjult, mens teksten stadig ankommer.
const underVekst = log.filter((x) => !x.slut)
const op = (x) => {
  const a = x.r.find((y) => y.aktiv !== null) ?? x.r[0]
  return a ? a.o : 0
}
let skjultNaaet = false
const genopstaaet = []
let forrigeO = 1
for (const x of underVekst) {
  const o = op(x)
  if (o <= 0.05) skjultNaaet = true
  else if (skjultNaaet && o > forrigeO + 0.05) genopstaaet.push({ t: x.t, n: x.n, o })
  forrigeO = o
}
console.log()
if (genopstaaet.length === 0) {
  console.log(`OK [${mode}] D1 — rundelinjen genopstod ALDRIG mens syntesen skrev`)
} else {
  console.log(
    `FEJL [${mode}] D1 — rundelinjen genopstod i ${genopstaaet.length} frames ` +
    `MENS syntesen skrev. Første: ${JSON.stringify(genopstaaet[0])}`,
  )
}
const sidste = log[log.length - 1]
const aSidst = sidste.r.find((y) => y.aktiv !== null) ?? sidste.r[0]
console.log(`sidste frame: ${JSON.stringify(aSidst)}`)

// ── MODPRØVE: kommer linjen tilbage når den NÆSTE runde ankommer? ───────
// Uden denne kontrol er «usynlig hele tiden» også et gyldigt udfald, og så
// har rettelsen blot skjult linjen permanent i stedet for at time den.
await p.evaluate(() => window.__trin(5))
await p.waitForTimeout(900)
const efter = await sample()
const aEfter = efter.r.find((y) => y.aktiv !== null) ?? efter.r[0]
console.log(`efter næste runde (trin 5): ${JSON.stringify(aEfter)}`)
if (aEfter && !aEfter.skjult && aEfter.o > 0.9) {
  console.log(`OK [${mode}] D2 — linjen vender tilbage når næste runde ankommer`)
} else {
  console.log(`FEJL [${mode}] D2 — linjen kom ikke tilbage efter syntesen: ${JSON.stringify(aEfter)}`)
}

await b.close()
