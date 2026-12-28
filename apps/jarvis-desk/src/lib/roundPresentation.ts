/**
 * Unified Round / Synthesis / Fold — den ENE præsentationsprojektion for Chat
 * og Code Mode (spec side-779ec6f38a, trin 2).
 *
 * Ren funktion: blokke + runtime-fase + pacerens synlige blokke + brugerens
 * manuelle disclosure → ordnede noder. Ingen timere, ingen transitionend, ingen
 * CODE_FOLD_MS: modellen kender kun kanoniske fakta og hvad pacerens frontier
 * allerede har vist. CSS ejer animationen; denne model ejer kun beslutningen.
 *
 * Runde-identitet er serverens (`roundKey`/`blokId`). Klienten opfinder den ikke.
 * Kun gammelt persisteret input UDEN roundKey normaliseres: en sammenhængende
 * arbejdsstrækning får en afledt `legacy:`-nøgle (markeret `legacy: true`), og
 * en afsluttet tur uden svarstempel får sin grænse fra `finishedAnswerIndex`.
 *
 * Elementer, linjer (strækninger) og svarsektioner som adapterne tegner, afledes HER af
 * de samme noder (`work`, `workLines`, `answerSections`, `RoundNode.lineKey`). Ingen adapter
 * grupperer eller placerer selv — Chat og Code Mode får identisk resultat for samme eventspor.
 *
 * `activeRoundKey`, `answerStarted`, `headOpen` og `slotVisible` er ADSKILTE
 * felter med hver sin betydning — de må aldrig slås sammen.
 */
import type { ContentBlock } from './sseProtocol'
import { answerBoundaryIndex, finishedAnswerIndex, hasRuntimeAnswerContract } from './codeTurnPresentation'

/** Runtime-leveringsfase for turen. Kun 'working' er live; resten er terminalt. */
export type RoundRuntimePhase = 'working' | 'settled' | 'failed' | 'cancelled'

export interface RoundPresentationInput {
  /** Kanoniske blokke (kilde). */
  blocks: readonly ContentBlock[]
  /** Pacerens synlige blokke. Udeladt = alt er synligt (historik). */
  visibleBlocks?: readonly ContentBlock[]
  phase: RoundRuntimePhase
  /** Runtimes eksplicitte final_answer_start for den aktuelle tur. */
  finalAnswerStarted?: boolean
  /** Brugerens manuelle disclosure; null/undefined = automatisk. */
  manualOpen?: boolean | null
  /** Er VISNINGEN færdig (strøm slut og tekst vist til sidste tegn)? Styrer kun hvornår ventende runder får linje. Default: fasen er ikke 'working'. */
  viewSettled?: boolean
}

export type RoundSlot = 'early' | 'late'

interface NodeBase {
  /** Stabil identitet = React-nøgle. Aldrig afledt af tekst eller ankomsttid. */
  key: string
  /** Kan denne node ses i den aktuelle disclosure-tilstand? Adskilt fra placering. */
  slotVisible: boolean
}

export interface HeadNode extends NodeBase { kind: 'head'; open: boolean; earlyRoundKeys: string[] }
export interface RoundNode extends NodeBase {
  kind: 'round'
  roundKey: string
  slot: RoundSlot
  active: boolean
  legacy: boolean
  blockIndexes: number[]
  /** Nøglen på den visuelle rundelinje (strækning) runden tegnes i; flere runder kan dele en linje. Null = ingen linje. */
  lineKey: string | null
}
export interface SynthesisNode extends NodeBase {
  kind: 'synthesis'
  blockIndex: number
  /** 'head' = ejes af det tidlige fold; 'standalone' = egen synlig slot (mellemregning på tur uden svargrænse). */
  owner: 'head' | 'standalone'
}
export interface AnswerNode extends NodeBase { kind: 'answer'; blockIndex: number }
export interface SurfaceNode extends NodeBase {
  kind: 'surface'
  blockIndex: number
  /** true = autoritativt leveret af runtime (del af svaret). false = arbejdsartefakt. */
  delivered: boolean
  /** Kun når `delivered` er false: hvordan artefaktet endte (ikke en falsk leverance). */
  artifactStatus?: SurfaceArtifactStatus
}
export type PresentationNode = HeadNode | RoundNode | SynthesisNode | AnswerNode | SurfaceNode

export interface RoundPresentation {
  /** Kronologisk, udfoldet orden. Hoved altid først når det findes. */
  nodes: PresentationNode[]
  /** Højst én: den runde der ejer aktiv-linjen. */
  activeRoundKey: string | null
  /** Er en autoriseret svar-node faktisk synlig i pacet UI? */
  answerStarted: boolean
  /** Tænkning uden en arbejdsrunde kan stå alene uden turhoved. */
  onlyThinking: boolean
  /** Er det tidlige fold åbent (manuelt override ellers automatik)? */
  headOpen: boolean
  /** Indeks for den autoritative svargrænse i `blocks`, -1 hvis ingen. */
  boundaryIndex: number
  /** Arbejdet (før svaret) som elementer, i rækkefølge. */
  work: ArbejdsElement[]
  /** Svaret: blokke der bliver stående efter grænsen (inkl. sene runder). */
  answer: ContentBlock[]
  /** Arbejdet grupperet i synteser/enkeltelementer/rundelinjer. */
  workLines: ArbejdsSektion[]
  /** Svaret grupperet i tekstblokke og sene rundelinjer, i rækkefølge. */
  answerSections: SvarSektion[]
  /** Antal værktøjskald og tænketid (sek) til turens hoved. */
  toolCalls: number
  workSeconds: number
}

const SURFACE_TYPES = new Set(['image', 'image_generation_call', 'video', 'file'])

/**
 * Publication says a surface exists, not where the answer delivers it.
 * A later author marker may choose its position. Project the live and paced
 * blocks together so the surface first appears at that position, and keep an
 * unplaced publication pending until the stream is settled. Persisted turns
 * already contain the server's composed blocks and pass through unchanged.
 */
