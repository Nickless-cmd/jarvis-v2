import { useCallback, useEffect, useRef, useState } from 'react'
import type { ApiConfig } from '../lib/api'
import { subscribeWorkRefresh } from '../lib/workEvents'
import {
  getMcRuns, getMcAgents, getMcScheduledTasks, getMcOverviewSafe,
  type McRun, type McAgent, type McScheduledTask, type McOverview,
} from '../lib/missionControlApi'

const POLL_MS = 15_000

/** Mission Control-datalag: henter runs/agenter/planlagt/overblik og relevante live-hændelser
 *  via /ws (polling-fallback hvis nede). Samme robusthed som useCoworkData. Godkendelser
 *  hentes separat via useCoworkData (actionable queue) i MC-containeren. */
export function useMissionControl(config: ApiConfig | undefined, isOwner: boolean) {
  const [runs, setRuns] = useState<McRun[]>([])
  const [activeRun, setActiveRun] = useState<{ run_id?: string; status?: string } | null>(null)
  const [failedCount, setFailedCount] = useState(0)
  const [agents, setAgents] = useState<McAgent[]>([])
  const [scheduled, setScheduled] = useState<McScheduledTask[]>([])
  const [overview, setOverview] = useState<McOverview | null>(null)
  // Codex' punkt 2 (21/9-2026): `allSettled` kasserede hver eneste afvisning,
  // og tilstanden blev staaende paa sin start-[]. Et totalt API-udfald tegnede
  // sig derfor som «0 kører · 0 fejlet · ingen kørsler» — Mission Controls
  // forside sagde «alt roligt» om noget den intet vidste om. Overblikket er
  // med vilje IKKE med: det er bloedt og har sit eget fald-tilbage.
  const [udfald, setUdfald] = useState<string[]>([])

  const cfgRef = useRef(config)
  cfgRef.current = config
  const aliveRef = useRef(true)
  useEffect(() => {
    aliveRef.current = true
    return () => { aliveRef.current = false }
  }, [])
  const generation = useRef(0)
  const inFlight = useRef<number | null>(null)
  const pending = useRef<number | null>(null)
  const refresh = useCallback(async () => {
    const cfg = cfgRef.current
    const gen = generation.current
    if (!cfg) return
    if (inFlight.current === gen) { pending.current = gen; return }
    inFlight.current = gen
    const ifAlive = <T,>(fn: (v: T) => void) => (v: T) => { if (aliveRef.current && generation.current === gen) fn(v) }
    try {
    const KILDER = ['kørslerne', 'agenterne', 'de planlagte opgaver']
    const svar = await Promise.allSettled([
      getMcRuns(cfg, 30).then(ifAlive((r) => {
        setRuns(r.recent_runs ?? [])
        setActiveRun(r.active_run ?? null)
        setFailedCount(r.summary?.failed_count ?? 0)
      })),
      isOwner ? getMcAgents(cfg).then(ifAlive((r) => setAgents(r.agents ?? []))) : Promise.resolve(),
      getMcScheduledTasks(cfg).then(ifAlive(setScheduled)),
      getMcOverviewSafe(cfg).then(ifAlive(setOverview)).catch(() => { /* overblik er blødt */ }),
    ])
    if (aliveRef.current && generation.current === gen) {
      setUdfald(KILDER.filter((_, i) => svar[i]?.status === 'rejected'))
    }
    } finally {
      if (inFlight.current === gen) {
        inFlight.current = null
        if (pending.current === gen) {
          pending.current = null
          if (aliveRef.current && generation.current === gen && document.visibilityState !== 'hidden') void refresh()
        }
      }
    }
  }, [isOwner])

  useEffect(() => {
    generation.current += 1
    pending.current = null
    setRuns([]); setActiveRun(null); setFailedCount(0); setAgents([]); setScheduled([]); setOverview(null)
    setUdfald(['kørslerne', ...(isOwner ? ['agenterne'] : []), 'de planlagte opgaver'])
  }, [isOwner, config?.apiBaseUrl, config?.authToken])

  useEffect(() => {
    const visibleRefresh = () => { if (document.visibilityState !== 'hidden') void refresh() }
    visibleRefresh()
    const id = setInterval(visibleRefresh, POLL_MS)
    document.addEventListener('visibilitychange', visibleRefresh)
    return () => { clearInterval(id); document.removeEventListener('visibilitychange', visibleRefresh) }
  }, [refresh, config?.apiBaseUrl, config?.authToken])

  useEffect(() => {
    const cfg = cfgRef.current
    if (!cfg) return
    return subscribeWorkRefresh(cfg, () => { if (document.visibilityState !== 'hidden') void refresh() },
      ['runtime', 'agent', 'approval', 'approvals', 'task', 'cost'], 10_000)
  }, [refresh, config?.apiBaseUrl, config?.authToken])

  return { runs, activeRun, failedCount, agents, scheduled, overview, udfald, refresh }
}
