import { apiFetch, type ApiConfig } from './api'

type Resolution =
  | { state: 'successor'; run_id: string }
  | { state: 'completed' | 'failed_terminal' | 'cancelled' | 'unconfirmed' | 'offline' }

// Bounded even when the previous producer stays in the journal indefinitely.
// The session's normal recovery notice is a consuming GET and must not be polled.
const delays = [1000, 2000, 4000, 8000, 15000, 15000, 15000]

export function waitForSegment(
  config: ApiConfig, sessionId: string, previous: string,
  closed: ReadonlySet<string>, resolve: (result: Resolution) => void,
) {
  const controller = new AbortController()
  const { signal } = controller
  let attempt = 0
  let timer: ReturnType<typeof setTimeout>
  const poll = async () => {
    if (signal.aborted) return
    let networkError = false
    let row: { state?: string; run_id?: unknown } | undefined
    try {
      row = await apiFetch<typeof row>(
        config, `/chat/sessions/${encodeURIComponent(sessionId)}/runs/${encodeURIComponent(previous)}/continuation`,
        { signal, retries: 0, timeoutMs: 4000, cache: 'no-store' },
      )
    } catch (error) {
      if (signal.aborted) return
      const err = error as { category?: string; statusCode?: number }
      if (err.statusCode === 401 || err.statusCode === 403) return resolve({ state: 'unconfirmed' })
      networkError = err.category === 'network'
    }
    if (signal.aborted) return
    if (row?.state === 'successor' && typeof row.run_id === 'string' &&
        row.run_id.trim() && !closed.has(row.run_id)) {
      return resolve({ state: 'successor', run_id: row.run_id })
    }
    if (row?.state === 'completed' || row?.state === 'cancelled' || row?.state === 'failed_terminal') {
      return resolve({ state: row.state })
    }
    const delay = delays[++attempt]
    if (delay === undefined) return resolve({ state: networkError ? 'offline' : 'unconfirmed' })
    timer = setTimeout(poll, delay)
  }
  timer = setTimeout(poll, delays[0])
  return { abort() { clearTimeout(timer); controller.abort() } }
}
