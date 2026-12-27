import { useEffect, useMemo, useRef, useState } from 'react'
import { getActiveRunSessions, type ApiConfig } from '../lib/api'
import { erLevendeTransport } from '../lib/svarPacing'

const POLL_MS = 1500
const HOLD_MS = 6000

/** A passive follow stream may lose message_stop. Its reducer holds the text,
 *  not the authority to keep the composer busy or to select a stop target. */
export function useBackgroundRun(
  settings: ApiConfig | null, sessionId: string | null,
  stream: { status: string; activeRunId: string | null },
  refresh: () => Promise<void>, mayPoll: (fullSpeed: boolean) => boolean,
) {
  const local = erLevendeTransport(stream.status)
  const { activeRunId } = stream
  const base = settings?.apiBaseUrl
  const token = settings?.authToken
  // A new scope immediately hides the old session's result, even before the
  // effect cleans up. An own send also retires the previous passive follow.
  const scope = useMemo(() => ({ sessionId, base, token, activeRunId, local }),
    [sessionId, base, token, activeRunId, local])
  const [observed, setObserved] = useState<{ scope: typeof scope; id: string | null } | null>(null)
  const refreshRef = useRef(refresh)
  useEffect(() => { refreshRef.current = refresh }, [refresh])

  useEffect(() => {
    if (!scope.sessionId || !scope.base || scope.token === undefined) return
    const config = { apiBaseUrl: scope.base, authToken: scope.token }
    let disposed = false
    let issued = 0
    let settled = 0
    let holdUntil = 0
    const tick = async () => {
      if (!mayPoll(scope.local || Date.now() < holdUntil)) return
      const request = ++issued
      try {
        const runs = await getActiveRunSessions(config)
        if (disposed || request < settled) return
        settled = request
        // Never stop or take over a local send on the strength of a poll.
        // This includes reconnecting/hung while the server is still working.
        if (scope.local) return
        const current = runs.find(r => r.session_id === scope.sessionId)
        if (current && (!current.run_id || current.run_id !== scope.activeRunId)) {
          holdUntil = Date.now() + HOLD_MS
          const id = current.run_id || null
          setObserved(prev => prev?.scope === scope && prev.id === id ? prev : { scope, id })
        } else if (Date.now() >= holdUntil) {
          // A short gap must preserve the subscription AND its precise id.
          // Only a successful poll after the hold releases it, never a timer.
          setObserved(null)
        }
        // Keep picking up late persisted answers, including runs between polls.
        // Session selection already loads history before the first idle tick.
        if (request > 1 || current) await refreshRef.current()
      } catch {
        // A failed read is not an empty session. Fence older in-flight reads.
        settled = Math.max(request, settled)
      }
    }
    void tick()
    const timer = setInterval(tick, POLL_MS)
    return () => { disposed = true; clearInterval(timer) }
  }, [scope, mayPoll])

  const bgActive = observed?.scope === scope
  const bgRunId = bgActive ? observed.id : null
  return { bgActive, bgRunId, busy: local || bgActive, steerRunId: local ? activeRunId : bgRunId }
}
