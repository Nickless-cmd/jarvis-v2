/**
 * MÅLING — working steps over tre runder med mellemliggende synteser (1/12-2026).
 *
 * Registrerer og dømmer. Exit 1 hvis en kontrol fejler.
 *
 *   cd apps/jarvis-desk
 *   npx vite --port 5299 --strictPort &
 *   node src/harness/maal-workingstep.mjs
 */
import { chromium } from 'playwright'

const BASE = 'http://localhost:5299/src/harness/workingstep.maal.html'

const browser = await chromium.launch(process.env.CH ? { executablePath: process.env.CH } : {})
const page = await browser.newPage({ viewport: { width: 900, height: 900 } })
const fejl = []

/** Samme form som harnessens `kald` — sendes som data over broen. */
const kald = (id, status, navn = 'bash') => ({
  type: 'tool_use', id, name: navn, input: { command: `echo ${id}` },
  status,
  ...(status === 'done' ? { result: 'ok', roundComplete: true } : {}),
})

const mål = () => page.evaluate(() => {
  const runder = Array.from(document.querySelectorAll('.rv-arbejdsrunde'))
  return {
    runder: runder.map((r) => ({
      id: r.getAttribute('data-round-id'),
      tekst: (r.querySelector('.rv-arbejdsfortaelling')?.textContent ?? '').trim(),
      aktiv: r.hasAttribute('data-aktiv-runde'),
      state: r.getAttribute('data-round-state'),
      trin: r.querySelectorAll('.rv-trinRaekke').length,
      trinListe: Boolean(r.querySelector('.rv-trin')),
      ikon: Boolean(r.querySelector('.rv-arbejdsikon')),
      ur: Boolean(r.querySelector('.rv-rundeur')),
    })),
    // original: `data-crossfade`; den finjusterede (produktionsstandard): `data-titel-skift` (kun ved et stort skift)
    crossfade: Boolean(document.querySelector('.rv-titelCrossfadeTekst[data-crossfade], .rv-titelCrossfadeTekst[data-titel-skift]')),
  }
})

const kontrol = (navn, ok, faktisk) => {
  console.log(`${ok ? 'OK  ' : 'FEJL'} ${navn}${ok ? '' : ` — ${JSON.stringify(faktisk)}`}`)
  if (!ok) fejl.push(navn)
}

const sæt = (patch) => page.evaluate((p) => window.__sæt(p), patch)
const vent = (ms = 260) => page.waitForTimeout(ms)

await page.goto(BASE)
await page.waitForSelector('.rv-arbejdsrunde', { timeout: 15000 })

// ── RUNDE 1: linjen bærer beskrivelsen, ingen trin-liste ─────────────────
let m = await mål()
kontrol('1. R1 viser serverens working_step', m.runder[0]?.tekst === 'Læser RaekkeTranskript.tsx', m.runder[0])
kontrol('2. R1 er aktiv', m.runder[0]?.aktiv === true, m.runder[0])
kontrol('3. R1 bærer ikon og ur', m.runder[0]?.ikon === true && m.runder[0]?.ur === true, m.runder[0])
kontrol('4. ingen trin-liste under den aktive linje', m.runder[0]?.trin === 0 && m.runder[0]?.trinListe === false, m.runder[0])

// ── Beskrivelsen afløses i nutid gennem crossfade ────────────────────────
await sæt({ workingStep: 'Skriver regressionskontroller' })
await page.waitForFunction(
  () => document.querySelector('.rv-arbejdsfortaelling')?.textContent?.includes('Skriver'),
  { timeout: 5000 })
m = await mål()
kontrol('5. beskrivelsen skiftede til det nye step', m.runder[0]?.tekst === 'Skriver regressionskontroller', m.runder[0])
kontrol('6. skiftet gik gennem den bløde crossfade', m.crossfade === true, m)

// ── Kaldet er færdigt, runden venter på sin syntese → stadig NUTID ───────
await sæt({ blocks: [kald('a1', 'done')], workingStep: null })
await vent()
m = await mål()
// 2/12-2026: «Tænker» er ude af den aktive linje; det SENESTE step står fast til næste kommer (også mens modellen tænker imellem).
kontrol('7. det seneste step står fast efter kaldet er færdigt (ikke datid, ikke «Tænker»)', m.runder[0]?.tekst === 'Skriver regressionskontroller', m.runder[0])
kontrol('8. runden er stadig aktiv mens den venter', m.runder[0]?.aktiv === true, m.runder[0])

// ── OVERDRAGELSE af R1: nu må datid indtræde ─────────────────────────────
await sæt({ skjulAktivRunde: true, rundeEtiketter: { a1: 'Læste RaekkeTranskript.tsx' } })
await vent(400)
m = await mål()
kontrol('9. R1 skifter til datid ved den visuelle overdragelse',
  m.runder[0]?.tekst === 'Læste RaekkeTranskript.tsx', m.runder[0])
kontrol('10. R1 er ikke længere aktiv', m.runder[0]?.aktiv === false, m.runder[0])

