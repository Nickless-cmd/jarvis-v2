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
  /** Brugerens manuelle disclosure; null/undefined = automatisk. */
  manualOpen?: boolean | null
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
  /** Er det tidlige fold åbent (manuelt override ellers automatik)? */
  headOpen: boolean
  /** Indeks for den autoritative svargrænse i `blocks`, -1 hvis ingen. */
  boundaryIndex: number
}

const SURFACE_TYPES = new Set(['image', 'image_generation_call', 'video', 'file'])

/**
 * Leveringskontrakten for flader (ejerens kontrakt). En flades placering afgøres ALDRIG af
 * om den ankommer før eller efter svarets første tekst, men af runtimes leveringsmetadata:
 *  1. produceret, ikke leveret      → arbejdsartefakt i arbejdsrunden
 *  2. autoritativt leveret          → besvarelse, bevaret på serverens placering
 *  3. afbrudt/fejlet før levering   → arbejdsartefakt med korrekt status
 * Klienten opfinder ingen levering og tilbagefører ingen leveret flade til folden.
 */
function surfaceStamped(b: ContentBlock | undefined): boolean {
  return !!b && SURFACE_TYPES.has(b.type) && (b as { delivery?: string }).delivery === 'terminal'
}

export type SurfaceArtifactStatus = 'produced' | 'interrupted' | 'failed'

function textVisible(visible: readonly ContentBlock[], i: number): boolean {
  const b = visible[i]
  return b?.type === 'text' && b.text.trim().length > 0
}

function blockVisible(blocks: readonly ContentBlock[], visible: readonly ContentBlock[], i: number): boolean {
  return blocks[i]?.type === 'text' ? textVisible(visible, i) : i < visible.length
}

function blockRoundKey(b: ContentBlock): string | undefined {
  const k = (b as { roundKey?: string }).roundKey
  return typeof k === 'string' && k ? k : undefined
}

function blockId(b: ContentBlock): string | undefined {
  const k = (b as { blokId?: string; id?: string }).blokId ?? (b.type === 'tool_use' ? b.id : undefined)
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
  const lastRound = rounds.length ? rounds[rounds.length - 1] : null

  // ── Er et svar faktisk synligt? (frontier, ikke modtagelse)
  let answerStarted = false
  if (boundary >= 0) {
    for (let i = boundary; i < blocks.length; i++) {
      const t = blocks[i]?.type
      if ((t === 'text' || (t && SURFACE_TYPES.has(t))) && blockVisible(blocks, visible, i)) { answerStarted = true; break }
    }
  }

  // Åbent mens turen arbejder, og mens et deklareret svar endnu ikke er synligt (pacerens hale efter
  // transportens slutning): hovedet folder først når det leverede indhold faktisk bliver synligt.
  const headOpen = input.manualOpen ?? ((working || boundary >= 0) && !answerStarted)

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
        legacy: d.legacy, blockIndexes: d.idx,
        // Den aktive linje står altid frem — sen runde uden for det lukkede hoved.
        slotVisible: headOpen || active,
      })
    } else if (d.t === 'text') {
      const b = blocks[d.i]!
      const key = `text:${blockId(b) ?? blockRoundKey(b) ?? 'i'}:${blockId(b) ? '' : d.i}`
      const isAnswer = boundary >= 0 ? d.i >= boundary : (!hasTools && !runtimeContract)
      if (isAnswer) nodes.push({ kind: 'answer', key, blockIndex: d.i, slotVisible: true })
      else if (standaloneAllowed && (b as { phase?: string }).phase === 'commentary') nodes.push({ kind: 'synthesis', key, blockIndex: d.i, owner: 'standalone', slotVisible: true })
      else nodes.push({ kind: 'synthesis', key, blockIndex: d.i, owner: 'head', slotVisible: headOpen })
    } else {
      const b = blocks[d.i]!
      // Leveret = runtimes eget stempel, eller placeret af serveren i svarområdet efter den
      // deklarerede grænse, eller en tur uden arbejde (intet arbejde fladen kan tilhøre).
      const delivered = surfaceStamped(b) || (boundary >= 0 && d.i > boundary) || !hasTools
      const artifactStatus: SurfaceArtifactStatus = phase === 'failed' ? 'failed' : phase === 'cancelled' ? 'interrupted' : 'produced'
      nodes.push({
        kind: 'surface', key: `surface:${blockId(b) ?? `i${d.i}`}`, blockIndex: d.i,
        delivered, ...(delivered ? {} : { artifactStatus }), slotVisible: delivered || headOpen,
      })
    }
  }

  const hasHeadContent = earlyRoundKeys.length > 0 || nodes.some(n => n.kind === 'synthesis' && n.owner === 'head')
    || (working && !answerStarted)
  if (hasHeadContent) {
    nodes.unshift({ kind: 'head', key: 'head', open: headOpen, earlyRoundKeys, slotVisible: true })
  }

  return { nodes, activeRoundKey, answerStarted, headOpen, boundaryIndex: boundary }
}

/** Det der faktisk vises nu (lukket/udfoldet afgøres af `slotVisible`). */
export function visibleNodes(p: RoundPresentation): PresentationNode[] {
  return p.nodes.filter(n => n.slotVisible)
}
