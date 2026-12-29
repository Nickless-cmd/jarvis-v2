import { ptcResult, ptcSummary } from '../lib/observedPtc'
import { forwardRef, useCallback, useContext, useEffect, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useRaekkeFn, useSenesteFn } from '../lib/stabileHandlinger'
import { type NativeScrollEvent, type NativeSyntheticEvent, ActivityIndicator, Pressable, FlatList, useWindowDimensions, LayoutAnimation, StyleSheet, Text, View } from 'react-native'
import { ChevronUp, RotateCcw } from 'lucide-react-native'
import { useBundFoelger } from '../lib/voksGlid'
import { saetStickyPrompt } from '../lib/stickyPrompt'
import type { ContentBlock } from '../lib/sseProtocol'
import type { ChatMessage } from '../lib/types'
import type { PersistedBlock } from '../lib/persistedBlocks'
import { tokens } from '../theme/tokens'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'
import { nextUserRow } from '../lib/messageNav'
import { CompanionReply, ConversationContext, WaitingForJarvis } from '../companion/Conversation'
import { MessageBubble } from './MessageBubble'
import { InlineToolGroup } from './InlineToolGroup'
import { TurnHeader } from './TurnHeader'
import { diffFraResultat, toolDiff } from '../lib/toolDiff'
import type { ToolItem } from '../lib/toolGroup'
import { SKILL_VAERKTOEJER } from '../lib/skillLinje'
import { SkillFladeLinje, SkillLinje, type SkillFladeMatch } from './SkillLinje'
import { TankeResumeLinje } from './TankeResumeLinje'
import type { Visning } from '../lib/visning'
import { attachmentBlocks, gemteEtiketter, hasOrdering, parseBlocks, thinkingBlock, gemteResumeer } from '../lib/persistedBlocks'
import { withoutPauseAsk } from '../lib/pauseAsk'
import { threadBlocks } from '../lib/persistedBlocks'
import { ThinkingSummary } from './ThinkingSummary'
import { MessageAttachments } from './MessageAttachments'
import { ImageGenerationCard } from './ImageGenerationCard'
import { VideoGenerationCard } from './VideoGenerationCard'
import { ImageAnalysisCard } from './ImageAnalysisCard'
import { usePacedBlocks } from '../lib/usePacedBlocks'
import { getRenderAck } from '../lib/renderAckStore'
import { useChatPacedBlocks } from '../lib/useChatPacedBlocks'
import { ChatFlowActivity } from './ChatFlowActivity'
import { CompactMarkerRow, NyeBeskederRow } from './MessageListMarkers'
import { useReducedMotion } from '../lib/useReducedMotion'
import { usePacingWorkLine } from '../lib/usePacingWorkLine'
import { useAuthOptional } from '../state/AuthContext'
import { useBeskedReaktioner } from '../lib/useBeskedReaktioner'
import { type Row, skillFladeMatches, medNyeLinje, stickyIndex, erServerId, groupToolRounds, laasAktivRundeNederst, turTider, sammeTanker, sammeAck, sammeKald, medTurHoveder, buildStreamingRows } from './messageRows'
export { medNyeLinje, stickyIndex, laasAktivRundeNederst, gemtTurSekunder, buildStreamingRows } from './messageRows'

export interface MessageListHandle {
  jumpTop: () => void       // ældste besked
  jumpBottom: () => void    // nyeste besked
  jumpOlderUser: () => void // forrige bruger-besked (op i historik)
  jumpNewerUser: () => void // næste bruger-besked (ned mod nyeste)
  scrubTo: (fraction: number) => void // 0=nyeste, 1=ældste
  /** Spring til en besked ved dens id. Til søgning: man finder et træf i en
   *  liste og vil se det i sin sammenhæng, ikke bare læse uddraget. */
  jumpToMessage: (messageId: string) => void
}

interface MessageListProps {
  messages: ChatMessage[]
  blocks: ContentBlock[]
  sessionId?: string | null
  /** Kun sat, hvis første viste besked stadig har en ældre historik. */
  onLoadHistory?: () => Promise<void>
  /** Desk-kontrakten der skal tegnes: rolig Chat-flow eller fuld Code-række. */
  presentation?: 'chat' | 'code'
  /** Den aktive tur adskiller pacing-cursoren fra næste tur. */
  runId?: string | null
  /** Code-turhovedets levende output-tokenfelt. */
  outputTokens?: number
  /** Sand mens en tur kører, også før første indholdsblok er ankommet. */
  working?: boolean
  /**
   * Ekstra plads i bunden mens tastaturet er fremme.
   *
   * Komponisten svæver og stiger med tastaturet — uden dette blev tråden
   * stående, og de nyeste linjer forsvandt bag den. Nu følger indholdet med op.
   */
  bottomInset?: number
  /**
   * Headerens samlede højde — `insets.top + headerHeight` fra App.tsx.
   *
   * Lægges til `TOP_CLEARANCE`, så trådens øverste kant ligger UNDER den
   * svævende header i stedet for 2 dp inde i den. Bjørn 28/9-2026: den
   * øverste boble blev klippet fladt foroven, men kun når streamen stod
   * stille — i hvile lander tråden på sin faste plads.
   */
  topInset?: number
  /**
   * Runde-etiketter slået op på tool-id — «Rettede fejl i login».
   *
   * Kommer fra streamens `tool_round_label`. Udeladt = ingen overskrifter;
   * tråden ser ud som før.
   */
  rundeEtiketter?: Record<string, string>
  /**
   * Arbejdslinjens sætning i Jarvis' stemme — eller null.
   *
   * Bygget af `arbejdslinjeTekst(state.workingStep, state.workingAction)`.
   * Udeladt eller null = ingen linje; tråden ser ud som før.
   */
  arbejdslinje?: string | null
  /**
   * Turens starttid i ms — hele TURENS tid, ikke rundens.
   *
   * Føres videre til runde-linjen, hvor uret bor (Bjørn 11/10-2026). Den kom
   * før fra `Arbejdslinje`, der holdt sit eget ur — og derfor nulstillede
   * tiden hver gang linjen blev monteret igen.
   */
  turStart?: number | null
  /**
   * Har serveren bekræftet at arbejdsfasen er slut (`final_answer_start`)?
   *
   * Bærer runde-linjens shimmer gennem hullet mellem to runder: uden den
   * slukker den i samme sekund sidste værktøjskald er færdigt, mens Jarvis
   * stadig tænker på den næste. Udeladt = nej (shimmeren slukker som før).
   */
  finalAnswerStarted?: boolean
  /** Den levende turs `skill_surface` (streamReducerens `skillFlade`). */
  skillFlade?: { matches: SkillFladeMatch[] }
  /** Id på den første besked man ikke har set — tegnes med en skillelinje over. */
  nyeFra?: string | null
  /** Spol tilbage til en af dine beskeder (Claude Desktop §8). */
  onRewind?: (messageId: string) => void
  /** Samtalens visning (Claude Desktop §1): normal, thinking eller verbose. */
  visning?: Visning
  /** Live tænke-resuméer fra streamen (visningen «thinking»). */
  tankeResumeer?: Record<string, string>
  onResend?: (text: string) => void
  /** Id'er på fastgjorte beskeder. Styrer ikonet i besked-menuen. */
  pins?: string[]
  /** Slå fast/løs på en besked. Udeladt → punktet vises ikke. */
  onTogglePin?: (messageId: string) => void
  /** Gem et af hans svar i hukommelsen. Udeladt → punktet vises ikke. */
  onSaveMemory?: (message: ChatMessage) => void
  /**
   * Kaldes med afstanden fra bunden af traaden.
   *
   * Listen er INVERTERET, saa offset 0 = nyeste besked nederst. En voksende
   * offset betyder at man har rullet OP i historikken. Vi sender tallet videre
   * i stedet for bare «der skete scroll», fordi rul-til-bunden-knappen skal
   * kende positionen — ikke aktiviteten.
   */
  onScrollOffset?: (fromBottom: number) => void
}

