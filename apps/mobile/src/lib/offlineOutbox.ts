import * as SecureStore from 'expo-secure-store'
import type { PersistedBlock } from './persistedBlocks'

const LEGACY_OUTBOX_KEY = 'jarvis.mobile.offlineOutbox'

// Koen er bundet til konto + backend. Foer laa alle konti i samme koe: et
// kontoskift kunne sende den forrige kontos beskeder/godkendelser med den
// nye kontos token. Scope er aldrig raa token i noeglen — kun fingerprint.
function hashText(value: string): string {
  let h1 = 0x811c9dc5
  let h2 = 0x01000193
  for (let i = 0; i < value.length; i++) {
    const c = value.charCodeAt(i)
    h1 = Math.imul(h1 ^ c, 0x01000193)
    h2 = Math.imul(h2 + c, 0x85ebca6b)
  }
  return `${(h1 >>> 0).toString(16)}-${(h2 >>> 0).toString(16)}-${value.length}`
}

export function outboxScope(config: { apiBaseUrl: string; localUserId?: string; authToken?: string }): string {
  let backend = config.apiBaseUrl
  try { backend = new URL(config.apiBaseUrl).origin } catch { /* raa vaerdi som scope */ }
  const account = config.localUserId || `token:${hashText(config.authToken || '')}`
  return `${backend}\0${account}`
}

function outboxKey(scope: string): string {
  if (!scope) throw new Error('Outbox mangler konto-scope')
  return `${LEGACY_OUTBOX_KEY}.${hashText(scope)}`
}

export interface OutboxTurnControls {
  model?: string
  providerChoice?: string
  mode?: 'chat' | 'cowork' | 'code'
  thinkingMode?: 'think' | 'fast' | 'deep'
  approvalMode?: 'ask' | 'trust'
  researchMode?: boolean
}

export type OutboxItem =
  | {
      id: string
      kind: 'chat_message'
      createdAt: string
      attempts: number
      sessionId: string
      text: string
      attachmentIds?: string[]
      /**
       * Vedhæftningerne som blokke. Beskeden sendes først når der er forbindelse
       * igen — og først DER bliver den en optimistisk besked i tråden. Uden
       * blokkene her ville billedet mangle på samme måde som på den direkte vej.
       */
      attachmentBlocks?: PersistedBlock[]
      controls?: OutboxTurnControls
      lastError?: string
    }
  | {
      id: string
      kind: 'approval_action'
      createdAt: string
      attempts: number
      approvalId: string
      action: 'approve' | 'deny'
      lastError?: string
    }
  | {
      id: string
      kind: 'run_action'
      createdAt: string
      attempts: number
      runId: string
      action: 'open' | 'stop'
      lastError?: string
    }

export type NewOutboxItem =
  | Omit<Extract<OutboxItem, { kind: 'chat_message' }>, 'id' | 'createdAt' | 'attempts'>
  | Omit<Extract<OutboxItem, { kind: 'approval_action' }>, 'id' | 'createdAt' | 'attempts'>
  | Omit<Extract<OutboxItem, { kind: 'run_action' }>, 'id' | 'createdAt' | 'attempts'>

function validItem(x: unknown): x is OutboxItem {
  if (!x || typeof x !== 'object') return false
  const item = x as Record<string, unknown>
  if (typeof item.id !== 'string' || !item.id) return false
  if (typeof item.createdAt !== 'string') return false
  if (typeof item.attempts !== 'number' || !Number.isFinite(item.attempts) || item.attempts < 0) return false
  // Arten skal baere sine egne felter. Foer slap enhver kind igennem, og en
  // korrupt post kunne blokere koeen for evigt ved flush: den blev aldrig
  // leveret, aldrig fjernet, og stod forrest hver gang.
  if (item.kind === 'chat_message') {
    return typeof item.sessionId === 'string' && !!item.sessionId && typeof item.text === 'string'
  }
  if (item.kind === 'approval_action') {
    return typeof item.approvalId === 'string' && !!item.approvalId
      && (item.action === 'approve' || item.action === 'deny')
  }
  if (item.kind === 'run_action') {
    return typeof item.runId === 'string' && !!item.runId
      && (item.action === 'open' || item.action === 'stop')
  }
  return false
}

