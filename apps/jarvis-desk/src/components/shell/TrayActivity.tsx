import { useEffect, useRef } from 'react'
import { useStreamUdsnit } from '../../hooks/useStream'
import { getActiveRunSnapshot, type ApiConfig } from '../../lib/api'
import { erKontraktAktiv, getKontraktOverblik, type ContractAgentRow } from '../../lib/agentContractApi'
import { erLevendeTransport } from '../../lib/svarPacing'

type Agent = Pick<ContractAgentRow, 'agent_id' | 'run_id' | 'bucket'>
type Counts = { runs: number; autonomous: number; agents: number; uncertain: boolean }
type Bridge = { setTrayActivity?: (counts: Counts | null) => Promise<void> }
type Observation = { runs: Awaited<ReturnType<typeof getActiveRunSnapshot>>; agents: Agent[]; uncertain: boolean }

/** Project only work the server says is live. A scheduled wakeup, a historical
 * run id or a waiting approval has no place in the working count. */
export function trayCounts(data: Observation, localId: string | null): Counts {
  const keys = new Map<string, 'run' | 'auto' | 'agent'>()
  if (localId) keys.set('run:' + localId, 'run')
  for (const row of data.runs.activity ?? []) {
    keys.set('run:' + row.run_id, row.autonomous ? 'auto' : 'run')
  }
  // Old servers expose at most one run per session. A session id can
  // identify activity for display only, never a cancel target.
  for (const row of data.runs.sessions) {
    const key = row.run_id ? 'run:' + row.run_id : 'session:' + row.session_id
    if (!data.runs.activity && row.kind === 'autonom') keys.set(key, 'auto')
    else if (!keys.has(key)) keys.set(key, 'run')
  }
  for (const row of data.agents) {
    if (!row.agent_id || !erKontraktAktiv(row.bucket)) continue
    keys.set(row.run_id ? 'run:' + row.run_id : 'agent:' + row.agent_id, 'agent')
  }
  const types = [...keys.values()]
  const agents = types.filter(k => k === 'agent').length
  const autonomous = types.filter(k => k === 'auto').length
  return { runs: keys.size - agents - autonomous, autonomous, agents, uncertain: data.uncertain }
}

// Mounted once above the mode and session views. Desk keeps renderer timers
// enabled while hidden. Use the same scoped reads as the sidebar and panel.
export function TrayActivity({ config }: { config: ApiConfig }) {
  const localId = useStreamUdsnit(s => erLevendeTransport(s.status) ? s.activeRunId : null)
  const { apiBaseUrl, authToken } = config
  const update = useRef<((id: string | null) => void) | null>(null)

  useEffect(() => {
    const bridge = (window as Window & { jarvisDesk?: Bridge }).jarvisDesk
    const send = bridge?.setTrayActivity
    if (!send || !authToken || !apiBaseUrl) return
    const cfg = { apiBaseUrl, authToken }
    let disposed = false
    let reading = false
    let reconnect = false
    let timer: ReturnType<typeof setTimeout> | undefined
    let local: string | null = null
    let last = ''
    const data: Observation = { runs: { sessions: [], activity: undefined }, agents: [], uncertain: true }
    const publish = () => {
      const counts = trayCounts(data, local)
      const key = JSON.stringify(counts)
      if (key !== last) {
        last = key
        void send(counts).catch(() => { last = '' })
      }
      return counts.runs + counts.autonomous + counts.agents
    }
    update.current = id => { local = id; publish() }
    const tick = async (fresh = false) => {
      if (disposed) return
      clearTimeout(timer)
      if (reading) { reconnect = true; return }
      reading = true
      const age = fresh ? 0 : 3000
      const [runs, agents] = await Promise.allSettled([
        getActiveRunSnapshot(cfg, age),
        getKontraktOverblik(cfg, 'panel', age),
      ])
      reading = false
      if (disposed) return
      if (reconnect) { reconnect = false; void tick(true); return }
      // A transport failure is neither idle nor confirmation that stale
      // work continues. Display uncertainty until the next complete read.
      data.runs = runs.status === 'fulfilled' ? runs.value : { sessions: [], activity: undefined }
      data.agents = agents.status === 'fulfilled' ? agents.value.agents : []
      data.uncertain = runs.status === 'rejected' || agents.status === 'rejected'
      const active = publish()
      timer = setTimeout(tick, data.uncertain ? 12000 : active ? 4000 : 10000)
    }
    const online = () => { void tick(true) }
    window.addEventListener('online', online)
    void tick()
    return () => {
      disposed = true
      clearTimeout(timer)
      window.removeEventListener('online', online)
      update.current = null
      void send(null).catch(() => {})
    }
  }, [apiBaseUrl, authToken])
  useEffect(() => { update.current?.(localId) }, [localId, apiBaseUrl, authToken])
  return null
}
