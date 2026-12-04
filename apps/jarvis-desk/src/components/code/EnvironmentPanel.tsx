import { useEffect, useMemo, useState } from 'react'
import { ChevronRight, ListTodo } from 'lucide-react'
import { BranchVaelger } from './BranchVaelger'
import { WorkspaceVaelger } from './WorkspaceVaelger'
import { apiFetch, getGitStatus, type GitStatus, type ApiConfig } from '../../lib/api'
import { getConnectors, type Connector } from '../../lib/connectorsApi'
import { getReviewAendringer, type ReviewFil } from '../../lib/coworkApi'
import { getKontraktOverblik } from '../../lib/agentContractApi'
import { listRoutines, type Routine } from '../../lib/routinesApi'
import type { EnvironmentEvidence, SourceEvidence } from '../../lib/environmentEvidence'

type Wakeup = { wakeup_id: string; prompt: string; status: string; session_id?: string | null }
type SchedulingState = { wakeups?: { pending?: Wakeup[]; fired?: Wakeup[]; consumed?: Wakeup[] } }

const SYNLIGE_OUTPUTS = 3
const SYNLIGE_KILDER = 4

/** De tilstande der betyder «noget arbejder lige nu». `done` og `failed` er
 *  terminale, og `unknown` siger vi ikke noget om — en optælling der gætter
 *  på den er værre end en der udelader den. */
const I_GANG: string[] = [
  'queued', 'active', 'settling', 'retry_pending',
  'waiting_for_client', 'waiting_for_approval', 'waiting_for_budget',
]

/** Andelen af kontekstvinduet der er brugt. `komprimerVed` er det loft
 *  komprimeringen fyrer ved, saa 100 % betyder «lige før compaction» — ikke
 *  «modellens maksimum», som er et andet og større tal. */
function kontekstProcent(brugt: number, loft: number): number | null {
  if (!loft || loft <= 0 || brugt <= 0) return null
  return Math.min(100, Math.round((brugt / loft) * 100))
}

function sessionFraRutine(rutine: Routine): string {
  for (const felt of [rutine.trigger_config, rutine.delivery_policy, rutine.inbox_policy]) {
    const id = felt['session_id']
    if (typeof id === 'string' && id.trim()) return id.trim()
  }
  return `routine-${rutine.routine_id}`
}

/**
 * Miljø — den kompakte oversigt over hvor arbejdet foregår lige nu.
 *
 * Panelet er en OVERSIGT, ikke en administrationsflade (Bjørn 4/12-2026).
 * Det viser repository, kontekstfylde, connectors, de synlige outputs og en
 * kompakt status for baggrundsarbejdet — og det ejer ikke de øvrige paneler.
 * Ændringer, baggrundsjob og browseren har deres eget liv, egne knapper og
 * egen lukning; de åbnes og lukkes uafhængigt af dette panel.
 */
