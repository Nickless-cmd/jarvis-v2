import { useEffect, useLayoutEffect, useRef } from 'react'
import { followRun, type ApiConfig, type FollowEndReason, type FollowRunControl } from '../lib/api'
import type { StreamEvent } from '../lib/sseProtocol'
import type { useSteerTarget } from './useSteerTarget'

const MAX_RESTARTS = 5

/** One passive subscription per session and run, including across transport failures. */
export function usePassiveFollow(
  settings: ApiConfig | null | undefined, sessionId: string | null | undefined,
  active: boolean, runId: string | null,
  beginFollow: ReturnType<typeof useSteerTarget>['beginFollow'],
  onEvent: (ev: StreamEvent) => void, onEnd: (reason: FollowEndReason, exhausted: boolean) => void,
) {
  const apiBaseUrl = settings?.apiBaseUrl
  const authToken = settings?.authToken ?? null
  // A render can change the view callbacks without changing the subscription.
  const view = useRef({ onEvent, onEnd })
  useLayoutEffect(() => { view.current = { onEvent, onEnd } }, [onEvent, onEnd])

  useEffect(() => {
    if (!active || !sessionId || !apiBaseUrl) return
    const cfg = { apiBaseUrl, authToken }
    let timer: ReturnType<typeof setTimeout> | undefined
    let current: FollowRunControl | undefined
    let retries = 0
    let delivered = 0
    let questionAt: number | undefined
    let disposed = false

    if (runId) view.current.onEvent({ type: 'system_event', kind: 'follow_start', payload: { run_id: runId } })
    const connect = () => {
      // Re-read the question itself so only the new subscription can bind it.
      // Other already delivered frames must not reach the reducer or tool list twice.
      const fromIndex = questionAt ?? delivered
      const observe = beginFollow(fromIndex > 0)
      let closed = false
      let stopped = false
      let rejected = false
      current = followRun(cfg, sessionId, ev => {
        if (closed || disposed) return
        const id = current?.getRunId?.()
        if (!observe(ev, id)) {
          rejected = !!runId
          return
        }
        // A session-only feed may later supply its first matching start.
        // Leave validation to the observer even after rejecting a foreign frame.
        if (ev.type === 'message_start') rejected = false
        if (ev.type === 'message_stop') stopped = true
        const offset = current?.getOffset?.()
        if (runId && id === runId && offset != null && Number.isSafeInteger(offset) && offset > 0) {
          if (offset <= delivered && !stopped) return
          if (ev.type === 'content_block_start' && ev.content_block.type === 'tool_use'
              && ev.content_block.name === 'pause_and_ask') questionAt = offset - 1
          // Only new content buys more retries. Keepalives, gaps and replay do not.
          if (ev.type !== 'ping' && ev.type !== 'message_start'
              && !(ev.type === 'system_event' && ev.kind === 'relay_gap')) retries = 0
          delivered = offset
        }
        view.current.onEvent(ev)
      }, reason => {
        if (closed || disposed) return
        closed = true
        current = undefined
        const retry = reason === 'error' && !rejected && !stopped
        observe(null, undefined, retry)
        const exhausted = retry && retries >= MAX_RESTARTS
        view.current.onEnd(rejected ? 'reconcile' : reason, exhausted)
        if (retry && !exhausted) {
          retries++
          timer = setTimeout(connect, 1000)
        }
      }, runId, ...(fromIndex ? [{ fromIndex }] as const : []))
    }
    connect()
    return () => {
      disposed = true
      clearTimeout(timer)
      current?.abort()
    }
  }, [active, sessionId, runId, apiBaseUrl, authToken, beginFollow])
}
