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
import { chromium, _electron } from 'playwright'
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const {
  PROBE_URL, PROBE_TOKEN, PROBE_MODEL, PROBE_SKAERM, PROBE_VIDEO_DIR,
  PROBE_CHAT_SESSION, PROBE_CODE_SESSION, PROBE_CHAT_FEJL, PROBE_CODE_FEJL,
  PROBE_ELECTRON, PROBE_BACKEND,
} = process.env

const AFVIS_FOERSTE = process.env.PROBE_REAL_AFVIS_FOERSTE_TYPE === '1'
mkdirSync(PROBE_VIDEO_DIR, { recursive: true })
const browser = PROBE_ELECTRON ? null : await chromium.launch()
const ud = {}

function init(context, sessionId, forcerFejl) {
  return context.addInitScript(([token, model, sid, fejl, AFVIS_FOERSTE]) => {
    window.__afvisFoerste = AFVIS_FOERSTE
    localStorage.setItem('jarvis-desk:provChoice', 'ollama')
    localStorage.setItem('jarvis-desk:model', model)
    localStorage.setItem('jarvis:web-auth', JSON.stringify({ origin: location.origin, authToken: token }))
    localStorage.setItem('jarvis-desk:ai-notice-v1', '1')
    if (sid) localStorage.setItem('jarvis-desk:activeSession', sid)
    if (fejl && window.__afvisFoerste) {
      // Neutral variant: afvis den FOERSTE flade-type modellen vaelger (og alle flader af samme type). Ingen kendt streng/komponent.
      const orig0 = JSON.parse.bind(JSON)
      JSON.parse = (src, ...rest) => {
        const v = orig0(src, ...rest)
        if (typeof src === 'string' && src.startsWith('{') && src.includes('UIPROBE') && v && typeof v === 'object' && !Array.isArray(v)
            && v.type !== 'ui-unsupported' && ('type' in v || 'columns' in v || 'items' in v || 'rows' in v || 'options' in v)) {
          const t = typeof v.type === 'string' ? v.type : (v.columns ? 'table' : v.options ? 'choices' : v.items ? 'items' : 'rows')
          window.__afvistType = window.__afvistType || t
          if (t === window.__afvistType) return { ...v, type: 'ui-unsupported' }
        }
        return v
      }
    } else if (fejl) {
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
  }, [PROBE_TOKEN, PROBE_MODEL, sessionId, forcerFejl, AFVIS_FOERSTE])
}

// Måle-krog i sidens fetch: hvilke headere blev sendt, og hvad stod i SSE-svaret.
function probe(context, senMs = 0, blokerPositive = false, autoFejl = false) {
  return context.addInitScript(([senMs, blokerPositive, autoFejl]) => {
    window.__probe = { sse: { offers: 0, releases: 0, feedback: 0 }, requests: [], acks: [], offerData: [], tider: {} }
    const origFetch = window.fetch.bind(window)
    window.fetch = async (input, init) => {
      const url = typeof input === 'string' ? input : (input && input.url) || ''
      if (url.includes('/chat/render-ack')) {
        // Sen positiv kvittering: hold `rendered`/`interactive_ready` tilbage i klienten, saa den rammer serveren efter runtime-terminal.
        let outcome = null
        try { outcome = JSON.parse((init && init.body) || '{}').outcome || null } catch { outcome = null }
        if (senMs > 0 && (outcome === 'rendered' || outcome === 'interactive_ready')) await new Promise((r) => setTimeout(r, senMs))
        if (blokerPositive && (outcome === 'rendered' || outcome === 'interactive_ready')) return new Response(null, { status: 204 })
        const r = await origFetch(input, init)
        window.__probe.acks.push({ outcome, status: r.status, ts: Date.now() / 1000 })
        return r
      }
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
              for (const m of buf.matchAll(/event: flade_ack_offer\r?\ndata: (\{.*?\})\r?\n/g)) {
                try {
                  const o = JSON.parse(m[1])
                  if (!window.__probe.offerData.some((x) => x.nonce === o.nonce)) {
                    o.__ts = Date.now() / 1000; window.__probe.offerData.push(o)
                    if (autoFejl) {
                      // Aktiv-tur-variant: render_failed sendes STRAKS (i siden), saa den rammer foer runtime-terminal
                      const tok = (() => { try { return JSON.parse(localStorage.getItem('jarvis:web-auth')).authToken } catch { return '' } })()
                      window.__probe.autoSendt = (window.__probe.autoSendt || 0) + 1
                      origFetch('/chat/render-ack', { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${tok}` },
                        body: JSON.stringify({ session_id: o.session_id, run_id: o.run_id, connection_id: o.connection_id, surface_id: o.surface_id, revision: o.revision, nonce: o.nonce, outcome: 'render_failed' }) })
                        .then((r) => { window.__probe.acks.push({ outcome: 'render_failed', status: r.status, ts: Date.now() / 1000, sendt: o.__ts, tilbud_modtaget: o.__ts, auto: true }) }).catch(() => {})
                    }
                  }
                } catch { /* ufuldstaendig ramme */ }
              }
              window.__probe.sse.releases = (buf.match(/flade_surface_release/g) || []).length
              window.__probe.sse.feedback = (buf.match(/render_feedback/g) || []).length
            }
          })().catch(() => {})
          return new Response(a, { status: res.status, statusText: res.statusText, headers: res.headers })
        } catch { return res }
      }
      return res
    }
  }, [senMs, blokerPositive, autoFejl])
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

// Electron-Desk (rigtig app, file://-renderer, config.json i brugerdata): en «kontekst» er én app-instans.
// Init-scripts køres paa hvert dokument via app.context(); aabn() navigerer til dist/index.html.
function nyElectronContext() {
  const scripts = []
  let app = null
  const ctx = {
    addInitScript: async (fn, arg) => { scripts.push([fn, arg]) },
    newPage: async () => {
      const profile = mkdtempSync(join(tmpdir(), 'iui-desk-profile-'))
      writeFileSync(join(profile, 'config.json'), JSON.stringify({ apiBaseUrl: PROBE_BACKEND, authToken: PROBE_TOKEN, appId: 'fold-probe-desk' }), { mode: 0o600 })
      app = await _electron.launch({ executablePath: resolve('node_modules/electron/dist/electron'),
        args: ['.', '--no-sandbox', '--disable-gpu', `--user-data-dir=${profile}`], env: process.env })
      await app.firstWindow()
      let page = null
      for (let i = 0; i < 100 && !page; i++) {
        page = app.windows().find((p) => p.url().startsWith('file:') && !p.url().includes('#'))
        if (!page) await new Promise((r) => setTimeout(r, 100))
      }
      if (!page) { await app.close().catch(() => {}); throw new Error('Desk-hovedvinduet blev ikke oprettet') }
      for (const [fn, arg] of scripts) await page.addInitScript(fn, arg)
      return page
    },
    close: async () => {
      if (!app) return
      // En Electron-app der ikke lukker inden for 8 s draebes: ellers haenger harnessen paa en forældreløs instans.
      const proc = app.process()
      await Promise.race([app.close().catch(() => {}), new Promise((r) => setTimeout(r, 8000))])
      if (proc.exitCode === null) proc.kill('SIGKILL')
    },
  }
  return ctx
}

function nyContext() {
  if (PROBE_ELECTRON) return nyElectronContext()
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
  const rod = PROBE_ELECTRON ? pathToFileURL(resolve('dist/index.html')).href : PROBE_URL
  await page.goto(erKode ? rod : `${rod}?session=${encodeURIComponent(sessionId)}`,
    { waitUntil: 'domcontentloaded' })
  if (PROBE_ELECTRON && erKode) {
    await page.locator('.mode-dd-btn').first().click()
    await page.getByRole('option', { name: 'Code', exact: true }).click()
  }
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
  await probe(context, Number(process.env.PROBE_SEN_KVITTERING_MS || 0))
  const page = await context.newPage()
  const fejlLog = []
  page.on('pageerror', (e) => fejlLog.push(`pageerror: ${e}`))
  page.on('console', (m) => { if (m.type() === 'error') fejlLog.push(`console: ${m.text()}`) })
  page.on('response', (r) => { if (r.status() >= 400) fejlLog.push(`http ${r.status()}: ${r.url()}`) })
  const SEN_MS = Number(process.env.PROBE_SEN_KVITTERING_MS || 0)
  const out = { fejlLog }
  try {
    await aabn(page, erKode, sessionId)
    await send(page, `UIPROBE ${navn}: vis flade`)
    await ventTekst(page, 'UIPROBE-total')
    await page.waitForTimeout(1500)
    out.live = await maal(page)
    if (SEN_MS > 0) {
      await page.waitForFunction(() => (window.__probe?.acks || []).some((a) => a.outcome === 'rendered' || a.outcome === 'interactive_ready'),
        null, { timeout: SEN_MS + 60000 }).catch(() => {})
      await page.waitForTimeout(1500)
      out.senAck = ((await probePage(page).catch(() => null))?.probe?.acks) || []
    }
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
  const video = page.video?.()
  await context.close()
  if (video) await video.saveAs(`${PROBE_SKAERM}-${navn}.webm`).catch(() => {})
  ud[navn] = out
}

// ── forløb 3: fremtvunget renderfejl → feedback til modellen → rettet flade ──
async function koerFejl(navn, sessionId, erKode) {
  const context = await nyContext()
  await init(context, sessionId, process.env.PROBE_REAL_NOFAIL !== '1')
  await probe(context, 0, process.env.PROBE_REAL_INJEKT === '1', process.env.PROBE_REAL_AUTOFEJL === '1')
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
    if (process.env.PROBE_REAL === '1') {
      // RIGTIG model: ingen manuskripteret tekst. Klienten afviser stats-fladen med UIPROBE-total; maalingen er om modellen tilpasser sig feedbacken.
      await send(page, process.env.PROBE_REAL_PROMPT || '')
      const start = Date.now()
      const injicerede = new Set()
      let stille = 0
      while (Date.now() - start < 300000) {
        await page.waitForTimeout(2000)
        if (process.env.PROBE_REAL_INJEKT === '1' && process.env.PROBE_REAL_AUTOFEJL !== '1') {
          // Klienten «afviser» fladen: render_failed sendes for hvert tilbud, FORSINKET som en klient der pacer (default 0).
          const tilbud = await page.evaluate(() => (window.__probe?.offerData || []))
          for (const o of tilbud) {
            if (injicerede.has(o.nonce)) continue
            injicerede.add(o.nonce)
            const vent = Number(process.env.PROBE_REAL_FEJL_FORSINKELSE_MS || 0)
            if (vent) await page.waitForTimeout(vent)
            const sendt = await page.evaluate(async ([o, token]) => {
              const t = Date.now() / 1000
              const r = await fetch('/chat/render-ack', { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
                body: JSON.stringify({ session_id: o.session_id, run_id: o.run_id, connection_id: o.connection_id, surface_id: o.surface_id, revision: o.revision, nonce: o.nonce, outcome: 'render_failed' }) })
              return { status: r.status, tilbud_modtaget: o.__ts, sendt: t, svar: Date.now() / 1000 }
            }, [o, PROBE_TOKEN])
            ack.push({ status: sendt.status, outcome: 'render_failed', ts: sendt.svar, sendt: sendt.sendt, tilbud_modtaget: sendt.tilbud_modtaget })
          }
        }
        if (process.env.PROBE_REAL_AUTOFEJL === '1') {
          const pa = await page.evaluate(() => (window.__probe?.acks || []).filter((a) => a.auto))
          for (const a of pa) if (!ack.some((x) => x.ts === a.ts)) ack.push(a)
        }
        const failed = ack.some((a) => a.outcome === 'render_failed')
        const rendredeEfter = ack.filter((a) => a.outcome === 'rendered').length
        const tekstNu = await page.evaluate(() => (document.querySelector('main') || document.body).innerText.length)
        out.real = { ...(out.real || {}), sekunder: Math.round((Date.now() - start) / 1000), failed, rendredeEfter }
        stille = tekstNu === out.real.sidsteLaengde ? stille + 2 : 0
        out.real.sidsteLaengde = tekstNu
        if (failed && stille >= 20) break
        if (!failed && stille >= 30) break
      }
      await page.waitForTimeout(3000)
      out.live = await maal(page)
      if (out.real.failed && process.env.PROBE_REAL_INGEN_OPFOELGNING !== '1') {
        // Fase 2: kommer modellen til at kende udfaldet? Naeste tur uden at naevne fejlen; maal om den gentager den afviste flade.
        const foer = ack.length
        await send(page, process.env.PROBE_REAL_OPFOELGNING || 'Vis fladen igen.')
        const t0 = Date.now()
        let s2 = 0, sidste = -1
        while (Date.now() - t0 < 150000) {
          await page.waitForTimeout(2000)
          const n = await page.evaluate(() => (document.querySelector('main') || document.body).innerText.length)
          s2 = n === sidste ? s2 + 2 : 0
          sidste = n
          if (s2 >= 20 && Date.now() - t0 > 10000) break
        }
        out.real.fase2 = { sekunder: Math.round((Date.now() - t0) / 1000), nyeAck: ack.slice(foer) }
      }
      out.probeLive = await probePage(page).catch(() => null)
      await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-fejl-live.png`, fullPage: true })
      ud[`${navn}-fejl`] = out
      out.probe = out.probeLive
      await context.close()
      return
    }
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
  const video = page.video?.()
  await context.close()
  if (video) await video.saveAs(`${PROBE_SKAERM}-${navn}-fejl.webm`).catch(() => {})
  ud[`${navn}-fejl`] = out
}

// Samme harness, valgfri mode-afgrænsning (code_mode-scenariet sender «kode»).
const MODES = (process.env.PROBE_MODES ?? 'chat,kode').split(',')
if (process.env.PROBE_REAL !== '1' && MODES.includes('chat')) await koerFlade('chat', PROBE_CHAT_SESSION, false)
if (process.env.PROBE_REAL !== '1' && MODES.includes('kode')) await koerFlade('kode', PROBE_CODE_SESSION, true)
if (MODES.includes('chat')) await koerFejl('chat', PROBE_CHAT_FEJL, false)
if (MODES.includes('kode')) await koerFejl('kode', PROBE_CODE_FEJL, true)
if (browser) await browser.close()
console.log(`MAALING ${JSON.stringify(ud)}`)
