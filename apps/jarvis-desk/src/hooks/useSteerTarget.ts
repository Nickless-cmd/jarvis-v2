import { useCallback, useMemo, useState } from 'react'
import { cancelActiveRun, cancelRun, type ApiConfig } from '../lib/api'
import type { StreamEvent } from '../lib/sseProtocol'

function validId(id: unknown): id is string {
  return typeof id === 'string' && !!id && id !== 'skipped' && id.trim() === id
}

// /active-runs can report just the session. Bind events to a single
// subscription. The real id sometimes arrives after an empty message_start.
export function useSteerTarget(session: string | null | undefined, bgActive: boolean,
  polled: string | null, localOrPolled: string | null, followed: string | null) {
  const scope = useMemo(() => ({ session, bgActive, polled }), [session, bgActive, polled])
  const [observed, set] = useState<{
    scope: typeof scope
    run: string | null
    askId?: string
    // A disconnected run can still be stopped by its verified id. Never
    // fall back to cancelling an arbitrary successor after a closed stream.
    stopOnly?: string | null
  }>()
  const beginFollow = useCallback((resuming = false) => {
    // A passive reducer can retain old blocks through reconnects. Only a
    // question seen on this bound subscription may open the answer form.
    let boundRun = scope.polled
    let askId: string | undefined
    let conflicting = false
    let sessionMatched = false
    let started: string | null = null
    return (ev: StreamEvent | null, header?: string | null, disconnected = false) => {
      if (ev?.type === 'content_block_start' && boundRun && header && header !== boundRun) {
        conflicting = true
      }
      if (!ev || ev.type === 'message_stop' || (conflicting && ev.type === 'content_block_start')) {
        const stopOnly = disconnected && !conflicting ? boundRun : null
        boundRun = null
        askId = undefined
        set({ scope, run: null, stopOnly })
        return !conflicting
      }
      // A resumed stream can start mid-block with no new message_start.
      // Only a matching subscription can restore steering. Questions still
      // need their own tool block on this connection.
      if (resuming && !conflicting && validId(boundRun) && header === boundRun &&
          (ev.type === 'content_block_delta' || ev.type === 'content_block_start')) {
        resuming = false
        set({ scope, run: boundRun, askId })
      }
      if (!conflicting && validId(boundRun) && ev.type === 'content_block_start') {
        const block = ev.content_block
        if (block.type === 'tool_use' && block.name === 'pause_and_ask') {
          askId = block.id
          set({ scope, run: boundRun, askId })
        }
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
      const next = !conflicting && bound && validId(run) ? run : null
      if (next !== boundRun) askId = undefined
      boundRun = next
      set({ scope, run: boundRun, askId, stopOnly: conflicting ? null : undefined })
      return !conflicting
    }
  }, [scope])
  const run = observed?.scope === scope ? observed.run : polled
  const target = !bgActive ? localOrPolled
    : !session || !run || (followed && followed !== run) ? null : run
  const steerRunId = validId(target) ? target : null
  const followAskId = bgActive && steerRunId && steerRunId === followed && observed?.scope === scope
    ? observed.askId : undefined
  const last = observed?.scope === scope ? observed : undefined
  const stopId = last?.stopOnly === undefined ? steerRunId : last.stopOnly
  const canUseSession = !polled && !followed && !last?.run && last?.stopOnly === undefined
  const stopFollow = !bgActive || !session ? undefined
    : validId(stopId) && (!followed || followed === stopId)
      ? (config: ApiConfig) => cancelRun(config, stopId)
      : canUseSession ? (config: ApiConfig) => cancelActiveRun(config, session) : undefined
  return { steerRunId, followAskId, beginFollow, stopFollow }
}