export function placePublishedSurfaces(
  blocks: readonly ContentBlock[], visible: readonly ContentBlock[], settled: boolean,
): { blocks: ContentBlock[]; visible: ContentBlock[] } {
  const isMedia = (b: ContentBlock | undefined) => b?.type === 'image' || b?.type === 'video'
  let boundary = answerBoundaryIndex(blocks)
  if (boundary < 0 && settled) boundary = finishedAnswerIndex(blocks)
  const surfaces = new Map<string, { block: ContentBlock; shown: ContentBlock | undefined }>()
  blocks.forEach((block, i) => {
    if (!block || !SURFACE_TYPES.has(block.type)) return
    if (!isMedia(block) && (!('delivery' in block) || block.delivery !== 'published')) return
    const id = 'attachment_id' in block ? block.attachment_id : undefined
    if (id) surfaces.set(id, { block, shown: visible[i] })
  })
  const marker = /⟦flade:([A-Za-z0-9_.:-]{1,128})⟧/g
  const placed = new Set<string>()
  blocks.forEach((block, i) => {
    if (block?.type !== 'text') return
    for (const match of block.text.matchAll(marker)) {
      const surface = surfaces.get(match[1]!)
      // A reference in work is not presentation intent. Only the answer may
      // place image/video output, even if publish_file ran in an early round.
      if (surface && (!isMedia(surface.block) || (boundary >= 0 && i >= boundary))) placed.add(match[1]!)
    }
  })
  const output: ContentBlock[] = []
  const shown: ContentBlock[] = []
  const pending: Array<{ block: ContentBlock; view: ContentBlock | undefined }> = []
  const mounted = new Set<string>()
  const delivery = (b: ContentBlock): ContentBlock => isMedia(b) ? { ...b, delivery: 'terminal' } as ContentBlock : b
  const push = (block: ContentBlock, view: ContentBlock | undefined) => {
    output.push(block)
    if (!settled && view?.type === 'text') {
      const start = view.text.lastIndexOf('⟦')
      const suffix = start < 0 ? '' : view.text.slice(start)
      if (suffix && ('⟦flade:'.startsWith(suffix) || /^⟦flade:[A-Za-z0-9_.:-]{0,128}$/.test(suffix))) {
        view = { ...view, text: view.text.slice(0, start) }
      }
    }
    shown.push(view as ContentBlock)
  }
  blocks.forEach((block, i) => {
    if (!block) { push(block, visible[i]); return }
    const id = 'attachment_id' in block ? block.attachment_id : undefined
    if (id && surfaces.has(id) && placed.has(id)) return
    const view = visible[i]
    if (isMedia(block)) {
      if ('delivery' in block && block.delivery === 'terminal') { push(block, view); return }
      pending.push({ block, view })
      return
    }
    if (id && surfaces.has(id) && !settled) { push(block, undefined); return }
    if (block.type !== 'text') { push(block, view); return }
    const shownText = view?.type === 'text' ? view.text : ''
    let start = 0
    let split = false
    for (const match of block.text.matchAll(marker)) {
      const surface = surfaces.get(match[1]!)
      if (!surface || (isMedia(surface.block) && (boundary < 0 || i < boundary))) continue
      split = true
      const pos = match.index!
      const before = block.text.slice(start, pos)
      // Keep the declared text anchor even for a leading media marker.
      if (before || (start === 0 && i === boundary)) push({ ...block, text: before }, view ? { ...block, text: shownText.slice(start, pos) } : undefined)
      if (!mounted.has(match[1]!)) {
        const revealed = shownText.length >= pos + match[0].length
        // A later transport slot is outside codeVisibleBlocks while the answer
        // is pacing. The complete marker owns this published image now.
        // Leave every other later block behind the text frontier.
        const media = surface.block
        const atMarker = surface.shown ?? (media.type === 'image' && media.delivery ? media : undefined)
        push(delivery(media), revealed && atMarker ? delivery(atMarker) : undefined)
        mounted.add(match[1]!)
      }
      start = pos + match[0].length
    }
    if (!split) { push(block, view); return }
    const tail = block.text.slice(start)
    if (tail) push({ ...block, text: tail }, view ? { ...block, text: shownText.slice(start) } : undefined)
  })
  // No author slot: release after the completed answer, never back in work.
  // Do not move an already presented medium while the author is still writing.
  if (settled) for (const { block, view } of pending) push(delivery(block), view ? delivery(view) : undefined)

  return { blocks: output, visible: shown }
}

/**
 * Leveringskontrakten for flader (ejerens kontrakt). En flades placering afgøres ALDRIG af
 * om den ankommer før eller efter svarets første tekst, men af runtimes leveringsmetadata:
 *  1. produceret, ikke leveret      → arbejdsartefakt i arbejdsrunden
 *  2. autoritativt leveret          → besvarelse, bevaret på serverens placering
 *  3. afbrudt/fejlet før levering   → arbejdsartefakt med korrekt status
 * Klienten opfinder ingen levering og tilbagefører ingen leveret flade til folden.
 */
function surfaceStamped(b: ContentBlock | undefined): boolean {
  return !!b && SURFACE_TYPES.has(b.type)
    && (b as { delivery?: string }).delivery === 'terminal'
}

export type SurfaceArtifactStatus = 'produced' | 'interrupted' | 'failed'

function textVisible(visible: readonly ContentBlock[], i: number): boolean {
  const b = visible[i]
  return b?.type === 'text' && b.text.trim().length > 0
}

function blockVisible(blocks: readonly ContentBlock[], visible: readonly ContentBlock[], i: number): boolean {
  return blocks[i]?.type === 'text' ? textVisible(visible, i) : !!blocks[i] && visible[i]?.type === blocks[i]?.type
}

function blockRoundKey(b: ContentBlock): string | undefined {
  const k = (b as { roundKey?: string }).roundKey
  return typeof k === 'string' && k ? k : undefined
}

function blockId(b: ContentBlock): string | undefined {
  const surface = b.type === 'image' || b.type === 'file' || b.type === 'video' ? (b.attachment_id || b.url) : undefined
  const k = (b as { blokId?: string; id?: string }).blokId ?? (b.type === 'tool_use' ? b.id : surface)
  return typeof k === 'string' && k ? k : undefined
}

