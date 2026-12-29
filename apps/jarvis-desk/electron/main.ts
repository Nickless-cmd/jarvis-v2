/**
 * jarvis-desk — Electron main process.
 *
 * Security-first:
 *   - contextIsolation: true (renderer kan IKKE direkte tilgå Node)
 *   - nodeIntegration: false
 *   - sandbox: true (når preload tillader)
 *   - sikker IPC via preload's contextBridge
 *
 * Eneste IPC vi tilbyder renderer er at læse en API-token fra OS keyring
 * (eller stored config) og at skrive den. Selve HTTP/SSE-kommunikationen
 * sker fra renderer via fetch() — main process er ikke en proxy.
 */
import {
  app,
  BrowserWindow,
  ipcMain,
  Menu,
  nativeImage,
  shell,
  session,
  Tray,
  Notification,
  dialog,
  powerMonitor,
} from 'electron'
import { opretFigur, registrerFigurIpc, laesFigurVist, saetFigurVist } from './figur'
import { opretMarkoer, registrerMarkoerIpc } from './markoer'
import { registrerBilledeIpc } from './billede'
import { startReleaseLytter } from './appRelease'
import * as path from 'node:path'
import * as fs from 'node:fs'
import * as os from 'node:os'
import { spawn, type ChildProcess } from 'node:child_process'
import { randomBytes, randomUUID } from 'node:crypto'
import * as geo from './geo'
import { brugbarPlads, husk } from './vinduesplads'
import * as jb from './jarvisBrowser'
import { erTilladtSubframeNavigation, rendererCsp } from './rendererCsp'
import { clearRejectedNativeAuth, mayMigrateLegacyToken, mergeNativeConfig } from './configRecovery'

const isDev = process.env.NODE_ENV === 'development'

/** Engangs-nonce for widget-dokumentets inline-scripts — ét stempel pr.
 *  app-kørsel.
 *
 *  Den bor paa MODUL-niveau med vilje: CSP-headeren sættes i én funktion og
 *  `additionalArguments` i en anden, og begge skal bære PRAECIS samme værdi.
 *  Blev den genereret to steder, ville widget'ens script have en anden nonce
 *  end den policy der skal tillade det — og fejlen ville se ud som om fixet
 *  ikke virkede.
 *
 *  Base64 fordi CSP spec'er nonce-værdien som base64. `randomBytes(16)` er
 *  128 bit: ikke et tal man gætter. */
const WIDGET_NONCE = randomBytes(16).toString('base64')
const APP_NAME = 'J.A.R.V.I.S.'

// GPU-rendering: HW-acceleration er TIL (software-rendering gav glitchy grafik
// ved view-skift på Linux). disable-gpu-sandbox + ignore-gpu-blocklist gør den
// pakkede app robust på NVIDIA/Linux uden at ramme den gamle GPU-sandbox-crash
// ("GPU process isn't usable. Goodbye." / error_code=1002).
// Hvis den crasher igen: sæt app.disableHardwareAcceleration() tilbage som
// første linje og fjern de to ignore/blocklist-switches.
app.commandLine.appendSwitch('disable-gpu-sandbox')
// Jarvis-figuren (electron/figur.ts) er et gennemsigtigt vindue. På Linux
// kræver ægte gennemsigtighed at Chromium vælger et ARGB-visual; uden
// switchen tegnes den gennemsigtige baggrund sort.
if (process.platform === 'linux') app.commandLine.appendSwitch('enable-transparent-visuals')
app.commandLine.appendSwitch('ignore-gpu-blocklist')
// KRITISK for cross-device realtime (Bjørn 2026-06-20): Chromium throttler
// renderer-timere (setInterval) i ufokuserede/okkluderede vinduer → active-runs-
// pollet + transcript-refresh fryser til ~1/4s når desk-vinduet ikke er i fokus
// (netop når man tager over fra mobil). webPreferences.backgroundThrottling:false
// alene var IKKE nok på Linux. Disse switches slår throttlingen helt fra.
app.commandLine.appendSwitch('disable-background-timer-throttling')
app.commandLine.appendSwitch('disable-renderer-backgrounding')
app.commandLine.appendSwitch('disable-backgrounding-occluded-windows')
// KRITISK på macOS (Bjørn 2026-06-21): den native occlusion-beregning giver
// falske positiver → Chromium throttler hele renderer'en til ~0 FPS selv når
// vinduet ER synligt → CSS-animationer (spinner) dør + streaming/DOM-opdateringer
// halter. disable-backgrounding-occluded-windows alene rører ikke selve
// occlusion-DETEKTIONEN. Slå den fra helt.
app.commandLine.appendSwitch('disable-features', 'CalculateNativeWinOcclusion')
// KRITISK for samtale-mode (Bjørn 2026-07-11): Chromium's default autoplay-policy
// (document-user-activation-required) blokerer programmatisk audio.play() når det
// sker EFTER en lang async-kæde (STT→LLM-svar), fordi mic-tryk-aktiveringen er udløbet.
// → Jarvis' TTS-svar afspilles aldrig (grøn "taler", men total stilhed uanset output-
// enhed). Tillad autoplay uden gestus, så hans stemme faktisk når brugeren.
app.commandLine.appendSwitch('autoplay-policy', 'no-user-gesture-required')

// «Læs op» under beskederne (Bjørn 18/9-2026: «læs op virker heller ikk»).
// Chromium på Linux taler gennem speech-dispatcher, og den bro er SLÅET FRA
// som standard — uden dette flag returnerer speechSynthesis.getVoices() en
// tom liste, og speak() gør derfor ingenting og siger ingenting.
// Maskinen har stemmerne i forvejen (espeak-ng + speech-dispatcher målt
// 18/9); det var kun broen der manglede.
app.commandLine.appendSwitch('enable-speech-dispatcher')

// Suppress dev-only CSP warnings i renderer. Vi VED at vi har 'unsafe-eval'
// i dev — det er for at Vite kan HMR'e. Prod-CSP er stram.
if (isDev) {
  process.env.ELECTRON_DISABLE_SECURITY_WARNINGS = 'true'
}

// Brugerdata-mappe — bruges til at gemme auth token + config.
// På Linux: ~/.config/jarvis-desk/
const userDataDir = app.getPath('userData')
const configPath = path.join(userDataDir, 'config.json')

interface ChannelPluginConfig {
  id: string
  name: string
  botToken: string   // KLIENT-side, sendes aldrig til Jarvis-serveren (§5.2)
  serverId: string
}

interface AppConfig {
  apiBaseUrl: string
  authToken: string | null
  // UUID4 sat ved første launch (TOTP Fase 2). Binder denne installation
  // kryptografisk til owner-sessionen: owner i sin egen app (matchende app_id)
  // kræver ingen TOTP; fremmed kontekst gør. Persisteres så det er stabilt.
  appId: string
  // Lokale kanal-plugins (TOTP Fase 5): brugerens egne Discord-servere, token lokalt.
  channelPlugins: ChannelPluginConfig[]
}

// Ved app-navn-skift (fx 'Jarvis' → 'J.A.R.V.I.S.') flytter Electrons userData-mappe sig, så den
// gamle config (server-URL + token) bliver forældreløs → brugeren logges ud + "kan ikke nå serveren".
// Selv-heling: find en config med token i en søster-mappe (tidligere app-navn) og arv den.
const LEGACY_DIR_NAMES = ['J.A.R.V.I.S.', 'Jarvis', 'jarvis-desktop', 'jarvis-desk']
function migrateLegacyConfig(): Partial<AppConfig> | null {
  try {
    const parent = path.dirname(userDataDir)
    const currentBase = path.basename(userDataDir)
    for (const name of LEGACY_DIR_NAMES) {
      if (name === currentBase) continue
      const legacy = path.join(parent, name, 'config.json')
      if (!fs.existsSync(legacy)) continue
      const d = JSON.parse(fs.readFileSync(legacy, 'utf-8')) as Partial<AppConfig>
      if (d.authToken) return d
    }
  } catch { /* ignore */ }
  return null
}

