# `core.services.39` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/visible_run_terminal_recovery.py`
_Resolve whether an agentic run segment completed or needs recovery._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `has_incompletion_evidence` | `(text)` | Explicit unfinished work; absence of a completion keyword is not proof. | [src](../../../core/services/visible_run_terminal_recovery.py#L79) |
| class | `AgenticExitResolution` | `` | — | [src](../../../core/services/visible_run_terminal_recovery.py#L91) |
| function | `resolve_agentic_exit` | `(*, exit_reason, final_text, finish_reason=…, forced_finalize=…, pending_tool_intent=…, recovery_attempt=…, recovery_limit=…)` | — | [src](../../../core/services/visible_run_terminal_recovery.py#L98) |

## `core/services/visible_run_trace.py`
_Sporet gennem én synlig kørsel — og runde-grænserne i den._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `get_last_visible_execution_trace` | `()` | — | [src](../../../core/services/visible_run_trace.py#L73) |
| function | `run_never_reached_model` | `(run_id, assistant_text)` | Sandt når kørslen hverken har et modelkald eller noget modeloutput. | [src](../../../core/services/visible_run_trace.py#L77) |
| function | `_start_visible_execution_trace` | `(run)` | — | [src](../../../core/services/visible_run_trace.py#L101) |
| function | `_update_visible_execution_trace` | `(run, updates)` | — | [src](../../../core/services/visible_run_trace.py#L136) |
| function | `_set_last_visible_execution_trace` | `(trace)` | — | [src](../../../core/services/visible_run_trace.py#L150) |
| function | `_visible_trace_payload` | `(run)` | — | [src](../../../core/services/visible_run_trace.py#L159) |
| function | `_publish_agentic_round_start` | `(*, run_id, round_num)` | Publish runtime.agentic_round_start event and return its event_id. | [src](../../../core/services/visible_run_trace.py#L168) |
| function | `_etiket` | `(vaerktoejer, hensigt, egen=…)` | Indirektion så tråden kan byttes ud i en test uden at røre modellen. | [src](../../../core/services/visible_run_trace.py#L214) |
| function | `_tanke_resume` | `(tanke, hensigt)` | Indirektion så tråden kan testes uden at røre modellen. | [src](../../../core/services/visible_run_trace.py#L220) |
| function | `udsend_runde_etiket` | `(*, run_id, round_num, vaerktoejer, hensigt=…, tanke=…, egen=…)` | Skriv én kort etiket for runden og udsend den. Blokerer ALDRIG. | [src](../../../core/services/visible_run_trace.py#L226) |
| function | `haent_ventende` | `(run_id)` | Tøm køen af færdige etiketter for en kørsel. | [src](../../../core/services/visible_run_trace.py#L300) |
| function | `hoest_etiketter` | `(run_id, tur=…, frist_s=…)` | Hent faerdige runde-etiketter — og laeg dem i turen, saa de GEMMES. | [src](../../../core/services/visible_run_trace.py#L311) |
| function | `ryd_ventende` | `(run_id)` | Smid en kørsels kø OG dens tråd-bogholderi væk. | [src](../../../core/services/visible_run_trace.py#L330) |
| function | `haent_ventende_med_frist` | `(run_id, frist_s)` | Tøm køen — men vent KORT på en etiket der stadig regnes. | [src](../../../core/services/visible_run_trace.py#L340) |

## `core/services/visible_run_trust.py`
_Per-run model-trust evidence, independent of loop control and presentation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RunTrustEvidence` | `` | Keep distinct degeneration reasons so one recovery cannot erase another. | [src](../../../core/services/visible_run_trust.py#L5) |
| method | `RunTrustEvidence.__init__` | `(self)` | — | [src](../../../core/services/visible_run_trust.py#L8) |
| method | `RunTrustEvidence.mark` | `(self, reason)` | — | [src](../../../core/services/visible_run_trust.py#L11) |
| method | `RunTrustEvidence.hollow_outcome` | `(self, *, tool_calls)` | A subsequent tool call resolves only the pending hollow-promise nudge. | [src](../../../core/services/visible_run_trust.py#L14) |
| method | `RunTrustEvidence.degenerated` | `(self, status)` | — | [src](../../../core/services/visible_run_trust.py#L19) |
| method | `RunTrustEvidence.record` | `(self, model, *, status)` | Record earned trust using the existing store and owner-pin contract. | [src](../../../core/services/visible_run_trust.py#L22) |

## `core/services/visible_run_types.py`
_Visible-run request identity, shared with the runtime orchestrator._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `VisibleRun` | `` | — | [src](../../../core/services/visible_run_types.py#L8) |

## `core/services/visible_run_wire.py`
_Legacy visible-run SSE encoding, extracted from visible_runs.py._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sse` | `(event, data)` | — | [src](../../../core/services/visible_run_wire.py#L14) |
| function | `round_complete` | `(run_id, calls)` | Close one executed tool batch without closing the agentic run. | [src](../../../core/services/visible_run_wire.py#L18) |
| function | `round_start` | `(run_id, round_key, index)` | Runtime-ejet fødsel af en runde (se `visible_round_identity`). | [src](../../../core/services/visible_run_wire.py#L33) |
| function | `_flyt_release` | `(source_text, parts, releases)` | ``flade_release`` omregnet til den tekst der faktisk sendes videre, eller ``None`` hvis det ikke kan gøres sikkert. | [src](../../../core/services/visible_run_wire.py#L43) |
| function | `explicit_answer_stream` | `(function)` | Turn the model's marker into one boundary event for every channel. | [src](../../../core/services/visible_run_wire.py#L80) |

## `core/services/visible_runs.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kald_digest` | `(tool_name, arguments)` | Digesten over kaldet — broens definition, ikke en ny. | [src](../../../core/services/visible_runs.py#L271) |
| function | `_godkendelses_ejer` | `(run)` | Hvem skal kunne svare paa dette kort? | [src](../../../core/services/visible_runs.py#L283) |
| function | `_friske_godkendelser` | `(raa)` | Genopliv KUN kort der stadig er inden for deres levetid. | [src](../../../core/services/visible_runs.py#L300) |
| function | `godkendelser_nu` | `()` | Kortene som de ER paa disken. Disken er sandheden, ikke processens kopi. | [src](../../../core/services/visible_runs.py#L352) |
| function | `saet_godkendelse` | `(approval_id, kort)` | Tilfoej ét kort — uden at overskrive den anden proces' kort. | [src](../../../core/services/visible_runs.py#L373) |
| function | `fjern_godkendelse` | `(approval_id)` | Fjern ét kort og giv det tilbage. `None` = det fandtes ikke. | [src](../../../core/services/visible_runs.py#L384) |
| function | `_publicer_approval_requested` | `(*, approval_id, tool, run_id, session_id, result)` | Haendelse naar et godkendelses-kort BLIVER LAVET. | [src](../../../core/services/visible_runs.py#L396) |
| class | `VisibleRunController` | `` | — | [src](../../../core/services/visible_runs.py#L517) |
| method | `VisibleRunController.attach_stream` | `(self, stream)` | — | [src](../../../core/services/visible_runs.py#L533) |
| method | `VisibleRunController.clear_stream` | `(self)` | — | [src](../../../core/services/visible_runs.py#L536) |
| method | `VisibleRunController.cancel` | `(self)` | — | [src](../../../core/services/visible_runs.py#L539) |
| method | `VisibleRunController.is_cancelled` | `(self)` | — | [src](../../../core/services/visible_runs.py#L546) |
| function | `_thinking_for_round` | `(run, exchanges)` | Tænknings-tilstand for en agentisk FØLGE-runde. | [src](../../../core/services/visible_runs.py#L565) |
| function | `is_visible_run_alive` | `(run_id)` | Den AUTORITATIVE liveness-test — CROSS-PROCES. | [src](../../../core/services/visible_runs.py#L589) |
| function | `_build_visible_input_with_scope` | `(tool_scope, *args, **kwargs)` | Byg post-tool-prompten MED runnets tool-scope sat i denne worker-traad. | [src](../../../core/services/visible_runs.py#L683) |
| function | `_log_round_tool_scope` | `(run_id, round_num, run_scope, tool_defs)` | Log hvilket tool-scope den agentiske runde FAKTISK koerte med. | [src](../../../core/services/visible_runs.py#L708) |
| function | `_no_reply_terminal` | `(results, parts, *, batch_size=…)` | Er denne batch det terminale stilheds-udfald — eller blot et kald? | [src](../../../core/services/visible_runs.py#L739) |
| function | `start_visible_run` | `(message, session_id=…, approval_mode=…, thinking_mode=…, force_user_id=…, tool_scope=…, provider_override=…, model_override=…, local_tool_exec=…, surface=…, recovery_task_id=…, origin=…, consent_text=…)` | Begin a visible run. | [src](../../../core/services/visible_runs.py#L779) |
| function | `__getattr__` | `(name)` | Doven re-eksport af de autonome run-symboler (se note ovenfor). | [src](../../../core/services/visible_runs.py#L1163) |
| function | `_compact_llm_for_run` | `(prompt)` | Call the compact LLM for run-level summarisation (monkeypatchable). | [src](../../../core/services/visible_runs.py#L1172) |
| function | `_handle_compact_command` | `(run)` | /compact: komprimér nu og giv Jarvis en besked at svare paa. | [src](../../../core/services/visible_runs.py#L1178) |
| function | `_stream_visible_run` | `(run, *, force_user_id=…, tool_scope=…, recovery_task_id=…)` | — | [src](../../../core/services/visible_runs.py#L1203) |
| function | `_native_tool_calls_to_capabilities` | `(tool_calls)` | Convert Ollama native tool_calls to capability-plan entries (legacy compat). | [src](../../../core/services/visible_runs.py#L7302) |
| function | `_finalize_second_pass_visible_text` | `(text, *, fallback)` | — | [src](../../../core/services/visible_runs.py#L7378) |
| function | `_bounded_error` | `(error_message, limit=…)` | — | [src](../../../core/services/visible_runs.py#L7498) |
| function | `_parse_tc_args` | `(tc)` | Extract arguments dict from a tool call (handles both string and dict forms). | [src](../../../core/services/visible_runs.py#L7560) |
| function | `_maybe_fallback_for_autonomous` | `(run, exc)` | Task 10-beslutningsseam: skal en fejlet model-stream faldes til poolen? | [src](../../../core/services/visible_runs.py#L7572) |
| function | `_complete_visible_run_from_fallback` | `(run, fallback)` | Terminal completion for et AUTONOMT run hvis model-stream fejlede og blev | [src](../../../core/services/visible_runs.py#L7628) |
| function | `register_visible_run` | `(run)` | — | [src](../../../core/services/visible_runs.py#L7707) |
| function | `get_visible_run_controller` | `(run_id)` | — | [src](../../../core/services/visible_runs.py#L7745) |
| function | `cancel_visible_run` | `(run_id)` | — | [src](../../../core/services/visible_runs.py#L7749) |
| function | `unregister_visible_run` | `(run_id)` | — | [src](../../../core/services/visible_runs.py#L7760) |
| function | `get_active_visible_run` | `()` | — | [src](../../../core/services/visible_runs.py#L7774) |
| function | `get_last_visible_run_outcome` | `()` | — | [src](../../../core/services/visible_runs.py#L7808) |
| function | `get_last_visible_capability_use` | `()` | — | [src](../../../core/services/visible_runs.py#L7812) |
| function | `set_last_visible_capability_use` | `(run, *, capability_id, invocation, capability_arguments=…, argument_source=…)` | — | [src](../../../core/services/visible_runs.py#L7829) |
| function | `_register_consent_from_run` | `(*, preview, full, user_id, session_id, run_id)` | Classify the FULL user message (never the 64-char preview) for consent. | [src](../../../core/services/visible_runs.py#L7879) |
| function | `_forget_cognitive_seen` | `(run_id)` | Frigiv proces-vagten for et run hvis cognitive-arbejdet ikke blev gjort. | [src](../../../core/services/visible_runs.py#L7926) |
| function | `_update_cognitive_systems_async` | `(*, run_id, session_id, model, user_message, assistant_response, outcome_status, user_id=…, full_user_message=…, completion=…)` | Fire-and-forget updates to all cognitive accumulation systems. | [src](../../../core/services/visible_runs.py#L7943) |

## `core/services/visible_runs_approvals.py`
_Pending tool-approval resolution for visible runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_er_udloebet` | `(pending)` | Er godkendelsen for gammel til at maatte bruges? Returnerer grunden. | [src](../../../core/services/visible_runs_approvals.py#L34) |
| function | `resolve_pending_approval` | `(approval_id, *, approved, answered_by=…, surface_revision=…)` | Resolve a pending tool approval. | [src](../../../core/services/visible_runs_approvals.py#L64) |

## `core/services/visible_runs_capabilities.py`
_Workspace-capability planning + execution for visible runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_extract_capability_plan` | `(text)` | — | [src](../../../core/services/visible_runs_capabilities.py#L35) |
| function | `_execute_visible_capability_entries` | `(run, *, all_capabilities)` | — | [src](../../../core/services/visible_runs_capabilities.py#L135) |
| function | `_planned_visible_capability_steps` | `(run, *, all_capabilities, step_offset)` | — | [src](../../../core/services/visible_runs_capabilities.py#L344) |
| function | `_visible_capability_step_description` | `(*, capability_id, target_path, command_text)` | — | [src](../../../core/services/visible_runs_capabilities.py#L384) |
| function | `_is_known_workspace_capability` | `(capability_id)` | — | [src](../../../core/services/visible_runs_capabilities.py#L405) |
| function | `_resolve_visible_capability_target_path` | `(*, capability_id, capability_arguments, user_message)` | — | [src](../../../core/services/visible_runs_capabilities.py#L414) |
| function | `_extract_external_target_path_from_user_message` | `(user_message)` | — | [src](../../../core/services/visible_runs_capabilities.py#L440) |
| function | `_resolve_visible_capability_command_text` | `(*, capability_id, capability_arguments, user_message)` | — | [src](../../../core/services/visible_runs_capabilities.py#L449) |
| function | `_merge_argument_sources` | `(*sources)` | — | [src](../../../core/services/visible_runs_capabilities.py#L475) |
| function | `_extract_exec_command_from_user_message` | `(user_message)` | — | [src](../../../core/services/visible_runs_capabilities.py#L486) |
| function | `_capability_visible_text` | `(*, capability_id, invocation)` | — | [src](../../../core/services/visible_runs_capabilities.py#L504) |
| function | `_workspace_search_visible_text` | `(*, capability_id, execution_mode, result)` | — | [src](../../../core/services/visible_runs_capabilities.py#L532) |

## `core/services/visible_runs_cognitive.py`
_Per-turn cognitive/candidate tracking-pipeline for visible runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_run_visible_cadence_updates` | `(*, run_id, session_id, user_message, assistant_response, outcome_status, user_mood)` | Run post-turn cadence producers without letting them block finalization. | [src](../../../core/services/visible_runs_cognitive.py#L25) |
| function | `_legacy_regex_detectors_enabled` | `()` | Er de gamle ordmønster-detektorer stadig tændt? (default: nej) | [src](../../../core/services/visible_runs_cognitive.py#L58) |
| function | `_track_step_failed` | `()` | En tracker i _track_runtime_candidates fejlede. | [src](../../../core/services/visible_runs_cognitive.py#L73) |
| function | `_track_runtime_candidates` | `(run, assistant_text)` | — | [src](../../../core/services/visible_runs_cognitive.py#L99) |

## `core/services/visible_runs_error_messaging.py`
_User-facing error messages for visible runs (Jarvis voice)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `friendly_provider_error_message` | `(exc)` | Return a Jarvis-voice Danish message for a visible-model exception. | [src](../../../core/services/visible_runs_error_messaging.py#L15) |

## `core/services/visible_runs_learning_signals.py`
_Post-run learning signals for a visible run (extracted from visible_runs.py,_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `er_brugerafbrydelse` | `(fejl)` | True hvis fejlteksten beskriver en afbrydelse frem for en fejl. | [src](../../../core/services/visible_runs_learning_signals.py#L29) |
| function | `tool_names` | `(collected_native_tool_calls)` | Names of the native tool calls in order (objects or OpenAI-style dicts). | [src](../../../core/services/visible_runs_learning_signals.py#L35) |
| function | `record_visible_run_learning_signals` | `(*, run_ref, collected_native_tool_calls, outcome_status, outcome_error, followup_text, output_tokens)` | — | [src](../../../core/services/visible_runs_learning_signals.py#L53) |

## `core/services/visible_runs_memory.py`
_Memory/continuity post-processing for visible runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_arvet_opgave` | `(run_id)` | Opgavens id fra posten der fortsættes — ikke samtalens nyeste. | [src](../../../core/services/visible_runs_memory.py#L24) |
| function | `_recent_internal_tool_context` | `(session_id, *, limit=…)` | — | [src](../../../core/services/visible_runs_memory.py#L51) |
| function | `_attention_fra_aktive_goals` | `()` | Fokus-feltet til kapslen — med forskellen paa «maalt tomt» og «ikke maalt». | [src](../../../core/services/visible_runs_memory.py#L77) |
| function | `_goals_fra_aktive_maal` | `()` | Goals-sektionen til kapslen — maalt, ikke arvet. | [src](../../../core/services/visible_runs_memory.py#L117) |
| function | `_open_thread_fra_registry` | `()` | ``open_thread`` til kapslen — fra den LEVENDE traad-registry. | [src](../../../core/services/visible_runs_memory.py#L161) |
| function | `_relation_fra_turen` | `(run)` | ``last_interaction_type`` til kapslen — fra den FLADE turen kom fra. | [src](../../../core/services/visible_runs_memory.py#L193) |
| function | `_somatic_fra_sansearkivet` | `()` | Somatic-sektionen til kapslen — fra det der faktisk er sanset. | [src](../../../core/services/visible_runs_memory.py#L211) |
| function | `_run_memory_postprocess` | `(run, assistant_text)` | — | [src](../../../core/services/visible_runs_memory.py#L250) |
| function | `_maybe_trigger_continuation` | `(run, assistant_text)` | If Jarvis stopped mid-task, trigger an autonomous-run | [src](../../../core/services/visible_runs_memory.py#L503) |
| function | `_record_promise_from_run` | `(run, assistant_text)` | Bjørn-gate (16. jun 2026), udkoblet fra continuation (rodårsag 3, | [src](../../../core/services/visible_runs_memory.py#L635) |

## `core/services/visible_runs_outcomes.py`
_Persistence + terminal outcome for visible runs (fail/cancel forbliver i main)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_normaliser_tekstblokke` | `(blocks)` | Samme blokstruktur-rettelse på tekstblokkene som på `content`. | [src](../../../core/services/visible_runs_outcomes.py#L39) |
| function | `_med_udgivne_filer` | `(blocks, run)` | Laeg turens udgivne filer paa deres plads i blok-arrayet. | [src](../../../core/services/visible_runs_outcomes.py#L59) |
| function | `_levering_daekker_synlig_session` | `(destination, session_id)` | Sand hvis ``notify_user``-leveringen ``destination`` gør kørslens afslutningstekst overflødig i dens egen session. | [src](../../../core/services/visible_runs_outcomes.py#L87) |
| function | `_persist_session_assistant_message` | `(run, text, *, reasoning_content=…, blocks=…)` | — | [src](../../../core/services/visible_runs_outcomes.py#L106) |
| function | `run_er_terminal` | `(run_id)` | Er runnet slut? ``None`` = kunne ikke afgoeres. | [src](../../../core/services/visible_runs_outcomes.py#L458) |
| function | `_append_chat_message_with_retry` | `(*, session_id, role, content, reasoning_content=…, content_json=…, tool_name=…, tool_arguments=…, full_content=…, run_id=…, _backoffs=…)` | H5 persist-retry (spec §11.2 P5): persistering må ALDRIG tabes tavst pga. | [src](../../../core/services/visible_runs_outcomes.py#L499) |
| function | `_survival_or_fallback` | `()` | OVERLEVELSES-STEMMEN (Bjørn 3. jul): når modellen svigter, lad Jarvis TALE fra | [src](../../../core/services/visible_runs_outcomes.py#L556) |
| function | `_session_last_role` | `(session_id)` | Sidste persisterede besked-rolle for en session (idempotens for invarianten). | [src](../../../core/services/visible_runs_outcomes.py#L570) |
| function | `_guarantee_visible_outcome` | `(run)` | LIVSCYKLUS-INVARIANT (Bjørn 29. jun, #1): en completed INTERAKTIV run må ALDRIG | [src](../../../core/services/visible_runs_outcomes.py#L585) |
| function | `_stemple_afslutning_synkront` | `(run_id, *, status, finished_at, error=…)` | Skriv ``finished_at`` + ``status`` SYNKRONT — luk race-vinduet mod sweepen. | [src](../../../core/services/visible_runs_outcomes.py#L606) |
| function | `_claim_post_run` | `(run_id)` | Afgør atomisk om denne kørsel allerede har fået sin post-run-kæde. | [src](../../../core/services/visible_runs_outcomes.py#L669) |
| function | `_post_run_owner` | `()` | Denne proces' identitet til lease-ejerskab — ``<pid>:<starttid>``. | [src](../../../core/services/visible_runs_outcomes.py#L709) |
| function | `resume_post_run_chain` | `(run_id)` | Genoptag en afbrudt post-run-kæde for ét run — H3, 7/12-2026. | [src](../../../core/services/visible_runs_outcomes.py#L728) |
| function | `sweep_post_run_stages` | `(limit=…)` | Find og genoptag forældreløse post-run-stages — H3, 7/12-2026. | [src](../../../core/services/visible_runs_outcomes.py#L857) |
| function | `set_last_visible_run_outcome` | `(run, *, status, error=…, text_preview=…)` | — | [src](../../../core/services/visible_runs_outcomes.py#L928) |
| function | `_sikr_profil_kolonner` | `(conn)` | Doven migration — samme moenster som `kind` paa chat_sessions. | [src](../../../core/services/visible_runs_outcomes.py#L1017) |
| function | `_profil_for_raekken` | `(run)` | (navn, hash, skema-version) for koerslen. Selv-sikker. | [src](../../../core/services/visible_runs_outcomes.py#L1038) |
| function | `visible_run_findes` | `(run_id)` | Findes ``run_id`` som en reel række i ``visible_runs``? | [src](../../../core/services/visible_runs_outcomes.py#L1052) |
| function | `stamp_visible_run_interrupted` | `(run_id, *, reason=…)` | Stempl en ``running``-række som ``interrupted`` — kun hvis den stadig kører. | [src](../../../core/services/visible_runs_outcomes.py#L1073) |
| function | `stamp_visible_run_superseded` | `(run_id, *, reason=…)` | Luk en afløst række hvis genoptagelse skete under et andet run_id. | [src](../../../core/services/visible_runs_outcomes.py#L1165) |

## `core/services/visible_runs_sse_v2.py`
_Translator: legacy SSE-events → Anthropic-style v2-protokol._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `translate_to_v2` | `(legacy_iter, *, run_id=…, model=…, provider=…, lane=…, session_id=…, origin=…, ping_interval_s=…, terminal_origin=…)` | Konverter legacy SSE-stream til Anthropic-style v2 protokol. | [src](../../../core/services/visible_runs_sse_v2.py#L90) |

## `core/services/visible_runs_watchdog.py`
_Agentic-round watchdog — hvornår skal en runde opgives?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `effective_silence_budget_s` | `(max_silence_s, loop_lag_peak_ms)` | Tavsheds-budget justeret for hvor blokeret vores eget loop har været. | [src](../../../core/services/visible_runs_watchdog.py#L34) |
| function | `agentic_watchdog_timeout_reason` | `(*, started_at, last_progress_at, now, max_total_s, max_silence_s, loop_lag_peak_ms=…)` | Returnér watchdog-timeout-grunden, eller None hvis runden må fortsætte. | [src](../../../core/services/visible_runs_watchdog.py#L47) |

## `core/services/visible_self_state_summary.py`
_Visible-chat self-state summary — let Jarvis answer questions about_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_decision_summary` | `()` | — | [src](../../../core/services/visible_self_state_summary.py#L29) |
| function | `_goals_summary` | `()` | — | [src](../../../core/services/visible_self_state_summary.py#L56) |
| function | `_recent_tick_quality` | `()` | — | [src](../../../core/services/visible_self_state_summary.py#L90) |
| function | `build_self_state_block` | `()` | Return a short prompt section. Empty string when nothing useful to add. | [src](../../../core/services/visible_self_state_summary.py#L115) |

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

