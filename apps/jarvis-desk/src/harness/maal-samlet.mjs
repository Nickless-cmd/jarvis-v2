/**
 * SAMLET MÅLING — hele den visuelle livscyklus, målt mod den godkendte demo.
 *
 * ## Kontrakten (læst ordret i ~/Hentet/jarvis-livscyklus.html)
 *
 * Demoens `cycle()` gør fire ting pr. runde, i denne rækkefølge:
 *
 *   hide()   → den aktive rundelinje fader ud (260 ms, opacity → 0)
 *   round()  → den EFTERLADTE runde lander som en synlig række på sin plads
 *   text()   → syntesen paces ord for ord, mens den aktive linje er skjult
 *   show()   → den aktive linje fader ind igen med NÆSTE etiket
 *
 * Efter den terminale leverance bliver R3/C/R4/D stående synlige på deres
 * kronologiske pladser, og foldes først væk ved tur-slut. Ved genåbning
 * genopstår både de interne og de eksterne runder på deres oprindelige pladser.
 *
 * ## Hvad «synlig» betyder her (rettet 28/11-2026, anden gang)
 *
 * Første udgave brugte `document.body.textContent` og `svarLen`. Det er ikke
 * bevis: en node kan stå i DOM'en med opacity 0, visibility hidden, nul højde
 * eller være klippet væk af en forfader — og textContent ser den alligevel.
 *
 * Anden udgave læste elementets EGEN opacity og geometri. Det var stadig ikke
 * nok: en rundelinje inde i en fold med `grid-template-rows: 0fr` har stadig
 * o=1 og h=25 — det er FORFADEREN der klipper den væk. Målt 28/11-2026: den
 * fejl gjorde F8 falsk grøn i code mode.
 *
 * Tredje udgave (denne) ganger opacity gennem HELE forfaderkæden og kræver at
 * ingen forfader klipper elementet væk (`overflow` ≠ visible + nul geometri).
 *
 * ## Negative kontroller
 *
 * Et apparat der ikke kan fejle, beviser intet. `negativKontrol()` muterer en
 * kendt synlig node på fem måder — opacity 0, visibility hidden, egen nulhøjde,
 * FORFADER-KLIPNING og udskubning af viewport — og kræver at `synlig()` siger
 * nej til dem alle. Består den ikke, afbryder scriptet med exit 2.
 *
 * ## Forudsætninger
 *
 * Hver kontrol har en eksplicit forudsætning, og forudsætningen er selv en
 * kontrol: er den falsk, fejler målingen. En kontrol kan ikke bestå på at dens
 * input var tomt (`0 === 0`).
 *
 * Køres: node src/harness/maal-samlet.mjs code|chat
 */
import { chromium } from 'playwright'

const BASE = 'http://localhost:5299/src/harness/rundelivscyklus.html'
const mode = process.argv[2] === 'chat' ? 'chat' : 'code'

// ── Mode-specifikke selectors (målt i DOM'en, ikke gættet) ──────────────
// Chat mode tegner IKKE separate runde-elementer inde i hovedet under turen:
// den viser én levende syntese + én rundelinje. De interne runder findes først
// i arbejdsdetaljerne når turen er slut. Code mode tegner hver runde.
const SEL = mode === 'chat' ? {
  fold: '.chat-flow-gruppe-ydre',
  answer: '.chat-flow-answer',
  aktiv: '.chat-flow-round',
  internRunde: '.chat-flow-work-details .rv-arbejdsrunde',
  internSyntese: '.chat-flow-live-synthesis',
  eksternRunde: '.chat-flow-runde[data-plassering="efter"]',
  eksternSyntese: '.chat-flow-answer-text',
  svarOrd: '.streaming-word-settled',
  toggle: '.rv-tur',
} : {
  fold: '.rv-gruppe-ydre',
  answer: '.rv-svar',
  aktiv: '.rv-arbejdsrunde[data-aktiv-runde]',
  internRunde: '.rv-gruppe-ydre .rv-arbejdsrunde',
  internSyntese: '.rv-gruppe-ydre .rv-mellem',
  eksternRunde: '.rv-sen-runde',
  eksternSyntese: '.rv-svar .rv-mellem, .rv-svar-tekst',
  svarOrd: '.rv-svar-tekst',
  toggle: '.rv-tur',
}

const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 900, height: 1800 } })
p.on('pageerror', (e) => console.log('PAGEERROR', e.message))
await p.goto(`${BASE}?mode=${mode}&len=20`, { waitUntil: 'networkidle' })

