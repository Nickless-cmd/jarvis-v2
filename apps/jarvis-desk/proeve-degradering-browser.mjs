/**
 * Scenariet `degradering`: den rigtige app i en rigtig browser. Skriv en
 * besked, vent på svaret, mål skærmen, genindlæs og mål igen.
 *
 * Skriptet MÅLER kun; dommen fældes i scripts/flade_degradering.py.
 */
import { chromium } from 'playwright'

const { PROBE_URL, PROBE_TOKEN, PROBE_SESSION, PROBE_BESKED, PROBE_SKAERM, PROBE_MODEL } = process.env

const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } })
page.on('pageerror', (e) => console.error(`pageerror: ${e}`))
page.on('console', (m) => { if (m.type() === 'error') console.error(`console: ${m.text()}`) })
page.on('response', (r) => { if (r.status() >= 400) console.error(`HTTP ${r.status()} ${r.url()}`) })
await page.addInitScript(([token, model]) => {
  // Composerens valg: uden det sender klienten `deepseek`.
  localStorage.setItem('jarvis-desk:provChoice', 'ollama')
  localStorage.setItem('jarvis-desk:model', model)
  localStorage.setItem('jarvis:web-auth', JSON.stringify({ origin: location.origin, authToken: token }))
  localStorage.setItem('jarvis-desk:ai-notice-v1', '1')
  // Fang rå JSON der kun glimter forbi mens svaret strømmer.
  window.__raa = ''
  new MutationObserver(() => {
    const t = document.body?.textContent ?? ''
    const i = t.indexOf('"columns"')
    if (i >= 0 && !window.__raa) window.__raa = t.slice(Math.max(0, i - 60), i + 60)
  }).observe(document, { subtree: true, childList: true, characterData: true })
}, [PROBE_TOKEN, PROBE_MODEL])

const maal = async () => {
  const main = page.locator('main').first()
  return { tekst: await main.innerText(), tabeller: await main.locator('table').count() }
}
const faerdig = () => page.getByText('Det var oversigten.').first().waitFor({ timeout: 90000 })
// Appens eget deep link åbner samtalen — også igen efter genindlæsningen.
const aabn = () => page.goto(`${PROBE_URL}?session=${encodeURIComponent(PROBE_SESSION)}`,
  { waitUntil: 'domcontentloaded' })
const ud = {}
try {
  await aabn()
  await page.locator('textarea').first().waitFor()
  await page.waitForTimeout(2000) // sessionen skal være valgt før der skrives
  const felt = page.locator('textarea').first()
  await felt.fill(PROBE_BESKED)
  await felt.press('Enter')
  await faerdig()
  await page.waitForTimeout(3000) // afsluttende rettelser og persistering
  ud.live = await maal()
  ud.raa_undervejs = await page.evaluate(() => window.__raa)
  await page.screenshot({ path: `${PROBE_SKAERM}-live.png`, fullPage: true })
  await aabn() // fuld genindlæsning: al klient-tilstand er væk
  await faerdig()
  await page.waitForTimeout(1500)
  ud.reload = await maal()
  ud.raa_undervejs ||= await page.evaluate(() => window.__raa)
  await page.screenshot({ path: `${PROBE_SKAERM}-reload.png`, fullPage: true })
} catch (fejl) {
  console.error(String(fejl))
  console.error((await page.locator('body').innerText().catch(() => '')).slice(0, 1500))
  await page.screenshot({ path: `${PROBE_SKAERM}-fejl.png` }).catch(() => {})
  await browser.close()
  process.exit(1)
}
await browser.close()
console.log(`MAALING ${JSON.stringify(ud)}`)
