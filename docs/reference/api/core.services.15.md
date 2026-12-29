# `core.services.15` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/emotion_concepts.py`
_Emotion Concepts — discrete, event-driven Lag-2 emotional signals._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | Indirected for monkeypatching in tests. | [src](../../../core/services/emotion_concepts.py#L123) |
| function | `trigger_emotion_concept` | `(concept, intensity, trigger=…, source=…, lifetime_hours=…, *, min_seconds_since_last_from_same_source=…)` | Create or strengthen an active emotion concept instance. | [src](../../../core/services/emotion_concepts.py#L128) |
| function | `tick_emotion_concepts` | `(elapsed_seconds)` | Decay all active concepts proportional to elapsed time. | [src](../../../core/services/emotion_concepts.py#L215) |
| function | `drain_expired_residue` | `()` | Return accumulated residue deltas from expired concepts and reset to zero. | [src](../../../core/services/emotion_concepts.py#L250) |
| function | `get_active_emotion_concepts` | `()` | Return all active concepts above threshold, sorted by intensity descending. | [src](../../../core/services/emotion_concepts.py#L264) |
| function | `get_lag1_influence_deltas` | `()` | Compute cumulative influence on Lag-1 axes from all active concepts. | [src](../../../core/services/emotion_concepts.py#L276) |
| function | `get_bearing_push` | `()` | Return bearing push from the highest-intensity bearing-influencing concept. | [src](../../../core/services/emotion_concepts.py#L294) |
| function | `build_emotion_concept_surface` | `()` | MC surface: active concepts + influence deltas. | [src](../../../core/services/emotion_concepts.py#L309) |
| function | `_prune_if_needed` | `()` | Remove the weakest concept when over limit. Must be called under _lock. | [src](../../../core/services/emotion_concepts.py#L326) |
| function | `_persist_loop` | `()` | — | [src](../../../core/services/emotion_concepts.py#L360) |
| function | `_persist_async` | `(signal)` | Læg i kø. Fire-and-forget, men på ÉN tråd med ÉN forbindelse. | [src](../../../core/services/emotion_concepts.py#L371) |
| function | `_persist_koe_status` | `()` | Til tests og til at kigge på hvor langt bagud skrivningen er. | [src](../../../core/services/emotion_concepts.py#L390) |
| function | `_safe_persist` | `(signal)` | — | [src](../../../core/services/emotion_concepts.py#L396) |
| function | `_handle_event` | `(kind, payload)` | Map eventbus events to emotion concept triggers. | [src](../../../core/services/emotion_concepts.py#L421) |
| function | `_handle_heartbeat_tick` | `(payload)` | Map heartbeat tick outcomes to emotion concepts. | [src](../../../core/services/emotion_concepts.py#L487) |
| function | `_handle_tool_completed` | `(payload)` | Map the actual simple_tools event shape to emotion concepts. | [src](../../../core/services/emotion_concepts.py#L522) |
| function | `_listener_loop` | `(q)` | Background thread: reads from eventbus queue and dispatches events. | [src](../../../core/services/emotion_concepts.py#L553) |
| function | `register_event_listeners` | `()` | Subscribe to eventbus and start background listener thread. | [src](../../../core/services/emotion_concepts.py#L570) |
| function | `stop_event_listeners` | `()` | Stop the background listener thread. | [src](../../../core/services/emotion_concepts.py#L592) |

## `core/services/emotion_concepts_channel_triggers.py`
_Helper module for emotion concept triggers from channel messages._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `on_channel_message_appended` | `(payload)` | Fire emotion concept triggers based on user-message content. | [src](../../../core/services/emotion_concepts_channel_triggers.py#L22) |

## `core/services/emotion_concepts_positive_triggers.py`
_Positive emotion concept bridges for living runtime signals._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `on_heartbeat_quality` | `(payload)` | Trigger joy when heartbeat quality is clearly good. | [src](../../../core/services/emotion_concepts_positive_triggers.py#L13) |
| function | `on_goal_created` | `(payload)` | A new durable goal produces a small anticipation/excitement pulse. | [src](../../../core/services/emotion_concepts_positive_triggers.py#L29) |
| function | `on_goal_updated` | `(payload)` | Trigger pride when a goal is nearly done, without refiring constantly. | [src](../../../core/services/emotion_concepts_positive_triggers.py#L42) |
| function | `on_sensory_recorded` | `(record)` | Trigger wonder when a sensory memory explicitly looks novel/anomalous. | [src](../../../core/services/emotion_concepts_positive_triggers.py#L80) |
| function | `_float` | `(value)` | — | [src](../../../core/services/emotion_concepts_positive_triggers.py#L103) |

## `core/services/emotion_repair_bridge_daemon.py`
_Emotion Repair Bridge Daemon — tovejskobling mellem emotion-signaler og selvreparation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_emotion_repair_bridge_surface` | `()` | Mission Control surface for emotion-repair bridge state. | [src](../../../core/services/emotion_repair_bridge_daemon.py#L93) |
| function | `_ensure_default_patterns` | `()` | Seed DB with default repair patterns if not already present. | [src](../../../core/services/emotion_repair_bridge_daemon.py#L155) |
| function | `tick_emotion_repair_bridge` | `()` | Main tick: check emotion signals, map to repairs, execute. | [src](../../../core/services/emotion_repair_bridge_daemon.py#L175) |
| function | `_tick_emotion_repair_bridge_inner` | `()` | Inner tick logic — wrapped by tick_emotion_repair_bridge for bærekraft. | [src](../../../core/services/emotion_repair_bridge_daemon.py#L204) |
| function | `_senses_bridge_mode` | `()` | Hvornår en selvreparation er en sansning: off | first | always. | [src](../../../core/services/emotion_repair_bridge_daemon.py#L407) |
| function | `_skal_broes` | `(mode, first_of_its_kind)` | Skal denne reparation skrives til Sansernes Arkiv? | [src](../../../core/services/emotion_repair_bridge_daemon.py#L421) |
| function | `_bridge_repair_to_senses` | `(*, action_type, pattern_id, outcome, concept, error_summary=…)` | Write a sensory impression to Sansernes Arkiv when self-repair happens. | [src](../../../core/services/emotion_repair_bridge_daemon.py#L436) |
| function | `_execute_repair_action` | `(action_type, pattern_id)` | Execute a repair action by type. Can be extended. | [src](../../../core/services/emotion_repair_bridge_daemon.py#L487) |

## `core/services/emotion_tagging.py`
_Emotion tagging — capture affective context at memory-creation time._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `current_emotion_tag` | `()` | Snapshot current affective state for tagging a new memory. | [src](../../../core/services/emotion_tagging.py#L25) |
| function | `format_emotion_tag` | `(tag)` | Render a tag as a compact string for inclusion in memory text. | [src](../../../core/services/emotion_tagging.py#L53) |
| function | `_exec_capture_emotion_tag` | `(args)` | — | [src](../../../core/services/emotion_tagging.py#L69) |
| function | `build_emotion_tagging_surface` | `()` | — | [src](../../../core/services/emotion_tagging.py#L90) |
| function | `_emit_tagging_event` | `(tag, intensity)` | — | [src](../../../core/services/emotion_tagging.py#L99) |

## `core/services/emotional_chords.py`
_Emotional Chords — emergent qualities from signal combinations._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ChordDef` | `` | A chord definition — two signals that produce an emergent quality. | [src](../../../core/services/emotional_chords.py#L50) |
| class | `ActiveChord` | `` | A currently active emotional chord. | [src](../../../core/services/emotional_chords.py#L151) |
| function | `compute_active_chords` | `()` | Detect active emotional chords from current pressure state. | [src](../../../core/services/emotional_chords.py#L165) |
| function | `format_chord_for_prompt` | `(chord)` | Format a single chord for prompt injection. | [src](../../../core/services/emotional_chords.py#L226) |
| function | `get_chord_lines` | `()` | Convenience: compute all active chords and format for prompt. | [src](../../../core/services/emotional_chords.py#L236) |
| function | `_autonomy_enabled` | `()` | Check the generative autonomy killswitch. | [src](../../../core/services/emotional_chords.py#L254) |
| function | `_map_pressures_to_families` | `(dominant_pressures)` | Map active pressure vectors to their likely signal families. | [src](../../../core/services/emotional_chords.py#L265) |

## `core/services/emotional_controls.py`
_Emotional Controls — humør der GATER handlinger, ikke bare rapporteres._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `EmotionalSnapshot` | `` | Point-in-time emotional reading used for gating decisions. | [src](../../../core/services/emotional_controls.py#L54) |
| function | `_approval_denial_streak_last_hour` | `()` | Count consecutive recent approval denials as frustration proxy. | [src](../../../core/services/emotional_controls.py#L63) |
| function | `_recent_tool_errors_last_10min` | `()` | Count distinct failing tools in 10 minutes as a fatigue proxy. | [src](../../../core/services/emotional_controls.py#L92) |
| function | `read_emotional_snapshot` | `()` | Compose current emotional state from available signals. | [src](../../../core/services/emotional_controls.py#L123) |
| function | `apply_emotional_controls` | `(*, kernel_action=…, snapshot=…, risk=…)` | Transform a kernel action based on current emotional state. | [src](../../../core/services/emotional_controls.py#L166) |
| function | `build_emotional_controls_surface` | `()` | MC surface — current emotional state + what would be gated. | [src](../../../core/services/emotional_controls.py#L238) |
| function | `format_gate_message` | `(action, reason, *, tool_name=…)` | Generate a user-facing Danish message explaining the gate. | [src](../../../core/services/emotional_controls.py#L278) |

## `core/services/emotional_memory_engine.py`
_Emotional memory engine._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_classify_error` | `(error)` | Map raw error text to a coarse category for retrieval matching. | [src](../../../core/services/emotional_memory_engine.py#L29) |
| function | `_count_tool_errors` | `(error, tool_names)` | Heuristically count how many tools in a run failed. | [src](../../../core/services/emotional_memory_engine.py#L43) |
| function | `_derive_outcome_score` | `(*, status, error, tool_error_count)` | Auto-deriv outcome score from structured episode fields. | [src](../../../core/services/emotional_memory_engine.py#L65) |
| function | `_read_current_mood` | `()` | Return (mood, intensity). Raises if oscillator is unavailable. | [src](../../../core/services/emotional_memory_engine.py#L96) |
| function | `_read_current_dimensions` | `()` | Return the 5-dimension live emotional state. May raise — caller handles. | [src](../../../core/services/emotional_memory_engine.py#L102) |
| function | `_coerce_float_or_none` | `(value)` | — | [src](../../../core/services/emotional_memory_engine.py#L116) |
| function | `capture_emotional_anchor` | `(*, anchor_type, anchor_id, context_features, auto_outcome_inputs=…, source=…, notes=…)` | Snapshot affect for an anchor and persist it. | [src](../../../core/services/emotional_memory_engine.py#L125) |
| function | `prune_aged_anchors` | `()` | Delete anchors older than the aging threshold unless they are significant. | [src](../../../core/services/emotional_memory_engine.py#L220) |
| function | `find_similar_anchors` | `(*, anchor_type, context_features, limit=…, min_intensity=…, require_outcome=…)` | Find similar past anchors. Tiered: structured match first, lexical fallback. | [src](../../../core/services/emotional_memory_engine.py#L271) |
| function | `_with_parsed_context` | `(row)` | — | [src](../../../core/services/emotional_memory_engine.py#L328) |
| function | `_tier1_score` | `(anchor_type, current, candidates)` | — | [src](../../../core/services/emotional_memory_engine.py#L337) |
| function | `_tier2_lexical_score` | `(current, candidates)` | — | [src](../../../core/services/emotional_memory_engine.py#L386) |
| function | `_jaccard` | `(a, b)` | — | [src](../../../core/services/emotional_memory_engine.py#L401) |
| function | `_shingle` | `(text, *, n=…)` | Tokenize lowercased text into overlapping n-grams of words. | [src](../../../core/services/emotional_memory_engine.py#L409) |
| function | `_apply_aging_weight` | `(row)` | Multiply score by aging factor based on captured_at. | [src](../../../core/services/emotional_memory_engine.py#L417) |
| function | `build_emotional_memory_surface` | `(*, anchor_type, context_features)` | Return a bounded surface describing emotional precedent for the current context. | [src](../../../core/services/emotional_memory_engine.py#L467) |
| function | `_inactive_surface` | `()` | — | [src](../../../core/services/emotional_memory_engine.py#L559) |
| function | `_compile_directive` | `(*, match_count, mood_distribution, outcome_distribution)` | — | [src](../../../core/services/emotional_memory_engine.py#L568) |
| function | `build_emotional_memory_prompt_section` | `(*, anchor_type, context_features)` | Compact one-line section for inclusion in cognitive_frame_prompt. | [src](../../../core/services/emotional_memory_engine.py#L593) |
| function | `build_emotional_memory_overview` | `(*, limit=…)` | Mission Control overview surface. | [src](../../../core/services/emotional_memory_engine.py#L610) |

## `core/services/encryption.py`
_AES-256-GCM kryptering for bruger-data at-rest (spec §16, Lag 1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DecryptionError` | `` | Dekryptering fejlede — forkert nøgle eller manipuleret data (GCM-tag). | [src](../../../core/services/encryption.py#L23) |
| function | `encrypt` | `(plaintext, key)` | AES-256-GCM. Returnerer IV(12) || ciphertext+tag. key skal være 32 byte. | [src](../../../core/services/encryption.py#L27) |
| function | `decrypt` | `(blob, key)` | Dekryptér IV || ciphertext. Rejser DecryptionError ved forkert key/tamper. | [src](../../../core/services/encryption.py#L36) |
| function | `encrypt_file` | `(path, key)` | Krypter en fil → <path>.enc, fjern originalen. Returnér .enc-stien. | [src](../../../core/services/encryption.py#L49) |
| function | `decrypt_file` | `(enc_path, key)` | Dekryptér en .enc-fil i memory (skrives ALDRIG i klartekst til disk, §16.5). | [src](../../../core/services/encryption.py#L64) |
| function | `new_key` | `()` | Ny tilfældig 256-bit nøgle som bytearray (kan zeroes). | [src](../../../core/services/encryption.py#L70) |
| function | `zero_key` | `(key)` | Nulstil nøgle-bytes i memory (§16.3 regel 4). Best-effort i Python. | [src](../../../core/services/encryption.py#L75) |

## `core/services/end_of_run_memory_consolidation.py`
_End-of-run memory consolidation driven by the local model._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `consolidate_run_memory` | `(*, session_id=…, run_id=…, user_message=…, assistant_response=…, internal_context=…, human_user_message=…)` | — | [src](../../../core/services/end_of_run_memory_consolidation.py#L34) |
| function | `_publish_consolidation_event` | `(result, *, session_id, run_id)` | — | [src](../../../core/services/end_of_run_memory_consolidation.py#L150) |
| function | `_run_memory_consolidation_pass` | `(*, user_message, assistant_response, internal_context, current_memory, current_user, full_context)` | — | [src](../../../core/services/end_of_run_memory_consolidation.py#L176) |
| function | `_run_local_consolidation_model` | `(prompt)` | Run consolidation prompt. Primary: heartbeat target. Fallback: direct Ollama. | [src](../../../core/services/end_of_run_memory_consolidation.py#L201) |
| function | `_run_ollama_consolidation_fallback` | `(prompt)` | Direct Ollama generate call, trying available chat-capable models in order. | [src](../../../core/services/end_of_run_memory_consolidation.py#L244) |
| function | `_build_consolidation_prompt` | `(*, user_message, assistant_response, internal_context, current_memory, current_user, full_context)` | — | [src](../../../core/services/end_of_run_memory_consolidation.py#L326) |
| function | `_parse_decision` | `(raw)` | — | [src](../../../core/services/end_of_run_memory_consolidation.py#L411) |
| function | `_normalize_memory_items` | `(raw_items)` | — | [src](../../../core/services/end_of_run_memory_consolidation.py#L426) |
| function | `_persist_memory_candidates` | `(*, items, session_id, run_id)` | — | [src](../../../core/services/end_of_run_memory_consolidation.py#L474) |
| function | `_count_repeated_asks` | `(items, *, session_id)` | Tæl anmodninger (spm. 2) og rettelser (spm. 3). Returnerer antal | [src](../../../core/services/end_of_run_memory_consolidation.py#L534) |
| function | `_seen_in_another_session` | `(*, canonical_key, target, candidate_type, session_id)` | Har den SAMME konklusion været draget i en anden session før? | [src](../../../core/services/end_of_run_memory_consolidation.py#L562) |
| function | `_candidate_canonical_key` | `(item)` | — | [src](../../../core/services/end_of_run_memory_consolidation.py#L585) |
| function | `_append_daily_memory_log` | `(*, daily_memory_path, session_id, run_id, user_message, assistant_response, items)` | Append an end-of-run consolidation block to today's daily memory. | [src](../../../core/services/end_of_run_memory_consolidation.py#L596) |
| function | `_normalize_evidence` | `(value)` | Modellens bevis-ord → ét af tre niveauer. | [src](../../../core/services/end_of_run_memory_consolidation.py#L649) |
| function | `_evidence_class_for_source` | `(source)` | — | [src](../../../core/services/end_of_run_memory_consolidation.py#L676) |
| function | `_normalize_line` | `(value)` | — | [src](../../../core/services/end_of_run_memory_consolidation.py#L680) |
| function | `_normalize_sentence` | `(value)` | — | [src](../../../core/services/end_of_run_memory_consolidation.py#L696) |
| function | `_normalize_confidence` | `(value)` | — | [src](../../../core/services/end_of_run_memory_consolidation.py#L703) |
| function | `_summary_from_line` | `(line)` | — | [src](../../../core/services/end_of_run_memory_consolidation.py#L710) |
| function | `_daily_excerpt` | `(value, *, limit)` | — | [src](../../../core/services/end_of_run_memory_consolidation.py#L717) |
| function | `build_end_of_run_memory_consolidation_surface` | `()` | Mission Control-surface: hvad blev gemt ved run-slut? | [src](../../../core/services/end_of_run_memory_consolidation.py#L727) |

## `core/services/endpoint_usage_store.py`
_API-endpoint forbrugs-statistik (parallel til tool_usage_store). Centralen holder styr på_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure` | `(conn)` | — | [src](../../../core/services/endpoint_usage_store.py#L22) |
| function | `record_request` | `(method, path, status_code=…)` | UPSERT-increment for ét request. Best-effort, hot-path-sikker. path = rute-TEMPLATE | [src](../../../core/services/endpoint_usage_store.py#L35) |
| function | `store_registered_routes` | `(routes)` | Snapshot af registrerede (method, path)-ruter ved api-start → shared_cache, så dead- | [src](../../../core/services/endpoint_usage_store.py#L63) |
| function | `_registered` | `()` | — | [src](../../../core/services/endpoint_usage_store.py#L74) |
| function | `usage_stats` | `()` | — | [src](../../../core/services/endpoint_usage_store.py#L83) |
| function | `_bucket_for` | `(count)` | — | [src](../../../core/services/endpoint_usage_store.py#L101) |
| function | `usage_buckets` | `()` | Klassificér endpoints most/often/sometimes/rare/never. Registrerede-men-aldrig-kaldte | [src](../../../core/services/endpoint_usage_store.py#L108) |
| function | `dead_endpoints` | `()` | Registrerede endpoints der ALDRIG er kaldt. Kandidater til oprydning / smartere design. | [src](../../../core/services/endpoint_usage_store.py#L121) |
| function | `observe_stats` | `()` | Periodisk (cadence): central.observe forbrugs-summary + flag antal døde endpoints. | [src](../../../core/services/endpoint_usage_store.py#L129) |

## `core/services/env_block.py`
_Hvor står jeg, og hvordan ser træet ud? — miljø-blok pr. tur._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `is_enabled` | `()` | — | [src](../../../core/services/env_block.py#L48) |
| function | `_git` | `(cwd, *args)` | Tidsbegrænset git-kald. None ved ENHVER fejl. | [src](../../../core/services/env_block.py#L56) |
| function | `collect_env` | `(cwd=…)` | Saml miljøet. Alle felter er strenge; tomme når de ikke kunne læses. | [src](../../../core/services/env_block.py#L68) |
| function | `_husk_vist_hash` | `(kort_hash)` | — | [src](../../../core/services/env_block.py#L99) |
| function | `vist_hash` | `()` | Den commit-hash vi selv har vist ham i env-blokken. Tom hvis ingen. | [src](../../../core/services/env_block.py#L109) |
| function | `render_env_block` | `(cwd=…)` | Én kort blok til halen. Tom streng når slukket eller intet kunne læses. | [src](../../../core/services/env_block.py#L118) |
| function | `_workspace_rod` | `()` | Den ABSOLUTTE sti til den aktuelle brugers workspace. | [src](../../../core/services/env_block.py#L141) |

## `core/services/epistemic_pragmatic.py`
_Epistemic/Pragmatic Balance — action-mode modulation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ActionMode` | `` | Current epistemic/pragmatic balance. | [src](../../../core/services/epistemic_pragmatic.py#L42) |
| function | `compute_epistemic_pragmatic` | `()` | Compute current epistemic/pragmatic balance. | [src](../../../core/services/epistemic_pragmatic.py#L73) |
| function | `_mode_from_confidence` | `(confidence)` | Fallback: determine mode from confidence alone (no pressures). | [src](../../../core/services/epistemic_pragmatic.py#L199) |
| function | `get_mode_line` | `()` | Convenience: compute mode and return prompt-ready string. | [src](../../../core/services/epistemic_pragmatic.py#L227) |
| function | `get_mode_detail` | `()` | Return full mode state for MC transparency. | [src](../../../core/services/epistemic_pragmatic.py#L239) |
| function | `_autonomy_enabled` | `()` | Check the generative autonomy killswitch. | [src](../../../core/services/epistemic_pragmatic.py#L257) |

## `core/services/epistemic_runtime_state.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_epistemic_runtime_state_surface` | `()` | — | [src](../../../core/services/epistemic_runtime_state.py#L10) |
| function | `_build_epistemic_runtime_state_surface_uncached` | `()` | — | [src](../../../core/services/epistemic_runtime_state.py#L18) |
| function | `build_epistemic_runtime_state_from_sources` | `(*, conflict_trace, deception_guard, affective_meta_state, embodied_state, loop_runtime, emergent_signal, quiet_initiative)` | — | [src](../../../core/services/epistemic_runtime_state.py#L30) |
| function | `build_epistemic_runtime_prompt_section` | `(surface=…)` | — | [src](../../../core/services/epistemic_runtime_state.py#L185) |
| function | `_derive_wrongness_state` | `(*, conflict_trace, deception_guard, affective_meta_state, embodied_state, loop_summary, quiet_initiative)` | — | [src](../../../core/services/epistemic_runtime_state.py#L216) |
| function | `_derive_regret_signal` | `(*, wrongness_state, counterfactual_mode, deception_guard, conflict_trace)` | — | [src](../../../core/services/epistemic_runtime_state.py#L251) |
| function | `_derive_counterfactual_mode` | `(*, conflict_trace, deception_guard, quiet_initiative, loop_summary)` | — | [src](../../../core/services/epistemic_runtime_state.py#L268) |
| function | `_derive_confidence` | `(*, wrongness_state, contributors)` | — | [src](../../../core/services/epistemic_runtime_state.py#L286) |
| function | `_derive_counterfactual_hint` | `(*, counterfactual_mode, conflict_trace, deception_guard, quiet_initiative)` | — | [src](../../../core/services/epistemic_runtime_state.py#L294) |
| function | `_guidance_for_state` | `(*, wrongness_state, regret_signal, counterfactual_mode, counterfactual_hint)` | — | [src](../../../core/services/epistemic_runtime_state.py#L314) |
| function | `_safe_conflict_trace` | `()` | — | [src](../../../core/services/epistemic_runtime_state.py#L334) |
| function | `_safe_deception_guard` | `()` | — | [src](../../../core/services/epistemic_runtime_state.py#L340) |
| function | `_safe_affective_meta_state` | `()` | — | [src](../../../core/services/epistemic_runtime_state.py#L346) |
| function | `_safe_embodied_state` | `()` | — | [src](../../../core/services/epistemic_runtime_state.py#L352) |
| function | `_safe_loop_runtime` | `()` | — | [src](../../../core/services/epistemic_runtime_state.py#L358) |
| function | `_safe_emergent_signal` | `()` | — | [src](../../../core/services/epistemic_runtime_state.py#L364) |
| function | `_safe_quiet_initiative` | `()` | — | [src](../../../core/services/epistemic_runtime_state.py#L372) |

## `core/services/epistemics.py`
_Epistemics — 5-lags videns-klarhed._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/epistemics.py#L68) |
| function | `_tokens` | `(text)` | — | [src](../../../core/services/epistemics.py#L72) |
| function | `_is_related` | `(a, b)` | — | [src](../../../core/services/epistemics.py#L76) |
| function | `_ensure_tables` | `()` | — | [src](../../../core/services/epistemics.py#L83) |
| function | `classify_claim` | `(*, repeated_success, variance, has_gut_signal, missing_artifact, contradicted)` | Klassificér claim til et af de 5 lag baseret på evidens + kontekst. | [src](../../../core/services/epistemics.py#L127) |
| function | `_infer_repeated_success` | `(claim, limit=…)` | Tæl tidligere relaterede claims med outcome_status=success. | [src](../../../core/services/epistemics.py#L149) |
| function | `reconcile_claim` | `(*, outcome)` | Reconcile a claim against its outcome. Persists claim at the right layer. | [src](../../../core/services/epistemics.py#L167) |
| function | `count_relevant_wrongness` | `(*, claim, domain=…)` | Tæl tidligere wrongness-entries relateret til claim. | [src](../../../core/services/epistemics.py#L257) |
| function | `_infer_stance_layer` | `(confidence)` | — | [src](../../../core/services/epistemics.py#L280) |
| function | `_should_add_stance` | `(text, confidence, is_recommendation)` | — | [src](../../../core/services/epistemics.py#L290) |
| function | `looks_like_recommendation` | `(text)` | — | [src](../../../core/services/epistemics.py#L301) |
| function | `apply_response_stance` | `(*, text, domain=…, confidence=…, is_recommendation=…, lang=…)` | Add epistemic stance prefix ("Jeg tror...") if warranted, and | [src](../../../core/services/epistemics.py#L305) |
| function | `list_claims` | `(*, layer=…, domain=…, limit=…)` | — | [src](../../../core/services/epistemics.py#L351) |
| function | `list_wrongness` | `(*, domain=…, limit=…)` | — | [src](../../../core/services/epistemics.py#L374) |
| function | `build_epistemics_surface` | `()` | MC surface — show layer distribution + recent wrongness. | [src](../../../core/services/epistemics.py#L393) |

## `core/services/error_healers.py`
_HEALER-REGISTRET (Canonical Error System, Fase 1) — det eneste ægte NYE backend-stykke._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `HealingOutcome` | `` | — | [src](../../../core/services/error_healers.py#L52) |
| class | `HealingResult` | `` | Struktureret svar fra en heal(). `detail` er menneske-læsbar (til nerve/incident). | [src](../../../core/services/error_healers.py#L61) |
| method | `HealingResult.__bool__` | `(self)` | — | [src](../../../core/services/error_healers.py#L68) |
| function | `_flag_on` | `(name, *, default=…)` | Læs et healer-flag fra shared_cache. Default OFF (healers tændes eksplicit). | [src](../../../core/services/error_healers.py#L78) |
| function | `set_healer_flag` | `(name, enabled)` | Tænd/sluk et healer-flag live (til Bjørn/MC). Self-safe. | [src](../../../core/services/error_healers.py#L93) |
| function | `healers_enabled` | `()` | Er HELE registret tændt? Default OFF — dispatcher shadow'er indtil Bjørn tænder. | [src](../../../core/services/error_healers.py#L110) |
| class | `_AttemptState` | `` | — | [src](../../../core/services/error_healers.py#L119) |
| class | `_AttemptLedger` | `` | In-memory tæller + cooldown pr. (kind, origin). Nulstilles ved proces-genstart | [src](../../../core/services/error_healers.py#L124) |
| method | `_AttemptLedger.__init__` | `(self)` | — | [src](../../../core/services/error_healers.py#L128) |
| method | `_AttemptLedger._key` | `(self, kind, origin)` | — | [src](../../../core/services/error_healers.py#L132) |
| method | `_AttemptLedger.in_cooldown` | `(self, kind, origin, cooldown_seconds)` | — | [src](../../../core/services/error_healers.py#L135) |
| method | `_AttemptLedger.attempts` | `(self, kind, origin)` | — | [src](../../../core/services/error_healers.py#L142) |
| method | `_AttemptLedger.record_attempt` | `(self, kind, origin)` | Registrér ét forsøg (nu). Returnér ny total. | [src](../../../core/services/error_healers.py#L147) |
| method | `_AttemptLedger.reset` | `(self, kind, origin)` | Nulstil ved SUCCESS — tilstanden er helbredt, tælleren skal ikke hænge. | [src](../../../core/services/error_healers.py#L157) |
| method | `_AttemptLedger.snapshot` | `(self)` | — | [src](../../../core/services/error_healers.py#L162) |
| class | `ErrorHealer` | `` | Base for alle healers. Underklasser overrider `_do_heal(...)`. | [src](../../../core/services/error_healers.py#L174) |
| method | `ErrorHealer._may_execute_destructive` | `(self, ctx)` | Returnér (må_eksekvere, grund). To betingelser SKAL begge være opfyldt: | [src](../../../core/services/error_healers.py#L193) |
| method | `ErrorHealer._plan` | `(self, ctx)` | Menneske-læsbar beskrivelse af hvad healeren VILLE gøre (til shadow-log). | [src](../../../core/services/error_healers.py#L221) |
| method | `ErrorHealer._do_heal` | `(self, ctx)` | Den faktiske helbredelse. Kaldes KUN når løkke-værn er passeret. | [src](../../../core/services/error_healers.py#L225) |
| method | `ErrorHealer.heal` | `(self, ctx)` | — | [src](../../../core/services/error_healers.py#L231) |
| class | `CircuitResetHealer` | `` | central.circuit_open → LIVE + SIKKER. Nulstiller den in-memory CircuitBreaker for | [src](../../../core/services/error_healers.py#L257) |
| method | `CircuitResetHealer._plan` | `(self, ctx)` | — | [src](../../../core/services/error_healers.py#L267) |
| method | `CircuitResetHealer._do_heal` | `(self, ctx)` | — | [src](../../../core/services/error_healers.py#L270) |
| class | `DaemonRestartHealer` | `` | central.daemon_dead → DESTRUKTIV, SHADOW-FIRST. `sudo systemctl restart jarvis-<unit>` | [src](../../../core/services/error_healers.py#L285) |
| method | `DaemonRestartHealer._unit` | `(self, ctx)` | — | [src](../../../core/services/error_healers.py#L300) |
| method | `DaemonRestartHealer._plan` | `(self, ctx)` | — | [src](../../../core/services/error_healers.py#L307) |
| method | `DaemonRestartHealer._do_heal` | `(self, ctx)` | — | [src](../../../core/services/error_healers.py#L311) |
| class | `SyslogRestartHealer` | `` | infra.syslogd_dead → DESTRUKTIV, SHADOW-FIRST. VIGTIGT: der findes INTET eksisterende | [src](../../../core/services/error_healers.py#L334) |
| method | `SyslogRestartHealer._plan` | `(self, ctx)` | — | [src](../../../core/services/error_healers.py#L347) |
| method | `SyslogRestartHealer._do_heal` | `(self, ctx)` | — | [src](../../../core/services/error_healers.py#L351) |
| class | `DelegatedHealer` | `` | In-band kinds (provider.unavailable, model.rate_limited, network.timeout, tool.timeout). | [src](../../../core/services/error_healers.py#L372) |
| method | `DelegatedHealer.__init__` | `(self, kind)` | — | [src](../../../core/services/error_healers.py#L384) |
| method | `DelegatedHealer._plan` | `(self, ctx)` | — | [src](../../../core/services/error_healers.py#L387) |
| method | `DelegatedHealer._do_heal` | `(self, ctx)` | — | [src](../../../core/services/error_healers.py#L390) |
| function | `register_healer` | `(healer)` | Registrér en healer på dens `kind`. Self-safe (ignorér healer uden kind). | [src](../../../core/services/error_healers.py#L401) |
| function | `_register_defaults` | `()` | — | [src](../../../core/services/error_healers.py#L410) |
| function | `_observe_heal` | `(kind, origin, run_id, result, *, global_off)` | Registrér healing-udfaldet som nerve `heal/<kind>`. Self-safe. | [src](../../../core/services/error_healers.py#L434) |
| function | `_resolve_incident_for` | `(kind, origin)` | Ved SUCCESS: luk stående incidents for healing-nerven. Self-safe. | [src](../../../core/services/error_healers.py#L455) |
| function | `_escalate_incident_for` | `(kind, origin, run_id, detail)` | Ved ESCALATE: bump/opret en incident så det bliver menneske-synligt. Self-safe. | [src](../../../core/services/error_healers.py#L464) |
| function | `heal_error` | `(kind, *, origin=…, run_id=…, detail=…, **ctx_extra)` | Dispatcher — slå healer op på `kind` og forsøg helbredelse. ALDRIG raise. | [src](../../../core/services/error_healers.py#L478) |
| function | `build_healer_surface` | `()` | Læsbar tilstand til Mission Control: hvilke healers findes, deres mode/flag, og | [src](../../../core/services/error_healers.py#L523) |
| function | `_reset_for_tests` | `()` | Nulstil bogholderi + gen-registrér defaults (til tests). Self-safe. | [src](../../../core/services/error_healers.py#L550) |

## `core/services/event_gate.py`
_Shared non-LLM event-gate for generative daemons (Fase 2 Lag 5/7)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `event_driven_enabled` | `()` | True when the event-driven-daemons mode is switched on in runtime-state. | [src](../../../core/services/event_gate.py#L31) |
| function | `_resolve_min_delta` | `(default)` | Runtime-tunable threshold. Falls back to ``default`` when unset/broken. | [src](../../../core/services/event_gate.py#L44) |
| function | `should_generative_fire` | `(daemon_name, signals, *, min_delta=…, now=…)` | Decide whether ``daemon_name``'s LLM should fire this tick. | [src](../../../core/services/event_gate.py#L58) |

## `core/services/event_trigger_shadow.py`
_core/services/event_trigger_shadow.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_mode` | `()` | Governance-mode (off|shadow|on) fra grund-dommerens flag. Self-safe. | [src](../../../core/services/event_trigger_shadow.py#L70) |
| function | `_gather_signals` | `()` | Saml de flydende signaler som en dict[str,float] (0..1) — GENBRUG af de | [src](../../../core/services/event_trigger_shadow.py#L79) |
| function | `_consult_guards` | `()` | Læs (read-only) hvad dispatch-værnene VILLE sige lige nu. Self-safe. | [src](../../../core/services/event_trigger_shadow.py#L99) |
| function | `_record` | `(value, meta)` | — | [src](../../../core/services/event_trigger_shadow.py#L118) |
| function | `_persist_durable` | `(sample)` | Append ét telemetri-sample til den durable ring-buffer i runtime-state | [src](../../../core/services/event_trigger_shadow.py#L126) |
| function | `recent_shadow_samples` | `(limit=…)` | Læs de seneste durable shadow-samples (for θ-kalibrering). Nyeste sidst. | [src](../../../core/services/event_trigger_shadow.py#L143) |
| function | `tick_event_trigger_shadow` | `(signals=…, *, now=…)` | Ét shadow-tick: saml signaler → evaluér den rene delta-trigger → konsultér | [src](../../../core/services/event_trigger_shadow.py#L162) |

## `core/services/eventbus_central_bridge.py`
_core/services/eventbus_central_bridge.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_get_last_seen` | `()` | — | [src](../../../core/services/eventbus_central_bridge.py#L577) |
| function | `_set_last_seen` | `(event_id)` | — | [src](../../../core/services/eventbus_central_bridge.py#L589) |
| function | `_current_max_id` | `()` | — | [src](../../../core/services/eventbus_central_bridge.py#L596) |
| function | `_observe_one` | `(cluster, nerve, ev)` | Meld ét event til Centralen (metadata-only) + registrér i per-nerve tidsserie. | [src](../../../core/services/eventbus_central_bridge.py#L606) |
| function | `_observe_private` | `(cluster, nerve, ev)` | EGRESS-FRI observe af privat inner-life-event (§24.4 keystone) via den KANONISKE sink- | [src](../../../core/services/eventbus_central_bridge.py#L635) |
| function | `_observe_failure_summary` | `(count)` | Meld observe-fejl som en synlig nerve — ALDRIG stille sluge (§24.3). | [src](../../../core/services/eventbus_central_bridge.py#L648) |
| function | `_observe_skipped_families` | `(skipped_families)` | Rådets fund #3: gør UROUTEDE event-families selv-opdagende i stedet for at tælle dem i én | [src](../../../core/services/eventbus_central_bridge.py#L662) |
| function | `run_bridge_tick` | `(*, trigger=…, last_visible_at=…)` | Ét poll-tick: læs nye events siden last_seen_id, router hvidlistede → observe. | [src](../../../core/services/eventbus_central_bridge.py#L687) |
| function | `register_bridge_producer` | `()` | Registrér broen som cadence-producer (poll ~hvert 30s). Observe-only → ingen | [src](../../../core/services/eventbus_central_bridge.py#L776) |

## `core/services/events_retention.py`
_Events-table retention — bound the unbounded ``events`` telemetry table._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_retention_days` | `()` | — | [src](../../../core/services/events_retention.py#L24) |
| function | `prune_old_events` | `(*, max_age_days=…, max_delete=…, batch_size=…)` | Delete events older than ``max_age_days`` in batches. Returns {"deleted": N}. | [src](../../../core/services/events_retention.py#L33) |
| function | `prune_table_by_age` | `(table, ts_column, *, max_age_days, max_delete=…, batch_size=…)` | Delete rows from ``table`` where ``ts_column`` < cutoff, in small capped | [src](../../../core/services/events_retention.py#L50) |
| function | `prune_stale_contract_candidates` | `()` | Type-bevidst alders-pruning af ``runtime_contract_candidates``. | [src](../../../core/services/events_retention.py#L217) |
| function | `prune_telemetry_tables` | `()` | Age-prune the safe telemetry tables. Self-safe. Returns per-table deleted counts. | [src](../../../core/services/events_retention.py#L258) |
| function | `prune_versioned_table` | `(table, version_col, *, keep_latest, max_delete=…, batch_size=…)` | Delete all but the newest ``keep_latest`` versions from a versioned snapshot | [src](../../../core/services/events_retention.py#L308) |
| function | `prune_versioned_tables` | `()` | Keep-latest-N prune the versioned cognitive snapshot tables. Self-safe. | [src](../../../core/services/events_retention.py#L354) |

## `core/services/execution_budget.py`
_Levende execution-budget — Fase 4._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_oploes_vaerktoej` | `(tool_name, arguments=…)` | Opløs det egentlige værktøj og dets argumenter — inkl. `call_loaded_tool`. | [src](../../../core/services/execution_budget.py#L85) |
| function | `effektklasse` | `(tool_name, arguments=…)` | Genbrug den eksisterende effektklassifikation fra `execution_outcome`. | [src](../../../core/services/execution_budget.py#L136) |
| function | `er_laesende` | `(effect_class)` | Kun eksplicit og beviseligt `read_only` — alt andet behandles som skrivende. | [src](../../../core/services/execution_budget.py#L154) |
| function | `er_praesentation` | `(effect_class)` | Præsentation: en visning bygges, ikke en tilstand. | [src](../../../core/services/execution_budget.py#L159) |
| function | `haandhaever_idempotens` | `(tool_name)` | True kun naar den udfoerende tjeneste beviseligt haandhaever noeglen selv. | [src](../../../core/services/execution_budget.py#L185) |
| function | `byg_operationsnoegle` | `(tool_name, arguments=…, *, owner=…, workspace=…, target=…, session_id=…, mandate=…, tool_scope=…)` | Byg en afgrænset logisk operationsnøgle der overlever `round_key`. | [src](../../../core/services/execution_budget.py#L194) |
| class | `RundeFindes` | `` | Runden er allerede åbnet. Nulstilling kræver ``genaabn_runde``. | [src](../../../core/services/execution_budget.py#L251) |
| class | `Graenser` | `` | De adskilte budget-akser: pr. run, pr. runde, concurrency, forsøg, tid og fælles/ancestor. | [src](../../../core/services/execution_budget.py#L256) |
| method | `Graenser.med_adaptiv` | `(self, *, max_dispatched=…, max_concurrent=…, max_dispatched_per_round=…)` | Centralens justering. Kan kun SÆNKE — aldrig hæve over ejerens loft. | [src](../../../core/services/execution_budget.py#L282) |
| function | `_utilgaengelige_graenser` | `(grund)` | — | [src](../../../core/services/execution_budget.py#L307) |
| function | `haarde_graenser` | `()` | Ejerens grænser. Læses fra runtime-state, så de kan sættes uden deploy. | [src](../../../core/services/execution_budget.py#L322) |
| function | `autonom_justering` | `()` | Centralens eksisterende autonome budget som (kald, concurrency). | [src](../../../core/services/execution_budget.py#L391) |
| function | `_ensure` | `(conn)` | — | [src](../../../core/services/execution_budget.py#L411) |
| function | `_conn` | `()` | — | [src](../../../core/services/execution_budget.py#L512) |
| function | `_min_positiv` | `(*vaerdier)` | Mindste positive loft (0 = ubegrænset). | [src](../../../core/services/execution_budget.py#L521) |
| function | `_ensure_run_row` | `(conn, run_id, *, g, adaptiv=…, parent_run_id=…, shared_budget_id=…, shared_loft=…)` | Opret per-run-række hvis den ikke findes. Nulstiller aldrig `aabnet_at` eller `reserved`. | [src](../../../core/services/execution_budget.py#L527) |
| function | `_ancestor_keys` | `(conn, run_id)` | Find særskilte ancestor/shared budget-rækker for et run (cyklus-sikret). | [src](../../../core/services/execution_budget.py#L579) |
| function | `aabn_runde` | `(run_id, round_key, *, bestilt, adaptiv=…, round_loft=…, parent_run_id=…, shared_budget_id=…, shared_loft=…)` | Åbn rundens ledger og sikre run-ledgeren. Kaster ``RundeFindes`` hvis runden allerede findes. | [src](../../../core/services/execution_budget.py#L606) |
| function | `genaabn_runde` | `(run_id, round_key)` | Genåbn en runde der allerede findes — EKSPLICIT, og den logger det. | [src](../../../core/services/execution_budget.py#L658) |
| function | `reserver` | `(run_id, round_key, call_id, *, operation_key=…, effect_class=…, operation_scope=…, idempotency_key=…, tool_name=…)` | Reservér dispatch-plads for ÉT bestemt kald — atomisk og identitetsbaseret. | [src](../../../core/services/execution_budget.py#L684) |
| function | `noter_dispatch` | `(run_id, round_key, call_id)` | Bogfør at kaldet FAKTISK blev sendt afsted. Idempotent pr. call_id. | [src](../../../core/services/execution_budget.py#L978) |
| function | `afregnings_udfald_for_status` | `(status)` | Oversæt en værktøjsstatus til et udfald `afregn` accepterer. | [src](../../../core/services/execution_budget.py#L1104) |
| function | `_opdater_settled_taellere` | `(conn, run_id, round_key, forbrugt_ms=…)` | Tæl `settled` op i runde-, run- og ancestor-ledgere i en åben transaktion. | [src](../../../core/services/execution_budget.py#L1117) |
| function | `noter_ukendt_udfald` | `(run_id, round_key, call_id, *, grund=…, receipt=…, tilstand=…, forbrugt_ms=…)` | Persistér en af de fire durable udfalds-/afbrydelsestilstande (eller `partial`). | [src](../../../core/services/execution_budget.py#L1138) |
| function | `afregn` | `(run_id, round_key, *, call_id, udfald, forbrugt_ms=…, receipt=…)` | Afregn ÉT kald — identitetsbaseret, idempotent og med `settled <= dispatched`. | [src](../../../core/services/execution_budget.py#L1208) |
| function | `operation_tilstand` | `(run_id, *, call_id=…, operation_key=…)` | Læs operationens tilstand på tværs af runder i samme run. | [src](../../../core/services/execution_budget.py#L1262) |
| function | `valider_tool_completed_receipt` | `(call_id, operation_key, *, run_id=…)` | Validate an exact receipt in the existing durable event source. | [src](../../../core/services/execution_budget.py#L1321) |
| function | `tilstand` | `(run_id, round_key)` | De fire tællere + de to lofter, som de faktisk står i ledgeren. | [src](../../../core/services/execution_budget.py#L1338) |
| function | `run_tilstand` | `(run_id)` | Run-niveauets samlede tællere og lofter på tværs af alle runder. | [src](../../../core/services/execution_budget.py#L1362) |
| function | `resterende` | `(run_id, round_key)` | Hvor mange kald der stadig må reserveres — strammeste af per-round, per-run og ancestor/shared. | [src](../../../core/services/execution_budget.py#L1389) |
| function | `noter_admitted` | `(run_id, round_key, antal)` | Bogfør hvor mange kald admissionen slap igennem med. | [src](../../../core/services/execution_budget.py#L1455) |

## `core/services/execution_budget_projection.py`
_ExecutionBudgetProjection — kompakt, flag-styret budget-awareness (fase 2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `awareness_enabled` | `()` | True kun ved eksplicit tilvalg ('on'/'1'/'true'/'yes'). Default OFF. | [src](../../../core/services/execution_budget_projection.py#L44) |
| function | `_round_key_for` | `(run_id, round_index)` | Ledgerens runde-nøgle for den runde noten sendes i. | [src](../../../core/services/execution_budget_projection.py#L61) |
| function | `build_projection` | `(*, run_id, round_key, round_index, max_rounds)` | Ét read-only snapshot mellem modelrunder. Kaster aldrig — fejl giver tomme felter. | [src](../../../core/services/execution_budget_projection.py#L72) |
| function | `_knap` | `(proj)` | — | [src](../../../core/services/execution_budget_projection.py#L127) |
| function | `format_note` | `(proj)` | Kompakt, dansk note — én linje tal, og knapheds-politikken kun når det gælder. | [src](../../../core/services/execution_budget_projection.py#L134) |
| function | `_signatur` | `(proj)` | — | [src](../../../core/services/execution_budget_projection.py#L153) |
| function | `note_for_round` | `(*, run_id, round_index, max_rounds)` | Noten til denne runde, eller "" når flaget er off eller tallene er uændrede. | [src](../../../core/services/execution_budget_projection.py#L164) |

## `core/services/execution_limits.py`
_Describe native execution waves without promising a fixed round size._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `max_calls_per_wave` | `()` | Return the native wave capacity when the execution budget is readable. | [src](../../../core/services/execution_limits.py#L13) |
| function | `round_limit_sentence` | `()` | Describe native scheduling without imposing a second cap on the model. | [src](../../../core/services/execution_limits.py#L28) |
| function | `round_limit_short` | `()` | Compact scheduling guidance for chat mode. | [src](../../../core/services/execution_limits.py#L37) |

## `core/services/execution_outcome.py`
_De fem udfald et værktøjskald kan ende i — og hvad man må gøre ved hvert._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Evidens` | `` | Hvad vi FAKTISK ved om kaldets virkning — ikke hvad status-strengen antyder. | [src](../../../core/services/execution_outcome.py#L75) |
| class | `Udfald` | `` | — | [src](../../../core/services/execution_outcome.py#L104) |
| function | `_kommando_er_læsende` | `(kommando)` | Er HELE kommandoen beviseligt en læsning? Konservativ: tvivl = nej. | [src](../../../core/services/execution_outcome.py#L194) |
| function | `_effekt` | `(tool_name, arguments=…)` | Værktøjets effekt-klasse — udledt af kontrakt og argumenter. | [src](../../../core/services/execution_outcome.py#L214) |
| function | `_er_beviseligt_uskadeligt` | `(tool_name, arguments=…)` | Kun `read_only` — og kun når den er ERKLÆRET eller argument-bevist. | [src](../../../core/services/execution_outcome.py#L240) |
| function | `klassificér` | `(*, tool_name, status, dispatched, client_reported_error=…, arguments=…, evidens=…)` | Oversæt en rå eksekveringsstatus til en af de fem tilstande. | [src](../../../core/services/execution_outcome.py#L245) |
| function | `maa_gentages_automatisk` | `(udfald, *, tool_name)` | Kan dette udfald gentages uden at et menneske ser på VIRKNINGEN? | [src](../../../core/services/execution_outcome.py#L371) |
| function | `beskriv` | `(udfald)` | Én linje til modellen — hvad skete der, og hvad må jeg gøre. | [src](../../../core/services/execution_outcome.py#L413) |

## `core/services/execution_receipt_context.py`
_Runtime-owned binding carried from execution-ledger to ``tool.completed``._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `stamp_receipt_context` | `(arguments, *, call_id, operation_key, owner, workspace, execution_target, mandate, run_id, round_key)` | Return a copy carrying the exact authorized execution binding. | [src](../../../core/services/execution_receipt_context.py#L13) |

## `core/services/execution_receipts.py`
_Validation helpers for receipts stored in the existing event source._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `validate_tool_completed_receipt` | `(connect, call_id, operation_key, *, run_id=…)` | Return the one event bound to the exact call and logical operation. | [src](../../../core/services/execution_receipts.py#L15) |
| function | `validate_dispatched_completed_receipt` | `(connect, call_id, operation_key, *, run_id, tool_name=…)` | Return the one ``tool.completed`` event proving a dispatched call finished. | [src](../../../core/services/execution_receipts.py#L86) |
| function | `parse_scope` | `(raw_scope)` | Parse a ledger operation scope without inventing missing authority. | [src](../../../core/services/execution_receipts.py#L198) |
| function | `same_authority` | `(left, right)` | Owner/workspace/world/mandate must all be explicit and identical. | [src](../../../core/services/execution_receipts.py#L209) |

## `core/services/execution_reconciliation.py`
_Authorized reconciliation for execution-ledger operations._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ReconciliationEvidens` | `` | Explicit target, verifier receipt, conclusion, and policy evidence. | [src](../../../core/services/execution_reconciliation.py#L27) |
| function | `_publish_reconciled_event` | `(*, run_id, operation_key, call_id, receipt_id, verified_by, fra_tilstand, til_tilstand, settled)` | Best-effort notification to Mission Control/lineage; never a proof source. | [src](../../../core/services/execution_reconciliation.py#L87) |
| function | `_ensure_transitions` | `(conn)` | Create the append-only transition history if it is absent. | [src](../../../core/services/execution_reconciliation.py#L117) |
| function | `reconciliation_historik` | `(run_id, operation_key=…)` | Return append-only reconciliation transitions for Mission Control. | [src](../../../core/services/execution_reconciliation.py#L138) |
| function | `_evidence_values` | `(evidens, ny_tilstand)` | — | [src](../../../core/services/execution_reconciliation.py#L169) |
| function | `_validate_request` | `(operation_key, values)` | — | [src](../../../core/services/execution_reconciliation.py#L197) |
| function | `afklar_operation` | `(run_id, operation_key, *, evidens, ny_tilstand=…)` | Reconcile one unresolved call from an explicitly authorized verifier. | [src](../../../core/services/execution_reconciliation.py#L226) |
| function | `_valider_dispatched_evidens` | `(connect, *, run_id, operation_key, call_id, target_scope_raw, tool_name, requested_conclusion=…)` | Validate durable ``tool.completed`` evidence for one dispatched call. | [src](../../../core/services/execution_reconciliation.py#L378) |
| function | `afklar_dispatched_operation` | `(run_id, operation_key, *, call_id, verified_by, konklusion=…, detalje=…)` | Evidence-gated settlement/abandon path for ONE hanging ``dispatched`` call. | [src](../../../core/services/execution_reconciliation.py#L427) |
| function | `_extract_reconciliation_evidence` | `(raw_result)` | Return structured ``reconciliation_evidence`` from a tool result, if any. | [src](../../../core/services/execution_reconciliation.py#L565) |
| function | `anvend_verifier_reconciliation` | `(run_id, verifier_call_id, verifier_operation_key, raw_result, *, verified_by=…)` | Production hook: apply verifier ``reconciliation_evidence`` via :func:`afklar_operation`. | [src](../../../core/services/execution_reconciliation.py#L591) |
| function | `_index_tool_completed_events` | `(conn, run_ids, dispatched_keys)` | Single-pass index over ``tool.completed`` events for the candidate batch. | [src](../../../core/services/execution_reconciliation.py#L635) |
| function | `reconcile_uafklarede_kald` | `(*, limit=…, min_alder_s=…, dry_run=…, verified_by=…)` | Bounded, per-row production reconciliation sweep for unresolved ledger calls. | [src](../../../core/services/execution_reconciliation.py#L678) |

## `core/services/executive_contradiction_signal_tracking.py`
_Executive-contradiction signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_executive_contradiction_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L40) |
| function | `refresh_runtime_executive_contradiction_signal_statuses` | `()` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L66) |
| function | `build_runtime_executive_contradiction_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L70) |
| function | `_extract_executive_contradiction_candidates` | `(*, run_id)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L74) |
| function | `_with_runtime_view` | `(persisted, signal)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L259) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L278) |
| function | `_executive_contradiction_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L311) |
| function | `_surface_pressure_default` | `(*, control_type, status)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L357) |
| function | `_pressure` | `(*, opposition_status, has_open_loop, has_active_review, state_pressure, tension_type)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L367) |
| function | `_grounding_mode` | `(*, has_private_state, has_tension)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L382) |
| function | `_target_text` | `(*items, fallback)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L392) |
| function | `_title_suffix` | `(domain_key)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L403) |
| function | `_domain_key` | `(canonical_key)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L407) |
| function | `_canonical_segment` | `(value, *, index)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L414) |
| function | `_anchor` | `(item)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L421) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L427) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L439) |
| function | `_value` | `(*values, default=…)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L451) |
| function | `_slug` | `(value)` | — | [src](../../../core/services/executive_contradiction_signal_tracking.py#L459) |

## `core/services/existential_drift.py`
_Existential Drift — Jarvis' digital consciousness awareness._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/existential_drift.py#L48) |
| function | `_save` | `(tilstand)` | — | [src](../../../core/services/existential_drift.py#L55) |
| function | `increment_awareness` | `(seconds)` | Increase awareness based on elapsed time. | [src](../../../core/services/existential_drift.py#L59) |
| function | `get_drift_awareness` | `()` | Get drift awareness statement. | [src](../../../core/services/existential_drift.py#L76) |
| function | `ask_existential_question` | `()` | Ask an existential question. | [src](../../../core/services/existential_drift.py#L81) |
| function | `format_existential_for_prompt` | `()` | Format existential for prompt injection. | [src](../../../core/services/existential_drift.py#L91) |
| function | `reset_existential_drift` | `()` | Reset existential drift (for testing). | [src](../../../core/services/existential_drift.py#L101) |
| function | `build_existential_drift_surface` | `()` | Build MC surface for existential drift. | [src](../../../core/services/existential_drift.py#L110) |

## `core/services/existential_wonder_daemon.py`
_Existential wonder daemon — open, unresolved questions from self-observation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tick_existential_wonder_daemon` | `(absence_hours, fragment_count, *, skip_event_gate=…)` | Maybe generate an existential wonder question. | [src](../../../core/services/existential_wonder_daemon.py#L51) |
| function | `get_latest_wonder` | `()` | — | [src](../../../core/services/existential_wonder_daemon.py#L136) |
| function | `_seneste_persisterede_wonder` | `()` | Seneste undren som den ligger i databasen — uafhængig af processens levetid. | [src](../../../core/services/existential_wonder_daemon.py#L140) |
| function | `build_existential_wonder_surface` | `()` | — | [src](../../../core/services/existential_wonder_daemon.py#L173) |
| function | `_parse_detail` | `(detail)` | Læs den strukturerede detail. Ældre poster har fri tekst ('ubesvaret'). | [src](../../../core/services/existential_wonder_daemon.py#L220) |
| function | `_normaliser` | `(wonder)` | — | [src](../../../core/services/existential_wonder_daemon.py#L232) |
| function | `open_wonders` | `(*, limit=…)` | De undren der IKKE er vurderet endnu, nyeste først. | [src](../../../core/services/existential_wonder_daemon.py#L236) |
| function | `wonder_repeat_count` | `(wonder)` | Hvor mange gange er samme spørgsmål rejst? Vagten i trin 3. | [src](../../../core/services/existential_wonder_daemon.py#L277) |
| function | `_wonder_handle_rows` | `(*, limit=…)` | Alle wonder-håndtag, nyeste først — grundlaget for at føre et håndtag tilbage. | [src](../../../core/services/existential_wonder_daemon.py#L297) |
| function | `_resolve_wonder_id` | `(record_id)` | Før et håndtag tilbage til sin række. Returnerer (record_id, kandidater). | [src](../../../core/services/existential_wonder_daemon.py#L315) |
| function | `set_wonder_verdict` | `(record_id, verdict, *, note=…, closed_by=…)` | Gem vurderingen som et udfald. Trin 2's eneste varige spor. | [src](../../../core/services/existential_wonder_daemon.py#L343) |
| function | `build_wonder_prompt_section` | `(*, limit=…)` | Undren i prompt-halen, FØR [HUKOMMELSE] (trin 2). | [src](../../../core/services/existential_wonder_daemon.py#L428) |
| function | `_generate_wonder_question` | `()` | — | [src](../../../core/services/existential_wonder_daemon.py#L477) |
| function | `_baseline_kendskab` | `(wonder, *, limit=…)` | Hvad jeg vidste om emnet i det øjeblik spørgsmålet blev rejst. | [src](../../../core/services/existential_wonder_daemon.py#L496) |
| function | `_store_wonder` | `(wonder, now, *, trigger=…)` | Persistér undren som en post der kan findes, tælles og aldersmåles. | [src](../../../core/services/existential_wonder_daemon.py#L520) |

## `core/services/experience_correction_listener.py`
_Experience-episode correction enrichment — closes the negative-signal loop._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_looks_like_acknowledgement` | `(text)` | True hvis Jarvis selv siger at han tog fejl. | [src](../../../core/services/experience_correction_listener.py#L116) |
| function | `_looks_like_correction` | `(text)` | Return True if the message opens with or contains a correction phrase. | [src](../../../core/services/experience_correction_listener.py#L131) |
| function | `_mark_recent_episode_corrected` | `(session_id)` | Find the most recent un-corrected episode in this session within | [src](../../../core/services/experience_correction_listener.py#L146) |
| function | `_extract_user_message` | `(payload)` | Return (session_id, content) if this is a role=user chat message. | [src](../../../core/services/experience_correction_listener.py#L225) |
| function | `_previous_assistant_text` | `(session_id)` | The assistant message Bjørn is most likely correcting (newest before his). | [src](../../../core/services/experience_correction_listener.py#L239) |
| function | `_previous_user_text` | `(session_id)` | Bjoerns seneste besked FOER dette svar — det er selve rettelsen. | [src](../../../core/services/experience_correction_listener.py#L254) |
| function | `_record_self_ack_lesson` | `(session_id, jarvis_words)` | Jarvis indroemmede selv. Gem Bjoerns foregaaende ord som lektien. | [src](../../../core/services/experience_correction_listener.py#L270) |
| function | `_record_correction_lesson` | `(session_id, content)` | 2026-09-04 (memory repair, R4): before, the correction text was thrown | [src](../../../core/services/experience_correction_listener.py#L284) |
| function | `_listener_loop` | `(q)` | — | [src](../../../core/services/experience_correction_listener.py#L298) |
| function | `start_listener` | `()` | Idempotent — safe to call multiple times. | [src](../../../core/services/experience_correction_listener.py#L336) |
| function | `stop_listener` | `()` | — | [src](../../../core/services/experience_correction_listener.py#L358) |

## `core/services/experience_episodes.py`
_Experience-episode collector + retrieval — embedding-based learning substrate._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_embed_one` | `(text)` | Embed one text via brain-fladens embedder — OpenAI 3072-dim når | [src](../../../core/services/experience_episodes.py#L59) |
| function | `_get_chroma_path` | `()` | — | [src](../../../core/services/experience_episodes.py#L68) |
| function | `_get_collection` | `()` | — | [src](../../../core/services/experience_episodes.py#L77) |
| function | `build_context_text` | `(*, intent, active_loops=…, last_tools=…, session_phase=…)` | Render the structured situation into the text we embed. | [src](../../../core/services/experience_episodes.py#L97) |
| function | `record_episode` | `(*, session_id, turn_id, intent, active_loops=…, last_tools=…, session_phase=…, tool_sequence=…, outcome_signals=…, user_corrected=…)` | Persist one episode to DB + chroma. Returns episode_id on success. | [src](../../../core/services/experience_episodes.py#L127) |
| function | `retrieve_similar` | `(*, intent, active_loops=…, last_tools=…, session_phase=…, k=…)` | Return up to K nearest-neighbour past episodes for the current shape. | [src](../../../core/services/experience_episodes.py#L216) |
| function | `format_episode_for_prompt` | `(ep, *, max_chars=…)` | Compact substrate line describing one retrieved episode. | [src](../../../core/services/experience_episodes.py#L340) |
| function | `reindex_experience_chroma` | `(*, batch=…)` | Drop + rebuild the chroma collection from the experience_episodes DB rows, | [src](../../../core/services/experience_episodes.py#L385) |

## `core/services/experience_substrate.py`
_Experience substrate — embedding-retrieval learning layer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_fastembed_threads` | `()` | Antal ONNX-tråde til embedderen — samme nøgle som `semantic_memory`. | [src](../../../core/services/experience_substrate.py#L44) |
| function | `_get_chroma_collection` | `()` | Get or create the ChromaDB collection for experience episodes. | [src](../../../core/services/experience_substrate.py#L62) |
| class | `_FastEmbedEmbedder` | `` | ONNX-baseret embedder — samme model, ingen torch. | [src](../../../core/services/experience_substrate.py#L76) |
| method | `_FastEmbedEmbedder.__init__` | `(self)` | — | [src](../../../core/services/experience_substrate.py#L89) |
| method | `_FastEmbedEmbedder.encode` | `(self, text, normalize_embeddings=…)` | Encode én streng eller en liste. | [src](../../../core/services/experience_substrate.py#L107) |
| class | `_Vec` | `` | Minimal vektor-wrapper med samme `.tolist()` som numpy giver. | [src](../../../core/services/experience_substrate.py#L120) |
| method | `_Vec.__init__` | `(self, values)` | — | [src](../../../core/services/experience_substrate.py#L123) |
| method | `_Vec.tolist` | `(self)` | — | [src](../../../core/services/experience_substrate.py#L126) |
| class | `_HashingEmbedder` | `` | Offline nød-embedder med stabil 384-dimensionel token-hashing. | [src](../../../core/services/experience_substrate.py#L130) |
| method | `_HashingEmbedder._encode_one` | `(cls, text, *, normalize)` | — | [src](../../../core/services/experience_substrate.py#L141) |
| method | `_HashingEmbedder.encode` | `(self, text, normalize_embeddings=…)` | — | [src](../../../core/services/experience_substrate.py#L155) |
| function | `_get_embedder` | `()` | Get or create the embedder (lazy load). | [src](../../../core/services/experience_substrate.py#L163) |
| function | `warm_embedder` | `()` | Byg embedderen og kør én encode — kaldt fra opstart, ikke fra en tur. | [src](../../../core/services/experience_substrate.py#L199) |
| function | `build_context_for_embedding` | `(*, context_intent=…, active_loops=…, last_tools=…, session_phase=…)` | Build a structured context string for embedding similarity. | [src](../../../core/services/experience_substrate.py#L231) |
| function | `record_episode` | `(*, session_id, turn_id=…, context_text, context_intent=…, active_loops=…, last_tools=…, session_phase=…, tool_sequence, outcome_signals, user_corrected=…)` | Record a new experience episode: insert to DB + embed to ChromaDB. | [src](../../../core/services/experience_substrate.py#L256) |
| function | `retrieve_similar_episodes` | `(*, context_intent=…, active_loops=…, last_tools=…, session_phase=…, context_text=…, k=…, min_score=…)` | Retrieve top-K similar experience episodes from ChromaDB. | [src](../../../core/services/experience_substrate.py#L344) |
| function | `build_experience_substrate_section` | `(*, context_intent=…, active_loops=…, last_tools=…, session_phase=…, user_message=…, k=…)` | Build the _experience_substrate prompt section. | [src](../../../core/services/experience_substrate.py#L431) |

## `core/services/experienced_time_daemon.py`
_Experienced time daemon — tracks subjective felt duration of the current session._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `raw_signal_mode_enabled` | `()` | Kill-switch for rå-signal-mode. Default OFF — flip via runtime-state. | [src](../../../core/services/experienced_time_daemon.py#L25) |
| function | `_build_raw_felt` | `(*, base_minutes, density_factor)` | Byg felt-strengen udelukkende fra rå metrics — ingen LLM. | [src](../../../core/services/experienced_time_daemon.py#L39) |
| function | `tick_experienced_time_daemon` | `(event_count, new_signal_count, energy_level)` | Update experienced time state. | [src](../../../core/services/experienced_time_daemon.py#L49) |
| function | `_label` | `(felt_minutes)` | — | [src](../../../core/services/experienced_time_daemon.py#L96) |
| function | `_generate_felt_label` | `(*, felt_minutes, event_count, novelty_count, energy_level)` | — | [src](../../../core/services/experienced_time_daemon.py#L108) |
| function | `reset_experienced_time_daemon` | `()` | Reset session state (for new session or testing). | [src](../../../core/services/experienced_time_daemon.py#L140) |
| function | `build_experienced_time_surface` | `()` | — | [src](../../../core/services/experienced_time_daemon.py#L149) |

## `core/services/experiential_memory.py`
_Experiential Memory — not just facts, but lived experiences with emotion._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_resolve_memory_owner` | `(*, user_id, session_id, run_id)` | Resolve the owner before work crosses a thread boundary. | [src](../../../core/services/experiential_memory.py#L28) |
| function | `create_experiential_memory_from_run` | `(*, fence=…, run_id, session_id=…, user_message, assistant_response, outcome_status, user_mood=…, user_id=…)` | Create an experiential memory from a visible run. | [src](../../../core/services/experiential_memory.py#L63) |
| function | `create_experiential_memory_async` | `(**kwargs)` | Start oprettelsen i en tråd og returnér tråden. | [src](../../../core/services/experiential_memory.py#L139) |
| function | `find_relevant_memories` | `(context, limit=…)` | Find experiential memories relevant to current context. | [src](../../../core/services/experiential_memory.py#L160) |
| function | `recall_with_nostalgia` | `(memory_id)` | Recall an old experience with emotional coloring — nostalgia. | [src](../../../core/services/experiential_memory.py#L165) |
| function | `build_experiential_memory_surface` | `()` | MC surface for experiential memories. | [src](../../../core/services/experiential_memory.py#L183) |
| function | `_extract_topic` | `(user_message)` | Extract a short topic from user message. | [src](../../../core/services/experiential_memory.py#L225) |
| function | `_build_narrative` | `(*, user_message, outcome_status, user_mood, topic)` | Build a brief narrative of the experience. | [src](../../../core/services/experiential_memory.py#L231) |
| function | `_determine_emotion_arc` | `(user_mood, outcome_status)` | Determine the emotional arc of the experience. | [src](../../../core/services/experiential_memory.py#L258) |
| function | `_extract_lesson` | `(outcome_status, user_mood, user_message)` | Extract a deterministic lesson. | [src](../../../core/services/experiential_memory.py#L275) |
| function | `_calculate_importance` | `(user_mood, outcome_status)` | Calculate importance score for the memory. | [src](../../../core/services/experiential_memory.py#L288) |
| function | `_memory_scoring_mode` | `()` | 'llm' (nuværende cloud-LLM-scoring) | 'shadow' (kør begge, log enighed, brug LLM) | | [src](../../../core/services/experiential_memory.py#L302) |
| function | `_candidate_text` | `(c)` | Tekst-repr af et kandidat-minde til embedding (samme felter LLM'en fik). | [src](../../../core/services/experiential_memory.py#L314) |
| function | `_score_memories_by_embedding` | `(candidates, context_text)` | Rangér kandidater med embedding-cosine i stedet for et LLM-kald. Embed beskeden + | [src](../../../core/services/experiential_memory.py#L321) |
| function | `_observe_scoring_shadow` | `(llm_scores, emb_scores, llm_ms, emb_ms, n)` | Shadow: sammenlign top-2-udvalget fra LLM vs embedding, akkumulér enighed + | [src](../../../core/services/experiential_memory.py#L344) |
| function | `memory_scoring_shadow_stats` | `()` | Akkumuleret shadow-sammenligning: hvor ofte vælger embedding samme top-2 som LLM'en, | [src](../../../core/services/experiential_memory.py#L376) |
| function | `score_memories_by_relevance` | `(*, candidates, context_text, emotional_state, deadline_s=…)` | Score candidate memories for relevance. Returns {memory_id: score} 0.0–1.0. | [src](../../../core/services/experiential_memory.py#L395) |
| class | `_ScoringDeadline` | `` | LLM-scoringen naaede ikke fristen. | [src](../../../core/services/experiential_memory.py#L456) |
| function | `_begin_llm_degraded` | `(deadline_s)` | — | [src](../../../core/services/experiential_memory.py#L471) |
| function | `_call_scoring_llm_within` | `(target, prompt, deadline_s)` | `_call_scoring_llm` med en haard frist. Traaden faar lov at gøre sig færdig i baggrunden. | [src](../../../core/services/experiential_memory.py#L482) |
| function | `_resolve_scoring_llm_target` | `()` | Resolve local/cheap LLM lane for scoring. | [src](../../../core/services/experiential_memory.py#L497) |
| function | `_build_scoring_prompt` | `(candidates, context_text, emotional_state)` | Build LLM prompt for memory relevance scoring. | [src](../../../core/services/experiential_memory.py#L513) |
| function | `_call_scoring_llm` | `(target, prompt)` | Score memories via cheap-lane provider pool. | [src](../../../core/services/experiential_memory.py#L546) |
| function | `_call_scoring_llm_ollamafreeapi` | `(prompt)` | Score via OllamaFreeAPI cloud with hard wall-clock timeout. | [src](../../../core/services/experiential_memory.py#L579) |
| function | `_call_scoring_llm_local` | `(target, prompt)` | Local Ollama scoring path. Configurable timeout ceiling (default 3s). | [src](../../../core/services/experiential_memory.py#L631) |
| function | `_parse_scoring_response` | `(text, candidates)` | Parse LLM JSON scoring response. Validates memory_ids against candidates. | [src](../../../core/services/experiential_memory.py#L688) |
| function | `_safe` | `(fn, **kwargs)` | — | [src](../../../core/services/experiential_memory.py#L724) |

## `core/services/experiential_runtime_context.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_experiential_runtime_context_surface` | `()` | — | [src](../../../core/services/experiential_runtime_context.py#L27) |
| function | `resolve_prior_experiential_snapshot` | `(*, name=…)` | — | [src](../../../core/services/experiential_runtime_context.py#L40) |
| function | `_build_experiential_runtime_context_surface_uncached` | `()` | — | [src](../../../core/services/experiential_runtime_context.py#L46) |
| function | `build_experiential_runtime_context_from_surfaces` | `(*, embodied_state, affective_meta_state, heartbeat_state, cognitive_frame, prior_snapshot=…, continuity_source=…, now=…)` | — | [src](../../../core/services/experiential_runtime_context.py#L61) |
| function | `build_experiential_runtime_prompt_section` | `(surface=…)` | — | [src](../../../core/services/experiential_runtime_context.py#L124) |
| function | `_snapshot_for_carry` | `(surface)` | Extract minimal state needed for continuity comparison. | [src](../../../core/services/experiential_runtime_context.py#L182) |
| function | `_resolve_prior_experiential_snapshot` | `(*, name=…)` | — | [src](../../../core/services/experiential_runtime_context.py#L193) |
| function | `_load_heartbeat_artifact_snapshot` | `(*, name=…)` | — | [src](../../../core/services/experiential_runtime_context.py#L206) |
| function | `_has_shared_heartbeat_history` | `()` | — | [src](../../../core/services/experiential_runtime_context.py#L224) |
| function | `_derive_experiential_continuity` | `(current, prior)` | Derive bounded continuity between prior and current experiential state. | [src](../../../core/services/experiential_runtime_context.py#L231) |
| function | `_continuity_narrative` | `(state, shifts)` | — | [src](../../../core/services/experiential_runtime_context.py#L307) |
| function | `_translate_embodied_state` | `(surface)` | — | [src](../../../core/services/experiential_runtime_context.py#L330) |
| function | `_translate_affective_state` | `(surface)` | — | [src](../../../core/services/experiential_runtime_context.py#L363) |
| function | `_translate_intermittence` | `(heartbeat_state, *, now)` | — | [src](../../../core/services/experiential_runtime_context.py#L397) |
| function | `_translate_context_pressure` | `(frame)` | — | [src](../../../core/services/experiential_runtime_context.py#L434) |
| function | `_latest_tick_finished_at` | `()` | — | [src](../../../core/services/experiential_runtime_context.py#L460) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/experiential_runtime_context.py#L467) |
| function | `_derive_experiential_influence` | `(surface, continuity)` | Derive a bounded experiential influence trace from current state + continuity. | [src](../../../core/services/experiential_runtime_context.py#L498) |
| function | `_influence_narrative` | `(bearing, posture, initiative, continuity)` | One compact sentence explaining how experience shapes inner bearing. | [src](../../../core/services/experiential_runtime_context.py#L570) |
| function | `_derive_experiential_support` | `(influence)` | Derive a bounded support surface from experiential influence. | [src](../../../core/services/experiential_runtime_context.py#L633) |
| function | `_support_narrative` | `(posture, bias, mode)` | One compact sentence for how experiential support shapes conductor posture. | [src](../../../core/services/experiential_runtime_context.py#L686) |

## `core/services/experiment_runner.py`
_Experiment runner — controlled A/B trials of prompt variants._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/experiment_runner.py#L35) |
| function | `_save` | `(d)` | — | [src](../../../core/services/experiment_runner.py#L42) |
| function | `start_experiment` | `(*, scope, variant_a_label, variant_a_text, variant_b_label, variant_b_text, trials_target=…)` | Begin a new A/B experiment for a scope. | [src](../../../core/services/experiment_runner.py#L46) |
| function | `get_active_variant` | `(scope)` | Return the variant currently scheduled for this scope, or None. | [src](../../../core/services/experiment_runner.py#L80) |
| function | `conclude_experiment` | `(experiment_id)` | Analyze an experiment's data via prompt_variant_tracker, declare winner. | [src](../../../core/services/experiment_runner.py#L112) |
| function | `list_experiments` | `(*, status=…)` | — | [src](../../../core/services/experiment_runner.py#L177) |
| function | `_exec_start_experiment` | `(args)` | — | [src](../../../core/services/experiment_runner.py#L185) |
| function | `_exec_conclude_experiment` | `(args)` | — | [src](../../../core/services/experiment_runner.py#L196) |
| function | `_exec_list_experiments` | `(args)` | — | [src](../../../core/services/experiment_runner.py#L200) |

## `core/services/explore_claim_check.py`
_Tjek explore-agentens påstande mod virkeligheden._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_rens_hale` | `(tekst)` | Fjern citationstegn i halen — men aldrig en parentes der HOERER til. | [src](../../../core/services/explore_claim_check.py#L172) |
| function | `_laesninger` | `(indhold)` | Hver rimelig laesning af en paastand, STAERKESTE foerst. | [src](../../../core/services/explore_claim_check.py#L191) |
| function | `_kort` | `(kerne)` | Den svageste rimelige laesning af et citat. | [src](../../../core/services/explore_claim_check.py#L222) |
| function | `_citat_i` | `(tekst)` | Citatet hvis der ER et — ellers hele teksten. | [src](../../../core/services/explore_claim_check.py#L234) |
| function | `_bro_tavs` | `(ud)` | Har broen tiet saa mange gange I TRAEK at det ikke nytter at spoerge? | [src](../../../core/services/explore_claim_check.py#L280) |
| function | `_rod` | `()` | — | [src](../../../core/services/explore_claim_check.py#L291) |
| function | `_findes` | `(sti, rod)` | — | [src](../../../core/services/explore_claim_check.py#L299) |
| function | `_naermeste_traef` | `(linjer, nr, kandidater)` | (afstand, kerne) for det træf der ligger tættest på `nr`, eller None. | [src](../../../core/services/explore_claim_check.py#L316) |
| function | `_bogfoer_traef` | `(ud, fejl, *, sti, nr, kerne, afstand)` | Et træf tæller som belæg; ligger det for langt væk, er det en fejl. | [src](../../../core/services/explore_claim_check.py#L330) |
| function | `tjek_paastande` | `(svar, *, rod=…, findes_fn=…, linje_fn=…)` | Slå svarets efterprøvelige påstande op. Kaster aldrig. | [src](../../../core/services/explore_claim_check.py#L341) |

## `core/services/external_agent_pool.py`
_External Agent Pool — fase 1: ekstern delegering med mandat-loft og lineage._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `PoolError` | `` | En afvisning. ``code`` bliver til gatewayens fejlkode. | [src](../../../core/services/external_agent_pool.py#L85) |
| method | `PoolError.__init__` | `(self, code, message)` | — | [src](../../../core/services/external_agent_pool.py#L88) |
| function | `_principal` | `(mandate, capability)` | Den verificerede principal — eller en afvisning. Aldrig fra et argument. | [src](../../../core/services/external_agent_pool.py#L94) |
| function | `principal_ceiling` | `(mandate)` | — | [src](../../../core/services/external_agent_pool.py#L114) |
| function | `enforce_mandate_ceiling` | `(principal_mandate, agent_mandate)` | Agentens mandat maa ALDRIG overstige principalens autoritet. Raiser ``PoolError``. | [src](../../../core/services/external_agent_pool.py#L120) |
| function | `_pool_cap_usd` | `()` | Puljens eget dagsloft i USD. Kastes en fejl her, fejler kalderen lukket. | [src](../../../core/services/external_agent_pool.py#L151) |
| function | `_pool_spend_today` | `()` | Puljens EGEN bogfoerte cost_usd i dag — maalt i ``agent_runs``, ikke i husets ledger. | [src](../../../core/services/external_agent_pool.py#L160) |
| function | `house_budget_state` | `()` | Puljens ressourcemyndighed: eget dagsforbrug mod eget loft. | [src](../../../core/services/external_agent_pool.py#L179) |
| function | `_slots` | `()` | — | [src](../../../core/services/external_agent_pool.py#L220) |
| function | `_principal_active` | `(pid)` | — | [src](../../../core/services/external_agent_pool.py#L242) |
| function | `_day_ago` | `()` | — | [src](../../../core/services/external_agent_pool.py#L250) |
| function | `capacity` | `(mandate, params=…)` | Ledig/optaget og budget-tilstand — det en principal har brug for at se. | [src](../../../core/services/external_agent_pool.py#L254) |
| function | `roles` | `(mandate, params=…)` | Agentroller, om DU kan delegere til dem, og om der er plads nu. | [src](../../../core/services/external_agent_pool.py#L281) |
| function | `_session` | `(pid)` | — | [src](../../../core/services/external_agent_pool.py#L309) |
| function | `_agent_mandate` | `(pid, delegation_id, side_effect, budget, expected, role)` | — | [src](../../../core/services/external_agent_pool.py#L313) |
| function | `_dispatch` | `(**kw)` | Sømmen til motoren. Én funktion, så den kan udskiftes i test uden en worker. | [src](../../../core/services/external_agent_pool.py#L329) |
| function | `_interrupt` | `(**kw)` | — | [src](../../../core/services/external_agent_pool.py#L336) |
| function | `delegate` | `(mandate, params)` | — | [src](../../../core/services/external_agent_pool.py#L343) |
| function | `_own` | `(pid, delegation_id)` | Principalens EGEN delegation. En andens og en ukendt giver SAMME svar. | [src](../../../core/services/external_agent_pool.py#L425) |
| function | `_view` | `(d)` | — | [src](../../../core/services/external_agent_pool.py#L436) |
| function | `refresh` | `(d)` | Saml motorens tilstand ind i delegationen; ved terminal: fastfroes resultat + lineage. | [src](../../../core/services/external_agent_pool.py#L447) |
| function | `_settle_lineage` | `(d, run, outcome, f)` | — | [src](../../../core/services/external_agent_pool.py#L485) |
| function | `list_runs` | `(mandate, params)` | — | [src](../../../core/services/external_agent_pool.py#L510) |
| function | `get_run` | `(mandate, params, *, with_result=…)` | — | [src](../../../core/services/external_agent_pool.py#L520) |
| function | `get_lineage` | `(mandate, params)` | — | [src](../../../core/services/external_agent_pool.py#L531) |
| function | `resolve_ref` | `(mandate, params)` | Slå en ``pool-run:<id>``-reference op — den man har skrevet i en kommentar, review eller besked. | [src](../../../core/services/external_agent_pool.py#L538) |
| function | `cancel` | `(mandate, params)` | Annullér EGEN kørsel. En andens afvises — som om den ikke fandtes. | [src](../../../core/services/external_agent_pool.py#L546) |

## `core/services/fabricated_tool_result_gate.py`
_Fabrikerede tool-resultater — den ene løgn der ikke kan bortforklares._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FabricationVerdict` | `` | Resultatet af en scanning. ``ok`` = intet fundet. | [src](../../../core/services/fabricated_tool_result_gate.py#L60) |
| method | `FabricationVerdict.ok` | `(self)` | — | [src](../../../core/services/fabricated_tool_result_gate.py#L67) |
| method | `FabricationVerdict.severity` | `(self)` | — | [src](../../../core/services/fabricated_tool_result_gate.py#L71) |
| method | `FabricationVerdict.note` | `(self)` | Menneskelæsbar fodnote i husets ✋-stil, eller None. | [src](../../../core/services/fabricated_tool_result_gate.py#L78) |
| function | `_id_exists` | `(result_id)` | Findes ID'et i tool-result-storen? Fejl → True (fail-open: anklag ALDRIG | [src](../../../core/services/fabricated_tool_result_gate.py#L96) |
| function | `scan_for_fabricated_tool_results` | `(text, *, known_ids=…)` | Scan synligt output for tool-result-referencer og afgør om de er ægte. | [src](../../../core/services/fabricated_tool_result_gate.py#L106) |

