import { useCallback, useEffect, useRef, useState } from 'react'
import type { ApiConfig } from '../lib/api'
import { subscribeWorkRefresh } from '../lib/workEvents'
import {
  getCoworkQueue, getCoworkPlans, getCoworkTodos, getCoworkChannels, resolveQueueItem,
  getShareGuard, resolveShareGuard, getCoworkAgents,
  type QueueItem, type CoworkPlan, type CoworkTodo, type CoworkChannel, type ShareDecision,
  type ActiveAgent,
} from '../lib/coworkApi'
import { nyKilde, kildeSvar, kildeFejl, type Kilde } from '../lib/kilde'

const POLL_MS = 15_000

export interface CoworkKilder { queue: Kilde<true>; shareGuard: Kilde<true>; agents: Kilde<true> }
const tommeKilder = (): CoworkKilder => ({ queue: nyKilde(), shareGuard: nyKilde(), agents: nyKilde() })

/** Henter data ved åbning, relevante hændelser og periodisk som sikkerhedsnet.
 *  channels hentes kun for owner. */
export function useCoworkData(config: ApiConfig | undefined, isOwner: boolean, enabled = true) {
  const [queue, setQueue] = useState<QueueItem[]>([])
  const [plans, setPlans] = useState<CoworkPlan[]>([])
  const [todos, setTodos] = useState<CoworkTodo[]>([])
  const [channels, setChannels] = useState<CoworkChannel[]>([])
  const [shareGuard, setShareGuard] = useState<ShareDecision[]>([])
  const [agents, setAgents] = useState<ActiveAgent[]>([])
  // Alder og udfald pr. kilde: uden dem er en fejlet kø det samme som en tom.
  const [kilder, setKilder] = useState<CoworkKilder>(tommeKilder)
  const enabledRef = useRef(enabled)
  enabledRef.current = enabled
  const cfgRef = useRef(config)
  cfgRef.current = config

  // Undgå setState efter unmount (async fetch/WS der lander efter teardown).
  const aliveRef = useRef(true)
  useEffect(() => {
    aliveRef.current = true
    return () => { aliveRef.current = false }
  }, [])
  const generation = useRef(0)

  // Ét ad gangen (12/11-2026): pollen og WS-genhentningen må ikke køre oven i hinanden.
  const laeserRef = useRef<number | null>(null)
  const pendingRef = useRef<number | null>(null)
  const refresh = useCallback(async () => {
    const cfg = cfgRef.current
    const gen = generation.current
    if (!cfg) return
    if (laeserRef.current === gen) { pendingRef.current = gen; return }
    laeserRef.current = gen
    const ifAlive = <T,>(fn: (v: T) => void) => (v: T) => { if (aliveRef.current && generation.current === gen) fn(v) }
    const spor = <T,>(navn: keyof CoworkKilder, p: Promise<T>, saet: (v: T) => void) => p.then(
      ifAlive((v: T) => { saet(v); setKilder((k) => ({ ...k, [navn]: kildeSvar(true) })) }),
      ifAlive(() => { setKilder((k) => ({ ...k, [navn]: kildeFejl(k[navn]) })) }),
    )
    try { await Promise.allSettled([
      spor('queue', getCoworkQueue(cfg), setQueue),
      getCoworkPlans(cfg).then(ifAlive(setPlans)),
      getCoworkTodos(cfg).then(ifAlive(setTodos)),
      isOwner ? getCoworkChannels(cfg).then(ifAlive(setChannels)) : Promise.resolve(),
      isOwner ? spor('shareGuard', getShareGuard(cfg), setShareGuard) : Promise.resolve(),
      isOwner ? spor('agents', getCoworkAgents(cfg), setAgents) : Promise.resolve(),
    ]) } finally {
      if (laeserRef.current === gen) {
        laeserRef.current = null
        if (pendingRef.current === gen) {
          pendingRef.current = null
          if (enabledRef.current && aliveRef.current && generation.current === gen && document.visibilityState !== 'hidden') void refresh()
        }
      }
    }
  }, [isOwner])

  // Skift af server, token eller rolle: forrige identitets tal må ikke blive stående.
  useEffect(() => {
    generation.current += 1
    pendingRef.current = null
    setKilder(tommeKilder())
    setQueue([]); setShareGuard([]); setAgents([])
  }, [isOwner, config?.apiBaseUrl, config?.authToken])

  useEffect(() => {
    if (!enabled) return
    const visibleRefresh = () => { if (document.visibilityState !== 'hidden') void refresh() }
    visibleRefresh()
    const id = setInterval(visibleRefresh, POLL_MS)
    document.addEventListener('visibilitychange', visibleRefresh)
    return () => { clearInterval(id); document.removeEventListener('visibilitychange', visibleRefresh) }
  }, [enabled, refresh, config?.apiBaseUrl, config?.authToken])

  // Hændelser er hints; fallback dækker kilder uden publicerede ændringer.
  useEffect(() => {
    const cfg = cfgRef.current
    if (!cfg || !enabled) return
    return subscribeWorkRefresh(cfg, () => { if (document.visibilityState !== 'hidden') void refresh() },
      ['approval', 'approvals', 'runtime', 'agent', 'task', 'inbox', 'channel', 'cowork', 'nexus'], 10_000)
  }, [enabled, refresh, config?.apiBaseUrl, config?.authToken])

  const resolve = useCallback(async (id: string, decision: 'approve' | 'reject') => {
    const cfg = cfgRef.current
    if (!cfg) return
    setQueue((q) => q.filter((i) => i.id !== id))
    try { await resolveQueueItem(cfg, id, decision) } finally { void refresh() }
  }, [refresh])

  // Cross-user share-guard (§4.4): "okay at dele" (shared=true) / "hold privat" (false).
  const resolveShare = useCallback(async (id: string, shared: boolean) => {
    const cfg = cfgRef.current
    if (!cfg) return
    setShareGuard((s) => s.filter((d) => d.id !== id))
    try { await resolveShareGuard(cfg, id, shared) } finally { void refresh() }
  }, [refresh])

  return { queue, plans, todos, channels, shareGuard, agents, kilder, refresh, resolve, resolveShare }
}
