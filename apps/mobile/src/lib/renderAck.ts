import { apiFetch } from './apiClient'
import type { ApiConfig } from './types'

/**
 * Render-ACK på mobil — samme kontrakt som Desk (`renderAck.ts` dér).
 *
 * Serveren udsteder et PRIVAT tilbud (`flade_ack_offer`) pr. flade på den
 * forbindelse der modtog svaret. Klienten kvitterer først når fladen
 * FAKTISK er monteret (`rendered`), og melder `render_failed` kun når en
 * komponent forsøgte at montere og målte en fejl. En flade der aldrig blev
 * præsenteret er ukendt — aldrig fejlet.
 *
 * Attributionen er identitets-bundet, ikke kun span-baseret. Et span
 * (`blockIndex`/`start`/`end`) alene kan ikke skelne to flader med samme
 * position i hver sin besked, session eller run — så en mount af flade B
 * kunne kvittere tilbuddet for flade A, og serveren ville bruge den forkerte
 * kvittering som bevis for hvad brugeren så. Derfor bærer enhver kvittering
 * hele identiteten:
 *
 * - `sessionId` + `runId`: hvilken samtale og hvilket run fladen tilhører.
 * - `blockIndex`: blokkens OPRINDELIGE strømindeks, fanget før nogen
 *   filtrering (`withoutPauseAsk`, pacering, commit) flytter rundt på
 *   positionerne i den viste liste. Se `medOprindeligtIndeks`.
 * - `start`/`end`: fencens UTF-16-span i blokken.
 * - Forbindelsen bindes af koordinatoren selv: den accepterer kun tilbud
 *   fra én forbindelse ad gangen, og `reconnect()` ugyldiggør alt fra den
 *   døde forbindelse — ventende tilbud, forbrugte tilbud og `rendered`-
 *   mærker — så et `interactive_ready` aldrig kan følge op på en nonce fra
 *   en forbindelse der ikke findes længere. Kender kalderen forbindelsens id,
 *   kan det lægges i `forbindelse` og bliver da også kontrolleret.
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

/** Efter terminal lever tilbuddet videre mens teksten pacés ud (som Desk: 120 s). */
const LEVETID_EFTER_TERMINAL_MS = 120_000

const erId = (s: unknown): s is string =>
  typeof s === 'string' && s.length > 0 && s.length <= 200

export class RenderAckCoordinator {
  private pending: RenderOffer[] = []
  private readonly rendered = new Set<string>()
  private readonly consumed = new Map<string, RenderOffer>()
  private readonly renderedSvar = new Map<string, Promise<unknown>>()
  private readonly listeners = new Set<() => void>()
  private run: string
  private connection = ''
  /** Stiger ved hver genforbindelse, så en komponent kan skelne epoker. */
  private epoke = 0
  private live = true
  private finished = false
  private expiryTimer: ReturnType<typeof setTimeout> | undefined

  constructor(
    private readonly config: ApiConfig,
    private readonly session: string,
    private readonly send: (body: Record<string, unknown>) => Promise<unknown> =
      (body) => apiFetch(config, '/chat/render-ack', { method: 'POST', body }),
    /** Runnet, hvis det kendes ved oprettelsen (genoptag/follow). Ellers bindes det af `bindRun`/første tilbud. */
    run = '',
  ) {
    this.run = erId(run) ? run : ''
  }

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

  private varsle(): void {
    for (const listener of this.listeners) {
      try { listener() } catch { /* en lytter må ikke vælte kvitteringen */ }
    }
  }

  offer(input: unknown): void {
    if (!this.live || this.finished || !input || typeof input !== 'object') return
    const x = input as Partial<RenderOffer>
    if (x.type !== 'flade_ack_offer' || x.session_id !== this.session || !erId(x.run_id)
      || !erId(x.connection_id) || !erId(x.surface_id) || !erId(x.nonce)
      || x.revision !== 1
      || !Number.isSafeInteger(x.block_index) || x.block_index! < 0
      || !Number.isSafeInteger(x.start) || x.start! < 0
      || !Number.isSafeInteger(x.end) || x.end! <= x.start!) return
    if ((this.run && this.run !== x.run_id) || (this.connection && this.connection !== x.connection_id)) return
    if (this.pending.length >= 32 || this.pending.some(p => p.surface_id === x.surface_id)) return
    this.run = x.run_id
    this.connection = x.connection_id
    this.pending.push(x as RenderOffer)
    this.varsle()
  }

