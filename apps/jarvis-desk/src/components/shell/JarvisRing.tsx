import { useRef, type CSSProperties } from 'react'
import './JarvisPulse.css'
import { faseForsinkelse } from '../../lib/fasePin'

/** Maerkets omloeb — skal svare til `jarvis-puls` i JarvisPulse.css. */
const OMLOEB_MS = 1600

/** Shared Puls mark. Keep the existing API for header, chat and code callers.
 *
 *  De tre bjælker er HTML-elementer, ikke SVG-`<rect>` (2/12-2026): en transform-animation på SVG-børn ligger ikke på compositoren, så hvert mærke gav stil, layout og
 *  paint på hovedtråden HVER frame (144-165 Hz). Målt i den rigtige app: 9 rects = 70 af 95 layouts/s og 20 procentpoint hovedtråd. Geometrien er den samme
 *  (viewBox 100 → procent af en size×size-boks), så mærket ser ens ud. */
export function JarvisRing({ size = 15, spinning = false, tone = 'idle' }: {
  size?: number
  spinning?: boolean
  tone?: 'idle' | 'working' | 'error'
}) {
  // Pin til dokument-tid, saa to maerker monteret paa hver sit tidspunkt
  // pulser I FASE (spec punkt 8). Regnes ÉN gang pr. montering: en ny vaerdi
  // ved hver render ville genstarte animationen, og det er vaerre end at gaa
  // forskudt.
  const fase = useRef<string | null>(null)
  if (fase.current === null) fase.current = faseForsinkelse(OMLOEB_MS)

  return (
    <span className={`jarvis-ring jarvis-pulse${spinning ? ' is-working' : ''}${tone === 'error' ? ' is-error' : ''}`}
      style={{ '--fase': fase.current } as CSSProperties} aria-hidden="true">
      <span className="jarvis-bars" style={{ width: size, height: size }}>
        <i /><i /><i />
      </span>
    </span>
  )
}
