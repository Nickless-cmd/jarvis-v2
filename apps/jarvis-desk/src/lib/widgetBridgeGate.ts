/**
 * Sikkerhedsport for widget-broen (rækker 21, 45, 47–51, 53, 63–64).
 *
 * `WindowProxy` overlever iframe-selvnavigation: uden en dokumenteret
 * navigationsgrænse under widget-laget kan et model-skrevet script navigere
 * iframen ud af `srcdoc`, eksfiltrere data via navigation og lade det nye
 * dokument modtage `postMessage('*')` eller forfalske `jarvis-widget-prompt`.
 *
 * Porten her er FAIL-CLOSED: den åbner KUN når værtens navigationsgrænse er
 * verificeret (enten Electron main-processens `frame-src` + `will-frame-navigate`
 * eller en aktiv, restriktiv `frame-src` CSP på værtsdokumentet) OG det hentede
 * dokument bærer serverens `default-src 'none'`-pakning. Selve broen bruger en
 * dokumentbunden `MessageChannel` (engangstoken, aldrig `postMessage('*')` til
 * live-data) og lukker straks hvis iframen indlæses mere end én gang.
 */

// API'ets UI-dokument bærer `frame-src blob: https://www.youtube-nocookie.com`
// (ui_static.py) så YouTube-embeddet virker. Kilden er en fast, kendt origin —
// ikke en åbning for vilkårlige iframes.
const TILLADTE_FRAME_SRC = new Set(["'none'", "'self'", 'blob:', 'https://www.youtube-nocookie.com'])

/** Tjekker om en enkelt CSP-streng har et eksplicit, restriktivt `frame-src`-direktiv. */
export function erRestriktivFrameSrcCsp(csp: string): boolean {
  if (!csp || typeof csp !== 'string') return false
  const direktiver = csp.split(';')
  for (const raa of direktiver) {
    const dele = raa.trim().split(/\s+/).filter(Boolean)
    if (dele.length < 2) continue
    if (dele[0]!.toLowerCase() !== 'frame-src') continue
    const kilder = dele.slice(1).map((k) => k.toLowerCase())
    if (kilder.length === 0) return false
    if (kilder.every((k) => TILLADTE_FRAME_SRC.has(k))) return true
    return false
  }
  return false
}

/** Verificerer om værtsdokumentet bærer en aktiv, restriktiv `frame-src` CSP-meta. */
export function erSikretHostFrameSrc(doc?: Document | null): boolean {
  const d = doc !== undefined ? doc : (typeof document !== 'undefined' ? document : null)
  if (!d || typeof d.querySelectorAll !== 'function') return false
  const metas = d.querySelectorAll('meta[http-equiv]')
  for (const meta of Array.from(metas)) {
    const equiv = (meta.getAttribute('http-equiv') || '').trim().toLowerCase()
    if (equiv !== 'content-security-policy') continue
    const content = meta.getAttribute('content') || ''
    if (erRestriktivFrameSrcCsp(content)) return true
  }
  return false
}

/** Verificerer at Electron main-processen både har sat `rendererCsp` (`frame-src`)
 *  og installeret `will-frame-navigate`-blokering for subframes.
 *
 *  En nøgen `jarvisDesk = { widgetNonce }` (uden `widgetContainment`) afvises. */
export function erElectronNavigationSikret(win?: Window | null): boolean {
  const w = win !== undefined ? win : (typeof window !== 'undefined' ? window : null)
  if (!w) return false
  const bro = (w as unknown as {
    jarvisDesk?: {
      widgetContainment?: {
        hostFrameSrc?: unknown
        subframeNavigationBlocked?: unknown
      }
    }
  }).jarvisDesk
  return bro?.widgetContainment?.hostFrameSrc === true &&
    bro?.widgetContainment?.subframeNavigationBlocked === true
}

