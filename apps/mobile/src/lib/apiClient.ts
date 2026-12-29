import type { AccountProfile, ApiConfig, ChatMessage, ChatSession, Connector, ModelOption, VisibleProvider, WhoAmI } from './types'
import * as Application from 'expo-application'

export type ApiErrorKind = 'network' | 'auth' | 'rate_limit' | 'server' | 'unknown'

export class ApiError extends Error {
  constructor(
    public kind: ApiErrorKind,
    message: string,
    public statusCode: number | null = null
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

interface FetchOptions {
  signal?: AbortSignal
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  body?: unknown
  /** Sendes som If-None-Match. Svarer serveren 304, returneres IKKE_AENDRET. */
  ifNoneMatch?: string
  /** Kaldes med svarets ETag (eller null) ved et 2xx-svar. */
  paaEtag?: (etag: string | null) => void
}

/** apiFetch' svar på et 304 — kun muligt når kalderen selv sendte ifNoneMatch. */
export const IKKE_AENDRET = Symbol('ikke-aendret')

/** Serverens egen forklaring, ellers statuskoden. Kaster aldrig. */
async function _forklaring(response: Response): Promise<string> {
  try {
    const krop = await response.json()
    const d = (krop as { detail?: unknown })?.detail
    if (typeof d === 'string' && d.trim()) return d.trim()
    if (Array.isArray(d) && d.length > 0) return String((d[0] as { msg?: string })?.msg ?? d[0])
  } catch {
    // ikke JSON, tom krop, eller allerede laest — statuskoden maa raekke
  }
  return `HTTP ${response.status}`
}

/**
 * Fortæl serveren hvilken udgave der kører.
 *
 * 28/9-2026 gik der en time med at afgøre om telefonen kørte 218 eller 219.
 * Manifestet sagde hvad der var UDGIVET; ingen kunne sige hvad der var
 * INSTALLERET. Appen ved det selv — den skal bare sige det.
 *
 * `nativeBuildVersion` er versionCode, det tal auto-updateren sammenligner på,
 * og derfor det der faktisk afgør sagen. Kaster aldrig: et manglende hoved må
 * ikke kunne vælte et kald.
 */
export function klientHoveder(): Record<string, string> {
  try {
    const navn = String(Application.nativeApplicationVersion ?? '').trim()
    const kode = String(Application.nativeBuildVersion ?? '').trim()
    if (!navn && !kode) return {}
    return {
      'X-Jarvis-Klient': 'mobile',
      'X-Jarvis-Klientversion': kode ? `${navn || '?'} (${kode})` : navn,
    }
  } catch {
    return {}
  }
}

/** Hvad serveren siger om en opgivet eller genoptaget koersel. */
export type GenoptagelsesVarsel = {
  task_id: string
  run_id: string
  state: string
  reason: string
  recovery_attempt: number
  recovery_limit: number
  checkpoint_summary: string
  notice: { reason: string; message: string; continuing: boolean }
}

/**
 * Er der noget at genoptage for denne samtale? `null` naar der ikke er.
 *
 * EGET kald og ikke `apiFetch`, fordi ruten svarer **204 uden krop** naar der
 * intet er — og det er det normale svar. `apiFetch` slutter med
 * `response.json()`, som paa en tom krop kaster og bliver til en netvaerksfejl.
 * Saa ville «ingenting at fortaelle» ligne «kunne ikke spoerge».
 */
export async function hentGenoptagelsesVarsel(
  config: ApiConfig, sessionId: string,
): Promise<GenoptagelsesVarsel | null> {
  const id = String(sessionId || '').trim()
  if (!id) return null
  const url = new URL(
    `/chat/sessions/${encodeURIComponent(id)}/recovery`, config.apiBaseUrl,
  ).toString()
  const res = await fetch(url, {
    headers: {
      Accept: 'application/json',
      ...klientHoveder(),
      Authorization: `Bearer ${config.authToken}`,
    },
  })
  if (res.status === 204) return null
  if (!res.ok) throw new ApiError('unknown', `HTTP ${res.status}`, res.status)
  const data = (await res.json()) as GenoptagelsesVarsel | null
  return data && data.notice ? data : null
}

export async function apiFetch<T>(
  config: ApiConfig,
  path: string,
  options: FetchOptions = {}
): Promise<T> {
  const url = new URL(path, config.apiBaseUrl).toString()
  // En hængende startskærm må ikke optage alle telefonens HTTP-forbindelser.
  // Afbryd kun periodiske læsninger, aldrig skrivninger eller aktive svar.
  const poll = path === '/notifikationer' || path === '/companion/weather' || path === '/companion/gmail/important'
  const controller = poll ? new AbortController() : null
  const cancelPoll = () => controller?.abort()
  const deadline = controller && setTimeout(cancelPoll, 20000)
  const signal = controller?.signal ?? options.signal
  if (controller && options.signal) {
    if (options.signal.aborted) cancelPoll()
    else options.signal.addEventListener('abort', cancelPoll)
  }
  try {
    const response = await fetch(url, {
      ...(signal && { signal }),
      method: options.method ?? 'GET',
      headers: {
        Accept: 'application/json',
        ...(options.body === undefined ? {} : { 'Content-Type': 'application/json' }),
        ...(options.ifNoneMatch ? { 'If-None-Match': options.ifNoneMatch } : {}),
        ...klientHoveder(),
        Authorization: `Bearer ${config.authToken}`
      },
      body: options.body === undefined ? undefined : JSON.stringify(options.body)
    })

    if (response.status === 401 || response.status === 403) {
      throw new ApiError('auth', `HTTP ${response.status}`, response.status)
    }

    if (response.status === 429) {
      throw new ApiError('rate_limit', 'Rate-limited', response.status)
    }

    if (response.status === 304 && options.ifNoneMatch) {
      return IKKE_AENDRET as unknown as T
    }

    if (response.status >= 500) {
      throw new ApiError('server', `HTTP ${response.status}`, response.status)
    }

    if (!response.ok) {
      // Serveren FORKLARER hvad der gik galt — FastAPI svarer med
      // {"detail": "..."} — men kroppen blev aldrig laest, saa brugeren fik
      // et tal. Set live: en godkendelse afvist som «stale and must be
      // recreated» viste sig som «HTTP 409» paa telefonen.
      // Best-effort: kan kroppen ikke laeses, falder vi tilbage til koden.
      throw new ApiError('unknown', await _forklaring(response), response.status)
    }

    options.paaEtag?.(response.headers?.get?.('etag') ?? null)
    return (await response.json()) as T
  } catch (error) {
    if (error instanceof ApiError) {
      throw error
    }

    throw new ApiError('network', error instanceof Error ? error.message : 'Network error')
  } finally {
    if (deadline != null) clearTimeout(deadline)
    if (controller) options.signal?.removeEventListener('abort', cancelPoll)
  }
}

/** Kort fælles svar på whoami — og ÉT kald når flere spørger samtidig.
 *
 *  Målt 20/9-2026: telefonen hentede `/api/whoami` 1.192 gange i timen, cirka
 *  hvert 3. sekund. Ikke fordi nogen poller så hurtigt — `useConnectivity`
 *  pinger hvert 15. s — men fordi fem kopier af den kørte samtidig (ChatScreen,
 *  SettingsScreen, forbindelses-tjek). Identiteten skifter ikke på tre
 *  sekunder, så de deler nu svaret. Forbindelses-tjekket mærker det ikke: et
 *  netværkstab kommer fra NetInfo med det samme, og en fejl caches ALDRIG. */
const WHOAMI_TTL_MS = 10_000
let whoamiSvar: { ved: number; noegle: string; svar: WhoAmI } | null = null
let whoamiUndervejs: { noegle: string; p: Promise<WhoAmI> } | null = null

export function _nulstilWhoamiCache(): void {
  whoamiSvar = null
  whoamiUndervejs = null
}

export async function whoami(config: ApiConfig): Promise<WhoAmI> {
  const noegle = `${config.apiBaseUrl}|${config.authToken}`
  const nu = Date.now()
  if (whoamiSvar && whoamiSvar.noegle === noegle && nu - whoamiSvar.ved < WHOAMI_TTL_MS) {
    return whoamiSvar.svar
  }
  if (whoamiUndervejs && whoamiUndervejs.noegle === noegle) return whoamiUndervejs.p

  const p = _hentWhoami(config)
    .then((svar) => {
      whoamiSvar = { ved: Date.now(), noegle, svar }
      return svar
    })
    .finally(() => {
      if (whoamiUndervejs?.p === p) whoamiUndervejs = null
    })
  whoamiUndervejs = { noegle, p }
  return p
}

async function _hentWhoami(config: ApiConfig): Promise<WhoAmI> {
  const raw = await apiFetch<{
    user_id?: string
    user_display_name?: string
    display_name?: string
    role?: string
  }>(config, '/api/whoami')

  return {
    user_id: raw.user_id ?? '',
    display_name: raw.display_name ?? raw.user_display_name ?? 'Bruger',
    role: raw.role === 'owner' || raw.role === 'member' || raw.role === 'guest' ? raw.role : 'guest'
  }
}

/**
 * Sessionerne — valgfrit kun den ene slags.
 *
 * `kind` UDELADT betyder ALT, ikke «chat». Serveren har samme regel, og de to
 * skal være enige: en klient der beder om alt, og en server der leverer chat,
 * ville vise en tom liste for én af fladerne uden at nogen af dem tog fejl.
 */
export async function listSessions(
  config: ApiConfig, kind?: 'chat' | 'code',
): Promise<ChatSession[]> {
  const sti = kind ? `/chat/sessions?kind=${encodeURIComponent(kind)}` : '/chat/sessions'
  const raw = await apiFetch<{ items?: ChatSession[]; sessions?: ChatSession[] } | ChatSession[]>(
    config,
    sti
  )

  if (Array.isArray(raw)) {
    return raw
  }

  return raw.items ?? raw.sessions ?? []
}

export async function createSession(
  config: ApiConfig,
  title = 'Ny samtale',
  kind: 'chat' | 'code' = 'chat'
): Promise<ChatSession> {
  const raw = await apiFetch<{ session?: ChatSession } | ChatSession>(config, '/chat/sessions', {
    method: 'POST',
    body: { title, kind }
  })

  if ('session' in raw && raw.session) {
    return raw.session
  }

  return raw as ChatSession
}

type SessionSvar = { session: ChatSession & { messages?: ChatMessage[] } }

// Keep up to two histories for the current authenticated config. Switching
// still requires a server response (access and Desk sharing precede 304).
type History = { etag: string; svar: SessionSvar; recent: boolean }
let histories = new WeakMap<ApiConfig, Map<string, History>>()

export function _nulstilSessionCache(): void {
  histories = new WeakMap()
}

export async function getSession(
  config: ApiConfig,
  sessionId: string,
  recent = false
): Promise<{ session: ChatSession; messages: ChatMessage[]; uaendret: boolean }> {
  const cache = histories.get(config) ?? new Map<string, History>()
  histories.set(config, cache)
  const entry = cache.get(sessionId)
  const kendt = entry?.recent === recent ? entry : undefined
  let etag: string | null = null
  const raw = await apiFetch<SessionSvar | typeof IKKE_AENDRET>(
    config,
    `/chat/sessions/${encodeURIComponent(sessionId)}${recent ? '?history=recent' : ''}`,
    { ifNoneMatch: kendt?.etag, paaEtag: (e) => { etag = e } }
  ).catch((error) => {
    if ([401, 403, 404].includes(error?.statusCode)) {
      cache.delete(sessionId)
    }
    throw error
  })

  if (raw === IKKE_AENDRET && kendt && cache.get(sessionId) === kendt) {
    cache.delete(sessionId)
    cache.set(sessionId, kendt)
    return { session: kendt.svar.session, messages: kendt.svar.session.messages ?? [], uaendret: true }
  }
  const svar = raw as SessionSvar
  if (raw === IKKE_AENDRET || svar.session?.id !== sessionId) throw new Error('Session selection superseded')
  cache.delete(sessionId)
  if (etag) {
    cache.set(sessionId, { etag, svar, recent })
    if (cache.size > 2) cache.delete(cache.keys().next().value!)
  }

  return {
    session: svar.session,
    messages: svar.session.messages ?? [],
    uaendret: false
  }
}

/** Freshly authorized routine output, without the broad session-history route. */
export type RoutineUpdates = { mode: 'legacy' | 'scoped'; messages: ChatMessage[] }
export async function getRoutineUpdates(config: ApiConfig, sessionId: string): Promise<RoutineUpdates> {
  const value = await apiFetch<unknown>(config, `/chat/sessions/${encodeURIComponent(sessionId)}/routine-updates`)
  if (!value || typeof value !== 'object') throw new Error('Ugyldigt rutinesvar')
  const data = value as { mode?: unknown; messages?: unknown }
  if ((data.mode !== 'scoped' && data.mode !== 'legacy') || Object.keys(data).some((key) => key !== 'mode' && key !== 'messages') || !Array.isArray(data.messages) || !data.messages.every((item) =>
    item && typeof item === 'object' && typeof item.id === 'string' && item.role === 'assistant'
    && typeof item.content === 'string' && typeof item.created_at === 'string'
    && (item.run_id === undefined || typeof item.run_id === 'string')
    && Object.keys(item).every((key) => ['id', 'role', 'content', 'created_at', 'run_id'].includes(key)))) {
    throw new Error('Ugyldigt rutinesvar')
  }
  return { mode: data.mode, messages: data.messages }
}

/** Den FULDE tankestrøm bag ét svar — dovent, kun når nogen beder om den.
 *
 *  Tænke-blokken i sessionen bærer kun HALEN (de sidste 4.000 tegn), fordi
 *  `getSession` sender hele sessionen ved hvert poll. Denne henter resten for
 *  ÉN besked, i det øjeblik en avanceret bruger folder linjen ud. Er
 *  præferencen ikke slået til, kaldes den aldrig.
 */
export async function getMessageReasoning(
  config: ApiConfig,
  messageId: string
): Promise<string> {
  const raw = await apiFetch<{ reasoning?: string }>(
    config,
    `/chat/messages/${encodeURIComponent(messageId)}/reasoning`
  )
  return raw.reasoning ?? ''
}

export async function cancelRun(config: ApiConfig, runId: string): Promise<void> {
  await apiFetch(config, `/chat/runs/${encodeURIComponent(runId)}/cancel`, {
    method: 'POST'
  })
}
export async function cancelRunById(config: ApiConfig, runId: string): Promise<void> {
  await cancelRun(config, runId)
}

export async function steerRun(config: ApiConfig, runId: string, content: string, key?: string): Promise<void> {
  const receipt = await apiFetch<{ ok: boolean; queued: boolean; run_id: string }>(config, `/chat/runs/${encodeURIComponent(runId)}/steer`, {
    method: 'POST',
    body: { content, idempotency_key: key }
  })
  if (receipt?.ok !== true || receipt.queued !== true || receipt.run_id !== runId) {
    throw new Error('Der mangler en kvittering fra den aktive tur.')
  }
}

/** Sessioner med et aktivt run lige nu (server-side). Bruges til at vise
 * "arbejder" og forhindre at man sender ind i et kørende svar (= nudge-swallow). */
/** Omdoeb en samtale. Serveren svarer med hele sessionen. */
export async function renameSession(
  config: ApiConfig, sessionId: string, title: string,
): Promise<void> {
  await apiFetch(config, `/chat/sessions/${encodeURIComponent(sessionId)}/rename`, {
    method: 'PUT',
    // `apiFetch` stringifyer selv. Med JSON.stringify her fik serveren en
    // STRENG og svarede 422 — omdøb virkede aldrig (målt 19/9-2026).
    body: { title },
  })
}

/** Slet en samtale. Uigenkaldeligt — kalderen spoerger foerst. */
export async function deleteSession(config: ApiConfig, sessionId: string): Promise<void> {
  await apiFetch(config, `/chat/sessions/${encodeURIComponent(sessionId)}`, {
    method: 'DELETE',
  })
}

/**
 * Fastgoer eller arkivér.
 *
 * Kun de felter man vil aendre sendes med: `undefined` betyder «roer ikke», og
 * serveren skelner. Ellers ville et kald der kun vil arkivere ogsaa frigoere
 * en fastgjort samtale.
 */
export async function setSessionFlags(
  config: ApiConfig, sessionId: string,
  flags: { pinned?: boolean; archived?: boolean },
): Promise<void> {
  await apiFetch(config, `/chat/sessions/${encodeURIComponent(sessionId)}/flags`, {
    method: 'PATCH',
    // Samme fejl som omdøb: dobbelt-kodet → 422, fastgør/arkivér virkede aldrig.
    body: flags,
  })
}

/**
 * Spol samtalen tilbage til en af dine beskeder (Claude Desktop §8): den og
 * alt efter den fjernes — men arkiveres, ikke slettes — og teksten kommer
 * tilbage til skrivefeltet. Fortryd virker indtil næste besked.
 */
export async function spolTilbage(
  config: ApiConfig, sessionId: string, messageId: string,
): Promise<{ rewind_id: string; fjernet: number; tekst: string }> {
  return apiFetch(config, `/chat/sessions/${encodeURIComponent(sessionId)}/rewind`, {
    method: 'POST', body: { message_id: messageId },
  })
}

export async function fortrydTilbagespoling(config: ApiConfig, sessionId: string, rewindId: string): Promise<void> {
  await apiFetch(config, `/chat/sessions/${encodeURIComponent(sessionId)}/rewind/${encodeURIComponent(rewindId)}/undo`, {
    method: 'POST',
  })
}

/**
 * Må DENNE telefon bruge code mode? (enheds-reglen, 19/9-2026). Læst fra
 * /api/auth/enheder. Kaster ikke — et svar der ikke kom, er «ved ikke».
 */
export async function hentKodeAdgang(config: ApiConfig): Promise<{ kraevAktivt: boolean; kodeTilladt: boolean } | null> {
  try {
    const r = await apiFetch<{ kraev_aktivt?: boolean; denne?: { kode_tilladt?: boolean } }>(config, '/api/auth/enheder')
    return { kraevAktivt: !!r.kraev_aktivt, kodeTilladt: r.denne?.kode_tilladt !== false }
  } catch {
    return null
  }
}

/** Et ventende godkendelses-kort for MIG — uanset hvilken samtale.
 *
 *  ## Hvorfor mobilen spørger selv nu (20/9-2026)
 *
 *  Kortet nåede KUN den enhed der tilfældigvis streamede kørslen i det
 *  øjeblik det blev lavet: mobilen læste `approval_request` ud af streamen og
 *  havde ingen anden vej. Bjørn samme aften: «jeg måtte tænde testtelefonen
 *  for at få det kort som hverken desk eller min egen mobil viste».
 *
 *  Testtelefonen var den enhed der var hægtet på den samtale. Hans egen var
 *  det ikke, og så fandtes kortet ikke for den. Et kort hører til en EJER.
 */
export async function hentVentendeGodkendelse(
  config: ApiConfig,
): Promise<{ approvalId: string; tool: string; detail: string; sessionId: string } | null> {
  try {
    const r = await apiFetch<{ approval?: { approval_id?: string; tool?: string; arguments?: Record<string, unknown>; session_id?: string } | null }>(
      config, '/chat/approvals/pending',
    )
    const a = r?.approval
    if (!a?.approval_id) return null
    const arg = a.arguments || {}
    const detail = String(arg.command ?? arg.path ?? arg.file_path ?? '').slice(0, 140)
    return {
      approvalId: a.approval_id, tool: a.tool || 'tool', detail,
      sessionId: String(a.session_id || ''),
    }
  } catch {
    return null   // intet kort er et gyldigt svar; en fejl må ikke vise et falsk
  }
}

export async function getActiveRuns(config: ApiConfig): Promise<string[]> {
  const data = await apiFetch<{ session_ids?: string[] }>(config, '/chat/active-runs')
  return data.session_ids ?? []
}

/** Ét kald inde i en underagent. Formen serveren svarer med. */
export interface AgentKald {
  tool_name?: string
  arguments_json?: string
  status?: string
}

/**
 * Underagentens EGNE kald.
 *
 * `scout_agent` svarer med agentens id, og dens egne kald ligger bag
 * `/mc/agents/{id}/tool-calls`. Uden dette endepunkt stod rækken med et resumé
 * mens agentens arbejde lå uudforsket — samme hul desk lukkede med sin
 * `Underagent`-krop. Hentes FØRST når rækken foldes ud, så en lang tråd med
 * spejdere ikke fyrer et kald af ved indlæsning.
 */
export async function hentAgentKald(config: ApiConfig, agentId: string): Promise<AgentKald[]> {
  const data = await apiFetch<{ tool_calls?: AgentKald[] }>(
    config, `/mc/agents/${encodeURIComponent(agentId)}/tool-calls`,
  )
  return data.tool_calls ?? []
}

/** Kortlivet signeret link til én udgivet fil (`POST /files/link`, samme som desk).
 *  `/files/…` kræver Authorization, og `Linking.openURL` kan ikke bære en header. */
export async function hentSigneretFilLink(config: ApiConfig, filnavn: string): Promise<string> {
  const r = await apiFetch<{ url?: string }>(config, '/files/link', {
    method: 'POST', body: { filename: filnavn },
  })
  const sti = String(r?.url || '').trim()
  if (!sti) throw new ApiError('unknown', 'serveren gav intet link', null)
  return new URL(sti, config.apiBaseUrl).toString()
}

export interface ActiveRunSnapshot {
  sessionId: string
  runId: string
  status: string
  researchRunId?: string
  researchStatus?: string
  researchTier?: string
}

export async function getActiveRunSnapshot(config: ApiConfig): Promise<ActiveRunSnapshot[]> {
  const data = await apiFetch<{
    sessions?: {
      session_id?: string; run_id?: string; status?: string
      research_run_id?: string; research_status?: string; research_tier?: string
    }[]
  }>(config, '/chat/active-runs')
  return (data.sessions ?? []).map((item) => ({
    sessionId: String(item.session_id ?? ''),
    runId: String(item.run_id ?? ''),
    status: String(item.status ?? 'working'),
    researchRunId: item.research_run_id ? String(item.research_run_id) : undefined,
    researchStatus: item.research_status ? String(item.research_status) : undefined,
    researchTier: item.research_tier ? String(item.research_tier) : undefined,
  })).filter((item) => item.sessionId)
}

export interface PresenceDebugDevice {
  device_key: string
  platform: string
  foreground: boolean
  awake: boolean
  network: string
  device_name?: string
  active_session_id?: string
  battery_saver?: boolean
  ping_age_s?: number
  interaction_age_s?: number
  location?: unknown
}

export interface PresenceDebugSnapshot {
  devices: PresenceDebugDevice[]
  ranked: { device_key: string; platform: string; score: number; via: string }[]
  summary: string
}

export async function getPresenceDebug(config: ApiConfig): Promise<PresenceDebugSnapshot> {
  return apiFetch<PresenceDebugSnapshot>(config, '/presence/debug')
}

/** Afbryd det run der kører for en session (når appen ikke selv streamer det,
 * fx efter baggrund hvor serveren stadig arbejder). */
export async function cancelActiveRun(config: ApiConfig, sessionId: string): Promise<void> {
  await apiFetch(config, `/chat/sessions/${encodeURIComponent(sessionId)}/cancel-active`, {
    method: 'POST'
  })
}

export async function approveTool(config: ApiConfig, approvalId: string): Promise<void> {
  await apiFetch(config, `/chat/approvals/${encodeURIComponent(approvalId)}/approve`, {
    method: 'POST'
  })
}

export async function denyTool(config: ApiConfig, approvalId: string): Promise<void> {
  await apiFetch(config, `/chat/approvals/${encodeURIComponent(approvalId)}/deny`, {
    method: 'POST'
  })
}

export interface UploadedAttachment {
  id: string
}

/** Upload et billede (multipart) til en session → attachment_id.
 *  Bruger expo-file-system uploadAsync (robust multipart-fil-upload) i stedet
 *  for RN FormData+fetch, som fejler tavst klient-side på Android — requesten
 *  nåede aldrig serveren. Dynamisk import så native-modulet ikke loades i tests. */
export async function uploadAttachment(
  config: ApiConfig,
  sessionId: string,
  photo: { uri: string; name: string; mime: string },
  onProgress?: (percent: number) => void
): Promise<UploadedAttachment> {
  const FS = await import('expo-file-system/legacy')
  const url = new URL('/attachments/upload', config.apiBaseUrl).toString()
  const options: Parameters<typeof FS.uploadAsync>[2] = {
    httpMethod: 'POST' as const,
    uploadType: FS.FileSystemUploadType.MULTIPART,
    fieldName: 'file',
    mimeType: photo.mime,
    parameters: { session_id: sessionId },
    headers: { Accept: 'application/json', Authorization: `Bearer ${config.authToken}` }
  }
  const createUploadTask = (FS as typeof FS & {
    createUploadTask?: (
      url: string,
      fileUri: string,
      options: Parameters<typeof FS.uploadAsync>[2],
      callback: (data: { totalBytesSent?: number; totalBytesExpectedToSend?: number }) => void
    ) => { uploadAsync: () => Promise<{ status: number; body: string } | null | undefined> }
  }).createUploadTask
  const res = createUploadTask && onProgress
    ? await createUploadTask(url, photo.uri, options, (data) => {
        const total = Number(data.totalBytesExpectedToSend ?? 0)
        const sent = Number(data.totalBytesSent ?? 0)
        if (total > 0) onProgress(Math.max(1, Math.min(99, Math.round((sent / total) * 100))))
      }).uploadAsync()
    : await FS.uploadAsync(url, photo.uri, options)
  if (!res) {
    throw new ApiError('network', 'Upload blev afbrudt')
  }
  if (res.status >= 400) {
    throw new ApiError(res.status === 401 ? 'auth' : 'server', `HTTP ${res.status}: ${(res.body || '').slice(0, 160)}`, res.status)
  }
  try {
    return JSON.parse(res.body) as UploadedAttachment
  } catch {
    throw new ApiError('server', 'Ugyldigt upload-svar')
  }
}

export async function getAccountMe(config: ApiConfig): Promise<AccountProfile> {
  return apiFetch<AccountProfile>(config, '/account/me')
}

export async function setAccountLanguage(config: ApiConfig, language: string): Promise<void> {
  await apiFetch(config, '/account/language', { method: 'PATCH', body: { language } })
}

/**
 * Kort model-navn til vælgeren — desks regel, ord for ord.
 *
 * «deepseek-v4-flash» fylder for meget ved siden af diktafonen. Desk viser
 * «V4 Flash»: provider-præfikset væk, V-tallet i versal, bindestreger blevet
 * mellemrum. Samme regel her, saa de to flader siger det samme ord om den
 * samme model. Ollama bærer «:cloud» — det er ikke en del af navnet.
 */
export function kortModelNavn(provider: string, model: string): string {
  return provider === 'deepseek'
    ? model
        .replace(/^deepseek-/, '')
        .replace(/(^|-)v(\d+)/g, '$1V$2')
        .replace(/-([a-z])/g, (_, c: string) => ` ${c.toUpperCase()}`)
    : model.replace(':cloud', '')
}

export async function getModelOptions(config: ApiConfig): Promise<ModelOption[]> {
  // Owner-only endpoint; member/guest får 403 → tom liste (skjuler pillen).
  let raw: { providers?: VisibleProvider[] }
  try {
    raw = await apiFetch<{ providers?: VisibleProvider[] }>(config, '/chat/visible-providers')
  } catch {
    return []
  }
  const out: ModelOption[] = []
  for (const p of raw.providers ?? []) {
    for (const model of p.models ?? []) {
      out.push({ provider: p.id, model, label: kortModelNavn(p.id, model) })
    }
  }
  return out
}

export async function listConnectors(config: ApiConfig): Promise<Connector[]> {
  const raw = await apiFetch<{ connectors?: Connector[] }>(config, '/api/connectors')
  return raw.connectors ?? []
}

export async function setConnectorEnabled(
  config: ApiConfig,
  connectorId: string,
  enabled: boolean
): Promise<void> {
  await apiFetch(config, `/api/connectors/${encodeURIComponent(connectorId)}/enabled`, {
    method: 'POST',
    body: { enabled }
  })
}

export async function health(apiBaseUrl: string): Promise<boolean> {
  const url = new URL('/health', apiBaseUrl).toString()
  const response = await fetch(url, {
    headers: {
      Accept: 'application/json'
    }
  })

  return response.ok
}

export interface GoogleLoginStartResult {
  authorize_url?: string
  nonce?: string
  error?: string
}

export interface GoogleLoginResult {
  status: 'pending' | 'ok' | 'error' | 'unknown' | string
  token?: string
  role?: string
  user_id?: string
  error?: string
}

export interface PairRedeemResult {
  status?: string
  token?: string
  user_id?: string
  role?: string
  error?: string
}

/** Indløs en QR-pairing-kode → friskt token. PUBLIC (mobilen har intet token endnu). */
export async function redeemPairingCode(
  apiBaseUrl: string, code: string, enhed: { navn?: string; platform?: string } = {},
): Promise<PairRedeemResult> {
  const url = new URL('/api/auth/pair/redeem', apiBaseUrl).toString()
  // Telefonens navn og platform vises i desk's enhedsliste, hvor den kan
  // fjernes for sig (19/9-2026, Codex' fjernstyring).
  const response = await fetch(url, {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify({ code, navn: enhed.navn ?? '', platform: enhed.platform ?? '' })
  })
  return (await response.json()) as PairRedeemResult
}

export async function googleLoginStart(
  apiBaseUrl: string,
  appId = 'jarvis-mobile'
): Promise<GoogleLoginStartResult> {
  const url = new URL(
    `/api/auth/google/start?app_id=${encodeURIComponent(appId)}`,
    apiBaseUrl
  ).toString()
  const response = await fetch(url)
  return (await response.json()) as GoogleLoginStartResult
}

export async function googleLoginResult(
  apiBaseUrl: string,
  nonce: string
): Promise<GoogleLoginResult> {
  const url = new URL(
    `/api/auth/google/result?nonce=${encodeURIComponent(nonce)}`,
    apiBaseUrl
  ).toString()
  const response = await fetch(url)
  return (await response.json()) as GoogleLoginResult
}

export async function googleLinkStart(config: ApiConfig): Promise<GoogleLoginStartResult> {
  return apiFetch(config, '/api/auth/google/link/start')
}

export interface ContextUsage {
  /** Transcript-fyld siden sidste compaction. Backend-autoritativt. */
  tokens: number
  /** Tallet der komprimeres ved. Nævneren i ringen. */
  compactAt: number
  compacting: boolean
}

/**
 * Hvor fuld er samtalens kontekst?
 *
 * ## Hvorfor den IKKE regnes ud i klienten
 *
 * Desk prøvede det først og fik en ring der skøjtede: den blev fodret af
 * `stream.usage.input + cacheHit`, altså HELE prompten inklusive
 * systemprompten. Den viste derfor et tal der aldrig faldt når compaction
 * fyrede, fordi systemprompten bliver ved med at være der.
 *
 * `/chat/context-usage` svarer med transcript-fyldet siden sidste compaction
 * — tallet der faktisk falder. Den lektie er allerede betalt én gang; den
 * gentages ikke her.
 */
export async function getContextUsage(
  config: ApiConfig, sessionId: string,
): Promise<ContextUsage | null> {
  if (!sessionId) return null
  const data = await apiFetch<{
    tokens?: number; compact_at?: number; effective?: number; compacting?: boolean
  }>(config, `/chat/context-usage?session_id=${encodeURIComponent(sessionId)}`)
  // `effective` FOERST: serveren regner den som min(model_window, compact_at),
  // altsaa den graense der faktisk fyrer. De to er identiske her fordi
  // klienten ikke sender provider/model - men den dag den goer, er `effective`
  // den rigtige, og `compact_at` ville tegne en ring der naaede 80 % og saa
  // blev komprimeret.
  const compactAt = Number(data.effective ?? data.compact_at ?? 0)
  return {
    tokens: Number(data.tokens ?? 0),
    compactAt,
    compacting: Boolean(data.compacting),
  }
}

/**
 * Komprimér samtalen NU frem for at vente på at grænsen nås.
 *
 * Den hører sammen med ringen: ringen fortæller at det snart sker, og det her
 * er den eneste handling ringen inviterer til. Uden den er ringen en advarsel
 * man ikke kan gøre noget ved.
 */
export async function compactNow(
  config: ApiConfig, sessionId: string, focus = '',
): Promise<{ started: boolean; reason?: string }> {
  return apiFetch(config, '/chat/compact-now', {
    method: 'POST',
    body: { session_id: sessionId, focus },
  })
}

export interface GitStatus {
  branch: string
  /** Antal filer med ændringer. «73 filer ændret». */
  dirty: number
  added: number
  removed: number
  isGit: boolean
  repo: string
  /** Maskinen sessionen kører på. I workstation-tilstand dens EGET navn. */
  host: string
  /**
   * Forbindelsen til den maskine.
   *
   * Tre tilstande, ikke to: «broen findes» og «broen svarer» er ikke det
   * samme. En desk der genstarter står registreret et øjeblik endnu, og at
   * kalde det nede ville få prikken til at blinke rødt hver gang nogen
   * genstartede sin app.
   */
  link: 'ok' | 'genforbinder' | 'nede'
}

/**
 * Arbejdstræets tilstand — branch, antal berørte filer og linjer ind/ud.
 *
 * ## Hvad tallene FAKTISK er
 *
 * `git diff --numstat HEAD` på arbejdstræet: det der er ændret og endnu ikke
 * committet. Det er IKKE et regnskab over hvad netop denne samtale har lavet
 * — et sådant findes ikke, og et tal der lod som om det gjorde, ville lyve så
 * snart to ting arbejdede i samme repo.
 *
 * Det er stadig det rigtige tal at vise: når Jarvis er midt i en opgave, er
 * arbejdstræet præcis dét arbejde. Er der committet, står badgen på nul —
 * og det er en sand besked, ikke en tom.
 */
export async function getGitStatus(
  config: ApiConfig, kind = 'container', root = '',
): Promise<GitStatus | null> {
  const qs = new URLSearchParams({ kind, root }).toString()
  const d = await apiFetch<{
    branch?: string; dirty?: number; added?: number; removed?: number
    is_git?: boolean; repo?: string; host?: string; link?: string
  }>(config, `/chat/git-status?${qs}`)
  const link = d.link === 'nede' || d.link === 'genforbinder' ? d.link : 'ok'
  // IKKE null naar det ikke er et git-repo. Forbindelsen og maskinens navn er
  // sande uanset om mappen er versionsstyret, og headeren skal kunne sige
  // «nede» frem for at forsvinde. Foerste udgave returnerede null her, og saa
  // ville en tabt forbindelse ligne at code-fladen slet ikke havde en maskine.
  return {
    branch: String(d.branch || ''),
    dirty: Number(d.dirty || 0),
    added: Number(d.added || 0),
    removed: Number(d.removed || 0),
    isGit: d.is_git === true,
    repo: String(d.repo || ''),
    host: String(d.host || ''),
    link,
  }
}

/**
 * Tommel op/ned på ét svar. Tom streng fortryder.
 *
 * Knappen har hidtil været ren lokal markering — `MessageBubble` sagde det
 * selv: «der er ingen feedback-kanal til serveren endnu, og en knap der lader
 * som om den sender noget, er værre end ingen knap». Det her er kanalen.
 */
export async function sendMessageFeedback(
  config: ApiConfig, messageId: string, vote: 'up' | 'down' | '', sessionId = '',
): Promise<void> {
  await apiFetch(config, `/chat/messages/${encodeURIComponent(messageId)}/feedback`, {
    method: 'POST',
    body: { vote, session_id: sessionId },
  })
}

export type ReactionMap = Record<string, string>

export async function sendMessageReaction(
  config: ApiConfig, messageId: string, reaction: string, sessionId: string, expectedRevision?: number,
): Promise<{ status: string; reaction: string; revision?: number }> {
  return apiFetch(config, `/chat/messages/${encodeURIComponent(messageId)}/reaction`, {
    method: 'POST', body: { reaction, session_id: sessionId, expected_revision: expectedRevision },
  })
}

function kunStrenge(raw: unknown): ReactionMap {
  if (!raw || typeof raw !== 'object') return {}
  return Object.fromEntries(Object.entries(raw).filter((entry): entry is [string, string] => typeof entry[1] === 'string'))
}

/** Egne reaktioner plus revisioner (også for fjernede) til compare-and-set. */
export async function getReactionState(
  config: ApiConfig, sessionId: string,
): Promise<{ reactions: ReactionMap; revisions: Record<string, number> }> {
  const result = await apiFetch<{ reactions?: unknown; revisions?: Record<string, number> }>(
    config, `/chat/sessions/${encodeURIComponent(sessionId)}/reaction-state`,
  )
  return { reactions: kunStrenge(result?.reactions), revisions: { ...(result?.revisions ?? {}) } }
}

/** Jarvis' egne udtryk på brugerens beskeder — kun læsning. */
export async function getAssistantReactions(config: ApiConfig, sessionId: string): Promise<ReactionMap> {
  const result = await apiFetch<{ reactions?: unknown }>(
    config, `/chat/sessions/${encodeURIComponent(sessionId)}/assistant-reactions`,
  )
  return kunStrenge(result?.reactions)
}

export async function getMessageReactionPreference(config: ApiConfig): Promise<boolean> {
  const result = await apiFetch<{ message_reactions_enabled?: unknown }>(config, '/api/chat-flow/preferences')
  return result?.message_reactions_enabled === true
}

/** Notifikations-feeden — samme kontrakt som desk (notifikationerApi.ts).
 *
 *     GET /notifikationer → {"poster": [...], "antal": number}
 *
 * `antal` er antal AABNE poster — alle slags, ikke kun dem der kraever et
 * svar.
 */
export interface Notifikation {
  id: string
  slags: string
  titel: string
  tekst: string
  session_id: string | null
  oprettet: string
  kan_afgoere: boolean
  foraeldet: boolean
}

export async function hentNotifikationer(
  config: ApiConfig,
): Promise<{ poster: Notifikation[]; antal: number }> {
  return apiFetch(config, '/notifikationer')
}

export async function afgoerNotifikation(
  config: ApiConfig, id: string, approved: boolean,
): Promise<{ ok: boolean; fejl: string }> {
  // `apiFetch` stringifyer selv `body` — send et raat objekt, ikke en
  // forstrenget en (dobbelt-kodning var en fejl i planen som desk allerede
  // har rettet).
  return apiFetch(config, `/notifikationer/${encodeURIComponent(id)}/afgoer`, {
    method: 'POST',
    body: { approved },
  })
}

/** Ryd en post der ikke kraever en afgoerelse (fx `release`, `run_done`).
 *  Samme kontrakt som desk's notifikationerApi.ts — kaldes IKKE for en
 *  `foraeldet` post (V4/V1, 22/9-2026): ejeren kunne ikke hydreres, posten
 *  venter stadig, og en lukket raekke kan ikke komme igen gennem dedup'en
 *  paa serveren. */
export async function setNotifikation(config: ApiConfig, id: string): Promise<void> {
  await apiFetch(config, `/notifikationer/${encodeURIComponent(id)}/set`, { method: 'POST' })
}