// ── Den ene sandhed om «synlig» ─────────────────────────────────────────
await p.evaluate(() => {
  window.__synlig = (el) => {
    if (!el || !el.isConnected) return { findes: false, synlig: false }
    const r = el.getBoundingClientRect()
    const cs = getComputedStyle(el)
    // Gang opacity gennem hele kæden, og find ud af om en forfader klipper.
    let op = 1, vis = cs.visibility, disp = cs.display, klippet = false
    for (let n = el; n && n !== document.documentElement; n = n.parentElement) {
      const s = getComputedStyle(n)
      op *= Number(s.opacity)
      if (s.visibility === 'hidden') vis = 'hidden'
      if (s.display === 'none') disp = 'none'
      const nr = n.getBoundingClientRect()
      if (s.overflow !== 'visible' && (nr.height < 1 || nr.width < 1)) klippet = true
    }
    const iViewport = r.bottom > 0 && r.top < window.innerHeight && r.right > 0 && r.left < window.innerWidth
    const harPlads = r.height > 1 && r.width > 1 && !klippet
    const malet = op > 0.05 && vis !== 'hidden' && disp !== 'none'
    return {
      findes: true, synlig: harPlads && malet && iViewport,
      o: Number(op.toFixed(2)), h: Math.round(r.height), top: Math.round(r.top),
      klippet, vis, disp,
    }
  }
  window.__alle = (sel) => [...document.querySelectorAll(sel)].map((el) => ({
    ...window.__synlig(el), tekst: (el.textContent ?? '').trim().slice(0, 24),
  }))
})

const sample = () => p.evaluate((SEL) => {
  const q = (s) => document.querySelector(s)
  const fold = q(SEL.fold)
  return {
    foldAaben: fold ? fold.getAttribute('data-aaben') : null,
    fold: window.__synlig(fold),
    svar: window.__synlig(q(SEL.answer)),
    aktiv: window.__alle(SEL.aktiv),
    interneRunder: window.__alle(SEL.internRunde),
    interneSynteser: window.__alle(SEL.internSyntese),
    eksterneRunder: window.__alle(SEL.eksternRunde).map((x, i) => ({
      ...x,
      // Rækkefølge måles på den STABILE nøgle, ikke på teksten: en kørende runde
      // bærer et levende sekundtal («Kørte R40sKørte R4»), så et regex på
      // textContent gav «40» i stedet for «4» og meldte en ombytning der ikke
      // var der (målt 29/11-2026).
      noegle: document.querySelectorAll(SEL.eksternRunde)[i]?.getAttribute('data-noegle') ?? null,
      levetid: document.querySelectorAll(SEL.eksternRunde)[i]?.getAttribute('data-levetid') ?? null,
      samles: document.querySelectorAll(SEL.eksternRunde)[i]?.getAttribute('data-samles') ?? null,
    })),
    eksterneSynteser: window.__alle(SEL.eksternSyntese),
    ord: window.__alle(SEL.svarOrd).filter((x) => x.synlig).length,
    // Vækst måles som mængden af MALET tekst i svaret. Synligheden er målt
    // separat (geometri+opacity); dette tal siger kun HVOR MEGET der er vist.
    svarTegn: (document.querySelector(SEL.answer)?.textContent ?? '').trim().length,
    // MÅLT 29/11-2026: `ord` tæller ord i den AKTUELLE syntese, så tælleren
    // nulstilles når en ny syntese tager over — kurven faldt 347 → 137 midt i
    // fold-animationen og blev læst som «svaret skrumpede». Det er et
    // tæller-skift, ikke et synligt tab. Dette felt tæller i stedet ALT malet
    // tekst i svarscontaineren, som ikke nulstilles ved syntese-skift.
    svarTegnSamlet: (() => {
      const el = document.querySelector(SEL.answer)
      if (!el) return 0
      let n = 0
      for (const node of el.querySelectorAll('*')) {
        if (node.children.length === 0 && window.__synlig(node).synlig) n += (node.textContent ?? '').trim().length
      }
      return n
    })(),
  }
}, SEL)

const results = []
const ok = (navn, betingelse, detalje = '') => {
  results.push({ navn, ok: !!betingelse })
  console.log(`${betingelse ? 'OK  ' : 'FEJL'} [${mode}] ${navn}${detalje ? ' — ' + detalje : ''}`)
}
// Tredje kategori, med vilje: en kontrol der ikke KAN gælde i denne mode er
// hverken grøn eller rød. Uden den blev en ugyldig måling rapporteret som en
// fejl i koden — og en fremtidig læser ville «rette» produktionen efter den.
const ikkeGaeldende = (navn, grund) => {
  results.push({ navn, ok: null })
  console.log(`N/A  [${mode}] ${navn} — ${grund}`)
}

