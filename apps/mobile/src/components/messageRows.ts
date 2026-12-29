import { ptcSummary } from '../lib/observedPtc'
import type { ContentBlock } from '../lib/sseProtocol'
import { denseBlocks } from '../lib/blockHelpers'
import type { ChatMessage } from '../lib/types'
import type { PersistedBlock } from '../lib/persistedBlocks'
import type { TankeRaekke } from './InlineToolGroup'
import { formatTid } from '../lib/arbejdslinje'
import { aendringAf, diffFraResultat, toolDiff } from '../lib/toolDiff'
import { describeTool, describeToolResult } from '../lib/toolSummary'
import { countFromResult, summarizeRound, type ToolItem } from '../lib/toolGroup'
import { SKILL_VAERKTOEJER, type SkillKald } from '../lib/skillLinje'
import type { SkillFladeMatch } from './SkillLinje'
import { withoutPauseAsk } from '../lib/pauseAsk'
import { erPraesentation } from './WidgetVedhaeftning'
import { billedArbejdeFor } from '../lib/billedArbejde'
import type { AckSource, AckSegment } from '../lib/renderAckSource'
import { getRenderAck } from '../lib/renderAckStore'

export type Row = (
  | { kind: 'msg'; key: string; message: ChatMessage; hideActions?: boolean
      /** Render-ack: hvilke strømblokke boblens tekst består af (kun den levende tur). */
      ack?: AckSource
      // Turens blokke følger med den SIDSTE tekstboble, så «Kilder» kan bygges
      // af det han faktisk slog op. Uden dem faldt kilderne væk i samme sekund
      // streamen stoppede.
      kildeBlokke?: PersistedBlock[] | null
      /**
       * Jarvis' egne filer og billeder — de hører til BESKEDEN (GPT-formen,
       * 27/9-2026).
       *
       * De bæres her frem for i deres egen række, fordi en selvstændig række
       * lander EFTER boblens handlingsrække: billedet endte under kopiér/
       * oplæs-ikonerne og så ud som om det kom efter svaret i stedet for at
       * være en del af det. Bjørn så det på telefonen.
       */
      vedhaeftninger?: PersistedBlock[]
      /** Render-ACK-attribution: blokkens OPRINDELIGE strømindeks, sat KUN
       *  når rækkens tekst er præcis én stream-blok med et stemplet indeks
       *  (se `medOprindeligtIndeks`), så fence-span kan måles i den blok
       *  serveren adresserer. Ellers undefined = ingen kvittering (aldrig gæt). */
      ackBlockIndex?: number }
  /** «Tænkte i 14 s ›» — foldet spor af turens overvejelse.
   *  `live`: tænkningen streames lige nu → «Tænker…» med åndedrag.
   *  `messageId`: beskedens id — nøglen til at hente den FULDE strøm, hvis
   *  den avancerede bruger har slået det til i indstillingerne. */
  | { kind: 'thinking'; key: string; seconds?: number; text?: string; live?: boolean; messageId?: string }
  /** Billeder/filer sendt MED en brugerbesked, tegnet over boblen. */
  | { kind: 'attachments'; key: string; items: PersistedBlock[]; side: 'left' | 'right' }
  | { kind: 'tool'; key: string; content: string }
  | { kind: 'live-tool'; ptcChildren?: ToolItem['ptcChildren']; compactCommand?: boolean; key: string; id?: string; name: string; body: string; running: boolean; etiket?: string; diff?: { tilfoejet: number; fjernet: number } | null; result?: string; effectClass?: string }
  | { kind: 'image-generation'; key: string }
  | { kind: 'video-generation'; key: string }
  | { kind: 'image-analysis'; key: string; kilde: string; sti: string }
  /** Én RUNDE værktøjsarbejde, foldet sammen til én linje.
   *
   *  Bjørn 11/10-2026: arbejdslinjen er smeltet IND i denne række. Den var før
   *  sin egen række nederst, og de to viste næsten det samme. `arbejdslinje`
   *  og `turStart` bæres derfor her — og sættes KUN på turens sidste runde. */
  | { kind: 'tool-group'; compactCommands?: boolean; key: string; items: ToolItem[]; tanker?: TankeRaekke[]; sidsteRunde?: boolean
      arbejdslinje?: string | null; turStart?: number | null }
  /** Et skill-kald (skill_gate/skill_invoke) — sin EGEN linje, ikke i runden. */
  | { kind: 'skill'; key: string; kald: SkillKald }
  /** Skills runtimen lagde i prompten (`skill_surface`) — uden et kald. */
  | { kind: 'skill-flade'; key: string; matches: SkillFladeMatch[] }
  /**
   * Kompakteringens markør — intern bogholderi, ikke en samtale-besked.
   * Tegnes som én diskret linje. Serveren trimmer dens indhold; uden denne gren
   * faldt rollen i default og blev tegnet som en almindelig boble med hele den
   * serialiserede transcript (målt 111k tegn).
   */
  | { kind: 'compact-marker'; key: string; content: string }
  | { kind: 'turn-header'; ptc?: string; commands?: ToolItem[]; key: string; label: string; live: boolean; open: boolean; steps?: number; sekunder?: number | null }
  | { kind: 'chat-activity'; ptc?: string; key: string; synthesis?: string; round: string; expandable: boolean }
  /** «Nye beskeder» — over den første besked man ikke har set (Claude Desktop §10). */
  | { kind: 'nye-beskeder'; key: string }
) & { turnId?: string; work?: boolean }

