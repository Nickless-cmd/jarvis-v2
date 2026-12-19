import { useCallback, useEffect, useRef, useState } from 'react'
import { apiFetch, type ActiveRunSession, type ApiConfig } from '../lib/api'
import { getMcRuns, type McRun } from '../lib/missionControlApi'
import { listRoutines, type Routine } from '../lib/routinesApi'
import { getAlleSideTasks, type SideTask } from '../lib/sideTasksApi'
import { nyKilde, kildeSvar, kildeFejl, type Kilde } from '../lib/kilde'
import { subscribeWorkRefresh } from '../lib/workEvents'

const POLL_MS = 20_000
export const RUNS_LOFT = 200

export interface AktivKoersel { id: string; navn: string; detalje: string; startet?: string }

export interface McForside {
  aktive: Kilde<AktivKoersel[]>
  runs: Kilde<McRun[]>
  rutiner: Kilde<Routine[]>
  sideopgaver: Kilde<SideTask[]>
}

const tom = (): McForside => ({ aktive: nyKilde(), runs: nyKilde(), rutiner: nyKilde(), sideopgaver: nyKilde() })

/** Igangværende kørsler hentes fra chattens og rutinernes aktiv-lister.
 *  (`/central/runs` medtager nu også igangværende: include_running=True.) */
async function hentAktive(config: ApiConfig): Promise<AktivKoersel[]> {
  const [chat, rutiner] = await Promise.all([
    apiFetch<{ sessions?: ActiveRunSession[]; session_ids?: string[]; degraded?: boolean }>(config, '/chat/active-runs'),
    apiFetch<{ run_id: string; name?: string; status?: string; started_at?: string }[]>(config, '/api/routines/active-runs'),
  ])
  // Serveren svarer 200 med tom liste + `degraded` når den ikke kunne læse.
  if (chat.degraded || !Array.isArray(rutiner)) throw new Error('aktive kørsler ukendt')
  const sessioner = chat.sessions ?? (chat.session_ids ?? []).map((session_id) => ({ session_id, run_id: '', status: 'working' }))
  return [
    ...sessioner.map((s: ActiveRunSession) => ({
      id: `s:${s.session_id}`, navn: s.label || s.session_id,
      detalje: s.kind === 'autonom' ? 'Autonom' : 'Samtale',
    })),
    ...rutiner.map((r) => ({ id: `r:${r.run_id}`, navn: r.name || 'Rutine', detalje: 'Rutine', startet: r.started_at })),
  ]
}

/** Forsidens egne læsninger. Kun eksisterende ruter; hver kilde bærer sin egen
 *  alder og fejl, og ryddes ved skift af server, token eller rolle. */
export function useMcForside(config: ApiConfig | undefined, isOwner: boolean): McForside {
  const [data, setData] = useState<McForside>(tom)
  const generation = useRef(0)
  const cfgRef = useRef(config)
  cfgRef.current = config
  const optaget = useRef(0)

  const hent = useCallback(async () => {
    const cfg = cfgRef.current
    const gen = generation.current
    if (!cfg || document.visibilityState === 'hidden' || optaget.current === gen) return
    optaget.current = gen
    const laes = <K extends keyof McForside>(k: K, p: Promise<NonNullable<McForside[K]['data']>>) =>
      p.then(
        (d) => { if (generation.current === gen) setData((f) => ({ ...f, [k]: kildeSvar(d) })) },
        () => { if (generation.current === gen) setData((f) => ({ ...f, [k]: kildeFejl<unknown>(f[k]) }) as McForside) },
      )
    await Promise.all([
      laes('aktive', hentAktive(cfg)),
      laes('rutiner', listRoutines(cfg).then((r) => { if (!Array.isArray(r)) throw new Error('form'); return r })),
      ...(isOwner ? [
        laes('runs', getMcRuns(cfg, RUNS_LOFT).then((r) => r.recent_runs)),
        laes('sideopgaver', getAlleSideTasks(cfg)),
      ] : []),
    ])
    if (optaget.current === gen) optaget.current = 0
  }, [isOwner])

  useEffect(() => {
    generation.current += 1
    setData(tom())
    void hent()
    const id = setInterval(() => void hent(), POLL_MS)
    const visible = () => { if (document.visibilityState !== 'hidden') void hent() }
    document.addEventListener('visibilitychange', visible)
    const off = config ? subscribeWorkRefresh(config, () => { void hent() },
      ['runtime', 'agent', 'approval', 'approvals', 'task', 'routine', 'session'], 5000) : () => {}
    return () => { generation.current += 1; clearInterval(id); document.removeEventListener('visibilitychange', visible); off() }
  }, [hent, config?.apiBaseUrl, config?.authToken])

  return data
}
