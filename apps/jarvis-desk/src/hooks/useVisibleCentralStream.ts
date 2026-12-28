import { useEffect, useRef } from 'react'
import type { ApiConfig, CentralFeedItem } from '../lib/api'
import { subscribeCentralStream } from '../lib/centralStream'
import { lavTrailingThrottle } from '../lib/trailingThrottle'

/** Del Centralens strøm og fjern dette abonnement når vinduet skjules. */
export function useVisibleCentralStream(
  config: ApiConfig | undefined,
  onItem: (event: CentralFeedItem) => void,
  onError?: () => void,
  onSignal?: (event: CentralFeedItem) => void,
  onOpen?: () => void,
) {
  const callbacks = useRef({ onItem, onError, onSignal, onOpen })
  callbacks.current = { onItem, onError, onSignal, onOpen }
  useEffect(() => {
    if (!config) return
    let off: (() => void) | null = null
    let active = true
    let latest: CentralFeedItem | null = null
    const display = lavTrailingThrottle(() => { if (active && latest) callbacks.current.onItem(latest) }, 1000)
    const close = () => { const previous = off; off = null; display.annuller(); previous?.() }
    const update = () => {
      if (document.visibilityState === 'hidden') { close(); callbacks.current.onError?.(); return }
      if (off) return
      off = subscribeCentralStream(config, (item) => {
        if (!active || document.visibilityState === 'hidden') return
        callbacks.current.onSignal?.(item)
        latest = item; display.kald()
      }, () => {
        if (!active) return
        display.annuller()
        latest = null
        callbacks.current.onError?.()
      }, () => { if (active) callbacks.current.onOpen?.() })
    }
    document.addEventListener('visibilitychange', update); update()
    return () => { active = false; document.removeEventListener('visibilitychange', update); close() }
  }, [config?.apiBaseUrl, config?.authToken])
}