function loadConfig(): AppConfig {
  let parsed: Partial<AppConfig> = {}
  try {
    parsed = JSON.parse(fs.readFileSync(configPath, 'utf-8')) as Partial<AppConfig>
  } catch {
    parsed = {}
  }
  // Selv-heling ved navne-skift: mangler token her, så arv URL+token fra den gamle app-mappe.
  let migrated = false
  if (mayMigrateLegacyToken(parsed)) {
    const legacy = migrateLegacyConfig()
    if (legacy?.authToken) {
      parsed.authToken = legacy.authToken
      if (!parsed.apiBaseUrl || parsed.apiBaseUrl === 'http://10.0.0.39') parsed.apiBaseUrl = legacy.apiBaseUrl
      if (!parsed.appId && legacy.appId) parsed.appId = legacy.appId
      migrated = true
    }
  }
  const cfg: AppConfig = {
    // Default = PROD-API'en (ikke den interne container-IP 10.0.0.39). Login-skærmen
    // fetcher hardcodet mod api.srvlab.dk, og CSP/CORS bygges fra denne apiBaseUrl —
    // med 10.0.0.39-default blev Google-login blokeret ("Kunne ikke nå serveren") på
    // fresh install / logget ud (3. jul). Eksterne brugere når kun API'et via prod-URL.
    apiBaseUrl: parsed.apiBaseUrl || 'https://api.srvlab.dk',
    authToken: parsed.authToken || null,
    appId: parsed.appId || randomUUID(),
    channelPlugins: Array.isArray(parsed.channelPlugins) ? parsed.channelPlugins : [],
  }
  // Persistér nygenereret app-ID / migreret config med det samme, så det overlever genstart.
  if (!parsed.appId || migrated) {
    try { saveConfig(cfg) } catch { /* non-fatal: regenereres næste gang */ }
  }
  return cfg
}

function saveConfig(cfg: AppConfig): void {
  fs.mkdirSync(userDataDir, { recursive: true })
  fs.writeFileSync(configPath, JSON.stringify(cfg, null, 2), { mode: 0o600 })
}

let mainWindow: BrowserWindow | null = null
let lastNotification: Notification | null = null
let tray: Tray | null = null
let appQuitting = false

// R3 / Electron-lifecycle: main-process ejer aktivt run_id så det kan cancelles
// server-side ved quit (renderer-fetch er upålidelig under shutdown).
let activeRunId: string | null = null
let runApiBaseUrl = ''
let runAuthToken: string | null = null

/**
 * Vis vinduet hvis det er skjult, fokusér det hvis det er bagved.
 */
function showWindow(): void {
  if (!mainWindow) {
    createMainWindow()
    return
  }
  if (mainWindow.isMinimized()) mainWindow.restore()
  mainWindow.show()
  mainWindow.focus()
}

function toggleWindow(): void {
  if (!mainWindow) {
    createMainWindow()
    return
  }
  if (mainWindow.isVisible() && mainWindow.isFocused()) {
    mainWindow.hide()
  } else {
    showWindow()
  }
}

/**
 * Opret system tray icon. På Linux GNOME kræver det at brugeren har
 * en tray-udvidelse (AppIndicator etc.). Funktionen returnerer pænt
 * hvis tray ikke kan oprettes (logger advarsel, fortsætter uden tray).
 */
// ─── Puls systray med tilstande (idle / pulsing / attention) ───
type TrayState = 'idle' | 'working'
let trayState: TrayState = 'idle'
let trayAttention = false
let traySpinTimer: ReturnType<typeof setInterval> | null = null
let traySpinFrame = 0
const TRAY_ROT_FRAMES = 40

// Menulinje-/tray-ikon-størrelse pr. platform. Kilde-PNG er 44×44 (HiDPI). macOS-
// menulinjen vil have ~18pt (ellers fylder ikonet alt for meget — Bjørn 2026-06-21);
// Linux-tray ~22px; Windows skalerer selv 44px fint. Uden resize på darwin brugte
// macOS de rå 44pt → kæmpe ikon.
function _traySize(): { width: number; height: number } | null {
  if (process.platform === 'darwin') return { width: 18, height: 18 }
  if (process.platform === 'linux') return { width: 22, height: 22 }
  return null
}

function trayAsset(name: 'idle' | 'bright' | 'attention') {
  const img = nativeImage.createFromPath(path.join(__dirname, '..', 'assets', `tray-${name}.png`))
  const sz = _traySize()
  return sz ? img.resize(sz) : img
}

function trayRotAsset(frame: number) {
  const n = String(frame % TRAY_ROT_FRAMES).padStart(2, '0')
  const img = nativeImage.createFromPath(path.join(__dirname, '..', 'assets', `tray-rot-${n}.png`))
  const sz = _traySize()
  return sz ? img.resize(sz) : img
}

function applyTrayImage(): void {
  if (!tray) return
  if (trayAttention) { tray.setImage(trayAsset('attention')); return }
  if (trayState === 'working') { tray.setImage(trayRotAsset(traySpinFrame)); return }
  tray.setImage(trayAsset('idle'))
}

function refreshTrayState(): void {
  if (!tray) return
  // Pulsér mærket mens 'working' og IKKE attention; ellers står den stille.
  const shouldSpin = trayState === 'working' && !trayAttention
  if (shouldSpin && !traySpinTimer) {
    // 40 ms = 1,6 s pr. omløb, samme takt som mærket på skærmen (JarvisPulse.css).
    // Før: 100 ms = 4 s, og Bjørn 20/9-2026: «bevæger sig meget langsomt».
    // Timeren kører KUN mens noget arbejder, så de 25 billeder i sekundet
    // koster ikke noget i hvile.
    traySpinTimer = setInterval(() => { traySpinFrame = (traySpinFrame + 1) % TRAY_ROT_FRAMES; applyTrayImage() }, 40)
  } else if (!shouldSpin && traySpinTimer) {
    clearInterval(traySpinTimer); traySpinTimer = null; traySpinFrame = 0
  }
  applyTrayImage()
  tray.setToolTip(
    trayAttention ? 'J.A.R.V.I.S. vil dig noget' : trayState === 'working' ? 'J.A.R.V.I.S. arbejder…' : 'J.A.R.V.I.S.',
  )
}

function createTray(): void {
  try {
    tray = new Tray(trayAsset('idle'))
    tray.setToolTip('J.A.R.V.I.S.')

    const contextMenu = Menu.buildFromTemplate([
      {
        label: 'Vis J.A.R.V.I.S.',
        click: () => showWindow(),
      },
      {
        label: 'Skjul vindue',
        click: () => mainWindow?.hide(),
      },
      {
        // Figuren på skrivebordet (Codex' «Vis eller skjul virtuelt kæledyr»).
        label: 'Vis Jarvis-figuren',
        type: 'checkbox',
        checked: laesFigurVist(),
        click: (item) => { saetFigurVist(item.checked, figurPreload(), indlaesFlade) },
      },
      { type: 'separator' },
      {
        label: 'Genåbn ved login',
        type: 'checkbox',
        checked: app.getLoginItemSettings().openAtLogin,
        click: (item) => {
          app.setLoginItemSettings({ openAtLogin: item.checked })
        },
      },
      { type: 'separator' },
      {
        label: 'Afslut',
        click: () => {
          appQuitting = true
          app.quit()
        },
      },
    ])
    tray.setContextMenu(contextMenu)

    // Klik på tray = toggle window (Linux + Windows). På macOS er det
    // typisk venstre-klik der viser menu, så vi lader det være.
    if (process.platform !== 'darwin') {
      tray.on('click', () => toggleWindow())
    }
  } catch (e) {
    console.warn('[jarvis-desk] kunne ikke oprette tray icon:', (e as Error).message)
    tray = null
  }
}

/** Markér + kopiér + højreklik i chat (Bjørn 2026-06-13: kunne markere men
 *  ikke kopiere). To rod-årsager, begge her:
 *  1) Uden en application-menu findes standard-acceleratorerne (Ctrl+C/V/X/A)
 *     ikke i Electron → Ctrl+C gjorde intet. En skjult Edit-menu (autoHideMenuBar)
 *     registrerer dem globalt uden at fylde i UI'et.
 *  2) Ingen højreklik-context-menu var wired. Vi viser Kopiér/Markér alt på
 *     markeret tekst, og Klip/Kopiér/Indsæt/Markér alt i redigerbare felter. */
function setupEditMenuAndContextMenu(win: BrowserWindow): void {
  // 1) Edit-roller → acceleratorer (skjult menubar, men funktionel).
  Menu.setApplicationMenu(Menu.buildFromTemplate([{ role: 'editMenu' }]))

  // 2) Højreklik-context-menu.
  win.webContents.on('context-menu', (_e, params) => {
    const items: Electron.MenuItemConstructorOptions[] = []
    if (params.isEditable) {
      items.push(
        { label: 'Klip', role: 'cut', enabled: params.editFlags.canCut },
        { label: 'Kopiér', role: 'copy', enabled: params.editFlags.canCopy },
        { label: 'Indsæt', role: 'paste', enabled: params.editFlags.canPaste },
        { type: 'separator' },
        { label: 'Markér alt', role: 'selectAll' },
      )
    } else if (params.selectionText && params.selectionText.trim()) {
      items.push(
        { label: 'Kopiér', role: 'copy' },
        { type: 'separator' },
        { label: 'Markér alt', role: 'selectAll' },
      )
    } else {
      items.push({ label: 'Markér alt', role: 'selectAll' })
    }
    Menu.buildFromTemplate(items).popup({ window: win })
  })
}

