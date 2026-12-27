# `core.services.40` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/visible_sse_observations.py`
_Read-only publication, liveness and tempo projections for SSE._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_live_udgivne_blokke` | `(tool_use_id, allerede_sendt)` | Alt turen har UDGIVET og endnu ikke sendt — klar til den levende stream. | [src](../../../core/services/visible_sse_observations.py#L9) |
| function | `_run_still_active` | `(run_id)` | True hvis dette run stadig kører server-side. Fail-safe: antag AKTIVT ved fejl, | [src](../../../core/services/visible_sse_observations.py#L90) |
| function | `_laes_tempo` | `(run_id, output_tokens)` | TTFT og tok/s for dette run. Tomt dict ved enhver fejl. | [src](../../../core/services/visible_sse_observations.py#L120) |
| function | `_parse_legacy_sse` | `(chunk)` | Parse en legacy SSE event-blok til (event_name, payload_dict). | [src](../../../core/services/visible_sse_observations.py#L154) |

## `core/services/visible_stream_gate.py`
_In-process real-time gate: is a VISIBLE turn actively assembling/streaming right now?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `visible_streaming` | `()` | True hvis mindst én synlig tur i øjeblikket assembler/streamer i denne proces. | [src](../../../core/services/visible_stream_gate.py#L27) |
| function | `enter_visible_stream` | `()` | — | [src](../../../core/services/visible_stream_gate.py#L38) |
| function | `exit_visible_stream` | `()` | — | [src](../../../core/services/visible_stream_gate.py#L44) |
| function | `visible_stream` | `()` | Context manager: markér at en synlig tur er aktiv i dens levetid. Self-safe — | [src](../../../core/services/visible_stream_gate.py#L52) |

## `core/services/visible_stream_gate_wrapper.py`
_Livscyklus-gate omkring en synlig async stream._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `verified_stream_run` | `(stream, *, session_id, principal)` | Recover only the native producer's server-owned run. | [src](../../../core/services/visible_stream_gate_wrapper.py#L11) |
| function | `gate_visible_stream` | `(inner_stream)` | Hold visible-stream-gaten fra første iteration til generatorens exit. | [src](../../../core/services/visible_stream_gate_wrapper.py#L42) |

## `core/services/visible_surface_gate.py`
_Adapters binding a visible turn's surface gate to its stream payloads._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `bind_surface_gate` | `(run, turn, gate)` | Return the feed, round-flush and release-field functions for one turn. | [src](../../../core/services/visible_surface_gate.py#L5) |

## `core/services/visible_svar_dublet_taeller.py`
_Observatør: hvor ofte en besked bærer nær-identisk gentaget tekst._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_i_dag` | `()` | — | [src](../../../core/services/visible_svar_dublet_taeller.py#L93) |
| function | `_tael_i_dag` | `()` | — | [src](../../../core/services/visible_svar_dublet_taeller.py#L97) |
| function | `_rotér_hvis_stor` | `()` | — | [src](../../../core/services/visible_svar_dublet_taeller.py#L132) |
| function | `run_id_fra` | `(round_key)` | Udled run-id fra en round_key som ``visible-<run>:round:<n>``. | [src](../../../core/services/visible_svar_dublet_taeller.py#L149) |
| function | `find_gentagne` | `(blokke)` | Indekser for de tekstblokke der indgår i en nær-identisk gentagelse. | [src](../../../core/services/visible_svar_dublet_taeller.py#L161) |
| function | `noter` | `(*, round_key, blokke)` | Skriv én linje når beskeden bærer nær-identisk gentaget tekst. | [src](../../../core/services/visible_svar_dublet_taeller.py#L188) |
| function | `taelling` | `(dage=…)` | Aggregér de seneste ``dage``: berørte beskeder pr. dag og fordelingen. | [src](../../../core/services/visible_svar_dublet_taeller.py#L233) |

## `core/services/visible_synthesis_stream.py`
_Den streamede syntese, skrubbet — ét sted._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SyntesStykke` | `` | Ét renset stykke på vej til skærmen. | [src](../../../core/services/visible_synthesis_stream.py#L39) |
| class | `SyntesFacit` | `` | Den færdige, skrubbede tekst. Kommer sidst, præcis én gang. | [src](../../../core/services/visible_synthesis_stream.py#L45) |
| function | `skrubbet_syntese` | `(stroem, *, delta_klasse)` | Kør en syntese-strøm igennem `StroemSkrubber` og giv rensede stykker. | [src](../../../core/services/visible_synthesis_stream.py#L50) |

## `core/services/visible_terminal_policy.py`
_Single source of truth for visible task terminal decisions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `TerminalState` | `` | — | [src](../../../core/services/visible_terminal_policy.py#L15) |
| class | `TerminalEvidence` | `` | — | [src](../../../core/services/visible_terminal_policy.py#L24) |
| class | `TerminalDecision` | `` | — | [src](../../../core/services/visible_terminal_policy.py#L37) |
| function | `has_pending_tool_intent` | `(text)` | — | [src](../../../core/services/visible_terminal_policy.py#L52) |
| function | `is_non_retryable_recovery_reason` | `(reason)` | Reject retries for deterministic request and local-code failures. | [src](../../../core/services/visible_terminal_policy.py#L56) |
| function | `is_recoverable_exit_reason` | `(reason)` | — | [src](../../../core/services/visible_terminal_policy.py#L65) |
| function | `svar_beviser_faerdig` | `(reason)` | Er et svar fra et run med denne grund BEVIS for at opgaven er færdig? | [src](../../../core/services/visible_terminal_policy.py#L125) |
| function | `classify_terminal` | `(evidence)` | — | [src](../../../core/services/visible_terminal_policy.py#L148) |
| function | `recovery_notice` | `(reason, *, continuing=…)` | — | [src](../../../core/services/visible_terminal_policy.py#L187) |

## `core/services/visible_text_scrub.py`
_Fjern runtime'ens interne markører fra den tekst brugeren ser._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_slut_paa_note` | `(tekst, start)` | Indeks EFTER den klamme der lukker noten der begynder på `start`. | [src](../../../core/services/visible_text_scrub.py#L62) |
| function | `_foerste_markoer` | `(tekst, fra=…)` | Indeks på den tidligste interne markør fra `fra`, eller -1. | [src](../../../core/services/visible_text_scrub.py#L80) |
| function | `_fjern_tidsstempler_fra_start` | `(tekst)` | Fjern gentagne transcript-tider, men kun ved outputtets begyndelse. | [src](../../../core/services/visible_text_scrub.py#L87) |
| function | `_muligt_tidsstempel_i_start` | `(tekst)` | Sand når ``tekst`` stadig kan være en delt start på tidsformatet. | [src](../../../core/services/visible_text_scrub.py#L96) |
| function | `fjern_interne_markoerer` | `(tekst)` | Teksten uden runtime-noter, med tomme linjer ryddet op efter sig. | [src](../../../core/services/visible_text_scrub.py#L112) |
| function | `_fjern_markoerer_faerdig` | `(tekst, *, ved_start=…, sidste_tegn=…, hale_fra_note=…)` | Færdigtekst-rensning uden startfilter; bruges efter streamens start. | [src](../../../core/services/visible_text_scrub.py#L124) |
| function | `_fjern_efterstillet_tomrum` | `(tekst)` | Fjerner mellemrum foran linjeskift, men bevarer markdowns haarde | [src](../../../core/services/visible_text_scrub.py#L168) |
| function | `_splejs_tomrum` | `(foer, efter, *, ved_start, ved_slut, sidste_tegn=…)` | Ryd KUN tomrummet i sømmen hvor en intern markør blev fjernet. | [src](../../../core/services/visible_text_scrub.py#L183) |
| function | `_ryd_tomrum` | `(tekst)` | Noten stod i sit eget afsnit. Fjerner man den, står der tre tomme | [src](../../../core/services/visible_text_scrub.py#L219) |
| function | `_uden_markoerord` | `(tekst)` | Teksten med selve markoer-ordene fjernet, men indholdet bevaret. | [src](../../../core/services/visible_text_scrub.py#L227) |
| class | `StroemSkrubber` | `` | Samme fjernelse, men på en strøm hvor markøren kan være delt over flere | [src](../../../core/services/visible_text_scrub.py#L234) |
| method | `StroemSkrubber.__init__` | `(self)` | — | [src](../../../core/services/visible_text_scrub.py#L243) |
| method | `StroemSkrubber.foed` | `(self, stykke)` | Den del af `stykke` der trygt kan sendes videre nu. | [src](../../../core/services/visible_text_scrub.py#L252) |
| method | `StroemSkrubber._foed_krop` | `(self, stykke)` | Eksisterende markørfilter efter at outputtets start er afgjort. | [src](../../../core/services/visible_text_scrub.py#L271) |
| method | `StroemSkrubber.skyl` | `(self)` | Resten, når strømmen er slut. Uafsluttede noter ryger. | [src](../../../core/services/visible_text_scrub.py#L298) |
| function | `_skrub_stroem` | `(buffer, *, ved_start=…, sidste_tegn=…, hale_fra_note=…)` | Indre strømskrubber der kun rører tomrum i sømmen efter fjernede noter. | [src](../../../core/services/visible_text_scrub.py#L328) |
| function | `fjern_interne_markoerer_stroem` | `(buffer)` | (klar-til-udsendelse, hale-der-skal-holdes-tilbage). | [src](../../../core/services/visible_text_scrub.py#L392) |
| function | `_klap_tomrum_sammen` | `(tekst)` | Tre eller flere linjeskift bliver til ét afsnitsbrud. | [src](../../../core/services/visible_text_scrub.py#L410) |
| function | `_muligt_praefiks` | `(buffer)` | Den slut-stump der kunne være starten på en markør — ellers «». | [src](../../../core/services/visible_text_scrub.py#L421) |

## `core/services/visible_thinking_trace.py`
_Hvor længe tænkte han? — målt ét sted, læst ét sted._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_evict_if_needed` | `()` | Hold kortet lille. Ældste post ryger — kaldes altid under _lock. | [src](../../../core/services/visible_thinking_trace.py#L31) |
| function | `mark_start` | `(run_id)` | Første tænke-blok i turen. Senere kald ignoreres. | [src](../../../core/services/visible_thinking_trace.py#L38) |
| function | `mark_end` | `(run_id)` | Seneste tænke-blok lukkede. Sidste lukning vinder — se mark_start. | [src](../../../core/services/visible_thinking_trace.py#L54) |
| function | `take_seconds` | `(run_id)` | Varigheden i sekunder, og RYD posten. None hvis der ikke blev tænkt. | [src](../../../core/services/visible_thinking_trace.py#L66) |
| function | `peek_seconds` | `(run_id)` | Som take_seconds, men uden at rydde. Til observation/test. | [src](../../../core/services/visible_thinking_trace.py#L90) |

## `core/services/visible_tool_echo.py`
_Streaming tool-echo backstop, extracted from the v2 translator._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ToolEchoFilter` | `` | Streaming-backstop mod at modellen ekkoer rå tool-output i sit svar. | [src](../../../core/services/visible_tool_echo.py#L13) |
| method | `ToolEchoFilter.__init__` | `(self, tool_names=…)` | — | [src](../../../core/services/visible_tool_echo.py#L24) |
| method | `ToolEchoFilter._is_echo_line` | `(self, line)` | — | [src](../../../core/services/visible_tool_echo.py#L36) |
| method | `ToolEchoFilter.feed` | `(self, text)` | — | [src](../../../core/services/visible_tool_echo.py#L40) |
| method | `ToolEchoFilter.flush` | `(self)` | — | [src](../../../core/services/visible_tool_echo.py#L89) |

## `core/services/visible_tool_exec.py`
_Shared tool-exec pump for the visible run (Boy-Scout extraction, 2026-07-19)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_bruger_til_stede` | `(run)` | Er der et menneske i den anden ende af den her tur? | [src](../../../core/services/visible_tool_exec.py#L52) |
| function | `_vis_argumenter` | `(navn, args)` | Argumenterne klienten faar — plus en sti den maa HENTE billedet paa. | [src](../../../core/services/visible_tool_exec.py#L104) |
| function | `_etabler_kontekst` | `(run, tool_scope, *, local)` | Etablér identitet, scope, execution-world og load-bearing ContextVars. | [src](../../../core/services/visible_tool_exec.py#L134) |
| function | `_nulstil_kontekst` | `(tokens)` | Rul ContextVar-tokens tilbage i omvendt rækkefølge (sikker i async-gen). | [src](../../../core/services/visible_tool_exec.py#L188) |
| function | `_oploes_tc` | `(tc, parse_args)` | Opløs det egentlige værktøjsnavn og indre argumenter, inkl. `call_loaded_tool`. | [src](../../../core/services/visible_tool_exec.py#L197) |
| function | `_logisk_operation` | `(tc, *, run=…, tool_scope=…)` | Identiteten på det ARBEJDE et kald udfører — bundet til owner/workspace, | [src](../../../core/services/visible_tool_exec.py#L207) |
| function | `_operations_kontekst` | `(tc, *, run=…, tool_scope=…)` | Udled `(operation_key, scope_dict, effect_class, tool_name, idempotency_key)`. | [src](../../../core/services/visible_tool_exec.py#L215) |
| function | `_noter_disposition` | `(plan, call_id, status, reason=…)` | Én disposition pr. bestilt kald — den FØRSTE skrivning vinder. | [src](../../../core/services/visible_tool_exec.py#L298) |
| class | `_RoundExecPlan` | `` | Rundeejet execution-plan med fremadgående faser og præcis én disposition pr. kald. | [src](../../../core/services/visible_tool_exec.py#L316) |
| method | `_RoundExecPlan.__init__` | `(self, *, run_id, round_key, existing=…)` | — | [src](../../../core/services/visible_tool_exec.py#L324) |
| method | `_RoundExecPlan.bind_operation` | `(self, call_id, op_key)` | — | [src](../../../core/services/visible_tool_exec.py#L349) |
| method | `_RoundExecPlan.registrer` | `(self, tc, idx)` | Tildel stabil identitet og registrér kaldet én gang ved rundens fødsel. | [src](../../../core/services/visible_tool_exec.py#L354) |
| method | `_RoundExecPlan.fremryk` | `(self, call_id, fase)` | Fremryk fase — kun fremad, aldrig baglæns. | [src](../../../core/services/visible_tool_exec.py#L374) |
| method | `_RoundExecPlan.er_dispatchet` | `(self, call_id)` | — | [src](../../../core/services/visible_tool_exec.py#L385) |
| method | `_RoundExecPlan.har_disposition` | `(self, call_id)` | — | [src](../../../core/services/visible_tool_exec.py#L389) |
| method | `_RoundExecPlan.saet_disposition` | `(self, call_id, status, reason=…, *, result=…)` | Skriv disposition én gang (første skrivning vinder) og gem resultat. | [src](../../../core/services/visible_tool_exec.py#L392) |
| method | `_RoundExecPlan._syntetisk_resultat` | `(self, cid, status, reason, parse_args)` | — | [src](../../../core/services/visible_tool_exec.py#L407) |
| method | `_RoundExecPlan.luk` | `(self, parse_args)` | Luk planen: verificér at hvert bestilt ID har præcis én disposition og ét resultat. | [src](../../../core/services/visible_tool_exec.py#L482) |
| function | `run_tool_batch` | `(tool_calls, *, run, loop, tool_scope, step_counter, heartbeat_interval_s, heartbeat_phase, out, heartbeat_extra=…, exec_start=…, er_afbrudt=…, _dybde=…, round_key=…, _exec_plan=…)` | Announce → execute → heartbeat pump for one tool batch. | [src](../../../core/services/visible_tool_exec.py#L539) |

## `core/services/visible_tool_labels.py`
_Human-readable labels and short hints for visible tool activity._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_bash_hint` | `(cmd)` | Hvad kommandoen egentlig GØR — ikke dens første ord. | [src](../../../core/services/visible_tool_labels.py#L150) |
| function | `_hoved_og_genstand` | `(ord_)` | «grep tool_calls» — kommandoen og det den blev kørt på. | [src](../../../core/services/visible_tool_labels.py#L207) |
| function | `_tool_hint` | `(tool_name, arguments=…)` | Emnet for ét kald — HVAD det handler om, uden label foran. | [src](../../../core/services/visible_tool_labels.py#L233) |
| function | `_tool_label` | `(tool_name, arguments=…)` | — | [src](../../../core/services/visible_tool_labels.py#L280) |
| function | `_reserveetiket` | `(name)` | Læsbar reserve for nye værktøjer; aldrig rå snake_case i UI'et. | [src](../../../core/services/visible_tool_labels.py#L334) |

## `core/services/visible_turn_accumulator.py`
_Turens content-blokke, samlet i den rækkefølge de faktisk opstod._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_markoer_flader` | `(chunk, degradations)` | Én post pr. degraderingsmarkør i ``chunk``: gatens identitet ved den plads. | [src](../../../core/services/visible_turn_accumulator.py#L29) |
| function | `_ny_kilder` | `()` | Én tom `Kilder` — importeret lokalt saa modulet ikke laaser sig fast. | [src](../../../core/services/visible_turn_accumulator.py#L42) |
| class | `TurnAccumulator` | `` | Samler tekst-segmenter, værktøjskald og deres rækkefølge for én tur. | [src](../../../core/services/visible_turn_accumulator.py#L50) |
| method | `TurnAccumulator.add_delivery_text` | `(self, chunk, degradations=…)` | Føj til terminal levering og bind dens eventuelle markører. | [src](../../../core/services/visible_turn_accumulator.py#L128) |
| method | `TurnAccumulator.arbejds_tekstblokke` | `(self)` | De levende arbejds-tekstblokke (content-protokol), til reparation på stedet. | [src](../../../core/services/visible_turn_accumulator.py#L138) |
| method | `TurnAccumulator.tekst_blok_id` | `(self)` | Identiteten på den tekstblok næste tekst lander i; '' uden content-protokol. | [src](../../../core/services/visible_turn_accumulator.py#L145) |
| method | `TurnAccumulator.begin_round` | `(self, key)` | Fødsel af en runde. Idempotent: en kendt runde returnerer False og flytter intet. | [src](../../../core/services/visible_turn_accumulator.py#L149) |
| method | `TurnAccumulator._content` | `(self)` | — | [src](../../../core/services/visible_turn_accumulator.py#L163) |
| method | `TurnAccumulator.add_text` | `(self, chunk, degradations=…)` | Læg tekst i det ÅBNE segment, eller åbn et nyt. | [src](../../../core/services/visible_turn_accumulator.py#L171) |
| method | `TurnAccumulator.stamp_closing_boundary` | `(self)` | Stempl det bekræftede svar som terminal grænse (se projektionens metode). | [src](../../../core/services/visible_turn_accumulator.py#L190) |
| method | `TurnAccumulator.mark_forced_round` | `(self)` | Et værn tvang endnu en runde — tekst indtil her var et afvist løfte. | [src](../../../core/services/visible_turn_accumulator.py#L195) |
| method | `TurnAccumulator.mark_round_partial` | `(self)` | Husk hvor rundens forsøg begynder, så et retry kan kassere det (C11). | [src](../../../core/services/visible_turn_accumulator.py#L200) |
| method | `TurnAccumulator.discard_round_partial` | `(self)` | Kassér det det fejlede forsøg har streamet; ingen effekt uden et mærke. | [src](../../../core/services/visible_turn_accumulator.py#L209) |
| method | `TurnAccumulator.declared_closing_answer` | `(self, reject=…)` | Se ``WorkContentProjection.declared_closing_answer``; tom uden content-protokol. | [src](../../../core/services/visible_turn_accumulator.py#L223) |
| method | `TurnAccumulator.toolless_closing_answer` | `(self, reject=…)` | Se ``WorkContentProjection.toolless_closing_answer``; tom uden content-protokol. | [src](../../../core/services/visible_turn_accumulator.py#L229) |
| method | `TurnAccumulator.close_segment` | `(self)` | — | [src](../../../core/services/visible_turn_accumulator.py#L235) |
| method | `TurnAccumulator.note_text` | `(self)` | — | [src](../../../core/services/visible_turn_accumulator.py#L239) |
| method | `TurnAccumulator.note_tool` | `(self, call=…)` | — | [src](../../../core/services/visible_turn_accumulator.py#L243) |
| method | `TurnAccumulator._luk_tanketid` | `(self)` | En tanke varer til det NÆSTE begynder — ikke til dens sidste token. | [src](../../../core/services/visible_turn_accumulator.py#L249) |
| method | `TurnAccumulator.add_tools` | `(self, tool_calls, results, *, forced=…)` | Optag et batch af kald og deres resultater. Kaster ALDRIG. | [src](../../../core/services/visible_turn_accumulator.py#L263) |
| method | `TurnAccumulator.registrer_citationer` | `(self, fundet)` | Saml filterets fund i turen. Kaster ALDRIG. | [src](../../../core/services/visible_turn_accumulator.py#L375) |
| method | `TurnAccumulator.registrer_web_kilder` | `(self, tool_name, result)` | Registrér web-kilder fra ét tool-resultat. Kaster ALDRIG. | [src](../../../core/services/visible_turn_accumulator.py#L394) |
| method | `TurnAccumulator.add_thinking` | `(self, chunk)` | Læg reasoning i det ÅBNE tanke-segment, eller åbn et nyt. | [src](../../../core/services/visible_turn_accumulator.py#L423) |
| method | `TurnAccumulator.close_thinking` | `(self)` | — | [src](../../../core/services/visible_turn_accumulator.py#L481) |
| method | `TurnAccumulator._nu` | `(self)` | — | [src](../../../core/services/visible_turn_accumulator.py#L484) |
| method | `TurnAccumulator.thinking_seconds` | `(self)` | Sekunder pr. tanke-segment; None hvor der ikke blev maalt noget. | [src](../../../core/services/visible_turn_accumulator.py#L490) |
| method | `TurnAccumulator.add_round_label` | `(self, etik)` | Gem en runde-etiket som den blok Claude Desktop selv gemmer. | [src](../../../core/services/visible_turn_accumulator.py#L503) |
| method | `TurnAccumulator.build_blocks` | `(self, text)` | Den kanoniske blok-liste for turen. | [src](../../../core/services/visible_turn_accumulator.py#L533) |
| function | `_med_etiketter_foer_svaret` | `(blokke, etiketter)` | Læg etiketterne ind lige før den sidste tekstblok. | [src](../../../core/services/visible_turn_accumulator.py#L623) |
| function | `_med_interne_kald_foer_svaret` | `(blokke, *, forced_ids=…)` | Flyt INTERNE bogførings-kald op FØR svaret, så svaret står sidst. | [src](../../../core/services/visible_turn_accumulator.py#L642) |
| function | `coerce_tool_input` | `(raw)` | Normalisér tool-input til et DICT. | [src](../../../core/services/visible_turn_accumulator.py#L758) |

## `core/services/visible_turn_blocks.py`
_Den kanoniske content-blok-array for en assistent-tur (spec §4)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tool_label` | `(tool_name, arguments=…)` | Narrationen for ét værktøjskald — samme tekst som live-visningen brugte. | [src](../../../core/services/visible_turn_blocks.py#L31) |
| function | `_tool_hint` | `(tool_name, arguments=…)` | Emnet alene — «git status», «raekkeModel.ts», uden label foran. | [src](../../../core/services/visible_turn_blocks.py#L42) |
| function | `_build_progress_blocks` | `(tool_calls, tool_results)` | Byg det FLADE progress-spor for en tur (spec §5). | [src](../../../core/services/visible_turn_blocks.py#L54) |
| function | `_tanke_blok` | `(par)` | Én tanke-blok. Halen er nok: klienten viser den foldet ud, og en hel | [src](../../../core/services/visible_turn_blocks.py#L108) |
| function | `_mark_text_phases` | `(blocks)` | Gem den autoritative chat-lane på hver tekstblok. | [src](../../../core/services/visible_turn_blocks.py#L124) |
| function | `_build_turn_blocks` | `(*, text, tool_calls, tool_results, interleave=…, text_segments=…, thinking_segments=…, thinking_seconds=…, text_segment_keys=…, thinking_segment_keys=…)` | Byg den kanoniske content-blok-array for en assistant-tur (spec §4). | [src](../../../core/services/visible_turn_blocks.py#L166) |

## `core/services/visible_work_settlement.py`
_Reconcile work projections from terminal parent runs in the same transaction._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `settle_terminal_work` | `(conn, *, run_id=…)` | Settle only nonterminal projections; preserve existing completion timestamps. | [src](../../../core/services/visible_work_settlement.py#L5) |

## `core/services/visible_work_surfaces.py`
_Visible-work-flader: skrivebeskyttede projektioner af hvad den synlige lane laver._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_vr` | `()` | — | [src](../../../core/services/visible_work_surfaces.py#L15) |
| function | `get_visible_work` | `()` | — | [src](../../../core/services/visible_work_surfaces.py#L21) |
| function | `get_visible_work_surface` | `()` | — | [src](../../../core/services/visible_work_surfaces.py#L61) |
| function | `get_visible_selected_work_surface` | `()` | — | [src](../../../core/services/visible_work_surfaces.py#L88) |
| function | `get_visible_selected_work_item` | `()` | — | [src](../../../core/services/visible_work_surfaces.py#L119) |
| function | `get_visible_selected_work_note` | `()` | — | [src](../../../core/services/visible_work_surfaces.py#L171) |

## `core/services/vision_backend.py`
_Hvilke øjne bruger han? — valg af vision-model (2026-09-05)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `model_can_see` | `(model)` | Kan DENNE model selv se et billede? | [src](../../../core/services/vision_backend.py#L86) |
| function | `active_visible_target` | `()` | (provider, model) for den synlige tur der koerer lige nu — ("","") hvis ingen. | [src](../../../core/services/vision_backend.py#L99) |
| function | `resolve_vision_target` | `(*, force_config=…)` | (provider, model, kilde) for syns-vaerktoejerne lige nu. | [src](../../../core/services/vision_backend.py#L111) |
| function | `resolve_vision_provider` | `(model)` | `"ollama"` eller `"deepseek"`. Eksplicit konfig vinder over gættet. | [src](../../../core/services/vision_backend.py#L131) |
| function | `describe_via_deepseek` | `(image_b64, *, model, prompt, run_id=…)` | Send billedet til DeepSeeks vision-model og returnér svaret. | [src](../../../core/services/vision_backend.py#L147) |
| function | `_record_cost` | `(usage, *, model, run_id)` | — | [src](../../../core/services/vision_backend.py#L197) |
| function | `describe` | `(image_bytes=…, *, image_b64=…, model, prompt, run_id=…, provider=…)` | Beskriv/besvar et billede med den valgte backend. | [src](../../../core/services/vision_backend.py#L220) |
| function | `build_vision_backend_surface` | `()` | — | [src](../../../core/services/vision_backend.py#L243) |

## `core/services/vision_preview.py`
_Hvilket billede må en klient hente — og hvad gør vi når svaret er «ingen»?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ligger_under` | `(sti, rod)` | — | [src](../../../core/services/vision_preview.py#L75) |
| function | `maa_vises` | `(sti)` | Den opløste sti hvis den må vises — ellers None. | [src](../../../core/services/vision_preview.py#L83) |
| function | `_kopinavn` | `(fuld)` | Et navn udledt af filen selv, så samme billede giver samme kopi. | [src](../../../core/services/vision_preview.py#L109) |
| function | `visnings_sti` | `(sti)` | Den sti en klient kan HENTE billedet på. Tom streng hvis ingen findes. | [src](../../../core/services/vision_preview.py#L120) |

## `core/services/visual_memory.py`
_Visual memory — webcam snapshots beskrevet af vision-model._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_frame_hash` | `(image_b64)` | Stable SHA-256 identity for the decoded image bytes. | [src](../../../core/services/visual_memory.py#L47) |
| function | `_compare_suffix` | `(previous_desc, time_ago_label)` | Mandatory instruction: always describe what has changed. | [src](../../../core/services/visual_memory.py#L104) |
| function | `_ollama_base_url` | `()` | Pull Ollama base URL from provider_router.json (falls back to localhost). | [src](../../../core/services/visual_memory.py#L117) |
| function | `tick_visual_memory_daemon` | `()` | Capture webcam snapshot and describe it via vision model. | [src](../../../core/services/visual_memory.py#L137) |
| function | `get_visual_memories` | `(*, limit=…)` | Return most recent visual memory records (newest first). | [src](../../../core/services/visual_memory.py#L234) |
| function | `get_latest_visual_memory_for_prompt` | `()` | Return the most recent visual memory as a quiet prompt hint. | [src](../../../core/services/visual_memory.py#L241) |
| function | `_coarse_age_label` | `(minutes_ago)` | Bucket minutes-since into coarse labels so prompt cache stays stable. | [src](../../../core/services/visual_memory.py#L284) |
| function | `look_around_now` | `(*, where=…, prompt_override=…, arkiver=…)` | On-demand capture — Jarvis chooses to look. Bypasses cadence-limit. | [src](../../../core/services/visual_memory.py#L309) |
| function | `build_visual_memory_surface` | `()` | MC observability surface. | [src](../../../core/services/visual_memory.py#L422) |
| function | `_billede_er_doedt` | `(image_b64)` | Bærer billedet information — eller er det en død flade? | [src](../../../core/services/visual_memory.py#L461) |
| function | `_fold` | `(text)` | Sammenlign navne uden at snuble over æøå, store bogstaver og bindestreger. | [src](../../../core/services/visual_memory.py#L554) |
| function | `known_cameras` | `()` | Alle kendte kameraer — config vinder over det indbyggede kort. | [src](../../../core/services/visual_memory.py#L567) |
| function | `default_camera` | `()` | Nøglen på det kamera der bruges når ingen har sagt hvor der skal kigges. | [src](../../../core/services/visual_memory.py#L581) |
| function | `resolve_camera` | `(where=…)` | Slå et menneskeligt stednavn op. Tom streng giver standardkameraet. | [src](../../../core/services/visual_memory.py#L602) |
| function | `capture_from_camera` | `(where=…)` | Hent et billede. Returnerer (base64-jpeg, kamera-nøgle, læsbart navn). | [src](../../../core/services/visual_memory.py#L646) |
| function | `describe_cameras` | `()` | Én linje pr. kamera — til værktøjsbeskrivelser og prompten. | [src](../../../core/services/visual_memory.py#L661) |
| function | `_capture_image` | `(where=…)` | Hent et billede fra et navngivet kamera. Returnerer (base64-jpeg, kameranavn). | [src](../../../core/services/visual_memory.py#L675) |
| function | `_capture_source` | `()` | Return 'ha_camera' or 'webcam' based on runtime config. | [src](../../../core/services/visual_memory.py#L696) |
| function | `_ha_camera_entity` | `()` | Return HA camera entity_id from runtime config. | [src](../../../core/services/visual_memory.py#L702) |
| function | `_capture_ha_camera` | `(entity_id=…)` | Fetch snapshot from Home Assistant camera and return as base64 JPEG string. | [src](../../../core/services/visual_memory.py#L708) |
| function | `_capture_webcam` | `(device_index=…)` | Capture one frame from webcam and return as base64 JPEG string. | [src](../../../core/services/visual_memory.py#L744) |
| function | `_describe_image` | `(image_b64, *, model, provider, prompt=…, previous=…)` | Send image to vision model and return description. | [src](../../../core/services/visual_memory.py#L769) |
| function | `_previous_time_label` | `(captured_at)` | — | [src](../../../core/services/visual_memory.py#L791) |
| function | `_build_prompt` | `(previous=…, prompt_index=…)` | Assemble the full vision prompt: prefix + rotating focus + optional compare. | [src](../../../core/services/visual_memory.py#L806) |
| function | `_describe_via_ollama` | `(image_b64, *, model, prompt=…, previous=…)` | Call Ollama generate API with image payload. | [src](../../../core/services/visual_memory.py#L828) |
| function | `_load_records` | `()` | — | [src](../../../core/services/visual_memory.py#L924) |
| function | `_prune_old_records` | `()` | — | [src](../../../core/services/visual_memory.py#L931) |
| function | `_vision_model` | `(*, force_config=…)` | Return (model_name, provider) — den valgte model vinder over config. | [src](../../../core/services/visual_memory.py#L939) |
| function | `_enabled` | `()` | — | [src](../../../core/services/visual_memory.py#L985) |
| function | `_archive_sensory` | `(description, *, metadata)` | Mirror every visual memory into Sansernes Arkiv. | [src](../../../core/services/visual_memory.py#L990) |

## `core/services/voice_anchor.py`
_Voice anchor — combined static seed + auto-refreshed external exemplars._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `read_voice_anchor` | `()` | Return concatenated VOICE.md + VOICE_RECENT.md, or empty string. | [src](../../../core/services/voice_anchor.py#L20) |

## `core/services/voice_curator.py`
_Voice curator — refresh VOICE_RECENT.md from EXTERNAL output only._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `refresh_voice_recent` | `()` | Rebuild workspace/VOICE_RECENT.md from external output. | [src](../../../core/services/voice_curator.py#L35) |
| function | `_pick_diverse` | `(*, chat, chronicle, journals)` | Pick up to _TARGET_TOTAL exemplars, max _MAX_PER_SOURCE per source. | [src](../../../core/services/voice_curator.py#L66) |
| function | `_format_recent` | `(exemplars)` | Render exemplars as a markdown blob for VOICE_RECENT.md. | [src](../../../core/services/voice_curator.py#L97) |
| function | `_fetch_chat_exemplars` | `(*, limit)` | Pull recent assistant replies from chat_messages (all sessions). | [src](../../../core/services/voice_curator.py#L113) |
| function | `_fetch_chronicle_exemplars` | `(*, limit)` | Pull recent chronicle narratives as voice exemplars. | [src](../../../core/services/voice_curator.py#L151) |
| function | `_fetch_journal_exemplars` | `(*, limit)` | Pull recent journal entry bodies as voice exemplars. | [src](../../../core/services/voice_curator.py#L172) |
| function | `_strip_frontmatter` | `(text)` | Drop a leading `---\n...\n---\n` YAML block if present. | [src](../../../core/services/voice_curator.py#L205) |

## `core/services/voice_daemon.py`
_Voice daemon — runs the Hey Jarvis voice loop as a background thread._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_voice_enabled` | `()` | Check if voice is enabled via config or env. | [src](../../../core/services/voice_daemon.py#L24) |
| function | `_run_loop` | `()` | Supervisor thread: start worker, restart on crash until stopped. | [src](../../../core/services/voice_daemon.py#L30) |
| function | `start_voice_daemon` | `()` | — | [src](../../../core/services/voice_daemon.py#L60) |
| function | `stop_voice_daemon` | `()` | — | [src](../../../core/services/voice_daemon.py#L73) |
| function | `build_voice_daemon_surface` | `()` | Mission Control surface — read-only meta-projection. | [src](../../../core/services/voice_daemon.py#L84) |

## `core/services/wake_gateway.py`
_Canonical inbox registration: verified source occurrence, exact home, no starts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `maa_vaekke_chat` | `(kilde)` | Closed policy; actual admission also requires verified exact binding. | [src](../../../core/services/wake_gateway.py#L20) |
| function | `_kvittering` | `(status, grund, **ekstra)` | — | [src](../../../core/services/wake_gateway.py#L35) |
| function | `vaekning_kilde_id` | `(sag)` | Stabil post-nøgle for en sag. Tom streng hvis sagen er tom. | [src](../../../core/services/wake_gateway.py#L39) |
| function | `wakeup_id_fra_vaekning` | `(kilde_id)` | Wakeup-id'et bag en `vaekning`-post, eller tom streng. | [src](../../../core/services/wake_gateway.py#L50) |
| function | `_bruger` | `()` | — | [src](../../../core/services/wake_gateway.py#L69) |
| function | `anmod_om_vaekning` | `(*, kilde, sag, tekst, bruger_id=…, session_id=…, importance=…, task_id=…, permission_session=…, origin=…, max_tool_calls=…, max_seconds=…, tool_scope=…, source_kind=…, source_id=…, occurrence_id=…)` | Register a source occurrence. Missing verified authority parks, never guesses. | [src](../../../core/services/wake_gateway.py#L76) |

## `core/services/wakeup_dispatcher.py`
_Wakeup dispatcher — autonomous fire of self-wakeups._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_bruger_skrev_for_nylig` | `(session_id)` | Skrev brugeren inden for karantænen? Self-safe → False ved enhver fejl. | [src](../../../core/services/wakeup_dispatcher.py#L64) |
| function | `_jarvis_skrev_for_nylig` | `(session_id)` | Skrev JEG inden for karantænen? Self-safe → False ved enhver fejl. | [src](../../../core/services/wakeup_dispatcher.py#L71) |
| function | `_nylig_rolle_i_session` | `(session_id, *, rolle, vindue_s)` | Findes der en besked fra `rolle` yngre end `vindue_s`? Self-safe. | [src](../../../core/services/wakeup_dispatcher.py#L84) |
| function | `_active_turn_blocks` | `(session_id, *, karantaene=…)` | Returnér en skip-årsag hvis en FERSK visible-tur kører i sessionen. | [src](../../../core/services/wakeup_dispatcher.py#L118) |
| function | `pick_wakeup_run_target` | `(*, channel, record_session, app_resolver, owner_resolver, is_external, allow_guess=…)` | Resolve exact bound Chat/Code home only; never guess or wake externally. | [src](../../../core/services/wakeup_dispatcher.py#L241) |
| function | `_udloes_heartbeat_tick` | `()` | Kør heartbeat-tick'et UDEN for dispatchens kritiske sti (12/11-2026). | [src](../../../core/services/wakeup_dispatcher.py#L291) |
| function | `_resolve_bound_discord_recipient` | `(owner_id)` | Resolve a Discord recipient strictly for `owner_id`; never global owner. | [src](../../../core/services/wakeup_dispatcher.py#L316) |
| function | `_deliver_due_notification` | `(*, wid, prompt, reason, wakeup_channel, delivery_only, scope, booking_role)` | Deliver due notification strictly to the bound principal/home or verified external target. | [src](../../../core/services/wakeup_dispatcher.py#L336) |
| function | `dispatch_due_wakeups` | `()` | Gateway-only handoff of due wakeups; never marks accepted/dispatched/consumed. | [src](../../../core/services/wakeup_dispatcher.py#L453) |
| function | `_exec_dispatch_due_wakeups` | `(args)` | — | [src](../../../core/services/wakeup_dispatcher.py#L648) |

## `core/services/wakeup_staleness.py`
_Mærk en fyret vækning: hvad er der sket siden den blev booket?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_dansk` | `(vaerdi)` | ISO-streng → «15/11 17:44» i dansk tid. Tom streng hvis ulæselig. | [src](../../../core/services/wakeup_staleness.py#L51) |
| function | `_alder_tekst` | `(minutter)` | — | [src](../../../core/services/wakeup_staleness.py#L66) |
| function | `_side_opgave_fakta` | `(record)` | Er den side-opgave posten peger på blevet lukket siden? Ellers ``None``. | [src](../../../core/services/wakeup_staleness.py#L75) |
| function | `_senere_post_fakta` | `(record)` | Findes der en SENERE post om samme sag der allerede er afviklet? | [src](../../../core/services/wakeup_staleness.py#L98) |
| function | `_samtale_fakta` | `(record)` | Hvor mange ture er der afsluttet i samtalen siden posten blev booket? | [src](../../../core/services/wakeup_staleness.py#L137) |
| function | `maerk` | `(record, *, nu=…)` | Fakta om hvad der er sket siden posten blev booket — eller ``None``. | [src](../../../core/services/wakeup_staleness.py#L169) |

## `core/services/wakeup_ticker.py`
_Dedikeret vækker-tråd: fyr forfaldne vækninger inden for sekunder (12/11-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Tik` | `` | Resultatet af ét tik: hvor længe der ventes, og hvad næste tik skal huske. | [src](../../../core/services/wakeup_ticker.py#L49) |
| function | `tik` | `(forfaldne, dispatch, *, forrige)` | Ét tik, uden tråd og ur — så det kan testes direkte. | [src](../../../core/services/wakeup_ticker.py#L56) |
| function | `_loop` | `()` | — | [src](../../../core/services/wakeup_ticker.py#L81) |
| function | `start_wakeup_ticker` | `()` | Start tråden. Idempotent: kører den allerede, returneres `True` uden en ny. | [src](../../../core/services/wakeup_ticker.py#L92) |
| function | `stop_wakeup_ticker` | `()` | — | [src](../../../core/services/wakeup_ticker.py#L105) |

## `core/services/wall_guard.py`
_Observerende vagt: opdager en «mur» — flere pointer i én prosablok._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_prosablokke` | `(text)` | Del teksten i blokke og kast kode, tabeller, lister og native-JSON væk. | [src](../../../core/services/wall_guard.py#L42) |
| function | `find_walls` | `(text)` | Returnér de prosablokke der ser ud som en mur. Tom liste = intet fundet. | [src](../../../core/services/wall_guard.py#L65) |
| function | `observe` | `(text, *, run_id=…)` | Mål uden at røre teksten. Skriver en central-hændelse ved fund. | [src](../../../core/services/wall_guard.py#L86) |

## `core/services/web_push_gateway.py`
_Web-push via VAPID — fjerde udgang på push-stakken (side-67aea8c5b6)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_key` | `(name)` | Læs en VAPID-nøgle fra runtime.json. Tom streng hvis den ikke findes. | [src](../../../core/services/web_push_gateway.py#L20) |
| function | `vapid_public_key` | `()` | Den offentlige VAPID-nøgle — gives til klienten ved abonnement. | [src](../../../core/services/web_push_gateway.py#L32) |
| function | `_der_key` | `(raw)` | PEM → base64-DER uden headers. | [src](../../../core/services/web_push_gateway.py#L37) |
| function | `send` | `(subscription, data)` | Send én web-push. Returnerer ``(ok, årsag)``. | [src](../../../core/services/web_push_gateway.py#L57) |

## `core/services/web_push_subscriptions.py`
_Per-bruger web-push-abonnementer (VAPID). Egen tabel — rører ikke db.py._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_table` | `()` | — | [src](../../../core/services/web_push_subscriptions.py#L18) |
| function | `save` | `(user_id, endpoint, p256dh, auth)` | — | [src](../../../core/services/web_push_subscriptions.py#L38) |
| function | `list_for_user` | `(user_id)` | Alle abonnementer for brugeren som ``[{endpoint, p256dh, auth}]``. | [src](../../../core/services/web_push_subscriptions.py#L57) |
| function | `delete` | `(endpoint)` | — | [src](../../../core/services/web_push_subscriptions.py#L72) |

## `core/services/weekly_manifest.py`
_Weekly manifest — Jarvis' running self-reflection._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_weekly_manifest_path` | `()` | — | [src](../../../core/services/weekly_manifest.py#L32) |
| function | `_gather_context` | `()` | Pull recent self-state to ground the reflection. | [src](../../../core/services/weekly_manifest.py#L36) |
| function | `_build_prompt` | `(ctx)` | — | [src](../../../core/services/weekly_manifest.py#L58) |
| function | `build_weekly_manifest` | `()` | Generate weekly manifest, write to WEEKLY_MANIFEST.md, return summary. | [src](../../../core/services/weekly_manifest.py#L73) |

## `core/services/weighted_slot_health.py`
_Quota and adaptive health calculations for cheap-lane candidates._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_account_block_key` | `(provider, auth_profile)` | — | [src](../../../core/services/weighted_slot_health.py#L13) |
| function | `record_account_block` | `(provider, auth_profile, code, retry_after_seconds)` | Pause every model on a profile when the provider rejects that account. | [src](../../../core/services/weighted_slot_health.py#L17) |
| function | `clear_account_block` | `(provider, auth_profile)` | A real success proves that the account can be used again. | [src](../../../core/services/weighted_slot_health.py#L32) |
| function | `_account_block_record` | `(provider, auth_profile)` | — | [src](../../../core/services/weighted_slot_health.py#L39) |
| function | `_account_block_until` | `(provider, auth_profile)` | — | [src](../../../core/services/weighted_slot_health.py#L46) |
| function | `active_account_block` | `(provider, auth_profile, now_epoch)` | Return the active account cooldown and its cause for telemetry. | [src](../../../core/services/weighted_slot_health.py#L50) |
| function | `account_block_active` | `(provider, auth_profile, now_epoch)` | Whether this provider account is in its temporary shared cooldown. | [src](../../../core/services/weighted_slot_health.py#L64) |
| function | `quota_snapshot` | `(candidate, *, get_state, count_invocations, decode_metadata, cache_prefix, cache_ttl_seconds, reset_hours)` | — | [src](../../../core/services/weighted_slot_health.py#L69) |
| function | `adaptive_snapshot` | `(candidate, *, state, get_state, decode_metadata)` | — | [src](../../../core/services/weighted_slot_health.py#L145) |
| function | `latency_rank_multiplier` | `(avg_latency_ms, success_count)` | Bias small cheap tasks toward proven fast models without excluding slow ones. | [src](../../../core/services/weighted_slot_health.py#L193) |
| function | `decode_state_metadata` | `(state)` | — | [src](../../../core/services/weighted_slot_health.py#L200) |
| function | `rolling_average` | `(*, current_avg, current_count, new_value)` | — | [src](../../../core/services/weighted_slot_health.py#L211) |
| function | `normalize_probe_text` | `(value)` | — | [src](../../../core/services/weighted_slot_health.py#L217) |
| function | `smoke_quality_score` | `(*, expected, actual)` | — | [src](../../../core/services/weighted_slot_health.py#L222) |

## `core/services/widget_dokument.py`
_Pak model-skrevet HTML med en restriktiv CSP til en klient-sandkasse._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `maerke` | `(titel=…)` | — | [src](../../../core/services/widget_dokument.py#L78) |
| class | `WidgetFejl` | `` | En HTML vi ikke vil pakke. Beskeden gaar tilbage til Jarvis. | [src](../../../core/services/widget_dokument.py#L86) |
| function | `_palet_css` | `()` | — | [src](../../../core/services/widget_dokument.py#L119) |
| function | `er_vores_pakning` | `(dokument)` | Sandt kun for et dokument der begynder med serverens eget hoved + CSP. | [src](../../../core/services/widget_dokument.py#L164) |
| function | `_data_tag` | `(data)` | Autoritative data som DATA — ikke som tekst i eksekverbar HTML. | [src](../../../core/services/widget_dokument.py#L169) |
| function | `_live_js` | `(kilde, stale_efter_ms, instans=…)` | — | [src](../../../core/services/widget_dokument.py#L216) |
| function | `_live_tag` | `(live)` | Deskriptoren klienten laeser for at aabne den autoriserede forbindelse. | [src](../../../core/services/widget_dokument.py#L220) |
| function | `pak` | `(html, *, titel=…, luft=…, data=…, live=…)` | Model-HTML → et komplet dokument med CSP, klar til en sandkasse. | [src](../../../core/services/widget_dokument.py#L337) |

## `core/services/widget_live_authority.py`
_Server-owned widget/live binding for the opt-in owner-only pilot._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `enabled` | `()` | — | [src](../../../core/services/widget_live_authority.py#L8) |
| function | `_schema` | `(conn)` | — | [src](../../../core/services/widget_live_authority.py#L21) |
| function | `register` | `(instance, source, attachment, session, workspace)` | — | [src](../../../core/services/widget_live_authority.py#L36) |
| function | `authorize` | `(credential, principal, workspace, instance, source, attachment)` | Revalidate bearer, current account, attachment and session at every read. | [src](../../../core/services/widget_live_authority.py#L50) |
| function | `acquire` | `(principal, *, capacity, per_principal)` | Reserve one short-lived cross-worker stream slot in SQLite. | [src](../../../core/services/widget_live_authority.py#L87) |
| function | `renew` | `(ticket)` | — | [src](../../../core/services/widget_live_authority.py#L113) |
| function | `release` | `(ticket)` | — | [src](../../../core/services/widget_live_authority.py#L126) |

## `core/services/witness_signal_tracking.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_witness_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/witness_signal_tracking.py#L29) |
| function | `refresh_runtime_witness_signal_statuses` | `()` | — | [src](../../../core/services/witness_signal_tracking.py#L51) |
| function | `build_runtime_witness_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/witness_signal_tracking.py#L120) |
| function | `_extract_witness_candidates` | `(*, run_id)` | — | [src](../../../core/services/witness_signal_tracking.py#L156) |
| function | `_persist_witness_signals` | `(*, signals, session_id, run_id)` | — | [src](../../../core/services/witness_signal_tracking.py#L254) |
| function | `_build_candidate` | `(*, domain_key, signal_type, title, summary, rationale, status_reason, source_items, self_narrative, meaning, temperament, relation_continuity)` | — | [src](../../../core/services/witness_signal_tracking.py#L323) |
| function | `_focus_domain_key` | `(canonical_key)` | — | [src](../../../core/services/witness_signal_tracking.py#L456) |
| function | `_goal_domain_key` | `(canonical_key)` | — | [src](../../../core/services/witness_signal_tracking.py#L468) |
| function | `_reflection_domain_key` | `(canonical_key)` | — | [src](../../../core/services/witness_signal_tracking.py#L472) |
| function | `_temporal_domain_key` | `(canonical_key)` | — | [src](../../../core/services/witness_signal_tracking.py#L477) |
| function | `_domain_title` | `(domain_key)` | — | [src](../../../core/services/witness_signal_tracking.py#L482) |
| function | `_merge_fragments` | `(*values)` | — | [src](../../../core/services/witness_signal_tracking.py#L487) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/witness_signal_tracking.py#L496) |
| function | `_latest_self_narrative_continuity` | `(*, run_id, domain_key)` | — | [src](../../../core/services/witness_signal_tracking.py#L569) |
| function | `_latest_meaning_significance` | `(*, run_id, domain_key)` | — | [src](../../../core/services/witness_signal_tracking.py#L577) |
| function | `_latest_temperament_tendency` | `(*, run_id, domain_key)` | — | [src](../../../core/services/witness_signal_tracking.py#L585) |
| function | `_latest_relation_continuity` | `(*, run_id, domain_key)` | — | [src](../../../core/services/witness_signal_tracking.py#L593) |
| function | `_latest_signal_for_domain` | `(items, *, run_id, domain_key)` | — | [src](../../../core/services/witness_signal_tracking.py#L601) |
| function | `_focus_from_canonical_key` | `(canonical_key)` | — | [src](../../../core/services/witness_signal_tracking.py#L618) |
| function | `_witness_domain_key` | `(canonical_key)` | — | [src](../../../core/services/witness_signal_tracking.py#L623) |
| function | `_derive_becoming_direction` | `(*, signal_type, self_narrative, meaning, temperament, relation_continuity)` | — | [src](../../../core/services/witness_signal_tracking.py#L628) |
| function | `_derive_becoming_weight` | `(*, self_narrative, meaning, temperament, relation_continuity)` | — | [src](../../../core/services/witness_signal_tracking.py#L657) |
| function | `_derive_maturation_hint` | `(*, signal_type, self_narrative, temperament, relation_continuity)` | — | [src](../../../core/services/witness_signal_tracking.py#L677) |
| function | `_derive_maturation_state` | `(*, signal_type, status, becoming_direction, becoming_weight, maturation_hint)` | — | [src](../../../core/services/witness_signal_tracking.py#L698) |
| function | `_derive_maturation_marker` | `(*, maturation_state, maturation_hint)` | — | [src](../../../core/services/witness_signal_tracking.py#L719) |
| function | `_derive_persistence_state` | `(*, status, becoming_direction, maturation_state, support_count, session_count)` | — | [src](../../../core/services/witness_signal_tracking.py#L739) |
| function | `_derive_persistence_marker` | `(*, persistence_state, maturation_state)` | — | [src](../../../core/services/witness_signal_tracking.py#L760) |
| function | `_becoming_summary` | `(*, domain_title, becoming_direction, becoming_weight, signal_type)` | — | [src](../../../core/services/witness_signal_tracking.py#L780) |
| function | `_maturation_summary` | `(*, domain_title, becoming_direction, maturation_state, maturation_marker)` | — | [src](../../../core/services/witness_signal_tracking.py#L796) |
| function | `_persistence_summary` | `(*, domain_title, persistence_state, persistence_marker, becoming_direction)` | — | [src](../../../core/services/witness_signal_tracking.py#L811) |
| function | `_summary_marker` | `(text, key)` | — | [src](../../../core/services/witness_signal_tracking.py#L826) |
| function | `_last_summary_fragment` | `(text)` | — | [src](../../../core/services/witness_signal_tracking.py#L835) |
| function | `_anchor` | `(item)` | — | [src](../../../core/services/witness_signal_tracking.py#L841) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/witness_signal_tracking.py#L847) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/witness_signal_tracking.py#L860) |
| function | `run_witness_daemon` | `(*, trigger=…, last_visible_at=…)` | Bounded inner witness daemon — produces witness signals without visible turn. | [src](../../../core/services/witness_signal_tracking.py#L884) |
| function | `get_witness_daemon_state` | `()` | Return current witness daemon state for MC observability. | [src](../../../core/services/witness_signal_tracking.py#L1000) |

## `core/services/work_coordination.py`
_Arbejdskoordinering: «er det jeg overvejer allerede dækket af eksisterende arbejde?»_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_normaliser` | `(tekst)` | — | [src](../../../core/services/work_coordination.py#L70) |
| function | `extract_anchors` | `(tekst)` | Konkrete arbejds-ankre i en tekst: id'er, filer, kode-identifikatorer. | [src](../../../core/services/work_coordination.py#L79) |
| function | `action_class` | `(tekst)` | Handlingsklasse ud fra FØRSTE genkendte verbum-stamme. '' = ukendt. | [src](../../../core/services/work_coordination.py#L99) |
| function | `_scope` | `(user_id)` | — | [src](../../../core/services/work_coordination.py#L111) |
| function | `work_fingerprint` | `(tekst, *, user_id=…)` | Stabilt fingeraftryk. '' når der ikke findes både anker og handling. | [src](../../../core/services/work_coordination.py#L115) |
| function | `_arbejds_ankre` | `(tekst)` | — | [src](../../../core/services/work_coordination.py#L125) |
| function | `_samme_arbejde` | `(a_tekst, b_tekst)` | Samme handlingsklasse OG ankrene overlapper væsentligt (≥ halvdelen af det mindste). | [src](../../../core/services/work_coordination.py#L131) |
| function | `_nu` | `()` | — | [src](../../../core/services/work_coordination.py#L141) |
| function | `_ts` | `(v)` | — | [src](../../../core/services/work_coordination.py#L145) |
| function | `_ref` | `(art, ref, tilstand, **ekstra)` | — | [src](../../../core/services/work_coordination.py#L153) |
| function | `_eksplicit_relation` | `(tekst, user_id)` | Teksten NÆVNER en task/assignment — relationen er givet, ikke gættet. | [src](../../../core/services/work_coordination.py#L157) |
| function | `_bruger_matcher` | `(scope, raekke_bruger)` | Privat arbejde krydser aldrig brugere. System ser kun referencer, ikke indhold. | [src](../../../core/services/work_coordination.py#L193) |
| function | `find_covering_work` | `(tekst, *, user_id=…, new_evidence=…)` | Er denne handling allerede dækket? Returnér en reference + årsag, ellers None. | [src](../../../core/services/work_coordination.py#L200) |
| function | `_kilde_opgaver` | `(conn, tekst, fp, scope, nu, new_evidence)` | — | [src](../../../core/services/work_coordination.py#L232) |
| function | `_kilde_agenter` | `(conn, tekst, fp, scope, nu, new_evidence)` | — | [src](../../../core/services/work_coordination.py#L257) |
| function | `_kilde_synlige` | `(conn, tekst, fp, scope, nu, new_evidence)` | — | [src](../../../core/services/work_coordination.py#L271) |
| function | `_delt_anker_og_handling` | `(tekst, *dele)` | En samtale blander ofte flere handlinger; her kræves kun delt ANKER + samme klasse | [src](../../../core/services/work_coordination.py#L304) |
| function | `has_independent_work_signal` | `(tekst)` | Har teksten et konkret anker + en handling? Så kan den dømmes mod arbejdsrelationer | [src](../../../core/services/work_coordination.py#L317) |
| function | `record_decision` | `(*, decision, reason, subject, covering=…, user_id=…)` | Ingen tavse afvisninger: årsagen går i eventbussen (Mission Control læser derfra). | [src](../../../core/services/work_coordination.py#L323) |
| function | `claim_work` | `(*, tekst, user_id=…, owner, kind=…, origin=…, origin_ref=…, priority=…, new_evidence=…)` | Atomisk reservation. ``{"claimed": True, "task": …}`` eller ``{"claimed": False, "covering": …}``. | [src](../../../core/services/work_coordination.py#L339) |
| function | `find_pending_initiative_same_work` | `(tekst, *, user_id=…)` | Id på et ventende initiativ med SAMME fingeraftryk og bruger. '' = ingen. | [src](../../../core/services/work_coordination.py#L380) |
| function | `er_forskellig_handling` | `(ny, gammel, *, user_id=…)` | Begge har identitet og de er FORSKELLIGE → deler kun emne, ikke arbejde. | [src](../../../core/services/work_coordination.py#L402) |

## `core/services/workspace_crypto.py`
_Krypteret workspace-fil-I/O (spec §16, Lag 3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `encrypt_on_write` | `()` | True hvis non-owner skrivninger faktisk skal krypteres (sti-nøglet path). | [src](../../../core/services/workspace_crypto.py#L39) |
| function | `should_encrypt` | `(user_id)` | True hvis denne brugers data skal krypteres (alle undtagen owner, §16.2). | [src](../../../core/services/workspace_crypto.py#L52) |
| function | `write_workspace_file` | `(path, content, user_id)` | Skriv en workspace-fil. Non-owner → krypteret (.enc); owner → plaintext. | [src](../../../core/services/workspace_crypto.py#L77) |
| function | `read_workspace_file` | `(path, user_id)` | Læs en workspace-fil. Prøver krypteret (.enc) først for non-owner, ellers | [src](../../../core/services/workspace_crypto.py#L109) |
| function | `member_user_id_for_path` | `(path)` | Udled discord_id for filens NON-owner ejer ud fra `workspaces/<navn>/…`. | [src](../../../core/services/workspace_crypto.py#L131) |
| function | `read_text_for_path` | `(path, *, encoding=…)` | Læs workspace-fil-tekst sti-nøglet. Returnerer None hvis hverken plaintext | [src](../../../core/services/workspace_crypto.py#L187) |
| function | `_advarsel_hvis_plaintext_for_member` | `(p, member)` | Log et spor naar en KENDT medlemsfil skrives i klartekst. | [src](../../../core/services/workspace_crypto.py#L205) |
| function | `write_text_for_path` | `(path, content)` | Skriv workspace-fil-tekst sti-nøglet. Mens ENCRYPT_ON_WRITE er FRA skrives | [src](../../../core/services/workspace_crypto.py#L224) |
| function | `atomic_write_text_for_path` | `(path, content)` | Som `write_text_for_path`, men atomisk (temp-fil + os.replace). | [src](../../../core/services/workspace_crypto.py#L252) |
| function | `write_restored_text_for_path` | `(path, content)` | Gendan en fortrydelseskopi: atomisk skrivning der ALDRIG overskriver nyere indhold. | [src](../../../core/services/workspace_crypto.py#L318) |
| function | `_publish_no_clobber` | `(tmp, target)` | Gør den færdigskrevne temp-fil til ``target`` uden nogensinde at overskrive indhold. | [src](../../../core/services/workspace_crypto.py#L372) |

## `core/services/workspace_trust.py`
_Trusted-folder gate for code/cowork workspaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_table` | `(conn)` | — | [src](../../../core/services/workspace_trust.py#L30) |
| function | `_opløst` | `(sti)` | Stien med symlinks fulgt — tom streng hvis den ikke kan opløses. | [src](../../../core/services/workspace_trust.py#L44) |
| function | `er_under` | `(sti, rod)` | Ligger `sti` i eller under `rod`? | [src](../../../core/services/workspace_trust.py#L64) |
| function | `is_trusted` | `(user_id, kind, root)` | True hvis (user_id, kind, root) er betroet — direkte ELLER som undermappe. | [src](../../../core/services/workspace_trust.py#L100) |
| function | `list_trusted` | `(user_id, kind=…)` | De mapper brugeren har betroet — nyeste foerst. | [src](../../../core/services/workspace_trust.py#L137) |
| function | `set_trusted` | `(user_id, kind, root, trusted)` | Markér/afmarkér et workspace som betroet. Returnerer den nye trust-tilstand. | [src](../../../core/services/workspace_trust.py#L167) |
| function | `set_trust_context` | `(*, kind, root, trusted)` | — | [src](../../../core/services/workspace_trust.py#L190) |
| function | `clear_trust_context` | `()` | — | [src](../../../core/services/workspace_trust.py#L194) |
| function | `current_trust_context` | `()` | — | [src](../../../core/services/workspace_trust.py#L198) |
| function | `guard_code_write` | `(tool_name)` | Returnér en fejl-besked hvis ``tool_name`` er en skrive-/exec-handling i et | [src](../../../core/services/workspace_trust.py#L202) |

## `core/services/world_facts.py`
_Evidence-bounded world facts and their visible prompt representation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `record_world_fact` | `(*, canonical_key, statement, status, confidence, source_kind, source_ref=…, observed_at=…, valid_from=…, valid_until=…, contradicts_fact_id=…, supersedes_fact_id=…, evidence_count=…, distinct_source_count=…)` | — | [src](../../../core/services/world_facts.py#L37) |
| function | `list_world_facts` | `(*, status=…, limit=…)` | — | [src](../../../core/services/world_facts.py#L98) |
| function | `build_world_fact_prompt_section` | `(*, limit=…, facts=…)` | — | [src](../../../core/services/world_facts.py#L107) |

## `core/services/world_model_auto_extraction.py`
_World Model Phase 2: auto-extract structured predictions from Jarvis' replies._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_today_iso` | `()` | — | [src](../../../core/services/world_model_auto_extraction.py#L35) |
| function | `_load_rate_state` | `()` | — | [src](../../../core/services/world_model_auto_extraction.py#L39) |
| function | `_increment_rate` | `()` | — | [src](../../../core/services/world_model_auto_extraction.py#L48) |
| function | `_under_rate_limit` | `()` | — | [src](../../../core/services/world_model_auto_extraction.py#L55) |
| function | `_extract_json` | `(text)` | — | [src](../../../core/services/world_model_auto_extraction.py#L59) |
| function | `_build_prompt` | `(context_excerpt, matched_phrase)` | — | [src](../../../core/services/world_model_auto_extraction.py#L71) |
| function | `auto_extract_and_record` | `(*, matched_phrase, context_excerpt, session_id=…)` | Try to extract a structured prediction from a matched phrase. | [src](../../../core/services/world_model_auto_extraction.py#L89) |
| function | `_emit_world_model_auto_extraction_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/world_model_auto_extraction.py#L172) |

## `core/services/world_model_signal_tracking.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_world_model` | `(nerve, *, value=…, meta=…)` | EGRESS-FRI binding til Centralen (§24.4): world-model-livscyklus (prediction lavet, | [src](../../../core/services/world_model_signal_tracking.py#L88) |
| function | `record_runtime_world_model_prediction` | `(*, subject, expectation, horizon=…, confidence=…, evidence=…, source=…, event_kind=…, now=…)` | Record an explicit, falsifiable world-model expectation. | [src](../../../core/services/world_model_signal_tracking.py#L105) |
| function | `resolve_runtime_world_model_prediction` | `(prediction_id, *, observed, outcome, now=…, resolved_via=…)` | Resolve a prediction with a later observation. | [src](../../../core/services/world_model_signal_tracking.py#L179) |
| function | `build_runtime_world_model_prediction_surface` | `(*, limit=…)` | — | [src](../../../core/services/world_model_signal_tracking.py#L229) |
| function | `track_runtime_world_model_signals_for_visible_turn` | `(*, session_id, run_id, user_message)` | — | [src](../../../core/services/world_model_signal_tracking.py#L265) |
| function | `refresh_runtime_world_model_signal_statuses` | `()` | — | [src](../../../core/services/world_model_signal_tracking.py#L305) |
| function | `build_runtime_world_model_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/world_model_signal_tracking.py#L334) |
| function | `_extract_pattern_matches` | `(text, patterns)` | Return list of {matched_phrase, context_excerpt} for each regex hit. | [src](../../../core/services/world_model_signal_tracking.py#L360) |
| function | `extract_prediction_language` | `(text)` | Find prediction-shape phrases in Jarvis' own response text. | [src](../../../core/services/world_model_signal_tracking.py#L389) |
| function | `extract_resolution_language` | `(text)` | Find resolution-shape phrases in Jarvis' own response text. | [src](../../../core/services/world_model_signal_tracking.py#L394) |
| function | `_loop_enabled` | `()` | World-model-loop kill-switch check. | [src](../../../core/services/world_model_signal_tracking.py#L399) |
| function | `_load_nudges` | `()` | — | [src](../../../core/services/world_model_signal_tracking.py#L407) |
| function | `_save_nudges` | `(data)` | — | [src](../../../core/services/world_model_signal_tracking.py#L417) |
| function | `record_prediction_nudge` | `(*, session_id, run_id, matched_phrase, context_excerpt)` | Append a prediction-language nudge to state (FIFO, max 20, 48h TTL). | [src](../../../core/services/world_model_signal_tracking.py#L421) |
| function | `record_resolution_nudge` | `(*, session_id, run_id, matched_phrase, context_excerpt, candidate_prediction_id=…)` | Append a resolution-language nudge to state (FIFO, max 20, 48h TTL). | [src](../../../core/services/world_model_signal_tracking.py#L448) |
| function | `_next_weekday` | `(d, target_weekday)` | Next occurrence of given weekday (0=Mon..6=Sun) at end-of-day. | [src](../../../core/services/world_model_signal_tracking.py#L481) |
| function | `_parse_horizon` | `(horizon, created)` | Return the cutoff datetime when horizon would have elapsed. | [src](../../../core/services/world_model_signal_tracking.py#L489) |
| function | `_ttl_sweep_open_predictions` | `(*, now=…)` | Scan open predictions; auto-resolve as 'uncertain' if past horizon+grace. | [src](../../../core/services/world_model_signal_tracking.py#L513) |
| function | `format_world_model_nudges_for_awareness` | `(*, session_id=…)` | Surface up to 1 prediction-nudge + 1 resolution-nudge for the awareness block. | [src](../../../core/services/world_model_signal_tracking.py#L551) |
| function | `_load_milestones` | `()` | — | [src](../../../core/services/world_model_signal_tracking.py#L599) |
| function | `_save_milestones` | `(data)` | — | [src](../../../core/services/world_model_signal_tracking.py#L606) |
| function | `_resolved_predictions_chrono` | `()` | Return resolved predictions in chronological order (oldest first). | [src](../../../core/services/world_model_signal_tracking.py#L610) |
| function | `_calibration_of` | `(predictions)` | % supported among supported+contradicted; uncertain is excluded. | [src](../../../core/services/world_model_signal_tracking.py#L622) |
| function | `_has_milestone` | `(kind, value=…)` | Check if a milestone of given kind (+ optional value) has been recorded. | [src](../../../core/services/world_model_signal_tracking.py#L639) |
| function | `_append_milestone` | `(kind, value, message, now)` | — | [src](../../../core/services/world_model_signal_tracking.py#L650) |
| function | `_compute_calibration_milestone` | `(*, now=…)` | Compute the latest calibration milestone if any rule fires. | [src](../../../core/services/world_model_signal_tracking.py#L667) |
| function | `format_world_model_milestone_for_awareness` | `()` | Surface one unrendered milestone per call. Returns '' when nothing. | [src](../../../core/services/world_model_signal_tracking.py#L742) |
| function | `_load_predictions` | `()` | — | [src](../../../core/services/world_model_signal_tracking.py#L758) |
| function | `_save_predictions` | `(predictions)` | — | [src](../../../core/services/world_model_signal_tracking.py#L765) |
| function | `_extract_world_model_candidates` | `(*, user_message, session_id)` | — | [src](../../../core/services/world_model_signal_tracking.py#L769) |
| function | `_project_context_signal` | `(message, *, session_id)` | — | [src](../../../core/services/world_model_signal_tracking.py#L796) |
| function | `_workspace_scope_signal` | `(message)` | — | [src](../../../core/services/world_model_signal_tracking.py#L831) |
| function | `_persist_world_model_signals` | `(*, signals, session_id, run_id)` | — | [src](../../../core/services/world_model_signal_tracking.py#L853) |
| function | `_apply_correction_signals` | `(*, user_message)` | — | [src](../../../core/services/world_model_signal_tracking.py#L926) |
| function | `_recent_user_message_history` | `(*, limit_sessions, per_session_limit)` | — | [src](../../../core/services/world_model_signal_tracking.py#L970) |
| function | `_matches_project_context` | `(message)` | — | [src](../../../core/services/world_model_signal_tracking.py#L991) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/world_model_signal_tracking.py#L996) |
| function | `_rank` | `(ranks, value)` | — | [src](../../../core/services/world_model_signal_tracking.py#L1003) |
| function | `_quote` | `(text)` | — | [src](../../../core/services/world_model_signal_tracking.py#L1007) |

