import { getRoutineUpdates } from './apiClient'
import { markRoutineCapability, routineCapabilityObserved } from './routineCapability'
import type { ApiConfig, ChatMessage } from './types'

/** Poll a server-authorized routine session; stale requests cannot update UI. */
export function startRoutineUpdatePoll(
  config: ApiConfig,
  sessionId: string,
  onMessages: (messages: ChatMessage[]) => void,
  onDenied: () => void,
): () => void {
  let stopped = false
  let inFlight = false
  let wasAuthorized = false
  let timer: ReturnType<typeof setInterval> | undefined
  const stop = () => { stopped = true; if (timer) clearInterval(timer) }
  const poll = async () => {
    if (stopped || inFlight) return
    inFlight = true
    try {
      const result = await getRoutineUpdates(config, sessionId)
      if (result.mode === 'legacy') {
        const observed = await routineCapabilityObserved(config.apiBaseUrl)
        if (!stopped && (observed || wasAuthorized)) { stop(); onDenied() }
        else if (!stopped) onMessages(result.messages)
      } else if (result.mode === 'scoped' && Array.isArray(result.messages)) {
        await markRoutineCapability(config.apiBaseUrl)
        if (stopped) return
        wasAuthorized = true
        onMessages(result.messages)
      } else throw new Error('Ugyldigt rutinesvar')
    } catch (error) {
      const status = (error as { statusCode?: number }).statusCode
      if (!stopped && (status === 401 || status === 403)) { stop(); onDenied() }
      else if (!stopped && status === 404) {
        stop()
        onDenied() // generic 404 cannot prove an old server or disabled pilot
      }
      else if (!stopped && !status) { stop(); onDenied() }
    } finally { inFlight = false }
  }
  timer = setInterval(() => { void poll() }, 5000)
  void poll()
  return stop
}
