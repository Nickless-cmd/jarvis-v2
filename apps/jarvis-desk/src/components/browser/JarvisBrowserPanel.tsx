import type { LoadRequest } from '../../../electron/browserControl'
import { BrowserKeyboard } from './BrowserKeyboard'
import { useBrowserTouch } from './useBrowserTouch'
import type { Activity } from '../../../electron/browserActivity'
import { StopBrowser, WorkLabel, useBrowserWork } from './BrowserWork'
import { MarkButton, type AreaBridge, type BrowserDraft } from './BrowserMark'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { ApiConfig } from '../../lib/tokenRenewal'
import {
  openBrowserStream, tilSideKoord, museKnap,
  type BrowserControl, type ControlAction, type BrowserStream, type StreamInput,
} from '../../lib/browserStream'
import {
  Globe, X, RotateCw, ArrowLeft, ArrowRight, Plus, Maximize2, Minimize2,
  AppWindow, Play, Copy, Check, MoreHorizontal, ExternalLink, MousePointer2,
} from 'lucide-react'
import { laesLaunchServers, type LaunchServer } from '../../lib/launchServers'

interface Fane {
  id: number
  url: string
  titel: string
  aktiv: boolean
  kanTilbage: boolean
  kanFrem: boolean
  henter: boolean
  tabsVersion?: number
}

interface Bro extends AreaBridge {
  onActivity?: (fn: (value: Activity) => void) => () => void
  onControl?: (fn: (state: BrowserControl) => void) => () => void
  control?: (action?: ControlAction, version?: string) => Promise<BrowserControl>
  saetRect: (r: { x: number; y: number; width: number; height: number }) => Promise<boolean>
  saetSynlig: (v: boolean) => Promise<boolean>
  faner: () => Promise<Fane[]>
  vaelg: (id: number) => Promise<boolean>
  luk: (id: number) => Promise<boolean>
  aabn: (url: string) => Promise<Fane>
  naviger: (url: string) => Promise<boolean>
  tilbage: () => Promise<boolean>
  frem: () => Promise<boolean>
  genindlaes: (request: LoadRequest) => Promise<boolean>
}

const elektronBro = (): Bro | undefined =>
  (window as unknown as { jarvisDesk?: { browser?: Bro } }).jarvisDesk?.browser

const TOM_FANE: Fane = { id: -1, url: '', titel: '', aktiv: true, kanTilbage: false, kanFrem: false, henter: true }

/** Kort navn til fanen. En fane uden titel skal vise sit værtsnavn, ikke en
 *  hel URL — «github.com» frem for «https://github.com/x/y?z=1#a». */
function faneNavn(f: Fane): string {
  if (f.titel) return f.titel
  try { return new URL(f.url).hostname || 'ny fane' } catch { return f.url || 'ny fane' }
}

/**
 * Jarvis' browser — panelet omkring hans egen webvisning.
 *
 * ## Hvad komponenten ER og ikke er (Bjørn 21/9-2026)
 *
 * Den tegner IKKE siden. Siden er en `WebContentsView` som Electron
 * komponerer oven på vinduet; her står kun browserens kant — faner, pile,
 * adresselinje — og en PLADSHOLDER der fortæller main hvor visningen skal
 * ligge.
 *
 * Det er ikke en omvej. En webvisning kan ikke ligge inde i React-træet —
 * den er et søskende-lag i vinduet. Derfor må nogen måle hullet, og det skal
 * være den der ejer layoutet. Gjorde main sit eget regnestykke, ville de to
 * skride fra hinanden i samme øjeblik panelbredden ændrede sig.
 *
 * Bjørn kan klikke direkte i visningen mens Jarvis arbejder i den — det er
 * hele grunden til at det er Electrons egen visning og ikke et skærmbillede
 * af en fremmed Chrome.
 *
 * ## Hvorfor der er en adresselinje
 *
 * Første udgave havde kun en fanerække. Broen KUNNE navigere hele tiden —
 * `naviger()` lå der ubrugt — men der var ingen vej til den fra fladen, så
 * ruden kunne åbne about:blank og derefter ingenting. En browser uden
 * adresselinje er et vindue uden håndtag.
 */
