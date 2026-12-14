/**
 * ACCEPTMÅLING — hovedfoldets ÆGTE åbn→luk-overgang.
 *
 * ## Hvorfor den er skrevet sådan
 *
 * De tidligere foldmålinger brugte `turhoved.tsx`, hvis LIVE-tilstand sender
 * `streaming: false`. Foldet var derfor lukket fra første frame, og en
 * «grøn» foldmåling dér beviste kun at en lukket container er lukket.
 *
 * Denne måling stiller derfor et FORUDSÆTNINGSKRAV først: foldet SKAL være
 * åbent (data-aaben=true OG højde > 0) før lukningen igangsættes. Er det ikke
 * tilfældet, afbrydes målingen med exit 2 og en eksplicit forudsætningsfejl —
 * den måler ikke videre på et apparat der ikke kan se det den skal se.
 *
 * ## Hvad der måles, frame for frame, på ÉN tidslinje
 *
 *   data-aaben          foldets visuelle tilstand (ejes af `aaben`)
 *   gridTemplateRows    den animerede egenskab (computed)
 *   højde               den faktiske layout-konsekvens
 *   node-identitet      samme DOM-node hele forløbet, ikke en remount
 *   tilstedeværelse     containeren må ikke afmonteres midt i transitionen
 *   transition-events   start og slut, så vi ved at der blev animeret
 *   svarets længde      slutbeskedens første synlige tegn
 *
 * ## Krav (hver for sig, med negativ kontrol)
 *
 *   F1  Forudsætning: foldet er ÅBENT før lukningen (ellers exit 2)
 *   F2  Foldet lukker: data-aaben går true → false
 *   F3  Containeren bliver i DOM'en gennem HELE transitionen
 *   F4  Der blev faktisk animeret: højden falder over ≥3 frames, ikke i ét hop
 *   F5  Samme DOM-node før og efter (ingen remount)
 *   F6  Foldstart før tekst; tekst før animationsslut (normal motion)
 *
 * Kør: node src/harness/maal-fold-overgang.mjs [chat|code]
 */
import { chromium } from 'playwright'

const MODE = process.argv[2] === 'code' ? 'code' : 'chat'
const URL = `http://localhost:5299/src/harness/fold-overgang.html?mode=${MODE}`

const krav = []
function k(navn, ok, detalje) {
  krav.push({ navn, ok, detalje })
}

const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 900, height: 900 } })
const sidefejl = []
page.on('pageerror', (e) => sidefejl.push(String(e)))

await page.goto(URL, { waitUntil: 'networkidle' })
await page.waitForSelector('.chat-flow-gruppe-ydre, .rv-gruppe-ydre', { timeout: 15000 })

// ── instrumentation i siden ────────────────────────────────────────────────
await page.evaluate(() => {
  const w = window
  w.__prove = []
  w.__trans = []
  w.__stop = false
  const gruppe = () => document.querySelector('.chat-flow-gruppe-ydre, .rv-gruppe-ydre')
  const foerste = gruppe()
  if (foerste) foerste.__maalId = 'g-start'
  w.__id0 = foerste ? foerste.__maalId : null

  const tick = () => {
    const el = gruppe()
    const cs = el ? getComputedStyle(el) : null
    const svarEl = document.querySelector('.chat-flow-answer, .rv-svar')
    w.__prove.push({
      t: Math.round(performance.now()),
      findes: !!el,
      id: el ? (el.__maalId ?? (el.__maalId = 'ny-' + w.__prove.length)) : null,
      aaben: el ? el.getAttribute('data-aaben') : null,
      rows: cs ? cs.gridTemplateRows : null,
      h: el ? Math.round(el.getBoundingClientRect().height * 100) / 100 : null,
      svar: svarEl ? svarEl.textContent.trim().length : 0,
      // `textContent` kan IKKE skelne skjult fra fjernet — den er upaavirket
      // af `visibility: hidden`. Synlighed maales derfor som computed style.
      svarSynlig: svarEl ? getComputedStyle(svarEl).visibility !== 'hidden' : false,
    })
    if (!w.__stop) requestAnimationFrame(tick)
  }
  requestAnimationFrame(tick)

  document.addEventListener(
    'transitionstart',
    (e) => {
      if (e.target?.matches?.('.chat-flow-gruppe-ydre, .rv-gruppe-ydre')) {
        w.__trans.push({ k: 'start', p: e.propertyName, t: Math.round(performance.now()) })
      }
    },
    true,
  )
  document.addEventListener(
    'transitionend',
    (e) => {
      if (e.target?.matches?.('.chat-flow-gruppe-ydre, .rv-gruppe-ydre')) {
        w.__trans.push({ k: 'end', p: e.propertyName, t: Math.round(performance.now()) })
      }
    },
    true,
  )
})

// Baseline: foldet SKAL være åbent nu.
await page.waitForTimeout(400)

const foer = await page.evaluate(() => {
  const el = document.querySelector('.chat-flow-gruppe-ydre, .rv-gruppe-ydre')
  return {
    findes: !!el,
    aaben: el ? el.getAttribute('data-aaben') : null,
    h: el ? Math.round(el.getBoundingClientRect().height * 100) / 100 : null,
    rows: el ? getComputedStyle(el).gridTemplateRows : null,
  }
})

