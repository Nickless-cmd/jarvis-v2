import http from 'node:http'
import fs from 'node:fs'
import path from 'node:path'
import { createHash } from 'node:crypto'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const DESK_DIR = path.resolve(__dirname, '..')
const REPO_ROOT = path.resolve(DESK_DIR, '../..')
const DIST_DIR = path.join(DESK_DIR, 'dist')
const AUDIT_DIR = path.join(REPO_ROOT, 'docs/audits/2026-12-04-desk-visual-reproduction')
// Tre ADSKILTE mapper. Før lå referencer, skud og sammenligninger i samme mappe,
// og et skud blev skrevet under navnet "ref-XX.png" — så et skud kunne læses som
// en reference og sammenligningen kunne aldrig modsige sig selv.
const REF_DIR = path.join(AUDIT_DIR, 'referencer')
const SHOT_DIR = path.join(AUDIT_DIR, 'skud')
const OUT_DIR = path.join(AUDIT_DIR, 'sammenligning')
const SOURCE_REF_DIR = '/home/bs/.jarvis-v2/shared/desk-referencer'
for (const d of [REF_DIR, SHOT_DIR, OUT_DIR]) fs.mkdirSync(d, { recursive: true })

const RUNTIME_JSON = '/home/bs/.jarvis-v2/config/runtime.json'
const runtimeCfg = JSON.parse(fs.readFileSync(RUNTIME_JSON, 'utf8'))
const AUTH_TOKEN = runtimeCfg.system_api_token
const API_TARGET = 'http://127.0.0.1:8080'

const LAUNCH_PATH = fs.existsSync(path.join(REPO_ROOT, '.claude/launch.json'))
  ? path.join(REPO_ROOT, '.claude/launch.json')
  : '/media/projects/jarvis-v2/.claude/launch.json'
const LAUNCH_SERVERS = fs.existsSync(LAUNCH_PATH)
  ? (JSON.parse(fs.readFileSync(LAUNCH_PATH, 'utf8')).servers ?? [])
  : []

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.woff2': 'font/woff2',
  '.woff': 'font/woff',
  '.json': 'application/json',
}

function startStaticProxyServer() {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const urlPath = (req.url || '/').split('?')[0]
      // Serve built dist assets if file exists
      let filePath = path.join(DIST_DIR, urlPath === '/' ? 'index.html' : urlPath)
      if (fs.existsSync(filePath) && fs.statSync(filePath).isFile()) {
        const ext = path.extname(filePath)
        res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' })
        fs.createReadStream(filePath).pipe(res)
        return
      }
      // Proxy API routes to live Jarvis backend
      const proxyReq = http.request(
        `${API_TARGET}${req.url}`,
        {
          method: req.method,
          headers: { ...req.headers, host: '127.0.0.1:8080' },
        },
        (proxyRes) => {
          res.writeHead(proxyRes.statusCode || 502, proxyRes.headers)
          proxyRes.pipe(res)
        },
      )
      proxyReq.on('error', () => {
        res.writeHead(502, { 'Content-Type': 'application/json' })
        res.end(JSON.stringify({ error: 'proxy_failed' }))
      })
      req.pipe(proxyReq)
    })
    server.listen(0, '127.0.0.1', () => {
      const addr = server.address()
      resolve({ server, port: addr.port, origin: `http://127.0.0.1:${addr.port}` })
    })
  })
}

async function wait(ms) {
  return new Promise((r) => setTimeout(r, ms))
}

async function dismissInitialDialogs(page) {
  for (let i = 0; i < 5; i++) {
    const noticeBtn = page.locator('.ai-notice-overlay button').first()
    if ((await noticeBtn.count()) > 0 && (await noticeBtn.isVisible())) {
      await noticeBtn.click()
      await wait(250)
      continue
    }
    const introBtn = page.locator('dialog[open] button:has-text("Forstået"), dialog[open] button:has-text("Fortsæt"), dialog[open] button:has-text("Luk"), dialog[open] button.primary, dialog[open] button').last()
    if ((await introBtn.count()) > 0 && (await introBtn.isVisible())) {
      await introBtn.click()
      await wait(250)
      continue
    }
    break
  }
}

