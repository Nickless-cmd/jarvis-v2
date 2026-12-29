import { annotationFor, annotationKey, mergeAnnotations, validToolId } from '../../lib/roundAnnotations'
import type { ContentBlock } from '../../lib/sseProtocol'
import type { ApiConfig } from '../../lib/api'
import { groupToolRounds, mergeActiveItem, type RenderBlock } from '../../lib/toolRounds'
import { denseBlocks } from '../../lib/blockHelpers'
import { MarkdownRenderer } from './MarkdownRenderer'
import { ToolCard } from './ToolCard'
import { ToolGroupCard } from './ToolGroupCard'
import { AttachmentBlock } from './AttachmentBlock'
import { WidgetBlock } from './WidgetBlock'
import { McpAppBlock } from './McpAppBlock'
import { VideoBlock } from './VideoBlock'
import { ThinkingLine } from './ThinkingLine'
import { SkillLine, SkillSurfaceLine } from './SkillLine'
import { SKILL_VAERKTOEJER } from '../../lib/skillLinje'
import { TankeResumeLinje } from './TankeResumeLinje'
import { BilledArbejdeAnimation, GeneratedImageGallery, levendeBilledArbejde } from './ImageGeneration'
import { BilledPart } from './BilledPart'
import { HistoriskGodkendelse } from './HistoriskGodkendelse'
import { RoutinePauseApproval } from './RoutinePauseApproval'

type ProgressBlock = Extract<ContentBlock, { type: 'progress' }>

/**
 * Et kald han er GÅET VIDERE fra, kører ikke — uanset hvad blokken siger.
 *
 * Bjørn 17/9-2026: «mange gange står tool kørsler og pulserer selv om han er
 * videre». To veje dertil: en gemt besked hvis resultat-blok mangler (foldningen
 * starter alle kald som «running»), og en udfalds-status klienten ikke kendte.
 *
 * Regler, i den rækkefølge de afgør:
 *  - Beskeden er færdig (ikke streaming) → intet kører.
 *  - Der kommer en tekst eller tanke EFTER kaldet → modellen har fået alle
 *    resultater fra den batch og er i gang med næste runde.
 * Et andet kald efter det tæller IKKE: parallelle kald i samme batch kan blive
 * færdige i vilkårlig rækkefølge, og det ene kører stadig.
 */
export function afslutForladteKald(blocks: ContentBlock[], streaming: boolean): ContentBlock[] {
  let senereOrd = !streaming
  const ud = blocks.slice()
  for (let i = ud.length - 1; i >= 0; i--) {
    const b = ud[i]
    if (!b) continue
    if (b.type === 'text' || b.type === 'thinking') { senereOrd = true; continue }
    if (b.type === 'tool_use' && senereOrd && (b.status ?? 'running') === 'running') {
      // Beskeden er FÆRDIG og kaldet fik aldrig et resultat: udfaldet er
      // ukendt. Før blev det vist som lykkedes (18/9-2026). Mens der streames
      // kan resultatet stadig være på vej, så dér gælder den gamle regel.
      ud[i] = streaming ? { ...b, status: 'done' } : { ...b, status: 'done', anomali: 'uden-resultat' }
    }
  }
  return ud
}

/** Saml sammenhængende progress-blokke til ét ProgressTrail-element; alt andet
 *  passeres uændret. Ren transform (view-lokal) — persist/wire urørt. */
type ProgressTrailBlock = { type: 'progress_trail'; items: ProgressBlock[] }
type ImageGalleryBlock = { type: 'image_gallery'; images: Array<Extract<ContentBlock, { type: 'image' }>> }
type VisibleBlock = RenderBlock | ProgressTrailBlock | ImageGalleryBlock

function coalesceProgress(blocks: RenderBlock[]): (RenderBlock | ProgressTrailBlock)[] {
  const out: (RenderBlock | ProgressTrailBlock)[] = []
  let run: ProgressBlock[] = []
  const flush = () => {
    if (run.length > 0) {
      out.push({ type: 'progress_trail', items: run })
      run = []
    }
  }
  for (const b of blocks) {
    if (b.type === 'progress') {
      run.push(b as ProgressBlock)
    } else {
      flush()
      out.push(b)
    }
  }
  flush()
  return out
}

function coalesceImages(blocks: (RenderBlock | ProgressTrailBlock)[]): VisibleBlock[] {
  const out: VisibleBlock[] = []
  for (let i = 0; i < blocks.length;) {
    const first = blocks[i]
    if (first?.type !== 'image' || first.kilde !== 'generated' || !first.tool_use_id) {
      if (first) out.push(first)
      i++
      continue
    }
    const images: Array<Extract<ContentBlock, { type: 'image' }>> = []
    while (blocks[i]?.type === 'image' &&
      (blocks[i] as Extract<ContentBlock, { type: 'image' }>).kilde === 'generated' &&
      (blocks[i] as Extract<ContentBlock, { type: 'image' }>).tool_use_id === first.tool_use_id) {
      images.push(blocks[i] as Extract<ContentBlock, { type: 'image' }>)
      i++
    }
    // The first generated image already owns the gallery slot. Adding the
    // next image must update that same slot instead of remounting its content.
    out.push({ type: 'image_gallery', images })
  }
  return out
}

