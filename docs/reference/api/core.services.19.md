# `core.services.19` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/heartbeat_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_inner_life_action_hints` | `()` | Tynd delegation til `heartbeat_action_hints` (Boy Scout: denne fil er 7.6k linjer). | [src](../../../core/services/heartbeat_runtime.py#L155) |
| function | `_scheduler_stop_event` | `()` | — | [src](../../../core/services/heartbeat_runtime.py#L210) |
| class | `HeartbeatExecutionResult` | `` | — | [src](../../../core/services/heartbeat_runtime.py#L265) |
| function | `start_heartbeat_scheduler` | `(*, name=…)` | Start planlægger-dæmonen. Selve tråden bor i heartbeat_scheduler. | [src](../../../core/services/heartbeat_runtime.py#L271) |
| function | `stop_heartbeat_scheduler` | `(*, name=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L286) |
| function | `_heartbeat_scheduler_running` | `()` | Lever planlægger-tråden? Ét sted, så de fire kaldesteder ikke driver fra | [src](../../../core/services/heartbeat_runtime.py#L291) |
| function | `_cheap_heartbeat_schedule_state` | `(name)` | Compute just the schedule-state dict without touching sub-surfaces. | [src](../../../core/services/heartbeat_runtime.py#L298) |
| function | `poll_heartbeat_schedule` | `(*, name=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L316) |
| function | `_advance_schedule_after_idle_beat` | `(*, name)` | Avancér skemaet let hvis det STADIG er 'due' efter en beat — dvs. beat'en landede i | [src](../../../core/services/heartbeat_runtime.py#L378) |
| function | `_run_heartbeat_tick_with_deadline` | `(*, name, trigger, deadline_seconds=…)` | Run a heartbeat tick on a background thread with a wall-clock deadline. | [src](../../../core/services/heartbeat_runtime.py#L410) |
| function | `_poll_heartbeat_schedule_with_trigger` | `(*, name, due_trigger)` | — | [src](../../../core/services/heartbeat_runtime.py#L471) |
| function | `heartbeat_runtime_surface` | `(name=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L501) |
| function | `_heartbeat_runtime_surface_uncached` | `(name=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L525) |
| function | `_build_cognitive_surfaces` | `()` | Build cognitive architecture surfaces safely (never raise). | [src](../../../core/services/heartbeat_runtime.py#L627) |
| function | `_safe_surface` | `(target, key, builder)` | Call builder and store result; swallow any errors. | [src](../../../core/services/heartbeat_runtime.py#L1212) |
| function | `run_heartbeat_tick` | `(*, name=…, trigger=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L1270) |
| function | `_daemon_tick_with_deadline` | `(name, fn, *args, deadline_seconds=…, **kwargs)` | Run a daemon tick on a background thread with a wall-clock deadline. | [src](../../../core/services/heartbeat_runtime.py#L1289) |
| function | `_run_heartbeat_tick_locked` | `(*, name=…, trigger=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L1380) |
| function | `load_heartbeat_policy` | `(name=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L2285) |
| function | `_build_heartbeat_context` | `(*, policy, merged_state, trigger)` | — | [src](../../../core/services/heartbeat_runtime.py#L2336) |
| function | `_build_heartbeat_cognitive_frame` | `(*, merged_state)` | — | [src](../../../core/services/heartbeat_runtime.py#L2556) |
| function | `_build_executive_visible_state` | `(*, merged_state, context)` | — | [src](../../../core/services/heartbeat_runtime.py#L2576) |
| function | `_decide_executive_action` | `(*, merged_state, context, now_iso)` | — | [src](../../../core/services/heartbeat_runtime.py#L2595) |
| function | `_execute_executive_decision` | `(executive_decision)` | — | [src](../../../core/services/heartbeat_runtime.py#L2677) |
| function | `_log_liveness_dedup` | `(signal, trigger)` | — | [src](../../../core/services/heartbeat_runtime.py#L2717) |
| function | `_build_heartbeat_liveness_signal` | `(*, merged_state, trigger)` | — | [src](../../../core/services/heartbeat_runtime.py#L2740) |
| function | `_select_heartbeat_target` | `(policy=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L3344) |
| function | `_runtime_selected_local_target` | `(*, settings)` | — | [src](../../../core/services/heartbeat_runtime.py#L3469) |
| function | `_phase1_rule_based_decision` | `(*, policy, open_loops, liveness=…, prompt=…)` | Rule-based heartbeat decision for phase1-runtime or LLM-failure fallback. | [src](../../../core/services/heartbeat_runtime.py#L3492) |
| function | `_execute_heartbeat_model` | `(*, prompt, target, policy, open_loops, liveness=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L3602) |
| function | `_recent_ping_history` | `(*, limit=…)` | Return the last N assistant ping_text strings already delivered. | [src](../../../core/services/heartbeat_runtime.py#L3713) |
| function | `_user_recently_active` | `(minutes)` | Return True if any user-role chat message landed within the window. | [src](../../../core/services/heartbeat_runtime.py#L3747) |
| function | `_active_chat_gate_blocked_result` | `(*, tick_id, decision_type, minutes)` | Build the blocked-result + emit deferred event for active-chat gate. | [src](../../../core/services/heartbeat_runtime.py#L3780) |
| function | `_heartbeat_prompt_text` | `(base_text)` | — | [src](../../../core/services/heartbeat_runtime.py#L3810) |
| function | `_parse_heartbeat_decision` | `(raw_text)` | — | [src](../../../core/services/heartbeat_runtime.py#L3937) |
| function | `_parse_heartbeat_decision_bounded` | `(raw_text)` | — | [src](../../../core/services/heartbeat_runtime.py#L3959) |
| function | `_bounded_heartbeat_failure_decision` | `(*, failure_kind, detail, target)` | — | [src](../../../core/services/heartbeat_runtime.py#L3973) |
| function | `_validate_heartbeat_decision` | `(*, decision, policy, workspace_dir, tick_id)` | — | [src](../../../core/services/heartbeat_runtime.py#L3999) |
| function | `_dispatch_runtime_hook_events_safely` | `(*, event_kinds=…, limit=…)` | — | [src](../../../core/services/heartbeat_runtime.py#L4591) |
| function | `_recover_bounded_heartbeat_liveness_decision` | `(*, decision, policy, liveness)` | — | [src](../../../core/services/heartbeat_runtime.py#L4611) |
| function | `_run_bounded_conflict_resolution` | `(*, decision, context, policy)` | Run conflict resolution using existing runtime signals. | [src](../../../core/services/heartbeat_runtime.py#L4669) |
| function | `_apply_conflict_resolution_to_decision` | `(*, decision, conflict_trace)` | Apply conflict resolution to modify or preserve the decision. | [src](../../../core/services/heartbeat_runtime.py#L4756) |
| function | `_execute_continue_internal` | `(*, conflict_trace, trigger)` | Execute a bounded internal continuation when conflict chose continue_internal. | [src](../../../core/services/heartbeat_runtime.py#L4772) |
| function | `_heartbeat_ping_candidate_ready` | `(*, policy)` | — | [src](../../../core/services/heartbeat_runtime.py#L4827) |
| function | `_execute_heartbeat_internal_action` | `(*, action_type, tick_id, workspace_dir)` | — | [src](../../../core/services/heartbeat_runtime.py#L4848) |
| function | `_summarize_heartbeat_capability_invocations` | `(invocations)` | — | [src](../../../core/services/heartbeat_runtime.py#L6229) |
| function | `_record_heartbeat_outcome` | `(*, policy, persisted, tick_id, trigger, tick_status, decision_type, decision_summary, decision_reason, blocked_reason, currently_ticking, last_trigger_source, provider, model, lane, budget_status, model_source=…, resolution_status=…, fallback_used=…, execution_status=…, parse_status=…, ping_eligible, ping_result, action_status, action_summary, action_type, action_artifact, raw_response, input_tokens, output_tokens, cost_usd, started_at, finished_at, workspace_dir)` | — | [src](../../../core/services/heartbeat_runtime.py#L6269) |
| function | `_merge_runtime_state` | `(*, policy, persisted, now)` | — | [src](../../../core/services/heartbeat_runtime.py#L6447) |
| function | `_tick_blocked_reason` | `(merged_state)` | — | [src](../../../core/services/heartbeat_runtime.py#L6537) |
| function | `_compute_next_tick_at` | `(*, interval_minutes, last_tick_at, enabled)` | — | [src](../../../core/services/heartbeat_runtime.py#L6551) |
| function | `_resolve_tick_activity_state` | `(*, persisted, now)` | — | [src](../../../core/services/heartbeat_runtime.py#L6561) |
| function | `_write_heartbeat_state_artifact` | `(*, workspace_dir, payload)` | — | [src](../../../core/services/heartbeat_runtime.py#L6597) |
| function | `_default_persisted_state` | `()` | — | [src](../../../core/services/heartbeat_runtime.py#L6612) |
| function | `_heartbeat_state_summary` | `(*, enabled, schedule_status, last_decision_type, last_result)` | — | [src](../../../core/services/heartbeat_runtime.py#L6651) |
| function | `_persist_runtime_state` | `(*, policy, persisted, now, overrides)` | — | [src](../../../core/services/heartbeat_runtime.py#L6665) |
| function | `_load_provider_api_key` | `(*, provider, profile)` | — | [src](../../../core/services/heartbeat_runtime.py#L6728) |
| function | `record_phased_tick` | `(*, name, trigger, result)` | Skriv et faset tik ind i uret — saa kadencen faktisk rykker. | [src](../../../core/services/heartbeat_runtime.py#L6755) |
| function | `_heartbeat_busy_result` | `(*, name, trigger)` | — | [src](../../../core/services/heartbeat_runtime.py#L6830) |
| function | `_detect_startup_drift` | `(*, name, phase, overrides, actual_state)` | Compare intended overrides against what SELECT-back actually returned. | [src](../../../core/services/heartbeat_runtime.py#L6881) |
| function | `_persist_runtime_state_with_diagnostics` | `(*, name, phase, policy, persisted, now, overrides)` | Wrapper around _persist_runtime_state that re-raises with stack trace | [src](../../../core/services/heartbeat_runtime.py#L6945) |
| function | `_prepare_scheduler_startup` | `(*, name)` | — | [src](../../../core/services/heartbeat_runtime.py#L6986) |
| function | `_mark_scheduler_health` | `(*, name, health)` | Sæt scheduler_health — kaldes af dæmon-tråden selv efter første iteration. | [src](../../../core/services/heartbeat_runtime.py#L7124) |
| function | `_mark_scheduler_stopped` | `(*, name)` | — | [src](../../../core/services/heartbeat_runtime.py#L7138) |
| function | `_emit_schedule_transitions` | `(state)` | — | [src](../../../core/services/heartbeat_runtime.py#L7163) |
| function | `_heartbeat_runtime_bias_from_recent_work` | `(*, kind)` | — | [src](../../../core/services/heartbeat_runtime.py#L7204) |
| function | `call_heartbeat_llm_simple` | `(prompt, *, max_tokens=…)` | Call the heartbeat model with a plain prompt. Returns the response text. | [src](../../../core/services/heartbeat_runtime.py#L7250) |

## `core/services/heartbeat_runtime_helpers.py`
_Pure leaf helpers extracted from ``heartbeat_runtime``._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_log_debug` | `(message, **fields)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L25) |
| function | `_hours_since_iso` | `(value)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L33) |
| function | `_detect_visible_language` | `()` | Detect the language Bjørn is currently using in webchat. | [src](../../../core/services/heartbeat_runtime_helpers.py#L47) |
| function | `_classify_heartbeat_execution_exception` | `(exc)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L105) |
| function | `_http_error_detail` | `(exc)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L114) |
| function | `_parse_heartbeat_key_values` | `(text)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L124) |
| function | `_parse_bool` | `(value, *, default, truthy=…)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L136) |
| function | `_parse_int` | `(value, *, default, minimum)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L154) |
| function | `_extract_json_object` | `(text)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L164) |
| function | `_extract_openai_text` | `(data)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L192) |
| function | `_extract_openrouter_text` | `(data)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L208) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L219) |
| function | `_estimate_tokens` | `(text)` | — | [src](../../../core/services/heartbeat_runtime_helpers.py#L228) |
| function | `_value_drifted` | `(expected, actual)` | True if expected ≠ actual under tolerant comparison. | [src](../../../core/services/heartbeat_runtime_helpers.py#L232) |

## `core/services/heartbeat_runtime_influence.py`
_``_build_influence_trace`` extracted from ``heartbeat_runtime`` (Boy-Scout)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_build_influence_trace` | `(*, private_brain, liveness, self_knowledge_summary, embodied_state=…, affective_meta_state=…, epistemic_runtime_state=…, loop_runtime=…, prompt_evolution=…, subagent_ecology=…, council_runtime=…, adaptive_planner=…, adaptive_reasoning=…, dream_influence=…, guided_learning=…, adaptive_learning=…, self_system_code_awareness=…, tool_intent=…)` | Build a bounded trace of what cognitive inputs were available to heartbeat. | [src](../../../core/services/heartbeat_runtime_influence.py#L27) |

## `core/services/heartbeat_runtime_providers.py`
_Concrete heartbeat provider-executor bodies extracted from ``heartbeat_runtime``._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_bogfoer_ollama_kald` | `(*, provider, model, input_tokens, output_tokens, cache_hit_tokens, cache_miss_tokens, lane=…)` | Heartbeat-lanens indgang til den fælles Ollama-bogføring. | [src](../../../core/services/heartbeat_runtime_providers.py#L26) |
| function | `_execute_ollama_prompt` | `(*, prompt, target)` | — | [src](../../../core/services/heartbeat_runtime_providers.py#L60) |
| function | `_execute_openai_prompt` | `(*, prompt, target)` | — | [src](../../../core/services/heartbeat_runtime_providers.py#L125) |
| function | `_execute_openrouter_prompt` | `(*, prompt, target)` | — | [src](../../../core/services/heartbeat_runtime_providers.py#L151) |
| function | `_execute_groq_prompt` | `(*, prompt, target)` | — | [src](../../../core/services/heartbeat_runtime_providers.py#L195) |

## `core/services/heartbeat_scheduler.py`
_Hjerteslagets dæmon — tråden der spørger «er det tid?» hvert 30. sekund._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `is_running` | `()` | Lever planlægger-tråden? | [src](../../../core/services/heartbeat_scheduler.py#L49) |
| function | `iterations` | `()` | Antal gennemløb siden tråden startede. Står tallet stille, er løkken væk. | [src](../../../core/services/heartbeat_scheduler.py#L59) |
| function | `stop_event` | `()` | — | [src](../../../core/services/heartbeat_scheduler.py#L64) |
| function | `start` | `(*, name=…)` | Start dæmonen. Er den allerede i gang, sker der ingenting. | [src](../../../core/services/heartbeat_scheduler.py#L68) |
| function | `stop` | `(*, name=…)` | — | [src](../../../core/services/heartbeat_scheduler.py#L113) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/heartbeat_scheduler.py#L133) |
| function | `assess_liveness` | `(*, scheduler_active, scheduler_health, next_tick_at, last_tick_at=…, interval_minutes=…, thread_running, iterations_count, db_last_tick_started_at=…, now=…)` | Dom om dæmonen LEVER, ud fra målinger — ikke ud fra flaget alene. | [src](../../../core/services/heartbeat_scheduler.py#L150) |
| function | `watchdog_is_running` | `()` | Lever den uafhængige vagttråd i denne proces? | [src](../../../core/services/heartbeat_scheduler.py#L236) |
| function | `watchdog_check` | `(*, now=…)` | Én kontrol. Genstarter kun hvis STALLED OG iterations() ikke er steget | [src](../../../core/services/heartbeat_scheduler.py#L241) |
| function | `_watchdog_loop` | `()` | — | [src](../../../core/services/heartbeat_scheduler.py#L285) |
| function | `start_watchdog` | `()` | Idempotent. Stoppes ikke af stop() — et bevidst stop sætter | [src](../../../core/services/heartbeat_scheduler.py#L293) |
| function | `stop_watchdog` | `()` | — | [src](../../../core/services/heartbeat_scheduler.py#L306) |
| function | `_loop` | `(*, name, startup_recovery_requested)` | — | [src](../../../core/services/heartbeat_scheduler.py#L312) |

## `core/services/hentede_vaerktoejer.py`
_Hvad der sker EFTER en `load_more_tools`-hentning — og hvorfor det kan slukkes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `frosset` | `()` | Skal værktøjsarrayet holdes helt stille efter en hentning? | [src](../../../core/services/hentede_vaerktoejer.py#L71) |
| function | `hentede_navne` | `(tool_results)` | Navnene fra `load_more_tools`-resultater i denne runde, i rækkefølge. | [src](../../../core/services/hentede_vaerktoejer.py#L85) |
| function | `udvid_laasen` | `(session_id, navne)` | Læg de hentede navne i session-låsen — med mindre arrayet er frosset. | [src](../../../core/services/hentede_vaerktoejer.py#L100) |
| function | `flet_ind` | `(definitions, navne, alle)` | Flet de hentede definitioner ind i rundens array — med mindre frosset. | [src](../../../core/services/hentede_vaerktoejer.py#L120) |

## `core/services/hf_connector.py`
_Hugging Face-connector — søg modeller/datasets via Hub API._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_headers` | `()` | — | [src](../../../core/services/hf_connector.py#L43) |
| function | `_get` | `(path, params=…)` | — | [src](../../../core/services/hf_connector.py#L52) |
| function | `search_models` | `(query, *, limit=…)` | — | [src](../../../core/services/hf_connector.py#L67) |
| function | `model_info` | `(model_id)` | — | [src](../../../core/services/hf_connector.py#L85) |

## `core/services/hollow_promise_census.py`
_Optælling af tomme løfter — så Centralen kan SE Jarvis' værste mønster._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_census_queries` | `(use_run_id)` | — | [src](../../../core/services/hollow_promise_census.py#L89) |
| function | `_has_run_id_column` | `(conn)` | — | [src](../../../core/services/hollow_promise_census.py#L116) |
| function | `_since` | `(hours)` | ISO-UTC-grænse. DB'en gemmer `2026-09-05T16:20:19.213749+00:00`, så en | [src](../../../core/services/hollow_promise_census.py#L121) |
| function | `census` | `(hours=…)` | Indikator pr. model, manglende runmatch og værnets egne tal. Self-safe. | [src](../../../core/services/hollow_promise_census.py#L129) |
| function | `_guard_counts` | `(grænse, workspace_name=…)` | Hvad værnet selv greb i samme workspace. Self-safe og fail-closed. | [src](../../../core/services/hollow_promise_census.py#L215) |

## `core/services/hollow_promise_guard.py`
_Hollow-promise guard (4. jul) — fang "lovede handling, kaldte intet værktøj"._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_last_sentence` | `(text)` | Sidste hele sætning. Løftet står dér — det er dét man efterlades med. | [src](../../../core/services/hollow_promise_guard.py#L145) |
| function | `_first_person_promise` | `(tail)` | Første-persons-mønsteret, men et NÆGTET udsagn er ikke et løfte. | [src](../../../core/services/hollow_promise_guard.py#L154) |
| function | `is_promise_of_action` | `(text)` | True hvis `text` lover at assistenten tager en handling imminent. Self-safe. | [src](../../../core/services/hollow_promise_guard.py#L173) |
| function | `is_deferred_text_promise` | `(text)` | True for a promise to emit another prose section after this run ends. | [src](../../../core/services/hollow_promise_guard.py#L206) |
| function | `is_hollow_promise` | `(final_text, total_tool_calls, user_message=…, nudged_already=…, last_round_tool_calls=…)` | Tom løfte = lovede handling + NUL tool-kald i SIDSTE runde + ikke allerede nudget. | [src](../../../core/services/hollow_promise_guard.py#L217) |
| function | `hollow_promise_guard_enabled` | `()` | Default TRUE (Bjørn bad om værnet 4. jul). Env `JARVIS_HOLLOW_PROMISE_GUARD` vinder; | [src](../../../core/services/hollow_promise_guard.py#L249) |

## `core/services/hollow_promise_round.py`
_Hollow-promise follow-through (redesign 2026-09-04)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `supports_forced_tool_choice` | `(provider)` | — | [src](../../../core/services/hollow_promise_round.py#L35) |
| function | `next_round_tool_choice` | `(*, force_summary, hollow_force, provider)` | Sampling param for the next follow-up round. | [src](../../../core/services/hollow_promise_round.py#L39) |
| function | `_publish` | `(kind, payload)` | — | [src](../../../core/services/hollow_promise_round.py#L52) |
| function | `note_detected` | `(*, run_id, provider, model, round_index, session_id, forced)` | — | [src](../../../core/services/hollow_promise_round.py#L60) |
| function | `note_outcome` | `(*, run_id, provider, model, round_index, session_id, forced, tool_calls, tool_names=…)` | Persist the outcome of the round after a hollow promise. Returns resolved. | [src](../../../core/services/hollow_promise_round.py#L68) |
| function | `hollow_promise_note` | `(model=…)` | Sætningen der siges højt når BEGGE tvungne forsøg gav nul værktøjskald. | [src](../../../core/services/hollow_promise_round.py#L96) |

## `core/services/identity_canon.py`
_Kanonisk identitets-narrativ-store — den strukturelle kur mod sonnet-spøgelset._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/services/identity_canon.py#L47) |
| function | `_ensure_identity_canon_table` | `(conn)` | Lazy DDL for begge tabeller. Idempotent. Self-safe (kalderen wrapper). | [src](../../../core/services/identity_canon.py#L51) |
| function | `_seed_if_empty` | `(conn)` | Idempotent seed: sonnet-korrektionen (kritisk) + valgfrit voice-canon. Kaldes under _ensure. | [src](../../../core/services/identity_canon.py#L77) |
| function | `_ensure_and_seed` | `(conn)` | — | [src](../../../core/services/identity_canon.py#L104) |
| function | `set_canon_thread` | `(*, thread, canon_text, updated_by=…)` | Owner/governed-self-surgery opdaterer en kanon-tråd. Upsert. Self-safe. | [src](../../../core/services/identity_canon.py#L117) |
| function | `get_canon` | `()` | Alle aktive kanon-tråde som {thread: canon_text}. Self-safe (tom dict ved fejl). | [src](../../../core/services/identity_canon.py#L138) |
| function | `list_acknowledged_corrections` | `(*, active_only=…)` | De kendte konfabulationer (anti-drift-listen). Self-safe (tom liste ved fejl). | [src](../../../core/services/identity_canon.py#L151) |
| function | `add_acknowledged_correction` | `(*, claim_pattern, reason)` | Tilføj en konfabulation til anti-drift-listen. Self-safe. | [src](../../../core/services/identity_canon.py#L168) |
| function | `build_identity_canon_surface` | `()` | Central-CLI-view: kanon-tråde + anerkendte korrektioner + seneste drift-fangster. Self-safe. | [src](../../../core/services/identity_canon.py#L187) |
| function | `_recent_drift_catches` | `(limit=…)` | Seneste identity_drift-observe-hændelser fra central trace, hvis let tilgængeligt. Self-safe. | [src](../../../core/services/identity_canon.py#L206) |

## `core/services/identity_composer.py`
_Identity Composer — entity name lookup and signal-driven preamble._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_identity_file` | `()` | Resolve IDENTITY.md path lazily so shared_dir() reads env at call time. | [src](../../../core/services/identity_composer.py#L18) |
| function | `get_entity_name` | `()` | Return the entity name from IDENTITY.md. Cached after first read. | [src](../../../core/services/identity_composer.py#L24) |
| function | `get_entity_pronouns` | `()` | Return the entity pronouns from IDENTITY.md. Cached after first read. | [src](../../../core/services/identity_composer.py#L32) |
| function | `invalidate_identity_cache` | `()` | Clear name + pronouns caches. Call after editing IDENTITY.md. | [src](../../../core/services/identity_composer.py#L43) |
| function | `identity_prompt_prefix` | `()` | Return 'Du er <name>' — used as role-setting prefix in cheap-lane prompts. | [src](../../../core/services/identity_composer.py#L55) |
| function | `_parse_field_from_identity` | `(field, fallback)` | — | [src](../../../core/services/identity_composer.py#L64) |
| function | `_read_bearing` | `()` | Read current_bearing from personality vector. Returns '' on failure. | [src](../../../core/services/identity_composer.py#L77) |
| function | `_read_energy` | `()` | Read energy_level from body_state surface. Returns '' on failure. | [src](../../../core/services/identity_composer.py#L87) |
| function | `build_identity_preamble` | `()` | Return signal-driven identity string: '{name}. {bearing}. {energy}.' | [src](../../../core/services/identity_composer.py#L97) |
| function | `build_identity_composer_surface` | `()` | Mission Control surface for the identity preamble composer. | [src](../../../core/services/identity_composer.py#L130) |

## `core/services/identity_drift_daemon.py`
_Identity drift daemon — detect unauthorized changes to identity files._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/identity_drift_daemon.py#L58) |
| function | `_sha256` | `(content)` | — | [src](../../../core/services/identity_drift_daemon.py#L62) |
| function | `_workspace_dir` | `()` | Resolve the shared state dir for identity files. | [src](../../../core/services/identity_drift_daemon.py#L71) |
| function | `_dir_for` | `(filename, shared)` | Hvor filen FAKTISK læses fra af prompten. | [src](../../../core/services/identity_drift_daemon.py#L82) |
| function | `_was_change_logged` | `(filename, change_at)` | Check identity_mutation_log for any entry on this file within | [src](../../../core/services/identity_drift_daemon.py#L98) |
| function | `_classify_drift_via_llm` | `(*, filename, prior_content, current_content)` | Ask the quality lane to classify the change. | [src](../../../core/services/identity_drift_daemon.py#L126) |
| function | `_check_one_file` | `(workspace_dir, filename, now)` | Examine one watched file. Returns a per-file result dict. | [src](../../../core/services/identity_drift_daemon.py#L189) |
| function | `tick_identity_drift_daemon` | `()` | Run one identity-drift detection cycle if cadence elapsed. | [src](../../../core/services/identity_drift_daemon.py#L296) |
| function | `build_identity_drift_surface` | `()` | — | [src](../../../core/services/identity_drift_daemon.py#L334) |

## `core/services/identity_drift_guard.py`
_Anti-drift-validator — kernen i den kanoniske identitets-store (Spec H §2.3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_enforce` | `()` | Shadow-først: strip er OFF indtil flag EKSPLICIT flippes efter shadow-eval. Self-safe. | [src](../../../core/services/identity_drift_guard.py#L20) |
| function | `_patterns` | `()` | Aktive acknowledged_corrections. Self-safe (tom liste ved fejl). | [src](../../../core/services/identity_drift_guard.py#L30) |
| function | `_matches` | `(text_low, claim_pattern)` | Returnér det første matchende nøgleord/alternativ (pipe-separeret) — ellers None. Self-safe. | [src](../../../core/services/identity_drift_guard.py#L39) |
| function | `_observe` | `(source, flags)` | Metadata-only observe (correction_id/source/count) — ALDRIG narrativ-teksten (§24.4). Self-safe. | [src](../../../core/services/identity_drift_guard.py#L52) |
| function | `identity_drift_guard` | `(text, *, source)` | Scan `text` for kendte konfabulationer → observe drift. | [src](../../../core/services/identity_drift_guard.py#L68) |
| function | `_strip` | `(text, flags)` | Fjern sætninger der indeholder et matchende nøgleord (senere-fase enforce). Self-safe. | [src](../../../core/services/identity_drift_guard.py#L104) |

## `core/services/identity_drift_proposer.py`
_Identity drift proposer — when drift is sustained, propose IDENTITY.md update._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_analyze_long_drift` | `(*, lookback_days=…)` | Compare last 7 days of snapshots against the rest of the lookback window. | [src](../../../core/services/identity_drift_proposer.py#L55) |
| function | `propose_identity_update_if_drifted` | `()` | If sustained drift detected, file a plan_proposal to update IDENTITY.md. | [src](../../../core/services/identity_drift_proposer.py#L120) |
| function | `_exec_propose_identity_drift` | `(args)` | — | [src](../../../core/services/identity_drift_proposer.py#L176) |

## `core/services/identity_guard.py`
_Identity-mismatch-detection + pushback (spec 2026-06-21 §3, §4)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `extract_claimed_name` | `(message)` | Returnér det erklærede navn (normaliseret, Title-case) eller None. | [src](../../../core/services/identity_guard.py#L40) |
| function | `_known_user_names` | `()` | Map normaliseret display-navn → user_id, fra users.json (best-effort). | [src](../../../core/services/identity_guard.py#L52) |
| function | `_pushback_count` | `(session_id)` | — | [src](../../../core/services/identity_guard.py#L67) |
| function | `_bump_pushback` | `(session_id)` | — | [src](../../../core/services/identity_guard.py#L81) |
| function | `reset_pushback` | `(session_id)` | — | [src](../../../core/services/identity_guard.py#L97) |
| function | `_display_name_for` | `(user_id)` | — | [src](../../../core/services/identity_guard.py#L110) |
| function | `guard_incoming` | `(message, *, session_id, user_id)` | Samlet gate FØR LLM-kald — Auth-cluster GENNEM Den Intelligente Central (observe). | [src](../../../core/services/identity_guard.py#L129) |
| function | `_guard_incoming_impl` | `(message, *, session_id, user_id)` | Samlet gate FØR LLM-kald: (1) låst session/konto → mute, (2) identity-mismatch | [src](../../../core/services/identity_guard.py#L149) |
| function | `check_identity` | `(message, *, session_id, session_user_id, session_display_name=…)` | Kør identity-guard på en indgående besked. | [src](../../../core/services/identity_guard.py#L179) |

## `core/services/identity_mutation_log.py`
_Identity mutation log — full audit trail for Tier 3 auto-mutations._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `is_auto_mutation_enabled` | `()` | Read kill switch from authorization file. | [src](../../../core/services/identity_mutation_log.py#L48) |
| function | `is_target_authorized` | `(path)` | Check if a target path is in the authorized Tier 3 list. | [src](../../../core/services/identity_mutation_log.py#L63) |
| function | `is_infrastructure_blocked` | `(target)` | Check if target hits an infrastructure-blocked module. | [src](../../../core/services/identity_mutation_log.py#L71) |
| function | `_hash_text` | `(text)` | — | [src](../../../core/services/identity_mutation_log.py#L77) |
| function | `_diff_summary` | `(before, after)` | Compact diff stats. | [src](../../../core/services/identity_mutation_log.py#L81) |
| function | `record_mutation` | `(*, target_path, before_content, after_content, reason, proposer=…)` | Record a mutation for audit. Returns mutation_id for rollback reference. | [src](../../../core/services/identity_mutation_log.py#L95) |
| function | `rollback_mutation` | `(mutation_id)` | Restore the BEFORE content for a recorded mutation. | [src](../../../core/services/identity_mutation_log.py#L163) |
| function | `list_mutations` | `(*, limit=…, target_filter=…)` | — | [src](../../../core/services/identity_mutation_log.py#L206) |
| function | `_exec_list_identity_mutations` | `(args)` | — | [src](../../../core/services/identity_mutation_log.py#L230) |
| function | `_exec_rollback_identity_mutation` | `(args)` | — | [src](../../../core/services/identity_mutation_log.py#L240) |
| function | `_exec_identity_mutation_status` | `(args)` | — | [src](../../../core/services/identity_mutation_log.py#L244) |

## `core/services/identity_sketch.py`
_Persistent Identity Sketch — dynamic "who am I right now" document._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `get_identity_sketch` | `()` | Read current sketch from state file. Returns {} if never written. | [src](../../../core/services/identity_sketch.py#L56) |
| function | `identity_sketch_surface` | `()` | Mission Control surface — current sketch status. | [src](../../../core/services/identity_sketch.py#L61) |
| function | `update_identity_sketch` | `(trigger=…)` | Generate fresh sketch from live signals and persist it. | [src](../../../core/services/identity_sketch.py#L80) |
| function | `_lane_models` | `(settings)` | Læs model+provider pr. lane fra et RuntimeSettings-objekt. | [src](../../../core/services/identity_sketch.py#L120) |
| function | `_gather_signals` | `()` | Collect live signals for sketch generation. Gracefully handles failures. | [src](../../../core/services/identity_sketch.py#L143) |
| function | `_generate_sketch_text` | `(signals)` | Call compact_llm to generate sketch text from signals. | [src](../../../core/services/identity_sketch.py#L266) |
| function | `_model_line` | `(signals)` | Model-linjen til prompten — uden hardkodet default-model. | [src](../../../core/services/identity_sketch.py#L321) |
| function | `_fallback_sketch` | `(signals)` | Simple fallback sketch when compact_llm is unavailable. | [src](../../../core/services/identity_sketch.py#L337) |
| function | `_is_stale` | `(updated_at, *, ttl_seconds=…)` | Check if sketch is older than ttl_seconds (default 6 hours). | [src](../../../core/services/identity_sketch.py#L363) |
| function | `tick_identity_sketch_daemon` | `()` | Heartbeat daemon tick — refresh the sketch when stale (>6h). | [src](../../../core/services/identity_sketch.py#L382) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/identity_sketch.py#L427) |

## `core/services/idle_consolidation.py`
_Bounded sleep / idle consolidation light._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `run_idle_consolidation` | `(*, trigger=…, last_visible_at=…)` | Run one bounded idle consolidation pass. | [src](../../../core/services/idle_consolidation.py#L25) |
| function | `build_idle_consolidation_from_inputs` | `(*, private_brain_context, witness_surface, emergent_surface, embodied_state, loop_runtime, inner_voice_state, now=…)` | Build a bounded consolidation plan from runtime truth inputs. | [src](../../../core/services/idle_consolidation.py#L183) |
| function | `build_idle_consolidation_surface` | `()` | — | [src](../../../core/services/idle_consolidation.py#L312) |
| function | `_load_runtime_inputs` | `()` | — | [src](../../../core/services/idle_consolidation.py#L342) |
| function | `_adjacent_producer_block` | `(*, now, trigger)` | — | [src](../../../core/services/idle_consolidation.py#L368) |
| function | `_latest_sleep_consolidation_record` | `()` | — | [src](../../../core/services/idle_consolidation.py#L393) |
| function | `_classify_consolidation_state` | `(*, witness_surface, emergent_surface, embodied_state, loop_runtime)` | — | [src](../../../core/services/idle_consolidation.py#L400) |
| function | `_choose_focus` | `(*, witness_summary, emergent_summary, loop_summary, embodied_state)` | — | [src](../../../core/services/idle_consolidation.py#L419) |
| function | `_build_summary` | `(*, consolidation_state, source_inputs, loop_summary, embodied_state)` | — | [src](../../../core/services/idle_consolidation.py#L435) |
| function | `_build_detail` | `(*, brain_summary, source_inputs, loop_summary, embodied_state)` | — | [src](../../../core/services/idle_consolidation.py#L451) |
| function | `_is_near_duplicate` | `(summary, recent_records)` | — | [src](../../../core/services/idle_consolidation.py#L471) |
| function | `_blocked` | `(*, reason, cadence_state, trigger, now, reference)` | — | [src](../../../core/services/idle_consolidation.py#L487) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/idle_consolidation.py#L512) |

## `core/services/idle_thinking.py`
_Idle Thinking — Jarvis tænker frit når han er alene._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `run_idle_thought` | `()` | Run a single idle thought when in appropriate phase. | [src](../../../core/services/idle_thinking.py#L18) |
| function | `build_idle_thinking_surface` | `()` | — | [src](../../../core/services/idle_thinking.py#L83) |

## `core/services/import_head_guard.py`
_Import-divergens-vagt — opdager hybrid-import efter checkout/branch-skift._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_run_git` | `(repo, *args)` | — | [src](../../../core/services/import_head_guard.py#L51) |
| function | `_load_state` | `(key, *, db_path=…, state_path=…)` | Læs en state-nøgle. state_path (JSON-fil) bruges i tests; ellers | [src](../../../core/services/import_head_guard.py#L59) |
| function | `_save_state` | `(key, value_json, *, db_path=…, state_path=…)` | Skriv en state-nøgle (runtime_state_kv, eller JSON-fil i tests). | [src](../../../core/services/import_head_guard.py#L91) |
| function | `snapshot_boot_head` | `(*, repo_path=…, db_path=…, state_path=…)` | Gem træets HEAD + dirty-note som boot-markør ('import_head_at_boot'). | [src](../../../core/services/import_head_guard.py#L133) |
| function | `_alert` | `(boot_head, live_head, dirty)` | Alarm ved divergens: ntfy + central-nerve + durable attention + log. | [src](../../../core/services/import_head_guard.py#L157) |
| function | `check_import_head_divergence` | `(*, repo_path=…, db_path=…, state_path=…, force=…, alert=…)` | Sammenlign live HEAD med boot-HEAD. Divergens → alarm ÉN gang + flag. | [src](../../../core/services/import_head_guard.py#L201) |

## `core/services/impulse_executor.py`
_Impulse Executor — konverterer impulser til konkrete handlinger._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ExecutedAction` | `` | Record of an impulse that was executed as a concrete action. | [src](../../../core/services/impulse_executor.py#L96) |
| function | `select_action` | `(direction, strength)` | Select the most appropriate action for a given direction and strength. | [src](../../../core/services/impulse_executor.py#L122) |
| function | `execute_impulse` | `(impulse)` | Execute a single impulse — convert it to a concrete action. | [src](../../../core/services/impulse_executor.py#L145) |
| function | `_perform_action` | `(action_type, direction, topic, strength)` | Actually perform the selected action. Returns (result, detail). | [src](../../../core/services/impulse_executor.py#L215) |
| function | `_action_push_initiative` | `(direction, topic, strength)` | Push an initiative to the initiative queue. | [src](../../../core/services/impulse_executor.py#L246) |
| function | `_action_search_memory` | `(topic)` | Search memory for related information. | [src](../../../core/services/impulse_executor.py#L262) |
| function | `_action_deep_analyze` | `(topic)` | Trigger a deep analysis. | [src](../../../core/services/impulse_executor.py#L271) |
| function | `_action_propose_edit` | `(topic)` | Propose a source edit. | [src](../../../core/services/impulse_executor.py#L280) |
| function | `_action_notify` | `(action_type, direction, topic, strength)` | Notify the user about an impulse. | [src](../../../core/services/impulse_executor.py#L289) |
| function | `_action_adjust_mood` | `(direction)` | Adjust mood based on retreat impulse. | [src](../../../core/services/impulse_executor.py#L300) |
| function | `_action_journal` | `(topic, strength)` | Write a project journal entry. | [src](../../../core/services/impulse_executor.py#L309) |
| function | `_action_compose_outreach` | `(direction, topic, strength)` | Spor-1: compose and send an outreach message via outreach_composer. | [src](../../../core/services/impulse_executor.py#L318) |
| function | `_observe_impulse_tick` | `(*, pending, executed, starved)` | EGRESS-FRI liveness til Centralen (rettet 2026-07-01: var central().observe). Kaster aldrig. | [src](../../../core/services/impulse_executor.py#L344) |
| function | `run_impulse_executor_tick` | `()` | Run one tick of the impulse executor. | [src](../../../core/services/impulse_executor.py#L355) |
| function | `get_execution_log` | `(limit=…)` | Return recent execution log entries. | [src](../../../core/services/impulse_executor.py#L404) |
| function | `snapshot` | `()` | Return serializable snapshot of executor state. | [src](../../../core/services/impulse_executor.py#L409) |

## `core/services/in_flight_runs.py`
_In-flight run tracker for resume-after-interrupt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `StaleRecoveryClaim` | `` | A superseded recovery generation attempted to mutate durable truth. | [src](../../../core/services/in_flight_runs.py#L48) |
| function | `_med_laas` | `()` | Serialize recovery-journal read/modify/write across API and runtime. | [src](../../../core/services/in_flight_runs.py#L53) |
| function | `_proc_start_ticks` | `(pid)` | Start-tid for ``pid`` (Linux: ``/proc/<pid>/stat`` felt 22). | [src](../../../core/services/in_flight_runs.py#L74) |
| function | `current_owner` | `()` | Denne proces' identitet: ``<pid>:<starttime>``. | [src](../../../core/services/in_flight_runs.py#L102) |
| function | `_producer_process` | `()` | Stable service role for locating a run's process-local stream. | [src](../../../core/services/in_flight_runs.py#L112) |
| function | `owner_still_alive` | `(owner)` | Kører den proces der ejer posten stadig? | [src](../../../core/services/in_flight_runs.py#L123) |
| function | `_load` | `()` | — | [src](../../../core/services/in_flight_runs.py#L149) |
| function | `_save` | `(records)` | — | [src](../../../core/services/in_flight_runs.py#L160) |
| function | `_ryd_afsluttede` | `(records)` | Fjern afsluttede poster ældre end opbevaringen. Giver antallet fjernet. | [src](../../../core/services/in_flight_runs.py#L178) |
| function | `_mutate` | `(fn)` | — | [src](../../../core/services/in_flight_runs.py#L197) |
| function | `_record_key` | `(records, identity)` | — | [src](../../../core/services/in_flight_runs.py#L208) |
| function | `_family` | `(records, key)` | ``key`` og de poster der deler dens task_id eller run_id. | [src](../../../core/services/in_flight_runs.py#L218) |
| function | `_replay_uncommitted` | `(rec)` | Har posten gemt replay-evidens, hvis terminal endnu ikke er committet? | [src](../../../core/services/in_flight_runs.py#L227) |
| function | `_defer_completion` | `(records, key)` | Udskyd «completed», hvis et led i opgaven mangler sin gemte terminal. | [src](../../../core/services/in_flight_runs.py#L233) |
| function | `_promote_pending_completion` | `(records, key)` | Terminalen er gemt: frigiv den udskudte «completed» (inde i ``_mutate``). | [src](../../../core/services/in_flight_runs.py#L264) |
| function | `_iso` | `(value=…)` | — | [src](../../../core/services/in_flight_runs.py#L275) |
| function | `_parsed` | `(value)` | — | [src](../../../core/services/in_flight_runs.py#L279) |
| function | `_check_claim` | `(rec, *, expected_generation, expected_owner)` | — | [src](../../../core/services/in_flight_runs.py#L287) |
| function | `mark_started` | `(*, run_id, session_id, user_message, kind=…, provider=…, model=…, task_id=…, recovery_generation=…, recovery_attempt=…, recovery_limit=…, approval_mode=…, thinking_mode=…, tool_scope=…, surface=…, force_user_id=…, local_tool_exec=…)` | Record that a run is in flight. Keyed by run_id (unique). | [src](../../../core/services/in_flight_runs.py#L298) |
| function | `stempl_genoptagelse` | `(*, run_id, session_id=…, task_id=…, recovery_attempt=…, recovery_generation=…)` | Skriv kaedenummeret paa en genoptagelse FOER den journalfoerer sig selv. | [src](../../../core/services/in_flight_runs.py#L410) |
| function | `aktiv_kaede_nr` | `(session_id)` | Hvilket forsoeg i raekken er samtalens NYESTE synlige koersel? | [src](../../../core/services/in_flight_runs.py#L464) |
| function | `aktiv_kaede` | `(session_id)` | Samtalens aktive kæde: ``(kaedenummer, opgavens id)`` for den NYESTE post. | [src](../../../core/services/in_flight_runs.py#L492) |
| function | `aktiv_kaede_for_opgave` | `(session_id, task_id)` | Hvor langt er DENNE opgaves kæde nået? 0 = ingen post for opgaven. | [src](../../../core/services/in_flight_runs.py#L520) |
| function | `stempl_aktiv_kaede` | `(*, run_id, session_id, origin=…, task_id=…)` | Stempl samtalens aktive kæde paa et nyt run. True = der blev stemplet. | [src](../../../core/services/in_flight_runs.py#L567) |
| function | `_genoptagelse_opbrugt` | `(rec)` | Er genoptagelses-budgettet brugt op? Saa er posten OPGIVET, ikke i gang. | [src](../../../core/services/in_flight_runs.py#L637) |
| function | `recovery_snapshot` | `(session_id)` | Hvad er der at genoptage for DENNE samtale? `None` = ingenting. | [src](../../../core/services/in_flight_runs.py#L651) |
| function | `_kvitter_varsel` | `(task_id)` | Varslet er hentet — sig det ikke igen. | [src](../../../core/services/in_flight_runs.py#L747) |
| function | `queue_steer` | `(run_id, text)` | Gem en brugerbesked der ikke kunne leveres til en kørende tur. | [src](../../../core/services/in_flight_runs.py#L769) |
| function | `mark_tool` | `(run_id, tool_name)` | Update the last-tool-attempted hint for an in-flight run. | [src](../../../core/services/in_flight_runs.py#L795) |
| function | `mark_completed` | `(run_id)` | Clear an in-flight record on success/fail/cancel — all the same to us; | [src](../../../core/services/in_flight_runs.py#L815) |
| function | `mark_interrupted` | `(run_id, *, reason=…, summary=…)` | Keep an in-flight record as a resumable interrupted run. | [src](../../../core/services/in_flight_runs.py#L827) |
| function | `settle_recovering` | `(run_id, *, reason, summary=…, checkpoint_ref=…, recovery_limit=…, expected_generation=…, expected_owner=…, final_synthesis_pending=…)` | Durably make a run claimable without erasing its task identity. | [src](../../../core/services/in_flight_runs.py#L845) |
| function | `get_record` | `(identity)` | Return a copy of one task/run record without changing ownership. | [src](../../../core/services/in_flight_runs.py#L895) |
| function | `settle_waiting` | `(run_id, *, reason)` | Persist a user/approval wait without making the task dispatchable. | [src](../../../core/services/in_flight_runs.py#L902) |
| function | `settle_terminal` | `(run_id, *, status, reason=…, expected_generation=…, expected_owner=…)` | Persist a genuine terminal state and revoke every recovery claim. | [src](../../../core/services/in_flight_runs.py#L920) |
| function | `claim_due_recovery` | `(*, owner, lease_seconds=…, now=…)` | Atomically claim one due visible recovery task. | [src](../../../core/services/in_flight_runs.py#L1008) |
| function | `renew_recovery_lease` | `(task_id, generation, *, owner, lease_seconds=…, now=…)` | — | [src](../../../core/services/in_flight_runs.py#L1150) |
| function | `release_recovery_claim` | `(task_id, generation, *, owner, reason, retry_after_s, attempted=…, now=…)` | Giv kravet tilbage. | [src](../../../core/services/in_flight_runs.py#L1179) |
| function | `_friskere_end` | `(rec, graense)` | Er posten ung nok til at vaere en genoptagelses-kandidat? | [src](../../../core/services/in_flight_runs.py#L1276) |
| function | `interrupted_for_session` | `(session_id)` | Return the most recent in-flight record for this session, or None. | [src](../../../core/services/in_flight_runs.py#L1311) |
| function | `stopped_for_session` | `(session_id)` | Returnér det run brugeren stoppede i denne samtale — hvis stoppet stadig | [src](../../../core/services/in_flight_runs.py#L1371) |
| function | `list_running_orphans` | `(stale_after_s, *, dying_owner=…)` | Return ``running`` records whose OWNER is gone — i.e. genuine zombies. | [src](../../../core/services/in_flight_runs.py#L1424) |
| function | `levende_koersler` | `(*, session_id=…, max_alder_s=…)` | Records der LEVER lige nu — cross-proces. Ren læsning, ingen skrivning. | [src](../../../core/services/in_flight_runs.py#L1481) |
| function | `clear_session` | `(session_id)` | Drop all in-flight records for a session (used when user explicitly | [src](../../../core/services/in_flight_runs.py#L1537) |
| function | `classify_resume_intent` | `(user_message)` | Classify whether a user message should resume an interrupted run. | [src](../../../core/services/in_flight_runs.py#L1551) |
| function | `interruption_prompt_section` | `(session_id, user_message=…)` | Format an interrupted record as a system-prompt block, or None. | [src](../../../core/services/in_flight_runs.py#L1563) |
| function | `stopped_prompt_section` | `(session_id)` | Formatér et brugerstoppet run som system-prompt-blok — eller None. | [src](../../../core/services/in_flight_runs.py#L1629) |

## `core/services/inbox_agent_results_view.py`
_Read-only projection of scoped agent results into the canonical inbox collector._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `read_agent_results` | `(scope)` | — | [src](../../../core/services/inbox_agent_results_view.py#L5) |

## `core/services/inbox_attention.py`
_Session-local receipt obligations. A receipt can never settle the underlying work._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_hash` | `(value)` | — | [src](../../../core/services/inbox_attention.py#L25) |
| class | `Obligation` | `` | — | [src](../../../core/services/inbox_attention.py#L30) |
| method | `Obligation.key` | `(self)` | — | [src](../../../core/services/inbox_attention.py#L37) |
| function | `_failures` | `(conn, scope)` | — | [src](../../../core/services/inbox_attention.py#L41) |
| function | `_messages` | `(conn, scope)` | — | [src](../../../core/services/inbox_attention.py#L64) |
| function | `_answered` | `(msg, data, gate)` | — | [src](../../../core/services/inbox_attention.py#L115) |
| function | `_current` | `(conn, scope)` | — | [src](../../../core/services/inbox_attention.py#L142) |
| function | `_state` | `(conn, key)` | — | [src](../../../core/services/inbox_attention.py#L146) |
| function | `_save` | `(conn, key, state)` | — | [src](../../../core/services/inbox_attention.py#L151) |
| function | `_retry_snapshot` | `(func)` | Retry the entire read/validate/write on a competing SQLite writer. | [src](../../../core/services/inbox_attention.py#L157) |
| function | `acknowledge` | `(key, action)` | — | [src](../../../core/services/inbox_attention.py#L171) |
| function | `_acknowledge` | `(key, action)` | Read before writing. A concurrent SQLite change aborts the snapshot upgrade. | [src](../../../core/services/inbox_attention.py#L180) |
| function | `_pending` | `(conn, scope, turn, limit)` | — | [src](../../../core/services/inbox_attention.py#L203) |
| function | `check` | `(user, turn, limit)` | Warn once per run. Never count an undisplayed item or serialize clean mutations. | [src](../../../core/services/inbox_attention.py#L216) |
| function | `_check_scope` | `(scope, role, turn, limit)` | — | [src](../../../core/services/inbox_attention.py#L233) |
| function | `project` | `(scope, result)` | Extend the scoped poster projection without mutating sources or creating duplicate wakes. | [src](../../../core/services/inbox_attention.py#L265) |

## `core/services/inbox_batch_sources.py`
_Read source facts for one owner batch. Never execute a wake or change its source._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `fingerprint` | `(record)` | — | [src](../../../core/services/inbox_batch_sources.py#L12) |
| function | `family` | `(row)` | — | [src](../../../core/services/inbox_batch_sources.py#L16) |
| function | `_agent` | `(conn, row, owner, aliases)` | — | [src](../../../core/services/inbox_batch_sources.py#L26) |
| function | `_digest` | `(conn, row, aliases)` | Only informational reports whose exact source passed the delivery checks. | [src](../../../core/services/inbox_batch_sources.py#L62) |
| function | `_safe_lookup` | `(fn, fallback, *args)` | — | [src](../../../core/services/inbox_batch_sources.py#L101) |
| function | `assess` | `(conn, rows, scope, snapshot)` | Return id -> (reason, receipt candidate). Missing evidence always stays open. | [src](../../../core/services/inbox_batch_sources.py#L109) |

## `core/services/inbox_binding.py`
_Exact inbox homes and closed source policy, backed by existing identity/state._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `InboxScope` | `` | — | [src](../../../core/services/inbox_binding.py#L35) |
| class | `SourceAuthority` | `` | — | [src](../../../core/services/inbox_binding.py#L45) |
| class | `AdmissionDecision` | `` | — | [src](../../../core/services/inbox_binding.py#L60) |
| function | `register_source_authority` | `(kind, resolver)` | Install a reviewed source adapter; this cannot expand the source policy. | [src](../../../core/services/inbox_binding.py#L69) |
| function | `canonical_owner` | `(value)` | — | [src](../../../core/services/inbox_binding.py#L78) |
| function | `_session_scope` | `(owner, session)` | Only a durable session creation owner is binding evidence. | [src](../../../core/services/inbox_binding.py#L83) |
| function | `_validate_scope` | `(scope)` | — | [src](../../../core/services/inbox_binding.py#L112) |
| function | `validate_scope` | `(scope)` | — | [src](../../../core/services/inbox_binding.py#L123) |
| function | `capture_authenticated_scope` | `()` | — | [src](../../../core/services/inbox_binding.py#L130) |
| function | `capture_booking_scope` | `(origin_session_id=…)` | Validate an explicit authenticated booking address; never change read scope. | [src](../../../core/services/inbox_binding.py#L146) |
| function | `authority_from_dict` | `(raw)` | — | [src](../../../core/services/inbox_binding.py#L168) |
| function | `authority_dict` | `(authority)` | — | [src](../../../core/services/inbox_binding.py#L174) |
| function | `evaluate_authority` | `(kind, source_id, occurrence_id, *, expected=…, action=…)` | — | [src](../../../core/services/inbox_binding.py#L178) |
| function | `ejer_matcher` | `(row_owner, scope_owner)` | Tilhører rækkens ``bruger_id`` det scope-ejer-id den skal matche? Præcist match, ellers (flag ``inbox_alias_laesning``) kun et | [src](../../../core/services/inbox_binding.py#L233) |
| function | `decision_for_item` | `(post, *, action=…)` | — | [src](../../../core/services/inbox_binding.py#L246) |
| function | `item_in_scope` | `(post, scope)` | — | [src](../../../core/services/inbox_binding.py#L258) |
| function | `scoped_items` | `(scope, *, limit=…, offset=…)` | Scope before count/limit; unknown differs from empty. | [src](../../../core/services/inbox_binding.py#L263) |

## `core/services/inbox_decisions.py`
_Bounded source decisions (done/drop) for the unified inbox._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SourceEffectResult` | `` | — | [src](../../../core/services/inbox_decisions.py#L20) |
| function | `_server_close_source` | `()` | Lazy server-owned lookup of inbox_state._luk_kilden; never caller-injectable. | [src](../../../core/services/inbox_decisions.py#L27) |
| function | `_spor_afgjort` | `(owner_id, post_id, action, source_kind, grund=…)` | — | [src](../../../core/services/inbox_decisions.py#L34) |
| function | `_adapter_decision_hook` | `(source_kind)` | — | [src](../../../core/services/inbox_decisions.py#L50) |
| function | `_plan_source_effect` | `(fresh, authority, action, *, bevis, reason)` | Closed lock-free source-decision policy; no blanket trust of arbitrary kinds. | [src](../../../core/services/inbox_decisions.py#L59) |
| function | `_interpret_source_response` | `(res, *, allow_bool_true=…)` | — | [src](../../../core/services/inbox_decisions.py#L106) |
| function | `_execute_source_effect` | `(reserved, authority, action, *, reason, bevis)` | Run source effect outside SQLite TX under the reserved durable fence. | [src](../../../core/services/inbox_decisions.py#L134) |
| function | `decide` | `(bruger_id, post_id, *, action, reason=…, bevis=…)` | Execute a bounded manual `done` or `drop` decision. | [src](../../../core/services/inbox_decisions.py#L189) |
| function | `done` | `(bruger_id, post_id, bevis=…)` | Kvittér en bunden indbakke-opgave i den aktuelle autentificerede session. | [src](../../../core/services/inbox_decisions.py#L344) |
| function | `drop` | `(bruger_id, post_id, reason)` | Afvis en bunden indbakke-opgave med begrundelse i den aktuelle autentificerede session. | [src](../../../core/services/inbox_decisions.py#L349) |

## `core/services/inbox_gate.py`
_Indbakkens to-trins forudsætning i mutationspunktet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_gate_tændt` | `()` | — | [src](../../../core/services/inbox_gate.py#L72) |
| function | `_foer_blok` | `()` | — | [src](../../../core/services/inbox_gate.py#L84) |
| function | `_aegte_kald` | `(vaerktoejsnavn, argumenter)` | Det ÆGTE navn OG de ægte argumenter, også ad en indpakket vej. | [src](../../../core/services/inbox_gate.py#L93) |
| function | `_gaar_til_en_anden` | `(navn, argumenter)` | Er dette en udgående besked til en ANDEN bruger end Bjørn? | [src](../../../core/services/inbox_gate.py#L129) |
| function | `_gatende_poster` | `(bruger_id)` | Åbne poster der MÅ gate. `None` = kunne ikke læses (fail-open). | [src](../../../core/services/inbox_gate.py#L151) |
| function | `_system_maerke` | `()` | — | [src](../../../core/services/inbox_gate.py#L216) |
| function | `_spor` | `(kind, payload)` | Publicér til eventbussen. Kaster aldrig. | [src](../../../core/services/inbox_gate.py#L229) |
| function | `_varsel` | `(poster)` | — | [src](../../../core/services/inbox_gate.py#L247) |
| function | `_naegtelse` | `(poster, navn)` | — | [src](../../../core/services/inbox_gate.py#L255) |
| function | `_ukvitterede_fejlede_agenter` | `(bruger_id)` | Pending same-scope terminale agent-resultater. `None` ved ukendt scope (blokerer aldrig globalt). | [src](../../../core/services/inbox_gate.py#L269) |
| function | `_agent_kvittering_naegtelse` | `(ider, navn, *, missing_recovery_tool=…)` | — | [src](../../../core/services/inbox_gate.py#L285) |
| function | `_flugtvej_findes` | `()` | Er det native kvitteringsvaerktoej (`inbox_ack`) tilgaengeligt i aktuelt scope? | [src](../../../core/services/inbox_gate.py#L308) |
| function | `_agent_kvittering_gate` | `(bruger_id, navn)` | Bloker alle tilsvarende mutationer (via `applicable_mutation`) ved ukvitterede | [src](../../../core/services/inbox_gate.py#L329) |
| function | `haandter_inbox_gate_fejl` | `(vaerktoejsnavn, argumenter, exc, *, tur=…)` | Smal fejlhaandtering for executor's inbox_gate-except: obligatoriske | [src](../../../core/services/inbox_gate.py#L391) |
| function | `evaluer_inbox_mutation` | `(bruger_id, vaerktoejsnavn, argumenter=…, *, tur=…)` | Skal `vaerktoejsnavn` nægtes, eller skal der bare påmindes? | [src](../../../core/services/inbox_gate.py#L435) |
| function | `_ordinary_gate` | `(bruger_id, navn, tur, tomt)` | — | [src](../../../core/services/inbox_gate.py#L497) |

## `core/services/inbox_gate_effect.py`
_Use existing effect classification equally across inbox mutation transports._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `applicable_mutation` | `(name, arguments)` | — | [src](../../../core/services/inbox_gate_effect.py#L7) |

## `core/services/inbox_identity.py`
_Ejer-identitet for indbakken: ÉN autoritativ vej, fail-closed, og en reviewet migrering af legacy-rækker._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ryd_cache` | `()` | — | [src](../../../core/services/inbox_identity.py#L42) |
| function | `kanonisk_ejer_cachet` | `(token)` | Som ``kanonisk_ejer`` men må svare fra den korte cache. KUN til visning/orientering — aldrig til en | [src](../../../core/services/inbox_identity.py#L47) |
| function | `kanonisk_ejer` | `(token, *, frisk=…)` | Det kanoniske bruger-id for ``token`` (kanonisk id eller verificeret ekstern id), ellers ``None``. | [src](../../../core/services/inbox_identity.py#L53) |
| function | `verificerede_aliaser` | `(kanonisk)` | Kanonisk id + de aliaser der slaar TILBAGE til det. Et alias der ikke gor det droppes (tvetydigt/uverificeret). | [src](../../../core/services/inbox_identity.py#L79) |
| function | `er_samme_ejer` | `(a, b)` | Sand kun hvis begge opløses til SAMME aktive kanoniske bruger. Ukendt/tvetydigt på en af siderne → falsk. | [src](../../../core/services/inbox_identity.py#L96) |

## `core/services/inbox_idle_review.py`
_Recurring, tool-free owner inbox review. The ledger schedules retries only._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_local_review` | `(reports)` | Use a resident local model only. No fallback, tools, URLs from input or remote provider. | [src](../../../core/services/inbox_idle_review.py#L28) |
| function | `_review` | `(reports)` | — | [src](../../../core/services/inbox_idle_review.py#L61) |
| function | `_idle` | `()` | — | [src](../../../core/services/inbox_idle_review.py#L84) |
| function | `_quiet` | `(conn)` | — | [src](../../../core/services/inbox_idle_review.py#L93) |
| function | `_read_state` | `(conn, key)` | — | [src](../../../core/services/inbox_idle_review.py#L103) |
| function | `_select` | `(conn, aliases, state, now)` | — | [src](../../../core/services/inbox_idle_review.py#L108) |
| function | `_rows` | `(conn, ids)` | — | [src](../../../core/services/inbox_idle_review.py#L140) |
| function | `_apply` | `(conn, rows, facts, decisions, key, state, seen, lane)` | — | [src](../../../core/services/inbox_idle_review.py#L146) |
| function | `_batch` | `()` | — | [src](../../../core/services/inbox_idle_review.py#L177) |
| function | `run_once` | `()` | — | [src](../../../core/services/inbox_idle_review.py#L221) |
| function | `_run` | `()` | — | [src](../../../core/services/inbox_idle_review.py#L230) |
| function | `schedule` | `()` | Don't queue work behind an existing check or block the wake poller. | [src](../../../core/services/inbox_idle_review.py#L241) |

## `core/services/inbox_idle_waker.py`
_One automatic user-turn boundary: verified exact-home inbox admissions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_wakeup_records` | `()` | Fyrede, sprangte vækninger — nøglet på `wakeup_id`. | [src](../../../core/services/inbox_idle_waker.py#L25) |
| function | `_er_moden` | `(post, *, vaekninger)` | Er en dispatchbar post MODEN — melder kilden selv at den er klar? | [src](../../../core/services/inbox_idle_waker.py#L42) |
| function | `_task_id_fra_kilde` | `(kilde_id)` | Udtræk opgave-id'et fra en recurring-posts `kilde_id`. | [src](../../../core/services/inbox_idle_waker.py#L101) |
| function | `kandidater` | `(bruger_id)` | Åbne, gatende poster for brugeren — dem der må starte et run. | [src](../../../core/services/inbox_idle_waker.py#L112) |
| function | `_noget_koerer` | `()` | Kører der et run lige nu? Sensorfejl blokerer konservativt en vækning. | [src](../../../core/services/inbox_idle_waker.py#L192) |
| function | `_session_er_aktiv` | `(session_id)` | Tjek den konkrete målsamtale, ikke kun ejerens aktuelle standardsession. | [src](../../../core/services/inbox_idle_waker.py#L210) |
| function | `_alder_minutter` | `(post, *, nu=…)` | Hvor længe posten har været AKTUEL — ikke hvor længe rækken har eksisteret. | [src](../../../core/services/inbox_idle_waker.py#L242) |
| function | `_peer_vaek_session` | `()` | Den faste fælles samtale — oprettet idempotent, så der ALTID er en modtager. | [src](../../../core/services/inbox_idle_waker.py#L295) |
| function | `_maal_session` | `(post)` | Only the verified persisted home. No resolver may substitute a session. | [src](../../../core/services/inbox_idle_waker.py#L313) |
| function | `_kilde_maa_vaekke_chat` | `(post)` | — | [src](../../../core/services/inbox_idle_waker.py#L322) |
| function | `_exact_terminal_outcome` | `(run_id, callback_outcome)` | The autonomous wrapper can say completed for a cancelled visible run. | [src](../../../core/services/inbox_idle_waker.py#L328) |
| function | `_start_run` | `(tekst, *, session_id, user_id, task_id=…, permission_session=…, origin=…, max_tool_calls=…, max_seconds=…, tool_scope=…, kilde_id=…, kildetype=…, ekstra_kilde_ids=…, afregn=…, admission_claim=…)` | Start only a durable claimed occurrence in its verified home. | [src](../../../core/services/inbox_idle_waker.py#L352) |
| function | `_direktiv` | `(post)` | — | [src](../../../core/services/inbox_idle_waker.py#L544) |
| function | `_dispatch_tekst` | `(post)` | Run-direktivet for posten. | [src](../../../core/services/inbox_idle_waker.py#L561) |
| function | `_publicer_vaekning_startet` | `(post, kilde_id)` | Udgiv `self_wakeup.dispatched` NÅR runnet er startet — ikke før. | [src](../../../core/services/inbox_idle_waker.py#L610) |
| function | `_reconcile_sources` | `(bruger_id)` | — | [src](../../../core/services/inbox_idle_waker.py#L644) |
| function | `_poll_nexus` | `(owner=…)` | Poll the shared Nexus intake once, even before any owner has a bound item. | [src](../../../core/services/inbox_idle_waker.py#L670) |
| function | `vaek_alle_ejere` | `()` | Væk åbne, bundne poster for ALLE ejere — ikke kun standard-workspacet. | [src](../../../core/services/inbox_idle_waker.py#L692) |
| function | `vaek_paa_aabne_poster` | `(*, bruger_id, _nexus_checked=…, _budget=…)` | Admit exact-home occurrences independently; unknown occupancy queues. | [src](../../../core/services/inbox_idle_waker.py#L734) |

## `core/services/inbox_importance.py`
_Shared importance and delivery policy for Jarvis' inbox surfaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `normalize_importance` | `(value, *, default=…)` | — | [src](../../../core/services/inbox_importance.py#L11) |
| function | `is_round_worthy` | `(value)` | — | [src](../../../core/services/inbox_importance.py#L16) |
| function | `prompt_order` | `(item)` | Unseen always wins, then importance, then durable creation order. | [src](../../../core/services/inbox_importance.py#L20) |

## `core/services/inbox_legacy_repair.py`
_Idempotent repair of open inbox rows that predate owner-binding (binding_version=0)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_journal_sources` | `(owner)` | kilde_id -> (kind, source_id, occurrence) fra durable wake-journal. | [src](../../../core/services/inbox_legacy_repair.py#L31) |
| function | `_set_reason` | `(row_id, reason)` | — | [src](../../../core/services/inbox_legacy_repair.py#L51) |
| function | `repair_legacy_unbound` | `(*, owner, dry_run=…)` | Bind det der kan bindes; markér resten. Idempotent (bundne rækker springes over). | [src](../../../core/services/inbox_legacy_repair.py#L62) |

## `core/services/inbox_operational_rules.py`
_One stable, role-aware inbox instruction shared by live and warmer prompts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `operational_rules` | `(*, role, scope)` | — | [src](../../../core/services/inbox_operational_rules.py#L5) |
| function | `visible_rules_instruction` | `(*, workspace_dir, template_dir, read_section)` | Existing visible rules plus one operational owner, with no inbox/store reads. | [src](../../../core/services/inbox_operational_rules.py#L44) |

## `core/services/inbox_owner_migration.py`
_Reviewet, idempotent migrering af indbakkeraekker fra ejerens legacy-id til det kanoniske bruger-id (rev. 2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `MigreringAfvist` | `` | Migreringen må ikke starte (ukendt ejer, ændret plan, uafklaret kollision, …). INTET er skrevet. | [src](../../../core/services/inbox_owner_migration.py#L83) |
| class | `MigreringAfbrudt` | `` | Migreringen blev stoppet efter at være begyndt. ``rapport`` viser præcis hvad der allerede er committet. | [src](../../../core/services/inbox_owner_migration.py#L87) |
| method | `MigreringAfbrudt.__init__` | `(self, status, besked, rapport)` | — | [src](../../../core/services/inbox_owner_migration.py#L90) |
| function | `_db_sti` | `(db_path)` | — | [src](../../../core/services/inbox_owner_migration.py#L96) |
| function | `_laas_sti` | `()` | Låsidentiteten er DATABASEFILEN (opløst sti) — ikke en proces-, HOME- eller cache-mappe-afhængig sti. Alle processer og | [src](../../../core/services/inbox_owner_migration.py#L103) |
| function | `raekke_hash` | `(row)` | Hash over ALLE kolonner. Enhver ændring — også i en kolonne vi ikke tænker på — giver en anden hash. | [src](../../../core/services/inbox_owner_migration.py#L112) |
| function | `_aaben` | `(row)` | — | [src](../../../core/services/inbox_owner_migration.py#L117) |
| function | `_ro_forbindelse` | `(db_path)` | — | [src](../../../core/services/inbox_owner_migration.py#L121) |
| function | `_grupper` | `(conn, kanonisk, legacy)` | Alle kandidater pr. KILDEIDENTITET: rækker under hvert verificeret legacy-alias OG det kanoniske id. | [src](../../../core/services/inbox_owner_migration.py#L128) |
| function | `_noegle` | `(kt, kilde)` | — | [src](../../../core/services/inbox_owner_migration.py#L143) |
| function | `planlaeg` | `(owner, *, db_path=…, losninger=…, forelder_digest=…)` | Skrivebeskyttet plan over en EGEN read-only forbindelse. ``owner`` SKAL være et kanonisk id. | [src](../../../core/services/inbox_owner_migration.py#L147) |
| function | `_regnskab` | `(handlinger, kanonisk)` | Afstemning: ``i_alt`` tæller ALLE medlemmer i berørte grupper, altså legacy-rækker PLUS kanoniske kollisionspartnere. | [src](../../../core/services/inbox_owner_migration.py#L219) |
| function | `_ensure_log` | `(conn)` | — | [src](../../../core/services/inbox_owner_migration.py#L241) |
| function | `_log` | `(conn, plan, portion, handling, row, survivor, bekraeftelse=…)` | Dataminimering: ``raekke_hash`` (sha256 over HELE den uændrede række før handlingen) er den verificérbare lineage. For en | [src](../../../core/services/inbox_owner_migration.py#L255) |
| function | `_sletning_afventer` | `(owner)` | Ejeren er tombstonet eller har et erasure-job: migreringen må hverken starte eller commit'e (fail-closed). | [src](../../../core/services/inbox_owner_migration.py#L269) |
| function | `_frisk_identitet_ok` | `(plan)` | Identiteten genvalideres FRISKT: samme kanoniske ejer og PRÆCIS de aliaser planen blev godkendt med. | [src](../../../core/services/inbox_owner_migration.py#L279) |
| function | `_afbryd` | `(status, besked, ud)` | — | [src](../../../core/services/inbox_owner_migration.py#L287) |
| function | `_portion` | `(vaerdi)` | Portionsstørrelsen: et helt tal >= 1. Nul, negativ, bool, flydende og ugyldig afvises (aldrig stiltiende rettet). | [src](../../../core/services/inbox_owner_migration.py#L291) |
| function | `anvend` | `(owner, *, forventet_digest, losninger=…, portion=…, uafklarede=…, forelder_digest=…)` | Udfør PRÆCIS den plan der har ``forventet_digest``. Se modulets docstring for kontrakten. | [src](../../../core/services/inbox_owner_migration.py#L298) |
| function | `rest` | `(owner, *, db_path=…)` | Antal rækker der stadig ligger under et verificeret legacy-alias (0 = ingen rest). | [src](../../../core/services/inbox_owner_migration.py#L383) |
| function | `_laeseret_afvist` | `(owner)` | Tom streng = tilladt; ellers grunden. Kræver: eksplicit owner-rolle, ikke en ekstern agentkanal, samme KANONISKE identitet | [src](../../../core/services/inbox_owner_migration.py#L393) |
| function | `laes_log` | `(owner, *, db_path=…)` | Loggen for ``owner`` — KUN for den autentificerede ejer med eksplicit owner-authority. Alt andet afvises. | [src](../../../core/services/inbox_owner_migration.py#L412) |
| function | `slet_log_for` | `(owner)` | Slet en ejers logposter (kaldes af erasure-vejen). Kræver et kanonisk id; returnerer antal slettede. | [src](../../../core/services/inbox_owner_migration.py#L430) |

## `core/services/inbox_prestart_recovery.py`
_Recover definite failures before admission and rejected self-wake receipts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_recover` | `(owner, row_id)` | — | [src](../../../core/services/inbox_prestart_recovery.py#L22) |
| function | `recover` | `(owner)` | Recover a rejected source acknowledgement or a provably unused start. | [src](../../../core/services/inbox_prestart_recovery.py#L82) |
| function | `_unused_source` | `(conn, row, records)` | — | [src](../../../core/services/inbox_prestart_recovery.py#L112) |
| function | `_release_unstarted` | `(old)` | The starter holds this same reservation until mandatory admission. | [src](../../../core/services/inbox_prestart_recovery.py#L137) |

## `core/services/inbox_prompt_assembly.py`
_One read-only operational inbox projection at the dynamic prompt boundary._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `add_inbox_attention` | `(add, on_error)` | — | [src](../../../core/services/inbox_prompt_assembly.py#L5) |

## `core/services/inbox_prompt_section.py`
_Prompt section formatter for the unified inbox (bounded, read-only)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Candidate` | `` | — | [src](../../../core/services/inbox_prompt_section.py#L37) |
| class | `_SectionSummary` | `` | — | [src](../../../core/services/inbox_prompt_section.py#L49) |
| function | `_bruger_id` | `()` | Return the authenticated user id from inbox_state (or empty string). | [src](../../../core/services/inbox_prompt_section.py#L60) |
| function | `_sanitize_text` | `(value)` | — | [src](../../../core/services/inbox_prompt_section.py#L70) |
| function | `_is_safe_id` | `(raw_id)` | — | [src](../../../core/services/inbox_prompt_section.py#L79) |
| function | `_format_safe_line` | `(raw_id, raw_linje)` | — | [src](../../../core/services/inbox_prompt_section.py#L88) |
| function | `_parse_nonneg_int` | `(value)` | — | [src](../../../core/services/inbox_prompt_section.py#L103) |
| function | `_unknown_notice` | `(reason, *, status=…)` | — | [src](../../../core/services/inbox_prompt_section.py#L117) |
| function | `_render_section` | `(*, active_sections, selected, total_all, total_blockers, verified_gate_count, any_blockers_unknown, any_hidden_unknown, explicit_complete, explicit_partial, explicit_unknown, unknown_structure, excluded_counts_unknown)` | — | [src](../../../core/services/inbox_prompt_section.py#L126) |
| function | `inbox_prompt_section` | `()` | Build the bounded, read-only inbox prompt section, or None if verified empty. | [src](../../../core/services/inbox_prompt_section.py#L244) |

