import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'
import { apiFetch, type ApiConfig } from '../../lib/api'
import { detectArtifacts } from '../../lib/artifacts'
import { getConnectors, setEnabled, type Connector } from '../../lib/connectorsApi'
import { getReviewAendringer, type ReviewFil } from '../../lib/coworkApi'
import { listRoutines, type Routine } from '../../lib/routinesApi'
import type { ContentBlock } from '../../lib/sseProtocol'
import { KontekstDetaljer } from './ContextDrawer'

type SektionId = 'miljoe' | 'kontekst' | 'connectors' | 'outputs' | 'baggrund' | 'aendringer'

type Wakeup = {
  wakeup_id: string
  prompt: string
  status: string
  session_id?: string | null
}

type SchedulingState = {
  wakeups?: {
    pending?: Wakeup[]
    fired?: Wakeup[]
    consumed?: Wakeup[]
  }
}

export type SideSkinneProps = {
  config?: ApiConfig
  sessionId?: string | null
  artifactBlocks?: ContentBlock[]
  miljoe?: ReactNode
  baggrund?: ReactNode
  aendringer?: ReactNode
  reviewKilde?: 'server' | 'maskine'
  reviewRod?: string
  reviewRefreshKey?: string | number
  only?: Extract<SektionId, 'baggrund' | 'aendringer'>
}

function sessionFraRutine(rutine: Routine): string {
  for (const felt of [rutine.trigger_config, rutine.delivery_policy, rutine.inbox_policy]) {
    const id = felt['session_id']
    if (typeof id === 'string' && id.trim()) return id.trim()
  }
  // Personlige rutiner har en deterministisk samtale; se
  // core/services/routine_session.py:routine_session_id.
  return `routine-${rutine.routine_id}`
}

