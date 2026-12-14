/**
 * Verificerer pacer-lab'en som VÆRKTØJ (ikke pacerne): at alle fem kolonner får samme tekst, at blind-tilstanden
 * skjuler navne og målinger, at «gentag» nulstiller og afspiller samme sekvens, og at pace-tempoet driver ordfaden.
 * Exit 1 hvis en tjekpost fejler. Det er en kontrol af redskabet; den bedømmer ikke hvilken pacer der er bedst.
 *
 *   npx vite --port 5391 --strictPort &
 *   CH=<valgfri chromium> node src/harness/pacer-isolation/pacer-lab.verify.mjs [skærmbillede-mappe]
 */
import { chromium } from 'playwright'
import { mkdirSync } from 'node:fs'

const URL = process.env.LAB_URL ?? 'http://localhost:5391/src/harness/pacer-isolation/pacer-lab.html'
const ud = process.argv[2]
if (ud) mkdirSync(ud, { recursive: true })
const NAVNE = ['Chat Mode', 'Main Code-standard', 'Soft (original)', 'SP10+R1+G06', 'SP10+R2+G06']
const resultater = []
const tjek = (navn, ok, detalje = '') => { resultater.push({ navn, ok }); console.log(`${ok ? 'OK  ' : 'FEJL'} ${navn}${detalje ? '  — ' + detalje : ''}`) }

const b = await chromium.launch(process.env.CH ? { executablePath: process.env.CH } : {})
const p = await b.newPage({ viewport: { width: 1700, height: 760 } })
const fejl = []
p.on('pageerror', (e) => fejl.push(String(e).slice(0, 200)))
p.on('console', (m) => { if (m.type() === 'error') fejl.push('console: ' + m.text().slice(0, 160)) })
await p.goto(URL, { waitUntil: 'networkidle' })

const tekster = () => p.evaluate(() => [...document.querySelectorAll('[data-kolonne]')].map((k) => (k.querySelector('[data-scroll]').textContent ?? '').replace(/\s+/g, ' ').trim()))

// 1. Blind-tilstand som udgangspunkt
const body0 = await p.evaluate(() => document.body.innerText)
tjek('fem kolonner mærket A–E', (await p.$$eval('[data-etiket]', (n) => n.map((x) => x.textContent).join(''))) === 'ABCDE')
tjek('ingen variantnavne synlige som standard', NAVNE.every((n) => !body0.includes(n)))
tjek('ingen målinger synlige som standard', (await p.$$('[data-maal]')).length === 0)
tjek('scenarievælger har ti scenarier', (await p.$$eval('select[aria-label="Scenarie"] option', (o) => o.length)) === 10)

// 2. Afspil «Afsluttende besvarelse, jævn» og sammenlign kolonnerne
await p.selectOption('select[aria-label="Scenarie"]', { label: 'Afsluttende besvarelse, jævn (ca. 1400 tegn)' })
await p.click('text=Afspil alle')
await p.waitForTimeout(3500)
const midt = await tekster()
if (ud) await p.screenshot({ path: `${ud}/midt-blind.png` })
tjek('alle kolonner har begyndt at vise tekst efter 3,5 s', midt.every((t) => t.length > 20), midt.map((t) => t.length).join('/'))
tjek('kolonnerne er IKKE identiske midt i afspilningen (pacerne er forskellige)', new Set(midt.map((t) => t.length)).size > 1, `længder ${midt.map((t) => t.length).join('/')}`)
const fade = await p.$$eval('.msg-jarvis-wrap', (n) => n.map((x) => x.style.getPropertyValue('--pace-fade-ms')))
tjek('pace-tempoet er skrevet som --pace-fade-ms på alle fem kolonner', fade.every((f) => /\d+ms/.test(f)), fade.join(' '))