const EMPTY_BLOCKS: ContentBlock[] = []
const rowKey = (row: Row) => row.key
const keepVisible = { minIndexForVisible: 1 }

export const MessageList = forwardRef<MessageListHandle, MessageListProps>(function MessageList(
  { messages, blocks, sessionId, onLoadHistory, presentation = 'code', runId, outputTokens, working = false, arbejdslinje, turStart, finalAnswerStarted = false, onResend, onScrollOffset, bottomInset = 0, topInset = 0, pins, onTogglePin, onSaveMemory, rundeEtiketter, skillFlade, nyeFra, visning = 'normal', tankeResumeer, onRewind },
  ref
) {
  const { config } = useAuthOptional()
  const reaktioner = useBeskedReaktioner(config, sessionId, working)
  const tokens = useTheme()
  const companion = useContext(ConversationContext)
  const companionCode = companion?.code === true
  const { width } = useWindowDimensions()
  const gutter = companion ? Math.max(17, Math.min(26, width * 0.055)) : undefined
  const styles = useStyles(makestyles)
  const reduced = useReducedMotion()
  // Under et fold styrer fold-koden selv skærmens position; så er MVCP slået fra, ellers kompenseres der to gange.
  const [mvcpPause, setMvcpPause] = useState(false)
  const bundFoelger = useBundFoelger(
    useCallback((offset: number, animeret: boolean) => { flatRef.current?.scrollToOffset({ offset, animated: animeret }) }, []),
    reduced,
  )
  const nulstilFoelger = bundFoelger.nulstil
  useEffect(() => { nulstilFoelger() }, [sessionId, nulstilFoelger])
  // Turens SLUT: den levende række afløses af den gemte, og overskriften foldes sammen (målt 22/12-2026:
  // ±180 px frem og tilbage i to billeder, fordi MVCP kompenserede mod en foldning den ikke kender).
  // Samme behandling som et fold: MVCP står stille, og overgangen animeres i stedet for at springe.
  const forrigeWorking = useRef(working)
  useLayoutEffect(() => {
    const sluttede = forrigeWorking.current && !working
    forrigeWorking.current = working
    if (!sluttede) return
    if (!reduced) LayoutAnimation.configureNext(LayoutAnimation.create(260, 'easeInEaseOut', 'opacity'))
    setMvcpPause(true)
    const t = setTimeout(() => setMvcpPause(false), 900)
    return () => clearTimeout(t)
  }, [working, reduced])
  const activeBlocks = blocks.length ? blocks : EMPTY_BLOCKS
  const codePacedBlocks = usePacedBlocks(presentation === 'code' ? activeBlocks : EMPTY_BLOCKS, presentation === 'code' && working)
  const chatPacedBlocks = useChatPacedBlocks(presentation === 'chat' ? activeBlocks : EMPTY_BLOCKS, {
    live: presentation === 'chat' && working,
    finalAnswerStarted,
    paceAllText: presentation === 'chat' && working,
    runId,
  })
  const pacedBlocks = presentation === 'chat' ? chatPacedBlocks : codePacedBlocks
  // Pacing afkorter udelukkende tekstblokke. Der er intet at sammenligne
  // i chat eller når pacing allerede har afleveret den oprindelige liste.
  const skjulAktivRunde = usePacingWorkLine(
    presentation === 'code' && working && !finalAnswerStarted && pacedBlocks !== blocks &&
      blocks.some((block, i) => {
        const shown = pacedBlocks[i]
        return block?.type === 'text' && shown?.type === 'text' && block.text !== shown.text
      }),
    runId,
  )
  const flatRef = useRef<FlatList<Row>>(null)
  const [turnOverrides, setTurnOverrides] = useState<Record<string, boolean>>({})
  const [chatDetailsOpen, setChatDetailsOpen] = useState(false)
  const [streamPhaseOpen, setStreamPhaseOpen] = useState(working && !finalAnswerStarted)
  const wasWorking = useRef(working)
  useEffect(() => {
    if (working && !wasWorking.current) {
      setStreamPhaseOpen(true)
      setChatDetailsOpen(false)
      setTurnOverrides((current) => {
        if (!('stream' in current)) return current
        const next = { ...current }
        delete next.stream
        return next
      })
    }
    wasWorking.current = working
  }, [working])
  useEffect(() => {
    if (!finalAnswerStarted || !streamPhaseOpen) return
    if (!reduced) LayoutAnimation.configureNext(LayoutAnimation.create(260, 'easeInEaseOut', 'opacity'))
    setStreamPhaseOpen(false)
  }, [finalAnswerStarted, reduced, streamPhaseOpen])
  // Turens SAMLEDE tid, frosset når turen slutter, så hovedet kan stå som «Arbejdet · 13s ›» som i desk. Gælder den
  // senest afsluttede tur i denne samtale; ældre ture har kun de tider der ligger i de gemte blokke.
  const turSekFrosset = useRef<number | null>(null)
  const liveHovedSkjult = useRef(false)
  const turStartRef = useRef<number | null>(turStart ?? null)
  if (turStart != null) turStartRef.current = turStart
  const arbejdedeForrige = useRef(working)
  useEffect(() => {
    if (arbejdedeForrige.current && !working && turStartRef.current != null) {
      turSekFrosset.current = Math.max(0, Math.round((Date.now() - turStartRef.current) / 1000))
    }
    if (working && !arbejdedeForrige.current) turSekFrosset.current = null
    arbejdedeForrige.current = working
  }, [working])
  useEffect(() => { turSekFrosset.current = null }, [sessionId])
  // Første render af en ny tur er allerede åben — ingen lukket mellemframe.
  const newStreamStarting = working && !wasWorking.current && !finalAnswerStarted
  const automaticStreamOpen = streamPhaseOpen || newStreamStarting
  const visibleRef = useRef(0)   // ordered-index øverst i viewport (inverted)
  const contentLenRef = useRef(0)
  //: Folden der er undervejs: hvor skaermen stod, hvor hoejt indholdet var, og
  //: hvilken vej folden skal aendre det. Sat af `toggleFor`, laest af
  //: `onContentSizeChange`. `null` = ingen fold undervejs.
  //: MAALT 6/10-2026 (Bjoern): den foerste udgave tog den FOERSTE
  //: stoerrelsesaendring efter et tryk, uanset fortegn. Kom der en maaling i
  //: den forkerte retning foerst, blev den brugt — og den aegte aendring stod
  //: ukompenseret tilbage. Skaermen foer derfor til BUNDS ved fold-ud og
  //: naesten til TOPS ved fold-ind. Nu sigtes der paa et FAST maal:
  //: udgangs-offsettet plus hele aendringen siden trykket. Saa kan en
  //: mellemliggende maaling ikke flytte skaermen, hvor mange der end kommer.
  const foldVenter = useRef<
    { offset: number; hoejde: number; retning: 1 | -1; udloeb: number } | null
  >(null)
  //: Scroll-offsettet i content-rummet. Inverteret liste: 0 = bunden.
  //: Bruges til at holde skaermen bomstille naar et tur-hoved foldes.
  const scrollTopRef = useRef(0)
  // Stabil callback — RN kaster hvis onViewableItemsChanged ændrer identitet on-the-fly.
  // Hele det synlige spænd — sticky prompt skal vide om DIN besked er i syne.
  const [synlige, setSynlige] = useState<[number, number] | null>(null)
  const onViewable = useRef(({ viewableItems }: { viewableItems: Array<{ index: number | null }> }) => {
    const first = viewableItems[0]
    if (first && first.index != null) visibleRef.current = first.index
    const idx = viewableItems.map((v) => v.index).filter((i): i is number => i != null)
    const next: [number, number] | null = idx.length ? [Math.min(...idx), Math.max(...idx)] : null
    setSynlige(prev => prev?.[0] === next?.[0] && prev?.[1] === next?.[1] ? prev : next)
  }).current
  /**
   * Har en gemt assistent-tur strukturerede blokke MED rækkefølge, bruges de
   * frem for den flade `content`. Ellers ville skærmen stadig vise den gamle
   * klump — værktøjer først, alle synteser smeltet sammen — selv om serveren
   * nu gemmer den rigtige orden.
   *
   * De løse `tool`-beskeder i samme tur er de SAMME resultater; de springes
   * over, så de ikke tælles to gange.
   */
  // Memoiseret på beskederne (19/9-2026): løkken parsede ALLE beskeders
  // blokke forfra ved hver stream-delta, selv om de gemte beskeder ikke
  // ændrer sig mens et svar streames.
  const persisted = useMemo(() => {
    // Vi går baglæns for at kunne udelade løse tool-resultater. Byg i
    // omvendt orden og vend én gang, så hver række kun flyttes én gang.
    const persisted: Row[] = []
    let skipToolRows = false
    let legacyTurnId: string | undefined
    for (let i = messages.length - 1; i >= 0; i--) {
      const m = messages[i]!
      if (m.role === 'assistant') {
        legacyTurnId = String(m.id)
        const blocks = withoutPauseAsk(parseBlocks(m))
        const think = thinkingBlock(blocks)
        // UDGIVNE FILER. De bæres nu PÅ beskedens sidste afsnit frem for i
        // deres egen række (GPT-formen, 27/9-2026). I en egen række faldt de
        // neden for boblens kopiér/oplæs-ikoner og så ud som om de kom efter
        // svaret — se `MessageBubble.vedhaeftninger`.
        //
        // Den oprindelige kommentar her forklarede hvorfor de blev lagt FØR
        // grenene: både ordre-grenen og tænke-grenen `continue`r, så en
        // håndtering placeret efter dem blev aldrig nået. Det gælder stadig —
        // filerne lægges derfor af her og bæres med ind i hver gren.
        const afiler = attachmentBlocks(blocks)
        if (hasOrdering(blocks)) {
          const expanded: Row[] = []
          // Fil- og billedblokke bliver i rækkefølgen (9/12-2026, Bjørn):
          // serveren monterer en flade på dens markørplads, og mobilen må ikke
          // flytte den til turens sidste afsnit bagefter. `threadBlocks`
          // filtrerer dem ud; her bygges tråden derfor af alle blokke undtagen
          // værktøjsstøj, så en fil kan få sin egen række på sin egen plads.
          const thread = (blocks ?? []).filter((b) => b.type !== 'progress')
          const results = new Map<string | undefined, PersistedBlock>()
          for (const part of thread) {
            if (part.type === 'tool_result' && !results.has(part.tool_use_id)) results.set(part.tool_use_id, part)
          }
          const hasSummary = thread.some(b => b.type === 'tool_use_summary')
          const lastTextIdx = thread.reduce(
            (acc, b, i) => (b.type === 'text' && (b.text ?? '').trim() ? i : acc),
            -1
          )
          const lastWorkIdx = thread.reduce((acc, b, i) =>
            b.type === 'tool_use' || b.type === 'skill_surface' ? i : acc, -1)
          thread.forEach((b, bi) => {
            if (b.type === 'text' && (b.text ?? '').trim()) {
              expanded.push({
                kind: 'msg',
                key: `${m.id}-b${bi}`,
                turnId: String(m.id), work: bi !== lastTextIdx || bi < lastWorkIdx,
                message: { ...m, id: `${m.id}-b${bi}`, content: (b.text ?? '').trim() },
                // Kun turens sidste afsnit bærer kopiér/oplæs — ellers gentages
                // rækken efter hvert afsnit og tråden bliver støjende. Samme
                // sted hører kilderne hjemme: én gang pr. tur, i bunden.
                hideActions: bi !== lastTextIdx,
                kildeBlokke: bi === lastTextIdx ? blocks : null,
                // Filerne har nu deres EGEN række på deres plads, så de må
                // ikke også hænges på det sidste afsnit.
                vedhaeftninger: undefined
              })
            } else if (b.type === 'file' || b.type === 'image') {
              // Fladen står dér hvor den blev komponeret — ikke på turens
              // sidste afsnit. Se `_monter_paa_plads` server-side.
              if (((b.attachment_id ?? '') as string).trim() || ((b.url ?? '') as string).trim()) {
                expanded.push({
                  kind: 'attachments',
                  key: `${m.id}-f${bi}`,
                  items: [b],
                  side: 'left',
                })
              }
            } else if (b.type === 'tool_use' && SKILL_VAERKTOEJER.has(String(b.name ?? ''))) {
              // Resultatet ligger i den tilhørende `tool_result`-blok, ikke i kaldet.
              const res = results.get(b.id)
              expanded.push({
                kind: 'skill', key: `${m.id}-sk${bi}`,
                turnId: String(m.id), work: true,
                kald: {
                  name: String(b.name), input: b.input,
                  result: typeof res?.content === 'string' ? res.content : undefined,
                  status: res?.status === 'error' ? 'error' : 'done',
                },
              })
            } else if (b.type === 'skill_surface' && Array.isArray((b as { matches?: unknown }).matches)) {
              const matches = skillFladeMatches((b as { matches?: unknown }).matches)
              if (matches.length) expanded.push({ kind: 'skill-flade', key: `${m.id}-sf${bi}`, matches,
                turnId: String(m.id), work: true })
            } else if (b.type === 'tool_use') {
              const ptcChildren = ptcResult(b, thread)
              expanded.push({
                kind: 'live-tool', ptcChildren,
                compactCommand: !!ptcChildren || (!hasSummary && b.name === 'bash' && b.status === 'done'),
                key: `${m.id}-t${bi}`,
                turnId: String(m.id), work: true,
                effectClass: b.effectClass,
                // `id` og `diff` skal MED, ellers doer baade linjetallene og
                // runde-etiketten i det oejeblik turen er faerdig: uden id'et
                // kan etiketten ikke slaas op, og uden diff'en er der intet at
                // summere. Blokkene HAR begge dele — `types.ts` siger det selv:
                // «Har beskeden blokke, er de sandheden.»
                id: b.id,
                name: String(b.name ?? ''),
                body: JSON.stringify(b.input ?? {}),
                // Samme som live-rækken: svaret skal med, ellers er folden
                // tom for indhold når tråden genindlæses fra disken.
                result: typeof b.result === 'string' ? b.result : undefined,
                diff: diffFraResultat(b.result) ?? toolDiff(String(b.name ?? ''), b.input),
                running: false
              })
            } else if (b.type === 'thinking' && (b.text ?? '').trim()) {
              // PAA SIN PLADS, ikke hejst op over turen. En tanke hoerer til dér
              // hvor den blev taenkt — mellem de to vaerktoejer den forbinder.
              expanded.push({
                kind: 'thinking', key: `${m.id}-tk${bi}`,
                turnId: String(m.id), work: true,
                seconds: b.seconds, text: b.text, messageId: m.id
              })
            }
          })
          // En tur UDEN tekstblokke (fx ren værktøjskørsel der ender med et
          // billede) har ingen besked at hænge filen på. Filen har nu sin egen
          // række, så denne fallback må kun gælde når INGEN række blev bygget —
          // ellers stod samme flade to gange.
          if (afiler.length && !expanded.some((r) => r.kind === 'msg' || r.kind === 'attachments')) {
            expanded.push({ kind: 'attachments', key: `${m.id}-pub`, items: afiler, side: 'left' })
          }
          for (let j = expanded.length - 1; j >= 0; j--) persisted.push(expanded[j]!)
          skipToolRows = true
          continue
        }
        skipToolRows = false
        // En tur uden værktøjer har ingen «rækkefølge» at udfolde, men han kan
        // sagtens have tænkt. Uden dette forsvandt linjen på netop de turer hvor
        // tænkningen ofte er mest interessant: de rene svar.
        if (think) {
          persisted.push({ kind: 'msg', key: m.id, message: m, kildeBlokke: blocks,
            turnId: String(m.id), vedhaeftninger: afiler.length ? afiler : undefined })
          // Tankerne samles ligeledes bagfra.
          const tanker = (blocks ?? []).filter(
            (b) => b.type === 'thinking' && (b.text ?? '').trim())
          for (let ti = tanker.length - 1; ti >= 0; ti--) {
            persisted.push({
              kind: 'thinking', key: `${m.id}-tk${ti}`,
              turnId: String(m.id), work: true,
              seconds: tanker[ti]!.seconds, text: tanker[ti]!.text,
              messageId: m.id
            })
          }
          continue
        }
        // Hverken rækkefølge eller tænkning: et rent svar — med eller uden
        // fil. Filerne bæres på rækken, så de ikke skal have deres egen.
        persisted.push({ kind: 'msg', key: m.id, message: m,
          turnId: String(m.id), vedhaeftninger: afiler.length ? afiler : undefined })
        continue
      }
      if (m.role === 'user') {
        skipToolRows = false
        legacyTurnId = undefined
        const ublocks = attachmentBlocks(parseBlocks(m))
        if (ublocks.length) {
          persisted.push({ kind: 'msg', key: m.id, message: m })
          // Billederne ligger OVER boblen, som i referencen — ikke inde i den.
          persisted.push({ kind: 'attachments', key: `${m.id}-att`, items: ublocks, side: 'right' })
          continue
        }
      }
      if (m.role === 'tool') {
        if (skipToolRows) continue
        persisted.push({ kind: 'tool', key: m.id, content: m.content,
          turnId: legacyTurnId, work: !!legacyTurnId })
        continue
      }
      if (m.role === 'compact_marker') {
        // Intern bogholderi, ikke en samtale-besked. Uden denne gren faldt rollen
        // i default nedenfor og blev tegnet som en almindelig boble — med hele den
        // serialiserede transcript som indhold (målt 111k tegn: `[Bjørn] …`,
        // `[tool:tool] …`, «Use read_tool_result with result_id=…»).
        skipToolRows = false
        persisted.push({ kind: 'compact-marker', key: m.id, content: m.content })
        continue
      }
      // Assistent-ture har deres egen gren ovenfor og `continue`r altid, så
      // `turnId` sættes ikke her: de roller der når hertil (bruger, system,
      // godkendelse) har aldrig haft et turn-id.
      persisted.push({ kind: 'msg', key: m.id, message: m })
    }
    return persisted.reverse()
  }, [messages])
  // Stabile funktioner pr. række: MessageBubble er memo, og en ny inline-
  // funktion ved hver render ville få ALLE synlige bobler til at rendere om
  // ved hver stream-delta (samme fund som desk, 19/9-2026).
  const genSend = useSenesteFn((...a: Parameters<NonNullable<typeof onResend>>) => onResend?.(...a))
  const toggleFor = useRaekkeFn((id) => {
    const override = id === 'stream' && newStreamStarting ? undefined : turnOverrides[id]
    const aaben = override ?? (id === 'stream' ? automaticStreamOpen : visning === 'verbose')
    // Skaermen maa IKKE rykke sig naar et tur-hoved foldes (Bjoern 6/10-2026).
    //
    // Listen er inverteret, saa indsatte arbejdsraekker ligger paa HOEJERE
    // content-y end headeren. Uden kompensation skubber de headeren OP i
    // viewporten. Vi noterer turen her og lader `onContentSizeChange` skyde
    // offsettet praecis lige saa meget som indholdet voksede — saa staar
    // headeren stille og arbejdet folder NED under den.
    //
    // Samme vej begge retninger: ved fold-ind bliver aendringen negativ, og
    // kompensationen loefter skaermen tilsvarende op. Derfor noteres
    // udgangspunktet ogsaa naar turen LUKKES — den gamle udgave ryddede det og
    // lod fold-ind skubbe headeren den anden vej.
    //
    // `aaben` er tilstanden FOER trykket: er turen aaben, er dette en fold
    // SAMMEN, og indholdet skal blive kortere (retning -1).
    foldVenter.current = {
      offset: scrollTopRef.current,
      hoejde: contentLenRef.current,
      retning: aaben ? -1 : 1,
      udloeb: Date.now() + 600,
    }
    if (!reduced) LayoutAnimation.configureNext(LayoutAnimation.create(260, 'easeInEaseOut', 'opacity'))
    setMvcpPause(true)
    setTimeout(() => setMvcpPause(false), 700)
    setTurnOverrides((current) => ({ ...current, [id]: !aaben }))
  })
  const rewindFor = useRaekkeFn((id) => onRewind?.(id))
  const pinFor = useRaekkeFn((id) => onTogglePin?.(id))
  // Rækkens EGEN besked — et afsnit af en tur har id'et `<id>-b<n>` og findes
  // ikke i `messages`. Kortet opdateres når historikken ændres.
  const beskedForRaekke = useRef(new Map<string, ChatMessage>())
  const gemFor = useRaekkeFn((id) => {
    const m = beskedForRaekke.current.get(id)
    if (m) onSaveMemory?.(m)
  })
  // Historikken ændrer sig ikke ved et nyt tekst-delta. Dens grupper og
  // turn-headere var ellers bygget om for hver lille bid af livestrømmen.
  const gemteGrupper = useMemo(() => groupToolRounds(persisted), [persisted])
  const cardOnly = companion?.weatherCardOnly
  const tider = useMemo(() => presentation === 'code' ? turTider(messages) : null, [messages, presentation])
  const gemteHoveder = useMemo(() => {
    const rows = cardOnly ? gemteGrupper.filter((r) =>
      !(r.turnId === cardOnly && r.kind === 'tool-group' && !r.tanker?.length
        && r.items.length === 1 && r.items[0]?.tool === 'get_weather')) : gemteGrupper
    return medTurHoveder(rows, (id) => turnOverrides[id] ?? visning === 'verbose', companionCode)
      .map((row): Row => {
        if (row.kind !== 'turn-header' || !row.turnId || row.sekunder != null) return row
        if (!tider) return { ...row, label: row.label.startsWith('Tænkte') ? 'Tænkte' : 'Arbejdet' }
        const sekunder = tider.get(row.turnId.replace(/-b\d+$/, ''))
        return sekunder ? { ...row, sekunder, label: 'Arbejdet' } : row
      })
  }, [gemteGrupper, turnOverrides, visning, cardOnly, companionCode, tider])
  const gamleLive = useRef(new Map<string, Row>())
  const ackTurn = getRenderAck()?.turnId
  const { liveHoveder, skjulLiveHoved } = useMemo(() => {
    // Den levende turs skill-flade står øverst i turen, før strømmen — som desk.
    const chatHasBoundary = presentation === 'chat' && pacedBlocks.some((block) =>
      block?.type === 'thinking' || block?.type === 'tool_use')
    const levende = buildStreamingRows(
      pacedBlocks,
      presentation === 'chat' ? working && chatHasBoundary : working,
      finalAnswerStarted,
    )
    const flade = skillFlade?.matches?.length && levende.length
      ? [{ kind: 'skill-flade' as const, key: 'stream-skill-flade', matches: skillFlade.matches,
          turnId: 'stream', work: true }]
      : []
    // Tekst-delta skelner ikke syntese fra slutsvar. Fold først ved bekræftet stop.
    const erAaben = (id: string) => (id === 'stream' && newStreamStarting ? undefined : turnOverrides[id])
      ?? (id === 'stream' ? automaticStreamOpen : visning === 'verbose')
    const grupperetLive = groupToolRounds([...flade, ...levende])
    const chatHarArbejde = grupperetLive.some((row) => row.work)
    let nyeLive = medTurHoveder(grupperetLive, erAaben)
      .map((row) => row.kind === 'turn-header'
        ? { ...row, live: working && !finalAnswerStarted,
            label: presentation === 'chat'
              ? (working && !finalAnswerStarted
                  ? (chatHarArbejde ? 'Arbejder' : 'Tænker')
                  : (chatHarArbejde ? 'Arbejdet' : 'Tænkte'))
              : (working && !finalAnswerStarted ? 'Arbejder' : row.label) }
        : row)
    // Chat viser én syntese/rundelinje; Code-detaljer ligger bag pilen.
    if (presentation === 'chat' && working && !finalAnswerStarted && erAaben('stream') && !chatDetailsOpen) {
      const synthesis = [...grupperetLive].reverse().find((row) =>
        row.kind === 'msg' && row.work && row.message.content.trim())
      const currentGroup = [...grupperetLive].reverse().find(row => row.kind === 'tool-group')
      const hasDetails = grupperetLive.some((row) => row.work)
      const headerIndex = nyeLive.findIndex((row) => row.kind === 'turn-header' && row.turnId === 'stream')
      nyeLive = nyeLive.filter((row) => row.turnId !== 'stream' || !row.work || row.kind === 'turn-header')
      const insertAt = headerIndex < 0 ? nyeLive.length : headerIndex + 1
      if (synthesis || arbejdslinje || hasDetails) {
        nyeLive.splice(insertAt, 0, {
          kind: 'chat-activity', key: 'chat-flow-activity', turnId: 'stream', work: true,
          synthesis: synthesis?.kind === 'msg' ? synthesis.message.content.trim() : undefined,
          round: arbejdslinje || Object.values(rundeEtiketter ?? {}).at(-1) || 'Arbejder…',
          ptc: currentGroup?.kind === 'tool-group' ? ptcSummary(currentGroup.items) : undefined,
          expandable: hasDetails,
        })
      }
    }
    // Kun turens SIDSTE arbejdsrunde kan stadig være i gang — og kun den bærer
    // shimmeren videre gennem hullet til næste runde (se `InlineToolGroup`).
    //
    // Flaget sættes HER, ikke i `buildStreamingRows`: den funktion bygger
    // `live-tool`-rækker, og `tool-group` opstår først i `groupToolRounds`
    // ovenfor. Sat der ramte det en rækketype der ikke findes i arrayet, så
    // `sidste` var altid `undefined` og shimmeren kørte ALDRIG (målt 4/10-2026).
    {
      const sidsteRunde = nyeLive.reduce((idx, r, j) => (r.kind === 'tool-group' ? j : idx), -1)
      if (sidsteRunde >= 0) {
        const r = nyeLive[sidsteRunde]
        if (r?.kind === 'tool-group') r.sidsteRunde = true
        // Samme faste slot som Desk: mellemsynteser indsættes oven OVER den
        // aktive runde; runden selv bliver nederst i den åbne arbejdsfase.
        if (presentation === 'code' && working && sidsteRunde !== nyeLive.length - 1) {
          laasAktivRundeNederst(nyeLive, sidsteRunde)
        }
      }
    }
    // En ny delta ændrer som regel kun den sidste række. Genbrug de øvrige
    // referencer, så memoiserede rækker beholder deres tekst, ikoner og state.
    const naesteLive = new Map<string, Row>()
    const liveHoveder = nyeLive.map((row) => {
      const gammel = gamleLive.current.get(row.key)
      let stabil = row
      if (gammel?.kind === row.kind && gammel.work === row.work) {
        if (row.kind === 'msg' && gammel.kind === 'msg'
          && gammel.message.content === row.message.content
          && gammel.hideActions === row.hideActions
          && sammeAck(gammel.ack, row.ack)
          && gammel.ackBlockIndex === row.ackBlockIndex
          && gammel.kildeBlokke === row.kildeBlokke) stabil = gammel
        if (row.kind === 'tool-group' && gammel.kind === 'tool-group'
          && gammel.sidsteRunde === row.sidsteRunde
          && sammeTanker(gammel.tanker, row.tanker)
          && gammel.items.length === row.items.length
          && gammel.items.every((item, index) => sammeKald(item, row.items[index]!))) stabil = gammel
        if (row.kind === 'thinking' && gammel.kind === 'thinking'
          && gammel.text === row.text && gammel.seconds === row.seconds
          && gammel.live === row.live) stabil = gammel
        if (row.kind === 'turn-header' && gammel.kind === 'turn-header'
          && gammel.label === row.label && gammel.open === row.open && gammel.steps === row.steps && gammel.ptc === row.ptc
          && gammel.live === row.live) stabil = gammel
      }
      naesteLive.set(row.key, stabil)
      return stabil
    })
    gamleLive.current = naesteLive
    let medHoveder = liveHoveder
    // En tur starter før første SSE-indholdsblok. Behold samme header-nøgle,
    // så rækken ikke hopper når den første tanke eller det første værktøj lander.
    // Et direkte slutsvar kan stadig streame, selv om der ikke er arbejde at folde ud.
    if (working && !finalAnswerStarted && !medHoveder.some((r) => r.kind === 'turn-header' && r.turnId === 'stream')) {
      const firstLive = medHoveder.findIndex((r) => r.turnId === 'stream')
      medHoveder.splice(firstLive < 0 ? medHoveder.length : firstLive, 0, {
        kind: 'turn-header', key: 'turn-stream', turnId: 'stream',
        label: presentation === 'chat' ? 'Tænker' : 'Arbejder', live: working, open: erAaben('stream'),
      })
    }
    // Code mode som desk (22/12-2026): under arbejdet er hoved og AKTIV RUNDELINJE ÉN linje — rundelinjen bærer titel, ur
    // og shimmer, så det separate «Arbejder ⌄ N tokens»-hoved bag den er en dublet og skjules, så snart en runde findes.
    // (Målt på telefonen: to stablede rækker under streaming, og hovedet forsvandt ved turens slut.) Før første runde
    // står hovedet alene som «Arbejder».
    const skjulLiveHoved = working && !finalAnswerStarted && turnOverrides.stream === undefined
      && medHoveder.some((r) => r.turnId === 'stream' && (presentation === 'code' ? r.kind === 'tool-group' : r.kind === 'chat-activity'))
    if (skjulLiveHoved) {
      medHoveder = medHoveder.filter(r => !(r.kind === 'turn-header' && r.turnId === 'stream'))
    }
    return { liveHoveder: medHoveder, skjulLiveHoved }
  }, [pacedBlocks, presentation, working, finalAnswerStarted, skillFlade, newStreamStarting,
    turnOverrides, automaticStreamOpen, visning, chatDetailsOpen, arbejdslinje, rundeEtiketter, ackTurn])

  useLayoutEffect(() => {
    if (skjulLiveHoved && !liveHovedSkjult.current && !reduced) {
      LayoutAnimation.configureNext(LayoutAnimation.create(220, 'easeInEaseOut', 'opacity'))
    }
    liveHovedSkjult.current = skjulLiveHoved
  }, [skjulLiveHoved, reduced])

  const frozen = turSekFrosset.current
  const ordered = useMemo(() => {
    const medHoveder = [...gemteHoveder, ...liveHoveder]
    // Efter turen: SIDSTE hoved bærer turens samlede tid — «Arbejdet · 13s ›», ikke rundens egne «0s».
    if (!working && frozen && frozen > 0) {
      let sidste = -1
      medHoveder.forEach((r, i) => { if (r.kind === 'turn-header') sidste = i })
      const h = sidste >= 0 ? medHoveder[sidste] : undefined
      if (h && h.kind === 'turn-header') {
        medHoveder[sidste] = presentation === 'code'
          ? { ...h, sekunder: frozen, label: 'Arbejdet' }
          : { ...h, label: h.label.startsWith('Tænkte') ? 'Tænkte' : 'Arbejdet' }
      }
    }
    // Skillelinjen over den FØRSTE række der hører til den første nye besked.
    // En besked kan blive til flere rækker (afsnit, runder, tanker), og en
    // runde-række bærer nøglen `group-<første kalds nøgle>`.
    const rows: Row[] = medNyeLinje(medHoveder, nyeFra)
    // Arbejdslinjen er smeltet ind i turens SIDSTE runde-række (Bjørn
    // 11/10-2026): to linjer om samme arbejde blev én. Den skubbes derfor ikke
    // længere som sin egen række — `arbejdslinje`, `turStart` og token-tallet
    // føres ind i gruppen i stedet (se `tool-group`-grenen nedenfor).

    // Inverteret liste: nyeste række sidder altid i bunden og er synlig fra start.
    return rows.reverse()
  }, [gemteHoveder, liveHoveder, working, frozen, presentation, nyeFra])

  // Kortet bruges kun af gemte beskeder, aldrig af levende tekst.
  const gemteBeskeder = useMemo(() => {
    const index = new Map<string, ChatMessage>()
    for (const row of persisted) if (row.kind === 'msg') index.set(String(row.message.id), row.message)
    return index
  }, [persisted])
  beskedForRaekke.current = gemteBeskeder
  // Rundernes sætninger: de GEMTE (tool_use_summary i beskederne) plus de LIVE
  // (streamens tool_round_label). Live vinder, hvis de er uenige — den er den
  // nyeste. Før fandtes kun den live, og sætningen forsvandt når turen var gemt.
  const gemteLabels = useMemo(() => gemteEtiketter(messages), [messages])
  const etiketter = useMemo(
    () => rundeEtiketter ? { ...gemteLabels, ...rundeEtiketter } : gemteLabels,
    [gemteLabels, rundeEtiketter],
  )
  const resumeer = useMemo(
    () => (visning === 'thinking' ? { ...gemteResumeer(messages), ...(tankeResumeer ?? {}) } : {}),
    [messages, tankeResumeer, visning],
  )
  // I inverted liste: HØJERE index = ÆLDRE besked, LAVERE index = NYERE.
  const userFlags = useMemo(() => ordered.map((r) => r.kind === 'msg' && r.message.role === 'user'), [ordered])

  useImperativeHandle(ref, () => ({
    jumpTop: () => flatRef.current?.scrollToEnd({ animated: true }),
    // Glid fra den kendte position (som desks pin-start) — ikke den native rulning, der tog ~400 px på tre billeder.
    jumpBottom: () => bundFoelger.glidFra(scrollTopRef.current),
    jumpOlderUser: () => {
      const i = nextUserRow(userFlags, visibleRef.current, 1)
      if (i != null) flatRef.current?.scrollToIndex({ index: i, animated: true, viewPosition: 0 })
    },
    jumpNewerUser: () => {
      const i = nextUserRow(userFlags, visibleRef.current, -1)
      if (i != null) flatRef.current?.scrollToIndex({ index: i, animated: true, viewPosition: 0 })
    },
    scrubTo: (f: number) => flatRef.current?.scrollToOffset({ offset: f * contentLenRef.current, animated: false }),
    jumpToMessage: (messageId: string) => {
      const i = ordered.findIndex((r) =>
        (r.kind === 'msg' && String(r.turnId ?? r.message.id) === String(messageId)) ||
        (r.kind === 'turn-header' && r.turnId === String(messageId)))
      if (i < 0) return
      // viewPosition 0.3: træffet lander lidt under toppen, så man kan se
      // linjerne FØR det — en besked uden sin optakt er svær at genkende.
      flatRef.current?.scrollToIndex({ index: i, animated: true, viewPosition: 0.3 })
    },
  }), [userFlags, ordered])

  // Sticky prompt (Claude Desktop §10): er INGEN af dine beskeder i syne, står
  // den nærmeste ovenover fast i toppen — det er den svaret handler om. Et tryk
  // ruller tilbage til den. (Inverteret liste: højere index = ældre.)
  const si = stickyIndex(userFlags, synlige)
  const sr = si != null ? ordered[si] : undefined
  const stickyTekst = useMemo(() => sr?.kind === 'msg'
    ? String(sr.message.content ?? '').replace(/\s+/g, ' ').trim() : '', [sr])

  // Ikonet i topbjælken (lib/stickyPrompt) — ikke længere en strimmel her.
  const stickyI = stickyTekst ? si : null
  useEffect(() => {
    saetStickyPrompt(stickyI != null ? {
      tekst: stickyTekst,
      hop: () => flatRef.current?.scrollToIndex({ index: stickyI, animated: true, viewPosition: 0 }),
    } : null)
  }, [stickyI, stickyTekst])
  useEffect(() => () => saetStickyPrompt(null), [])

  const isCompanion = Boolean(companion)
  const partial = Boolean(onLoadHistory)
  const loadHistory = useSenesteFn(async () => { await onLoadHistory?.() })
  const footer = useMemo(() => {
    // Listen er vendt om. Knappen står over den ældste viste besked og
    // erstattes af det rigtige starttidspunkt, når hele historikken er hentet.
    if (partial) return <HistoryButton key={presentation + ':' + sessionId} load={loadHistory} />
    const start = messages.find(m => m.role === 'user' || m.role === 'assistant')?.created_at
    const time = start ? conversationTime(start) : ''
    if (!time) return null
    return <Text testID="conversation-time" style={{ textAlign:'center', fontSize:12,
      color:isCompanion ? '#a5b2b1' : tokens.color.fg3, marginTop:10, marginBottom:isCompanion ? 3 : 14 }}>
      {companionCode ? 'Jarvis · Code · ' + time : time}
    </Text>
  }, [messages, isCompanion, companionCode, tokens.color.fg3, partial, loadHistory, presentation, sessionId])

  // FlatList er en PureComponent. Et tryk i komponisten eller en ændring i
  // synlige indeks skal ikke sende alle monterede celler gennem renderItem.
  const contentStyle = useMemo(() => [styles.content, {
    paddingTop: BOTTOM_CLEARANCE + bottomInset,
    paddingBottom: (isCompanion ? 0 : TOP_CLEARANCE) + topInset,
  }], [styles.content, bottomInset, isCompanion, topInset])
  const onScroll = useSenesteFn((e: NativeSyntheticEvent<NativeScrollEvent>) => {
    const y = e.nativeEvent.contentOffset.y
    scrollTopRef.current = y
    bundFoelger.offsetMaalt(y)
    onScrollOffset?.(y)
  })
  const onIndexFailed = useCallback((info: { averageItemLength: number; index: number }) => {
    flatRef.current?.scrollToOffset({ offset: info.averageItemLength * info.index, animated: true })
  }, [])
  const onSize = useSenesteFn((_w: number, h: number) => {
    contentLenRef.current = h
    // Glidende bund: kun når intet fold venter (folden styrer selv sin position) og læseren står i bunden.
    if (!foldVenter.current) bundFoelger.maaltHoejde(h, !mvcpPause)
    const venter = foldVenter.current
    if (!venter) return
    if (Date.now() > venter.udloeb) { foldVenter.current = null; return }
    // Foerste maaling nogensinde har intet at maale aendringen imod.
    if (!venter.hoejde) return
    const delta = h - venter.hoejde
    if (!delta) return
    // Maalinger i den FORKERTE retning er ikke folden. Den foerste udgave
    // brugte dem alligevel, og skaermen foer til bunds ved fold-ud og
    // naesten til tops ved fold-ind (maalt 6/10-2026). Nu ignoreres de, og
    // vinduet staar aabent til den aegte aendring kommer.
    if ((delta > 0 ? 1 : -1) !== venter.retning) return
    // `animated: false` — med animation glider skaermen, og kravet er at
    // den staar bomstille mens indholdet folder ud under hovedet.
    flatRef.current?.scrollToOffset({ offset: venter.offset + delta, animated: false })
  })
  const { enabled, reactions, assistantReactions, setReaction } = reaktioner
  const reactionFor = useMemo(() => {
    const cache = new Map<string, (value: string) => Promise<boolean>>()
    return (id: string) => {
      let react = cache.get(id)
      if (!react) {
        react = value => setReaction(id, value)
        cache.set(id, react)
      }
      return react
    }
  }, [setReaction])
  const canResend = Boolean(onResend)
  const canRewind = Boolean(onRewind)
  const canSave = Boolean(onSaveMemory)
  const canPin = Boolean(onTogglePin)
  const waiting = !blocks.length && !arbejdslinje && !outputTokens
  const renderItem = useCallback(({ item }: {item: Row}) => {
    if (item.kind === 'turn-header') {
      if (gutter != null && item.live && item.turnId === 'stream' && waiting) {
        return <WaitingForJarvis gutter={gutter} />
      }
      return <TurnHeader
        label={item.label} ptc={item.ptc} live={item.live} open={item.open} sekunder={item.sekunder} steps={item.steps} companion={companionCode} gutter={gutter}
        tokens={presentation === 'code' && item.turnId === 'stream' ? outputTokens : undefined}
        onToggle={toggleFor(item.turnId!)}
        commands={item.commands}
      />
    }
    if (item.kind === 'chat-activity') {
      return <ChatFlowActivity
        synthesis={item.synthesis}
        round={item.round} ptc={item.ptc}
        turStart={turStart}
        expandable={item.expandable}
        onExpand={() => {
          if (!reduced) LayoutAnimation.configureNext(LayoutAnimation.create(260, 'easeInEaseOut', 'opacity'))
          setChatDetailsOpen(true)
        }}
      />
    }
    // Værktøjsarbejde er ÉN linje inde i samtalen — ikke et kort.
    // Målt i Codex-tråden: «</> Ændrede 16 filer ›». Det fulde output
    // ligger bag linjen, ikke foran den.
    if (item.kind === 'tool-group') {
      // Etiketten daekker HELE runden, saa det foerste kald der har en, er
      // rundens. Opslaget gaar paa kaldets id og ikke paa raekkefoelgen:
      // en sen etiket ville ellers saette sig over de forkerte kald.
      const etik = item.items
        .map((i: ToolItem) => (i.id ? etiketter[i.id] : undefined))
        .find(Boolean)
      // «Tænkning»: resuméet af tænkningen står OVER gruppen (Claude Desktop §2).
      const resume = visning === 'thinking'
        ? item.items.map((i: ToolItem) => (i.id ? resumeer[i.id] : undefined)).find(Boolean)
        : undefined
      const gruppe = <InlineToolGroup
        items={item.items} etiket={etik} aabenFraStart={visning === 'verbose' || (companionCode && item.turnId !== 'stream' && item.items.length <= 6 && !item.tanker?.length)} tanker={item.tanker}
        streaming={working} sidste={item.sidsteRunde} svarBegyndt={finalAnswerStarted}
        arbejdslinje={item.sidsteRunde ? arbejdslinje : null}
        turStart={item.sidsteRunde ? turStart : null}
        pacingSkjult={Boolean(item.sidsteRunde && skjulAktivRunde)}
      />
      return resume ? <View><TankeResumeLinje tekst={resume} />{gruppe}</View> : gruppe
    }
    if (item.kind === 'thinking') {
      return (
        <ThinkingSummary
          seconds={item.seconds}
          text={item.text}
          live={item.live}
          messageId={item.messageId}
          aabenFraStart={visning === 'verbose'}
        />
      )
    }
    if (item.kind === 'nye-beskeder') return <NyeBeskederRow />
    if (item.kind === 'skill') return <SkillLinje kald={item.kald} />
    if (item.kind === 'skill-flade') return <SkillFladeLinje matches={item.matches} />
    if (item.kind === 'attachments') {
      return <MessageAttachments items={item.items} side={item.side} />
    }
    if (item.kind === 'image-generation') return <ImageGenerationCard />
    if (item.kind === 'video-generation') return <VideoGenerationCard />
    if (item.kind === 'image-analysis') return <ImageAnalysisCard kilde={item.kilde} sti={item.sti} />
    if (item.kind === 'compact-marker') return <CompactMarkerRow content={item.content} />
    // Et delt svar har afsnits-id'er (`<id>-b<n>`); serveren kender kun
    // turens id, og kun det sidste afsnit bærer reaktionen.
    if (item.kind !== 'msg') return null
    const beskedId = String(item.message.id)
    const serverId = item.turnId && beskedId.startsWith(`${item.turnId}-b`) ? item.turnId : beskedId
    const egen = enabled && item.message.role === 'assistant' && !item.hideActions
    const bubble = (
      <MessageBubble
        message={item.message}
        gutter={gutter}
        ack={item.ack}
        sessionId={sessionId}
        reaction={egen ? reactions[serverId] : undefined}
        onReaction={egen && sessionId && !serverId.startsWith('stream-')
          ? reactionFor(serverId) : undefined}
        jarvisReaction={enabled && item.message.role === 'user' ? assistantReactions[serverId] : undefined}
        kildeBlokke={item.kildeBlokke}
        ackBlockIndex={item.ackBlockIndex}
        // Kun den levende række (den med et oprindeligt blokindeks) får
        // runnet med: en gemt besked hører til et gammelt run, og dens
        // flader må ikke kvittere det aktive runs tilbud.
        runId={item.ackBlockIndex !== undefined ? runId : undefined}
        vedhaeftninger={item.vedhaeftninger}
        onResend={item.message.role === 'user' && canResend ? genSend : undefined}
        // Kun en besked serveren kender (ikke en lokal/optimistisk), og kun
        // hele beskeder — et afsnit af en tur har id'et `<id>-b<n>`.
        onRewind={item.message.role === 'user' && canRewind && erServerId(String(item.message.id))
          ? rewindFor(String(item.message.id)) : undefined}
        pinned={pins?.includes(String(item.message.id))}
        onTogglePin={canPin ? pinFor(String(item.message.id)) : undefined}
        onSaveMemory={
          // Kun hans egne svar. En hukommelse af Bjørns egen besked er
          // bare et ekko — det er svaret der er værd at gemme.
          canSave && item.message.role === 'assistant'
            ? gemFor(String(item.message.id))
            : undefined
        }
        hideActions={item.hideActions}
      />
    )
    return item.message.role === 'assistant' && !item.hideActions && !item.work && !item.ack
      ? <CompanionReply id={serverId}>{bubble}</CompanionReply>
      : bubble
  }, [gutter, waiting, companionCode, presentation, outputTokens, toggleFor, turStart,
    reduced, etiketter, resumeer, visning, working, finalAnswerStarted, arbejdslinje,
    skjulAktivRunde, enabled, sessionId, reactions, assistantReactions, reactionFor,
    runId, canResend, genSend, canRewind, rewindFor, pins, canPin, pinFor, canSave, gemFor])

  return (
    <View style={styles.listeWrap}>
    <FlatList
      ref={flatRef}
      testID="traad"
      ListFooterComponent={footer}
      windowSize={9}
      maxToRenderPerBatch={5}
      inverted
      // Ingen linje over komponisten (Bjørn 21/9-2026: «tænke fragmenter bør
      // vises I tænke linjen i chatview og linjen over composer væk»). Den bar
      // tænke-fragmenterne og forsvandt når streamen sluttede. Fragmenterne
      // staar nu PAA traadens egen taenke-linje (ThinkingSummary), praecis hvor
      // desk har dem — og der er derfor intet der flyder ovenover traaden.
      data={ordered}
      keyExtractor={rowKey}
      onContentSizeChange={onSize}
      maintainVisibleContentPosition={mvcpPause ? undefined : keepVisible}
      onScrollBeginDrag={bundFoelger.laeserRoerer}
      onScroll={onScroll}
      scrollEventThrottle={120}
      onViewableItemsChanged={onViewable}
      onScrollToIndexFailed={onIndexFailed}
      renderItem={renderItem}
      contentContainerStyle={contentStyle}
      keyboardShouldPersistTaps="handled"
    />
    </View>
  )
})

