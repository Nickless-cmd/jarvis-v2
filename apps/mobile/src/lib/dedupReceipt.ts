/**
 * Dedup-replay-kvittering (PR #66): den ENESTE form der maa kvittere en
 * offline-koepost uden et nyt run.
 *
 * Kvitteringen er kun gyldig som komplet, indbyrdes konsistent bevis:
 * - `accepted` med et gyldigt run (started/attached), eller den
 *   dokumenterede legacy-accept ved foerste frame (run kan mangle, fordi
 *   research/legacy ikke altid har et verificerbart run-id).
 * - `terminal` uden run og med en dokumenteret terminal-outcome
 *   (override / identity_guard / reply_skipped:<grund>).
 *
 * Alt andet — pending, appended, ukendt state, modstridende felter,
 * sentinel-run, tomme ids — er IKKE en kvittering. En syntetisk eller
 * beskadiget kvittering maa aldrig slette koeposten: posten bliver i
 * koeen og retryen afstemmes server-side i stedet.
 */
export interface DedupReceipt {
  version: 1
  sessionId: string
  clientMessageId: string
  messageId: string
  runId: string
  state: 'accepted' | 'terminal'
  outcome: string
}

function gyldigId(value: unknown): value is string {
  return typeof value === 'string'
    && value.length > 0
    && value.trim() === value
    && value !== 'skipped'
}

function konsistent(state: unknown, runId: unknown, outcome: unknown): boolean {
  if (typeof outcome !== 'string' || outcome.trim() !== outcome || !outcome) return false
  if (state === 'accepted') {
    if (outcome === 'started' || outcome === 'attached') return gyldigId(runId)
    if (outcome === 'legacy_first_frame') return runId === '' || gyldigId(runId)
    return false
  }
  if (state === 'terminal') {
    if (runId !== '') return false
    if (outcome === 'override' || outcome === 'identity_guard') return true
    return /^reply_skipped:[A-Za-z0-9_.:-]+$/.test(outcome)
  }
  return false
}

/** Valider en kvittering i camelCase-form (efter transport) mod bindingen. */
export function erGyldigDedupReceipt(
  receipt: unknown,
  sessionId: string,
  clientMessageId: string
): receipt is DedupReceipt {
  if (!receipt || typeof receipt !== 'object') return false
  const r = receipt as Record<string, unknown>
  return r.version === 1
    && r.sessionId === sessionId
    && r.clientMessageId === clientMessageId
    && gyldigId(r.messageId)
    && konsistent(r.state, r.runId, r.outcome)
}

/** Valider serverens snake_case-payload mod DENNE foresporgsels binding. */
export function validerDedupReceiptPayload(
  payload: unknown,
  sessionId: string,
  clientMessageId: string
): DedupReceipt | null {
  if (!payload || typeof payload !== 'object') return null
  const p = payload as Record<string, unknown>
  const receipt: DedupReceipt = {
    version: 1,
    sessionId: p.session_id as string,
    clientMessageId: p.client_message_id as string,
    messageId: p.message_id as string,
    runId: p.run_id as string,
    state: p.state as DedupReceipt['state'],
    outcome: p.outcome as string
  }
  if (p.version !== 1) return null
  return erGyldigDedupReceipt(receipt, sessionId, clientMessageId) ? receipt : null
}