/**
 * Fold sammenhængende værktøjsrækker sammen til én pr. runde.
 *
 * Codex-appen viser fortælling → ÉN linje → fortælling. Uden det her stablede
 * vi fire «Kører verify_file_contains…» oven på hinanden — samme information
 * fire gange, og tråden mistede sin ro. En tekstbesked afslutter runden.
 */
/** `skill_surface`-matches, kun dem der har navn og tal. */
export function skillFladeMatches(v: unknown): SkillFladeMatch[] {
  return Array.isArray(v)
    ? v.flatMap((m) => {
      const mm = m as { name?: unknown; score?: unknown; primary?: unknown }
      return typeof mm?.name === 'string' && typeof mm.score === 'number'
        ? [{ name: mm.name, score: mm.score, primary: !!mm.primary }]
        : []
    })
    : []
}

/**
 * Skillelinjen over den FØRSTE række der hører til den første nye besked.
 * En besked kan blive til flere rækker (afsnit, runder, tanker), og en
 * runde-række bærer nøglen `group-<første kalds nøgle>`. Står den nye besked
 * øverst (intet ældre), er der ingen linje — alt er jo nyt.
 */
export function medNyeLinje<R extends { key: string }>(rows: R[], nyeFra: string | null | undefined): Array<R | { kind: 'nye-beskeder'; key: string }> {
  if (!nyeFra) return rows
  const i = rows.findIndex((r) => {
    const k = r.key.startsWith('group-') ? r.key.slice(6)
      : r.key.startsWith('turn-') ? r.key.slice(5) : r.key
    return k === nyeFra || k.startsWith(`${nyeFra}-`)
  })
  return i > 0 ? [...rows.slice(0, i), { kind: 'nye-beskeder', key: `nye-${nyeFra}` }, ...rows.slice(i)] : rows
}

/**
 * Hvilken af dine beskeder skal stå fast i toppen? (Inverteret liste: højere
 * index = ældre.) Er INGEN af dine beskeder i syne, er det den nærmeste
 * ovenover — den svaret handler om. Er én i syne, står intet fast.
 */
export function stickyIndex(userFlags: boolean[], synlige: [number, number] | null): number | null {
  if (!synlige) return null
  const [lav, hoej] = synlige
  const i = userFlags.indexOf(true, Math.max(lav, 0))
  if (i <= hoej) return null
  return i >= 0 ? i : null
}

