/**
 * Udfaldet af en handling en FLADE satte i gang — ikke af turen den startede.
 *
 * ## Hvorfor den findes (14/11-2026)
 *
 * En flade kunne indtil nu råbe en sætning ind i samtalen og fik intet igen.
 * `WidgetPrompt` var `(tekst) => void`, så fladen kunne ikke se om nogen
 * lyttede. To fejl fulgte af det, og begge er den form Bjørn kalder teater:
 *
 * 1. **Den tavse døde knap.** Uden provider blev knappen `disabled`, og der
 *    stod intet om hvorfor. Fladen SÅ ud som om den kunne handles, men
 *    indgangsbetingelsen var tom — og ingen kunne se det.
 * 2. **Ingen forskel på «ingen lytter» og «det gik galt».** Begge endte som
 *    intet. En flade der fejler må kunne sige det, ellers retter ingen den.
 *
 * ## Hvad udfaldet IKKE lover
 *
 * `delivered` betyder AFLEVERET til turen — ikke at turen lykkedes. Turen
 * kører asynkront i sin egen stream, og dens fejl opstår længe efter at
 * fladen har fået svar. At kalde det `ok` ville være den samme løgn som
 * `send_alert` der svarede True mens intet nåede telefonen (målt 13/11-2026).
 *
 * Derfor er der ingen `ok`. Der er `delivered`, og der er de tre måder det
 * kan gå galt FØR afleveringen.
 */

import * as Crypto from 'expo-crypto'
import * as SecureStore from 'expo-secure-store'

/** Hvorfor en flade-handling ikke nåede frem. */
export type FladeFejlKode =
  /** Fladen står et sted der ikke kan sende: et arkiv, en test, code mode. */
  | 'component_unavailable'
  /** Der var ingen tekst at sende — en tom handling er ikke en handling. */
  | 'empty_action'
  /** Afsendelsen kastede. Turen blev IKKE startet. */
  | 'tool_failed'
  /** Serveren svarede, men svaret kan ikke bruges som fladeindhold. */
  | 'invalid_tool_result'
  /** Visningen var forældet. Trykket udførte intet; et tidligere kan have gjort det. */
  | 'stale_revision'
  /** Handlingen blev sendt, men udfaldet kendes ikke. */
  | 'unknown_outcome'
  | 'outcome_unknown'

export type FladeUdfald =
  | { status: 'delivered'; retryable: false }
  | { status: 'failed'; kode: FladeFejlKode; besked: string; retryable: boolean }

export type DeferredTurnAddress = {
  accountId: string
  conversationId: string
  sourceMessageId: string
  widgetInstanceId: string
  contentRevision: number
}

export type DeferredToolRequest = {
  address: DeferredTurnAddress
  tool: string
  arguments: Record<string, unknown>
  /** Hvilken vist node der blev trykket på. Sendes ikke til serveren. */
  node?: FladeNodeRef
}

/** `sti` er det rå JSON-indeks i blokken; `ordinal` skiller identiske flader i samme besked. */
export type FladeNodeRef = { sti: Array<string | number>; ordinal?: number }

type ManifestHandling = { id: string; tool: string; arguments: Record<string, unknown>; sti?: unknown; ordinal?: unknown }

/** Unicode-kodepunktsorden, som Pythons `sort_keys` (JS' egen sort er UTF-16). */
function efterKodepunkt(a: string, b: string): number {
  const x = Array.from(a)
  const y = Array.from(b)
  for (let i = 0; i < Math.min(x.length, y.length); i += 1) {
    const d = x[i]!.codePointAt(0)! - y[i]!.codePointAt(0)!
    if (d) return d
  }
  return x.length - y.length
}

/** Samme kanoniske form som serverens `_kanonisk`: nøglesorteret, uden mellemrum. */
export function kanonisk(v: unknown): string {
  if (Array.isArray(v)) return `[${v.map(kanonisk).join(',')}]`
  if (v && typeof v === 'object') {
    const o = v as Record<string, unknown>
    return `{${Object.keys(o).filter((k) => o[k] !== undefined).sort(efterKodepunkt)
      .map((k) => `${JSON.stringify(k)}:${kanonisk(o[k])}`).join(',')}}`
  }
  return JSON.stringify(v) ?? 'null'
}

/** Nøglen klienten tæller identiske noder med, når den finder `ordinal`. */
export const nodeNoegle = (sti: Array<string | number>, tool: string, args: unknown) => kanonisk([sti, tool, args])

/** Manifestets post for præcis den viste node. Flertydigt match er intet match. */
function findHandling(actions: unknown[], request: DeferredToolRequest): ManifestHandling | undefined {
  const oensket = kanonisk(request.arguments)
  const node = request.node
  const fund = actions.filter((item): item is ManifestHandling => {
    if (!item || typeof item !== 'object') return false
    const c = item as Partial<ManifestHandling>
    return typeof c.id === 'string' && /^[a-f0-9]{64}$/.test(c.id)
      && c.tool === request.tool && kanonisk(c.arguments) === oensket
      && (!node || kanonisk(c.sti) === kanonisk(node.sti))
      && (node?.ordinal === undefined || c.ordinal === node.ordinal)
  })
  return fund.length === 1 ? fund[0] : undefined
}