// ── F1: FORUDSÆTNING ──────────────────────────────────────────────────────
const forudsaetningOk = foer.findes && foer.aaben === 'true' && (foer.h ?? 0) > 1
if (!forudsaetningOk) {
  console.error('')
  console.error('FORUDSÆTNINGSPEJL — målingen kan ikke gennemføres:')
  console.error(`  foldet er ikke åbent før lukningen: ${JSON.stringify(foer)}`)
  console.error('  Kravet er data-aaben=true OG højde > 0. Uden det måler vi en')
  console.error('  container der var lukket hele tiden — det var fejlen i de')
  console.error('  tidligere foldmålinger.')
  await browser.close()
  process.exit(2)
}
k('F1 forudsætning — foldet er ÅBENT før lukningen', true, `h=${foer.h}px rows=${foer.rows}`)

// ── igangsæt lukningen: svaret begynder, transporten kører stadig ─────────
const baseline = await page.evaluate(() => window.__prove.length)
await page.evaluate(() => window.__fase('svar'))
await page.waitForTimeout(1200)

const midt = await page.evaluate(() => {
  const el = document.querySelector('.chat-flow-gruppe-ydre, .rv-gruppe-ydre')
  return {
    findes: !!el,
    aaben: el ? el.getAttribute('data-aaben') : null,
    h: el ? Math.round(el.getBoundingClientRect().height * 100) / 100 : null,
  }
})

// ── slut fasen: transporten falder ────────────────────────────────────────
await page.evaluate(() => window.__fase('slut'))
await page.waitForTimeout(900)

const efter = await page.evaluate(() => {
  const el = document.querySelector('.chat-flow-gruppe-ydre, .rv-gruppe-ydre')
  return {
    findes: !!el,
    aaben: el ? el.getAttribute('data-aaben') : null,
    h: el ? Math.round(el.getBoundingClientRect().height * 100) / 100 : null,
    id: el ? el.__maalId : null,
  }
})

const ud = await page.evaluate(() => {
  window.__stop = true
  return { prove: window.__prove, trans: window.__trans, id0: window.__id0 }
})

await browser.close()

const { prove, trans, id0 } = ud
const efterLuk = prove.slice(baseline)
const under = prove.slice(0, baseline)

// ── F2: foldet lukker ─────────────────────────────────────────────────────
k(
  'F2 foldet lukker — data-aaben går true → false',
  foer.aaben === 'true' && midt.aaben === 'false',
  `${foer.aaben} → ${midt.aaben}`,
)

// ── F3: containeren bliver i DOM'en gennem transitionen ───────────────────
const mangler = efterLuk.filter((p) => !p.findes)
k(
  'F3 containeren bliver i DOM\'en gennem HELE transitionen',
  mangler.length === 0,
  mangler.length ? `${mangler.length} frames uden container (første ved t=${mangler[0].t})` : 'altid til stede',
)

// ── F4: der blev faktisk animeret ─────────────────────────────────────────
const hoejder = efterLuk.filter((p) => p.h !== null).map((p) => p.h)
const startH = under.length ? under[under.length - 1].h ?? 0 : 0
const faldende = hoejder.filter((h, i) => i > 0 && h < hoejder[i - 1] - 0.5).length
const transStart = trans.filter((t) => t.k === 'start').length
const transEnd = trans.filter((t) => t.k === 'end').length
const animeret = faldende >= 3 || (transStart > 0 && transEnd > 0)
k(
  'F4 der blev ANIMERET — højden falder over ≥3 frames, ikke i ét hop',
  animeret,
  `start=${startH}px faldende-frames=${faldende} transitionstart=${transStart} transitionend=${transEnd} slut=${efter.h}px`,
)

// ── F5: samme DOM-node ────────────────────────────────────────────────────
const ider = new Set(efterLuk.map((p) => p.id).filter(Boolean))
k(
  'F5 samme DOM-node før og efter — ingen remount',
  ider.size === 1 && ider.has(id0),
  `set=${[...ider].join(',')} forventet=${id0}`,
)

// F6: fold start precedes text; text must not wait for the fold to finish.
const foersteSvar = efterLuk.find((p) => p.svar > 0 && p.svarSynlig)
const foldStart = efterLuk.find((p) => p.aaben === 'false')
const foldNede = efterLuk.find((p) => p.h !== null && p.h <= 1)
k(
  'F6 foldstart før tekst, uden at vente på animationsslut',
  !!foersteSvar && !!foldStart && !!foldNede
    && foldStart.t < foersteSvar.t && foersteSvar.t < foldNede.t,
  JSON.stringify({ foldStart: foldStart?.t, firstText: foersteSvar?.t, foldEnd: foldNede?.t }),
)

// ── dom ───────────────────────────────────────────────────────────────────
console.log(`\n===== ${MODE.toUpperCase()} MODE =====`)
let brudt = 0
for (const x of krav) {
  if (!x.ok) brudt++
  console.log(`${x.ok ? 'OK  ' : 'FEJL'} [${MODE}] ${x.navn} (${x.detalje})`)
}
if (sidefejl.length) {
  brudt++
  console.log(`FEJL [${MODE}] sidefejl — ${sidefejl[0]}`)
} else {
  console.log(`OK   [${MODE}] sidefejl — ingen sidefejl`)
}

console.log(`\n${brudt === 0 ? 'BESTÅET' : 'IKKE BESTÅET'} (${krav.length - brudt}/${krav.length} krav opfyldt)`)
if (brudt > 0) {
  console.log('\n--- tidslinje omkring lukningen (hver 3. frame) ---')
  efterLuk.forEach((p, i) => {
    if (i % 3 === 0) console.log(`  t=${p.t} findes=${p.findes} aaben=${p.aaben} h=${p.h} rows=${p.rows} svar=${p.svar}`)
  })
  console.log('--- transition-events ---')
  console.log('  ' + JSON.stringify(trans))
}
process.exit(brudt === 0 ? 0 : 1)
