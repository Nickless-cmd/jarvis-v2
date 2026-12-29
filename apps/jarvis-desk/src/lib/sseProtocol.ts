/**
 * Anthropic-style v2 SSE event-typer for /chat/stream/v2.
 *
 * Udtrukket fra streamClient.ts så både stream-konsumenten OG rich-rendering
 * kan dele typerne uden cirkulær import. streamClient re-eksporterer dem for
 * bagudkompatibilitet.
 */

// ─── Wire-form events (1:1 fra serverens v2-protokol) ────────────────────

export interface PtcChild {
  id: string
  seq: number
  tool: string
  detail: string
  status: 'running' | 'done' | 'error' | 'unknown'
  failureReason?: 'denied' | 'cancelled'
  commandPreview?: string
  outputPreview?: string
  previewTruncated?: boolean
  exitCode?: number
  durationMs?: number
}

export interface MessageStartEvent {
  type: 'message_start'
  message: {
    id: string
    model: string
    provider: string
    lane: string
    session_id: string | null
    origin?: string
    usage: { input_tokens: number; output_tokens: number }
  }
}

export interface ContentBlockStartEvent {
  type: 'content_block_start'
  index: number
  content_block:
    | { type: 'text'; text: string; phase?: AssistantTextPhase; code_answer_protocol?: number; code_answer_start?: boolean; delivery?: 'terminal'; round_key?: string; blok_id?: string }
    | { type: 'thinking'; thinking: string; round_key?: string }
    | { type: 'tool_use'; id: string; name: string; input: Record<string, unknown>; round_key?: string; effect_class?: string }
    | { type: 'tool_result'; tool_use_id: string; status: string; content: string; is_error?: boolean; round_key?: string }
    // Billede UNDER kørslen (27/9-2026). Samme konvolut som `tool_result`:
    // ingen ny event-type, kun en blok mere `content_block_start` kan bære.
    // LIVE har den `src` (data-URL) og tegnes straks; er billedet for stort
    // til en data-URL, kommer den med `attachment_id` alene og hentes med
    // token. `tool_use_id` er ankeret — den gemte blok får det samme, så
    // billedet lander samme sted før og efter turen. Intet hop.
    | {
        type: 'image'
        delivery?: 'terminal' | 'published'
        src?: string
        alt?: string
        attachment_id?: string
        url?: string
        filename?: string
        mime_type?: string
        kilde?: string
        tool_use_id?: string
      }
    // UDGIVET fil eller video UNDER kørslen (7/10-2026). Samme konvolut og
    // samme reference-felter som `image` — kun typen er forskellig.
    //
    // Uden dem her kunne reduceren ikke engang sammenligne på typen: en widget
    // er `text/html` → `file`, og den faldt til jorden i den levende strøm.
    // Den dukkede først op når tråden blev genindlæst fra `content_json`.
    | {
        type: 'file'
        delivery?: 'terminal' | 'published'
        src?: string
        alt?: string
        attachment_id?: string
        url?: string
        // PÅKRÆVET, ikke valgfri: `as_blocks` springer poster uden filnavn over,
        // og tilstandstypen `ContentBlock` kræver den. Gjorde jeg den valgfri
        // her, kunne reduceren ikke tildele blokken til tilstanden.
        filename: string
        mime_type?: string
        size_bytes?: number
        kilde?: string
        tool_use_id?: string
        mcp_app?: McpAppDescriptor
      }
    | {
        type: 'video'
        delivery?: 'terminal' | 'published'
        src?: string
        alt?: string
        attachment_id?: string
        url?: string
        filename?: string
        mime_type?: string
        size_bytes?: number
        kilde?: string
        tool_use_id?: string
      }
}

export interface ContentBlockDeltaEvent {
  type: 'content_block_delta'
  index: number
  delta:
    | { type: 'text_delta'; text: string }
    | { type: 'thinking_delta'; thinking: string }
    | { type: 'input_json_delta'; partial_json: string }
}

export interface ContentBlockStopEvent {
  type: 'content_block_stop'
  index: number
}

export interface MessageDeltaEvent {
  type: 'message_delta'
  delta: { stop_reason: string }
  usage: {
    input_tokens: number
    output_tokens: number
    cache_hit_tokens: number
    cache_miss_tokens: number
    /** TTFT i millisekunder, maalt paa SERVEREN (`core/services/svar_tempo`).
     *  Udelades naar den ikke kunne maales — derfor valgfri, ikke 0. */
    ttft_ms?: number
    /** Output-tokens per sekund, maalt fra FOERSTE token til sidste — ikke
     *  over hele turen, saa en lang TTFT ikke straffer skrivehastigheden. */
    tok_per_sek?: number
  }
}

