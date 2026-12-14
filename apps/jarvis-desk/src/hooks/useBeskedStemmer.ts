import { useCallback, useEffect, useRef, useState } from 'react'
import type { ApiConfig } from '../lib/api'
import {
  hentSessionFeedback,
  sendMessageFeedback,
  type MessageVote,
  type VoteMap,
} from '../lib/feedbackApi'

/**
 * Sessionens besked-stemmer (op/ned) — serveren er sandheden.
 *
 * Ved mount og sessionsskift læses brugerens eksisterende stemmer fra
 * `GET /chat/sessions/{session_id}/feedback`. Et klik sender
 * `POST /chat/messages/{message_id}/feedback` med `{ vote, session_id }`
 * (et nyt klik på samme knap sender `""` for at fortryde) og synkroniserer
 * mod server-svaret. Fejler kaldet, rulles UI'et tilbage og returnerer `false`,
 * så knappen aldrig lyver.
 */
export function useBeskedStemmer(
  config: ApiConfig | undefined,
  sessionId: string | null | undefined,
) {
  const [votes, setVotes] = useState<VoteMap>({})
  const votesRef = useRef<VoteMap>({})
  const touchedRef = useRef<Set<string>>(new Set())
  const seqRef = useRef<Map<string, number>>(new Map())

  const opdater = useCallback((fn: (prev: VoteMap) => VoteMap) => {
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
    void hentSessionFeedback(cfg, sessionId)
      .then((serverVotes) => {
        if (!aktiv) return
        opdater((prev) => {
          const next: VoteMap = { ...serverVotes }
          for (const id of touchedRef.current) {
            const lokal = prev[id]
            if (lokal) next[id] = lokal
            else delete next[id]
          }
          return next
        })
      })
      .catch(() => undefined)
    return () => { aktiv = false }
  }, [apiBaseUrl, authToken, sessionId, opdater])

  const stem = useCallback(async (messageId: string, ny: MessageVote): Promise<boolean> => {
    if (!config || !sessionId || !messageId) return false
    const forrige: MessageVote | null = votesRef.current[messageId] ?? null
    const naeste: MessageVote | '' = forrige === ny ? '' : ny
    const seq = (seqRef.current.get(messageId) ?? 0) + 1
    seqRef.current.set(messageId, seq)
    touchedRef.current.add(messageId)

    opdater((prev) => {
      const next = { ...prev }
      if (naeste) next[messageId] = naeste
      else delete next[messageId]
      return next
    })

    try {
      const res = await sendMessageFeedback(config, messageId, naeste, sessionId)
      if (seqRef.current.get(messageId) !== seq) return true
      const bekraeftet = res?.vote === 'up' || res?.vote === 'down' ? res.vote : ''
      opdater((prev) => {
        const next = { ...prev }
        if (bekraeftet) next[messageId] = bekraeftet
        else delete next[messageId]
        return next
      })
      return true
    } catch {
      if (seqRef.current.get(messageId) === seq) {
        opdater((prev) => {
          const next = { ...prev }
          if (forrige) next[messageId] = forrige
          else delete next[messageId]
          return next
        })
      }
      return false
    }
  }, [config, sessionId, opdater])

  return { votes, stem }
}
