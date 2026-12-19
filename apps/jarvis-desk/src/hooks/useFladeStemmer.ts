import { useCallback, useEffect, useRef, useState } from 'react'
import type { ApiConfig } from '../lib/api'
import {
  hentSurfaceFeedback,
  sendSurfaceFeedback,
  type MessageVote,
  type SurfaceVoteMap,
} from '../lib/feedbackApi'

function noegle(messageId: string, surfaceId: string): string {
  return `${messageId}\0${surfaceId}`
}

function saetFladeVote(
  prev: SurfaceVoteMap,
  messageId: string,
  surfaceId: string,
  vote: MessageVote | '',
): SurfaceVoteMap {
  const per = { ...(prev[messageId] ?? {}) }
  if (vote) per[surfaceId] = vote
  else delete per[surfaceId]
  const next = { ...prev }
  if (Object.keys(per).length > 0) next[messageId] = per
  else delete next[messageId]
  return next
}

/**
 * Sessionens flade-stemmer (række 83) — én GET pr. session, aldrig pr. flade.
 *
 * Spejler `useBeskedStemmer`: serveren er sandheden, og hver stemme er nøglet
 * på `(messageId, surfaceId)` så to flader i samme besked aldrig blander sig.
 * Fejler POST-kaldet, rulles UI'et tilbage og returnerer `false`.
 */
export function useFladeStemmer(
  config: ApiConfig | undefined,
  sessionId: string | null | undefined,
) {
  const [votes, setVotes] = useState<SurfaceVoteMap>({})
  const votesRef = useRef<SurfaceVoteMap>({})
  const touchedRef = useRef<Set<string>>(new Set())
  const seqRef = useRef<Map<string, number>>(new Map())

  const opdater = useCallback((fn: (prev: SurfaceVoteMap) => SurfaceVoteMap) => {
    const next = fn(votesRef.current)
    votesRef.current = next
    setVotes(next)
  }, [])

  const apiBaseUrl = config?.apiBaseUrl
  const authToken = config?.authToken ?? null

  useEffect(() => {
    touchedRef.current.clear()
    seqRef.current.clear()
    votesRef.current = {}
    setVotes({})
    if (!apiBaseUrl || !sessionId) return
    let aktiv = true
    const cfg: ApiConfig = { apiBaseUrl, authToken }
    void hentSurfaceFeedback(cfg, sessionId)
      .then((serverVotes) => {
        if (!aktiv) return
        opdater((prev) => {
          let next: SurfaceVoteMap = {}
          for (const [mid, per] of Object.entries(serverVotes)) {
            next[mid] = { ...per }
          }
          for (const k of touchedRef.current) {
            const sep = k.indexOf('\0')
            if (sep <= 0) continue
            const mid = k.slice(0, sep)
            const sid = k.slice(sep + 1)
            const lokal = prev[mid]?.[sid] ?? ''
            next = saetFladeVote(next, mid, sid, lokal)
          }
          return next
        })
      })
      .catch(() => undefined)
    return () => { aktiv = false }
  }, [apiBaseUrl, authToken, sessionId, opdater])

  const stem = useCallback(async (
    messageId: string,
    surfaceId: string,
    ny: MessageVote,
    revision = 0,
    surfaceType = '',
  ): Promise<boolean> => {
    if (!config || !sessionId || !messageId || !surfaceId) return false
    const k = noegle(messageId, surfaceId)
    const forrige: MessageVote | '' = votesRef.current[messageId]?.[surfaceId] ?? ''
    const naeste: MessageVote | '' = forrige === ny ? '' : ny
    const seq = (seqRef.current.get(k) ?? 0) + 1
    seqRef.current.set(k, seq)
    touchedRef.current.add(k)

    opdater((prev) => saetFladeVote(prev, messageId, surfaceId, naeste))

    try {
      const res = await sendSurfaceFeedback(
        config,
        messageId,
        surfaceId,
        naeste,
        sessionId,
        revision,
        surfaceType,
      )
      if (seqRef.current.get(k) !== seq) return true
      const bekraeftet = res?.vote === 'up' || res?.vote === 'down' ? res.vote : ''
      opdater((prev) => saetFladeVote(prev, messageId, surfaceId, bekraeftet))
      return true
    } catch {
      if (seqRef.current.get(k) === seq) {
        opdater((prev) => saetFladeVote(prev, messageId, surfaceId, forrige))
      }
      return false
    }
  }, [config, sessionId, opdater])

  return { votes, stem }
}
