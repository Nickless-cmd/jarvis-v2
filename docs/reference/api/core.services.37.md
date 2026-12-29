# `core.services.37` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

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
| function | `_poll_loop` | `(token, owner_chat_id)` | — | [src](../../../core/services/telegram_gateway.py#L314) |
| function | `_eventbus_subscriber_loop` | `()` | Buffer assistant responses per session, flush when run completes. | [src](../../../core/services/telegram_gateway.py#L409) |
| function | `start_telegram_gateway` | `()` | — | [src](../../../core/services/telegram_gateway.py#L465) |
| function | `stop_telegram_gateway` | `()` | — | [src](../../../core/services/telegram_gateway.py#L496) |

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
| function | `start_theory_of_mind_tracker` | `()` | Start the DB-polling listener. Idempotent. | [src](../../../core/services/theory_of_mind.py#L475) |
| function | `stop_theory_of_mind_tracker` | `()` | — | [src](../../../core/services/theory_of_mind.py#L492) |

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

## `core/services/tool_chip_payload.py`
_Bygger data-payloaden for et tool-kald til jarvis-desk-chip'en (spec 2026-06-15)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `trim_arguments` | `(arguments=…, *, arg_value_cap=…)` | Argumenter uden interne nøgler og uden tekstvægge. | [src](../../../core/services/tool_chip_payload.py#L16) |
| function | `build_tool_capability_payload` | `(*, tool, status, arguments=…, result_text=…, arg_value_cap=…, result_cap=…, call_id=…, raw_result=…, timeout_s=…)` | — | [src](../../../core/services/tool_chip_payload.py#L36) |

## `core/services/tool_client_projection.py`
_Opt-in client projection for tool text, arguments, and known history blocks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_enabled` | `()` | — | [src](../../../core/services/tool_client_projection.py#L19) |
| function | `project_tool_result` | `(content, status)` | Return a neutral client value when result fields are unclassified. | [src](../../../core/services/tool_client_projection.py#L42) |
| function | `project_tool_arguments` | `(arguments)` | Hide unclassified arguments on client-only surfaces. | [src](../../../core/services/tool_client_projection.py#L50) |
| function | `project_visible_trace` | `(trace)` | Keep trace internals out of client streams until individually classified. | [src](../../../core/services/tool_client_projection.py#L56) |
| function | `project_historical_session` | `(session, *, session_id=…, client_catalog=…)` | Project known tool blocks on the HTTP history surface, without mutating storage. | [src](../../../core/services/tool_client_projection.py#L62) |
| function | `_opaque_history_scope` | `(session_id)` | Read the session generation and key once per projected history. | [src](../../../core/services/tool_client_projection.py#L172) |
| function | `_opaque_history_id` | `(scope, message_id)` | Bind stored IDs to the current session instance without disclosure. | [src](../../../core/services/tool_client_projection.py#L191) |
| function | `_is_timestamp` | `(value)` | — | [src](../../../core/services/tool_client_projection.py#L200) |

## `core/services/tool_concurrency.py`
_Tool-concurrency policy (harness Part C)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `concurrency_mode` | `()` | Current mode: 'off' | 'on'. Default 'off'. Env wins over config. Self-safe. | [src](../../../core/services/tool_concurrency.py#L79) |
| function | `_call_name` | `(tc)` | — | [src](../../../core/services/tool_concurrency.py#L94) |
| function | `is_parallelizable` | `(tool_calls, *, mode)` | True iff mode=='on' AND >=2 calls AND every call name is in the allowlist. | [src](../../../core/services/tool_concurrency.py#L99) |
| function | `call_is_parallel_safe` | `(tc, *, mode)` | True iff mode=='on' AND this ONE call is a known read-only tool. | [src](../../../core/services/tool_concurrency.py#L120) |
| function | `parallel_groups` | `(tool_calls, *, mode)` | Segment a round into execution groups, DSH-style. | [src](../../../core/services/tool_concurrency.py#L134) |

## `core/services/tool_contract_shadow.py`
_Skygge for skema-kontrakten — ville den have afvist noget den ikke burde?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `taellere` | `()` | — | [src](../../../core/services/tool_contract_shadow.py#L37) |
| function | `pr_vaerktoej` | `()` | — | [src](../../../core/services/tool_contract_shadow.py#L41) |
| function | `_nulstil_for_tests` | `()` | — | [src](../../../core/services/tool_contract_shadow.py#L45) |
| function | `taellere_fra_cache` | `()` | — | [src](../../../core/services/tool_contract_shadow.py#L57) |
| function | `_gem` | `()` | Deltaer, ikke totaler — se `shadow_counters` for hvorfor. | [src](../../../core/services/tool_contract_shadow.py#L69) |
| function | `live` | `()` | Eksplicit opt-in. Husets `is_enabled` er fail-open og ville taende en | [src](../../../core/services/tool_contract_shadow.py#L76) |
| function | `haandhaever` | `()` | Skal HAARDE brud faktisk afvise kaldet? | [src](../../../core/services/tool_contract_shadow.py#L87) |
| function | `observe` | `(tool_name, arguments)` | Maal ét kald. Returnerer bruddene — men afgoer intet selv. | [src](../../../core/services/tool_contract_shadow.py#L101) |

## `core/services/tool_dansk_bro.py`
_Danske udtryk for værktøjer der kun beskriver sig selv på engelsk._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `dansk_tillaeg` | `(navn)` | Danske udtryk for et værktøj, eller tom streng. | [src](../../../core/services/tool_dansk_bro.py#L253) |

## `core/services/tool_embeddings.py`
_Tool description embedding cache._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tool_embed_provider` | `()` | Hvilken embedder værktøjs-routeren bruger. Tom → nomic via Ollama. | [src](../../../core/services/tool_embeddings.py#L28) |
| function | `_embed_model_id` | `()` | Model-id i cache-nøglen — et modelskift skal invaliderer gamle vektorer. | [src](../../../core/services/tool_embeddings.py#L44) |
| function | `_embed_base` | `()` | — | [src](../../../core/services/tool_embeddings.py#L52) |
| function | `_connect` | `()` | Egen database (tool_embeddings.sqlite) — IKKE poolen, som peger på jarvis.db. | [src](../../../core/services/tool_embeddings.py#L60) |
| function | `_pack` | `(vec)` | — | [src](../../../core/services/tool_embeddings.py#L84) |
| function | `_unpack` | `(blob)` | — | [src](../../../core/services/tool_embeddings.py#L88) |
| function | `_hash_desc` | `(desc)` | — | [src](../../../core/services/tool_embeddings.py#L93) |
| function | `_openai_embedding` | `(text, *, timeout_s=…)` | Ét OpenAI-embed-kald (text-embedding-3-large). Kaster ved fejl. | [src](../../../core/services/tool_embeddings.py#L104) |
| function | `_compute_embedding` | `(text, *, timeout_s=…)` | Call the configured embedding endpoint. Override in tests. | [src](../../../core/services/tool_embeddings.py#L124) |
| function | `get_embedding` | `(name, description)` | — | [src](../../../core/services/tool_embeddings.py#L145) |
| function | `invalidate` | `(name)` | — | [src](../../../core/services/tool_embeddings.py#L165) |
| function | `_cosine` | `(a, b)` | — | [src](../../../core/services/tool_embeddings.py#L171) |
| function | `top_k_similar` | `(query, k=…, *, timeout_s=…)` | Return (tool_name, similarity) sorted desc by cosine similarity. | [src](../../../core/services/tool_embeddings.py#L182) |
| function | `_openai_embed_batch` | `(texts, *, timeout_s=…)` | Batch-embed til warmup: ét HTTP-kald pr. 256 beskrivelser. | [src](../../../core/services/tool_embeddings.py#L206) |
| function | `warmup_all` | `()` | Compute embeddings for every registered tool. Returns count computed. | [src](../../../core/services/tool_embeddings.py#L225) |
| function | `_warmup_all_openai` | `(items)` | Batch-warmup når provider=openai — 485 serielle kald ville tage minutter. | [src](../../../core/services/tool_embeddings.py#L250) |
| function | `build_tool_embeddings_surface` | `()` | Mission Control-surface: hvor mange vaerktoejer har en embedding, og hvor frisk er den? | [src](../../../core/services/tool_embeddings.py#L283) |

## `core/services/tool_execution_trace.py`
_Process-local timing and bounded live-output state for visible tool calls._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OutputDelta` | `` | — | [src](../../../core/services/tool_execution_trace.py#L21) |
| class | `BoundedOutputBuffer` | `` | Thread-safe non-blocking queue that drops oldest output under pressure. | [src](../../../core/services/tool_execution_trace.py#L29) |
| method | `BoundedOutputBuffer.__init__` | `(self, max_frames=…, max_pending_chars=…)` | — | [src](../../../core/services/tool_execution_trace.py#L32) |
| method | `BoundedOutputBuffer.put` | `(self, delta)` | — | [src](../../../core/services/tool_execution_trace.py#L41) |
| method | `BoundedOutputBuffer.drain` | `(self)` | — | [src](../../../core/services/tool_execution_trace.py#L62) |
| class | `_ExecutionBinding` | `` | — | [src](../../../core/services/tool_execution_trace.py#L71) |
| class | `_CallTrace` | `` | — | [src](../../../core/services/tool_execution_trace.py#L83) |
| function | `current_execution_scope` | `()` | Return the server-bound call identity, never requester-supplied arguments. | [src](../../../core/services/tool_execution_trace.py#L108) |
| function | `_timing_enabled` | `()` | — | [src](../../../core/services/tool_execution_trace.py#L116) |
| function | `_milliseconds` | `(start, end)` | — | [src](../../../core/services/tool_execution_trace.py#L127) |
| function | `start_call` | `(tool_use_id, *, tool, run_id, session_id=…, title=…, command=…, announced_at=…)` | — | [src](../../../core/services/tool_execution_trace.py#L133) |
| function | `_tool_source` | `(tool_name)` | — | [src](../../../core/services/tool_execution_trace.py#L171) |
| function | `_publish_job_event` | `(event_type, item, payload)` | — | [src](../../../core/services/tool_execution_trace.py#L175) |
| function | `mark_dispatch` | `(tool_use_id, *, now=…)` | — | [src](../../../core/services/tool_execution_trace.py#L190) |
| function | `mark_execution_complete` | `(tool_use_id, *, now=…)` | — | [src](../../../core/services/tool_execution_trace.py#L197) |
| function | `mark_approval_wait` | `(tool_use_id, *, now=…)` | — | [src](../../../core/services/tool_execution_trace.py#L204) |
| function | `mark_approved_dispatch` | `(tool_use_id, *, now=…)` | — | [src](../../../core/services/tool_execution_trace.py#L211) |
| function | `note_executor_timing` | `(tool_use_id, timing)` | — | [src](../../../core/services/tool_execution_trace.py#L218) |
| function | `_live_child` | `(process)` | — | [src](../../../core/services/tool_execution_trace.py#L240) |
| function | `observe_bash_execution` | `(process=…)` | Record concurrent server requests separately from proven live children. | [src](../../../core/services/tool_execution_trace.py#L251) |
| function | `_finish` | `(tool_use_id, *, status, exit_code, now, result_text=…, raw_result=…, timeout_s=…)` | — | [src](../../../core/services/tool_execution_trace.py#L303) |
| function | `surface_result` | `(tool_use_id, *, status, exit_code=…, now=…, result_text=…, raw_result=…, timeout_s=…)` | — | [src](../../../core/services/tool_execution_trace.py#L375) |
| function | `cancel_call` | `(tool_use_id, *, now=…)` | — | [src](../../../core/services/tool_execution_trace.py#L396) |
| function | `bind_execution` | `(tool_use_id, output_buffer, *, run_id=…, session_id=…, tool_name=…)` | — | [src](../../../core/services/tool_execution_trace.py#L401) |
| function | `emit_current_output` | `(stream, chunk, seq=…, truncated=…)` | — | [src](../../../core/services/tool_execution_trace.py#L425) |

## `core/services/tool_failure_surface.py`
_Turn raw tool failures into short, actionable text for visible surfaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_field` | `(raw_result, name)` | — | [src](../../../core/services/tool_failure_surface.py#L7) |
| function | `normalise_tool_failure` | `(status, result_text, raw_result, *, timeout_s=…)` | Keep existing detail, otherwise derive a concrete cause from raw output. | [src](../../../core/services/tool_failure_surface.py#L11) |

## `core/services/tool_hunt_nudge.py`
_Han leder efter et værktøj med bash — og værktøjet findes allerede._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_i_kodetraeet` | `(sti)` | Ligger stien i kodetræet? Både «docs/x.md» og «/media/.../docs/x.md». | [src](../../../core/services/tool_hunt_nudge.py#L267) |
| function | `_leverbar_fil` | `(navn, argumenter)` | Filen han lige skrev, hvis den ligner noget Bjørn skal kunne åbne. | [src](../../../core/services/tool_hunt_nudge.py#L283) |
| function | `_aftryk` | `(navn, argumenter)` | Identiteten af ét kald: værktøj + argumenter, uanset nøglerækkefølge. | [src](../../../core/services/tool_hunt_nudge.py#L310) |
| function | `_noter_gentagelse` | `(noegle, navn, argumenter)` | Hvor mange gange i træk er PRÆCIS dette kald nu set? 1 = nyt. | [src](../../../core/services/tool_hunt_nudge.py#L324) |
| function | `_gentagelses_note` | `(noegle, navn, argumenter, antal)` | Påmindelsen for denne stime, eller "". Hver tærskel fyrer én gang. | [src](../../../core/services/tool_hunt_nudge.py#L339) |
| function | `_taeller` | `(noegle, hvad)` | Tæl én forekomst af `hvad` i turen og giv det nye tal. | [src](../../../core/services/tool_hunt_nudge.py#L361) |
| function | `_taendt` | `()` | — | [src](../../../core/services/tool_hunt_nudge.py#L387) |
| function | `_afgoer_udestaaende` | `(noegle, navn)` | Kaldte han det værktøj noten pegede på? Eller gav han op på at svare? | [src](../../../core/services/tool_hunt_nudge.py#L395) |
| function | `_husk_udestaaende` | `(noegle, vaerktoej, slags)` | — | [src](../../../core/services/tool_hunt_nudge.py#L409) |
| function | `_log_svar` | `(udfald, noegle, sag)` | — | [src](../../../core/services/tool_hunt_nudge.py#L415) |
| function | `rapport` | `(*, limit=…)` | Blev noterne fulgt? Tallet bag «fortjener den her at eskalere». | [src](../../../core/services/tool_hunt_nudge.py#L428) |
| function | `_maa_sige` | `(noegle, slags)` | — | [src](../../../core/services/tool_hunt_nudge.py#L459) |
| function | `ryd_tur` | `(run_id)` | Turen er slut. Self-safe. Et ubesvaret nudge tælles som et nej. | [src](../../../core/services/tool_hunt_nudge.py#L467) |
| function | `note` | `(*, navn, argumenter, run_id=…, resultat_tekst=…)` | Noten der skal hæftes på resultatet, eller `""`. | [src](../../../core/services/tool_hunt_nudge.py#L478) |
| function | `_foerste_ukendte` | `(argumenter, svar)` | Det navn han bad om, som ikke findes. Fra argumenterne, ikke fra svaret. | [src](../../../core/services/tool_hunt_nudge.py#L590) |
| function | `_naermeste_navne` | `(gaettet, antal=…)` | De nærmeste rigtige navne — leksikalsk, ingen model. | [src](../../../core/services/tool_hunt_nudge.py#L609) |
| function | `_log` | `(vaerktoej, run_id, score, tekst)` | — | [src](../../../core/services/tool_hunt_nudge.py#L621) |
| function | `build_tool_hunt_nudge_surface` | `(*, limit=…)` | Mission Control-surface: sagde noterne noget, og tog han imod? | [src](../../../core/services/tool_hunt_nudge.py#L634) |

## `core/services/tool_intent_approval_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_tool_intent_approval_surface` | `(intent_surface, *, requested_at)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L50) |
| function | `build_sudo_approval_window_surface` | `(intent_surface, *, now=…)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L177) |
| function | `sudo_approval_window_scope_from_request` | `(request)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L224) |
| function | `sudo_approval_window_scope_from_intent` | `(intent_surface)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L232) |
| function | `sudo_approval_window_allows_request` | `(request, *, now=…)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L240) |
| function | `resolve_tool_intent_approval` | `(intent_surface, *, approval_state, approval_source, resolution_reason, resolution_message=…, session_id=…, resolved_at=…)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L300) |
| function | `build_approval_feedback_surface` | `()` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L364) |
| function | `tool_intent_approval_key` | `(intent_surface)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L373) |
| function | `_approval_reason` | `(intent_surface)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L385) |
| function | `_intent_tool_name` | `(intent_surface)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L479) |
| function | `_emit_approval_resolved_event` | `(*, intent_key, approval_state, approval_source, resolved_at, resolution_reason, resolution_message, session_id, tool_name)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L489) |
| function | `_find_verbal_resolution` | `(intent_surface, request)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L518) |
| function | `_decision_from_text` | `(content)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L555) |
| function | `_matches_intent_context` | `(content, intent_surface)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L566) |
| function | `_sudo_approval_window_scope` | `(*, capability_id, command_text, proposal_scope)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L579) |
| function | `_now` | `()` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L607) |
| function | `_normalize` | `(value)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L611) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/tool_intent_approval_runtime.py#L623) |
| function | `sweep_expired_intents` | `()` | Luk udloebne intentioner der ALDRIG blev spurgt til igen — fase 11. | [src](../../../core/services/tool_intent_approval_runtime.py#L636) |

