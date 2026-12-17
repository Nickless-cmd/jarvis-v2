/**
 * Scenariet `intelligent_ui`: de fire Intelligent UI-forløb i den RIGTIGE app
 * mod den isolerede API, med en falsk ollama-udbyder som model. Optager video
 * og screenshots pr. forløb og pr. mode.
 *
 * Skriptet MÅLER kun; dommen fældes i scripts/flade_intelligent_ui.py.
 */
import { chromium } from 'playwright'
import { mkdirSync } from 'node:fs'

const {
  PROBE_URL, PROBE_TOKEN, PROBE_MODEL, PROBE_SKAERM, PROBE_VIDEO_DIR,
  PROBE_CHAT_SESSION, PROBE_CODE_SESSION, PROBE_CHAT_FEJL, PROBE_CODE_FEJL,
} = process.env

mkdirSync(PROBE_VIDEO_DIR, { recursive: true })
const browser = await chromium.launch()
const ud = {}

function init(context, sessionId, forcerFejl) {
  return context.addInitScript(([token, model, sid, fejl]) => {
    localStorage.setItem('jarvis-desk:provChoice', 'ollama')
    localStorage.setItem('jarvis-desk:model', model)
    localStorage.setItem('jarvis:web-auth', JSON.stringify({ origin: location.origin, authToken: token }))
    localStorage.setItem('jarvis-desk:ai-notice-v1', '1')
    if (sid) localStorage.setItem('jarvis-desk:activeSession', sid)
    if (fejl) {
      const orig = JSON.parse.bind(JSON)
      // Efterlign en ældre renderer der afviser netop denne ellers gyldige flade.
      JSON.parse = (src, ...rest) => {
        const v = orig(src, ...rest)
        if (typeof src === 'string' && src.startsWith('{"type":"stats"') && src.includes('UIPROBE-total')) {
          return { ...v, type: 'ui-unsupported' }
        }
        return v
      }
    }
  }, [PROBE_TOKEN, PROBE_MODEL, sessionId, forcerFejl])
}

function nyContext() {
  return browser.newContext({
    viewport: { width: 1280, height: 900 },
    recordVideo: { dir: PROBE_VIDEO_DIR, size: { width: 1280, height: 900 } },
  })
}

const maal = (page) => page.evaluate(() => {
  const main = document.querySelector('main') || document.body
  const tekst = main.innerText
  return {
    tekst,
    flader: document.querySelectorAll('.native-rich').length,
    noder: [...document.querySelectorAll('[data-flade-noder]')].map((e) => e.getAttribute('data-flade-noder')),
    knap: [...document.querySelectorAll('button')].filter((b) => b.innerText.trim() === 'Vælg rød').length,
  }
})

const ventTekst = (page, tekst) => page.waitForFunction((t) => {
  const el = document.querySelector('main') || document.body
  return ((el && el.innerText) || '').includes(t)
}, tekst, { timeout: 90000 })

async function aabn(page, erKode, sessionId) {
  await page.goto(erKode ? PROBE_URL : `${PROBE_URL}?session=${encodeURIComponent(sessionId)}`,
    { waitUntil: 'domcontentloaded' })
  await page.locator('textarea').first().waitFor({ timeout: 60000 })
  await page.waitForTimeout(1500)
}

async function send(page, tekst) {
  const felt = page.locator('textarea').first()
  await felt.fill(tekst)
  await felt.press('Enter')
}

