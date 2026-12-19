import type { ApiConfig, CentralFeedItem } from './api'
import { streamCentral } from './api'

/** ÉN delt /central/stream-forbindelse på tværs af hele appen (Bjørn 2026-06-23).
 *
 *  Før åbnede Central-feltet (code mode) OG Jarvis Mind (cowork) hver sin SSE-stream + poll.
 *  På single-worker-API'et sultede de hinanden (hver stream holder en thread-pool-tråd), så
 *  Jarvis Mind hang/timeout'ede. Denne singleton holder MAX ÉN forbindelse, fan-out'er hver
 *  nerve-fyring til alle abonnenter, og ref-tæller: åbner ved første subscriber, lukker ved den
 *  sidste. Resultatet: uanset hvor mange paneler der vil have pulsen, er der kun ét abonnement.
 */
type ItemCb = (item: CentralFeedItem) => void
type ErrCb = () => void

let conn: { abort: () => void } | null = null
let generation = 0
let connected = false
let cfg: ApiConfig | null = null
let reconnectTimer: ReturnType<typeof setTimeout> | null = null
const itemSubs = new Set<ItemCb>()
const errSubs = new Set<ErrCb>()
const openSubs = new Set<ErrCb>()

function open() {
  if (conn || !cfg) return
  const current = ++generation
  conn = streamCentral(
    cfg,
    (it) => { if (current !== generation) return; for (const f of itemSubs) { try { f(it) } catch { /* en lytter må ikke vælte de andre */ } } },
    () => {
      if (current !== generation) return
      // Drop: ÉN blid reconnect (3s) hvis der stadig er abonnenter — ikke 1.5s-storm pr. panel.
      conn = null
      connected = false
      for (const f of errSubs) { try { f() } catch { /* noop */ } }
      if (itemSubs.size > 0 && !reconnectTimer) {
        reconnectTimer = setTimeout(() => { reconnectTimer = null; open() }, 3000)
      }
    },
    () => {
      if (current !== generation) return
      connected = true
      for (const f of openSubs) { try { f() } catch { /* isolate subscribers */ } }
    },
  )
}

function close() {
  generation += 1
  connected = false
  if (reconnectTimer) { clearTimeout(reconnectTimer); reconnectTimer = null }
  conn?.abort()
  conn = null
}

/** Abonnér på den delte Central-stream. Returnér en unsubscribe der lukker forbindelsen
 *  når den SIDSTE abonnent forsvinder. */
export function subscribeCentralStream(config: ApiConfig, onItem: ItemCb, onError?: ErrCb, onOpen?: ErrCb): () => void {
  cfg = config
  itemSubs.add(onItem)
  if (onError) errSubs.add(onError)
  if (onOpen) openSubs.add(onOpen)
  if (connected) { try { onOpen?.() } catch { /* isolate subscribers */ } }
  open()
  return () => {
    itemSubs.delete(onItem)
    if (onError) errSubs.delete(onError)
    if (onOpen) openSubs.delete(onOpen)
    if (itemSubs.size === 0) close()
  }
}