/** Dispatcher content-blocks til de rette rich-komponenter. Density-aware:
 *  videregives til ToolCard (compact|full).
 *
 *  Ren render-lags-transform: groupToolRounds folder en HEL runde vaerktoejs-
 *  kald til ét foldbart tool_group — som mobilen. Ingen wire/persist-aendring;
 *  transformen koerer her, efter fold, lige foer dispatch. */
/** Gemte runde-sætninger slået op på hvert kald de dækker. */
export function etiketterFraBlokke(blocks: ContentBlock[]): Record<string, string> {
  const ud: Record<string, string> = Object.create(null)
  for (const b of blocks) {
    if (b && b.type === 'tool_use_summary') {
      for (const id of b.preceding_tool_use_ids) if (validToolId(id)) ud[annotationKey(id, b.roundKey)] = b.summary
    }
  }
  return ud
}

/** Gemte tænke-resuméer slået op på hvert kald de dækker (visningen «thinking»). */
export function resumeerFraBlokke(blocks: ContentBlock[]): Record<string, string> {
  const ud: Record<string, string> = Object.create(null)
  for (const b of blocks) {
    if (b && b.type === 'tool_use_summary' && b.thinking_summary) {
      for (const id of b.preceding_tool_use_ids) if (validToolId(id)) ud[annotationKey(id, b.roundKey)] = b.thinking_summary
    }
  }
  return ud
}

/** Bind overskrifter og resuméer før Chat og Code deler turen ved hver besvarelse. */
export function turnAnnotations(taet: ContentBlock[], liveLabels?: Record<string, string>,
  liveThoughts?: Record<string, string>, source = taet) {
  return {
    labels: mergeAnnotations(source, etiketterFraBlokke(taet), liveLabels),
    thoughts: mergeAnnotations(source, resumeerFraBlokke(taet), liveThoughts),
  }
}

/** En genereret `text/html` er en widget. Begge betingelser skal holde:
 *  `kilde: 'generated'` udelukker en UDGIVET html-fil (`publish_file`), som
 *  Bjørn selv har bedt om at få som fil — den skal stadig være et kort. */
function erWidget(b: { mime_type?: string; kilde?: string; attachment_id?: string }): boolean {
  return String(b.mime_type || '').toLowerCase().startsWith('text/html')
    && String(b.kilde || '') === 'generated'
    && !!String(b.attachment_id || '').trim()
}


