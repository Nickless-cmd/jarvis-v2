import { useMemo } from 'react'
import { initialStreamState } from '../lib/streamReducer'
import type { StreamContextValue } from '../contexts/StreamContext'
import { useStream } from './useStream'

/** De felter der beskriver SELVE turen. Alt andet (send, stop, model, usage …) står urørt. */
const TUR_FELTER = [
  'status', 'activeRunId', 'blocks', 'blokTaeller', 'provisionalText', 'provisionalBlockIndex',
  'turStart', 'turId', 'turSlut', 'finalAnswerStarted', 'svarLaast', 'arbejdeEfterSvar',
  'workingStep', 'workingStepRunde', 'workingSessionId',
] as const

/**
 * Er stream-tilstanden en anden sessions? Så ser denne session en LEDIG stream.
 *
 * Fundet 22/12-2026: klienten har ÉN stream, og ingen view sammenlignede dens session med den
 * der vises. Et skift til session B under et live run i A tog A's tokens, værktøjer og status
 * med ind i B's transcript, reconcilede A's blokke ind i B's beskeder, gjorde B's tomme samtale
 * «optaget» og holdt B's composer-kø tilbage. Destinationen blev valgt ved levering, ikke ved
 * oprettelse.
 *
 * Ren funktion, så den kan måles uden React. `sessionId == null` (ny samtale) tæller også som
 * «en anden session» når en tur hører til en bestemt.
 */
export function streamForSession(stream: StreamContextValue, sessionId: string | null | undefined): StreamContextValue {
  const tur = stream.turSessionId
  if (!tur || tur === sessionId) return stream
  const ledig = initialStreamState() as unknown as Record<string, unknown>
  const override: Record<string, unknown> = {}
  for (const k of TUR_FELTER) override[k] = k in ledig ? ledig[k] : null
  override.workingSessionId = null
  return { ...stream, ...override } as StreamContextValue
}

/** `useStream()` for den session der vises. */
export function useStreamForSession(sessionId: string | null | undefined): StreamContextValue {
  const stream = useStream()
  return useMemo(() => streamForSession(stream, sessionId), [stream, sessionId])
}