/** Samme bundle, en anden flade: `#figur` monterer kun figuren. */
function indlaesFlade(w: BrowserWindow, hash: string): void {
  if (isDev) void w.loadURL(`http://localhost:5174/#${hash}`)
  else void w.loadFile(path.join(__dirname, '../dist/index.html'), { hash })
}

function figurPreload(): string {
  return path.join(__dirname, 'preload.js')
}

function createMainWindow(): void {
  // Pladsen fra sidst — position, stoerrelse og maksimeret (Bjoern 16/9-2026:
  // «husk at appen skal huske position efter restart»). Efterproevet mod de
  // skaerme der ER tilsluttet; ellers ville en frakoblet skaerm lade vinduet
  // aabne uden for alt synligt.
  const plads = brugbarPlads()
  mainWindow = new BrowserWindow({
    width: plads.width,
    height: plads.height,
    ...(plads.x !== undefined && plads.y !== undefined ? { x: plads.x, y: plads.y } : {}),
    minWidth: 960,
    minHeight: 600,
    title: APP_NAME,
    // Maalt i CC 16/9-2026. Den gamle #0d1117 var en blaa rest fra foer
    // paletten blev maalt; den blinkede blaat i det oejeblik vinduet aabner.
    backgroundColor: '#111111',
    autoHideMenuBar: true,
    // Integreret vinduesramme (Bjoern 16/9-2026: «den med luk minimere og
    // forstoer integreret lige som i cc»).
    //
    // macOS faar IKKE vores egne knapper: der er lyskurven en del af systemet,
    // og brugere flytter vinduet og bruger genveje ud fra den. hiddenInset
    // beholder den ægte lyskurv og fjerner kun titelbjaelken.
    ...(process.platform === 'darwin'
      ? { titleBarStyle: 'hiddenInset' as const, trafficLightPosition: { x: 12, y: 14 } }
      // Linux/Windows: skjult titelbjaelke, header og vinduesknapper paa SAMME
      // linje som i CC Desktop (maalt 2.110.0 19/9-2026: _MOTIF_WM_HINTS
      // 0x2,0,0,0,0 · Border 0 · Override Redirect no). Paa Linux goer
      // 'hidden' det samme som frame:false — Electron fjerner rammen for
      // enhver stil der ikke er 'default'. titleBarOverlay (kun win32) og
      // trafficLightPosition (kun darwin) er no-ops her og saettes derfor ikke.
      : { titleBarStyle: 'hidden' as const }),
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      // KRITISK for cross-device realtime (Bjørn 2026-06-20): uden dette
      // throttler Chromium renderer-timere (setInterval) til ~1/min når vinduet
      // er ufokuseret/i baggrunden — netop når man "tager over fra mobilen" og
      // desk-vinduet er i baggrunden. Det frøs active-runs-pollet + transcript-
      // refresh → mobil→desktop opdaterede aldrig. false = polls kører fuldt.
      backgroundThrottling: false,
      // Dev: slå webSecurity fra så CORS ikke blokerer kald til
      // api.srvlab.dk (browser-side fetch tjekker CORS, men curl gør
      // ikke — derfor virker API direkte men ikke via renderer).
      // CSP er stadig aktiv og begrænser hvad der kan eksekveres.
      // Prod: webSecurity tilbage på true.
      webSecurity: !isDev,
      // Samtale-mode: tillad TTS-afspilning uden frisk brugergestus (se autoplay-
      // policy-switchen ovenfor). Sammen sikrer de at audio.play() ikke afvises.
      autoplayPolicy: 'no-user-gesture-required',
      // 27/10-2026: FilPreview viser PDF som blob:-iframe. Chromium's indbyggede
      // PDF-viewer (PDFium) er SLUKKET som default i Electron — uden `plugins`
      // loader iframe'en blob:-URL'en men tegner ingenting: blank rude, ingen
      // fejlbesked. Samme signatur som CSP-blokering; begge rettes samtidig.
      plugins: true,
    },
  })

  if (isDev) {
    mainWindow.loadURL('http://localhost:5174')
    mainWindow.webContents.openDevTools({ mode: 'detach' })
  } else {
    mainWindow.loadFile(path.join(__dirname, '../dist/index.html'))
  }

  // Open external links in OS default browser, not in app.
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('http://') || url.startsWith('https://')) {
      shell.openExternal(url)
    }
    return { action: 'deny' }
  })

  // Var den maksimeret da den blev lukket, aabner den maksimeret igen — og
  // «gendan» giver den stoerrelse den havde FOER maksimeringen.
  if (plads.maximized) mainWindow.maximize()
  husk(mainWindow)

  setupEditMenuAndContextMenu(mainWindow)

  // Uden disse to ville ikonet i vores egen ramme vise noget andet end
  // virkeligheden, saa snart vinduet blev maksimeret UDEN OM knappen —
  // dobbeltklik paa bjaelken, en tastaturgenvej eller vindueshaandteringen.
  const fortaelTilstand = () => {
    mainWindow?.webContents.send('vindue:maksimeretAendret', mainWindow.isMaximized())
  }
  // Browserpanelet skal kende sit vindue før nogen kan åbne en fane i det.
  jb.saetVaert(mainWindow)

  mainWindow.on('maximize', fortaelTilstand)
  mainWindow.on('unmaximize', fortaelTilstand)

  // Når brugeren klikker × → skjul i tray i stedet for at afslutte.
  // Kun hvis tray er oppe — ellers er vi den eneste UI og må lukke for at quit'e.
  mainWindow.on('close', (event) => {
    if (!appQuitting && tray) {
      event.preventDefault()
      mainWindow?.hide()
    }
  })

  mainWindow.on('closed', () => {
    mainWindow = null
  })

  // Når appen får fokus: ryd dock/launcher-badge'en og luk en evt. hængende
  // "opgave færdig"-notifikation. Ellers bliver det grønne tal (1) hængende på
  // ikonet selv efter man har åbnet appen.
  mainWindow.on('focus', () => {
    app.setBadgeCount(0)
    if (lastNotification) { try { lastNotification.close() } catch { /* ignore */ } lastNotification = null }
  })
}

// ─── IPC handlers (only what renderer needs from main) ─────────────────
// ── Vinduesstyring (egen ramme) ───────────────────────────────────────
//
// Uden frame tegner OS'et ingen knapper. Findes disse handlers ikke, kan
// vinduet hverken lukkes eller minimeres fra brugerfladen — derfor er de
// bundet til selve vinduet og ikke til en enkelt flade i renderer'en.
ipcMain.handle('vindue:minimer', () => { mainWindow?.minimize() })
ipcMain.handle('vindue:vekselMaksimer', () => {
  if (!mainWindow) return false
  if (mainWindow.isMaximized()) mainWindow.unmaximize()
  else mainWindow.maximize()
  return mainWindow.isMaximized()
})
ipcMain.handle('vindue:luk', () => { mainWindow?.close() })
ipcMain.handle('vindue:erMaksimeret', () => mainWindow?.isMaximized() ?? false)

// ── Jarvis' browser: rendereren ejer layoutet, main ejer visningen ─────
// Rendereren melder rektanglet for sin pladsholder; main sætter bounds efter
// det. To lag der hver især regnede målet ud ville skride fra hinanden ved
// første ændring af panelbredden.
ipcMain.handle('browser:rect', (_e, r) => { jb.saetRect(r); return true })
ipcMain.handle('browser:synlig', (_e, v: boolean) => { jb.saetSynlig(v); return true })
ipcMain.handle('browser:faner', () => jb.fanebladeliste())
ipcMain.handle('browser:vaelg', (_e, id: number) => { jb.vaelg(id); return true })
ipcMain.handle('browser:luk', (_e, id: number) => { jb.luk(id); return true })
ipcMain.handle('browser:aabn', (_e, url: string) => jb.aabnFane(String(url)))
ipcMain.handle('browser:naviger', (_e, url: string) => { jb.naviger(String(url)); return true })
ipcMain.handle('browser:tilbage', () => { jb.tilbage(); return true })
ipcMain.handle('browser:frem', () => { jb.frem(); return true })
ipcMain.handle('browser:genindlaes', () => { jb.genindlaes(); return true })

