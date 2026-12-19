/**
 * Scenariet `e2e`: den autentificerede kæde gennem backend, model, SSE og klient.
 * Chat Mode og Code Mode i den RIGTIGE web-app mod den isolerede API, med en
 * falsk ollama-udbyder som model. Optager video og screenshots.
 *
 * Skriptet MÅLER kun; dommen fældes i scripts/flade_e2e.py.
 */
import { chromium } from 'playwright'
import { mkdirSync } from 'node:fs'

const {
  PROBE_URL, PROBE_TOKEN, PROBE_MODEL, PROBE_SKAERM, PROBE_VIDEO_DIR,
  PROBE_CHAT_SESSION, PROBE_CODE_SESSION, PROBE_BESKED,
} = process.env
const FRAG = 'E2E-kæden virker'

mkdirSync(PROBE_VIDEO_DIR, { recursive: true })

const browser = await chromium.launch()
const ud = {}

async function koerMode(navn, sessionId, erKode) {
  const context = await browser.newContext({
    viewport: { width: 1280, height: 900 },
    recordVideo: { dir: PROBE_VIDEO_DIR, size: { width: 1280, height: 900 } },
  })
  const page = await context.newPage()
  const fejlLog = []
  page.on('pageerror', (e) => fejlLog.push(`pageerror: ${e}`))
  page.on('console', (m) => { if (m.type() === 'error') fejlLog.push(`console: ${m.text()}`) })
  const sse = []
  page.on('response', (r) => { if (r.url().includes('/chat/stream/v2')) sse.push(r.status()) })

  await page.addInitScript(([token, model, sid]) => {
    localStorage.setItem('jarvis-desk:provChoice', 'ollama')
    localStorage.setItem('jarvis-desk:model', model)
    localStorage.setItem('jarvis:web-auth', JSON.stringify({ origin: location.origin, authToken: token }))
    localStorage.setItem('jarvis-desk:ai-notice-v1', '1')
    if (sid) localStorage.setItem('jarvis-desk:activeSession', sid)
  }, [PROBE_TOKEN, PROBE_MODEL, sessionId])

  const aabn = () => page.goto(
    erKode ? PROBE_URL : `${PROBE_URL}?session=${encodeURIComponent(sessionId)}`,
    { waitUntil: 'domcontentloaded' })

  const maal = () => page.evaluate((frag) => {
    const main = document.querySelector('main')
    const tekst = main ? main.innerText : document.body.innerText
    return {
      tekst,
      harSvar: tekst.includes(frag),
      kodeflade: document.querySelectorAll('.codeview').length,
      raekkevisning: document.querySelectorAll('.raekkevisning[data-code-lifecycle]').length,
    }
  }, FRAG)

  const ventSvar = () => page.waitForFunction((f) => {
    const el = document.querySelector('main') || document.body
    return ((el && el.innerText) || '').includes(f)
  }, FRAG, { timeout: 90000 })

  const modeUd = { fejlLog, sse }
  try {
    await aabn()
    await page.locator('textarea').first().waitFor({ timeout: 60000 })
    await page.waitForTimeout(2000)
    const felt = page.locator('textarea').first()
    await felt.fill(PROBE_BESKED)
    await felt.press('Enter')
    await ventSvar()
    await page.waitForTimeout(2500)
    modeUd.live = await maal()
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-live.png`, fullPage: true })
    await aabn()
    await ventSvar()
    await page.waitForTimeout(1500)
    modeUd.reload = await maal()
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-reload.png`, fullPage: true })
  } catch (fejl) {
    modeUd.fejl = String(fejl)
    console.error(`FEJL[${navn}] ${fejl}`)
    console.error((await page.locator('body').innerText().catch(() => '')).slice(0, 1500))
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-fejl.png` }).catch(() => {})
  }
  const video = page.video()
  await context.close()
  if (video) await video.saveAs(`${PROBE_SKAERM}-${navn}.webm`).catch(() => {})
  ud[navn] = modeUd
}

await koerMode('chat', PROBE_CHAT_SESSION, false)
await koerMode('kode', PROBE_CODE_SESSION, true)
await browser.close()
console.log(`MAALING ${JSON.stringify(ud)}`)
