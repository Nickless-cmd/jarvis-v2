import { useCallback, useLayoutEffect, useRef, useState } from 'react'
import type { ApiConfig } from '../lib/api'
import { getTurnTimeline } from '../lib/turnTimeline'
import { startTiming, type TimingTicket } from '../lib/turnTiming'

/** One explicit opt-in, scoped to this mounted composer, account, mode and conversation. */
export function useTurnTiming(owner: boolean, config: ApiConfig | undefined, session: string | null, mode: string) {
  const available = !!(owner && session && config?.authToken && typeof globalThis.crypto?.randomUUID === 'function' &&
    (mode === 'chat' || mode === 'code'))
  const scope = useRef<AbortController | null>(null)
  const pending = useRef<TimingTicket | null>(null)
  const [state, setState] = useState<'idle' | 'checking' | 'armed' | 'unsupported'>('idle')
  useLayoutEffect(() => {
    const controller = new AbortController()
    scope.current = controller
    setState('idle')
    return () => {
      controller.abort()
      pending.current = null
    }
  }, [config?.authToken, config?.apiBaseUrl, session, mode, owner])
  useLayoutEffect(() => {
    if (state !== 'armed') return
    const id = setTimeout(() => setState('idle'), 300_000)
    return () => clearTimeout(id)
  }, [state])

  async function toggle() {
    if (!available || !config || state === 'checking') return
    if (state === 'armed') return setState('idle')
    const signal = scope.current?.signal
    setState('checking')
    const ready = await getTurnTimeline(config).then(data => data?.version === 1 && data.enabled === true)
      .catch(() => false)
    if (signal && !signal.aborted) setState(ready ? 'armed' : 'unsupported')
  }

  const begin = useCallback((at: number) => {
    const signal = scope.current?.signal
    if (!pending.current && state === 'armed' && available && config && session && signal &&
        (mode === 'chat' || mode === 'code')) {
      const now = performance.now()
      try {
        pending.current = startTiming(config, session, mode, at > 0 && at <= now ? at : now, signal)
      } catch { /* A missing browser primitive must not block Send. */ }
      setState('idle')
    }
  }, [state, available, config, session, mode])
  const take = useCallback(() => {
    const timing = pending.current
    pending.current = null
    return timing ? { timing } : {}
  }, [])
  const label = { idle: 'Mål næste svar', checking: 'Tjekker måling…', armed: 'Måler næste svar',
    unsupported: 'Måling utilgængelig · prøv igen' }[state]
  return { available, armed: state === 'armed', label, checking: state === 'checking', toggle, begin, take }
}
