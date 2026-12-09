/**
 * Browser-verifikation af G5: fladen i en RIGTIG browser.
 *
 * Grønne komponenttests beviser at koden kalder det rigtige. De beviser ikke
 * at brugeren ser fladen, at CSS'en rammer, at slideren kan flyttes med musen,
 * eller at to flader med identisk struktur ikke deler historik.
 *
 * Kører mod vite dev-server (5174) og den isolerede API (8099).
 */
import { chromium } from 'playwright'

// Orkestratoren (scripts/run_flade_acceptance.py) giver hver kørsel sin egen
// vite-port via PROBE_URL, så to kørsler i træk ikke kolliderer. Fallback er
// den faste dev-port til manuel kørsel.
const URL = process.env.PROBE_URL ?? 'http://127.0.0.1:5174/flade-proeve.html'
const ud = []
const sig = (ok, navn, detalje = '') => {
  ud.push(`${ok ? 'OK  ' : 'FEJL'} ${navn}${detalje ? ` — ${detalje}` : ''}`)
}

const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1100, height: 900 } })

const fejl = []
page.on('pageerror', (e) => fejl.push(String(e)))
page.on('console', (m) => { if (m.type() === 'error') fejl.push(m.text()) })

const poster = []
page.on('request', (r) => { if (r.method() === 'POST' && r.url().includes('/flade/revision')) poster.push(r.url()) })

await page.goto(URL, { waitUntil: 'networkidle' })

// 1. Fladerne skal faktisk være tegnet — ikke bare mountet.
const antal = await page.locator('input[type="range"]').count()
sig(antal === 3, 'tre flader tegnet i browseren', `${antal} slider(e) fundet`)

// 2. Hver flade viser sin egen medfødte værdi — ikke en delt.
const vaerdier = await page.locator('input[type="range"]').evaluateAll((els) =>
  els.map((e) => /** @type {HTMLInputElement} */ (e).value))
sig(JSON.stringify(vaerdier) === JSON.stringify(['10', '70', '40']),
  'fladerne har hver sin værdi', vaerdier.join(', '))

// 3. CSS skal ramme: fladen skal have bredde og synlig tekst.
const boks = await page.locator('[data-proeve="flade-a"]').boundingBox()
sig(!!boks && boks.width > 200 && boks.height > 40,
  'fladen har faktisk dimensioner', boks ? `${Math.round(boks.width)}×${Math.round(boks.height)}` : 'ingen boks')

const tekst = await page.locator('[data-proeve="flade-a"]').innerText()
sig(tekst.includes('Flade A'), 'fladens titel er synlig', JSON.stringify(tekst.slice(0, 40)))

// 4. Lokal interaktion UDEN modelkald: slideren skal flytte sig.
const foerste = page.locator('input[type="range"]').first()
await foerste.fill('55')
await page.waitForTimeout(150)
const efter = await foerste.inputValue()
sig(efter === '55', 'slideren kan flyttes lokalt', `10 → ${efter}`)

// 5. Et håndtagstræk skal gemme — men kun for den flade der blev rørt.
await page.waitForTimeout(1400) // debounce er 600 ms
const gemtA = poster.length
sig(gemtA >= 1, 'trækket udløste et gem', `${gemtA} POST`)

// 6. Flade B og C må IKKE være ændret af A's træk.
const efterAlle = await page.locator('input[type="range"]').evaluateAll((els) =>
  els.map((e) => /** @type {HTMLInputElement} */ (e).value))
sig(efterAlle[0] === '55' && efterAlle[1] === '70' && efterAlle[2] === '40',
  'isolation: kun den rørte flade ændrede sig', efterAlle.join(', '))

// 7. Ingen React-fejl eller kastede fejl undervejs.
sig(fejl.length === 0, 'ingen konsol-/sidefejl', fejl.slice(0, 2).join(' | ') || 'ingen')

await page.screenshot({ path: '/tmp/flade-browser.png', fullPage: true })

// 8. Offline: fladen skal stadig virke (Bjørns punkt 2).
await page.context().setOffline(true)
const anden = page.locator('input[type="range"]').nth(1)
await anden.fill('33')
await page.waitForTimeout(200)
const offlineVaerdi = await anden.inputValue()
sig(offlineVaerdi === '33', 'fladen virker offline', `70 → ${offlineVaerdi}`)
await page.context().setOffline(false)

// 9. Reload: den gemte revision skal komme tilbage fra serveren.
await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(1200)
const efterReload = await page.locator('input[type="range"]').evaluateAll((els) =>
  els.map((e) => /** @type {HTMLInputElement} */ (e).value))
sig(efterReload[0] === '55', 'gemt revision hentes efter reload', `A=${efterReload[0]} (forventet 55)`)

await browser.close()
console.log(ud.join('\n'))
const fejlede = ud.filter((l) => l.startsWith('FEJL')).length
console.log(`\n${ud.length - fejlede}/${ud.length} bestået`)
process.exit(fejlede ? 1 : 0)
