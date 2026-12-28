import { apiFetch } from './apiClient'
import type { ApiConfig } from './types'

/**
 * Mobilens render-ack-koordinator — port af desks `renderAck.ts` (samme
 * kontrakt mod POST /chat/render-ack). Ephemeral, connection-scoped client
 * claims. Never persisted or logged.
 *
 * Serveren udsteder et PRIVAT tilbud (`flade_ack_offer`) pr. flade på den
 * forbindelse der modtog svaret. Klienten kvitterer først når fladen
 * FAKTISK er monteret (`rendered`), og melder `render_failed` kun når en
 * komponent forsøgte at montere og målte en fejl. En flade der aldrig blev
 * præsenteret er ukendt — aldrig fejlet.
 *
 * To kæder mødes her, og begge bevares på ÉN koordinator-instans:
 *
 * - Jarvis' main-kæde: koordinatoren oprettes pr. tur i `renderAckStore`
 *   (`baseUrl`/`token`/`turn`), komponenter kvitterer med span + turn
 *   (`mounted(blockIndex, start, end, turn)`), og `render_failed` har
 *   retry-/utilgængeligheds-mekanikken fra desk.
 * - PR-kæden: `streamClient` opretter/genbruger koordinatoren på selve
 *   strømmen (`ApiConfig` + session), binder den til runnet (`bindRun`)
 *   og genforbindelsen (`reconnect()`), og komponenter kan kvittere med
 *   den FULDE identitet (`FladeIdentitet`).
 *
 * Attributionen er identitets-bundet, ikke kun span-baseret. Et span
 * (`blockIndex`/`start`/`end`) alene kan ikke skelne to flader med samme
 * position i hver sin besked, session eller run — så en mount af flade B
 * kunne kvittere tilbuddet for flade A, og serveren ville bruge den
 * forkerte kvittering som bevis for hvad brugeren så. Derfor binder
 * koordinatoren sig til én session, ét run og én forbindelse ad gangen,
 * og identitets-vejen kontrollerer hele identiteten:
 *
 * - `sessionId` + `runId`: hvilken samtale og hvilket run fladen tilhører.
 * - `blockIndex`: blokkens OPRINDELIGE strømindeks, fanget før nogen
 *   filtrering (`withoutPauseAsk`, pacering, commit) flytter rundt på
 *   positionerne i den viste liste. Se `medOprindeligtIndeks`.
 * - `start`/`end`: fencens UTF-16-span i blokken.
 * - Forbindelsen bindes af koordinatoren selv: den accepterer kun tilbud
 *   fra én forbindelse ad gangen, og `reconnect()` ugyldiggør alt fra den
 *   døde forbindelse — ventende tilbud, forbrugte tilbud, `rendered`-
 *   mærker og ventende fejl-meldinger — så et `interactive_ready` aldrig
 *   kan følge op på en nonce fra en forbindelse der ikke findes længere.
 *   Kender kalderen forbindelsens id, kan det lægges i `forbindelse` og
 *   bliver da også kontrolleret.
 *
 * Kan identiteten ikke bevises entydigt, sendes INGEN kvittering — et gæt
 * ville være værre end et hul.
 */
export interface RenderOffer {
  type: 'flade_ack_offer'
  session_id: string
  run_id: string
  connection_id: string
  surface_id: string
  revision: number
  nonce: string
  block_index: number
  start: number
  end: number
}

/** Den monterede flades fulde identitet. Alle felter undtagen `forbindelse` er påkrævede. */
export interface FladeIdentitet {
  sessionId: string
  runId: string
  /** Oprindeligt strømindeks — ikke positionen i en filtreret visningsliste. */
  blockIndex: number
  start: number
  end: number
  /** Forbindelsens id, hvis kalderen kender det. Kontrolleres når sat. */
  forbindelse?: string
}

/** @deprecated Brug `FladeIdentitet` — et span alene kan kvittere den forkerte flade. */
export type FladeSpan = FladeIdentitet

export function identitetNoegle(i: FladeIdentitet): string {
  return `${i.sessionId}|${i.runId}|${i.forbindelse ?? ''}|${i.blockIndex}:${i.start}:${i.end}`
}

export type MedOprindeligtIndeks<T> = T & { oprindeligBlokIndeks: number }

