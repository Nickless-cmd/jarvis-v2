import { observeWidgetFreshness } from "../../lib/widgetLiveFreshness"
import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { useWidgetPalet } from '../../lib/widgetPalet'
import { laesLiveDeskriptor, streamWidgetLive, tilSandkasseRamme, type WidgetLiveRamme } from '../../lib/widgetLive'
import { fetchBlobWithAuth, type ApiConfig } from '../../lib/api'
import { beskrivUdfald, normalisérUdfald, type FladeUdfald } from '../../lib/fladeHandling'
import {
  erServerPakketWidgetHtml,
  nytBroToken,
  injicerBroBootstrap,
  widgetBridgeVerified,
} from '../../lib/widgetBridgeGate'

/**
 * En widget: model-skrevet HTML renderet i en SANDKASSE.
 *
 * Det er første gang model-skrevet markup tegnes i desk, og husets regel har
 * været et klart nej — `MermaidBlock` siger selv at `dangerouslySetInnerHTML`
 * sidder på «bibliotekets tilsigtede API, ikke model-HTML». Reglen viger kun
 * fordi der er TO uafhængige lag, og ingen af dem er en saniteringsliste:
 *
 *  1. SERVEREN (`core/services/widget_dokument.py`) har pakket fragmentet i et
 *     dokument med `default-src 'none'`, der begrænser ressourcekald. En
 *     iframe kan stadig navigere sig selv; fuld netværksisolation mangler. Samme
 *     dokument går til mobilen, så de to flader ikke kan drive fra hinanden.
 *  2. HER: `sandbox="allow-scripts"` UDEN `allow-same-origin`. Det giver
 *     iframen en uigennemsigtig origin, så den ikke kan nå desks DOM, hans
 *     token, localStorage eller cookies.
 *
 * `allow-same-origin` må ALDRIG tilføjes sammen med `allow-scripts`. Tilsammen
 * ophæver de sandkassen, og widget'en ville kunne læse alt desk kan.
 *
 * **Tokenet kommer aldrig nær iframen.** HTML'en hentes HER med `Authorization`
 * og lægges i `srcdoc`. Pegede vi iframen på `/attachments/media/{id}`, ville
 * dokumentet blive serveret fra API'ets egen origin — og en fejl i
 * sandkasse-attributten ville så gøre det samme-origin med resten.
 *
 * Referencen hentes fra `/attachments/media/{id}`, ikke `/attachments/{id}`:
 * den sidste kender kun denne sessions registry og ville dø ved reload.
 */

/** Hvor stort et dokument vi vil hente. Serveren capper ved 256 KB; her står
 *  et uafhængigt loft, så en forkert reference ikke kan trække en stor fil
 *  ind i hukommelsen. */
const MAX_BYTES = 512 * 1024

/** Nødværn mod et model-script der sender en absurd højde. Dette er ikke en
 * normal layoutgrænse: Desk lader chattråden scrolle og skal derfor kunne
 * rumme lange tabeller/rapporter uden en ekstra scrollbar inde i widgeten. */
const MAX_WIDGET_HOEJDE = 100_000

/** Takt-grænser for `jarvis.sendPrompt`. Widget'en kører model-skrevet JS, så
 *  grænserne er ikke høflighed — de er loftet over hvad en løkke kan koste.
 *  Hver sendt besked starter et run. */
const MAX_PROMPTS = 5
const MIN_MS_MELLEM = 2000
const MAX_PROMPT_TEGN = 2000

/** Spørger main om widget-dokumentets nonce.
 *
 *  Tom naar der ikke er nogen bro: web-fladen, mobilen og testene har ingen
 *  `jarvisDesk`, og dér er `'unsafe-inline'` stadig aktiv — dokumentet skal
 *  blot stå urørt. En fejl her maa ikke draebe widget'en, saa den sluges. */
export async function hentWidgetNonce(): Promise<string> {
  const bro = (window as unknown as {
    jarvisDesk?: { widgetNonce?: () => Promise<unknown> }
  }).jarvisDesk
  if (typeof bro?.widgetNonce !== 'function') return ''
  try {
    const n = await bro.widgetNonce()
    return typeof n === 'string' ? n : ''
  } catch {
    return ''
  }
}