// Alle mutationer er laes-modificer-skriv mod samme noegle. Uden serialisering
// kan to samtidige kald (enqueue mens flush fjerner) laese samme gamle liste,
// og den sidste skrivning vinder — den anden besked forsvinder tavst. Kaeden
// her goer hver mutation atomisk i processen; SecureStore er stadig sandheden
// paa tvaers af app-drab.
let mutationKaede: Promise<unknown> = Promise.resolve()
function serialiser<T>(op: () => Promise<T>): Promise<T> {
  const resultat = mutationKaede.then(op, op)
  mutationKaede = resultat.catch(() => undefined)
  return resultat
}

async function saveOutbox(scope: string, items: OutboxItem[]): Promise<void> {
  await SecureStore.setItemAsync(outboxKey(scope), JSON.stringify(items))
}

async function karantaene(key: string, raw: string): Promise<void> {
  // Bevar det korrupte/ukendte indhold urort i karantaene i stedet for at
  // overskrive det. Fail-closed: kalderen afviser, intet leveres.
  const existing = await SecureStore.getItemAsync(`${key}.karantaene`).catch(() => null)
  if (existing !== raw) await SecureStore.setItemAsync(`${key}.karantaene`, raw)
}

/**
 * Laes koeen, og skeln tom fra ukendt.
 *
 * En laesefejl i SecureStore er IKKE en tom koe: indholdet er ukendt, og
 * en skrivning ovenpaa ville overskrive poster vi aldrig saa. Derfor kaster
 * den her ved laesefejl, og alle mutationer bruger den — saa afvises
 * skrivningen i stedet for at slette tavst. Korrupt JSON er derimod kendt
 * ubrugeligt indhold og behandles som tom koe, som foer.
 */
async function laesOutbox(scope: string): Promise<OutboxItem[]> {
  const key = outboxKey(scope)
  const raw = await SecureStore.getItemAsync(key)
  if (!raw) {
    // Gammel uscopet koe: ejeren er ukendt, saa den maa ALDRIG leveres med
    // den aktuelle konto. Flyt til karantaene (bevaret, ikke slettet tavst).
    const legacy = await SecureStore.getItemAsync(LEGACY_OUTBOX_KEY)
    if (legacy) {
      await karantaene(LEGACY_OUTBOX_KEY, legacy)
      await SecureStore.deleteItemAsync(LEGACY_OUTBOX_KEY)
    }
    return []
  }
  let parsed: unknown
  try {
    parsed = JSON.parse(raw)
  } catch {
    await karantaene(key, raw)
    throw new Error('Offline-koeen er korrupt og sat i karantaene. Intet er sendt.')
  }
  if (!Array.isArray(parsed)) {
    await karantaene(key, raw)
    throw new Error('Offline-koeen er korrupt og sat i karantaene. Intet er sendt.')
  }
  // Blandet array (gyldig + ufuldstaendig post): bevar raat indhold og stop.
  // Foer filtrerede vi de ugyldige vaek, og naeste enqueue overskrev koeen
  // uden dem — en post forsvandt tavst (Codex PR #66).
  if (!parsed.every(validItem)) {
    await karantaene(key, raw)
    throw new Error('Offline-koeen indeholder en ugyldig post og er sat i karantaene. Intet er sendt.')
  }
  return parsed
}

export async function loadOutbox(scope: string): Promise<OutboxItem[]> {
  try {
    return await laesOutbox(scope)
  } catch {
    // Kun til visning (taeller): ukendt vises som tom, men der skrives
    // aldrig paa grundlag af den her.
    return []
  }
}

export function enqueueOutboxItem(scope: string, input: NewOutboxItem): Promise<OutboxItem> {
  return serialiser(async () => {
    const item = {
      ...input,
      id: `outbox-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`,
      createdAt: new Date().toISOString(),
      attempts: 0
    } as OutboxItem
    await saveOutbox(scope, [...(await laesOutbox(scope)), item])
    return item
  })
}