/**
 * Stemplet blokkenes oprindelige indeks på dem FØR filtrering.
 *
 * `withoutPauseAsk` (og enhver anden filtrering/pacering) fjerner blokke fra
 * den viste liste, så en flade efter den fjernede blok rykker én position
 * frem. Bruger attributionen positionen i den filtrerede liste som
 * `blockIndex`, peger den på naboblokkens tilbud: mount af B kvitterer A.
 * Annotér derfor først, filtrér bagefter — indekset følger blokken.
 *
 * Første stempel vinder: gen-annotering af en allerede filtreret liste må
 * ikke overskrive det oprindelige indeks med den nye position.
 *
 * `-1` er et bevidst ukendt-stempel (syntetisk foreløbig tekst før commit,
 * se `visibleStreamBlocks`): det bevares som -1 og må aldrig erstattes med
 * positionen, ellers kvitterer den foreløbige blok en anden bloks tilbud.
 */
export function medOprindeligtIndeks<T extends object>(
  blokke: readonly T[],
): Array<MedOprindeligtIndeks<T>> {
  return blokke.map((blok, i) => {
    const eksisterende = (blok as { oprindeligBlokIndeks?: unknown }).oprindeligBlokIndeks
    const indeks = eksisterende === -1
      || (Number.isSafeInteger(eksisterende) && (eksisterende as number) >= 0)
      ? (eksisterende as number)
      : i
    return { ...blok, oprindeligBlokIndeks: indeks }
  })
}

type Pending = { offer: RenderOffer; expires: number }

/**
 * Efter `finish()` (runtime-terminal) lever et modtaget tilbud videre, indtil præsentationen er færdig eller ticketens levetid er gået — den samme
 * levetid serveren giver en terminal ticket (`flade_late_tickets._TERMINAL_SECONDS` = 120 s). Terminal er ikke slutningen på PRÆSENTATIONEN: teksten pacés
 * ud i klienten, så en flade monteres typisk 4–17 s efter terminal. Serveren registrerer en sen positiv kvittering (`flade_late_positive`).
 */
const TICKET_LEVETID_EFTER_TERMINAL_MS = 120_000

/** Hvor et tilbud står: afventer endnu præsentation (hverken monteret eller fejlet), monteret (positiv kvittering sendt), fejlet (render_failed meldt) eller ukendt. */
export type TilbudsStatus = 'afventer_praesentation' | 'monteret' | 'fejlet' | 'ukendt'

const erId = (s: unknown): s is string =>
  typeof s === 'string' && s.length > 0 && s.length <= 200

/**
 * Én aktiv koordinator ad gangen (én levende strøm), samme mønster som
 * fladeLog-senderen. Komponenter på identitets-vejen kvitterer gennem den;
 * er der ingen, er der intet at kvittere for. Main-kædens tur-koordinator
 * (`renderAckStore`) registrerer sig selv her ved oprettelsen, så begge
 * veje rammer samme instans i stedet for hver sin kopi af tilbuddet.
 */
let aktiv: RenderAckCoordinator | null = null
export function saetRenderAck(c: RenderAckCoordinator | null): void { aktiv = c }
export function hentRenderAck(): RenderAckCoordinator | null { return aktiv }

/**
 * Den aktive koordinator til denne session — genbrugt, ikke erstattet.
 * Send-, genoptag- og follow-vejene møder samme strøm; opretter hver sin
 * koordinator og overskriver den globale plads, står tur-koordinatoren
 * (span/turn) og handler-koordinatoren (identitet) med hver sin kopi af
 * tilbuddet, og samme flade kan kvitteres to gange. Kun en død/terminal
 * eller fremmed sessions koordinator erstattes.
 */
export function hentEllerOpretRenderAck(
  config: ApiConfig,
  sessionId: string,
): RenderAckCoordinator {
  if (aktiv?.erAktiv && aktiv.sessionId === sessionId) return aktiv
  const koordinator = new RenderAckCoordinator(config, sessionId)
  aktiv = koordinator
  return koordinator
}

type BodySender = (body: Record<string, unknown>) => Promise<unknown>

