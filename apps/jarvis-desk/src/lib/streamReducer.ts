import type { StreamEvent, ContentBlock } from './sseProtocol'
import { erKendtKatalogVersion } from './uiKatalog'
import { aspektFraKald, erMedieVaerktoej, forventetAntal } from './medieVaerktoejer'

const LIVE_TOOL_OUTPUT_MAX_CHARS = 65_536

export type StreamStatus =
  | 'idle' | 'working' | 'interrupted' | 'hung' | 'error' | 'done' | 'reconnecting'

/** Rundens runtime-tid: fødsel (`round_start`) og værktøjernes mekaniske afslutning (`round_complete`). Skrives én gang. */
export interface RundeTid { index: number; startet: number; mekaniskFaerdig?: number }

/**
 * Grund til snapshot-resync (scenarie 44). Tre signaler udløser det ens:
 * revisionshul (`surfaceId`/`forventet`/`modtaget`), serverens `relay_gap`
 * (ring-bufferen har mistet rammer) og `projection_omitted` (en ramme blev
 * udeladt uden bevist proveniens). `taeller` gør gentagelser skelnelige.
 */
export type SnapshotResync =
  | { surfaceId: string; forventet: number; modtaget: number }
  | { kilde: 'relay_gap' | 'projection_omitted'; taeller: number }

/** Næste resync-markering for et serversignal; tæller op så gentagelser udløser igen. */
export function resyncFraServersignal(
  state: { snapshotResync?: SnapshotResync | null },
  kilde: 'relay_gap' | 'projection_omitted',
): SnapshotResync {
  const prev = state.snapshotResync
  const n = prev && 'taeller' in prev ? prev.taeller : 0
  return { kilde, taeller: n + 1 }
}

export interface StreamState {
  /** Private local generation, never supplied by a server event. */
  ackTurn?: string
  /** Runder kendt fra `round_start` (autoritativ identitet), nøglet på `roundKey`. Replay overskriver aldrig. */
  runder?: Record<string, RundeTid>
  /** Den seneste runde runtime har født. */
  aktuelRunde?: string | null
  status: StreamStatus
  activeRunId: string | null
  model: string // den model det aktive/seneste run faktisk bruger (footer)
  provider: string
  lane: string
  blocks: ContentBlock[]
  /**
   * BLOKKENS FØDSELSTÆLLER (26/11-2026, GPT's anden gennemgang).
   *
   * `blokId` blev først bygget som `${activeRunId}:${indeks}`. Men
   * `message_start` kan bære et TOMT run-id, og `system_event(kind='run')`
   * sætter det rigtige bagefter — så en blok der blev født før id'et kendtes,
   * fik `r:0`, og ved replay af samme blok `run-abc:0`. Samme logiske blok, ny
   * React-key, remount midt i turen.
   *
   * Tælleren er monoton og nulstilles aldrig inden for sessionen, så to blokke
   * i to ture heller ikke kolliderer. Identiteten afhænger dermed hverken af
   * run-id, tekst, fase eller position — kun af fødslen. Det er GPT's krav:
   * «Identiteten må aldrig afhænge af tekstindhold, fase eller aktuel
   * position».
   */
  blokTaeller: number
  /** Sidst anvendte revision pr. flade (scan_correction). Bruges til gap-detektion. */
  fladeRevisioner?: Readonly<Record<string, number>>
  /**
   * Sat når et fladepatch ankom med et hul (revision > sidst set + 1). Patchen
   * er IKKE anvendt; forbrugeren skal hente et snapshot (gemt tur) og vise det.
   */
  snapshotResync?: SnapshotResync | null
  provisionalText: string
  provisionalBlockIndex: number | null
  provisionalMissingBlockIndex: number | null
  workingStep: string | null // nyeste live progress-tekst (fx "Kalder analyze_image")
  /** Rundens autoritative nøgle som `workingStep` tilhører (fra serverens `round_key` på steppet). Null = ukendt (ældre server). */
  workingStepRunde?: string | null
  finalAnswerStarted: boolean // serveren har bekræftet slutsvar før første synlige delta
  /**
   * SVAR-LÅSEN (Bjørn 28/10-2026).
   *
   * `finalAnswerStarted` kan blive falsk igen: et follow-up-run efter
   * slutsvaret nulstiller den (`nytRun ? false : …`), og så folder turhovedet
   * UD igen mens svaret allerede stod på skærmen. Bjørn beskrev det præcist:
   * «hoved ud → agentiske runder → runder slut → hoved ind → pace forsætter»,
   * og med en ekstra runde blev det i stedet «hoved ind → hoved ud igen →
   * tom skærm → pace forfra uden for hovedet».
   *
   * Er svaret først begyndt at rulle ud, ER det begyndt. Et værktøjskald
   * bagefter er en ny runde EFTER svaret — ikke en annullering af det.
   * Derfor denne lås: den sættes sammen med `finalAnswerStarted` og kan
   * ALDRIG åbnes igen inden for samme tur. Kun `message_start` for et helt
   * nyt run (ny tur) rydder den.
   */
  svarLaast: boolean
  /**
   * ARBEJDE EFTER LÅSEN (Bjørn 29/10-2026).
   *
   * «hoved folder, streamen forsætter inde i hoved -> tom skærm -> stream slut
   * -> pace starter uden for tur hoved».
   *
   * Låsen ovenfor beskytter SVARET. Den siger «slutsvaret er identificeret»,
   * ikke «turen er slut» — men klienten brugte den som det sidste:
   * `finalAnswerStarted = finalAnswerStarted || svarLaast`, og
   * `arbejdeKoerer = streaming && !finalAnswerStarted`. Derfor foldede hovedet
   * i samme frame som et nyt run startede, og rundens commentary-tekst lå
   * usynlig i den foldede liste indtil streamen sluttede.
   *
   * Dette flag er signalet der manglede: der ER kommet arbejde efter låsen.
   * Det sættes af et nyt run-id (en runde i samme tur) og falder ved
   * `message_stop` og ved en helt ny tur. Hovedet folder ud på det — låsen og
   * svarets blokke røres ikke.
   */
  arbejdeEfterSvar: boolean
  /**
   * Turens starttid (ms epoch), sat ved `message_start`.
   *
   * Uret i turhovedet skal måle TUREN, ikke hvor længe komponenten har været
   * monteret — chat-visningen gen-monteres både ved sessionsskift og når den
   * levende besked afløses af den persisterede (17/10-2026).
   */
  turStart: number | null
  /**
   * TURENS LOGISKE IDENTITET — uforanderlig gennem hele turen.
   *
   * ## Hvorfor den er adskilt fra `turStart`
   *
   * `turStart` er TID: uret i turhovedet måler turen, og det tal må gerne
   * være et tidsstempel. Men indtil 26/11-2026 var det OGSÅ pacing-nøglen
   * (`tur-${turStart}` i `ChatFlowPresentation`), og så blev to livscyklusser
   * bundet sammen: enhver frame der satte `turStart` på ny skiftede
   * pacing-nøglen, og `useChatPacedBlocks` nulstillede cursoren. Svaret blev
   * pacet FORFRA midt i turen.
   *
   * MÅLT 26/11-2026: fem steder skrev `turStart: Date.now()`. To af dem
   * (`follow_start`, `client_turn_start`) gjorde det ubetinget, altså også når
   * turen var den samme. Det er ikke foldens skyld — folden rører ikke paceren
   * — men det betyder at folden aldrig kunne blive irrelevant, fordi pacen
   * allerede var skrøbelig af en anden grund.
   *
   * `turId` sættes ÉN gang, når turen begynder, og bevares af hver frame der
   * hører til samme tur — inklusive `message_start` med nyt run-id,
   * follow-up-runs og reconnect. Kun en ægte ny tur giver et nyt id.
   *
   * Den er ikke et tidsstempel: to ture i samme millisekund må ikke dele id.
   */
  turId: string | null
  /** Turens sluttid (ms epoch), sat ved `message_stop`. `null` = turen kører
   *  eller er aldrig startet. Uret i turhovedet fryser på dette tidspunkt, så
   *  den afsluttede besked viser turens samlede tid — ikke et ur der nulstilles
   *  når svaret begynder (Bjørn 17/10-2026). */
  turSlut: number | null
  /**
   * RUN-ID'ET FOR EN SELVSTÆNDIG TUR (wakeup, heartbeat, rutine).
   *
   * `message_start` kommer FØR `run`-framen — sse_v2's fallback-gren emitter
   * den først — så `activeRunId` er allerede skiftet når `origin` ankommer.
   * Uden denne markør kunne `run`-grenen ikke se at turen var ny, og wakeup'ens
   * arbejdslinje blev flettet ind i den forrige besked (målt 11/11-2026 på en
   * klient der HAVDE origin-feltet). `null` = ingen selvstændig tur i gang.
   */
  selvstaendigRunId: string | null
  /**
   * SKIP-TUR (skip-reply v2, rettet efter GPT's PR #29-review, P2).
   *
   * `true` = den aktuelle tur blev åbnet af en `message_start` med
   * `run_id="skipped"`, altså en sprunget tur uden reelt run. Kun da må
   * `reply_skipped` afslutte turen. Et forsinket/fremmed skip — fx et
   * replay der lander efter at et nyt reelt run er startet — har ikke
   * denne markør (et reelt `message_start` rydder den) og ignoreres, så
   * det ikke kan lukke et nyere aktivt run. Rydes også af `message_stop`
   * og af `client_turn_start`/`follow_start` (via `initialStreamState`).
   * Sentinel'et alene er ikke korrelation nok; markøren binder skip'et
   * til den tur klienten faktisk ser.
   */
  skipTur: boolean
  recoveryNotice?: { reason: string; message: string; continuing: boolean }
  usage: { input: number; output: number; cacheHit: number; cacheMiss: number
           // Maalt paa SERVEREN (core/services/svar_tempo), ikke hentet hos
           // udbyderen: saa betyder tallet det samme uanset om turen gik
           // gennem DeepSeek eller Ollama Cloud. `null` = ikke maalt.
           ttftMs: number | null; tokPerSek: number | null }
  /**
   * Runde-etiketter slået op på TOOL-ID — «Rettede fejl i login».
   *
   * Nøglen er kaldets id og ikke rundenummeret: en etiket der kom sent, eller
   * en tråd der blev genopbygget i en anden rækkefølge, ville ellers sætte sig
   * over de forkerte kald. 1:1 med mobilen.
   */
  rundeEtiketter?: Record<string, string>
  /** Tænke-resuméer slået op på kald-id — visningen «thinking» (19/9-2026). */
  tankeResumeer?: Record<string, string>
  /**
   * Skills runtimen lagde i prompten for dette run. Holdes UDEN FOR `blocks`:
   * de er indekseret af serverens content-block-index, og en blok lagt på
   * plads 0 ville blive overskrevet af det første tekst-stykke. Se `liveBlokke`.
   */
  skillFlade?: Extract<ContentBlock, { type: 'skill_surface' }>
  /**
   * Reaktioner Jarvis satte MENS turen kørte, nøglet på besked-id.
   *
   * `react_to_message` skrev til DB, og Desk hentede den først ved næste poll
   * (op til 3 s — og ved tur-slut hvis vinduet var lukket). Bjørn 10/12-2026:
   * «Emojien lander stadig først når turen er slut». Serveren sender nu et
   * `reaction`-event i samme bølge som kaldet, og det lander her, så boblen
   * viser emojiet med det samme. DB er stadig sandheden: ved næste poll
   * overskriver den hentede værdi denne.
   */
  liveReaktioner?: Record<string, string>
}

