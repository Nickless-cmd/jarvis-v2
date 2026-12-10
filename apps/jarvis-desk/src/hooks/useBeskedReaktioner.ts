import { useCallback, useEffect, useRef, useState } from 'react'
import type { ApiConfig } from '../lib/api'
import { hentJarvisReactions, hentReactionState, sendMessageReaction, type ReactionMap } from '../lib/feedbackApi'

/** Scoped snapshots on entry/reconnect, with revision-checked mutations. */
export function useBeskedReaktioner(
  config: ApiConfig | undefined,
  sessionId: string | null | undefined,
  refreshKey: unknown = undefined,
  /** Reaktioner Jarvis satte MENS turen kørte (fra `reaction`-eventet).
   *  De lægges OVER de hentede, så emojiet vises straks; DB er stadig
   *  sandheden og vinder ved næste poll. */
  liveReaktioner: Record<string, string> | undefined = undefined,
) {
  const [reactions, setReactions] = useState<ReactionMap>({})
  const [assistantReactions, setAssistantReactions] = useState<ReactionMap>({})
  const epoch = useRef(0)
  const pending = useRef(new Set<string>())
  const ref = useRef<ReactionMap>({})
  const revisions = useRef<Record<string, number>>({})
  const loaded = useRef(false)
  const sequence = useRef(new Map<string, number>())
  const refresh = useRef<() => void>(() => {})
  const replace = useCallback((next: ReactionMap) => { ref.current = next; setReactions(next) }, [])
  const apiBaseUrl = config?.apiBaseUrl
  const authToken = config?.authToken ?? null

  useEffect(() => {
    epoch.current++; pending.current.clear(); sequence.current.clear()
    loaded.current = false; revisions.current = {}; replace({})
    if (!apiBaseUrl || !sessionId) return
    let active = true
    let request = 0
    const cfg: ApiConfig = { apiBaseUrl, authToken }
    const read = () => {
      const ticket = ++request
      const before = new Map(sequence.current)
      const pendingAtRead = new Set(pending.current)
      void hentReactionState(cfg, sessionId).then(server => {
        if (!active || ticket !== request) return
        const merged = { ...server.reactions }
        const versions = { ...server.revisions }
        for (const [id, seq] of sequence.current) {
          if (seq !== before.get(id) || pending.current.has(id) || pendingAtRead.has(id)) {
            if (ref.current[id]) merged[id] = ref.current[id]
            else delete merged[id]
            versions[id] = revisions.current[id] ?? 0
          }
        }
        revisions.current = versions; loaded.current = true; replace(merged)
      }).catch(() => undefined)
    }
    const visible = () => { if (document.visibilityState !== 'hidden') read() }
    refresh.current = read
    read()
    window.addEventListener('focus', visible)
    window.addEventListener('online', visible)
    document.addEventListener('visibilitychange', visible)
    return () => {
      active = false; refresh.current = () => {}
      window.removeEventListener('focus', visible)
      window.removeEventListener('online', visible)
      document.removeEventListener('visibilitychange', visible)
    }
  }, [apiBaseUrl, authToken, sessionId, replace])

  useEffect(() => {
    setAssistantReactions({})
    if (!apiBaseUrl || !sessionId) return
    let active = true
    let request = 0
    const read = () => {
      const ticket = ++request
      void hentJarvisReactions({ apiBaseUrl, authToken }, sessionId).then(value => {
        if (active && ticket === request) setAssistantReactions(value)
      }).catch(() => undefined)
    }
    const visible = () => { if (document.visibilityState !== 'hidden') read() }
    read()
    window.addEventListener('focus', visible)
    window.addEventListener('online', visible)
    document.addEventListener('visibilitychange', visible)
    // Reaktionen sættes ofte tidligt i turen, men uden dette blev den først hentet
    // når refreshKey skiftede — altså ved afslutning. Målt 10/12-2026: et udtryk sat
    // i runde 1 stod usynligt gennem hele turen. Poll kun mens turen løber.
    const poll = refreshKey ? window.setInterval(visible, 3000) : undefined
    return () => {
      active = false
      if (poll !== undefined) window.clearInterval(poll)
      window.removeEventListener('focus', visible)
      window.removeEventListener('online', visible)
      document.removeEventListener('visibilitychange', visible)
    }
  }, [apiBaseUrl, authToken, sessionId, refreshKey])

  const setReaction = useCallback(async (messageId: string, reaction: string): Promise<boolean> => {
    if (!config || !sessionId || !messageId || !loaded.current || pending.current.has(messageId)) return false
    const generation = epoch.current
    pending.current.add(messageId)
    const before = ref.current[messageId] ?? ''
    sequence.current.set(messageId, (sequence.current.get(messageId) ?? 0) + 1)
    const optimistic = { ...ref.current }
    if (reaction) optimistic[messageId] = reaction
    else delete optimistic[messageId]
    replace(optimistic)
    try {
      const result = await sendMessageReaction(config, messageId, reaction, sessionId, revisions.current[messageId] ?? 0)
      if (epoch.current !== generation) return false
      const confirmed = { ...ref.current }
      if (result.reaction) confirmed[messageId] = result.reaction
      else delete confirmed[messageId]
      if (result.revision !== undefined) revisions.current[messageId] = result.revision
      replace(confirmed)
      return true
    } catch {
      if (epoch.current === generation) {
        const rollback = { ...ref.current }
        if (before) rollback[messageId] = before
        else delete rollback[messageId]
        replace(rollback)
      }
      return false
    } finally {
      if (epoch.current === generation) { pending.current.delete(messageId); refresh.current() }
    }
  }, [config, sessionId, replace])

  // De levende reaktioner lægges OVER de hentede: emojiet skal vises i samme
  // øjeblik Jarvis satte det, ikke ved næste poll. Hentes der en ny værdi fra
  // DB bagefter, vinder den fordi `liveReaktioner` ryddes af et nyt event.
  const samledeAssistent = liveReaktioner && Object.keys(liveReaktioner).length
    ? { ...assistantReactions, ...liveReaktioner }
    : assistantReactions

  return { reactions, assistantReactions: samledeAssistent, setReaction }
}
