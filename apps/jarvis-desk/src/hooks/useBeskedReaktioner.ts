import { useCallback, useEffect, useRef, useState } from 'react'
import type { ApiConfig } from '../lib/api'
import { hentSessionReactions, sendMessageReaction, type ReactionMap } from '../lib/feedbackApi'

/** Server-backed current reactions for the signed-in user and active session. */
export function useBeskedReaktioner(config: ApiConfig | undefined, sessionId: string | null | undefined) {
  const [reactions, setReactions] = useState<ReactionMap>({})
  const ref = useRef<ReactionMap>({})
  const touched = useRef(new Set<string>())
  const sequence = useRef(new Map<string, number>())
  const replace = useCallback((next: ReactionMap) => { ref.current = next; setReactions(next) }, [])
  const apiBaseUrl = config?.apiBaseUrl
  const authToken = config?.authToken ?? null

  useEffect(() => {
    touched.current.clear(); sequence.current.clear(); replace({})
    if (!apiBaseUrl || !sessionId) return
    let active = true
    const cfg: ApiConfig = { apiBaseUrl, authToken }
    void hentSessionReactions(cfg, sessionId).then((server) => {
      if (!active) return
      const merged = { ...server }
      for (const id of touched.current) {
        if (ref.current[id]) merged[id] = ref.current[id]
        else delete merged[id]
      }
      replace(merged)
    }).catch(() => undefined)
    return () => { active = false }
  }, [apiBaseUrl, authToken, sessionId, replace])

  const setReaction = useCallback(async (messageId: string, reaction: string): Promise<boolean> => {
    if (!config || !sessionId || !messageId) return false
    const before = ref.current[messageId] ?? ''
    const seq = (sequence.current.get(messageId) ?? 0) + 1
    sequence.current.set(messageId, seq); touched.current.add(messageId)
    const optimistic = { ...ref.current }
    if (reaction) optimistic[messageId] = reaction
    else delete optimistic[messageId]
    replace(optimistic)
    try {
      const result = await sendMessageReaction(config, messageId, reaction, sessionId)
      if (sequence.current.get(messageId) !== seq) return true
      const confirmed = { ...ref.current }
      if (result.reaction) confirmed[messageId] = result.reaction
      else delete confirmed[messageId]
      replace(confirmed)
      return true
    } catch {
      if (sequence.current.get(messageId) === seq) {
        const rollback = { ...ref.current }
        if (before) rollback[messageId] = before
        else delete rollback[messageId]
        replace(rollback)
      }
      return false
    }
  }, [config, sessionId, replace])

  return { reactions, setReaction }
}