// ── Dev-server-liste fra <repo-rod>/.claude/launch.json ─────────────────
// Rendereren har ingen disk-adgang, og `.claude/` er gitignored uden for `public/`.
// Repo-roden ligger 3 niveauer over `dist-electron/` (`apps/jarvis-desk/dist-electron`),
// udledt fra `__dirname` på samme måde som `assets` og `dist/index.html` ovenfor.
interface LaunchServer {
  navn: string
  kommando: string
  port: number
  cwd?: string
}

const launchConfigPath = path.join(__dirname, '..', '..', '..', '.claude', 'launch.json')

function readLaunchServers(): LaunchServer[] {
  try {
    const raw = fs.readFileSync(launchConfigPath, 'utf-8')
    const parsed = JSON.parse(raw) as { servers?: unknown }
    if (!parsed || !Array.isArray(parsed.servers)) return []
    const out: LaunchServer[] = []
    for (const entry of parsed.servers) {
      if (!entry || typeof entry !== 'object') continue
      const r = entry as Record<string, unknown>
      if (typeof r.navn !== 'string' || typeof r.port !== 'number' || !Number.isFinite(r.port)) continue
      out.push({
        navn: r.navn,
        kommando: typeof r.kommando === 'string' ? r.kommando : '',
        port: r.port,
        ...(typeof r.cwd === 'string' ? { cwd: r.cwd } : {}),
      })
    }
    return out
  } catch {
    return []
  }
}

ipcMain.handle('launch:laes', () => readLaunchServers())

/** Widget-dokumentets nonce. Laeses af rendereren én gang pr. widget-mount —
 *  se `WidgetBlock` — saa dens inline-scripts kan baere samme nonce som CSP'en.
 *  Uden dette kørte INTET inline-script i en widget i den pakkede app. */
ipcMain.handle('widget:nonce', () => WIDGET_NONCE)

ipcMain.handle('config:get', () => loadConfig())
ipcMain.handle('config:set', (_event, cfg: Partial<AppConfig>) => {
  // Bevar app-ID — renderer sender kun apiBaseUrl/authToken og må ikke kunne
  // nulstille installationens identitet.
  const existing = loadConfig()
  const next = mergeNativeConfig(existing, {
    apiBaseUrl: cfg.apiBaseUrl,
    authToken: cfg.authToken,
    channelPlugins: cfg.channelPlugins,
  })
  saveConfig(next)
  jb.saetApiAuth(next.apiBaseUrl, next.authToken)
  runApiBaseUrl = next.apiBaseUrl
  runAuthToken = next.authToken
  // Afvist/logget ud login maa ikke efterlade baggrundsklienter med gammelt token.
  if (!next.authToken) stopBackgroundClients()
  else {
    void bootstrapBridge()
    void bootstrapLocalDiscord()
    void bootstrapAppDispatch()
  }
  return true
})

ipcMain.handle('config:clearRejectedAuth', (_event, rejected: { apiBaseUrl: string; authToken: string | null }) => {
  const next = clearRejectedNativeAuth(loadConfig(), rejected)
  if (!next) return false // A newer login or a different server owns the config.
  saveConfig(next)
  jb.saetApiAuth(next.apiBaseUrl, null)
  if (runApiBaseUrl === rejected.apiBaseUrl && runAuthToken === rejected.authToken) {
    runAuthToken = null
  }
  stopBackgroundClients()
  return true
})

// ── Dependency-doctor (§ dep): detektér + installér manglende værktøjer ──
ipcMain.handle('dep:detect', async () => {
  const { detectTools } = await import('./depDoctor')
  return detectTools()
})
ipcMain.handle('dep:install', async (_e, tool: string) => {
  const { installCommand } = await import('./depInstall')
  const { execFile } = await import('node:child_process')
  let pkgManager: 'apt' | 'dnf' | 'pacman' | undefined
  if (process.platform === 'linux') {
    for (const pm of ['apt', 'dnf', 'pacman'] as const) {
      const ok = await new Promise<boolean>((res) =>
        execFile('/bin/sh', ['-c', `command -v ${pm === 'apt' ? 'apt-get' : pm}`], (err) => res(!err)))
      if (ok) { pkgManager = pm; break }
    }
  }
  const c = installCommand(tool, { platform: process.platform, pkgManager })
  if (!c) return { ok: false, log: 'ukendt værktøj' }
  return new Promise<{ ok: boolean; log?: string }>((resolve) => {
    execFile(c.cmd, c.args, { timeout: 300_000 }, (err, stdout, stderr) => {
      resolve({ ok: !err, log: ((stdout || '') + (stderr || '')).slice(-500) })
    })
  })
})

// Eksterne links åbnes i system-browser — kun http/https/mailto (aldrig naviger
// app-vinduet væk, og bloker farlige schemes).
ipcMain.handle('shell:openExternal', (_event, url: string) => {
  if (typeof url === 'string' && /^(https?:|mailto:)/i.test(url)) {
    void shell.openExternal(url)
  }
})

// R3: renderer registrerer aktivt run_id + auth så main kan server-cancelle ved quit.
ipcMain.handle('run:setActive', (_event, runId: string | null) => {
  activeRunId = runId
  trayState = runId ? 'working' : 'idle'
  refreshTrayState()
})
// Systray attention-prik (Jarvis vil noget mens vinduet er skjult/ude af fokus).
ipcMain.handle('tray:attention', (_event, on: boolean) => {
  trayAttention = !!on
  refreshTrayState()
})
ipcMain.handle('run:setAuth', (_event, apiBaseUrl: string, authToken: string | null) => {
  runApiBaseUrl = apiBaseUrl
  runAuthToken = authToken
  // OGSAA browseren. Uden denne linje stod den med opstartens token efter en
  // fornyelse, og symptomet var 401 paa en fil der virkede for et minut siden
  // — den slags fejl man leder efter paa serveren.
  jb.saetApiAuth(apiBaseUrl, authToken)
})
// Renderer pusher den aktuelt fremme session → main kan binde operator_wakeup
// til netop den desk-samtale (i stedet for en frisk/forkert).
ipcMain.handle('run:setSession', async (_event, sessionId: string | null) => {
  try {
    const m = await import('./bridge.js')
    m.setActiveSessionId(sessionId)
  } catch { /* bridge ikke loaded endnu — ignoreres */ }
})
// Native mappe-vælger til Code-mode workstation-workspace (brugerens computer).
ipcMain.handle('dialog:pickFolder', async () => {
  const res = await dialog.showOpenDialog({
    title: 'Vælg en mappe på din computer',
    properties: ['openDirectory', 'createDirectory'],
  })
  if (res.canceled || !res.filePaths.length) return null
  return res.filePaths[0]
})
// Native "opgave færdig"-notifikation når et run slutter. Springes over hvis
// vinduet allerede er i fokus (ingen grund til at notificere/badge når brugeren
// kigger på appen — det er netop dér det grønne tal blev hængende).
function showNativeNotification(title: string, body: string, opts?: { skipWhenFocused?: boolean }): void {
  if (!Notification.isSupported()) return
  if (opts?.skipWhenFocused && mainWindow?.isFocused()) return
  const n = new Notification({
    title: title || 'J.A.R.V.I.S.',
    body: body || 'J.A.R.V.I.S. vil dig noget.',
    icon: trayAsset('bright'),
    silent: false,
  })
  n.on('click', () => {
    app.setBadgeCount(0)
    if (mainWindow) { mainWindow.show(); mainWindow.focus() }
  })
  n.on('close', () => { if (lastNotification === n) lastNotification = null })
  lastNotification = n
  n.show()
}

ipcMain.handle('notify:taskDone', (_event, title: string, body: string) => {
  // Bagudkompat: spring over når vinduet er i fokus (det grønne tal hænger ellers).
  showNativeNotification(title, body || 'Opgaven er færdig.', { skipWhenFocused: true })
})

// Proaktiv device-awareness-notifikation (svar-klar/reminder/initiativ rutet hertil).
// Vis ALTID — også i fokus — for proaktive beskeder er pointen at nå brugeren.
ipcMain.handle('notify:show', (_event, _kind: string, title: string, body: string) => {
  showNativeNotification(title, body)
})

// Sleep/wake-tilstand til device-presence (sovende desktop = ikke routing-kandidat).
let _systemAwake = true
powerMonitor.on('suspend', () => { _systemAwake = false })
powerMonitor.on('resume', () => { _systemAwake = true })
ipcMain.handle('power:isAwake', () => _systemAwake)