export function BlocksRenderer({
  blocks,
  density,
  streaming,
  hale,
  rundeEtiketter,
  tankeResumeer,
  visTankeResumeer = false,
  beskedId,
  config,
  samletTanke = false,
  bevarBlokke = false,
}: {
  blocks: ContentBlock[]
  density: 'compact' | 'full'
  streaming: boolean
  /** Ruller teksten stadig? Se `MarkdownRenderer.hale`. Udeladt = foelger `streaming`. */
  hale?: boolean
  /** Beskeden blokkene hører til — så et afkortet værktøjs-resultat kan hentes. */
  beskedId?: string
  config?: ApiConfig
  /**
   * Runde-etiketter slået op på tool-id — «Rettede fejl i login».
   *
   * Kommer fra streamens `tool_round_label`. Udeladt = ingen overskrifter;
   * tråden ser ud som før.
   */
  rundeEtiketter?: Record<string, string>
  /** Live tænke-resuméer fra streamen (visningen «thinking»). */
  tankeResumeer?: Record<string, string>
  /** Chat-forløbet viser rundens korte syntese også i normal visning. */
  visTankeResumeer?: boolean
  /**
   * Smelt sammenhængende aktiviteter til ÉN række — chat mode.
   *
   * `groupToolRounds` bryder runden ved enhver tekstblok, så et forløb med
   * mellemtekst bliver en log af linjer. Med dette flag køres
   * `mergeActiveItem` bagefter, og forløbet bliver én række med detaljerne
   * bag folden. Se `mergeActiveItem`.
   *
   * Kun chat mode sætter den: code mode har sin egen rækkevisning, hvor
   * synteser bevidst står frit som `syntese`-sektioner.
   */
  samletTanke?: boolean
  /** Code Mode: se `MarkdownRenderer.bevarBlokke`. Udeladt = gammel adfærd. */
  bevarBlokke?: boolean
}) {
  // denseBlocks FØRST: fjern sparsomme huller (foldede tool_result-indices) FØR
  // groupToolRounds/coalesceProgress itererer med for..of — ellers crash på et
  // undefined-hul (sort skærm, Bjørn 9. jul).
  // Rundernes sætninger: de GEMTE (tool_use_summary-blokke i beskeden) plus
  // de LIVE (streamens tool_round_label). Blokkene tages ud før grupperingen —
  // midt i blokkene ville de dele en runde op.
  const taet = denseBlocks(blocks)
  const { labels: etiketter, thoughts: resumeer } = turnAnnotations(taet, rundeEtiketter, tankeResumeer)
  const udenEtiketter = taet.filter((b) => b.type !== 'tool_use_summary')
  const afsluttet = afslutForladteKald(udenEtiketter, streaming)
  const grupperet = groupToolRounds(afsluttet)
  // `mergeActiveItem` kører EFTER grupperingen og KUN når fladen beder om det
  // (chat mode). Rækkefølgen er ikke ligegyldig: grupperingen ejer fejl- og
  // anomali-undtagelserne, sammenlægningen må ikke kunne pakke dem ind.
  const forloeb = samletTanke ? mergeActiveItem(grupperet) : grupperet
  const rendered = coalesceImages(coalesceProgress(forloeb))
  const lastIdx = rendered.length - 1
  // Stabil reference (scenarie 37): en tekstblok med entydig `blokId` nøgles på
  // sin identitet, så omordning flytter DOM-noden i stedet for at remounte den.
  // En forfattermarkør kan splitte én serverblok i flere tekststykker med
  // samme blokId. Første stykke skal beholde sin nøgle, når halen kommer til.
  const forekomster = new Map<string, number>()
  const noegleFor = (b: (typeof rendered)[number], i: number) => {
    if (b.type === 'text' && b.blokId) {
      const n = forekomster.get(b.blokId) ?? 0
      forekomster.set(b.blokId, n + 1)
      return n ? `id:${b.blokId}:part:${n}` : `id:${b.blokId}`
    }
    return b.type === 'image_gallery' && b.images[0]?.attachment_id ? `surface:${b.images[0].attachment_id}`
      : (b.type === 'image' || b.type === 'file' || b.type === 'video') && (b.attachment_id || b.url) ? `surface:${b.attachment_id || b.url}`
      : i
  }

  return (
    <>
      {rendered.map((b, i) => (
        <BlockView key={noegleFor(b, i)} block={b} blokIndeks={i} density={density} streaming={streaming} hale={hale} bevarBlokke={bevarBlokke} isLast={i === lastIdx} rundeEtiketter={etiketter} tankeResumeer={resumeer} visTankeResumeer={visTankeResumeer} beskedId={beskedId} config={config} />
      ))}
    </>
  )
}