/** INVERTERET liste: paddingTop lander visuelt nederst. Bunden er 124 og ikke bare
 * komponistens egen højde: handlingsrækken (kopiér/læs op) hænger UNDER
 * turens sidste afsnit, og med for lidt luft gled netop de to ikoner ind bag
 * komponisten. Man skal måle til bunden af det SIDSTE element, ikke af teksten.
 */
const BOTTOM_CLEARANCE = 124
/** Luft under den svævende header UD OVER headerens egen højde. Selve
 *  headerhøjden lægges til dynamisk via `topInset` — se `content`. */
const TOP_CLEARANCE = 12

const makestyles = (tokens: Theme) => StyleSheet.create({
  listeWrap: { flex: 1 },
  content: {
    // KORTE tråde står øverst og vokser NEDAD (22/12-2026), som i desk og ChatGPT. Listen er inverteret, så `flex-end` her er
    // visuelt ØVERST. Før stod en kort tråd forankret i bunden: hver vækst af det nyeste svar skubbede den ældre tekst op uden et
    // scrollområde at glide i (målt på telefonen: første svar i en ny samtale 114 + 48 + 180 px i tre trin). Nu bliver det
    // ældre indhold stående, og kun det nye vokser. Overskrider tråden skærmen, er `flexGrow` uden virkning.
    flexGrow: 1,
    justifyContent: 'flex-end',
    // BEGGE (paddingTop/paddingBottom) sættes dynamisk i contentContainerStyle — se den.
    //
    // Den øverste var FAST (TOP_CLEARANCE = 72) indtil 28/9-2026, og det var
    // en fejl: 72 dp er målt fra skærmens top, men header'en fylder
    // `insets.top + BADGE_H + polstring` — ca. 74 dp på Bjørns enhed. Tråden
    // begyndte derfor 2 dp inde UNDER header'ens underkant, og den øverste
    // boble blev klippet fladt foroven. Bjørn 28/9-2026: «Der sker et eller
    // andet ved header … men kun når streamen står stille» — i hvile lander
    // tråden på sin faste plads; mens der streames skubbes den op.
    //
    // Tallet kommer nu fra App.tsx, som allerede måler headerHeight til
    // WorkScreen. Ét tal, ét sted.
  }
})

