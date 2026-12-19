/**
 * Scenariet `fold`: Unified Round, Synthesis and Fold i den rigtige app.
 * Chat Mode og Code Mode, med video og screenshots.
 *
 * Måler: arbejdsrunder før svaret, synteser, hovedfoldningen, sene runder
 * efter hovedfoldningen, manuel udfoldning og genindlæsning.
 *
 * Skriptet MÅLER kun; dommen fældes i scripts/flade_fold.py.
 */
import { chromium } from 'playwright'
import { mkdirSync } from 'node:fs'

const {
  PROBE_URL, PROBE_TOKEN, PROBE_MODEL, PROBE_SKAERM, PROBE_VIDEO_DIR,
  PROBE_CHAT_SESSION, PROBE_CODE_SESSION, PROBE_BESKED,
} = process.env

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

  // Fold-DOM: Chat bruger .chat-flow-gruppe-ydre, Code bruger .rv-gruppe-ydre.
  // Begge bærer data-aaben="true"|"false".
  const maal = () => page.evaluate(() => {
    const main = document.querySelector('main') || document.body
    const tekst = main.innerText || ''
    const grupper = [...document.querySelectorAll('.chat-flow-gruppe-ydre, .rv-gruppe-ydre')]
    const aabne = grupper.filter((g) => g.getAttribute('data-aaben') === 'true')
    const lukkede = grupper.filter((g) => g.getAttribute('data-aaben') === 'false')
    return {
      tekst,
      foldGrupper: grupper.length,
      aabneGrupper: aabne.length,
      lukkedeGrupper: lukkede.length,
      foldet: lukkede.length >= 1,
      kodeflade: document.querySelectorAll('.codeview').length,
    }
  })

  const ventTekst = (frag) => page.waitForFunction((f) => {
    const el = document.querySelector('main') || document.body
    return ((el && el.innerText) || '').includes(f)
  }, frag, { timeout: 120000 })

  const modeUd = { fejlLog }
  try {
    await aabn()
    await page.locator('textarea').first().waitFor({ timeout: 60000 })
    await page.waitForTimeout(2000)
    const felt = page.locator('textarea').first()
    await felt.fill(PROBE_BESKED)
    await felt.press('Enter')

    // Vent på det leverede svar (hovedfoldningen), derefter den sene runde.
    await ventTekst('FOLDPROBE-svar:')
    await page.waitForTimeout(1500)
    modeUd.efterSvar = await maal()
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-efter-svar.png`, fullPage: true })

    await ventTekst('FOLDPROBE-sen-svar:')
    await page.waitForTimeout(2500)
    modeUd.live = await maal()
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-live.png`, fullPage: true })

    // Manuel udfoldning: klik på den foldede gruppes hoved.
    const lukket = page.locator('.chat-flow-gruppe-ydre[data-aaben="false"], .rv-gruppe-ydre[data-aaben="false"]').first()
    if (await lukket.count() > 0) {
      await lukket.click({ position: { x: 40, y: 12 } }).catch(() => {})
      await page.waitForTimeout(1200)
      modeUd.udfold = { aabenEfter: await page.evaluate(() => {
        const g = document.querySelector('.chat-flow-gruppe-ydre[data-aaben="true"], .rv-gruppe-ydre[data-aaben="true"]')
        return !!g
      }) }
      await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-udfoldet.png`, fullPage: true })
    } else {
      modeUd.udfold = { aabenEfter: false, note: 'ingen foldet gruppe at klikke på' }
    }

    // Genindlæsning: al klient-tilstand er væk.
    await aabn()
    await ventTekst('FOLDPROBE-sen-svar:')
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