function BlockView({
  block,
  blokIndeks,
  density,
  streaming,
  hale,
  isLast,
  rundeEtiketter,
  tankeResumeer,
  visTankeResumeer,
  beskedId,
  config,
  bevarBlokke = false,
}: {
  block: VisibleBlock
  blokIndeks: number
  density: 'compact' | 'full'
  streaming: boolean
  hale?: boolean
  isLast: boolean
  /** Se `BlocksRenderer` — til at hente et afkortet værktøjs-resultat. */
  beskedId?: string
  config?: ApiConfig
  /** Rundens overskrift, slået op på kaldets id. Se `BlocksRenderer`. */
  rundeEtiketter?: Record<string, string>
  tankeResumeer?: Record<string, string>
  visTankeResumeer: boolean
  /** Code Mode: se `MarkdownRenderer.bevarBlokke`. */
  bevarBlokke?: boolean
}) {
  switch (block.type) {
    // Narrationen vises KUN mens der streames. Når turen er slut, staar den i
    // «Forløb» under beskeden — hvor den er blevet til den metadata linjen
    // manglede. Foer stod begge dele samtidig, og Bjoern saa to forloeb paa
    // samme besked (8/9-2026). Live har den stadig en opgave: den er det
    // eneste der fortaeller hvad der sker lige nu.
    case 'progress_trail':
    case 'progress':
      // «Forløb (N)» er afløst af ændringskortet i MessageRow, så det også
      // vises når denne renderer kun får slutteksten i rækkevisning.
      return null
    // Godkendelsen som ARBEJDE, ikke som samtale (31/10-2026, Bjørn:
    // «burde disse 2 ikk have ligget inde i det foldet hovede»). Blokken
    // lægges paa af `lib/godkendelseIFolden.ts`; her tegnes den bare som
    // den samme linje historikken altid har brugt — uden knapper, med
    // mindre den matcher den godkendelse der venter lige nu (se dens `live`).
    case 'approval':
      return <HistoriskGodkendelse data={block} />
    case 'routine_pause_approval':
      return <RoutinePauseApproval config={config} approvalId={block.approvalId} revision={block.revision} name={block.name} />
    case 'text':
      return <MarkdownRenderer text={block.text} streaming={streaming} hale={hale} bevarBlokke={bevarBlokke} blokId={block.blokId} fladeStemmeFallback={beskedId ? `b${blokIndeks}` : undefined} ackTurn={block.ackTurn} streamIndex={block.streamIndex} ackLead={block.ackLead} />
    case 'tool_group':
      {
        // Etiketten daekker HELE runden, saa det foerste kald der har en, er
        // rundens. Opslaget gaar paa kaldets id og ikke paa raekkefoelgen: en
        // sen etiket ville ellers saette sig over de forkerte kald.
        const etik = block.tools.map((t) => annotationFor(rundeEtiketter, t)).find(Boolean)
        // «Tænkning»: resuméet af tænkningen står OVER gruppen (Claude Desktop §2).
        const resume = visTankeResumeer
          ? block.tools.map((t) => annotationFor(tankeResumeer, t)).find(Boolean)
          : undefined
        // Generering ELLER analyse — ét opslag, så et nyt billedværktøj ikke
        // kan blive husket her og glemt de to andre steder.
        const billedArbejde = streaming ? levendeBilledArbejde(block.tools) : null
        return (
          <>
            {resume ? <TankeResumeLinje tekst={resume} /> : null}
            <ToolGroupCard block={block} density={density} etiket={etik} />
            {billedArbejde ? <BilledArbejdeAnimation arbejde={billedArbejde} config={config} /> : null}
          </>
        )
      }
    case 'tool_use': {
      const billedArbejde = streaming ? levendeBilledArbejde([block]) : null
      return billedArbejde
        ? <><ToolCard block={block} density={density} beskedId={beskedId} config={config} /><BilledArbejdeAnimation arbejde={billedArbejde} config={config} /></>
        : SKILL_VAERKTOEJER.has(block.name)
        ? <SkillLine block={block} density={density} />
        : <ToolCard block={block} density={density}
            beskedId={beskedId} config={config} />
    }
    case 'image':
      // LIVE billede bærer en `src` (data-URL fra streamen) og kan tegnes med
      // det samme. PERSISTERET bærer kun en reference og skal hentes med token
      // — uden denne forgrening faldt et gemt billede ud af tråden efter reload.
      return <AttachmentBlock block={{ ...block, type: 'image' }} />
    case 'video':
      // Live baerer en data-URL fra streamen; persisteret baerer en reference
      // der skal hentes med token. VideoBlock kender begge veje.
      return <VideoBlock block={block} />
    case 'image_generation_call':
      // Parten bærer hele livscyklussen på én plads: animation mens kaldet
      // kører, billedet når det ankommer. Den er bevidst IKKE i `isDelivery`,
      // så den bliver hvor den blev født i stedet for at hoppe til bunden.
      return <BilledPart part={block} />
    case 'image_gallery':
      return <GeneratedImageGallery images={block.images} />
    case 'file':
      // En GENERERET text/html er en widget, ikke en fil man henter. Grenen
      // ligger her og ikke i serverens `_bloktype`, fordi en ny bloktype ville
      // ramme `default: return null` i en ældre desk — og så forsvandt den
      // helt. Som `file` viser en gammel klient et download-kort: ringere,
      // men synligt. (Auto-opdateringen er ikke øjeblikkelig.)
      // Uden config kan dokumentet ikke hentes (token). Så falder den tilbage
      // til kortet — ringere, men ærligt; en widget der ikke kan hente sit
      // indhold ville stå som en tom rude.
      if (block.mcp_app || /(?:^|;)\s*profile\s*=\s*["']?mcp-app(?:["']?\s*(?:;|$))/i.test(String(block.mime_type || ''))) {
        return <McpAppBlock block={block} config={config} />
      }
      if (config && erWidget(block)) return <WidgetBlock block={block} config={config} />
      // UDGIVET fil (`publish_file`) eller en vedhæftning. Havde ingen gren
      // før, så den ramte `default: return null` — filen lå i beskeden og nåede
      // aldrig skærmen (målt 15/9-2026).
      return <AttachmentBlock block={block} />
    case 'skill_surface':
      return <SkillSurfaceLine block={block} />
    case 'thinking':
      // Én linje med live-tid og fold-ud — som mobilen og runde-linjen (Bjørn
      // 16/9-2026). Før strømmede hele monologen ind i tråden og forsvandt
      // bagefter. «Live» = sidste blok mens der streames.
      return <ThinkingLine text={block.thinking} seconds={block.seconds} startet={block.startet} live={streaming && isLast && block.seconds == null} />
    default:
      return null
  }
}