// ── N0: NEGATIVE KONTROLLER ────────────────────────────────────────────
// Fem mutationer af en kendt synlig node. Apparatet SKAL sige nej til alle.
// Fixturen skal have SYNLIGT INDHOLD først: ved trin 0 er siden tom, og så
// findes der intet at mutere — kontrollen ville fejle på sin egen forudsætning
// i stedet for på apparatet. Målt 28/11-2026.
await p.evaluate(() => window.__trin(2))
await p.waitForTimeout(1500)
const neg = await p.evaluate(() => {
  // Et HTML-blad-element — ikke et SVG-barn. Målt 28/11-2026: første udgave
  // valgte et `<rect>` inde i et ikon, hvor `top:-5000px` ikke flytter noget
  // (SVG-positionering styres af x/y, ikke CSS top). Kontrollen fangede det
  // selv — men ved at vælge et element mutationen kan ramme, måler den noget.
  const el = [...document.querySelectorAll('#root *')].find((x) =>
    window.__synlig(x).synlig && x.children.length === 0 && !x.closest('svg'))
  if (!el) return { kunne: false, grund: 'intet synligt HTML-blad-element' }
  const foer = window.__synlig(el)
  const gemt = el.getAttribute('style') ?? ''
  const proev = (css) => {
    el.setAttribute('style', gemt + ';' + css)
    const s = window.__synlig(el)
    el.setAttribute('style', gemt)
    return s.synlig
  }
  // Forfader-klipning: læg elementet i en beholder med nul højde + overflow hidden.
  const foraeldre = el.parentElement
  const naesteSøskende = el.nextSibling
  const kasse = document.createElement('div')
  kasse.setAttribute('style', 'height:0;overflow:hidden')
  foraeldre.insertBefore(kasse, el)
  kasse.appendChild(el)
  const klippetSynlig = window.__synlig(el).synlig
  foraeldre.insertBefore(el, naesteSøskende)
  kasse.remove()
  // Udskubning af viewport.
  const udskudtSynlig = proev('position:absolute;top:-5000px')
  return {
    kunne: true, foerSynlig: foer.synlig, foerH: foer.h,
    opacityNul: proev('opacity:0'),
    visibilitySkjult: proev('visibility:hidden'),
    nulHoejde: proev('display:block;height:0;overflow:hidden'),
    forfaderKlippet: klippetSynlig,
    udenforViewport: udskudtSynlig,
  }
})
const negOk = neg.kunne && neg.foerSynlig
  && neg.opacityNul === false && neg.visibilitySkjult === false
  && neg.nulHoejde === false && neg.forfaderKlippet === false && neg.udenforViewport === false
ok('N0: apparatet fanger ALLE fem usynlighedsformer (opacity, visibility, nulhøjde, forfader-klip, viewport)',
  negOk, JSON.stringify(neg))
if (!negOk) {
  console.log('\n===== AFBRUDT: apparatet bestod ikke sine egne negative kontroller =====')
  await b.close()
  process.exit(2)
}

// ── F1: A paces → R1 lander som SYNLIG afsluttet række ─────────────────
await p.evaluate(() => window.__trin(2))
await p.waitForTimeout(1500)
await p.evaluate(() => window.__trin(3))
let s
let r1Ventet = 0
for (let i = 0; i < 100; i += 1) {
  await p.waitForTimeout(100)
  r1Ventet = i * 100
  s = await sample()
  const r1 = s.interneRunder.filter((x) => x.tekst.includes('R1'))
  if (r1.length > 0 && r1.every((x) => x.synlig)) break
}
const r1Synlige = s.interneRunder.filter((x) => x.tekst.includes('R1'))
// MÅLT 29/11-2026 (probe-chat-struktur.mjs): chat mode tegner IKKE separate
// runde-elementer under turen. Ved trin 3 og 4 er `.chat-flow-work-details`,
// `.rv-arbejdsrunde` og `.chat-flow-runde` alle TOMME — der findes kun én
// `.chat-flow-round` (den aktive linje) og én `.chat-flow-live-synthesis`.
// De interne runder monteres først når folden åbnes bagefter (F7 finder dem).
// F1/F2/F2b måler derfor en struktur chat mode ikke har mens turen kører, og
// kan aldrig bestå der. Det er en UGYLDIG måling i den mode — ikke en fejl.
if (mode === 'chat') {
  ikkeGaeldende('F1/F2/F2b: intern runde-landing og aktiv-linje-identitet',
    'chat mode tegner ingen runde-elementer under turen — de monteres først ved fold-åbning (målt med probe-chat-struktur.mjs)')
} else {
ok('F1-forudsætning: fixturen HAR en intern R1-række at måle på',
  r1Synlige.length > 0, `${r1Synlige.length} fundet efter ${r1Ventet} ms`)
ok('F1: R1 er landet som SYNLIG afsluttet række før B begynder at pace',
  r1Synlige.length > 0 && r1Synlige.every((x) => x.synlig),
  JSON.stringify(r1Synlige.map((x) => ({ t: x.tekst, synlig: x.synlig, h: x.h, o: x.o }))))
}