export function projectRounds(input: RoundPresentationInput): RoundPresentation {
  const { blocks, phase } = input
  const visible = input.visibleBlocks ?? blocks
  const working = phase === 'working'

  // ── Svargrænse: runtime-kontrakten først; afsluttet tur uden stempel normaliseres.
  let boundary = answerBoundaryIndex(blocks)
  const explicitBoundary = boundary >= 0
  if (boundary < 0 && !working) boundary = finishedAnswerIndex(blocks)
  const hasTools = blocks.some(b => b?.type === 'tool_use')
  const onlyThinking = blocks.some(b => b?.type === 'thinking')
    && blocks.every(b => !b || b.type === 'thinking' || b.type === 'text')
  const runtimeContract = hasRuntimeAnswerContract(blocks)
  // Persisteret tur helt uden runtime-stempel (hverken fase, roundKey eller terminal): den afsluttede
  // tur bærer selv sin grænse — første ikke-tomme prosa efter sidste værktøjskald (afledt af turens
  // terminale fase, ikke af nogen adapter).
  let legacyBoundary = false
  if (boundary < 0 && !working && hasTools && !runtimeContract) {
    let lastTool = -1
    blocks.forEach((b, i) => { if (b?.type === 'tool_use') lastTool = i })
    legacyBoundary = true
    boundary = blocks.findIndex((b, i) => i > lastTool && b?.type === 'text' && b.phase !== 'commentary' && b.text.trim().length > 0)
  }
  // En almindelig flerblokssvar uden arbejde har ingen arbejdsgrænse der kan skjule tidligere prosa:
  // hele beskeden er svar.
  if (!hasTools && !runtimeContract && boundary >= 0 && !blocks.some(b => b?.type === 'text' && b.delivery === 'terminal')) {
    const first = blocks.findIndex(b => b?.type === 'text')
    if (first >= 0 && first < boundary) boundary = first
  }
  // En flade runtime udtrykkeligt har stemplet som leveret ER svarets begyndelse, også før første tekst.
  const stampedSurface = blocks.findIndex(surfaceStamped)
  if (stampedSurface >= 0 && (boundary < 0 || stampedSurface < boundary)) boundary = stampedSurface

  // ── Opdel i arbejdsstrækninger (runder) og enkeltnoder.
  type Draft =
    | { t: 'round'; roundKey: string; legacy: boolean; idx: number[]; first: number }
    | { t: 'text'; i: number }
    | { t: 'surface'; i: number }
  const drafts: Draft[] = []
  let cur: Extract<Draft, { t: 'round' }> | null = null
  blocks.forEach((b, i) => {
    if (!b) return
    if (b.type === 'text') { cur = null; drafts.push({ t: 'text', i }); return }
    if (SURFACE_TYPES.has(b.type)) { cur = null; drafts.push({ t: 'surface', i }); return }
    const rk = blockRoundKey(b)
    // Serveren afgør rundeskift: to forskellige roundKeys splittes, ellers samles strækningen.
    if (cur && rk && !cur.legacy && cur.roundKey !== rk) cur = null
    if (!cur) {
      cur = { t: 'round', roundKey: rk ?? `legacy:${blockId(b) ?? i}`, legacy: !rk, idx: [], first: i }
      drafts.push(cur)
    } else if (cur.legacy && rk) {
      cur.roundKey = rk; cur.legacy = false
    }
    cur.idx.push(i)
  })

  const rounds = drafts.filter((d): d is Extract<Draft, { t: 'round' }> => d.t === 'round')
  const visibleRounds = rounds.filter(round => round.idx.some(i => blockVisible(blocks, visible, i)))
  const lastRound = visibleRounds.length ? visibleRounds[visibleRounds.length - 1] : null

  // ── Er et svar faktisk synligt? (frontier, ikke modtagelse)
  let answerStarted = false
  if (boundary >= 0) {
    for (let i = boundary; i < blocks.length; i++) {
      const b = blocks[i]
      const isDeliveredSurface = b && SURFACE_TYPES.has(b.type)
        && (surfaceStamped(b) || ((!working || input.finalAnswerStarted === true) && (i > boundary || !hasTools)))
      if ((b?.type === 'text' || isDeliveredSurface) && blockVisible(blocks, visible, i)) { answerStarted = true; break }
    }
  }

  // Åbent mens turen arbejder, og mens et deklareret svar endnu ikke er synligt (pacerens hale efter
  // transportens slutning): hovedet folder først når det leverede indhold faktisk bliver synligt.
  // Without a visible answer there has been no fold, even if the run stopped
  // or failed. Its work must remain visible and cannot be hidden behind a
  // disclosure head that has never been shown.
  const headOpen = input.manualOpen ?? (!answerStarted || onlyThinking)

  // ── Aktiv runde: kun den sidste, kun mens turen arbejder, og kun hvis intet
  // senere indhold er blevet synligt (aktiv-linjen viger for første synlige tegn).
  let activeRoundKey: string | null = null
  if (working && lastRound) {
    const laterVisible = blocks.some((b, i) => i > (lastRound.idx[lastRound.idx.length - 1] ?? -1)
      && (b?.type === 'text' || (!!b && SURFACE_TYPES.has(b.type))) && blockVisible(blocks, visible, i))
    if (!laterVisible) activeRoundKey = lastRound.roundKey
  }

  // Mellemregninger (phase 'commentary') på en AFSLUTTET tur uden eksplicit svargrænse
  // får egen synlig slot i stedet for at gemmes i den lukkede arbejdsgruppe.
  // Med eksplicit runtime-grænse er tidlig syntese derimod ejet af hovedet (golden M).
  const standaloneAllowed = !working && !explicitBoundary && hasTools

  const nodes: PresentationNode[] = []
  const earlyRoundKeys: string[] = []
  for (const d of drafts) {
    if (d.t === 'round') {
      const slot: RoundSlot = boundary >= 0 && !legacyBoundary && d.first > boundary ? 'late' : 'early'
      const active = d.roundKey === activeRoundKey
      if (slot === 'early') earlyRoundKeys.push(d.roundKey)
      nodes.push({
        kind: 'round', key: `round:${d.roundKey}`, roundKey: d.roundKey, slot, active,
        legacy: d.legacy, blockIndexes: d.idx, lineKey: null,
        // Den aktive linje står altid frem — sen runde uden for det lukkede hoved.
        slotVisible: d.idx.some(i => blockVisible(blocks, visible, i)) && (headOpen || active),
      })
    } else if (d.t === 'text') {
      const b = blocks[d.i]!
      const key = `text:${blockId(b) ?? blockRoundKey(b) ?? 'i'}:${blockId(b) ? '' : d.i}`
      const isAnswer = boundary >= 0 ? d.i >= boundary : (!hasTools && !runtimeContract)
      const visibleNow = blockVisible(blocks, visible, d.i)
      if (isAnswer) nodes.push({ kind: 'answer', key, blockIndex: d.i, slotVisible: visibleNow })
      else if (standaloneAllowed && (b as { phase?: string }).phase === 'commentary') nodes.push({ kind: 'synthesis', key, blockIndex: d.i, owner: 'standalone', slotVisible: visibleNow })
      else nodes.push({ kind: 'synthesis', key, blockIndex: d.i, owner: 'head', slotVisible: visibleNow && headOpen })
    } else {
      const b = blocks[d.i]!
      // I den levende kontrakt er det kun runtimes leveringsstempel, der gør en
      // produceret flade til en leverance. Ældre historik uden kontrakt bevares.
      const published = (b as { delivery?: string }).delivery === 'published'
      const delivered = surfaceStamped(b) || (published && answerStarted) || (!published && (!working || input.finalAnswerStarted === true)
        && ((boundary >= 0 && d.i > boundary) || !hasTools))
      const artifactStatus: SurfaceArtifactStatus = phase === 'failed' ? 'failed' : phase === 'cancelled' ? 'interrupted' : 'produced'
      nodes.push({
        kind: 'surface', key: `surface:${blockId(b) ?? `i${d.i}`}`, blockIndex: d.i,
        delivered, ...(delivered ? {} : { artifactStatus }), slotVisible: blockVisible(blocks, visible, d.i) && (delivered || (!published && headOpen)),
      })
    }
  }

  const hasHeadContent = earlyRoundKeys.length > 0 || nodes.some(n => n.kind === 'synthesis' && n.owner === 'head')
    || (working && !answerStarted)
  if (hasHeadContent) {
    nodes.unshift({ kind: 'head', key: 'head', open: headOpen, earlyRoundKeys, slotVisible: true })
  }

  const grouping = groupBlocks(blocks, nodes, input.viewSettled ?? !working)
  for (const n of nodes) {
    if (n.kind !== 'round') continue
    n.lineKey = lineKeyForRound(n, blocks, [...grouping.workLines, ...grouping.answerSections])
  }

  return { nodes, activeRoundKey, answerStarted, onlyThinking, headOpen, boundaryIndex: boundary, ...grouping }
}