await p.waitForTimeout(16000)
const slut = await tekster()
tjek('alle fem kolonner ender med PRÆCIS samme tekst', new Set(slut).size === 1 && slut[0].length > 800, `længde ${slut[0]?.length}`)
const struktur = await p.$$eval('[data-kolonne]', (ks) => ks.map((k) => [k.querySelectorAll('h2').length, k.querySelectorAll('li').length, k.querySelectorAll('strong').length].join(',')))
tjek('Markdown er rendret med den faktiske MarkdownRenderer (h2, punkter, fed) i alle', struktur.every((s) => s === struktur[0] && s.split(',')[0] === '1' && Number(s.split(',')[1]) >= 3), struktur[0])
if (ud) await p.screenshot({ path: `${ud}/slut-blind.png` })

// 3. Afslør navne og målinger
await p.check('text=Vis variantnavne')
const navneSet = await p.$$eval('[data-navn]', (n) => n.map((x) => x.textContent))
tjek('afslørede navne er de fem varianter, hver én gang', navneSet.length === 5 && NAVNE.every((n) => navneSet.includes(n)), navneSet.join(' | '))
await p.check('text=Vis målinger')
tjek('målinger vises når de slås til', (await p.$$('[data-maal]')).length === 5)
if (ud) await p.screenshot({ path: `${ud}/afsloeret.png` })
await p.uncheck('text=Vis målinger')

// 4. Gentag: nulstiller og afspiller samme sekvens
await p.click('text=Gentag sekvensen')
await p.waitForTimeout(700)
const efterGentag = await tekster()
tjek('«Gentag» nulstiller kolonnerne (alle langt under den fulde tekst efter 0,7 s)', efterGentag.every((t) => t.length < slut[0].length / 3), efterGentag.map((t) => t.length).join('/'))
await p.waitForTimeout(2800)
// Gentagelsen skal følge SAMME forløb som første kørsel (fanget 1/12: kolonnerne mountede med forrige kørsels fulde tegntal).
const midtIgen = await tekster()
const kvoter = midtIgen.map((t, i) => t.length / midt[i].length)
tjek('«Gentag» følger samme forløb som første kørsel (længde efter 3,5 s inden for ±35 % i hver kolonne)', kvoter.every((k) => k > 0.65 && k < 1.35), kvoter.map((k) => k.toFixed(2)).join(' '))
await p.waitForTimeout(16200)
const igen = await tekster()
tjek('gentagelsen ender med samme tekst som første kørsel', new Set(igen).size === 1 && igen[0] === slut[0])

// 5. Blind rækkefølge skifter og skjuler navne igen
const raekke = []
for (let i = 0; i < 6; i++) {
  await p.click('text=Ny blind rækkefølge')
  // eslint-disable-next-line no-undef
  raekke.push(JSON.stringify(await p.evaluate(() => JSON.parse(sessionStorage.getItem('pacer-lab-raekkefoelge')))))
}
tjek('ny blind rækkefølge giver forskellige rækkefølger', new Set(raekke).size > 1, `${new Set(raekke).size} forskellige på 6`)
tjek('navne er skjult igen efter ny blind rækkefølge', (await p.$$('[data-navn]')).length === 0)

// 6. Et jitter-scenarie og et agentisk scenarie uden sideerror
for (const sc of ['Netværksjitter: stalls og hug', 'Korte agentiske synteser (som video 1)']) {
  await p.selectOption('select[aria-label="Scenarie"]', { label: sc })
  await p.click('text=Afspil alle')
  await p.waitForTimeout(sc.startsWith('Korte') ? 14000 : 9000)
  const t = await tekster()
  tjek(`«${sc}» kører i alle kolonner`, t.every((x) => x.length > 100), t.map((x) => x.length).join('/'))
  if (ud) await p.screenshot({ path: `${ud}/${sc.startsWith('Korte') ? 'agentisk' : 'jitter'}.png` })
}
tjek('ingen sidefejl under hele kørslen', fejl.length === 0, fejl.slice(0, 2).join(' | '))
await b.close()
const faldt = resultater.filter((r) => !r.ok).length
console.log(`\n${resultater.length - faldt}/${resultater.length} tjek bestået`)
process.exit(faldt ? 1 : 0)