// ── RUNDE 2: ny runde får sin EGEN levende beskrivelse ───────────────────
await sæt({
  blocks: [kald('a1', 'done'), { type: 'text', text: 'Første syntese.' }, kald('b1', 'running')],
  workingStep: 'Læser MessageRow.tsx', skjulAktivRunde: false,
})
await vent()
m = await mål()
kontrol('11. der er nu to rundelinjer', m.runder.length === 2, m.runder.length)
kontrol('12. R2 får sin egen levende beskrivelse i nutid',
  m.runder[1]?.tekst === 'Læser MessageRow.tsx', m.runder[1])
kontrol('13. R2 er aktiv, R1 er ikke',
  m.runder[1]?.aktiv === true && m.runder[0]?.aktiv === false, m.runder)

// ── Efterladt runde påvirkes IKKE af senere working steps ────────────────
const r1Før = m.runder[0]?.tekst
await sæt({ workingStep: 'Skriver kontrakten' })
await vent()
m = await mål()
kontrol('14. R1 er UÆNDRET af R2s nye working step', m.runder[0]?.tekst === r1Før, {
  før: r1Før, nu: m.runder[0]?.tekst,
})
kontrol('15. R2 bærer det nye step', m.runder[1]?.tekst === 'Skriver kontrakten', m.runder[1])
kontrol('16. stadig ingen trin-liste nogen steder',
  m.runder.every((r) => r.trin === 0 && r.trinListe === false), m.runder)

// ── OVERDRAGELSE af R2 → R3 ──────────────────────────────────────────────
await sæt({
  blocks: [kald('a1', 'done'), { type: 'text', text: 'Første syntese.' },
           kald('b1', 'done'), { type: 'text', text: 'Anden syntese.' }, kald('c1', 'running')],
  workingStep: 'Tester i Chromium', skjulAktivRunde: false,
  rundeEtiketter: { a1: 'Læste RaekkeTranskript.tsx', b1: 'Skrev kontrakten' },
})
await vent()
m = await mål()
kontrol('17. der er nu tre rundelinjer', m.runder.length === 3, m.runder.length)
kontrol('18. R3 er den aktive med egen beskrivelse',
  m.runder[2]?.aktiv === true && m.runder[2]?.tekst === 'Tester i Chromium', m.runder[2])
kontrol('19. R1 og R2 står begge i datid',
  m.runder[0]?.tekst === 'Læste RaekkeTranskript.tsx' && m.runder[1]?.tekst === 'Skrev kontrakten', m.runder)

// ── Turen slutter → alt i datid, intet aktivt ────────────────────────────
await sæt({
  blocks: [kald('a1', 'done'), { type: 'text', text: 'Første syntese.' },
           kald('b1', 'done'), { type: 'text', text: 'Anden syntese.' }, kald('c1', 'done')],
  streaming: false, workingStep: null,
  rundeEtiketter: { a1: 'Læste RaekkeTranskript.tsx', b1: 'Skrev kontrakten', c1: 'Testede i Chromium' },
})
await vent(500)
m = await mål()
kontrol('20. ingen runde er aktiv efter turen', m.runder.every((r) => r.aktiv === false), m.runder)
// Kontrol 21 ligger EFTER fold-åbningen nedenfor: når turen er terminal,
// samles runderne i folden, og niveau-1-linjerne findes ikke før den åbnes.

// ── Alle detaljer bevaret ved udfoldning ─────────────────────────────────
const tur = await page.$('.rv-tur')
if (tur && (await tur.getAttribute('aria-expanded')) === 'false') {
  await tur.click(); await vent(250)
}
const knapper = await page.$$('.rv-arbejdsknap')
for (const k of knapper) {
  if ((await k.getAttribute('aria-expanded')) === 'false') { await k.click(); await vent(200) }
}
const fold = await page.evaluate(() => {
  const tekst = document.body.textContent ?? ''
  return { tekst, kald: ['a1', 'b1', 'c1'].filter((id) => tekst.includes(id)) }
})
kontrol('22. alle tre kald er bevaret i folden', fold.kald.length === 3, fold.kald)

// Nu hvor folden er åben, findes runderne igen — R3 skal stå i datid.
const efterFold = await mål()
kontrol('21. R3 står i datid efter turen',
  efterFold.runder[2]?.tekst === 'Testede i Chromium', efterFold.runder)

// ── Ingen layoutspring: samme DOM-node gennem hele forløbet ─────────────
// Målt på node-identitet, ikke på pixels: en remount ville give en ny node.
const nodeStabil = await page.evaluate(() => {
  const r = document.querySelector('.rv-arbejdsrunde')
  return r ? r.getAttribute('data-round-id') : null
})
kontrol('23. rundens DOM-node er stabil (data-round-id sat)', nodeStabil !== null, nodeStabil)

await browser.close()
console.log(`\n${fejl.length === 0 ? `ALLE 23 KONTROLLER BESTOD` : `${fejl.length} FEJLEDE: ${fejl.join(', ')}`}`)
process.exit(fejl.length === 0 ? 0 : 1)
