import type { LoadRequest } from './browserControl'
import { paintPoint } from './browserActivity'
/**
 * Jarvis' egen browser — en rigtig webvisning INDE i desk.
 *
 * ## Hvorfor den findes (Bjørn 21/9-2026)
 *
 * «browsers i desk appen som du også har i cc desktop… med eget panel som
 * baggrundsjobs… altså Jarvis' browser, lige som din.»
 *
 * Der fandtes to browser-stakke i forvejen, og ingen af dem kunne ses:
 * serveren kører Playwright på CT105, og desk havde `operator_browser_*` mod
 * en LØS Chrome via puppeteer-core. Sidstnævnte var oven i købet død —
 * `puppeteer-core` stod aldrig i `package.json`, præcis som nut.js.
 *
 * Ingen af dem kan vises i desk: Playwright og puppeteer styrer hver sin
 * fremmede proces. En `WebContentsView` er Electrons egen, den lever i
 * vinduet, og derfor kan Bjørn SE hvad Jarvis gør — og selv tage over med
 * musen midt i det. Det er hele pointen med «lige som din».
 *
 * ## Hvem bestemmer hvor den ligger
 *
 * Rendereren ejer layoutet og melder et rektangel; main sætter visningens
 * bounds efter det. Omvendt ville to lag kende samme mål, og de ville skride
 * fra hinanden ved første ændring af panelbredden.
 */
/**
 * ## Tokenet (Bjørn 4/10-2026)
 *
 * «jarvis browser i desk henter ikk automatisk token det bør den.»
 *
 * Målt samme dag: denne fil havde NUL forekomster af `Authorization`, `token`
 * eller `session`. En `WebContentsView` er et søskende-lag i vinduet, ikke en
 * del af React-træet, så den arver intet fra desk — åbnede Jarvis en af husets
 * egne filer, fik han 401 på noget der findes og er Bjørns eget.
 *
 * Headeren sættes nu i `onBeforeSendHeaders`, og den er AFGRÆNSET til API'ets
 * oprindelse. Det er ikke pænhed: en browser er til hele internettet, og en
 * ubetinget header ville sende Bjørns bearer-token til hver side Jarvis
 * åbner — til en vilkårlig tredjepart. Afgrænsningen er hele grunden til at
 * injektionen er forsvarlig.
 *
 * Oprindelse, ikke præfiks: `https://api.srvlab.dk.angriber.dk` har `.../
 * api.srvlab.dk` som præfiks og er en anden vært. `URL.origin` sammenlignes
 * som helhed.
 */
import { cancelBrowserArea, layoutBrowserArea, selectBrowserArea } from './browserArea'
import { WebContentsView, BrowserWindow, shell, session as elSession } from 'electron'

export interface Faneblad {
  id: number
  url: string
  titel: string
  aktiv: boolean
  /** Historik-tilstand, så pilene kan være grå når de ikke fører nogen steder. */
  kanTilbage: boolean
  kanFrem: boolean
  /** Siden henter stadig — genindlæs-knappen bliver til en stop-knap. */
  henter: boolean
}

interface Fane {
  id: number
  view: WebContentsView
}

const faner: Fane[] = []
let naesteId = 1
let aktivId = 0
let vaert: BrowserWindow | null = null
let rect = { x: 0, y: 0, width: 0, height: 0 }
let synlig = false

/** Tomt rektangel = skjult. Electron har ingen «hide» på en view, så den
 *  flyttes ud af syne ved at få nul størrelse. */
/** API'ets oprindelse og tokenet. Tom = ingen injektion overhovedet. */
let apiOprindelse = ''
let apiToken: string | null = null
let hookSat = false

/** Hvad er `raa`s oprindelse? Tom streng når den ikke kan afgøres. */
export function oprindelseAf(raa: string): string {
  try {
    return new URL(String(raa || '').trim()).origin
  } catch {
    return ''
  }
}

/**
 * Hvilke requests skal bære tokenet? Kun dem mod API'ets EGEN oprindelse.
 *
 * Eksporteret for at kunne testes direkte. Lå reglen inde i hook'en, kunne
 * den kun måles ved at køre en rigtig Electron-session — og så ville det ene
 * sted der afgør om Bjørns token forlader maskinen være det ene sted uden
 * test.
 */
export function skalBaereToken(url: string, oprindelse: string, token: string | null): boolean {
  if (!token || !oprindelse) return false
  return oprindelseAf(url) === oprindelse
}