export type DeferredToolUdfald =
  | { status: 'delivered'; retryable: false; result: unknown; address: DeferredTurnAddress }
  | { status: 'failed'; retryable: boolean; kode: FladeFejlKode; besked: string; address: DeferredTurnAddress }

/** Én sætning Bjørn kan læse, pr. fejlkode.
 *
 *  Bevidst uden «prøv igen» og uden undskyldninger: fladen skal sige hvad der
 *  er i vejen, ikke hvad nogen føler om det. */
export function beskrivUdfald(u: FladeUdfald): string {
  if (u.status === 'delivered') return ''
  switch (u.kode) {
    case 'component_unavailable':
      return 'kan ikke sende herfra'
    case 'empty_action':
      return 'handlingen var tom'
    case 'tool_failed':
      return 'kunne ikke sende'
    case 'invalid_tool_result':
      return 'svaret kunne ikke bruges'
    case 'stale_revision':
      return 'kan allerede være udført — tjek før du trykker igen'
    case 'unknown_outcome':
      return 'udfaldet er ukendt — handlingen kan være udført'
    case 'outcome_unknown':
      return 'handlingens udfald er ukendt'
  }
}

/** Normalisér hvad en provider returnerede.
 *
 *  Providerne er ældre end udfaldet, så de kan stadig returnere `undefined`
 *  (den gamle `void`-kontrakt). Vi opgraderer IKKE en tavs retur til
 *  `delivered`: så ville en provider der glemte at svare se ud som en succes.
 *  En manglende retur er præcis `component_unavailable` — der kom intet svar,
 *  så vi ved ikke om nogen lyttede. */
export function normalisérUdfald(ret: unknown): FladeUdfald {
  if (ret && typeof ret === 'object' && 'status' in ret) {
    const r = ret as { status?: unknown; kode?: unknown; code?: unknown; besked?: unknown; message?: unknown; retryable?: unknown }
    if (r.status === 'delivered') return { status: 'delivered', retryable: false }
    if (r.status === 'failed') {
      const kode = r.kode ?? r.code
      const gyldig: FladeFejlKode[] = ['component_unavailable', 'empty_action', 'tool_failed', 'invalid_tool_result', 'stale_revision', 'unknown_outcome', 'outcome_unknown']
      return {
        status: 'failed',
        kode: gyldig.includes(kode as FladeFejlKode) ? (kode as FladeFejlKode) : 'tool_failed',
        besked: typeof r.besked === 'string' ? r.besked : (typeof r.message === 'string' ? r.message : ''),
        retryable: r.retryable === true,
      }
    }
  }
  return { status: 'failed', kode: 'component_unavailable', besked: '', retryable: false }
}

// <intentlager>
const intentLager = {
  hent: (k: string): Promise<string | null> => SecureStore.getItemAsync(k),
  gem: (k: string, v: string): Promise<void> => SecureStore.setItemAsync(k, v),
  slet: (k: string): Promise<void> => SecureStore.deleteItemAsync(k),
  nytId: (): string => Crypto.randomUUID(),
}
// </intentlager>

type DeferredFetchConfig = { apiBaseUrl: string; authToken: string | null }
type DeferredOptions = {
  fetcher?: typeof fetch
  wait?: (ms: number) => Promise<void>
}

const vent = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))

const igangvaerende = new Map<string, Promise<DeferredToolUdfald>>()

/** Samtidige tryk på samme verificerede node deler ét kald. */
export function udførDeferredTool(
  config: DeferredFetchConfig,
  request: DeferredToolRequest,
  options: DeferredOptions = {},
): Promise<DeferredToolUdfald> {
  return udførEnDeferredTool(config, request, options)
}