// ── F2: den AKTIVE linje — identitet, fade UD, forbliv skjult ──────────
// Vi venter til den aktive linje faktisk er R1's (den sidste runde), og
// mærker DEN konkrete node. Første udgave mærkede `.rv-arbejdsrunde[data-aktiv-runde]`
// mens R1 endnu ikke var frigivet af paceren — og ramte derfor R0, hvis
// synlighed senere skiftede korrekt. Målt 28/11-2026.
// B STARTER TOM OG VOKSER (29/11-2026). `__trin(4)` sender B's fulde tekst, og
// `__delta(3, n)` klipper den bagefter NED. Produktionen krymper aldrig en
// blok — og krympningen flyttede `opdel()`'s grænse midt i målingen: R1's
// landede linje forsvandt fra DOM'en og r0 blev «aktiv» igen. Målt med
// probe-hvem2.mjs (krympende) mod probe-hvem3.mjs (voksende): kun den voksende
// giver den livscyklus kontrakten beskriver. Nulstil derfor først.
await p.evaluate(() => { window.__delta(3, 0); window.__trin(4) })
let markeret = null
if (mode !== 'chat') {
for (let i = 0; i < 80; i += 1) {
  await p.waitForTimeout(50)
  const m = await p.evaluate((SEL) => {
    const el = document.querySelector(SEL.aktiv)
    if (!el || !(el.textContent ?? '').includes('R1')) return null
    el.setAttribute('data-maal', '1')
    return { tekst: (el.textContent ?? '').trim().slice(0, 20) }
  }, SEL)
  if (m) { markeret = m; break }
}
ok('F2-forudsætning: den aktive linje er R1\'s og kan mærkes for identitetskontrol',
  markeret !== null, JSON.stringify(markeret))
}
const MAAL = '[data-maal="1"]'

// B blev nulstillet ovenfor, så fadet kan først begynde når der er tekst at
// pace. Uden dette stod B tom, `skjulAktivRunde` var falsk, og linjen fadede
// aldrig ud — så målte F2 en verden hvor kontrakten ikke var i spil.
await p.evaluate(() => window.__delta(3, 90))
await p.waitForTimeout(80)

// ── G1/G2: ingen AKTIV rundelinje er synlig mens B paces ───────────────
// MÅLT 29/11-2026 (probe-ident.mjs): den markerede node er den SAMME DOM-node
// hele vejen, men dens ROLLE skifter — ved B's start er den `aktiv:true,
// skjult:true, o≈0.08`, og ved den første delta er den `aktiv:false,
// skjult:false, o=1.00` med teksten ændret til den landede runde. Det er
// præcis demoens `hide() → round()`: linjen fader ud, og den EFTERLADTE runde
// lander synligt på sin plads.
//
// Den første udgave af denne kontrol fulgte én node og krævede at den blev
// usynlig gennem HELE B. Det er den forkerte kontrakt: den landede runde SKAL
// være synlig. Den ægte garanti er på KLASSENIVEAU — der må ikke stå nogen
// aktiv rundelinje synlig mens en syntese paces. Den kan fejle: dukker der en
// `.rv-arbejdsrunde[data-aktiv-runde]` op med opacity > 0, er garantien brudt.

// OVERDRAGELSE (rettet 15/12-2026 — F2 var en stale forventning):
// Code mode FADER IKKE længere den aktive linje ud. Siden 30/11-2026
// (163478516, «Code Mode work-round lifecycle») ejes synligheden af
// `data-round-state` (active → settling → settled), ikke af pacerens
// skjul-signal; linjen bliver SYNLIG på sin plads og forlader kun rollen som
// aktiv. Det er låst i enhedstesten «lader rundens livscyklus være uafhængig af
// pacerens skjul-signal» (RaekkeTranskript.test.tsx) og i ønsket «den aktive
// skal forlade samtidig med syntesen starter» — et fade ville give netop det
// tomrum livscyklussen er bygget til at undgå. Målt 15/12-2026: den mærkede
// node går fra aktiv (o≈0,96) til afsluttet (o=1) på <70 ms uden at falde.
// Chat mode bruger stadig fadet (`data-pacing-skjult`) og måles ikke her.
//
// Kontrakten måles derfor som ROLLESKIFTE: noden forlader `data-aktiv-runde`
// og `data-round-state` ender som `settled` mens B paces — og noden er
// synlig i hele samplen (intet tomrum). Kan fejle: bliver linjen aktiv ved
// eller falder opaciteten under 0,5, er garantien brudt.
if (mode !== 'chat') {
const overdr = []
for (let i = 0; i < 30; i += 1) {
  await p.waitForTimeout(40)
  overdr.push(await p.evaluate((s) => {
    const el = document.querySelector(s)
    return { ...window.__synlig(el), aktiv: el ? el.hasAttribute('data-aktiv-runde') : null,
      tilstand: el ? el.getAttribute('data-round-state') : null }
  }, MAAL))
}
const forlodAktiv = overdr.some((x) => x.findes && x.aktiv === false)
const aldrigTilbage = !overdr.slice(overdr.findIndex((x) => x.aktiv === false)).some((x) => x.aktiv)
const endteSettled = overdr[overdr.length - 1].tilstand === 'settled'
const aldrigUsynlig = overdr.every((x) => x.findes && x.synlig && x.o > 0.5)
ok('F2: aktiv linje FORLOD rollen som aktiv (data-aktiv-runde væk, round-state settled) og forblev synlig — intet fade, intet tomrum',
  forlodAktiv && aldrigTilbage && endteSettled && aldrigUsynlig,
  overdr.map((x) => (x.findes ? `${x.tilstand}@${x.o}` : 'væk')).join(' → '))
}