// Klientens eget maskinnavn (5/12-2026). Miljø-panelets øverste linje skal vise
// den maskine BRUGEREN sidder ved — ikke den API-server der svarer. `git.host`
// fra `/chat/git-panel` er serverens (socket.gethostname i containeren) eller
// bro-værten, så den kan ikke bruges her. Kun Electron kan svare; en browser kan
// ikke læse værtsnavnet, og PWA'en viser derfor en fast etiket i stedet.
ipcMain.handle('vaert:hostname', () => {
  try { return os.hostname() } catch { return '' }
})

// Geolocation-opslag (Nominatim/ip-api) fra main → renderer kan ikke sætte
// User-Agent som Nominatim kræver. Logikken bor i electron/geo.ts.
ipcMain.handle('geo:geocode', (_e, address: string) => geo.geocode(address))
ipcMain.handle('geo:reverse', (_e, lat: number, lon: number, precise: boolean) => geo.reverse(lat, lon, precise))
ipcMain.handle('geo:ip', () => geo.ipLookup())

// Eksportér en samtale som markdown — via native gem-dialog (renderer-side blob-
// download er upålidelig i Electron). Renderer bygger markdown'en, main skriver
// den til den valgte sti.
ipcMain.handle('session:exportMarkdown', async (_event, markdown: string, suggestedName: string) => {
  const res = await dialog.showSaveDialog({
    title: 'Eksportér samtale',
    defaultPath: suggestedName || 'samtale.md',
    filters: [{ name: 'Markdown', extensions: ['md'] }],
  })
  if (res.canceled || !res.filePath) return false
  await fs.promises.writeFile(res.filePath, markdown, 'utf-8')
  return true
})

// ─── Stream-optagelse (Bjørn 8/9-2026) ────────────────────────────────
//
// «lad os logge mine samtaler over de næste par dage … den skal optage helt
// ude fra klienten, ALT streaming, alt.»
//
// Serverens data kunne ikke forklare det han ser: nul dublerede runder, nul
// retries, udbyder-kald = runder + 1 (arkitektur), og 343 tilfælde af samme
// værktøj i træk men NUL med samme argumenter. Så optagelsen skal ske dér hvor
// han faktisk ser det — i klienten, på de rå SSE-rammer før de parses.
//
// KUN HANS EGNE. Optagelsen bor i HANS desk-app på HANS maskine; andres
// samtaler passerer aldrig denne proces. Det er en stærkere garanti end et
// filter ville være.
//
// Filen er ren tekst med hele samtalen. Derfor: lokal, aldrig sendt nogen
// steder, med en udløbsdato der stopper den af sig selv, og en sletning der
// kan kaldes fra appen.
const captureDir = path.join(userDataDir, 'stream-capture')
const captureStatePath = path.join(captureDir, 'state.json')

type CaptureState = { enabled: boolean; expiresAt: number }

function readCaptureState(): CaptureState {
  try {
    const raw = fs.readFileSync(captureStatePath, 'utf-8')
    const s = JSON.parse(raw) as CaptureState
    if (typeof s.enabled === 'boolean' && typeof s.expiresAt === 'number') return s
  } catch { /* ingen tilstand endnu */ }
  return { enabled: false, expiresAt: 0 }
}

function captureActive(): boolean {
  const s = readCaptureState()
  return s.enabled && Date.now() < s.expiresAt
}

function captureFileForToday(): string {
  const d = new Date()
  const navn = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}.jsonl`
  return path.join(captureDir, navn)
}

ipcMain.handle('capture:setEnabled', async (_e, on: boolean, days: number) => {
  await fs.promises.mkdir(captureDir, { recursive: true })
  const dage = Math.max(1, Math.min(14, Math.floor(days || 3)))
  const state: CaptureState = {
    enabled: !!on,
    expiresAt: on ? Date.now() + dage * 24 * 60 * 60 * 1000 : 0,
  }
  await fs.promises.writeFile(captureStatePath, JSON.stringify(state), 'utf-8')
  return state
})

ipcMain.handle('capture:status', async () => {
  const s = readCaptureState()
  let bytes = 0
  const filer: string[] = []
  try {
    for (const f of await fs.promises.readdir(captureDir)) {
      if (!f.endsWith('.jsonl')) continue
      filer.push(f)
      bytes += (await fs.promises.stat(path.join(captureDir, f))).size
    }
  } catch { /* mappen findes ikke endnu */ }
  return { ...s, active: captureActive(), dir: captureDir, files: filer.sort(), bytes }
})

ipcMain.handle('capture:append', async (_e, lines: string[]) => {
  // Udløbet optagelse skriver ikke — den stopper af sig selv uden at nogen
  // skal huske det.
  if (!captureActive() || !Array.isArray(lines) || lines.length === 0) return false
  await fs.promises.mkdir(captureDir, { recursive: true })
  await fs.promises.appendFile(captureFileForToday(), lines.join('\n') + '\n', 'utf-8')
  return true
})

ipcMain.handle('capture:clear', async () => {
  try {
    for (const f of await fs.promises.readdir(captureDir)) {
      if (f.endsWith('.jsonl')) await fs.promises.unlink(path.join(captureDir, f))
    }
  } catch { /* intet at rydde */ }
  return true
})


// ─── Code-mode terminal (§17) ─────────────────────────────────────────
// Lokal kommando-runner til terminal-ruden i Code mode. Kører KUN på
// brugerens egen maskine (samme model som operator-bridgen) — én kommando
// pr. kald via login-shell, output streames linje-for-linje til renderer.
// Ingen node-pty (undgår native-build i pakning); dækker "kør kommando, se
// output" som spec'ens §17 beskriver. Interaktive TTY-programmer (vim, top)
// understøttes bevidst ikke i v1.
const terminalProcs = new Map<string, ChildProcess>()

function terminalShell(command: string): { cmd: string; args: string[] } {
  if (process.platform === 'win32') {
    return { cmd: 'powershell.exe', args: ['-NoProfile', '-NonInteractive', '-Command', command] }
  }
  const shell = process.env.SHELL || '/bin/bash'
  return { cmd: shell, args: ['-lc', command] }
}

ipcMain.handle('terminal:run', (_event, payload: { id: string; command: string; cwd?: string }) => {
  const { id, command } = payload || {}
  if (!id || typeof command !== 'string') return { ok: false, error: 'ugyldig terminal-anmodning' }
  // Genbrug ikke et kørende id; dræb det gamle først.
  terminalProcs.get(id)?.kill()
  let cwd = payload.cwd && fs.existsSync(payload.cwd) ? payload.cwd : os.homedir()
  try { if (!fs.statSync(cwd).isDirectory()) cwd = os.homedir() } catch { cwd = os.homedir() }
  const { cmd, args } = terminalShell(command)
  let child: ChildProcess
  try {
    child = spawn(cmd, args, { cwd, env: process.env, windowsHide: true })
  } catch (err) {
    return { ok: false, error: err instanceof Error ? err.message : String(err) }
  }
  terminalProcs.set(id, child)
  const send = (channel: string, data: unknown) => {
    if (!mainWindow || mainWindow.isDestroyed()) return
    mainWindow.webContents.send(channel, data)
  }
  child.stdout?.on('data', (b: Buffer) => send('terminal:data', { id, stream: 'stdout', chunk: b.toString('utf-8') }))
  child.stderr?.on('data', (b: Buffer) => send('terminal:data', { id, stream: 'stderr', chunk: b.toString('utf-8') }))
  child.on('error', (err) => {
    send('terminal:data', { id, stream: 'stderr', chunk: `\n[fejl] ${err.message}\n` })
    send('terminal:exit', { id, code: -1 })
    terminalProcs.delete(id)
  })
  child.on('close', (code) => {
    send('terminal:exit', { id, code: code ?? 0 })
    terminalProcs.delete(id)
  })
  return { ok: true }
})

// ─── Central CLI i et RIGTIGT terminalvindue (owner-only fra renderer) ────────
// Åbner `central`-kommandoen i sit EGET OS-terminalvindue (ikke en embedded
// stream). Detached + unref → vinduet lever videre uafhængigt af desk-appen.
ipcMain.handle('central:openCli', () => {
  const TITLE = '◈ CENTRAL — J.A.R.V.I.S CLI'
  // holder terminalen åben hvis `central` fejler/afslutter, så outputtet kan læses.
  const INNER = "central || (echo; echo '[central afsluttede]'; read -n1)"
  try {
    if (process.platform === 'darwin') {
      // macOS: bed Terminal.app køre kommandoen i et nyt vindue.
      const script = `tell application "Terminal" to do script "${INNER.replace(/"/g, '\\"')}"`
      const child = spawn('osascript', ['-e', script], { detached: true, stdio: 'ignore' })
      child.unref()
      return { ok: true }
    }
    if (process.platform === 'win32') {
      // Windows: foretræk Windows Terminal (wt), ellers `cmd /c start`.
      const child = spawn(
        'cmd.exe',
        ['/c', 'start', '""', 'wt', '-w', '0', 'nt', '--title', TITLE, 'cmd', '/k', 'central'],
        { detached: true, stdio: 'ignore', windowsHide: true },
      )
      child.unref()
      return { ok: true }
    }
    // Linux: prøv de gængse terminal-emulatorer i rækkefølge.
    const candidates: { cmd: string; args: string[] }[] = [
      { cmd: 'x-terminal-emulator', args: ['-e', 'bash', '-lc', INNER] },
      { cmd: 'gnome-terminal', args: [`--title=${TITLE}`, '--', 'bash', '-lc', INNER] },
      { cmd: 'konsole', args: ['-p', `tabtitle=${TITLE}`, '-e', 'bash', '-lc', INNER] },
      { cmd: 'xterm', args: ['-T', TITLE, '-e', 'bash', '-lc', INNER] },
    ]
    let lastErr = 'ingen terminal-emulator fundet'
    for (const c of candidates) {
      try {
        const child = spawn(c.cmd, c.args, { detached: true, stdio: 'ignore' })
        // spawn kaster ikke synkront for ukendt binær på alle platforme → fang async.
        let failed = false
        child.on('error', () => { failed = true })
        child.unref()
        // Hvis den ikke fejlede synkront, antag den startede (async ENOENT håndteres
        // ved at prøve næste kun hvis vi kan se den døde straks — bedste indsats).
        if (!failed) return { ok: true }
        lastErr = `${c.cmd}: kunne ikke starte`
      } catch (err) {
        lastErr = err instanceof Error ? err.message : String(err)
      }
    }
    return { ok: false, error: lastErr }
  } catch (err) {
    return { ok: false, error: err instanceof Error ? err.message : String(err) }
  }
})