export class RenderAckCoordinator {
  private readonly pending: Pending[] = []
  private readonly listeners = new Set<() => void>()
  private readonly abortController = new AbortController()
  private run = ''
  private connection = ''
  /** Stiger ved hver genforbindelse, så en komponent kan skelne epoker. */
  private epoke = 0
  private live = true
  private finished = false
  private expiryTimer: ReturnType<typeof setTimeout> | undefined
  private responseTimer: ReturnType<typeof setTimeout> | undefined
  private retryDeadlineReached = false
  private readonly failures = new Map<string, { body: string; key: string; waiting: boolean; timer?: ReturnType<typeof setTimeout> }>()
  private readonly unavailable = new Set<string>()
  /** Spans der allerede har fået en positiv `rendered`-kvittering. */
  private readonly rendered = new Set<string>()
  /**
   * Tilbud der allerede er accepteret på denne forbindelse
   * (`connection|surface|nonce`). Dedup i `offer()` må ikke kun se på
   * ventende tilbud: et gentaget tilbud EFTER forbrug (rendered/failed)
   * ville ellers lægge sig som nyt ventende og give en anden `rendered`
   * for samme nonce. Ryddes ved `reconnect()` — et friskt tilbud på den
   * nye forbindelse er en ny kvittering, ikke en dublet.
   */
  private readonly accepterede = new Set<string>()
  /** Det forbrugte tilbud pr. span, så `interactive_ready` kan følge op på samme nonce. */
  private readonly consumed = new Map<string, RenderOffer>()
  /** Blok-identitet → strømindeks. Den COMMITTEDE besked erstatter de levende blokke, men bevarer `blokId`; uden dette tabes attributionen ved commit. */
  private readonly blokke = new Map<string, number>()
  /** `rendered`-POST'ens løfte pr. span, så `interactive_ready` kan sendes EFTER det (serialisering). */
  private readonly renderedSvar = new Map<string, Promise<unknown>>()
  private version = 0

  // Transport: enten main-kædens rå fetch (baseUrl/token) eller PR-kædens
  // body-sender (apiFetch via ApiConfig). Config læses levende, så et
  // fornyet token i samme objekt slår igennem.
  private readonly config: ApiConfig | null
  private readonly fastBaseUrl: string
  private readonly fastToken: string
  private readonly fetchSend: typeof fetch | null
  private readonly bodySend: BodySender | null
  private readonly session: string
  private readonly clock: () => number
  private readonly turn: string
  private readonly onLateFailureAccepted?: (session: string) => void

  /** Main-kæden: én koordinator pr. tur (`renderAckStore.beginRenderAckTurn`). */
  constructor(baseUrl: string, token: string, session: string, send?: typeof fetch,
              clock?: () => number, turn?: string,
              onLateFailureAccepted?: (session: string) => void)
  /** PR-kæden: koordinator på selve strømmen (`streamClient`/`StreamContext`). */
  constructor(config: ApiConfig, session: string, send?: BodySender, run?: string)
  constructor(
    a: string | ApiConfig,
    b: string,
    c?: string | BodySender,
    d?: typeof fetch | string,
    e?: () => number,
    f?: string,
    g?: (session: string) => void,
  ) {
    if (typeof a === 'object') {
      this.config = a
      this.session = b
      this.bodySend = (c as BodySender | undefined)
        ?? ((body) => apiFetch(a, '/chat/render-ack', { method: 'POST', body }))
      this.run = erId(d) ? d : ''
      this.fastBaseUrl = ''
      this.fastToken = ''
      this.fetchSend = null
      this.clock = () => performance.now()
      this.turn = ''
      this.onLateFailureAccepted = undefined
    } else {
      this.config = null
      this.fastBaseUrl = a
      this.fastToken = b
      this.session = c as string
      this.fetchSend = (d as typeof fetch | undefined) ?? fetch
      this.bodySend = null
      this.clock = e ?? (() => performance.now())
      this.turn = f ?? ''
      this.onLateFailureAccepted = g
      // Tur-koordinatoren er den aktive: identitets-vejen (`hentRenderAck`)
      // skal ramme samme instans som span/turn-vejen (`getRenderAck`).
      if (this.turn) aktiv = this
    }
  }

  private get baseUrl(): string { return this.config?.apiBaseUrl ?? this.fastBaseUrl }
  private get token(): string { return this.config?.authToken ?? this.fastToken }

  get turnId(): string { return this.turn }
  get sessionId(): string { return this.session }
  /** Runnet koordinatoren er bundet til ('' = endnu ubundet). */
  get bundetRunId(): string { return this.run }
  /** Levende og ikke terminal: kan stadig modtage tilbud på en ny strøm. */
  get erAktiv(): boolean { return this.live && !this.finished }
  get forbindelsesEpoke(): number { return this.epoke }