/** Fail-closed sikkerhedsport for widget-broen.
 *
 *  Returnerer KUN `true` når værtslaget dokumenterbart håndhæver
 *  navigationsgrænsen for iframes (Electron containment eller aktiv host
 *  `frame-src` CSP). I alle andre tilfælde (nøgen web-vært, test uden CSP,
 *  ukendt miljø) forbliver widget'en fail-closed. */
export function widgetBridgeVerified(env?: { doc?: Document | null; win?: Window | null }): boolean {
  const win = env && 'win' in env ? env.win : undefined
  const doc = env && 'doc' in env ? env.doc : undefined
  return erElectronNavigationSikret(win) || erSikretHostFrameSrc(doc)
}

const SERVER_PRAEFIKS = '<!doctype html>\n<html><head><meta charset="utf-8">\n'

/** Verificerer at widget-HTML'en bærer serverens egen `default-src 'none'`-pakning
 *  (`core/services/widget_dokument.py::pak`). Afviser rå/upakket HTML. */
export function erServerPakketWidgetHtml(html: string): boolean {
  if (typeof html !== 'string' || !html.startsWith(SERVER_PRAEFIKS)) return false
  const headSlut = html.indexOf('</head>')
  if (headSlut < 0) return false
  const head = html.slice(0, headSlut)
  const m = /<meta\s+http-equiv="Content-Security-Policy"\s+content="([^"]+)">/i.exec(head)
  if (!m) return false
  const csp = m[1]!
  if (!csp.includes("default-src 'none'")) return false
  if (!csp.includes("form-action 'none'")) return false
  if (!csp.includes("base-uri 'none'")) return false
  for (const forbudt of ['connect-src', 'frame-src', '*', 'http:', 'https:', 'ws:', 'wss:']) {
    if (csp.toLowerCase().includes(forbudt)) return false
  }
  return true
}

/** Genererer et engangstoken til `MessageChannel`-handshaket mellem vært og `srcdoc`. */
export function nytBroToken(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  if (typeof crypto !== 'undefined' && typeof crypto.getRandomValues === 'function') {
    const bytes = new Uint8Array(16)
    crypto.getRandomValues(bytes)
    return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`
}

/** Bygger det lukkede `<head>`-bootstrap-script der opretter en `MessageChannel`
 *  og overfører `port2` til forælderen med et engangstoken, FØR model-HTML i
 *  `<body>` parses. Script-tagget fjerner sig selv fra DOM'en straks ved kørsel. */
export function broBootstrapScript(broToken: string): string {
  const tokenJson = JSON.stringify(broToken).replace(/</g, '\\u003c')
  return `<script>
(function () {
  var cs = document.currentScript;
  if (cs && cs.parentNode) cs.parentNode.removeChild(cs);
  if (typeof MessageChannel !== 'function') return;
  var ch = new MessageChannel();
  var port = ch.port1;
  port.onmessage = function (e) {
    var d = e && e.data;
    if (!d || typeof d !== 'object') return;
    if (d.type !== 'jarvis-live' && d.type !== 'jarvis-palet') return;
    window.dispatchEvent(new MessageEvent('message', { data: d }));
  };
  window.__jarvisPortSend = function (pakke) {
    if (!pakke || typeof pakke !== 'object' || pakke.type !== 'jarvis-widget-prompt') return false;
    try { port.postMessage(pakke); return true; } catch (e) { return false; }
  };
  try {
    parent.postMessage({ type: 'jarvis-bridge-init', token: ${tokenJson} }, '*', [ch.port2]);
  } catch (e) {}
})();
</script>\n`
}

/** Indsætter `MessageChannel`-bootstrappen lige efter CSP-metaen i `<head>`,
 *  før `_SEND_PROMPT_JS_TMPL` og `<body>`. */
export function injicerBroBootstrap(html: string, broToken: string): string {
  const m = /<meta\s+http-equiv="Content-Security-Policy"\s+content="[^"]+">\s*/i.exec(html)
  if (!m) return html
  const idx = m.index + m[0].length
  return html.slice(0, idx) + broBootstrapScript(broToken) + html.slice(idx)
}