/** Et id serveren kender — ikke en lokal/optimistisk besked. */
export function erServerId(id: string): boolean {
  return !/^(local-|u-|opt-|tmp-|outbox-)/.test(id)
}

export function groupToolRounds(rows: Row[]): Row[] {
  const out: Row[] = []
  // Elementerne i runden der bygges nu: kald OG tanker, i den rækkefølge de
  // skete. Desk gør præcis dette (`opdelArbejdsrunder`, `raekkeModel.ts:71`):
  // elementer samles, og KUN et mellemsvar afslutter runden — en tanke gør
  // ikke. En runde uden kald bliver enkeltrækker.
  //
  // Bjørn 30/9-2026: «Tænkte linjen står stadig under tool result linjen».
  // Den gjorde netop det, fordi denne funktion LUKKEDE runden i det øjeblik
  // den så en tanke. Blokkene kommer i rækkefølgen `thinking, text, tool_use`
  // (målt i besked 153522), så tanken blev skubbet ud som sin EGEN række efter
  // den foregående rundes linje i stedet for at ligge inde i den.
  let elementer: Row[] = []
  let tur: string | undefined
  const afslut = () => {
    if (elementer.length === 0) return
    const kald: Row[] = []
    const tankeRækker: Row[] = []
    const tanker: TankeRaekke[] = []
    for (const r of elementer) {
      if (r.kind === 'thinking') {
        tankeRækker.push(r)
        // Hvor mange kald der kom FØR den. Folden tegner elementerne i den
        // rækkefølge de skete — som desk — i stedet for alle tanker øverst.
        tanker.push({ key: r.key, seconds: r.seconds, text: r.text, live: r.live,
          messageId: r.messageId, foerKald: kald.length })
      } else {
        kald.push(r)
      }
    }
    elementer = []
    tur = undefined
    // Ingen linje at folde bag: tankerne står selv, hvor de stod.
    if (kald.length === 0) { out.push(...tankeRækker); return }
    const items: ToolItem[] = kald.map((r) =>
      r.kind === 'live-tool'
        ? { ptcChildren: r.ptcChildren, label: r.etiket || describeTool(r.name, r.body, r.running, r.effectClass), running: r.running, tool: r.name, id: r.id, diff: r.diff ?? null, aendring: aendringAf(r.name, r.body), result: r.result ?? null, input: r.body }
        : {
            label: describeToolResult((r as { content: string }).content),
            running: false,
            tool: /\[([a-z_0-9]+)\]\s*:/i.exec((r as { content: string }).content)?.[1] ?? '',
            count: countFromResult((r as { content: string }).content),
            // Den persisterede række ER resultatet (`[tool_result:…] [bash]: …`).
            result: (r as { content: string }).content
          }
    )
    out.push({ kind: 'tool-group', key: `group-${kald[0]!.key}`, items,
      compactCommands: !tanker.length && kald.length <= 6 &&
        kald.every(r => r.kind === 'live-tool' && r.compactCommand),
      tanker: tanker.length ? tanker : undefined,
      turnId: kald[0]!.turnId, work: kald[0]!.work })
  }
  for (const r of rows) {
    if (r.kind === 'tool' || r.kind === 'live-tool' || r.kind === 'thinking') {
      // En ny TUR starter altid en ny runde.
      if (elementer.length && r.turnId !== tur) afslut()
      elementer.push(r)
      tur = r.turnId
    } else {
      afslut()
      out.push(r)
    }
  }
  afslut()
  return out
}

/** Inverted FlatList har index 0 visuelt nederst; inputtet er stadig kronologisk. */
export function laasAktivRundeNederst<T>(rows: T[], aktivIndex: number): void {
  if (aktivIndex < 0 || aktivIndex === rows.length - 1) return
  const [aktiv] = rows.splice(aktivIndex, 1)
  if (aktiv != null) rows.push(aktiv)
}