async function udførEnDeferredTool(
  config: DeferredFetchConfig,
  request: DeferredToolRequest,
  options: DeferredOptions,
): Promise<DeferredToolUdfald> {
  const fetcher = options.fetcher ?? fetch
  const wait = options.wait ?? vent
  let manifest: { id: string; pilot: boolean } | null = null
  try {
    const response = await fetcher(new URL('/chat/flade/action-manifest', config.apiBaseUrl), {
      method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${config.authToken ?? ''}` },
      body: JSON.stringify(request.address),
    })
    const raw = await response.json() as { id?: unknown; mode?: unknown; actions?: unknown }
    if (!response.ok) throw new Error('Fladens handling er ikke tilgængelig.')
    if (raw.mode === 'standard') {
      if (!Array.isArray(raw.actions)) throw new Error('Ugyldigt standard-manifest')
      const action = findHandling(raw.actions, request)
      if (!action) throw new Error('Handlingen findes ikke entydigt i standard-manifestet')
      manifest = { id: action.id, pilot: false }
    } else {
      if (raw.mode !== 'pilot') throw new Error('Ukendt manifest-tilstand')
      if (typeof raw.id !== 'string' || !/^[a-f0-9]{64}$/.test(raw.id)) throw new Error('Ugyldigt manifest')
      manifest = { id: raw.id, pilot: true }
    }
  } catch {
    return { status: 'failed', kode: 'component_unavailable', retryable: false,
      besked: 'Fladens handling er ikke tilgængelig.', address: request.address }
  }
  const key = JSON.stringify([config.apiBaseUrl, config.authToken, request.address, manifest.id, request.tool, request.arguments])
  const existing = igangvaerende.get(key)
  if (existing) return existing
  const work = sendDeferred(config, request, fetcher, wait, manifest).finally(() => igangvaerende.delete(key))
  igangvaerende.set(key, work)
  return work
}

async function sendDeferred(
  config: DeferredFetchConfig,
  request: DeferredToolRequest,
  fetcher: typeof fetch,
  wait: (ms: number) => Promise<void>,
  manifest: { id: string; pilot: boolean },
): Promise<DeferredToolUdfald> {
  const intentKey = manifest.pilot ? `jarvis-flade-intent-${manifest.id}` : ''
  let actionId = ''
  if (manifest.pilot) {
    try {
      actionId = (await intentLager.hent(intentKey)) || intentLager.nytId()
      await intentLager.gem(intentKey, actionId)
    } catch {
      return { status: 'failed', kode: 'component_unavailable', retryable: false,
        besked: 'Handlingen kan ikke sikres på denne enhed.', address: request.address }
    }
  }
  const releaseIntent = async () => {
    try { if (manifest.pilot && (await intentLager.hent(intentKey)) === actionId) await intentLager.slet(intentKey) } catch { /* Fail closed. */ }
  }
  let sti = '/chat/flade/deferred-turn'
  let body: unknown = {
    tool: request.tool, arguments: request.arguments, ...(manifest.pilot ? { actionId } : {}),
    address: { ...request.address, widgetInstanceId: manifest.id },
  }
  for (let forsøg = 0; forsøg < 400; forsøg += 1) {
    let response: Response
    try {
      response = await fetcher(new URL(sti, config.apiBaseUrl), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${config.authToken ?? ''}`,
        },
        body: JSON.stringify(body),
      })
    } catch (fejl) {
      return {
        status: 'failed', kode: manifest.pilot ? 'outcome_unknown' : 'tool_failed', retryable: !manifest.pilot,
        besked: String((fejl as Error)?.message || fejl), address: request.address,
      }
    }
    let raw: Record<string, unknown>
    try {
      raw = await response.json() as Record<string, unknown>
    } catch {
      return {
        status: 'failed', kode: manifest.pilot ? 'outcome_unknown' : 'invalid_tool_result', retryable: false,
        besked: 'Serverens svar kunne ikke aflæses.', address: request.address,
      }
    }
    if (!response.ok) {
      return {
        status: 'failed', kode: response.status >= 500 && manifest.pilot ? 'outcome_unknown' : 'tool_failed', retryable: !manifest.pilot && response.status >= 500,
        besked: String(raw.detail || `HTTP ${response.status}`), address: request.address,
      }
    }
    if (raw.status === 'approval_required' && typeof raw.approvalId === 'string') {
      sti = '/chat/flade/deferred-turn/status'
      body = { address: raw.address ?? request.address, approvalId: raw.approvalId }
      await wait(750)
      continue
    }
    const address = (raw.address && typeof raw.address === 'object'
      ? raw.address : request.address) as DeferredTurnAddress
    if (raw.status === 'delivered' && 'result' in raw) {
      await releaseIntent()
      return { status: 'delivered', retryable: false, result: raw.result, address }
    }
    if (raw.status === 'recorded' && (raw.outcome === 'delivered' || raw.outcome === 'failed')) await releaseIntent()
    if (raw.status === 'failed') await releaseIntent()
    if (raw.status === 'unknown' || raw.status === 'recorded') {
      return { status: 'failed', kode: 'outcome_unknown', retryable: false,
        besked: String(raw.message || 'Handlingens udfald er ukendt.'), address }
    }
    const normal = normalisérUdfald(raw.status === 'unknown'
      ? { status: 'failed', kode: 'unknown_outcome', besked: raw.message } : raw)
    if (normal.status === 'failed') return { ...normal, address }
    return {
      status: 'failed', kode: 'invalid_tool_result', retryable: false,
      besked: 'Serverens udfald manglede et resultat.', address,
    }
  }
  return {
    status: 'failed', kode: 'outcome_unknown', retryable: false,
    besked: 'Godkendelsen udløb uden svar.', address: request.address,
  }
}
