import { useEffect, useRef, useState } from 'react'
import { hentKodeAdgang } from '../lib/apiClient'
import type { ApiConfig } from '../lib/types'
import type { useSessions } from '../state/SessionContext'

type Sessions = ReturnType<typeof useSessions>

// GET /chat/sessions?kind=code is scoped to the user's Desk shares. The detail
// request revalidates the open transcript with an ETag, even for short Desk runs
// that start and finish between two active-run polls.
export function useRemoteCode(
  config: ApiConfig | null, enabled: boolean, foreground: boolean,
  sessions: Sessions, changing: boolean,
) {
  const [remoteOnly, setRemoteOnly] = useState(true)
  const [failed, setFailed] = useState(false)
  const [nonce, setNonce] = useState(0)
  const latest = useRef(sessions)
  latest.current = sessions
  const wasBackground = useRef(false)
  useEffect(() => {
    if (!enabled || !config) {
      setRemoteOnly(true)
      setFailed(false)
      return
    }
    if (!foreground) { wasBackground.current = true; return }
    if (changing) return
    let cancelled = false
    let running = false
    const checkAccess = () => {
      void hentKodeAdgang(config).then((r) => {
        if (!cancelled && r) setRemoteOnly(r.kraevAktivt && !r.kodeTilladt)
      })
    }
    const sync = async () => {
      const current = latest.current
      if (running || current.loading) return
      running = true
      try {
        const rows = await current.refresh(config, 'code', true)
        const now = latest.current
        if (cancelled || now.loading || now.activeId !== current.activeId) return
        if (now.activeId) {
          await now.select(config, now.activeId, true)
        } else if (rows[0] && !now.sessionLoadError) {
          // A new share may arrive while the user is waiting in Code.
          // After a revocation never silently send the draft to another share.
          await now.select(config, rows[0].id)
        }
        if (!cancelled) setFailed(false)
      } catch (e) {
        const status = (e as {statusCode?: number})?.statusCode
        if (!cancelled) setFailed(status !== 403 && status !== 404)
      } finally {
        running = false
      }
    }
    checkAccess()
    if (nonce || wasBackground.current) void sync()
    wasBackground.current = false
    const timer = setInterval(() => void sync(), 8000)
    const access = setInterval(checkAccess, 60000)
    return () => { cancelled = true; clearInterval(timer); clearInterval(access) }
  }, [config, enabled, foreground, changing, nonce])
  return { remoteOnly: enabled && remoteOnly, failed, refresh: () => setNonce(n => n + 1) }
}