/**
 * Et gemt tur-hoveds samlede tid: fra brugerens besked til assistentens gemte svar (22/12-2026).
 * `turnId` er assistent-beskedens id, evt. med `-b<n>` for et afsnit af den. Ukendt/urimeligt → null (så står hovedet uden ur).
 */
export function gemtTurSekunder(messages: readonly ChatMessage[], turnId: string): number | null {
  return turTider(messages).get(turnId.replace(/-b\d+$/, '')) ?? null
}

// Én gennemgang for alle gemte ture. Tidligere søgte hvert hoved gennem hele
// historikken ved hvert nyt ord, hvert tryk og hvert rul med listen.
export function turTider(messages: readonly ChatMessage[]) {
  const tider = new Map<string, number>()
  let start = NaN
  for (const m of messages) {
    if (m.role === 'user') start = Date.parse(String(m.created_at))
    if (m.role !== 'assistant' || !Number.isFinite(start)) continue
    const sek = Math.round((Date.parse(String(m.created_at)) - start) / 1000)
    if (sek >= 1 && sek <= 3 * 3600) tider.set(String(m.id), sek)
  }
  return tider
}

export function sammeTanker(a?: TankeRaekke[], b?: TankeRaekke[]) {
  if (a === b) return true
  if (!a || !b || a.length !== b.length) return false
  return a.every((r, i) => {
    const next = b[i]!
    return r.key === next.key && r.text === next.text && r.seconds === next.seconds &&
      r.live === next.live && r.messageId === next.messageId && r.foerKald === next.foerKald
  })
}

export function sammeAck(a?: AckSource, b?: AckSource) {
  if (a === b) return true
  if (!a || !b || a.turn !== b.turn || a.segments.length !== b.segments.length) return false
  return a.segments.every((segment, i) => {
    const next = b.segments[i]!
    return segment.index === next.index && segment.from === next.from && segment.len === next.len
  })
}

// Resultater kan indeholde hele filer. Sammenlign tekst direkte uden at
// serialisere begge grupper til JSON på hvert trin i en stream.
export function sammeKald(a: ToolItem, b: ToolItem) {
  return a === b || (a.id === b.id && a.label === b.label && a.tool === b.tool &&
    a.running === b.running && a.ptcChildren === b.ptcChildren &&
    a.count === b.count && a.effectClass === b.effectClass &&
    a.result === b.result && a.input === b.input &&
    a.diff?.tilfoejet === b.diff?.tilfoejet && a.diff?.fjernet === b.diff?.fjernet &&
    a.aendring?.sti === b.aendring?.sti && a.aendring?.gammel === b.aendring?.gammel &&
    a.aendring?.ny === b.aendring?.ny)
}

/** Hold turens arbejde bag én linje, men lad svaret blive i FlatList som sin
 * egen række. Så kan søgning, sticky prompt og rul-til-bunden stadig finde det. */
