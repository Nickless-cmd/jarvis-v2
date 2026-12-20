/**
 * Scenariet `fold`: Unified Round, Synthesis and Fold i den rigtige app.
 * Chat Mode og Code Mode, med video og screenshots.
 *
 * Måler: arbejdsrunder før svaret, synteser, hovedfoldningen, sene runder
 * efter hovedfoldningen, manuel udfoldning og genindlæsning.
 *
 * Skriptet MÅLER kun; dommen fældes i scripts/flade_fold.py.
 */
import { chromium, _electron } from 'playwright'
import { mkdirSync, mkdtempSync, writeFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { spawn, execFileSync } from 'node:child_process'

const {
  PROBE_URL, PROBE_TOKEN, PROBE_MODEL, PROBE_SKAERM, PROBE_VIDEO_DIR,
  PROBE_CHAT_SESSION, PROBE_CODE_SESSION, PROBE_BESKED,
  PROBE_ELECTRON, PROBE_BACKEND, PROBE_BUILT_PWA, PROBE_PROVIDER,
} = process.env

mkdirSync(PROBE_VIDEO_DIR, { recursive: true })
const browser = PROBE_ELECTRON ? null : await chromium.launch()
const ud = {}

async function koerMode(navn, sessionId, erKode) {
  let app = null, profile = null, frameDir = null, captureLoop = null, captureActive = false
  const frames = []
  let context, page
  if (PROBE_ELECTRON) {
    profile = mkdtempSync(join(tmpdir(), 'fold-desk-profile-'))
    writeFileSync(join(profile, 'config.json'), JSON.stringify({ apiBaseUrl: PROBE_BACKEND, authToken: PROBE_TOKEN,
      appId: 'fold-probe-desk' }), { mode: 0o600 })
    app = await _electron.launch({ executablePath: resolve('node_modules/electron/dist/electron'),
      args: ['.', '--no-sandbox', '--disable-gpu', `--user-data-dir=${profile}`],
      env: process.env })
    context = app.context()
    await app.firstWindow()
    for (let forsog = 0; forsog < 100 && !page; forsog++) {
      page = app.windows().find(p => p.url().startsWith('file:') && !p.url().includes('#'))
      if (!page) await new Promise(resolveWait => setTimeout(resolveWait, 100))
    }
    if (!page) {
      const windows = await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows().map(w => ({
        id: w.id, title: w.getTitle(), url: w.webContents.getURL(), visible: w.isVisible(),
      })))
      await app.close().catch(() => {})
      throw new Error(`Desk-hovedvinduet blev ikke oprettet: ${JSON.stringify(windows)}`)
    }
    await app.evaluate(({ BrowserWindow }) => {
      for (const w of BrowserWindow.getAllWindows()) {
        if (w.webContents.getURL().includes('#')) w.hide()
        else { w.show(); w.focus() }
      }
    })
    frameDir = mkdtempSync(join(tmpdir(), 'fold-desk-frames-'))
    captureActive = true
    captureLoop = (async () => {
      while (captureActive) {
        try {
          const time = performance.now()
          const frame = await page.screenshot({ animations: 'allow' })
          const path = join(frameDir, `${String(frames.length).padStart(6, '0')}.png`)
          writeFileSync(path, frame)
          frames.push({ path, time })
        } catch { /* Navigation can temporarily detach the frame. */ }
        await new Promise(resolveWait => setTimeout(resolveWait, 100))
      }
    })()
  } else {
    context = await browser.newContext({ viewport: { width: 1280, height: 900 },
      recordVideo: { dir: PROBE_VIDEO_DIR, size: { width: 1280, height: 900 } } })
    page = await context.newPage()
  }
  const fejlLog = []
  const netvaerksFejl = []
  page.on('pageerror', (e) => fejlLog.push(`pageerror: ${e}`))
  page.on('console', (m) => { if (m.type() === 'error') fejlLog.push(`console: ${m.text()}`) })
  page.on('response', response => {
    if (response.status() >= 400) {
      const url = new URL(response.url())
      netvaerksFejl.push(`${response.status()} ${url.pathname}`)
    }
  })

  await page.addInitScript(([token, model, sid, code, provider, breakTransport]) => {
    window.__foldWire = []
    window.__foldTransport = { enabled: !!breakTransport, breaks: [], requests: [] }
    const originalFetch = window.fetch
    window.fetch = async (...args) => {
      const response = await originalFetch(...args)
      if (response.headers.get('content-type')?.includes('text/event-stream') && response.body) {
        const reader = response.clone().body.getReader()
        void (async () => {
          const decoder = new TextDecoder()
          let pending = ''
          for (;;) {
            const { done, value } = await reader.read()
            if (done) break
            pending += decoder.decode(value, { stream: true })
            const frames = pending.split(/\r?\n\r?\n/)
            pending = frames.pop() || ''
            for (const frame of frames) {
              const data = frame.split(/\r?\n/).filter(line => line.startsWith('data:')).map(line => line.slice(5).trim()).join('\n')
              try {
                const event = JSON.parse(data)
                if (['content_block_start', 'content_block_delta', 'message_start', 'message_stop', 'system_event'].includes(event.type)) window.__foldWire.push(event)
              } catch { /* non-JSON keepalive */ }
            }
          }
        })().catch(() => {})
      }
      const url = String(args[0])
      if (breakTransport && /\/chat\/(stream\/v2|runs\/[^/]+\/subscribe)/.test(url) && response.body) {
        const stats = window.__foldTransport
        stats.requests.push({ url, method: args[1]?.method || 'GET' })
        const reader = response.body.getReader(), decoder = new TextDecoder()
        let seen = '', failNext = false
        return new Response(new window.ReadableStream({
          async pull(controller) {
            if (failNext) {
              void reader.cancel().catch(() => {})
              controller.error(new TypeError('Injected stream transport failure'))
              return
            }
            const chunk = await reader.read()
            if (chunk.done) { controller.close(); return }
            seen = (seen + decoder.decode(chunk.value, { stream: true })).slice(-16384)
            const trigger = stats.breaks.length === 0 ? /"kind"\s*:\s*"round_start"/
              : stats.breaks.length === 1 ? /"code_answer_start"\s*:\s*true/ : null
            if (trigger?.test(seen)) {
              stats.breaks.push({ url, at: performance.now() })
              failNext = true
            }
            controller.enqueue(chunk.value)
          },
          cancel(reason) { return reader.cancel(reason) },
        }, { highWaterMark: 0 }), { status: response.status, headers: response.headers })
      }
      return response
    }
    localStorage.setItem('jarvis-desk:provChoice', provider || 'ollama')
    localStorage.setItem('jarvis-desk:model', model)
    localStorage.setItem('jarvis:web-auth', JSON.stringify({ origin: location.origin, authToken: token }))
    localStorage.setItem('jarvis-desk:ai-notice-v1', '1')
    if (sid) localStorage.setItem('jarvis-desk:activeSession', sid)
    if (sid && code) {
      localStorage.setItem('jarvis-desk:lastCodeSession', sid)
      localStorage.setItem('jarvis-desk:activeSession:code', sid)
    }
    window.__foldSynligTekst = () => {
      const root = document.querySelector('main') || document.body
      const nodes = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
      const result = []
      while (nodes.nextNode()) {
        const node = nodes.currentNode
        const parent = node.parentElement
        // The user prompt can contain the exact expected markers. Never count
        // the prompt as streamed assistant output when measuring the frontier.
        if (!parent || parent.closest('.msg-user-wrap, [hidden], [inert], [aria-hidden="true"]')) continue
        const style = getComputedStyle(parent)
        if (style.display === 'none' || style.visibility !== 'visible') continue
        const range = document.createRange()
        range.selectNodeContents(node)
        if (range.getClientRects().length) result.push(node.textContent || '')
      }
      return result.join(' ').replace(/\s+/g, ' ').trim()
    }
    window.__foldNodeIds = new WeakMap()
    window.__foldNextNodeId = 1
    window.__foldMediaName = node => node.tagName === 'IMG' ? node.alt : (node.closest('figure')?.querySelector('figcaption')?.firstChild?.textContent || '').trim()
    window.__foldDom = () => {
      const scroller = document.querySelector('.transcript')
      const nodes = [...document.querySelectorAll('img[alt^="fold-probe-"], video.video-block-player, .chat-flow-answer p')]
      const rail = document.querySelector('.chat-flow-answer p')?.closest('.msg-block')
      if (rail && !window.__foldNodeIds.has(rail)) window.__foldNodeIds.set(rail, window.__foldNextNodeId++)
      return {
        scrollTop: scroller?.scrollTop ?? null,
        scrollHeight: scroller?.scrollHeight ?? null,
        railId: rail?.getAttribute('data-rail-id') ?? null,
        railNodeId: rail ? window.__foldNodeIds.get(rail) : null,
        turnKey: rail?.getAttribute('data-turn-key') ?? null,
        runId: rail?.getAttribute('data-run-id') ?? null,
        slots: nodes.map(node => {
          if (!window.__foldNodeIds.has(node)) window.__foldNodeIds.set(node, window.__foldNextNodeId++)
          return { id: window.__foldNodeIds.get(node), type: node.tagName === 'P' ? 'answer' : window.__foldMediaName(node),
            connected: node.isConnected, text: node.tagName === 'P' ? node.textContent : undefined,
            contentId: node.closest('[data-content-id]')?.getAttribute('data-content-id') ?? null }
        }),
      }
    }
  }, [PROBE_TOKEN, PROBE_MODEL, sessionId, erKode, PROBE_PROVIDER, process.env.PROBE_TRANSPORT_BREAKS === '1'])

  const aabn = async () => {
    const url = PROBE_ELECTRON ? pathToFileURL(resolve('dist/index.html')).href : PROBE_URL
    await page.goto(erKode ? url : `${url}?session=${encodeURIComponent(sessionId)}`, { waitUntil: 'domcontentloaded' })
    if (PROBE_ELECTRON && erKode) {
      await page.locator('.mode-dd-btn').first().click()
      await page.getByRole('option', { name: 'Code', exact: true }).click()
    }
  }

  // Fold-DOM: Chat bruger .chat-flow-gruppe-ydre, Code bruger .rv-gruppe-ydre.
  // Begge bærer data-aaben="true"|"false".
  const maal = () => page.evaluate(() => {
    const tekst = window.__foldSynligTekst()
    const grupper = [...document.querySelectorAll('.chat-flow-gruppe-ydre, .rv-gruppe-ydre')]
    const aabne = grupper.filter((g) => g.getAttribute('data-aaben') === 'true')
    const lukkede = grupper.filter((g) => g.getAttribute('data-aaben') === 'false')
    return {
      tekst,
      mediaInWork: document.querySelectorAll('.chat-flow-gruppe-ydre img, .chat-flow-gruppe-ydre video, .chat-flow-runde img, .chat-flow-runde video').length,
      foldGrupper: grupper.length,
      aabneGrupper: aabne.length,
      lukkedeGrupper: lukkede.length,
      foldet: lukkede.length >= 1,
      runder: [...document.querySelectorAll('[data-code-round]')].filter(el =>
        !el.closest('[inert], [hidden], [aria-hidden="true"]') && el.getClientRects().length > 0).length,
      kodeflade: document.querySelectorAll('.codeview').length,
      dom: window.__foldDom(),
    }
  })

  const ventTekst = (frag) => page.waitForFunction((f) => {
    return window.__foldSynligTekst().includes(f)
  }, frag, { timeout: 120000 })

  const modeUd = { fejlLog, netvaerksFejl, byggetPwa: !!PROBE_BUILT_PWA, rigtigElectron: !!PROBE_ELECTRON }
  try {
    await aabn()
    await page.locator('textarea').first().waitFor({ timeout: 60000 })
    await page.waitForTimeout(2000)
    await page.evaluate(() => {
      window.__foldTimeline = []
      window.__foldMounts = []
      window.__foldObserver = new MutationObserver(records => {
        for (const record of records) for (const [kind, nodes] of [['mount', record.addedNodes], ['unmount', record.removedNodes]]) {
          for (const node of nodes) {
            if (node.nodeType !== Node.ELEMENT_NODE) continue
            const selector = 'img[alt^="fold-probe-"], video.video-block-player'
            const images = [...(node.matches(selector) ? [node] : []), ...node.querySelectorAll(selector)]
            for (const img of images) {
              if (!window.__foldNodeIds.has(img)) window.__foldNodeIds.set(img, window.__foldNextNodeId++)
              window.__foldMounts.push({ kind, alt: window.__foldMediaName(img), id: window.__foldNodeIds.get(img),
                time: performance.now(), scrollTop: document.querySelector('.transcript')?.scrollTop ?? null })
            }
          }
        }
      })
      window.__foldObserver.observe(document.body, { childList: true, subtree: true })
      window.__foldTimer = setInterval(() => {
        const groups = [...document.querySelectorAll('.chat-flow-gruppe-ydre')]
        const active = [...document.querySelectorAll('[data-round-state="active"]')].filter(el =>
          !el.closest('[inert], [hidden], [aria-hidden="true"]') && el.getClientRects().length > 0)
        window.__foldTimeline.push({ tekst: window.__foldSynligTekst(),
          mediaInWork: document.querySelectorAll('.chat-flow-gruppe-ydre img, .chat-flow-gruppe-ydre video, .chat-flow-runde img, .chat-flow-runde video').length,
          foldet: groups.some(el => el.getAttribute('data-aaben') === 'false'),
          hovedSynligt: [...document.querySelectorAll('.rv-tur')].some(el =>
            !el.hidden && el.getClientRects().length > 0),
          aktive: active.length, dom: window.__foldDom() })
      }, 100)
    })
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
    modeUd.foerTerminal = await maal()
    // Keep measuring across the real handoff to the server's saved row.
    await page.waitForFunction(() => {
      const image = document.querySelector('img[alt="fold-probe-1.png"]')
      const railId = image?.closest('.msg-block')?.getAttribute('data-rail-id')
      return !!railId && !railId.startsWith('a-')
    }, null, { timeout: 30000 })
    modeUd.live = await maal()
    const observation = await page.evaluate(() => {
      clearInterval(window.__foldTimer); window.__foldObserver.disconnect()
      return { timeline: window.__foldTimeline, mounts: window.__foldMounts, wire: window.__foldWire }
    })
    modeUd.timeline = observation.timeline
    modeUd.mounts = observation.mounts
    modeUd.wire = observation.wire
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-live.png`, fullPage: true })

    // Manuel udfoldning: klik på den foldede gruppes hoved.
    const lukket = page.locator('.chat-flow-gruppe-ydre[data-aaben="false"], .rv-gruppe-ydre[data-aaben="false"]').first()
    if (await lukket.count() > 0) {
      const head = lukket.locator('xpath=preceding-sibling::button[contains(concat(" ",normalize-space(@class)," ")," rv-tur ")][1]')
      await head.click()
      await page.waitForTimeout(1200)
      modeUd.udfold = { aabenEfter: await page.evaluate(() => {
        const g = document.querySelector('.chat-flow-gruppe-ydre[data-aaben="true"], .rv-gruppe-ydre[data-aaben="true"]')
        return !!g
      }), ...(await maal()) }
      await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-udfoldet.png`, fullPage: true })
    } else {
      modeUd.udfold = { aabenEfter: false, note: 'ingen foldet gruppe at klikke på' }
    }

    modeUd.transport = await page.evaluate(() => window.__foldTransport)
    // Genindlæsning: al klient-tilstand er væk.
    await aabn()
    await ventTekst('FOLDPROBE-sen-svar:')
    await page.waitForTimeout(1500)
    modeUd.reload = await maal()
    if (PROBE_BUILT_PWA) {
      modeUd.serviceWorker = await page.evaluate(async () => {
        const reg = await navigator.serviceWorker.getRegistration()
        return { aktiv: !!reg?.active, kontrollerer: !!navigator.serviceWorker.controller }
      })
    }
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-reload.png`, fullPage: true })
  } catch (fejl) {
    modeUd.fejl = String(fejl)
    console.error(`FEJL[${navn}] ${fejl}`)
    console.error((await page.locator('body').innerText().catch(() => '')).slice(0, 1500))
    await page.screenshot({ path: `${PROBE_SKAERM}-${navn}-fejl.png` }).catch(() => {})
  }
  const video = page.video()
  if (captureLoop) {
    captureActive = false
    await captureLoop
    const end = performance.now()
    const manifest = join(frameDir, 'frames.txt')
    const entries = frames.flatMap((frame, i) => [`file '${frame.path}'`,
      `duration ${Math.max(0.001, ((frames[i + 1]?.time ?? end) - frame.time) / 1000).toFixed(3)}`])
    if (frames.length) entries.push(`file '${frames.at(-1).path}'`)
    writeFileSync(manifest, entries.join('\n') + '\n')
    const capture = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', manifest,
      '-fps_mode', 'vfr', '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2', '-c:v', 'libopenh264', '-pix_fmt', 'yuv420p',
      '-movflags', '+faststart', `${PROBE_SKAERM}-${navn}.mp4`], { env: process.env, stdio: ['ignore', 'ignore', 'inherit'] })
    const captureExit = await new Promise(resolveWait => capture.once('close', resolveWait))
    if (captureExit !== 0) fejlLog.push(`videooptagelse sluttede med ${captureExit}`)
    modeUd.optagelseSekunder = frames.length ? (end - frames[0].time) / 1000 : 0
    if (captureExit === 0) {
      const duration = Number(execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1', `${PROBE_SKAERM}-${navn}.mp4`], { encoding: 'utf8' }).trim())
      modeUd.videoSekunder = duration
      if (!Number.isFinite(duration) || Math.abs(duration - modeUd.optagelseSekunder) > Math.max(0.5, modeUd.optagelseSekunder * 0.05)) {
        fejlLog.push(`videoens varighed ${duration}s matcher ikke optagelsestiden ${modeUd.optagelseSekunder}s`)
      }
    }
    rmSync(frameDir, { recursive: true, force: true })
  }
  if (app) await app.close().catch(() => {})
  else await context.close()
  if (video) await video.saveAs(`${PROBE_SKAERM}-${navn}.webm`).catch(() => {})
  if (profile) rmSync(profile, { recursive: true, force: true })
  ud[navn] = modeUd
}

await koerMode('chat', PROBE_CHAT_SESSION, false)
await koerMode('kode', PROBE_CODE_SESSION, true)
if (browser) await browser.close()
console.log(`MAALING ${JSON.stringify(ud)}`)