export function JarvisBrowserPanel({ aaben, fuld = false, onFuld, onClose, config, browserDraft }: {
  browserDraft?: BrowserDraft
  aaben: boolean
  /** API-adgang til WS-streamen. Bruges KUN når Electron-broen mangler (PWA). */
  config?: ApiConfig | null
  /** Fuld visning — samme ⤢ som ændringer og baggrundsjob. */
  fuld?: boolean
  onFuld?: (fuld: boolean) => void
  onClose?: () => void
}) {
  const [faner, setFaner] = useState<Fane[]>([])
  // Codex' punkt 2 (21/9-2026): en fejl må ikke se ud som en tom kasse. Den
  // her rude var selv én af de fjorten der intet sagde — skrevet samme aften.
  const [fejl, setFejl] = useState('')
  const [henter, setHenter] = useState(true)
  const [adresse, setAdresse] = useState('')
  const [launchServers, setLaunchServers] = useState<LaunchServer[]>([])
  const [kopieret, setKopieret] = useState(false)
  const [menuAaben, setMenuAaben] = useState(false)
  const holder = useRef<HTMLDivElement | null>(null)
  const adressefelt = useRef<HTMLInputElement | null>(null)
  const menuRef = useRef<HTMLDivElement | null>(null)
  const kopierTimer = useRef<number | null>(null)

  // ── PWA-fallback: uden Electron-broen tegnes siden fra en WS-frame-stream ──
  // Med broen er alt nedenfor inaktivt (webTilstand er false) og `bro()` er
  // præcis Electron-broen som før.
  // Primitiver, ikke objektet: kaldere bygger `config` på ny ved hver render, og
  // det ville lukke og genåbne streamen hele tiden.
  const apiBase = config?.apiBaseUrl
  const apiToken = config?.authToken ?? null
  const cfg = useMemo<ApiConfig | null>(
    () => (apiBase ? { apiBaseUrl: apiBase, authToken: apiToken } : null),
    [apiBase, apiToken],
  )
  const webTilstand = !elektronBro() && !!cfg
  const canvas = useRef<HTMLCanvasElement | null>(null)
  const strom = useRef<BrowserStream | null>(null)
  const [control, setControl] = useState<BrowserControl | null>(null)
  const [pending, setPending] = useState<ControlAction | null>(null)
  const [retry, setRetry] = useState(0)
  const [unavailable, setUnavailable] = useState(false)
  const nativeControl = elektronBro()?.control
  const generation = useRef(0)
  const aktiv = faner.find((f) => f.aktiv) ?? null
  const { active, report } = useBrowserWork(control, !aaben || !!pending || unavailable, aktiv?.id, holder)
  const hasControl = webTilstand || !!nativeControl
  const watching = hasControl && (pending !== null || control?.mode !== 'user')
  const [reviewing, setReviewing] = useState(false)

  useEffect(() => {
    const current = ++generation.current
    setControl(null)
    report(undefined)
    setPending(null)
    setUnavailable(false)
    const unsubscribe = aaben && nativeControl ? elektronBro()?.onControl?.(state => {
      if (generation.current === current) setControl(state)
    }) : undefined
    const off = aaben && nativeControl ? elektronBro()?.onActivity?.(event => {
      if (generation.current === current) report(event)
    }) : undefined
    if (aaben && nativeControl) {
      void nativeControl().then(state => {
        if (generation.current === current) setControl(state)
      }).catch(() => { if (generation.current === current) setUnavailable(true) })
    }
    return () => { unsubscribe?.(); off?.(); generation.current = current + 1 }
  }, [aaben, nativeControl, cfg, retry, report])

  useEffect(() => {
    if (!pending) return
    const timeout = window.setTimeout(() => {
      // A lost ACK leaves ownership unknown. Never assume a release or
      // automatically retry a command that the other end may have taken.
      generation.current++
      strom.current?.close()
      setPending(null)
      setControl(null)
      setUnavailable(true)
    }, 35000)
    return () => window.clearTimeout(timeout)
  }, [pending])

  const changeControl = (stop = false) => {
    if (!control || pending) return
    const action = stop ? 'stop' : control.mode === 'user' ? 'release' : 'take'
    report(undefined)
    setPending(action)
    const current = generation.current
    if (nativeControl) {
      void nativeControl(action, control.version).then(state => {
        if (generation.current !== current) return
        setControl(state)
        setPending(null)
      }).catch(() => {
        if (generation.current !== current) return
        setPending(null)
        setUnavailable(true)
        setControl(null)
      })
    } else if (!strom.current?.control(action, control.version)) {
      setPending(null)
      setUnavailable(true)
      setControl(null)
    }
  }
  const sidsteRect = useRef<{ width: number; height: number } | null>(null)
  const rammeStr = useRef({ w: 1, h: 1 })
  const sidsteMus = useRef(0)
  const touch = useBrowserTouch(strom, rammeStr,
    aaben && webTilstand && !watching && !reviewing && !unavailable ? control?.version : undefined,
    aktiv?.id, aktiv?.url)

  const sendStorrelse = useCallback(() => {
    const r = sidsteRect.current
    if (r && r.width >= 100 && r.height >= 100) {
      strom.current?.send({ t: 'resize', w: Math.round(r.width), h: Math.round(r.height) })
    }
  }, [])

  // Use the list that produced this render, even if a newer poll is in flight.
  const tabsVersion = faner[0]?.tabsVersion
  const bro = useCallback((): Bro | undefined => {
    const e = elektronBro()
    if (e) return e
    if (!cfg) return undefined
    const send = (m: Extract<StreamInput, { t: 'tab' | 'nav' }>) => strom.current?.send({ ...m, tabsVersion })
    const ok = async () => true
    const web: Bro = {
      saetRect: async (r) => { sidsteRect.current = r; sendStorrelse(); return true },
      saetSynlig: ok,
      faner: async () => [],
      vaelg: async (id) => { send({ t: 'tab', action: 'switch', index: id }); return true },
      luk: async (id) => { send({ t: 'tab', action: 'close', index: id }); return true },
      aabn: async (url) => { send({ t: 'tab', action: 'new', url }); return TOM_FANE },
      naviger: async (url) => { send({ t: 'nav', action: 'goto', url }); return true },
      tilbage: async () => { send({ t: 'nav', action: 'back' }); return true },
      frem: async () => { send({ t: 'nav', action: 'forward' }); return true },
      genindlaes: async ({ henter }) => {
        if (henter) return false
        send({ t: 'nav', action: 'reload' })
        return true
      },
    }
    return web
  }, [cfg, sendStorrelse, tabsVersion])

  useEffect(() => {
    if (!aaben || !webTilstand || !cfg) return
    let live = true
    const clear = () => {
      live = false
      if (canvas.current) canvas.current.width = 0
      setFaner([])
      setAdresse('')
      setControl(null)
      setPending(null)
    }
    const timer = window.setTimeout(() => {
      if (live) { clear(); setUnavailable(true); s.close() }
    }, 20000)
    // JPEG decoding may finish out of order. Show useful intermediate
    // frames during a slow decode, but never move backwards.
    let received = 0
    let painted = 0
    const s = openBrowserStream(cfg, {
      onActivity: event => { if (live) report(event) },
      onControl: (state) => {
        if (!live) return
        window.clearTimeout(timer)
        setControl(state)
        setPending(null)
        if (state.mode === 'user') sendStorrelse()
      },
      onFrame: (blob) => {
        if (!live) return
        const frame = ++received
        void createImageBitmap(blob).then((bmp) => {
          try {
            const c = canvas.current
            if (!live || !c || frame <= painted) return
            if (c.width !== bmp.width || c.height !== bmp.height) { c.width = bmp.width; c.height = bmp.height }
            c.getContext('2d')?.drawImage(bmp, 0, 0)
            rammeStr.current = { w: bmp.width, h: bmp.height }
            painted = frame
          } finally {
            bmp.close()
          }
        }).catch(() => { /* ødelagt frame — næste kommer */ })
      },
      onTabs: (f) => { if (live) { setFaner(f); setFejl(''); setHenter(false) } },
      onStatus: (st) => {
        if (!live) return
        if (st === 'open') setFejl('')
        else { clear(); setUnavailable(true); setHenter(false); s.close() }
      },
    })
    strom.current = s
    return () => { window.clearTimeout(timer); clear(); s.close(); strom.current = null }
  }, [aaben, webTilstand, cfg, sendStorrelse, retry, report])

  const musKoord = (e: { clientX: number; clientY: number }) => {
    const c = canvas.current
    if (!c) return { x: 0, y: 0 }
    return tilSideKoord(e.clientX, e.clientY, c.getBoundingClientRect(), rammeStr.current.w, rammeStr.current.h)
  }



  const meldRect = useCallback(() => {
    const el = holder.current
    const b = bro()
    if (!el || !b) return
    const r = el.getBoundingClientRect()
    void b.saetRect({ x: r.left, y: r.top, width: r.width, height: r.height })
  }, [bro])

  // Rektanglet skal meldes ved ENHVER ændring, ikke kun ved åbning: et
  // vinduesresize, et sidepanel der folder ud, en skalering. ResizeObserver
  // ser dem alle; en window-resize-lytter ville kun se den ene.
  useEffect(() => {
    const el = holder.current
    if (!el) return
    const ro = new ResizeObserver(meldRect)
    ro.observe(el)
    window.addEventListener('resize', meldRect)
    meldRect()
    return () => { ro.disconnect(); window.removeEventListener('resize', meldRect) }
  }, [meldRect, aaben])

  // Oprydningen er IKKE pynt. Fladerne tegner ruden som `{browserOpen && …}`,
  // saa komponenten AFMONTERES naar man lukker den — og saa faar effekten
  // aldrig et `aaben === false` at reagere paa. Uden denne linje fik main
  // aldrig besked, og siden blev staaende oven paa vinduet mens panelet var
  // vaek (Bjørn 21/9-2026: «jeg kan ikk lukke browseren … så bliver den
  // stående»). Webvisningen er et soeskende-lag i vinduet; den forsvinder
  // ikke af at React holder op med at tegne noget.
  useEffect(() => {
    const b = bro()
    if (!b) return
    void b.saetSynlig(aaben)
    if (aaben) meldRect()
    return () => { void b.saetSynlig(false) }
  }, [aaben, meldRect, bro])

  const hentFaner = useCallback(() => {
    const b = elektronBro()
    if (!b) return
    void b.faner()
      .then((f) => { setFaner(f); setFejl('') })
      .catch((e: unknown) => setFejl(
        e instanceof Error && e.message
          ? `Kunne ikke hente fanerne: ${e.message}`
          : 'Kunne ikke hente fanerne.'))
      .finally(() => setHenter(false))
  }, [])

  useEffect(() => {
    if (!aaben || webTilstand) return
    hentFaner()
    const id = window.setInterval(hentFaner, 2000)
    return () => window.clearInterval(id)
  }, [aaben, hentFaner, webTilstand])

  // Adressen følger den aktive fane — men ALDRIG mens man selv skriver i
  // feltet. Pollet henter hvert 2. sekund, og uden dette værn ville det
  // overskrive halvfærdig tastning to gange i minuttet.
  const aktivUrl = aktiv?.url ?? ''
  const harAktivUrl = Boolean(aktiv && aktivUrl && aktivUrl !== 'about:blank')

  useEffect(() => {
    if (document.activeElement === adressefelt.current) return
    setAdresse(aktivUrl === 'about:blank' ? '' : aktivUrl)
  }, [aktivUrl, aktiv?.id])

  // Læs dev-server-listen fra .claude/launch.json (via Electron-broen) når panelet
  // er åbent uden faner, så ændringer i filen slår igennem uden genstart.
  useEffect(() => {
    if (!aaben || !bro() || faner.length > 0) return
    let aktivEffekt = true
    void laesLaunchServers()
      .then((list) => { if (aktivEffekt) setLaunchServers(list) })
      .catch(() => { if (aktivEffekt) setLaunchServers([]) })
    return () => { aktivEffekt = false }
  }, [aaben, bro, faner.length])

  useEffect(() => {
    if (!menuAaben) return
    const paaKlik = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuAaben(false)
    }
    const paaTast = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMenuAaben(false)
    }
    document.addEventListener('mousedown', paaKlik)
    document.addEventListener('keydown', paaTast)
    return () => {
      document.removeEventListener('mousedown', paaKlik)
      document.removeEventListener('keydown', paaTast)
    }
  }, [menuAaben])

  useEffect(() => () => {
    if (kopierTimer.current !== null) window.clearTimeout(kopierTimer.current)
  }, [])

  const kopierUrl = useCallback(() => {
    if (!harAktivUrl) return
    void navigator.clipboard?.writeText(aktivUrl).catch(() => { /* clipboard utilgængelig */ })
    setKopieret(true)
    if (kopierTimer.current !== null) window.clearTimeout(kopierTimer.current)
    kopierTimer.current = window.setTimeout(() => { setKopieret(false) }, 1400)
  }, [harAktivUrl, aktivUrl])

  const aabnEkstern = useCallback(() => {
    if (!harAktivUrl) return
    window.open(aktivUrl, '_blank')
    setMenuAaben(false)
  }, [harAktivUrl, aktivUrl])

  const gaaTil = useCallback(() => {
    const b = bro()
    const t = adresse.trim()
    if (!b || !t) return
    adressefelt.current?.blur()
    // Ingen fane endnu: så er «gå til» det samme som «åbn en fane».
    const p = aktiv ? b.naviger(t) : b.aabn(t)
    void Promise.resolve(p)
      .then(hentFaner)
      .catch(() => setFejl(`Kunne ikke åbne ${t}.`))
  }, [adresse, aktiv, hentFaner, bro])

  const handling = useCallback((fn: () => Promise<unknown>, hvad: string) => {
    void fn().then(hentFaner).catch(() => setFejl(`Kunne ikke ${hvad}.`))
  }, [hentFaner])

  if (!aaben) return null
  const b = bro()

  // Browserens kant — 1:1 med referencen (Bjørn 4/12-2026): INGEN overskrift.
  // Fanerækken bærer både fanerne og panelkontrollerne; navigationen ligger
  // under den, og startfladen er mørk. Selve siden tegnes fortsat af Electron.
  const kontrol = (
    <div className="jbrowser-kontrol">
      <button type="button" className="jbrowser-ikon" aria-label="Panel-layout" title="Panel-layout"
        onClick={() => onFuld?.(!fuld)}>
        <AppWindow size={13} />
      </button>
      <div className="jbrowser-menu-boks" ref={menuRef}>
        <button type="button" className="jbrowser-ikon" aria-label="Flere handlinger"
          title="Flere handlinger" aria-haspopup="menu" aria-expanded={menuAaben}
          onClick={() => setMenuAaben((v) => !v)}>
          <MoreHorizontal size={14} />
        </button>
        {menuAaben && (
          <div className="jbrowser-menu" role="menu">
            <button type="button" role="menuitem" className="jbrowser-menu-punkt"
              disabled={!harAktivUrl} onClick={aabnEkstern}>
              <ExternalLink size={13} /><span>Åbn i ekstern browser</span>
            </button>
            <button type="button" role="menuitem" className="jbrowser-menu-punkt"
              disabled={!harAktivUrl} onClick={() => { kopierUrl(); setMenuAaben(false) }}>
              <Copy size={13} /><span>Kopiér URL</span>
            </button>
          </div>
        )}
      </div>
      {onFuld && (
        <button type="button" className="jbrowser-ikon" onClick={() => onFuld(!fuld)}
          aria-label={fuld ? 'Formindsk' : 'Fuld visning'} title={fuld ? 'Formindsk' : 'Fuld visning'}>
          {fuld ? <Minimize2 size={13} /> : <Maximize2 size={13} />}
        </button>
      )}
      {onClose && (
        <button type="button" className="jbrowser-ikon" onClick={onClose} aria-label="Luk">
          <X size={14} />
        </button>
      )}
    </div>
  )

  if (!b) {
    return (
      <aside className="jbrowser" aria-label="Jarvis' browser">
        <div className="jbrowser-faner">
          <div className="jbrowser-fane aktiv" role="tab" aria-selected>
            <span className="jbrowser-fane-titel"><Globe size={12} /><span>Ny fane</span></span>
          </div>
          <span className="jbrowser-fane-fyld" />
          {kontrol}
        </div>
        <p className="jbrowser-tom">
          Jarvis&apos; browser kræver desk-appen — den findes ikke i en almindelig fane.
        </p>
      </aside>
    )
  }

  return (
    <aside className="jbrowser" aria-label="Jarvis' browser">
      <div className="jbrowser-toolbar">
        <div className="jbrowser-faner">
          <div className="jbrowser-tabs" role="tablist" aria-label="Jarvis faner">
            {faner.length === 0 ? (
              <div className="jbrowser-fane aktiv is-empty-tab" role="tab" aria-selected>
                <span className="jbrowser-fane-titel"><span>New tab</span></span>
              </div>
            ) : (
              faner.map((f) => (
                <div key={f.id} className={`jbrowser-fane${f.aktiv ? ' aktiv' : ''}`} role="tab"
                     aria-selected={f.aktiv}>
                  <button type="button" className="jbrowser-fane-titel" disabled={watching}
                          title={f.url}
                          onClick={() => handling(() => b.vaelg(f.id), 'skifte fane')}>
                    <Globe size={12} />
                    <span>{faneNavn(f)}</span>
                  </button>
                  <button type="button" className="jbrowser-fane-luk" disabled={watching} aria-label={`Luk ${faneNavn(f)}`}
                          onClick={() => handling(() => b.luk(f.id), 'lukke fanen')}>
                    <X size={11} />
                  </button>
                </div>
              ))
            )}
            {!fejl && (
              <button type="button" className="jbrowser-ny" disabled={watching} aria-label="Ny fane" title="Ny fane"
                      onClick={() => handling(() => b.aabn('about:blank'), 'åbne en fane')}>
                <Plus size={14} />
              </button>
            )}
          </div>
          {browserDraft?.mark && onClose && (
            <button type="button" className="browser-open-draft" title="Browserområdet er ikke sendt"
              onClick={() => { browserDraft.focusEditor.current?.(); onClose() }}>
              Åbn kladde
              <small aria-hidden>Ikke sendt</small>
            </button>
          )}
          {kontrol}
        </div>

        <div className="jbrowser-nav" inert={watching}>
          <button type="button" aria-label="Tilbage" title="Tilbage"
                  disabled={!aktiv?.kanTilbage}
                  onClick={() => handling(() => b.tilbage(), 'gå tilbage')}>
            <ArrowLeft size={14} />
          </button>
          <button type="button" aria-label="Frem" title="Frem"
                  disabled={!aktiv?.kanFrem}
                  onClick={() => handling(() => b.frem(), 'gå frem')}>
            <ArrowRight size={14} />
          </button>
          <button type="button"
                  aria-label={aktiv?.henter ? 'Stop' : 'Genindlæs'}
                  title={aktiv?.henter ? 'Stop' : 'Genindlæs'}
                  disabled={!aktiv}
                  onClick={() => {
                    if (!aktiv) return
                    const { id, url, henter } = aktiv
                    handling(() => b.genindlaes({ id, url, henter }), henter ? 'stoppe indlæsningen' : 'genindlæse')
                  }}>
            {aktiv?.henter ? <X size={14} /> : <RotateCw size={14} />}
          </button>
          <div className="jbrowser-adresse-boks">
            <input
              ref={adressefelt}
              className="jbrowser-adresse"
              type="text"
              value={adresse}
              aria-label="Adresse"
              placeholder="Skriv en URL"
              spellCheck={false}
              onChange={(e) => setAdresse(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') { e.preventDefault(); gaaTil() }
                if (e.key === 'Escape') { setAdresse(aktivUrl === 'about:blank' ? '' : aktivUrl); adressefelt.current?.blur() }
              }}
              onFocus={(e) => e.target.select()}
            />
            <button
              type="button"
              className="jbrowser-kopier"
              aria-label="Kopiér URL"
              title="Kopiér URL"
              disabled={!harAktivUrl}
              onClick={kopierUrl}
            >
              {kopieret ? <Check size={13} /> : <Copy size={13} />}
            </button>
          </div>
          <button
            type="button"
            className="jbrowser-go"
            aria-label="Gå til adresse"
            title="Gå til adresse"
            disabled={!adresse.trim()}
            onClick={gaaTil}
          >
            <MousePointer2 size={14} />
          </button>
          {webTilstand && !watching && !unavailable && control?.fieldInput && aktiv && (
            <BrowserKeyboard key={JSON.stringify([browserDraft?.key, control.version, aktiv.id, aktiv.url])}
              stream={strom} target={{ version: control.version, id: aktiv.id, url: aktiv.url }} />
          )}
        </div>

        {hasControl && (
          <div className="jbrowser-control-row" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap',
            gap: 6, padding: '6px 10px', fontSize: 12, color: 'var(--fg-2)', borderBottom: '1px solid var(--line)' }}>
            <span role="status">{unavailable ? 'Styring ikke bekræftet'
              : pending === 'stop' ? 'Stopper browseren …' : pending === 'take' ? 'Venter på Jarvis …' : pending === 'release' ? 'Giver styringen tilbage …'
              : !control ? 'Forbinder …' : control.mode === 'user' ? 'Du styrer · Jarvis er på pause' : control.mode === 'stopped' ? 'Browser stoppet' : <WorkLabel event={active} />}</span>
            {control?.mode === 'agent' && control.canStop && !unavailable && (
              <StopBrowser stop={() => changeControl(true)} pending={!!pending} />
            )}
            {browserDraft && control?.mode === 'user' && !pending && aktiv && (
              <MarkButton key={JSON.stringify([browserDraft.key, control.version, aktiv.id])} page={aktiv.url}
                draft={browserDraft} tab={aktiv.id} native={elektronBro()} holder={holder} onReview={setReviewing} />
            )}
            <button type="button" disabled={!unavailable && (!control || !!pending)}
              style={{ color: 'inherit', font: 'inherit', background: 'transparent', border: '1px solid var(--line)',
                borderRadius: 12, padding: '5px 10px', cursor: 'pointer' }}
              onClick={unavailable ? () => setRetry(n => n + 1) : () => changeControl()}>
              {unavailable ? 'Forbind igen' : control?.mode === 'user' ? 'Giv Jarvis styringen' : 'Overtag'}
            </button>
          </div>
        )}
      </div>
      {fejl && <p className="jbrowser-fejl" role="alert">{fejl}</p>}

      {/* Hullet. Selve siden tegnes af Electron oven paa dette rektangel —
          derfor maa der ikke ligge noget her naar en fane er aabne.
          I web-tilstand skjules canvas når der ingen faner er, så den mørke
          startflade altid er synlig (aldrig hvid flade eller skubbet ud). */}
      <div className="jbrowser-hul" ref={holder} data-testid="jbrowser-hul">
        {webTilstand && (
          <canvas
            ref={canvas}
            {...touch}
            data-testid="jbrowser-canvas"
            inert={watching || reviewing}
            tabIndex={watching || reviewing ? -1 : 0}
            aria-label="Jarvis' browser"
            style={{
              width: '100%',
              height: '100%',
              touchAction: watching ? 'auto' : 'pinch-zoom',
              display: faner.length > 0 ? 'block' : 'none',
              outline: 'none',
            }}
            onContextMenu={(e) => e.preventDefault()}
            onMouseMove={(e) => {
              const nu = performance.now()
              if (nu - sidsteMus.current < 30) return
              sidsteMus.current = nu
              strom.current?.send({ t: 'mouse', kind: 'move', ...musKoord(e) })
            }}
            onMouseDown={(e) => {
              e.currentTarget.focus()
              strom.current?.send({ t: 'mouse', kind: 'down', button: museKnap(e.button), ...musKoord(e) })
            }}
            onMouseUp={(e) => strom.current?.send({ t: 'mouse', kind: 'up', button: museKnap(e.button), ...musKoord(e) })}
            onWheel={(e) => strom.current?.send({ t: 'mouse', kind: 'wheel', dx: e.deltaX, dy: e.deltaY, ...musKoord(e) })}
            onKeyDown={(e) => {
              if (e.ctrlKey || e.metaKey) return
              e.preventDefault()
              strom.current?.send({ t: 'key', kind: 'down', key: e.key === ' ' ? 'Space' : e.key })
            }}
            onKeyUp={(e) => {
              if (e.ctrlKey || e.metaKey) return
              e.preventDefault()
              strom.current?.send({ t: 'key', kind: 'up', key: e.key === ' ' ? 'Space' : e.key })
            }}
            onPaste={(e) => {
              const text = e.clipboardData.getData('text')
              if (text) { e.preventDefault(); strom.current?.send({ t: 'text', text }) }
            }}
          />
        )}
        {faner.length === 0 && !henter && !fejl && (
          <div className="jbrowser-launch" data-testid="jbrowser-launch">
            <div className="jbrowser-launch-center">
              {launchServers.length > 0 ? (
                <ul className="jbrowser-launch-liste" aria-label="Dev-servere">
                  {launchServers.map((s) => (
                    <li key={`${s.navn}:${s.port}`} className="jbrowser-launch-raekke">
                      <AppWindow size={14} className="jbrowser-launch-ikon" aria-hidden="true" />
                      <span className="jbrowser-launch-navn">{s.navn}</span>
                      <span className="jbrowser-launch-port">:{s.port}</span>
                      <button
                        type="button"
                        className="jbrowser-launch-play"
                        aria-label={`Åbn ${s.navn} på port ${s.port}`}
                        title={`Åbn http://localhost:${s.port}`}
                        disabled={watching} onClick={() => handling(() => b.aabn(`http://localhost:${s.port}`), `åbne ${s.navn}`)}
                      >
                        <Play size={11} />
                      </button>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="jbrowser-intet">Ingen faner endnu. Skriv en adresse ovenfor.</p>
              )}
            </div>
            <div className="jbrowser-launch-footer">
              <p className="jbrowser-launch-tekst">
                Kør en server for at forhåndsvise din app, eller skriv en URL.
              </p>
              <p className="jbrowser-launch-tekst">
                Rediger listen i .claude/launch.json.
              </p>
            </div>
          </div>
        )}
      </div>
    </aside>
  )
}
