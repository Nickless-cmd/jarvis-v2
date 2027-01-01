# `core.services.11` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/connectors.py`
_Connector-registret — hvad brugeren har forbundet, og hvad det laaser op._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_enabled_store` | `()` | — | [src](../../../core/services/connectors.py#L194) |
| function | `is_enabled` | `(user_id, connector_id)` | Default ON; kun False hvis brugeren eksplicit har slået den fra. | [src](../../../core/services/connectors.py#L199) |
| function | `set_enabled` | `(user_id, connector_id, enabled)` | — | [src](../../../core/services/connectors.py#L208) |
| function | `_provider_of` | `(c)` | OAuth-provider for en connector. Google-pakken deler provider='google'. | [src](../../../core/services/connectors.py#L222) |
| function | `_connected` | `(user_id, c)` | Er DENNE connector brugbar — ikke bare: findes der en token hos udbyderen. | [src](../../../core/services/connectors.py#L227) |
| function | `oauth_request_for` | `(connector_id)` | Map et connector-id → (oauth_provider, scopes) til /api/oauth/{id}/start. | [src](../../../core/services/connectors.py#L292) |
| function | `list_for_user` | `(user_id)` | Hele kataloget beriget med per-bruger `connected` + `enabled`. | [src](../../../core/services/connectors.py#L304) |
| function | `_audit` | `(event, user_id, connector_id)` | — | [src](../../../core/services/connectors.py#L327) |
| function | `delete_for_user` | `(user_id, connector_id)` | Afbryd & slet: revoke hos provider (best-effort) + lokal token-wipe + ryd flag. | [src](../../../core/services/connectors.py#L335) |

## `core/services/consent_registry.py`
_Consent Registry — user preferences and boundaries that persist across sessions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_persist_file` | `()` | — | [src](../../../core/services/consent_registry.py#L75) |
| function | `_ensure_loaded` | `()` | — | [src](../../../core/services/consent_registry.py#L82) |
| function | `_load` | `()` | — | [src](../../../core/services/consent_registry.py#L93) |
| function | `_save` | `()` | — | [src](../../../core/services/consent_registry.py#L104) |
| function | `_looks_like_data` | `(text)` | — | [src](../../../core/services/consent_registry.py#L183) |
| function | `_sentences` | `(text)` | — | [src](../../../core/services/consent_registry.py#L194) |
| function | `classify_user_message` | `(message)` | Classify a user message. Pure function. | [src](../../../core/services/consent_registry.py#L198) |
| function | `_clip` | `(text, limit=…)` | Clip at a word boundary and say so explicitly. Never a silent cut. | [src](../../../core/services/consent_registry.py#L255) |
| function | `_norm` | `(text)` | — | [src](../../../core/services/consent_registry.py#L267) |
| function | `_content_words` | `(text)` | — | [src](../../../core/services/consent_registry.py#L275) |
| function | `_overlap` | `(a, b)` | — | [src](../../../core/services/consent_registry.py#L279) |
| function | `_now` | `()` | — | [src](../../../core/services/consent_registry.py#L286) |
| function | `_is_injectable` | `(e)` | — | [src](../../../core/services/consent_registry.py#L290) |
| function | `_archive_file` | `()` | — | [src](../../../core/services/consent_registry.py#L311) |
| function | `_evict_locked` | `()` | Respect the cap without losing data: overflow goes to an archive file. | [src](../../../core/services/consent_registry.py#L315) |
| function | `register_consent` | `(*, kind, statement, source_session_id=…, confidence=…, user_id=…, message_id=…, session_id=…, scope=…, context=…, revokes_consent_id=…)` | Register a user preference, boundary or revocation. | [src](../../../core/services/consent_registry.py#L356) |
| function | `register_from_message` | `(message, *, user_id=…, session_id=…, run_id=…, message_id=…)` | Classify a user message and register only what is genuinely a rule. | [src](../../../core/services/consent_registry.py#L439) |
| function | `revoke_consent` | `(consent_id)` | Mark a consent entry as inactive (kept on file, never deleted). | [src](../../../core/services/consent_registry.py#L509) |
| function | `get_active_consents` | `()` | — | [src](../../../core/services/consent_registry.py#L520) |
| function | `build_consent_prompt_section` | `(user_id=…)` | Return a prompt section with injectable consent entries, or None. | [src](../../../core/services/consent_registry.py#L525) |
| function | `review_existing_entries` | `(entries=…)` | READ-ONLY audit of stored entries. Deletes/changes nothing. | [src](../../../core/services/consent_registry.py#L618) |
| function | `build_consent_registry_surface` | `()` | — | [src](../../../core/services/consent_registry.py#L657) |

## `core/services/consolidation_judge_daemon.py`
_Consolidation Judge Daemon — nightly reckoning, not observation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tick_consolidation_judge_daemon` | `()` | Run the nightly consolidation judge if cadence allows. | [src](../../../core/services/consolidation_judge_daemon.py#L29) |
| function | `_gather_evidence` | `()` | Collect today's operational data for judgment. | [src](../../../core/services/consolidation_judge_daemon.py#L74) |
| function | `_build_stillingtagen` | `(evidence)` | Construct 3-5 concrete stillingtagen (items requiring judgment). | [src](../../../core/services/consolidation_judge_daemon.py#L131) |
| function | `_render_judgments` | `(items, evidence)` | Present each stillingtagen to the LLM and force a verdict. | [src](../../../core/services/consolidation_judge_daemon.py#L215) |
| function | `_parse_judgment` | `(raw, item)` | Parse the LLM's judgment response. | [src](../../../core/services/consolidation_judge_daemon.py#L261) |
| function | `_enforce_judgments` | `(judgments)` | Carry out the concrete actions from judgments. | [src](../../../core/services/consolidation_judge_daemon.py#L292) |
| function | `_enforce_reject` | `(j)` | Handle rejected items — typically revoke or pause. | [src](../../../core/services/consolidation_judge_daemon.py#L302) |
| function | `_enforce_accept` | `(j)` | Handle accepted items — typically recommit or flag. | [src](../../../core/services/consolidation_judge_daemon.py#L359) |
| function | `_record_judgment_session` | `(judgments, evidence)` | Write the full judgment session as a private brain record. | [src](../../../core/services/consolidation_judge_daemon.py#L380) |
| function | `build_consolidation_judge_surface` | `()` | Build surface data for prompt injection. | [src](../../../core/services/consolidation_judge_daemon.py#L434) |
| function | `now_date_str` | `()` | — | [src](../../../core/services/consolidation_judge_daemon.py#L442) |

## `core/services/consolidation_target_signal_tracking.py`
_Consolidation-target signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_consolidation_target_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/consolidation_target_signal_tracking.py#L41) |
| function | `refresh_runtime_consolidation_target_signal_statuses` | `()` | — | [src](../../../core/services/consolidation_target_signal_tracking.py#L51) |
| function | `build_runtime_consolidation_target_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/consolidation_target_signal_tracking.py#L55) |
| function | `_extract_consolidation_target_candidates` | `(*, run_id)` | — | [src](../../../core/services/consolidation_target_signal_tracking.py#L59) |
| function | `_build_candidate` | `(*, domain_key, metabolism, witness, chronicle, chronicle_brief, meaning, temperament, self_narrative, relation_continuity)` | — | [src](../../../core/services/consolidation_target_signal_tracking.py#L185) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/consolidation_target_signal_tracking.py#L312) |
| function | `_consolidation_target_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/consolidation_target_signal_tracking.py#L337) |
| function | `_derive_consolidation_state` | `(*, witness_status, chronicle_status, brief_status, active_like_count, session_count)` | — | [src](../../../core/services/consolidation_target_signal_tracking.py#L359) |
| function | `_derive_consolidation_focus` | `(*, domain_key, chronicle, chronicle_brief)` | — | [src](../../../core/services/consolidation_target_signal_tracking.py#L374) |
| function | `_derive_consolidation_weight` | `(*, active_like_count, support_count, session_count, brief_status)` | — | [src](../../../core/services/consolidation_target_signal_tracking.py#L392) |
| function | `_consolidation_summary` | `(*, focus, consolidation_state, consolidation_weight)` | — | [src](../../../core/services/consolidation_target_signal_tracking.py#L409) |
| function | `_domain_key` | `(canonical_key)` | — | [src](../../../core/services/consolidation_target_signal_tracking.py#L429) |
| function | `_anchor` | `(item)` | — | [src](../../../core/services/consolidation_target_signal_tracking.py#L436) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/consolidation_target_signal_tracking.py#L448) |
| function | `_find_support_value` | `(support_summary, key, default)` | — | [src](../../../core/services/consolidation_target_signal_tracking.py#L460) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/consolidation_target_signal_tracking.py#L471) |

## `core/services/content_blocks.py`
_Rene content-blok-funktioner: tekst-projektion + serve-on-read rekonstruktion._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `content_blocks_to_text` | `(blocks)` | Flad en content-blok-array til markdown-tekst-projektionen. KUN text-blokke | [src](../../../core/services/content_blocks.py#L17) |
| function | `reconstruct_blocks_from_legacy` | `(role, content, *, load_result)` | Serve-on-read: byg blok-array for en GAMMEL besked (uden content_json). | [src](../../../core/services/content_blocks.py#L24) |

## `core/services/context_proveniens.py`
_Kontekst-proveniens: hvad var FAKTISK i den prompt der blev bygget._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `marker_memory_i_kontekst` | `(session_id, antal_linjer)` | Registrér at `[HUKOMMELSE]` blev bygget med `antal_linjer` linjer. | [src](../../../core/services/context_proveniens.py#L47) |
| function | `memory_i_kontekst` | `(session_id)` | Var der memory-linjer i den seneste byggede prompt for sessionen? | [src](../../../core/services/context_proveniens.py#L60) |
| function | `ryd_register` | `()` | Tøm registeret. Kun til tests — ellers lever det som en lille dict. | [src](../../../core/services/context_proveniens.py#L80) |

## `core/services/context_window_manager.py`
_Context window manager — strategies for keeping prompts within budget._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_current_visible_window` | `()` | Resolve the visible lane model's context window in tokens. Fallback 200k. | [src](../../../core/services/context_window_manager.py#L45) |
| function | `_window_scaled_thresholds` | `()` | Compaction target + pressure levels as a fraction of the ACTUAL model window. | [src](../../../core/services/context_window_manager.py#L62) |
| function | `_estimate_session_tokens` | `()` | — | [src](../../../core/services/context_window_manager.py#L90) |
| function | `_list_session_messages` | `(session_id=…, limit=…)` | — | [src](../../../core/services/context_window_manager.py#L98) |
| function | `_is_anchor` | `(message)` | — | [src](../../../core/services/context_window_manager.py#L120) |
| function | `apply_sliding` | `(messages, *, keep_recent=…, preserve_anchors=…)` | Keep last N messages, drop middle. Optionally preserve anchor messages. | [src](../../../core/services/context_window_manager.py#L127) |
| function | `estimate_pressure` | `()` | Read current session size + classify pressure level against the ACTUAL | [src](../../../core/services/context_window_manager.py#L152) |
| function | `degradation_signal` | `()` | Detect signs that long context is hurting performance. | [src](../../../core/services/context_window_manager.py#L177) |
| function | `adaptive_pick_strategy` | `()` | Pick the best strategy for current state. | [src](../../../core/services/context_window_manager.py#L242) |
| function | `context_window_section` | `()` | Awareness-section warning when degradation detected. | [src](../../../core/services/context_window_manager.py#L253) |
| function | `_exec_context_pressure` | `(args)` | — | [src](../../../core/services/context_window_manager.py#L269) |
| function | `_exec_manage_context_window` | `(args)` | Apply a chosen context-management strategy. | [src](../../../core/services/context_window_manager.py#L277) |

## `core/services/contextual_followups.py`
_Same-turn follow-up metadata in the existing composer suggestion store._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_schema` | `(conn)` | — | [src](../../../core/services/contextual_followups.py#L11) |
| function | `save_followups` | `(*, session_id, user_id, run_id, suggestions)` | Store zero to three optional choices without invoking another model. | [src](../../../core/services/contextual_followups.py#L24) |
| function | `bind_followups` | `(message_id, run_id)` | Called by the existing authoritative message/run persistence boundary. | [src](../../../core/services/contextual_followups.py#L59) |
| function | `read_followups` | `(*, session_id, user_id)` | Only offer the current completed answer; replay is read-only. | [src](../../../core/services/contextual_followups.py#L71) |
| function | `_read_current` | `(conn, session_id, user_id)` | — | [src](../../../core/services/contextual_followups.py#L82) |
| function | `claim_followup` | `(*, session_id, user_id, suggestion_id, index)` | One cross-client claim. It returns text; it never submits a turn or approval. | [src](../../../core/services/contextual_followups.py#L101) |

## `core/services/contextual_resolution.py`
_Contextual Resolution — relevansbaseret kontekst-resolver (P2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_utc` | `()` | Nu i UTC fra det fælles ur — simuleret kun i det hermetiske evalueringsmiljø. | [src](../../../core/services/contextual_resolution.py#L26) |
| function | `_dansk_terms` | `(text)` | — | [src](../../../core/services/contextual_resolution.py#L54) |
| function | `_coverage` | `(query, text)` | — | [src](../../../core/services/contextual_resolution.py#L64) |
| class | `PriorResolution` | `` | Forrige turs resolution som EKSPLICIT input til ``resolve_context``. | [src](../../../core/services/contextual_resolution.py#L108) |
| method | `PriorResolution.run_binding_verified` | `(self)` | Kun en verificeret run-binding er autoritativ relationel evidens. | [src](../../../core/services/contextual_resolution.py#L131) |
| function | `_continuity_score` | `(axes, strength)` | Betinget kontinuitetsstøtte: 0 uden semantik, ellers sem/(sem+FLOOR). | [src](../../../core/services/contextual_resolution.py#L136) |
| class | `Candidate` | `` | — | [src](../../../core/services/contextual_resolution.py#L146) |
| method | `Candidate.as_dict` | `(self)` | — | [src](../../../core/services/contextual_resolution.py#L157) |
| class | `Resolution` | `` | — | [src](../../../core/services/contextual_resolution.py#L171) |
| method | `Resolution.as_dict` | `(self)` | — | [src](../../../core/services/contextual_resolution.py#L183) |
| function | `contextual_resolution_enabled` | `()` | — | [src](../../../core/services/contextual_resolution.py#L195) |
| function | `set_contextual_resolution_enabled` | `(enabled)` | — | [src](../../../core/services/contextual_resolution.py#L199) |
| function | `_weighted` | `(axes)` | — | [src](../../../core/services/contextual_resolution.py#L205) |
| function | `_older_than_days` | `(ts, now, days)` | True hvis `ts` ligger mere end `days` før `now`. Ukendt format → False. | [src](../../../core/services/contextual_resolution.py#L233) |
| function | `_is_run_domain_loop` | `(item)` | True hvis løkkens canonical_key peger på et run-domæne. | [src](../../../core/services/contextual_resolution.py#L256) |
| function | `_strip_think_blocks` | `(text)` | Fjern <think>-blokke fra rå recall-tekst. | [src](../../../core/services/contextual_resolution.py#L263) |
| function | `_recency_from_ts` | `(ts, now)` | — | [src](../../../core/services/contextual_resolution.py#L276) |
| function | `_provenance` | `(ref)` | Strukturelt anker (server-skrevet id) — rå tekstmønstre tæller ikke. | [src](../../../core/services/contextual_resolution.py#L290) |
| function | `_task_letters` | `(text)` | — | [src](../../../core/services/contextual_resolution.py#L320) |
| function | `_schedule_anchor` | `(label, turns)` | Kræv entydigt langt navn, tilsvarende kort formulering og en selvstændig overskrift. | [src](../../../core/services/contextual_resolution.py#L324) |
| function | `_milestone_candidates` | `(query, session_id, *, before=…)` | Rangér originale ture før afgrænsning, med aktualitet fra hele tidslinjen. | [src](../../../core/services/contextual_resolution.py#L340) |
| function | `_open_loop_candidates` | `(query, now)` | — | [src](../../../core/services/contextual_resolution.py#L479) |
| function | `_thread_candidates` | `(query, now)` | — | [src](../../../core/services/contextual_resolution.py#L532) |
| function | `_recall_candidates` | `(query, session_id, now)` | — | [src](../../../core/services/contextual_resolution.py#L574) |
| function | `_timing_result` | `(res, timings, started)` | — | [src](../../../core/services/contextual_resolution.py#L613) |
| function | `_er_aktuelt_besked` | `(c, aktuel_id, aktuel_tekst=…, *, tillad_tekst_fallback=…)` | Er kandidaten den AKTUELLE besked — af identitet, ikke af tekst? | [src](../../../core/services/contextual_resolution.py#L619) |
| function | `resolve_context` | `(user_message, *, session_id=…, token_budget=…, now=…, current_message_id=…, prior=…)` | Resolvér relevant kontekst for én besked. Fail-closed: fejl → abstention. | [src](../../../core/services/contextual_resolution.py#L649) |
| function | `select_candidates` | `(candidates, *, user_message=…, session_id=…, current_message_id=…, prior=…, budget=…, consulted=…, timings=…, prior_entydig=…)` | Valglogikken — ÉN implementering, delt af runtime og evaluering. | [src](../../../core/services/contextual_resolution.py#L721) |
| function | `format_resolution` | `(res)` | Kompakt tekstblok for en Resolution — delt af P2 og chat-kontrakten (P3). | [src](../../../core/services/contextual_resolution.py#L884) |
| function | `_norm_tekst` | `(text)` | — | [src](../../../core/services/contextual_resolution.py#L899) |
| function | `_aktuelt_besked_id` | `(session_id)` | Den aktuelle brugerbeskeds autoritative identitet (message_id). | [src](../../../core/services/contextual_resolution.py#L903) |
| function | `filtrer_dubletter` | `(res, *, user_message, session_id=…, current_message_id=…)` | Fjern poster hvis indhold prompten allerede bærer. | [src](../../../core/services/contextual_resolution.py#L928) |
| function | `build_context_resolution_section` | `(user_message, session_id=…)` | Kompakt dynamisk-hale-sektion. Tom når flaget er fra eller resolveren abstenérer. | [src](../../../core/services/contextual_resolution.py#L980) |

## `core/services/contextual_resolution_chat.py`
_Contextual Resolution — Chat Mode-kontrakten (P3, L2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_emit_timing` | `(session_id, res, *, code=…)` | Én målelinje pr. kald med samme korrelations-id som hale-timingen. | [src](../../../core/services/contextual_resolution_chat.py#L37) |
| function | `build_chat_mode_contract_section` | `(user_message, session_id=…)` | Chat-lanens kontrakt + relevansvalgt kontekst. Tom når intet er relevant. | [src](../../../core/services/contextual_resolution_chat.py#L62) |
| function | `_build_chat` | `(user_message, session_id, db, start)` | — | [src](../../../core/services/contextual_resolution_chat.py#L71) |

## `core/services/contextual_resolution_code.py`
_Contextual Resolution — Code Mode-kontrakten (P4, L3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_in_code_scope` | `()` | — | [src](../../../core/services/contextual_resolution_code.py#L36) |
| function | `build_code_mode_contract_section` | `(user_message, session_id=…)` | Code-lanens kontrakt + relevansvalgt kontekst. Tom uden for code-scope. | [src](../../../core/services/contextual_resolution_code.py#L42) |

## `core/services/contextual_resolution_continuity.py`
_Kontinuitet for Contextual Resolution — tidligere resolution som eksplicit input._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `PurgeResult` | `` | Resultatet af en rydning — skelner fejl fra nul matchende rækker. | [src](../../../core/services/contextual_resolution_continuity.py#L79) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/contextual_resolution_continuity.py#L95) |
| function | `ensure_tables` | `(conn)` | — | [src](../../../core/services/contextual_resolution_continuity.py#L99) |
| function | `_conn` | `(*, ensure=…, prompt=…)` | Privat forbindelse pr. chatkontrakt, ellers pr. kald. | [src](../../../core/services/contextual_resolution_continuity.py#L192) |
| function | `_flag_er_til` | `()` | Er Contextual Resolution tændt? Kontinuitet er en del af den funktion. | [src](../../../core/services/contextual_resolution_continuity.py#L217) |
| function | `current_binding` | `()` | Kanonisk ejer og workspace fra den aktive kontekst — '' når ukendt. | [src](../../../core/services/contextual_resolution_continuity.py#L232) |
| function | `_resolve_binding` | `(owner_user_id, workspace_name)` | — | [src](../../../core/services/contextual_resolution_continuity.py#L245) |
| function | `current_message_id` | `(session_id)` | Den aktuelle besked-id — turn-nøglen sammen med session_id. | [src](../../../core/services/contextual_resolution_continuity.py#L258) |
| function | `entries_from_resolution` | `(res)` | Kompakt repræsentation af en Resolution til registrering. | [src](../../../core/services/contextual_resolution_continuity.py#L268) |
| function | `_thread_ids_from` | `(entries)` | Kun autoritative runtime-thread-id'er kan bære trådkontinuitet. | [src](../../../core/services/contextual_resolution_continuity.py#L283) |
| function | `_run_started_at` | `(conn, run_id)` | Runnens autoritative starttid fra ``visible_runs`` — ikke skrivetidspunktet. | [src](../../../core/services/contextual_resolution_continuity.py#L297) |
| function | `_session_findes` | `(conn, session_id)` | Findes sessionen? Kun en ``chat_sessions``-række gælder som bevis for liv. | [src](../../../core/services/contextual_resolution_continuity.py#L333) |
| function | `_run_binding_status` | `(conn, run_id, session_id, owner_user_id, workspace_name)` | Klassificér run-bindingen gennem den delte kontrol i chat_message_write. | [src](../../../core/services/contextual_resolution_continuity.py#L359) |
| function | `_run_binding_stemmer` | `(conn, run_id, session_id, owner_user_id, workspace_name)` | Stemmer run-bindingen? Kun en MODSTRIDENDE binding afvises. | [src](../../../core/services/contextual_resolution_continuity.py#L379) |
| function | `_upsert` | `(*, session_id, message_id, run_id, owner_user_id, workspace_name, field, payload, abstain=…)` | Skriv ét felt for én tur. | [src](../../../core/services/contextual_resolution_continuity.py#L393) |
| function | `record_selection` | `(*, session_id, message_id, run_id=…, selected=…, abstain=…, owner_user_id=…, workspace_name=…)` | Registrér hvad resolveren VALGTE (før filtrering/budget). | [src](../../../core/services/contextual_resolution_continuity.py#L527) |
| function | `record_injection` | `(*, session_id, message_id, run_id=…, injected=…, owner_user_id=…, workspace_name=…)` | Registrér hvad der FAKTISK blev injiceret i prompten — separat fra valget. | [src](../../../core/services/contextual_resolution_continuity.py#L559) |
| function | `record_outcome` | `(*, session_id, message_id, run_id=…, state=…)` | Registrér leverancens udfald for den tur der blev persisteret. | [src](../../../core/services/contextual_resolution_continuity.py#L589) |
| function | `record_run_outcome` | `(run_id, *, status)` | Knyt run-livscyklussens afslutning til kontinuitetstabellen. | [src](../../../core/services/contextual_resolution_continuity.py#L625) |
| function | `prior_for` | `(*, session_id, message_id, owner_user_id=…, workspace_name=…)` | Forrige TUR i samme (ejer, workspace, session) — aldrig samme besked. | [src](../../../core/services/contextual_resolution_continuity.py#L693) |
| function | `get_turn` | `(session_id, message_id)` | Rå række til diagnose/tests — ikke brugt af resolveren. | [src](../../../core/services/contextual_resolution_continuity.py#L760) |
| function | `summary` | `()` | Kompakt tilstand for hele tabellen — til Centralen og diagnose. | [src](../../../core/services/contextual_resolution_continuity.py#L795) |
| function | `emit_observation` | `()` | Send den kompakte tilstand til Centralen gennem den eksisterende observe-kanal. | [src](../../../core/services/contextual_resolution_continuity.py#L821) |
| function | `_session_owner` | `(conn, session_id)` | Ejer til tombstone-identitetsbinding — fra rækkerne, ellers chat_sessions. | [src](../../../core/services/contextual_resolution_continuity.py#L865) |
| function | `_escalate_pending` | `(session_id, attempts, error)` | Eskalér en vedvarende fejlet sletning til Centralen (persistent incident). | [src](../../../core/services/contextual_resolution_continuity.py#L893) |
| function | `_escalate_registration_failure` | `(session_id, error)` | En fejlet registrering af genforsøget selv skal kunne ses udefra. | [src](../../../core/services/contextual_resolution_continuity.py#L918) |
| function | `_record_pending` | `(session_id, error)` | Notér en fejlet sessionsrydning saa den kan genforsøges. | [src](../../../core/services/contextual_resolution_continuity.py#L945) |
| function | `_clear_pending` | `(session_id)` | — | [src](../../../core/services/contextual_resolution_continuity.py#L979) |
| function | `_tabel_findes` | `(conn, navn)` | Findes tabellen? Rydning maa ikke oprette skema — kun rydde det der er. | [src](../../../core/services/contextual_resolution_continuity.py#L992) |
| function | `_purge` | `(where, params, navn)` | — | [src](../../../core/services/contextual_resolution_continuity.py#L1005) |
| function | `purge_session` | `(session_id)` | Slet alle tur-registreringer for én session. | [src](../../../core/services/contextual_resolution_continuity.py#L1080) |
| function | `purge_owner` | `(owner_user_id)` | Slet alle tur-registreringer for én ejer (GDPR Art. 17). | [src](../../../core/services/contextual_resolution_continuity.py#L1099) |
| function | `purge_expired` | `(*, days=…, now=…)` | Slet tur-registreringer ældre end ``days`` — og tombstones efter alder. | [src](../../../core/services/contextual_resolution_continuity.py#L1111) |
| function | `retry_pending_purges` | `()` | Genforsøg sessionsrydninger der fejlede (dokumenteret vej tilbage). | [src](../../../core/services/contextual_resolution_continuity.py#L1127) |

## `core/services/contextual_resolution_db.py`
_Privat SQLite-forbindelse til ét synkront kald af chatkontrakten._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `current_prompt` | `()` | — | [src](../../../core/services/contextual_resolution_db.py#L15) |
| function | `prompt_database` | `()` | Synkront og trådbundet. Hverken arbejdstråde eller indlejrede kald arver forbindelsen. | [src](../../../core/services/contextual_resolution_db.py#L20) |
| function | `_identity` | `(path)` | — | [src](../../../core/services/contextual_resolution_db.py#L32) |
| class | `PromptDatabase` | `` | Deler kun forbindelsen. Ingen resultater eller åbne transaktioner mellem trin. | [src](../../../core/services/contextual_resolution_db.py#L40) |
| method | `PromptDatabase.__init__` | `(self)` | — | [src](../../../core/services/contextual_resolution_db.py#L43) |
| method | `PromptDatabase.close` | `(self)` | — | [src](../../../core/services/contextual_resolution_db.py#L48) |
| method | `PromptDatabase.connect` | `(self, path)` | — | [src](../../../core/services/contextual_resolution_db.py#L57) |
| function | `transaction_step` | `(conn, sql, prompt, field)` | Skeln ventetid på skrivelåsen fra commit, også ved fejl. | [src](../../../core/services/contextual_resolution_db.py#L69) |

## `core/services/continuity.py`
_Continuity Kernel — state capsule + live update + graded wake-up._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/continuity.py#L111) |
| function | `_ensure_dir` | `()` | — | [src](../../../core/services/continuity.py#L115) |
| function | `_truncate_capsule` | `(data)` | Ensure capsule stays under _MAX_CAPSULE_SIZE_BYTES. | [src](../../../core/services/continuity.py#L119) |
| function | `capture_state` | `(*, mood=…, attention=…, relation=…, somatic=…, goals=…, recent_activity=…, workspace_id=…, session_id=…)` | Build a complete state capsule dict from partial inputs. | [src](../../../core/services/continuity.py#L153) |
| function | `write_capsule` | `(capsule)` | Write capsule to disk with rotation. | [src](../../../core/services/continuity.py#L293) |
| function | `write_handover` | `(title, text)` | Skriv MIN egen overdragelse til den næste session. | [src](../../../core/services/continuity.py#L311) |
| function | `read_handover` | `()` | Læs den overdragelse der står i capsulen lige nu (eller None). | [src](../../../core/services/continuity.py#L368) |
| function | `sync_capsule_mood` | `()` | Sync capsule mood from the LIVE state: oscillator + emotional controls. | [src](../../../core/services/continuity.py#L379) |
| function | `read_capsule` | `()` | Read the latest capsule from disk. | [src](../../../core/services/continuity.py#L455) |
| function | `get_wake_tier` | `(hours_since_last)` | Determine wake tier based on time since last session. | [src](../../../core/services/continuity.py#L473) |
| function | `build_conversation_continuity` | `(*, limit=…)` | Build a 'hvad talte vi om' block from recent session data. | [src](../../../core/services/continuity.py#L485) |
| function | `_format_hours_gap` | `(hours_since)` | Format a duration in hours as a short Danish string. | [src](../../../core/services/continuity.py#L579) |
| function | `build_wake_up_block` | `(capsule=…, *, mode=…)` | Build the wake-up block for prompt injection. | [src](../../../core/services/continuity.py#L594) |
| function | `live_update_after_turn` | `(*, mood=…, attention=…, relation=…, somatic=…, goals=…, recent_activity=…, session_id=…)` | Call this after every visible turn to persist the state capsule. | [src](../../../core/services/continuity.py#L773) |

## `core/services/continuity_detail.py`
_Continuity-v1 inkrement 4: pagineret detaljevisning («scoped read operation», spec §8.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_audience_hash` | `(audience)` | — | [src](../../../core/services/continuity_detail.py#L47) |
| function | `_encode` | `(payload)` | — | [src](../../../core/services/continuity_detail.py#L52) |
| function | `_decode` | `(cursor)` | — | [src](../../../core/services/continuity_detail.py#L56) |
| function | `_result` | `(status, **extra)` | — | [src](../../../core/services/continuity_detail.py#L66) |
| function | `_overlaps` | `(row, spec, interval, now)` | — | [src](../../../core/services/continuity_detail.py#L71) |
| function | `_shape` | `(row, spec, fields)` | — | [src](../../../core/services/continuity_detail.py#L78) |
| function | `read_detail` | `(store, partition, audience, *, detail_ref, section, now, interval=…, fields=…, page_size=…, cursor=…)` | — | [src](../../../core/services/continuity_detail.py#L86) |

## `core/services/continuity_handoff.py`
_Continuity-v1 inkrement 4: hvad modellen modtager (spec §8) — den provider-egnede projektion._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Projection` | `` | — | [src](../../../core/services/continuity_handoff.py#L39) |
| function | `classify_question` | `(message)` | — | [src](../../../core/services/continuity_handoff.py#L47) |
| function | `estimate_tokens` | `(text)` | — | [src](../../../core/services/continuity_handoff.py#L51) |
| function | `render_block` | `(projection)` | — | [src](../../../core/services/continuity_handoff.py#L55) |
| function | `_in_window` | `(iso, start)` | — | [src](../../../core/services/continuity_handoff.py#L60) |
| function | `build_projection` | `(view, *, kind, now)` | Projektion af en autoriseret visning, eller None når der ingen aktuel tilstand er (aldrig | [src](../../../core/services/continuity_handoff.py#L64) |

## `core/services/continuity_ingest.py`
_Continuity-v1 inkrement 2: indtagelse, kilde-register og degraderet tilstand._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SourceSpec` | `` | En tilmeldt kilde. Scope og TILLADELSE er tildelt her, aldrig af kilden selv. | [src](../../../core/services/continuity_ingest.py#L45) |
| method | `SourceSpec.__post_init__` | `(self)` | — | [src](../../../core/services/continuity_ingest.py#L57) |
| method | `SourceSpec.effective_scope` | `(self)` | Scope'et observationerne får: ``shared:provider`` kun med en udtrykkelig tilladelse. | [src](../../../core/services/continuity_ingest.py#L64) |
| class | `SourceRegistry` | `` | — | [src](../../../core/services/continuity_ingest.py#L69) |
| method | `SourceRegistry.__init__` | `(self)` | — | [src](../../../core/services/continuity_ingest.py#L70) |
| method | `SourceRegistry.register` | `(self, spec)` | — | [src](../../../core/services/continuity_ingest.py#L73) |
| method | `SourceRegistry.get` | `(self, name)` | — | [src](../../../core/services/continuity_ingest.py#L76) |
| method | `SourceRegistry.expected_intervals` | `(self)` | Forventet tid mellem målinger pr. kilde (kun de kilder der har et interval); bruges til at opdage huller. | [src](../../../core/services/continuity_ingest.py#L79) |
| function | `bus_sources` | `()` | Kilder hvis observationer kommer fra eventbussen (skift og målinger), sorteret. Et sprunget bus-bagkatalog rammer præcis dem. | [src](../../../core/services/continuity_ingest.py#L104) |
| function | `default_registry` | `(*, provider_ok=…)` | Standardkilderne er delt LOKALT men IKKE tilladt til en ekstern udbyder. Ejeren tilmelder en kilde | [src](../../../core/services/continuity_ingest.py#L109) |
| function | `bus_event_to_raw` | `(event)` | Map en eventbus-hændelse til en rå observation, eller None for det vi ikke kender. | [src](../../../core/services/continuity_ingest.py#L120) |
| class | `Ingestor` | `` | — | [src](../../../core/services/continuity_ingest.py#L154) |
| method | `Ingestor.__init__` | `(self, store, registry, *, clock, queue_limit=…, switches=…)` | — | [src](../../../core/services/continuity_ingest.py#L155) |
| method | `Ingestor.pending_count` | `(self)` | — | [src](../../../core/services/continuity_ingest.py#L176) |
| method | `Ingestor.lost_count` | `(self)` | — | [src](../../../core/services/continuity_ingest.py#L180) |
| method | `Ingestor._build` | `(self, raw, spec)` | — | [src](../../../core/services/continuity_ingest.py#L184) |
| method | `Ingestor.ingest` | `(self, raw)` | — | [src](../../../core/services/continuity_ingest.py#L202) |
| method | `Ingestor._commit` | `(self, obs)` | — | [src](../../../core/services/continuity_ingest.py#L216) |
| method | `Ingestor._switch_source` | `(self, name, on, by)` | — | [src](../../../core/services/continuity_ingest.py#L233) |
| method | `Ingestor.disable_source` | `(self, name, *, by)` | Sluk én kilde. Ejeren eller en vagt må; hullet bliver eksplicit i dækningen. | [src](../../../core/services/continuity_ingest.py#L252) |
| method | `Ingestor.enable_source` | `(self, name, *, by)` | Tænd én kilde igen. KUN ejeren selv; hullet lukkes af genaktiveringen. | [src](../../../core/services/continuity_ingest.py#L256) |
| method | `Ingestor._enqueue` | `(self, obs)` | — | [src](../../../core/services/continuity_ingest.py#L260) |
| method | `Ingestor.drain` | `(self)` | Tøm køen i rækkefølge, og skriv derefter de tabte intervaller. Returnerer antal bekræftede. | [src](../../../core/services/continuity_ingest.py#L271) |
| method | `Ingestor.catch_up` | `(self, bus, *, limit=…, since=…)` | Genlæs eventbussen fra den sidst indtagne position. Idempotent via dedupe-nøglen. | [src](../../../core/services/continuity_ingest.py#L298) |

## `core/services/continuity_kernel.py`
_Bounded Continuity Kernel — existence feel between ticks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_synk` | `()` | Hent fra disk hvis filen er aendret siden sidste laesning. | [src](../../../core/services/continuity_kernel.py#L46) |
| function | `_gem` | `()` | — | [src](../../../core/services/continuity_kernel.py#L59) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/continuity_kernel.py#L65) |
| function | `record_tick_elapsed` | `(seconds)` | Record elapsed time since last tick and update existence feel. | [src](../../../core/services/continuity_kernel.py#L69) |
| function | `_compute_existence_feeling` | `(gap_seconds)` | Compute existence feeling based on gap duration. | [src](../../../core/services/continuity_kernel.py#L99) |
| function | `_compute_narrative` | `(gap_seconds)` | Compute a narrative description of the gap. | [src](../../../core/services/continuity_kernel.py#L115) |
| function | `get_existence_narrative` | `()` | Get the current existence narrative. | [src](../../../core/services/continuity_kernel.py#L134) |
| function | `get_existence_feeling` | `()` | Get the current existence feeling (0-1). | [src](../../../core/services/continuity_kernel.py#L140) |
| function | `should_express_continuity` | `()` | Determine if continuity should be expressed in visible prompt. | [src](../../../core/services/continuity_kernel.py#L146) |
| function | `get_continuity_state` | `()` | Get full continuity state for debugging/MC. | [src](../../../core/services/continuity_kernel.py#L153) |
| function | `reset_continuity_state` | `()` | Reset continuity state (for testing). | [src](../../../core/services/continuity_kernel.py#L159) |
| function | `format_continuity_for_prompt` | `()` | Format continuity info for heartbeat prompt injection. | [src](../../../core/services/continuity_kernel.py#L170) |
| function | `build_continuity_kernel_surface` | `()` | Build MC surface for continuity kernel. | [src](../../../core/services/continuity_kernel.py#L179) |

## `core/services/continuity_local.py`
_Continuity-v1 inkrement 3: lokal, skrivebeskyttet forespørgsel («read-only owner queries»)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `LocalVoice` | `` | — | [src](../../../core/services/continuity_local.py#L35) |
| method | `LocalVoice.__init__` | `(self, store, vocabulary, *, clock, partition=…, switches=…)` | — | [src](../../../core/services/continuity_local.py#L36) |
| method | `LocalVoice.visible_subjects` | `(self, audience)` | Emner publikummet selv kan se: de eneste et alias må knyttes til. | [src](../../../core/services/continuity_local.py#L46) |
| method | `LocalVoice.answer` | `(self, audience, kind, *, provider_status=…, available_actions=…)` | — | [src](../../../core/services/continuity_local.py#L54) |

## `core/services/continuity_notices.py`
_Continuity-v1 inkrement 3: opt-in-notifikationer som uafhængige kontakter._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SetResult` | `` | — | [src](../../../core/services/continuity_notices.py#L50) |
| class | `Decision` | `` | — | [src](../../../core/services/continuity_notices.py#L56) |
| class | `Notices` | `` | — | [src](../../../core/services/continuity_notices.py#L61) |
| method | `Notices.__init__` | `(self, store, *, clock, switches=…)` | — | [src](../../../core/services/continuity_notices.py#L62) |
| method | `Notices._now` | `(self)` | — | [src](../../../core/services/continuity_notices.py#L72) |
| method | `Notices.set_enabled` | `(self, owner_id, category, enabled, *, by)` | — | [src](../../../core/services/continuity_notices.py#L75) |
| method | `Notices.decide` | `(self, owner_id, category, key, *, urgency)` | Må denne meddelelse sendes NU? Registrerer afsendelsen, så nedkølingen kan holde. | [src](../../../core/services/continuity_notices.py#L89) |

## `core/services/continuity_overview.py`
_Continuity-v1 inkrement 5: Centralens oversigt som DATA (spec §9)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `percentile` | `(values, p)` | Nearest-rank. Tom liste er umålt (None), ikke 0. | [src](../../../core/services/continuity_overview.py#L27) |
| function | `summarize_spans` | `(reports)` | Hvad brugte tiden: pr. span p50/p95, den største, restandelen, og hvad der IKKE blev målt. | [src](../../../core/services/continuity_overview.py#L36) |
| function | `_age_s` | `(now, stamp)` | — | [src](../../../core/services/continuity_overview.py#L62) |
| function | `centralen_overview` | `(store, switches, audience, *, ingestor=…, now, partition=…, turn_reports=…, runtime=…)` | — | [src](../../../core/services/continuity_overview.py#L66) |

## `core/services/continuity_probes.py`
_Continuity-v1 inkrement 5: periodiske målinger der ikke kommer som bus-events._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `read_heartbeat_plan` | `()` | Schedulerens plan (enabled, kill_switch, interval_minutes), eller None hvis den ikke kan læses. | [src](../../../core/services/continuity_probes.py#L38) |
| function | `heartbeat_expected_interval_s` | `(plan)` | Forventet tid mellem AFSLUTTEDE ticks, eller None når der med vilje ikke forventes noget (pause/kill switch). | [src](../../../core/services/continuity_probes.py#L46) |
| function | `read_presence_snapshots` | `()` | Rå tilstedeværelses-snapshots fra begge processer. Mangler/udløbet/fejl er ``None`` (cachen kaster aldrig). | [src](../../../core/services/continuity_probes.py#L63) |
| class | `BridgePresenceProbe` | `` | — | [src](../../../core/services/continuity_probes.py#L70) |
| method | `BridgePresenceProbe.__init__` | `(self, reader=…, *, clock)` | — | [src](../../../core/services/continuity_probes.py#L71) |
| method | `BridgePresenceProbe.sample` | `(self)` | En rå observation hvis mindst én forbindelse har et FRISKT eget livstegn, ellers None. Kaster aldrig. | [src](../../../core/services/continuity_probes.py#L76) |
| method | `BridgePresenceProbe._number_within` | `(value, now, max_age_s)` | Et rigtigt tal (ikke bool/tekst) hvis alder er mellem -MAX_FUTURE_S og max_age_s. | [src](../../../core/services/continuity_probes.py#L119) |
| function | `_short_hash` | `(text)` | — | [src](../../../core/services/continuity_probes.py#L126) |

## `core/services/continuity_projector.py`
_Continuity-v1 inkrement 2: deterministisk projektion af observationer til tilstand._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `register_episode_family` | `(family, *, opens, closes)` | Tilmeld en ny hændelsesfamilie. Kræver et navn, mindst én åbner og én lukker, uden overlap. | [src](../../../core/services/continuity_projector.py#L54) |
| function | `_sort_key` | `(obs)` | — | [src](../../../core/services/continuity_projector.py#L80) |
| function | `is_time_uncertain` | `(obs, now)` | Ur i fremtiden, før 2020 eller markeret af indtagelsen: tiden kan ikke bruges til varigheder. | [src](../../../core/services/continuity_projector.py#L87) |
| function | `_episode_role` | `(kind)` | (familie, «open»/«close») for en REGISTRERET familie; ellers None (neutral). | [src](../../../core/services/continuity_projector.py#L97) |
| function | `_generation` | `(obs)` | Forbindelsens generation hvis hændelsen bærer en læselig; ellers None (så den behandles uden generation). | [src](../../../core/services/continuity_projector.py#L110) |
| function | `_episode_id` | `(subject, first_obs_id)` | — | [src](../../../core/services/continuity_projector.py#L116) |
| function | `build_episodes` | `(ordered, now)` | Episoder pr. (familie, emne, scope) i forekomstrækkefølge. | [src](../../../core/services/continuity_projector.py#L122) |
| function | `build_coverage` | `(ordered, now, expected_intervals)` | Intervaller der IKKE er observeret, plus sidste gode observation pr. kilde. | [src](../../../core/services/continuity_projector.py#L178) |
| function | `build_obligations` | `(ordered)` | Åbne forpligtelser forbliver åbne indtil en GYLDIG lukning med evidens. | [src](../../../core/services/continuity_projector.py#L297) |
| function | `build_optional_groups` | `(ordered)` | — | [src](../../../core/services/continuity_projector.py#L342) |
| function | `rank_attention` | `(items, now)` | Klasse, så deadline (tidligst først, ingen sidst), så relevans, så alder (ældst først). | [src](../../../core/services/continuity_projector.py#L355) |
| function | `_attention_items` | `(episodes, obligations, active_subjects)` | — | [src](../../../core/services/continuity_projector.py#L374) |
| function | `compute_values` | `(observations, *, now, active_subjects=…, expected_intervals=…)` | — | [src](../../../core/services/continuity_projector.py#L399) |
| function | `_collect_evidence` | `(values)` | — | [src](../../../core/services/continuity_projector.py#L425) |
| class | `Projector` | `` | — | [src](../../../core/services/continuity_projector.py#L433) |
| method | `Projector.__init__` | `(self, store, *, clock, partition, active_subjects=…, expected_intervals=…)` | — | [src](../../../core/services/continuity_projector.py#L434) |
| method | `Projector.compute` | `(self)` | Tilstand udledt af ALLE observationer lige nu. Ingen publicering (task 5). | [src](../../../core/services/continuity_projector.py#L455) |
| method | `Projector.now_iso` | `(self)` | — | [src](../../../core/services/continuity_projector.py#L463) |
| method | `Projector.replay_values` | `(self)` | Tilstand genopbygget fra observationerne alene, uden at røre revisioner eller lease. | [src](../../../core/services/continuity_projector.py#L466) |
| method | `Projector.refresh` | `(self, *, holder, ttl_s=…)` | Beregn og publicér ÉN revision under leasen. None = intet publiceret (se last_outcome). | [src](../../../core/services/continuity_projector.py#L474) |

## `core/services/continuity_records.py`
_Continuity-v1 inkrement 2: rene datatyper for lokal kontinuitet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `parse_utc` | `(value)` | ISO-8601 med eksplicit zone → aware UTC. ValueError ellers. | [src](../../../core/services/continuity_records.py#L29) |
| function | `utc_iso` | `(moment)` | — | [src](../../../core/services/continuity_records.py#L43) |
| function | `_clean_id` | `(value)` | — | [src](../../../core/services/continuity_records.py#L47) |
| function | `make_owner_scope` | `(owner_id, workspace, mode)` | Et privat scope binder til ejer, workspace OG mode (spec §7): samme ejer ser ikke privat | [src](../../../core/services/continuity_records.py#L52) |
| function | `parse_scope` | `(scope)` | ('', 'shared') og ('', 'shared:provider') for fælles; ('<ejer>@<workspace>', mode) for privat; | [src](../../../core/services/continuity_records.py#L64) |
| class | `Observation` | `` | — | [src](../../../core/services/continuity_records.py#L82) |
| method | `Observation.__post_init__` | `(self)` | — | [src](../../../core/services/continuity_records.py#L97) |
| method | `Observation.obs_id` | `(self)` | — | [src](../../../core/services/continuity_records.py#L111) |
| class | `Episode` | `` | — | [src](../../../core/services/continuity_records.py#L117) |
| class | `CoverageInterval` | `` | — | [src](../../../core/services/continuity_records.py#L133) |
| method | `CoverageInterval.__post_init__` | `(self)` | — | [src](../../../core/services/continuity_records.py#L142) |
| class | `Obligation` | `` | — | [src](../../../core/services/continuity_records.py#L148) |
| class | `Revision` | `` | — | [src](../../../core/services/continuity_records.py#L159) |
| class | `Audience` | `` | — | [src](../../../core/services/continuity_records.py#L174) |
| method | `Audience.__post_init__` | `(self)` | — | [src](../../../core/services/continuity_records.py#L180) |

## `core/services/continuity_runtime.py`
_Continuity-v1 inkrement 5: Ingestor og Projector koblet på driften._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ContinuityRuntime` | `` | — | [src](../../../core/services/continuity_runtime.py#L44) |
| method | `ContinuityRuntime.__init__` | `(self, store, bus, *, clock, batch=…, refresh_every=…, interval_s=…, probes=…, probe_every_s=…, heartbeat_plan=…)` | — | [src](../../../core/services/continuity_runtime.py#L45) |
| method | `ContinuityRuntime._apply_heartbeat_plan` | `(self)` | Heartbeats frist er schedulerens EGEN plan, læst på ny hvert tick (så en ændring slår igennem). | [src](../../../core/services/continuity_runtime.py#L74) |
| method | `ContinuityRuntime._detect_restore` | `(self)` | Lageret er gået BAGLÆNS siden sidste tick (højeste indtagelses-id er faldet): et ældre snapshot er gendannet, eller de nyeste | [src](../../../core/services/continuity_runtime.py#L90) |
| method | `ContinuityRuntime._bus_head` | `(self)` | Bussens nyeste event-id, eller None hvis bussen ikke kan svare (en ældre buss uden ``recent``, eller en fejl). | [src](../../../core/services/continuity_runtime.py#L104) |
| method | `ContinuityRuntime._skip_backlog` | `(self)` | Ved OPSTART (markøren ukendt) og et lager langt bag bussen: hop frem til hovedet minus et vindue. | [src](../../../core/services/continuity_runtime.py#L115) |
| method | `ContinuityRuntime._enroll` | `(self)` | Skriv ét tilmeldingsfaktum pr. kilde der forventes målt. Det er baselinen for en kilde der aldrig leverer en måling: | [src](../../../core/services/continuity_runtime.py#L143) |
| method | `ContinuityRuntime._run_probes` | `(self)` | Kør probene når der er gået et interval siden sidst. En probe der kaster, taber kun sin egen måling. | [src](../../../core/services/continuity_runtime.py#L162) |
| method | `ContinuityRuntime.tick` | `(self)` | Ét tick, og bagefter ét hjerteslag så Centralen kan se at jobbet lever (uanset udfaldet). | [src](../../../core/services/continuity_runtime.py#L179) |
| method | `ContinuityRuntime._tick` | `(self)` | — | [src](../../../core/services/continuity_runtime.py#L197) |
| class | `_Run` | `` | Ét kørende job: dets tråd OG dets eget stop-event. Hvert job har sit eget, så et gammelt jobs stop aldrig kan ryddes | [src](../../../core/services/continuity_runtime.py#L238) |
| function | `_build` | `()` | — | [src](../../../core/services/continuity_runtime.py#L250) |
| function | `_loop` | `(job, interval_s, stop)` | — | [src](../../../core/services/continuity_runtime.py#L259) |
| function | `start_continuity_runtime` | `(*, interval_s=…)` | Start jobbet. False hvis et job allerede kører ELLER et gammelt job stadig er i gang med at stoppe (efter en stop-timeout | [src](../../../core/services/continuity_runtime.py#L265) |
| function | `stop_continuity_runtime` | `(timeout_s=…)` | Bed jobbet stoppe og vent højst ``timeout_s``. Sand hvis det er konstateret stoppet (eller aldrig kørte). | [src](../../../core/services/continuity_runtime.py#L282) |

## `core/services/continuity_runtime_status.py`
_Continuity-v1 inkrement 5: delt statusflade for baggrundsjobbet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RuntimeStatus` | `` | — | [src](../../../core/services/continuity_runtime_status.py#L35) |
| method | `RuntimeStatus.__init__` | `(self, store, *, clock, create=…)` | — | [src](../../../core/services/continuity_runtime_status.py#L36) |
| method | `RuntimeStatus.write` | `(self, *, interval_s, status, added, error, ticks, pending, lost, degraded, last_bus_id)` | — | [src](../../../core/services/continuity_runtime_status.py#L43) |
| method | `RuntimeStatus.read` | `(self)` | — | [src](../../../core/services/continuity_runtime_status.py#L58) |

## `core/services/continuity_shadow.py`
_Continuity-v1 inkrement 4: skygge-sammenligning af det gamle og det nye udvalg (spec §11)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ms` | `(started)` | — | [src](../../../core/services/continuity_shadow.py#L31) |
| function | `shadow_compare` | `(store, partition, audience, *, session_id, message, now)` | — | [src](../../../core/services/continuity_shadow.py#L35) |

## `core/services/continuity_store.py`
_Continuity-v1 inkrement 2: SQLite-lageret for lokal kontinuitet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_row_to_observation` | `(row)` | — | [src](../../../core/services/continuity_store.py#L93) |
| class | `StoreBusy` | `` | Lageret kunne ikke fås inden timeout: en anden skriver holder låsen, eller en vedligeholdelse | [src](../../../core/services/continuity_store.py#L111) |
| class | `ContinuityStore` | `` | — | [src](../../../core/services/continuity_store.py#L116) |
| method | `ContinuityStore.__init__` | `(self, path, *, clock, busy_timeout_s=…, maintenance_timeout_s=…)` | — | [src](../../../core/services/continuity_store.py#L117) |
| method | `ContinuityStore._locked` | `(self, *, exclusive)` | Cross-proces-lås på en sidefil. DELT for hver forbindelse (læsere og skrivere), EKSKLUSIV for | [src](../../../core/services/continuity_store.py#L139) |
| method | `ContinuityStore._busy` | `(exc)` | — | [src](../../../core/services/continuity_store.py#L164) |
| method | `ContinuityStore._tx` | `(self)` | — | [src](../../../core/services/continuity_store.py#L169) |
| method | `ContinuityStore._read` | `(self)` | — | [src](../../../core/services/continuity_store.py#L190) |
| method | `ContinuityStore.transaction` | `(self)` | En skrive-transaktion (BEGIN IMMEDIATE) til moduler der har egne tabeller i samme fil. | [src](../../../core/services/continuity_store.py#L199) |
| method | `ContinuityStore.reader` | `(self)` | — | [src](../../../core/services/continuity_store.py#L203) |
| method | `ContinuityStore.now_iso` | `(self)` | — | [src](../../../core/services/continuity_store.py#L206) |
| method | `ContinuityStore.add_observation` | `(self, obs)` | — | [src](../../../core/services/continuity_store.py#L210) |
| method | `ContinuityStore.observations` | `(self, *, since_ingest_id=…, limit=…)` | — | [src](../../../core/services/continuity_store.py#L239) |
| method | `ContinuityStore.all_observations` | `(self, *, page=…)` | ALLE observationer i indtagelsesrækkefølge, læst side for side. | [src](../../../core/services/continuity_store.py#L249) |
| method | `ContinuityStore.max_bus_seq` | `(self)` | Højeste eventbus-position der er indtaget (0 hvis ingen). Slået op direkte, ikke ud fra en afkortet læsning. | [src](../../../core/services/continuity_store.py#L270) |
| method | `ContinuityStore.last_bus_time` | `(self)` | Kildetiden på den nyeste observation fra bussen, eller None hvis bussen aldrig har været overvåget. | [src](../../../core/services/continuity_store.py#L281) |
| method | `ContinuityStore.max_ingest_id` | `(self)` | — | [src](../../../core/services/continuity_store.py#L287) |
| method | `ContinuityStore.acquire_lease` | `(self, partition, holder, ttl_s)` | Generation hvis holderen nu har leasen, ellers None. | [src](../../../core/services/continuity_store.py#L293) |
| method | `ContinuityStore.renew_lease` | `(self, partition, holder, generation, ttl_s)` | — | [src](../../../core/services/continuity_store.py#L322) |
| method | `ContinuityStore.publish` | `(self, rev, *, lease_generation, holder, privacy_owner, privacy_generation)` | Publicér ÉN hel revision, eller intet. Afviser en gammel skriver (lease/generation), | [src](../../../core/services/continuity_store.py#L338) |
| method | `ContinuityStore.current_revision` | `(self, partition)` | — | [src](../../../core/services/continuity_store.py#L390) |
| method | `ContinuityStore.purge_source` | `(self, source, *, reason)` | Slet en kilde: tombstone nøglerne, fjern observationerne, blank ALLE afledte | [src](../../../core/services/continuity_store.py#L410) |
| method | `ContinuityStore._blank_revisions` | `(conn)` | — | [src](../../../core/services/continuity_store.py#L433) |
| method | `ContinuityStore._bump` | `(conn, owner_id)` | — | [src](../../../core/services/continuity_store.py#L440) |
| method | `ContinuityStore.export_snapshot` | `(self, dest)` | — | [src](../../../core/services/continuity_store.py#L447) |
| method | `ContinuityStore.restore_snapshot` | `(self, snapshot_path)` | Gendan en (ældre) snapshot UDEN at lade det slettede genopstå. | [src](../../../core/services/continuity_store.py#L458) |
| method | `ContinuityStore._read_consent` | `(live)` | (tabel, create-sql, index-sql, rækker) for hver samtykketabel live-filen HAR; en tabel der ikke findes har intet at bevare. | [src](../../../core/services/continuity_store.py#L502) |
| method | `ContinuityStore._overlay_and_verify` | `(self, path, tombstones, generations, leases, consent=…)` | — | [src](../../../core/services/continuity_store.py#L514) |
| method | `ContinuityStore._verify_copy` | `(path)` | Den færdige kopi skal være hel og må ikke indeholde en eneste tombstonet observation, | [src](../../../core/services/continuity_store.py#L551) |
| method | `ContinuityStore.tombstone` | `(self, obs_id, *, source, reason)` | Marker en nøgle som slettet. Gemmer kun hash og kilde, aldrig indhold. | [src](../../../core/services/continuity_store.py#L567) |
| method | `ContinuityStore.privacy_generation` | `(self, owner_id)` | Ejerens egen generation plus den globale («*»): en global bump rammer alle. | [src](../../../core/services/continuity_store.py#L575) |
| method | `ContinuityStore.bump_privacy_generation` | `(self, owner_id)` | — | [src](../../../core/services/continuity_store.py#L593) |

## `core/services/continuity_surface.py`
_Continuity-v1 inkrement 5: Centralens flade for kontinuitet (owner-view, skrivebeskyttet)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_continuity_surface` | `(*, now=…)` | Kontinuitetsoverblikket PLUS ``ttft`` (TTFT-målingen, jarvis-ttft-20261230): ejerens egne tidslinjer, nyeste først. | [src](../../../core/services/continuity_surface.py#L16) |
| function | `_continuity_overview` | `(*, now=…)` | — | [src](../../../core/services/continuity_surface.py#L31) |

## `core/services/continuity_switches.py`
_Continuity-v1 inkrement 5: uafhængige afbrydere og rollback (spec §11)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kv_get` | `(key, default)` | — | [src](../../../core/services/continuity_switches.py#L59) |
| function | `_kv_set` | `(key, value)` | — | [src](../../../core/services/continuity_switches.py#L69) |
| class | `SetResult` | `` | — | [src](../../../core/services/continuity_switches.py#L76) |
| class | `Switches` | `` | — | [src](../../../core/services/continuity_switches.py#L81) |
| method | `Switches.__init__` | `(self, store, *, clock, kv_get=…, kv_set=…)` | — | [src](../../../core/services/continuity_switches.py#L82) |
| method | `Switches._stamp` | `(self)` | — | [src](../../../core/services/continuity_switches.py#L94) |
| method | `Switches._log` | `(self, path, action, by, reason, evidence)` | — | [src](../../../core/services/continuity_switches.py#L97) |
| method | `Switches.is_on` | `(self, path)` | — | [src](../../../core/services/continuity_switches.py#L105) |
| method | `Switches.set` | `(self, path, on, *, by, reason=…)` | — | [src](../../../core/services/continuity_switches.py#L109) |
| method | `Switches.rollback` | `(self, paths, *, reason, evidence_refs=…)` | Sluk de navngivne stier med det samme. Intet slettes; beviser og kø bevares. Idempotent. | [src](../../../core/services/continuity_switches.py#L120) |
| method | `Switches.source_enabled` | `(self, name)` | — | [src](../../../core/services/continuity_switches.py#L134) |
| method | `Switches.set_source` | `(self, name, on, *, by, reason=…)` | — | [src](../../../core/services/continuity_switches.py#L139) |
| method | `Switches.log` | `(self)` | — | [src](../../../core/services/continuity_switches.py#L154) |

## `core/services/continuity_views.py`
_Continuity-v1 inkrement 2: autoriserede visninger pr. modtager (R4)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `scope_visible` | `(scope, audience)` | Må dette publikum se en post med dette scope? | [src](../../../core/services/continuity_views.py#L24) |
| function | `_visible` | `(items, audience)` | — | [src](../../../core/services/continuity_views.py#L49) |
| function | `_empty_view` | `(status, revision=…)` | — | [src](../../../core/services/continuity_views.py#L53) |
| function | `authorized_view` | `(rev, audience)` | Visningen for ét publikum. Ren funktion: ingen cache, ingen sideeffekt. | [src](../../../core/services/continuity_views.py#L61) |
| function | `authorized_view_current` | `(store, partition, audience)` | Visningen af den NUVÆRENDE revision, eller en tom ``refresh_pending`` hvis dens | [src](../../../core/services/continuity_views.py#L84) |

## `core/services/continuity_vocabulary.py`
_Continuity-v1 inkrement 3: ejer-bundet ordforråd (aliasser) med regression, versioner og fortryd._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Result` | `` | — | [src](../../../core/services/continuity_vocabulary.py#L62) |
| function | `_render_fixed` | `(label)` | Det faste faktasæt, gengivet med en given navne-afbildning. | [src](../../../core/services/continuity_vocabulary.py#L71) |
| function | `invariants_hold` | `(plain, aliased, *, subject, alias)` | Teksten med aliasset må kun afvige fra den uden ved selve navnet: tal, tider, negationer, | [src](../../../core/services/continuity_vocabulary.py#L99) |
| class | `Vocabulary` | `` | — | [src](../../../core/services/continuity_vocabulary.py#L109) |
| method | `Vocabulary.__init__` | `(self, store, *, clock)` | — | [src](../../../core/services/continuity_vocabulary.py#L110) |
| method | `Vocabulary._now` | `(self)` | — | [src](../../../core/services/continuity_vocabulary.py#L117) |
| method | `Vocabulary.propose_alias` | `(self, owner_id, subject, alias, *, visible_subjects, source=…)` | — | [src](../../../core/services/continuity_vocabulary.py#L121) |
| method | `Vocabulary.approve_alias` | `(self, rule_id, *, approved_by)` | — | [src](../../../core/services/continuity_vocabulary.py#L165) |
| method | `Vocabulary.reject_alias` | `(self, rule_id)` | — | [src](../../../core/services/continuity_vocabulary.py#L190) |
| method | `Vocabulary.undo_alias` | `(self, owner_id, subject)` | Fortryd den aktive regel og genskab den forrige ordlyd (hvis der var en). | [src](../../../core/services/continuity_vocabulary.py#L197) |
| method | `Vocabulary.label_for` | `(self, owner_id)` | Navne-afbildning for ÉN ejer: kun godkendte regler; et forslag er aldrig aktivt. | [src](../../../core/services/continuity_vocabulary.py#L213) |
| method | `Vocabulary.history` | `(self, owner_id, subject)` | — | [src](../../../core/services/continuity_vocabulary.py#L222) |

## `core/services/continuity_voice.py`
_Continuity-v1 inkrement 3: lukkede danske sætninger af en autoriseret visning._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Clause` | `` | — | [src](../../../core/services/continuity_voice.py#L45) |
| class | `LocalAnswer` | `` | — | [src](../../../core/services/continuity_voice.py#L53) |
| method | `LocalAnswer.text` | `(self)` | — | [src](../../../core/services/continuity_voice.py#L57) |
| method | `LocalAnswer.evidence_ids` | `(self)` | — | [src](../../../core/services/continuity_voice.py#L61) |
| function | `clean` | `(text, limit=…)` | Fjern kontroltegn og linjeskift og afkort: tekst fra en kilde er data, ikke formatering. | [src](../../../core/services/continuity_voice.py#L73) |
| function | `_cap` | `(text)` | — | [src](../../../core/services/continuity_voice.py#L78) |
| function | `fmt_time` | `(iso)` | — | [src](../../../core/services/continuity_voice.py#L82) |
| function | `_count` | `(n, one, many)` | — | [src](../../../core/services/continuity_voice.py#L86) |
| function | `fmt_duration` | `(seconds)` | — | [src](../../../core/services/continuity_voice.py#L91) |
| function | `_fresh` | `(iso, now)` | — | [src](../../../core/services/continuity_voice.py#L102) |
| function | `status_clause` | `(view, *, provider_status, now)` | Guard: et nyligt runtime-signal OG aktuelt udbyderbevis. Ellers intet. | [src](../../../core/services/continuity_voice.py#L108) |
| function | `change_clauses` | `(view, *, label)` | Guard: en matchet åbning og genoprettelse for samme emne med pålidelige tidsstempler. | [src](../../../core/services/continuity_voice.py#L124) |
| function | `obligation_clauses` | `(view, *, label, now)` | En åben forpligtelse nævnes. En OVERVÅGNING lover «jeg følger stadig» KUN med frisk dækning | [src](../../../core/services/continuity_voice.py#L148) |
| function | `safe_reason` | `(reason)` | Kun en kendt årsagskategori gengives; alt andet er «declared». Gælder også det der sendes til | [src](../../../core/services/continuity_voice.py#L181) |
| function | `uncertainty_clauses` | `(view, *, label)` | Guard: et UDTRYKKELIGT dækningshul. En årsag nævnes kun hvis den er en kendt kategori; | [src](../../../core/services/continuity_voice.py#L187) |
| function | `pending_clause` | `(view)` | Ingen publiceret eller en forældet tilstand: svar IKKE ud fra den gamle. | [src](../../../core/services/continuity_voice.py#L217) |
| function | `unknown_clause` | `(*, available_actions)` | Tilbyd KUN handlinger der faktisk findes for denne bruger. | [src](../../../core/services/continuity_voice.py#L225) |

## `core/services/contract_evolution.py`
_Contract Evolution — Jarvis proposes changes to his own identity._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `propose_identity_change` | `(*, target_file, proposed_addition, rationale, confidence=…, evidence_count=…)` | Propose a change to SOUL.md, IDENTITY.md, or USER.md. | [src](../../../core/services/contract_evolution.py#L22) |
| function | `approve_proposal` | `(proposal_id)` | Mark a proposal as approved (MC action). | [src](../../../core/services/contract_evolution.py#L57) |
| function | `reject_proposal` | `(proposal_id)` | Mark a proposal as rejected (MC action). | [src](../../../core/services/contract_evolution.py#L70) |
| function | `maybe_propose_identity_evolution` | `()` | Analyze personality vector trends and propose IDENTITY.md changes. | [src](../../../core/services/contract_evolution.py#L83) |
| function | `build_contract_evolution_surface` | `()` | — | [src](../../../core/services/contract_evolution.py#L148) |

## `core/services/contradiction_engine.py`
_Contradiction engine — detect semantic conflicts between commitments and reviews._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/contradiction_engine.py#L44) |
| function | `_tokens` | `(text)` | — | [src](../../../core/services/contradiction_engine.py#L48) |
| function | `_has_negation` | `(text)` | — | [src](../../../core/services/contradiction_engine.py#L52) |
| function | `_fetch_active_decisions` | `(*, limit=…)` | Return active behavioral_decisions with their directive text. | [src](../../../core/services/contradiction_engine.py#L56) |
| function | `_fetch_recent_self_reviews` | `(*, hours=…, limit=…)` | Return cognitive_self_reviews from the last `hours` hours. | [src](../../../core/services/contradiction_engine.py#L76) |
| function | `_timedelta` | `(*, hours)` | — | [src](../../../core/services/contradiction_engine.py#L97) |
| function | `_critique_texts_from_review` | `(review)` | Extract per-lesson + next_focus strings as candidate critique texts. | [src](../../../core/services/contradiction_engine.py#L102) |
| function | `detect_contradictions` | `(*, max_findings=…)` | Find semantic contradictions between active decisions and recent reviews. | [src](../../../core/services/contradiction_engine.py#L121) |
| function | `run_contradiction_tick` | `()` | One detection cycle. Publishes contradiction.detected events. | [src](../../../core/services/contradiction_engine.py#L178) |
| function | `build_contradiction_engine_surface` | `(*, limit=…)` | Mission-control/read-surface for semantic contradiction detection. | [src](../../../core/services/contradiction_engine.py#L212) |

## `core/services/contradiction_resolver.py`
_Contradiction resolver (spec 2026-07-10)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_meaningful_overlap` | `(finding)` | Overlap-tokens uden stopord og rene tal — kun disse tæller som ægte signal. | [src](../../../core/services/contradiction_resolver.py#L44) |
| function | `_confidence` | `(finding)` | — | [src](../../../core/services/contradiction_resolver.py#L55) |
| function | `pick_survivor` | `(finding)` | Authority-first, recency-tiebreak. Decision og self-review-critique er begge | [src](../../../core/services/contradiction_resolver.py#L64) |
| function | `classify_tier` | `(finding)` | 'auto' | 'escalate'. Escalate naar den tabende beslutning roerer identitet/ | [src](../../../core/services/contradiction_resolver.py#L79) |
| function | `_apply_supersede` | `(decision_id, *, review_id, rule)` | Marker den tabende decision superseded (status-flip, reversibel, aldrig slettet). | [src](../../../core/services/contradiction_resolver.py#L92) |
| function | `revert_supersede` | `(decision_id)` | Owner-reversal (Central-CLI): superseded → active igen. | [src](../../../core/services/contradiction_resolver.py#L121) |
| function | `_write_escalation_proposal` | `(finding, *, rule, seen)` | Escalate-tier: publicer et resolution-FORSLAG (muterer intet). Deduppet pr. | [src](../../../core/services/contradiction_resolver.py#L140) |
| function | `resolve_contradictions` | `(*, live)` | Resolve modsigelser. ``live=True`` muterer (supersede); ``live=False`` er | [src](../../../core/services/contradiction_resolver.py#L162) |
| function | `run_resolver_tick` | `()` | Cadence-indgang. Kaldes gennem central().decide saa Centralen ER aktoeren; gate_enforcement | [src](../../../core/services/contradiction_resolver.py#L200) |
| function | `build_contradiction_resolver_surface` | `(*, limit=…)` | Side-effect-fri read-surface til Central-CLI (jc raw /central/contradictions). | [src](../../../core/services/contradiction_resolver.py#L226) |

## `core/services/conversation_history.py`
_Originale brugerbeskeder fra én læsbar session, uden navigationscache eller modelkald._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_user_turns` | `(session_id, *, before=…, clip_limit=…)` | [(message_id, text)] for user-beskederne i kronologisk orden. Self-safe → []. | [src](../../../core/services/conversation_history.py#L9) |
| function | `get_context_turns` | `(session_id, *, before=…)` | Stop før den aktuelle række. Ved en endnu ikke gemt tur er historikken allerede tidligere. | [src](../../../core/services/conversation_history.py#L47) |

## `core/services/conversation_lookback.py`
_Tilbageblik efter stilhed — saml løse ender op fra en afsluttet samtale._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Message` | `` | — | [src](../../../core/services/conversation_lookback.py#L122) |
| class | `OpenLoop` | `` | — | [src](../../../core/services/conversation_lookback.py#L143) |
| function | `_clean` | `(text, limit=…)` | — | [src](../../../core/services/conversation_lookback.py#L157) |
| function | `_sentences` | `(text)` | — | [src](../../../core/services/conversation_lookback.py#L164) |
| function | `_identities` | `(text)` | — | [src](../../../core/services/conversation_lookback.py#L168) |
| function | `_content_words` | `(text)` | — | [src](../../../core/services/conversation_lookback.py#L177) |
| function | `_bound_to` | `(source_text, evidence_text)` | Er evidensbeskeden bundet til kildens identitet/objekt? | [src](../../../core/services/conversation_lookback.py#L184) |
| function | `_pattern_hit_not_negated` | `(text, patterns)` | Mønster-træf hvor negationen er lokal til sætningen FØR træffet. | [src](../../../core/services/conversation_lookback.py#L196) |
| function | `_fulfilled_later` | `(source, later)` | Identitetsbundet indfrielse senere i samtalen. | [src](../../../core/services/conversation_lookback.py#L210) |
| function | `_question_answered` | `(index, msgs)` | Svar på et spørgsmål kræver binding, ikke bare efterfølgelse. | [src](../../../core/services/conversation_lookback.py#L231) |
| function | `_resolve_deadline` | `(msg, now)` | (tekst, ISO-dato) for en frist i beskeden, eller None. | [src](../../../core/services/conversation_lookback.py#L272) |
| function | `_loop_identity` | `(kind, msg, position, extra=…)` | — | [src](../../../core/services/conversation_lookback.py#L330) |
| function | `extract_open_loops` | `(messages, *, now=…)` | Løse ender i én samtale, i samtaleorden, dedupliceret på identitet. | [src](../../../core/services/conversation_lookback.py#L338) |
| function | `build_candidate_text` | `(loops)` | Én kort kandidat-tekst, eller tom streng når der intet er at samle op. | [src](../../../core/services/conversation_lookback.py#L378) |
| function | `candidate_id_for` | `(loops, *, session_id, user_id, workspace)` | Stabil kandidat-identitet: samme løkker+ejer ⇒ samme id, på tværs | [src](../../../core/services/conversation_lookback.py#L408) |
| function | `should_look_back` | `(messages, *, now, quiet_minutes=…, last_seen_message_id=…)` | — | [src](../../../core/services/conversation_lookback.py#L419) |
| function | `_marker_key` | `(workspace, user_id, session_id, last_message_id=…)` | — | [src](../../../core/services/conversation_lookback.py#L449) |
| function | `_connect` | `()` | — | [src](../../../core/services/conversation_lookback.py#L453) |
| function | `_state_value` | `(state, last_message_id, *, now, candidate_id=…, attempts=…, outcome=…)` | — | [src](../../../core/services/conversation_lookback.py#L459) |
| function | `_parse_state` | `(raw)` | — | [src](../../../core/services/conversation_lookback.py#L476) |
| function | `_read_state` | `(key)` | Markør-tilstand. Kaster ved DB-fejl: ukendt tilstand må ikke læses | [src](../../../core/services/conversation_lookback.py#L490) |
| function | `_claim` | `(key, last_message_id, candidate_id, now)` | Atomisk lease-claim. Kun én worker vinder; et udløbet claim eller | [src](../../../core/services/conversation_lookback.py#L501) |
| function | `_finish_claim` | `(key, last_message_id, candidate_id, now, *, outcome)` | claimed → done, kun for den kandidat der ejer claimet. | [src](../../../core/services/conversation_lookback.py#L546) |
| function | `_release_claim` | `(key, last_message_id, candidate_id, now)` | claimed → retry med backoff. Afvist enqueue taber ikke løkken, | [src](../../../core/services/conversation_lookback.py#L563) |
| function | `_write_done` | `(key, last_message_id, now, *, outcome)` | Done uden forudgående claim (ingen løkker). Overtager kun et | [src](../../../core/services/conversation_lookback.py#L580) |
| function | `_flag_enabled` | `()` | — | [src](../../../core/services/conversation_lookback.py#L619) |
| function | `_owner_scope` | `()` | Autoritativ ejer + workspace fra identitetslaget. | [src](../../../core/services/conversation_lookback.py#L686) |
| function | `_owner_aliases` | `(owner)` | Alle id-formater ejeren kan stå med i chat_sessions.owner_user_id. | [src](../../../core/services/conversation_lookback.py#L708) |
| function | `_load_recent_sessions` | `(limit=…, max_sessions=…, *, now=…, quiet_minutes=…)` | Berettigede stille sessioner — eligibility FØR limit, scopet til ejeren. | [src](../../../core/services/conversation_lookback.py#L729) |
| function | `_session_last_message_id` | `(session_id)` | — | [src](../../../core/services/conversation_lookback.py#L870) |
| function | `_enqueue` | `(text, *, session_id, user_id, candidate_id)` | — | [src](../../../core/services/conversation_lookback.py#L880) |
| function | `_publish` | `(kind, payload)` | Beslutnings-telemetri til eventbus/Centralen. Metadata only: | [src](../../../core/services/conversation_lookback.py#L893) |
| function | `_session_ref` | `(session_id)` | — | [src](../../../core/services/conversation_lookback.py#L905) |
| function | `tick` | `(_seconds=…, *, now=…, loader=…, enqueue=…, enabled=…, quiet_minutes=…, read_state=…, claim=…, finish_claim=…, release_claim=…, write_done=…, revalidate=…, publish=…)` | Ét tilbageblik-pas. Selv-sikker: kaster aldrig ind i heartbeat, | [src](../../../core/services/conversation_lookback.py#L909) |

## `core/services/conversation_rhythm.py`
_Conversation Rhythm — tracks conversation signature patterns._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `classify_conversation` | `(*, turn_count, correction_count, avg_message_length, duration_minutes, outcome_status)` | Classify the conversation rhythm pattern. | [src](../../../core/services/conversation_rhythm.py#L20) |
| function | `track_conversation_rhythm` | `(*, run_id, session_id=…, turn_count=…, correction_count=…, avg_message_length=…, duration_minutes=…, outcome_status=…)` | Track and classify the conversation rhythm. | [src](../../../core/services/conversation_rhythm.py#L40) |
| function | `build_conversation_rhythm_surface` | `()` | — | [src](../../../core/services/conversation_rhythm.py#L74) |

## `core/services/conversation_topics.py`
_Conversation-continuity topics, deliberately separate from world truth._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `record_conversation_topic` | `(*, canonical_key, title, summary=…, source_kind=…, session_id=…, run_id=…)` | — | [src](../../../core/services/conversation_topics.py#L14) |
| function | `list_conversation_topics` | `(*, limit=…)` | — | [src](../../../core/services/conversation_topics.py#L43) |