/**
 * Fortæl browseren hvilket API der er vores, og med hvilket token.
 *
 * Kaldes fra main ved opstart og ved hvert `run:setAuth` — ellers ville en
 * fornyet session efterlade browseren med et udløbet token, og symptomet
 * ville være 401 på en fil der virkede for et øjeblik siden.
 */
export function saetApiAuth(apiBaseUrl: string, token: string | null): void {
  apiOprindelse = oprindelseAf(apiBaseUrl)
  apiToken = token && String(token).trim() ? String(token) : null
  sikrHook()
}

/** Sæt header-hook'en én gang. Electron tillader kun ÉN lytter per session —
 *  en anden registrering ville tavst erstatte den første. */
function sikrHook(): void {
  if (hookSat) return
  try {
    elSession.defaultSession.webRequest.onBeforeSendHeaders((detaljer, svar) => {
      const h = { ...detaljer.requestHeaders }
      if (skalBaereToken(detaljer.url, apiOprindelse, apiToken)) {
        h['Authorization'] = `Bearer ${apiToken}`
      }
      svar({ requestHeaders: h })
    })
    hookSat = true
  } catch (e) {
    // Fejler registreringen, virker filer fra huset ikke i Jarvis' browser.
    // Alt andet gør. Derfor en linje og videre — ikke et kast der tager
    // browserpanelet med sig.
    console.warn('[jarvisBrowser] kunne ikke saette auth-hook:', e)
  }
}

// A plain Electron View lets physical pointer events pass through. Keep one
// transparent, empty input target above the active page while Jarvis drives.
// It loads only about:blank and receives only click coordinates. Agent input targets the page
// directly. Do not copy the page into a preview or replace the active tab.
let inputLag: WebContentsView | undefined
let shieldReady: Promise<void> | undefined
let pointerGeneration = 0

export function clearPoint() {
  pointerGeneration++
  const wc = inputLag?.webContents
  if (wc && !wc.isDestroyed()) {
    void wc.executeJavaScript("document.querySelector('[data-jarvis-pointer]')?.remove()").catch(() => undefined)
  }
}

function showPoint(id: number, x: number, y: number) {
  const wc = inputLag?.webContents
  if (!wc || brugerInput || id !== aktivId || !synlig || !rect.width || !rect.height ||
      !Number.isFinite(x) || !Number.isFinite(y) || x < 0 || y < 0 || x >= rect.width || y >= rect.height) return
  const generation = ++pointerGeneration
  void shieldReady?.then(() => {
    if (generation !== pointerGeneration || wc.isDestroyed() || wc !== inputLag?.webContents) return
    return wc.executeJavaScript(`void (${paintPoint.toString()})(document.body,${x/rect.width},${y/rect.height})`)
  }).catch(() => undefined)
}

let brugerInput = false
const skjult = { x: 0, y: 0, width: 0, height: 0 }

function fjernInputLag(): void {
  if (!inputLag) return
  const lag = inputLag
  inputLag = undefined
  shieldReady = undefined
  if (vaert && !vaert.isDestroyed()) vaert.contentView.removeChildView(lag)
  if (!lag.webContents.isDestroyed()) lag.webContents.close()
}

export function markerOmraade(id: number) {
  const page = faner.find(f => f.id === id && f.id === aktivId)?.view.webContents
  if (!vaert || !page || !synlig || !brugerInput || rect.width < 1 || rect.height < 1) return null
  return selectBrowserArea(vaert, page, rect)
}

function anvendBounds(): void {
  const aktiv = faner.find(x => x.id === aktivId)
  const vis = synlig && !!aktiv && rect.width > 0 && rect.height > 0
  if (!faner.length) fjernInputLag()
  if (vis && !brugerInput && vaert) {
    if (!inputLag) {
      inputLag = new WebContentsView({
        webPreferences: { nodeIntegration: false, contextIsolation: true, sandbox: true },
      })
      inputLag.setBackgroundColor('#00000000')
      shieldReady = inputLag.webContents.loadURL('about:blank').catch(() => undefined)
      inputLag.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
    }
    const root = vaert.contentView
    if (root.children.at(-1) !== inputLag) root.addChildView(inputLag)
    inputLag.setBounds(rect)
  } else inputLag?.setBounds(skjult)

  for (const f of faner) {
    f.view.setBounds(vis && f === aktiv ? rect : skjult)
  }
}

export function saetBrugerInput(enabled: boolean): void {
  if (brugerInput === enabled) return
  cancelBrowserArea()
  clearPoint()
  brugerInput = enabled
  try {
    anvendBounds()
    if (!enabled && synlig && vaert && !vaert.isDestroyed()) vaert.webContents.focus()
  } catch (error) {
    brugerInput = !enabled
    anvendBounds()
    throw error
  }
}