ipcMain.handle('terminal:signal', (_event, payload: { id: string; signal?: NodeJS.Signals }) => {
  const child = terminalProcs.get(payload?.id)
  if (!child) return { ok: false }
  try { child.kill(payload.signal || 'SIGINT') } catch { /* allerede død */ }
  return { ok: true }
})

// Ryd op i kørende terminaler ved quit (ingen forældreløse processer).
app.on('before-quit', () => {
  for (const child of terminalProcs.values()) { try { child.kill() } catch { /* noop */ } }
  terminalProcs.clear()
})

// ─── Content Security Policy ──────────────────────────────────────────
// Renderer må KUN tale med konfigureret API-base-url. Forbyder inline
// scripts (XSS-beskyttelse), data:-URLs i scripts, og eksterne kald.
app.whenReady().then(() => {
  const cfg = loadConfig()
  const apiOrigin = new URL(cfg.apiBaseUrl).origin
  // Jarvis' browser baerer Bjoerns token mod VORES API og kun der (4/10-2026).
  // Uden den fik han 401 paa husets egne filer i sin egen browser.
  jb.saetApiAuth(cfg.apiBaseUrl, cfg.authToken)
  const wsOrigin = apiOrigin.replace(/^http/, 'ws')
  // Login-skærmen (SetupScreen) fetcher ALTID hardcodet mod prod-API'en — også når der
  // endnu ikke findes en config (fresh install / logget ud → apiOrigin kan være 10.0.0.39).
  // CSP connect-src + CORS-injektion SKAL derfor altid dække prod-API'en, ellers blokeres
  // Google-login. Idempotent hvis apiOrigin allerede ER prod (dubletter i CSP er harmløse).
  const LOGIN_API_ORIGIN = 'https://api.srvlab.dk'
  const LOGIN_WS_ORIGIN = 'wss://api.srvlab.dk'

  // §22.5: auto-update via electron-updater + GitHub releases. autoDownload er
  // FRA — renderer viser UpdateCard og brugeren beslutter (download/genstart).
  // Graceful: hvis dep/release-config mangler (fx dev) fanges alt og bliver no-op.
  void (async () => {
    try {
      const { findLinuxAppImage, wireUpdater } = await import('./autoUpdate')
      if (process.platform === 'linux') {
        const appImage = findLinuxAppImage(process.env, fs.existsSync)
        if (appImage) process.env.APPIMAGE = appImage
      }
      const updMod = await import('electron-updater')
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const up = (updMod as any)?.autoUpdater ?? (updMod as any)?.default?.autoUpdater
      if (!up) return
      const api = wireUpdater(up, (ch, p) => mainWindow?.webContents.send(ch, p), (appImageSti) => {
        // Start den NYE AppImage som en selvstaendig proces og luk den gamle.
        // `app.relaunch()` duer IKKE her: den genstarter processen fra det GAMLE
        // AppImage-mount og ville dermed starte netop den version vi erstattede.
        // Er filen lagt paa plads (det er den, naar vi naar her), virker en
        // manuel start ogsaa — saa fejler spawn, mister vi intet.
        try {
          const barn = spawn(appImageSti, [], {
            detached: true,
            stdio: 'ignore',
            env: { ...process.env, APPIMAGE_SILENT_INSTALL: 'true' },
          })
          barn.unref()
          app.exit(0)
        } catch (e) {
          mainWindow?.webContents.send(
            'update:error',
            `opdateringen ligger klar, men appen kunne ikke genstarte selv: ${String(e)}`,
          )
        }
      })
      ipcMain.handle('update:download', () => api.download())
      ipcMain.handle('update:install', () => api.installNow())
      ipcMain.handle('update:install-now', () => api.downloadAndInstall())
      // Push-vejen (20/9-2026). Serveren opdager selv releasen
      // (apps/api/jarvis_api/routes/app_release.py), lægger den på event-bussen,
      // og /ws bærer den hertil — så vi tjekker i sekunder i stedet for at vente
      // på næste tik. Poll'en nedenfor er kun et sikkerhedsnet hvis forbindelsen
      // er nede: push er primær, poll er backup.
      const releaseLytter = startReleaseLytter({
        apiBaseUrl: cfg.apiBaseUrl,
        authToken: cfg.authToken,
        onRelease: () => { void api.check() },
        log: (m) => console.log(`[release] ${m}`),
      })
      app.on('before-quit', () => releaseLytter.luk())
      api.check()
      setInterval(() => api.check(), 5 * 60_000)
    } catch { /* dep/release-config mangler → no-op */ }
  })()

  // Hvad renderen må bede om. Alt udenfor listen afvises — men listen skal
  // rumme det appen FAKTISK bruger.
  //
  // `media` er mikrofonen til dikter-funktionen; uden den afviser Electron
  // getUserMedia i den pakkede app.
  //
  // `clipboard-sanitized-write` er kopiér-knappen under beskederne (Bjørn
  // 18/9-2026: «kopi ikon under hans beskeder virker ikke»). Handleren sagde
  // nej til alt andet end media, så `navigator.clipboard.writeText()` blev
  // afvist hver gang. Fejlen var usynlig, fordi knappen satte sit flueben
  // uden at se på svaret — se MessageActions, der nu venter på det.
  const TILLADT = new Set(['media', 'clipboard-sanitized-write'])
  session.defaultSession.setPermissionRequestHandler((_wc, permission, callback) => {
    callback(TILLADT.has(permission))
  })
  session.defaultSession.setPermissionCheckHandler((_wc, permission) => TILLADT.has(permission))

  // Shiki behøver WebAssembly i produktion; JavaScript eval er stadig lukket.
  const csp = rendererCsp({
    development: isDev,
    connectOrigins: [apiOrigin, wsOrigin, LOGIN_API_ORIGIN, LOGIN_WS_ORIGIN],
    widgetNonce: WIDGET_NONCE,
  })

  // Kombineret response-headers handler: CSP for vores egne HTML/JS,
  // plus CORS-headers-injection for vores betroede API-origin.
  //
  // Hvorfor inject CORS i klienten? Vi er en Electron-app, ikke en
  // browser-site. Vores renderer origin er localhost:5174 (dev) eller
  // file:// (prod), og API'et lever på en anden origin. API-serveren
  // (jarvis-api) er IKKE altid CORS-konfigureret. I stedet for at kræve
  // server-side ændring tilføjer vi headeren her — sikkert fordi vi
  // KUN gør det for præcis den apiOrigin brugeren har konfigureret.
  // Det er den samme strategi som Electron's egen dokumentation viser
  // for native apps der konsumerer 3rd-party APIs.
  session.defaultSession.webRequest.onHeadersReceived((details, callback) => {
    const isApiRequest = details.url.startsWith(apiOrigin) ||
      details.url.startsWith(wsOrigin) ||
      details.url.startsWith(LOGIN_API_ORIGIN) ||
      details.url.startsWith(LOGIN_WS_ORIGIN)
    const responseHeaders: Record<string, string[]> = {
      ...(details.responseHeaders as Record<string, string[]>),
    }

    // Set CSP for VORES EGEN renderer — ikke for alt der er en mainFrame.
    //
    // Maalt 4/10-2026: denne hook ligger paa `session.defaultSession`, og
    // Jarvis' browser-panel bruger SAMME session (ingen `partition`). Den
    // ubetingede mainFrame-kontrol lagde derfor desk'ets egen CSP oven paa
    // HVERT website Jarvis aabnede — og `script-src 'self'` (uden
    // `'unsafe-inline'`) dræbte alt inline-script paa nettet.
    //
    // Beviset var et A/B i selve panelet: et INLINE script koerte ikke
    // («INLINE: no-js»), mens et EKSTERNT script fra samme vaert koerte
    // («EKSTERNT-SCRIPT-KOER»). Det er praecis signaturen paa `script-src
    // 'self'` uden `'unsafe-inline'`.
    //
    // CSP'en skal beskytte VORES sider, ikke tredjeparters. Derfor afgraenses
    // den til rendererens egen oprindelse: `file://` i prod, dev-serveren i
    // dev — samme to vaerdier som `loadURL`/`loadFile` bruger ovenfor.
    const egenSide = isDev
      ? details.url.startsWith('http://localhost:5174')
      : details.url.startsWith('file://')
    if (egenSide && (details.resourceType === 'mainFrame' || details.resourceType === 'subFrame')) {
      responseHeaders['Content-Security-Policy'] = [csp.join('; ')]
    }

    // Inject CORS for trusted API requests.
    // HTTP headers er case-insensitive — server kan have sendt
    // 'access-control-allow-origin' (lowercase) som vi ikke overskriver
    // hvis vi bare sætter 'Access-Control-Allow-Origin'. Browseren
    // sammenstiller alle casinger → multiple-value error.
    // Strip ALLE casing-varianter af CORS-headers først.
    if (isApiRequest) {
      const corsKeys = [
        'access-control-allow-origin',
        'access-control-allow-methods',
        'access-control-allow-headers',
        'access-control-allow-credentials',
        'access-control-expose-headers',
        'access-control-max-age',
      ]
      for (const key of Object.keys(responseHeaders)) {
        if (corsKeys.includes(key.toLowerCase())) {
          delete responseHeaders[key]
        }
      }
      const rendererOrigin = isDev ? 'http://localhost:5174' : '*'
      responseHeaders['Access-Control-Allow-Origin'] = [rendererOrigin]
      responseHeaders['Access-Control-Allow-Methods'] = [
        'GET, POST, PUT, DELETE, OPTIONS, PATCH',
      ]
      responseHeaders['Access-Control-Allow-Headers'] = [
        'Content-Type, Authorization, Accept, Cache-Control, Last-Event-ID, X-Requested-With',
      ]
      responseHeaders['Access-Control-Allow-Credentials'] = ['true']
      responseHeaders['Access-Control-Expose-Headers'] = [
        'X-Stream-Protocol, Content-Type',
      ]
    }

    callback({ responseHeaders })
  })

  // Håndtér preflight (OPTIONS) requests for API:
  // Returnér 204 No Content direkte i stedet for at proxy til server,
  // så vi sikrer at preflight altid passerer for API-origin uanset
  // server-side CORS-config.
  session.defaultSession.webRequest.onBeforeRequest(
    { urls: [`${apiOrigin}/*`, `${wsOrigin}/*`] },
    (details, callback) => {
      // Vi lader ALLE requests komme igennem — onHeadersReceived ovenfor
      // sørger for CORS-headers på response. Preflight håndteres af
      // serveren, og vi overskriver bare response-headers så browseren
      // godtager det.
      callback({})
    },
  )

  createMainWindow()
  // ── Rul tilbage hvis den netop installerede version ikke kan starte ────────
  // (15/10-2026) `sikkerSwap` skriver en markoer naar den laegger en ny version
  // paa plads. Finder vi den her, er det FORDI appen lige er startet efter en
  // opdatering. Overlever renderer, rydder vi markoeren; gaar renderer ned
  // inden for vinduet, ruller vi tilbage til `.forrige` og genstarter — saa en
  // defekt release ikke kan laase appen ude af sin egen opdatering. Uden dette
  // sad Bjørn 15/10 fast i 0.6.240, fordi opdaterings-UI'et selv var i renderer.
  void (async () => {
    try {
      const sti = process.env.APPIMAGE
      if (!sti) return
      const { afventendeFindes, rydAfventende, rulTilbage } = await import('./autoUpdate')
      if (!afventendeFindes(sti)) return
      const rydMarkoer = setTimeout(() => rydAfventende(sti), 30_000)
      const lyt = (w: BrowserWindow) => {
        w.webContents.on('render-process-gone', () => {
          clearTimeout(rydMarkoer)
          const r = rulTilbage(sti)
          if (!r.ok) return
          try {
            const barn = spawn(sti, [], {
              detached: true,
              stdio: 'ignore',
              env: { ...process.env, APPIMAGE_SILENT_INSTALL: 'true' },
            })
            barn.unref()
          } catch { /* filen ligger paa plads — vi har gjort hvad vi kan */ }
          app.exit(0)
        })
      }
      if (mainWindow) lyt(mainWindow)
      else app.once('browser-window-created', (_e, w) => lyt(w))
    } catch { /* dep/sti mangler → no-op */ }
  })()
  createTray()
  // Jarvis-figuren. Et klik på dens taleboble viser hovedvinduet på den
  // samtale den taler om — også når hovedvinduet var lukket (skjult).
  registrerFigurIpc({
    preload: figurPreload(),
    indlaes: indlaesFlade,
    aabnSamtale: (sessionId) => {
      showWindow()
      if (sessionId) mainWindow?.webContents.send('figur:aabnSamtale', sessionId)
    },
    stemme: () => {
      showWindow()
      mainWindow?.webContents.send('figur:stemme')
    },
    // Slået til/fra fra indstillingerne: tray-menuens flueben skal følge med.
    onVistAendret: () => { try { tray?.destroy() } catch { /* */ } tray = null; createTray() },
  })
  opretFigur(figurPreload(), indlaesFlade)
  // Markør-laget (21/9-2026): viser hvor Jarvis peger, mens han styrer musen.
  // Det ligger ALTID oppe og ignorerer mus, så det koster ingen klik — det
  // tegner kun mens der faktisk peges. Se electron/markoer.ts.
  registrerMarkoerIpc()
  // Billede-IPC (23/9-2026): rækkevisningen viser et billede fra en lokal sti.
  // Main læser filen og giver en data-URL tilbage — CSP'en blokerer file://,
  // og renderer'en har ingen disk-adgang. Se electron/billede.ts.
  registrerBilledeIpc()
  opretMarkoer(figurPreload(), indlaesFlade)
  void bootstrapBridge()
  void bootstrapLocalDiscord()
  void bootstrapAppDispatch()
})

