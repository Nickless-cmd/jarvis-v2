import { useEffect, useMemo, useRef, useState } from 'react'
import type { ApiConfig } from '../../lib/api'
import { listRoutines, routineAction, type Routine } from '../../lib/routinesApi'

function sessionFor(routine: Routine) {
  const home = routine.home?.session_id?.trim()
  if (home) return home
  for (const field of [routine.trigger_config, routine.delivery_policy, routine.inbox_policy]) {
    const id = field?.session_id
    if (typeof id === 'string' && id.trim()) return id.trim()
  }
  return `routine-${routine.routine_id}`
}

function visible(r: Routine, sessionId?: string | null) {
  if (r.status !== 'active' && r.status !== 'paused') return false
  return !sessionId || sessionFor(r) === sessionId || r.trigger_kind === 'schedule' || r.trigger_kind === 'interval'
}

type Scope = { config: ApiConfig; sessionId?: string | null }
type Snapshot = { scope: Scope; rows: Routine[]; pending?: string; error?: string }

// One request sequence per authenticated view. A poll started before a click
// cannot overwrite its receipt. A failed POST is reconciled with a GET only.
export function useEnvironmentRoutines(config?: ApiConfig | null, sessionId?: string | null) {
  const apiBaseUrl = config?.apiBaseUrl
  const authToken = config?.authToken
  const scope = useMemo(() => apiBaseUrl
    ? { config: { apiBaseUrl, authToken: authToken ?? null }, sessionId }
    : undefined, [apiBaseUrl, authToken, sessionId])
  const [snapshot, setSnapshot] = useState<Snapshot>()
  const controller = useRef<{ refresh: () => void; change: (item: Routine) => void } | null>(null)
  useEffect(() => {
    if (!scope) return
    let closed = false
    let sequence = 0
    let busy = false
    let rows: Routine[] = []
    const refresh = async (notice?: string) => {
      if (closed || busy) return
      const request = ++sequence
      try {
        const items = await listRoutines(scope.config)
        if (closed || request !== sequence) return
        rows = items.filter(item => visible(item, scope.sessionId))
        setSnapshot({ scope, rows, error: notice })
      } catch (reason) {
        if (closed || request !== sequence) return
        if (reason && typeof reason === 'object' && 'category' in reason && reason.category === 'auth') {
          rows = []
          setSnapshot({ scope, rows })
          return
        }
        setSnapshot({ scope, rows, error: notice || (rows.length
          ? 'Viser senest kendte status. Rutiner kunne ikke opdateres.'
          : 'Rutiner kunne ikke hentes.') })
      }
    }
    const change = async (item: Routine) => {
      if (closed || busy || !rows.includes(item)) return
      busy = true
      sequence++
      setSnapshot({ scope, rows, pending: item.routine_id })
      const pause = item.status === 'active'
      try {
        const saved = await routineAction(scope.config, item.routine_id, pause ? 'pause' : 'resume')
        if (closed) return
        if (saved.routine_id !== item.routine_id || saved.status !== (pause ? 'paused' : 'active')) {
          throw new Error('Unexpected routine receipt')
        }
        rows = rows.map(r => r === item ? saved : r).filter(r => visible(r, scope.sessionId))
        setSnapshot({ scope, rows })
      } catch {
        if (closed) return
        busy = false
        void refresh('Kunne ikke bekræfte ændringen. Kontrollér status før du prøver igen.')
      } finally {
        busy = false
      }
    }
    controller.current = { refresh: () => void refresh(), change }
    void refresh()
    const timer = window.setInterval(() => { if (!document.hidden) void refresh() }, 8000)
    return () => {
      closed = true
      controller.current = null
      window.clearInterval(timer)
    }
  }, [scope])
  if (!snapshot || snapshot.scope !== scope || (!snapshot.rows.length && !snapshot.error)) return null
  return {
    ...snapshot,
    change: (item: Routine) => controller.current?.change(item),
    refresh: () => controller.current?.refresh(),
  }
}
