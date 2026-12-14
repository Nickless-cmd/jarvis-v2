import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Check, MoreVertical } from 'lucide-react'

export interface MereValg {
  id: string
  navn: string
  ikon: ReactNode
  /** Sat = en kontakt (flueben når den er slået til). Udeladt = en handling. */
  aktiv?: boolean
  onClick: () => void
}

/**
 * Headerens «flere»-menu (Bjørn 19/9-2026: «rigtigt mange ikoner efter
 * central badge … smid resten i en 3-prik-menu så prikkerne står oven på
 * hinanden»).
 *
 * I headeren står kun det man bruger HELE tiden. Resten bor her: fladens
 * kontakter — Tasks, Baggrundsjob, Desktop, Agenter, Preview, Share.
 *
 * 4/12-2026 (Bjørn): «Visning» lå som tre radiopunkter ØVERST i denne menu og
 * fyldte halvdelen af den. Den er en TILSTAND, ikke en handling, og står nu
 * som eget felt i arbejdsfladen (`VisningVaelger`).
 */
export function HeaderMere({ valg, flade = 'code' }: {
  valg: MereValg[]
  /**
   * Hvilken flade menuen står på. I CHAT skjules «Visning» og «Side-opgaver»
   * (Bjørn 17/10-2026): rækkevisningen hører til code mode, og sideopgaver
   * er et arbejdsredskab, ikke en samtale-indstilling. Code beholder begge.
   */
  flade?: 'chat' | 'code'
}) {
  const erChat = flade === 'chat'
  const synligeValg = erChat ? valg.filter((o) => o.id !== 'sideopgaver') : valg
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
        className={`panel-toggle${aaben ? ' active' : ''}`}
        aria-label="Flere valg"
        aria-haspopup="menu"
        aria-expanded={aaben}
        title="Flere valg"
        onClick={() => setAaben((a) => !a)}
      >
        <MoreVertical size={15} strokeWidth={1.8} />
      </button>
      {aaben && (
        <div className="mode-dd-menu visning-menu header-mere-menu" role="menu" aria-label="Flere valg">
          {synligeValg.map((o) => (
            <button
              key={o.id}
              type="button"
              role={o.aktiv === undefined ? 'menuitem' : 'menuitemcheckbox'}
              aria-checked={o.aktiv === undefined ? undefined : o.aktiv}
              className={`mode-dd-item${o.aktiv ? ' active' : ''}`}
              onClick={() => { o.onClick(); setAaben(false) }}
            >
              <span className="visning-check">{o.aktiv ? <Check size={14} /> : null}</span>
              <span className="header-mere-ikon" aria-hidden>{o.ikon}</span>
              <span>{o.navn}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
