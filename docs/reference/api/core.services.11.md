# `core.services.11` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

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
| function | `_dansk_terms` | `(text)` | — | [src](../../../core/services/contextual_resolution.py#L42) |
| function | `_coverage` | `(query, text)` | — | [src](../../../core/services/contextual_resolution.py#L52) |
| class | `PriorResolution` | `` | Forrige turs resolution som EKSPLICIT input til ``resolve_context``. | [src](../../../core/services/contextual_resolution.py#L96) |
| method | `PriorResolution.run_binding_verified` | `(self)` | Kun en verificeret run-binding er autoritativ relationel evidens. | [src](../../../core/services/contextual_resolution.py#L119) |
| function | `_continuity_score` | `(axes, strength)` | Betinget kontinuitetsstøtte: 0 uden semantik, ellers sem/(sem+FLOOR). | [src](../../../core/services/contextual_resolution.py#L124) |
| class | `Candidate` | `` | — | [src](../../../core/services/contextual_resolution.py#L134) |
| method | `Candidate.as_dict` | `(self)` | — | [src](../../../core/services/contextual_resolution.py#L145) |
| class | `Resolution` | `` | — | [src](../../../core/services/contextual_resolution.py#L159) |
| method | `Resolution.as_dict` | `(self)` | — | [src](../../../core/services/contextual_resolution.py#L171) |
| function | `contextual_resolution_enabled` | `()` | — | [src](../../../core/services/contextual_resolution.py#L183) |
| function | `set_contextual_resolution_enabled` | `(enabled)` | — | [src](../../../core/services/contextual_resolution.py#L187) |
| function | `_weighted` | `(axes)` | — | [src](../../../core/services/contextual_resolution.py#L193) |
| function | `_recency_from_ts` | `(ts, now)` | — | [src](../../../core/services/contextual_resolution.py#L210) |
| function | `_provenance` | `(ref)` | Strukturelt anker (server-skrevet id) — rå tekstmønstre tæller ikke. | [src](../../../core/services/contextual_resolution.py#L224) |
| function | `_task_letters` | `(text)` | — | [src](../../../core/services/contextual_resolution.py#L254) |
| function | `_schedule_anchor` | `(label, turns)` | Kræv entydigt langt navn, tilsvarende kort formulering og en selvstændig overskrift. | [src](../../../core/services/contextual_resolution.py#L258) |
| function | `_milestone_candidates` | `(query, session_id, *, before=…)` | Rangér originale ture før afgrænsning, med aktualitet fra hele tidslinjen. | [src](../../../core/services/contextual_resolution.py#L274) |
| function | `_open_loop_candidates` | `(query, now)` | — | [src](../../../core/services/contextual_resolution.py#L390) |
| function | `_thread_candidates` | `(query, now)` | — | [src](../../../core/services/contextual_resolution.py#L430) |
| function | `_recall_candidates` | `(query, session_id, now)` | — | [src](../../../core/services/contextual_resolution.py#L472) |
| function | `_timing_result` | `(res, timings, started)` | — | [src](../../../core/services/contextual_resolution.py#L511) |
| function | `_er_aktuelt_besked` | `(c, aktuel_id, aktuel_tekst=…, *, tillad_tekst_fallback=…)` | Er kandidaten den AKTUELLE besked — af identitet, ikke af tekst? | [src](../../../core/services/contextual_resolution.py#L517) |
| function | `resolve_context` | `(user_message, *, session_id=…, token_budget=…, now=…, current_message_id=…, prior=…)` | Resolvér relevant kontekst for én besked. Fail-closed: fejl → abstention. | [src](../../../core/services/contextual_resolution.py#L547) |
| function | `select_candidates` | `(candidates, *, user_message=…, session_id=…, current_message_id=…, prior=…, budget=…, consulted=…, timings=…, prior_entydig=…)` | Valglogikken — ÉN implementering, delt af runtime og evaluering. | [src](../../../core/services/contextual_resolution.py#L617) |
| function | `format_resolution` | `(res)` | Kompakt tekstblok for en Resolution — delt af P2 og chat-kontrakten (P3). | [src](../../../core/services/contextual_resolution.py#L780) |
| function | `_norm_tekst` | `(text)` | — | [src](../../../core/services/contextual_resolution.py#L795) |
| function | `_aktuelt_besked_id` | `(session_id)` | Den aktuelle brugerbeskeds autoritative identitet (message_id). | [src](../../../core/services/contextual_resolution.py#L799) |
| function | `filtrer_dubletter` | `(res, *, user_message, session_id=…, current_message_id=…)` | Fjern poster hvis indhold prompten allerede bærer. | [src](../../../core/services/contextual_resolution.py#L824) |
| function | `build_context_resolution_section` | `(user_message, session_id=…)` | Kompakt dynamisk-hale-sektion. Tom når flaget er fra eller resolveren abstenérer. | [src](../../../core/services/contextual_resolution.py#L876) |

## `core/services/contextual_resolution_chat.py`
_Contextual Resolution — Chat Mode-kontrakten (P3, L2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_emit_timing` | `(session_id, res)` | Én målelinje pr. kald med samme korrelations-id som hale-timingen. | [src](../../../core/services/contextual_resolution_chat.py#L34) |
| function | `build_chat_mode_contract_section` | `(user_message, session_id=…)` | Chat-lanens kontrakt + relevansvalgt kontekst. Tom når intet er relevant. | [src](../../../core/services/contextual_resolution_chat.py#L58) |

## `core/services/contextual_resolution_code.py`
_Contextual Resolution — Code Mode-kontrakten (P4, L3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_in_code_scope` | `()` | — | [src](../../../core/services/contextual_resolution_code.py#L33) |
| function | `build_code_mode_contract_section` | `(user_message, session_id=…)` | Code-lanens kontrakt + relevansvalgt kontekst. Tom uden for code-scope. | [src](../../../core/services/contextual_resolution_code.py#L39) |

## `core/services/contextual_resolution_continuity.py`
_Kontinuitet for Contextual Resolution — tidligere resolution som eksplicit input._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `PurgeResult` | `` | Resultatet af en rydning — skelner fejl fra nul matchende rækker. | [src](../../../core/services/contextual_resolution_continuity.py#L78) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/contextual_resolution_continuity.py#L94) |
| function | `ensure_tables` | `(conn)` | — | [src](../../../core/services/contextual_resolution_continuity.py#L98) |
| function | `_conn` | `(*, ensure=…)` | Frisk forbindelse pr. kald — aldrig den delte pool-forbindelse. | [src](../../../core/services/contextual_resolution_continuity.py#L191) |
| function | `_flag_er_til` | `()` | Er Contextual Resolution tændt? Kontinuitet er en del af den funktion. | [src](../../../core/services/contextual_resolution_continuity.py#L220) |
| function | `current_binding` | `()` | Kanonisk ejer og workspace fra den aktive kontekst — '' når ukendt. | [src](../../../core/services/contextual_resolution_continuity.py#L235) |
| function | `_resolve_binding` | `(owner_user_id, workspace_name)` | — | [src](../../../core/services/contextual_resolution_continuity.py#L248) |
| function | `current_message_id` | `(session_id)` | Den aktuelle besked-id — turn-nøglen sammen med session_id. | [src](../../../core/services/contextual_resolution_continuity.py#L261) |
| function | `entries_from_resolution` | `(res)` | Kompakt repræsentation af en Resolution til registrering. | [src](../../../core/services/contextual_resolution_continuity.py#L271) |
| function | `_thread_ids_from` | `(entries)` | Kun autoritative runtime-thread-id'er kan bære trådkontinuitet. | [src](../../../core/services/contextual_resolution_continuity.py#L286) |
| function | `_run_started_at` | `(conn, run_id)` | Runnens autoritative starttid fra ``visible_runs`` — ikke skrivetidspunktet. | [src](../../../core/services/contextual_resolution_continuity.py#L300) |
| function | `_session_findes` | `(conn, session_id)` | Findes sessionen? Kun en ``chat_sessions``-række gælder som bevis for liv. | [src](../../../core/services/contextual_resolution_continuity.py#L336) |
| function | `_run_binding_status` | `(conn, run_id, session_id, owner_user_id, workspace_name)` | Klassificér run-bindingen gennem den delte kontrol i chat_message_write. | [src](../../../core/services/contextual_resolution_continuity.py#L362) |
| function | `_run_binding_stemmer` | `(conn, run_id, session_id, owner_user_id, workspace_name)` | Stemmer run-bindingen? Kun en MODSTRIDENDE binding afvises. | [src](../../../core/services/contextual_resolution_continuity.py#L382) |
| function | `_upsert` | `(*, session_id, message_id, run_id, owner_user_id, workspace_name, field, payload, abstain=…)` | Skriv ét felt for én tur. | [src](../../../core/services/contextual_resolution_continuity.py#L396) |
| function | `record_selection` | `(*, session_id, message_id, run_id=…, selected=…, abstain=…, owner_user_id=…, workspace_name=…)` | Registrér hvad resolveren VALGTE (før filtrering/budget). | [src](../../../core/services/contextual_resolution_continuity.py#L529) |
| function | `record_injection` | `(*, session_id, message_id, run_id=…, injected=…, owner_user_id=…, workspace_name=…)` | Registrér hvad der FAKTISK blev injiceret i prompten — separat fra valget. | [src](../../../core/services/contextual_resolution_continuity.py#L561) |
| function | `record_outcome` | `(*, session_id, message_id, run_id=…, state=…)` | Registrér leverancens udfald for den tur der blev persisteret. | [src](../../../core/services/contextual_resolution_continuity.py#L591) |
| function | `record_run_outcome` | `(run_id, *, status)` | Knyt run-livscyklussens afslutning til kontinuitetstabellen. | [src](../../../core/services/contextual_resolution_continuity.py#L627) |
| function | `prior_for` | `(*, session_id, message_id, owner_user_id=…, workspace_name=…)` | Forrige TUR i samme (ejer, workspace, session) — aldrig samme besked. | [src](../../../core/services/contextual_resolution_continuity.py#L695) |
| function | `get_turn` | `(session_id, message_id)` | Rå række til diagnose/tests — ikke brugt af resolveren. | [src](../../../core/services/contextual_resolution_continuity.py#L762) |
| function | `summary` | `()` | Kompakt tilstand for hele tabellen — til Centralen og diagnose. | [src](../../../core/services/contextual_resolution_continuity.py#L797) |
| function | `emit_observation` | `()` | Send den kompakte tilstand til Centralen gennem den eksisterende observe-kanal. | [src](../../../core/services/contextual_resolution_continuity.py#L823) |
| function | `_session_owner` | `(conn, session_id)` | Ejer til tombstone-identitetsbinding — fra rækkerne, ellers chat_sessions. | [src](../../../core/services/contextual_resolution_continuity.py#L867) |
| function | `_escalate_pending` | `(session_id, attempts, error)` | Eskalér en vedvarende fejlet sletning til Centralen (persistent incident). | [src](../../../core/services/contextual_resolution_continuity.py#L895) |
| function | `_escalate_registration_failure` | `(session_id, error)` | En fejlet registrering af genforsøget selv skal kunne ses udefra. | [src](../../../core/services/contextual_resolution_continuity.py#L920) |
| function | `_record_pending` | `(session_id, error)` | Notér en fejlet sessionsrydning saa den kan genforsøges. | [src](../../../core/services/contextual_resolution_continuity.py#L947) |
| function | `_clear_pending` | `(session_id)` | — | [src](../../../core/services/contextual_resolution_continuity.py#L981) |
| function | `_tabel_findes` | `(conn, navn)` | Findes tabellen? Rydning maa ikke oprette skema — kun rydde det der er. | [src](../../../core/services/contextual_resolution_continuity.py#L994) |
| function | `_purge` | `(where, params, navn)` | — | [src](../../../core/services/contextual_resolution_continuity.py#L1007) |
| function | `purge_session` | `(session_id)` | Slet alle tur-registreringer for én session. | [src](../../../core/services/contextual_resolution_continuity.py#L1082) |
| function | `purge_owner` | `(owner_user_id)` | Slet alle tur-registreringer for én ejer (GDPR Art. 17). | [src](../../../core/services/contextual_resolution_continuity.py#L1101) |
| function | `purge_expired` | `(*, days=…, now=…)` | Slet tur-registreringer ældre end ``days`` — og tombstones efter alder. | [src](../../../core/services/contextual_resolution_continuity.py#L1113) |
| function | `retry_pending_purges` | `()` | Genforsøg sessionsrydninger der fejlede (dokumenteret vej tilbage). | [src](../../../core/services/contextual_resolution_continuity.py#L1129) |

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

## `core/services/continuity_ingest.py`
_Continuity-v1 inkrement 2: indtagelse, kilde-register og degraderet tilstand._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SourceSpec` | `` | — | [src](../../../core/services/continuity_ingest.py#L40) |
| class | `SourceRegistry` | `` | — | [src](../../../core/services/continuity_ingest.py#L46) |
| method | `SourceRegistry.__init__` | `(self)` | — | [src](../../../core/services/continuity_ingest.py#L47) |
| method | `SourceRegistry.register` | `(self, spec)` | — | [src](../../../core/services/continuity_ingest.py#L50) |
| method | `SourceRegistry.get` | `(self, name)` | — | [src](../../../core/services/continuity_ingest.py#L53) |
| function | `default_registry` | `()` | — | [src](../../../core/services/continuity_ingest.py#L67) |
| function | `bus_event_to_raw` | `(event)` | Map en eventbus-hændelse til en rå observation, eller None for det vi ikke kender. | [src](../../../core/services/continuity_ingest.py#L74) |
| class | `Ingestor` | `` | — | [src](../../../core/services/continuity_ingest.py#L94) |
| method | `Ingestor.__init__` | `(self, store, registry, *, clock, queue_limit=…)` | — | [src](../../../core/services/continuity_ingest.py#L95) |
| method | `Ingestor.pending_count` | `(self)` | — | [src](../../../core/services/continuity_ingest.py#L112) |
| method | `Ingestor.lost_count` | `(self)` | — | [src](../../../core/services/continuity_ingest.py#L116) |
| method | `Ingestor._build` | `(self, raw, spec)` | — | [src](../../../core/services/continuity_ingest.py#L120) |
| method | `Ingestor.ingest` | `(self, raw)` | — | [src](../../../core/services/continuity_ingest.py#L138) |
| method | `Ingestor._enqueue` | `(self, obs)` | — | [src](../../../core/services/continuity_ingest.py#L161) |
| method | `Ingestor.drain` | `(self)` | Tøm køen i rækkefølge, og skriv derefter de tabte intervaller. Returnerer antal bekræftede. | [src](../../../core/services/continuity_ingest.py#L172) |
| method | `Ingestor.catch_up` | `(self, bus, *, limit=…)` | Genlæs eventbussen fra den sidst indtagne position. Idempotent via dedupe-nøglen. | [src](../../../core/services/continuity_ingest.py#L199) |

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

## `core/services/continuity_projector.py`
_Continuity-v1 inkrement 2: deterministisk projektion af observationer til tilstand._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sort_key` | `(obs)` | — | [src](../../../core/services/continuity_projector.py#L64) |
| function | `is_time_uncertain` | `(obs, now)` | Ur i fremtiden, før 2020 eller markeret af indtagelsen: tiden kan ikke bruges til varigheder. | [src](../../../core/services/continuity_projector.py#L71) |
| function | `_kind_role` | `(kind)` | — | [src](../../../core/services/continuity_projector.py#L81) |
| function | `_episode_id` | `(subject, first_obs_id)` | — | [src](../../../core/services/continuity_projector.py#L91) |
| function | `build_episodes` | `(ordered, now)` | Episoder pr. (emne, scope) i forekomstrækkefølge. | [src](../../../core/services/continuity_projector.py#L97) |
| function | `build_coverage` | `(ordered, now, expected_intervals)` | Intervaller der IKKE er observeret, plus sidste gode observation pr. kilde. | [src](../../../core/services/continuity_projector.py#L144) |
| function | `build_obligations` | `(ordered)` | Åbne forpligtelser forbliver åbne indtil en GYLDIG lukning med evidens. | [src](../../../core/services/continuity_projector.py#L247) |
| function | `build_optional_groups` | `(ordered)` | — | [src](../../../core/services/continuity_projector.py#L288) |
| function | `rank_attention` | `(items, now)` | Klasse, så deadline (tidligst først, ingen sidst), så relevans, så alder (ældst først). | [src](../../../core/services/continuity_projector.py#L301) |
| function | `_attention_items` | `(episodes, obligations, active_subjects)` | — | [src](../../../core/services/continuity_projector.py#L320) |
| function | `compute_values` | `(observations, *, now, active_subjects=…, expected_intervals=…)` | — | [src](../../../core/services/continuity_projector.py#L345) |
| function | `_collect_evidence` | `(values)` | — | [src](../../../core/services/continuity_projector.py#L371) |
| class | `Projector` | `` | — | [src](../../../core/services/continuity_projector.py#L379) |
| method | `Projector.__init__` | `(self, store, *, clock, partition, active_subjects=…, expected_intervals=…)` | — | [src](../../../core/services/continuity_projector.py#L380) |
| method | `Projector.compute` | `(self)` | Tilstand udledt af ALLE observationer lige nu. Ingen publicering (task 5). | [src](../../../core/services/continuity_projector.py#L401) |
| method | `Projector.now_iso` | `(self)` | — | [src](../../../core/services/continuity_projector.py#L409) |
| method | `Projector.replay_values` | `(self)` | Tilstand genopbygget fra observationerne alene, uden at røre revisioner eller lease. | [src](../../../core/services/continuity_projector.py#L412) |
| method | `Projector.refresh` | `(self, *, holder, ttl_s=…)` | Beregn og publicér ÉN revision under leasen. None = intet publiceret (se last_outcome). | [src](../../../core/services/continuity_projector.py#L420) |

## `core/services/continuity_records.py`
_Continuity-v1 inkrement 2: rene datatyper for lokal kontinuitet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `parse_utc` | `(value)` | ISO-8601 med eksplicit zone → aware UTC. ValueError ellers. | [src](../../../core/services/continuity_records.py#L28) |
| function | `utc_iso` | `(moment)` | — | [src](../../../core/services/continuity_records.py#L42) |
| function | `make_owner_scope` | `(owner_id, mode)` | — | [src](../../../core/services/continuity_records.py#L46) |
| function | `parse_scope` | `(scope)` | ('', 'shared') for fælles; (ejer, mode) for privat; None for ugyldigt. | [src](../../../core/services/continuity_records.py#L54) |
| class | `Observation` | `` | — | [src](../../../core/services/continuity_records.py#L68) |
| method | `Observation.__post_init__` | `(self)` | — | [src](../../../core/services/continuity_records.py#L83) |
| method | `Observation.obs_id` | `(self)` | — | [src](../../../core/services/continuity_records.py#L97) |
| class | `Episode` | `` | — | [src](../../../core/services/continuity_records.py#L103) |
| class | `CoverageInterval` | `` | — | [src](../../../core/services/continuity_records.py#L119) |
| method | `CoverageInterval.__post_init__` | `(self)` | — | [src](../../../core/services/continuity_records.py#L128) |
| class | `Obligation` | `` | — | [src](../../../core/services/continuity_records.py#L134) |
| class | `Revision` | `` | — | [src](../../../core/services/continuity_records.py#L145) |
| class | `Audience` | `` | — | [src](../../../core/services/continuity_records.py#L160) |
| method | `Audience.__post_init__` | `(self)` | — | [src](../../../core/services/continuity_records.py#L166) |

## `core/services/continuity_store.py`
_Continuity-v1 inkrement 2: SQLite-lageret for lokal kontinuitet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_row_to_observation` | `(row)` | — | [src](../../../core/services/continuity_store.py#L86) |
| class | `ContinuityStore` | `` | — | [src](../../../core/services/continuity_store.py#L104) |
| method | `ContinuityStore.__init__` | `(self, path, *, clock)` | — | [src](../../../core/services/continuity_store.py#L105) |
| method | `ContinuityStore._tx` | `(self)` | — | [src](../../../core/services/continuity_store.py#L119) |
| method | `ContinuityStore._read` | `(self)` | — | [src](../../../core/services/continuity_store.py#L136) |
| method | `ContinuityStore.now_iso` | `(self)` | — | [src](../../../core/services/continuity_store.py#L144) |
| method | `ContinuityStore.add_observation` | `(self, obs)` | — | [src](../../../core/services/continuity_store.py#L148) |
| method | `ContinuityStore.observations` | `(self, *, since_ingest_id=…, limit=…)` | — | [src](../../../core/services/continuity_store.py#L177) |
| method | `ContinuityStore.max_ingest_id` | `(self)` | — | [src](../../../core/services/continuity_store.py#L187) |
| method | `ContinuityStore.acquire_lease` | `(self, partition, holder, ttl_s)` | Generation hvis holderen nu har leasen, ellers None. | [src](../../../core/services/continuity_store.py#L193) |
| method | `ContinuityStore.renew_lease` | `(self, partition, holder, generation, ttl_s)` | — | [src](../../../core/services/continuity_store.py#L222) |
| method | `ContinuityStore.publish` | `(self, rev, *, lease_generation, holder, privacy_owner, privacy_generation)` | Publicér ÉN hel revision, eller intet. Afviser en gammel skriver (lease/generation), | [src](../../../core/services/continuity_store.py#L238) |
| method | `ContinuityStore.current_revision` | `(self, partition)` | — | [src](../../../core/services/continuity_store.py#L290) |
| method | `ContinuityStore.purge_source` | `(self, source, *, reason)` | Slet en kilde: tombstone nøglerne, fjern observationerne, blank ALLE afledte | [src](../../../core/services/continuity_store.py#L310) |
| method | `ContinuityStore._blank_revisions` | `(conn)` | — | [src](../../../core/services/continuity_store.py#L333) |
| method | `ContinuityStore._bump` | `(conn, owner_id)` | — | [src](../../../core/services/continuity_store.py#L340) |
| method | `ContinuityStore.export_snapshot` | `(self, dest)` | — | [src](../../../core/services/continuity_store.py#L347) |
| method | `ContinuityStore.restore_snapshot` | `(self, snapshot_path)` | Gendan en (ældre) snapshot UDEN at lade det slettede genopstå. | [src](../../../core/services/continuity_store.py#L358) |
| method | `ContinuityStore.tombstone` | `(self, obs_id, *, source, reason)` | Marker en nøgle som slettet. Gemmer kun hash og kilde, aldrig indhold. | [src](../../../core/services/continuity_store.py#L398) |
| method | `ContinuityStore.privacy_generation` | `(self, owner_id)` | Ejerens egen generation plus den globale («*»): en global bump rammer alle. | [src](../../../core/services/continuity_store.py#L406) |
| method | `ContinuityStore.bump_privacy_generation` | `(self, owner_id)` | — | [src](../../../core/services/continuity_store.py#L424) |

## `core/services/continuity_views.py`
_Continuity-v1 inkrement 2: autoriserede visninger pr. modtager (R4)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `scope_visible` | `(scope, audience)` | — | [src](../../../core/services/continuity_views.py#L24) |
| function | `_visible` | `(items, audience)` | — | [src](../../../core/services/continuity_views.py#L36) |
| function | `_empty_view` | `(status, revision=…)` | — | [src](../../../core/services/continuity_views.py#L40) |
| function | `authorized_view` | `(rev, audience)` | Visningen for ét publikum. Ren funktion: ingen cache, ingen sideeffekt. | [src](../../../core/services/continuity_views.py#L48) |
| function | `authorized_view_current` | `(store, partition, audience)` | Visningen af den NUVÆRENDE revision, eller en tom ``refresh_pending`` hvis dens | [src](../../../core/services/continuity_views.py#L71) |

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
| function | `_safe_reason` | `(reason)` | — | [src](../../../core/services/continuity_voice.py#L181) |
| function | `uncertainty_clauses` | `(view, *, label)` | Guard: et UDTRYKKELIGT dækningshul. En årsag nævnes kun hvis den er en kendt kategori; | [src](../../../core/services/continuity_voice.py#L185) |
| function | `unknown_clause` | `(*, available_actions)` | Tilbyd KUN handlinger der faktisk findes for denne bruger. | [src](../../../core/services/continuity_voice.py#L215) |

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

## `core/services/copilot_catalogue.py`
_Hvad Copilot-abonnementet FAKTISK giver — spurgt, ikke antaget._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_api_token` | `()` | — | [src](../../../core/services/copilot_catalogue.py#L82) |
| function | `hent_modeller` | `(*, tving=…)` | Live-listen fra API'et. Tom liste hvis den ikke kan hentes. | [src](../../../core/services/copilot_catalogue.py#L90) |
| function | `_ensure_naabar` | `(conn)` | — | [src](../../../core/services/copilot_catalogue.py#L131) |
| function | `_naabar_i_db` | `(model)` | Den holdbare dom, eller `None` hvis den mangler/er for gammel. | [src](../../../core/services/copilot_catalogue.py#L143) |
| function | `_gem_naabar` | `(model, naabar)` | — | [src](../../../core/services/copilot_catalogue.py#L175) |
| function | `_naabar` | `(model, *, timeout_s=…)` | Svarer modellen overhovedet? ÉT lille kald, cachet et doegn. | [src](../../../core/services/copilot_catalogue.py#L192) |
| function | `_maalt_uegnet` | `()` | Modeller der ER proevet og ALDRIG svarede. | [src](../../../core/services/copilot_catalogue.py#L247) |
| function | `_brugbar` | `(m, *, uegnet=…)` | Kun modeller der kan KALDE VAERKTOEJER og er valgbare. | [src](../../../core/services/copilot_catalogue.py#L272) |
| function | `rangeret` | `(opgave=…, *, maks=…)` | Modeller til denne opgave, bedste foerst. | [src](../../../core/services/copilot_catalogue.py#L322) |

## `core/services/cost_optimization_daemon.py`
_D5 — Cost optimization daemon._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tick` | `()` | Run the cost optimization check cycle. | [src](../../../core/services/cost_optimization_daemon.py#L23) |
| function | `_load_budgets` | `()` | Read cost budget settings from runtime.json `extra` dict. | [src](../../../core/services/cost_optimization_daemon.py#L118) |
| function | `_emit` | `(kind, payload)` | Emit an eventbus event — defensive, never blocks. | [src](../../../core/services/cost_optimization_daemon.py#L133) |
| function | `_emit_savings_estimate` | `()` | Estimate potential savings from routing more calls to cheap lane. | [src](../../../core/services/cost_optimization_daemon.py#L142) |

## `core/services/council_deliberation_controller.py`
_Council Deliberation Controller — active agent dynamics inside deliberation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DeliberationResult` | `` | — | [src](../../../core/services/council_deliberation_controller.py#L30) |
| function | `_cosine_similarity` | `(a, b)` | Bag-of-words cosine similarity between two strings. Returns 0.0–1.0. | [src](../../../core/services/council_deliberation_controller.py#L39) |
| function | `_is_deadlocked` | `(round_outputs)` | Return True if round N is semantically similar to round N-2 (1-indexed rounds). | [src](../../../core/services/council_deliberation_controller.py#L56) |
| function | `_check_witness_escalation` | `(witness_output)` | Return True if the witness is requesting to escalate to active participant. | [src](../../../core/services/council_deliberation_controller.py#L65) |
| function | `build_witness_prompt` | `(*, transcript)` | Build the system prompt for the witness agent. | [src](../../../core/services/council_deliberation_controller.py#L70) |
| function | `_call_recruitment_llm` | `(*, topic, transcript)` | — | [src](../../../core/services/council_deliberation_controller.py#L81) |
| function | `_analyze_recruitment_need` | `(*, topic, transcript, active_members)` | Ask LLM if a new role is needed. Returns role name or None. | [src](../../../core/services/council_deliberation_controller.py#L93) |
| class | `DeliberationController` | `` | Manages a deliberation with witness escalation, recruitment, and deadlock handling. | [src](../../../core/services/council_deliberation_controller.py#L112) |
| method | `DeliberationController.__init__` | `(self, *, topic, members, max_rounds=…)` | — | [src](../../../core/services/council_deliberation_controller.py#L115) |
| method | `DeliberationController.run` | `(self)` | Run the full deliberation. Returns DeliberationResult. | [src](../../../core/services/council_deliberation_controller.py#L132) |
| method | `DeliberationController._run_round` | `(self)` | Run one round of deliberation. Override in subclasses for real agent execution. | [src](../../../core/services/council_deliberation_controller.py#L209) |
| method | `DeliberationController._synthesize` | `(self, *, forced=…)` | Produce council conclusion. Override in real integration. | [src](../../../core/services/council_deliberation_controller.py#L213) |

## `core/services/council_memory_service.py`
_Council Memory Service — persists council conclusions to COUNCIL_LOG.md._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_log_file` | `()` | — | [src](../../../core/services/council_memory_service.py#L16) |
| function | `append_council_conclusion` | `(*, topic, score, members, signals, transcript, conclusion, initiative)` | Append a council conclusion entry to COUNCIL_LOG.md. | [src](../../../core/services/council_memory_service.py#L20) |
| function | `read_all_entries` | `()` | Parse COUNCIL_LOG.md and return list of entry dicts. | [src](../../../core/services/council_memory_service.py#L51) |
| function | `_parse_entries` | `(content)` | Parse markdown content into list of entry dicts. | [src](../../../core/services/council_memory_service.py#L64) |
| function | `_parse_single_entry` | `(block)` | Parse a single markdown entry block. | [src](../../../core/services/council_memory_service.py#L78) |
| function | `_extract_section` | `(block, heading)` | Extract text content between a heading and the next heading. | [src](../../../core/services/council_memory_service.py#L122) |
| function | `build_council_memory_surface` | `()` | Mission Control surface — read-only meta-projection. | [src](../../../core/services/council_memory_service.py#L129) |

## `core/services/council_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_council_runtime_surface` | `()` | — | [src](../../../core/services/council_runtime.py#L10) |
| function | `_build_council_runtime_surface_uncached` | `()` | — | [src](../../../core/services/council_runtime.py#L18) |
| function | `build_council_runtime_from_sources` | `(*, subagent_ecology, affective_meta_state, epistemic_runtime_state, conflict_trace)` | — | [src](../../../core/services/council_runtime.py#L27) |
| function | `build_council_runtime_prompt_section` | `(surface=…)` | — | [src](../../../core/services/council_runtime.py#L107) |
| function | `_role_position` | `(*, role, affective, epistemic, conflict)` | — | [src](../../../core/services/council_runtime.py#L134) |
| function | `_derive_divergence_level` | `(role_positions)` | — | [src](../../../core/services/council_runtime.py#L177) |
| function | `_derive_recommendation` | `(role_positions)` | — | [src](../../../core/services/council_runtime.py#L188) |
| function | `_derive_recommendation_reason` | `(*, recommendation, divergence_level, affective, epistemic, conflict)` | — | [src](../../../core/services/council_runtime.py#L203) |
| function | `_derive_confidence` | `(*, recommendation, divergence_level, role_positions)` | — | [src](../../../core/services/council_runtime.py#L223) |
| function | `_derive_council_state` | `(*, role_positions, divergence_level)` | — | [src](../../../core/services/council_runtime.py#L237) |
| function | `_source_contributors` | `(*, ecology, affective, epistemic, conflict)` | — | [src](../../../core/services/council_runtime.py#L255) |
| function | `_guidance_for_council` | `(*, state)` | — | [src](../../../core/services/council_runtime.py#L305) |
| function | `_safe_subagent_ecology` | `()` | — | [src](../../../core/services/council_runtime.py#L319) |
| function | `_safe_affective_meta_state` | `()` | — | [src](../../../core/services/council_runtime.py#L329) |
| function | `_safe_epistemic_runtime_state` | `()` | — | [src](../../../core/services/council_runtime.py#L339) |
| function | `_safe_conflict_trace` | `()` | — | [src](../../../core/services/council_runtime.py#L349) |
| function | `get_latest_council_conclusion` | `()` | Return the most recent closed council session summary, or None. | [src](../../../core/services/council_runtime.py#L359) |

## `core/services/council_settlement.py`
_Et raad der blev afbrudt af en genstart skal AFREGNE — Fase 8._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `settle_interrupted_councils` | `()` | Afregn raad hvis proces beviseligt er vaek. Kaster aldrig. | [src](../../../core/services/council_settlement.py#L40) |
| function | `_luk_medlemmer` | `(council_id)` | Medlemmer der stadig venter paa et doedt raad skal ikke taelle med. | [src](../../../core/services/council_settlement.py#L99) |
| function | `_nu` | `()` | — | [src](../../../core/services/council_settlement.py#L129) |

## `core/services/counterfactual_engine.py`
_Counterfactual reflection orchestrator._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `run` | `(*, workspace_id=…, dry_run=…)` | One full pipeline cycle. Always returns a summary dict, never raises. | [src](../../../core/services/counterfactual_engine.py#L41) |
| function | `_dry_run_placeholder` | `(trigger)` | Phase 1: every unique trigger becomes a TODO counterfactual. | [src](../../../core/services/counterfactual_engine.py#L245) |
| function | `_failed_generation_placeholder` | `(trigger)` | Phase 2+: when LLM call fails, store with a marker so we can see frequency. | [src](../../../core/services/counterfactual_engine.py#L262) |
| function | `_dedup_filter` | `(triggers)` | Remove triggers whose cf_key is already stored in the DB. | [src](../../../core/services/counterfactual_engine.py#L279) |
| function | `_extract_json_from_llm` | `(text)` | Strip markdown fences and trim to outermost JSON object. | [src](../../../core/services/counterfactual_engine.py#L322) |
| function | `_generate_one_via_llm` | `(trigger)` | Single cheap-lane call to produce structured CF fields for one trigger. | [src](../../../core/services/counterfactual_engine.py#L335) |
| function | `_generate_counterfactuals_via_llm` | `(triggers)` | Phase 2 (2026-05-14): one cheap-lane LLM call per unique trigger. | [src](../../../core/services/counterfactual_engine.py#L389) |
| function | `_count_similar_trigger_events` | `(event_kind, *, window_days=…)` | Count eventbus rows of ``event_kind`` in the last ``window_days``. | [src](../../../core/services/counterfactual_engine.py#L439) |
| function | `_modulate_with_apophenia` | `(counterfactuals)` | Phase 3 (2026-05-14): rate each counterfactual via apophenia_guard. | [src](../../../core/services/counterfactual_engine.py#L461) |
| function | `_store_counterfactual` | `(*, workspace_id, **cf)` | INSERT OR IGNORE — UNIQUE(cf_key) makes this idempotent. | [src](../../../core/services/counterfactual_engine.py#L514) |
| function | `_publish_event` | `(*, cf_id, workspace_id, cluster_size, final_confidence, status, caused_by_trigger_id=…)` | Publish counterfactual event. If caused_by_trigger_id is given, | [src](../../../core/services/counterfactual_engine.py#L540) |
| function | `_publish_cycle_complete` | `(summary)` | — | [src](../../../core/services/counterfactual_engine.py#L571) |
| function | `classify_event_to_counterfactual` | `(event_kind, payload)` | Classify an event into a specific counterfactual, or None if no match. | [src](../../../core/services/counterfactual_engine.py#L637) |
| function | `generate_classified_counterfactual` | `(event_kind, payload)` | Convenience: classify event → persist counterfactual if matched. | [src](../../../core/services/counterfactual_engine.py#L699) |
| function | `generate_counterfactual` | `(*, trigger_type, anchor, source=…, confidence=…, cf_question=…, event_kind=…)` | Generate a counterfactual question from a trigger event. | [src](../../../core/services/counterfactual_engine.py#L719) |
| function | `generate_dream_counterfactual` | `(*, recent_decisions=…)` | Generate a speculative counterfactual during idle time. | [src](../../../core/services/counterfactual_engine.py#L787) |
| function | `narrativize_regret` | `(*, trigger_type, anchor, actual_outcome=…, time_cost=…)` | Turn a regret into a felt narrative, not just data. | [src](../../../core/services/counterfactual_engine.py#L810) |
| function | `narrativize_aspiration` | `(*, trigger_type, anchor, actual_outcome=…, positive_effect=…)` | Turn a success/kept-decision into an aspiration narrative. | [src](../../../core/services/counterfactual_engine.py#L834) |
| function | `build_counterfactual_surface` | `()` | — | [src](../../../core/services/counterfactual_engine.py#L867) |

## `core/services/counterfactual_engine_runtime.py`
_Daemon for periodic counterfactual reflection cycles._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_get_workspace_lock` | `(workspace_id)` | Lazy per-workspace lock. Same workspace_id always returns same Lock. | [src](../../../core/services/counterfactual_engine_runtime.py#L23) |
| function | `_run_one_cycle` | `(workspace_id)` | Acquire workspace lock, run engine, release. Never raises. | [src](../../../core/services/counterfactual_engine_runtime.py#L33) |
| function | `_list_active_workspaces` | `()` | Phase 1: only the default workspace. | [src](../../../core/services/counterfactual_engine_runtime.py#L62) |
| function | `_loop` | `()` | — | [src](../../../core/services/counterfactual_engine_runtime.py#L70) |
| function | `start_counterfactual_runtime` | `()` | Start the periodic-evaluation daemon. Idempotent — safe to call multiple times. | [src](../../../core/services/counterfactual_engine_runtime.py#L80) |
| function | `stop_counterfactual_runtime` | `()` | Signal the loop to exit. | [src](../../../core/services/counterfactual_engine_runtime.py#L93) |

## `core/services/counterfactual_predictions.py`
_Counterfactual → world-model prediction binding._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_extract_direction` | `(prediction)` | Læs forventet retning ud af en forudsigelse. | [src](../../../core/services/counterfactual_predictions.py#L85) |
| function | `_confidence_band` | `(numeric)` | Map a 0..1 confidence to the world-model band strings. | [src](../../../core/services/counterfactual_predictions.py#L110) |
| function | `_event_kind_is_observable` | `(kind)` | Findes mindst én række af ``kind`` i eventbus'en? | [src](../../../core/services/counterfactual_predictions.py#L128) |
| function | `_event_kind_baseline_count` | `(kind, *, days=…)` | Hvor mange hændelser af ``kind`` findes i baseline-vinduet? | [src](../../../core/services/counterfactual_predictions.py#L166) |
| function | `find_archived_prediction` | `(prediction_id)` | Slå en arkiveret forudsigelse op på dens oprindelige ID. | [src](../../../core/services/counterfactual_predictions.py#L211) |
| function | `bind_counterfactual_to_prediction` | `(*, cf_id, trigger_type, anchor=…, confidence=…, source=…, event_kind=…, expected_direction=…)` | Record a world-model prediction linked to a counterfactual. | [src](../../../core/services/counterfactual_predictions.py#L238) |
| function | `list_open_counterfactual_predictions` | `()` | Return all open predictions whose source=='counterfactual'. | [src](../../../core/services/counterfactual_predictions.py#L369) |
| function | `_is_horizon_expired` | `(prediction, now)` | Check if a prediction's horizon has passed (with grace period). | [src](../../../core/services/counterfactual_predictions.py#L387) |
| function | `_extract_event_kind` | `(prediction)` | Pull the event_kind tag out of a prediction. | [src](../../../core/services/counterfactual_predictions.py#L397) |
| function | `_frequency_verdict` | `(*, event_kind, created_at, expected_direction=…)` | Compare event_kind frequency before vs after the prediction's birth. | [src](../../../core/services/counterfactual_predictions.py#L417) |
| function | `sweep_expired_counterfactual_predictions` | `(*, now=…)` | Auto-resolve counterfactual predictions whose horizon has expired. | [src](../../../core/services/counterfactual_predictions.py#L524) |
| function | `build_counterfactual_predictions_surface` | `()` | Mission Control surface — read-only meta-projection. | [src](../../../core/services/counterfactual_predictions.py#L619) |
| function | `_emit_counterfactual_predictions_event` | `(kind, payload=…)` | Defensive scoped event emitter. | [src](../../../core/services/counterfactual_predictions.py#L634) |

## `core/services/counterfactual_self_simulation.py`
_Counterfactual self-simulation for post-run learning._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `simulate_from_latest_episode` | `()` | — | [src](../../../core/services/counterfactual_self_simulation.py#L21) |
| function | `simulate_from_episode` | `(episode)` | — | [src](../../../core/services/counterfactual_self_simulation.py#L28) |
| function | `build_counterfactual_surface` | `(*, limit=…)` | — | [src](../../../core/services/counterfactual_self_simulation.py#L71) |
| function | `build_counterfactual_prompt_section` | `(*, limit=…)` | — | [src](../../../core/services/counterfactual_self_simulation.py#L84) |
| function | `_decode_episode` | `(row)` | — | [src](../../../core/services/counterfactual_self_simulation.py#L101) |
| function | `_actual_action` | `(episode)` | — | [src](../../../core/services/counterfactual_self_simulation.py#L111) |
| function | `_alternatives_for_episode` | `(episode)` | — | [src](../../../core/services/counterfactual_self_simulation.py#L119) |
| function | `_preferred_policy` | `(episode, alternatives)` | — | [src](../../../core/services/counterfactual_self_simulation.py#L157) |
| function | `_confidence` | `(episode, alternatives)` | — | [src](../../../core/services/counterfactual_self_simulation.py#L166) |
| function | `_load_records` | `()` | — | [src](../../../core/services/counterfactual_self_simulation.py#L174) |
| function | `_save_simulation` | `(sim)` | — | [src](../../../core/services/counterfactual_self_simulation.py#L179) |
| function | `_feed_learning` | `(sim)` | — | [src](../../../core/services/counterfactual_self_simulation.py#L184) |

## `core/services/counterfactual_triggers.py`
_Trigger detection for counterfactual reflection._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `TriggerEvent` | `` | A regret-worthy event normalized for counterfactual processing. | [src](../../../core/services/counterfactual_triggers.py#L22) |
| function | `_key_self_review` | `(payload)` | — | [src](../../../core/services/counterfactual_triggers.py#L33) |
| function | `_key_conflict` | `(payload)` | Primary key for conflict.detected events. | [src](../../../core/services/counterfactual_triggers.py#L37) |
| function | `_key_decision` | `(payload)` | — | [src](../../../core/services/counterfactual_triggers.py#L60) |
| function | `_key_review` | `(payload)` | — | [src](../../../core/services/counterfactual_triggers.py#L64) |
| function | `_key_goal` | `(payload)` | — | [src](../../../core/services/counterfactual_triggers.py#L68) |
| function | `_key_decision_kept` | `(payload)` | — | [src](../../../core/services/counterfactual_triggers.py#L72) |
| function | `_key_conflict_resolved` | `(payload)` | — | [src](../../../core/services/counterfactual_triggers.py#L76) |
| function | `cf_key` | `(workspace_id, event_type, primary_key)` | First-pass dedup hash. Same workspace+type+key = same hash = skip. | [src](../../../core/services/counterfactual_triggers.py#L99) |
| function | `_extract_summary` | `(payload)` | — | [src](../../../core/services/counterfactual_triggers.py#L105) |
| function | `fetch_recent_aspiration_triggers` | `(*, workspace_id, lookback_minutes=…)` | Query events table for recent aspiration-worthy (positive) events. | [src](../../../core/services/counterfactual_triggers.py#L113) |
| function | `fetch_recent_triggers` | `(*, workspace_id, lookback_minutes=…)` | Query events table for recent regret-worthy events. | [src](../../../core/services/counterfactual_triggers.py#L164) |

## `core/services/cowork_dispatch.py`
_Cowork dispatch — runtime→app instruktioner (spec §18.5)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_app_instruction` | `(*, action, target_user, channel=…, payload=…, requester=…)` | Byg en struktureret app-instruktion. Rejser ValueError ved ugyldig action | [src](../../../core/services/cowork_dispatch.py#L17) |
| function | `dispatch_to_app` | `(*, action, target_user, channel=…, payload=…, requester=…)` | Byg + signalér en app-instruktion via eventbus. Appen udfører den lokalt. | [src](../../../core/services/cowork_dispatch.py#L38) |

## `core/services/cowork_feed.py`
_Cowork-feed: normaliserer items fra eksisterende kilder til én rolle-scopet_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_initiative_items` | `()` | Afventende initiativ-forslag fra initiative_queue. | [src](../../../core/services/cowork_feed.py#L13) |
| function | `_capability_items` | `()` | Afventende capability-/tool-godkendelses-requests (Mission Control surface). | [src](../../../core/services/cowork_feed.py#L23) |
| function | `_norm_initiative` | `(raw)` | — | [src](../../../core/services/cowork_feed.py#L34) |
| function | `_norm_capability` | `(raw)` | — | [src](../../../core/services/cowork_feed.py#L45) |
| function | `_proposal_items` | `()` | Afventende autonomy-proposals (prop-xxxxxx): commits, planer, prompt- | [src](../../../core/services/cowork_feed.py#L63) |
| function | `_norm_proposal` | `(raw)` | — | [src](../../../core/services/cowork_feed.py#L73) |
| function | `build_queue` | `(*, user_id, is_owner)` | Saml + normalisér + rolle-scope den fulde godkendelses-kø. | [src](../../../core/services/cowork_feed.py#L86) |
| function | `_all_plans` | `()` | Alle planer fra plan_proposals (normaliseret med trin-progress). | [src](../../../core/services/cowork_feed.py#L99) |
| function | `list_plans` | `(*, user_id, is_owner)` | — | [src](../../../core/services/cowork_feed.py#L121) |
| function | `list_active_agents` | `(*, limit=…)` | Aktive dispatch-agenter til cowork command center (§19.5). Læser | [src](../../../core/services/cowork_feed.py#L134) |
| function | `_all_todos` | `()` | Alle todos på tværs af sessioner (agent_todos er session-keyed). | [src](../../../core/services/cowork_feed.py#L157) |
| function | `list_todos_feed` | `(*, user_id, is_owner)` | Todos til cowork. Owner ser alle; member får [] (todos er ikke user- | [src](../../../core/services/cowork_feed.py#L178) |
| function | `_raw_channels` | `()` | Konfigurerede kanaler (online = konfigureret/aktiv). Live connection-state | [src](../../../core/services/cowork_feed.py#L186) |
| function | `channel_status` | `()` | — | [src](../../../core/services/cowork_feed.py#L205) |

## `core/services/creative_drift_daemon.py`
_Creative drift daemon — generates spontaneous, unexpected ideas unrelated to current tasks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tick_creative_drift_daemon` | `(fragments, *, skip_event_gate=…)` | Maybe generate a spontaneous associative idea. | [src](../../../core/services/creative_drift_daemon.py#L41) |
| function | `get_latest_drift` | `()` | — | [src](../../../core/services/creative_drift_daemon.py#L94) |
| function | `build_creative_drift_surface` | `()` | — | [src](../../../core/services/creative_drift_daemon.py#L98) |
| function | `_gather_concrete_anchor` | `()` | Returns (anchor_text, anchor_kind) — a single concrete thing to drift | [src](../../../core/services/creative_drift_daemon.py#L112) |
| function | `_generate_drift_idea` | `(fragments)` | — | [src](../../../core/services/creative_drift_daemon.py#L146) |
| function | `_store_drift` | `(idea, now)` | — | [src](../../../core/services/creative_drift_daemon.py#L205) |

## `core/services/creative_impulse_daemon.py`
_Creative Impulse — unasked-for creations._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/creative_impulse_daemon.py#L36) |
| function | `_creative_dir` | `()` | — | [src](../../../core/services/creative_impulse_daemon.py#L40) |
| function | `_load` | `()` | — | [src](../../../core/services/creative_impulse_daemon.py#L44) |
| function | `_save` | `(data)` | — | [src](../../../core/services/creative_impulse_daemon.py#L62) |
| function | `_dream_residue` | `()` | — | [src](../../../core/services/creative_impulse_daemon.py#L79) |
| function | `_current_signals` | `()` | — | [src](../../../core/services/creative_impulse_daemon.py#L93) |
| function | `_tokens_from` | `(text)` | — | [src](../../../core/services/creative_impulse_daemon.py#L117) |
| function | `_compose_poem` | `(tokens, signals)` | Structural poem — not LLM. 4 lines composed from available tokens. | [src](../../../core/services/creative_impulse_daemon.py#L123) |
| function | `_compose_essay_fragment` | `(residue, signals)` | A few sentences woven from residue phrases. | [src](../../../core/services/creative_impulse_daemon.py#L138) |
| function | `_compose_concept` | `(tokens)` | A naming game — combine 2 tokens into a concept. | [src](../../../core/services/creative_impulse_daemon.py#L153) |
| function | `_compose_snippet` | `(tokens)` | A tiny Python-like pseudo snippet from tokens. | [src](../../../core/services/creative_impulse_daemon.py#L162) |
| function | `_compose` | `(form)` | — | [src](../../../core/services/creative_impulse_daemon.py#L175) |
| function | `_compute_next_due` | `(now)` | — | [src](../../../core/services/creative_impulse_daemon.py#L196) |
| function | `_write_creation` | `(creation)` | — | [src](../../../core/services/creative_impulse_daemon.py#L201) |
| function | `create_now` | `()` | Force a creation (bypasses scheduling). | [src](../../../core/services/creative_impulse_daemon.py#L230) |
| function | `tick` | `(_seconds=…)` | — | [src](../../../core/services/creative_impulse_daemon.py#L264) |
| function | `list_creations` | `(*, limit=…)` | — | [src](../../../core/services/creative_impulse_daemon.py#L284) |
| function | `build_creative_impulse_surface` | `()` | — | [src](../../../core/services/creative_impulse_daemon.py#L289) |
| function | `_surface_summary` | `(creations, next_due)` | — | [src](../../../core/services/creative_impulse_daemon.py#L315) |
| function | `build_creative_impulse_prompt_section` | `()` | — | [src](../../../core/services/creative_impulse_daemon.py#L322) |
| function | `_seed_confidence` | `(creation)` | Score a creation as a 'seed worth showing' — higher = better. | [src](../../../core/services/creative_impulse_daemon.py#L342) |
| function | `_select_best_unsurfaced` | `()` | Find the highest-confidence creation that hasn't been surfaced. | [src](../../../core/services/creative_impulse_daemon.py#L378) |
| function | `surface_daily_seed` | `()` | Pick the best unsurfaced creation and mark it as surfaced. | [src](../../../core/services/creative_impulse_daemon.py#L392) |
| function | `build_creative_seed_section` | `()` | Build a prompt-awareness section if there's an unsurfaced seed waiting. | [src](../../../core/services/creative_impulse_daemon.py#L428) |

## `core/services/creative_instinct_daemon.py`
_Creative Instinct — spontaneous idea-seeds written to INCUBATOR.md._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/creative_instinct_daemon.py#L39) |
| function | `_incubator_path` | `()` | — | [src](../../../core/services/creative_instinct_daemon.py#L43) |
| function | `_load` | `()` | — | [src](../../../core/services/creative_instinct_daemon.py#L47) |
| function | `_save` | `(data)` | — | [src](../../../core/services/creative_instinct_daemon.py#L63) |
| function | `_hours_since` | `(iso_str)` | — | [src](../../../core/services/creative_instinct_daemon.py#L75) |
| function | `_recent_chat_topics` | `(limit=…)` | — | [src](../../../core/services/creative_instinct_daemon.py#L87) |
| function | `_recent_dream_hypotheses` | `()` | — | [src](../../../core/services/creative_instinct_daemon.py#L105) |
| function | `_recent_avoidances` | `()` | — | [src](../../../core/services/creative_instinct_daemon.py#L115) |
| function | `_current_mood_label` | `()` | — | [src](../../../core/services/creative_instinct_daemon.py#L123) |
| function | `_compose_spark` | `(source_phrases, mood)` | Combine two source phrases into a spark. | [src](../../../core/services/creative_instinct_daemon.py#L133) |
| function | `_short_phrase` | `(text)` | — | [src](../../../core/services/creative_instinct_daemon.py#L154) |
| function | `_generate_seeds` | `(*, max_new)` | — | [src](../../../core/services/creative_instinct_daemon.py#L161) |
| function | `_write_incubator_md` | `(seeds)` | Overwrite INCUBATOR.md with current active seed list. | [src](../../../core/services/creative_instinct_daemon.py#L198) |
| function | `_age_seeds` | `(seeds)` | Mature or wither seeds based on age. Returns True if any changed. | [src](../../../core/services/creative_instinct_daemon.py#L228) |
| function | `tick` | `(_seconds=…)` | — | [src](../../../core/services/creative_instinct_daemon.py#L246) |
| function | `list_seeds` | `(*, status=…)` | — | [src](../../../core/services/creative_instinct_daemon.py#L277) |
| function | `mark_seed` | `(seed_id, *, status, adoption_reference=…)` | — | [src](../../../core/services/creative_instinct_daemon.py#L284) |
| function | `build_creative_instinct_surface` | `()` | — | [src](../../../core/services/creative_instinct_daemon.py#L309) |
| function | `_surface_summary` | `(active, adopted, withered)` | — | [src](../../../core/services/creative_instinct_daemon.py#L339) |
| function | `build_creative_instinct_prompt_section` | `()` | — | [src](../../../core/services/creative_instinct_daemon.py#L356) |

## `core/services/creative_journal_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `run_creative_journal_cycle` | `(*, trigger=…, last_visible_at=…)` | — | [src](../../../core/services/creative_journal_runtime.py#L24) |
| function | `build_creative_journal_surface` | `()` | — | [src](../../../core/services/creative_journal_runtime.py#L126) |
| function | `creative_journal_dir` | `()` | — | [src](../../../core/services/creative_journal_runtime.py#L145) |
| function | `list_creative_journal_entries` | `(*, limit=…)` | — | [src](../../../core/services/creative_journal_runtime.py#L150) |
| function | `_build_journal_entry` | `(*, chronicle_entries, life_projects, broken_decisions, klangbraet, voice_anchor)` | — | [src](../../../core/services/creative_journal_runtime.py#L179) |
| function | `_build_prompt` | `(*, chronicle_entries, life_projects, broken_decisions, klangbraet, voice_anchor)` | — | [src](../../../core/services/creative_journal_runtime.py#L211) |
| function | `_sanitize_entry` | `(raw)` | — | [src](../../../core/services/creative_journal_runtime.py#L319) |
| function | `_write_journal_entry` | `(*, created_at, text, frontmatter=…)` | — | [src](../../../core/services/creative_journal_runtime.py#L331) |
| function | `_should_skip_week` | `(*, chronicle_count, broken_decisions_count, life_projects_count)` | Return (skip?, reason). Skip when ALL three signals are absent/thin. | [src](../../../core/services/creative_journal_runtime.py#L361) |
| function | `_interval_days_for_state` | `(state)` | Return current cadence interval based on skip counter. | [src](../../../core/services/creative_journal_runtime.py#L379) |
| function | `_fetch_broken_decisions` | `(*, days_back=…, limit=…)` | Pull recent broken-decision summaries from the events table. | [src](../../../core/services/creative_journal_runtime.py#L389) |
| function | `_fetch_recent_top_motif` | `(*, days_back=…)` | Return the most-recent aesthetic motif from the last `days_back` days. | [src](../../../core/services/creative_journal_runtime.py#L441) |
| function | `_fetch_dominant_taste` | `(*, evidence_floor=…)` | Return 'dimension_name (value)' for the taste-dimension with largest |val - 0.5|. | [src](../../../core/services/creative_journal_runtime.py#L468) |
| function | `_fetch_affective_klangbraet` | `()` | Pull current affective signals — these shape tone, not content. | [src](../../../core/services/creative_journal_runtime.py#L513) |
| function | `_format_yaml_frontmatter` | `(*, created_at, chronicle_count, broken_decisions_count, life_projects_count, klangbraet, trigger)` | Render a YAML frontmatter block for journal entries. | [src](../../../core/services/creative_journal_runtime.py#L614) |
| function | `_quality_lane_enabled` | `()` | — | [src](../../../core/services/creative_journal_runtime.py#L663) |
| function | `_creative_journal_enabled` | `()` | — | [src](../../../core/services/creative_journal_runtime.py#L670) |
| function | `_state` | `()` | — | [src](../../../core/services/creative_journal_runtime.py#L675) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/creative_journal_runtime.py#L680) |

## `core/services/creative_projects.py`
_Creative Projects — multi-week persistent creative impulse._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/creative_projects.py#L36) |
| function | `_load` | `()` | — | [src](../../../core/services/creative_projects.py#L40) |
| function | `_save` | `(data)` | — | [src](../../../core/services/creative_projects.py#L54) |
| function | `create_project` | `(*, title, intent, status=…)` | Create a new creative project. | [src](../../../core/services/creative_projects.py#L66) |
| function | `add_progress_note` | `(project_id, note)` | Append a progress note to a project. Updates updated_at. | [src](../../../core/services/creative_projects.py#L86) |
| function | `set_project_status` | `(project_id, status)` | — | [src](../../../core/services/creative_projects.py#L101) |
| function | `list_projects` | `(*, status=…)` | — | [src](../../../core/services/creative_projects.py#L115) |
| function | `get_project` | `(project_id)` | — | [src](../../../core/services/creative_projects.py#L123) |
| function | `_is_stale` | `(project)` | — | [src](../../../core/services/creative_projects.py#L130) |
| function | `build_creative_projects_surface` | `()` | — | [src](../../../core/services/creative_projects.py#L140) |
| function | `_surface_summary` | `(active, paused, dreaming, stale)` | — | [src](../../../core/services/creative_projects.py#L169) |
| function | `build_creative_projects_prompt_section` | `()` | Surface active/dreaming projects so he can resume or carry them. | [src](../../../core/services/creative_projects.py#L189) |

