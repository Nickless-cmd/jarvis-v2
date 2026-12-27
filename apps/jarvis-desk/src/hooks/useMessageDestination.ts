import { useEffect, useRef, type RefObject } from 'react'
import type { Destination } from './useDeskHistory'
import type { ScrollIntent } from '../lib/useChatScroll'

export function useMessageDestination(entry: Destination | undefined, session: string | null,
  loading: boolean, container: RefObject<HTMLElement | null>, reveal: (id: string) => boolean,
  intent: (action: ScrollIntent) => void, rows: readonly {id: string}[]) {
  const handled = useRef<Destination | undefined>(undefined)
  useEffect(() => {
    if (!entry?.message || entry.session !== session) {
      handled.current = undefined
      return
    }
    if (loading || handled.current === entry) return
    const id = entry.message
    if (reveal(id)) return // React will commit the expanded history window first.
    if (!rows.some(row => row.id === id)) return
    const frame = requestAnimationFrame(() => {
      const row = container.current?.querySelector<HTMLElement>('[data-rail-id="' + CSS.escape(id) + '"]')
      if (!row) return
      handled.current = entry
      intent('soegeresultat')
      row.tabIndex = -1
      row.focus({ preventScroll: true })
      row.scrollIntoView({ block: 'center', behavior: 'instant' })
    })
    return () => cancelAnimationFrame(frame)
  }, [entry, session, loading, container, reveal, intent, rows])
}
