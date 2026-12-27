import type { ApiConfig } from './api'
import { openEventSocket } from './api'
import { lavTrailingThrottle } from './trailingThrottle'

export interface WorkEvent { id?: number; kind: string; family?: string; created_at?: string; payload?: Record<string, unknown> }
type Subscriber = { event: (event: WorkEvent) => void; reconnect?: () => void; background: boolean }
type Connection = { config: ApiConfig; subscribers: Set<Subscriber>; ws: WebSocket | null; retry: ReturnType<typeof setTimeout> | null; attempt: number; opened: boolean; blocked: boolean; visible: () => void }
const connections = new Map<string, Connection>()
const keyFor = (config: ApiConfig) => JSON.stringify([config.apiBaseUrl, config.authToken ?? null])
const listening = (sub: Subscriber) => sub.background || document.visibilityState !== 'hidden'
const needed = (c: Connection) => Array.from(c.subscribers).some(listening)

function stop(c: Connection) {
  if (c.retry) clearTimeout(c.retry)
  c.retry = null
  const ws = c.ws; c.ws = null
  if (ws) { ws.onopen = null; ws.onclose = null; ws.onerror = null; ws.onmessage = null; try { ws.close() } catch { /* already closed */ } }
}
function start(c: Connection) {
  if (c.ws || c.retry || c.blocked || !needed(c)) return
  try {
    const ws = openEventSocket(c.config); c.ws = ws
    ws.onopen = () => {
      if (c.ws !== ws) return
      const reconnect = c.opened; c.opened = true; c.attempt = 0
      if (reconnect) for (const sub of c.subscribers) if (listening(sub)) { try { sub.reconnect?.() } catch { /* isolate subscribers */ } }
    }
    ws.onmessage = (message) => {
      if (c.ws !== ws || typeof message.data !== 'string') return
      try {
        const event: unknown = JSON.parse(message.data)
        if (!event || typeof event !== 'object' || typeof (event as WorkEvent).kind !== 'string') return
        for (const sub of c.subscribers) if (listening(sub)) { try { sub.event(event as WorkEvent) } catch { /* isolate subscribers */ } }
      } catch { /* malformed or keepalive */ }
    }
    ws.onerror = () => { try { ws.close() } catch { /* onclose drives retry */ } }
    ws.onclose = (event) => { if (c.ws === ws) { c.ws = null; if (event.code === 1008) c.blocked = true; else schedule(c) } }
  } catch { schedule(c) }
}
function schedule(c: Connection) {
  if (c.retry || !needed(c)) return
  const delay = Math.min(30_000, 1000 * 2 ** Math.min(c.attempt++, 5))
  c.retry = setTimeout(() => { c.retry = null; start(c) }, delay)
}
/** Only explicit background listeners (Desk notifications and tray) stay live when hidden. */
export function subscribeWorkEvents(config: ApiConfig, event: Subscriber['event'], reconnect?: () => void,
  { background = false }: { background?: boolean } = {}): () => void {
  const key = keyFor(config)
  let c = connections.get(key)
  if (!c) {
    c = { config, subscribers: new Set(), ws: null, retry: null, attempt: 0, opened: false, blocked: false, visible: () => {} }
    const channel = c
    c.visible = () => {
      if (!needed(channel)) { stop(channel); return }
      // Foreground subscribers missed events even when the shared socket stayed open.
      if (document.visibilityState !== 'hidden' && channel.ws?.readyState === 1) {
        for (const sub of channel.subscribers) if (!sub.background) {
          try { sub.reconnect?.() } catch { /* isolate subscribers */ }
        }
      }
      start(channel)
    }
    document.addEventListener('visibilitychange', c.visible)
    connections.set(key, c)
  }
  const channel = c
  const sub = { event, reconnect, background }; channel.subscribers.add(sub); start(channel)
  return () => {
    channel.subscribers.delete(sub)
    if (!needed(channel)) stop(channel)
    if (!channel.subscribers.size) { document.removeEventListener('visibilitychange', channel.visible); connections.delete(key) }
  }
}

/** Genhent kun på de relevante familier, højst én gang pr. interval. */
export function subscribeWorkRefresh(config: ApiConfig, refresh: () => void, families: readonly string[], intervalMs = 3000): () => void {
  const throttled = lavTrailingThrottle(refresh, intervalMs)
  const off = subscribeWorkEvents(config, (event) => {
    const family = event.family || event.kind.split('.', 1)[0] || ''
    if (families.includes('*') || families.includes(family)) throttled.kald()
  }, () => throttled.kald())
  return () => { off(); throttled.annuller() }
}
