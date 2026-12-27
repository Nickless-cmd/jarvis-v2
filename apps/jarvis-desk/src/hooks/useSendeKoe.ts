import { useEffect, useRef, useState } from 'react'
import type { ComposerSendOpts } from '../components/shell/Composer'
import { useReceipts } from '../contexts/SteerReceipts'

export interface KoetItem {
  id: number
  text: string
  opts: ComposerSendOpts
  /** Den session beskeden blev skrevet til. Køen flusher kun mens SAMME session vises. */
  sessionId: string | null
}

/**
 * Køen: skriver man mens Jarvis svarer ELLER mens man er offline, lægges
 * beskeden i kø og sendes af sig selv når turen er færdig / forbindelsen er
 * tilbage.
 *
 * 3/10-2026 (Bjørn): «que beskeder over composer mangler styr funktion lige
 * som i mobilen». Før var køen ÉN besked med en ×-knap. Nu er den en liste
 * med samme styring som mobilens `useFollowupQueue`: rediger, flyt op/ned,
 * «send nu» (serverens mid-flight steer) og fjern.
 *
 * Fælles for ChatView og CodeView (19/9-2026). Før havde kun ChatView en kø;
 * CodeView sendte straks og startede en NY kørsel oven i den der kørte —
 * selvom skrivefeltet lovede «sendes når J.A.R.V.I.S. er færdig».
 *
 * Claude Desktops regel (cc-desktop-chatview.md §6): «Cancelling a queued
 * message no longer interrupts the turn in progress». `fjern` rører derfor
 * KUN køen — aldrig streamen. Det gør `sendNu` midt i et run heller ikke:
 * den bruger serverens steer, der samles op ved næste runde-grænse.
 */
export function useSendeKoe({ arbejder, online, send, steer, kanSteer = false, sessionId = null, steerRunId }: {
  steerRunId?: string | null
  /** Den session der vises. Kø-beskeder er bundet til den de blev skrevet i (22/12-2026):
   *  før valgte `send` session ved LEVERING, så en besked køet i A landede i B ved skift. */
  sessionId?: string | null
  arbejder: boolean
  online: boolean
  send: (text: string, opts: ComposerSendOpts) => void | Promise<void>
  /** Injicér midt i et kørende run. Uden den virker «send nu» kun når turen er fri. */
  steer?: (text: string) => Promise<void>
  kanSteer?: boolean
}) {
  const [alle, setItems] = useState<KoetItem[]>([])
  // Kun den viste sessions beskeder er synlige og kan flushes; de andres venter til man er tilbage.
  const items = alle.filter((i) => i.sessionId === sessionId)
  const [error, setError] = useState('')
  const naesteId = useRef(0)
  const { receipts, track, dismiss } = useReceipts(sessionId)
  const claimed = useRef(new WeakSet<KoetItem>())
  // Vagt: én afsendelse ad gangen. Uden den kunne to kø-beskeder sendes i
  // samme vindue før `arbejder` nåede at slå til. Nulstilles når et run tager over.
  const sendt = useRef(false)

  const sendEllerKoe = (text: string, opts: ComposerSendOpts) => {
    if (arbejder || !online) {
      setItems((k) => [...k, { id: ++naesteId.current, text, opts, sessionId }])
      setError('')
    } else void send(text, opts)
  }

  useEffect(() => {
    // Flush når der hverken arbejdes eller er offline (færdig tur OG genforbindelse).
    if (arbejder) { sendt.current = false; return }
    if (!online || items.length === 0 || sendt.current) return
    const foerste = items[0]!
    if (claimed.current.has(foerste)) return
    sendt.current = true
    setItems((k) => k.filter((i) => i.id !== foerste.id))
    // Fejlede afsendelsen, er beskeden ikke tabt — den lægges forrest igen.
    const genindsæt = (e: unknown) => {
      sendt.current = false
      setItems((k) => [foerste, ...k])
      setError(e instanceof Error ? e.message : 'Kunne ikke sende beskeden')
    }
    // Kaldet sker SYNKRONT (som før listen kom til). Lå vi det i en microtask,
    // ville afsendelsen først ske efter næste tick — og en hurtig anden
    // kø-besked kunne nå at se en kø der så tom ud. Fejlen fanges stadig.
    try {
      const p = send(foerste.text, foerste.opts)
      void Promise.resolve(p).catch(genindsæt)
    } catch (e) {
      genindsæt(e)
    }
  }, [arbejder, online, alle, sessionId]) // eslint-disable-line react-hooks/exhaustive-deps

  return {
    items,
    delivery: { receipts, dismiss },
    error,
    sendEllerKoe,
    fjern: (id: number) => setItems((k) => k.filter((i) => i.id !== id)),
    rediger: (id: number, text: string) => setItems((k) => k.map((i) => (i.id === id ? { ...i, text } : i))),
    flyt: (id: number, retning: -1 | 1) => setItems((k) => {
      // Kun inden for den viste sessions egne beskeder — en nabo fra en anden session er ikke en nabo.
      const egne = k.map((i, n) => (i.sessionId === sessionId ? n : -1)).filter((n) => n >= 0)
      const fra = egne.findIndex((n) => k[n]!.id === id)
      if (fra < 0) return k
      const til = fra + retning
      if (til < 0 || til >= egne.length) return k
      const n = [...k]
      const a = egne[fra]!, b = egne[til]!
      ;[n[a], n[b]] = [n[b]!, n[a]!]
      return n
    }),
    sendNu: async (id: number) => {
      const item = items.find((i) => i.id === id)
      if (!item || !online || claimed.current.has(item)) return
      if (arbejder) {
        if (!kanSteer || !steer || !item.text.trim() || item.opts.attachments?.length) return
        // Claim before POST. An idle poll, lost ACK or repeated click must
        // never turn this steer into a second delivery or a new turn.
        claimed.current.add(item)
        setItems(k => k.filter(i => i.id !== id))
        setError('')
        const finish = track(item.text, steerRunId)
        try {
          await steer(item.text)
          finish('queued')
        } catch (e) {
          const code = (e as { statusCode?: number } | null)?.statusCode
          finish(code === 404 || code === 410 ? 'ended' : 'unknown')
        }
        return
      }
      try {
        await send(item.text, item.opts)
        setItems((k) => k.filter((i) => i.id !== id))
        setError('')
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Kunne ikke sende beskeden')
      }
    },
  }
}