export function EnvironmentPanel({
  config, kind, root, refreshKey = 0,
  working,
  sessionId,
  onVaelgWorkspace, onVaelgMappe, komprimerVed = 0, kontekstTokens,
  onOpretSideOpgave, gitMissing = false, installingTool = '', onInstallTool,
  evidence, onOpenSource,
}: {
  config?: ApiConfig
  kind: 'container' | 'workstation'
  root: string
  refreshKey?: number
  working: boolean
  totalTokens?: number
  evidence?: EnvironmentEvidence
  sessionId?: string | null
  hasHistory?: boolean
  isOwner?: boolean
  onVaelgWorkspace?: (valg: { kind: string; root: string }) => void
  onVaelgMappe?: () => Promise<string | null>
  onOpretSideOpgave?: () => void
  onChanged?: () => void
  onOpenAgent?: (agent: unknown) => void
  onOpenSource?: (source: SourceEvidence) => void
  onOpenTool?: (tool: unknown) => void
  gitMissing?: boolean
  komprimerVed?: number
  kontekstTokens?: number
  installingTool?: string
  onInstallTool?: (tool: string) => void
}) {
  const [git, setGit] = useState<GitStatus | null>(null)
  const [connectors, setConnectors] = useState<Connector[]>([])
  const [filer, setFiler] = useState<ReviewFil[]>([])
  const [wakeups, setWakeups] = useState<Wakeup[]>([])
  const [rutiner, setRutiner] = useState<Routine[]>([])
  const [baggrund, setBaggrund] = useState<{ aktive: number; faerdige: number; fejlede: number }>(
    { aktive: 0, faerdige: 0, fejlede: 0 },
  )

  // Panelet er en STATISK oversigt — repository, gren, kontekst, connectors.
  // Det maa ikke kraeve at en tur har koert: i en ny samtale er baade
  // hasHistory og working falske, og panelet skjulte sig selv netop der
  // hvor man har mest brug for at se miljoeet (Bjørn 4/12-2026).

  useEffect(() => {
    if (!config || !root) return
    let cancelled = false
    getGitStatus(config, kind, root)
      .then((g) => { if (!cancelled) setGit(g) })
      .catch(() => { if (!cancelled) setGit(null) })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, root, refreshKey, working, config?.apiBaseUrl, config?.authToken])

  useEffect(() => {
    if (!config) return
    let cancelled = false
    getConnectors(config)
      .then((list) => { if (!cancelled) setConnectors(list) })
      .catch(() => { if (!cancelled) setConnectors([]) })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config?.apiBaseUrl, config?.authToken, refreshKey])

  useEffect(() => {
    if (!config) return
    let cancelled = false
    getReviewAendringer(config, false, 'server', '')
      .then((d) => { if (!cancelled) setFiler(d.files ?? []) })
      .catch(() => { if (!cancelled) setFiler([]) })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config?.apiBaseUrl, config?.authToken, refreshKey])

  useEffect(() => {
    if (!config) return
    let cancelled = false
    const hent = () => {
      getKontraktOverblik(config, 'panel')
        .then((o) => {
          if (cancelled) return
          const rows = o.agents ?? []
          const aktiv = rows.filter((r) => I_GANG.includes(r.bucket)).length
          const fejlet = rows.filter((r) => r.bucket === 'failed' || r.bucket === 'timed_out').length
          const faerdig = rows.filter((r) => r.bucket === 'done').length
          setBaggrund({ aktive: aktiv, faerdige: faerdig, fejlede: fejlet })
        })
        .catch(() => { if (!cancelled) setBaggrund({ aktive: 0, faerdige: 0, fejlede: 0 }) })
    }
    hent()
    const id = window.setInterval(hent, 5000)
    return () => { cancelled = true; window.clearInterval(id) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config?.apiBaseUrl, config?.authToken, sessionId])

  useEffect(() => {
    if (!config || !sessionId) return
    let cancelled = false
    void (async () => {
      try {
        const [scheduling, alle] = await Promise.all([
          apiFetch<SchedulingState>(config, '/api/scheduling/state'),
          listRoutines(config),
        ])
        if (cancelled) return
        const alleWakeups = [
          ...(scheduling.wakeups?.pending ?? []),
          ...(scheduling.wakeups?.fired ?? []),
          ...(scheduling.wakeups?.consumed ?? []),
        ]
        setWakeups(alleWakeups.filter((w) => w.session_id === sessionId))
        setRutiner(alle.filter((r) => sessionFraRutine(r) === sessionId))
      } catch {
        if (!cancelled) { setWakeups([]); setRutiner([]) }
      }
    })()
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config?.apiBaseUrl, config?.authToken, sessionId])

  // Kilder dedup'es paa domæne — to sider paa samme vaert er ét sted.
  const kilder = useMemo(() => {
    const set = new Set<string>()
    const ud: SourceEvidence[] = []
    for (const kilde of evidence?.sources ?? []) {
      if (set.has(kilde.domaene)) continue
      set.add(kilde.domaene)
      ud.push(kilde)
    }
    return ud.slice(-SYNLIGE_KILDER)
  }, [evidence])

  const kontekst = kontekstProcent(kontekstTokens ?? 0, komprimerVed)
  const skalGenopret = useMemo(
    () => connectors.filter((c) => !c.connected && c.status !== 'coming_soon').length,
    [connectors],
  )
  const visteFiler = filer.slice(0, SYNLIGE_OUTPUTS)
  const iKo = wakeups.length + rutiner.length

  return (
    <aside className="miljoe" aria-label="Miljø">
      <div className="miljoe-head">Miljø</div>

      <div className="miljoe-blok">
        <div className="miljoe-ws">{git?.repo || 'jarvis-v2'}</div>
        <div className="miljoe-meta">
          <span>{git?.host || 'jarvis-v2'}</span>
          <span className="miljoe-prik">•</span>
          <span>{root === 'repo' ? '/media/projects' : root}</span>
        </div>
        <div className="miljoe-meta">
          {git?.link && git.link !== 'ok'
            ? <span className="miljoe-muted">{git.link === 'genforbinder' ? 'Genforbinder…' : 'Broen er nede'}</span>
            : git?.is_git
              ? <BranchVaelger config={config} kind={kind} root={root} aktuel={git.branch} onSkiftet={() => { /* næste refresh henter den nye gren */ }} />
              : <span className="miljoe-muted">{git ? 'Ikke et git-repo' : 'Henter…'}</span>}
        </div>
        {onVaelgMappe && (
          <div className="miljoe-meta">
            <WorkspaceVaelger config={config} kind={kind} root={root}
              onVaelg={onVaelgWorkspace} onVaelgMappe={onVaelgMappe} />
          </div>
        )}
      </div>

      <div className="miljoe-skel" />

      <div className="miljoe-raekke">
        <span className="miljoe-navn">Kontekst</span>
        <ChevronRight size={13} className="miljoe-pil" />
        <span className="miljoe-vaerdi">
          {kontekst === null ? '—' : `${kontekst}%`}
        </span>
      </div>
      <div className="miljoe-bar" role="presentation">
        <span
          className={`miljoe-bar-fyld${kontekst !== null && kontekst >= 85 ? ' er-hoej' : ''}`}
          style={{ width: `${kontekst ?? 0}%` }}
        />
      </div>

      <div className="miljoe-raekke">
        <span className="miljoe-navn">Connectors</span>
        <ChevronRight size={13} className="miljoe-pil" />
        <span className="miljoe-vaerdi">
          {connectors.length === 0
            ? '—'
            : skalGenopret > 0 ? `${skalGenopret} at genoprette` : `${connectors.length}`}
        </span>
      </div>

      {kilder.length > 0 && (
        <>
          <div className="miljoe-raekke">
            <span className="miljoe-navn">Kilder</span>
            <ChevronRight size={13} className="miljoe-pil" />
          </div>
          <ul className="miljoe-filer">
            {kilder.map((kilde) => (
              <li key={kilde.url}>
                <button type="button" className="miljoe-kilde" title={kilde.url}
                  onClick={() => onOpenSource?.(kilde)}>
                  {kilde.domaene}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}

      <div className="miljoe-raekke">
        <span className="miljoe-navn">Outputs</span>
        <ChevronRight size={13} className="miljoe-pil" />
      </div>
      {visteFiler.length > 0 ? (
        <ul className="miljoe-filer">
          {visteFiler.map((f) => (
            <li key={f.path} title={f.path}>
              <span className="miljoe-filnavn">{f.path}</span>
            </li>
          ))}
        </ul>
      ) : (
        <div className="miljoe-muted miljoe-tom">Ingen filer endnu</div>
      )}

      <div className="miljoe-raekke">
        <span className="miljoe-navn">Baggrund</span>
        <ChevronRight size={13} className="miljoe-pil" />
        <span className="miljoe-vaerdi">{baggrund.aktive > 0 ? `${baggrund.aktive} kører` : ''}</span>
      </div>
      {iKo > 0 && (
        <div className="miljoe-muted miljoe-tom">{iKo} i kø i denne samtale</div>
      )}
      <div className="miljoe-status">
        <span>{baggrund.faerdige} færdige</span>
        {baggrund.fejlede > 0 && <span className="miljoe-fejl">{baggrund.fejlede} fejlede</span>}
      </div>

      {gitMissing && kind === 'workstation' && (
        <button type="button" className="miljoe-handling" disabled={installingTool === 'git'}
          onClick={() => onInstallTool?.('git')}>
          {installingTool === 'git' ? 'Installerer git…' : 'git mangler — installér'}
        </button>
      )}

      {onOpretSideOpgave && (
        <button type="button" className="miljoe-handling" onClick={onOpretSideOpgave}>
          <ListTodo size={13} /> Opret side-opgave
        </button>
      )}
    </aside>
  )
}
