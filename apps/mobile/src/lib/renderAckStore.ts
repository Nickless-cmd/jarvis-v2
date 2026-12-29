import { RenderAckCoordinator } from './renderAck'
import type { ApiConfig } from './types'

/**
 * Den aktuelle turs render-ack-koordinator. Mobilen har ét live run ad gangen, så en modulvariabel er nok; komponenter læser den med `useSyncExternalStore`.
 * En ny tur lukker den forrige (som desks `ackRef.current?.close()`).
 */
let current: RenderAckCoordinator | null = null
let seq = 0
const listeners = new Set<() => void>()
const emit = () => { for (const l of listeners) l() }

export function subscribeRenderAck(l: () => void): () => void { listeners.add(l); return () => { listeners.delete(l) } }
export function getRenderAck(): RenderAckCoordinator | null { return current }

export function beginRenderAckTurn(config: ApiConfig, sessionId: string): RenderAckCoordinator | null {
  current?.close()
  current = null
  if (config.authToken && sessionId) {
    seq += 1
    const turn = `m${Date.now().toString(36)}-${seq}`
    current = new RenderAckCoordinator(config.apiBaseUrl, config.authToken, sessionId, fetch, () => performance.now(), turn)
  }
  emit()
  return current
}

export function endRenderAckTurn(c: RenderAckCoordinator | null): void { if (c && c === current) c.finish() }