async function enterCodeSession(page) {
  await dismissInitialDialogs(page)
  // Switch to Code mode via ModeDropdown ("Chat" -> "Code")
  const ddBtn = page.locator('.mode-dd-btn').first()
  if ((await ddBtn.count()) > 0) {
    await ddBtn.click()
    await wait(300)
    const codeOpt = page.locator('[role="option"]:has-text("Code")').first()
    if ((await codeOpt.count()) > 0) {
      await codeOpt.click()
      await wait(800)
    }
  }
  // Wait for CodeView header to mount
  await page.getByRole('button', { name: 'Vis/skjul terminal' }).waitFor({ timeout: 10000 })
}

async function setPanels(page, state) {
  const keys = {
    env: 'jarvis-desk:panel:env',
    terminal: 'jarvis-desk:panel:terminal',
    changes: 'jarvis-desk:panel:changes',
    browser: 'jarvis-desk:panel:browser',
    files: 'jarvis-desk:panel:files',
    jobs: 'jarvis-desk:panel:jobs',
  }
  const labels = {
    env: 'Vis/skjul miljø-felt',
    terminal: 'Vis/skjul terminal',
    changes: 'Vis/skjul ændringer',
    browser: "Vis/skjul Jarvis' browser",
    files: 'Vis/skjul filer',
    jobs: 'Vis/skjul baggrundsjob',
  }
  for (const [k, want] of Object.entries(state)) {
    const btn = page.getByRole('button', { name: labels[k] })
    const count = await btn.count()
    if (count === 0) continue
    const cls = (await btn.first().getAttribute('class')) || ''
    const isOpen = cls.includes('active')
    if (isOpen !== Boolean(want)) {
      await btn.first().click()
      await wait(180)
    }
  }
  await wait(350)
}

async function measureGeometry(page) {
  return page.evaluate(() => {
    const conv = document.querySelector('.desk-conversation-col')
    const tw = document.querySelector('.transcript-wrap')
    const comp = document.querySelector('.composer-area .composer') || document.querySelector('.composer') || document.querySelector('.composer-area')
    const dock = document.querySelector('.desk-dock')
    const envCol = document.querySelector('.desk-env-col')
    const toolsCol = document.querySelector('.desk-tools-col')
    const head = document.querySelector('.chatview-head')
    const rect = (el) => {
      if (!el) return null
      const r = el.getBoundingClientRect()
      return {
        left: Math.round(r.left),
        right: Math.round(r.right),
        top: Math.round(r.top),
        bottom: Math.round(r.bottom),
        width: Math.round(r.width),
        height: Math.round(r.height),
        centerX: Math.round((r.left + r.right) / 2),
      }
    }
    const convR = rect(conv)
    const twR = rect(tw)
    const compR = rect(comp)
    const dockR = rect(dock)
    const overlap = convR && dockR ? Math.max(0, convR.right - dockR.left) : 0
    const rightOverflow = dockR ? Math.max(0, dockR.right - window.innerWidth) : 0
    const composerClip = convR && compR ? Math.max(0, convR.left - compR.left, compR.right - convR.right) : 0
    const centerDelta = (twR || convR) && compR ? Math.abs((twR || convR).centerX - compR.centerX) : null
    return {
      viewport: { width: window.innerWidth, height: window.innerHeight },
      head: rect(head),
      conv: convR,
      transcriptWrap: twR,
      composer: compR,
      dock: dockR,
      envCol: rect(envCol),
      toolsCol: rect(toolsCol),
      overlapPx: overlap,
      rightOverflowPx: rightOverflow,
      composerClipPx: composerClip,
      centerDeltaPx: centerDelta,
    }
  })
}