// ── F2b: hide → round på SAMME node ────────────────────────────────────
// Identitetskravet gælder overgangen «den aktive linje fader ud og lander som
// afsluttet runde» — ikke at noden også overlever at den NÆSTE runde ankommer
// (det er en anden række med sin egen livscyklus). Derfor måles den her, lige
// efter fadet, og ikke til sidst i B.
await p.waitForTimeout(500)
if (mode !== 'chat') {
const ident = await p.evaluate((s) => {
  const el = document.querySelector(s)
  return {
    findes: !!el, samme: el?.getAttribute('data-maal') === '1',
    aktiv: el ? el.hasAttribute('data-aktiv-runde') : null,
    synlig: el ? window.__synlig(el).synlig : false,
  }
}, MAAL)
ok('F2b: linjen blev i DOM\'en som den SAMME node og landede som synlig afsluttet runde (hide → round)',
  ident.findes && ident.samme && ident.aktiv === false && ident.synlig, JSON.stringify(ident))
}

// Forbliv skjult som AKTIV LINJE gennem B's pacing — med uregelmæssige deltas
// og lange pauser. Målt på klassen: hvor mange aktive linjer er synlige?
// ── Sampling EFTER fadet, men MENS paceren er bagud ────────────────────
// MÅLT 29/11-2026: fadet tager 260 ms. Kræver man «usynlig» i samme frame som
// delta'et lander, måler man fade-ud'et selv — som kontrakten KRÆVER er
// synligt. Derfor måles der 330 ms efter et spring til blokkens fulde længde:
// fadet er slut, og paceren (~70 tegn/100 ms) har stadig tekst tilbage.
// Fixturen køres med `len=20`, så B er ~1.300 tegn ≈ 1,9 s — vinduet findes.
const fuldB = await p.evaluate(() => window.__fuld(3))
const underB = []
const samp = async (tag, r2) => {
  const e = await p.evaluate(async ([s, sel, selSyn, tgt]) => {
    const synteser = [...document.querySelectorAll(selSyn)]
    const vist = (synteser[synteser.length - 1]?.textContent ?? '').length
    const node = window.__synlig(document.querySelector(s))
    const aktive = [...document.querySelectorAll(sel)].map((el) => window.__synlig(el))
    return {
      ...node,
      vist,
      pacingIgang: vist < tgt,
      aktiveIalt: aktive.length,
      synligeAktive: aktive.filter((x) => x.synlig).length,
      maksAktivO: aktive.length ? Math.max(...aktive.map((x) => x.o ?? 0)) : 0,
    }
  }, [MAAL, SEL.aktiv, SEL.internSyntese, fuldB])
  underB.push({ tag, r2, ...e })
}

// FASE 1 — B paces, ingen ny runde er ankommet endnu.
await p.evaluate(() => window.__delta(3, 100000))
await p.waitForTimeout(330)
await samp('fase1-a', false)
await p.waitForTimeout(120)
await samp('fase1-b', false)

// FASE 2 — R2 ankommer MIDT i B: runtime er foran klienten.
await p.evaluate(() => window.__trin(5))
await p.waitForTimeout(330)
await samp('r2-a', true)
await p.waitForTimeout(120)
await samp('r2-b', true)
const underPacing = underB.filter((x) => x.pacingIgang)
ok('F2-forudsætning: målingen ramte faktisk præsentationen (teksten voksede i samplen)',
  underPacing.length >= 2, `${underPacing.length}/${underB.length} sampler havde pacing i gang`)