// ── Gruppering af elementer til linjer (flyttet fra raekkeModel; afgøres kun her) ──

/** Et element i arbejdsområdet: enten en række eller et kort mellemsvar. */
export type ArbejdsElement =
  | { slags: 'blok'; blok: ContentBlock; noegle?: string }
  | { slags: 'mellemsvar'; tekst: string; noegle?: string; ackTurn?: string; streamIndex?: number; ackLead?: number }
  /**
   * Et SPOR af progress-blokke, ikke én række pr. blok. Bjørn 23/9-2026:
   * «burde det ikk bare være en linje der opdater status? og så kan man
   * udvide den som de andre?» — ni «Kører kommando: python» under hinanden
   * er støj, ikke information. Bobblevisningen grupperer dem allerede
   * (`progress_trail`, BlocksRenderer.ts:61); det her er det samme greb.
   */
  | { slags: 'spor'; trin: ProgressBlok[] }

type ProgressBlok = Extract<ContentBlock, { type: 'progress' }>

export type ArbejdsSektion =
  | { slags: 'syntese'; tekst: string; noegle?: string; ackTurn?: string; streamIndex?: number; ackLead?: number }
  | { slags: 'enkelt'; element: ArbejdsElement }
  | { slags: 'runde'; elementer: ArbejdsElement[] }

/**
 * En sektion af SVARET — efter foldet.
 *
 * Efter den første `final_answer`-blok kan der komme nye værktøjskald (fx en
 * hukommelses-skrivning, et `suggest_next_task`). De er arbejde, men de hører
 * til EFTER svaret: de skal stå synligt og kan ikke gemmes i den fold der
 * allerede er lukket.
 *
 * Bjørn 27/11-2026: «runderne uden for hoved bruger ikk samme visning som dem
 * inden i hoved... de rigtige er dem inde i foldet». Målt på hans to
 * skærmbilleder: uden for foldet faldt de i `svar`, som tegnes af
 * `BlocksRenderer` — bobble-sproget med `ToolGroupCard`s faste `</>`-ikon, ur,
 * og tænkningen som sin EGEN linje. Inde i folden tegnes de af `Arbejdsrunde`:
 * ét ikon kun på den aktive runde, tænkningen samlet ind bag chevronen, én
 * linje pr. runde. To sprog for den samme ting, valgt af ét boolean-flag.
 *
 * Sektionen her bærer rækkefølgen: teksten og runderne stod blandet i `svar`,
 * og en flad opdeling ville flytte dem. `blokke` er alt der ikke er arbejde
 * (tekst, leverancer), `runde` er en sammenhængende runde værktøjskald.
 */
export type SvarSektion =
  /** `noegle` tæller KUN svar-sektioner. En sen runde der indskydes mellem
   *  dem flytter derfor ikke svarets nøgle — ellers remountes paragraffen. */
  | { slags: 'blokke'; blokke: ContentBlock[]; noegle: string }
  | { slags: 'runde'; elementer: ArbejdsElement[] }
