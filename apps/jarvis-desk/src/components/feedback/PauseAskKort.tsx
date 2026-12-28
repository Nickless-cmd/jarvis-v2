import { useEffect, useState, useSyncExternalStore } from 'react'
import { PauseAndAskCard } from '../rich/PauseAndAskCard'
import { useStreamForSession } from '../../hooks/useStreamForSession'
import { useSettings } from '../../hooks/useSettings'
import { steerRun } from '../../lib/api'
import { liveChatBlokke, type StreamState } from '../../lib/streamReducer'
import {
  abonnérPauseLukket, erPauseLukket, lukPause, parsePauseAsk, pauseLukketSnapshot,
} from '../../lib/pauseAsk'

// Et skift Chat ↔ Code kan afmontere kortet mens POST stadig er på vej.
// Del kun leveringsstatus, aldrig fritekst, mellem monteringer.
const sending = new Set<string>()
const listeners = new Set<() => void>()
function subscribe(fn: () => void) {
  listeners.add(fn)
  return () => { listeners.delete(fn) }
}
function notify() { for (const fn of listeners) fn() }
const failed = new Map<string, 'failed' | 'conflict'>()

export function PauseAskKort({ sessionId, follow }: {
  sessionId?: string | null
  follow?: { state: StreamState; id: string }
}) {
  const local = useStreamForSession(sessionId)
  const stream = follow?.state ?? local
  const { settings } = useSettings()
  const run = stream.activeRunId
  const blocks = liveChatBlokke(stream)
  // Et nyere spørgsmål uden resultat må heller ikke genåbne det forrige.
  let index = blocks.length - 1
  for (; index >= 0; index--) {
    const b = blocks[index]
    if (b?.type === 'tool_use' && b.name === 'pause_and_ask') break
  }
  const call = blocks[index]
  const ask = call?.type === 'tool_use' && call.status !== 'error' ? parsePauseAsk(call.result) : null
  const id = call?.type === 'tool_use' ? call.id : null
  const key = JSON.stringify([sessionId, run, id])
  useSyncExternalStore(abonnérPauseLukket, pauseLukketSnapshot, pauseLukketSnapshot)
  const state = useSyncExternalStore(subscribe, () =>
    sending.has(key) ? 'sending' : failed.get(key) ?? 'ready')

  // Et POST ved fristen kan afvises efter message_stop. Bevar kun
  // brugerens ubekræftede tekst i dette view, aldrig i den fælles status.
  const [late, setLate] = useState<{ session: string; run: string; id: string; answer: string } | null>(null)
  const showLate = late && late.session === sessionId && (!run || run === late.run)
    && (!id || id === late.id) && (!follow || follow.id === late.id)
  useEffect(() => {
    if (late && !showLate) setLate(null)
  }, [late, showLate])

  if (late && showLate) return <section className="pauseask">
    <div role="alert">Turen er slut. Dit svar blev ikke bekræftet. Du kan kopiere det til chatten.</div>
    <textarea className="pauseask-own" readOnly aria-label="Svar uden kvittering" value={late.answer} />
    <div className="pauseask-actions">
      <button type="button" className="pauseask-send" onClick={() => setLate(null)}>Luk</button>
    </div>
  </section>

  if (follow ? id !== follow.id || stream.status !== 'working' : local.turSessionId !== sessionId) return null
  if (!sessionId || !run || !id || !ask || !settings || erPauseLukket(key)
    || !['working', 'reconnecting', 'hung'].includes(stream.status)) return null

  if (state === 'conflict') return <div role="alert">
    Der er allerede modtaget et andet svar på spørgsmålet.
    <button type="button" onClick={() => { failed.delete(key); lukPause(key) }}>Luk</button>
  </div>

  const submit = async (answer: string, dismiss = false) => {
    if (sending.has(key) || erPauseLukket(key) || stream.status !== 'working') return
    sending.add(key)
    failed.delete(key)
    notify()
    try {
      await steerRun({ apiBaseUrl: settings.apiBaseUrl, authToken: settings.authToken }, run, answer, `ask:${id}`)
      // Serveren har kvitteret for køen. Forbrug ved næste runde er separat.
      lukPause(key)
    } catch (error) {
      const status = (error as { statusCode?: number } | null)?.statusCode
      if (status === 404 || status === 410) {
        if (!dismiss) setLate({ session: sessionId, run, id, answer })
        lukPause(key)
      } else failed.set(key, status === 409 ? 'conflict' : 'failed')
    } finally {
      sending.delete(key)
      notify()
    }
  }

  return <PauseAndAskCard key={key} ask={ask}
    pending={state === 'sending'} offline={stream.status !== 'working'}
    error={state === 'failed' ? 'Ingen kvittering. Tjek turen, før du sender igen.' : undefined}
    onAnswer={submit}
    onLuk={() => void submit('Lukket uden svar — fortsæt som du vurderer bedst.', true)} />
}