/** Sætter noncen paa HVERT script i dokumentet.
 *
 *  Prod-CSP'en har ikke `'unsafe-inline'`, og en `srcdoc`-iframe arver
 *  forælderens policy — saa uden dette kørte INTET inline-script i en widget i
 *  den pakkede app, mens begge kørte fint paa web-fladen. Maalt 15/10-2026:
 *  proben i widget'ens eget script kørte slet ikke, og rammen stod fast paa
 *  160 px.
 *
 *  Alle scripts faar den, ikke kun vores to. Serverens dokument tillader
 *  `script-src 'unsafe-inline'` med vilje, fordi en selvstaendig widget ER et
 *  stykke HTML med sin egen JS — en beregner, et diagram. Gav vi kun vores
 *  egne en nonce, ville de to flader drive fra hinanden: en widget der virker
 *  paa telefonen ville staa død i appen. */
export function medNonce(html: string, nonce: string): string {
  if (!nonce) return html
  return html.replace(/<script/gi, `<script nonce="${nonce}"`)
}

export interface WidgetBlok {
  attachment_id?: string
  filename?: string
  size_bytes?: number
}

/** Hvor en widget-initieret besked skal hen.
 *
 *  Context og ikke en prop: vejen fra ChatView til WidgetBlock gaar gennem
 *  RaekkeTranskript og BlocksRenderer, og en prop ville aendre to signaturer
 *  der intet har med widgets at goere. Samme valg som MermaidBlock traf for
 *  sit streaming-vaern i samme fil-familie.
 *
 *  Standard er en NO-OP: en widget i en visning der ikke kan sende (et
 *  arkiv, en test uden provider) skal tie, ikke kaste.
 *
 *  Returværdien er fladens UDFALD (14/11-2026). Den er `FladeUdfald | void`
 *  og ikke bare `FladeUdfald`, fordi providerne er ældre end udfaldet: en
 *  provider der ikke svarer må ikke se ud som en succes. `normalisérUdfald`
 *  gør en tavs retur til `component_unavailable` — den ærlige læsning af «der
 *  kom intet svar» er «jeg ved ikke om nogen lyttede». */
export const WidgetPrompt = createContext<
  ((markeretTekst: string) => FladeUdfald | void) | null
>(null)