export interface MessageStopEvent {
  type: 'message_stop'
}

export interface PingEvent {
  type: 'ping'
}

export interface SystemEvent {
  type: 'system_event'
  kind: string
  payload: Record<string, unknown>
}

/**
 * Én kort etiket for en afsluttet værktøjs-runde — «Rettede fejl i login».
 *
 * Skrevet af en lille LOKAL model på serveren og leveret ved NÆSTE rundes
 * start: etiketten regnes i en tråd, og en generator kan kun yield'e fra sit
 * eget flow. `tool_use_ids` binder den til DE kald den opsummerer — ikke til en
 * plads i strømmen.
 */
export interface ToolRoundLabelEvent {
  type: 'tool_round_label'
  round_key?: string
  run_id: string
  round: number
  etiket: string
  tool_use_ids: string[]
  /** Tænke-resuméet — kun når samtalen står i visningen «thinking». */
  tanke_resume?: string
}

/**
 * Skills runtimen lagde i prompten, FØR modellen skrev et ord
 * (skill_relevance_surface.skill_flade_event). Den hyppigste skill-gate —
 * efterlod før intet spor. Kommer direkte (v1) eller som
 * `system_event(kind='skill_surface')` (v2).
 */
export interface SkillSurfaceEvent {
  type: 'skill_surface'
  run_id?: string
  matches: SkillMatchInfo[]
  primary: boolean
}

export interface SkillMatchInfo { name: string; score: number; primary: boolean }

export type StreamEvent =
  | ToolRoundLabelEvent
  | SkillSurfaceEvent
  | MessageStartEvent
  | ContentBlockStartEvent
  | ContentBlockDeltaEvent
  | ContentBlockStopEvent
  | MessageDeltaEvent
  | MessageStopEvent
  | PingEvent
  | SystemEvent

// ─── Rendret form (ikke wire-form). Bruges af reducer + rich-rendering. ───

export type AssistantTextPhase = 'commentary' | 'final_answer'

