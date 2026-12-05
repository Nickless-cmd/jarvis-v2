import { useEffect, useRef, useState } from 'react'
import { FolderOpen, Loader2, Plus, ShieldCheck, ShieldOff, X } from 'lucide-react'
import type { ApiConfig } from '../../lib/api'
import { hentFolderTrust, saetFolderTrust } from '../../lib/workspaceTrust'
import { husArbejdsmappe, laesArbejdsmapper, mappeNavn } from '../../lib/arbejdsmapper'

/**
 * Miljø-menuen — den boks Bjørn bad om 5/12-2026: et tryk på gear-ikonet i
 * miljø-panelets øverste linje åbner en boks midt på skærmen med let skygge.
 *
 * Formen er lånt fra referencebilledet (Name / Folders / Environment variables
 * / Cancel-Save), og labels holdes på engelsk som resten af panelets sektioner.
 *
 * To ting er RIGTIGE her, og det er med vilje ikke tre:
 *  - **Folders** læser og skriver de mapper brugeren faktisk har valgt
 *    (`arbejdsmapper`-lageret) og kalder den native vælger. Skiftet slår
 *    igennem med det samme via `onVaelg`.
 *  - **Trust** kalder `/chat/workspace-trust`, som er den gate code-mode selv
 *    bruger til at afgøre om der må skrives og eksekveres i mappen.
 *
 * **Environment variables er IKKE koblet på.** Der findes ingen miljøvariabel-
 * butik i backenden (målt 5/12-2026: nul hits i `chat*.py` og
 * `workspace_trust.py`). Feltet vises, fordi formen er aftalt, men det er
 * deaktiveret og siger hvad det mangler — samme regel som `ShareDialog`
 * følger: en knap der ser ud som om den gemmer, men intet gør, er den slags
 * teater fladen ikke må bære.
 */
export function EnvironmentMenu({
  config, kind, root, vaert, onVaelg, onVaelgMappe, onLuk,
}: {
  config?: ApiConfig
  kind: 'container' | 'workstation'
  root: string
  /** Klientens maskinnavn — allerede opløst af panelet. */
  vaert: string
  onVaelg?: (valg: { kind: string; root: string }) => void
  onVaelgMappe?: () => Promise<string | null>
  onLuk: () => void
}) {
  const [navn, setNavn] = useState(() => mappeNavn(root) || vaert)
  const [mapper, setMapper] = useState<string[]>(() => {
    const set = new Set(laesArbejdsmapper())
    if (root) set.add(root)
    return Array.from(set)
  })
  const [valgt, setValgt] = useState(root)
  const [betroet, setBetroet] = useState<boolean | null>(null)
  const [arbejder, setArbejder] = useState(false)
  const [fejl, setFejl] = useState('')
  const kort = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const tast = (e: KeyboardEvent) => { if (e.key === 'Escape') onLuk() }
    window.addEventListener('keydown', tast)
    return () => window.removeEventListener('keydown', tast)
  }, [onLuk])

  // Er den valgte mappe betroet? Det er den samme regel code-mode selv bruger.
  useEffect(() => {
    let afbrudt = false
    if (!config || !valgt) { setBetroet(null); return }
    void (async () => {
      const t = await hentFolderTrust(config, kind, valgt)
      if (!afbrudt) setBetroet(t)
    })()
    return () => { afbrudt = true }
  }, [config, valgt])

  const tilfoej = async () => {
    if (!onVaelgMappe) return
    const p = await onVaelgMappe()
    if (!p) return
    setMapper((m) => (m.includes(p) ? m : [p, ...m]))
    setValgt(p)
  }

  const skiftBetroet = async () => {
    if (!config || !valgt) return
    setArbejder(true); setFejl('')
    const ny = await saetFolderTrust(config, kind, valgt, !betroet)
    if (ny === null) setFejl('Kunne ikke ændre tillid for mappen')
    else setBetroet(ny)
    setArbejder(false)
  }

  const gem = () => {
    if (valgt) {
      husArbejdsmappe(valgt)
      if (valgt !== root) onVaelg?.({ kind: 'workstation', root: valgt })
    }
    onLuk()
  }

  return (
    <div className="envmenu-overlay" role="dialog" aria-modal="true" aria-label="Environment" onClick={onLuk}>
      <div className="envmenu-kort" ref={kort} onClick={(e) => e.stopPropagation()}>
        <div className="envmenu-head">
          <span className="envmenu-titel">Environment</span>
          <button type="button" className="icon-btn" aria-label="Close" onClick={onLuk}>
            <X size={15} />
          </button>
        </div>

        <label className="envmenu-felt">
          <span className="envmenu-label">Name</span>
          <input
            type="text"
            value={navn}
            onChange={(e) => setNavn(e.target.value)}
            placeholder={vaert}
            aria-label="Environment name"
          />
        </label>
        <div className="envmenu-note">Machine: {vaert}</div>

        <div className="envmenu-sektion">
          <div className="envmenu-sektion-head">
            <span className="envmenu-label">Folders</span>
            <button
              type="button"
              className="envmenu-add"
              onClick={() => void tilfoej()}
              disabled={!onVaelgMappe}
              title={onVaelgMappe ? 'Add folder' : 'The folder picker needs the installed Desk'}
            >
              <Plus size={12} /> Add
            </button>
          </div>
          <div className="envmenu-liste">
            {mapper.length === 0 && <div className="envmenu-tom">No folders selected yet</div>}
            {mapper.map((m) => (
              <button
                key={m}
                type="button"
                className={`envmenu-mappe${m === valgt ? ' is-valgt' : ''}`}
                onClick={() => setValgt(m)}
                title={m}
              >
                <FolderOpen size={12} />
                <span className="envmenu-mappe-sti">{m}</span>
              </button>
            ))}
          </div>
          {valgt && (
            <button
              type="button"
              className="envmenu-trust"
              onClick={() => void skiftBetroet()}
              disabled={!config || arbejder || betroet === null}
            >
              {arbejder ? <Loader2 size={12} className="spin" />
                : betroet ? <ShieldCheck size={13} />
                  : <ShieldOff size={13} />}
              {betroet === null ? 'Trust: unknown'
                : betroet ? 'Trusted folder — code mode may write here'
                  : 'Not trusted — code mode cannot write here'}
            </button>
          )}
        </div>

        <div className="envmenu-sektion">
          <span className="envmenu-label">Environment variables</span>
          <input type="text" value="" disabled placeholder="Not wired yet" aria-label="Environment variables" />
          <div className="envmenu-note">
            There is no environment-variable store in the backend yet, so this field is
            disabled rather than pretending to save.
          </div>
        </div>

        {fejl && <div className="envmenu-fejl">{fejl}</div>}

        <div className="envmenu-fod">
          <button type="button" className="envmenu-knap" onClick={onLuk}>Cancel</button>
          <button type="button" className="envmenu-knap is-primaer" onClick={gem}>Save</button>
        </div>
      </div>
    </div>
  )
}
