/** Mobilens render-ack-koordinator — port af desks `renderAck.ts` (samme kontrakt mod POST /chat/render-ack). Ephemeral, connection-scoped client claims. Never persisted or logged. */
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

type Pending = { offer: RenderOffer; expires: number }

/**
 * Efter `finish()` (runtime-terminal) lever et modtaget tilbud videre, indtil præsentationen er færdig eller ticketens levetid er gået — den samme
 * levetid serveren giver en terminal ticket (`flade_late_tickets._TERMINAL_SECONDS` = 120 s). Terminal er ikke slutningen på PRÆSENTATIONEN: teksten pacés
 * ud i klienten, så en flade monteres typisk 4–17 s efter terminal. Serveren registrerer en sen positiv kvittering (`flade_late_positive`).
 */
const TICKET_LEVETID_EFTER_TERMINAL_MS = 120_000

/** Hvor et tilbud står: afventer endnu præsentation (hverken monteret eller fejlet), monteret (positiv kvittering sendt), fejlet (render_failed meldt) eller ukendt. */
export type TilbudsStatus = 'afventer_praesentation' | 'monteret' | 'fejlet' | 'ukendt'

export class RenderAckCoordinator {
  private readonly pending: Pending[] = []
  private readonly listeners = new Set<() => void>()
  private readonly abortController = new AbortController()
  private run = ''
  private connection = ''
  private live = true
  private finished = false
  private expiryTimer: ReturnType<typeof setTimeout> | undefined
  private responseTimer: ReturnType<typeof setTimeout> | undefined
  private retryDeadlineReached = false
  private readonly failures = new Map<string, { body: string; key: string; waiting: boolean; timer?: ReturnType<typeof setTimeout> }>()
  private readonly unavailable = new Set<string>()
  /** Spans der allerede har fået en positiv `rendered`-kvittering. */
  private readonly rendered = new Set<string>()
  /** Det forbrugte tilbud pr. span, så `interactive_ready` kan følge op på samme nonce. */
  private readonly consumed = new Map<string, RenderOffer>()
  /** Blok-identitet → strømindeks. Den COMMITTEDE besked erstatter de levende blokke, men bevarer `blokId`; uden dette tabes attributionen ved commit. */
  private readonly blokke = new Map<string, number>()
  /** `rendered`-POST'ens løfte pr. span, så `interactive_ready` kan sendes EFTER det (serialisering). */
  private readonly renderedSvar = new Map<string, Promise<unknown>>()
  private version = 0

  constructor(private readonly baseUrl: string, private readonly token: string,
              private readonly session: string, private readonly send: typeof fetch = fetch,
              private readonly clock: () => number = () => performance.now(),
              private readonly turn = '', private readonly onLateFailureAccepted?: (session: string) => void) {}

  /**
   * ROD-ÅRSAG (målt 25/12-2026 i Bjørns klient): `this.send(...)` kalder den globale `fetch` som METODE på koordinatoren, og browseren afviser det med
   * `TypeError: Illegal invocation`. Fejlen blev kastet synkront inde i `try {}` og slugt (`loss is unknown`), så INGEN kvittering — hverken rendered,
   * interactive_ready eller render_failed — er nogensinde nået serveren fra en rigtig browser. Tests brugte en mock, som ikke har den begrænsning.
   * Funktionen hentes derfor først ud i en lokal og kaldes UDEN `this`.
   */
  private post(input: Parameters<typeof fetch>[0], init?: RequestInit): ReturnType<typeof fetch> {
    const send = this.send
    return send(input, init)
  }