  /** Returnerer om kvitteringen blev sendt. `false` = intet entydigt tilbud (endnu) — prøv igen ved næste varsel. */
  mounted(identitet: FladeIdentitet): boolean { return this.report(identitet, 'rendered') }
  failed(identitet: FladeIdentitet): boolean { return this.report(identitet, 'render_failed') }
  interactive(identitet: FladeIdentitet): boolean { return this.report(identitet, 'interactive_ready') }

  private report(
    identitet: FladeIdentitet,
    outcome: 'rendered' | 'interactive_ready' | 'render_failed',
  ): boolean {
    if (!this.live || !identitet || typeof identitet !== 'object') return false
    // Hele identiteten skal holde, før noget overhovedet matches: forkert
    // session eller run er en anden flade, uanset hvor ens span'et er.
    if (identitet.sessionId !== this.session || !erId(identitet.runId)
      || (this.run && this.run !== identitet.runId)
      || !Number.isSafeInteger(identitet.blockIndex) || identitet.blockIndex < 0
      || !Number.isSafeInteger(identitet.start) || identitet.start < 0
      || !Number.isSafeInteger(identitet.end) || identitet.end <= identitet.start
      || (identitet.forbindelse !== undefined
        && (!erId(identitet.forbindelse) || identitet.forbindelse !== this.connection))) return false
    // Nøglen bærer epoken, så `rendered`/`interactive_ready` kun kan følge
    // op inden for samme forbindelse som den oprindelige kvittering.
    const key = `${this.epoke}|${identitetNoegle({ ...identitet, forbindelse: this.connection })}`
    let offer: RenderOffer
    if (outcome === 'interactive_ready') {
      // Serveren accepterer kun dette EFTER `rendered` for samme tilbud.
      if (!this.rendered.has(key)) return false
      const used = this.consumed.get(key)
      if (!used || used.connection_id !== this.connection) return false
      this.consumed.delete(key)
      offer = used
    } else {
      const candidates = this.pending.filter(p =>
        p.session_id === identitet.sessionId && p.run_id === identitet.runId
        && p.connection_id === this.connection
        && p.block_index === identitet.blockIndex
        && p.start === identitet.start && p.end === identitet.end)
      if (candidates.length !== 1) return false
      offer = candidates[0]!
      this.pending.splice(this.pending.indexOf(offer), 1)
    }
    const body = {
      session_id: offer.session_id, run_id: offer.run_id,
      connection_id: offer.connection_id, surface_id: offer.surface_id,
      revision: offer.revision, nonce: offer.nonce, outcome,
    }
    const send = this.send
    const kor = () => send(body)
    try {
      const foer = outcome === 'interactive_ready' ? this.renderedSvar.get(key) : undefined
      const svar = (foer ? foer.then(() => (this.live ? kor() : undefined)) : kor())
        .catch(() => { /* tab er ukendt; slut aldrig render-fejl af det */ })
      if (outcome === 'rendered') this.renderedSvar.set(key, svar)
    } catch { /* tab er ukendt */ }
    if (outcome === 'rendered') {
      this.rendered.add(key)
      this.consumed.set(key, offer)
    }
    return true
  }

  /**
   * Genforbindelse = ny forbindelse; alt fra den døde ugyldiggøres.
   * Ikke kun ventende tilbud: et forbrugt tilbud eller et `rendered`-mærke
   * fra den gamle forbindelse må ikke lade et senere `interactive_ready`
   * følge op på en nonce serveren ikke længere kender. Session og run er
   * de samme — det er forbindelsen der er ny.
   */
  reconnect(): void {
    if (!this.live || this.finished) return
    this.pending = []
    this.consumed.clear()
    this.rendered.clear()
    this.renderedSvar.clear()
    this.connection = ''
    this.epoke += 1
    this.varsle()
  }

  finish(): void {
    if (!this.live || this.finished) return
    this.finished = true
    if (!this.pending.length && !this.consumed.size) { this.close(); return }
    this.expiryTimer = setTimeout(() => this.close(), LEVETID_EFTER_TERMINAL_MS)
  }

  close(): void {
    this.live = false
    if (this.expiryTimer) clearTimeout(this.expiryTimer)
    this.expiryTimer = undefined
    this.pending = []
    this.consumed.clear()
    this.rendered.clear()
    this.renderedSvar.clear()
    this.varsle()
    this.listeners.clear()
  }
}

/**
 * Én aktiv koordinator ad gangen (én levende strøm), samme mønster som
 * fladeLog-senderen. Komponenter kvitterer gennem den; er der ingen,
 * er der intet at kvittere for.
 */
let aktiv: RenderAckCoordinator | null = null
export function saetRenderAck(c: RenderAckCoordinator | null): void { aktiv = c }
export function hentRenderAck(): RenderAckCoordinator | null { return aktiv }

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