// Egen tilstand pr. samtale. Et forsinket svar efter et skift kan kun
// opdatere den gamle knap, og tryk påvirker ikke resten af beskedlisten.
function HistoryButton({ load }: { load: () => Promise<void> }) {
  const tokens = useTheme()
  const [state, setState] = useState<'idle' | 'loading' | 'error'>('idle')
  const inFlight = useRef(false)
  const busy = state === 'loading'
  const failed = state === 'error'
  const label = busy ? 'Henter ældre beskeder…' : failed ? 'Kunne ikke hente. Prøv igen' : 'Hent ældre beskeder'
  const press = async () => {
    if (inFlight.current) return
    inFlight.current = true
    setState('loading')
    try {
      await load()
      setState('idle')
    } catch {
      setState('error')
    } finally {
      inFlight.current = false
    }
  }
  const tint = failed ? tokens.color.accentText : tokens.color.fg2
  return (
    <Pressable testID="load-history" accessibilityRole="button" accessibilityLabel={label}
      accessibilityState={{ busy, disabled: busy }} accessibilityLiveRegion="polite"
      disabled={busy} onPress={() => void press()}
      style={({ pressed }) => [historyStyle.button, pressed && { backgroundColor: tokens.color.bg2 }]}>
      {busy ? <ActivityIndicator size="small" color={tint} /> :
        failed ? <RotateCcw size={15} color={tint}/> : <ChevronUp size={16} color={tint}/>}
      <Text style={{ color: tint, fontSize: 13 }}>{label}</Text>
    </Pressable>
  )
}

const historyStyle = StyleSheet.create({
  button: {
    alignSelf: 'center', flexDirection: 'row', alignItems: 'center', gap: 6,
    minHeight: 48, paddingHorizontal: 14, borderRadius: 24,
  },
})

// FlatList er vendt om. Footer står derfor over den første synlige tur.
function conversationTime(iso: string): string {
  const d = new Date(iso)
  if (!Number.isFinite(d.getTime())) return ''
  const now = new Date()
  const day = d.toDateString() === now.toDateString() ? 'I dag'
    : d.toLocaleDateString('da-DK', {day:'numeric', month:'short', ...(d.getFullYear() !== now.getFullYear() ? {year:'numeric'} : {})})
  const pad = (n: number) => String(n).padStart(2, '0')
  return day + ' · ' + pad(d.getHours()) + '.' + pad(d.getMinutes())
}
