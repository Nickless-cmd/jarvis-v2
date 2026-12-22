/** `html`-fladen: et server-pakket dokument i en sandkasse.
 *
 *  Dokumentet er pakket af serveren (`widget_dokument.pak`) med CSP
 *  `default-src 'none'`, så desk og mobil får samme bytes. Her monteres det
 *  blot i en `srcdoc`-iframe med `sandbox="allow-scripts"` UDEN
 *  `allow-same-origin` — tilsammen ville de to ophæve sandkassen.
 *
 *  Netværksbarrieren er værtens `frame-src`-CSP (Electron: rendererCsp.ts,
 *  web/PWA: ui_static.py) plus Electron's `will-frame-navigate`: uden den kan
 *  en sandboxet iframe navigere sig selv ud og eksfiltrere indholdet.
 */
import { useEffect, useRef, useState } from 'react'
import { hentWidgetNonce, hoejdeScript, medNonce } from './WidgetBlock'
import { useWidgetPalet } from '../../lib/widgetPalet'

export function HtmlFlade({ spec }: { spec: { title: string; html: string } }) {
  const iframe = useRef<HTMLIFrameElement | null>(null)
  const [hoejde, setHoejde] = useState(160)
  const [nonce, setNonce] = useState('')
  useEffect(() => {
    let levende = true
    hentWidgetNonce().then((n) => { if (levende) setNonce(n) }).catch(() => {})
    return () => { levende = false }
  }, [])
  // Paletten ind i dokumentet: efter load og når accent/tema skifter.
  useWidgetPalet(iframe, nonce)
  useEffect(() => {
    function paaBesked(e: MessageEvent) {
      // Kun VORES egen iframe må sætte højden. Et andet vindue må ikke kunne
      // ændre layoutet i tråden.
      if (!iframe.current || e.source !== iframe.current.contentWindow) return
      const d = e.data
      if (!d || typeof d !== 'object' || d.type !== 'jarvis-widget-hoejde') return
      const h = Number(d.hoejde)
      // Under 48 px er ikke en lille flade — det er endnu ingen måling.
      if (!Number.isFinite(h) || h < 48) return
      setHoejde(Math.min(Math.round(h), 100_000))
    }
    window.addEventListener('message', paaBesked)
    return () => window.removeEventListener('message', paaBesked)
  }, [])
  return (
    <section className="native-rich native-html" aria-label={spec.title || 'Flade'}>
      {spec.title ? <h4 className="native-rich-title">{spec.title}</h4> : null}
      <iframe
        ref={iframe}
        className="native-html-ramme"
        title={spec.title || 'flade'}
        sandbox="allow-scripts"
        referrerPolicy="no-referrer"
        loading="lazy"
        srcDoc={medNonce(spec.html + hoejdeScript(0), nonce)}
        style={{ width: '100%', height: hoejde, border: 0, display: 'block' }}
      />
    </section>
  )
}