export type ContentBlock =
  /**
   * `blokId` er blokkens UFORANDERLIGE identitet, stemplet af reduceren da
   * blokken blev født (`${runId}:${indeks}`). Den findes, fordi identiteten
   * ikke må udledes af noget der ændrer sig: teksten vokser under pacing,
   * `phase` kan sættes senere, og positionen i den projicerede liste
   * forskubber sig når huller udfyldes eller en skill-flade præpendes.
   * Persisterede blokke har den ikke — deres liste er til gengæld frossen.
   */
  | { type: 'text'; text: string; phase?: AssistantTextPhase; code_answer_start?: boolean; code_answer_protocol?: number; blokId?: string; delivery?: 'terminal'; roundKey?: string; ackTurn?: string; streamIndex?: number; ackLead?: number; rettedeFlader?: ReadonlyArray<{ noegle: string; start: number; delta: number }>; fladeBindinger?: ReadonlyArray<{ surfaceId: string; revision: number }> }
  | { type: 'routine_pause_approval'; approvalId: string; revision: 1; name: string }
  /**
   * `seconds`: målt varighed. Gemte beskeder har serverens tal; live sætter
   * reduceren den, når næste blok starter. `startet`: klientens ur da blokken
   * startede — på BLOKKEN og ikke i komponenten, fordi komponenten monteres om
   * når runderne grupperes eller svaret bliver færdigt, og så startede uret
   * forfra og «Tænkte i xx s» forsvandt (Bjørn 17/9-2026).
   */
  | { type: 'thinking'; thinking: string; seconds?: number; startet?: number; blokId?: string; roundKey?: string }
  | { type: 'skill_surface'; matches: SkillMatchInfo[]; primary: boolean }
  /**
   * Et godkendelses-kort, flettet ind i den TUR det hoerte til (31/10-2026).
   *
   * Blokken findes IKKE i serverens `content_json`. Den laegges paa af
   * `lib/godkendelseIFolden.ts`, som grupperer de persisterede
   * `approval_request`-raekker (pending + afgoerelse) til ÉN linje og flytter
   * den ind i assistent-turens arbejde — saa den ligger i folden sammen med
   * vaerktoejskaldene i stedet for som en selvstaendig besked midt i samtalen.
   */
  | {
      type: 'approval'
      approval_id: string
      tool: string
      action: string
      status: string
      risk?: string
      decided_by?: string
      decided_at?: string
    }
  | {
      // Rundens sætning, gemt i beskeden — Claude Desktops egen form
      // (19/9-2026). Hæfter sig på sine kald via ids, ikke på en plads.
      type: 'tool_use_summary'
      roundKey?: string
      summary: string
      preceding_tool_use_ids: string[]
      /** Tænke-resuméet for gruppen (visningen «thinking», 19/9-2026). */
      thinking_summary?: string
    }
  | {
      type: 'tool_use'
      ptcChildren?: readonly PtcChild[]
      registeredPresentation?: true
      /** Server-ejet korttitel fra registret. Rendereren må ikke kende værktøjsnavne. */
      presentationLabel?: string
      id: string
      name: string
      input: Record<string, unknown>
      partialJson?: string
      status?: 'running' | 'done' | 'error'
      /** Effektklassen fra serverens `execution_budget.effektklasse` — bruges til
       *  rundelinjen når værktøjsnavnet ikke findes i klientens egen liste. */
      effectClass?: string
      /** Runden er afsluttet — projiceret paa vaerktoejs-identitet, ikke status. */
      roundComplete?: boolean
      /** Runde-identitet projiceret af reduceren; lader tidslinjen gruppere uden
       *  at gaette ud fra raekkefoelge eller status. (Aldrig sat; erstattet af `roundKey`.) */
      roundId?: string
      /** AUTORITATIV rundeidentitet fra runtime (`<run>:round:<n>`), stemplet ved blokkens fødsel
       *  og bevaret gennem persistens. Fraværende på ældre servere/beskeder. */
      roundKey?: string
      result?: string
      /** Flygtigt terminal-output mens kaldet kører. Slutresultatet er stadig
       *  kanonisk og rydder disse felter ved settlement. */
      liveOutput?: string
      /** Seneste accepterede sekvensnummer; ældre/replayede frames ignoreres. */
      liveOutputSeq?: number
      /** Serveren droppede frames, eller klientens rullende 64-KiB loft ramte. */
      liveOutputTruncated?: boolean
      /** Serveren sendte kun begyndelsen af et langt resultat; resten hentes
       *  med GET /chat/messages/{id}/tool-result/{tool_use_id}. */
      resultAfkortet?: boolean
      /** Hele resultatets længde i tegn — så linjen kan sige det ærligt. */
      resultTegnIAlt?: number
      /** Klientens ur da kaldet startede — til live-tiden på runde-linjen. */
      startet?: number
      /**
       * Noget ved kaldet stemmer ikke, og det skal SES (18/9-2026):
       *  - `uden-kald`: et resultat hvis kald ikke findes i beskeden. Det
       *    blev før droppet stille.
       *  - `uden-resultat`: en færdig besked hvor kaldet aldrig fik et
       *    resultat. Det blev før vist som lykkedes.
       * Et manglende resultat er et UKENDT udfald — hverken fejl eller succes.
       */
      anomali?: 'uden-kald' | 'uden-resultat'
    }
  | {
      // Billede. LIVE bærer det en `src` (data-URL fra streamen). PERSISTERET
      // bærer det en REFERENCE — `attachment_id` eller `url` — og hentes med
      // token ved visning. Uden reference-felterne her faldt et gemt billede
      // ud af `foldToolResults` og forsvandt fra tråden efter reload, selv om
      // det lå i beskeden hele tiden.
      type: 'image'
      /** Runtime-leveringsstempel: fladen er autoritativt leveret som en del af svaret. */
      delivery?: 'terminal' | 'published'
      scopedReference?: true
      src?: string
      alt?: string
      attachment_id?: string
      url?: string
      filename?: string
      mime_type?: string
      kilde?: string
      tool_use_id?: string
    }
  | {
      /**
       * Et medie-kald som en PART — født ved `tool_use`, død som `done`.
       *
       * ## Hvorfor den findes (18/11-2026)
       *
       * Indtil nu var billed-arbejdet AFledt: `BlocksRenderer` kaldte
       * `levendeBilledArbejde(block.tools)` og tegnede en animation mens
       * kaldet kørte. Den forsvandt i samme øjeblik kaldet sluttede — og
       * billedet ankom som en separat blok på et NYT indeks, som
       * `chatFlowModel.isDelivery` derefter flyttede til bunden. Resultatet
       * var det Bjørn beskrev: «billeder havner i top eller bund».
       *
       * Parten her bærer hele livscyklussen på ÉN plads: den fødes når
       * værktøjskaldet starter, reserverer sin plads hvis aspektet er kendt,
       * og fyldes når billedet ankommer. Den flyttes aldrig.
       *
       * Den er IKKE i serverens `content_json` — den bygges af
       * `streamReducer` ud fra `tool_use` + de `image`-blokke der bærer
       * samme `tool_use_id`. Det er med vilje: en ny wire-type ville ramme
       * `default: return null` i en ældre klient, og så forsvandt billedet
       * helt i stedet for at ligge det forkerte sted.
       */
      type: 'image_generation_call'
      /** `tool_use_id` — stabil på tværs af live og persisteret visning. */
      id: string
      /** Værktøjets navn, til etiketten (`openrouter_image` m.fl.). */
      navn: string
      status: 'running' | 'done' | 'error'
      /** Hvor mange billeder kaldet bad om. Ukendt → 1. */
      forventet_antal: number
      /** Kun når kaldet SELV oplyste det (`aspect_ratio`). Målt 18/11-2026:
       *  42 % af vores billeder er 9:16 og 20 % er 16:9, så et median-gæt
       *  ville være forkert i 58 % af tilfældene. Ukendt → ingen reserveret
       *  højde, kun en container med fast max-højde. */
      aspekt?: string
      /** Billederne i ankomst-rækkefølge. Tom mens status er `running`.
       *  Felterne spejler `image`-blokken med vilje — samme reference-vej. */
      billeder: Array<{
        src?: string
        alt?: string
        attachment_id?: string
        url?: string
        filename?: string
        mime_type?: string
        kilde?: string
      }>
      /** Klientens ur da kaldet startede — til «Genererer… 8 s». */
      startet?: number
    }
  | {
      // Video. SAMME reference-felter som `image`, med vilje: en video hentes
      // ad samme vej og skal overleve reload af samme grund. Blokken kom til
      // 28/9-2026 — indtil da lavede `as_blocks` en `file` ud af enhver video,
      // så en genereret video blev et download-kort man ikke kunne se.
      //
      // Uden typen HER ville den falde ud af `foldToolResults` efter reload —
      // præcis den fejl billederne havde indtil 15/9.
      type: 'video'
      delivery?: 'terminal' | 'published'
      src?: string
      alt?: string
      attachment_id?: string
      url?: string
      filename?: string
      mime_type?: string
      size_bytes?: number
      kilde?: string
      tool_use_id?: string
    }
  | {
      // UDGIVET fil (`publish_file`) eller en vedhæftning. Bærer ALTID kun en
      // reference, aldrig data: `url` for Jarvis' egen udgivelse over
      // `/files/{navn}`, `attachment_id` for uploads over `/attachments/...`.
      //
      // Målt 15/9-2026: blokken blev gemt i beskeden med `url` og
      // `kilde: "published"`, men `foldToolResults` kendte ikke typen og
      // droppede den — så filen nåede aldrig skærmen.
      type: 'file'
      delivery?: 'terminal' | 'published'
      filename: string
      url?: string
      attachment_id?: string
      mime_type?: string
      size_bytes?: number
      /** `published` = Jarvis lagde den ud selv. */
      kilde?: string
      tool_use_id?: string
      /** Findes kun på en genereret MCP Apps HTML-resource. */
      mcp_app?: McpAppDescriptor
    }
  | {
      // Fladt persisteret progress-element (spec 2026-07-09 §5). Bærer den
      // narration live-working_step viste ("Analyserede billede…") så forløbet
      // overlever reload. parent_tool_use_id er altid null i v1 (fladt).
      //
      // `tool` + `hint` kom til 23/9-2026 (Bjørn: «Kører kommando skal helt
      // væk og erstattes af ikone»): klienten tegner værktøjets IKON og emnet
      // ved siden af hinanden i stedet for at vise serverens label-tekst
      // («Kører kommando: git status») råt. `message` bliver som den var —
      // flade tekst-kanaler (Discord, liveness-linjen) læser stadig den.
      // Begge er valgfrie: en gemt besked fra før 23/9 har dem ikke, og så
      // falder visningen tilbage til `message`.
      type: 'progress'
      tool_use_id: string
      parent_tool_use_id: string | null
      message: string
      /** Værktøjets navn (fx `bash`) — klienten slår ikonet op på det. */
      tool?: string
      /** Emnet alene (fx `git status`) — uden label foran. */
      hint?: string
      status: 'running' | 'done' | 'error'
    }

export interface McpAppDescriptor {
  server: string
  tool: string
  arguments: Record<string, unknown>
  result: Record<string, unknown>
}

/** Lightweight type-guard: et objekt med en string `type` er et StreamEvent. */
export function isStreamEvent(value: unknown): value is StreamEvent {
  if (typeof value !== 'object' || value === null) return false
  const t = (value as { type?: unknown }).type
  return typeof t === 'string'
}

/** Groft estimat af output-tokens fra streamede blokke (≈ tegn/4). Bruges til
 *  en LIVE token-tæller i liveness-linjen — de rigtige output_tokens kommer
 *  først i message_delta ved svar-slut. */
export function approxOutputTokens(blocks: ContentBlock[]): number {
  const chars = blocks.reduce(
    (n, b) => n + (!b ? 0 : b.type === 'text' ? b.text.length : b.type === 'thinking' ? b.thinking.length : 0),
    0,
  )
  return Math.round(chars / 4)
}
