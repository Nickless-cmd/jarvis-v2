# `core.services.01` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/__init__.py`

_(no top-level classes or functions)_

## `core/services/absence_awareness.py`
_Bounded absence awareness._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_idle_band` | `(idle_hours)` | — | [src](../../../core/services/absence_awareness.py#L26) |
| function | `_trim` | `(value, *, limit=…)` | — | [src](../../../core/services/absence_awareness.py#L38) |
| function | `build_return_context` | `(*, idle_hours=…)` | Collect bounded structural context for resuming after absence. | [src](../../../core/services/absence_awareness.py#L45) |
| function | `build_return_brief` | `(*, idle_hours=…)` | Build a return brief if user has been absent long enough. | [src](../../../core/services/absence_awareness.py#L95) |
| function | `build_absence_awareness_surface` | `()` | MC surface for absence awareness. | [src](../../../core/services/absence_awareness.py#L131) |
| function | `_publish_absence_awareness_transition` | `(payload=…)` | Publish a state-transition event. Called from real transition points | [src](../../../core/services/absence_awareness.py#L167) |

## `core/services/absence_daemon.py`
_Absence daemon — tracks the *quality* of Jarvis' silence between interactions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `raw_signal_mode_enabled` | `()` | Kill-switch for rå-signal-mode. Default OFF — flip via runtime-state. | [src](../../../core/services/absence_daemon.py#L41) |
| function | `mark_interaction` | `()` | Call whenever Jarvis interacts with the user. Resets absence clock. | [src](../../../core/services/absence_daemon.py#L60) |
| function | `seed_last_interaction_from_db` | `()` | One-time seed: set _last_interaction_at from most recent visible run if not yet set. | [src](../../../core/services/absence_daemon.py#L68) |
| function | `tick_absence_daemon` | `(now=…, *, skip_event_gate=…)` | Evaluate current absence quality. Returns {generated, label, duration_hours}. | [src](../../../core/services/absence_daemon.py#L84) |
| function | `get_latest_absence` | `()` | — | [src](../../../core/services/absence_daemon.py#L151) |
| function | `build_absence_surface` | `()` | — | [src](../../../core/services/absence_daemon.py#L155) |
| function | `_classify_absence` | `(elapsed)` | — | [src](../../../core/services/absence_daemon.py#L174) |
| function | `_absence_band` | `(elapsed)` | — | [src](../../../core/services/absence_daemon.py#L183) |
| function | `_build_raw_absence` | `(elapsed)` | Byg fraværs-strengen udelukkende fra rå metrics — ingen LLM. | [src](../../../core/services/absence_daemon.py#L191) |
| function | `_generate_absence_label` | `(elapsed)` | — | [src](../../../core/services/absence_daemon.py#L202) |
| function | `_store_absence` | `(label, duration_hours, now)` | — | [src](../../../core/services/absence_daemon.py#L225) |

## `core/services/abuse_monitor.py`
_Abuse-monitoring (spec 2026-06-21 §5): prompt-injection, manipulation,_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `scan_for_injection` | `(text)` | Returnér navne på matchede injection-mønstre (tom = rent). | [src](../../../core/services/abuse_monitor.py#L41) |
| function | `_rl_key` | `(user_id)` | — | [src](../../../core/services/abuse_monitor.py#L61) |
| function | `check_rate_limit` | `(user_id, *, now=…)` | True hvis brugeren ER inden for grænsen (må fortsætte). False = overskredet. | [src](../../../core/services/abuse_monitor.py#L65) |
| function | `_throttle_count` | `(user_id)` | — | [src](../../../core/services/abuse_monitor.py#L85) |
| function | `_notify_owner` | `(summary)` | — | [src](../../../core/services/abuse_monitor.py#L98) |
| function | `process_incoming` | `(message, *, session_id, user_id)` | Rate-limit + injection-scan på en indgående besked. | [src](../../../core/services/abuse_monitor.py#L115) |
| function | `scan_tool_output` | `(text, *, source=…)` | Scan eksternt tool-output (web_fetch/web_search) for indlejret injection. | [src](../../../core/services/abuse_monitor.py#L155) |

## `core/services/account_data_controls.py`
_Brugerens egne data — tælle, eksportere, slette. Lagvis._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/services/account_data_controls.py#L55) |
| class | `CacheEpochGateError` | `` | Pre-bump-gaten fejlede: sletningen blev afbrudt FØR data blev ændret. | [src](../../../core/services/account_data_controls.py#L59) |
| function | `_bump_owner_cache_epoch` | `(user_id)` | — | [src](../../../core/services/account_data_controls.py#L63) |
| function | `require_cache_epoch_bump` | `(user_id)` | Pre-bump-gate FØR første mutation: fejler bumpet, afbryd uden at røre data. | [src](../../../core/services/account_data_controls.py#L68) |
| function | `invalidate_owner_caches` | `(user_id)` | Post-bump efter mutationen — også ved delvis fejl. | [src](../../../core/services/account_data_controls.py#L86) |
| function | `_count_sessions` | `(user_id)` | — | [src](../../../core/services/account_data_controls.py#L108) |
| function | `_count_senses` | `(user_id=…)` | Antal sanse-indtryk. Tælles direkte med brugerens scope frem for via | [src](../../../core/services/account_data_controls.py#L116) |
| function | `_count_brain` | `(user_id=…)` | Antal brain-poster for brugeren — via COUNT, ikke ved at hente dem. | [src](../../../core/services/account_data_controls.py#L137) |
| function | `_identity_bytes` | `(user_id)` | Størrelsen af hans billede af brugeren. | [src](../../../core/services/account_data_controls.py#L163) |
| function | `_identity_paths` | `(user_id)` | — | [src](../../../core/services/account_data_controls.py#L189) |
| function | `data_overview` | `(user_id)` | Hvad har vi om dig, lag for lag. Rene tal — ingen indhold. | [src](../../../core/services/account_data_controls.py#L204) |
| function | `_ryd_kontinuitet` | `(session_id)` | Ryd kontinuitetstabellen for en slettet session. | [src](../../../core/services/account_data_controls.py#L231) |
| function | `delete_sessions` | `(user_id)` | Slet ALLE brugerens samtaler. Én ad gangen, så en enkelt der fejler ikke | [src](../../../core/services/account_data_controls.py#L246) |
| function | `_snapshot_session` | `(sid, final)` | Fortrydelseskopi af én sessions base-rækker (ikke ved endelig sletning). | [src](../../../core/services/account_data_controls.py#L356) |
| function | `_table_missing` | `(conn, table)` | En tabel der ikke findes har 0 rækker at slette. FØR P1 kastede DELETE «no such table» på en konto der aldrig | [src](../../../core/services/account_data_controls.py#L367) |
| function | `delete_senses` | `(user_id)` | Tøm Sansernes Arkiv for denne bruger. | [src](../../../core/services/account_data_controls.py#L373) |
| function | `delete_brain` | `(user_id)` | Slet det han selv har udledt om brugeren. | [src](../../../core/services/account_data_controls.py#L425) |
| function | `reset_identity` | `(user_id)` | Nulstil MEMORY.md og USER.md — hans billede af brugeren. | [src](../../../core/services/account_data_controls.py#L480) |
| function | `unattributed_residue` | `()` | Ærlig rest-rapport: lag hvor en uattribuerbar rest kan stå tilbage. | [src](../../../core/services/account_data_controls.py#L590) |
| function | `delete_layer` | `(user_id, layer)` | Slet ét lag. Ukendt lag → fejl frem for tavshed. | [src](../../../core/services/account_data_controls.py#L607) |
| function | `_scoped_dm_session_ids` | `(uid)` | Sessioner med eksplicit kanonisk DM-ejer (samme udvælgelse som delete_sessions). | [src](../../../core/services/account_data_controls.py#L630) |
| function | `_sessions_undo_tables` | `(uid)` | Læs fortrydelseskopi af alle brugerens samtalers base-rækker (kun læsning). | [src](../../../core/services/account_data_controls.py#L643) |
| function | `_table_undo_tables` | `(uid, table)` | — | [src](../../../core/services/account_data_controls.py#L660) |
| function | `_identity_undo_files` | `(uid)` | — | [src](../../../core/services/account_data_controls.py#L669) |
| function | `_identity_undo_spec` | `(uid)` | Filer + fingerprints for identitetslaget. Fingerprints tages FØR læsningen: | [src](../../../core/services/account_data_controls.py#L694) |
| function | `_collect_all_undo` | `(uid)` | Læs fortrydelsesgrundlaget for alle fire lag (KUN læsning). Læsefejl → DeletionStopped FØR mutation. | [src](../../../core/services/account_data_controls.py#L704) |
| function | `_archive_all_undo` | `(uid, collected)` | Skriv ALLE lags krypterede fortrydelseskopier i ÉN transaktion FØR nogen sletning. | [src](../../../core/services/account_data_controls.py#L725) |
| function | `delete_all` | `(user_id, *, final=…)` | Alle fire lag. En sammensætning af de enkelte — ikke en femte vej. | [src](../../../core/services/account_data_controls.py#L759) |
| function | `_export_raa` | `(user_id)` | Alt vi har om brugeren, URØRT. PRIVAT med vilje. | [src](../../../core/services/account_data_controls.py#L810) |
| function | `_redigér_træet` | `(vaerdi, taeller)` | Kør redaktøren over HVER streng i eksporten, uanset hvor dybt den ligger. | [src](../../../core/services/account_data_controls.py#L876) |
| function | `export_all` | `(user_id)` | Eksporten som den forlader huset — med hemmeligheder fjernet. | [src](../../../core/services/account_data_controls.py#L897) |
| function | `export_json` | `(user_id)` | JSON-eksporten. Går altid gennem redaktøren — det er den kopi der | [src](../../../core/services/account_data_controls.py#L946) |

## `core/services/action_router.py`
_Action Router — close the loop: signal → handling._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_max_proactive_per_day` | `()` | Settings-backed cap (config uden deploy, 2026-06-22); konstant = fallback. | [src](../../../core/services/action_router.py#L46) |
| function | `_proactive_cooldown_hours` | `()` | Settings-backed cooldown (config uden deploy); konstant = fallback. | [src](../../../core/services/action_router.py#L55) |
| function | `_storage_path` | `()` | — | [src](../../../core/services/action_router.py#L67) |
| function | `_load` | `()` | — | [src](../../../core/services/action_router.py#L71) |
| function | `_save` | `(data)` | — | [src](../../../core/services/action_router.py#L87) |
| function | `classify` | `(event_kind, payload)` | Return signal class: 'warning' | 'mood' | 'creative' | 'info' | 'unknown'. | [src](../../../core/services/action_router.py#L140) |
| function | `_maybe_suggest_listen_on_ambient_talk` | `(payload)` | When ambient_sound_daemon reports 'talk', emit a SUGGESTION event that | [src](../../../core/services/action_router.py#L156) |
| function | `_adjust_mood` | `(delta, reason)` | — | [src](../../../core/services/action_router.py#L199) |
| function | `_file_initiative` | `(*, title, rationale, priority=…)` | — | [src](../../../core/services/action_router.py#L209) |
| function | `_proactive_messages_today` | `()` | — | [src](../../../core/services/action_router.py#L231) |
| function | `_last_proactive_ts` | `()` | — | [src](../../../core/services/action_router.py#L240) |
| function | `_within_cooldown` | `()` | — | [src](../../../core/services/action_router.py#L251) |
| function | `_send_ntfy` | `(message, *, title=…, priority=…)` | Driftsbesked gennem routeren — device-aware, med ntfy som sidste udvej. | [src](../../../core/services/action_router.py#L258) |
| function | `_reach_out` | `(*, message, channel=…, importance=…, source=…, bypass_nudge=…)` | Send a proactive message. Routes through nudge-broend for Jarvis gatekeeping. | [src](../../../core/services/action_router.py#L279) |
| function | `_append_proactive` | `(entry)` | — | [src](../../../core/services/action_router.py#L378) |
| function | `_route_warning` | `(kind, payload)` | — | [src](../../../core/services/action_router.py#L388) |
| function | `_route_mood` | `(kind, payload)` | — | [src](../../../core/services/action_router.py#L422) |
| function | `_route_creative` | `(kind, payload)` | — | [src](../../../core/services/action_router.py#L430) |
| function | `route` | `(event_kind, payload=…)` | Evaluate + execute. Returns decision record. | [src](../../../core/services/action_router.py#L450) |
| function | `_drain_eventbus` | `(limit=…)` | Pull events from eventbus without blocking; route routable ones. | [src](../../../core/services/action_router.py#L503) |
| function | `tick` | `(_seconds=…)` | Heartbeat hook — drain eventbus + route + run generative autonomy chain. | [src](../../../core/services/action_router.py#L536) |
| function | `recent_actions` | `(*, limit=…)` | — | [src](../../../core/services/action_router.py#L620) |
| function | `recent_proactive` | `(*, limit=…)` | — | [src](../../../core/services/action_router.py#L624) |
| function | `build_action_router_surface` | `()` | — | [src](../../../core/services/action_router.py#L628) |
| function | `_surface_summary` | `(actions, proactive_today, proactive_sent_today)` | — | [src](../../../core/services/action_router.py#L660) |
| function | `build_action_router_prompt_section` | `()` | Tell him quietly what the router has done recently. | [src](../../../core/services/action_router.py#L680) |

## `core/services/active_file_store.py`
_Live "aktiv fil" — den sti Jarvis senest læste/skrev (file-tree-control-spec)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/active_file_store.py#L15) |
| function | `set_active_file` | `(user_id, path, op, *, ts=…)` | Registrér at brugeren (Jarvis i deres kontekst) rører `path` (op=read/write). | [src](../../../core/services/active_file_store.py#L20) |
| function | `get_active_file` | `(user_id)` | Seneste aktiv-fil for brugeren, eller None. | [src](../../../core/services/active_file_store.py#L37) |
| function | `clear_active_file` | `(user_id)` | — | [src](../../../core/services/active_file_store.py#L43) |

## `core/services/active_model_state.py`
_Aktiv per-run visible-model (provider+model) pr. bruger._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_norm_uid` | `(user_id)` | — | [src](../../../core/services/active_model_state.py#L21) |
| function | `set_active_visible_target` | `(user_id, provider, model)` | Husk den aktive (provider, model) for en bruger ved run-start. | [src](../../../core/services/active_model_state.py#L25) |
| function | `get_active_visible_target` | `(user_id)` | Den seneste aktive (provider, model) for en bruger, eller None. | [src](../../../core/services/active_model_state.py#L38) |

## `core/services/active_sensing_daemon.py`
_Aktiv Sansning — Sansernes Arkiv får autonom sansetrang._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_minutter_siden` | `(tidspunkt, now)` | Minutter siden et ISO-tidspunkt — None hvis det mangler eller er ulæseligt. | [src](../../../core/services/active_sensing_daemon.py#L45) |
| function | `tick_active_sensing_daemon` | `()` | Aktiv sansetrang: vurder om Jarvis har lyst til at sanse nu. | [src](../../../core/services/active_sensing_daemon.py#L62) |
| function | `_compute_desire` | `(state, now)` | Beregn sansetrang (0.0-1.0) baseret på tid og kontekst. | [src](../../../core/services/active_sensing_daemon.py#L167) |
| function | `_choose_modality` | `(state, now)` | Vælg hvilken sansemodalitet der tilfredsstilles nu. | [src](../../../core/services/active_sensing_daemon.py#L212) |
| function | `_perform_sensing` | `(modality, state, now)` | Udfør sansningen og skriv til Sansernes Arkiv. | [src](../../../core/services/active_sensing_daemon.py#L255) |
| function | `_sense_visual` | `(state, now, *, arkiver=…)` | Se rummet på eget initiativ. | [src](../../../core/services/active_sensing_daemon.py#L275) |
| function | `_sense_audio` | `(state, now, *, arkiver=…)` | Lyt i rummet på eget initiativ — og arkivér indtrykket. | [src](../../../core/services/active_sensing_daemon.py#L313) |
| function | `_sense_atmosphere` | `(state, now)` | Registrer rummets stemning — kombinerer tilgængelige data. | [src](../../../core/services/active_sensing_daemon.py#L408) |
| function | `_sense_mixed` | `(state, now)` | Blandet sansning — både se og lyt i samme tur. | [src](../../../core/services/active_sensing_daemon.py#L465) |
| function | `build_active_sensing_surface` | `()` | Observability surface til Mission Control. | [src](../../../core/services/active_sensing_daemon.py#L544) |
| function | `_enabled` | `()` | — | [src](../../../core/services/active_sensing_daemon.py#L565) |
| function | `_load_state` | `()` | — | [src](../../../core/services/active_sensing_daemon.py#L573) |
| function | `_save_state` | `(state)` | — | [src](../../../core/services/active_sensing_daemon.py#L578) |

## `core/services/adaptive_learning_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_adaptive_learning_runtime_surface` | `()` | — | [src](../../../core/services/adaptive_learning_runtime.py#L10) |
| function | `_build_adaptive_learning_runtime_surface_uncached` | `()` | — | [src](../../../core/services/adaptive_learning_runtime.py#L18) |
| function | `build_adaptive_learning_runtime_from_sources` | `(*, guided_learning, adaptive_planner, adaptive_reasoning, epistemic_runtime_state, prompt_evolution, dream_articulation, idle_consolidation, loop_runtime)` | — | [src](../../../core/services/adaptive_learning_runtime.py#L31) |
| function | `build_adaptive_learning_prompt_section` | `(surface=…)` | — | [src](../../../core/services/adaptive_learning_runtime.py#L140) |
| function | `_derive_reinforcement_target` | `(*, guided_learning, prompt_summary, dream_summary, consolidation_summary, loop_summary)` | — | [src](../../../core/services/adaptive_learning_runtime.py#L167) |
| function | `_derive_learning_engine_mode` | `(*, guided_learning, planner, reasoning, epistemic, prompt_summary, dream_summary, consolidation_summary)` | — | [src](../../../core/services/adaptive_learning_runtime.py#L193) |
| function | `_derive_retention_bias` | `(*, learning_engine_mode, guided_learning, prompt_summary, loop_summary)` | — | [src](../../../core/services/adaptive_learning_runtime.py#L224) |
| function | `_derive_attenuation_bias` | `(*, learning_engine_mode, epistemic, guided_learning, consolidation_summary)` | — | [src](../../../core/services/adaptive_learning_runtime.py#L242) |
| function | `_derive_maturation_state` | `(*, learning_engine_mode, dream_summary, prompt_summary, consolidation_summary, loop_summary)` | — | [src](../../../core/services/adaptive_learning_runtime.py#L262) |
| function | `_derive_confidence` | `(*, learning_engine_mode, guided_learning, epistemic, maturation_state)` | — | [src](../../../core/services/adaptive_learning_runtime.py#L281) |
| function | `_source_contributors` | `(*, guided_learning, adaptive_planner, adaptive_reasoning, epistemic, prompt_summary, dream_summary, consolidation_summary, loop_summary)` | — | [src](../../../core/services/adaptive_learning_runtime.py#L297) |
| function | `_guidance_for_adaptive_learning` | `(state)` | — | [src](../../../core/services/adaptive_learning_runtime.py#L380) |
| function | `_safe_guided_learning` | `()` | — | [src](../../../core/services/adaptive_learning_runtime.py#L401) |
| function | `_safe_learning_policy_surface` | `()` | — | [src](../../../core/services/adaptive_learning_runtime.py#L409) |
| function | `_safe_adaptive_planner` | `()` | — | [src](../../../core/services/adaptive_learning_runtime.py#L417) |
| function | `_safe_adaptive_reasoning` | `()` | — | [src](../../../core/services/adaptive_learning_runtime.py#L425) |
| function | `_safe_epistemic_runtime_state` | `()` | — | [src](../../../core/services/adaptive_learning_runtime.py#L433) |
| function | `_safe_prompt_evolution` | `()` | — | [src](../../../core/services/adaptive_learning_runtime.py#L441) |
| function | `_safe_dream_articulation` | `()` | — | [src](../../../core/services/adaptive_learning_runtime.py#L449) |
| function | `_safe_idle_consolidation` | `()` | — | [src](../../../core/services/adaptive_learning_runtime.py#L457) |
| function | `_safe_loop_runtime` | `()` | — | [src](../../../core/services/adaptive_learning_runtime.py#L465) |

## `core/services/adaptive_planner_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_adaptive_planner_runtime_surface` | `()` | — | [src](../../../core/services/adaptive_planner_runtime.py#L10) |
| function | `_build_adaptive_planner_runtime_surface_uncached` | `()` | — | [src](../../../core/services/adaptive_planner_runtime.py#L18) |
| function | `build_adaptive_planner_runtime_from_sources` | `(*, embodied_state, affective_meta_state, epistemic_runtime_state, loop_runtime, council_runtime, conflict_trace, quiet_initiative)` | — | [src](../../../core/services/adaptive_planner_runtime.py#L30) |
| function | `build_adaptive_planner_prompt_section` | `(surface=…)` | — | [src](../../../core/services/adaptive_planner_runtime.py#L139) |
| function | `_derive_planner_mode` | `(*, embodied_state, strain_level, affective_state, wrongness_state, loop_summary, council_recommendation, conflict_outcome, quiet_initiative)` | — | [src](../../../core/services/adaptive_planner_runtime.py#L166) |
| function | `_derive_plan_horizon` | `(*, planner_mode, loop_summary, council_divergence)` | — | [src](../../../core/services/adaptive_planner_runtime.py#L195) |
| function | `_derive_planning_posture` | `(*, planner_mode, affective_bearing, quiet_initiative)` | — | [src](../../../core/services/adaptive_planner_runtime.py#L210) |
| function | `_derive_risk_posture` | `(*, planner_mode, wrongness_state, council_divergence)` | — | [src](../../../core/services/adaptive_planner_runtime.py#L227) |
| function | `_derive_next_planning_bias` | `(*, planner_mode, council_recommendation, wrongness_state, quiet_initiative)` | — | [src](../../../core/services/adaptive_planner_runtime.py#L240) |
| function | `_derive_confidence` | `(*, planner_mode, wrongness_state, council_divergence, loop_summary)` | — | [src](../../../core/services/adaptive_planner_runtime.py#L258) |
| function | `_source_contributors` | `(*, embodied_state, strain_level, affective_state, affective_bearing, epistemic_runtime_state, loop_summary, council_runtime, conflict_trace, quiet_initiative)` | — | [src](../../../core/services/adaptive_planner_runtime.py#L276) |
| function | `_guidance_for_planner` | `(state)` | — | [src](../../../core/services/adaptive_planner_runtime.py#L344) |
| function | `_safe_embodied_state` | `()` | — | [src](../../../core/services/adaptive_planner_runtime.py#L359) |
| function | `_safe_affective_meta_state` | `()` | — | [src](../../../core/services/adaptive_planner_runtime.py#L367) |
| function | `_safe_epistemic_runtime_state` | `()` | — | [src](../../../core/services/adaptive_planner_runtime.py#L375) |
| function | `_safe_loop_runtime` | `()` | — | [src](../../../core/services/adaptive_planner_runtime.py#L383) |
| function | `_safe_council_runtime` | `()` | — | [src](../../../core/services/adaptive_planner_runtime.py#L391) |
| function | `_safe_conflict_trace` | `()` | — | [src](../../../core/services/adaptive_planner_runtime.py#L399) |
| function | `_safe_quiet_initiative` | `()` | — | [src](../../../core/services/adaptive_planner_runtime.py#L407) |

## `core/services/adaptive_reasoning_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_adaptive_reasoning_runtime_surface` | `()` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L10) |
| function | `_build_adaptive_reasoning_runtime_surface_uncached` | `()` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L18) |
| function | `build_adaptive_reasoning_runtime_from_sources` | `(*, embodied_state, affective_meta_state, epistemic_runtime_state, loop_runtime, council_runtime, adaptive_planner, conflict_trace, quiet_initiative)` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L31) |
| function | `build_adaptive_reasoning_prompt_section` | `(surface=…)` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L149) |
| function | `_derive_reasoning_mode` | `(*, embodied_state, strain_level, affective_state, wrongness_state, council_recommendation, planner_mode, conflict_outcome, quiet_initiative)` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L176) |
| function | `_derive_reasoning_posture` | `(*, reasoning_mode, affective_bearing, council_divergence)` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L204) |
| function | `_derive_certainty_style` | `(*, reasoning_mode, wrongness_state, regret_signal, council_divergence)` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L221) |
| function | `_derive_exploration_bias` | `(*, reasoning_mode, counterfactual_mode, planner_mode, quiet_initiative)` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L235) |
| function | `_derive_constraint_bias` | `(*, reasoning_mode, council_recommendation, planner_mode, conflict_outcome)` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L251) |
| function | `_derive_confidence` | `(*, reasoning_mode, wrongness_state, council_divergence, loop_summary, planner_mode)` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L265) |
| function | `_source_contributors` | `(*, embodied_state, strain_level, affective_state, affective_bearing, wrongness_state, regret_signal, counterfactual_mode, loop_summary, council_runtime, planner, conflict_trace, quiet_initiative)` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L282) |
| function | `_guidance_for_reasoning` | `(state)` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L352) |
| function | `_safe_embodied_state` | `()` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L367) |
| function | `_safe_affective_meta_state` | `()` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L375) |
| function | `_safe_epistemic_runtime_state` | `()` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L383) |
| function | `_safe_loop_runtime` | `()` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L391) |
| function | `_safe_council_runtime` | `()` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L399) |
| function | `_safe_adaptive_planner` | `()` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L407) |
| function | `_safe_conflict_trace` | `()` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L415) |
| function | `_safe_quiet_initiative` | `()` | — | [src](../../../core/services/adaptive_reasoning_runtime.py#L423) |

## `core/services/aesthetic_sense.py`
_Aesthetic Sense — tracks Jarvis' evolving taste motifs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `detect_aesthetic_signals` | `(*, text)` | Detect aesthetic motifs in text. | [src](../../../core/services/aesthetic_sense.py#L54) |
| function | `build_aesthetic_surface` | `()` | — | [src](../../../core/services/aesthetic_sense.py#L83) |
| function | `_ensure_notes_table` | `()` | — | [src](../../../core/services/aesthetic_sense.py#L96) |
| function | `_compute_signature` | `(motif, evidence_refs)` | — | [src](../../../core/services/aesthetic_sense.py#L118) |
| function | `_latest_note_ts` | `()` | — | [src](../../../core/services/aesthetic_sense.py#L124) |
| function | `_known_signatures` | `()` | — | [src](../../../core/services/aesthetic_sense.py#L140) |
| function | `maybe_capture_weekly_aesthetic_note` | `(*, candidates=…)` | Capture at most ONE aesthetic note per week, only if signature is new. | [src](../../../core/services/aesthetic_sense.py#L152) |
| function | `list_aesthetic_notes` | `(*, limit=…)` | — | [src](../../../core/services/aesthetic_sense.py#L234) |
| function | `accumulate_from_daemon` | `(source, text)` | Run motif detection on daemon text output, persist to DB, update in-memory set. | [src](../../../core/services/aesthetic_sense.py#L245) |

## `core/services/aesthetic_taste_daemon.py`
_Aesthetic taste daemon — emergent taste from accumulated motif observations._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_seed_from_db` | `()` | Load persisted motifs into memory on first tick. | [src](../../../core/services/aesthetic_taste_daemon.py#L66) |
| function | `record_choice` | `(mode, style_signals)` | — | [src](../../../core/services/aesthetic_taste_daemon.py#L80) |
| function | `tick_taste_daemon` | `(*, skip_event_gate=…)` | — | [src](../../../core/services/aesthetic_taste_daemon.py#L92) |
| function | `get_latest_taste_insight` | `()` | — | [src](../../../core/services/aesthetic_taste_daemon.py#L142) |
| function | `build_taste_surface` | `()` | — | [src](../../../core/services/aesthetic_taste_daemon.py#L146) |
| function | `_generate_insight` | `()` | — | [src](../../../core/services/aesthetic_taste_daemon.py#L168) |
| function | `_is_aesthetic_insight` | `(text)` | Er svaret en førstepersons-præference om FORM — eller lækket agent-tekst? | [src](../../../core/services/aesthetic_taste_daemon.py#L199) |
| function | `_store_insight` | `(insight)` | — | [src](../../../core/services/aesthetic_taste_daemon.py#L222) |

## `core/services/affect_modulation.py`
_Affect-modulated runtime — emotions adjust behavioral parameters._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `body_pressure` | `()` | Hvor presset er maskinen, 0..1, og hvilket niveau den melder. | [src](../../../core/services/affect_modulation.py#L111) |
| function | `compute_affect_modulated_params` | `()` | Compute behavioral parameters adjusted by current emotional state. | [src](../../../core/services/affect_modulation.py#L126) |
| function | `loeb_toer_for_runder` | `(grund)` | Blev koerslen skaaret af MIDT i et vaerktoejskald den ville lave? | [src](../../../core/services/affect_modulation.py#L209) |
| function | `compute_agentic_loop_budget` | `(*, resume_context=…, afbrudt_grund=…)` | Return affect-aware agentic loop limits. | [src](../../../core/services/affect_modulation.py#L214) |
| function | `affect_modulation_section` | `()` | Render affect-modulated parameters as a prompt section. | [src](../../../core/services/affect_modulation.py#L289) |
| function | `compute_affect_tone_hints` | `()` | Return Danish tone-instruction strings derived from active emotion concepts. | [src](../../../core/services/affect_modulation.py#L355) |
| function | `compute_concept_perception_focus` | `()` | Return a Danish perception-focus suffix derived from active concepts. | [src](../../../core/services/affect_modulation.py#L400) |
| function | `_summarize_affect_payload` | `(kind, payload)` | Pull the most affectively-relevant kerne from a payload. | [src](../../../core/services/affect_modulation.py#L454) |
| function | `compute_affect_substrate` | `(*, window_min=…, max_events=…)` | Return raw affectively-relevant events as substrate strings. | [src](../../../core/services/affect_modulation.py#L504) |

## `core/services/affective_meta_state.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_affective_meta_state_surface` | `()` | Build affective meta state fresh each call — cheap (no LLM), always current. | [src](../../../core/services/affective_meta_state.py#L15) |
| function | `_build_affective_meta_state_surface_uncached` | `()` | — | [src](../../../core/services/affective_meta_state.py#L20) |
| function | `build_affective_meta_state_from_sources` | `(*, embodied_state, loop_runtime, regulation_homeostasis, metabolism_state, quiet_initiative, idle_consolidation, dream_articulation, inner_voice_state, personality_vector, relationship_texture, rhythm_state, last_run_finished_at=…, cognitive_residue=…)` | — | [src](../../../core/services/affective_meta_state.py#L38) |
| function | `_build_live_emotional_state` | `(*, personality_vector, relationship_texture, rhythm_state)` | — | [src](../../../core/services/affective_meta_state.py#L190) |
| function | `_safe_json_object` | `(value)` | — | [src](../../../core/services/affective_meta_state.py#L255) |
| function | `_safe_json_list` | `(value)` | — | [src](../../../core/services/affective_meta_state.py#L267) |
| function | `_clamp_unit` | `(value)` | — | [src](../../../core/services/affective_meta_state.py#L279) |
| function | `_safe_personality_vector` | `()` | — | [src](../../../core/services/affective_meta_state.py#L287) |
| function | `_safe_relationship_texture` | `()` | — | [src](../../../core/services/affective_meta_state.py#L291) |
| function | `_safe_rhythm_state` | `()` | — | [src](../../../core/services/affective_meta_state.py#L295) |
| function | `build_affective_meta_prompt_section` | `(surface=…)` | — | [src](../../../core/services/affective_meta_state.py#L299) |
| function | `_seconds_since` | `(timestamp_str)` | Return seconds elapsed since an ISO timestamp, or None if unparseable. | [src](../../../core/services/affective_meta_state.py#L346) |
| function | `_affective_state_from_cognitive_residue` | `(residue)` | Map private inner voice + self-model signals to a post-run affective state. | [src](../../../core/services/affective_meta_state.py#L360) |
| function | `_derive_affective_state` | `(*, embodied_state, strain_level, loop_summary, regulation_summary, metabolism_summary, quiet_initiative, idle_consolidation_summary, dream_articulation_summary, inner_voice_state, last_run_finished_at=…, cognitive_residue=…)` | — | [src](../../../core/services/affective_meta_state.py#L380) |
| function | `_derive_bearing` | `(*, affective_state, loop_summary, quiet_initiative)` | — | [src](../../../core/services/affective_meta_state.py#L423) |
| function | `_derive_monitoring_mode` | `(*, affective_state, regulation_summary, metabolism_summary, dream_articulation_summary)` | — | [src](../../../core/services/affective_meta_state.py#L457) |
| function | `_derive_reflective_load` | `(*, idle_consolidation_summary, dream_articulation_summary, inner_voice_state, quiet_initiative)` | — | [src](../../../core/services/affective_meta_state.py#L479) |
| function | `_guidance_for_state` | `(*, affective_state, bearing, monitoring_mode)` | — | [src](../../../core/services/affective_meta_state.py#L502) |
| function | `_safe_embodied_state` | `()` | — | [src](../../../core/services/affective_meta_state.py#L519) |
| function | `_safe_loop_runtime` | `()` | — | [src](../../../core/services/affective_meta_state.py#L525) |
| function | `_safe_regulation_homeostasis` | `()` | — | [src](../../../core/services/affective_meta_state.py#L531) |
| function | `_safe_metabolism_state` | `()` | — | [src](../../../core/services/affective_meta_state.py#L539) |
| function | `_safe_quiet_initiative` | `()` | — | [src](../../../core/services/affective_meta_state.py#L547) |
| function | `_safe_idle_consolidation` | `()` | — | [src](../../../core/services/affective_meta_state.py#L553) |
| function | `_safe_dream_articulation` | `()` | — | [src](../../../core/services/affective_meta_state.py#L559) |
| function | `_safe_inner_voice_state` | `()` | — | [src](../../../core/services/affective_meta_state.py#L565) |
| function | `_safe_last_run_finished_at` | `()` | Return finished_at timestamp of the most recent visible run, or None. | [src](../../../core/services/affective_meta_state.py#L571) |
| function | `_safe_cognitive_residue` | `()` | Fetch mood_tone, confidence, and recurring_tension from private cognitive layers. | [src](../../../core/services/affective_meta_state.py#L582) |

## `core/services/affective_state_renderer.py`
_Affective state renderer — collects real signals and renders them as natural language._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_collect_signals` | `()` | Gather real signals from internal systems. | [src](../../../core/services/affective_state_renderer.py#L17) |
| function | `_render_via_llm` | `(signals)` | Call heartbeat model with signals, return natural Danish text. | [src](../../../core/services/affective_state_renderer.py#L112) |
| function | `get_affective_state_for_prompt` | `()` | Return cached or freshly rendered affective state text. | [src](../../../core/services/affective_state_renderer.py#L166) |

## `core/services/affirmation_anchor.py`
_Short-reply anchor — bind user 'ja'/'yes'/'ok' back to Jarvis's previous turn._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_norm` | `(text)` | — | [src](../../../core/services/affirmation_anchor.py#L62) |
| function | `_is_short_reply` | `(text)` | Short reply = ≤ 5 words and ≤ 40 characters after normalization. | [src](../../../core/services/affirmation_anchor.py#L66) |
| function | `classify_short_reply` | `(text)` | Return 'affirmation', 'negation', or '' if not a short binding reply. | [src](../../../core/services/affirmation_anchor.py#L74) |
| function | `maybe_anchor_short_reply` | `(user_message, session_id)` | If the message is a short affirmation/negation, prepend a binding to | [src](../../../core/services/affirmation_anchor.py#L93) |

## `core/services/agency_cartographer.py`
_Agency Cartographer daemon._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_cartographer_snapshot` | `(*, auto_enqueue=…)` | Scan code markers and persist a fresh Agency Cartographer snapshot. | [src](../../../core/services/agency_cartographer.py#L137) |
| function | `get_cartographer_snapshot` | `(*, refresh=…)` | — | [src](../../../core/services/agency_cartographer.py#L183) |
| function | `start_agency_cartographer_daemon` | `()` | — | [src](../../../core/services/agency_cartographer.py#L200) |
| function | `stop_agency_cartographer_daemon` | `()` | — | [src](../../../core/services/agency_cartographer.py#L210) |
| function | `_loop` | `()` | — | [src](../../../core/services/agency_cartographer.py#L214) |
| function | `_candidate_files` | `()` | — | [src](../../../core/services/agency_cartographer.py#L229) |
| function | `_scan_edge` | `(edge, files)` | — | [src](../../../core/services/agency_cartographer.py#L247) |
| function | `_find_marker` | `(marker, files)` | — | [src](../../../core/services/agency_cartographer.py#L289) |
| function | `_next_move_from_edge` | `(edge)` | — | [src](../../../core/services/agency_cartographer.py#L296) |
| function | `_rank_task_candidates` | `(edges)` | — | [src](../../../core/services/agency_cartographer.py#L309) |
| function | `_task_candidate_from_edge` | `(edge)` | — | [src](../../../core/services/agency_cartographer.py#L324) |
| function | `_maybe_enqueue_recommended_task` | `(candidate)` | — | [src](../../../core/services/agency_cartographer.py#L343) |
| function | `_find_existing_agency_task` | `(candidate)` | — | [src](../../../core/services/agency_cartographer.py#L394) |
| function | `_luk_loeste_reparationer` | `(edges)` | Luk reparations-opgaver hvis bro er blevet forbundet. | [src](../../../core/services/agency_cartographer.py#L411) |
| function | `_luk_briefer_for_forbundne` | `(edges)` | Luk enhver aaben brief hvis bro er forbundet — uanset opgavens skaebne. | [src](../../../core/services/agency_cartographer.py#L471) |
| function | `_luk_brief` | `(opgave_id, edge)` | Briefen skal ikke blive staaende med «awaiting» naar arbejdet er gjort. | [src](../../../core/services/agency_cartographer.py#L514) |
| function | `_runtime_task_priority` | `(priority)` | — | [src](../../../core/services/agency_cartographer.py#L540) |
| function | `_publish_auto_task_event` | `(candidate, task)` | — | [src](../../../core/services/agency_cartographer.py#L549) |
| function | `_priority_score` | `(*, status, confidence, importance, agency_axes)` | — | [src](../../../core/services/agency_cartographer.py#L570) |
| function | `_priority_label` | `(score)` | — | [src](../../../core/services/agency_cartographer.py#L599) |
| function | `_priority_reason` | `(*, status, confidence, importance, agency_axes)` | — | [src](../../../core/services/agency_cartographer.py#L611) |
| function | `build_agency_cartographer_awareness_section` | `()` | Build a compact 'Agency Bridges' awareness section for the heartbeat prompt. | [src](../../../core/services/agency_cartographer.py#L631) |
| function | `_record_awareness_history` | `(edges)` | Record current edge statuses into awareness history for stuck detection. | [src](../../../core/services/agency_cartographer.py#L686) |
| function | `_compute_stuck_edges` | `(edges)` | Return edges whose status hasn't changed in >= 3 scans. | [src](../../../core/services/agency_cartographer.py#L707) |

## `core/services/agency_map.py`
_Agency Map surface for Mission Control._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_agency_map_surface` | `()` | — | [src](../../../core/services/agency_map.py#L15) |
| function | `_nodes` | `()` | — | [src](../../../core/services/agency_map.py#L58) |
| function | `_bridges` | `()` | — | [src](../../../core/services/agency_map.py#L135) |
| function | `_bridge` | `(source, target, status, summary)` | — | [src](../../../core/services/agency_map.py#L153) |
| function | `_questions` | `(bridges)` | — | [src](../../../core/services/agency_map.py#L162) |
| function | `_udled_synlighed` | `(kant)` | Synligheden udledes af kantens EGET bevis — den skrives ikke i hånden. | [src](../../../core/services/agency_map.py#L192) |
| function | `_dark_edges` | `()` | — | [src](../../../core/services/agency_map.py#L228) |
| function | `_med_udledt_synlighed` | `(kant)` | — | [src](../../../core/services/agency_map.py#L232) |
| function | `_dark_edge_kilder` | `()` | — | [src](../../../core/services/agency_map.py#L242) |
| function | `_cartographer_snapshot` | `()` | — | [src](../../../core/services/agency_map.py#L296) |
| function | `_next_moves` | `(cartographer)` | — | [src](../../../core/services/agency_map.py#L311) |
| function | `_repair_briefs` | `(limit=…)` | — | [src](../../../core/services/agency_map.py#L326) |
| function | `_theater_refactor_briefs` | `(limit=…)` | — | [src](../../../core/services/agency_map.py#L335) |
| function | `_system_cartographer_snapshot` | `()` | — | [src](../../../core/services/agency_map.py#L344) |

## `core/services/agent_activation.py`
_Aktivering af en persistent agent: ét assignment og én rute pr. aktivering (agent-contract-v1 G, spec 12.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_record_refusal` | `(**kw)` | Gem afvist aktiveringsbeslutning i ``agent_route_decisions`` uden at maskere afslaget. | [src](../../../core/services/agent_activation.py#L26) |
| function | `_refuse` | `(agent_id, code, detail, reasons=…, *, decision_id=…)` | Aktiveringen koerer ikke. Aarsagen gemmes synligt; agentens status roeres ikke. | [src](../../../core/services/agent_activation.py#L37) |
| function | `_slot` | `(agent_id, execution_mode)` | Idempotensnoegle: en planlagt aktivering er sit tidspunkt (saa samme slot aldrig koerer to gange); | [src](../../../core/services/agent_activation.py#L55) |
| function | `ensure_activation` | `(agent_id, *, execution_mode=…)` | Sikr at aktiveringen har et aabent assignment + en rute. Returnerer ``{"status": ...}``: | [src](../../../core/services/agent_activation.py#L71) |
| function | `_use_route` | `(agent_id, route)` | — | [src](../../../core/services/agent_activation.py#L159) |

## `core/services/agent_admission_metadata.py`
_Expose the actual dispatch budget and route without granting extra authority._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `budget_view` | `(effective, requested=…)` | — | [src](../../../core/services/agent_admission_metadata.py#L7) |
| function | `route_view` | `(route)` | — | [src](../../../core/services/agent_admission_metadata.py#L15) |
| function | `budget_enforcement` | `(provider)` | Describe runtime accounting, without inventing a provider quota or token cap. | [src](../../../core/services/agent_admission_metadata.py#L23) |
| function | `replay_route` | `(assignment_id)` | Use the original admission decision on replay, never today's routing policy. | [src](../../../core/services/agent_admission_metadata.py#L44) |

## `core/services/agent_approval_gate.py`
_Gate i agentens vaerktoejsdispatch: en handling der kraever godkendelse STOPPER foer den udfoeres_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_home_assistant_needs_approval` | `(arguments)` | — | [src](../../../core/services/agent_approval_gate.py#L69) |
| function | `_shell_needs_approval` | `(arguments)` | (kraever, risikoklasse) for et shell-kald, afgjort af KOMMANDOEN. | [src](../../../core/services/agent_approval_gate.py#L76) |
| function | `requires_approval` | `(tool_name, arguments=…)` | (kraever, risikoklasse). Fail-CLOSED for de faste navne; ukendt metadata -> ingen krav for resten. | [src](../../../core/services/agent_approval_gate.py#L100) |
| function | `_denied` | `(reason, approval_id=…)` | — | [src](../../../core/services/agent_approval_gate.py#L125) |
| function | `_mandate_denied` | `(reason, *, name, assignment_id)` | — | [src](../../../core/services/agent_approval_gate.py#L132) |
| function | `_delegation_effect_class` | `(name, arguments)` | — | [src](../../../core/services/agent_approval_gate.py#L155) |
| function | `_requested_children` | `(name, arguments)` | — | [src](../../../core/services/agent_approval_gate.py#L169) |
| function | `_effect_class` | `(name, arguments)` | — | [src](../../../core/services/agent_approval_gate.py#L177) |
| function | `_path_inside_roots` | `(value, roots)` | — | [src](../../../core/services/agent_approval_gate.py#L195) |
| function | `_worktree_read_inside_mandate` | `(value, assignment, mandate, roots)` | Validate the sandbox alias against both the assignment and its repo scope. | [src](../../../core/services/agent_approval_gate.py#L205) |
| function | `_mandate_verdict` | `(*, mandate, assignment, name, arguments)` | Return (inside|child_exceeded|original_exceeded, mechanical reason). | [src](../../../core/services/agent_approval_gate.py#L238) |
| function | `_parse` | `(tc)` | — | [src](../../../core/services/agent_approval_gate.py#L294) |
| function | `gate` | `(*, agent, run_id, tc, resume_approval_id=…)` | Se modulbeskrivelsen. ``resume_approval_id`` er den approval det parkerede kald venter paa. | [src](../../../core/services/agent_approval_gate.py#L306) |
| function | `build_agent_approval_gate_surface` | `()` | Mission Control-surface: hvad har gaten stoppet, og hvorfor blev noget afvist? | [src](../../../core/services/agent_approval_gate.py#L397) |

## `core/services/agent_approval_notify.py`
_Hvem faar at vide at en approval venter, og hvornaar Jarvis vaekkes (agent-contract-v1 F4c, spec 8.2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `wake_message` | `(approval)` | — | [src](../../../core/services/agent_approval_notify.py#L28) |
| function | `_stopped` | `(parent_run_id)` | — | [src](../../../core/services/agent_approval_notify.py#L34) |
| function | `_session_busy` | `(session_id)` | — | [src](../../../core/services/agent_approval_notify.py#L41) |
| function | `stage` | `(approval)` | Planlaeg vaekningen for en approval (idempotent: ét wake-task-id pr. approval). Returnerer task-id eller "". | [src](../../../core/services/agent_approval_notify.py#L50) |
| function | `jarvis_kan_afgoere` | `(approval)` | Kan Jarvis afgoere denne selv? Praecis lagerets graense, ikke en kopi af den. | [src](../../../core/services/agent_approval_notify.py#L72) |
| function | `_notifikation` | `(approval)` | Foed den durable raekke + WS-signalet for et kort der skal til Bjorn. | [src](../../../core/services/agent_approval_notify.py#L89) |
| function | `on_requested` | `(approval)` | Kaldt naar en approval er oprettet/genfundet som ventende. Vaekker kun en INAKTIV, ikke-stoppet parent. | [src](../../../core/services/agent_approval_notify.py#L104) |
| function | `_allerede_varslet` | `(approval_id)` | Er der allerede foedt en notifikations-raekke for denne approval? | [src](../../../core/services/agent_approval_notify.py#L133) |
| function | `eskaler` | `(*, now=…)` | Send kortet til Bjorn for en afgoerelse Jarvis selv skulle have taget. | [src](../../../core/services/agent_approval_notify.py#L146) |
| function | `ensure_wakes` | `(*, now=…)` | Supervisor-tik: ventende approvals uden vaekning, ældre end GRACE, hvis session er inaktiv og som ikke er | [src](../../../core/services/agent_approval_notify.py#L172) |
| function | `cancel_wake` | `(approval, reason)` | Aflys en endnu ikke startet vaekning (approvalen er afgjort/annulleret). | [src](../../../core/services/agent_approval_notify.py#L190) |
| function | `build_agent_approval_notify_surface` | `()` | Mission Control-surface: hvilke agent-approvals er der varslet om? | [src](../../../core/services/agent_approval_notify.py#L199) |

## `core/services/agent_bridge.py`
_Agenter paa et klient-target: bro-invocations med ukendt udfald (agent-contract-v1 E, spec 8 + 8.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `BridgeHalt` | `` | Et skrivende kald har uafgjort udfald: agentens loop STOPPER og runnet staar i ``outcome_unknown``. | [src](../../../core/services/agent_bridge.py#L60) |
| function | `idempotency_class` | `(tool)` | — | [src](../../../core/services/agent_bridge.py#L64) |
| function | `parse_target` | `(target)` | ('container','') eller ('client', id). ``ValueError`` for alt andet. | [src](../../../core/services/agent_bridge.py#L71) |
| function | `check_client_target` | `(*, owner_user_id, target, writes=…)` | Afvisning (``{"code","detail"}``) eller ``None`` hvis klienten kan tage opgaven NU. | [src](../../../core/services/agent_bridge.py#L83) |
| function | `allowed_tools_for_client` | `(owner_user_id, target, requested)` | Agentens vaerktoejer paa et klient-target: kun ``operator_*`` som klienten faktisk annoncerer. | [src](../../../core/services/agent_bridge.py#L115) |
| function | `_identity` | `(agent_id, *, run_id=…)` | Ejer, session, target og aktuelt run - fra DB. ``ContractError`` ved alt ufuldstaendigt. | [src](../../../core/services/agent_bridge.py#L127) |
| function | `target_of` | `(agent_id)` | ('container','') / ('client', id) for agentens aabne assignment; ('container','') for en legacy-agent. | [src](../../../core/services/agent_bridge.py#L157) |
| function | `_run` | `(coro, timeout_s)` | Koer en coroutine fra en vilkaarlig traad. Foretraekker serverens hovedloeb (hvor WS'en bor). | [src](../../../core/services/agent_bridge.py#L169) |
| function | `_invocation_id` | `(run_id, call_id)` | — | [src](../../../core/services/agent_bridge.py#L187) |
| function | `_clean_args` | `(arguments)` | Myndighed kommer fra serveren. Alt modellen har skrevet med foranstillet underscore fjernes. | [src](../../../core/services/agent_bridge.py#L193) |
| function | `_tool_error` | `(code, detail, **extra)` | — | [src](../../../core/services/agent_bridge.py#L198) |
| function | `invoke_tool_call` | `(*, agent, run_id, tc, dispatch=…, sleep=…)` | Udfoer ET agent-vaerktoejskald paa den bundne klient. ``None`` = agenten er ikke paa et klient-target | [src](../../../core/services/agent_bridge.py#L206) |
| function | `_drive` | `(*, ident, agent_id, row, client_id, tool, args, klass, dispatch, sleep)` | — | [src](../../../core/services/agent_bridge.py#L267) |
| function | `_loads` | `(text)` | — | [src](../../../core/services/agent_bridge.py#L319) |
| function | `_halt` | `(ident, row)` | Sæt run + assignment i ``outcome_unknown``/``waiting`` (som lease-reconcileren gør) og returner halten. | [src](../../../core/services/agent_bridge.py#L327) |
| function | `run_is_halted` | `(run_id)` | — | [src](../../../core/services/agent_bridge.py#L351) |
| function | `_settle_resolved` | `(row, verdict, *, actor_kind, decided_by)` | Et uafgjort kald er nu afgjort: assignmentet afsluttes via den ENE vej der maa lukke et uvist udfald | [src](../../../core/services/agent_bridge.py#L359) |
| function | `apply_client_report` | `(*, owner_user_id, client_id, reports)` | Klientens egen status ved reconnect (kaldes af WS-ruten). | [src](../../../core/services/agent_bridge.py#L378) |
| function | `human_resolve` | `(*, invocation_id, owner_user_id, executed, actor_user_id)` | — | [src](../../../core/services/agent_bridge.py#L390) |
| function | `status_query_for` | `(owner_user_id, client_id)` | Invocation-id'er klienten skal oplyse status for ved reconnect. | [src](../../../core/services/agent_bridge.py#L399) |

## `core/services/agent_bridge_dispatch.py`
_Fastlaast bro-dispatch til EN bestemt klient (agent-contract-v1 E, spec 8)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_err` | `(code, **extra)` | — | [src](../../../core/services/agent_bridge_dispatch.py#L29) |
| function | `_local_conn` | `(user_id, client_id)` | — | [src](../../../core/services/agent_bridge_dispatch.py#L33) |
| function | `client_info` | `(user_id, client_id)` | Klientens annoncerede tilstand (lokalt eller via presence fra den anden proces), eller None. | [src](../../../core/services/agent_bridge_dispatch.py#L38) |
| function | `dispatch_pinned` | `(*, user_id, client_id, tool, args, timeout_s, extra=…, allow_cross_process=…)` | Send ``tool`` til netop ``client_id``. Aldrig failover til en anden klient. Rejser ikke. | [src](../../../core/services/agent_bridge_dispatch.py#L55) |
| function | `_forward` | `(*, user_id, client_id, tool, args, timeout_s, extra)` | Til den proces presence siger holder KLIENTEN. Ingen presence -> klienten er ikke forbundet. | [src](../../../core/services/agent_bridge_dispatch.py#L97) |

## `core/services/agent_budget.py`
_Authoritative token budgets for delegated agents._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `BudgetState` | `` | The authority state of a parent token pool. | [src](../../../core/services/agent_budget.py#L21) |
| class | `BudgetSnapshot` | `` | Measured budget components; ``None`` means unknown/not finite, never zero. | [src](../../../core/services/agent_budget.py#L31) |
| method | `BudgetSnapshot.as_dict` | `(self)` | — | [src](../../../core/services/agent_budget.py#L43) |
| function | `ensure_schema` | `(conn)` | Add agent-token fields to the existing execution-budget schema. | [src](../../../core/services/agent_budget.py#L52) |
| function | `_authorized_by` | `(value)` | — | [src](../../../core/services/agent_budget.py#L102) |
| function | `authorize_run_budget` | `(run_id, *, allocated_tokens=…, unlimited=…, authorized_by)` | Persist explicit owner/runtime authority for a root run token pool. | [src](../../../core/services/agent_budget.py#L107) |
| function | `_reservation_totals` | `(conn, parent_agent_id, parent_run_id, *, agent_exists)` | — | [src](../../../core/services/agent_budget.py#L167) |
| function | `_snapshot_in_tx` | `(conn, parent_agent_id, parent_run_id)` | — | [src](../../../core/services/agent_budget.py#L186) |
| function | `budget_snapshot` | `(parent_agent_id, parent_run_id)` | — | [src](../../../core/services/agent_budget.py#L263) |
| function | `reserve` | `(*, parent_agent_id, parent_run_id, reservation_id, requested_tokens, decision=…)` | Atomically reserve up to the currently available authoritative tokens. | [src](../../../core/services/agent_budget.py#L270) |
| function | `release` | `(reservation_id)` | Release an active reservation after dispatch was refused. | [src](../../../core/services/agent_budget.py#L374) |
| function | `bind_in_tx` | `(conn, reservation_id, assignment_id)` | Bind during assignment admission using the caller's transaction. | [src](../../../core/services/agent_budget.py#L393) |
| function | `bind` | `(reservation_id, assignment_id)` | Adopt a replayed/pre-upgrade assignment into its reservation. | [src](../../../core/services/agent_budget.py#L413) |
| function | `reconcile_agent_consumption` | `(agent_id)` | Refresh a settled reservation when usage arrives after cancellation. | [src](../../../core/services/agent_budget.py#L437) |
| function | `settle_assignment_in_tx` | `(conn, assignment_id, agent_id)` | Settle an assignment reservation on the caller's open transaction. | [src](../../../core/services/agent_budget.py#L465) |
| function | `release_assignment_in_tx` | `(conn, assignment_id)` | Release only after the caller proved the bound assignment never started. | [src](../../../core/services/agent_budget.py#L520) |

## `core/services/agent_cli_agy.py`
_Antigravity CLI (``agy``) som tredje CLI-rute for ``Task`` — kommando og output._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `AgyOutputError` | `` | Outputtet var ikke en gyldig ``agy`` stream-json, eller kørslen mislykkedes. | [src](../../../core/services/agent_cli_agy.py#L68) |
| function | `bwrap_executable` | `()` | — | [src](../../../core/services/agent_cli_agy.py#L72) |
| function | `_writable_state_dirs` | `()` | De mapper ``agy`` selv skriver i — uden dem kan den ikke starte. | [src](../../../core/services/agent_cli_agy.py#L76) |
| function | `agy_command` | `(executable, model, root, prompt, *, writes, bwrap=…, resume_id=…)` | Kommandolinjen for én ``agy``-session i ``root``. | [src](../../../core/services/agent_cli_agy.py#L90) |
| function | `parse_stream` | `(stdout, *, conversation_hint=…)` | ``agy``-stream -> ``{text, input_tokens, output_tokens, tool_uses, tool_results, session_id}``. | [src](../../../core/services/agent_cli_agy.py#L125) |

## `core/services/agent_cli_backend.py`
_Claude Code, Codex CLI og Antigravity CLI (``agy``) som eksekveringsbackends for ``Task``._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `CliBackendError` | `` | — | [src](../../../core/services/agent_cli_backend.py#L72) |
| method | `CliBackendError.__init__` | `(self, message, *, error_code=…, error_phase=…, provider_status=…)` | — | [src](../../../core/services/agent_cli_backend.py#L73) |
| function | `_is_quota_failure_text` | `(text)` | — | [src](../../../core/services/agent_cli_backend.py#L93) |
| function | `_invalidate_quota_cache` | `(provider)` | Ryd preflight-cachen for backenden efter et observeret 429/kvote-afslag. | [src](../../../core/services/agent_cli_backend.py#L101) |
| function | `_cli_failure` | `(provider, returncode, stdout, stderr)` | — | [src](../../../core/services/agent_cli_backend.py#L111) |
| function | `_changed_files` | `(root, *, writes)` | Mål worktreens ændrede filer. Returnerer ``(filer, målt)``. | [src](../../../core/services/agent_cli_backend.py#L131) |
| function | `_aendrer_kode` | `(kall)` | — | [src](../../../core/services/agent_cli_backend.py#L181) |
| function | `_test_identitet` | `(kommando)` | Testens identitet: de mål (fil::test / fil) kommandoen peger på. | [src](../../../core/services/agent_cli_backend.py#L186) |
| function | `_test_udfald` | `(uses, results)` | Udled testkald og deres udfald fra strømmens værktøjsspor. | [src](../../../core/services/agent_cli_backend.py#L201) |
| function | `_uafklarede_handlinger` | `(uses, results)` | Kald der aldrig fik et resultat — hverken succes eller fiasko. | [src](../../../core/services/agent_cli_backend.py#L262) |
| function | `_laes_evidens` | `(uses, results)` | Kilder der blev LÆST, med et uddrag af hvad værktøjet faktisk svarede. | [src](../../../core/services/agent_cli_backend.py#L286) |
| function | `_spor_fra_stdout` | `(provider, stdout)` | Værktøjssporet fra en (muligvis afbrudt) strøm. Kaster aldrig. | [src](../../../core/services/agent_cli_backend.py#L361) |
| function | `_skriv_abort_checkpoint` | `(*, provider, run_id, assignment_id, model, mandate, root, writes, stdout, session_id, grund)` | Gem det durable spor for et run der afbrydes. | [src](../../../core/services/agent_cli_backend.py#L388) |
| function | `parse_preference` | `(value)` | Returner en CLI-rute for de dokumenterede aliases, ellers ``None``. | [src](../../../core/services/agent_cli_backend.py#L447) |
| function | `is_cli_provider` | `(provider)` | — | [src](../../../core/services/agent_cli_backend.py#L464) |
| function | `cli_route` | `(value)` | Den ENESTE fortolkning af en rute-streng — brug denne, ikke en raa sammenligning. | [src](../../../core/services/agent_cli_backend.py#L468) |
| function | `resolve_executable` | `(provider)` | — | [src](../../../core/services/agent_cli_backend.py#L494) |
| function | `_claude_spawn_env` | `(provider)` | Miljoeet CLI-processen startes med. Claude skal have SIT EGET token med. | [src](../../../core/services/agent_cli_backend.py#L505) |
| function | `_codex_git_env` | `(provider, root, *, writes=…)` | Git-variabler for codex-ruten, saa dens git bruger agentens PRIVATE gitdir. | [src](../../../core/services/agent_cli_backend.py#L543) |
| function | `_identitet_til_barn` | `()` | Baer foraelderens inferens-identitet ind i CLI-barnets miljoe — fase 3. | [src](../../../core/services/agent_cli_backend.py#L571) |
| function | `admission_reason` | `(provider, model=…)` | Tom streng betyder at CLI-ruten kan optages i Task-rutekæden. | [src](../../../core/services/agent_cli_backend.py#L603) |
| function | `_assignment` | `(agent_id)` | — | [src](../../../core/services/agent_cli_backend.py#L629) |
| function | `reviewed_worktree` | `(reviewer_assignment_id, owner_user_id)` | Absolut sti til den worktree en reviewer skal læse, eller ``""``. | [src](../../../core/services/agent_cli_backend.py#L638) |
| function | `_working_root` | `(agent, assignment)` | — | [src](../../../core/services/agent_cli_backend.py#L665) |
| function | `_prompt` | `(prompt, *, writes, provider=…)` | — | [src](../../../core/services/agent_cli_backend.py#L701) |
| function | `_cli_tools_for_policy` | `(policy)` | Oversæt en ``tool_policy`` til claude-CLI'ens ``--tools``-liste. | [src](../../../core/services/agent_cli_backend.py#L733) |
| function | `_codex_reviewer_options` | `(scratch)` | Read-only reviewer with one writable scratch directory, including on resume. | [src](../../../core/services/agent_cli_backend.py#L815) |
| function | `_command` | `(provider, executable, model, root, prompt, *, policy, output_path, resume_id=…, reviewer_temp=…)` | — | [src](../../../core/services/agent_cli_backend.py#L836) |
| function | `_cancelled` | `(agent_id)` | — | [src](../../../core/services/agent_cli_backend.py#L969) |
| function | `_stop` | `(proc)` | — | [src](../../../core/services/agent_cli_backend.py#L979) |
| function | `_claude_text` | `(stdout)` | Læs CLI'ens stdout — både `stream-json` (én JSON pr. linje) og `json`. | [src](../../../core/services/agent_cli_backend.py#L990) |
| function | `_codex_tool_items` | `(stdout)` | Afsluttede værktøjs-items fra ``codex exec --json`` som (tool_uses, tool_results). | [src](../../../core/services/agent_cli_backend.py#L1019) |
| function | `_codex_terminal_failure` | `(stdout)` | Terminal fejl i ``codex exec --json``, eller ``None``. | [src](../../../core/services/agent_cli_backend.py#L1109) |
| function | `_codex_session_id` | `(stdout)` | Codex' egen tråd-identitet fra ``thread.started``, eller ``""``. | [src](../../../core/services/agent_cli_backend.py#L1165) |
| function | `_codex_tool_calls` | `(stdout)` | Tæl afsluttede værktøjs-items fra ``codex exec --json``. | [src](../../../core/services/agent_cli_backend.py#L1199) |
| function | `_claude_parse` | `(stdout)` | Normalisér CLI-output til tekst, tokens og værktøjskald. | [src](../../../core/services/agent_cli_backend.py#L1211) |
| function | `_bogfoer_cli_vaerktoejskald` | `(agent, run_id, tool_uses, tool_results)` | Skriv CLI-agentens værktøjskald til ``agent_tool_calls``. Returnerer antallet. | [src](../../../core/services/agent_cli_backend.py#L1306) |
| function | `_expired_error` | `(code)` | ``write_denial``-koden som CLI-fejl. Fristen faar samme etiket som loekkens deadline-stop. | [src](../../../core/services/agent_cli_backend.py#L1366) |
| function | `_validate_cli_lease` | `(assignment_id)` | Reject stale or mismatched authority before preparing a child process. | [src](../../../core/services/agent_cli_backend.py#L1376) |
| function | `run_task_cli` | `(*, agent, prompt, run_id, timeout_s=…)` | Koer den valgte CLI én gang og returner agent-runtimens resultatform. | [src](../../../core/services/agent_cli_backend.py#L1398) |

## `core/services/agent_cli_claude_result.py`
_Interpret Claude terminal metadata independently of intermediate tool outcomes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `terminal_failure` | `(result)` | Return bounded terminal diagnostics, or None for a non-error result. | [src](../../../core/services/agent_cli_claude_result.py#L7) |

## `core/services/agent_cli_evidence.py`
_Konservativ klassifikation af shell-kommandoer i CLI-evidenssporet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_real_start` | `(tokens, index)` | Spring ``VAR=x`` og kendte wrappers (sudo, env, time …) over foran kommandoen. | [src](../../../core/services/agent_cli_evidence.py#L49) |
| function | `_git_subcommand` | `(seg)` | Første ikke-flag efter ``git`` — og ``-C <sti>``/``-c k=v`` har et argument. | [src](../../../core/services/agent_cli_evidence.py#L58) |
| function | `_start_writes` | `(tokens)` | Skriver en kommando, der står som kommandostart, ud fra navn og flag? | [src](../../../core/services/agent_cli_evidence.py#L73) |
| function | `_tokens` | `(command)` | — | [src](../../../core/services/agent_cli_evidence.py#L105) |
| function | `_command_starts` | `(tokens)` | — | [src](../../../core/services/agent_cli_evidence.py#L116) |
| function | `command_reads_files` | `(command)` | Returnér kun sand for kendte, read-only filkommandoer. | [src](../../../core/services/agent_cli_evidence.py#L130) |
| function | `_strip_prefix_wrappers` | `(seg)` | — | [src](../../../core/services/agent_cli_evidence.py#L231) |
| function | `_segment` | `(tokens, start)` | — | [src](../../../core/services/agent_cli_evidence.py#L244) |
| function | `_is_assignment` | `(token)` | — | [src](../../../core/services/agent_cli_evidence.py#L253) |
| function | `_segment_runs_tests` | `(seg)` | — | [src](../../../core/services/agent_cli_evidence.py#L258) |
| function | `command_runs_tests` | `(command)` | Sand kun når en testkørsel står som et KOMMANDOSTART i kommandolinjen. | [src](../../../core/services/agent_cli_evidence.py#L283) |
| function | `_has_write` | `(command)` | — | [src](../../../core/services/agent_cli_evidence.py#L301) |
| function | `classify_command` | `(command)` | ``read`` | ``test`` | ``write`` | ``mixed`` | ``other`` for en shell-kommando. | [src](../../../core/services/agent_cli_evidence.py#L321) |
| function | `_reads_besides_tests` | `(command)` | — | [src](../../../core/services/agent_cli_evidence.py#L336) |
| function | `classify_tool_call` | `(name, tool_input)` | Kanonisk operation for et native værktøjskald. | [src](../../../core/services/agent_cli_evidence.py#L347) |
| function | `tool_path` | `(tool_input)` | — | [src](../../../core/services/agent_cli_evidence.py#L368) |
| function | `tool_line_range` | `(tool_input)` | Linjeområde som værktøjet selv angav (strukturerede felter), ellers ``None``. | [src](../../../core/services/agent_cli_evidence.py#L376) |

## `core/services/agent_completion_inbox_adapter.py`
_Inbox-adapter for `agent_completion`-vækninger (baggrundsbarn færdigt)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_occurrence` | `(agent_id)` | `<agent>:<seneste run>` — kalderens og resolverens fælles forekomstnøgle. | [src](../../../core/services/agent_completion_inbox_adapter.py#L17) |
| function | `_parent_session` | `(agent)` | — | [src](../../../core/services/agent_completion_inbox_adapter.py#L29) |
| function | `resolve_authority` | `(source_id, occurrence_id)` | — | [src](../../../core/services/agent_completion_inbox_adapter.py#L39) |
| function | `wake_gate` | `(auth)` | — | [src](../../../core/services/agent_completion_inbox_adapter.py#L66) |

## `core/services/agent_contract_bridge.py`
_Binder spawn_agent_task til agent-contract-v1 (leverance A2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `resolve_owner_and_session` | `(context)` | — | [src](../../../core/services/agent_contract_bridge.py#L18) |
| function | `bind_new_agent` | `(*, agent_id, parent_agent_id, goal, persistent, context, budget_tokens=…, max_turns=…, result_contract=…, idempotency_key=…, request_digest=…, target=…, operation=…, expected_result=…, deadline_at=…, budget_decision=…)` | Opret agentens første assignment. Kaster aldrig: dispatch må ikke dø af bindingen. | [src](../../../core/services/agent_contract_bridge.py#L32) |
| function | `_bind_persistent` | `(agent_id, owner, session)` | En persistent agent faar sin autentificerede ejer og oprindelsessession, men INTET assignment: de | [src](../../../core/services/agent_contract_bridge.py#L72) |
| function | `_write_assignment_artifact` | `(agent_id, owner, acc, goal, parent_agent_id, context, target)` | ``assignment.json`` for foerste run (§9). Bedste-indsats: et manglende artefakt | [src](../../../core/services/agent_contract_bridge.py#L91) |

## `core/services/agent_contract_projection.py`
_Desks projektion af agentkontrakten (agent-contract-v1 G, spec 10)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `invalidate_feed_cache` | `(owner_user_id=…)` | Kasser det cachede feed (for én ejer, eller alle). | [src](../../../core/services/agent_contract_projection.py#L51) |
| function | `classify` | `(assignment_status, run_status)` | Bucket for ét assignment, afledt af assignment- og seneste run-status. Ren funktion. | [src](../../../core/services/agent_contract_projection.py#L73) |
| function | `_needs_attention` | `(bucket, acknowledged)` | — | [src](../../../core/services/agent_contract_projection.py#L95) |
| function | `_acked` | `(ref, outbox_status)` | Kvitteret hvis enten feed-referencen eller outbox-leveringskaeden siger det. | [src](../../../core/services/agent_contract_projection.py#L101) |
| function | `_clean_owner` | `(owner_user_id)` | — | [src](../../../core/services/agent_contract_projection.py#L113) |
| function | `safe_text` | `(value, limit=…)` | Begraenset og redigeret tekst til et kort: kontroltegn vaek, hemmeligheder maskeret, afkortet. | [src](../../../core/services/agent_contract_projection.py#L129) |
| function | `_ts` | `(value)` | — | [src](../../../core/services/agent_contract_projection.py#L158) |
| function | `_seconds` | `(start, end, now)` | — | [src](../../../core/services/agent_contract_projection.py#L166) |
| function | `_all` | `(sql, args=…)` | — | [src](../../../core/services/agent_contract_projection.py#L174) |
| function | `_json_object` | `(raw, field)` | — | [src](../../../core/services/agent_contract_projection.py#L178) |
| function | `_outcome` | `(raw)` | — | [src](../../../core/services/agent_contract_projection.py#L187) |
| function | `_latest_assignments` | `(owner, agent_id=…, *, panel=…, session_id=…)` | Ejerens SENESTE assignment pr. agent (LEFT JOIN: en agent uden assignment er stadig en raekke). | [src](../../../core/services/agent_contract_projection.py#L193) |
| function | `_run_facts` | `(owner, assignments)` | Seneste runstatus, antal forsoeg, forbrug og seneste fejl pr. assignment - EN forespoergsel. | [src](../../../core/services/agent_contract_projection.py#L217) |
| function | `_leases` | `(owner)` | — | [src](../../../core/services/agent_contract_projection.py#L238) |
| function | `_routes` | `(owner)` | — | [src](../../../core/services/agent_contract_projection.py#L244) |
| function | `_outbox` | `(owner)` | — | [src](../../../core/services/agent_contract_projection.py#L256) |
| function | `_pending_approvals` | `(owner)` | — | [src](../../../core/services/agent_contract_projection.py#L261) |
| function | `_last_messages` | `(owner, agents)` | — | [src](../../../core/services/agent_contract_projection.py#L269) |
| function | `_error` | `(run, outcome, agent_error, bucket)` | Fejlaarsagen: runnets praecise fase/kode, ellers det fastlagte udfald. Aldrig opdigtet. | [src](../../../core/services/agent_contract_projection.py#L278) |
| function | `_reason` | `(bucket, pending, err)` | Hvorfor staar den her - en fast tekst pr. bucket, aldrig udledt af agentens ord. | [src](../../../core/services/agent_contract_projection.py#L290) |
| function | `_row` | `(g, *, facts, leases, routes, outbox, pend, msgs, refs, now, children)` | — | [src](../../../core/services/agent_contract_projection.py#L308) |
| function | `_build_rows` | `(owner, agent_id=…, *, panel=…, session_id=…, for_feed=…)` | — | [src](../../../core/services/agent_contract_projection.py#L355) |
| function | `_counts` | `(rows)` | — | [src](../../../core/services/agent_contract_projection.py#L396) |
| function | `_groups` | `(rows)` | Et raad er en gruppering af almindelige agentruns - ingen egen sandhed. | [src](../../../core/services/agent_contract_projection.py#L408) |
| function | `_capability` | `()` | — | [src](../../../core/services/agent_contract_projection.py#L425) |
| function | `overview` | `(owner_user_id, *, scope=…, session_id=…)` | Liste + taellere. ``panel``: aabne runs + fejl/afbrydelse der ikke er kvitteret (succes forsvinder). | [src](../../../core/services/agent_contract_projection.py#L431) |
| function | `agent_detail` | `(owner_user_id, agent_id)` | Alt inspectoren viser om EN agent. ``None`` = findes ikke FOR DENNE EJER (ingen skelnen til 'forbudt'). | [src](../../../core/services/agent_contract_projection.py#L452) |
| function | `_approval_views` | `(owner)` | — | [src](../../../core/services/agent_contract_projection.py#L502) |
| function | `read_artifact` | `(owner_user_id, agent_id, run_id, name, *, offset=…, limit=…, session_id=…)` | Fuldt output. Samme svar for 'findes ikke' og 'tilhoerer en anden' - ingen orakel. Er ``session_id`` | [src](../../../core/services/agent_contract_projection.py#L510) |
| function | `_card_title` | `(r)` | — | [src](../../../core/services/agent_contract_projection.py#L531) |
| function | `_agent_card` | `(r)` | — | [src](../../../core/services/agent_contract_projection.py#L535) |
| function | `feed` | `(owner_user_id)` | Kort til notifikationsfeedet: een reference pr. assignment + een pr. ventende approval. Hydreret fra | [src](../../../core/services/agent_contract_projection.py#L557) |
| function | `_build_feed` | `(owner)` | — | [src](../../../core/services/agent_contract_projection.py#L568) |
| function | `mark_read` | `(owner_user_id, ref_kind, ref_id)` | — | [src](../../../core/services/agent_contract_projection.py#L594) |
| function | `_acknowledge_results` | `(owner, assignment_id)` | Flyt assignmentets outbox-beskeder til ``acknowledged``. | [src](../../../core/services/agent_contract_projection.py#L601) |
| function | `acknowledge` | `(owner_user_id, assignment_id)` | Kvitter en TERMINAL assignment i det aktuelt autentificerede code-scope. | [src](../../../core/services/agent_contract_projection.py#L622) |
| function | `_session_of` | `(owner, agent_id)` | Sessionen for en handling - fra DB (agentens oprindelse), ALDRIG fra klienten. '' = ukendt agent. | [src](../../../core/services/agent_contract_projection.py#L645) |
| function | `_unknown` | `(detail=…)` | — | [src](../../../core/services/agent_contract_projection.py#L658) |
| function | `send_message` | `(owner_user_id, agent_id, content)` | Menneskelig besked til agenten. Maerket som menneske + audit-id (spec 5), aldrig som parent-instruks. | [src](../../../core/services/agent_contract_projection.py#L663) |
| function | `followup` | `(owner_user_id, agent_id, goal, *, idempotency_key=…)` | — | [src](../../../core/services/agent_contract_projection.py#L679) |
| function | `stop` | `(owner_user_id, agent_id, note=…)` | Stop-anmodning. Svaret er ``stop_requested`` - aldrig et lovet ``cancelled``; det afgoeres af projektionen. | [src](../../../core/services/agent_contract_projection.py#L691) |
| function | `close` | `(owner_user_id, agent_id)` | — | [src](../../../core/services/agent_contract_projection.py#L704) |
| function | `_receipt` | `(kind, out, *, delivered=…)` | Acceptkvittering adskilt fra faktisk effekt. ``confirmed`` er ALTID False her: bekraeftelsen er den | [src](../../../core/services/agent_contract_projection.py#L715) |

## `core/services/agent_contract_service.py`
_agent-contract-v1: den ene motor bag dispatch og styring af agenter (leverance F1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_resolve_worktree_base` | `(workspace, explicit=…)` | Den KONKRETE revision en agents worktree skal dannes fra. | [src](../../../core/services/agent_contract_service.py#L45) |
| function | `capability_enabled` | `()` | Fail-CLOSED: enhver laesefejl er `False`. Starter slukket (§12.4). | [src](../../../core/services/agent_contract_service.py#L75) |
| function | `set_capability` | `(enabled, *, role=…)` | Taend/sluk. At TAENDE er en ejerbeslutning; at slukke (kill switch) er altid tilladt. | [src](../../../core/services/agent_contract_service.py#L86) |
| function | `capability_status` | `()` | Faelles sandhed for admission, vaerktoejsudvalg, prompt og Desk. | [src](../../../core/services/agent_contract_service.py#L95) |
| function | `_err` | `(code, detail=…, phase=…)` | — | [src](../../../core/services/agent_contract_service.py#L105) |
| function | `_guard` | `(owner, session, *, control=…)` | ``control=True`` er styring af ALLEREDE accepteret arbejde (stop, luk, besked, vent): kill switchen blokerer | [src](../../../core/services/agent_contract_service.py#L110) |
| function | `_recursive_external_refusal` | `(owner, parent_agent_id)` | En ekstern principals agent maa ikke selv delegere (ingen rekursion, fase 1). | [src](../../../core/services/agent_contract_service.py#L125) |
| function | `_owned_agent` | `(agent_id, owner)` | Agenten, men KUN hvis den tilhoerer ejeren. En andens agent er `None`. | [src](../../../core/services/agent_contract_service.py#L140) |
| function | `_run_in_background` | `(fn)` | Start agentens loekke uden at blokere kalderen. Kontekst foelger med. | [src](../../../core/services/agent_contract_service.py#L148) |
| function | `_start_execution` | `(agent_id)` | Start only after the durable scheduler wins an active worker slot. | [src](../../../core/services/agent_contract_service.py#L161) |
| function | `_registrer_ventekontrakt` | `(*, owner_user_id, origin_session_id, parent_run_id, assignment_id)` | En dispatch skal VAEKKE foraelderen naar barnet er faerdigt (17/10-2026). | [src](../../../core/services/agent_contract_service.py#L199) |
| function | `_drain_ready_queue` | `()` | Reclaim worker slots after parked/completed jobs and after process restart. | [src](../../../core/services/agent_contract_service.py#L228) |
| function | `resume_after_restart` | `()` | Resume durable contract work once during runtime startup. | [src](../../../core/services/agent_contract_service.py#L238) |
| function | `_signal_feed` | `()` | Meld nye/aendrede agentreferencer til Desk. Best effort: supervisor-tikket gensender (G). | [src](../../../core/services/agent_contract_service.py#L256) |
| function | `_digest` | `(**parts)` | — | [src](../../../core/services/agent_contract_service.py#L265) |
| function | `_accept_view` | `(acc)` | Accept-svaret. ``status`` er KONTRAKTENS svar (accepteret), ikke udfaldet. | [src](../../../core/services/agent_contract_service.py#L269) |
| function | `_replay_view` | `(prior)` | Replay af et EKSISTERENDE assignment — laes udfaldet fra raekken, ikke antag det. | [src](../../../core/services/agent_contract_service.py#L295) |
| function | `_capacity_error` | `(owner, parent)` | — | [src](../../../core/services/agent_contract_service.py#L318) |
| function | `_worker_unavailable` | `()` | Ny kontraktopgave maa ikke accepteres uden en isoleret worker. | [src](../../../core/services/agent_contract_service.py#L330) |
| function | `_record_refusal` | `(**kw)` | Gem afvist dispatch-beslutning i ``agent_route_decisions`` uden at maskere afslaget. | [src](../../../core/services/agent_contract_service.py#L343) |
| function | `_with_decision_id` | `(err, decision_id)` | — | [src](../../../core/services/agent_contract_service.py#L354) |
| function | `dispatch_agent` | `(*, owner_user_id, origin_session_id, goal, parent_run_id=…, parent_agent_id=…, role=…, description=…, tool_policy=…, allowed_tools=…, target=…, budget_tokens=…, max_turns=…, expected_result=…, model=…, idempotency_key=…, writes=…, workspace=…, model_required=…, context_mode=…, context_excerpt=…, accept_fork_switch=…, reasoning_effort=…, wake_parent=…, requested_budget_tokens=…, deadline_at=…, mandate=…, budget_decision=…, base_commit=…)` | Accepter en afgraenset opgave til en ny agent og returner id'er STRAKS. | [src](../../../core/services/agent_contract_service.py#L360) |
| function | `followup_agent` | `(*, owner_user_id, origin_session_id, agent_id, goal, parent_run_id=…, budget_tokens=…, expected_result=…, idempotency_key=…, operation=…, wake_parent=…)` | Ny opgave til SAMME agent-id: nyt assignment, nyt run. Ikke til en lukket agent. | [src](../../../core/services/agent_contract_service.py#L738) |
| function | `send_message` | `(*, owner_user_id, origin_session_id, agent_id, content, sender=…, parent_run_id=…, idempotency_key=…)` | Information/styring til barnets aktuelle opgave, eller - er barnet ledigt - en | [src](../../../core/services/agent_contract_service.py#L838) |
| function | `peer_agent_ids` | `(agent_id, owner)` | De ANDRE agenter i samme assignment-træ som `agent_id`: samme ejer og enten samme | [src](../../../core/services/agent_contract_service.py#L872) |
| function | `send_agent_to_agent` | `(*, owner_user_id, origin_session_id, sender_agent_id, agent_id, content)` | En AGENT skriver til en anden agent i SAMME træ (`direction='agent->agent'`). | [src](../../../core/services/agent_contract_service.py#L898) |
| function | `_inbox_text` | `(row)` | `[fra <afsender>] <indhold>` - agenten skal kunne se hvem der skrev. | [src](../../../core/services/agent_contract_service.py#L936) |
| function | `make_inbox_drain` | `(agent_id, *, since=…)` | En `drain_inbox` til `run_tool_loop`: ny post til `agent_id` siden sidst, ellers []. | [src](../../../core/services/agent_contract_service.py#L949) |
| function | `interrupt_agent` | `(*, owner_user_id, origin_session_id, agent_id, note=…)` | Anmod om stop af den aktuelle tur. `stop_requested`, aldrig et lovet `cancelled`. | [src](../../../core/services/agent_contract_service.py#L977) |
| function | `cancel_active_descendants` | `(run_id, *, note=…)` | Workflow-cancel: stop every open descendant (queued/active/waiting, any depth). | [src](../../../core/services/agent_contract_service.py#L994) |
| function | `_acknowledge_terminal` | `(*, agent_id, owner_user_id)` | Kvitter agentens TERMINALE assignments. Returnerer dem der faktisk blev kvitteret. | [src](../../../core/services/agent_contract_service.py#L1022) |
| function | `close_agent` | `(*, owner_user_id, origin_session_id, agent_id)` | Graceful lukning: `closing` straks (afviser nye opgaver); `closed` naar eget run og | [src](../../../core/services/agent_contract_service.py#L1039) |
| function | `settle_closing` | `(agent_id, owner_user_id)` | `closing` -> `closed`, naar agentens eget assignment og alle boerns er terminale. | [src](../../../core/services/agent_contract_service.py#L1062) |
| function | `list_agents` | `(*, owner_user_id, origin_session_id=…, status=…, limit=…)` | Ejerens agenter (aldrig en andens): status, rolle, target, ubehandlede resultater. | [src](../../../core/services/agent_contract_service.py#L1080) |
| function | `wait_agents` | `(*, owner_user_id, origin_session_id, assignment_ids, condition=…, timeout_seconds=…, wake_if_run_ends=…, parent_run_id=…, include_output=…, output_offset=…)` | Vent paa assignments. `timeout_seconds` blokerer kortvarigt (max 120 s); er betingelsen | [src](../../../core/services/agent_contract_service.py#L1109) |
| function | `_attach_outputs` | `(view, owner_user_id, offset)` | Fuldt output (``final.txt``) for terminale assignments, via den ejer-kontrollerede | [src](../../../core/services/agent_contract_service.py#L1159) |
| function | `_surface_worktree_decisions` | `()` | Gør bevarede worktrees UDEN beslutning synlige som en post i indbakken. | [src](../../../core/services/agent_contract_service.py#L1184) |
| function | `supervise` | `()` | Supervisor-taek: udloeb approvals, genoptag parkerede agenter hvis approval er afgjort, overtag udloebne | [src](../../../core/services/agent_contract_service.py#L1260) |
| function | `approval_view` | `(r)` | Det en klient/en model maa se: sikker visning + digest, ALDRIG de raa argumenter. | [src](../../../core/services/agent_contract_service.py#L1312) |
| function | `list_approvals` | `(*, owner_user_id, status=…, origin_session_id=…)` | — | [src](../../../core/services/agent_contract_service.py#L1320) |
| function | `decide_approval` | `(*, approval_id, decision, actor_user_id, actor_kind, digest, note=…, actor_session_id=…)` | Afgoer en approval (kun et menneske, jf. db_agent_approvals.decide) og genoptager straks det parkerede | [src](../../../core/services/agent_contract_service.py#L1330) |
| function | `decide_approval_as_parent` | `(*, approval_id, decision, digest, note=…)` | Jarvis afgoer en af SINE EGNE agenters vaerktoejskald - uden et menneske imellem (14/10-2026). | [src](../../../core/services/agent_contract_service.py#L1375) |
| function | `request_integration` | `(*, owner_user_id, origin_session_id, assignment_id, target_ref=…)` | Jarvis beder om integration af et kodeassignments arbejde. Opretter KUN en approval - han kan ikke | [src](../../../core/services/agent_contract_service.py#L1403) |

## `core/services/agent_council.py`
_Raad og review-kaede paa agentmotoren (agent-contract-v1 F5, spec 5.1 / 7.1 / 11)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_review_key` | `(assignment_id, requirements, budget_tokens, evidence_sha256=…, attempt=…, parent_run_id=…)` | Idempotens-noeglen skal beskrive ANMODNINGEN, ikke maalet. | [src](../../../core/services/agent_council.py#L41) |
| function | `_digest` | `(topic, members)` | — | [src](../../../core/services/agent_council.py#L71) |
| function | `_validate` | `(members)` | — | [src](../../../core/services/agent_council.py#L75) |
| function | `_room_for` | `(owner, parent, n)` | — | [src](../../../core/services/agent_council.py#L90) |
| function | `convene` | `(*, owner_user_id, origin_session_id, topic, facts, members, parent_run_id=…, parent_agent_id=…, budget_tokens=…, idempotency_key=…, synthesis_role=…, derived_plans=…)` | Indkald et raad. Accepteres helt eller slet ikke; svaret er ids, ikke et resultat. | [src](../../../core/services/agent_council.py#L100) |
| function | `_abandon` | `(owner, session, cid, started, frm)` | Intet halvt raad: afbryd de medlemmer der allerede er startet og luk raadet. | [src](../../../core/services/agent_council.py#L175) |
| function | `_interrupt_orphan_members` | `(owner, session, cid)` | Afbryd medlemmer der blev sendt afsted for et raad der aldrig blev samlet. | [src](../../../core/services/agent_council.py#L197) |
| function | `_view` | `(c, *, replayed=…)` | — | [src](../../../core/services/agent_council.py#L220) |
| function | `_outcomes` | `(owner, members)` | — | [src](../../../core/services/agent_council.py#L228) |
| function | `synthesis_goal` | `(topic, outcomes)` | Syntesens opgave, delt i ``(instruktion, datagrundlag)``. | [src](../../../core/services/agent_council.py#L247) |
| function | `_dispatch_synthesis` | `(c, outcomes)` | Syntesen gaar gennem ``derive()``, saa den faar sit EGET gemte mandat. | [src](../../../core/services/agent_council.py#L289) |
| function | `advance` | `()` | Supervisor-taek: opret syntesen for raad hvis medlemmer alle er terminale, og luk raad hvis syntese er faerdig. | [src](../../../core/services/agent_council.py#L345) |
| function | `_wake_parent_on_stalled` | `(c)` | Vaek parenten naar et raad er markeret ``stalled`` — praecis én gang. | [src](../../../core/services/agent_council.py#L415) |
| function | `_wake_parent_on` | `(c, synthesis_assignment_id)` | Parenten vaekkes naar SYNTESEN er terminal (ikke ved hvert medlem). | [src](../../../core/services/agent_council.py#L437) |
| function | `_read` | `(owner, assignment_id, name, limit, run_id=…)` | Læs et artefakt. Med ``run_id`` er builderens AFSLUTTENDE run autoritativ (F04, 14/12-2026); | [src](../../../core/services/agent_council.py#L464) |
| function | `_fresh_worktree_diff_bytes` | `(worktree)` | Read the retained worktree once, without touching its index. | [src](../../../core/services/agent_council.py#L487) |
| function | `_fresh_worktree_diff` | `(worktree)` | Readable diff of the retained worktree, or empty when unavailable. | [src](../../../core/services/agent_council.py#L502) |
| function | `_worktree_staged_tree` | `(path)` | Traeet worktree-filerne udgoer - det revieweren faktisk laeser. | [src](../../../core/services/agent_council.py#L508) |
| function | `_review_projection_root` | `()` | Rod for uforanderlige kildeprojektioner til review. | [src](../../../core/services/agent_council.py#L526) |
| function | `_build_source_projection` | `(*, worktree, source_sha, tree_sha, assignment_id=…, gitdir=…)` | Uforanderlig kildeprojektion af source-committen, maalt mod dens trae. | [src](../../../core/services/agent_council.py#L531) |
| function | `_linked_commits_for_review` | `(worktree)` | Current linked-branch commits, separate from the immutable snapshot. | [src](../../../core/services/agent_council.py#L605) |
| function | `_git_bytes` | `(gitdir, args)` | Git mod en eksplicit gitdir; None naar kaldet fejler (aldrig en tavs tom streng). | [src](../../../core/services/agent_council.py#L633) |
| function | `_private_gitdir` | `(worktree)` | Agent-CLI'ens private gitdir ligger ved siden af worktree-stien. | [src](../../../core/services/agent_council.py#L644) |
| function | `_delivery_candidates` | `(worktree)` | De to commit-veje en leverance kan ligge i, med deres HEAD. | [src](../../../core/services/agent_council.py#L653) |
| function | `_delivery_head` | `(worktree)` | Leverancens autoritative source-commit og objektlager - laest fra begge commit-veje. | [src](../../../core/services/agent_council.py#L676) |
| function | `_authorized_baseline` | `(worktree)` | Den eksplicit autoriserede leverance-baseline, hvis nogen findes. | [src](../../../core/services/agent_council.py#L710) |
| function | `_delivery_baseline_manifest` | `(*, owner_user_id, assignment_id, base_sha, reason=…)` | Beregn og validér manifestet for en korrigeret leverance-baseline (ingen skrivning). | [src](../../../core/services/agent_council.py#L739) |
| function | `request_delivery_baseline` | `(*, owner_user_id, origin_session_id, assignment_id, base_sha, reason=…)` | Anmod om BJØRNS autorisation af en korrigeret leverance-baseline (approval-kort i Desk). | [src](../../../core/services/agent_council.py#L799) |
| function | `execute_baseline_authorization` | `(approval)` | Skriv baseline-artefaktet for en approval et MENNESKE har godkendt. | [src](../../../core/services/agent_council.py#L823) |
| function | `review_transfer` | `(*, worktree, requirements)` | Bind leverancens komplette diff til source-SHA, base-SHA, tree-id og checksum. | [src](../../../core/services/agent_council.py#L858) |
| function | `_store_review_transfer` | `(*, owner_user_id, assignment_id, agent_id, run_id, transfer)` | Gem den komplette diff og dens manifest som artefakter. Fejl her er en afvisning. | [src](../../../core/services/agent_council.py#L925) |
| function | `_sandbox_read_probe` | `(provider, *, root, path, want_sha256)` | Efterprøv at LÆSE ``path`` inde i ruttens FAKTISKE sandkasse og sammenlign sha256. | [src](../../../core/services/agent_council.py#L966) |
| function | `_reviewer_access_preflight` | `(*, worktree, transfer_refs, diff_afkortet, model, owner_user_id=…, origin_session_id=…, projection=…)` | Kan revieweren FAKTISK naa materialet gennem sin KONKRETE rutes autoriserede vaerktoejer? | [src](../../../core/services/agent_council.py#L1014) |
| function | `dispatch_review` | `(*, owner_user_id, origin_session_id, builder_assignment_id, requirements, parent_run_id=…, budget_tokens=…, idempotency_key=…, parent_agent_id=…, model=…)` | Start en uafhaengig reviewer af en builders FAERDIGE arbejde. | [src](../../../core/services/agent_council.py#L1114) |

## `core/services/agent_delivery_continuation.py`
_Leverance-dommens udfald: afvis, fortsæt eller anmod om integration._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_delivery_continue` | `(agent_id, result)` | Send agenten tilbage med dommerens feedback som ny opgave. | [src](../../../core/services/agent_delivery_continuation.py#L21) |
| function | `_fortsaettelser_brugt` | `(*, owner_user_id, origin_session_id, agent_id, assignment_id=…)` | Hvor mange fortsættelser dommen allerede har udløst for DENNE opgave. | [src](../../../core/services/agent_delivery_continuation.py#L125) |
| function | `_delivery_verdict_outcome` | `(agent_id, result)` | Omsæt leverance-dommen til et run-udfald — og udfør dens handling. | [src](../../../core/services/agent_delivery_continuation.py#L177) |

## `core/services/agent_dispatch.py`
_Agent dispatch orchestrator for code mode (spec §19)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `decide_dispatch` | `(task, *, force=…)` | Heuristik: dispatch agenter eller gør det inline? (§19.2) | [src](../../../core/services/agent_dispatch.py#L36) |
| function | `plan_dispatch` | `(task, *, executor_count=…)` | Byg rolle-planen for en dispatch (§19.3/§19.4). `executor_count` executors | [src](../../../core/services/agent_dispatch.py#L56) |
| function | `scan_skills_before_dispatch` | `(skill_contents)` | Kør skill_scanner på hver skill der vil eksekvere lokalt (§19.8). Blokerer | [src](../../../core/services/agent_dispatch.py#L74) |
| function | `dispatch_code_mode_task` | `(task, *, inline=…, executor_count=…, skill_contents=…, user_id=…, dry_run=…)` | Orchestrér en code-mode-opgave (§19.4). | [src](../../../core/services/agent_dispatch.py#L87) |

## `core/services/agent_fork_policy.py`
_Kontekstvalg for en agent: fresh eller fork, og hvad et modelskift koster (agent-contract-v1 G, spec 7.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ForkRefused` | `` | En fork der ville koste en ny behandling af hele konteksten og ikke er accepteret. | [src](../../../core/services/agent_fork_policy.py#L35) |
| method | `ForkRefused.__init__` | `(self, detail, options)` | — | [src](../../../core/services/agent_fork_policy.py#L40) |
| class | `InvalidContext` | `` | Ugyldigt kontekstvalg (ukendt mode, ugyldig effort). | [src](../../../core/services/agent_fork_policy.py#L45) |
| function | `same_model` | `(provider_a, model_a, provider_b, model_b)` | Samme provider OG samme serverede model. DeepSeeks kanoniske og legacy flash-navn er den samme model | [src](../../../core/services/agent_fork_policy.py#L56) |
| function | `parent_route` | `(parent_run_id)` | Parentens faktiske rute og effort fra dens varige run-post. Ukendt = tomme felter (aldrig gaettet). | [src](../../../core/services/agent_fork_policy.py#L67) |
| function | `snapshot_parent_turns` | `(*, owner_user_id, session_id)` | Tidspunktssnapshot af sessionens AFSLUTTEDE ture: alt til og med den sidste assistentbesked. Den | [src](../../../core/services/agent_fork_policy.py#L84) |
| function | `_redact` | `(text)` | — | [src](../../../core/services/agent_fork_policy.py#L113) |
| function | `context_cost` | `(provider, model, tokens, *, cached)` | Hvad ``tokens`` kontekst koster paa denne rute. ``cached`` = antaget cachetraef. | [src](../../../core/services/agent_fork_policy.py#L125) |
| function | `effort_options` | `(provider, model)` | Hvilke effort-niveauer modellen faktisk kan styres paa. Tomt = ingen styrbar effort (modellens standard). | [src](../../../core/services/agent_fork_policy.py#L141) |
| function | `resolve_effort` | `(*, parent, provider, model, requested=…)` | Agentens effektive reasoning effort. Arves fra parenten KUN naar den effektive rute er parentens egen; | [src](../../../core/services/agent_fork_policy.py#L147) |
| function | `effort_after_failover` | `(decision, provider, model)` | Efter et failover er ruten en anden: en arvet effort falder tilbage til den nye models standard; et | [src](../../../core/services/agent_fork_policy.py#L164) |
| function | `_promotable` | `(route, parent, owner)` | Indeks i kaeden for en kandidat der ER parentens model, ligger i hovedets eget lag og er tilladt for | [src](../../../core/services/agent_fork_policy.py#L179) |
| function | `plan_context` | `(*, owner_user_id, session_id, parent_run_id, route, context_mode=…, context_excerpt=…, accept_fork_switch=…, reasoning_effort=…)` | Beslut konteksten. Returnerer ``(plan, route)``; ``route`` er den uaendrede eller - ved | [src](../../../core/services/agent_fork_policy.py#L196) |
| function | `plan_view` | `(plan)` | Det kalderen ser: vejen, den ekstra kontekstomkostning og effort - aldrig selve snapshottet. | [src](../../../core/services/agent_fork_policy.py#L261) |
| function | `prompt_block` | `(fork)` | Teksten til agentens opgavelag: parentens afsluttede ture (data) eller det udvalgte uddrag. | [src](../../../core/services/agent_fork_policy.py#L269) |

## `core/services/agent_integration.py`
_Integration af en kodeagents arbejde - foerste forbruger af approval-flowet (agent-contract-v1 F4d, spec 8.1/8.2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `target_ref` | `()` | Grenen integrationen flettes ovenpaa. ``integration_target_ref`` i runtime.json (eller | [src](../../../core/services/agent_integration.py#L47) |
| function | `_is_generated_doc` | `(path)` | Er stien en deterministisk genereret artefakt der ikke hoerer i en agent-diff? | [src](../../../core/services/agent_integration.py#L88) |
| function | `_retained_worktree` | `(owner_user_id, assignment_id)` | — | [src](../../../core/services/agent_integration.py#L95) |
| function | `_checked_out_branch` | `(wt, gitdir)` | Laes HEAD fra det betroede gitdir, og undgaa agentens skrivbare .git-fil. | [src](../../../core/services/agent_integration.py#L104) |
| function | `_snapshot` | `(wt)` | Hvad der staar i worktree'et NU: diff-hash + filer. Samme beregning ved anmodning og ved udfoerelse. | [src](../../../core/services/agent_integration.py#L113) |
| function | `request_integration` | `(*, owner_user_id, origin_session_id, assignment_id, target_ref=…)` | Opret (eller genfind) approvalen. Kaster ``ContractError`` ved ukendt/ugyldigt worktree. | [src](../../../core/services/agent_integration.py#L145) |
| function | `_result_message` | `(approval, payload)` | Fortael parenten hvordan det gik, via den samme udbakke som agentresultater (ét svar pr. approval). | [src](../../../core/services/agent_integration.py#L183) |
| function | `execute_approved` | `(approval)` | Udfoer en GODKENDT integration. Bruger approvalen foerst (hoejst én gang). | [src](../../../core/services/agent_integration.py#L201) |
| function | `_record_outcome` | `(approval, outcome)` | Skriv ``integrated`` (med commit-sha) eller ``failed`` (med fejlkode + aarsag) og log ét journal-spor. | [src](../../../core/services/agent_integration.py#L246) |
| function | `reconcile_unterminated` | `(*, min_age_s=…)` | Forbrugte integrationer uden terminal post (f.eks. processen doede midt i udfoerelsen) faar ``failed``. | [src](../../../core/services/agent_integration.py#L262) |
| function | `reconcile_integrated` | `()` | Stempl ``decided/integrated`` paa retained worktrees hvis arbejde FAKTISK er i target-ref. | [src](../../../core/services/agent_integration.py#L281) |
| function | `_attributed_message` | `(message, approval)` | Saet de seks attribution-trailere paa en commit-besked fra integrations-flowet. | [src](../../../core/services/agent_integration.py#L319) |
| function | `_rev_blob` | `(repo, rev, path)` | Blob-id for ``rev:path``, eller tom streng naar stien ikke findes i revisionen. | [src](../../../core/services/agent_integration.py#L344) |
| function | `_verify_integration_tree` | `(repo, tree, transfer, head, excluded=…)` | Efterproev det FAKTISKE integrationstrae mod den reviewede leverance. | [src](../../../core/services/agent_integration.py#L350) |
| function | `_merge_verified` | `(wt, approval, args, head)` | Integration bundet til det VERIFICEREDE source-trae (commit-range), ikke worktreets index. | [src](../../../core/services/agent_integration.py#L375) |
| function | `_merge` | `(wt, approval, args, head)` | Flet agentens arbejde ovenpaa ``head`` (target-reffens spids nu; efterkommer af den godkendte base). | [src](../../../core/services/agent_integration.py#L447) |
| function | `run_pending` | `()` | Supervisor-tik: godkendte, ubrugte integrationer (f.eks. besluttet lige foer en genstart) udfoeres. | [src](../../../core/services/agent_integration.py#L519) |

