import { useEffect, useMemo, useState } from 'react'
import type { ApiConfig } from '../lib/api'
import { getKontekst, type KontekstResume } from '../lib/coworkApi'

// A scope is an in-memory identity. No credentials or measured paths go into
// a URL key, local storage, the session history, or another account's view.
export function useContextSummary(config: ApiConfig | undefined, sessionId: string | null | undefined,
  refreshKey?: string | number, open = true, account?: string) {
  const base = config?.apiBaseUrl
  const token = config?.authToken
  const scope = useMemo(() => ({ base, token, sessionId, account }), [base, token, sessionId, account])
  const [attempt, retry] = useState(0)
  const request = useMemo(() => ({ scope, refreshKey, open, attempt }), [scope, refreshKey, open, attempt])
  const [result, setResult] = useState<{ request: typeof request; data?: KontekstResume; failed: boolean }>()

  useEffect(() => {
    const { base, token, sessionId } = request.scope
    if (!request.open || !base || token === undefined || !sessionId?.trim()) return
    let cancelled = false
    async function read(config: ApiConfig, id: string) {
      try {
        const data = await getKontekst(config, id)
        if (cancelled) return
        if (data.session_id !== undefined && data.session_id !== id) {
          setResult({ request, failed: true })
          return
        }
        setResult({ request, data, failed: false })
      } catch (error) {
        if (cancelled) return
        const cause = error as { statusCode?: number; retryable?: boolean } | null
        const status = cause?.statusCode
        const transient = cause?.retryable !== false && (!status || status >= 500 || status === 408 || status === 429)
        setResult(prev => ({ request, failed: true,
          data: transient && prev?.request.scope === request.scope ? prev.data : undefined }))
      }
    }
    void read({ apiBaseUrl: base, authToken: token }, sessionId)
    return () => { cancelled = true }
  }, [request])

  const current = result?.request.scope === scope ? result : undefined
  const unavailable = !sessionId?.trim() ? 'Vælg en samtale for at se konteksten.'
    : !base || token === undefined ? 'Ingen forbindelse til konteksten.' : ''
  return {
    data: current?.data, unavailable,
    loading: !unavailable && open && current?.request !== request,
    stale: !!current?.failed || current?.request.refreshKey !== refreshKey,
    failed: !!current?.failed, retry: () => retry(n => n + 1),
  }
}

export type ContextSummary = ReturnType<typeof useContextSummary>
