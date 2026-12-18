import { useContext, useState, useSyncExternalStore } from 'react'
import { StreamContext } from '../../contexts/StreamContext'
import { apiFetch, type ApiConfig } from '../../lib/api'

type SurfaceIdentity = { surface_id: string; revision: number }

export function SurfaceIdentities({ config, sessionId, runId }: {
  config: ApiConfig; sessionId: string; runId: string
}) {
  const stream = useContext(StreamContext)
  const selection = useSyncExternalStore(
    stream?.abonner ?? (() => () => {}),
    () => stream?.hent().selectedSurface ?? null,
  )
  const [loading, setLoading] = useState(false)
  const [disclosure, setDisclosure] = useState<{
    config: ApiConfig; sessionId: string; runId: string; surfaces: SurfaceIdentity[]; error: boolean
  } | null>(null)
  const current = disclosure?.config === config && disclosure.sessionId === sessionId && disclosure.runId === runId
    ? disclosure : null

  async function toggle() {
    if (current) {
      setDisclosure(null)
      return
    }
    if (loading) return
    setLoading(true)
    const scope = { config, sessionId, runId }
    try {
      const response = await apiFetch<{ surfaces: SurfaceIdentity[] }>(config,
        `/chat/sessions/${encodeURIComponent(sessionId)}/runs/${encodeURIComponent(runId)}/surface-identities`,
        { method: 'POST' })
      setDisclosure({ ...scope, surfaces: response.surfaces, error: false })
    } catch {
      setDisclosure({ ...scope, surfaces: [], error: true })
    } finally {
      setLoading(false)
    }
  }

  return <div>
    <button type="button" disabled={loading} aria-expanded={!!current} onClick={() => void toggle()}>
      {current ? 'Skjul flade-ID’er' : 'Vis flade-ID’er'}
    </button>
    {current && <div role="status">
      {current.error ? 'Flade-ID’er er ikke tilgængelige.' : current.surfaces.length === 0
        ? 'Ingen verificerede flade-ID’er er tilgængelige.'
        : current.surfaces.map(surface => <div key={surface.surface_id}>
          Flade <code>{surface.surface_id}</code>, revision {surface.revision}
          {stream && <button type="button" onClick={() => {
            stream.hent().selectSurface(sessionId, { run_id: runId, ...surface })
          }}>{selection?.sessionId === sessionId && selection.surface.run_id === runId && selection.surface.surface_id === surface.surface_id ? 'Valgt til næste besked' : 'Vælg flade til næste besked'}</button>}
        </div>)}
    </div>}
  </div>
}