// ── forløb 1+2+4: flade med data og handling, valget når modellen, reload + reconnect ──
async function koerFlade(navn, sessionId, erKode) {
  const context = await nyContext()
  await init(context, sessionId, false)
  const page = await context.newPage()
  const fejlLog = []
  page.on('pageerror', (e) => fejlLog.push(`pageerror: ${e}`))
  page.on('console', (m) => { if (m.type() === 'error') fejlLog.push(`console: ${m.text()}`) })
  const out = { fejlLog }
  try {
    await aabn(page, erKode, sessionId)
    await send(page, `UIPROBE ${navn}: vis flade`)
    await ventTekst(page, 'UIPROBE-total')
    await page.waitForTimeout(1500)
    out.live = await maal(page)
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-live.png`, fullPage: true })

    await page.getByRole('button', { name: 'Vælg rød', exact: true }).first().click()
    await ventTekst(page, 'Valget nåede modellen')
    await page.waitForTimeout(1500)
    out.efterValg = await maal(page)
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-valg.png`, fullPage: true })

    await aabn(page, erKode, sessionId)
    await ventTekst(page, 'UIPROBE-total')
    await ventTekst(page, 'Valget nåede modellen')
    await page.waitForTimeout(1500)
    out.reload = await maal(page)
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-reload.png`, fullPage: true })

    // Nyt tryk efter reload: præcis ét nyt modelkald (svaret vises to gange).
    await page.getByRole('button', { name: 'Vælg rød', exact: true }).first().click()
    await page.waitForFunction(() => {
      const el = document.querySelector('main') || document.body
      const t = (el && el.innerText) || ''
      return (t.match(/Valget nåede modellen/g) || []).length >= 2
    }, null, { timeout: 90000 })
    await page.waitForTimeout(1500)
    out.nytTryk = await maal(page)

    // Reconnect: frisk browser-kontekst (ny forbindelse) mod samme session.
    const ctx2 = await nyContext()
    await init(ctx2, sessionId, false)
    const page2 = await ctx2.newPage()
    await aabn(page2, erKode, sessionId)
    await ventTekst(page2, 'UIPROBE-total')
    await ventTekst(page2, 'Valget nåede modellen')
    await page2.waitForTimeout(1500)
    out.reconnect = await maal(page2)
    await page2.screenshot({ path: `${PROBE_SKAERM}-${navn}-reconnect.png`, fullPage: true })
    await ctx2.close()
  } catch (fejl) {
    out.fejl = String(fejl)
    console.error(`FEJL[${navn}] ${fejl}`)
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-fejl.png` }).catch(() => {})
  }
  const video = page.video()
  await context.close()
  if (video) await video.saveAs(`${PROBE_SKAERM}-${navn}.webm`).catch(() => {})
  ud[navn] = out
}

// ── forløb 3: fremtvunget renderfejl → feedback til modellen → rettet flade ──
async function koerFejl(navn, sessionId, erKode) {
  const context = await nyContext()
  await init(context, sessionId, true)
  const page = await context.newPage()
  const fejlLog = []
  const ack = []
  page.on('pageerror', (e) => fejlLog.push(`pageerror: ${e}`))
  page.on('console', (m) => { if (m.type() === 'error') fejlLog.push(`console: ${m.text()}`) })
  page.on('response', (r) => { if (r.url().includes('/chat/render-ack')) ack.push(r.status()) })
  const out = { fejlLog, ack }
  try {
    await aabn(page, erKode, sessionId)
    await send(page, `UIPROBE-FEJL ${navn}: vis flade`)
    await ventTekst(page, 'Korrigeret flade')
    await page.waitForTimeout(2000)
    out.live = await maal(page)
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-fejl-live.png`, fullPage: true })
    await aabn(page, erKode, sessionId)
    await ventTekst(page, 'Korrigeret flade')
    await page.waitForTimeout(1500)
    out.reload = await maal(page)
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-fejl-reload.png`, fullPage: true })
  } catch (fejl) {
    out.fejl = String(fejl)
    console.error(`FEJL[${navn}-fejl] ${fejl}`)
    console.error((await page.locator('body').innerText().catch(() => '')).slice(0, 1500))
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-fejl-fejl.png` }).catch(() => {})
  }
  const video = page.video()
  await context.close()
  if (video) await video.saveAs(`${PROBE_SKAERM}-${navn}-fejl.webm`).catch(() => {})
  ud[`${navn}-fejl`] = out
}

await koerFlade('chat', PROBE_CHAT_SESSION, false)
await koerFlade('kode', PROBE_CODE_SESSION, true)
await koerFejl('chat', PROBE_CHAT_FEJL, false)
await koerFejl('kode', PROBE_CODE_FEJL, true)
await browser.close()
console.log(`MAALING ${JSON.stringify(ud)}`)