export function removeOutboxItem(
  scope: string, id: string, erAfbrydt: () => boolean = () => false,
): Promise<boolean> {
  return serialiser(async () => {
    const items = (await laesOutbox(scope)).filter((item) => item.id !== id)
    // Generations-hegn ved selve lagermutationen: skiftede konto/backend
    // mens vi ventede, roerer vi ikke den gamle koes lager.
    if (erAfbrydt()) return false
    await saveOutbox(scope, items)
    return true
  })
}

export function markOutboxFailed(
  scope: string, id: string, error: string, erAfbrydt: () => boolean = () => false,
): Promise<boolean> {
  return serialiser(async () => {
    const items = (await laesOutbox(scope)).map((item) => (
      item.id === id ? { ...item, attempts: item.attempts + 1, lastError: error } : item
    ))
    if (erAfbrydt()) return false
    await saveOutbox(scope, items)
    return true
  })
}

export function clearOutbox(scope: string): Promise<void> {
  return serialiser(async () => {
    await SecureStore.deleteItemAsync(outboxKey(scope))
    await SecureStore.deleteItemAsync(`${outboxKey(scope)}.karantaene`)
  })
}

export interface FlushResultat {
  leveret: number
  /** Id paa den post der fejlede, hvis nogen. Den og alt efter den staar stadig i koeen. */
  fejletId: string | null
  tilbage: number
}

/**
 * Lever koeen i raekkefoelge, een ad gangen.
 *
 * En post fjernes FOERST naar `lever` er loest — dvs. serveren har kvitteret.
 * Foer blev chat-beskeder fjernet i samme tick som de blev sendt af sted uden
 * kvittering: fejlede turen bagefter, var beskeden vaek, og koeen sagde 0.
 * Ved foerste fejl stopper vi og lader resten staa i raekkefoelge; at springe
 * over ville levere samtalen i forkert orden. Fejlen noteres paa posten.
 */
// Hele flush-forloebet koordineres, ikke kun skrivningerne: to samtidige
// flush (fx genforbindelse + interval) laeste foer samme koe og leverede
// samme post to gange, fordi leveringen selv laa uden for skaermkaeden.
// Nu koerer flush een ad gangen; den anden ser den koe den foerste efterlod
// (tom eller stoppet ved fejl) i stedet for at gentage leveringer.
let flushKaede: Promise<unknown> = Promise.resolve()

export function flushOutbox(
  scope: string,
  lever: (item: OutboxItem) => Promise<void>,
  erAfbrydt: () => boolean = () => false,
): Promise<FlushResultat> {
  const koer = async (): Promise<FlushResultat> => {
    let leveret = 0
    for (const item of await laesOutbox(scope)) {
      if (erAfbrydt()) break
      try {
        await lever(item)
      } catch (e) {
        // Ingen kvittering: posten bliver staaende og flush stopper, saa
        // den ikke gentages i samme forloeb. Om serveren naaede at tage
        // imod den foer kvitteringen forsvandt, kan klienten ikke vide —
        // server-dedup paa postens id afgoer det ved naeste forsoeg.
        // Generations-hegn ogsaa i fejlvejen: en sen fejl fra den gamle
        // konto maa ikke mutere den gamle koes lager.
        if (erAfbrydt()) {
          return { leveret, fejletId: null, tilbage: (await laesOutbox(scope)).length }
        }
        await markOutboxFailed(scope, item.id, e instanceof Error ? e.message : 'Kunne ikke sende', erAfbrydt)
        return { leveret, fejletId: item.id, tilbage: (await laesOutbox(scope)).length }
      }
      // Sen kvittering efter kontoskift: posten bliver i den GAMLE koe.
      // Den er maaske leveret server-side, men den nye generation maa ikke
      // slette den gamle kontos post; naeste flush paa den gamle konto faar
      // dedup-replay-kvitteringen og fjerner den da (Codex PR #66).
      if (erAfbrydt()) {
        return { leveret, fejletId: null, tilbage: (await laesOutbox(scope)).length }
      }
      if (await removeOutboxItem(scope, item.id, erAfbrydt)) leveret += 1
      else return { leveret, fejletId: null, tilbage: (await laesOutbox(scope)).length }
    }
    return { leveret, fejletId: null, tilbage: (await laesOutbox(scope)).length }
  }
  const resultat = flushKaede.then(koer, koer)
  flushKaede = resultat.catch(() => undefined)
  return resultat
}
