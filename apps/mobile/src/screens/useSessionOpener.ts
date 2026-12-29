import { useCallback, useRef } from 'react'
import { Alert } from 'react-native'
import type { ApiConfig } from '../lib/types'
import type { useSessions } from '../state/SessionContext'
import { markSeen } from '../lib/lastSeen'

type Options = {
  config: ApiConfig | null
  sessions: ReturnType<typeof useSessions>
  changing: boolean
  hasAttachments: boolean
  code: boolean
  onSkiftFlade?: (code: boolean) => void
  begin: () => void
  setPanelOpen: (open: boolean) => void
  setLastSeen: (update: (prev: Record<string, number>) => Record<string, number>) => void
}

// Drawer, shared-session selector, notification taps and deep links must all
// respect the same draft boundary. The server decides the destination mode.
export function useSessionOpener({
  config, sessions, changing, hasAttachments, code, onSkiftFlade,
  begin, setPanelOpen, setLastSeen,
}: Options) {
  const routed = useRef(false)
  const handleSelectSession = useCallback(async (id: string) => {
    if (!config || changing) {
      Alert.alert('Vent til forbindelsen og samtalen er klar')
      return false
    }
    if (hasAttachments && id !== sessions.activeId) {
      Alert.alert('Send eller fjern vedhæftningerne først')
      return false
    }
    routed.current = true
    try {
      const session = await sessions.select(config, id)
      if (session.kind && (session.kind === 'code') !== code) onSkiftFlade?.(session.kind === 'code')
      begin()
      setPanelOpen(false)
      const count = session.message_count ?? sessions.sessions?.find(s => s.id === id)?.message_count ?? 0
      setLastSeen(prev => ({ ...prev, [id]: count }))
      void markSeen(id, count)
      return true
    } catch (error) {
      if (error instanceof Error && error.message === 'Session selection superseded') return false
      const status = (error as {statusCode?: number})?.statusCode
      Alert.alert('Kunne ikke åbne samtalen', status === 403 || status === 404
        ? 'Samtalen er ikke tilgængelig. For Code skal Remote Control være slået til i Desk.'
        : 'Kontrollér forbindelsen, og prøv igen.')
      return false
    }
  }, [config, sessions, changing, hasAttachments, code, onSkiftFlade, begin, setPanelOpen, setLastSeen])
  return { routed, handleSelectSession }
}