// ─── Operator-bro (JarvisX-bridge) ──────────────────────────────────────
// Outbound WS til Jarvis-runtime: lader Jarvis dispatche operator_*-tools
// (fil, bash, m.m.) tilbage til DENNE maskine. Uden den fejler operator-
// tools med bridge_not_connected. Port af apps/jarvisx/electron/bridge.ts.
let activeBridge: { stop(): void; start(): void } | null = null

async function bootstrapBridge(): Promise<void> {
  try {
    const cfg = loadConfig()
    if (!cfg.apiBaseUrl || !cfg.authToken) return // ikke konfigureret endnu
    // Hent userId via whoami (broen registrerer sig pr. bruger).
    let userId = ''
    try {
      const r = await fetch(new URL('/api/whoami', cfg.apiBaseUrl).toString(), {
        headers: { Authorization: `Bearer ${cfg.authToken}` },
      })
      if (r.ok) userId = String((await r.json() as { user_id?: string })?.user_id || '')
    } catch { /* serveren udleder user_id fra token-claims hvis tom */ }
    const bridgeMod = await import('./bridge.js')
    const current = loadConfig()
    if (current.apiBaseUrl !== cfg.apiBaseUrl || current.authToken !== cfg.authToken) return
    // ── FRA HER OG TIL `start()` MAA DER IKKE VAERE ET TAVST HUL ─────────
    //
    // Maalt paa Bjoern 8/10-2026: broen lukkede 05:58:40 med `client_stop`
    // (denne linje, kaldt fra `config:set` under app-opdateringen) og kom
    // ALDRIG igen. Reconnect-logikken var uskyldig — den havde genforbundet
    // syv sekunder efter serverens genstart samme nat. Det var `stop()` uden
    // en efterfoelger.
    //
    // `stop()` saetter `stopped = true`, og `scheduleReconnect()` returnerer
    // straks paa det flag. Fejler noget mellem de to linjer, er broen derfor
    // permanent doed indtil appen genstartes — og den eneste besked om det
    // gik til `console.warn`, som ingen gemmer. Ni timer uden workstation.
    if (activeBridge) {
      bridgeMod.broLog('bootstrap: stopper den gamle bro foer en ny oprettes')
      try { activeBridge.stop() } catch { /* noop */ }
      activeBridge = null
    }
    activeBridge = new bridgeMod.JarvisXBridge({
      apiBaseUrl: cfg.apiBaseUrl,
      userId,
      authToken: cfg.authToken ?? undefined,
      appId: cfg.appId,
      log: (m: string) => console.log(`[bridge] ${m}`),
    })
    activeBridge.start()
    bridgeMod.broLog('bootstrap: ny bro startet')
    // Resurrect any reminders/wakeups left over from previous runs.
    // Past-due ones fire immediately as catch-up; future ones get fresh
    // setTimeout entries. Safe to call multiple times — idempotent.
    try { bridgeMod.loadAndScheduleEvents?.() } catch (e) {
      console.warn('loadAndScheduleEvents failed:', e)
    }
  } catch (e) {
    console.warn('bridge bootstrap failed:', e)
    // Fejlen SKAL staa i bridge.log — se kommentaren ovenfor. `console.warn`
    // alene er grunden til at ni timers brotab ikke efterlod et spor.
    try {
      const m = await import('./bridge.js')
      m.broLog(`bootstrap FEJLEDE: ${e} — bro=${activeBridge ? 'sat' : 'INGEN'}`)
    } catch { /* bridge.js kunne ikke indlaeses — intet sted at skrive */ }
    // Og broen maa ikke blive liggende stoppet. Et nyt forsoeg, med afstand,
    // saa en forbigaaende fejl (netvaerk, whoami, provider) ikke koster hele
    // sessionens workstation-adgang. Kun ÉT niveau: `bootstrapBridge` kalder
    // sig selv, og `genforsoegPlanlagt` sikrer at et kaos af config:set-kald
    // ikke bliver til en kaskade af timere.
    planlaegBootstrapGenforsoeg()
  }
}