  get turnId(): string { return this.turn }

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }
  snapshot = (): number => this.version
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

  offer(input: unknown): void {
    if (!this.live || this.finished || !this.token || !input || typeof input !== 'object') return
    const x = input as Partial<RenderOffer>
    const identifier = (s: unknown): s is string => typeof s === 'string' && s.length > 0 && s.length <= 200
    if (x.type !== 'flade_ack_offer' || x.session_id !== this.session || !identifier(x.run_id)
        || !identifier(x.connection_id) || !identifier(x.surface_id) || !identifier(x.nonce)
        || !Number.isSafeInteger(x.revision) || x.revision !== 1
        || !Number.isSafeInteger(x.block_index) || x.block_index! < 0
        || !Number.isSafeInteger(x.start) || x.start! < 0 || !Number.isSafeInteger(x.end) || x.end! <= x.start!) return
    if ((this.run && this.run !== x.run_id) || (this.connection && this.connection !== x.connection_id)) return
    if (this.pending.length >= 32 || this.pending.some(p => p.offer.surface_id === x.surface_id)) return
    this.run = x.run_id
    this.connection = x.connection_id
    // Et tilbud følger FLADENS PRÆSENTATION, ikke modtagelsestidspunktet (24/12-2026): teksten pacés ud i klienten, så en flade kan først blive
    // monteret mange sekunder efter at tilbuddet kom — den gamle 2 s-regel fra modtagelsen gjorde det til en stille race som næsten altid tabte.
    // Mens kørslen er live gælder tilbuddet (serveren afviser selv det der er forældet eller terminalt); efter `finish()` får det en kort nåde.
    this.pending.push({ offer: x as RenderOffer, expires: Number.POSITIVE_INFINITY })
    this.version++
    for (const listener of this.listeners) listener()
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

  mounted(blockIndex: number, start: number, end: number, turn = ''): void {
    this.report(blockIndex, start, end, turn, 'rendered')
  }

  failed(blockIndex: number, start: number, end: number, turn = ''): void {
    this.report(blockIndex, start, end, turn, 'render_failed')
  }

  /**
   * En flade der kan betjenes er monteret OG dens håndtag findes i DOM'en.
   * Serveren accepterer kun dette udfald EFTER `rendered` for samme tilbud —
   * derfor sendes det som en opfølgning, aldrig i stedet for.
   */
  interactive(blockIndex: number, start: number, end: number, turn = ''): void {
    this.report(blockIndex, start, end, turn, 'interactive_ready')
  }

  private report(blockIndex: number, start: number, end: number, turn: string, outcome: 'rendered' | 'interactive_ready' | 'render_failed'): void {
    if (!this.live || turn !== this.turn) return
    // Serveren accepterer kun `interactive_ready` EFTER `rendered` for samme
    // tilbud. Uden en allerede forbrugt positiv kvittering er der intet at
    // følge op på — og tilbuddet må ikke forbruges af et for tidligt forsøg.
    if (outcome === 'interactive_ready' && !this.rendered.has(`${blockIndex}:${start}:${end}`)) return
    const span = `${blockIndex}:${start}:${end}`
    let offer: RenderOffer
    if (outcome === 'interactive_ready') {
      // Opfølgning på det allerede forbrugte tilbud — samme nonce, samme revision.
      // Tilbuddet fjernes her, så en gentagen melding ikke sender igen: serveren
      // afviser den som duplikat, og vi skal ikke bruge et kald på det.
      const used = this.consumed.get(span)
      if (!used) return
      this.consumed.delete(span)
      offer = used
    } else {
      const candidates = this.pending.filter(p => p.offer.block_index === blockIndex
        && p.offer.start === start && p.offer.end === end && this.clock() < p.expires)
      if (candidates.length !== 1) return
      offer = candidates[0]!.offer
      this.pending.splice(this.pending.indexOf(candidates[0]!), 1)
    }
    const body = { session_id: offer.session_id, run_id: offer.run_id, connection_id: offer.connection_id,
      surface_id: offer.surface_id, revision: offer.revision, nonce: offer.nonce, outcome }
    if (outcome === 'render_failed') {
      const failure = { body: JSON.stringify(body), key: `${blockIndex}:${start}:${end}`, waiting: false, timer: undefined as ReturnType<typeof setTimeout> | undefined }
      this.failures.set(offer.nonce, failure)
      failure.timer = setTimeout(() => this.failures.delete(offer.nonce), 120000)
      this.sendFailure(offer.nonce)
      return
    }
    const span2 = span
    const kor = (): ReturnType<typeof fetch> => this.post(new URL('/chat/render-ack', this.baseUrl).toString(), {
      method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${this.token}` },
      body: JSON.stringify(body), cache: 'no-store', signal: this.abortController.signal,
    })
    try {
      // Serveren kræver `rendered` FØR `interactive_ready`: opfølgningen sendes først når `rendered`-svaret er kommet (uanset status), ikke samtidig.
      const foer = outcome === 'interactive_ready' ? this.renderedSvar.get(span2) : undefined
      const afsendt = foer ? foer.then(() => (this.live ? kor() : Promise.resolve({ status: 204 } as Response))) : kor()
      const svar = afsendt.catch(() => { /* loss is unknown; never infer render failure */ })
      if (outcome === 'rendered') this.renderedSvar.set(span2, svar)
      void svar
    } catch { /* loss is unknown */ }
    if (outcome === 'rendered') {
      this.rendered.add(span)
      this.consumed.set(span, offer)
    }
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
      void this.post(new URL('/chat/render-ack', this.baseUrl).toString(), {
        method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${this.token}` },
        body: failure.body, cache: 'no-store', signal: this.abortController.signal,
      }).then(response => {
        if (!this.live || this.failures.get(nonce) !== failure) return
        if (response.status === 503 && !this.unavailable.has(failure.key)) {
          this.unavailable.add(failure.key)
          this.version++
          for (const listener of this.listeners) listener()
        }
        if (response.status === 425 || response.status >= 500) {
          retry()
        } else {
          if (response.status === 204 && this.unavailable.delete(failure.key)) {
            this.version++
            for (const listener of this.listeners) listener()
          }
          if (response.status === 204 && this.finished) this.onLateFailureAccepted?.(this.session)
          discard()
        }
      }).catch(retry)
    } catch { retry() }
  }

  reconnect(): void {
    if (!this.live || this.finished) return
    this.pending.length = 0
    this.connection = ''
  }

  finish(): void {
    if (!this.live || this.finished) return
    this.finished = true
    for (const p of this.pending) p.expires = this.clock() + TICKET_LEVETID_EFTER_TERMINAL_MS
    const remaining = Math.max(this.failures.size ? 2000 : 0, ...this.pending.map(p => p.expires - this.clock()))
    if (remaining === 0) { this.close(false); return }
    this.expiryTimer = setTimeout(() => {
      this.retryDeadlineReached = true
      this.pending.length = 0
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
    this.renderedSvar.clear()
    this.listeners.clear()
  }
}
