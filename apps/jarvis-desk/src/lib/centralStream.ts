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
type Subscriber = { onItem: ItemCb; onError?: ErrCb; onOpen?: ErrCb }
const subscribers = new Set<Subscriber>()

function notify(call: (sub: Subscriber) => void) {
  // Et kald kan selv afmelde en lytter eller skifte forbindelse.
  for (const sub of [...subscribers]) {
    if (!subscribers.has(sub)) continue
    try { call(sub) } catch { /* en lytter må ikke vælte de andre */ }
  }
}

function open() {
  if (conn || reconnectTimer || !cfg) return
  const current = ++generation
  conn = streamCentral(
    cfg,
    (it) => { if (current === generation) notify(sub => sub.onItem(it)) },
    () => {
      if (current !== generation) return
      generation += 1
      conn = null
      connected = false
      // Én blid genforbindelse. close() annullerer den ved skift eller sidste afmelding.
      reconnectTimer = setTimeout(() => { reconnectTimer = null; open() }, 3000)
      notify(sub => sub.onError?.())
    },
    () => {
      if (current !== generation) return
      connected = true
      notify(sub => sub.onOpen?.())
    },
  )
}

function close() {
  generation += 1
  connected = false
  if (reconnectTimer) { clearTimeout(reconnectTimer); reconnectTimer = null }
  cfg = null
  conn?.abort()
  conn = null
}

/** Abonnér på den delte Central-stream. Returnér en unsubscribe der lukker forbindelsen
 *  når den SIDSTE abonnent forsvinder. */
export function subscribeCentralStream(config: ApiConfig, onItem: ItemCb, onError?: ErrCb, onOpen?: ErrCb): () => void {
  // Ét aktivt login. Luk den gamle strøm, før et nyt login eller en ny
  // server overtager. Gamle afmeldinger må kun ramme deres egen tilmelding.
  const replaced = cfg && (cfg.apiBaseUrl !== config.apiBaseUrl || cfg.authToken !== config.authToken)
    ? [...subscribers] : []
  if (replaced.length) {
    subscribers.clear()
    close()
  }
  cfg ??= { ...config }
  const sub = { onItem, onError, onOpen }
  subscribers.add(sub)
  if (connected) { try { onOpen?.() } catch { /* isolate subscribers */ } }
  open()
  for (const previous of replaced) {
    try { previous.onError?.() } catch { /* en gammel lytter må ikke blokere den nye */ }
  }
  return () => {
    if (subscribers.delete(sub) && subscribers.size === 0) close()
  }
}