export function saetVaert(win: BrowserWindow): void {
  vaert = win
  win.once('closed', () => {
    if (win !== vaert) return
    cancelBrowserArea()
    clearPoint()
    vaert = null
    synlig = false
    fjernInputLag()
    for (const f of faner.splice(0)) {
      if (!f.view.webContents.isDestroyed()) f.view.webContents.close()
    }
    aktivId = 0
  })
}

/** Opret en fane. Første kald bliver den aktive. */
export function aabnFane(url: string): Faneblad {
  if (!vaert) throw new Error('browserpanelet har intet vindue endnu')
  cancelBrowserArea()
  clearPoint()
  const view = new WebContentsView({
    webPreferences: {
      // Jarvis' browser er en BRUGERFLADE, ikke en udvidelse af appen: ingen
      // node-integration, egen isolation. Falder en side fra hinanden, tager
      // den ikke desk med sig.
      nodeIntegration: false,
      contextIsolation: true,
      sandbox: true,
    },
  })
  view.webContents.on('before-input-event', event => {
    if (!brugerInput || !synlig || id !== aktivId) event.preventDefault()
  })
  const id = naesteId++
  view.webContents.on('did-start-navigation', () => { if (id === aktivId) clearPoint() })
  vaert.contentView.addChildView(view)
  faner.push({ id, view })
  aktivId = id
  // Nye vinduer (target=_blank) bliver faner her frem for løse vinduer —
  // ellers åbner en side sig uden for det Bjørn kan se.
  view.webContents.setWindowOpenHandler(({ url: ny }) => {
    if (/^https?:/i.test(ny)) { void aabnFane(ny) }
    else { void shell.openExternal(ny) }
    return { action: 'deny' }
  })
  void view.webContents.loadURL(tydUrl(url)).catch(() => { /* Chromium displays the navigation error */ })
  anvendBounds()
  return { id, url, titel: '', aktiv: true, kanTilbage: false, kanFrem: false, henter: true }
}

/**
 * Gør det man taster i adresselinjen til noget der kan hentes.
 *
 * En adresselinje får sjældent en hel URL. «github.com» skal blive til
 * https, og «hvad er en webcontentsview» skal blive til en søgning — ellers
 * står man med en fejlside og tror browseren er i stykker.
 *
 * Søgningen går til DuckDuckGo, fordi den ikke bygger en profil på det der
 * tastes. Det ER en udgående forespørgsel: taster man noget der ikke ligner
 * et værtsnavn, forlader teksten maskinen — nøjagtig som i enhver anden
 * browsers adresselinje.
 */
