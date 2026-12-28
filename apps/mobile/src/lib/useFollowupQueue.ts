import { randomUUID } from 'expo-crypto'
import { useEffect, useRef, useState } from 'react'
import type { tilStreamFelter } from './chatSettings'
import type { PersistedBlock } from './persistedBlocks'

export interface FollowupItem {
  id: number
  steerKey?: string
  hold?: boolean
  sessionId: string
  text: string
  attachmentIds?: string[]
  /**
   * Vedhæftningerne som blokke, båret med gennem køen.
   *
   * Køen afsender beskeden senere; uden blokkene her ville billedet mangle i
   * den optimistiske besked præcis som på den direkte vej.
   */
  attachmentBlocks?: PersistedBlock[]
  controls?: ReturnType<typeof tilStreamFelter>
}

/** Lokal kø pr. samtale. Ét run ad gangen; næste besked går først afsted,
 * når den forrige har været aktiv og siden er afsluttet. */
export function useFollowupQueue({
  sessionId, busy, online, send, steer,
}: {
  sessionId: string | null
  busy: boolean
  online: boolean
  send: (item: FollowupItem) => void | Promise<void>
  steer: (item: FollowupItem) => Promise<void>
}) {
  const [queue, setQueue] = useState<FollowupItem[]>([])
  const [error, setError] = useState('')
  const nextId = useRef(0)
  const sending = useRef(new Set<number>())
  const dispatched = useRef<string | null>(null)
  const sendRef = useRef(send)
  const steerRef = useRef(steer)
  sendRef.current = send
  steerRef.current = steer
  const visible = queue.filter((item) => item.sessionId === sessionId)

  useEffect(() => {
    if (dispatched.current && dispatched.current !== sessionId) dispatched.current = null
    if (busy) { dispatched.current = null; return }
    if (!online || !sessionId || dispatched.current || error) return
    const item = queue.find((entry) => entry.sessionId === sessionId)
    if (!item || item.hold || sending.current.has(item.id)) return
    dispatched.current = sessionId
    setQueue((current) => current.filter((entry) => entry.id !== item.id))
    void Promise.resolve().then(() => sendRef.current(item)).catch((cause) => {
      setQueue((current) => [item, ...current])
      setError(cause instanceof Error ? cause.message : 'Kunne ikke sende beskeden')
    })
  }, [busy, online, queue, sessionId, error])

  return {
    items: visible,
    error,
    enqueue: (
      text: string,
      attachmentIds?: string[],
      controls?: ReturnType<typeof tilStreamFelter>,
      attachmentBlocks?: PersistedBlock[],
    ) => {
      if (!sessionId) return
      const item = { id: ++nextId.current, steerKey: 'send:' + randomUUID(), sessionId, text, attachmentIds, controls, attachmentBlocks }
      setQueue((current) => [...current, item])
      setError('')
    },
    remove: (id: number) => {
      if (sending.current.has(id)) return
      setQueue((current) => current.filter((item) => item.id !== id))
      setError('')
    },
    edit: (id: number, text: string) => {
      if (sending.current.has(id)) return
      const value = text.trim()
      const key = 'send:' + randomUUID()
      setQueue((current) => current.map((item) =>
        item.id === id && item.text !== value ? { ...item, text: value, steerKey: key } : item))
    },
    move: (id: number, direction: -1 | 1) => setQueue((current) => {
      const from = current.findIndex((item) => item.id === id)
      if (from < 0) return current
      let to = from + direction
      while (to >= 0 && to < current.length && current[to]?.sessionId !== current[from]?.sessionId) to += direction
      if (to < 0 || to >= current.length) return current
      const next = [...current]
      ;[next[from], next[to]] = [next[to]!, next[from]!]
      return next
    }),
    sendNow: async (id: number) => {
      const item = queue.find((entry) => entry.id === id && entry.sessionId === sessionId)
      if (!item || !online || sending.current.has(id)) return
      if (busy && item.attachmentIds?.length) {
        setError('Vedhæftninger kan først sendes, når det aktuelle svar er færdigt.')
        return
      }
      // Lock synchronously before the first await. Idle may arrive before the POST response.
      sending.current.add(id)
      try {
        if (busy) await steerRef.current(item)
        else {
          dispatched.current = sessionId
          setQueue((current) => current.filter((entry) => entry.id !== id))
          await sendRef.current(item)
        }
        if (busy) setQueue((current) => current.filter((entry) => entry.id !== id))
        setError('')
      } catch (cause) {
        // A lost receipt must never turn a steer into an automatic new turn.
        if (busy) setQueue((current) => current.map(entry => entry.id === id ? { ...entry, hold: true } : entry))
        else setQueue((current) => [item, ...current])
        setError(cause instanceof Error ? cause.message : 'Kunne ikke sende beskeden')
      } finally {
        sending.current.delete(id)
      }
    },
  }
}
