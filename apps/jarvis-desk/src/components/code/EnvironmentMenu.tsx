import { useEffect, useMemo, useRef, useState } from 'react'
import { Check, FolderOpen, Loader2, Plus, ShieldCheck, ShieldOff, X } from 'lucide-react'
import type { ApiConfig } from '../../lib/api'
import { hentFolderTrust, hentTrustedFolders, saetFolderTrust } from '../../lib/workspaceTrust'
import { husArbejdsmappe, laesArbejdsmapper } from '../../lib/arbejdsmapper'
import { gemEnhedsnavn, laesEnhedsnavn } from '../../lib/vaert'

/**
 * Miljø-menuen — den boks Bjørn bad om 5/12-2026: et tryk på gear-ikonet i
 * miljø-panelets øverste linje åbner en boks midt på skærmen med let skygge.
 *
 * Formen er lånt fra referencebilledet (Name / Folders / Environment variables
 * / Cancel-Save), og labels holdes på engelsk som resten af panelets sektioner.
 *
 * Tre ting er RIGTIGE her:
 *  - **Name** overskriver panelets øverste linje. Navnet er en klient-
 *    indstilling og gemmes i browserens lager (`lib/vaert.ts`), så det følger
 *    DENNE enhed og ikke kontoen.
 *  - **Folders** viser både de mapper brugeren har valgt lokalt OG de mapper
 *    der er givet adgang til på serveren (`/chat/workspace-trust/list`). Uden
 *    serverlisten var en mappe betroet på en anden enhed usynlig her.
 *    `+ Add` bruger den native vælger når den findes, og et sti-felt når den
 *    ikke gør — ellers var knappen død i PWA, hvor der ikke er nogen picker.
 *  - **Trust** kalder `/chat/workspace-trust`, som er den gate code-mode selv
 *    bruger til at afgøre om der må skrives og eksekveres i mappen.
 *
 * **Environment variables er IKKE koblet på.** Der findes ingen miljøvariabel-
 * butik i backenden (målt 5/12-2026: nul hits i `chat*.py` og
 * `workspace_trust.py`). Feltet bærer et «Coming soon»-badge i stedet for en
 * død input, så formen er synlig uden at love noget.
 */
export function EnvironmentMenu({
  config, kind, root, vaert, onVaelg, onVaelgMappe, onGemNavn, onLuk,
}: {
  config?: ApiConfig
  kind: 'container' | 'workstation'
  root: string
  /** Klientens maskinnavn — allerede opløst af panelet. */
  vaert: string
  onVaelg?: (valg: { kind: string; root: string }) => void
  onVaelgMappe?: () => Promise<string | null>
  /** Kaldes efter Save, så panelets øverste linje skifter med det samme. */
  onGemNavn?: () => void
  onLuk: () => void
}) {
  const [navn, setNavn] = useState(() => laesEnhedsnavn() || vaert)
  const [mapper, setMapper] = useState<string[]>(() => {
    const set = new Set(laesArbejdsmapper())
    if (root) set.add(root)
    return Array.from(set)
  })
  const [valgt, setValgt] = useState(root)
  const [betroet, setBetroet] = useState<boolean | null>(null)
  const [adgang, setAdgang] = useState<string[] | null>(null)
  const [arbejder, setArbejder] = useState(false)
  const [fejl, setFejl] = useState('')
  /** Sat til en streng når sti-feltet er åbent (PWA uden native picker). */
  const [nySti, setNySti] = useState<string | null>(null)
  const kort = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const tast = (e: KeyboardEvent) => { if (e.key === 'Escape') onLuk() }
    window.addEventListener('keydown', tast)
    return () => window.removeEventListener('keydown', tast)
  }, [onLuk])

  // Hvilke mapper er der givet adgang til? Serverens liste er den autoritative.
  useEffect(() => {
    let afbrudt = false
    void (async () => {
      const liste = await hentTrustedFolders(config, kind)
      if (afbrudt) return
      setAdgang(liste)
      if (liste?.length) {
        setMapper((m) => Array.from(new Set([...m, ...liste])))
      }
    })()
    return () => { afbrudt = true }
  }, [config, kind])

  // Er den valgte mappe betroet? Det er den samme regel code-mode selv bruger.
  useEffect(() => {
    let afbrudt = false
    if (!config || !valgt) { setBetroet(null); return }
    void (async () => {
      const t = await hentFolderTrust(config, kind, valgt)
      if (!afbrudt) setBetroet(t)
    })()
    return () => { afbrudt = true }
  }, [config, valgt, kind, adgang])

  const harAdgang = useMemo(() => new Set(adgang ?? []), [adgang])

  const tilfoejSti = (sti: string) => {
    const rent = sti.trim()
    if (!rent) return
    setMapper((m) => (m.includes(rent) ? m : [rent, ...m]))
    setValgt(rent)
    setNySti(null)
  }

  const tilfoej = async () => {
    if (onVaelgMappe) {
      const p = await onVaelgMappe()
      if (p) tilfoejSti(p)
      return
    }
    setNySti('')
  }

  const skiftBetroet = async () => {
    if (!config || !valgt) return
    setArbejder(true); setFejl('')
    const ny = await saetFolderTrust(config, kind, valgt, !betroet)
    if (ny === null) setFejl('Kunne ikke ændre tillid for mappen')
    else {
      setBetroet(ny)
      setAdgang((a) => {
        const nu = new Set(a ?? [])
        if (ny) nu.add(valgt); else nu.delete(valgt)
        return Array.from(nu)
      })
    }
    setArbejder(false)
  }

  const gem = () => {
    gemEnhedsnavn(navn.trim() === vaert ? '' : navn)
    if (valgt) {
      husArbejdsmappe(valgt)
      if (valgt !== root) onVaelg?.({ kind: 'workstation', root: valgt })
    }
    onGemNavn?.()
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
        <div className="envmenu-note">Shown in the panel's first line on this device.</div>

        <div className="envmenu-sektion">
          <div className="envmenu-sektion-head">
            <span className="envmenu-label">Folders</span>
            <button
              type="button"
              className="envmenu-add"
              onClick={() => void tilfoej()}
              title={onVaelgMappe ? 'Add folder' : 'Type a path to add a folder'}
            >
              <Plus size={12} /> Add
            </button>
          </div>

          {nySti !== null && (
            <div className="envmenu-ny-sti">
              <input
                type="text"
                value={nySti}
                autoFocus
                onChange={(e) => setNySti(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') tilfoejSti(nySti)
                  if (e.key === 'Escape') setNySti(null)
                }}
                placeholder="/path/to/folder"
                aria-label="Folder path"
              />
              <button type="button" className="envmenu-knap is-primaer" onClick={() => tilfoejSti(nySti)}>
                <Check size={12} />
              </button>
            </div>
          )}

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
                {harAdgang.has(m) && (
                  <ShieldCheck size={11} className="envmenu-mappe-adgang" aria-label="Access granted" />
                )}
              </button>
            ))}
          </div>

          {adgang === null && config && (
            <div className="envmenu-note">Could not load the access list from the server.</div>
          )}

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
          <div className="envmenu-sektion-head">
            <span className="envmenu-label">Environment variables</span>
            <span className="envmenu-badge">Coming soon</span>
          </div>
          <div className="envmenu-note">
            There is no environment-variable store in the backend yet.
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
