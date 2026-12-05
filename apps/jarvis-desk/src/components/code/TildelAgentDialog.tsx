import { useEffect, useRef, useState } from 'react'
import { Bot, X } from 'lucide-react'
import type { ApiConfig } from '../../lib/api'
import { tildelAgent, type SideTask } from '../../lib/sideTasksApi'
import '../../styles/side-opgave-dialog.css'

/**
 * Tildel en sideopgave til en agent. Boks midt på skærmen, samme form som
 * `EnvironmentMenu` og `SideOpgaveDialog`.
 *
 * ## Hvorfor den er en EGEN boks og ikke en knap i menuen
 *
 * «Tildel en agent» lover noget andet end «Løs i denne samtale»: den ene lægger
 * arbejdet på Jarvis, den anden på en agent. To ens knapper side om side er
 * hvordan man tager fejl og opdager det tre runder senere. Boksen siger derfor
 * eksplicit hvem der får opgaven, og at ansvaret for resultatet bliver hos
 * Jarvis.
 *
 * ## Ruterne
 *
 * `claude-cli` og `agy-cli` er de to vi bruger. `codex-cli` står med, men
 * mærket: dens sandbox gør `.git` read-only, så den kan ikke committe (målt
 * 3/12-2026, to gange). Den kan tildeles læseopgaver — den skal bare ikke se
 * ud som et lige godt valg.
 */

const ROLLER: { id: string; navn: string; hvad: string }[] = [
  { id: 'researcher', navn: 'Researcher', hvad: 'læser og rapporterer — rører ingen filer' },
  { id: 'critic', navn: 'Critic', hvad: 'reviewer et eksisterende arbejde' },
  { id: 'planner', navn: 'Planner', hvad: 'lægger en plan, udfører intet' },
  { id: 'executor', navn: 'Executor', hvad: 'skriver kode i eget worktree' },
]

const RUTER: { id: string; navn: string; note?: string }[] = [
  { id: 'claude-cli', navn: 'Claude' },
  { id: 'agy-cli', navn: 'Antigravity' },
  { id: 'codex-cli', navn: 'Codex', note: 'kan ikke committe — .git er read-only' },
]

export function TildelAgentDialog({
  config, opgave, sessionId, onClose, onTildelt,
}: {
  config?: ApiConfig
  opgave: SideTask
  /** Den samtale opgaven hører til; vækningen sendes hertil. */
  sessionId: string
  onClose: () => void
  onTildelt?: (agentId: string) => void
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const [rolle, setRolle] = useState('researcher')
  const [model, setModel] = useState('claude-cli')
  const [travl, setTravl] = useState(false)
  const [fejl, setFejl] = useState('')

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null
    const dialog = ref.current
    if (dialog?.showModal) dialog.showModal()
    else dialog?.setAttribute('open', '')
    return () => { dialog?.close?.(); previous?.focus() }
  }, [])

  const tildel = async () => {
    if (travl) return
    if (!config) { setFejl('Ingen forbindelse til serveren'); return }
    if (!sessionId) { setFejl('Opgaven har ingen samtale at rapportere tilbage til'); return }
    setTravl(true); setFejl('')
    try {
      const svar = await tildelAgent(config, opgave.side_task_id, rolle, model, sessionId)
      onTildelt?.(svar.agent_id)
      onClose()
    } catch (e) {
      setFejl(e instanceof Error ? e.message : 'Kunne ikke tildele opgaven')
    } finally { setTravl(false) }
  }

  const valgtRolle = ROLLER.find((r) => r.id === rolle)
  const valgtRute = RUTER.find((r) => r.id === model)

  return (
    <dialog
      ref={ref}
      className="sod"
      aria-label="Tildel sideopgave til en agent"
      data-testid="tildel-agent-dialog"
      onCancel={(event) => { event.preventDefault(); onClose() }}
      onClick={(event) => { if (event.target === event.currentTarget) onClose() }}
    >
      <div className="sod-indi">
        <button type="button" className="sod-luk" aria-label="Luk" onClick={onClose}>
          <X size={18} />
        </button>
        <h2 className="sod-overskrift">Tildel til en agent</h2>
        <p className="sod-note">
          <Bot size={14} aria-hidden="true" /> «{opgave.title}»
        </p>

        <label className="sod-label" htmlFor="ta-rolle">Rolle</label>
        <select
          id="ta-rolle"
          className="sod-input"
          value={rolle}
          onChange={(e) => setRolle(e.target.value)}
        >
          {ROLLER.map((r) => <option key={r.id} value={r.id}>{r.navn}</option>)}
        </select>
        {valgtRolle && <p className="sod-hjaelp">{valgtRolle.hvad}</p>}

        <label className="sod-label" htmlFor="ta-rute">Kørselsrute</label>
        <select
          id="ta-rute"
          className="sod-input"
          value={model}
          onChange={(e) => setModel(e.target.value)}
        >
          {RUTER.map((r) => <option key={r.id} value={r.id}>{r.navn}</option>)}
        </select>
        {valgtRute?.note && <p className="sod-hjaelp sod-advarsel">{valgtRute.note}</p>}

        <p className="sod-hjaelp">
          Agenten får sin egen session og kører videre selv om du lukker panelet.
          Den kan ikke lukke opgaven — resultatet kommer tilbage til Jarvis, som
          afgør om det er bevis nok. Du får besked i indbakken når den er sat i gang.
        </p>

        {fejl && <p className="sod-fejl" role="alert">{fejl}</p>}

        <div className="sod-knapper">
          <button type="button" className="sod-knap" onClick={onClose} disabled={travl}>
            Annullér
          </button>
          <button type="button" className="sod-knap sod-primaer" onClick={() => void tildel()} disabled={travl}>
            {travl ? 'Tildeler…' : 'Tildel'}
          </button>
        </div>
      </div>
    </dialog>
  )
}