// Tager ET skud af hele vinduet og skriver det i skud/-mappen.
// Skriver ALDRIG en fil med "ref" i navnet: en reference kan kun komme fra
// de originale billeder, ikke fra agentens egen optagelse.
// cropWidth beholdes i signaturen for kalderne men bruges ikke — udsnittet
// laves i sammenligningen, hvor det kan efterprøves mod referencen.
async function shootRef(page, num, cropWidth) {
  void cropWidth
  const tag = String(num).padStart(2, '0')
  const fullPath = path.join(SHOT_DIR, `skud-${tag}.png`)
  await page.screenshot({ path: fullPath })
  const buf = fs.readFileSync(fullPath)
  return {
    fullPath,
    bytes: buf.length,
    // Identisk indhold i to "forskellige" tilstande er en fejl i optagelsen,
    // ikke en visuel lighed — hashen gør den fejl synlig i measurements.json.
    sha: createHash('sha256').update(buf).digest('hex').slice(0, 16),
  }
}

async function scrollEnvironmentToLowerSections(page) {
  // The live audit data can be shorter than the reference data. Expand the
  // connector list first so the panel has a real scroll range, then verify
  // that Chromium actually moved the scroll container before taking shot 03.
  const showMore = page.locator('.miljoe .miljoe-show-more:has-text("Show more")').first()
  if ((await showMore.count()) > 0 && (await showMore.isVisible())) {
    await showMore.click()
    await wait(250)
  }

  const scroll = await page.evaluate(() => {
    const panel = document.querySelector('.miljoe')
    if (!panel) return null
    const before = panel.scrollTop
    panel.scrollTop = panel.scrollHeight
    return {
      before: Math.round(before),
      after: Math.round(panel.scrollTop),
      clientHeight: Math.round(panel.clientHeight),
      scrollHeight: Math.round(panel.scrollHeight),
    }
  })
  if (!scroll || scroll.after <= scroll.before) {
    throw new Error(`Shot 03 did not enter a scrolled Environment state: ${JSON.stringify(scroll)}`)
  }
  return scroll
}