ok('F2: INGEN aktiv rundelinje var synlig mens paceren stadig præsenterede B',
  underPacing.length >= 2 && underPacing.every((x) => x.synligeAktive === 0),
  underPacing.some((x) => x.synligeAktive > 0)
    ? `synlig i ${underPacing.filter((x) => x.synligeAktive > 0).length}/${underPacing.length} pacende sampler: ` + JSON.stringify(underPacing.filter((x) => x.synligeAktive > 0).map((x) => ({ tag: x.tag, o: x.maksAktivO, vist: x.vist })))
    : `${underPacing.length} pacende sampler, nul synlige aktive linjer`)

// F3: R2's ankomst midt i B må ikke bringe en aktiv linje tilbage.
const underR2 = underB.filter((x) => x.r2)
const r2Pacing = underR2.filter((x) => x.pacingIgang)
ok('F3-forudsætning: R2 blev indsat MENS B stadig blev præsenteret',
  r2Pacing.length > 0, `${r2Pacing.length} pacende sampler efter R2, af ${underR2.length} i alt`)
ok('F3: ingen aktiv linje blev synlig da R2 ankom midt i B (ankomst ≠ færdig-præsentation)',
  r2Pacing.length > 0 && r2Pacing.every((x) => x.synligeAktive === 0),
  underR2.length ? JSON.stringify(underR2.map((x) => ({ tag: x.tag, pacing: x.pacingIgang, maksAktivO: x.maksAktivO }))) : 'R2 blev ikke indsat under B (forudsætning fejlet)')

// Fade IND: efter B er færdigpræsenteret skal en aktiv linje være synlig igen
// (R2's). Den er en NY node — identitetskravet gælder den aktive linjes eget
// ud/fade-ind-forløb, ikke at R1's node skal genopstå som aktiv.
await p.evaluate(() => window.__delta(3, 100000))
const fadeInd = []
// B contains 20 repeated paragraphs. The code pacer can take more than the
// old 3.6 s to reach R2; starting F4 before then measures the wrong frontier.
for (let i = 0; i < 200; i += 1) {
  await p.waitForTimeout(60)
  const e = await p.evaluate((sel) => {
    const aktive = [...document.querySelectorAll(sel)].map((el) => window.__synlig(el))
    return { synlige: aktive.filter((x) => x.synlig).length, maksO: aktive.length ? Math.max(...aktive.map((x) => x.o ?? 0)) : 0 }
  }, SEL.aktiv)
  fadeInd.push(e)
  if (e.synlige > 0 && e.maksO > 0.9) break
}
ok('F3b: aktiv linje FADEDE IND igen efter B var færdigpræsenteret (opacity >0,9 målt)',
  fadeInd.some((x) => x.synlige > 0 && x.maksO > 0.9),
  fadeInd.map((x) => `${x.synlige}@${x.maksO}`).join(' → '))

// ── F4: terminal leverance → folden lukker, svaret paces SYNLIGT ───────
const foerC = await sample()
await p.evaluate(() => window.__trin(6))
const f4 = []
for (let i = 0; i < 24; i += 1) {
  await p.waitForTimeout(50)
  f4.push(await sample())
}
ok('F4: hovedfoldet lukkede ved terminal levering',
  f4.some((x) => x.foldAaben === 'false'), `før=${foerC.foldAaben} → ${f4.map((x) => x.foldAaben).join(',')}`)
ok('F4-forudsætning: fold-animationen VAR i gang (højden faldt over flere frames)',
  f4.some((x) => x.fold.h < foerC.fold.h) && f4.some((x) => x.fold.h > 0),
  `foldH ${foerC.fold.h} → ${f4.map((x) => x.fold.h).join(',')}`)
// Svaret skal være SYNLIGT og vokse — målt som synlige ord, ikke textContent.
const svarSynligt = f4.filter((x) => x.svar.synlig && x.svar.h > 0)
// I code mode er ord-tælleren containere (1 → 1); væksten ligger i tegntallet.
// MÅLT 29/11-2026: chat mode brugte `ord`, som nulstilles ved syntese-skift
// (347 → 137 midt i fold-animationen). Det er et tæller-skift, ikke et synligt
// tab, så væksten måles nu som SAMLET malet tekst i svarscontaineren.
const vaekstTal = mode === 'chat'
  ? (x) => x.svarTegnSamlet
  : (x) => x.svarTegn
const ordVaekst = svarSynligt.length > 1
  && vaekstTal(svarSynligt[svarSynligt.length - 1]) > vaekstTal(svarSynligt[0])
ok('F4: svaret var SYNLIGT (opacity+geometri) og voksede mens folden animerede',
  svarSynligt.length > 0 && ordVaekst,
  `synlige frames=${svarSynligt.length}/${f4.length}, vækst: ${f4.map((x) => vaekstTal(x)).join(',')}`)