/**
 * Et nyt, unikt tur-id.
 *
 * Ikke et tidsstempel: to ture i samme millisekund må ikke dele identitet, og
 * et id der kan gættes ud fra tiden er ikke en identitet. `crypto.randomUUID`
 * findes i alle miljøer Desk kører i (Chromium, Electron, jsdom ≥ 22); findes
 * den ikke, falder vi tilbage på tid + tilfældighed — stadig unikt, stadig
 * ikke et ur.
 */
/**
 * Luk en medie-part ærligt. `done` uden billeder og `error` er to forskellige
 * ting for BilledPart (tom-note vs. fejl-note), så status må ikke gættes:
 * en part der AFSLUTTES uden at have fået et billede, og hvis kald ikke
 * meldte fejl, bliver stående som `done` med nul billeder.
 */
function lukMediePart(b: ContentBlock | undefined, status: 'done' | 'error'): ContentBlock {
  const part = b as unknown as { type?: string; status?: string; billeder?: unknown[] }
  if (!b || part.type !== 'image_generation_call') return b as ContentBlock
  // Et allerede ankommet billede overstyrer en fejlmelding: så findes der noget at vise.
  const harBilleder = (part.billeder?.length ?? 0) > 0
  return { ...part, status: status === 'error' && harBilleder ? 'done' : status } as unknown as ContentBlock
}

