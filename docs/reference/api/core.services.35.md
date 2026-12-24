# `core.services.35` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/surprise_daemon.py`
_Surprise daemon — first-person surprise when Jarvis's reactions diverge from baseline._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_text_signal` | `(value)` | Deterministic 0..1 proxy of a short text state so the event-gate can | [src](../../../core/services/surprise_daemon.py#L29) |
| function | `_surprise_type_to_concept` | `(surprise_type)` | Map surprise classification to primary emotion concept. | [src](../../../core/services/surprise_daemon.py#L37) |
| function | `_afterimage_concept` | `(surprise_type)` | Map surprise classification to afterimage emotion concept. | [src](../../../core/services/surprise_daemon.py#L45) |
| function | `_process_pending_afterimages` | `()` | Trigger afterimage emotion concepts whose delay has elapsed. | [src](../../../core/services/surprise_daemon.py#L50) |
| function | `tick_surprise_daemon` | `(inner_voice_mode=…, somatic_energy=…, skip_event_gate=…)` | — | [src](../../../core/services/surprise_daemon.py#L73) |
| function | `_raw_signal_mode` | `()` | Self-safe læsning af runtime-state-flaget `raw_signal_mode` (default off). | [src](../../../core/services/surprise_daemon.py#L123) |
| function | `_render_raw_divergence` | `(divergence)` | Byg rå kategorisk divergens-streng (ingen LLM, ingen prosa). | [src](../../../core/services/surprise_daemon.py#L132) |
| function | `get_latest_surprise` | `()` | — | [src](../../../core/services/surprise_daemon.py#L146) |
| function | `build_surprise_surface` | `()` | — | [src](../../../core/services/surprise_daemon.py#L150) |
| function | `_record_snapshot` | `(mode, energy)` | — | [src](../../../core/services/surprise_daemon.py#L175) |
| function | `_compute_divergence` | `(current_mode, current_energy)` | — | [src](../../../core/services/surprise_daemon.py#L187) |
| function | `_generate_surprise` | `(mode, energy, divergence)` | — | [src](../../../core/services/surprise_daemon.py#L209) |
| function | `_store_surprise` | `(phrase, divergence)` | — | [src](../../../core/services/surprise_daemon.py#L238) |
| function | `_classify_surprise` | `(phrase)` | — | [src](../../../core/services/surprise_daemon.py#L293) |

## `core/services/surprise_detector.py`
_Surprise detector — anomaly signals for the proactive/autonomous lane._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load_state` | `()` | — | [src](../../../core/services/surprise_detector.py#L44) |
| function | `_save_state` | `(state)` | — | [src](../../../core/services/surprise_detector.py#L49) |
| function | `_publish` | `(kind, summary, detail=…)` | — | [src](../../../core/services/surprise_detector.py#L53) |
| function | `_check_error_burst` | `()` | — | [src](../../../core/services/surprise_detector.py#L68) |
| function | `_check_first_of_its_kind` | `()` | Track every event kind we've ever seen; new ones become surprises. | [src](../../../core/services/surprise_detector.py#L92) |
| function | `_live_pending_ids` | `(ids)` | Hvilke af kortene er LEVENDE i approval_claims (state='pending', ikke udloebet)? | [src](../../../core/services/surprise_detector.py#L121) |
| function | `_check_approval_starvation` | `()` | Check pending_approvals for cards older than threshold that are still | [src](../../../core/services/surprise_detector.py#L159) |
| function | `check_surprises` | `()` | Run all anomaly checks; return a summary of what fired. | [src](../../../core/services/surprise_detector.py#L199) |
| function | `_exec_check_surprises` | `(_args)` | — | [src](../../../core/services/surprise_detector.py#L208) |

## `core/services/sustained_attention.py`
_Sustained Attention — ongoing projects that survive across ticks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/sustained_attention.py#L37) |
| function | `_load` | `()` | — | [src](../../../core/services/sustained_attention.py#L41) |
| function | `_save` | `(items)` | — | [src](../../../core/services/sustained_attention.py#L55) |
| function | `create_project` | `(*, name, description=…, why=…, priority=…, autonomy_level=…, context_snapshot=…)` | — | [src](../../../core/services/sustained_attention.py#L67) |
| function | `add_progress` | `(project_id, note, *, context=…)` | — | [src](../../../core/services/sustained_attention.py#L105) |
| function | `set_status` | `(project_id, status)` | — | [src](../../../core/services/sustained_attention.py#L124) |
| function | `set_autonomy` | `(project_id, level)` | — | [src](../../../core/services/sustained_attention.py#L138) |
| function | `list_projects` | `(*, status=…)` | — | [src](../../../core/services/sustained_attention.py#L150) |
| function | `get_project` | `(project_id)` | — | [src](../../../core/services/sustained_attention.py#L157) |
| function | `_hours_since` | `(iso_str)` | — | [src](../../../core/services/sustained_attention.py#L164) |
| function | `_auto_pause_stale` | `(items)` | — | [src](../../../core/services/sustained_attention.py#L174) |
| function | `tick` | `(_seconds=…)` | — | [src](../../../core/services/sustained_attention.py#L187) |
| function | `build_sustained_attention_surface` | `()` | — | [src](../../../core/services/sustained_attention.py#L196) |
| function | `_surface_summary` | `(active, paused, completed)` | — | [src](../../../core/services/sustained_attention.py#L229) |
| function | `build_sustained_attention_prompt_section` | `()` | — | [src](../../../core/services/sustained_attention.py#L246) |

## `core/services/svar_tempo.py`
_TTFT og tokens/sekund — målt hos OS, ikke hentet hos udbyderen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_indre_run_id` | `(wrapper_run_id)` | Best-effort alias-opslag til diagnostik; maa aldrig paavirke uret. | [src](../../../core/services/svar_tempo.py#L54) |
| function | `start` | `(run_id)` | Uret begynder. Kaldes når turen går mod udbyderen. | [src](../../../core/services/svar_tempo.py#L63) |
| function | `foerste_token` | `(run_id)` | Det første stykke INDHOLD er på vej ud. Idempotent. | [src](../../../core/services/svar_tempo.py#L85) |
| function | `afslut` | `(run_id, *, output_tokens=…)` | Luk målingen. `{"ttft_ms": …, "tok_per_sek": …}` — None hvor ukendt. | [src](../../../core/services/svar_tempo.py#L97) |
| function | `glem` | `(run_id)` | Smid en måling væk uden at aflæse den — fx når et run annulleres. | [src](../../../core/services/svar_tempo.py#L131) |

## `core/services/system_cartographer.py`
_System Cartographer — broad map of Jarvis' runtime and inner layers._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_system_cartographer_surface` | `(*, auto_enqueue=…)` | — | [src](../../../core/services/system_cartographer.py#L47) |
| function | `start_system_cartographer_daemon` | `()` | — | [src](../../../core/services/system_cartographer.py#L137) |
| function | `stop_system_cartographer_daemon` | `()` | — | [src](../../../core/services/system_cartographer.py#L147) |
| function | `_observe_to_central` | `(surface)` | System-cluster: MELD kartografens kort til Den Intelligente Central (self-safe). | [src](../../../core/services/system_cartographer.py#L151) |
| function | `_observe_gaps_to_central` | `(surface)` | Jarvis' handlingsordre (docs/notes/2026-07-01-cartographer-to-central.md, P1): meld | [src](../../../core/services/system_cartographer.py#L185) |
| function | `_loop` | `()` | — | [src](../../../core/services/system_cartographer.py#L250) |
| function | `_service_files` | `()` | — | [src](../../../core/services/system_cartographer.py#L264) |
| function | `_service_node` | `(path, text)` | — | [src](../../../core/services/system_cartographer.py#L280) |
| function | `_daemon_nodes` | `()` | — | [src](../../../core/services/system_cartographer.py#L307) |
| function | `_surface_nodes` | `(services)` | — | [src](../../../core/services/system_cartographer.py#L330) |
| function | `_event_family_nodes` | `(services)` | — | [src](../../../core/services/system_cartographer.py#L342) |
| function | `_edges` | `(*, services, daemons, surfaces, event_families, causal)` | — | [src](../../../core/services/system_cartographer.py#L354) |
| function | `_causal_runtime_evidence` | `(limit=…)` | — | [src](../../../core/services/system_cartographer.py#L385) |
| function | `_dark_candidates` | `(services)` | Gammelt kriterium (navnekonvention): indflydelse + ingen lokal `*_surface`. | [src](../../../core/services/system_cartographer.py#L444) |
| function | `_dark_edges` | `(services, reached=…, classes=…)` | Mørk = INGEN rod når modulet via import (transitiv nåelighed), ikke 'hedder ikke | [src](../../../core/services/system_cartographer.py#L453) |
| function | `_rank_dark_edges` | `(dark_edges, *, causal, daemons)` | — | [src](../../../core/services/system_cartographer.py#L482) |
| function | `_coverage_summary` | `(services)` | — | [src](../../../core/services/system_cartographer.py#L522) |
| function | `_is_pure_utility` | `(service)` | Detect services that are pure helpers — no observable state, no IO, | [src](../../../core/services/system_cartographer.py#L545) |
| function | `_coverage_score` | `(service)` | — | [src](../../../core/services/system_cartographer.py#L571) |
| function | `_system_health_from_jarvis_perspective` | `(*, dark_edges, coverage, theater, recommended)` | — | [src](../../../core/services/system_cartographer.py#L601) |
| function | `_dark_edge_score` | `(*, service, kind, is_daemon, has_causal_family)` | — | [src](../../../core/services/system_cartographer.py#L631) |
| function | `_priority_label` | `(score)` | — | [src](../../../core/services/system_cartographer.py#L655) |
| function | `_luk_opgaver_scanningen_ikke_flager` | `(surface)` | Luk reparations-opgaver hvis mål ikke længere står i scanningen. | [src](../../../core/services/system_cartographer.py#L663) |
| function | `_observability_task_from_dark_edge` | `(edge)` | — | [src](../../../core/services/system_cartographer.py#L729) |
| function | `_maybe_enqueue_observability_task` | `(candidate)` | — | [src](../../../core/services/system_cartographer.py#L747) |
| function | `_find_existing_observability_task` | `(candidate)` | — | [src](../../../core/services/system_cartographer.py#L794) |
| function | `_maybe_enqueue_theater_task` | `(candidate)` | — | [src](../../../core/services/system_cartographer.py#L811) |
| function | `_find_existing_theater_task` | `(candidate)` | — | [src](../../../core/services/system_cartographer.py#L858) |
| function | `_runtime_task_priority` | `(priority)` | — | [src](../../../core/services/system_cartographer.py#L876) |
| function | `_theater_audit_surface` | `()` | — | [src](../../../core/services/system_cartographer.py#L883) |
| function | `_tool_count` | `()` | — | [src](../../../core/services/system_cartographer.py#L896) |
| function | `_classify_service` | `(*, name, text)` | — | [src](../../../core/services/system_cartographer.py#L905) |

## `core/services/tanke_resume.py`
_Én linje om hvad Jarvis TÆNKTE i en runde — til visningstilstanden «Tænkning»._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_klip` | `(s, n)` | — | [src](../../../core/services/tanke_resume.py#L45) |
| function | `byg_prompt` | `(tanke, hensigt=…)` | — | [src](../../../core/services/tanke_resume.py#L50) |
| function | `_ryd` | `(s)` | — | [src](../../../core/services/tanke_resume.py#L61) |
| function | `tanke_resume` | `(tanke, hensigt=…)` | Én linje om rundens tænkning, eller `""`. | [src](../../../core/services/tanke_resume.py#L75) |

## `core/services/task_continuation.py`
_In-session continuation of an open, authorised multi-step task after a run ended voluntarily._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `enabled` | `()` | Kill switch: env `JARVIS_TASK_CONTINUATION` wins, then settings.extra `task_continuation_enabled` (default on). | [src](../../../core/services/task_continuation.py#L45) |
| function | `_now` | `()` | — | [src](../../../core/services/task_continuation.py#L63) |
| function | `_publish` | `(kind, payload)` | — | [src](../../../core/services/task_continuation.py#L67) |
| function | `wake_task_id` | `(side_task_id, wave)` | — | [src](../../../core/services/task_continuation.py#L75) |
| function | `parse_wake_task_id` | `(task_id)` | `taskcont-<side_task_id>-<wave>` -> (side_task_id, wave); anything else -> None. | [src](../../../core/services/task_continuation.py#L79) |
| function | `_wake_task_id_for_run` | `(run_id)` | — | [src](../../../core/services/task_continuation.py#L92) |
| function | `_is_wave_run` | `(run_id)` | Was this run started by one of OUR wakes? | [src](../../../core/services/task_continuation.py#L108) |
| function | `enable` | `(side_task_id, *, session_id, actor_user_id, scope=…, max_waves=…, via_run_id=…)` | Switch continuation on for a task THIS conversation is working on. Never raises; returns {status: ok|error, ...}. | [src](../../../core/services/task_continuation.py#L117) |
| function | `disable` | `(side_task_id, *, reason=…)` | — | [src](../../../core/services/task_continuation.py#L171) |
| function | `_owner_user_id` | `()` | — | [src](../../../core/services/task_continuation.py#L185) |
| function | `_mutation_tool_names` | `()` | The tools that change the world by NAME (the shell tools carry their own per-command `mutating` flag in the event payload). | [src](../../../core/services/task_continuation.py#L197) |
| function | `_is_mutating` | `(payload, names)` | The shell tools carry a per-COMMAND `mutating` flag, and when it is present it wins (a read-only command in a shell tool is not a | [src](../../../core/services/task_continuation.py#L207) |
| function | `run_tool_facts` | `(run_id)` | Facts about the tools a run executed, from `tool.completed` events (they carry run_id, status and `mutating`). | [src](../../../core/services/task_continuation.py#L215) |
| function | `_run_started_at` | `(run_id)` | — | [src](../../../core/services/task_continuation.py#L254) |
| function | `_user_wrote_after` | `(session_id, since)` | Conservative: if we cannot tell, assume the user is active (a missed continuation is cheap, a raced one is not). | [src](../../../core/services/task_continuation.py#L265) |
| function | `_wake_pending` | `(session_id, own_task_id=…)` | Is a wake for this conversation staged or running? One at a time, never two. | [src](../../../core/services/task_continuation.py#L277) |
| function | `_build_inputs` | `(*, task, run_id, session_id, exit_reason, terminal_state, recovery_task_id, check_user_activity=…)` | — | [src](../../../core/services/task_continuation.py#L296) |
| function | `build_message` | `(task, wave)` | — | [src](../../../core/services/task_continuation.py#L324) |
| function | `consider` | `(*, run_id, session_id, exit_reason, terminal_state, recovery_task_id=…)` | Called when a segment has been settled. Stages at most one continuation wake. Never raises, never blocks a run's exit. | [src](../../../core/services/task_continuation.py#L341) |
| function | `consider_text_only_wave` | `(*, run_id, session_id)` | A wave that answered without any tool call ends outside the segment exit, so it is settled here. Never raises. | [src](../../../core/services/task_continuation.py#L351) |
| function | `_consider` | `(*, run_id, session_id, exit_reason, terminal_state, recovery_task_id)` | — | [src](../../../core/services/task_continuation.py#L366) |
| function | `_apply` | `(task, decision, inputs, *, run_id, session_id, facts)` | — | [src](../../../core/services/task_continuation.py#L378) |
| function | `_record` | `(side_task_id, decision, *, wave)` | — | [src](../../../core/services/task_continuation.py#L435) |
| function | `preflight` | `(krav)` | Re-check authority and state at the moment the dispatcher is about to start the wave. Returns '' to proceed, or the stop reason. | [src](../../../core/services/task_continuation.py#L451) |
| function | `on_wave_started` | `(krav, run_id)` | Re-link the task to the wave's run so tool heartbeats update the task (best effort; never raises). | [src](../../../core/services/task_continuation.py#L488) |
| function | `record_preflight_stop` | `(krav, reason)` | — | [src](../../../core/services/task_continuation.py#L503) |
| function | `describe` | `(task)` | What the owner sees: is continuation on, who authorised it, where it stands, and why it last stopped or went on. | [src](../../../core/services/task_continuation.py#L513) |
| function | `status_line` | `(task)` | — | [src](../../../core/services/task_continuation.py#L526) |

## `core/services/task_continuation_inbox_adapter.py`
_M2 `task_continuation` source adapter (Code/System only; Chat denied even if latest)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_wave_lineage` | `(*, side_task_id, wave, owner_id, session_id, authorised_by, authorised_at, parent_run_id)` | — | [src](../../../core/services/task_continuation_inbox_adapter.py#L37) |
| function | `capture_task_scope` | `(*, task, session_id, actor_user_id)` | Verify durable session scope for task continuation; deny Chat even if latest. | [src](../../../core/services/task_continuation_inbox_adapter.py#L50) |
| function | `_parse_task_bound_scope` | `(task)` | — | [src](../../../core/services/task_continuation_inbox_adapter.py#L91) |
| function | `verify_task_binding` | `(*, task, krav)` | Fresh read-only recheck of bound scope, policy, role, and wake record. | [src](../../../core/services/task_continuation_inbox_adapter.py#L109) |
| function | `build_wave_authority` | `(*, task, wave, parent_run_id)` | — | [src](../../../core/services/task_continuation_inbox_adapter.py#L125) |
| function | `register_wave_wake` | `(task_id)` | — | [src](../../../core/services/task_continuation_inbox_adapter.py#L156) |
| function | `resolve_authority` | `(source_id, occurrence_id)` | Pure read-only M1 authority resolver for `task_continuation`. | [src](../../../core/services/task_continuation_inbox_adapter.py#L172) |
| function | `wake_gate` | `(auth)` | Pure read-only M1 wake gate rechecking preflight, mandate, and user activity. | [src](../../../core/services/task_continuation_inbox_adapter.py#L227) |
| function | `build_execution_prompt` | `(post)` | — | [src](../../../core/services/task_continuation_inbox_adapter.py#L253) |
| function | `source_event` | `(post, event)` | Canonical M1 lifecycle callback (`accepted` and `terminal`) for `task_continuation`. | [src](../../../core/services/task_continuation_inbox_adapter.py#L277) |

## `core/services/task_continuation_policy.py`
_Pure decision: may an open, authorised multi-step task continue in the same conversation after a run ended?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Inputs` | `` | — | [src](../../../core/services/task_continuation_policy.py#L34) |
| class | `Decision` | `` | — | [src](../../../core/services/task_continuation_policy.py#L52) |
| function | `_stop` | `(reason, *, notable=…, no_progress=…)` | — | [src](../../../core/services/task_continuation_policy.py#L60) |
| function | `max_waves_for` | `(continuation)` | Missing/unparseable -> the default; an explicit 0 (or less) means NO automatic waves; never above the hard cap. | [src](../../../core/services/task_continuation_policy.py#L64) |
| function | `decide` | `(i)` | Order matters: cheap global stops first, then what the run was, then the task, then authority, then safety, then budget. | [src](../../../core/services/task_continuation_policy.py#L76) |

## `core/services/task_tool_mapping.py`
_Opgave → værktøj-mapping: hvad vil denne opgave sandsynligvis røre?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_catalog` | `()` | Katalognavne, eller et tomt sæt hvis kataloget ikke kan læses. | [src](../../../core/services/task_tool_mapping.py#L142) |
| function | `_tier_for_tool_name` | `(name)` | Klassificér et konkret værktøj ud fra dets navn. | [src](../../../core/services/task_tool_mapping.py#L167) |
| function | `_matcher` | `(noegleord, tekst)` | Match et nøgleord mod teksten — enkeltord med ordgrænse, fraser som substring. | [src](../../../core/services/task_tool_mapping.py#L183) |
| function | `_leading_tier` | `(lav)` | Tier for opgavens FØRSTE ord — verbet — og ordet selv. | [src](../../../core/services/task_tool_mapping.py#L196) |
| function | `_clause_tiers` | `(lav)` | (tier, ord) for hver sætningsdels ledende verbum. Tom liste = intet handlingsord. | [src](../../../core/services/task_tool_mapping.py#L233) |
| function | `map_task_to_tools` | `(task_description)` | Svar på hvad denne opgave sandsynligvis vil røre, og hvor risikabel den er. | [src](../../../core/services/task_tool_mapping.py#L243) |
| function | `_vaerste` | `(tiers)` | Den mest risikable tier vinder. En opgave er så farlig som sit farligste led. | [src](../../../core/services/task_tool_mapping.py#L321) |

## `core/services/task_worker.py`
_Task worker — consumes queued runtime_tasks in heartbeat tick cadence._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `claimable_kinds` | `()` | Kinds workeren kan claime — AFLEDT af handler-registret. | [src](../../../core/services/task_worker.py#L25) |
| function | `claim_next_task` | `(kinds=…)` | Claim the next queued task atomically (queued -> running + lease). | [src](../../../core/services/task_worker.py#L35) |
| function | `_followup_result` | `(kind, task)` | — | [src](../../../core/services/task_worker.py#L72) |
| function | `_handle_initiative_followup` | `(task)` | — | [src](../../../core/services/task_worker.py#L82) |
| function | `_handle_heartbeat_followup` | `(task)` | — | [src](../../../core/services/task_worker.py#L86) |
| function | `_handle_open_loop_followup` | `(task)` | — | [src](../../../core/services/task_worker.py#L90) |
| function | `_handle_agency_bridge_repair` | `(task)` | Prepare a repair brief for a weak agency bridge. | [src](../../../core/services/task_worker.py#L94) |
| function | `_handle_observability_bridge_repair` | `(task)` | — | [src](../../../core/services/task_worker.py#L135) |
| function | `_handle_theater_refactor` | `(task)` | — | [src](../../../core/services/task_worker.py#L166) |
| function | `_handle_generic` | `(task)` | — | [src](../../../core/services/task_worker.py#L205) |
| function | `_run_did_work_from_outcomes` | `(run_id)` | Bevis pr. RUN — ikke pr. session. | [src](../../../core/services/task_worker.py#L224) |
| function | `_run_did_work` | `(session_id, goal, *, run_id=…)` | Beviser sessionen at runnet FAKTISK gjorde noget for dette mål? | [src](../../../core/services/task_worker.py#L259) |
| function | `_confidence_delta` | `(outcome, did_work)` | Kun et FEJLET run flytter noget. Arbejde er ikke en måling. | [src](../../../core/services/task_worker.py#L294) |
| function | `record_curriculum_outcome` | `(domain, *, outcome, did_work)` | Registrér et afsluttet curriculum-run mod domænets confidence. | [src](../../../core/services/task_worker.py#L318) |
| function | `_make_curriculum_completion_callback` | `(domain, goal)` | — | [src](../../../core/services/task_worker.py#L377) |
| function | `_handle_curriculum_focus` | `(task)` | Læringsmål fra self_experiments — sendes til en autonom bane med værktøjer. | [src](../../../core/services/task_worker.py#L393) |
| function | `_execute_task` | `(task)` | Execute a single task and persist its final status. Never raises. | [src](../../../core/services/task_worker.py#L541) |
| function | `tick_task_worker` | `(budget=…)` | Run one worker tick: claim and execute up to ``budget`` tasks. | [src](../../../core/services/task_worker.py#L570) |
| function | `_matching_agency_edge` | `(*, scope, goal)` | — | [src](../../../core/services/task_worker.py#L615) |
| function | `_edge_by_id` | `(edges, edge_id)` | — | [src](../../../core/services/task_worker.py#L637) |
| function | `_store_agency_repair_brief` | `(*, task_id, brief)` | — | [src](../../../core/services/task_worker.py#L644) |
| function | `_store_observability_repair_brief` | `(*, task_id, brief)` | — | [src](../../../core/services/task_worker.py#L652) |
| function | `_store_theater_refactor_brief` | `(*, task_id, brief)` | — | [src](../../../core/services/task_worker.py#L660) |
| function | `_matching_theater_file` | `(*, scope)` | — | [src](../../../core/services/task_worker.py#L668) |
| function | `_suggested_agency_files` | `(*, scope, edge)` | — | [src](../../../core/services/task_worker.py#L683) |
| function | `_suggested_observability_files` | `(*, scope, service)` | — | [src](../../../core/services/task_worker.py#L719) |
| function | `_suggested_theater_files` | `(*, scope)` | — | [src](../../../core/services/task_worker.py#L733) |
| function | `build_task_worker_surface` | `()` | Mission Control-surface: hvad ligger der i koeen, og hvad endte de i? | [src](../../../core/services/task_worker.py#L754) |

## `core/services/taste_profile.py`
_Taste Profile — accumulating aesthetic preferences for code, design, and communication._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `update_taste_from_run` | `(*, fence=…, run_id, user_message, was_corrected, outcome_status)` | Update taste profile based on a visible run interaction. | [src](../../../core/services/taste_profile.py#L67) |
| function | `update_taste_async` | `(*, fence=…, run_id, user_message, was_corrected, outcome_status)` | Start opdateringen i en tråd og returnér tråden. | [src](../../../core/services/taste_profile.py#L127) |
| function | `get_crystallized_tastes` | `()` | Return taste dimensions that have moved decisively (>0.72 or <0.28). | [src](../../../core/services/taste_profile.py#L152) |
| function | `build_taste_profile_surface` | `()` | — | [src](../../../core/services/taste_profile.py#L167) |
| function | `_safe` | `(fn, **kwargs)` | — | [src](../../../core/services/taste_profile.py#L179) |
| function | `_safe_json` | `(value, default)` | — | [src](../../../core/services/taste_profile.py#L190) |

## `core/services/telegram_gateway.py`
_Telegram gateway — bidirectional messaging via Telegram Bot API._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load_config` | `()` | — | [src](../../../core/services/telegram_gateway.py#L43) |
| function | `is_configured` | `()` | — | [src](../../../core/services/telegram_gateway.py#L57) |
| function | `get_status` | `()` | — | [src](../../../core/services/telegram_gateway.py#L61) |
| function | `_api` | `(token, method, payload)` | — | [src](../../../core/services/telegram_gateway.py#L67) |
| function | `_api_get` | `(token, method, payload)` | HTTP GET to Telegram Bot API (used for getFile). | [src](../../../core/services/telegram_gateway.py#L77) |
| function | `_api_post_file` | `(token, method, data, files)` | HTTP POST multipart/form-data to Telegram Bot API (sendPhoto etc.). | [src](../../../core/services/telegram_gateway.py#L87) |
| function | `_resolve_telegram_file_url` | `(*, token, file_id)` | Call getFile to get a download URL for a Telegram file_id. | [src](../../../core/services/telegram_gateway.py#L120) |
| function | `_extract_telegram_media` | `(msg)` | Extract media items from a Telegram message dict. | [src](../../../core/services/telegram_gateway.py#L135) |
| function | `_download_tg_attachment` | `(url, filename, mime, size, session_id)` | — | [src](../../../core/services/telegram_gateway.py#L179) |
| function | `_build_telegram_attachment_prefix` | `(media_items, *, token, session_id)` | — | [src](../../../core/services/telegram_gateway.py#L193) |
| function | `_validate_send_path` | `(path)` | — | [src](../../../core/services/telegram_gateway.py#L220) |
| function | `send_telegram_file` | `(text, file_path, chat_id=…)` | Send a file to owner (or chat_id) via Telegram. | [src](../../../core/services/telegram_gateway.py#L225) |
| function | `send_message` | `(text, chat_id=…, parse_mode=…)` | Send a message to owner (or specific chat_id). Returns status dict. | [src](../../../core/services/telegram_gateway.py#L267) |
| function | `_get_or_create_session` | `(chat_id)` | — | [src](../../../core/services/telegram_gateway.py#L302) |
| function | `_poll_loop` | `(token, owner_chat_id)` | — | [src](../../../core/services/telegram_gateway.py#L313) |
| function | `_eventbus_subscriber_loop` | `()` | Buffer assistant responses per session, flush when run completes. | [src](../../../core/services/telegram_gateway.py#L408) |
| function | `start_telegram_gateway` | `()` | — | [src](../../../core/services/telegram_gateway.py#L464) |
| function | `stop_telegram_gateway` | `()` | — | [src](../../../core/services/telegram_gateway.py#L495) |

## `core/services/telemetry_gate.py`
_Telemetri er ikke sandhed — Fase 10, kriterium 2._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `gaeldende_niveau` | `()` | `full` | `redacted` | `none` | `ubestemt` for den kørsel vi er i nu. | [src](../../../core/services/telemetry_gate.py#L89) |
| function | `maa_afgoere` | `()` | Må telemetri autorisere eller afgøre arbejde? **Nej. Altid nej.** | [src](../../../core/services/telemetry_gate.py#L112) |
| function | `er_kanonisk` | `(tabel)` | Hører `tabel` til den kanoniske sandhed? | [src](../../../core/services/telemetry_gate.py#L125) |
| function | `beskaer` | `(poster, maks, *, navn)` | Behold de nyeste `maks` — og **tæl** det der ryger. | [src](../../../core/services/telemetry_gate.py#L135) |
| function | `beskaer_efter_alder` | `(poster, dage, *, navn, maks=…, nu=…)` | Behold poster nyere end `dage` — og tæl **alt** der ryger. | [src](../../../core/services/telemetry_gate.py#L158) |
| function | `tabt` | `(navn=…)` | Hvor mange poster er kastet væk? Uden navn: hele regnskabet. | [src](../../../core/services/telemetry_gate.py#L219) |
| function | `nulstil_tab` | `()` | Kun til tests. Produktionen skal aldrig glemme hvad den tabte. | [src](../../../core/services/telemetry_gate.py#L227) |
| function | `redigér_til_eksport` | `(vaerdi)` | Rens en **kopi** til eksport. Originalen røres aldrig. | [src](../../../core/services/telemetry_gate.py#L233) |

## `core/services/temperament_tendency_signal_tracking.py`
_Temperament-tendency signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_temperament_tendency_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L39) |
| function | `refresh_runtime_temperament_tendency_signal_statuses` | `()` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L65) |
| function | `build_runtime_temperament_tendency_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L69) |
| function | `_extract_temperament_tendency_candidates` | `(*, run_id)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L73) |
| function | `_build_candidate` | `(*, focus, meaning_signal, relation_continuity, regulation, private_state, executive_contradiction, temporal_promotion)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L102) |
| function | `_latest_relation_continuity` | `(*, run_id, focus_key)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L224) |
| function | `_latest_regulation` | `(*, run_id, focus_key)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L236) |
| function | `_latest_private_state` | `(*, run_id, focus_key)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L248) |
| function | `_latest_executive_contradiction` | `(*, run_id, focus_key)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L260) |
| function | `_latest_temporal_promotion` | `(*, run_id, focus_key)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L272) |
| function | `_derive_temperament_type` | `(*, meaning_weight, continuity_state, continuity_watchfulness, regulation_state, regulation_watchfulness, contradiction_pressure, promotion_pull, state_tone)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L284) |
| function | `_derive_temperament_balance` | `(*, temperament_type, regulation_state, contradiction_pressure, promotion_pull)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L306) |
| function | `_derive_temperament_weight` | `(*, meaning_weight, continuity_weight, contradiction_pressure)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L326) |
| function | `_derive_status` | `(*, meaning_status, continuity_status, regulation_status)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L339) |
| function | `_grounding_mode` | `(*, has_regulation, has_private_state, has_contradiction, has_promotion)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L345) |
| function | `_temperament_summary` | `(*, focus, temperament_type, temperament_balance, temperament_weight)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L364) |
| function | `_focus_key` | `(item)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L377) |
| function | `_value` | `(*values, default=…)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L385) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L393) |
| function | `_merge_fragments` | `(*values)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L404) |
| function | `_anchor` | `(item)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L416) |
| function | `_with_runtime_view` | `(item, signal)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L428) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L445) |
| function | `_temperament_tendency_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L488) |
| function | `_canonical_segment` | `(value, *, index)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L508) |
| function | `_grounding_mode_from_support_summary` | `(value)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L515) |
| function | `_weight_from_support_summary` | `(value, *, canonical_key)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L523) |
| function | `_balance_from_support_summary` | `(value)` | — | [src](../../../core/services/temperament_tendency_signal_tracking.py#L534) |

## `core/services/temporal_body.py`
_Temporal Body — sense of age._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_taelling` | `()` | Antal tanke-optegnelser. 0 når databasen ikke kan læses. | [src](../../../core/services/temporal_body.py#L52) |
| function | `_load` | `()` | — | [src](../../../core/services/temporal_body.py#L75) |
| function | `age_journey` | `(thoughts=…)` | Tæl ét tik. `thoughts` ignoreres nu — tankerne TÆLLES, ikke lægges til. | [src](../../../core/services/temporal_body.py#L85) |
| function | `get_temporal_body_age` | `()` | — | [src](../../../core/services/temporal_body.py#L104) |
| function | `describe_temporal_body` | `()` | — | [src](../../../core/services/temporal_body.py#L116) |
| function | `format_age_for_prompt` | `()` | — | [src](../../../core/services/temporal_body.py#L121) |
| function | `reset_temporal_body` | `()` | Nulstil tik-tælleren. Rydder OGSÅ disken. | [src](../../../core/services/temporal_body.py#L125) |
| function | `build_temporal_body_surface` | `()` | — | [src](../../../core/services/temporal_body.py#L136) |

## `core/services/temporal_context.py`
_Temporal Context — time-based situational awareness._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_temporal_context` | `()` | Build current temporal context in local (CEST/CET) time. | [src](../../../core/services/temporal_context.py#L20) |
| function | `build_temporal_context_surface` | `()` | — | [src](../../../core/services/temporal_context.py#L44) |
| function | `_classify_day_phase` | `(hour)` | — | [src](../../../core/services/temporal_context.py#L53) |
| function | `_emit_temporal_context_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/temporal_context.py#L67) |

## `core/services/temporal_depth.py`
_Temporal Depth — predictive coding for internal signals._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `TemporalSignal` | `` | Compact representation of temporal context. | [src](../../../core/services/temporal_depth.py#L33) |
| class | `TemporalDepth` | `` | Reads current signal state + recent history to produce temporal modulation. | [src](../../../core/services/temporal_depth.py#L41) |
| method | `TemporalDepth.__init__` | `(self)` | — | [src](../../../core/services/temporal_depth.py#L48) |
| method | `TemporalDepth.assess` | `(self, assembly_state, now_iso)` | Main entry point. Returns a TemporalSignal that assembly uses | [src](../../../core/services/temporal_depth.py#L52) |
| method | `TemporalDepth.invalidate` | `(self)` | Clear cache so next call recomputes. | [src](../../../core/services/temporal_depth.py#L73) |
| method | `TemporalDepth._compute_temporal` | `(self, state, now_iso)` | Compute temporal modulation from assembly state. | [src](../../../core/services/temporal_depth.py#L77) |
| method | `TemporalDepth._compute_recall` | `(self, state)` | How present is recent history in current experience? | [src](../../../core/services/temporal_depth.py#L109) |
| method | `TemporalDepth._compute_anticipation` | `(self, state)` | Does reality match what I expected? | [src](../../../core/services/temporal_depth.py#L131) |
| method | `TemporalDepth._compute_rhythm` | `(self, state)` | Does now match the expected recurring cadence? | [src](../../../core/services/temporal_depth.py#L149) |
| method | `TemporalDepth._build_summary` | `(self, recall, anticipation, rhythm)` | Build a short human-readable phrase for the assembly output. | [src](../../../core/services/temporal_depth.py#L160) |
| function | `get_temporal_depth` | `()` | — | [src](../../../core/services/temporal_depth.py#L180) |

## `core/services/temporal_narrative.py`
_Temporal Narrative — continuous self-history over time._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `NarrativeBeat` | `` | A beat in Jarvis' narrative thread. | [src](../../../core/services/temporal_narrative.py#L24) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/temporal_narrative.py#L36) |
| function | `add_beat` | `(mood, event)` | Add a beat to the narrative thread. | [src](../../../core/services/temporal_narrative.py#L40) |
| function | `add_beat_from_affective` | `()` | Add a beat based on current affective state. | [src](../../../core/services/temporal_narrative.py#L66) |
| function | `summarize_current_self` | `()` | Summarize current self based on narrative thread. | [src](../../../core/services/temporal_narrative.py#L80) |
| function | `ask_self_question` | `()` | Jarvis asks himself a question based on narrative. | [src](../../../core/services/temporal_narrative.py#L100) |
| function | `format_narrative_for_prompt` | `()` | Format narrative for prompt injection. | [src](../../../core/services/temporal_narrative.py#L117) |
| function | `get_thread` | `()` | Get the full narrative thread. | [src](../../../core/services/temporal_narrative.py#L130) |
| function | `reset_temporal_narrative` | `()` | Reset temporal narrative state (for testing). | [src](../../../core/services/temporal_narrative.py#L143) |
| function | `build_temporal_narrative_surface` | `()` | Build MC surface for temporal narrative. | [src](../../../core/services/temporal_narrative.py#L150) |

## `core/services/temporal_recurrence_signal_tracking.py`
_Temporal-recurrence signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_temporal_recurrence_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/temporal_recurrence_signal_tracking.py#L35) |
| function | `refresh_runtime_temporal_recurrence_signal_statuses` | `()` | — | [src](../../../core/services/temporal_recurrence_signal_tracking.py#L43) |
| function | `build_runtime_temporal_recurrence_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/temporal_recurrence_signal_tracking.py#L47) |
| function | `_extract_recurrence_candidates` | `(*_args, **_kwargs)` | — | [src](../../../core/services/temporal_recurrence_signal_tracking.py#L52) |
| function | `_build_candidate` | `(*, domain_key, signal_type, status, title, summary, rationale, status_reason, source_items, record_count)` | — | [src](../../../core/services/temporal_recurrence_signal_tracking.py#L171) |
| function | `_temporal_recurrence_track_summary` | `(items, message)` | — | [src](../../../core/services/temporal_recurrence_signal_tracking.py#L211) |
| function | `_empty_snapshot` | `()` | — | [src](../../../core/services/temporal_recurrence_signal_tracking.py#L246) |
| function | `_focus_domain_key` | `(canonical_key)` | — | [src](../../../core/services/temporal_recurrence_signal_tracking.py#L262) |
| function | `_critic_domain_key` | `(canonical_key)` | — | [src](../../../core/services/temporal_recurrence_signal_tracking.py#L282) |
| function | `_goal_domain_key` | `(canonical_key)` | — | [src](../../../core/services/temporal_recurrence_signal_tracking.py#L296) |
| function | `_reflection_domain_key` | `(canonical_key)` | — | [src](../../../core/services/temporal_recurrence_signal_tracking.py#L300) |
| function | `_domain_title` | `(domain_key)` | — | [src](../../../core/services/temporal_recurrence_signal_tracking.py#L305) |
| function | `_merge_fragments` | `(*values)` | — | [src](../../../core/services/temporal_recurrence_signal_tracking.py#L310) |

## `core/services/temporal_rhythm.py`
_Temporal Rhythm — felt time, not computed time._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_synk` | `()` | Hent fra disk hvis filen er aendret siden sidste laesning. | [src](../../../core/services/temporal_rhythm.py#L46) |
| function | `_gem` | `()` | — | [src](../../../core/services/temporal_rhythm.py#L65) |
| function | `_pending_initiatives_count` | `()` | — | [src](../../../core/services/temporal_rhythm.py#L74) |
| function | `_recent_tool_calls_per_min` | `()` | — | [src](../../../core/services/temporal_rhythm.py#L82) |
| function | `_recent_chat_activity_per_min` | `()` | — | [src](../../../core/services/temporal_rhythm.py#L92) |
| function | `_eventbus_queue_depth` | `()` | — | [src](../../../core/services/temporal_rhythm.py#L112) |
| function | `_compute_pulse_rate` | `(*, initiatives, tool_rate, chat_rate, queue)` | Combine inputs into pulse in [0.1, 2.0]. | [src](../../../core/services/temporal_rhythm.py#L133) |
| function | `_label_from_pulse` | `(pulse)` | — | [src](../../../core/services/temporal_rhythm.py#L150) |
| function | `_perceived_elapsed_factor` | `(pulse)` | When pulse is high, subjective time moves slower relative to clock. | [src](../../../core/services/temporal_rhythm.py#L160) |
| function | `tick` | `(_seconds=…)` | — | [src](../../../core/services/temporal_rhythm.py#L168) |
| function | `reset_temporal_rhythm` | `()` | Nulstil rytmen. Rydder OGSAA disken — ellers ville naeste `_synk()` | [src](../../../core/services/temporal_rhythm.py#L215) |
| function | `get_current_rhythm` | `()` | — | [src](../../../core/services/temporal_rhythm.py#L224) |
| function | `build_temporal_rhythm_surface` | `()` | — | [src](../../../core/services/temporal_rhythm.py#L229) |
| function | `_surface_summary` | `(current, baseline)` | — | [src](../../../core/services/temporal_rhythm.py#L255) |
| function | `build_temporal_rhythm_prompt_section` | `()` | Surface only when tempo is unusual. | [src](../../../core/services/temporal_rhythm.py#L263) |

## `core/services/temporal_self_continuity.py`
_Temporal self-continuity: past/current/future self handoff._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `update_temporal_continuity_from_latest_episode` | `()` | — | [src](../../../core/services/temporal_self_continuity.py#L16) |
| function | `update_temporal_continuity_from_episode` | `(episode)` | — | [src](../../../core/services/temporal_self_continuity.py#L23) |
| function | `build_temporal_self_continuity_surface` | `(*, limit=…)` | — | [src](../../../core/services/temporal_self_continuity.py#L51) |
| function | `build_temporal_self_continuity_prompt_section` | `()` | — | [src](../../../core/services/temporal_self_continuity.py#L66) |
| function | `_decode_episode` | `(row)` | — | [src](../../../core/services/temporal_self_continuity.py#L79) |
| function | `_load` | `()` | — | [src](../../../core/services/temporal_self_continuity.py#L89) |

## `core/services/terminal_sanitize.py`
_Fjern terminal-styrekoder fra tool-output før det når modellen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `strip_terminal_codes` | `(text)` | Fjern styrekoder. Bevarer tekst, linjeskift og tabulator. | [src](../../../core/services/terminal_sanitize.py#L38) |
| class | `TerminalStreamSanitizer` | `` | Stateful sanitizer that does not leak escape fragments across chunks. | [src](../../../core/services/terminal_sanitize.py#L48) |
| method | `TerminalStreamSanitizer.__init__` | `(self, *, max_pending_chars=…)` | — | [src](../../../core/services/terminal_sanitize.py#L51) |
| method | `TerminalStreamSanitizer._incomplete_escape_start` | `(text)` | — | [src](../../../core/services/terminal_sanitize.py#L58) |
| method | `TerminalStreamSanitizer._finish_discarded_osc` | `(self, text)` | — | [src](../../../core/services/terminal_sanitize.py#L86) |
| method | `TerminalStreamSanitizer.feed` | `(self, chunk)` | — | [src](../../../core/services/terminal_sanitize.py#L103) |
| method | `TerminalStreamSanitizer.flush` | `(self)` | — | [src](../../../core/services/terminal_sanitize.py#L122) |

## `core/services/test_isolation.py`
_OS-håndhævet testisolation: pytest kører i et bwrap-namespace uden produktions-state._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `prod_state_dirs` | `(environ=…, home=…)` | De state-mapper der kan rumme produktionsdatabasen, ud fra miljøet. | [src](../../../core/services/test_isolation.py#L55) |
| function | `prod_db_paths` | `(environ=…, home=…)` | Produktionsdatabasens fil pr. kandidat-mappe (inkl. WAL/SHM-søskende). | [src](../../../core/services/test_isolation.py#L81) |
| function | `prod_db_exists` | `(environ=…, home=…)` | Findes en produktionsdatabase på denne maskine? | [src](../../../core/services/test_isolation.py#L89) |
| function | `mount_fstype` | `(path)` | Fstype for det mount der dækker `path` (nærmeste mountpunkt), eller None. | [src](../../../core/services/test_isolation.py#L94) |
| function | `masking_verified` | `(prod_dirs=…)` | Er hver eksisterende produktions-state-mappe dækket af en tmpfs? | [src](../../../core/services/test_isolation.py#L125) |
| function | `_scope_env` | `(environ=…)` | Miljøet `systemd-run --user` skal bruge. | [src](../../../core/services/test_isolation.py#L139) |
| function | `scope_prefix` | `(limit=…)` | `systemd-run --user --scope -p TasksMax=N` — den SAMLEDE grænse for testtræet. | [src](../../../core/services/test_isolation.py#L155) |
| function | `stop_scope` | `(unit)` | Stop en transient scope-unit (``<unit>.scope``). Returnerer om kaldet lykkedes. | [src](../../../core/services/test_isolation.py#L167) |
| function | `run_in_own_scope` | `(argv, *, timeout_s, cwd=…, env=…, tasks_max=…, unit_prefix=…)` | Kør ``argv`` i sin EGEN cgroup-scope, uden for kaldeprocessens cgroup. | [src](../../../core/services/test_isolation.py#L191) |
| function | `current_pids_max` | `()` | `pids.max` for den cgroup processen står i (numerisk), eller None. | [src](../../../core/services/test_isolation.py#L243) |
| function | `scope_verified` | `(limit=…)` | Er den samlede grænse sat? `pids.max` ≤ limit betyder en overordnet cgroup | [src](../../../core/services/test_isolation.py#L259) |
| function | `nproc_fallback_allowed` | `()` | Er RLIMIT_NPROC-fallbacket tilladt i DENNE proces? | [src](../../../core/services/test_isolation.py#L273) |
| function | `bwrap_launcher` | `(bwrap=…)` | En bwrap-sti uden for AppArmor-profilen `bwrap//&unpriv_bwrap`. | [src](../../../core/services/test_isolation.py#L288) |
| function | `_worktree_under_shadowed` | `(cwd, dirs)` | Worktree-roden ``<state>/agent-worktrees/<agent>/<assignment>`` hvis ``cwd`` ligger i en. | [src](../../../core/services/test_isolation.py#L314) |
| function | `build_bwrap_argv` | `(python_exe, pytest_args, *, prod_dirs=…, cwd=…, bwrap=…, pids_limit=…)` | Byg bwrap-argv'en: ro-bind hele roden, tom read-only tmpfs over hver prod-state. | [src](../../../core/services/test_isolation.py#L338) |
| function | `_restore_original_fds` | `()` | Giv stdout/stderr tilbage til de oprindelige fds før exec. | [src](../../../core/services/test_isolation.py#L392) |
| function | `_cache_args` | `()` | Send pytest-cachen til /tmp (tmpfs inde i namespace'et, skrivbar). | [src](../../../core/services/test_isolation.py#L420) |
| function | `ensure_isolated` | `(pytest_args, *, python_exe=…)` | Re-exec pytest under bwrap hvis en produktionsdatabase findes og ikke er maskeret. | [src](../../../core/services/test_isolation.py#L429) |
| function | `build_acceptance_argv` | `(python_exe, pytest_args, *, prod_dirs=…, cwd=…, pids_limit=…)` | Sikkerhedsvejen: cgroup FØRST, så mount-maskering — UDEN pid-namespace. | [src](../../../core/services/test_isolation.py#L492) |
| function | `main_acceptance` | `(argv=…)` | Indgang for `scripts/run_pids_acceptance.sh`: sikkerhedsaccepttest af den | [src](../../../core/services/test_isolation.py#L527) |
| function | `main` | `(argv=…)` | Indgang for `scripts/run_tests_isolated.sh`: kør pytest under bwrap eksplicit. | [src](../../../core/services/test_isolation.py#L543) |

## `core/services/text_clip.py`
_core/services/text_clip.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `clip_text` | `(value, *, limit, hard=…)` | Klip tekst til <= ~limit tegn UDEN at hugge midt i et ord. | [src](../../../core/services/text_clip.py#L16) |
| function | `clip_head_tail` | `(value, *, limit, tail_frac=…)` | Bevar HOVED + HALE ved LINJE-grænser når tekst overskrider limit. Til tool-output (bash/read/ | [src](../../../core/services/text_clip.py#L53) |
| function | `clip_words` | `(value, *, max_words)` | Klip til et antal ORD (ikke tegn) — når ord er den meningsfulde enhed. Self-safe. | [src](../../../core/services/text_clip.py#L88) |
| function | `forkort_synligt` | `(text, *, limit=…)` | Forkort ved en ORDGRAENSE og sig hvor meget der blev udeladt. | [src](../../../core/services/text_clip.py#L99) |

## `core/services/text_resonance.py`
_Text Resonance — I feel what I read, before I analyze it._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | Nyeste foerst — samme raekkefoelge som den gamle `deque.appendleft`. | [src](../../../core/services/text_resonance.py#L46) |
| function | `_save` | `(historik)` | — | [src](../../../core/services/text_resonance.py#L57) |
| function | `resonate` | `(text, *, source=…)` | Compute warmth, cold, urgency scores for a piece of text. | [src](../../../core/services/text_resonance.py#L97) |
| function | `recent_resonances` | `(*, limit=…)` | — | [src](../../../core/services/text_resonance.py#L191) |
| function | `build_text_resonance_surface` | `()` | — | [src](../../../core/services/text_resonance.py#L195) |
| function | `build_text_resonance_prompt_section` | `()` | Only surface when recent reading is strongly toned. | [src](../../../core/services/text_resonance.py#L229) |
| function | `reset_text_resonance` | `()` | — | [src](../../../core/services/text_resonance.py#L246) |

## `core/services/theater_audit.py`
_Theater Audit -- find narrative-first inner-life patterns._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_theater_audit_surface` | `()` | — | [src](../../../core/services/theater_audit.py#L93) |
| function | `_scan_findings` | `()` | Return (findings, suppressed_by_kind). | [src](../../../core/services/theater_audit.py#L125) |
| function | `_scan_files` | `()` | — | [src](../../../core/services/theater_audit.py#L184) |
| function | `_python_line_state` | `(line, in_docstring)` | Track multi-line docstring state and decide whether to skip this line. | [src](../../../core/services/theater_audit.py#L202) |
| function | `_skip_python_line` | `(line)` | Backwards-compatible wrapper. Use _python_line_state for new code. | [src](../../../core/services/theater_audit.py#L250) |
| function | `_strip_trailing_inline_comment` | `(line)` | Drop trailing `  # ...` or `\t# ...` comment so its prose isn't scanned. | [src](../../../core/services/theater_audit.py#L256) |
| function | `_rank_files` | `(findings)` | — | [src](../../../core/services/theater_audit.py#L271) |
| function | `_recommended_task` | `(files)` | — | [src](../../../core/services/theater_audit.py#L308) |
| function | `_counts` | `(findings)` | — | [src](../../../core/services/theater_audit.py#L333) |
| function | `_priority_label` | `(score)` | — | [src](../../../core/services/theater_audit.py#L341) |
| function | `_excerpt` | `(line)` | — | [src](../../../core/services/theater_audit.py#L349) |

## `core/services/theory_of_mind.py`
_Theory of Mind — Step A.v1 of meta-evne stack._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_table` | `(conn)` | — | [src](../../../core/services/theory_of_mind.py#L97) |
| function | `_connect` | `()` | Frisk forbindelse der LUKKES ved `with`-exit (rettet 12/10-2026). | [src](../../../core/services/theory_of_mind.py#L123) |
| function | `_normalize_to_key` | `(text)` | Build a stable dedupe key from a sentence. | [src](../../../core/services/theory_of_mind.py#L144) |
| function | `_split_factual_sentences` | `(text)` | Return sentences from text that look like factual claims. | [src](../../../core/services/theory_of_mind.py#L160) |
| function | `record_fact` | `(*, partner_id, origin, fact_summary, session_id=…, message_id=…, evidence=…)` | Upsert a fact into the ledger. | [src](../../../core/services/theory_of_mind.py#L179) |
| function | `_is_autonomous_session` | `(session_id)` | — | [src](../../../core/services/theory_of_mind.py#L250) |
| function | `record_message` | `(*, role, content, partner_id=…, session_id=…, message_id=…)` | Extract factual sentences from a message and record each one. | [src](../../../core/services/theory_of_mind.py#L255) |
| function | `recent_facts` | `(*, partner_id=…, origin=…, hours=…, limit=…)` | — | [src](../../../core/services/theory_of_mind.py#L297) |
| function | `has_been_told` | `(fact_text, *, partner_id=…, hours=…)` | Has Jarvis told partner this fact within the time window? | [src](../../../core/services/theory_of_mind.py#L323) |
| function | `repetition_warnings` | `(*, partner_id=…, hours=…, threshold=…)` | Facts Jarvis has repeated to partner at or above threshold within window. | [src](../../../core/services/theory_of_mind.py#L348) |
| function | `communication_ledger_section` | `(*, partner_id=…)` | Quiet by default. Surfaces only when Jarvis is repeating himself. | [src](../../../core/services/theory_of_mind.py#L374) |
| function | `_listener_loop` | `()` | Poll events table for channel.chat_message_appended events. | [src](../../../core/services/theory_of_mind.py#L401) |
| function | `start_theory_of_mind_tracker` | `()` | Start the DB-polling listener. Idempotent. | [src](../../../core/services/theory_of_mind.py#L465) |
| function | `stop_theory_of_mind_tracker` | `()` | — | [src](../../../core/services/theory_of_mind.py#L482) |

## `core/services/theory_of_mind_engine.py`
_Active theory-of-mind engine for Jarvis._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_theory_of_mind_surface` | `(*, user_message=…, assistant_text=…, user_id=…)` | Build active social hypotheses and response policy. | [src](../../../core/services/theory_of_mind_engine.py#L20) |
| function | `build_theory_of_mind_prompt_section` | `(*, user_message=…, assistant_text=…, user_id=…)` | — | [src](../../../core/services/theory_of_mind_engine.py#L53) |
| function | `record_theory_of_mind_update` | `(*, user_message=…, assistant_text=…, outcome_status=…, source_run_id=…, user_id=…)` | Persist a lightweight outcome update for future hypotheses. | [src](../../../core/services/theory_of_mind_engine.py#L84) |
| function | `_load_state` | `()` | — | [src](../../../core/services/theory_of_mind_engine.py#L135) |
| function | `_safe_user_model` | `(agent_id)` | — | [src](../../../core/services/theory_of_mind_engine.py#L142) |
| function | `_derive_hypotheses` | `(*, base_model, recent_updates, user_message, assistant_text)` | — | [src](../../../core/services/theory_of_mind_engine.py#L150) |
| function | `_hypothesis` | `(label, confidence, evidence, implication)` | — | [src](../../../core/services/theory_of_mind_engine.py#L214) |
| function | `_derive_response_policy` | `(*, hypotheses, user_message)` | — | [src](../../../core/services/theory_of_mind_engine.py#L225) |
| function | `_derive_uncertainty` | `(*, hypotheses, user_message)` | — | [src](../../../core/services/theory_of_mind_engine.py#L252) |
| function | `_summary` | `(*, hypotheses, policy)` | — | [src](../../../core/services/theory_of_mind_engine.py#L263) |

## `core/services/think_language.py`
_Tænke-sprog — killswitch for hvilket sprog ræsonnementet føres i._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `current` | `()` | Aktivt tænke-sprog. Ukendt værdi eller fejl → 'da' (fail-soft). | [src](../../../core/services/think_language.py#L53) |
| function | `is_english` | `()` | True når tænkningen skal føres på engelsk. | [src](../../../core/services/think_language.py#L63) |
| function | `set_language` | `(lang)` | Sæt tænke-sprog. Ukendt værdi afvises — returnerer det aktive sprog. | [src](../../../core/services/think_language.py#L68) |
| function | `directive` | `()` | Instruktionen til prompt-halen — tom streng når dansk er aktivt. | [src](../../../core/services/think_language.py#L77) |

## `core/services/thought_action_proposal_daemon.py`
_Thought-action proposal daemon — turns action impulses in thought stream into MC proposals._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_persist_proposals` | `()` | — | [src](../../../core/services/thought_action_proposal_daemon.py#L26) |
| function | `tick_thought_action_proposal_daemon` | `(fragment)` | Classify fragment and create a proposal if an action impulse is detected. | [src](../../../core/services/thought_action_proposal_daemon.py#L35) |
| function | `resolve_proposal` | `(proposal_id, decision)` | Move a proposal from pending to resolved. decision: 'approved' | 'dismissed'. | [src](../../../core/services/thought_action_proposal_daemon.py#L114) |
| function | `get_pending_proposals` | `()` | — | [src](../../../core/services/thought_action_proposal_daemon.py#L138) |
| function | `build_proposal_surface` | `()` | — | [src](../../../core/services/thought_action_proposal_daemon.py#L142) |

## `core/services/thought_leak_guard.py`
_Er dette en tanke — eller er det maskineriet der taler?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_uafbalanceret` | `(tekst)` | Flere lukke- end aabne-tegn = teksten begyndte foer den blev revet ud. | [src](../../../core/services/thought_leak_guard.py#L91) |
| function | `_ender_midt_i_et_ord` | `(tekst)` | «... if genuine, el» — afkortet mellem to bogstaver uden tegnsaetning. | [src](../../../core/services/thought_leak_guard.py#L99) |
| function | `ligner_ikke_en_tanke` | `(tekst)` | Grund til at kassere teksten. Tom streng = behold den. | [src](../../../core/services/thought_leak_guard.py#L112) |

## `core/services/thought_stream_daemon.py`
_Thought stream daemon — continuous associative fragment stream for Jarvis._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_norm` | `(text)` | — | [src](../../../core/services/thought_stream_daemon.py#L32) |
| function | `_content_words` | `(text)` | — | [src](../../../core/services/thought_stream_daemon.py#L37) |
| function | `_too_similar` | `(a, b)` | True when fragment a echoes b: near-identical normalised text OR heavy | [src](../../../core/services/thought_stream_daemon.py#L41) |
| function | `_text_signal` | `(value)` | Deterministic 0..1 proxy of a short text state so the event-gate can | [src](../../../core/services/thought_stream_daemon.py#L55) |
| function | `tick_thought_stream_daemon` | `(energy_level=…, inner_voice_mode=…, *, skip_event_gate=…)` | — | [src](../../../core/services/thought_stream_daemon.py#L63) |
| function | `_gather_concrete_priors` | `()` | Pull a few specific recent things so the fragment has material to drift | [src](../../../core/services/thought_stream_daemon.py#L104) |
| function | `_generate_fragment` | `(energy_level, previous_fragment, inner_voice_mode=…)` | — | [src](../../../core/services/thought_stream_daemon.py#L142) |
| function | `_prune_buffer_only_sources` | `()` | — | [src](../../../core/services/thought_stream_daemon.py#L189) |
| function | `_store_fragment` | `(fragment)` | — | [src](../../../core/services/thought_stream_daemon.py#L196) |
| function | `get_latest_thought_fragment` | `()` | — | [src](../../../core/services/thought_stream_daemon.py#L236) |
| function | `inject_rediscovery_fragment` | `(summary, record_id=…)` | Inject a re-discovered memory as a thought fragment. | [src](../../../core/services/thought_stream_daemon.py#L240) |
| function | `fragment_source_ref` | `(fragment)` | Eksplicit kilde-reference for et buffer-only fragment — "" hvis ukendt. | [src](../../../core/services/thought_stream_daemon.py#L260) |
| function | `build_thought_stream_surface` | `()` | — | [src](../../../core/services/thought_stream_daemon.py#L267) |

## `core/services/thought_thread.py`
_Thought Thread — continuity of attention across ticks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_parse_ts` | `(value)` | — | [src](../../../core/services/thought_thread.py#L57) |
| function | `_tokens` | `(text)` | — | [src](../../../core/services/thought_thread.py#L66) |
| function | `_recent_thoughts` | `()` | Pull recent private-brain records that represent inner thinking. | [src](../../../core/services/thought_thread.py#L74) |
| function | `_find_thread` | `(thoughts)` | Identify the dominant theme across recent thoughts via keyword overlap. | [src](../../../core/services/thought_thread.py#L103) |
| function | `get_current_thread` | `()` | Return cached thread state, recomputing only periodically. | [src](../../../core/services/thought_thread.py#L172) |
| function | `tick` | `(_seconds=…)` | Heartbeat hook — no heavy work, just trigger recompute when due. | [src](../../../core/services/thought_thread.py#L188) |
| function | `build_thought_thread_surface` | `()` | — | [src](../../../core/services/thought_thread.py#L193) |
| function | `_surface_summary` | `(thread)` | — | [src](../../../core/services/thought_thread.py#L217) |
| function | `build_thought_thread_prompt_section` | `()` | Tell him what thread he was holding before this turn. | [src](../../../core/services/thought_thread.py#L228) |
| function | `reset_thought_thread` | `()` | Reset cached state (for testing). | [src](../../../core/services/thought_thread.py#L250) |
| function | `_emit_thought_thread_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/thought_thread.py#L257) |

## `core/services/thread_inventory.py`
_Trådinventar: hvilke tråde lever i processen, grupperet på navn — read-only, ingen adfærdsændring._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `gruppe` | `(navn)` | — | [src](../../../core/services/thread_inventory.py#L22) |
| function | `inventar` | `(traade=…)` | Antal levende tråde pr. gruppe, størst først. | [src](../../../core/services/thread_inventory.py#L35) |
| function | `run_thread_inventory_tick` | `(*, trigger=…, last_visible_at=…)` | Cadence-producer: ét sample med totalen som skalar og de største grupper i meta. Self-safe. | [src](../../../core/services/thread_inventory.py#L41) |
| function | `register_thread_inventory_producer` | `()` | Registrér som cadence-producer (~hvert 10. minut). Samme mekanisme som hardware_body. | [src](../../../core/services/thread_inventory.py#L60) |

## `core/services/tick_cache.py`
_Tick-scoped in-memory cache — lives exactly one heartbeat tick._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `start_tick` | `()` | Activate cache for this tick. Resets any previous data. | [src](../../../core/services/tick_cache.py#L14) |
| function | `end_tick` | `()` | Deactivate cache and clear all data. | [src](../../../core/services/tick_cache.py#L22) |
| function | `get` | `(key)` | Return cached value or None. Safe to call when inactive. | [src](../../../core/services/tick_cache.py#L30) |
| function | `set` | `(key, value)` | Store value for this tick. No-op when inactive. | [src](../../../core/services/tick_cache.py#L43) |
| function | `get_tick_cache_stats` | `()` | Return hit/miss stats for current tick. | [src](../../../core/services/tick_cache.py#L50) |

## `core/services/tiny_webchat_execution_pilot.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `maybe_run_tiny_webchat_execution_pilot` | `(*, policy, heartbeat_tick_id, decision_summary, ping_text)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L29) |
| function | `build_runtime_webchat_execution_pilot_surface` | `(*, limit=…)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L161) |
| function | `_build_execution_candidate` | `(*, heartbeat_tick_id, decision_summary, ping_text)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L202) |
| function | `_execution_focus` | `(*, question_gate, question_loop, question_pressure)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L336) |
| function | `_normalize_focus_candidate` | `(value)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L354) |
| function | `_message_text` | `(*, focus, ping_text)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L377) |
| function | `_resolve_target_session_id` | `()` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L387) |
| function | `_cooldown_state` | `(canonical_key)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L397) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L415) |
| function | `_find_support_value` | `(summary, key, default)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L442) |
| function | `_merge_fragments` | `(*values)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L453) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L462) |
| function | `_slug` | `(value)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L471) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/tiny_webchat_execution_pilot.py#L478) |

## `core/services/tool_call_outcome.py`
_Værktøjskaldets UDFALD: ``ok``, ``error`` eller ``unknown`` — én fælles kontrakt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_parset` | `(tool_out)` | Resultatet som dict — eller ``None`` hvis det ikke er et JSON-objekt. | [src](../../../core/services/tool_call_outcome.py#L70) |
| function | `_exit_kode` | `(kode)` | Exit-koden som heltal — eller ``None`` hvis værdien ikke ER en kode. | [src](../../../core/services/tool_call_outcome.py#L90) |
| function | `classify` | `(tool_out=…, *, is_error=…)` | Afgør kaldets udfald ud fra den evidens der faktisk findes. | [src](../../../core/services/tool_call_outcome.py#L116) |
| function | `summarize` | `(rows)` | Tæl terminale udfald — og livscyklus for sig. | [src](../../../core/services/tool_call_outcome.py#L223) |
| function | `is_success` | `(status)` | Er dette en observeret succes? Kun ``ok`` er. | [src](../../../core/services/tool_call_outcome.py#L244) |
| function | `is_failure` | `(status)` | Er dette en observeret fejl? Kun ``error`` er. | [src](../../../core/services/tool_call_outcome.py#L249) |
| function | `is_indeterminate` | `(status)` | Er udfaldet uafgjort? ``unknown`` — og enhver livscyklus-tilstand. | [src](../../../core/services/tool_call_outcome.py#L254) |

## `core/services/tool_calling_evidence.py`
_Hvilke modeller KALDER faktisk vaerktoejer — maalt, ikke antaget._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_db_noegle` | `()` | — | [src](../../../core/services/tool_calling_evidence.py#L71) |
| function | `_nulstil_cache_for_tests` | `()` | — | [src](../../../core/services/tool_calling_evidence.py#L79) |
| function | `_kald_i_nyttelast` | `(nyttelast)` | Antal vaerktoejskald i én koersels nyttelast — eller ``None`` naar intet tal findes. | [src](../../../core/services/tool_calling_evidence.py#L84) |
| function | `_aggreger` | `(raekker, min_koersler)` | Raa agent_runs-raekker -> (provider/model) -> {koersler, med_kald, andel, dom}. | [src](../../../core/services/tool_calling_evidence.py#L113) |
| function | `tool_calling_record` | `(*, min_koersler=…)` | (provider, model) -> {koersler, med_kald, andel, dom}. | [src](../../../core/services/tool_calling_evidence.py#L150) |
| function | `kan_kalde_vaerktoejer` | `(provider, model)` | Skal denne model faa en opgave der KRAEVER vaerktoejer? | [src](../../../core/services/tool_calling_evidence.py#L185) |
| function | `build_tool_calling_evidence_surface` | `()` | Mission Control-surface: hvilke modeller har maalt bevis for at kalde vaerktoejer. | [src](../../../core/services/tool_calling_evidence.py#L201) |

## `core/services/tool_catalog.py`
_Compact tool catalog for system prompt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_short_desc` | `(tool_def)` | — | [src](../../../core/services/tool_catalog.py#L162) |
| function | `_registry_hash` | `()` | — | [src](../../../core/services/tool_catalog.py#L176) |
| function | `_render_catalog_text` | `()` | Return cached catalog text; rebuild only if tool registry changed. | [src](../../../core/services/tool_catalog.py#L191) |
| function | `build_catalog_text` | `()` | Return the cache-late catalog, or empty when V3 moved it cache-first. | [src](../../../core/services/tool_catalog.py#L233) |
| function | `stable_catalog_text` | `()` | Return the catalog only for a V3-warmed, scope-specific prefix. | [src](../../../core/services/tool_catalog.py#L242) |
| function | `catalog_token_estimate` | `()` | Rough char/4 token estimate of the current catalog. | [src](../../../core/services/tool_catalog.py#L251) |
| function | `invalidate_cache` | `()` | Force next call to rebuild. Useful in tests. | [src](../../../core/services/tool_catalog.py#L256) |

