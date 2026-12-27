import { useCallback, useMemo, useState } from 'react'
import type { StreamEvent } from '../lib/sseProtocol'

function validId(id: unknown): id is string {
  return typeof id === 'string' && !!id && id !== 'skipped' && id.trim() === id
}

// /active-runs can report just the session. Bind events to a single
// subscription. The real id sometimes arrives after an empty message_start.
export function useSteerTarget(session: string | null | undefined, bgActive: boolean,
  polled: string | null, localOrPolled: string | null, followed: string | null) {
  const scope = useMemo(() => ({ session, bgActive, polled }), [session, bgActive, polled])
  const [observed, set] = useState<{ scope: typeof scope; run: string | null }>()
  const beginFollow = useCallback(() => {
    let conflicting = false
    let sessionMatched = false
    let started: string | null = null
    return (ev: StreamEvent | null, header?: string | null) => {
      if (!ev || ev.type === 'message_stop') {
        set({ scope, run: null })
        return !conflicting
      }
      const start = ev.type === 'message_start'
      if (!start && (conflicting || ev.type !== 'system_event' || ev.kind !== 'run')) return !conflicting
      const data = start ? ev.message : ev.payload
      const id = start ? ev.message?.id : ev.payload?.run_id
      const sid = data?.session_id
      if (start) {
        sessionMatched = !!scope.session && sid === scope.session
        started = validId(id) ? id : null
      }
      const run = id === '' && start ? (header || scope.polled || null) : id
      conflicting = (sid != null && sid !== scope.session) ||
        (run !== null && !validId(run)) || !!(run && (
          (scope.polled && run !== scope.polled) || (header && run !== header) ||
          (started && run !== started)))
      const bound = sessionMatched || sid === scope.session || !!scope.polled || !!header
      set({ scope, run: !conflicting && bound && validId(run) ? run : null })
      return !conflicting
    }
  }, [scope])
  const run = observed?.scope === scope ? observed.run : polled
  const target = !bgActive ? localOrPolled
    : !session || !run || (followed && followed !== run) ? null : run
  return { steerRunId: validId(target) ? target : null, beginFollow }
}
