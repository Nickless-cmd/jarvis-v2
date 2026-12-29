import * as Crypto from 'expo-crypto'
import type { ApiConfig } from './types'
import * as SecureStore from 'expo-secure-store'
import type { PersistedBlock } from './persistedBlocks'

const OUTBOX_KEY = 'jarvis.mobile.offlineOutbox'

// En tidligere, ubundet kø har ingen verificerbar ejer. Den må aldrig
// automatisk genafspilles ved næste login.
async function queueKey(config?: ApiConfig | null) {
  if (config === undefined) return OUTBOX_KEY
  if (!config?.apiBaseUrl || !config.authToken) throw new Error('Log ind igen')
  const id = config.localUserId ? ['user', config.localUserId] : ['credential', config.authToken]
  return OUTBOX_KEY + '.' + await Crypto.digestStringAsync(
    Crypto.CryptoDigestAlgorithm.SHA256, JSON.stringify([config.apiBaseUrl, ...id]),
  )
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
      /** Delingsreference, saa tilbagekaldelse kan ramme koeen. */
      sharing?: { itemKind: string; itemId: string; generation: number }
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
    if (typeof item.sessionId !== 'string' || !item.sessionId || typeof item.text !== 'string') return false
    const s = item.sharing as Record<string, unknown> | undefined
    // sharing: null er en ugyldig post, ikke en tom deling: afvis den FOER
    // feltadgang, saa den ikke kaster og river gyldige poster med sig.
    return s === undefined || (s !== null && typeof s === 'object'
      && typeof s.itemKind === 'string' && typeof s.itemId === 'string'
      && typeof s.generation === 'number')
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

async function saveOutbox(items: OutboxItem[], config?: ApiConfig | null): Promise<void> {
  await SecureStore.setItemAsync(await queueKey(config), JSON.stringify(items))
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
async function laesOutbox(config?: ApiConfig | null): Promise<OutboxItem[]> {
  const raw = await SecureStore.getItemAsync(await queueKey(config))
  if (!raw) return []
  try {
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed.filter(validItem) : []
  } catch {
    return []
  }
}

export async function loadOutbox(config?: ApiConfig | null): Promise<OutboxItem[]> {
  try {
    return await laesOutbox(config)
  } catch {
    // Kun til visning (taeller): ukendt vises som tom, men der skrives
    // aldrig paa grundlag af den her.
    return []
  }
}

export function enqueueOutboxItem(input: NewOutboxItem, config?: ApiConfig | null): Promise<OutboxItem> {
  return serialiser(async () => {
    const item = {
      ...input,
      id: `outbox-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`,
      createdAt: new Date().toISOString(),
      attempts: 0
    } as OutboxItem
    await saveOutbox([...(await laesOutbox(config)), item], config)
    return item
  })
}

export function removeOutboxItem(id: string, config?: ApiConfig | null): Promise<void> {
  return serialiser(async () => {
    await saveOutbox((await laesOutbox(config)).filter((item) => item.id !== id), config)
  })
}

export function markOutboxFailed(id: string, error: string, config?: ApiConfig | null): Promise<void> {
  return serialiser(async () => {
    await saveOutbox((await laesOutbox(config)).map((item) => (
      item.id === id ? { ...item, attempts: item.attempts + 1, lastError: error } : item
    )), config)
  })
}

export function clearOutbox(config?: ApiConfig | null): Promise<void> {
  return serialiser(async () => {
    await SecureStore.deleteItemAsync(await queueKey(config))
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
const iGang = new Set<string>()

export function flushOutbox(
  lever: (item: OutboxItem) => Promise<void>,
  erAfbrydt: () => boolean = () => false,
  config?: ApiConfig | null,
): Promise<FlushResultat> {
  const koer = async (): Promise<FlushResultat> => {
    let leveret = 0
    // Genlaes koeen foer HVER afsendelse: et gammelt snapshot ville sende
    // poster, der er tilbagekaldt/fjernet mens en tidligere levering var
    // paa pause. Tilbagekaldelse fjerner fra lageret; naeste laesning ser det.
    for (;;) {
      if (erAfbrydt()) break
      const item = (await laesOutbox(config))[0]
      if (!item || erAfbrydt()) break
      iGang.add(item.id)
      try {
        await lever(item)
      } catch (e) {
        // Ingen kvittering: posten bliver staaende og flush stopper, saa
        // den ikke gentages i samme forloeb. Om serveren naaede at tage
        // imod den foer kvitteringen forsvandt, kan klienten ikke vide —
        // ende-til-ende idempotens kraever server-dedup paa postens id.
        await markOutboxFailed(item.id, e instanceof Error ? e.message : 'Kunne ikke sende', config)
        return { leveret, fejletId: item.id, tilbage: (await laesOutbox(config)).length }
      } finally {
        iGang.delete(item.id)
      }
      await removeOutboxItem(item.id, config)
      leveret += 1
    }
    return { leveret, fejletId: null, tilbage: (await laesOutbox(config)).length }
  }
  const resultat = flushKaede.then(koer, koer)
  flushKaede = resultat.catch(() => undefined)
  return resultat
}


export interface RevokeOutboxResultat { fjernet: string[]; paaVej: string[]; tilbage: number }

/**
 * Fase 3: offline-koeen som foerste tilbagekaldelses-overflade.
 * Poster bundet til den tilbagekaldte generation (eller aeldre) for samme
 * ting fjernes, saa de aldrig leveres efter tilbagekaldelse. Kvitteringen
 * navngiver de fjernede id'er; tavs succes er forbudt.
 */
export function revokeOutboxForSharing(
  itemKind: string, itemId: string, revokedGeneration: number,
  config?: ApiConfig | null,
): Promise<RevokeOutboxResultat> {
  return serialiser(async () => {
    const items = await laesOutbox(config)
    const ramte = items.filter((i) => i.kind === 'chat_message' && i.sharing
      && i.sharing.itemKind === itemKind && i.sharing.itemId === itemId
      && i.sharing.generation <= revokedGeneration)
    // En post der allerede er paa vej kan ikke kaldes sikkert tilbagekaldt:
    // den navngives som paaVej, fjernes ikke fra kvitteringen som fjernet.
    const paaVej = ramte.filter((i) => iGang.has(i.id)).map((i) => i.id)
    const fjernet = ramte.filter((i) => !iGang.has(i.id)).map((i) => i.id)
    const tilbageItems = items.filter((i) => !fjernet.includes(i.id))
    if (fjernet.length) await saveOutbox(tilbageItems, config)
    return { fjernet, paaVej, tilbage: tilbageItems.length }
  })
}