  /**
   * Bind koordinatoren til et run, så snart strømmen kender det
   * (`onRunId`). Første binding vinder: en koordinator skifter aldrig run —
   * et nyt run får en ny koordinator. Returnerer om den nu er bundet til
   * netop dette run.
   */
  bindRun(runId: string): boolean {
    if (!this.live || !erId(runId)) return false
    if (!this.run) this.run = runId
    return this.run === runId
  }

  /**
   * Besked når tilbud/forbindelse ændrer sig. En flade kan montere FØR dens
   * tilbud ankommer, og efter en genforbindelse udstedes et nyt tilbud til
   * en flade der stadig står monteret — uden dette signal ville begge dele
   * blive tavse huller i stedet for kvitteringer.
   */
  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener)
    return () => { this.listeners.delete(listener) }
  }
  snapshot = (): number => this.version

  private varsle(): void {
    this.version++
    for (const listener of this.listeners) {
      try { listener() } catch { /* en lytter må ikke vælte kvitteringen */ }
    }
  }

  unavailableFor(blockIndex: number, start: number, end: number, turn: string): boolean {
    return turn === this.turn && this.unavailable.has(`${blockIndex}:${start}:${end}`)
  }

  /** Kaldes fra strømmen når en tekstblok åbnes: knytter serverens `blok_id` til det strømindeks tilbuddets `block_index` refererer til. */
  noteBlock(streamIndex: number, blokId: unknown): void {
    if (!this.live || typeof blokId !== 'string' || !blokId || blokId.length > 200 || !Number.isSafeInteger(streamIndex) || streamIndex < 0) return
    if (this.blokke.size >= 256 && !this.blokke.has(blokId)) return
    this.blokke.set(blokId, streamIndex)
  }

  /** Attribution for en committet blok med kendt `blokId` (ellers undefined). Tilbuddet matcher stadig på blok/start/slut og surface-tekstens position. */
  attribution(blokId: string | undefined): { ackTurn: string; streamIndex: number } | undefined {
    if (!this.live || !this.turn || !blokId) return undefined
    const i = this.blokke.get(blokId)
    return i === undefined ? undefined : { ackTurn: this.turn, streamIndex: i }
  }

  /**
   * ROD-ÅRSAG (målt 25/12-2026 i Bjørns klient): `this.send(...)` kalder den globale `fetch` som METODE på koordinatoren, og browseren afviser det med
   * `TypeError: Illegal invocation`. Fejlen blev kastet synkront inde i `try {}` og slugt (`loss is unknown`), så INGEN kvittering — hverken rendered,
   * interactive_ready eller render_failed — er nogensinde nået serveren fra en rigtig browser. Tests brugte en mock, som ikke har den begrænsning.
   * Funktionen hentes derfor først ud i en lokal og kaldes UDEN `this`.
   * Body-senderen (apiFetch-vejen) kaldes tilsvarende uden `this`. Dens
   * løfte returneres UÆNDRET (ingen ekstra `.then`-normalisering):
   * `interactive_ready` er serialiseret efter `rendered`-løftet, og et
   * ekstra microtask-hop ville forsinke den. En sender der vil styre
   * fejl-retry'en kan returnere `{ status }`; ellers er et løst løfte
   * succes og et kastet/afvist løfte en fejl, som retry'en håndterer.
   */
  private post(body: Record<string, unknown>): Promise<{ status: number }> {
    if (this.bodySend) {
      const send = this.bodySend
      const svar = send(body)
      const loefte = svar && typeof (svar as { then?: unknown }).then === 'function'
        ? svar
        : Promise.resolve(svar)
      return loefte as Promise<{ status: number }>
    }
    const send = this.fetchSend!
    return send(new URL('/chat/render-ack', this.baseUrl).toString(), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${this.token}` },
      body: JSON.stringify(body), cache: 'no-store', signal: this.abortController.signal,
    })
  }

  offer(input: unknown): void {
    if (!this.live || this.finished || !this.token || !input || typeof input !== 'object') return
    const x = input as Partial<RenderOffer>
    if (x.type !== 'flade_ack_offer' || x.session_id !== this.session || !erId(x.run_id)
        || !erId(x.connection_id) || !erId(x.surface_id) || !erId(x.nonce)
        || !Number.isSafeInteger(x.revision) || x.revision !== 1
        || !Number.isSafeInteger(x.block_index) || x.block_index! < 0
        || !Number.isSafeInteger(x.start) || x.start! < 0 || !Number.isSafeInteger(x.end) || x.end! <= x.start!) return
    if ((this.run && this.run !== x.run_id) || (this.connection && this.connection !== x.connection_id)) return
    if (this.pending.length >= 32 || this.pending.some(p => p.offer.surface_id === x.surface_id)) return
    const noegle = `${x.connection_id}|${x.surface_id}|${x.nonce}`
    if (this.accepterede.has(noegle) || this.accepterede.size >= 256) return
    this.accepterede.add(noegle)
    this.run = x.run_id
    this.connection = x.connection_id
    // Et tilbud følger FLADENS PRÆSENTATION, ikke modtagelsestidspunktet (24/12-2026): teksten pacés ud i klienten, så en flade kan først blive
    // monteret mange sekunder efter at tilbuddet kom — den gamle 2 s-regel fra modtagelsen gjorde det til en stille race som næsten altid tabte.
    // Mens kørslen er live gælder tilbuddet (serveren afviser selv det der er forældet eller terminalt); efter `finish()` får det en kort nåde.
    this.pending.push({ offer: x as RenderOffer, expires: Number.POSITIVE_INFINITY })
    this.varsle()
  }

  /**
   * Hvor står dette span? En flade der aldrig blev præsenteret (fx foldet i arbejdsområdet eller endnu ikke pacet ud) er `ukendt`/`afventer` —
   * ALDRIG `fejlet`: render_failed meldes kun af en komponent der faktisk forsøgte at montere og målte en fejl.
   */
  status(blockIndex: number, start: number, end: number, turn = ''): TilbudsStatus {
    if (turn !== this.turn) return 'ukendt'
    const span = `${blockIndex}:${start}:${end}`
    if (this.rendered.has(span)) return 'monteret'
    for (const f of this.failures.values()) if (f.key === span) return 'fejlet'
    const ventende = this.pending.some(p => p.offer.block_index === blockIndex && p.offer.start === start && p.offer.end === end && this.clock() < p.expires)
    return ventende ? 'afventer_praesentation' : 'ukendt'
  }

  /** Returnerer om kvitteringen blev sendt. `false` = intet entydigt tilbud (endnu) — prøv igen ved næste varsel. */
  mounted(identitet: FladeIdentitet): boolean
  mounted(blockIndex: number, start: number, end: number, turn?: string): boolean
  mounted(a: FladeIdentitet | number, b?: number, c?: number, d?: string): boolean {
    return this.report(a, b, c, d, 'rendered')
  }

  failed(identitet: FladeIdentitet): boolean
  failed(blockIndex: number, start: number, end: number, turn?: string): boolean
  failed(a: FladeIdentitet | number, b?: number, c?: number, d?: string): boolean {
    return this.report(a, b, c, d, 'render_failed')
  }

  /**
   * En flade der kan betjenes er monteret OG dens håndtag findes i DOM'en.
   * Serveren accepterer kun dette udfald EFTER `rendered` for samme tilbud —
   * derfor sendes det som en opfølgning, aldrig i stedet for.
   */
  interactive(identitet: FladeIdentitet): boolean
  interactive(blockIndex: number, start: number, end: number, turn?: string): boolean
  interactive(a: FladeIdentitet | number, b?: number, c?: number, d?: string): boolean {
    return this.report(a, b, c, d, 'interactive_ready')
  }

  private report(
    a: FladeIdentitet | number,
    b: number | undefined,
    c: number | undefined,
    d: string | undefined,
    outcome: 'rendered' | 'interactive_ready' | 'render_failed',
  ): boolean {
    if (!this.live) return false
    // Normalisér de to kaldeformer til (span + evt. identitet). Identitets-
    // vejen kontrollerer hele identiteten, før noget overhovedet matches:
    // forkert session eller run er en anden flade, uanset hvor ens span'et
    // er. Span/turn-vejen kontrollerer turnen mod tur-koordinatorens.
    let blockIndex: number
    let start: number
    let end: number
    let identitet: FladeIdentitet | null = null
    if (typeof a === 'object') {
      if (!a) return false
      identitet = a
      blockIndex = a.blockIndex
      start = a.start
      end = a.end
      if (a.sessionId !== this.session || !erId(a.runId)
        || (this.run && this.run !== a.runId)
        || (a.forbindelse !== undefined
          && (!erId(a.forbindelse) || a.forbindelse !== this.connection))) return false
    } else {
      if ((d ?? '') !== this.turn) return false
      blockIndex = a
      start = b as number
      end = c as number
    }
    if (!Number.isSafeInteger(blockIndex) || blockIndex < 0
      || !Number.isSafeInteger(start) || start < 0
      || !Number.isSafeInteger(end) || end <= start) return false
    const span = `${blockIndex}:${start}:${end}`
    let offer: RenderOffer
    if (outcome === 'interactive_ready') {
      // Serveren accepterer kun dette EFTER `rendered` for samme tilbud.
      // Uden en allerede forbrugt positiv kvittering er der intet at følge
      // op på — og tilbuddet må ikke forbruges af et for tidligt forsøg.
      if (!this.rendered.has(span)) return false
      const used = this.consumed.get(span)
      if (!used || used.connection_id !== this.connection) return false
      if (identitet && (used.session_id !== identitet.sessionId
        || used.run_id !== identitet.runId)) return false
      // Opfølgning på det allerede forbrugte tilbud — samme nonce, samme
      // revision. Tilbuddet fjernes her, så en gentagen melding ikke sender
      // igen: serveren afviser den som duplikat.
      this.consumed.delete(span)
      offer = used
    } else {
      const candidates = this.pending.filter(p =>
        p.offer.block_index === blockIndex
        && p.offer.start === start && p.offer.end === end
        && p.offer.connection_id === this.connection
        && this.clock() < p.expires
        && (!identitet || (p.offer.session_id === identitet.sessionId
          && p.offer.run_id === identitet.runId)))
      if (candidates.length !== 1) return false
      offer = candidates[0]!.offer
      this.pending.splice(this.pending.indexOf(candidates[0]!), 1)
    }
    const body = {
      session_id: offer.session_id, run_id: offer.run_id,
      connection_id: offer.connection_id, surface_id: offer.surface_id,
      revision: offer.revision, nonce: offer.nonce, outcome,
    }
    if (outcome === 'render_failed') {
      const failure = { body: JSON.stringify(body), key: span, waiting: false, timer: undefined as ReturnType<typeof setTimeout> | undefined }
      this.failures.set(offer.nonce, failure)
      failure.timer = setTimeout(() => this.failures.delete(offer.nonce), 120000)
      this.sendFailure(offer.nonce)
      return true
    }
    try {
      // Serveren kræver `rendered` FØR `interactive_ready`: opfølgningen
      // sendes først når `rendered`-svaret er kommet (uanset status), ikke
      // samtidig — og kun hvis koordinatoren stadig lever til den tid.
      const foer = outcome === 'interactive_ready' ? this.renderedSvar.get(span) : undefined
      const afsendt = foer
        ? foer.then(() => (this.live ? this.post(body) : { status: 204 }))
        : this.post(body)
      const svar = afsendt.catch(() => { /* loss is unknown; never infer render failure */ })
      if (outcome === 'rendered') this.renderedSvar.set(span, svar)
      void svar
    } catch { /* loss is unknown */ }
    if (outcome === 'rendered') {
      this.rendered.add(span)
      this.consumed.set(span, offer)
    }
    return true
  }

  private sendFailure(nonce: string): void {
    const failure = this.failures.get(nonce)
    if (!this.live || !failure) return
    const discard = () => {
      if (failure.timer !== undefined) clearTimeout(failure.timer)
      if (this.failures.get(nonce) === failure) this.failures.delete(nonce)
      if (this.finished && this.retryDeadlineReached && this.failures.size === 0) this.close(false)
    }
    const retry = () => {
      if (!this.live || this.failures.get(nonce) !== failure) return
      if (this.retryDeadlineReached) { discard(); return }
      failure.waiting = true
      if (this.finished) {
        if (failure.timer !== undefined) clearTimeout(failure.timer)
        failure.timer = setTimeout(() => this.sendFailure(nonce), 100)
      }
    }
    failure.waiting = false
    try {
      void this.post(JSON.parse(failure.body) as Record<string, unknown>).then(response => {
        if (!this.live || this.failures.get(nonce) !== failure) return
        // Body-senderen (apiFetch) løser uden status ved succes: det er 204.
        const status = typeof response?.status === 'number' ? response.status : 204
        if (status === 503 && !this.unavailable.has(failure.key)) {
          this.unavailable.add(failure.key)
          this.varsle()
        }
        if (status === 425 || status >= 500) {
          retry()
        } else {
          if (status === 204 && this.unavailable.delete(failure.key)) {
            this.varsle()
          }
          if (status === 204 && this.finished) this.onLateFailureAccepted?.(this.session)
          discard()
        }
      }).catch(retry)
    } catch { retry() }
  }

  /**
   * Genforbindelse = ny forbindelse; alt fra den døde ugyldiggøres.
   * Ikke kun ventende tilbud: et forbrugt tilbud, et `rendered`-mærke
   * eller en ventende fejl-melding fra den gamle forbindelse må ikke lade
   * et senere `interactive_ready`/retry følge op på en nonce serveren
   * ikke længere kender. Session og run er de samme — det er forbindelsen
   * der er ny, og den stadig monterede flade kvitterer det friske tilbud.
   */
  reconnect(): void {
    if (!this.live || this.finished) return
    this.pending.length = 0
    this.consumed.clear()
    this.rendered.clear()
    // `accepterede` ryddes IKKE: nøglen indeholder connection_id, så et
    // friskt tilbud på den nye forbindelse passerer, mens en genafspilning
    // af den døde forbindelses tilbud stadig afvises som dublet.
    this.renderedSvar.clear()
    for (const failure of this.failures.values()) {
      if (failure.timer !== undefined) clearTimeout(failure.timer)
    }
    this.failures.clear()
    this.unavailable.clear()
    this.connection = ''
    this.epoke += 1
    this.varsle()
  }

  finish(): void {
    if (!this.live || this.finished) return
    this.finished = true
    for (const p of this.pending) p.expires = this.clock() + TICKET_LEVETID_EFTER_TERMINAL_MS
    // Et forbrugt tilbud (rendered sendt, interactive_ready endnu ikke)
    // lever også videre i nådetiden: terminal må ikke lukke koordinatoren
    // mellem de to kvitteringer.
    const remaining = Math.max(
      this.failures.size ? 2000 : 0,
      this.consumed.size ? TICKET_LEVETID_EFTER_TERMINAL_MS : 0,
      ...this.pending.map(p => p.expires - this.clock()),
    )
    if (remaining === 0) { this.close(false); return }
    this.expiryTimer = setTimeout(() => {
      this.retryDeadlineReached = true
      this.pending.length = 0
      this.consumed.clear()
      for (const [nonce, failure] of this.failures) {
        if (failure.waiting) {
          if (failure.timer !== undefined) clearTimeout(failure.timer)
          this.failures.delete(nonce)
        }
      }
      if (this.failures.size === 0) this.close(false)
      else this.responseTimer = setTimeout(() => this.close(), 10000)
    }, remaining)
    for (const [nonce, failure] of this.failures) {
      if (failure.waiting) {
        if (failure.timer !== undefined) clearTimeout(failure.timer)
        this.sendFailure(nonce)
      }
    }
  }

  close(abortPending = true): void {
    this.live = false
    if (abortPending) this.abortController.abort()
    if (this.expiryTimer !== undefined) clearTimeout(this.expiryTimer)
    if (this.responseTimer !== undefined) clearTimeout(this.responseTimer)
    this.expiryTimer = undefined
    this.responseTimer = undefined
    for (const failure of this.failures.values()) if (failure.timer !== undefined) clearTimeout(failure.timer)
    this.failures.clear()
    this.pending.length = 0
    this.consumed.clear()
    this.accepterede.clear()
    this.renderedSvar.clear()
    if (aktiv === this) aktiv = null
    this.varsle()
    this.listeners.clear()
  }
}

/**
 * Find `jarvis-ui`-fences i en bloktekst med deres UTF-16-span.
 * Kun hele fences (åbne- og lukkelinje) tæller; en halv fence under
 * streaming er ikke monteret endnu og må ikke kvitteres.
 */
export function jarvisUiFences(tekst: string): { code: string; start: number; end: number }[] {
  const ud: { code: string; start: number; end: number }[] = []
  const re = /^([ \t]{0,3})(`{3,}|~{3,})[ \t]*jarvis-ui[ \t]*\r?\n([\s\S]*?)^[ \t]{0,3}\2[ \t]*$/gm
  for (const m of tekst.matchAll(re)) {
    ud.push({ code: m[3]!, start: m.index!, end: m.index! + m[0].length })
  }
  return ud
}