function Sektion({
  id, titel, badge, aaben, onToggle, children,
}: {
  id: SektionId
  titel: string
  badge?: number
  aaben: boolean
  onToggle: () => void
  children: ReactNode
}) {
  const bodyId = `side-skinne-${id}`
  return (
    <section className={`side-skinne-sektion${aaben ? ' er-aaben' : ''}`}>
      <button
        type="button"
        className="side-skinne-header"
        aria-expanded={aaben}
        aria-controls={bodyId}
        onClick={onToggle}
      >
        {aaben ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        <span className="side-skinne-titel">{titel}</span>
        {badge !== undefined && <span className="side-skinne-badge">{badge}</span>}
      </button>
      {aaben && <div id={bodyId} className="side-skinne-indhold">{children}</div>}
    </section>
  )
}

export function SideSkinne({
  config,
  sessionId,
  artifactBlocks = [],
  miljoe,
  baggrund,
  aendringer,
  reviewKilde = 'server',
  reviewRod = '',
  reviewRefreshKey = 0,
  only,
}: SideSkinneProps) {
  const [aabne, setAabne] = useState<Set<SektionId>>(
    () => new Set<SektionId>(['miljoe', 'outputs', 'baggrund', 'aendringer']),
  )
  const [connectors, setConnectors] = useState<Connector[]>([])
  const [connectorFejl, setConnectorFejl] = useState('')
  const [connectorTravl, setConnectorTravl] = useState('')
  const [reviewFiler, setReviewFiler] = useState<ReviewFil[]>([])
  const [outputsFejl, setOutputsFejl] = useState('')
  const [wakeups, setWakeups] = useState<Wakeup[]>([])
  const [rutiner, setRutiner] = useState<Routine[]>([])
  const [baggrundFejl, setBaggrundFejl] = useState('')
  const artifacts = useMemo(() => detectArtifacts(artifactBlocks), [artifactBlocks])

  useEffect(() => {
    if (!config || only) return
    let aktiv = true
    const hent = async () => {
      try {
        const data = await getConnectors(config)
        if (aktiv) { setConnectors(data); setConnectorFejl('') }
      } catch {
        if (aktiv) setConnectorFejl('Kunne ikke hente connectors')
      }
    }
    void hent()
    return () => { aktiv = false }
  }, [config, only])

  useEffect(() => {
    if (!config || only) return
    let aktiv = true
    const hent = async () => {
      try {
        const data = await getReviewAendringer(config, false, reviewKilde, reviewRod)
        if (aktiv) { setReviewFiler(data.files ?? []); setOutputsFejl('') }
      } catch {
        if (aktiv) setOutputsFejl('Kunne ikke læse arbejdstræet')
      }
    }
    void hent()
    return () => { aktiv = false }
  }, [config, only, reviewKilde, reviewRod, reviewRefreshKey])

  useEffect(() => {
    if (!config || !sessionId || only === 'aendringer') return
    let aktiv = true
    const hent = async () => {
      try {
        const [scheduling, alleRutiner] = await Promise.all([
          apiFetch<SchedulingState>(config, '/api/scheduling/state'),
          listRoutines(config),
        ])
        if (!aktiv) return
        const alleWakeups = [
          ...(scheduling.wakeups?.pending ?? []),
          ...(scheduling.wakeups?.fired ?? []),
          ...(scheduling.wakeups?.consumed ?? []),
        ]
        setWakeups(alleWakeups.filter((wakeup) => wakeup.session_id === sessionId))
        setRutiner(alleRutiner.filter((rutine) => sessionFraRutine(rutine) === sessionId))
        setBaggrundFejl('')
      } catch {
        if (aktiv) setBaggrundFejl('Kunne ikke hente vækninger og rutiner')
      }
    }
    void hent()
    return () => { aktiv = false }
  }, [config, sessionId, only])

  const skift = (id: SektionId) => setAabne((gamle) => {
    const naeste = new Set(gamle)
    if (naeste.has(id)) naeste.delete(id)
    else naeste.add(id)
    return naeste
  })

  const toggleConnector = async (connector: Connector) => {
    if (!config || connectorTravl) return
    setConnectorTravl(connector.id)
    try {
      await setEnabled(config, connector.id, !connector.enabled)
      setConnectors((gamle) => gamle.map((item) => (
        item.id === connector.id ? { ...item, enabled: !connector.enabled } : item
      )))
      setConnectorFejl('')
    } catch {
      setConnectorFejl(`Kunne ikke ændre ${connector.name}`)
    } finally {
      setConnectorTravl('')
    }
  }

  const sektion = (id: SektionId, titel: string, indhold: ReactNode, badge?: number) => (
    <Sektion id={id} titel={titel} badge={badge} aaben={aabne.has(id)} onToggle={() => skift(id)}>
      {indhold}
    </Sektion>
  )

  return (
    <aside className="side-skinne" aria-label="Sidepanel">
      {!only && sektion('miljoe', 'Miljø', miljoe ?? (
        <div className="side-skinne-tom">Miljøoplysninger findes i Code-visningen.</div>
      ))}
      {!only && sektion('kontekst', 'Kontekst', (
        <KontekstDetaljer config={config} sessionId={sessionId} refreshKey={reviewRefreshKey} />
      ))}
      {!only && sektion('connectors', 'Connectors', (
        <>
          {connectorFejl && <div className="side-skinne-fejl">{connectorFejl}</div>}
          <ul className="side-skinne-liste">
            {connectors.map((connector) => (
              <li key={connector.id}>
                <span>
                  <strong>{connector.name}</strong>
                  <small>{connector.connected ? (connector.enabled ? 'Aktiv' : 'Forbundet, slået fra') : (connector.status === 'coming_soon' ? 'Kommer snart' : 'Ikke forbundet')}</small>
                </span>
                <button
                  type="button"
                  role="switch"
                  aria-checked={connector.enabled}
                  aria-label={`${connector.name}: ${connector.enabled ? 'slå fra' : 'slå til'}`}
                  className="side-skinne-toggle"
                  disabled={!connector.connected || connector.status === 'coming_soon' || connectorTravl === connector.id}
                  onClick={() => void toggleConnector(connector)}
                >
                  <span />
                </button>
              </li>
            ))}
          </ul>
        </>
      ), connectors.length)}
      {!only && sektion('outputs', 'Outputs', (
        <div className="side-skinne-outputgrupper">
          <div>
            <h4>Artefakter</h4>
            {artifacts.length ? (
              <ul className="side-skinne-liste">
                {artifacts.map((artifact, index) => (
                  <li key={`${artifact.kind}-${artifact.filePath ?? artifact.title}-${index}`}>
                    <span><strong>{artifact.title}</strong><small>{artifact.kind}</small></span>
                  </li>
                ))}
              </ul>
            ) : <div className="side-skinne-tom">Ingen artefakter</div>}
          </div>
          <div>
            <h4>Filer i arbejdstræet</h4>
            {outputsFejl && <div className="side-skinne-fejl">{outputsFejl}</div>}
            {reviewFiler.length ? (
              <ul className="side-skinne-liste">
                {reviewFiler.map((fil) => (
                  <li key={fil.path}><span><strong>{fil.path}</strong><small>+{fil.added} −{fil.removed}</small></span></li>
                ))}
              </ul>
            ) : !outputsFejl && <div className="side-skinne-tom">Ingen ændrede filer</div>}
          </div>
        </div>
      ), artifacts.length + reviewFiler.length)}
      {(!only || only === 'baggrund') && sektion('baggrund', 'Baggrund', (
        <>
          {baggrund}
          {baggrundFejl && <div className="side-skinne-fejl">{baggrundFejl}</div>}
          <div className="side-skinne-underliste">
            <h4>Vækninger i samtalen</h4>
            {wakeups.length ? (
              <ul className="side-skinne-liste">
                {wakeups.map((wakeup) => (
                  <li key={wakeup.wakeup_id}><span><strong>{wakeup.prompt}</strong><small>{wakeup.status}</small></span></li>
                ))}
              </ul>
            ) : <div className="side-skinne-tom">Ingen vækninger</div>}
          </div>
          <div className="side-skinne-underliste">
            <h4>Rutiner i samtalen</h4>
            {rutiner.length ? (
              <ul className="side-skinne-liste">
                {rutiner.map((rutine) => (
                  <li key={rutine.routine_id}><span><strong>{rutine.name}</strong><small>{rutine.status}</small></span></li>
                ))}
              </ul>
            ) : <div className="side-skinne-tom">Ingen rutiner</div>}
          </div>
        </>
      ), wakeups.length + rutiner.length)}
      {(!only || only === 'aendringer') && sektion('aendringer', 'Ændringer', aendringer ?? (
        <div className="side-skinne-tom">Ingen ændringer åbne</div>
      ), reviewFiler.length)}
    </aside>
  )
}