export function WidgetBlockUnverified({ block, config }: {
  block: WidgetBlok
  config: ApiConfig
}) {
  // Teksten er FAERDIG-MAERKET naar den naar hertil — kalderen sender den som
  // den er og maa ikke lave sit eget maerke.
  const onPrompt = useContext(WidgetPrompt)
  const [html, setHtml] = useState<string | null>(null)
  const [broToken, setBroToken] = useState('')
  const [htmlToken, setHtmlToken] = useState(config.authToken ?? '')
  const [htmlScope, setHtmlScope] = useState('')
  const [liveRevoked, setLiveRevoked] = useState(false)
  const [fejl, setFejl] = useState<string | null>(null)
  // Udfaldet af den seneste handling widget'en selv satte i gang (14/11-2026).
  // Adskilt fra `fejl`: `fejl` betyder «widget'en kunne ikke vises», dette
  // betyder «widget'en blev vist, men dens handling nåede ikke frem». At slå
  // dem sammen ville få en afvist handling til at se ud som en ødelagt widget.
  const [handlingUdfald, setHandlingUdfald] = useState<FladeUdfald | null>(null)
  const iframe = useRef<HTMLIFrameElement | null>(null)
  const [hoejde, setHoejde] = useState(160)
  /** Noncen fra main. Tom indtil den er hentet — og tom for evigt paa flader
   *  uden bro (web, mobil, test). Se `hentWidgetNonce`. */
  const [nonce, setNonce] = useState('')
  /** Takt-tilstand pr. widget-instans. En ref og ikke state: en ændring her
   *  må ikke gentegne iframen (det ville nulstille widget'ens egen tilstand). */
  const sendte = useRef({ antal: 0, sidst: 0 })
  /** Dokument-bundet MessagePort + engangs-håndtrykstoken + load-tæller.
   *  En `WindowProxy` overlever selvnavigation, men en MessagePort dør når
   *  det oprindelige `srcdoc`-dokument forlades — og en 2. `load` lukker broen. */
  const broPort = useRef<MessagePort | null>(null)
  const afventendeBroToken = useRef('')
  const loadAntal = useRef(0)
  const aktivStop = useRef<{ abort: () => void } | null>(null)
  const onPromptRef = useRef(onPrompt)
  onPromptRef.current = onPrompt

  const lukBroPort = () => {
    const p = broPort.current
    broPort.current = null
    if (p) {
      p.onmessage = null
      try { p.close() } catch { /* allerede lukket */ }
    }
  }

  const id = String(block.attachment_id || '').trim()
  const apiBaseUrl = config.apiBaseUrl
  const authToken = config.authToken ?? null
  const scope = JSON.stringify([apiBaseUrl, authToken ?? '', id])

  useEffect(() => {
    if (!id) { setFejl('widget uden reference'); return }
    if (!authToken && htmlToken) {
      aktivStop.current?.abort()
      aktivStop.current = null
      lukBroPort()
      afventendeBroToken.current = ''
      senesteLive.current = null
      setBroToken('')
      setHtml(null)
      setLiveRevoked(true)
      return
    }
    setFejl(null)
    let levende = true
    const aktivConfig: ApiConfig = { apiBaseUrl, authToken }
    // Noncen hentes SAMMEN med dokumentet, saa `srcdoc` saettes praecis én
    // gang. Kom den bagefter, ville iframen blive genindlaest — og widget'ens
    // egen tilstand (et felt nogen havde skrevet i) nulstillet.
    Promise.all([
      fetchBlobWithAuth(aktivConfig, `/attachments/media/${encodeURIComponent(id)}`),
      hentWidgetNonce(),
    ])
      .then(async ([blob, n]) => {
        if (blob.size > MAX_BYTES) throw new Error(`for stor (${blob.size} B)`)
        const t = await blob.text()
        if (!levende) return
        if (widgetBridgeVerified() && !erServerPakketWidgetHtml(t)) {
          lukBroPort()
          afventendeBroToken.current = ''
          setBroToken('')
          setHtml(null)
          setFejl('widget mangler serverens sikkerhedspolitik')
          return
        }
        lukBroPort()
        loadAntal.current = 0
        const nyToken = widgetBridgeVerified() ? nytBroToken() : ''
        afventendeBroToken.current = nyToken
        setBroToken(nyToken)
        setNonce(n)
        setHtml(t)
        setHtmlToken(authToken ?? '')
        setHtmlScope(scope)
        setLiveRevoked(false)
      })
      .catch((e) => { if (levende) setFejl(String(e?.message || e)) })
    return () => { levende = false }
  }, [id, apiBaseUrl, authToken, scope])

  // Paletten ind i dokumentet efter load og ved accent-/temaskift.
  useWidgetPalet(iframe, `${html == null ? 0 : 1}:${nonce}`)

  // Den levende bro (8/12-2026). Klienten ejer forbindelsen: fladen har ingen
  // netvaerksadgang, saa det er HER den aabnes og data postes ind som
  // strukturerede rammer. Deskriptoren ligger i dokumentet serveren pakkede —
  // uden den er fladen ikke levende, og det er en gyldig tilstand.
  const live = html && htmlScope === scope ? laesLiveDeskriptor(html) : null
  const senesteLive = useRef<WidgetLiveRamme | null>(null)
  const [liveStale, setLiveStale] = useState(false)
  useEffect(() => {
    // Sikkerhedsport: uden dokumenteret værts-navigationsspærre (host frame-src
    // eller Electron will-frame-navigate) og serverpakket dokument forbliver
    // broen lukket.
    if (!widgetBridgeVerified()) { setLiveStale(!!live); return }
    if (!live) { setLiveStale(false); return }
    if (!html || !erServerPakketWidgetHtml(html)) { setLiveStale(true); return }
    const freshness = observeWidgetFreshness(live.stale_efter_s, setLiveStale)
    const sendRamme = () => {
      const port = broPort.current
      if (!port || !senesteLive.current || loadAntal.current > 1) return
      const r = senesteLive.current
      try {
        // Kuverten sendes UDELUKKENDE over den dokument-bundne MessagePort —
        // aldrig `contentWindow.postMessage(..., '*')`, fordi en WindowProxy
        // overlever selvnavigation.
        port.postMessage(tilSandkasseRamme(r))
      } catch {
        /* porten er lukket — intet at sende til */
      }
    }
    const aktivConfig: ApiConfig = { apiBaseUrl, authToken }
    const stop = streamWidgetLive(aktivConfig, live.kilde, live.instans, (r) => {
      freshness.touch()
      senesteLive.current = r
      sendRamme()
    }, (status) => {
      if (status === 'revoked') {
        senesteLive.current = null
        lukBroPort()
        afventendeBroToken.current = ''
        setBroToken('')
        setHtml(null)
        setLiveRevoked(true)
      } else {
        freshness.status(status)
      }
    }, id)
    aktivStop.current = stop
    return () => {
      freshness.stop()
      senesteLive.current = null
      aktivStop.current = null
      stop.abort()
    }
  }, [live?.kilde, live?.instans, live?.stale_efter_s, html, apiBaseUrl, authToken, id])

  // Højden og det engangs-autentificerede MessageChannel-håndtryk kommer FRA
  // widget'en. Prompts accepteres ALDRIG på `window` — kun på den bundne
  // MessagePort efter godkendt håndtryk.
  useEffect(() => {
    function haandterPrompt(d: Record<string, unknown>) {
      if (!widgetBridgeVerified() || loadAntal.current > 1) return
      // Widget'en kører MODEL-SKREVET javascript. Uden takt- og antals-
      // grænser kunne en løkke fylde samtalen, og hver besked koster et run.
      const nu = Date.now()
      if (sendte.current.antal >= MAX_PROMPTS) return
      if (nu - sendte.current.sidst < MIN_MS_MELLEM) return

      const tekst = typeof d.tekst === 'string' ? d.tekst.trim() : ''
      if (!tekst || tekst.length > MAX_PROMPT_TEGN) return

      // MÆRKET kommer fra serveren og bages ind i dokumentet, så desk og
      // mobil ikke kan have hver sit format. Mangler det, sender vi ikke:
      // en umærket besked ville læses som Bjørns egne ord.
      const maerke = typeof d.maerke === 'string' ? d.maerke.trim() : ''
      if (!maerke.startsWith('[fra widget')) return

      sendte.current = { antal: sendte.current.antal + 1, sidst: nu }
      // (14/11-2026) Widget'en får et UDFALD, ikke tavshed. Den kan ikke
      // vide om turen lykkedes — den kører i sin egen stream — men den kan
      // vide om afleveringen blev afvist. Samme grænse som `choices`-fladen.
      let ud: FladeUdfald
      try {
        ud = normalisérUdfald(onPromptRef.current?.(`${maerke} ${tekst}`))
      } catch (e) {
        ud = { status: 'failed', kode: 'tool_failed', besked: String((e as Error)?.message || e), retryable: true }
      }
      setHandlingUdfald(ud.status === 'failed' ? ud : null)
    }

    function paaBesked(e: MessageEvent) {
      if (!iframe.current || e.source !== iframe.current.contentWindow) return
      if (loadAntal.current > 1) return
      const d = e.data
      if (!d || typeof d !== 'object') return

      if (d.type === 'jarvis-bridge-init') {
        if (!widgetBridgeVerified()) return
        const forventet = afventendeBroToken.current
        const port = e.ports?.[0]
        if (!forventet || broPort.current || !port || d.token !== forventet) return
        // Engangstoken forbruges øjeblikkeligt: et senere/navigeret dokument
        // kan aldrig gentage håndtrykket.
        afventendeBroToken.current = ''
        broPort.current = port
        port.onmessage = (pe: MessageEvent) => {
          const pd = pe.data
          if (!pd || typeof pd !== 'object') return
          if (pd.type === 'jarvis-widget-prompt') haandterPrompt(pd as Record<string, unknown>)
        }
        // En live-ramme der ankom før håndtrykket må ikke gå tabt.
        if (senesteLive.current) {
          try { port.postMessage(tilSandkasseRamme(senesteLive.current)) } catch { /* noop */ }
        }
        return
      }

      if (d.type === 'jarvis-widget-hoejde') {
        const h = Number(d.hoejde)
        // Dokumentet kan nå at melde 0 + sin 24px luft før første layout.
        // Den måling er ikke en lille widget; den er endnu ingen måling. Hvis
        // vi accepterer den, klippes rammen til 48px og kan blive stående dér.
        if (!Number.isFinite(h) || h < 48) return
        // Loftet er kun et nødværn mod model-skrevet JS der poster et absurd
        // tal. Den tidligere normale grænse på 6000 px klippede lange widgets
        // og flyttede scrollen ind i iframen i stedet for ud i chattråden.
        setHoejde(Math.min(Math.round(h), MAX_WIDGET_HOEJDE))
        return
      }
      // `jarvis-widget-prompt` over `window` afvises altid: prompts skal
      // komme over den dokument-bundne MessagePort efter godkendt håndtryk.
    }
    window.addEventListener('message', paaBesked)
    return () => {
      window.removeEventListener('message', paaBesked)
      lukBroPort()
    }
  }, [])

  if (liveRevoked || htmlToken !== (config.authToken ?? '') || (html !== null && htmlScope !== scope)) {
    return <div className="rv-kort rv-widget-fejl" role="status">Live-fladen er ikke længere tilgængelig.</div>
  }
  if (fejl) {
    return <div className="rv-kort rv-widget-fejl">Widget kunne ikke vises: {fejl}</div>
  }
  if (html == null) {
    return <div className="rv-kort rv-widget-venter">Widget hentes…</div>
  }
  const handlingFejl = handlingUdfald ? beskrivUdfald(handlingUdfald) : ''
  const pakketHtml = broToken ? injicerBroBootstrap(html, broToken) : html
  const projektion = live ? (liveStale ? 'stale' : 'live') : 'snapshot'
  const projektionEtiket = projektion === 'snapshot'
    ? 'Historisk snapshot'
    : projektion === 'live'
      ? 'Live-projektion'
      : 'Live-projektion (forældet)'
  return (
    <>
      <p
        className="rv-widget-projektion"
        data-testid="widget-projection-label"
        data-widget-projection={projektion}
      >
        {projektionEtiket}
      </p>
      <iframe
        ref={iframe}
        className="rv-widget"
        title={block.filename || 'widget'}
        data-widget-projection={projektion}
        // UDEN allow-same-origin. Se komponentens docstring.
        sandbox="allow-scripts"
        // `referrerPolicy` og `loading` er ikke sikkerhed, men de fjerner to
        // utilsigtede signaler: hvor widget'en blev vist, og en hentning af
        // en flade der ikke er rullet frem endnu.
        referrerPolicy="no-referrer"
        loading="lazy"
        onLoad={() => {
          loadAntal.current += 1
          if (loadAntal.current > 1) {
            // Iframen navigerede efter initial srcdoc-load: luk broen straks.
            aktivStop.current?.abort()
            aktivStop.current = null
            lukBroPort()
            afventendeBroToken.current = ''
            senesteLive.current = null
            setHtml(null)
            setLiveRevoked(true)
          }
        }}
        srcDoc={medNonce(pakketHtml + HOEJDE_SCRIPT, nonce)}
        style={{ width: '100%', height: hoejde, border: 0, display: 'block' }}
      />
      {liveStale && <p role="status" data-testid="widget-live-stale" style={{ fontSize: "0.85em", margin: "0.5em 0" }}>Data kan være forældede</p>}
      {/* Handlingen nåede ikke frem (14/11-2026). Noten står UNDER rammen, så
          den ikke kan læses som om widget'en selv fejlede. */}
      {handlingFejl && <p className="rv-widget-handling-fejl" role="note">{handlingFejl}</p>}
    </>
  )
}