export function medTurHoveder(rows: Row[], aaben: (id: string) => boolean, companionCode = false): Row[] {
  const arbejde = new Map<string, Row[]>()
  for (const row of rows) {
    if (row.turnId && row.work) {
      const gruppe = arbejde.get(row.turnId) ?? []
      gruppe.push(row)
      arbejde.set(row.turnId, gruppe)
    }
  }
  const setHoved = new Set<string>()
  const ud: Row[] = []
  for (const row of rows) {
    if (!row.turnId || !row.work) { ud.push(row); continue }
    if (!setHoved.has(row.turnId)) {
      setHoved.add(row.turnId)
      const dele = arbejde.get(row.turnId) ?? []
      const vaerktoejer = dele.flatMap((r) => r.kind === 'tool-group' ? r.items : [])
      // Tænketiden bor nu INDE i gruppen for de tanker der hørte til en runde;
      // kun de tanker uden et kald efter sig står stadig som egne rækker.
      // Uden begge led ville hovedets «· 1m 3s» tabe netop de sekunder det
      // skal vise — og det ville gøre det uden en fejl at se på.
      const sekunder = dele.reduce((n, r) =>
        n + (r.kind === 'thinking'
          ? r.seconds ?? 0
          : r.kind === 'tool-group'
            ? (r.tanker ?? []).reduce((m, t) => m + (t.seconds ?? 0), 0)
            : 0), 0)
      const fortalt = summarizeRound(vaerktoejer).replace(/…$/, '') ||
        (sekunder > 0 ? `Tænkte i ${formatTid(sekunder)}` : 'Arbejdede')
      const label = vaerktoejer.length && sekunder > 0 ? `${fortalt} · ${formatTid(sekunder)}` : fortalt
      const commands = companionCode && dele.length === 1 && row.kind === 'tool-group'
        && row.compactCommands && aaben(row.turnId) ? row.items : undefined
      ud.push({ kind: 'turn-header', commands, key: `turn-${row.turnId}`, turnId: row.turnId,
        label, ptc: ptcSummary(vaerktoejer), steps: vaerktoejer.length, live: row.turnId === 'stream', open: aaben(row.turnId) })
      if (commands) continue // the original result controls now live inside the card
    }
    if (aaben(row.turnId)) ud.push(row)
  }
  return ud
}

function toolBody(block: Extract<ContentBlock, { type: 'tool_use' }>): string {
  if (block.partialJson) return block.partialJson
  try {
    return Object.keys(block.input ?? {}).length ? JSON.stringify(block.input, null, 2) : ''
  } catch {
    return ''
  }
}

/**
 * Bygger streaming-rækker af de live blocks: tekst/thinking samles til
 * tekstbobler, og tool_use-blokke renderes som live tool-kort (fix: tidligere
 * blev tool-blokke filtreret væk under streaming → resultater dukkede først op
 * efter app-genstart fra persisterede beskeder).
 */
