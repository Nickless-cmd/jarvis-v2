/**
 * MÅLING — den levende arbejdsbeskrivelse i Chromium (1/12-2026).
 *
 * Registrerer og dømmer. Exit 1 hvis en kontrol fejler, så den kan bruges som
 * regressionsvagt og ikke kun som dokumentation.
 *
 * Køres:
 *   cd apps/jarvis-desk
 *   npx vite --port 5299 --strictPort &
 *   node src/harness/maal-workingstep.mjs
 */
import { chromium } from 'playwright'

const BASE = 'http://localhost:5299/src/harness/workingstep.maal.html'

const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 900, height: 800 } })
const fejl = []

const mål = () => page.evaluate(() => {
  const linje = document.querySelector('.rv-arbejdsfortaelling')
  const trin = document.querySelectorAll('.rv-trinRaekke')
  const trinListe = document.querySelector('.rv-trin')
  const crossfade = document.querySelector('.rv-titelCrossfadeTekst[data-crossfade]')
  return {
    tekst: (linje?.textContent ?? '').trim() || null,
    trin: trin.length,
    trinListe: Boolean(trinListe),
    crossfade: Boolean(crossfade),
    aktiv: Boolean(document.querySelector('[data-aktiv-runde]')),
    ikon: Boolean(document.querySelector('.rv-arbejdsikon')),
    ur: Boolean(document.querySelector('.rv-rundeur')),
  }
})

const kontrol = (navn, ok, faktisk) => {
  console.log(`${ok ? 'OK ' : 'FEJL'} ${navn}${ok ? '' : ` — ${JSON.stringify(faktisk)}`}`)
  if (!ok) fejl.push(navn)
}

await page.goto(BASE)
await page.waitForSelector('.rv-arbejdsrunde', { timeout: 15000 })

// ── 1. Linjen bærer beskrivelsen, og der er ingen trin-liste ──────────────
const a = await mål()
kontrol('1. linjen viser serverens working_step', a.tekst === 'Læser RaekkeTranskript.tsx', a)
kontrol('2. ingen trin-rækker under den aktive linje', a.trin === 0, a)
kontrol('3. ingen trin-container i niveau 1', a.trinListe === false, a)
kontrol('4. linjen er aktiv (data-aktiv-runde)', a.aktiv === true, a)
kontrol('5. ikonet er monteret', a.ikon === true, a)
kontrol('6. uret er monteret', a.ur === true, a)

// ── 2. Et nyt working_step afløser det forrige med crossfade ─────────────
await page.evaluate(() => (window).__sætStep('Skriver regressionskontroller'))
await page.waitForFunction(
  () => document.querySelector('.rv-arbejdsfortaelling')?.textContent?.includes('Skriver'),
  { timeout: 5000 })
const b = await mål()
kontrol('7. beskrivelsen skiftede til det nye step', b.tekst === 'Skriver regressionskontroller', b)
kontrol('8. skiftet gik gennem den bløde crossfade', b.crossfade === true, b)

// ── 3. Kaldet er færdigt, men runden afventer sin syntese ────────────────
// `koerer` bliver falsk her (alle kald er `done`), men runden er ikke
// overdraget. Beskrivelsen må derfor IKKE falde til datid.
await page.evaluate(() => {
  const w = window
  w.__sætBlokke([
    { type: 'tool_use', id: 't1', name: 'bash', input: { command: 'echo t1' }, status: 'done', result: 'ok', roundComplete: true },
    { type: 'tool_use', id: 't2', name: 'bash', input: { command: 'echo t2' }, status: 'done', result: 'ok', roundComplete: true },
  ])
  w.__sætStep('Venter på syntesen')
})
await page.waitForTimeout(300)
const c = await mål()
kontrol('9. beskrivelsen bliver i nutid efter kaldet er færdigt', c.tekst === 'Venter på syntesen', c)
kontrol('10. runden er stadig aktiv mens den venter', c.aktiv === true, c)
kontrol('11. stadig ingen trin-liste', c.trin === 0, c)

// ── 4. Turen slutter → beskrivelsen skifter til datid ────────────────────
await page.evaluate(() => (window).__sætStreaming(false))
await page.waitForTimeout(600)
const d = await mål()
kontrol('12. den afsluttede runde bærer datid, ikke working_step', d.tekst !== 'Venter på syntesen', d)
kontrol('13. den afsluttede runde er ikke aktiv', d.aktiv === false, d)

// ── 5. Trinnene er bevaret i folden ──────────────────────────────────────
// Uden streaming er TURENS fold lukket, og så rendres runderne ikke. Åbn den
// først — det er den samme adfærd testene rammer med `aabnTur`.
const tur = await page.$('.rv-tur')
if (tur && (await tur.getAttribute('aria-expanded')) === 'false') {
  await tur.click()
  await page.waitForTimeout(250)
}
const arbejdsKnap = await page.$('.rv-arbejdsknap')
if (arbejdsKnap) {
  await arbejdsKnap.click()
  await page.waitForTimeout(250)
}
const fold = await page.evaluate(() => {
  const detaljer = document.querySelector('.rv-arbejdsdetaljer')
  return {
    fundet: Boolean(document.querySelector('.rv-arbejdsknap')),
    aaben: detaljer ? !detaljer.hasAttribute('hidden') : false,
    tekst: document.body.textContent ?? '',
  }
})
kontrol('14. folden kan åbnes', fold.fundet && fold.aaben, fold)
kontrol('15. begge kald er bevaret i folden',
  fold.tekst.includes('t1') && fold.tekst.includes('t2') && /2 kommandoer/.test(fold.tekst), fold)

await browser.close()
console.log(`\n${fejl.length === 0 ? 'ALLE 15 KONTROLLER BESTOD' : `${fejl.length} FEJLEDE: ${fejl.join(', ')}`}`)
process.exit(fejl.length === 0 ? 0 : 1)