/** Rundelinjens identitet: runtime's `roundKey` (første i linjen) ellers første kalds id. Én regel for alle adaptere. */
export function roundLineKey(elementer: readonly ArbejdsElement[]): string | undefined {
  for (const e of elementer) {
    if (e.slags === 'blok' && (e.blok.type === 'thinking' || e.blok.type === 'tool_use') && e.blok.roundKey) return `runde:${e.blok.roundKey}`
  }
  const first = elementer[0]
  if (first?.slags === 'blok' && first.blok.type === 'thinking') {
    if (first.blok.blokId) return `runde:${first.blok.blokId}`
    if (first.noegle) return `runde:${first.noegle}`
  }
  for (const e of elementer) {
    if (e.slags === 'blok' && e.blok.type === 'tool_use') return `runde:${e.blok.id}`
  }
  return undefined
}

function lineKeyForRound(node: RoundNode, blocks: readonly ContentBlock[], linjer: ReadonlyArray<ArbejdsSektion | SvarSektion>): string | null {
  const mine = new Set<ContentBlock>(node.blockIndexes.flatMap(i => (blocks[i] ? [blocks[i]!] : [])))
  for (const l of linjer) {
    if (l.slags !== 'runde') continue
    const hit = l.elementer.some(e => (e.slags === 'blok' && mine.has(e.blok)) || (e.slags === 'spor' && e.trin.some(t => mine.has(t))))
    if (hit) return roundLineKey(l.elementer) ?? null
  }
  return null
}

interface Grouping {
  work: ArbejdsElement[]
  answer: ContentBlock[]
  workLines: ArbejdsSektion[]
  answerSections: SvarSektion[]
  toolCalls: number
  workSeconds: number
}

/** Fra noderne til arbejde/svar-elementer og de grupperede linjer. Ingen adapter afgør noget af dette. */
function groupBlocks(blokke: readonly ContentBlock[], nodes: readonly PresentationNode[], faerdig: boolean): Grouping {
  const arbejde: ArbejdsElement[] = []
  const svar: ContentBlock[] = []
  let kald = 0
  let sekunder = 0
  type Maal = 'arbejde' | 'mellemsvar' | 'svar'
  const maal = new Map<number, Maal>()
  for (const node of nodes) {
    if (node.kind === 'round') node.blockIndexes.forEach(i => maal.set(i, node.slot === 'late' ? 'svar' : 'arbejde'))
    else if (node.kind === 'synthesis') maal.set(node.blockIndex, 'mellemsvar')
    else if (node.kind === 'answer') maal.set(node.blockIndex, 'svar')
    else if (node.kind === 'surface') maal.set(node.blockIndex, node.delivered ? 'svar' : 'arbejde')
  }
  const noegleFor = (b: ContentBlock, praefiks: string, i: number) => ({ noegle: ('blokId' in b && b.blokId) || `${praefiks}:${i}` })
  for (let i = 0; i < blokke.length; i++) {
    const b = blokke[i]
    if (!b) continue
    if (maal.get(i) === 'svar') { svar.push(b); continue }
    if (b.type === 'text') {
      // Tomme tekstblokke opstår under streaming, før den første delta — de bliver ikke til et tomt mellemsvar.
      const tekst = b.text.trim()
      // Serverens offsets gælder blokkens RÅ tekst. At fjerne indledende blanktegn flytter dem, så attributionen bevares med forskydningen
      // (`ackLead`) i stedet for at droppes — ellers får en flade efter markørens linjeskift aldrig sin render-kvittering (24/12-2026).
      const lead = (b.ackLead ?? 0) + b.text.length - b.text.trimStart().length
      if (tekst) arbejde.push({ slags: 'mellemsvar', tekst, ...noegleFor(b, 'tekst', i),
        ...(b.ackTurn ? { ackTurn: b.ackTurn, streamIndex: b.streamIndex, ...(lead > 0 ? { ackLead: lead } : {}) } : {}) })
      continue
    }
    if (b.type === 'progress') {
      // Fortsætter et spor frem for at starte en ny række.
      const sidste = arbejde[arbejde.length - 1]
      if (sidste && sidste.slags === 'spor') sidste.trin.push(b)
      else arbejde.push({ slags: 'spor', trin: [b] })
      continue
    }
    if (b.type === 'tool_use') kald += 1
    if (b.type === 'thinking' && typeof b.seconds === 'number') sekunder += b.seconds
    arbejde.push({ slags: 'blok', blok: b, ...noegleFor(b, 'blok', i) })
  }
  return {
    work: arbejde, answer: svar,
    workLines: grupperArbejdsLinjer(arbejde, faerdig),
    answerSections: grupperSvarSektioner(svar, faerdig),
    toolCalls: kald, workSeconds: Math.round(sekunder),
  }
}

/** Blokke der tegnes som en række i arbejdsområdet.
 *
 * `progress` er narrationen fra live-working_step, persisteret så forløbet
 * overlever en reload. Den er ARBEJDE uanset hvor den står — lå den i
 * svaret, ville «Analyserede billede…» blive tegnet som replik. */
function erArbejdsBlok(b: ContentBlock): boolean {
  return b.type === 'tool_use' || b.type === 'thinking'
    || b.type === 'skill_surface' || b.type === 'progress'
    // `approval` hører til ARBEJDET (2/11-2026). Uden den faldt en godkendelse
    // der stod efter sidste værktøjskald i `svar` — og blev tegnet som en del
    // af replikken, nederst i beskeden under slutteksten. Målt på Bjørns
    // skærmbillede af code mode: «Hvorfor vises de i bunden af din besked?»
    // `chatFlowModel` havde reglen; denne model havde den ikke, så fixet i
    // `fletGodkendelser` blev kun synligt i chat mode.
    || b.type === 'approval'
}

