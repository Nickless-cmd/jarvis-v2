import { useEffect, useRef } from 'react'
import { apiFetch } from './apiClient'
import type { ApiConfig } from './types'

export type FladeUdfald = 'native' | 'native-delvis' | 'settle-afvigelse' | 'parse-null' | 'wrong-lang' | 'no-pre-node'

export interface FladeSnapshot {
  run_id: string
  /** Besked-id findes først efter renderbeslutningen og er derfor tomt endnu. */
  besked_id: string
  udfald: FladeUdfald
  foer: string
  efter: string
  blok: string
  className: string
  lang: string
  kode: string
}

export type FladeObservation = Omit<FladeSnapshot, 'run_id' | 'besked_id'>
type Sender = (snapshot: FladeObservation) => void

let sender: Sender | null = null
const sendt = new Set<string>()
const NOEGLE_PRAEFIKS = 40
export const MAKS_PR_SESSION = 50

export function opretFladeLogSender(
  hentRunId: () => string | null,
  send: (snapshot: FladeSnapshot) => void,
): Sender {
  return (snapshot) => send({
    udfald: snapshot.udfald,
    foer: '', efter: '', blok: '', className: '', lang: '', kode: '',
    run_id: hentRunId() ?? '',
    besked_id: '',
  })
}

export function saetFladeLogSender(fn: Sender | null): void {
  sender = fn
}

export function logFlade(snapshot: FladeObservation): void {
  if (!sender || sendt.size >= MAKS_PR_SESSION) return
  const routeSnapshot: FladeObservation = {
    ...snapshot,
    foer: snapshot.foer.slice(0, 2_000),
    efter: snapshot.efter.slice(0, 2_000),
    blok: snapshot.blok.slice(0, 8_000),
    className: snapshot.className.slice(0, 300),
    lang: snapshot.lang.slice(0, 100),
    kode: snapshot.kode.slice(0, 4_000),
  }
  const noegle = `${routeSnapshot.udfald}|${routeSnapshot.lang}|${routeSnapshot.blok.slice(0, NOEGLE_PRAEFIKS)}`
  if (sendt.has(noegle)) return
  sendt.add(noegle)
  try {
    sender(routeSnapshot)
  } catch {
    // En måling må aldrig koste en rendering.
  }
}

/** Kobl transporten på én gang, mens run-id'et fortsat læses synkront ved hvert send. */
export function useFladeLogSender(config: ApiConfig | null, runId: string | null): void {
  const runIdRef = useRef(runId)
  runIdRef.current = runId

  useEffect(() => {
    if (!config) {
      saetFladeLogSender(null)
      return
    }
    saetFladeLogSender(opretFladeLogSender(() => runIdRef.current, (snapshot) => {
      void apiFetch(config, '/flade-log', { method: 'POST', body: snapshot }).catch(() => undefined)
    }))
    return () => saetFladeLogSender(null)
  }, [config])
}

/** Kun til test. */
export function nulstilFladeLog(): void {
  sendt.clear()
  sender = null
}
