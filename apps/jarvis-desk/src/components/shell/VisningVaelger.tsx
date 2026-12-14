import { useEffect, useRef, useState } from 'react'
import { Check, Eye } from 'lucide-react'
import { VISNINGER, VISNING_NAVN, saetStandardVisning, standardVisning, type Visning } from '../../lib/visning'

const FORKLARING: Record<Visning, string> = {
  normal: 'Runder foldet, tænkning som én linje',
  thinking: 'Et resumé af tænkningen over hver gruppe',
  verbose: 'Alt åbent — hvert kald for sig',
}

/**
 * Samtalens visning (Normal / Tænkning / Alt) som eget felt i arbejdsfladen.
 *
 * 4/12-2026 (Bjørn): «i header menu'en det øverste punkt visning den og de 3
 * punkter skal være den skal bare være standard normal eller det skal flyttes
 * ind i arbejdsfladen et sted». Den lå som tre radiopunkter øverst i
 * «⋯»-menuen og fyldte halvdelen af den — men den er ikke en menu-handling,
 * den er en TILSTAND man aflæser. Derfor står den nu ved samtalen, hvor man
 * ser hvad den gør, og menuen er tilbage til at være handlinger.
 *
 * Knappen viser den aktive visning med navn, så tilstanden kan læses uden at
 * åbne noget. «Gør til standard» huskes lokalt pr. maskine (lib/visning.ts).
 */
export function VisningVaelger({ visning, onVisning }: {
  visning: Visning
  onVisning: (v: Visning) => void
}) {
  const [aaben, setAaben] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!aaben) return
    const luk = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setAaben(false) }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setAaben(false) }
    document.addEventListener('mousedown', luk)
    document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', luk); document.removeEventListener('keydown', esc) }
  }, [aaben])

  return (
    <div className="visning-vaelger" ref={ref}>
      <button
        type="button"
        className={`visning-knap${aaben ? ' active' : ''}`}
        aria-haspopup="menu"
        aria-expanded={aaben}
        aria-label={`Visning: ${VISNING_NAVN[visning]}`}
        title="Samtalens visning"
        onClick={() => setAaben((a) => !a)}
      >
        <Eye size={13} strokeWidth={1.8} />
        <span>{VISNING_NAVN[visning]}</span>
      </button>
      {aaben && (
        <div className="mode-dd-menu visning-menu" role="menu" aria-label="Samtalens visning">
          {VISNINGER.map((v) => (
            <button
              key={v}
              type="button"
              role="menuitemradio"
              aria-checked={v === visning}
              className={`mode-dd-item${v === visning ? ' active' : ''}`}
              onClick={() => { if (v !== visning) onVisning(v); setAaben(false) }}
            >
              <span className="visning-check">{v === visning ? <Check size={14} /> : null}</span>
              <span className="visning-tekst">
                <span>{VISNING_NAVN[v]}</span>
                <span className="visning-forklaring">{FORKLARING[v]}</span>
              </span>
            </button>
          ))}
          {standardVisning() !== visning && (
            <button type="button" role="menuitem" className="mode-dd-item visning-standard"
                    onClick={() => { saetStandardVisning(visning); setAaben(false) }}>
              <span className="visning-check" />
              <span>Gør {VISNING_NAVN[visning]} til standard</span>
            </button>
          )}
        </div>
      )}
    </div>
  )
}
