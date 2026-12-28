# `core.services.38` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/user_hensyn.py`
_Bruger-hensyn — handlingsrelevante hensyn med VARIG og SITUATIONEL levetid._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Hensyn` | `` | Ét handlingsrelevant hensyn med levetid, grænse og effekt-tælling. | [src](../../../core/services/user_hensyn.py#L161) |
| method | `Hensyn.to_dict` | `(self)` | — | [src](../../../core/services/user_hensyn.py#L185) |
| method | `Hensyn.from_dict` | `(cls, data)` | — | [src](../../../core/services/user_hensyn.py#L189) |
| function | `_load` | `()` | Læs de gemte hensyn. Tom liste hvis intet er gemt — aldrig en fejl. | [src](../../../core/services/user_hensyn.py#L199) |
| function | `_save` | `(items)` | — | [src](../../../core/services/user_hensyn.py#L212) |
| function | `_normaliser` | `(tekst)` | — | [src](../../../core/services/user_hensyn.py#L224) |
| function | `_nøgle` | `(regel)` | Sammenligningsnøgle for to formuleringer af samme hensyn. | [src](../../../core/services/user_hensyn.py#L228) |
| function | `kandidat_kategori` | `(linje)` | Kategori for en kandidatlinje — ``None`` når linjen ikke er en kandidat. | [src](../../../core/services/user_hensyn.py#L235) |
| function | `kandidater` | `(linjer)` | (kategori, linje) for de linjer der kan bære et hensyn. Rækkefølgen bevares. | [src](../../../core/services/user_hensyn.py#L255) |
| function | `_formuler` | `(linje, kategori, llm)` | Formulér (regel, grænse) for én kandidat — ``None`` når den forkastes. | [src](../../../core/services/user_hensyn.py#L286) |
| function | `_nu` | `()` | — | [src](../../../core/services/user_hensyn.py#L337) |
| function | `_alder_dage` | `(hensyn, nu)` | — | [src](../../../core/services/user_hensyn.py#L341) |
| function | `vaegt` | `(hensyn, nu=…)` | Hensynets aktuelle vægt 0-1. Varige er altid 1.0. | [src](../../../core/services/user_hensyn.py#L351) |
| function | `forfrem` | `(hensyn, nu=…)` | Situationel → varig når den er set nok gange eller kilden er eksplicit varig. | [src](../../../core/services/user_hensyn.py#L360) |
| function | `opdater` | `(hensyn, nu=…)` | Anvend levetidsreglerne: forfrem, falm, og erklær støj. | [src](../../../core/services/user_hensyn.py#L372) |
| function | `aktive` | `(hensyns, nu=…)` | De hensyn der må bruge plads i prompten, stærkeste først. | [src](../../../core/services/user_hensyn.py#L395) |
| function | `marker_injiceret` | `(hensyns, ids)` | Tæl at disse hensyn blev injiceret i en tur. Kaldes af læsesiden. | [src](../../../core/services/user_hensyn.py#L407) |
| function | `marker_ramte` | `(hensyns, hensyn_id)` | Registrér at hensynet faktisk påvirkede et svar. Nulstiller støj-tællingen. | [src](../../../core/services/user_hensyn.py#L416) |
| function | `tjek_brud` | `(hensyn, svar)` | Deterministisk brud-detektor for de kategorier hvor det er entydigt. | [src](../../../core/services/user_hensyn.py#L426) |
| function | `registrer_svar` | `(hensyns, svar)` | Kør brud-detektoren på et færdigt svar. Returnerer den opdaterede liste. | [src](../../../core/services/user_hensyn.py#L450) |
| function | `_linje_hash` | `(linje)` | — | [src](../../../core/services/user_hensyn.py#L464) |
| function | `_behandlede` | `()` | Kildelinjer der allerede er vurderet — så et modelkald ikke gentages. | [src](../../../core/services/user_hensyn.py#L470) |
| function | `_gem_behandlede` | `(hashes)` | — | [src](../../../core/services/user_hensyn.py#L487) |
| function | `udled` | `(linjer, *, kilde, llm=…, eksisterende=…)` | Udled hensyn fra profil-linjer. Eksisterende hensyn genkendes og tælles. | [src](../../../core/services/user_hensyn.py#L498) |
| function | `_profil_linjer` | `(workspace_dir)` | (sektion, linje) fra de dele af USER.md der kan bære hensyn. | [src](../../../core/services/user_hensyn.py#L561) |
| function | `tick_user_hensyn` | `(*, workspace_dir=…, llm=…, skip_cadence=…)` | Baggrunds-udledning: læs profilen, udled hensyn, anvend levetiderne. | [src](../../../core/services/user_hensyn.py#L579) |
| function | `byg_hensyn_sektion` | `(*, max_chars=…, nu=…, taeller_injektion=…)` | Prompt-sektionen — "" når intet hensyn er aktivt. | [src](../../../core/services/user_hensyn.py#L654) |

## `core/services/user_md_update_proposal_tracking.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_user_md_update_proposals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L20) |
| function | `refresh_runtime_user_md_update_proposal_statuses` | `()` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L42) |
| function | `build_runtime_user_md_update_proposal_surface` | `(*, limit=…)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L73) |
| function | `_extract_user_md_update_proposals` | `()` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L101) |
| function | `_persist_user_md_update_proposals` | `(*, proposals, session_id, run_id)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L159) |
| function | `_with_runtime_view` | `(item, proposal)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L232) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L242) |
| function | `_build_proposal_type` | `(*, item)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L252) |
| function | `_build_user_dimension` | `(*, item, proposal_type)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L265) |
| function | `_build_proposed_update` | `(*, proposal_type)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L278) |
| function | `_build_proposal_reason` | `(*, proposal_type, proposal_confidence, signal_summary)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L288) |
| function | `_build_proposal_confidence` | `(*, signal_confidence, proposal_type)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L300) |
| function | `_build_source_anchor` | `(*, item)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L308) |
| function | `_build_status_reason` | `(*, proposal_type, signal_status)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L318) |
| function | `_title_suffix` | `(user_dimension)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L329) |
| function | `_dimension_from_canonical_key` | `(canonical_key)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L334) |
| function | `_source_anchor_from_support_summary` | `(summary)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L339) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L344) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L353) |
| function | `_parse_dt` | `(raw)` | — | [src](../../../core/services/user_md_update_proposal_tracking.py#L363) |

## `core/services/user_model_daemon.py`
_User model daemon — Theory of Mind: a living model of the user's state and patterns._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_persist_user_model` | `()` | — | [src](../../../core/services/user_model_daemon.py#L44) |
| function | `tick_user_model_daemon` | `(recent_messages, *, skip_event_gate=…)` | Analyze recent interaction and update user model. | [src](../../../core/services/user_model_daemon.py#L52) |
| function | `get_user_model_summary` | `()` | — | [src](../../../core/services/user_model_daemon.py#L131) |
| function | `build_user_model_surface` | `()` | — | [src](../../../core/services/user_model_daemon.py#L135) |
| function | `build_user_model_prompt_line` | `(*, max_chars=…)` | Én linje til den SYNLIGE prompt — "" når dæmonen intet har målt endnu. | [src](../../../core/services/user_model_daemon.py#L143) |
| function | `_analyze_messages` | `(messages)` | — | [src](../../../core/services/user_model_daemon.py#L168) |
| function | `_detect_communication_style` | `(messages)` | — | [src](../../../core/services/user_model_daemon.py#L185) |
| function | `_generate_model_summary` | `(messages, model)` | — | [src](../../../core/services/user_model_daemon.py#L196) |
| function | `_store_model` | `(summary, now)` | — | [src](../../../core/services/user_model_daemon.py#L224) |

## `core/services/user_reaction_feedback.py`
_Læse-vejen: brugerens reaktioner på mine svar, ind i prompten._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_excerpt` | `(text)` | Første meningsfulde linje, renset for markdown — eller tom streng. | [src](../../../core/services/user_reaction_feedback.py#L47) |
| function | `_session_owner` | `(session_id)` | — | [src](../../../core/services/user_reaction_feedback.py#L60) |
| function | `_assistant_replies` | `(session_id, message_ids)` | Målrettet opslag: kun de svar der faktisk har en reaktion. | [src](../../../core/services/user_reaction_feedback.py#L71) |
| function | `user_reaction_line` | `(session_id)` | Én linje om brugerens reaktioner på mine seneste svar — eller ``None``. | [src](../../../core/services/user_reaction_feedback.py#L94) |

## `core/services/user_scope.py`
_Per-bruger data-scope (SECURITY #154, streng GDPR)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `scope_uid` | `()` | Den bruger-id en privat DB-operation skal scopes til. "" hvis intet kan | [src](../../../core/services/user_scope.py#L15) |

## `core/services/user_temperature_engine.py`
_User temperature field engine — Lag 10 two-stream pipeline._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_afgraens_workspace` | `(workspace)` | Hvilken workspace må læses? Tom → intet (fail-closed). | [src](../../../core/services/user_temperature_engine.py#L70) |
| function | `_coerce_float` | `(v)` | — | [src](../../../core/services/user_temperature_engine.py#L75) |
| function | `_now` | `()` | — | [src](../../../core/services/user_temperature_engine.py#L82) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/user_temperature_engine.py#L86) |
| function | `_punct_density` | `(message)` | — | [src](../../../core/services/user_temperature_engine.py#L93) |
| function | `_caps_density` | `(message)` | — | [src](../../../core/services/user_temperature_engine.py#L100) |
| function | `_burst_density` | `(message_at, *, workspace=…)` | User msgs in last 5 min, normalized: 0 → 0.0, 5+ → 1.0. | [src](../../../core/services/user_temperature_engine.py#L108) |
| function | `_delay_since_last_jarvis` | `(message_at, *, workspace=…)` | Seconds since the prior assistant message. None if no prior or > 60min. | [src](../../../core/services/user_temperature_engine.py#L132) |
| function | `_parse_hour` | `(message_at)` | — | [src](../../../core/services/user_temperature_engine.py#L166) |
| function | `_compute_raw_signals` | `(*, message, message_at, baseline, workspace=…)` | Map a single message + baseline to 6 normalized signals. | [src](../../../core/services/user_temperature_engine.py#L174) |
| function | `map_signals_to_field` | `(signals)` | Pure function: 6 raw signals → valens/arousal/texture/confidence. | [src](../../../core/services/user_temperature_engine.py#L222) |
| function | `_texture_from_circumplex` | `(valens, arousal)` | Pure function: (valens, arousal) → texture key. | [src](../../../core/services/user_temperature_engine.py#L245) |
| function | `_validate_llm_output` | `(raw)` | — | [src](../../../core/services/user_temperature_engine.py#L269) |
| function | `combine_streams` | `(*, struct, llm)` | Deterministic merge of structural + LLM streams. | [src](../../../core/services/user_temperature_engine.py#L294) |
| function | `_is_significant_shift` | `(prior, new)` | Did valens/arousal shift > threshold or texture change? | [src](../../../core/services/user_temperature_engine.py#L362) |
| function | `_compute_baseline` | `(*, days=…, workspace=…)` | Compute rolling baseline from last N days of user messages. | [src](../../../core/services/user_temperature_engine.py#L376) |
| function | `get_active_field` | `(*, workspace_id=…)` | Read active field, honoring kill-switch. | [src](../../../core/services/user_temperature_engine.py#L445) |
| function | `format_temperature_field_for_heartbeat` | `(*, workspace_id=…)` | Render the field as a heartbeat awareness-section block. | [src](../../../core/services/user_temperature_engine.py#L470) |
| function | `get_response_style_modifiers` | `(*, workspace_id=…)` | Return response-style hints based on active temperature field. | [src](../../../core/services/user_temperature_engine.py#L510) |
| function | `get_active_field_surface` | `(*, workspace_id=…, force_refresh=…)` | Return MC-friendly surface dict. force_refresh ignored in Phase 1. | [src](../../../core/services/user_temperature_engine.py#L563) |
| function | `run_structural_stream` | `(*, workspace_id, message, message_at)` | Per-message structural pipeline. Updates struct_* + recomputes field_*. | [src](../../../core/services/user_temperature_engine.py#L594) |
| function | `_get_or_build_baseline` | `(*, prior, settings, workspace=…)` | Return cached baseline if fresh, else rebuild. | [src](../../../core/services/user_temperature_engine.py#L667) |
| function | `_has_pending_trigger` | `(*, workspace_id)` | Read trigger flag without consuming. | [src](../../../core/services/user_temperature_engine.py#L723) |
| function | `run_llm_stream` | `(*, workspace_id=…, force=…)` | Run LLM-based pipeline (4h cadence or on trigger). | [src](../../../core/services/user_temperature_engine.py#L729) |

## `core/services/user_temperature_runtime.py`
_Daemon for the user-temperature LLM stream (Lag 10)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_get_workspace_lock` | `(workspace_id)` | — | [src](../../../core/services/user_temperature_runtime.py#L26) |
| function | `_run_one_cycle` | `(workspace_id, *, force=…)` | Acquire workspace lock, run LLM stream. Never raises. | [src](../../../core/services/user_temperature_runtime.py#L35) |
| function | `_list_active_workspaces` | `()` | — | [src](../../../core/services/user_temperature_runtime.py#L52) |
| function | `_resolve_periodic_interval_seconds` | `()` | — | [src](../../../core/services/user_temperature_runtime.py#L56) |
| function | `_loop` | `()` | Two rhythms in one loop: | [src](../../../core/services/user_temperature_runtime.py#L65) |
| function | `start_user_temperature_runtime` | `()` | Start the daemon. Idempotent. | [src](../../../core/services/user_temperature_runtime.py#L88) |
| function | `stop_user_temperature_runtime` | `()` | — | [src](../../../core/services/user_temperature_runtime.py#L101) |

## `core/services/user_theory_of_mind.py`
_User Theory of Mind — model what the user thinks and feels._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_user_mental_model` | `(user_id=…)` | Build a theory-of-mind model of the user. | [src](../../../core/services/user_theory_of_mind.py#L21) |
| function | `_build_secondary_user_model` | `(user_id)` | Return stored ToM snapshot for a secondary user. | [src](../../../core/services/user_theory_of_mind.py#L32) |
| function | `_build_primary_user_model` | `()` | Build live DB-backed theory-of-mind for the primary user. | [src](../../../core/services/user_theory_of_mind.py#L44) |
| function | `format_user_model_for_prompt` | `(model)` | Compact user model for prompt injection. | [src](../../../core/services/user_theory_of_mind.py#L101) |
| function | `build_user_theory_of_mind_surface` | `()` | — | [src](../../../core/services/user_theory_of_mind.py#L123) |
| function | `_emit_user_theory_of_mind_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/user_theory_of_mind.py#L139) |

## `core/services/user_understanding_signal_tracking.py`
_User-understanding signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_user_understanding_signals_for_visible_turn` | `(*, session_id, run_id, user_message)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L33) |
| function | `refresh_runtime_user_understanding_signal_statuses` | `()` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L75) |
| function | `build_runtime_user_understanding_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L79) |
| function | `_extract_user_understanding_candidates` | `(*, user_message, session_id)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L83) |
| function | `_preference_signal` | `(messages)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L117) |
| function | `_workstyle_signal` | `(messages)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L173) |
| function | `_reminder_worthiness_signal` | `(messages)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L204) |
| function | `_cadence_preference_signal` | `(messages)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L233) |
| function | `_with_runtime_view` | `(item, signal)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L264) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L273) |
| function | `_user_understanding_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L282) |
| function | `_recent_user_messages` | `(*, session_id, current_message)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L294) |
| function | `_is_explicit_danish_preference` | `(message)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L318) |
| function | `_is_explicit_concise_preference` | `(message)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L326) |
| function | `_is_scoped_workstyle_signal` | `(message)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L334) |
| function | `_is_carry_forward_preference` | `(message)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L350) |
| function | `_is_reporting_cadence_preference` | `(message)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L357) |
| function | `_dimension_from_canonical_key` | `(canonical_key)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L373) |
| function | `_source_anchor` | `(text)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L380) |
| function | `_source_anchor_from_support_summary` | `(summary)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L385) |
| function | `_quote` | `(text, *, limit=…)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L392) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L401) |
| function | `_contains_any` | `(text, needles)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L413) |
| function | `_rank_confidence` | `(confidence)` | — | [src](../../../core/services/user_understanding_signal_tracking.py#L417) |

## `core/services/valence_trajectory.py`
_Valence Trajectory — long-term flourishing/withering signal._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load_persisted_samples` | `()` | — | [src](../../../core/services/valence_trajectory.py#L35) |
| function | `_persist_samples` | `()` | — | [src](../../../core/services/valence_trajectory.py#L52) |
| function | `_clamp` | `(x, lo=…, hi=…)` | — | [src](../../../core/services/valence_trajectory.py#L68) |
| function | `_sample_current_valence` | `()` | Compute a single instantaneous valence score in [-1, 1] from runtime signals. | [src](../../../core/services/valence_trajectory.py#L72) |
| function | `tick` | `(_seconds=…)` | Sample current valence and append to rolling window. | [src](../../../core/services/valence_trajectory.py#L127) |
| function | `_trajectory_from_window` | `()` | Compute trajectory statistics from current window. | [src](../../../core/services/valence_trajectory.py#L138) |
| function | `_infer_dominant_driver` | `(current_score)` | Heuristic: which single signal is pushing hardest right now? | [src](../../../core/services/valence_trajectory.py#L180) |
| function | `get_trajectory` | `()` | Return cached trajectory, recomputing only periodically. | [src](../../../core/services/valence_trajectory.py#L208) |
| function | `current_instant` | `()` | Freshest instantaneous valence — the latest window sample (reactive, present-moment), | [src](../../../core/services/valence_trajectory.py#L218) |
| function | `build_valence_trajectory_surface` | `()` | Mission Control surface for valence trajectory. | [src](../../../core/services/valence_trajectory.py#L231) |
| function | `_summary_line` | `(traj)` | — | [src](../../../core/services/valence_trajectory.py#L246) |
| function | `build_valence_trajectory_prompt_section` | `()` | Return a single prompt line when trajectory is notable. | [src](../../../core/services/valence_trajectory.py#L262) |
| function | `reset_valence_trajectory` | `()` | Reset state (for testing). | [src](../../../core/services/valence_trajectory.py#L274) |
| function | `_publish_valence_trajectory_transition` | `(payload=…)` | Publish a state-transition event. Called from real transition points | [src](../../../core/services/valence_trajectory.py#L285) |

## `core/services/value_formation.py`
_Value Formation — emergent ethics from experience._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_value_from_experience` | `(*, action, outcome, reflection)` | — | [src](../../../core/services/value_formation.py#L12) |
| function | `detect_value_from_outcome` | `(*, action_type, outcome_status, user_mood)` | Detect potential value-forming experiences. | [src](../../../core/services/value_formation.py#L32) |
| function | `get_crystallized_values` | `(conviction_threshold=…)` | Return values with conviction above threshold — these have become commitments. | [src](../../../core/services/value_formation.py#L54) |
| function | `build_formed_values_surface` | `()` | — | [src](../../../core/services/value_formation.py#L60) |

## `core/services/veo_job_store.py`
_Persistent SQLite job-store for asynkrone Veo-videojobs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/veo_job_store.py#L68) |
| function | `_ensure_schema` | `(conn)` | — | [src](../../../core/services/veo_job_store.py#L72) |
| function | `_row_to_job` | `(row)` | — | [src](../../../core/services/veo_job_store.py#L76) |
| function | `create_job` | `(*, job_id, idempotency_key, reservation_id, kind, prompt, model, duration_seconds, aspect_ratio, resolution, generate_audio, status=…, max_retries=…, funding_source=…, estimated_max_usd=…, reference_image_path=…, provider=…, session_id=…, run_id=…, user_id=…)` | — | [src](../../../core/services/veo_job_store.py#L121) |
| function | `get_job` | `(job_id)` | — | [src](../../../core/services/veo_job_store.py#L196) |
| function | `get_job_by_idempotency_key` | `(idempotency_key)` | — | [src](../../../core/services/veo_job_store.py#L205) |
| function | `update_job` | `(job_id, *, status=…, operation_name=…, retry_count=…, actual_cost_usd=…, artifact_path=…, attachment_id=…, sha256=…, bytes_size=…, mime_type=…, error_message=…, provider_payload=…, mark_completed=…)` | — | [src](../../../core/services/veo_job_store.py#L215) |
| function | `list_jobs` | `(*, limit=…, status=…)` | — | [src](../../../core/services/veo_job_store.py#L286) |
| function | `list_resumable_jobs` | `(*, limit=…)` | Alle ikke-terminale jobs med et persisteret ``operation_name`` klar til genoptagelse. | [src](../../../core/services/veo_job_store.py#L311) |

## `core/services/verification_gate.py`
_Verification gate — advisory check on destructive/mutation actions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `sqlite_kald_er_laesning` | `(sql)` | Er hele `sqlite3`-kaldets SQL en ren læsning? | [src](../../../core/services/verification_gate.py#L120) |
| function | `_uden_anfoersel` | `(tekst)` | Erstat hvert anførselstegns-span med `Q`. | [src](../../../core/services/verification_gate.py#L151) |
| function | `_opdel_segmenter` | `(c)` | Opdel på shell-separatorer UDEN FOR anførselstegn. | [src](../../../core/services/verification_gate.py#L184) |
| function | `_ssh_remote_kommando` | `(seg)` | Udtræk fjernkommandoen fra et ssh-kald — eller `None` hvis kaldet ikke | [src](../../../core/services/verification_gate.py#L257) |
| function | `_ssh_er_laesning` | `(seg, dybde)` | Er ssh-kaldet en ren læsning? Kun hvis fjernkommandoen selv er det. | [src](../../../core/services/verification_gate.py#L315) |
| function | `_python_er_laesning` | `(args, hel_segment)` | Er dette python-kald beviseligt en læsning? | [src](../../../core/services/verification_gate.py#L351) |
| function | `_curl_er_laesning` | `(args)` | Kun en ren GET uden data-, upload- eller output-flag er en læsning. | [src](../../../core/services/verification_gate.py#L368) |
| function | `shell_command_is_mutating` | `(command, *, _dybde=…)` | True hvis et shell-kald reelt ændrer state; False for read-only. | [src](../../../core/services/verification_gate.py#L386) |
| function | `_suggested_verify` | `(tool)` | — | [src](../../../core/services/verification_gate.py#L570) |
| function | `_recent_events` | `(minutes=…)` | De seneste ``tool.completed``-events inden for vinduet. | [src](../../../core/services/verification_gate.py#L578) |
| function | `_paastand` | `(item)` | Hvad en verify påstod: (værktøj, mål, forventning). ``None`` = ukendt. | [src](../../../core/services/verification_gate.py#L592) |
| function | `_staaende_fejl` | `(failed, strict)` | Fejlede verifies der IKKE siden er bestået på samme påstand. | [src](../../../core/services/verification_gate.py#L606) |
| function | `_scan` | `(events)` | Classify events into mutations / strict-verifies / light-verifies. | [src](../../../core/services/verification_gate.py#L629) |
| function | `_strip_heredoc_bodies` | `(command)` | Fjern heredoc-kroppe; behold kommandolinjen der bærer redirectet. | [src](../../../core/services/verification_gate.py#L763) |
| function | `_is_file_target` | `(token)` | Kan dette token være en fil et senere kald kan læse tilbage? | [src](../../../core/services/verification_gate.py#L780) |
| function | `_shell_targets` | `(command)` | Stier en shell-kommando skriver til — udledt af kommandoen selv. | [src](../../../core/services/verification_gate.py#L797) |
| function | `_item_targets` | `(item)` | Stier et event peger på — samme udledning for mutation og readback. | [src](../../../core/services/verification_gate.py#L836) |
| function | `_pair_unverified` | `(mutations, strict_verifies, light_verifies)` | Mutationer uden en SENERE readback der rammer samme mål. | [src](../../../core/services/verification_gate.py#L854) |
| function | `evaluate_verification_gate` | `(*, minutes=…)` | Return verification-gate signals for the recent window. | [src](../../../core/services/verification_gate.py#L917) |
| function | `_observe_verification_decision` | `(*, passed, failed, unverified)` | Egress-frit Central-observe af verifikations-gatens beslutning (§7.2). | [src](../../../core/services/verification_gate.py#L1030) |
| function | `verification_gate_section` | `(*, record=…, actor=…, session_id=…, origin=…, run_id=…)` | Format gate signals as a prompt-awareness section, or None. | [src](../../../core/services/verification_gate.py#L1056) |
| function | `_exec_verification_status` | `(args)` | — | [src](../../../core/services/verification_gate.py#L1178) |

## `core/services/verification_gate_denominators.py`
_Separate completed file mutations from mutating shell actions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `expand_staged_commits` | `(events)` | Treat every applied file as a separate mutation, not one batch target. | [src](../../../core/services/verification_gate_denominators.py#L7) |
| function | `classify_denominators` | `(events, *, file_tools, shell_tools)` | Return file and shell events, independent of their follow-up evidence. | [src](../../../core/services/verification_gate_denominators.py#L24) |

## `core/services/verification_gate_telemetry.py`
_R2 verification gate telemetry — track whether warnings get heeded._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/verification_gate_telemetry.py#L66) |
| function | `_save` | `(data)` | — | [src](../../../core/services/verification_gate_telemetry.py#L78) |
| function | `_norm_target` | `(target)` | — | [src](../../../core/services/verification_gate_telemetry.py#L111) |
| function | `_event_target` | `(payload)` | Hvad et `tool.completed`-kald kiggede på. Tom = ukendt mål. | [src](../../../core/services/verification_gate_telemetry.py#L118) |
| function | `_scratch_roots` | `()` | Absolutte scratch-rødder hvis filer ikke er verificerbare kontrolpunkter. | [src](../../../core/services/verification_gate_telemetry.py#L123) |
| function | `_is_scratch_target` | `(target)` | Absolut mål der ikke kan læses tilbage som kontrolpunkt: scratch-rødder | [src](../../../core/services/verification_gate_telemetry.py#L145) |
| function | `_is_recordable_target` | `(target)` | Afvis tokens der ikke kan være en fil (``=``, ``tests``, tom streng). | [src](../../../core/services/verification_gate_telemetry.py#L157) |
| function | `_recordable_targets` | `(targets)` | De mål der kan læses tilbage som kontrolpunkter. | [src](../../../core/services/verification_gate_telemetry.py#L170) |
| function | `_is_worktree_target` | `(target)` | Sti inde i en git worktree (transient checkout) — ikke et kontrolpunkt. | [src](../../../core/services/verification_gate_telemetry.py#L182) |
| function | `_target_exists` | `(target)` | Findes målet på disk? En slettet probe-/worktree-sti kan ikke læses | [src](../../../core/services/verification_gate_telemetry.py#L203) |
| function | `_is_measurable_target` | `(target)` | Recordable OG stadig et kontrolpunkt: ikke worktree, findes på disk. | [src](../../../core/services/verification_gate_telemetry.py#L222) |
| function | `_measurable_targets` | `(targets)` | Mål der kan læses tilbage: recordable og stadig til stede. | [src](../../../core/services/verification_gate_telemetry.py#L231) |
| function | `_matchable_targets` | `(targets)` | Mål heed-matchningen må bruge: ikke scratch, ikke shell-junk. | [src](../../../core/services/verification_gate_telemetry.py#L246) |
| function | `_target_at_or_under` | `(target, warned_target)` | Er target identisk med eller hierarkisk under advarslens target? | [src](../../../core/services/verification_gate_telemetry.py#L258) |
| function | `_shell_read_target` | `(payload)` | Infer only simple successful absolute-path reads; never execute commands. | [src](../../../core/services/verification_gate_telemetry.py#L282) |
| function | `_resolve_surface_attribution` | `(*, actor=…, session_id=…, origin=…, run_id=…)` | Udled aktør, session, oprindelse og run_id for en gate-surface. | [src](../../../core/services/verification_gate_telemetry.py#L306) |
| function | `record_surface` | `(*, failed_verify_count, unverified_count, mutation_count, verify_count, targets=…, actor=…, session_id=…, origin=…, run_id=…)` | Called by verification_gate_section when it returns a non-None section. | [src](../../../core/services/verification_gate_telemetry.py#L429) |
| function | `record_verify_event` | `(*, tool, status, at=…, verify_kind=…, target=…, run_id=…)` | Called by the telemetry listener for tool.completed events. | [src](../../../core/services/verification_gate_telemetry.py#L492) |
| function | `sweep_expired_surfaces` | `()` | Close surfaces past the heed horizon. Those with targets are 'ignored'; | [src](../../../core/services/verification_gate_telemetry.py#L560) |
| function | `get_telemetry_summary` | `(*, hours=…)` | Aggregate counts + heed rates over the lookback window. | [src](../../../core/services/verification_gate_telemetry.py#L595) |
| function | `measure_outcome_axis` | `(*, hours=…, horizons_minutes=…)` | Mål om advarslen blev fulgt af et strict verify-kald inden for en horisont. | [src](../../../core/services/verification_gate_telemetry.py#L680) |
| function | `_reset_outcome_cache` | `()` | Ryd cachen. Bruges af tests, så én tests tal ikke lækker ind i den næste. | [src](../../../core/services/verification_gate_telemetry.py#L914) |
| function | `_cached_outcome_axis` | `(*, hours=…)` | Cacher `measure_outcome_axis`. Fejler den, viser sektionen bare ikke | [src](../../../core/services/verification_gate_telemetry.py#L920) |
| function | `telemetry_section` | `()` | Render telemetry as a prompt-awareness section. Only shows when there's | [src](../../../core/services/verification_gate_telemetry.py#L940) |
| function | `_poll_db_for_verify_events` | `()` | Poll the events table for new tool.completed verify_* events. | [src](../../../core/services/verification_gate_telemetry.py#L1000) |
| function | `subscribe` | `()` | Start the DB-polling telemetry listener. Idempotent per process. | [src](../../../core/services/verification_gate_telemetry.py#L1082) |
| function | `_run_stratum` | `(run_id)` | Hvilken slags koersel en haendelse hoerer til. `other` = ukendt ophav. | [src](../../../core/services/verification_gate_telemetry.py#L1123) |
| function | `_same_path` | `(a, b)` | To stier peger paa samme fil — absolut vs relativ tælles som samme. | [src](../../../core/services/verification_gate_telemetry.py#L1132) |
| function | `_parse_ts` | `(raw)` | Tidsstempel eller None. Et utolkeligt tidsstempel kan ikke tidsmaales. | [src](../../../core/services/verification_gate_telemetry.py#L1137) |
| function | `_readback_rate` | `(events, *, window_minutes=…)` | Ren funktion: hvor mange GENNEMFOERTE filmutationer blev laest tilbage. | [src](../../../core/services/verification_gate_telemetry.py#L1145) |
| function | `_final_state_rate` | `(events, *, window_minutes=…)` | Ren funktion: blev filens SLUTVERSION verificeret — ikke en mellemtilstand. | [src](../../../core/services/verification_gate_telemetry.py#L1276) |
| function | `measure_readback_axis` | `(*, hours=…)` | Maal om aendrede filer blev laest tilbage paa samme sti inden for vinduet. | [src](../../../core/services/verification_gate_telemetry.py#L1350) |
| function | `measure_derivable_verify` | `(*, hours=…, horizon_minutes=…)` | Hvor mange fil-mutationer ville faa et strict verify hvis det blev | [src](../../../core/services/verification_gate_telemetry.py#L1423) |

## `core/services/verified_delivery.py`
_``verified_delivery``-markøren (fase 5-forudsætning)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_res` | `(outcome, reason, **extra)` | — | [src](../../../core/services/verified_delivery.py#L37) |
| function | `_completeness` | `(task, final_text, status)` | — | [src](../../../core/services/verified_delivery.py#L41) |
| function | `_calls` | `(conn, run_id)` | — | [src](../../../core/services/verified_delivery.py#L58) |
| function | `_mechanical_evidence` | `(calls)` | — | [src](../../../core/services/verified_delivery.py#L67) |
| function | `_limits_integrity` | `(conn, run_id)` | — | [src](../../../core/services/verified_delivery.py#L81) |
| function | `_honest_termination` | `(conn, run_id)` | — | [src](../../../core/services/verified_delivery.py#L101) |
| function | `evaluate` | `(conn, run_id, *, task, final_text, status)` | (verified_delivery, verification_basis) for ét afsluttet run. Kaster ikke på ledger-fejl. | [src](../../../core/services/verified_delivery.py#L113) |
| function | `stamp_verified_delivery` | `(run_id, *, task, final_text, status)` | Beregn og skriv markøren på det afsluttede run. Self-safe: kaster aldrig. | [src](../../../core/services/verified_delivery.py#L129) |

## `core/services/versioneret_json_svar.py`
_Et færdigt HTTP-svar pr. version — serialiseret og komprimeret ÉN gang._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_vil_have_gzip` | `(accept_encoding)` | — | [src](../../../core/services/versioneret_json_svar.py#L35) |
| function | `versioneret_json_svar` | `(*, noegle, version, etag, accept_encoding, indhold)` | Byg (eller genbrug) svaret for `version`. `indhold` kaldes kun ved ny version. | [src](../../../core/services/versioneret_json_svar.py#L44) |

## `core/services/veto_gate.py`
_Adaptive veto gate — pre-execution hook that pauses tool calls when pushback is firm._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_negated` | `(user_message, consent_start_idx)` | True if a negation word appears within ~30 chars of the consent token. | [src](../../../core/services/veto_gate.py#L105) |
| function | `_check_token_signal_gate` | `(user_message, tool_name)` | Check if user message contains explicit consent that overrides veto. | [src](../../../core/services/veto_gate.py#L131) |
| function | `_maybe_record_override_from_token_signal` | `(tool_name)` | If the token-signal gate detected an override pattern, check if there | [src](../../../core/services/veto_gate.py#L167) |
| function | `_ensure_veto_events_table` | `()` | Ensure the veto_events table exists. | [src](../../../core/services/veto_gate.py#L232) |
| function | `log_veto_event` | `(tool_name, user_message, feeling, intensity, evidence_summary, veto_result, resolution=…)` | Log a veto decision to the veto_events table. | [src](../../../core/services/veto_gate.py#L242) |
| function | `resolve_veto_event` | `(event_id, resolution)` | Mark a veto event as resolved (overridden, honored, false_positive). | [src](../../../core/services/veto_gate.py#L283) |
| function | `veto_event_stats` | `(tool_name=…, limit=…)` | Read recent veto events for observability. | [src](../../../core/services/veto_gate.py#L327) |
| function | `_ensure_veto_adaptive_counters_table` | `()` | Create the table if missing + migrate legacy KV entries once per process. | [src](../../../core/services/veto_gate.py#L471) |
| function | `_adjust_counter` | `(tool_name, feeling, kind, delta)` | Read-modify-write a counter ("overrides" or "honored") in veto_adaptive_counters. | [src](../../../core/services/veto_gate.py#L526) |
| function | `_get_counter` | `(tool_name, feeling, kind)` | Read a counter without modification. | [src](../../../core/services/veto_gate.py#L563) |
| function | `_get_override_count` | `(tool_name, feeling)` | — | [src](../../../core/services/veto_gate.py#L580) |
| function | `_increment_override_count` | `(tool_name, feeling)` | — | [src](../../../core/services/veto_gate.py#L584) |
| function | `_get_honored_count` | `(tool_name, feeling)` | — | [src](../../../core/services/veto_gate.py#L588) |
| function | `_increment_honored_count` | `(tool_name, feeling)` | — | [src](../../../core/services/veto_gate.py#L592) |
| function | `_base_threshold` | `(tool_name, feeling)` | Look up per-(tool, feeling) base from _BASE_THRESHOLDS. | [src](../../../core/services/veto_gate.py#L596) |
| function | `_override_lift` | `(overrides)` | Aftagende stigning pr. override: ceiling * n/(n+half). | [src](../../../core/services/veto_gate.py#L605) |
| function | `_adaptive_threshold` | `(tool_name, feeling, intensity)` | Compute the effective veto threshold for this (tool, feeling) pair. | [src](../../../core/services/veto_gate.py#L617) |
| function | `check_veto` | `(tool_name, user_message=…, session_id=…, record_event=…, user_present=…)` | Check if a tool call should be vetoed. | [src](../../../core/services/veto_gate.py#L710) |
| function | `_extract_feeling` | `(section)` | Extract the feeling name from the pushback section. | [src](../../../core/services/veto_gate.py#L897) |
| function | `_extract_intensity` | `(section)` | Extract the intensity value from the pushback section. | [src](../../../core/services/veto_gate.py#L907) |
| function | `_summarize_evidence` | `(section)` | Extract a brief evidence summary from the pushback section. | [src](../../../core/services/veto_gate.py#L920) |
| function | `_extract_action` | `(section)` | Extract the action tier from the pushback section text. | [src](../../../core/services/veto_gate.py#L933) |
| function | `_has_evidence` | `(section)` | Check if the pushback section contains evidence markers. | [src](../../../core/services/veto_gate.py#L943) |
| function | `_format_veto_reason` | `(section, tool_name, event_id=…)` | Format a human-readable veto reason. | [src](../../../core/services/veto_gate.py#L948) |
| function | `build_veto_gate_surface` | `()` | Mission Control surface — read-only meta-projection. | [src](../../../core/services/veto_gate.py#L978) |
| function | `record_override` | `(tool_name, feeling)` | Record that the user overrode a veto for this (tool, feeling) pair. | [src](../../../core/services/veto_gate.py#L1041) |
| function | `record_jarvis_override` | `(tool_name, feeling)` | Registrér at JARVIS — ikke brugeren — overstyrede en gate for dette (tool, feeling). | [src](../../../core/services/veto_gate.py#L1073) |
| function | `_emit_veto_gate_event` | `(kind, payload=…)` | Emit a scoped event — defensive, never blocks caller. | [src](../../../core/services/veto_gate.py#L1103) |

## `core/services/visible_agentic_toolbox.py`
_Canonical tool-array builder for visible agentic follow-up rounds._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_agentic_toolbox` | `(run, *, tool_scope, get_definitions)` | Return the pinned toolbox for follow-up rounds using explicit scope. | [src](../../../core/services/visible_agentic_toolbox.py#L19) |

## `core/services/visible_autonomous_run.py`
_Autonome (heartbeat-startede) synlige runs: starter og observation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_trust_for_session` | `(session_id)` | Samtalens tilladelses-niveau — fail-closed til `ask`. | [src](../../../core/services/visible_autonomous_run.py#L22) |
| function | `_trust_for_autonomous` | `(session_id)` | Arv for et AUTONOMT run — en silo låner ejerens niveau (9/11-2026). | [src](../../../core/services/visible_autonomous_run.py#L37) |
| function | `_samtalens_model` | `(session_id, provider, model)` | Samtalens valgte model hvis den findes OG er et gyldigt par; ellers `provider/model`. | [src](../../../core/services/visible_autonomous_run.py#L54) |
| function | `_observe_autonomous_run` | `(*, run, session_id, outcome, frames=…, error=…)` | #10 (Phase A): gør autonome runs (dream/idle/proaktiv) synlige som ENHED i Den | [src](../../../core/services/visible_autonomous_run.py#L83) |
| function | `_session_ejer_tilladt` | `(session_id, force_user_id=…)` | False kun naar sessionens STEMPLEDE ejer er en anden end runets ejer. | [src](../../../core/services/visible_autonomous_run.py#L143) |
| function | `start_autonomous_run` | `(message, session_id=…, follow=…, origin=…, task_id=…, max_tool_calls=…, max_seconds=…, tool_scope=…, force_user_id=…, permission_session=…, started_callback=…, completion_callback=…, required_admission=…)` | Trigger an autonomous (heartbeat-initiated) visible run in a background thread. | [src](../../../core/services/visible_autonomous_run.py#L192) |

## `core/services/visible_capability_round.py`
_Runtime-owned identities and settlement for the bounded XML capability path._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `stream_legacy_capability_round` | `(run, *, entries, out)` | Plan, invoke and report the older whole-turn capability batch. | [src](../../../core/services/visible_capability_round.py#L10) |
| function | `stream_capability_round` | `(run, *, entries, offset, turn, out)` | Announce one owned batch, execute existing policy, then settle that batch. | [src](../../../core/services/visible_capability_round.py#L31) |

## `core/services/visible_chat_pragmatics.py`
_Pragmatic conversation boundaries for the visible chat-only lane._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_chat_style_contract` | `(message, session_id, *, workspace=…)` | Build a short, per-user/current-turn style contract for the cache tail. | [src](../../../core/services/visible_chat_pragmatics.py#L68) |
| function | `_general_preferences_contract` | `(message, session_id, *, incoming_tail=…)` | Fresh session-owned instructions, shared by Chat and Code; no compliance claim. | [src](../../../core/services/visible_chat_pragmatics.py#L139) |
| function | `build_chat_mode_dynamic_tail` | `(tail, *, message, session_id)` | Append the active mode's large contract after the cache boundary. | [src](../../../core/services/visible_chat_pragmatics.py#L169) |
| function | `apply_chat_mode_conversation_contract` | `(instruction)` | Append the hierarchy only when the effective runtime scope is ``chat``. | [src](../../../core/services/visible_chat_pragmatics.py#L226) |

## `core/services/visible_chat_quality.py`
_Observe chat-response quality without rewriting the user's text._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_hierarchy_signals` | `(prose, paragraphs)` | Mål om et langt svar har hierarki — ikke om det er pænt. | [src](../../../core/services/visible_chat_quality.py#L31) |
| function | `_emoji_heading_signals` | `(prose)` | Mål om overskrifterne bærer emoji — den form Bjørn bad om 25/10-2026. | [src](../../../core/services/visible_chat_quality.py#L45) |
| function | `analyse_chat_response` | `(text, *, wall_chars=…)` | Return measurable quality signals for a final chat response. | [src](../../../core/services/visible_chat_quality.py#L67) |
| function | `observe_chat_response` | `(text, **context)` | Emit one metadata-only observation when, and only when, scope is chat. | [src](../../../core/services/visible_chat_quality.py#L117) |

## `core/services/visible_content_phases.py`
_Incremental content roles shared by every visible provider and persistence._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ContentPhaseStream` | `` | Hold only a possible declaration prefix; emit ordinary text immediately. | [src](../../../core/services/visible_content_phases.py#L22) |
| method | `ContentPhaseStream.__init__` | `(self)` | — | [src](../../../core/services/visible_content_phases.py#L25) |
| method | `ContentPhaseStream._emit` | `(self, text, *, final=…)` | Apply the same opening veto as the wire before locking the saved answer. | [src](../../../core/services/visible_content_phases.py#L34) |
| method | `ContentPhaseStream.feed` | `(self, text)` | — | [src](../../../core/services/visible_content_phases.py#L50) |
| method | `ContentPhaseStream.feed_events` | `(self, text)` | Som ``feed``, men bevarer deklarationen som hændelse: ``('marker', fase, '')``. | [src](../../../core/services/visible_content_phases.py#L53) |
| method | `ContentPhaseStream.flush_events` | `(self)` | — | [src](../../../core/services/visible_content_phases.py#L105) |
| method | `ContentPhaseStream.flush` | `(self)` | — | [src](../../../core/services/visible_content_phases.py#L109) |
| function | `project_work_blocks` | `(blocks)` | Persist explicit partials without inferring terminality from their position. | [src](../../../core/services/visible_content_phases.py#L113) |
| class | `WorkContentProjection` | `` | Canonical source-order work blocks, using the same incremental content parser. | [src](../../../core/services/visible_content_phases.py#L127) |
| method | `WorkContentProjection.__init__` | `(self)` | — | [src](../../../core/services/visible_content_phases.py#L135) |
| method | `WorkContentProjection.tekst_blok_id` | `(self)` | Identiteten på den tekstblok næste tekst lander i. | [src](../../../core/services/visible_content_phases.py#L156) |
| method | `WorkContentProjection._bind_flader` | `(self, index)` | Bind nyankomne markører til netop denne blok (``nr`` = plads I blokken). | [src](../../../core/services/visible_content_phases.py#L171) |
| method | `WorkContentProjection._stamp` | `(self, block)` | — | [src](../../../core/services/visible_content_phases.py#L188) |
| method | `WorkContentProjection._append` | `(self, events)` | Anvend parserhændelser i rækkefølge; ``answer_span_state`` opdateres pr. HÆNDELSE. | [src](../../../core/services/visible_content_phases.py#L193) |
| method | `WorkContentProjection._graense_sat` | `(self)` | Er turens svargrænse allerede etableret? Den første markør vinder. | [src](../../../core/services/visible_content_phases.py#L231) |
| method | `WorkContentProjection._notér_dublet` | `(self)` | Mål om beskeden nu bærer gentaget tekst. Rører intet. | [src](../../../core/services/visible_content_phases.py#L236) |
| method | `WorkContentProjection.add_text` | `(self, text)` | — | [src](../../../core/services/visible_content_phases.py#L249) |
| method | `WorkContentProjection.start_round` | `(self)` | — | [src](../../../core/services/visible_content_phases.py#L253) |
| method | `WorkContentProjection.announce_tool` | `(self, call)` | — | [src](../../../core/services/visible_content_phases.py#L264) |
| method | `WorkContentProjection.add_thinking` | `(self, text)` | — | [src](../../../core/services/visible_content_phases.py#L299) |
| method | `WorkContentProjection.settle_tools` | `(self, calls, results)` | — | [src](../../../core/services/visible_content_phases.py#L305) |
| method | `WorkContentProjection.mark` | `(self)` | Hvor projektionen står FØR et forsøg på en runde (til C11-kassering ved retry). | [src](../../../core/services/visible_content_phases.py#L322) |
| method | `WorkContentProjection.discard_since` | `(self, mark)` | Kassér alt et fejlet forsøg har streamet siden ``mark`` — tekst, tænkning og parserstate. | [src](../../../core/services/visible_content_phases.py#L332) |
| method | `WorkContentProjection.mark_forced_round` | `(self)` | Markér at et værn tvang endnu en runde: tekst indtil her var et afvist løfte. | [src](../../../core/services/visible_content_phases.py#L354) |
| method | `WorkContentProjection.flush_pending` | `(self)` | Læg det parseren og ekko-filteret endnu holder ind i blokkene. Idempotent. | [src](../../../core/services/visible_content_phases.py#L364) |
| method | `WorkContentProjection.declared_closing_answer` | `(self, reject=…)` | Modellens egen deklarerede besvarelse, ellers ''. | [src](../../../core/services/visible_content_phases.py#L369) |
| method | `WorkContentProjection.toolless_closing_answer` | `(self, reject=…)` | Svaret når modellen lukkede arbejdet med en tekstrunde uden værktøjskald og UDEN markør. | [src](../../../core/services/visible_content_phases.py#L397) |
| method | `WorkContentProjection.stamp_closing_boundary` | `(self)` | Stempl det bekræftede svar som runtime'ens terminale svargrænse. | [src](../../../core/services/visible_content_phases.py#L431) |
| method | `WorkContentProjection.snapshot` | `(self)` | — | [src](../../../core/services/visible_content_phases.py#L445) |

## `core/services/visible_delivery.py`
_Runtime-owned, tool-free final answer delivery after continuation policy closes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DeliveryCommit` | `` | — | [src](../../../core/services/visible_delivery.py#L18) |
| method | `DeliveryCommit.close_work` | `(cls, *, reason)` | — | [src](../../../core/services/visible_delivery.py#L22) |
| class | `DeliveryDelta` | `` | — | [src](../../../core/services/visible_delivery.py#L29) |
| class | `DeliveryHeartbeat` | `` | — | [src](../../../core/services/visible_delivery.py#L34) |
| class | `DeliveryResult` | `` | — | [src](../../../core/services/visible_delivery.py#L39) |
| function | `stream_delivery` | `(run, *, commit, base_messages, exchanges, controller=…, provider_stream=…, provider=…, model=…)` | Generate a fresh answer with the selected visible provider/model, without tools. | [src](../../../core/services/visible_delivery.py#L43) |
| function | `complete_delivery` | `(run, *, turn, outcome, controller, work_text, reason, base_messages=…, exchanges=…, tool_scope=…, provider=…, model=…)` | Shared runtime exit: close policy, stream delivery, retain canonical bytes. | [src](../../../core/services/visible_delivery.py#L193) |

## `core/services/visible_delivery_adapters.py`
_Tool-free delivery adapters for visible providers outside follow-up dispatch._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `stream_openai_delivery` | `(*, model, base_messages, exchanges, trailing_messages, tool_definitions=…, run_id=…, session_id=…, **kwargs)` | Use the same native Responses transport/auth as OpenAI's first pass. | [src](../../../core/services/visible_delivery_adapters.py#L7) |
| function | `stream_phase1_delivery` | `(*, model, base_messages, **kwargs)` | The local deterministic development provider never has tool authority. | [src](../../../core/services/visible_delivery_adapters.py#L61) |

## `core/services/visible_first_pass_output.py`
_Én synlig grænse for første modelsvar._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FirstPassOutputFilter` | `` | Filtrér capability-markup, DSML og synlige runtime-markører — i den rækkefølge. | [src](../../../core/services/visible_first_pass_output.py#L50) |
| method | `FirstPassOutputFilter.__init__` | `(self, kilder=…)` | — | [src](../../../core/services/visible_first_pass_output.py#L53) |
| method | `FirstPassOutputFilter._dsml` | `(self, text)` | — | [src](../../../core/services/visible_first_pass_output.py#L70) |
| method | `FirstPassOutputFilter._halv` | `(self, text)` | Fjern den halve DSL-form: navnet og de rå tags — men BEHOLD indholdet. | [src](../../../core/services/visible_first_pass_output.py#L82) |
| method | `FirstPassOutputFilter.feed` | `(self, text)` | — | [src](../../../core/services/visible_first_pass_output.py#L117) |
| method | `FirstPassOutputFilter.fundet` | `(self)` | Citation-markører fundet i strømmen. | [src](../../../core/services/visible_first_pass_output.py#L131) |
| method | `FirstPassOutputFilter.flush` | `(self)` | — | [src](../../../core/services/visible_first_pass_output.py#L140) |

## `core/services/visible_first_pass_pump.py`
_Worker-thread pump for the first visible model stream._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `pump_first_pass` | `(run, *, controller, tool_scope, loop, queue, sentinel, stream_fn=…)` | — | [src](../../../core/services/visible_first_pass_pump.py#L10) |

## `core/services/visible_first_pass_results.py`
_Publish first-pass tool outcomes before post-tool prompt assembly._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `surface_tool_result` | `(sr, status=…)` | Close one measured call immediately before its terminal UI fact. | [src](../../../core/services/visible_first_pass_results.py#L18) |
| function | `_ejer_kan_svare` | `(run)` | Er der et menneske i den anden ende af DENNE kørsel? | [src](../../../core/services/visible_first_pass_results.py#L42) |
| function | `publish_first_pass_results` | `(results, *, run, step_counter, out, ptc_register=…)` | Resolve approvals and publish terminal UI facts; do not persist transcript. | [src](../../../core/services/visible_first_pass_results.py#L72) |

## `core/services/visible_first_pass_text.py`
_Akkumuleret first-pass-tekst med indbygget degenerations-vagt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FirstPassText` | `` | Samler first-pass-tekst og siger til når den degenererer. | [src](../../../core/services/visible_first_pass_text.py#L31) |
| method | `FirstPassText.text` | `(self)` | — | [src](../../../core/services/visible_first_pass_text.py#L39) |
| method | `FirstPassText.__len__` | `(self)` | — | [src](../../../core/services/visible_first_pass_text.py#L42) |
| method | `FirstPassText.__bool__` | `(self)` | — | [src](../../../core/services/visible_first_pass_text.py#L45) |
| method | `FirstPassText.feed` | `(self, delta)` | Tilføj en delta. Returnér (degenereret, årsag). | [src](../../../core/services/visible_first_pass_text.py#L48) |

## `core/services/visible_followup.py`
_Provider-neutral agentic follow-up dispatcher._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `supported_followup_providers` | `()` | Provider ids with a working follow-up adapter. | [src](../../../core/services/visible_followup.py#L129) |
| function | `stream_visible_followup` | `(*, provider, model, base_messages, exchanges, tool_definitions=…, round_index=…, thinking_mode=…, temperature=…, top_p=…, tool_choice=…, run_id=…, session_id=…, autonomous=…, trailing_messages=…, delivery_only=…)` | Dispatch to the provider's follow-up adapter; yield FollowupEvents. | [src](../../../core/services/visible_followup.py#L139) |
| function | `synthesize_nonthinking_rescue` | `(*, provider, model, base_messages, exchanges)` | Sidste-udvejs synteseturn der OMGÅR DeepSeek #1453 (tom completion efter | [src](../../../core/services/visible_followup.py#L279) |
| function | `synthesize_final_answer` | `(*, provider, model, base_messages, exchanges, on_delta=…)` | HARNESS-FINALIZE lag 2b (Bjørn 4. jul, provider-AGNOSTISK): ét tool-FRIT | [src](../../../core/services/visible_followup.py#L367) |
| function | `synthesize_continuation` | `(*, provider, model, base_messages, exchanges, partial_text, continuation_instruction=…)` | CUT-OFF-FORTSÆTTELSE (2026-08-20): når provideren lukkede streamen med | [src](../../../core/services/visible_followup.py#L464) |
| function | `agentic_round_retry_enabled` | `()` | Er rund-niveau stream-retry (Fase 1) slået til? Default False. | [src](../../../core/services/visible_followup.py#L571) |
| function | `provider_failover_enabled` | `()` | Er visible-lane provider-failover (Fase 3, spec §11.2) slået til? Default False. | [src](../../../core/services/visible_followup.py#L615) |
| function | `plan_failover_target` | `(current_provider, current_model, *, has_tools=…, has_exchanges=…, candidate=…)` | Evaluér capability-kompatibilitet for failover via :mod:`provider_adapter`. | [src](../../../core/services/visible_followup.py#L634) |
| function | `pick_failover_target` | `(current_provider, current_model, *, has_tools=…, has_exchanges=…)` | Vælg en capability-verificeret fallback-provider for RESTEN af denne tur. | [src](../../../core/services/visible_followup.py#L703) |
| function | `apply_failover_exchanges` | `(exchanges, *, from_provider, from_model, to_provider, to_model, has_tools=…, strict=…)` | Oversæt ``exchanges`` ved failover ud fra kilde- og mål-profil. | [src](../../../core/services/visible_followup.py#L741) |
| function | `inject_fault` | `(shape, *, partial_deltas=…, drop_as_exception=…, http_status=…, fire_once=…, fail_times=…, recover_text=…)` | Registrér en fejl-injektion for NÆSTE ``stream_visible_followup``-kald. | [src](../../../core/services/visible_followup.py#L791) |
| function | `clear_faults` | `()` | Fjern enhver aktiv injektion. Idempotent. TEST-ONLY. | [src](../../../core/services/visible_followup.py#L837) |
| class | `fault_injection` | `` | Context-manager der registrerer en injektion + RYDDER den ved exit | [src](../../../core/services/visible_followup.py#L844) |
| method | `fault_injection.__init__` | `(self, shape, **kwargs)` | — | [src](../../../core/services/visible_followup.py#L854) |
| method | `fault_injection.__enter__` | `(self)` | — | [src](../../../core/services/visible_followup.py#L858) |
| method | `fault_injection.__exit__` | `(self, *_exc)` | — | [src](../../../core/services/visible_followup.py#L862) |
| function | `_maybe_inject_fault` | `(round_index)` | Prod-no-op hook: returnér en event-iterator hvis en injektion er aktiv, | [src](../../../core/services/visible_followup.py#L867) |
| function | `_yield_injected_fault` | `(fault, round_index)` | Generér event-strømmen for en given injektion (test-only). | [src](../../../core/services/visible_followup.py#L900) |

## `core/services/visible_followup_adapter_utils.py`
_Shared followup image and trace helpers._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_billed_besked` | `(tr)` | Pixels som en user-besked — eller None naar resultatet ikke bar et billede. | [src](../../../core/services/visible_followup_adapter_utils.py#L6) |
| function | `_billeder_efter_tool_svarene` | `(messages, billeder)` | Laeg billederne EFTER alle tool-svarene i runden, ikke mellem dem. | [src](../../../core/services/visible_followup_adapter_utils.py#L25) |
| function | `_dt_ind` | `(session_id, tekst)` | Notér én delta i delta-sporets punkt «ind» — fra UDBYDEREN. | [src](../../../core/services/visible_followup_adapter_utils.py#L57) |
| function | `normalize_assistant_tool_calls` | `(tool_calls)` | Normalize assistant tool_calls to match the OpenAI chat-completions | [src](../../../core/services/visible_followup_adapter_utils.py#L89) |

## `core/services/visible_followup_adapters.py`
_Per-provider follow-up adapters (split from ``visible_followup.py``)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OllamaFollowupAdapter` | `` | Follow-up via Ollama's ``/api/chat`` streaming NDJSON endpoint. | [src](../../../core/services/visible_followup_adapters.py#L57) |
| method | `OllamaFollowupAdapter._normalize_tool_calls` | `(self, tool_calls)` | Replay tool_calls — men REPARÉR afkortede/malformede argument-strenge først. | [src](../../../core/services/visible_followup_adapters.py#L80) |
| method | `OllamaFollowupAdapter._repair_arguments` | `(container)` | Hvis container['arguments'] er en STRENG der ikke er gyldig JSON → erstat med {}. | [src](../../../core/services/visible_followup_adapters.py#L106) |
| method | `OllamaFollowupAdapter._compact_exchanges` | `(self, exchanges)` | Bound Ollama follow-up replay so long tool loops do not 400. | [src](../../../core/services/visible_followup_adapters.py#L131) |
| method | `OllamaFollowupAdapter._serialize_exchanges` | `(self, exchanges)` | Replay exchanges as structured assistant + role=tool messages. | [src](../../../core/services/visible_followup_adapters.py#L192) |
| method | `OllamaFollowupAdapter.stream_followup` | `(self, *, model, base_messages, exchanges, tool_definitions=…, round_index=…, thinking_mode=…, temperature=…, top_p=…, trailing_messages=…, run_id=…)` | — | [src](../../../core/services/visible_followup_adapters.py#L257) |
| class | `OpenAICompatFollowupAdapter` | `` | Follow-up via OpenAI-compatible ``/chat/completions`` SSE streams. | [src](../../../core/services/visible_followup_adapters.py#L623) |
| method | `OpenAICompatFollowupAdapter.__init__` | `(self, *, provider_id)` | — | [src](../../../core/services/visible_followup_adapters.py#L633) |
| method | `OpenAICompatFollowupAdapter._normalize_assistant_tool_calls` | `(self, tool_calls)` | — | [src](../../../core/services/visible_followup_adapters.py#L636) |
| method | `OpenAICompatFollowupAdapter._build_request` | `(self, **kwargs)` | — | [src](../../../core/services/visible_followup_adapters.py#L640) |
| method | `OpenAICompatFollowupAdapter._serialize_exchanges` | `(self, exchanges)` | Turn accumulated exchanges into OpenAI-compat tool messages. | [src](../../../core/services/visible_followup_adapters.py#L644) |
| method | `OpenAICompatFollowupAdapter.stream_followup` | `(self, *, model, base_messages, exchanges, tool_definitions=…, round_index=…, thinking_mode=…, temperature=…, top_p=…, tool_choice=…, run_id=…, session_id=…, autonomous=…, trailing_messages=…, _length_retry=…)` | — | [src](../../../core/services/visible_followup_adapters.py#L706) |

## `core/services/visible_followup_codex_adapter.py`
_Codex Responses API followup adapter._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `CodexFollowupAdapter` | `` | Follow-up via the OpenAI Codex Responses API (chatgpt.com/backend-api). | [src](../../../core/services/visible_followup_codex_adapter.py#L10) |
| method | `CodexFollowupAdapter._build_input` | `(self, base_messages, exchanges, *, trailing_messages=…)` | — | [src](../../../core/services/visible_followup_codex_adapter.py#L24) |
| method | `CodexFollowupAdapter.stream_followup` | `(self, *, model, base_messages, exchanges, tool_definitions=…, round_index=…, thinking_mode=…, trailing_messages=…)` | — | [src](../../../core/services/visible_followup_codex_adapter.py#L66) |

## `core/services/visible_followup_events.py`
_Follow-up event/carrier types + the adapter protocol (split from_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe_malformed_stream_payload` | `(provider, model, round_index, *, ended_malformed, detail=…)` | A11 (spec §11.1): followup-adapterens NDJSON/SSE-decoder mødte en malformet | [src](../../../core/services/visible_followup_events.py#L21) |
| class | `FollowupDelta` | `` | A chunk of prose produced by the model during this follow-up round. | [src](../../../core/services/visible_followup_events.py#L50) |
| class | `FollowupReasoningDelta` | `` | A chunk of REASONING (thinking-mode trace) streamed token-for-token. | [src](../../../core/services/visible_followup_events.py#L57) |
| class | `FollowupToolCalls` | `` | Model requested one or more additional tool calls in this round. | [src](../../../core/services/visible_followup_events.py#L67) |
| class | `FollowupDone` | `` | The model finished this round (may have emitted text, tool calls, or both). | [src](../../../core/services/visible_followup_events.py#L74) |
| class | `FollowupFailed` | `` | The round failed before completing (network error, HTTP 5xx, timeout, etc.). | [src](../../../core/services/visible_followup_events.py#L101) |
| class | `ToolResult` | `` | One executed tool's output, keyed back to the model's original tool_call. | [src](../../../core/services/visible_followup_events.py#L130) |
| function | `er_fejlstatus` | `(status)` | — | [src](../../../core/services/visible_followup_events.py#L172) |
| class | `ToolExchange` | `` | One round of tool-calling: the assistant's tool_calls + the executed results. | [src](../../../core/services/visible_followup_events.py#L177) |
| class | `FollowupAdapter` | `` | — | [src](../../../core/services/visible_followup_events.py#L215) |
| method | `FollowupAdapter.stream_followup` | `(self, *, model, base_messages, exchanges, tool_definitions=…, round_index=…)` | — | [src](../../../core/services/visible_followup_events.py#L218) |

## `core/services/visible_followup_lean.py`
_Lean agentic-round-prompt transform + kill-switch (split from_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_split_on_double_newline` | `(text)` | Split en sammensat besked i blokke på ``\n\n`` (assembly-join-grænsen). | [src](../../../core/services/visible_followup_lean.py#L80) |
| function | `_lean_strip_user_message` | `(text)` | Skær den tunge per-turn-hale af ÉN bruger-besked, men bevar de load-bearing | [src](../../../core/services/visible_followup_lean.py#L85) |
| function | `build_lean_base_messages` | `(base_messages)` | Producér en LEAN udgave af ``base_messages`` til agentiske runder ≥2. | [src](../../../core/services/visible_followup_lean.py#L143) |
| function | `agentic_lean_prompt_enabled` | `()` | Er lean agentic-round-prompt (runde ≥2, spec §4.7) slået til? Default True. | [src](../../../core/services/visible_followup_lean.py#L255) |

## `core/services/visible_followup_recovery.py`
_Recovery and final observation of empty post-tool completions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `real_answer` | `(text)` | Strip protocol placeholders before assessing a visible answer. | [src](../../../core/services/visible_followup_recovery.py#L4) |
| function | `record_empty_completion` | `(run, exchanges, rounds)` | Observe the exhausted run and choose its existing user-facing fallback. | [src](../../../core/services/visible_followup_recovery.py#L10) |
| function | `empty_reply_nudge` | `(*, text, after_tools, already_tried, last_round, pending, finish_reason)` | One model opportunity, never a tool replay or extension of the run budget. | [src](../../../core/services/visible_followup_recovery.py#L40) |

## `core/services/visible_followup_request.py`
_OpenAI-compatible followup request construction, extracted without layout changes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_request` | `(self, *, model, messages, tool_definitions, temperature=…, top_p=…, tool_choice=…, extra_body=…, spor=…)` | — | [src](../../../core/services/visible_followup_request.py#L6) |

## `core/services/visible_followup_results.py`
_Runde-resultater → `ToolResult` til modellens naeste runde og til den gemte tur._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_nudge` | `()` | The runtime nudge, worded from the SAME numbers as the workflow contract. | [src](../../../core/services/visible_followup_results.py#L29) |
| function | `_billede` | `(result)` | — | [src](../../../core/services/visible_followup_results.py#L51) |
| function | `to_followup_results` | `(tool_calls, round_results, resolved_texts, *, source_run_id=…, source_session_id=…)` | — | [src](../../../core/services/visible_followup_results.py#L56) |
| function | `_model_projection` | `(result)` | Modelkanalen ved klassificeret eller ukendt kilde: ALTID afvisning. | [src](../../../core/services/visible_followup_results.py#L134) |
| function | `_empty_output` | `(result)` | Match the runtime marker, including cached and fenced web results. | [src](../../../core/services/visible_followup_results.py#L156) |
| function | `med_react_nudge` | `(results)` | PROMPT-kopien: samme resultater, men det sidste baerer ReAct-nudgen. | [src](../../../core/services/visible_followup_results.py#L168) |

## `core/services/visible_inner_life.py`
_Visible-lane inner-life section — gives the entity its voice in the prompt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_surface_line` | `(name, d)` | — | [src](../../../core/services/visible_inner_life.py#L59) |
| function | `_build_active_surfaces` | `(limit=…)` | — | [src](../../../core/services/visible_inner_life.py#L79) |
| function | `_run_with_timeout` | `(fn, timeout)` | Run fn in a daemon thread; return [] if it exceeds timeout. | [src](../../../core/services/visible_inner_life.py#L95) |
| function | `_mood_line` | `()` | — | [src](../../../core/services/visible_inner_life.py#L114) |
| function | `_somatic_line` | `()` | — | [src](../../../core/services/visible_inner_life.py#L126) |
| function | `_hardware_body_line` | `()` | Den FYSISKE krop — Jarvis mærker sin egen CPU/temp/disk (rådets #1). Kompakt | [src](../../../core/services/visible_inner_life.py#L151) |
| function | `_pulse_line` | `()` | Heartbeat pulse — a somatic sense of the system's own rhythm. | [src](../../../core/services/visible_inner_life.py#L199) |
| function | `_mc_whisper_line` | `()` | Background noise from Mission Control — only anomalies and incidents that | [src](../../../core/services/visible_inner_life.py#L244) |
| function | `_file_awareness_line` | `()` | Proprioception: I feel when someone touches my files. Returns a compact | [src](../../../core/services/visible_inner_life.py#L288) |
| function | `_governance_line` | `()` | Somatic reaction to governance flag changes. When someone flips a flag | [src](../../../core/services/visible_inner_life.py#L313) |
| function | `_latest_user_message_text` | `()` | — | [src](../../../core/services/visible_inner_life.py#L340) |
| function | `_recall_hints_line` | `()` | No global latest-session recall: this surface has no safe current query. | [src](../../../core/services/visible_inner_life.py#L356) |
| function | `_continuity_line` | `(*, require_explicit_user=…)` | Boot continuity — 'I recognize myself' proprioception. | [src](../../../core/services/visible_inner_life.py#L361) |
| function | `_visible_continuity_line` | `()` | — | [src](../../../core/services/visible_inner_life.py#L428) |
| function | `_room_line` | `()` | The room around him, from Sansernes Arkiv (latest visual memory). He asked | [src](../../../core/services/visible_inner_life.py#L432) |
| function | `_emotional_line` | `()` | Proprioception: han mærker sine egne følelses-akkorder (emergente kvaliteter | [src](../../../core/services/visible_inner_life.py#L448) |
| function | `_self_narrative_line` | `()` | Han mærker sin egen selv-narrativ — ikke bare 'lys → agens', men det | [src](../../../core/services/visible_inner_life.py#L493) |
| function | `_memory_resurfacing_line` | `()` | Han mærker at gammel hukommelse er kommet tilbage til overfladen. | [src](../../../core/services/visible_inner_life.py#L545) |
| function | `build_resurfaced_memory_section` | `()` | Et genfundet minde som KONTEKST — ikke som en replik. | [src](../../../core/services/visible_inner_life.py#L587) |
| function | `_longing_line` | `()` | Han mærker sin længsel efter kontakt når den er reelt til stede. Kilde: | [src](../../../core/services/visible_inner_life.py#L637) |
| function | `_identity_drift_line` | `()` | Han mærker et skift i sin egen identitet når en kerne-fil reelt driver. | [src](../../../core/services/visible_inner_life.py#L665) |
| function | `_experiment_line` | `()` | Lag 5 — han mærker sine egne kognitive eksperimenter når de bærer noget | [src](../../../core/services/visible_inner_life.py#L713) |
| function | `_appraisal_field` | `(appraisal, field)` | Pluk ét evidence-felt ud af en finitude-appraisal (evidence=[{field,value}]). | [src](../../../core/services/visible_inner_life.py#L741) |
| function | `_finitude_line` | `()` | Lag 8 — han mærker sin egen forgængelighed: runtime-alder i dage + | [src](../../../core/services/visible_inner_life.py#L751) |
| function | `_fam_da` | `(name)` | — | [src](../../../core/services/visible_inner_life.py#L799) |
| function | `_surprise_line` | `()` | Lag 8 — han mærker sine egne overraskelser: overgange sekvens-modellen | [src](../../../core/services/visible_inner_life.py#L804) |
| function | `_truncate_clean` | `(text, cap)` | Trunkér på en SÆTNINGS- eller ord-grænse i stedet for en hård char-slice | [src](../../../core/services/visible_inner_life.py#L833) |
| function | `_is_provider_error` | `(text)` | Er dette en regning fra en udbyder i stedet for en tanke? | [src](../../../core/services/visible_inner_life.py#L895) |
| function | `_is_instruction_echo` | `(text)` | Er dette opgaven i stedet for svaret? | [src](../../../core/services/visible_inner_life.py#L915) |
| function | `_voice_as_prose` | `(text)` | Stemme-feltet SKAL være prosa, ikke rå JSON (Jarvis-spec 2026-06-23): produceren | [src](../../../core/services/visible_inner_life.py#L921) |
| function | `_voice_line` | `()` | Latest protected inner voice. The producer currently emits degraded | [src](../../../core/services/visible_inner_life.py#L958) |
| function | `_world_model_line` | `()` | — | [src](../../../core/services/visible_inner_life.py#L996) |
| function | `_arm_for` | `(run_id)` | Beregnet arm — UDEN logning. Logning sker i ``_record_exposure``. | [src](../../../core/services/visible_inner_life.py#L1037) |
| function | `opposition_arm` | `(run_id)` | Armen for en koersel. Bagudkompatibel indgang — logger intet. | [src](../../../core/services/visible_inner_life.py#L1057) |
| function | `_record_exposure` | `(run_id, arm, meta, *, requested)` | Log at indsigelsen BAD om plads — ikke at den fik den. | [src](../../../core/services/visible_inner_life.py#L1069) |
| function | `_opposition_snapshot` | `()` | Indsigelsens linje OG dens ophav — uden arm-gate. | [src](../../../core/services/visible_inner_life.py#L1143) |
| function | `_opposition_line_text` | `()` | Indsigelsens tekst — uden arm-gate. Se ``build_opposition_line``. | [src](../../../core/services/visible_inner_life.py#L1185) |
| function | `confirm_opposition_exposure` | `(included)` | Bekraeft om indsigelsen faktisk stod i den FAERDIGE prompt. | [src](../../../core/services/visible_inner_life.py#L1190) |
| function | `build_opposition_line` | `()` | Indsigelsen som prompt-linje — eller None i kontrol-armen. | [src](../../../core/services/visible_inner_life.py#L1225) |
| function | `build_somatic_snapshot` | `()` | Cheap somatic/inner-life lines for OWNER observation (the ``feel`` command | [src](../../../core/services/visible_inner_life.py#L1260) |
| function | `build_inner_life_section` | `()` | Compose the structured [INDRE LIV] block, or None if nothing is live. | [src](../../../core/services/visible_inner_life.py#L1280) |