/** Behold hver syntese synlig, og saml de følgende detaljer i én foldbar række. */
function grupperArbejdsLinjer(arbejde: readonly ArbejdsElement[], faerdig: boolean): ArbejdsSektion[] {
  if (harAutoritativeRunder(arbejde)) return arbejdsLinjerEfterRundeidentitet(arbejde, faerdig)
  const sektioner: ArbejdsSektion[] = []
  let elementer: ArbejdsElement[] = []
  const afslut = () => {
    if (elementer.some((e) => e.slags === 'blok' && (e.blok.type === 'tool_use' || e.blok.type === 'thinking'))) {
      sektioner.push({ slags: 'runde', elementer })
    } else {
      for (const element of elementer) sektioner.push({ slags: 'enkelt', element })
    }
    elementer = []
  }
  for (const e of arbejde) {
    if (e.slags === 'mellemsvar') {
      afslut()
      sektioner.push({ slags: 'syntese', tekst: e.tekst, noegle: e.noegle, ackTurn: e.ackTurn, streamIndex: e.streamIndex, ackLead: e.ackLead })
    } else {
      if (starterNyRunde(elementer, e)) {
        // Tænkeblokke der kom EFTER forrige rundes sidste kald hører til DEN
        // runde der nu begynder: de er forberedelse til det arbejde der følger.
        // De flytter derfor med over i stedet for at blive en hale på den
        // forrige — indholdet og ejerskabet bevares, kun rundens grænse flyttes.
        const baerende: ArbejdsElement[] = []
        while (elementer.length) {
          const hale = elementer[elementer.length - 1]
          if (hale?.slags === 'blok' && hale.blok.type === 'thinking') baerende.unshift(elementer.pop()!)
          else break
        }
        afslut()
        elementer.push(...baerende)
      }
      elementer.push(e)
    }
  }
  afslut()
  return sektioner
}

/** Hvad der åbner en ny arbejdsrunde i Code Mode.
 *
 * KUN et værktøjskald med en ANDEN `roundId`. En tænkeblok er ikke en grænse
 * (rettet 30/11-2026).
 *
 * Her stod før `if (next.blok.type === 'thinking') return tools.every((t) =>
 * t.roundComplete)` — altså: enhver tanke efter en afsluttet runde blev sin
 * egen sektion. Målt i den kørende Desk: to værktøjskald gav TRE rundesektioner,
 * hvor de to var rene tænkeblokke, og hver ny sektion blev født med
 * `overdraget = false` — altså en ny AKTIV rundelinje midt i en tur der ikke
 * havde nogen ny runde. Det er den «genopståen» Bjørn så, og den gav samtidig
 * to linjer der begge fremstod aktive.
 *
 * En tanke efter `round_complete` er forberedelse til syntesen eller til det
 * næste arbejde. Den hører til den runde der følger — ikke til en ny rundes
 * visuelle identitet. Kommer der aldrig et nyt kald, bliver den stående i den
 * runde den kom efter, hvilket er præcis dens faktiske ejerskab.
 */
function starterNyRunde(elementer: readonly ArbejdsElement[], next: ArbejdsElement): boolean {
  if (next.slags !== 'blok') return false
  const tools = elementer.flatMap((e) => e.slags === 'blok' && e.blok.type === 'tool_use' ? [e.blok] : [])
  if (!tools.length) return false
  if (next.blok.type !== 'tool_use') return false
  const previous = tools[tools.length - 1]!
  return Boolean(previous.roundId && next.blok.roundId && previous.roundId !== next.blok.roundId)
}

/**
 * Del svaret i blokke og runder, så rækkefølgen bevares.
 *
 * Kun `erArbejdsBlok` afgør hvad der er en runde — den SAMME regel som `opdel`
 * bruger til at afgøre hvad der er arbejde. Det er med vilje: en blok der er
 * arbejde inde i folden skal også være en rundelinje uden for den. Ellers
 * tegnes de to steder af hvert sit sprog, og det er netop den divergens Bjørn
 * målte 27/11-2026 (ikon, ur og en løs tænke-linje uden for folden mod én
 * samlet linje inde i den).
 */
/**
 * En svar-sektions identitet.
 *
 * Målt 8/12-2026 (MN-EIU, persistent leveranceidentitet): nøglen faldt tilbage
 * på en POSITIONSTÆLLER (`svar:0`, `svar:1`) når blokken ikke havde `blokId` —
 * og medieblokke har den aldrig, fordi reduceren kun stempler tekst og
 * tænkning. En sen runde der blev indskudt før svaret skubbede tælleren, React
 * remountede fladen, og en åben widget eller et billede blinkede.
 *
 * Medieblokke får derfor deres nøgle fra blokkens EGEN reference —
 * `attachment_id`, `url` eller `tool_use_id` — som er den samme i live-formen
 * og i den persisterede form. Tekst beholder det hidtidige format: live-tekst
 * har `blokId`, og persisteret tekst har en frossen liste, så positionstælleren
 * er stabil dér.
 */
function stabilSektionsNoegle(blokke: readonly ContentBlock[], brugte: Map<string, number>): string {
  // ANKERET er sektionens FØRSTE stabile reference — ikke en sammenføjning af alle. Før stod her
  // `.join('|')`: nøglen blev `svar:b4` da svaret begyndte og `svar:b4|b5` i det øjeblik en sen
  // syntese begyndte i SAMME sektion (før dens runde var landet). Nøglen er React-key på
  // `.rv-svar-tekst`, så svaret blev remountet midt i læsningen (målt 10/12-2026 gennem
  // streamReducer). En nøgle der ændres ved append er det samme som ingen nøgle.
  const kerne = blokke.map(stabilBlokReference).find(Boolean) ?? ''
  if (kerne) {
    const basis = `svar:${kerne}`
    const n = brugte.get(basis) ?? 0
    brugte.set(basis, n + 1)
    return n === 0 ? basis : `${basis}#${n}`
  }
  // Intet stabilt reference-felt: samme positionstæller som før, så en
  // eksisterende nøgle ikke skifter betydning for ture der allerede er vist.
  const n = brugte.get('__position') ?? 0
  brugte.set('__position', n + 1)
  return `svar:${n}`
}

function stabilBlokReference(b: ContentBlock): string {
  if (b.type === 'text') return b.blokId ? String(b.blokId) : ''
  if (b.type === 'image' || b.type === 'video') {
    const ref = b.attachment_id || b.url || b.tool_use_id || b.filename
    if (ref) return `${b.type}:${ref}`
    return b.src ? `${b.type}:src:${kortHash(b.src)}` : ''
  }
  if (b.type === 'file') {
    const ref = b.attachment_id || b.url || b.tool_use_id || b.filename
    return ref ? `file:${ref}` : ''
  }
  return ''
}