async function main() {
  const { server, origin } = await startStaticProxyServer()
  const measurements = {
    timestamp: new Date().toISOString(),
    liveApiTarget: API_TARGET,
    shots: {},
    dynamicChecks: {},
  }

  const browser = await chromium.launch({ headless: true })
  try {
    const context = await browser.newContext({
      viewport: { width: 1440, height: 1076 },
      deviceScaleFactor: 1,
    })

    // Minimal Electron bridge shim so the real Electron renderer build talks to live API
    await context.addInitScript(({ apiOrigin, token, launchServers }) => {
      localStorage.setItem('jarvis:web-auth', JSON.stringify({ origin: apiOrigin, authToken: token }))
      // Reset panel widths & states cleanly
      localStorage.setItem('jarvis-desk:env-bredde', '412')
      localStorage.setItem('jarvis-desk:skinne-bredde', '575')
      localStorage.setItem('jarvis-desk:panel:env', 'false')
      localStorage.setItem('jarvis-desk:panel:terminal', 'false')
      localStorage.setItem('jarvis-desk:panel:changes', 'false')
      localStorage.setItem('jarvis-desk:panel:browser', 'false')
      localStorage.setItem('jarvis-desk:panel:files', 'false')
      localStorage.setItem('jarvis-desk:panel:jobs', 'false')

      const tabs = []
      window.jarvisDesk = {
        config: {
          get: async () => ({ apiBaseUrl: apiOrigin, authToken: token }),
          set: async () => true,
        },
        launch: {
          laes: async () => launchServers,
        },
        browser: {
          saetRect: async () => true,
          saetSynlig: async () => true,
          faner: async () => tabs,
          vaelg: async () => true,
          luk: async () => true,
          aabn: async (url) => {
            const tab = { id: tabs.length + 1, url, titel: url, aktiv: true, kanTilbage: false, kanFrem: false, henter: false }
            tabs.forEach((t) => { t.aktiv = false })
            tabs.push(tab)
            return tab
          },
          naviger: async () => true,
          tilbage: async () => true,
          frem: async () => true,
          genindlaes: async () => true,
        },
      }
    }, { apiOrigin: origin, token: AUTH_TOKEN, launchServers: LAUNCH_SERVERS })

    const page = await context.newPage()
    await page.goto(origin, { waitUntil: 'networkidle' })
    await wait(1000)
    await dismissInitialDialogs(page)

    // ── CHATVIEW ACTIVE CONVERSATION CHECK (transcript + composer centering & maximize preservation) ──
    const activeChatSess = page.locator('.session-item:has-text("E2E visible-cache")').first()
    if ((await activeChatSess.count()) > 0) {
      await activeChatSess.click()
      await wait(900)
      const chatBase = await measureGeometry(page)
      // Open Browser + Miljø in ChatView (Browser button + HeaderMere -> Miljø)
      await page.getByRole('button', { name: "Vis/skjul Jarvis' browser" }).click()
      await wait(400)
      const chatWithBrowser = await measureGeometry(page)
      // Verify conversation DOM identity & scrollTop preservation across maximize/restore in active ChatView
      await page.evaluate(() => {
        window.__chatConvNode = document.querySelector('.desk-conversation-col')
        window.__chatTranscriptNode = document.querySelector('.transcript')
        const t = document.querySelector('.transcript')
        if (t) t.scrollTop = 40
      })
      await page.locator('.jbrowser button[aria-label="Fuld visning"]').click()
      await wait(300)
      const chatMaxGeom = await measureGeometry(page)
      await page.locator('.jbrowser button[aria-label="Formindsk"]').click()
      await wait(300)
      const chatRestored = await page.evaluate(() => ({
        convSameNode: window.__chatConvNode === document.querySelector('.desk-conversation-col'),
        transcriptSameNode: window.__chatTranscriptNode === document.querySelector('.transcript'),
        scrollTopAfter: document.querySelector('.transcript')?.scrollTop ?? null,
      }))
      // Close Browser in ChatView before switching to CodeView
      await page.getByRole('button', { name: "Vis/skjul Jarvis' browser" }).click()
      await wait(300)
      measurements.dynamicChecks.activeChatConversation = {
        baseline: { convW: chatBase.conv?.width, centerDeltaPx: chatBase.centerDeltaPx, overlapPx: chatBase.overlapPx },
        withBrowser: { convW: chatWithBrowser.conv?.width, dockW: chatWithBrowser.dock?.width, centerDeltaPx: chatWithBrowser.centerDeltaPx, overlapPx: chatWithBrowser.overlapPx },
        maximizedDockW: chatMaxGeom.dock?.width,
        restored: chatRestored,
      }
    }

    await enterCodeSession(page)

    // Measure baseline (0 panels open)
    await setPanels(page, { env: false, terminal: false, changes: false, browser: false, files: false, jobs: false })
    measurements.dynamicChecks.baseline0Panels = await measureGeometry(page)

    // ── BILLEDE 01: Miljø kompakt standardvisning (412×1076) ──
    await setPanels(page, { env: true, terminal: false, changes: false, browser: false, files: false, jobs: false })
    await wait(600)
    measurements.shots['01'] = { ...(await shootRef(page, 1, 412)), geom: await measureGeometry(page) }

    // ── BILLEDE 02: Udvidet Context + Connectors (412×1076) ──
    await page.locator('.miljoe button:has-text("Context")').click()
    await wait(300)
    await page.locator('.miljoe button:has-text("Connectors")').click()
    await wait(500)
    measurements.shots['02'] = { ...(await shootRef(page, 2, 412)), geom: await measureGeometry(page) }

    // ── BILLEDE 03: Miljø scrolladfærd og nedre sektioner (412×1076) ──
    const envScroll = await scrollEnvironmentToLowerSections(page)
    await wait(300)
    measurements.shots['03'] = { ...(await shootRef(page, 3, 412)), geom: await measureGeometry(page), envScroll }
    if (measurements.shots['02'].sha === measurements.shots['03'].sha) {
      throw new Error(`Shots 02 and 03 are byte-identical (${measurements.shots['03'].sha})`)
    }

    // Scroll Miljø back to top for later shots
    await page.evaluate(() => {
      const m = document.querySelector('.miljoe')
      if (m) m.scrollTop = 0
    })

    // ── BILLEDE 04: Selvstændigt baggrundspanel (575×1076) ──
    await setPanels(page, { env: false, terminal: false, changes: false, browser: false, files: false, jobs: true })
    await wait(500)
    measurements.shots['04'] = { ...(await shootRef(page, 4, 575)), geom: await measureGeometry(page) }

    // ── BILLEDE 05: Selvstændigt terminalpanel (575×1076) ──
    await setPanels(page, { env: false, terminal: true, changes: false, browser: false, files: false, jobs: false })
    await wait(600)
    measurements.shots['05'] = { ...(await shootRef(page, 5, 575)), geom: await measureGeometry(page) }

    // ── BILLEDE 06: Selvstændigt ændringspanel (575×1076) ──
    await setPanels(page, { env: false, terminal: false, changes: true, browser: false, files: false, jobs: false })
    await wait(600)
    measurements.shots['06'] = { ...(await shootRef(page, 6, 575)), geom: await measureGeometry(page) }

    // ── BILLEDE 07: Selvstændigt browserpanel (1013×1076) ──
    await page.evaluate(() => localStorage.setItem('jarvis-desk:skinne-bredde', '900'))
    await setPanels(page, { env: false, terminal: false, changes: false, browser: true, files: false, jobs: false })
    await wait(600)
    measurements.shots['07'] = { ...(await shootRef(page, 7, 1013)), geom: await measureGeometry(page) }

    // Reset tools width to 520 for single/combo shots
    await page.evaluate(() => localStorage.setItem('jarvis-desk:skinne-bredde', '520'))

    // ── BILLEDE 08: Selvstændigt filpanel (548×1076) ──
    await setPanels(page, { env: false, terminal: false, changes: false, browser: false, files: true, jobs: false })
    await wait(700)
    measurements.shots['08'] = { ...(await shootRef(page, 8, 548)), geom: await measureGeometry(page) }

    // ── BILLEDE 09: Miljø (expanded) + Terminal + Ændringer (927×1076) ──
    await setPanels(page, { env: true, terminal: true, changes: true, browser: false, files: false, jobs: false })
    await wait(400)
    await page.locator('.miljoe button:has-text("Context")').click()
    await page.locator('.miljoe button:has-text("Connectors")').click()
    await wait(500)
    measurements.shots['09'] = { ...(await shootRef(page, 9, 927)), geom: await measureGeometry(page) }

    // ── BILLEDE 10: Miljø (expanded) + Ændringer + Browser (927×1076) ──
    await setPanels(page, { env: true, terminal: false, changes: true, browser: true, files: false, jobs: false })
    await wait(500)
    measurements.shots['10'] = { ...(await shootRef(page, 10, 927)), geom: await measureGeometry(page) }

    // ── BILLEDE 11: Samme kombination med kompakt Miljø (927×1076) ──
    await page.locator('.miljoe button:has-text("Context")').click()
    await page.locator('.miljoe button:has-text("Connectors")').click()
    await page.locator('.miljoe button:has-text("Outputs")').click()
    await wait(400)
    measurements.shots['11'] = { ...(await shootRef(page, 11, 927)), geom: await measureGeometry(page) }

    // ── BILLEDE 12: Miljø (kompakt) + Filer + Baggrund (725×1076) ──
    await setPanels(page, { env: true, terminal: false, changes: false, browser: false, files: true, jobs: true })
    await wait(600)
    measurements.shots['12'] = { ...(await shootRef(page, 12, 725)), geom: await measureGeometry(page) }

    // ═══════════════════════════════════════════════════════════════════════
    // DYNAMIC VERIFICATION CHECKS (1–9)
    // ═══════════════════════════════════════════════════════════════════════

    // Check (3) Horizontal resize of Tools col + Vertical splitter resize
    await setPanels(page, { env: true, terminal: true, changes: true, browser: false, files: false, jobs: false })
    await wait(300)
    const beforeDrag = await measureGeometry(page)
    const toolsHandle = page.getByRole('separator', { name: /panelbredden/i })
    const hBox = await toolsHandle.boundingBox()
    if (hBox) {
      await page.mouse.move(hBox.x + 2, hBox.y + 120)
      await page.mouse.down()
      await page.mouse.move(hBox.x - 100, hBox.y + 120, { steps: 10 })
      await page.mouse.up()
      await wait(250)
    }
    const afterHDrag = await measureGeometry(page)

    const vsplit = page.getByRole('separator', { name: /højdefordeling mellem terminal og changes/i })
    const vBox = await vsplit.boundingBox()
    const termBefore = await page.locator('[data-dock-slot="terminal"]').boundingBox()
    if (vBox) {
      const cy = vBox.y + vBox.height / 2
      await page.mouse.move(vBox.x + 120, cy)
      await page.mouse.down()
      await page.mouse.move(vBox.x + 120, cy + 140, { steps: 12 })
      await page.mouse.up()
      await wait(250)
    }
    const termAfter = await page.locator('[data-dock-slot="terminal"]').boundingBox()
    measurements.dynamicChecks.resizing = {
      toolsWidthBefore: beforeDrag.toolsCol?.width,
      toolsWidthAfter: afterHDrag.toolsCol?.width,
      convWidthBefore: beforeDrag.conv?.width,
      convWidthAfter: afterHDrag.conv?.width,
      centerDeltaAfterDrag: afterHDrag.centerDeltaPx,
      overlapAfterDrag: afterHDrag.overlapPx,
      termHeightBefore: Math.round(termBefore?.height ?? 0),
      termHeightAfter: Math.round(termAfter?.height ?? 0),
    }

    // Check (4) + (7) Maximize & Restore without remounting conversation or terminal
    await page.evaluate(() => {
      window.__convNode = document.querySelector('.desk-conversation-col')
      window.__termNode = document.querySelector('.terminalpane')
      const t = document.querySelector('.transcript')
      if (t) t.scrollTop = 120
    })
    const expandBtn = page.locator('.changes-panel button[aria-label="Fuld visning"]')
    await expandBtn.click()
    await wait(300)
    const maximizedGeom = await measureGeometry(page)
    const restoreBtn = page.locator('.changes-panel button[aria-label="Formindsk"]')
    await restoreBtn.click()
    await wait(300)
    const restoredState = await page.evaluate(() => ({
      convSameNode: window.__convNode === document.querySelector('.desk-conversation-col'),
      termSameNode: window.__termNode === document.querySelector('.terminalpane'),
      scrollTopAfter: document.querySelector('.transcript')?.scrollTop ?? null,
    }))
    measurements.dynamicChecks.maximizeRestore = {
      maximizedDockWidth: maximizedGeom.dock?.width,
      ...restoredState,
    }

    // Check (6) Narrow viewport & controlled minimum widths
    await page.setViewportSize({ width: 900, height: 800 })
    await wait(350)
    measurements.dynamicChecks.narrowViewport900 = await measureGeometry(page)
    await page.setViewportSize({ width: 1440, height: 1076 })
    await wait(300)

    await context.close()

    // ═══════════════════════════════════════════════════════════════════════
    // RECORD DYNAMIC LAYOUT & RESIZING VIDEO (1280×720)
    // ═══════════════════════════════════════════════════════════════════════
    const videoCtx = await browser.newContext({
      viewport: { width: 1280, height: 720 },
      recordVideo: { dir: OUT_DIR, size: { width: 1280, height: 720 } },
    })
    await videoCtx.addInitScript(({ apiOrigin, token, launchServers }) => {
      localStorage.setItem('jarvis:web-auth', JSON.stringify({ origin: apiOrigin, authToken: token }))
      localStorage.setItem('jarvis-desk:env-bredde', '300')
      localStorage.setItem('jarvis-desk:skinne-bredde', '420')
      localStorage.setItem('jarvis-desk:panel:env', 'false')
      localStorage.setItem('jarvis-desk:panel:terminal', 'false')
      localStorage.setItem('jarvis-desk:panel:changes', 'false')
      localStorage.setItem('jarvis-desk:panel:browser', 'false')
      localStorage.setItem('jarvis-desk:panel:files', 'false')
      localStorage.setItem('jarvis-desk:panel:jobs', 'false')
      window.jarvisDesk = {
        config: { get: async () => ({ apiBaseUrl: apiOrigin, authToken: token }), set: async () => true },
        launch: { laes: async () => launchServers },
        browser: {
          saetRect: async () => true, saetSynlig: async () => true, faner: async () => [],
          vaelg: async () => true, luk: async () => true, aabn: async () => ({}),
          naviger: async () => true, tilbage: async () => true, frem: async () => true, genindlaes: async () => true,
        },
      }
    }, { apiOrigin: origin, token: AUTH_TOKEN, launchServers: LAUNCH_SERVERS })

    const vpage = await videoCtx.newPage()
    await vpage.goto(origin, { waitUntil: 'networkidle' })
    await wait(900)
    await enterCodeSession(vpage)

    // 1. Open Miljø -> watch conversation & composer shift/center
    await setPanels(vpage, { env: true })
    await wait(700)
    // 2. Expand Context & Connectors
    await vpage.locator('.miljoe button:has-text("Context")').click()
    await wait(500)
    await vpage.locator('.miljoe button:has-text("Connectors")').click()
    await wait(600)
    // 3. Open Terminal + Changes alongside Miljø (billede-09)
    await setPanels(vpage, { env: true, terminal: true, changes: true })
    await wait(700)
    // 4. Horizontal drag resize
    const vh = await vpage.getByRole('separator', { name: /panelbredden/i }).boundingBox()
    if (vh) {
      await vpage.mouse.move(vh.x + 2, vh.y + 150)
      await vpage.mouse.down()
      await vpage.mouse.move(vh.x - 110, vh.y + 150, { steps: 18 })
      await wait(300)
      await vpage.mouse.move(vh.x + 60, vh.y + 150, { steps: 18 })
      await vpage.mouse.up()
      await wait(400)
    }
    // 5. Vertical drag resize between Terminal & Changes
    const vv = await vpage.getByRole('separator', { name: /højdefordeling mellem terminal og changes/i }).boundingBox()
    if (vv) {
      const cy = vv.y + vv.height / 2
      await vpage.mouse.move(vv.x + 120, cy)
      await vpage.mouse.down()
      await vpage.mouse.move(vv.x + 120, cy + 120, { steps: 15 })
      await wait(300)
      await vpage.mouse.move(vv.x + 120, cy - 80, { steps: 15 })
      await vpage.mouse.up()
      await wait(400)
    }
    // 6. Maximize & Restore Changes
    await vpage.locator('.changes-panel button[aria-label="Fuld visning"]').click()
    await wait(700)
    await vpage.locator('.changes-panel button[aria-label="Formindsk"]').click()
    await wait(600)
    // 7. Browser + Changes (billede-10/11)
    await vpage.locator('.miljoe button:has-text("Context")').click()
    await vpage.locator('.miljoe button:has-text("Connectors")').click()
    await setPanels(vpage, { env: true, terminal: false, changes: true, browser: true })
    await wait(700)
    // 8. Files + Background + Miljø (billede-12)
    await setPanels(vpage, { env: true, changes: false, browser: false, files: true, jobs: true })
    await wait(700)
    // 9. Close all panels -> conversation returns to full centered width
    await setPanels(vpage, { env: false, files: false, jobs: false })
    await wait(700)

    const video = vpage.video()
    await videoCtx.close()
    const rawVideoPath = await video.path()
    const finalVideoPath = path.join(OUT_DIR, 'dynamic-layout-demo.webm')
    if (rawVideoPath && fs.existsSync(rawVideoPath)) {
      fs.renameSync(rawVideoPath, finalVideoPath)
      measurements.videoPath = finalVideoPath
    }
  } finally {
    await browser.close()
    server.close()
  }

  fs.writeFileSync(path.join(OUT_DIR, 'measurements.json'), JSON.stringify(measurements, null, 2))
  console.log('VERIFICATION_COMPLETE', JSON.stringify(measurements.dynamicChecks, null, 2))
}

main().catch((err) => {
  console.error(err)
  process.exit(1)
})