/** Et genforsoeg ad gangen — ellers giver N fejlede bootstraps N timere. */
let genforsoegPlanlagt = false
const BOOTSTRAP_GENFORSOEG_MS = 15_000

function planlaegBootstrapGenforsoeg(): void {
  if (genforsoegPlanlagt) return
  genforsoegPlanlagt = true
  setTimeout(() => {
    genforsoegPlanlagt = false
    void bootstrapBridge()
  }, BOOTSTRAP_GENFORSOEG_MS).unref?.()
}

// ─── Lokal Discord-gateway (TOTP Fase 5 §5.2) ───────────────────────────
// Forbinder til brugerens EGNE Discord-servere (token lokalt). Native server
// uberørt (server-side). Genstartes ved config:set.
let activeLocalDiscord: { stop(): void; sendToChannel(c: string, t: string): Promise<boolean> } | null = null
let activeAppDispatch: { stop(): void } | null = null

function stopBackgroundClients(): void {
  if (activeBridge) { try { activeBridge.stop() } catch { /* noop */ } activeBridge = null }
  if (activeLocalDiscord) { try { activeLocalDiscord.stop() } catch { /* noop */ } activeLocalDiscord = null }
  if (activeAppDispatch) { try { activeAppDispatch.stop() } catch { /* noop */ } activeAppDispatch = null }
}

async function bootstrapLocalDiscord(): Promise<void> {
  try {
    const cfg = loadConfig()
    if (activeLocalDiscord) { try { activeLocalDiscord.stop() } catch { /* noop */ } activeLocalDiscord = null }
    if (!cfg.channelPlugins.length || !cfg.apiBaseUrl || !cfg.authToken) return
    const mod = await import('./localDiscordGateway.js')
    const current = loadConfig()
    if (current.apiBaseUrl !== cfg.apiBaseUrl || current.authToken !== cfg.authToken) return
    const gw = new mod.LocalDiscordGateway({
      apiBaseUrl: cfg.apiBaseUrl,
      authToken: cfg.authToken ?? undefined,
      log: (m: string) => console.log(`[localDiscord] ${m}`),
    })
    gw.start(cfg.channelPlugins)
    activeLocalDiscord = gw
  } catch (e) {
    console.warn('localDiscord bootstrap failed:', e)
  }
}

// §18.5 Fase 2: poll serveren for runtime→app instruktioner og udfør lokalt
// (notifikationer + proaktive Discord-beskeder). Genstartes ved config:set.
async function bootstrapAppDispatch(): Promise<void> {
  try {
    const cfg = loadConfig()
    if (activeAppDispatch) { try { activeAppDispatch.stop() } catch { /* noop */ } activeAppDispatch = null }
    if (!cfg.apiBaseUrl || !cfg.authToken) return
    const mod = await import('./appDispatchWatcher.js')
    const current = loadConfig()
    if (current.apiBaseUrl !== cfg.apiBaseUrl || current.authToken !== cfg.authToken) return
    const w = new mod.AppDispatchWatcher({
      apiBaseUrl: cfg.apiBaseUrl,
      authToken: cfg.authToken ?? undefined,
      sendDiscord: (c: string, t: string) => activeLocalDiscord?.sendToChannel(c, t) ?? Promise.resolve(false),
      log: (m: string) => console.log(`[appDispatch] ${m}`),
    })
    w.start()
    activeAppDispatch = w
  } catch (e) {
    console.warn('appDispatch bootstrap failed:', e)
  }
}

// Single instance lock — anden start fokuserer eksisterende vindue
// i stedet for at åbne to vinduer.
const gotSingleInstance = app.requestSingleInstanceLock()
if (!gotSingleInstance) {
  app.quit()
} else {
  app.on('second-instance', () => {
    showWindow()
  })
}

app.on('before-quit', () => {
  appQuitting = true
  try { activeBridge?.stop() } catch { /* best-effort */ }
  try { activeLocalDiscord?.stop() } catch { /* best-effort */ }
  try { activeAppDispatch?.stop() } catch { /* best-effort */ }
  // Best-effort server-cancel af aktivt run (renderer kan ikke pålideligt
  // fetch'e under shutdown). Synkront fire-and-forget.
  if (activeRunId && runApiBaseUrl) {
    try {
      const url = new URL(`/chat/runs/${activeRunId}/cancel`, runApiBaseUrl).toString()
      void fetch(url, {
        method: 'POST',
        headers: runAuthToken ? { Authorization: `Bearer ${runAuthToken}` } : {},
      }).catch(() => { /* best-effort */ })
    } catch {
      /* best-effort */
    }
  }
})

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit()
})

app.on('activate', () => {
  if (BrowserWindow.getAllWindows().length === 0) createMainWindow()
})

// Forbyd opførsel der svækker isolation.
app.on('web-contents-created', (_event, contents) => {
  contents.on('will-frame-navigate', (details) => {
    if (!erTilladtSubframeNavigation({
      isMainFrame: details.isMainFrame,
      url: details.url,
      initiator: details.initiator?.origin ?? null,
    })) {
      details.preventDefault()
    }
  })
  contents.on('will-navigate', (event, navigationUrl) => {
    const parsed = new URL(navigationUrl)
    // Tillad kun navigation til vores egen renderer + Vite dev-server.
    const allowed =
      parsed.origin === 'http://localhost:5174' ||
      parsed.protocol === 'file:'
    if (!allowed) {
      event.preventDefault()
      shell.openExternal(navigationUrl)
    }
  })
})