export function nytTurId(): string {
  const c = (globalThis as { crypto?: { randomUUID?: () => string } }).crypto
  if (c && typeof c.randomUUID === 'function') return `tur-${c.randomUUID()}`
  return `tur-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
}

export function initialStreamState(): StreamState {
  return { status: 'idle', activeRunId: null, model: '', provider: '', lane: '', blocks: [], blokTaeller: 0, provisionalText: '', provisionalBlockIndex: null, provisionalMissingBlockIndex: null, workingStep: null, finalAnswerStarted: false, svarLaast: false, arbejdeEfterSvar: false, turStart: null, turId: null, turSlut: null, selvstaendigRunId: null, skipTur: false, usage: { input: 0, output: 0, cacheHit: 0, cacheMiss: 0, ttftMs: null, tokPerSek: null } }
}

/** Estimer output-tokens fra akkumuleret tekst/tænkning i blocks. Bruges
 * mens streaming kører, fordi Anthropic kun sender det faktiske tal i
 * `message_delta` (typisk én gang til sidst). Heuristik: ~4 chars/token. */
function estimateOutputTokens(
  blocks: ContentBlock[],
  provisionalText = '',
  provisionalBlockIndex: number | null = null,
): number {
  let chars = 0
  for (let index = 0; index < blocks.length; index += 1) {
    const b = blocks[index]
    if (!b) continue
    // Mens relæets foreløbige tekst vises, erstatter den den autoritative
    // tekstblok på dette index. Tæl den kun én gang — ligesom `liveBlokke`.
    if (provisionalText && index === provisionalBlockIndex) continue
    if (b.type === 'text') chars += b.text.length
    else if (b.type === 'thinking') chars += b.thinking.length
    else if (b.type === 'tool_use' && b.partialJson) chars += b.partialJson.length
  }
  chars += provisionalText.length
  return Math.round(chars / 4)
}

/**
 * Ren reducer: (state, v2event) → state. Ingen netværk, ingen side-effekter.
 * Akkumulerer content-blocks pr. index og styrer status-overgange.
 * Status hung/interrupted/error sættes UDENFOR reduceren (fra streamClient-
 * handlers i StreamContext), ikke fra events.
 */
/**
 * Læg en runde-etiket ind, slået op på de kald den opsummerer. 1:1 med mobilen.
 *
 * Ét sted, fordi etiketten kommer ad TO veje: direkte (SSE-v1) og pakket ind
 * som `system_event` (SSE-v2). To kopier ville før eller siden komme til at
 * opføre sig forskelligt.
 */
function medEtiket(
  state: StreamState,
  etiket: string | undefined,
  ids: string[] | undefined,
  tankeResume?: string,
): StreamState {
  const tekst = (etiket ?? '').trim()
  const resume = (tankeResume ?? '').trim()
  const liste = ids ?? []
  if (liste.length === 0 || (!tekst && !resume)) return state
  let ud = state
  if (tekst) {
    const kort = { ...(state.rundeEtiketter ?? {}) }
    for (const id of liste) kort[id] = tekst
    ud = { ...ud, rundeEtiketter: kort }
  }
  // Tænke-resuméet rider med i samme event (visningen «thinking»); det kan
  // stå alene, når Jarvis selv skrev linjen og der ingen etiket blev lavet.
  if (resume) {
    const kort = { ...(state.tankeResumeer ?? {}) }
    for (const id of liste) kort[id] = resume
    ud = { ...ud, tankeResumeer: kort }
  }
  return ud
}

/** Læg skill-fladen ind, uanset om den kom direkte eller pakket (se medEtiket). */
function medSkillFlade(state: StreamState, p: { matches?: unknown; primary?: unknown }): StreamState {
  const matches = Array.isArray(p.matches)
    ? (p.matches as unknown[]).flatMap((m) => {
      const mm = m as { name?: unknown; score?: unknown; primary?: unknown }
      return typeof mm?.name === 'string' && typeof mm.score === 'number'
        ? [{ name: mm.name, score: mm.score, primary: !!mm.primary }]
        : []
    })
    : []
  if (matches.length === 0) return state
  return { ...state, skillFlade: { type: 'skill_surface', matches, primary: !!p.primary || matches.some((m) => m.primary) } }
}

/** De blokke en LIVE besked tegnes af: skill-fladen først, så strømmen. */
const liveBlokkeCache = new WeakMap<ContentBlock[], {
  skillFlade: Extract<ContentBlock, { type: 'skill_surface' }>
  result: ContentBlock[]
}>()

const liveChatBlokkeCache = new WeakMap<ContentBlock[], {
  skillFlade: Extract<ContentBlock, { type: 'skill_surface' }>
  result: ContentBlock[]
}>()

/** Fjern huller fra et blok-array — og returnér SAMME reference når der ingen er.
 *
 *  `blocks` kan være sparsomt: SSE'en adresserer hver blok med et eksplicit
 *  indeks (`blocks[event.index] = …` i `content_block_start` og i
 *  `provisional_text_commit`), og falder et indeks ud — fx ved gen-tilslutning
 *  midt i et run — står der et HUL i arrayet. `for…of` og spread gør et hul
 *  til `undefined`, mens `.filter()` springer det over; derfor var fejlen usynlig
 *  for testene indtil et `for…of` (chat-flow-modellen) læste arrayet direkte.
 *
 *  Produktion 15/10-2026: «can't access property "type", s is undefined» på
 *  api.srvlab.dk. `liveBlokke` lover rene blokke — den gren der filtrerede holdt
 *  det løfte, de to andre gjorde ikke. Identiteten bevares når der ikke er
 *  huller: memoiseringen (WeakMap) og `toBe`-testen hviler på det. */
function udenHuller(blocks: ContentBlock[]): ContentBlock[] {
  for (let index = 0; index < blocks.length; index += 1) {
    if (!blocks[index]) return blocks.filter((b): b is ContentBlock => !!b)
  }
  return blocks
}

export function liveBlokke(state: Pick<StreamState, 'blocks' | 'skillFlade'> & Partial<Pick<StreamState, 'provisionalText' | 'provisionalBlockIndex'>>): ContentBlock[] {
  if (state.provisionalText) {
    const blocks = state.provisionalBlockIndex == null
      ? state.blocks.filter((b): b is ContentBlock => !!b)
      : state.blocks.filter((b, index): b is ContentBlock => !!b && index !== state.provisionalBlockIndex)
    return [
      ...(state.skillFlade ? [state.skillFlade] : []),
      ...blocks,
      { type: 'text', text: state.provisionalText },
    ]
  }
  if (!state.skillFlade) return udenHuller(state.blocks)
  const cached = liveBlokkeCache.get(state.blocks)
  if (cached?.skillFlade === state.skillFlade) return cached.result
  const result = udenHuller([state.skillFlade, ...state.blocks])
  liveBlokkeCache.set(state.blocks, { skillFlade: state.skillFlade, result })
  return result
}

/** Chat tegner kun den autoritative blokstrøm — aldrig provisional-teksten.
 *
 * Efter et tool-kald ved relæet endnu ikke, om modellens tekst er en syntese
 * før næste runde eller turens slutsvar. `provisional_text_delta` er derfor
 * bevidst tvetydig. Tegner Chat den straks, ender et ægte slutsvar inde i den
 * foldede arbejdsdel og flytter først ud ved `message_stop`.
 *
 * Relæet replayer teksten som en almindelig text-block, når grænsen kendes:
 * uden `final_answer_start` er den syntese; med signalet er den slutsvar.
 * Denne projektion lader dét replay streame på den rigtige side af folden.
 * Code mode bruger fortsat `liveBlokke`, hvor den rå foreløbige tekst er en
 * del af den ønskede arbejdsvisning.
 */
export function liveChatBlokke(
  state: Pick<StreamState, 'blocks' | 'skillFlade'>,
): ContentBlock[] {
  if (!state.skillFlade) return udenHuller(state.blocks)
  const cached = liveChatBlokkeCache.get(state.blocks)
  if (cached?.skillFlade === state.skillFlade) return cached.result
  const result = udenHuller([state.skillFlade, ...state.blocks])
  liveChatBlokkeCache.set(state.blocks, { skillFlade: state.skillFlade, result })
  return result
}

/** Serverens udfald → linjens status. Alt der ikke kører mere, er færdigt:
 *  en ukendt status («blocked», «timeout» …) lod før kaldet stå og pulsere. */
const FEJL_STATUS = new Set(['error', 'failed', 'blocked', 'denied', 'rejected', 'timeout', 'cancelled', 'canceled'])
export function udfaldsStatus(status: string | undefined): 'running' | 'done' | 'error' | undefined {
  if (!status) return undefined
  if (status === 'running' || status === 'pending' || status === 'started') return 'running'
  return FEJL_STATUS.has(status) ? 'error' : 'done'
}

/** Luk åbne tanker: en tanke er slut når noget nyt begynder. `undtagen` er
 *  blokken der starter — et replay af den samme tanke må ikke lukke sig selv. */
function lukTanker(blocks: ContentBlock[], nu: number, undtagen = -1): ContentBlock[] {
  let ændret = false
  const ud = blocks.map((b, i) => {
    if (i !== undtagen && b && b.type === 'thinking' && b.seconds == null && b.startet != null) {
      ændret = true
      return { ...b, seconds: Math.max(0, (nu - b.startet) / 1000) }
    }
    return b
  })
  return ændret ? ud : blocks
}

export function streamReducer(state: StreamState, event: StreamEvent): StreamState {
  switch (event.type) {
    case 'message_start': {
      // Nyt run → output-tokens nulstilles. Live-estimat bygges op via
      // content_block_delta indtil message_delta lander med det rigtige tal.
      // ── TOOL-BLOK-VANISH-FIX (Bjørn 4. jul) ──────────────────────────────
      // FØR: blocks nulstilledes ALTID → et 2. message_start for SAMME run
      // (reconnect / relay-replay fra offset 0 / server-autoritativ genudsendelse)
      // wipede tool-blokkene + første tekst brugeren allerede så → "tool-results
      // forsvinder, og svaret bang'er ind løsrevet bagefter". Nu: bevar blocks når
      // det er SAMME run (activeRunId uændret) — replay'ens content_block_start
      // SÆTTER hvert index på ny (linje ~65), så staten genopbygges rent uden
      // dobling. Kun et ÆGTE nyt run (nyt id) nulstiller.
      // ── BLINKET (Bjørn 1/10-2026) ────────────────────────────────────────
      // «nogen gange starter den op igen 5-7 sekunder og lukker ned igen uden
      // der sker noget, og så blinker chatview lige en gang og så lander hele
      // hans besked.»
      //
      // `message_start` bærer kun et run_id hvis et tidligere legacy-event har
      // båret det (visible_runs_sse_v2.py:705) — kommer den før, er id'et TOMT.
      // `system_event(kind='run')` sætter derefter det rigtige. Ved et replay
      // kom `message_start` igen med "" og ramte `_sameRun` mod det rigtige id:
      // falsk → blocks ryddet → blinket → og replay'et fyldte hele svaret ind
      // på én gang.
      //
      // Et tomt id bærer INGEN information. Det må hverken erklære et nyt run
      // eller overskrive det id vi allerede kender. Et ÆGTE nyt id nulstiller
      // stadig — det er hele pointen med vagten.
      // 'skipped' er et sentinel, ikke et run — det må ikke tælle som
      // "samme run" ved to skips i træk (GPT's PR #29-review, P2): et tomt
      // id fra et replay tæller stadig som samme run (blink-vagten), men
      // et sentinel er et NYTT run-fravær, ikke en genudsendelse.
      // `_erSkip` sætter desuden `skipTur`-markøren nedenfor, som
      // `reply_skipped` kræver — sentinel'et alene er ikke korrelation nok.
      const _erSkip = event.message.id === 'skipped'
      const _indkommende = _erSkip ? '' : (event.message.id || '')
      const _sameRun = !_erSkip && (!_indkommende || state.activeRunId === _indkommende)
      // ── LÅSEN SLÅR FØRST (Bjørn 28/10-2026) ─────────────────────────────
      // `client_turn_start` er brugerens autoritative turgrænse. En fremmed
      // tur har ikke den frame i denne klient, men serverens `origin` på
      // message_start er dens tilsvarende faktum.
      // ── SELVSTÆNDIG TUR SLÅR LÅSEN (11/11-2026) ──────────────────────────
      // Markøren bevarer bagudkompatibilitet ved replay; på første frame er
      // origin nu tilgængelig og kan slå låsen fra den forrige tur.
      const _selvstaendig = Boolean(event.message.origin)
        || (!!_indkommende && state.selvstaendigRunId === _indkommende)
      // ── KLIENTEN ÅBNEDE TUREN (26/11-2026) ───────────────────────────────
      // `client_turn_start` sætter et `turId`, men intet run er bundet endnu
      // (`activeRunId === null`). Serverens FØRSTE `message_start` bærer så et
      // run-id vi ikke kender → `_sameRun` er falsk, og uden denne gren blev
      // `_bevar` falsk og turen fik et NYT id. Målt: identiteten skiftede
      // mellem `client_turn_start` og turens første frame — altså præcis i det
      // øjeblik pacen begynder. En fremmed tur (`_selvstaendig`) slår stadig
      // igennem, så cross-device-ture ikke blandes sammen.
      const _aabnetAfKlient =
        state.turId !== null && state.activeRunId === null && state.status === 'working'
      const _bevar =
        _sameRun || (state.svarLaast && !_selvstaendig) || (_aabnetAfKlient && !_selvstaendig)
      return {
        ...state,
        status: 'working',
        activeRunId: _indkommende || state.activeRunId,
        // Et reelt run-id rydder skip-markøren (en forsinket skip-stream
        // kan ikke overtage en tur et reelt run allerede har åbnet); et
        // tomt id (replay) lader den stå.
        skipTur: _erSkip ? true : (_indkommende ? false : state.skipTur),
        model: event.message.model || state.model,
        provider: event.message.provider || state.provider,
        lane: event.message.lane || state.lane,
        blocks: _bevar ? state.blocks : [],
        ackTurn: _bevar ? state.ackTurn : undefined,
        provisionalText: _bevar ? state.provisionalText : '',
        provisionalBlockIndex: _bevar ? state.provisionalBlockIndex : null,
        provisionalMissingBlockIndex: _bevar ? state.provisionalMissingBlockIndex : null,
        workingStep: _sameRun ? state.workingStep : null,
        rundeEtiketter: _bevar ? state.rundeEtiketter : undefined,
        tankeResumeer: _sameRun ? state.tankeResumeer : undefined,
        // Et NYT run rydder genoptagelses-varslet. Foer var `message_delta`
        // med stop_reason end_turn/completed den eneste vej ud — og en tvungen
        // slutrunde har per definition ikke det stop_reason: det er selve
        // udloeseren. Betingelsen der rejste banneret udelukkede altsaa vejen
        // der fjernede det, saa det blev staaende resten af sessionen (Bjoern
        // 30/9-2026: «saa forsvinder den badge ikk igen fra desk»).
        //
        // Varslet siger «Jarvis fortsaetter automatisk fra sit checkpoint».
        // Naar fortsaettelsen faktisk koerer, har det sagt sit — og fejler den
        // ogsaa, kommer der et nyt.
        recoveryNotice: _sameRun ? state.recoveryNotice : undefined,
        fladeRevisioner: _sameRun ? state.fladeRevisioner : undefined,
        snapshotResync: _sameRun ? state.snapshotResync : undefined,
        finalAnswerStarted: _bevar ? state.finalAnswerStarted : false,
        // En bruger-runde bevarer låsen; en fremmed tur med origin rydder den.
        svarLaast: _bevar ? state.svarLaast : false,
        // En ny runde i samme tur ER arbejde — også når svaret er låst. Uden
        // dette foldede hovedet mens runden skrev ind i den foldede liste.
        // `state.svarLaast` er med: efter `client_turn_start` er `_bevar` sand
        // og `_sameRun` falsk, men der er endnu intet svar at komme EFTER —
        // uden leddet foldede hovedet ud ved hver turstart.
        arbejdeEfterSvar:
          _bevar && !_sameRun && state.svarLaast
            ? true
            : _bevar
              ? state.arbejdeEfterSvar
              : false,
        // Et ægte nyt run starter uret; en replay af SAMME run beholder det
        // oprindelige starttidspunkt, så tiden ikke springer tilbage.
        // Turens starttid maa ikke rykke naar en runde kommer til: den er
        // pacing-noeglen OG uret i turhovedet, som maaler TUREN.
        turStart: _bevar ? (state.turStart ?? Date.now()) : Date.now(),
        // Turens identitet følger TUREN, ikke tidsstemplet. Bevares når
        // `_bevar` er sand (samme tur, nyt run-id eller replay), og fornyes
        // kun når dette er en ægte ny tur. Uden dette skiftede pacing-nøglen
        // når et follow-up-run annoncerede sig, og svaret blev pacet forfra.
        turId: _bevar ? (state.turId ?? nytTurId()) : nytTurId(),
        // Et ægte nyt run åbner uret igen; en replay beholder den slutning
        // den allerede har, så tiden ikke springer.
        turSlut: _sameRun ? state.turSlut : null,
        skillFlade: _sameRun ? state.skillFlade : undefined,
        usage: {
          ...state.usage,
          input: event.message.usage.input_tokens,
          output: _sameRun ? state.usage.output : 0,
        },
      }
    }

    case 'content_block_start': {
      const nu = Date.now()
      const cb = event.content_block
      const blocks = (cb.type === 'tool_result' ? state.blocks : lukTanker(state.blocks, nu, event.index)).slice()
      const forrige = state.blocks[event.index]
      // Blokkens UFORANDERLIGE identitet (26/11-2026, GPT's anden gennemgang).
      //
      // FØRST `${activeRunId}:${indeks}` — men run-id'et kan ankomme EFTER
      // blokken (tomt `message_start`, derefter `system_event(kind='run')`), og
      // så skiftede identiteten ved replay af SAMME blok: `r:0` → `run-abc:0`.
      // Samme logiske blok, ny key, remount midt i turen.
      //
      // Nu: en blok der ALLEREDE findes beholder sin id. En NY blok får et
      // løbenummer fra `blokTaeller`, som er monoton og uafhængig af alt andet
      // end fødslen. Den kan ikke udledes af teksten (den vokser), af `phase`
      // (kan sættes senere) eller af positionen i den projicerede liste (huller
      // udfyldes, og en skill-flade kan præpendes).
      // Rundeidentiteten er autoritativ og ÆNDRES ALDRIG: en replay af samme blok (genforbindelse) beholder den
      // runde blokken blev født i, også hvis framen skulle bære en anden.
      const rundeNoegle = (forrige && 'roundKey' in forrige && forrige.roundKey) || ('round_key' in cb ? cb.round_key : undefined)
      const arvetBlokId = forrige && 'blokId' in forrige && forrige.blokId ? forrige.blokId : null
      // Serverens `blok_id` er blokkens identitet når den findes: en
      // fladerettelse slår blokken op på den, ikke på dens plads.
      const serverBlokId = cb.type === 'text' ? cb.blok_id : undefined
      const blokId = serverBlokId ?? arvetBlokId ?? `b${state.blokTaeller}`
      const blokTaeller = serverBlokId || arvetBlokId ? state.blokTaeller : state.blokTaeller + 1
      if (cb.type === 'text') blocks[event.index] = {
        type: 'text', text: cb.text ?? '', blokId, ...(cb.phase ? { phase: cb.phase } : {}),
        ...(state.ackTurn ? { ackTurn: state.ackTurn, streamIndex: event.index } : {}),
        ...(cb.code_answer_protocol === 1 ? { code_answer_protocol: 1 } : {}),
        ...(cb.code_answer_start ? { code_answer_start: true } : {}),
        ...(cb.delivery ? { delivery: cb.delivery } : {}),
        ...(rundeNoegle ? { roundKey: rundeNoegle } : {}),
      }
      else if (cb.type === 'thinking') blocks[event.index] = {
        type: 'thinking', thinking: cb.thinking ?? '', blokId,
        startet: forrige && forrige.type === 'thinking' && forrige.startet != null ? forrige.startet : nu,
        ...(rundeNoegle ? { roundKey: rundeNoegle } : {}),
      }
      else if (cb.type === 'tool_use') {
        // Et medie-kald bliver sin EGEN part, ikke en værktøjslinje i
        // runde-gruppen (18/11-2026). Parten bærer hele livscyklussen på én
        // plads: den fødes her, reserverer sin plads hvis kaldet oplyste et
        // aspekt, og fyldes når billedet ankommer nedenfor. Uden den ankom
        // billedet på et NYT indeks og blev derefter flyttet til bunden af
        // `isDelivery` — det var det hop Bjørn beskrev som «billeder havner i
        // top eller bund».
        const input = cb.input ?? {}
        if (erMedieVaerktoej(cb.name)) {
          const aspekt = aspektFraKald(input)
          blocks[event.index] = {
            type: 'image_generation_call',
            id: cb.id,
            navn: cb.name,
            status: 'running',
            forventet_antal: forventetAntal(input),
            ...(aspekt ? { aspekt } : {}),
            billeder: [],
            startet: forrige && forrige.type === 'image_generation_call' && forrige.startet != null
              ? forrige.startet : nu,
          }
        } else {
          blocks[event.index] = {
            type: 'tool_use', id: cb.id, name: cb.name, input, partialJson: '', status: 'running',
            startet: forrige && forrige.type === 'tool_use' && forrige.startet != null ? forrige.startet : nu,
            ...(rundeNoegle ? { roundKey: rundeNoegle } : {}),
          }
        }
      }
      // Billedet fandtes ikke i streamen før 27/9-2026: værktøjet lagde en
      // note fra sig, og blokken blev først bygget når svaret blev gemt.
      // Renderen har haft grenen hele tiden (`BlocksRenderer`: `block.src ?
      // <ImageBlock/> : …`) — den fik bare aldrig noget. Nu gør den.
      //
      // 18/11-2026: bærer billedet et `tool_use_id` vi allerede har født en
      // part for, lægges det IND i den part og får IKKE sit eget indeks. Ellers
      // stod den reserverede plads tom mens billedet lå et andet sted.
      else if (cb.type === 'image') {
        const billede = {
          src: cb.src,
          alt: cb.alt,
          attachment_id: cb.attachment_id,
          url: cb.url,
          filename: cb.filename,
          mime_type: cb.mime_type,
          kilde: cb.kilde,
        }
        const partIdx = cb.tool_use_id
          ? blocks.findIndex((b) => !!b && b.type === 'image_generation_call' && b.id === cb.tool_use_id)
          : -1
        const part = partIdx >= 0 ? blocks[partIdx] : undefined
        if (part && part.type === 'image_generation_call') {
          blocks[partIdx] = {
            ...part,
            status: 'done',
            billeder: [...part.billeder, billede],
          }
        } else {
          blocks[event.index] = { type: 'image', ...billede, tool_use_id: cb.tool_use_id }
        }
      }
      // UDGIVET fil eller video UNDER kørslen (7/10-2026).
      //
      // Renderen har hele tiden kunnet vise dem (`BlocksRenderer`,
      // `foldToolResults`), men grenen fandtes ikke her — og udsenderen
      // sendte dem heller ikke. En widget er `text/html` → typen `file`, så
      // fladen faldt til jorden i den levende strøm og dukkede først op når
      // tråden blev genindlæst fra `content_json`.
      else if (cb.type === 'file') blocks[event.index] = {
        // MCP Apps bærer desuden host-kontrakten. Den må ikke droppes live:
        // så ville samme blok være en fejl indtil reload og virke bagefter.
        type: 'file',
        filename: cb.filename,
        url: cb.url,
        attachment_id: cb.attachment_id,
        mime_type: cb.mime_type,
        size_bytes: cb.size_bytes,
        kilde: cb.kilde,
        tool_use_id: cb.tool_use_id,
        mcp_app: cb.mcp_app,
      }
      else if (cb.type === 'video') {
        // En video har ingen plads i parten (`billeder` er billeder) — men
        // parten må ikke blive stående som «arbejder». Videoen bliver sin
        // egen blok; parten lukkes.
        const vPart = cb.tool_use_id
          ? blocks.findIndex((b) => !!b && b.type === 'image_generation_call' && b.id === cb.tool_use_id)
          : -1
        if (vPart >= 0) blocks[vPart] = lukMediePart(blocks[vPart], 'done')
        blocks[event.index] = {
        type: 'video',
        src: cb.src,
        alt: cb.alt,
        attachment_id: cb.attachment_id,
        url: cb.url,
        filename: cb.filename,
        mime_type: cb.mime_type,
        size_bytes: cb.size_bytes,
        kilde: cb.kilde,
        tool_use_id: cb.tool_use_id,
      }}
      else if (cb.type === 'tool_result') {
        // Et medie-kalds part lukkes af SIT resultat — ellers står den
        // reserverede plads og snurrer for evigt når kaldet fejler eller ikke
        // producerer et billede (video, analyse, fejl).
        const medieIdx = blocks.findIndex((b) => !!b && b.type === 'image_generation_call' && b.id === cb.tool_use_id)
        if (medieIdx >= 0) {
          blocks[medieIdx] = lukMediePart(blocks[medieIdx], cb.is_error || cb.status === 'error' ? 'error' : 'done')
          return { ...state, blocks }
        }
        const idx = blocks.findIndex((b) => b && b.type === 'tool_use' && b.id === cb.tool_use_id)
        if (idx >= 0) {
          const b = blocks[idx]
          if (b && b.type === 'tool_use') {
            blocks[idx] = {
              ...b,
              status: cb.is_error || cb.status === 'error' ? 'error' : 'done',
              result: cb.content ?? b.result,
              liveOutput: undefined,
              liveOutputSeq: undefined,
              liveOutputTruncated: undefined,
            }
          }
        }
        return { ...state, blocks }
      }
      return {
        ...state, blocks, blokTaeller,
        svarLaast: state.svarLaast
          || (cb.type === 'text' && cb.phase === 'final_answer'),
        provisionalBlockIndex: cb.type === 'text' && state.provisionalText
          ? event.index : state.provisionalBlockIndex,
      }
    }

    case 'content_block_delta': {
      const existing = state.blocks[event.index]
      if (!existing) return event.delta.type === 'text_delta' && state.provisionalText
        ? { ...state, provisionalMissingBlockIndex: event.index }
        : state
      const blocks = state.blocks.slice()
      const d = event.delta
      if (d.type === 'text_delta' && existing.type === 'text') blocks[event.index] = { ...existing, text: existing.text + d.text }
      else if (d.type === 'thinking_delta' && existing.type === 'thinking') blocks[event.index] = { ...existing, thinking: existing.thinking + d.thinking }
      else if (d.type === 'input_json_delta' && existing.type === 'tool_use') blocks[event.index] = { ...existing, partialJson: (existing.partialJson ?? '') + d.partial_json }
      // Live-estimer output-tokens fra ny content. Erstattes af det rigtige
      // tal når message_delta lander til sidst.
      return { ...state, blocks, usage: { ...state.usage,
        output: estimateOutputTokens(blocks, state.provisionalText, state.provisionalBlockIndex) } }
    }

    case 'content_block_stop':
      return state

    case 'system_event': {
      if (event.kind === 'relay_gap' || event.kind === 'projection_omitted') {
        return { ...state, snapshotResync: resyncFraServersignal(state, event.kind) }
      }
      if (event.kind === 'registered_tool_card') {
        const p = event.payload as { run_id?: unknown; index?: unknown; id?: unknown; name?: unknown; label?: unknown; result?: unknown }
        if (!p || p.run_id !== state.activeRunId || !state.activeRunId
          || typeof p.index !== 'number' || !Number.isInteger(p.index) || p.index < 0 || p.index >= 10000
          || typeof p.id !== 'string' || !/^card-[0-9a-f]{32}$/.test(p.id)
          || typeof p.name !== 'string' || !/^[a-z][a-z0-9_]{0,63}$/.test(p.name)
          || typeof p.label !== 'string' || p.label.length === 0 || p.label.length > 60
          // Kontroltegnene er hele pointen: etiketten maa ikke baere dem.
          // eslint-disable-next-line no-control-regex
          || p.label.trim() !== p.label || /[<>\u0000-\u001f]/.test(p.label)
          || typeof p.result !== 'string' || p.result.length > 4000 || state.blocks[p.index]) return state
        const blocks = state.blocks.slice()
        // Ukendt server-kortversion (scenarie 90/5): vis tekstsvaret som ren
        // tekst i stedet for et kort klienten ikke kan rendere.
        if (!erKendtKatalogVersion((event.payload as { catalog_version?: unknown }).catalog_version)) {
          blocks[p.index] = { type: 'text', text: p.result, phase: 'commentary', blokId: `b${state.blokTaeller}` }
          return { ...state, blocks, blokTaeller: state.blokTaeller + 1 }
        }
        blocks[p.index] = { type: 'tool_use', id: p.id, name: p.name, input: {}, status: 'done', result: p.result, registeredPresentation: true, presentationLabel: p.label }
        return { ...state, blocks }
      }
      // ── FØLG-ABONNEMENT ER BUNDET TIL ÉT RUN (Bjørn 16/11-2026) ───────────
      // «Cross-device streaming blander ny tur med tidligere besked.» En passiv
      // klients `followState` overlever mellem runs. Var forrige svar låst og
      // den nye turs `origin` tom (en brugertur fra den anden enhed), læste
      // `message_start` det nye run-id som en RUNDE i samme tur og bevarede den
      // forrige turs blokke. `followRun` abonnerer på ét bestemt run-id, så et
      // skifte af id er en ny tur — det siger `follow_start` eksplicit, i stedet
      // for at reduceren gætter ud fra origin/svarLaast. Samme id (reconnect) er
      // en no-op: replayet sætter blok-indeksene på ny uden dobling.
      if (event.kind === 'follow_start') {
        const rid = String((event.payload as { run_id?: unknown } | undefined)?.run_id ?? '')
        if (!rid || state.activeRunId === rid) return state
        return {
          ...initialStreamState(),
          status: 'working',
          activeRunId: rid,
          model: state.model,
          provider: state.provider,
          lane: state.lane,
          turStart: Date.now(),
          turId: nytTurId(),
        }
      }
      if (event.kind === 'client_turn_start') {
        // Brugerens send er den tidligste autoritative turgrænse i klienten.
        // Serverens første `message_start` bærer ofte tomt run-id; uden denne
        // nulstilling lignede det et replay af forrige run, så dets runde-linje
        // stod i den nye tur indtil første nye tool-event landede.
        return {
          ...initialStreamState(),
          ackTurn: typeof event.payload.ackTurn === 'string' ? event.payload.ackTurn : undefined,
          status: 'working',
          model: state.model,
          provider: state.provider,
          lane: state.lane,
          turStart: Date.now(),
          turId: nytTurId(),
        }
      }
      // ── REPLY_SKIPPED (skip-reply v2, WIP — rettet efter GPT's PR #29-review, P2) ─
      // Ligger EFTER follow-state/foreign-run guarden (`follow_start` ovenfor):
      // et skip må ikke springe guarden over og lukke en tur en anden
      // enhed følger. Anvendes kun når DENNE tur blev åbnet af en skip-
      // `message_start` (`skipTur`) og stadig arbejder — et forsinket eller
      // fremmed skip uden markør ignoreres, så det ikke kan afslutte et nyere
      // aktivt run. `message_stop` kommer lige efter og bekræfter; uden
      // markør (fx tabt `message_start` ved reconnect) rydder `message_stop`
      // stadig `working`. `finalAnswerStarted` nulstilles med: et skip har
      // intet slutsvar, og flaget må ikke blive hængende fra forrige tur.
      if (event.kind === 'reply_skipped') {
        if (state.skipTur !== true || state.status !== 'working') return state
        return { ...state, status: 'done', activeRunId: null, skipTur: false,
                 blocks: state.blocks,
                 provisionalText: '', provisionalBlockIndex: null,
                 provisionalMissingBlockIndex: null, finalAnswerStarted: false }
      }
      // ── NO_REPLY (10/12-2026) ───────────────────────────────────────────
      // Turen sluttede i stilhed: værktøjet `no_reply` svarede ok, og runtime
      // satte exit-grunden `no-reply`. Stilheden må ikke efterlade turens
      // HOVED på skærmen — «Tænkte i 3 s» er stadig en tur, også når svaret
      // er væk (Bjørn 10/12-2026: «no reply skal tage turhoved med væk»).
      //
      // To ting gør det, og de skal begge til: status lukkes, så `streaming`
      // (ChatView: `status === 'working'`) bliver falsk og `visTurhoved`
      // falder i begge flader; og selve kontrolkaldet fjernes fra blokkene,
      // så `harRunder` ikke længere tænder et hoved for en tur der ikke har
      // noget forløb at folde ud. Reaktionen er sporet og bliver stående —
      // det er hele pointen med udfaldet.
      //
      // Run-id'et tjekkes som i `reply_skipped`: et fremmed signal må ikke
      // lukke en nyere tur en anden enhed følger.
      if (event.kind === 'no_reply') {
        const rid = String((event.payload as { run_id?: unknown } | undefined)?.run_id ?? '')
        if (rid && state.activeRunId && rid !== state.activeRunId) return state
        return { ...state, status: 'done', activeRunId: null,
                 blocks: state.blocks.filter((b) => !(b && b.type === 'tool_use' && b.name === 'no_reply')),
                 provisionalText: '', provisionalBlockIndex: null,
                 provisionalMissingBlockIndex: null, finalAnswerStarted: false }
      }
      if (event.kind === 'tool_output_delta') {
        const p = event.payload as {
          run_id?: unknown
          tool_use_id?: unknown
          seq?: unknown
          chunk?: unknown
          truncated?: unknown
        }
        if (typeof p.run_id !== 'string' || p.run_id !== state.activeRunId
          || typeof p.tool_use_id !== 'string' || typeof p.seq !== 'number'
          || !Number.isFinite(p.seq) || typeof p.chunk !== 'string') return state
        const idx = state.blocks.findIndex((b) => b && b.type === 'tool_use' && b.id === p.tool_use_id)
        if (idx < 0) return state
        const current = state.blocks[idx]
        if (!current || current.type !== 'tool_use'
          || (current.status ?? 'running') !== 'running'
          || p.seq <= (current.liveOutputSeq ?? 0)) return state
        const combined = (current.liveOutput ?? '') + p.chunk
        const clientTruncated = combined.length > LIVE_TOOL_OUTPUT_MAX_CHARS
        const blocks = state.blocks.slice()
        blocks[idx] = {
          ...current,
          liveOutput: clientTruncated ? combined.slice(-LIVE_TOOL_OUTPUT_MAX_CHARS) : combined,
          liveOutputSeq: p.seq,
          liveOutputTruncated: current.liveOutputTruncated || p.truncated === true || clientTruncated,
        }
        return { ...state, blocks }
      }
      if (event.kind === 'provisional_text_delta') {
        const runId = String(event.payload?.run_id ?? '')
        if (!runId || (state.status === 'working' && state.activeRunId && runId !== state.activeRunId)
          || (state.status === 'done' && state.activeRunId === runId)) return state
        const delta = String(event.payload?.delta ?? '')
        if (!delta) return state
        // Ved sen tilkobling kan message_start være faldet ud af relay-bufferen.
        // Deltaens run-id er nok til at starte en ny live-visning.
        // ── SVAR-LÅSEN (Bjørn 28/10-2026) ────────────────────────────────────
        // Et follow-up-run efter slutsvaret må IKKE rive svaret op. Før ryddede
        // `nytRun` både `blocks` og `finalAnswerStarted`, og så foldede hovedet
        // ud igen mens skærmen blev tom — præcis det Bjørn beskrev som «hoved
        // ind → hoved ud → tom skærm → pace forfra». Er svaret låst, bevares
        // både blokkene og låsen; det nye run er en runde EFTER svaret.
        const nytRun = !!state.activeRunId && state.activeRunId !== runId
        // En selvstændig tur (wakeup) er ikke en runde: dens tekst må ikke
        // lægges oveni den forrige turs svar, uanset at svaret er låst.
        const selvstaendig = state.selvstaendigRunId === runId
        const bevarSvar = nytRun && state.svarLaast && !selvstaendig
        const blocks = nytRun && !bevarSvar ? [] : state.blocks
        const provisionalText = (nytRun && !bevarSvar ? '' : state.provisionalText) + delta
        const provisionalBlockIndex = nytRun && !bevarSvar ? null : state.provisionalBlockIndex
        return {
          ...state, status: 'working', activeRunId: runId,
          blocks,
          provisionalText,
          provisionalBlockIndex,
          provisionalMissingBlockIndex: nytRun && !bevarSvar ? null : state.provisionalMissingBlockIndex,
          finalAnswerStarted: nytRun && !bevarSvar ? false : state.finalAnswerStarted,
          svarLaast: state.svarLaast,
          arbejdeEfterSvar: nytRun && bevarSvar ? true : state.arbejdeEfterSvar,
          usage: { ...state.usage,
            output: estimateOutputTokens(blocks, provisionalText, provisionalBlockIndex) },
        }
      }
      if (event.kind === 'provisional_text_commit') {
        if (String(event.payload?.run_id ?? '') !== state.activeRunId) return state
        const blocks = state.blocks.slice()
        // Blokken fødes HER, ikke i `content_block_start` — så den skal have sin
        // identitet samme sted som den fødes. Uden dette faldt den tilbage til
        // forekomst-tælleren, som kun er tiltænkt FROSNE persisterede lister.
        let blokTaeller = state.blokTaeller
        if (state.provisionalMissingBlockIndex != null && state.provisionalText) {
          blocks[state.provisionalMissingBlockIndex] = {
            type: 'text', text: state.provisionalText, phase: 'commentary',
            blokId: `b${blokTaeller}`,
          }
          blokTaeller += 1
        }
        return { ...state, blocks, blokTaeller, provisionalText: '', provisionalBlockIndex: null,
          provisionalMissingBlockIndex: null,
          usage: { ...state.usage, output: estimateOutputTokens(blocks) } }
      }
      if (event.kind === 'round_start') {
        const key = String(event.payload?.round_key ?? '')
        const rid = String(event.payload?.run_id ?? '')
        if (!key || (rid && state.activeRunId && rid !== state.activeRunId)) return state
        // Idempotent: en kendt runde (replay, genforbindelse) ændrer hverken tid eller aktuel runde.
        if (state.runder?.[key]) return state
        return {
          ...state,
          aktuelRunde: key,
          runder: { ...state.runder, [key]: { index: Number(event.payload?.round_index ?? 0), startet: Date.now() } },
        }
      }
      if (event.kind === 'round_complete') {
        // Runden projiceres paa VAERKTOEJS-IDENTITET: status siger om kaldet
        // lykkedes, ikke om runden er slut. Replay af samme ids er en no-op.
        const rid = String(event.payload?.run_id ?? '')
        if (rid && rid !== state.activeRunId) return state
        const ids = Array.isArray(event.payload?.tool_use_ids)
          ? (event.payload.tool_use_ids as unknown[]).map(String) : []
        if (!ids.length) return state
        let aendret = false
        const blocks = state.blocks.map((b) => {
          if (!b || b.type !== 'tool_use' || !ids.includes(b.id) || b.roundComplete) return b
          aendret = true
          return { ...b, roundComplete: true }
        })
        const rk = String(event.payload?.round_key ?? '')
        const tid = rk ? state.runder?.[rk] : undefined
        const medTid = tid && tid.mekaniskFaerdig == null
          ? { runder: { ...state.runder, [rk]: { ...tid, mekaniskFaerdig: Date.now() } } } : {}
        return aendret || medTid.runder ? { ...state, ...(aendret ? { blocks } : {}), ...medTid } : state
      }
      if (event.kind === 'final_answer_start') {
        const rid = String(event.payload?.run_id ?? '')
        return rid && rid === state.activeRunId
          ? { ...state, finalAnswerStarted: true }
          : state
      }
      if (event.kind === 'code_answer_boundary') {
        const index = Number(event.payload?.index)
        const runId = String(event.payload?.run_id ?? '')
        if ((runId && runId !== state.activeRunId) || !Number.isInteger(index)) return state
        // This is a fallback for streams without a block declaration. A late
        // or replayed fallback must not relocate an already declared answer.
        if (state.blocks.some(b => b?.type === 'text'
          && (b.code_answer_start || b.delivery === 'terminal'))) return state
        const current = state.blocks[index]
        if (current?.type !== 'text') return state
        const blocks = state.blocks.slice()
        blocks[index] = { ...current, code_answer_protocol: 1, code_answer_start: true }
        return { ...state, blocks }
      }
      if (event.kind === 'text_phase_update') {
        const runId = String(event.payload?.run_id ?? '')
        const index = Number(event.payload?.index)
        const phase = event.payload?.phase
        if ((runId && state.activeRunId && runId !== state.activeRunId)
          || !Number.isInteger(index) || index < 0
          || (phase !== 'commentary' && phase !== 'final_answer')) return state
        const current = state.blocks[index]
        if (!current || current.type !== 'text') return state
        const blocks = state.blocks.slice()
        blocks[index] = { ...current, phase }
        return {
          ...state,
          blocks,
          // Låsen sættes af `final_answer` og kan ikke åbnes af en retræt til
          // `commentary` — ellers ville et sent phase-event folde hovedet ud.
          svarLaast: state.svarLaast || phase === 'final_answer'
            || blocks.some((block) => block?.type === 'text' && block.phase === 'final_answer'),
        }
      }
      // ── TEKST-KORREKTION (25/10-2026) ──────────────────────────────────────
      //
      // Backend retter svaret EFTER det er streamet: flade-guarden sætter hegn
      // på en bar `jarvis-ui`-blok, prosa-korrektionen gør et smøre-afsnit til
      // punkter. Den rettede tekst gemmes korrekt — og blev SENDT som
      // `scan_correction` (SSE-v1). Men translatoren pakker ukendte navne som
      // `system_event(kind = event_name)`, og reduceren ignorerede ukendte
      // kinds. Så korrektionen nåede aldrig skærmen.
      //
      // Målt 25/10-2026: Bjørn så en rå `jarvis-ui`-blok kl. 13:17, mens det
      // gemte svar i DB'en havde korrekte hegn. Backend og frontend var enige
      // om teksten — kun skærmen var uenig, fordi eventen blev kastet væk her.
      //
      // En fladereparation adresserer én flade (surface_id + revision + plads)
      // og rører intet andet. Uden fladeadresse er `corrected` HELE svaret og
      // erstatter den sidste tekstblok.
      if (event.kind === 'scan_correction') {
        const p = (event.payload ?? {}) as {
          run_id?: unknown; surface_id?: unknown; revision?: unknown
          block_id?: unknown; start?: unknown; end?: unknown
          previous?: unknown; corrected?: unknown; reason?: unknown
        }
        const raa = p.corrected
        // Kun en ægte streng er en korrektion. Et tal (`42`) blev tidligere
        // kastet til `"42"` og overskrev hele svaret — målt i test 25/10.
        if (typeof raa !== 'string' || !raa) return state
        const corrected = raa
        // Surface-bound corrections address one proven UTF-16 span inside one
        // identified block. Identity, revision, and span must all be present; the old bytes must still
        // match, otherwise this is stale/replayed and cannot mutate the view.
        if (p.surface_id != null || p.block_id != null) {
          const blokId = p.block_id
          const start = p.start
          const end = p.end
          if (typeof p.surface_id !== 'string' || !p.surface_id
            || typeof p.revision !== 'number' || !Number.isSafeInteger(p.revision) || p.revision < 1
            || typeof blokId !== 'string' || !blokId
            || typeof start !== 'number' || !Number.isSafeInteger(start) || start < 0
            || typeof end !== 'number' || !Number.isSafeInteger(end) || end <= start
            || typeof p.previous !== 'string' || !p.previous
            || (p.run_id && p.run_id !== state.activeRunId)) return state
          const index = state.blocks.findIndex((b) => b?.type === 'text' && b.blokId === blokId)
          const current = state.blocks[index]
          if (!current || current.type !== 'text') return state
          // `start`/`end` gælder blokken som den blev STREAMET. Tidligere
          // rettelser i samme blok har flyttet teksten, og et genspillet event
          // må ikke ramme igen — derfor huskes hver flade på blokken. En replay
          // af `content_block_start` føder blokken på ny og glemmer listen.
          const noegle = `${p.surface_id}:${p.revision}`
          const rettede = current.rettedeFlader ?? []
          if (rettede.some((r) => r.noegle === noegle)) return state
          // Gap-detektion: revisioner pr. flade er sammenhængende fra 1. Et
          // hul betyder et tabt patch — vi anvender IKKE det nye (det hviler
          // på en tilstand vi ikke har) og beder om et snapshot.
          // (Et genspil af en ældre revision rammer aldrig hullet og genanvendes.)
          const sidst = state.fladeRevisioner?.[p.surface_id] ?? 0
          if (p.revision > sidst + 1) {
            return { ...state, snapshotResync: { surfaceId: p.surface_id, forventet: sidst + 1, modtaget: p.revision } }
          }
          const skred = rettede.reduce((sum, r) => (r.start < start ? sum + r.delta : sum), 0)
          if (current.text.slice(start + skred, end + skred) !== p.previous) return state
          const blocks = state.blocks.slice()
          blocks[index] = {
            ...current,
            text: current.text.slice(0, start + skred) + corrected + current.text.slice(end + skred),
            rettedeFlader: [...rettede, { noegle, start, delta: corrected.length - (end - start) }],
          }
          return {
            ...state,
            blocks,
            fladeRevisioner: { ...(state.fladeRevisioner ?? {}), [p.surface_id]: Math.max(sidst, p.revision) },
            usage: { ...state.usage, output: estimateOutputTokens(blocks) },
          }
        }
        let sidste = -1
        for (let i = state.blocks.length - 1; i >= 0; i -= 1) {
          const b = state.blocks[i]
          if (b && b.type === 'text') { sidste = i; break }
        }
        if (sidste < 0) {
          // Ingen text-blok endnu (kan ske ved sen tilkobling): den korrigerede
          // tekst ER svaret, så den bliver den levende tekst.
          return { ...state, provisionalText: corrected }
        }
        const current = state.blocks[sidste]
        if (!current || current.type !== 'text' || current.text === corrected) return state
        const blocks = state.blocks.slice()
        blocks[sidste] = { ...current, text: corrected }
        return {
          ...state,
          blocks,
          // Pacingen skriver stadig til den gamle tekst; den korrigerede er
          // facit, så den levende rest må ikke overskrive den bagefter.
          provisionalText: '',
          usage: { ...state.usage, output: estimateOutputTokens(blocks) },
        }
      }
      // SSE-v2 oversætter den gamle strøm og pakker UKENDTE event-navne som
      // `system_event` med `kind = event_name`. Etiketten kom derfor aldrig
      // frem til `case 'tool_round_label'` ovenfor — målt i produktion 14/9.
      if (event.kind === 'skill_surface') {
        return medSkillFlade(state, (event.payload ?? {}) as { matches?: unknown; primary?: unknown })
      }
      // Reaktionen lander i samme bølge som `react_to_message` blev kørt —
      // se `liveReaktioner` i StreamState. Uden denne gren ventede emojiet på
      // næste poll, altså op til 3 s eller til tur-slut (Bjørn 10/12-2026).
      if (event.kind === 'reaction') {
        const p = (event.payload ?? {}) as { message_id?: unknown; reaction?: unknown }
        const mid = typeof p.message_id === 'string' ? p.message_id : ''
        if (!mid) return state
        const emoji = typeof p.reaction === 'string' ? p.reaction : ''
        const next = { ...(state.liveReaktioner ?? {}) }
        if (emoji) next[mid] = emoji
        else delete next[mid]
        return { ...state, liveReaktioner: next }
      }
      if (event.kind === 'tool_round_label') {
        const p = (event.payload ?? {}) as { etiket?: string; tool_use_ids?: string[]; tanke_resume?: string }
        return medEtiket(state, p.etiket, p.tool_use_ids, p.tanke_resume)
      }
      // run-event bærer det rigtige run_id (message_start har det tomt).
      if (event.kind === 'run') {
        const rp = event.payload as { run_id?: string; origin?: string }
        if (!rp.run_id) return state
        // En SELVSTÆNDIG tur (wakeup, heartbeat, rutine) er ikke en runde i
        // brugerens tur, selv om den lander i samme session med et nyt run-id.
        // Serveren kender svaret — `origin` er tom for brugerens egen tur.
        //
        // Tjekket står FØR runde-grenen og hviler på en MARKØR, ikke på
        // `activeRunId`. `message_start` kommer nemlig før denne frame
        // (sse_v2's fallback-gren emitter den først), så `activeRunId` er
        // allerede skiftet når origin ankommer — og et `activeRunId !== run_id`
        //-tjek kunne derfor aldrig se at turen var ny. Målt 11/11-2026: en
        // wakeup's arbejdslinje blev flettet ind i den forrige besked på en
        // klient der HAVDE origin-feltet i bundlen.
        if (Boolean(rp.origin) && state.selvstaendigRunId !== rp.run_id) {
          return {
            ...initialStreamState(),
            status: 'working',
            activeRunId: rp.run_id,
            selvstaendigRunId: rp.run_id,
            model: state.model,
            provider: state.provider,
            lane: state.lane,
            turStart: Date.now(),
            turId: nytTurId(),
          }
        }
        // En run-frame kan være den første frame ved follow/reconnect. Er id'et
        // nyt, må intet visuelt arbejde fra den forrige tur følge med over.
        if (state.activeRunId && state.activeRunId !== rp.run_id) {
          // Er svaret låst, er dette en RUNDE i samme tur — ikke en ny besked.
          // Før wipede denne frame blokke, lås og turStart, og skærmen blev
          // tom midt i et svar brugeren allerede læste.
          if (state.svarLaast) {
            return {
              ...state,
              status: 'working',
              activeRunId: rp.run_id,
              workingStep: null,
              // Runden ER arbejde: hovedet skal folde ud, så dens tekst er
              // synlig mens den kører — ikke først når streamen slutter.
              arbejdeEfterSvar: true,
            }
          }
          return {
            ...initialStreamState(),
            status: 'working',
            activeRunId: rp.run_id,
            model: state.model,
            provider: state.provider,
            lane: state.lane,
            turStart: Date.now(),
            turId: nytTurId(),
          }
        }
        return { ...state, activeRunId: rp.run_id }
      }
      if (event.kind === 'run_recovery') {
        const p = event.payload as { reason?: string; message?: string; continuing?: boolean; ryddet?: boolean }
        // Han trykkede det vaek. Banneret havde ingen knap overhovedet, saa et
        // varsel der overlevede sin egen ryddevej kunne ikke fjernes af nogen.
        if (p.ryddet) return { ...state, recoveryNotice: undefined }
        if (!p.message) return state
        return {
          ...state,
          recoveryNotice: {
            reason: p.reason || 'unknown',
            message: p.message,
            continuing: p.continuing !== false,
          },
        }
      }
      // Phase 2: tool_result formidler en tool_use-blocks udfald (status)
      // bundet til tool_use_id.
      if (event.kind === 'tool_result') {
        const tr = event.payload as { tool_use_id?: string; status?: string; result?: string }
        if (!tr.tool_use_id) return state
        // b && : state.blocks kan være SPARSOMT (foldede tool_result-content-blok-
        // indices efterlader undefined-huller) → `b.type` på et hul crashede hele
        // reduceren → sort skærm (Bjørn 10. jul, dual-emit content-blok+system_event).
        const medieIdx = state.blocks.findIndex((b) => !!b && b.type === 'image_generation_call' && b.id === tr.tool_use_id)
        if (medieIdx >= 0) {
          const mappet = udfaldsStatus(tr.status)
          if (mappet === 'running' || !mappet) return state
          const medieBlocks = state.blocks.slice()
          medieBlocks[medieIdx] = lukMediePart(medieBlocks[medieIdx], mappet)
          return { ...state, blocks: medieBlocks }
        }
        const idx = state.blocks.findIndex((b) => b && b.type === 'tool_use' && b.id === tr.tool_use_id)
        if (idx < 0) return state
        const mapped = udfaldsStatus(tr.status)
        const blocks = state.blocks.slice()
        const b = blocks[idx]
        if (b && b.type === 'tool_use') blocks[idx] = {
          ...b,
          status: mapped ?? b.status,
          result: tr.result ?? b.result,
          liveOutput: undefined,
          liveOutputSeq: undefined,
          liveOutputTruncated: undefined,
        }
        return { ...state, blocks }
      }
      if (event.kind !== 'working_step') return state // ukendt kind → ignorér gracefully
      const p = event.payload as { tool_id?: string; status?: string; result?: string; detail?: string; action?: string; run_id?: string; round_key?: string }
      // ── STEPPET HØRER TIL ET RUN (1/12-2026) ────────────────────────────
      //
      // `workingStep` er global i state, men beskrivelsen tilhører ÉN
      // rundelinje. En wakeup i samme session har sit eget run-id og skriver i
      // samme state — uden denne vagt kunne dens statusopdatering ændre den
      // forrige turs beskrivelse. Mangler `run_id` (ældre replay), bevares
      // bagudkompatibiliteten: så er der intet at kontrollere imod.
      if (p.run_id && state.activeRunId && p.run_id !== state.activeRunId) return state
      // ── Thinking rydder stadig beskrivelsen (1/12-2026) ─────────────────
      //
      // Fristelsen var at lade `detail` fra et thinking-step opdatere linjen
      // direkte. Det må vi ikke: serverens thinking-details er INTERNE —
      // «Thinking via deepseek/…», «Tænker videre · runde N», «Generation
      // complete», «Grounding response from N capability results» — og
      // `isMeaningfulStatus` accepterer dem alle (målt: alle fire returnerer
      // true). De ville derfor lække både ind i code modes rundelinje OG i
      // Chat Modes synteseskinne, som læser samme `workingStep` gennem
      // `synthesisLines` → `visibleSynthesis` → `calmStatus`.
      //
      // Bjørns krav («Thinking mellem værktøjskald skal kunne opdatere den
      // levende beskrivelse») opfyldes i PRÆSENTATIONEN: når intet kald
      // kører, står linjen i nutid som «Tænker» i stedet for at falde til
      // datid. Dermed er Chat Modes datakilde uændret — den ser præcis det
      // samme som før, og det er beviset for at dens adfærd ikke skred.
      // ── Steppet hører til en RUNDE (autoritativ `round_key`) ──────────────
      //
      // Et run har mange runder. Et forsinket step fra en tidligere runde må ikke ændre den aktuelle rundelinjes beskrivelse:
      // det opdaterer kun sit eget kalds status (nedenfor), aldrig den fælles `workingStep`. Uden `round_key` (ældre server)
      // er der intet at afgøre ud fra, og adfærden er uændret.
      const forsinket = !!p.round_key && !!state.aktuelRunde && p.round_key !== state.aktuelRunde
      const runde = p.round_key ?? state.aktuelRunde ?? null
      if (p.action === 'thinking' && !p.tool_id) return forsinket ? state : { ...state, workingStep: null, workingStepRunde: runde }
      // Surface seneste progress-tekst (også steps uden tool_id).
      const step = p.detail ?? p.action ?? state.workingStep
      const tekst = forsinket ? { workingStep: state.workingStep, workingStepRunde: state.workingStepRunde } : { workingStep: step, workingStepRunde: runde }
      if (!p.tool_id) return forsinket ? state : { ...state, ...tekst }
      // b && : sparsomt-hul-guard (samme rod som tool_result ovenfor).
      const idx = state.blocks.findIndex((b) => b && b.type === 'tool_use' && b.id === p.tool_id)
      if (idx < 0) return { ...state, ...tekst }
      const blocks = state.blocks.slice()
      const b = blocks[idx]
      if (b && b.type === 'tool_use') {
        const nextStatus = (p.status as 'running' | 'done' | 'error') ?? b.status
        const terminal = nextStatus === 'done' || nextStatus === 'error'
        blocks[idx] = {
          ...b,
          status: nextStatus,
          result: p.result ?? b.result,
          liveOutput: terminal ? undefined : b.liveOutput,
          liveOutputSeq: terminal ? undefined : b.liveOutputSeq,
          liveOutputTruncated: terminal ? undefined : b.liveOutputTruncated,
        }
      }
      return { ...state, blocks, ...tekst }
    }

    case 'message_delta':
      return {
        ...state,
        recoveryNotice: ['end_turn', 'completed'].includes(event.delta.stop_reason)
          ? undefined
          : state.recoveryNotice,
        usage: {
          ...state.usage,
          // input kommer i message_delta (v2 message_start bærer ikke usage) —
          // bruges af context-ringen (#9). Behold tidligere ved 0.
          input: event.usage.input_tokens || state.usage.input,
          output: event.usage.output_tokens,
          cacheHit: event.usage.cache_hit_tokens ?? state.usage.cacheHit,
          cacheMiss: event.usage.cache_miss_tokens ?? state.usage.cacheMiss,
          // `??`, ikke `||`: en maalt 0 er et svar, og `||` ville kaste den
          // vaek sammen med `null`. Serveren udelader feltet naar det ikke
          // kunne maales, saa `undefined` betyder «behold hvad vi havde».
          ttftMs: event.usage.ttft_ms ?? state.usage.ttftMs,
          tokPerSek: event.usage.tok_per_sek ?? state.usage.tokPerSek,
        },
      }

    case 'message_stop': {
      // Svaret er slut: intet kører længere. Et kald hvis resultat aldrig kom,
      // stod ellers og pulserede under et færdigt svar.
      const blocks = lukTanker(state.blocks, Date.now()).map((b) =>
        b && b.type === 'tool_use' && (b.status ?? 'running') === 'running' ? { ...b, status: 'done' as const }
        : b && b.type === 'image_generation_call' && b.status === 'running' ? lukMediePart(b, 'done') : b)
      let blokTaeller = state.blokTaeller
      if (state.provisionalMissingBlockIndex != null && state.provisionalText) {
        blocks[state.provisionalMissingBlockIndex] = {
          type: 'text', text: state.provisionalText,
          phase: state.finalAnswerStarted ? 'final_answer' : 'commentary',
          // Også denne fødsel stemples. Ellers fik en blok der kom ind via
          // `message_stop` ingen identitet, og `kildeNoegle` faldt tilbage til
          // forekomst-tælleren — som skifter når listen forskubbes.
          blokId: `b${blokTaeller}`,
        }
        blokTaeller += 1
      }
      return { ...state, status: 'done', blocks, blokTaeller, provisionalText: '',
        skipTur: false,
        // Turens ur skal stå stille fra nu af — og blive stående i hovedet.
        // (Bjørn 17/10-2026: «ueret skal osse når strømmen er forbi».)
        turSlut: state.turSlut ?? Date.now(),
        // Låsen bliver (svaret skal stadig ikke rives op), men der kører ikke
        // længere noget arbejde — så hovedet må folde sammen igen.
        arbejdeEfterSvar: false,
        provisionalBlockIndex: null, provisionalMissingBlockIndex: null }
    }

    case 'tool_round_label':
      // Den DIREKTE form (SSE-v1). Den indpakkede kommer som `system_event` —
      // se `medEtiket`.
      return medEtiket(state, event.etiket, event.tool_use_ids, event.tanke_resume)

    case 'skill_surface':
      return medSkillFlade(state, event)

    case 'ping':
      return state

    default:
      return state
  }
}
