/**
 * Scenariet `intelligent_ui`: de fire Intelligent UI-forløb i den RIGTIGE app
 * mod den isolerede API, med en falsk ollama-udbyder som model. Optager video
 * og screenshots pr. forløb og pr. mode.
 *
 * Skriptet MÅLER kun; dommen fældes i scripts/flade_intelligent_ui.py.
 *
 * Instrumentering (måler kun tilstedeværelse, aldrig tokenets værdi):
 *  - `probe.requests`: hver POST /chat/stream/v2 — om `X-Jarvis-Render-Ack`
 *    og `Authorization` var sat på den faktiske request.
 *  - `probe.sse`: antal `flade_surface_release`, `flade_ack_offer` og
 *    `render_feedback` i svarets SSE-strøm.
 *  - `probe.tokenPresent` / `probe.randomUUID`: klientens to forudsætninger
 *    for at danne ack-objektet.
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

// Måle-krog i sidens fetch: hvilke headere blev sendt, og hvad stod i SSE-svaret.
function probe(context) {
  return context.addInitScript(() => {
    window.__probe = { sse: { offers: 0, releases: 0, feedback: 0 }, requests: [] }
    const origFetch = window.fetch.bind(window)
    window.fetch = async (input, init) => {
      const url = typeof input === 'string' ? input : (input && input.url) || ''
      if (url.includes('/chat/stream/v2')) {
        const h = (init && init.headers) || {}
        const has = (name) => {
          if (h instanceof Headers) return h.has(name)
          if (Array.isArray(h)) return h.some(([k]) => String(k).toLowerCase() === name)
          return Object.keys(h).some((k) => k.toLowerCase() === name)
        }
        window.__probe.requests.push({ ack: has('x-jarvis-render-ack'), auth: has('authorization') })
      }
      const res = await origFetch(input, init)
      if (url.includes('/chat/stream/v2') && res && res.body) {
        try {
          const [a, b] = res.body.tee()
          ;(async () => {
            const reader = b.getReader()
            const dec = new TextDecoder()
            let buf = ''
            for (;;) {
              const { done, value } = await reader.read()
              if (done) break
              buf += dec.decode(value, { stream: true })
              window.__probe.sse.offers = (buf.match(/flade_ack_offer/g) || []).length
              window.__probe.sse.releases = (buf.match(/flade_surface_release/g) || []).length
              window.__probe.sse.feedback = (buf.match(/render_feedback/g) || []).length
            }
          })().catch(() => {})
          return new Response(a, { status: res.status, statusText: res.statusText, headers: res.headers })
        } catch { return res }
      }
      return res
    }
  })
}

const probePage = (page) => page.evaluate(() => {
  let tokenPresent = false
  try {
    const raw = localStorage.getItem('jarvis:web-auth')
    if (raw) {
      const v = JSON.parse(raw)
      tokenPresent = !!(v && typeof v.authToken === 'string' && v.authToken.trim())
    }
  } catch { tokenPresent = false }
  return {
    tokenPresent,
    randomUUID: typeof crypto?.randomUUID === 'function',
    probe: window.__probe || null,
  }
})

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
}, tekst, { timeout: 45000 })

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
  await probe(context)
  const page = await context.newPage()
  const fejlLog = []
  page.on('pageerror', (e) => fejlLog.push(`pageerror: ${e}`))
  page.on('console', (m) => { if (m.type() === 'error') fejlLog.push(`console: ${m.text()}`) })
  page.on('response', (r) => { if (r.status() >= 400) fejlLog.push(`http ${r.status()}: ${r.url()}`) })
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
  out.probe = await probePage(page).catch(() => null)
  const video = page.video()
  await context.close()
  if (video) await video.saveAs(`${PROBE_SKAERM}-${navn}.webm`).catch(() => {})
  ud[navn] = out
}

// ── forløb 3: fremtvunget renderfejl → feedback til modellen → rettet flade ──
async function koerFejl(navn, sessionId, erKode) {
  const context = await nyContext()
  await init(context, sessionId, true)
  await probe(context)
  const page = await context.newPage()
  const fejlLog = []
  const ack = []
  page.on('pageerror', (e) => fejlLog.push(`pageerror: ${e}`))
  page.on('console', (m) => { if (m.type() === 'error') fejlLog.push(`console: ${m.text()}`) })
  page.on('response', (r) => { if (r.status() >= 400) fejlLog.push(`http ${r.status()}: ${r.url()}`) })
  page.on('response', (r) => {
    if (!r.url().includes('/chat/render-ack')) return
    let outcome = null
    try { outcome = JSON.parse(r.request().postData() || '{}').outcome || null } catch { outcome = null }
    ack.push({ status: r.status(), outcome, ts: Date.now() / 1000 })
  })
  const out = { fejlLog, ack }
  try {
    await aabn(page, erKode, sessionId)
    await send(page, `UIPROBE-FEJL ${navn}: vis flade`)
    await ventTekst(page, 'Korrigeret flade')
    await page.waitForTimeout(2000)
    out.live = await maal(page)
    // window.__probe nulstilles af addInitScript ved HVER navigation. Læs den i
    // dokumentet der modtog SSE-strømmen, før reload — ellers måler vi det nye
    // dokument (0 offers/releases) og kalder det «nåede ikke klienten».
    out.probeLive = await probePage(page).catch(() => null)
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-fejl-live.png`, fullPage: true })
    await aabn(page, erKode, sessionId)
    await ventTekst(page, 'Korrigeret flade')
    await page.waitForTimeout(1500)
    out.reload = await maal(page)
    out.probeReload = await probePage(page).catch(() => null)
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-fejl-reload.png`, fullPage: true })
  } catch (fejl) {
    out.fejl = String(fejl)
    console.error(`FEJL[${navn}-fejl] ${fejl}`)
    console.error((await page.locator('body').innerText().catch(() => '')).slice(0, 1500))
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-fejl-fejl.png` }).catch(() => {})
  }
  out.probe = await probePage(page).catch(() => null)
  const video = page.video()
  await context.close()
  if (video) await video.saveAs(`${PROBE_SKAERM}-${navn}-fejl.webm`).catch(() => {})
  ud[`${navn}-fejl`] = out
}

// Samme harness, valgfri mode-afgrænsning (code_mode-scenariet sender «kode»).
const MODES = (process.env.PROBE_MODES ?? 'chat,kode').split(',')
if (MODES.includes('chat')) await koerFlade('chat', PROBE_CHAT_SESSION, false)
if (MODES.includes('kode')) await koerFlade('kode', PROBE_CODE_SESSION, true)
if (MODES.includes('chat')) await koerFejl('chat', PROBE_CHAT_FEJL, false)
if (MODES.includes('kode')) await koerFejl('kode', PROBE_CODE_FEJL, true)
await browser.close()
console.log(`MAALING ${JSON.stringify(ud)}`)