export function tydUrl(raa: string): string {
  const t = String(raa).trim()
  if (!t) return 'about:blank'
  // Skema kraever «://». Uden den regel blev «localhost:5174» laest som
  // skemaet «localhost» med stien «5174», og udvikling herinde var umulig.
  // De faa skemaer UDEN skraastreger staar navngivet; alt andet, herunder
  // «javascript:», ender som en soegning frem for at blive kaldt.
  if (/^[a-z][a-z0-9+.-]*:\/\//i.test(t)) return t
  if (/^(about|mailto|data|blob|tel|file):/i.test(t)) return t
  const etOrd = !/\s/.test(t)
  const lignerVaert = etOrd && (/^[^/]+\.[a-z]{2,}(?::\d+)?(?:[/?#]|$)/i.test(t) || /^localhost(?::\d+)?(?:[/?#]|$)/i.test(t))
  if (lignerVaert) return `https://${t}`
  return `https://duckduckgo.com/?q=${encodeURIComponent(t)}`
}

export function naviger(url: string, id = aktivId): void {
  const f = faner.find((x) => x.id === id)
  if (!f) throw new Error(`ukendt fane ${id}`)
  void f.view.webContents.loadURL(tydUrl(url)).catch(() => { /* Stop or subsequent navigation cancels a load */ })
}

/** Electron 33 flyttede historikken til `navigationHistory`; de gamle
 *  `canGoBack()`/`goBack()` på webContents er på vej ud. Vi går efter den nye
 *  og falder tilbage, så panelet ikke brækker på nogen af dem. */
function historik(f: Fane) {
  const wc = f.view.webContents as unknown as {
    navigationHistory?: { canGoBack(): boolean; canGoForward(): boolean; goBack(): void; goForward(): void }
    canGoBack?: () => boolean
    canGoForward?: () => boolean
    goBack?: () => void
    goForward?: () => void
  }
  return {
    kanTilbage: wc.navigationHistory?.canGoBack() ?? wc.canGoBack?.() ?? false,
    kanFrem: wc.navigationHistory?.canGoForward() ?? wc.canGoForward?.() ?? false,
    tilbage: () => { if (wc.navigationHistory) wc.navigationHistory.goBack(); else wc.goBack?.() },
    frem: () => { if (wc.navigationHistory) wc.navigationHistory.goForward(); else wc.goForward?.() },
  }
}

export function tilbage(id = aktivId): void {
  const f = faner.find((x) => x.id === id)
  if (!f) return
  const h = historik(f)
  if (h.kanTilbage) h.tilbage()
}

export function frem(id = aktivId): void {
  const f = faner.find((x) => x.id === id)
  if (!f) return
  const h = historik(f)
  if (h.kanFrem) h.frem()
}

/** Et sent Stop må aldrig genindlæse en færdig side eller ramme en ny fane.
 *  Ved et forældet klik læser panelet blot fanerne igen. */
export function genindlaes(request: LoadRequest): boolean {
  if (!request || request.id !== aktivId) return false
  const page = faner.find(f => f.id === aktivId)?.view.webContents
  if (!page || page.isDestroyed() || page.getURL() !== request.url ||
      page.isLoading() !== request.henter) return false
  if (request.henter) page.stop()
  else page.reload()
  return true
}

export async function laes(id = aktivId, maxTegn = 24_000): Promise<string> {
  const f = faner.find((x) => x.id === id)
  if (!f) throw new Error(`ukendt fane ${id}`)
  const tekst = await f.view.webContents.executeJavaScript(
    'document.body ? document.body.innerText : ""', true,
  )
  return String(tekst ?? '').slice(0, maxTegn)
}

export async function billede(id = aktivId): Promise<string> {
  const f = faner.find((x) => x.id === id)
  if (!f) throw new Error(`ukendt fane ${id}`)
  const img = await f.view.webContents.capturePage()
  return img.toPNG().toString('base64')
}

/** Klik på rigtige skærmkoordinater inde i visningen. `sendInputEvent` er
 *  Electrons egen vej; den rammer siden som en ægte mus, så React-handlere
 *  og hover-tilstande opfører sig normalt. */
export function klik(x: number, y: number, id = aktivId): void {
  const f = faner.find((v) => v.id === id)
  if (!f) throw new Error(`ukendt fane ${id}`)
  const wc = f.view.webContents
  wc.sendInputEvent({ type: 'mouseDown', x, y, button: 'left', clickCount: 1 })
  wc.sendInputEvent({ type: 'mouseUp', x, y, button: 'left', clickCount: 1 })
  showPoint(id, x, y)
}

export function skriv(tekst: string, id = aktivId): void {
  const f = faner.find((v) => v.id === id)
  if (!f) throw new Error(`ukendt fane ${id}`)
  for (const tegn of String(tekst)) {
    f.view.webContents.sendInputEvent({ type: 'char', keyCode: tegn })
  }
}

export function luk(id: number): void {
  const i = faner.findIndex((x) => x.id === id)
  if (i < 0) return
  cancelBrowserArea()
  clearPoint()
  const [f] = faner.splice(i, 1)
  vaert?.contentView.removeChildView(f.view)
  f.view.webContents.close()
  if (aktivId === id) {
    aktivId = faner.length ? faner[faner.length - 1].id : 0
    anvendBounds()
  }
}

export function vaelg(id: number): void {
  if (!faner.some((x) => x.id === id)) return
  cancelBrowserArea()
  clearPoint()
  aktivId = id
  anvendBounds()
}

export function saetRect(r: { x: number; y: number; width: number; height: number }): void {
  if (rect.width !== Math.round(r.width) || rect.height !== Math.round(r.height)) {
    clearPoint()
  }
  rect = { x: Math.round(r.x), y: Math.round(r.y), width: Math.round(r.width), height: Math.round(r.height) }
  layoutBrowserArea(rect)
  anvendBounds()
}

export function saetSynlig(v: boolean): void {
  if (!v) { cancelBrowserArea(); clearPoint() }
  synlig = Boolean(v)
  anvendBounds()
}

export function fanebladeliste(): Faneblad[] {
  return faner.map((f) => {
    const h = historik(f)
    return {
      id: f.id,
      url: f.view.webContents.getURL(),
      titel: f.view.webContents.getTitle(),
      aktiv: f.id === aktivId,
      kanTilbage: h.kanTilbage,
      kanFrem: h.kanFrem,
      henter: f.view.webContents.isLoading(),
    }
  })
}

export function status(): { aktiv: number; antal: number; synlig: boolean } {
  return { aktiv: aktivId, antal: faner.length, synlig }
}
