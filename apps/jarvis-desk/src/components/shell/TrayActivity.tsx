import { useEffect, useRef } from 'react'
import { useStreamUdsnit } from '../../hooks/useStream'
import { getActiveRunSnapshot, type ApiConfig } from '../../lib/api'
import { erKontraktAktiv, getKontraktOverblik, type ContractAgentRow } from '../../lib/agentContractApi'
import { erLevendeTransport } from '../../lib/svarPacing'
import { subscribeWorkEvents } from '../../lib/workEvents'
import { lavTrailingThrottle } from '../../lib/trailingThrottle'

const runChange = /^runtime\.visible_run_(started|completed|failed|cancelled|interrupted)$/
const agentChange = new Set(['notifikation.agent', 'runtime.agent_auto_cancelled', 'agent.outcome_unknown'])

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
    let queued = false
    let pollDue = true
    let freshRuns = false
    let freshAgents = false
    let runsUnknown = true
    let agentsUnknown = true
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
    const tick = async () => {
      if (disposed) return
      if (reading) { queued = true; return }
      if (!pollDue && !freshRuns && !freshAgents) return
      reading = true
      const full = pollDue
      const readRuns = full || freshRuns
      const readAgents = full || freshAgents
      const runAge = freshRuns ? 0 : 3000
      const agentAge = freshAgents ? 0 : 3000
      pollDue = freshRuns = freshAgents = false
      const [runs, agents] = await Promise.allSettled([
        readRuns ? getActiveRunSnapshot(cfg, runAge) : undefined,
        readAgents ? getKontraktOverblik(cfg, 'panel', agentAge) : undefined,
      ])
      reading = false
      if (disposed) return
      // Discard a read overtaken by a newer signal for the same source.
      if (readRuns && !freshRuns) {
        runsUnknown = runs.status === 'rejected'
        data.runs = runs.status === 'fulfilled' && runs.value ? runs.value : { sessions: [], activity: undefined }
      }
      if (readAgents && !freshAgents) {
        agentsUnknown = agents.status === 'rejected'
        data.agents = agents.status === 'fulfilled' && agents.value ? agents.value.agents : []
      }
      data.uncertain = runsUnknown || agentsUnknown || freshRuns || freshAgents
      const active = publish()
      // An event for one source must never push back the other source's poll.
      if (full) {
        timer = setTimeout(() => { pollDue = true; void tick() }, data.uncertain ? 12000 : active ? 4000 : 10000)
      }
      if (queued) { queued = false; void tick() }
    }
    // The bus may include replayed events or metadata for another session.
    // Treat only the kind as a hint. Counts always come from scoped reads.
    const refresh = lavTrailingThrottle(() => { void tick() }, 1000)
    const online = () => { freshRuns = freshAgents = true; refresh.kald() }
    const off = subscribeWorkEvents(cfg, ({ kind }) => {
      if (runChange.test(kind)) freshRuns = true
      else if (agentChange.has(kind)) freshAgents = true
      else return
      refresh.kald()
    }, online, { background: true })
    window.addEventListener('online', online)
    void tick()
    return () => {
      disposed = true
      off()
      refresh.annuller()
      clearTimeout(timer)
      window.removeEventListener('online', online)
      update.current = null
      void send(null).catch(() => {})
    }
  }, [apiBaseUrl, authToken])
  useEffect(() => { update.current?.(localId) }, [localId, apiBaseUrl, authToken])
  return null
}