export function WidgetBlock(props: Parameters<typeof WidgetBlockUnverified>[0]) {
  // Fail-closed uden bevist værts-navigationsspærre (række 21).
  if (!widgetBridgeVerified()) {
    return <div className="rv-kort rv-widget-fejl" role="status">Widget er midlertidigt utilgængelig.</div>
  }
  return <WidgetBlockUnverified {...props} />
}

/** Måler sit eget indhold og siger højden til forælderen. Ligger HER og ikke i
 *  serverens dokument, fordi det er en klient-detalje: mobilen måler på sin
 *  egen måde, og serverens dokument skal være ens for begge. */
export function hoejdeScript(luft: number): string {
  return `
<script>
(function () {
  var sidste = -1;
  var planlagt = false;
  function sig() {
    planlagt = false;
    try {
      // Serverens wrapper lægger hele fragmentet i BODY. Body-målet er derfor
      // indholdets egen højde. documentElement.scrollHeight må IKKE indgå: når
      // forælderen gør iframen højere, bliver det mål selv højere og skaber en
      // feedback-loop på +24px for hver ResizeObserver-runde.
      var h = Math.max(
        document.body ? document.body.scrollHeight : 0,
        document.body ? document.body.offsetHeight : 0
      );
      if (h <= 0 || h === sidste) return;
      sidste = h;
      parent.postMessage({ type: 'jarvis-widget-hoejde', hoejde: h + ${luft} }, '*');
    } catch (e) {}
  }
  function sigSnart() {
    if (planlagt) return;
    planlagt = true;
    if (window.requestAnimationFrame) {
      requestAnimationFrame(function () { requestAnimationFrame(sig); });
    } else {
      setTimeout(sig, 0);
    }
  }
  // Første måling EFTER layout, ikke mens srcdoc stadig parses.
  sigSnart();
  window.addEventListener('load', sigSnart);
  if (window.ResizeObserver && document.body) {
    new ResizeObserver(sigSnart).observe(document.body);
  }
  // Dynamiske widgets kan ændre tekst eller tilføje rækker uden at body-boksen
  // straks udløser ResizeObserver. Mutationer samles i samme dobbelte rAF.
  if (window.MutationObserver && document.body) {
    new MutationObserver(sigSnart).observe(document.body, {
      childList: true, subtree: true, characterData: true, attributes: true
    });
  }
  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(sigSnart).catch(function () {});
  }
  [50, 200, 600, 1200].forEach(function (ms) { setTimeout(sigSnart, ms); });
})();
</script>
`
}

/** Widget-vejen: dokumentet har 12 px luft, så målet skal medregne 24. */
export const HOEJDE_SCRIPT = hoejdeScript(24)