function kortHash(tekst: string): string {
  let h = 2166136261
  for (let i = 0; i < tekst.length; i++) {
    h ^= tekst.charCodeAt(i)
    h = Math.imul(h, 16777619)
  }
  return (h >>> 0).toString(36)
}

function grupperSvarSektioner(svar: readonly ContentBlock[], faerdig: boolean): SvarSektion[] {
  if (svarHarAutoritativeRunder(svar)) return svarEfterRundeidentitet(svar, faerdig)
  const sektioner: SvarSektion[] = []
  let blokke: ContentBlock[] = []
  let elementer: ArbejdsElement[] = []

  // Svar-sektionerne tælles for sig. `svarSektioner` vokser når en sen runde
  // indskydes, så et indeks i den samlede liste flytter sig og React remounter
  // paragraffen (målt 30/11-2026 i Chromium: både live→gemt og sen-merge tabte
  // svarparagraffen). Tælleren her ændrer sig ikke ved en indskudt runde.
  // Svar-sektionerne tælles for sig. Nøglen kommer fra blokkens EGEN reference
  // (`stabilSektionsNoegle`), ikke fra en positionstæller: en indskudt runde
  // flyttede tælleren, React remountede fladen, og en åben widget eller et
  // billede blinkede (målt 8/12-2026).
  const brugteNoegler = new Map<string, number>()
  const afslutBlokke = () => {
    if (blokke.length === 0) return
    sektioner.push({ slags: 'blokke', blokke, noegle: stabilSektionsNoegle(blokke, brugteNoegler) })
    blokke = []
  }
  const afslutRunde = () => {
    if (elementer.length === 0) return
    sektioner.push({ slags: 'runde', elementer })
    elementer = []
  }

  for (const b of svar) {
    if (!erArbejdsBlok(b)) {
      afslutRunde()
      blokke.push(b)
      continue
    }
    afslutBlokke()
    if (b.type === 'progress') {
      // Fortsætter sporet frem for at starte en ny række — samme greb som i
      // `opdel`, så en runde med ni progress-blokke bliver én linje.
      const sidste = elementer[elementer.length - 1]
      if (sidste && sidste.slags === 'spor') sidste.trin.push(b)
      else elementer.push({ slags: 'spor', trin: [b] })
      continue
    }
    const element: ArbejdsElement = { slags: 'blok', blok: b }
    if (starterNyRunde(elementer, element)) afslutRunde()
    elementer.push(element)
  }
  afslutRunde()
  afslutBlokke()
  return sektioner
}

const blokRundeKey = (b: ContentBlock): string | undefined => (b.type === 'thinking' || b.type === 'tool_use' ? b.roundKey : undefined)

/** Alle tænke- og kaldblokke i SVAR-banen (arbejde der kommer efter svaret er begyndt) bærer runtime's `roundKey`? */
function svarHarAutoritativeRunder(svar: readonly ContentBlock[]): boolean {
  let nogen = false
  for (const b of svar) {
    if (b.type !== 'thinking' && b.type !== 'tool_use') continue
    if (!b.roundKey) return false
    nogen = true
  }
  return nogen
}

/**
 * Sene runder (efter at svaret er begyndt) grupperes efter runtime's rundeidentitet, med SAMME regler som arbejdsfoldens `opdelEfterRundeidentitet`:
 * én runde = én linje, forankret ved rundens første KALD; tænkning før kaldet bufres i rundens eget afsnit (den forrige linje bærer «Tænker»);
 * den første sene runde uden en forrige linje i banen får sin linje straks; en runde uden kald får sin linje når visningen er færdig.
 * Uden dette lå hver sen rundes tænkning som en separat «Tænker»-linje under de efterladte linjer.
 */
function svarEfterRundeidentitet(svar: readonly ContentBlock[], faerdig: boolean): SvarSektion[] {
  const sektioner: SvarSektion[] = []
  const pladser = new Map<string, number>()
  const ventende = new Map<string, ArbejdsElement[]>()
  let blokke: ContentBlock[] = []
  let senesteRunde: number | null = null
  const brugteNoegler = new Map<string, number>()
  const afslutBlokke = () => {
    if (blokke.length === 0) return
    sektioner.push({ slags: 'blokke', blokke, noegle: stabilSektionsNoegle(blokke, brugteNoegler) })
    blokke = []
  }
  // Strækning som i `opdelEfterRundeidentitet`: ingen tekst siden den seneste runde-sektion → samme linje.
  const iStraekning = () => blokke.length === 0 && sektioner.length > 0 && sektioner[sektioner.length - 1]!.slags === 'runde'
  const opretRunde = (key: string, elementer: ArbejdsElement[]) => {
    if (iStraekning()) {
      pladser.set(key, sektioner.length - 1)
      ;(sektioner[sektioner.length - 1] as { slags: 'runde'; elementer: ArbejdsElement[] }).elementer.push(...elementer)
      return
    }
    pladser.set(key, sektioner.length)
    senesteRunde = sektioner.length
    sektioner.push({ slags: 'runde', elementer })
  }
  const tilfoej = (plads: number, e: ArbejdsElement) => (sektioner[plads] as { slags: 'runde'; elementer: ArbejdsElement[] }).elementer.push(e)
  for (const b of svar) {
    if (!erArbejdsBlok(b)) { blokke.push(b); continue }
    const key = blokRundeKey(b)
    if (!key) {
      // Spor, godkendelser m.m.: hører til den seneste runde hvis der er en.
      if (senesteRunde !== null) { tilfoej(senesteRunde, { slags: 'blok', blok: b }); continue }
      afslutBlokke(); blokke.push(b); continue
    }
    const e: ArbejdsElement = { slags: 'blok', blok: b }
    const plads = pladser.get(key)
    if (plads !== undefined) tilfoej(plads, e)
    else if (b.type === 'tool_use') { afslutBlokke(); opretRunde(key, [...(ventende.get(key) ?? []), e]); ventende.delete(key) }
    else if (senesteRunde === null && ventende.size === 0) { afslutBlokke(); opretRunde(key, [e]) }
    // Situation B i svar-banen: tænkning lige efter tekst (en senere runde efter at svaret er begyndt) fødder linjen straks, som i arbejdsfolden.
    else if (b.type === 'thinking' && (blokke.length > 0 || sektioner[sektioner.length - 1]?.slags === 'blokke')) { afslutBlokke(); opretRunde(key, [...(ventende.get(key) ?? []), e]); ventende.delete(key) }
    else ventende.set(key, [...(ventende.get(key) ?? []), e])
  }
  afslutBlokke()
  if (faerdig) for (const [key, elementer] of ventende) opretRunde(key, elementer)
  return sektioner
}