// ── F5: R3 → C → R4 → D (eksterne runder efter slutsvaret) ─────────────
await p.evaluate(() => window.__trin(7))
await p.waitForTimeout(500)
await p.evaluate(() => window.__trin(8))
await p.waitForTimeout(500)
await p.evaluate(() => window.__trin(9))
await p.waitForTimeout(500)
await p.evaluate(() => window.__trin(10))
// MED `len=20` PACER SLUTSBESKEDEN ~1,9 s. Faste 500 ms-ventetider sampler før
// R4 er landet, og så måler F5 «1 ekstern runde» i stedet for 2 — en
// fixture-timing, ikke en kodefejl (målt 29/11-2026). Poll i stedet.
for (let i = 0; i < 60; i += 1) {
  await p.waitForTimeout(150)
  s = await sample()
  if (s.eksterneRunder.length >= 2 && s.eksterneRunder.every((x) => x.synlig)) break
}
const ekstFoer = s.eksterneRunder
ok('F5-forudsætning: fixturen HAR eksterne runder at måle på (ikke 0 === 0)',
  ekstFoer.length >= 2, `antal=${ekstFoer.length}`)
ok('F5: eksterne runder er SYNLIGE på deres plads gennem turen',
  ekstFoer.length >= 2 && ekstFoer.every((x) => x.synlig),
  JSON.stringify(ekstFoer.map((x) => ({ t: x.tekst, synlig: x.synlig, top: x.top, o: x.o }))))
const svarTop = s.svar.top
ok('F5: eksterne runder ligger kronologisk EFTER slutsvaret (større top)',
  ekstFoer.length >= 2 && ekstFoer.every((x) => x.top > svarTop),
  `svarTop=${svarTop} eksternTop=${ekstFoer.map((x) => x.top).join(',')}`)
const ekstSynligeFoer = s.eksterneSynteser.filter((x) => x.synlig)
ok('F5-forudsætning: eksterne SYNTSER er synlige gennem turen',
  ekstSynligeFoer.length >= 1, JSON.stringify(s.eksterneSynteser.map((x) => ({ t: x.tekst, synlig: x.synlig }))))

// ── F6: tur-slut → eksterne runder foldes væk, synteser bliver ─────────
await p.evaluate(() => window.__serverSlut())
// TUREN ER IKKE SLUT FØR PACEREN ER FÆRDIG. I chat mode bærer de eksterne
// runder `data-levetid`; i code mode bærer de `data-samles`. Første udgave
// ventede KUN på `data-levetid`, som er null i code mode — så løkken brød ud
// efter 0 ms og målte midt i fold-animationen (o=0.66). Målt 29/11-2026.
let ventet = 0
for (let i = 0; i < 100; i += 1) {
  await p.waitForTimeout(100)
  ventet = i * 100
  const klar = await p.evaluate((s) => [...document.querySelectorAll(s)]
    .every((el) => {
      const lev = el.getAttribute('data-levetid')
      const sam = el.getAttribute('data-samles')
      return (lev === null || lev !== 'live') && (sam === null || sam !== 'false')
        && !window.__synlig(el).synlig
    }), SEL.eksternRunde)
  if (klar) break
}
// Fold-animationen er ~260-500 ms; giv den ro til at lande før vi måler.
await p.waitForTimeout(700)
s = await sample()
// MÅLT 29/11-2026: her stod en kontrol med `ok(navn, true, …)`. Den kunne
// ALDRIG fejle — betingelsen var den litterale `true`, og det egentlige udsagn
// lå som «detalje»-streng. Det er den falske grønne vagt: en kontrol der
// rapporterer OK uanset hvad den ser. Den er fjernet; udsagnet står nu som
// betingelse i kontrollen nedenfor, og forudsætningen er sin egen kontrol.
ok('F6-forudsætning: runderne findes stadig i DOM (fravær er ikke «foldet væk»)',
  s.eksterneRunder.length > 0, `${s.eksterneRunder.length} i DOM`)
ok('F6: eksterne ARBEJDSRUNDER er foldet væk ved tur-slut',
  s.eksterneRunder.length > 0 && s.eksterneRunder.every((x) => !x.synlig),
  `ventet ${ventet} ms — ` + JSON.stringify(s.eksterneRunder.map((x) => ({ t: x.tekst, synlig: x.synlig, h: x.h, o: x.o, levetid: x.levetid, samles: x.samles }))))
const ekstSynligeEfter = s.eksterneSynteser.filter((x) => x.synlig)
ok('F6: eksterne SYNTSER forbliver synlige ved tur-slut (kun runderne foldes)',
  ekstSynligeEfter.length >= 1 && ekstSynligeEfter.length === ekstSynligeFoer.length,
  `${ekstSynligeEfter.length}/${ekstSynligeFoer.length}: ` + JSON.stringify(s.eksterneSynteser.map((x) => ({ t: x.tekst, synlig: x.synlig }))))

