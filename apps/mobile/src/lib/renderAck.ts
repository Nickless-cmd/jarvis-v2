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
 * Attributionen er span-baseret: tilbuddet bærer `block_index` + `start`/
 * `end` i den blok, og kun et entydigt span-match må kvittere. Kan mobilen
 * ikke bevise hvilket span en monteret flade er, sendes INGEN kvittering —
 * et gæt ville være værre end et hul, fordi serveren bruger kvitteringen
 * som bevis for hvad brugeren så.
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

export interface FladeSpan { blockIndex: number; start: number; end: number }

const spanNoegle = (s: FladeSpan) => `${s.blockIndex}:${s.start}:${s.end}`

/** Efter terminal lever tilbuddet videre mens teksten pacés ud (som Desk: 120 s). */
const LEVETID_EFTER_TERMINAL_MS = 120_000

export class RenderAckCoordinator {
  private pending: RenderOffer[] = []
  private readonly rendered = new Set<string>()
  private readonly consumed = new Map<string, RenderOffer>()
  private readonly renderedSvar = new Map<string, Promise<unknown>>()
  private run = ''
  private connection = ''
  private live = true
  private finished = false
  private expiryTimer: ReturnType<typeof setTimeout> | undefined

  constructor(
    private readonly config: ApiConfig,
    private readonly session: string,
    private readonly send: (body: Record<string, unknown>) => Promise<unknown> =
      (body) => apiFetch(config, '/chat/render-ack', { method: 'POST', body }),
  ) {}

  offer(input: unknown): void {
    if (!this.live || this.finished || !input || typeof input !== 'object') return
    const x = input as Partial<RenderOffer>
    const id = (s: unknown): s is string => typeof s === 'string' && s.length > 0 && s.length <= 200
    if (x.type !== 'flade_ack_offer' || x.session_id !== this.session || !id(x.run_id)
      || !id(x.connection_id) || !id(x.surface_id) || !id(x.nonce)
      || x.revision !== 1
      || !Number.isSafeInteger(x.block_index) || x.block_index! < 0
      || !Number.isSafeInteger(x.start) || x.start! < 0
      || !Number.isSafeInteger(x.end) || x.end! <= x.start!) return
    if ((this.run && this.run !== x.run_id) || (this.connection && this.connection !== x.connection_id)) return
    if (this.pending.length >= 32 || this.pending.some(p => p.surface_id === x.surface_id)) return
    this.run = x.run_id
    this.connection = x.connection_id
    this.pending.push(x as RenderOffer)
  }

  mounted(span: FladeSpan): void { this.report(span, 'rendered') }
  failed(span: FladeSpan): void { this.report(span, 'render_failed') }
  interactive(span: FladeSpan): void { this.report(span, 'interactive_ready') }

  private report(span: FladeSpan, outcome: 'rendered' | 'interactive_ready' | 'render_failed'): void {
    if (!this.live) return
    const key = spanNoegle(span)
    let offer: RenderOffer
    if (outcome === 'interactive_ready') {
      // Serveren accepterer kun dette EFTER `rendered` for samme tilbud.
      if (!this.rendered.has(key)) return
      const used = this.consumed.get(key)
      if (!used) return
      this.consumed.delete(key)
      offer = used
    } else {
      const candidates = this.pending.filter(p =>
        p.block_index === span.blockIndex && p.start === span.start && p.end === span.end)
      if (candidates.length !== 1) return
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
  }

  /** Genforbindelse = ny forbindelse; gamle tilbud hører til den døde. */
  reconnect(): void {
    if (!this.live || this.finished) return
    this.pending = []
    this.connection = ''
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
    this.renderedSvar.clear()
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