const rundeNoegleAf = (e: ArbejdsElement): string | undefined =>
  e.slags === 'blok' && (e.blok.type === 'thinking' || e.blok.type === 'tool_use') ? e.blok.roundKey : undefined

/** Alle tænke- og kaldblokke bærer runtime's `roundKey`? Så afgør identiteten grupperingen; ellers bruges den
 *  bagudkompatible udledning (gemte beskeder fra før 1/12-2026, ældre servere). Blandede lister er udledte. */
function harAutoritativeRunder(arbejde: readonly ArbejdsElement[]): boolean {
  let nogen = false
  for (const e of arbejde) {
    if (e.slags !== 'blok' || (e.blok.type !== 'thinking' && e.blok.type !== 'tool_use')) continue
    if (!e.blok.roundKey) return false
    nogen = true
  }
  return nogen
}

/**
 * Gruppering efter RUNTIME's rundeidentitet, ikke efter tekst og antal kald (1/12-2026).
 *
 * Én runde = én linje: tænkning og værktøjskald med samme `roundKey` samles i ét afsnit, uanset hvor teksten ligger imellem.
 * Linjen står der hvor rundens FØRSTE tænke- eller kaldblok stod, og flyttes aldrig: tekst og kald der kommer bagefter
 * bliver i deres egen kronologiske orden, og en tænke-linje fortsætter som kaldslinje med samme node. Teksten (syntesen) er
 * fortsat sit eget afsnit på sin kronologiske plads. Afsnittene er et præfiks-stabilt resultat: tilføjes blokke bagest, ændres
 * intet der allerede er tildelt.
 */
function arbejdsLinjerEfterRundeidentitet(arbejde: readonly ArbejdsElement[], faerdig: boolean): ArbejdsSektion[] {
  const sektioner: ArbejdsSektion[] = []
  const pladser = new Map<string, number>()
  // Tænkning der kommer FØR rundens første kald (og ikke i den allerførste runde) får ingen linje endnu: den er den forrige linjes levende
  // aktivitet («Tænker»), og rundens egen linje står først hvor dens kald står, efter rundens syntese. Rundens tænkning bliver i rundens eget
  // afsnit når linjen opstår, så intet element skifter ejer. En runde der aldrig får et kald, får sin linje når visningen er færdig.
  const ventende = new Map<string, ArbejdsElement[]>()
  let senesteRunde: number | null = null
  // En STRÆKNING er arbejde mellem to synteser (2/12-2026): runder uden tekst imellem er ÉN linje. Identiteten er stadig pr. runde (`roundKey`);
  // kun visningens enhed er strækningen. Ligger den seneste sektion en runde, når den næste rundes første KALD kommer, hører runden til samme sektion. Tænkning før kaldet bufres som før (strækningens linje bærer «Tænker»), så en runde hvis tekst lukker strækningen ikke står i to sektioner.
  const iStraekning = () => sektioner.length > 0 && sektioner[sektioner.length - 1]!.slags === 'runde'
  const opretRunde = (key: string, elementer: ArbejdsElement[]) => {
    if (iStraekning()) {
      pladser.set(key, sektioner.length - 1)
      ;(sektioner[sektioner.length - 1] as { slags: 'runde'; elementer: ArbejdsElement[] }).elementer.push(...elementer)
      return
    }
    pladser.set(key, sektioner.length)
    senesteRunde = sektioner.length
    sektioner.push({ slags: 'runde', elementer })
  }
  for (const e of arbejde) {
    if (e.slags === 'mellemsvar') {
      sektioner.push({ slags: 'syntese', tekst: e.tekst, noegle: e.noegle, ackTurn: e.ackTurn, streamIndex: e.streamIndex, ackLead: e.ackLead })
      continue
    }
    const key = rundeNoegleAf(e)
    if (key) {
      const plads = pladser.get(key)
      if (plads !== undefined) {
        ;(sektioner[plads] as { slags: 'runde'; elementer: ArbejdsElement[] }).elementer.push(e)
      } else if (e.slags === 'blok' && e.blok.type === 'tool_use') {
        opretRunde(key, [...(ventende.get(key) ?? []), e])
        ventende.delete(key)
      } else if (senesteRunde === null && ventende.size === 0) {
        opretRunde(key, [e]) // turens allerførste runde: ingen forrige linje at bære aktiviteten
      } else if (e.slags === 'blok' && e.blok.type === 'thinking' && sektioner[sektioner.length - 1]?.slags === 'syntese') {
        // SITUATION B (2/12-2026): tænkning lige efter en syntese. Den forrige strækning er overdraget af teksten og kan ikke bære aktiviteten, så den nye strækning
        // fødes af tænkningen — ellers er der ingen aktiv linje til kaldet kommer (målt: 4-6 s i harnessen, ca. 5 s pr. runde i den rigtige app).
        opretRunde(key, [...(ventende.get(key) ?? []), e])
        ventende.delete(key)
      } else {
        ventende.set(key, [...(ventende.get(key) ?? []), e])
      }
      continue
    }
    // Spor, godkendelser m.m.: hører til den seneste runde hvis der er en, ellers står de for sig.
    if (senesteRunde !== null) (sektioner[senesteRunde] as { slags: 'runde'; elementer: ArbejdsElement[] }).elementer.push(e)
    else sektioner.push({ slags: 'enkelt', element: e })
  }
  if (faerdig) for (const [key, elementer] of ventende) opretRunde(key, elementer)
  return sektioner
}