// ── F7: åbn → luk → åbn, alt genopstår på sin plads ────────────────────
const klik = async () => { await p.click(SEL.toggle); await p.waitForTimeout(700) }
if ((await sample()).foldAaben !== 'true') await klik()
const a1 = await sample()
await klik()
const l1 = await sample()
await klik()
const a2 = await sample()
ok('F7: hovedfoldet kan åbnes → lukkes → åbnes igen',
  a1.foldAaben === 'true' && l1.foldAaben === 'false' && a2.foldAaben === 'true',
  `${a1.foldAaben} → ${l1.foldAaben} → ${a2.foldAaben}`)
const interneVedAabning = a2.interneRunder.filter((x) => x.synlig)
ok('F7-forudsætning: der FINDES interne runder at måle ved genåbning',
  a2.interneRunder.length > 0, `${a2.interneRunder.length} i DOM`)
ok('F7: interne runder er SYNLIGE ved genåbning (målt geometri+opacity)',
  interneVedAabning.length > 0,
  JSON.stringify(a2.interneRunder.map((x) => ({ t: x.tekst, synlig: x.synlig, h: x.h }))))
const ekstVedAabning = a2.eksterneRunder.filter((x) => x.synlig)
ok('F7: eksterne runder genopstår SYNLIGE ved genåbning',
  ekstVedAabning.length === ekstFoer.length && ekstVedAabning.length > 0,
  `før=${ekstFoer.length} efter=${ekstVedAabning.length}: ` + JSON.stringify(a2.eksterneRunder.map((x) => ({ t: x.tekst, synlig: x.synlig, top: x.top }))))
// Rækkefølgen: de eksterne runder skal ligge i samme indbyrdes orden som før.
// MÅLT 29/11-2026: her blev HELE textContent sammenlignet, men en kørende runde
// bærer et levende sekundtal («Kørte R40sKørte R4…» mod «Kørte R4Kørte R4…»).
// Det er ikke en ombytning — det er et ur i teksten. Identiteten er runde-id'et.
const rundeId = (x) => x.noegle ?? (x.tekst.match(/R(\d+)/) ?? [null, x.tekst])[1]
const ordenFoer = ekstFoer.map(rundeId)
const ordenEfter = a2.eksterneRunder.map(rundeId)
ok('F7: eksterne runder genopstår i deres OPRINDELIGE rækkefølge',
  ordenFoer.length === ordenEfter.length && ordenFoer.every((t, i) => t === ordenEfter[i]),
  `før=[${ordenFoer.join(' | ')}] efter=[${ordenEfter.join(' | ')}]`)

// ── F8: gemt besked — alt synligt, ingen pacing ────────────────────────
if ((await sample()).foldAaben === 'true') await klik()
await p.evaluate(() => window.__persisteret())
await p.waitForTimeout(900)
// FOLDENS INDHOLD MONTERES FØRST NÅR DEN ÅBNES (målt 29/11-2026 med
// probe-hvem3: 2 runder i DOM med lukket fold, 5 med åben — de 3 interne kom
// først frem ved klik). Den forrige udgave krævede synligt indhold i en lukket
// fold og kunne derfor aldrig bestå; den målte sin egen modstrid, ikke koden.
const gemtStart = (await sample()).foldAaben
if ((await sample()).foldAaben !== 'true') await klik()
s = await sample()
const pacingSkjult = await p.evaluate(() => document.querySelectorAll('[data-pacing-skjult]').length)
ok('F8: gemt besked starter med LUKKET fold (ingen pacing-tilstand i en gemt besked)',
  gemtStart === 'false', `fold ved indlæsning=${gemtStart}`)
ok('F8: gemt besked bærer hele indholdet når folden åbnes — alle runder til stede og synlige',
  s.foldAaben === 'true' && s.interneRunder.length > 0
    && s.interneRunder.every((x) => x.synlig) && pacingSkjult === 0,
  `fold=${s.foldAaben} interne=${s.interneRunder.length} synlige=${s.interneRunder.filter((x) => x.synlig).length} pacingSkjulte=${pacingSkjult}`)

const antalOk = results.filter((r) => r.ok).length
const antalFejl = results.filter((r) => r.ok === false).length
const antalIkkeGaeldende = results.filter((r) => r.ok === null).length
console.log(`\n===== ${mode.toUpperCase()}: ${antalOk} OK, ${antalFejl} FEJL, ${antalIkkeGaeldende} N/A =====`)
await b.close()
process.exit(antalFejl === 0 ? 0 : 1)
