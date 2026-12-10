import { useCallback, useEffect, useRef, useState } from 'react'
import { AppState } from 'react-native'
import { getAssistantReactions, getMessageReactionPreference, getReactionState, sendMessageReaction, type ReactionMap } from './apiClient'
import type { ApiConfig } from './types'

/**
 * Reaktioner i begge retninger for én samtale — samme kontrakt som desk.
 *
 * Egne reaktioner skrives med `expected_revision`, så en forældet telefon ikke
 * overskriver et nyere valg fra en anden klient. Jarvis' reaktioner er kun
 * læsning og genhentes når turen slutter og appen kommer frem igen.
 */
export function useBeskedReaktioner(config: ApiConfig | null | undefined, sessionId: string | null | undefined, working: boolean) {
  const [enabled, setEnabled] = useState(false)
  const [reactions, setReactions] = useState<ReactionMap>({})
  const [assistantReactions, setAssistantReactions] = useState<ReactionMap>({})
  const ref = useRef<ReactionMap>({})
  const revisions = useRef<Record<string, number>>({})
  const loaded = useRef(false)
  const pending = useRef(new Set<string>())
  const epoch = useRef(0)
  const writes = useRef(0)
  const refresh = useRef<() => void>(() => {})
  const replace = useCallback((next: ReactionMap) => { ref.current = next; setReactions(next) }, [])

  useEffect(() => {
    const generation = ++epoch.current
    loaded.current = false; revisions.current = {}; pending.current.clear()
    replace({}); setEnabled(false)
    if (!config || !sessionId) return
    let ticket = 0
    const read = () => {
      const mine = ++ticket
      const writesAtRead = writes.current
      const busyAtRead = pending.current.size > 0
      void getReactionState(config, sessionId).then((server) => {
        // Et svar der krydser en skrivning er forældet; skrivningen genhenter selv.
        if (epoch.current !== generation || mine !== ticket || busyAtRead || writesAtRead !== writes.current) return
        revisions.current = server.revisions; loaded.current = true; replace(server.reactions)
      }).catch(() => undefined)
    }
    refresh.current = read
    read()
    void getMessageReactionPreference(config).then((value) => {
      if (epoch.current === generation) setEnabled(value)
    }).catch(() => undefined)
    const subscription = AppState.addEventListener('change', (state) => { if (state === 'active') read() })
    return () => { epoch.current++; refresh.current = () => {}; subscription?.remove() }
  }, [config?.apiBaseUrl, config?.authToken, sessionId, replace])

  useEffect(() => { setAssistantReactions({}) }, [config?.apiBaseUrl, config?.authToken, sessionId])
  useEffect(() => {
    if (!config || !sessionId) return
    let active = true
    let ticket = 0
    const read = () => {
      const mine = ++ticket
      void getAssistantReactions(config, sessionId).then((value) => {
        if (active && mine === ticket) setAssistantReactions(value)
      }).catch(() => undefined)
    }
    read()
    const subscription = AppState.addEventListener('change', (state) => { if (state === 'active') read() })
    return () => { active = false; subscription?.remove() }
  }, [config?.apiBaseUrl, config?.authToken, sessionId, working])

  const setReaction = useCallback(async (messageId: string, value: string): Promise<boolean> => {
    if (!config || !sessionId || !loaded.current || pending.current.has(messageId)) return false
    const generation = epoch.current
    const before = ref.current[messageId] || ''
    const withValue = (emoji: string) => {
      const next = { ...ref.current }
      if (emoji) next[messageId] = emoji
      else delete next[messageId]
      return next
    }
    pending.current.add(messageId); writes.current++
    replace(withValue(value))
    try {
      const saved = await sendMessageReaction(config, messageId, value, sessionId, revisions.current[messageId] ?? 0)
      if (epoch.current !== generation) return false
      if (saved.revision !== undefined) revisions.current[messageId] = saved.revision
      replace(withValue(saved.reaction))
      return true
    } catch {
      if (epoch.current === generation) replace(withValue(before))
      return false
    } finally {
      if (epoch.current === generation) { pending.current.delete(messageId); refresh.current() }
    }
  }, [config?.apiBaseUrl, config?.authToken, sessionId, replace])

  return { enabled, reactions, assistantReactions, setReaction }
}