export function buildStreamingRows(blocks: ContentBlock[], working = false, finalAnswerStarted = false): Row[] {
  const rows: Row[] = []
  let textBuf = ''
  // Render-ACK: de OPRINDELIGE strømindekser for bufferens tekstblokke,
  // stemplet før filtrering (`medOprindeligtIndeks` i ChatScreen).
  // Positionen i `blocks` her er den FILTREREDE listes — `withoutPauseAsk`
  // og paceringen har allerede flyttet rundt på den — så den må aldrig
  // bruges som fallback: mount af blok B ville kvittere blok A's tilbud.
  // Mangler stemplet på en blok, er indekset ukendt og der kvitteres ikke.
  let textBlockIndices: number[] = []
  let textBlockIndexUkendt = false
  let textSegs: AckSegment[] = []
  const ackTurn = getRenderAck()?.turnId
  let textPhase: Extract<ContentBlock, { type: 'text' }>['phase']
  let thinkingBuf = ''
  // Taenketiden for den raekke der bygges nu. Bufferen kan samle flere
  // tanke-blokke, saa start er den foerste og slut den seneste.
  let tankeStart: number | undefined
  let tankeSlut: number | undefined
  let i = 0
  const flushText = () => {
    if (textBuf.trim()) {
      rows.push({
        kind: 'msg',
        key: `stream-text-${i}`,
        message: {
          id: `stream-text-${i}`,
          role: 'assistant',
          content: textBuf,
          created_at: new Date().toISOString()
        },
        ...(ackTurn && textSegs.length ? { ack: { turn: ackTurn, segments: textSegs } } : {}),
        // En uafklaret tidlig tekst hører til den levende arbejdsstrøm. Når
        // serveren senere afgør fasen, flytter samme række — uden tekst-dublet.
        work: textPhase === 'commentary'
          || (textPhase == null && working && !finalAnswerStarted),
        ackBlockIndex: !textBlockIndexUkendt && textBlockIndices.length === 1
          ? textBlockIndices[0]
          : undefined,
      })
      textBuf = ''
      textBlockIndices = []
      textBlockIndexUkendt = false
      textSegs = []
      textPhase = undefined
    }
  }
  // `live` sættes IKKE her. En tankerække der bliver skyllet ud, bliver det
  // fordi noget ANDET kom bagefter — tekst eller et værktøj — og så er den
  // tanke afsluttet. Kun den sidste række i turen kan stadig være i gang, og
  // den afgøres til sidst.
  //
  // Før stod `live: true` på dem alle, så hver eneste tankerække pulsede
  // resten af streamen. Bjørn: «intet fanger dem og markerer dem færdig».
  const flushThinking = () => {
    if (thinkingBuf.trim()) {
      rows.push({
        kind: 'thinking',
        key: `stream-thinking-${i}`,
        text: thinkingBuf,
        seconds: taenketid(tankeStart, tankeSlut)
      })
      thinkingBuf = ''
      tankeStart = undefined
      tankeSlut = undefined
    }
  }
  const flush = () => {
    flushThinking()
    flushText()
    i += 1
  }
  // denseBlocks: `blocks` kan være sparsomt (foldede tool_result-content-blokke
  // efterlader `undefined`-huller mellem indices). `for..of` over det rå array
  // ville ramme et hul og crashe på `b.type` → hele React-træet unmounter → sort
  // skærm. `b &&` er defense-in-depth.
  //
  // 12/9-2026: thinking får sin EGEN række, ikke smeltet ind i textBuf.
  // Før blev rå CoT lagt direkte i svarets tekstboble — en ny bruger så
  // intern monolog flyde ind i det svar han skulle læse. Nu står tænkningen
  // som én foldbar linje (Brain-ikon + «Tænker…»), præcis som værktøjerne.
  for (const b of blocks) {
    if (!b) continue
    if (b.type === 'text') {
      flushThinking()
      if (textBuf && textPhase !== b.phase) flushText()
      textPhase = b.phase
      const oprindelig = b.oprindeligBlokIndeks
      if (Number.isSafeInteger(oprindelig) && (oprindelig as number) >= 0) {
        if (!textBlockIndices.includes(oprindelig as number)) {
          textBlockIndices.push(oprindelig as number)
        }
      } else {
        textBlockIndexUkendt = true
      }
      // Jarvis' ack-kæde (main) adresserer segmenter ved strømindeks. Er
      // blokken stemplet, er det OPRINDELIGE indeks det sande — positionen i
      // den filtrerede liste kan pege på naboblokken, og en foreløbig
      // relay_gap-blok (stemplet -1 = ukendt) må aldrig kvittere blok 0.
      // Uden stempel falder vi tilbage til main-kædens listeposition.
      const streamIndex = oprindelig === undefined
        ? blocks.indexOf(b)
        : (Number.isSafeInteger(oprindelig) && (oprindelig as number) >= 0 ? (oprindelig as number) : -1)
      if (streamIndex >= 0) textSegs.push({ index: streamIndex, from: textBuf.length, len: b.text.length })
      textBuf += b.text
    }
    else if (b.type === 'thinking') {
      flushText()
      thinkingBuf += b.thinking
      if (b.startet != null) tankeStart = Math.min(tankeStart ?? b.startet, b.startet)
      if (b.sidst != null) tankeSlut = Math.max(tankeSlut ?? b.sidst, b.sidst)
    }
    else if (b.type === 'image') {
      // Jarvis' EGET billede midt i streamen. Det bærer `src` direkte (en
      // data-URL fra streamen), så det kan tegnes med det samme.
      //
      // Uden denne gren faldt billedet ud af den LEVENDE visning og dukkede
      // først op ved genindlæsning — altså netop mens man venter på det, og
      // det er dét Bjørn pegede på med ChatGPT-appen som facit (27/9-2026).
      flush()
      // REFERENCEN skal med, ikke kun `src`. Er billedet for stort til en
      // data-URL, sender serveren `attachment_id` alene — attachment'en er
      // allerede registreret, så `blokUrl` finder den. Uden felterne her
      // ville `tegnBillede` få hverken `src` eller adresse og tegne INTET,
      // præcis for de største billeder.
      rows.push({
        kind: 'attachments',
        key: `stream-vedh-${rows.length}`,
        items: [{
          type: 'image',
          src: b.src,
          attachment_id: b.attachment_id,
          url: b.url,
          filename: b.filename ?? b.alt,
          mime_type: b.mime_type,
          kilde: b.kilde,
          tool_use_id: b.tool_use_id,
        }],
        side: 'left',
      })
    }
    else if (b.type === 'file' && !(erPraesentation(b as never) && working && !finalAnswerStarted)) {
      // En WIDGET er en LEVERANCE, ikke arbejde (Bjørn 8/12-2026).
      //
      // Grenen nedenfor tegner UDGIVET fil eller widget midt i streamen. For
      // en udgivet fil er det rigtigt — den er et resultat man følger med i.
      // For en genereret `text/html` er det forkert: fladen er en del af
      // SLUTSVARET, og hvis den tegnes mens jeg stadig arbejder, står den i
      // arbejdsloggen. Desk har haft en gate hele tiden; mobilen havde ingen,
      // så samme tur viste fladen midt i arbejdet her og i bunden der.
      //
      // `finalAnswerStarted` kommer fra serverens `final_answer_start`, ikke
      // fra et klient-gæt. Er fasen ikke erklæret, bygges ingen række — og
      // fladen dukker op i samme øjeblik fasen skifter, på sin rette plads.
      //
      // Grenen manglede. Serveren sender nu alt turen udgav live — ogsaa
      // `file` — men her faldt den igennem uden at tegne noget. Bjoern saa
      // foelgen som et tomt hul mellem tur-hovedet og svaret: fladen dukkede
      // foerst op naar turen var faerdig og beskeden blev laest fra disken.
      //
      // `MessageAttachments` afgoer selv om det er en widget (genereret
      // `text/html`) eller et download-kort — SAMME renderer som den gemte
      // vej, saa de to flader ikke kan drive fra hinanden.
      //
      // `src` med, som i billed-grenen: en fil baerer normalt kun en
      // reference, men feltet findes paa blokken og maa ikke tabe i vasken.
      flush()
      rows.push({
        kind: 'attachments',
        key: `stream-udgivet-${rows.length}`,
        items: [{
          type: 'file',
          src: b.src,
          attachment_id: b.attachment_id,
          url: b.url,
          filename: b.filename,
          mime_type: b.mime_type,
          kilde: b.kilde,
          tool_use_id: b.tool_use_id,
        }],
        side: 'left',
      })
    }
    else if (b.type === 'tool_use' && SKILL_VAERKTOEJER.has(b.name)) {
      // Skill-kald står på deres EGEN linje (som desk): i runden ville
      // «hvilken skill, og blev den indlæst» forsvinde i «Brugte et værktøj».
      flush()
      rows.push({
        kind: 'skill', key: `stream-skill-${b.id || i}`,
        kald: { name: b.name, input: b.input, result: b.result, status: b.status ?? 'running' },
      })
    }
    else if (b.type === 'tool_use' && billedArbejdeFor(b)) {
      // Generering ELLER analyse. Ét opslag (lib/billedArbejde), så et nyt
      // billedværktøj ikke kan blive husket her og glemt i desk.
      const arbejde = billedArbejdeFor(b)!
      flush()
      rows.push(arbejde.slags === 'analyse'
        ? { kind: 'image-analysis', key: `stream-analyse-${b.id || i}`, kilde: arbejde.kilde, sti: arbejde.sti }
        : arbejde.slags === 'video'
          ? { kind: 'video-generation', key: `stream-video-${b.id || i}` }
          : { kind: 'image-generation', key: `stream-image-${b.id || i}` })
    }
    else if (b.type === 'tool_use') {
      flush()
      rows.push({
        kind: 'live-tool', ptcChildren: b.ptcChildren,
        key: `stream-tool-${b.id || i}`,
        // Kaldets id baeres med, saa rundens etiket kan slaas op paa DEN.
        id: b.id,
        name: b.name,
        body: toolBody(b),
        effectClass: b.effectClass,
        // Kaldets svar. `result` sættes på blokken når tool_result-rammen
        // lander (se reducerens foldning), og bæres med her — ellers kunne
        // folden vise HVAD der blev kaldt, men ikke hvad det svarede.
        result: typeof b.result === 'string' ? b.result : undefined,
        running: b.status !== 'done' && b.status !== 'error',
        // Linjetallene for DETTE kald. Serverens MAALTE tal foerst: den har
        // filen i haanden lige foer den skriver, og kan derfor sige hvor meget
        // en overskrivning FJERNEDE — noget klienten umuligt kan vide af
        // argumenterne alene. Gaettet bliver som faldback, fordi et kald der
        // stadig koerer ikke HAR et resultat endnu, og linjen skal kunne
        // tegnes mens svaret kommer ind.
        // `b.partialJson` FOERST: under streaming lander argumenterne dér som
        // en streng, ikke i `b.input` — og det er praecis de runder hvor en fil
        // bliver redigeret, saa «+12 −4» manglede netop hvor det betoed noget.
        // `toolBody` lige nedenfor har hele tiden gjort det samme.
        diff: diffFraResultat(b.result) ?? toolDiff(b.name, b.partialJson || b.input),
        // Serverens egen etiket, brugt ORDRET. En foreløbig række har ingen
        // argumenter endnu — `describeTool` ville sige «Kører bash…» og tabe
        // netop dét der gør ventetiden forståelig. Etiketten findes allerede
        // i `working_step`; den skulle bare ikke smides væk.
        etiket: b.foreloebig?.etiket
      })
    }
  }
  flush()
  // En senere blok betyder at Jarvis er gået videre. Et gammelt tool_use kan
  // mangle slutstatus i en sparsom stream; ventefladen må ikke blive stående.
  for (let index = rows.length - 2; index >= 0; index--) {
    const k = rows[index]?.kind
    if (k === 'image-generation' || k === 'image-analysis' || k === 'video-generation') rows.splice(index, 1)
  }
  // KUN den sidste række kan være i gang. Alt før den er overhalet af noget
  // der kom bagefter; det er selve beviset for at den er færdig.
  const sidste = rows[rows.length - 1]
  if (sidste?.kind === 'thinking') sidste.live = true
  // (Flaget `sidsteRunde` sættes IKKE her. Denne funktion bygger `live-tool`-
  // rækker; `tool-group` opstår først i `groupToolRounds`. Lå det her, ramte
  // det en rækketype der ikke findes i arrayet — og shimmeren var død i hele
  // appen. Se det levende sted nedenfor, ved `nyeLive`.)
  const sidsteArbejde = rows.reduce((index, r, j) =>
    r.kind === 'msg' || r.kind === 'attachments' ? index : j, -1)
  const sidsteTekst = rows.reduce((index, r, j) => r.kind === 'msg' ? j : index, -1)
  rows.forEach((r, j) => {
    r.turnId = 'stream'
    // Leverancer skal stå ved svaret, også mens arbejdshovedet er foldet.
    r.work = r.kind !== 'msg' && r.kind !== 'attachments'
      || (r.kind === 'msg' && (r.work ?? (sidsteArbejde >= 0 && (j !== sidsteTekst || j < sidsteArbejde))))
  })
  return rows
}
/**
 * Sekunder mellem to maalinger — eller undefined hvis der ikke blev maalt.
 *
 * Samme skel som i `blocksToPersisted`: «Taenkte i 0 s» ville vaere en paastand
 * vi ikke har daekning for, og uden tal falder etiketten tilbage til «Taenkte».
 */
function taenketid(start?: number, slut?: number): number | undefined {
  if (start == null || slut == null) return undefined
  const s = (slut - start) / 1000
  return s > 0 ? s : undefined
}
