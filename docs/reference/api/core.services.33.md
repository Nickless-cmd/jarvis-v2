# `core.services.33` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/spaced_repetition.py`
_Spaced Repetition — schedule reviews for things Jarvis learned._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/spaced_repetition.py#L39) |
| function | `_load` | `()` | — | [src](../../../core/services/spaced_repetition.py#L43) |
| function | `_save` | `(data)` | — | [src](../../../core/services/spaced_repetition.py#L59) |
| function | `schedule_reviews_on_completion` | `(*, topic, plan_id=…, intervals_days=…)` | Create review entries for a topic at expanding intervals. | [src](../../../core/services/spaced_repetition.py#L71) |
| function | `list_due_reviews` | `(*, now=…, limit=…)` | — | [src](../../../core/services/spaced_repetition.py#L103) |
| function | `complete_review` | `(review_id, *, score)` | Mark a review as completed with score in [0, 1], update profile. | [src](../../../core/services/spaced_repetition.py#L120) |
| function | `_update_profile` | `(profile, score)` | — | [src](../../../core/services/spaced_repetition.py#L150) |
| function | `get_profile` | `(topic)` | — | [src](../../../core/services/spaced_repetition.py#L170) |
| function | `build_spaced_repetition_surface` | `()` | — | [src](../../../core/services/spaced_repetition.py#L174) |
| function | `_summary_line` | `(due, profiles, avg_conf)` | — | [src](../../../core/services/spaced_repetition.py#L205) |
| function | `build_spaced_repetition_prompt_section` | `()` | — | [src](../../../core/services/spaced_repetition.py#L214) |

## `core/services/spatial_entity_ledger.py`
_Spatial entity ledger — Step D.v1 of meta-evne stack._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_table` | `(conn)` | — | [src](../../../core/services/spatial_entity_ledger.py#L75) |
| function | `_connect` | `()` | Frisk forbindelse der LUKKES ved `with`-exit (rettet 12/10-2026). | [src](../../../core/services/spatial_entity_ledger.py#L92) |
| function | `_lemmatize` | `(token)` | Lemmatize-then-check approach for Danish room nouns. | [src](../../../core/services/spatial_entity_ledger.py#L113) |
| function | `extract_entities` | `(text)` | Pull lexicon-matching entity labels from a sensory description. | [src](../../../core/services/spatial_entity_ledger.py#L149) |
| function | `record_observation` | `(text, *, when=…)` | Process a single sensory description: extract entities, upsert | [src](../../../core/services/spatial_entity_ledger.py#L173) |
| function | `list_observed_entities` | `(*, limit=…)` | — | [src](../../../core/services/spatial_entity_ledger.py#L229) |
| function | `co_entities_for` | `(entity_label, *, limit=…)` | What other entities tend to co-occur with this one? | [src](../../../core/services/spatial_entity_ledger.py#L247) |
| function | `recently_observed` | `(*, hours=…, limit=…)` | — | [src](../../../core/services/spatial_entity_ledger.py#L279) |
| function | `room_entities_section` | `(*, top_n=…)` | One-liner of top-observed entities. Quiet when ledger is empty | [src](../../../core/services/spatial_entity_ledger.py#L304) |
| function | `_listener_loop` | `()` | Poll events table for memory.sensory.recorded (visual only). | [src](../../../core/services/spatial_entity_ledger.py#L324) |
| function | `start_spatial_entity_ledger` | `()` | Start DB-polling listener. Idempotent. | [src](../../../core/services/spatial_entity_ledger.py#L387) |
| function | `stop_spatial_entity_ledger` | `()` | — | [src](../../../core/services/spatial_entity_ledger.py#L404) |
| function | `backfill_from_existing` | `()` | Process all historical visual sensory_memories once. Useful first | [src](../../../core/services/spatial_entity_ledger.py#L412) |

## `core/services/spild.py`
_Overstort værktøjs-output gemmes i en fil i stedet for at blive klippet væk._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_rod` | `()` | Under `state_store`s mappe — ikke `Path.home()` direkte. | [src](../../../core/services/spild.py#L47) |
| function | `_mappe` | `(session_id)` | Sessionens egen mappe, oprettet med 0700. Navnet renses. | [src](../../../core/services/spild.py#L59) |
| function | `gem` | `(tekst, *, session_id=…, vaerktoej=…)` | Skriv teksten til en privat fil og giv stien. "" hvis det ikke lykkes. | [src](../../../core/services/spild.py#L72) |
| function | `gem_med_reference` | `(tekst, *, session_id=…, vaerktoej=…)` | Som ``gem``, men indholdet bliver ogsaa en autoriseret reference. | [src](../../../core/services/spild.py#L91) |
| function | `henvisning` | `(sti, *, vist, i_alt)` | Den tekst der erstatter halen. Siger hvad der mangler OG hvor det er. | [src](../../../core/services/spild.py#L119) |
| function | `ryd` | `(*, dage=…)` | Slet spildfiler ældre end `dage`. Giver antallet der blev slettet. | [src](../../../core/services/spild.py#L139) |

## `core/services/staged_edits.py`
_Staged edits — compose multi-file changes, review, then commit._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `StagedEdit` | `` | — | [src](../../../core/services/staged_edits.py#L55) |
| method | `StagedEdit.to_dict` | `(self)` | — | [src](../../../core/services/staged_edits.py#L66) |
| method | `StagedEdit.from_dict` | `(cls, d)` | — | [src](../../../core/services/staged_edits.py#L70) |
| class | `StagedBatch` | `` | All staged edits for a single session (the unit of commit/discard). | [src](../../../core/services/staged_edits.py#L85) |
| method | `StagedBatch.to_dict` | `(self)` | — | [src](../../../core/services/staged_edits.py#L92) |
| method | `StagedBatch.from_dict` | `(cls, d)` | — | [src](../../../core/services/staged_edits.py#L101) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/staged_edits.py#L113) |
| function | `_path_for` | `(session_id)` | — | [src](../../../core/services/staged_edits.py#L117) |
| function | `_load` | `(session_id)` | — | [src](../../../core/services/staged_edits.py#L122) |
| function | `_save` | `(batch)` | — | [src](../../../core/services/staged_edits.py#L135) |
| function | `_make_diff` | `(path, old, new)` | — | [src](../../../core/services/staged_edits.py#L145) |
| function | `_replace_existing` | `(path, expected, replacement)` | Replace an existing regular file only while its content matches. | [src](../../../core/services/staged_edits.py#L157) |
| function | `stage_edit` | `(*, session_id, path, old_text, new_text, replace_all=…, note=…)` | Stage an edit_file-style change without writing to disk. | [src](../../../core/services/staged_edits.py#L174) |
| function | `stage_write` | `(*, session_id, path, content, note=…)` | Stage a write_file-style overwrite/create. If the target exists, | [src](../../../core/services/staged_edits.py#L222) |
| function | `_persist_edit` | `(*, session_id, kind, path, old_content, new_content, note, file_existed)` | — | [src](../../../core/services/staged_edits.py#L251) |
| function | `list_staged` | `(session_id, *, full_diffs=…)` | Return all staged edits for the session. | [src](../../../core/services/staged_edits.py#L297) |
| function | `commit_staged` | `(session_id, *, stage_ids=…)` | Apply staged edits to disk in stage order. | [src](../../../core/services/staged_edits.py#L336) |
| function | `discard_staged` | `(session_id, *, stage_ids=…)` | Drop staged edits without applying. | [src](../../../core/services/staged_edits.py#L434) |

## `core/services/standing_orders_registry.py`
_Standing-orders registry — INDEPENDENT grounding for the reasoning-interceptor's standing-orders_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure` | `(conn)` | — | [src](../../../core/services/standing_orders_registry.py#L13) |
| function | `add_standing_order` | `(*, text, match_key=…)` | — | [src](../../../core/services/standing_orders_registry.py#L25) |
| function | `set_standing_order_active` | `(order_id, *, active)` | — | [src](../../../core/services/standing_orders_registry.py#L36) |
| function | `list_active_standing_orders` | `()` | — | [src](../../../core/services/standing_orders_registry.py#L47) |

## `core/services/state_file_retention.py`
_Rotation af operationel runtime-tilstand i ``~/.jarvis-v2``._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_state_dir` | `()` | — | [src](../../../core/services/state_file_retention.py#L50) |
| function | `parse_ts` | `(value)` | Tolk et tidsstempel. Ukendt form → None (posten regnes som ung). | [src](../../../core/services/state_file_retention.py#L54) |
| function | `record_age_days` | `(record, now)` | Postens alder i dage, eller None hvis den ikke bærer et brugbart stempel. | [src](../../../core/services/state_file_retention.py#L68) |
| function | `select_expired` | `(records, *, max_age_days, now)` | Nøgler på poster der er ældre end vinduet. Ren funktion. | [src](../../../core/services/state_file_retention.py#L80) |
| function | `prune_state_file` | `(path, *, max_age_days, now=…)` | Fjern udløbne poster fra én fil. Returnér antal fjernede. | [src](../../../core/services/state_file_retention.py#L96) |
| function | `prune_all_state_files` | `(*, now=…)` | Kør rotationen på alle filer i ``POLICIES``. Returnér {fil: antal fjernet}. | [src](../../../core/services/state_file_retention.py#L127) |
| function | `find_orphan_upload_dirs` | `(upload_root, *, session_is_known)` | Mapper hvis session hverken har en række eller beskeder. Ren udvælgelse. | [src](../../../core/services/state_file_retention.py#L151) |
| function | `cleanup_orphan_uploads` | `()` | Fjern vedhæftnings-mapper for sessioner der hverken har række eller beskeder. | [src](../../../core/services/state_file_retention.py#L176) |
| function | `_log_dir` | `()` | — | [src](../../../core/services/state_file_retention.py#L238) |
| function | `er_roteret` | `(navn)` | Sandt for en logfil der er rullet fra, falsk for den der skrives til. | [src](../../../core/services/state_file_retention.py#L242) |
| function | `prune_rotated_logs` | `(*, max_age_days=…, now=…)` | Slet roterede logfiler ældre end ``max_age_days``. Self-safe. | [src](../../../core/services/state_file_retention.py#L254) |

## `core/services/state_flag_store.py`
_State-flag store (leak-kandidat #1, 2026-07-10)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/services/state_flag_store.py#L22) |
| function | `_key` | `(user_id)` | — | [src](../../../core/services/state_flag_store.py#L26) |
| function | `_load` | `(user_id)` | — | [src](../../../core/services/state_flag_store.py#L30) |
| function | `_save` | `(user_id, flags)` | — | [src](../../../core/services/state_flag_store.py#L39) |
| function | `_prune` | `(flags)` | Fjern udløbne flag. Returnerer den rensede dict (muterer input). | [src](../../../core/services/state_flag_store.py#L43) |
| function | `set_flag` | `(key, value, *, ttl_minutes=…, user_id=…)` | Sæt/opdatér et flag. ttl_minutes=None/0 → intet udløb. Returnerer den lagrede | [src](../../../core/services/state_flag_store.py#L53) |
| function | `get_flag` | `(key, *, user_id=…)` | Læs et flag (prune udløbne først). None hvis ukendt/udløbet. | [src](../../../core/services/state_flag_store.py#L70) |
| function | `clear_flag` | `(key, *, user_id=…)` | Fjern et flag. True hvis det fandtes. | [src](../../../core/services/state_flag_store.py#L81) |
| function | `list_flags` | `(*, user_id=…)` | Alle aktive (ikke-udløbne) flag. | [src](../../../core/services/state_flag_store.py#L94) |

## `core/services/stream_degeneration.py`
_Degenerations-guard — fang model-repetitions-løkker i streaming-laget._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `check_degeneration` | `(text)` | → (er_degenereret, menneskelæsbar_grund). Self-safe → (False, '') ved enhver fejl. | [src](../../../core/services/stream_degeneration.py#L29) |

## `core/services/stream_failure_kind.py`
_Struktureret failure-taksonomi for streaming/followup (spec §11.1 B11, I5)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FailureKind` | `` | Kanoniske failure-kind-strenge (str-const set fremfor Enum så de | [src](../../../core/services/stream_failure_kind.py#L37) |
| function | `_scan_http_status` | `(text)` | — | [src](../../../core/services/stream_failure_kind.py#L121) |
| function | `_contains` | `(text, needles)` | — | [src](../../../core/services/stream_failure_kind.py#L131) |
| function | `classify_failure` | `(*, http_status=…, error_text=…, kind_hint=…)` | Klassificér en streaming/followup-fejl → (failure_kind, retryable). | [src](../../../core/services/stream_failure_kind.py#L135) |
| function | `is_retryable_kind` | `(failure_kind)` | Er ``failure_kind`` retryable på SAMME provider? (provider_stall = False.) | [src](../../../core/services/stream_failure_kind.py#L225) |
| function | `compute_backoff_with_jitter` | `(attempt, *, base=…, cap=…, retry_after=…)` | Eksponentiel backoff MED jitter (spec §11.2, OpenAI-SDK-mønster). | [src](../../../core/services/stream_failure_kind.py#L242) |
| class | `MalformedStreamPayload` | `` | Streamen sluttede malformet (trunkeret final-JSON / ingen terminal/``done``) | [src](../../../core/services/stream_failure_kind.py#L291) |
| function | `safe_decode_line` | `(raw_line)` | Decode én rå stream-linje UDEN nogensinde at rejse. | [src](../../../core/services/stream_failure_kind.py#L298) |
| function | `try_parse_json_line` | `(data)` | Parse én JSON ``data:``-streng → ``(payload, ok)``, ALDRIG rejsende. | [src](../../../core/services/stream_failure_kind.py#L319) |

## `core/services/stream_sentinel.py`
_Stream-cluster — observabilitet for SSE-lanen. IKKE en blokerende gate: streaming er_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_aktivitet` | `(run_id, rec)` | Seneste livstegn for runnet (monotonic). | [src](../../../core/services/stream_sentinel.py#L45) |
| function | `_observe` | `(nerve, run_id, session_id, **data)` | — | [src](../../../core/services/stream_sentinel.py#L70) |
| function | `note_start` | `(run_id, session_id=…, **meta)` | En SSE-stream sendte message_start. Registrér + observe + opportunistisk stall-sweep. | [src](../../../core/services/stream_sentinel.py#L81) |
| function | `note_stop` | `(run_id, *, reason=…)` | En SSE-stream sendte message_stop (reason='done' normalt, 'fallback' = terminal-garanti). | [src](../../../core/services/stream_sentinel.py#L98) |
| function | `note_event` | `(run_id, kind, session_id=…, **data)` | Andre lane-fejl/edge-cases: idle / cancel / error / zombie_slot / subscriber_timeout. | [src](../../../core/services/stream_sentinel.py#L120) |
| function | `_sweep_stalled` | `(timeout_s=…)` | Ingen livstegn i >timeout_s → ægte zombie → flag ÉN gang pr. run | [src](../../../core/services/stream_sentinel.py#L139) |
| function | `sweep` | `()` | Eksternt-kaldbar stall-sweep (fx fra heartbeat-kadence). Returnér antal live streams. | [src](../../../core/services/stream_sentinel.py#L188) |
| function | `live_count` | `()` | — | [src](../../../core/services/stream_sentinel.py#L198) |

## `core/services/stream_settlement.py`
_`StreamSettlement` — ét sted der afgør hvad et udbyder-forsøg BLEV til._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Attempt` | `` | Hvad udbyderen faktisk gjorde. Ren beskrivelse, ingen fortolkning. | [src](../../../core/services/stream_settlement.py#L76) |
| class | `Settlement` | `` | Nøjagtig ÉN pr. forsøg. | [src](../../../core/services/stream_settlement.py#L106) |
| function | `har_indhold` | `(a)` | Findes der overhovedet noget der kunne være et svar? | [src](../../../core/services/stream_settlement.py#L122) |
| function | `classify` | `(a)` | Afgør hvad forsøget blev til. Ren funktion — rører ingenting. | [src](../../../core/services/stream_settlement.py#L127) |
| class | `AlreadySettled` | `` | Forsøget er afregnet. En anden afregning ville være en anden historik. | [src](../../../core/services/stream_settlement.py#L219) |
| class | `StaleAttempt` | `` | En forsinket pumpe forsøgte at skrive efter afregningen. | [src](../../../core/services/stream_settlement.py#L223) |
| class | `AttemptLedger` | `` | Holder styr på hvilke forsøg der er afregnet, og lukker dem for skrivning. | [src](../../../core/services/stream_settlement.py#L227) |
| method | `AttemptLedger.__init__` | `(self)` | — | [src](../../../core/services/stream_settlement.py#L254) |
| method | `AttemptLedger.next_frame` | `(self, attempt_id)` | Næste rammesekvens. Kaster hvis forsøget er afregnet. | [src](../../../core/services/stream_settlement.py#L259) |
| method | `AttemptLedger.frames` | `(self, attempt_id)` | — | [src](../../../core/services/stream_settlement.py#L271) |
| method | `AttemptLedger.settle` | `(self, attempt_id, settlement)` | Afregn ÉN gang. Et andet forsøg er en fejl, ikke en opdatering. | [src](../../../core/services/stream_settlement.py#L275) |
| method | `AttemptLedger.settled` | `(self, attempt_id)` | — | [src](../../../core/services/stream_settlement.py#L286) |
| method | `AttemptLedger.is_settled` | `(self, attempt_id)` | — | [src](../../../core/services/stream_settlement.py#L289) |
| method | `AttemptLedger.guard` | `(self, attempt_id)` | Kaster hvis forsøget er afregnet. Til pumper der vil skrive. | [src](../../../core/services/stream_settlement.py#L292) |

## `core/services/streaming_capability.py`
_Streaming og perceived performance — fra skøn til måling._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_median` | `(values)` | — | [src](../../../core/services/streaming_capability.py#L51) |
| function | `_percentil` | `(values, p)` | — | [src](../../../core/services/streaming_capability.py#L60) |
| function | `_confidence_for` | `(median_ms)` | — | [src](../../../core/services/streaming_capability.py#L68) |
| function | `measure` | `(*, limit=…, write=…)` | Mål streaming-evnen på de faktiske TTFT-målinger. | [src](../../../core/services/streaming_capability.py#L75) |

## `core/services/structured_content_flag.py`
_Governed kill-switch for struktureret content-persist + wire. Default ON._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_read_flag` | `()` | Læs rå flag-værdi fra runtime-state. None = usat. | [src](../../../core/services/structured_content_flag.py#L12) |
| function | `structured_content_v2_enabled` | `()` | True medmindre eksplicit slået fra ('off'/'0'/'false'/'no'). Læse-fejl → True | [src](../../../core/services/structured_content_flag.py#L18) |

## `core/services/subagent_digest.py`
_Surface recently-completed subagents into the visible prompt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load_marks` | `()` | — | [src](../../../core/services/subagent_digest.py#L32) |
| function | `_save_marks` | `(marks)` | — | [src](../../../core/services/subagent_digest.py#L39) |
| function | `_last_seen` | `(session_id)` | — | [src](../../../core/services/subagent_digest.py#L43) |
| function | `_mark_seen` | `(session_id, when_iso)` | — | [src](../../../core/services/subagent_digest.py#L47) |
| function | `subagent_digest_section` | `(session_id)` | Format completed subagents (since this session last looked) as a block. | [src](../../../core/services/subagent_digest.py#L54) |

## `core/services/subagent_ecology.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_subagent_ecology_surface` | `()` | — | [src](../../../core/services/subagent_ecology.py#L13) |
| function | `_build_subagent_ecology_surface_uncached` | `()` | — | [src](../../../core/services/subagent_ecology.py#L21) |
| function | `build_subagent_ecology_from_sources` | `(*, affective_meta_state, epistemic_runtime_state, conflict_trace, loop_runtime, prompt_evolution, quiet_initiative)` | — | [src](../../../core/services/subagent_ecology.py#L32) |
| function | `build_subagent_ecology_prompt_section` | `(surface=…)` | — | [src](../../../core/services/subagent_ecology.py#L119) |
| function | `_build_critic_role` | `(*, epistemic, conflict, built_at)` | — | [src](../../../core/services/subagent_ecology.py#L153) |
| function | `_build_witness_helper_role` | `(*, affective, quiet, built_at)` | — | [src](../../../core/services/subagent_ecology.py#L182) |
| function | `_build_planner_helper_role` | `(*, loop_summary, prompt_summary, latest_prompt, built_at)` | — | [src](../../../core/services/subagent_ecology.py#L212) |
| function | `_role` | `(*, role_name, role_kind, current_status, activation_reason, last_activation_at)` | — | [src](../../../core/services/subagent_ecology.py#L246) |
| function | `_source_contributors` | `(*, affective, epistemic, conflict, loop_summary, prompt_summary, quiet)` | — | [src](../../../core/services/subagent_ecology.py#L266) |
| function | `_summary_text` | `(active_roles, cooling_roles, blocked_roles)` | — | [src](../../../core/services/subagent_ecology.py#L338) |
| function | `_guidance_for_ecology` | `(*, active_roles, roles)` | — | [src](../../../core/services/subagent_ecology.py#L352) |
| function | `_safe_affective_meta_state` | `()` | — | [src](../../../core/services/subagent_ecology.py#L371) |
| function | `_safe_epistemic_runtime_state` | `()` | — | [src](../../../core/services/subagent_ecology.py#L381) |
| function | `_safe_conflict_trace` | `()` | — | [src](../../../core/services/subagent_ecology.py#L391) |
| function | `_safe_loop_runtime` | `()` | — | [src](../../../core/services/subagent_ecology.py#L401) |
| function | `_safe_prompt_evolution` | `()` | — | [src](../../../core/services/subagent_ecology.py#L411) |
| function | `_safe_quiet_initiative` | `()` | — | [src](../../../core/services/subagent_ecology.py#L421) |

## `core/services/subjective_time.py`
_Subjective Time — how time FEELS, not just passes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_subjective_time_perception` | `(*, tick_count_last_hour=…, conversation_intensity=…, novelty_score=…, idle_hours=…)` | — | [src](../../../core/services/subjective_time.py#L9) |
| function | `build_subjective_time_surface` | `()` | — | [src](../../../core/services/subjective_time.py#L29) |

## `core/services/suggest_standing_guard.py`
_Stillingtagen til næste skridt ved tur-afslutning (Bjørn 7/10-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `suggest_standing_guard_enabled` | `()` | Default FALSE (Bjørn 19/10-2026). Env kan tænde den igen. | [src](../../../core/services/suggest_standing_guard.py#L84) |
| function | `mangler_stilling` | `(*, called_tool_names, nudged_already=…, final_text=…, is_last_round=…, er_autonom=…)` | True når turen udførte arbejde og intet forslag blev lagt. | [src](../../../core/services/suggest_standing_guard.py#L118) |
| function | `build_nudge` | `()` | Beskeden der lægges i turen. Bedømmer, opfordrer ikke til gentagelse. | [src](../../../core/services/suggest_standing_guard.py#L169) |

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
| function | `_is_wave_run` | `(run_id)` | Was this run started by one of OUR wakes? (Its journal record carries the wake's task id.) | [src](../../../core/services/task_continuation.py#L92) |
| function | `enable` | `(side_task_id, *, session_id, actor_user_id, scope=…, max_waves=…, via_run_id=…)` | Switch continuation on for a task THIS conversation is working on. Never raises; returns {status: ok|error, ...}. | [src](../../../core/services/task_continuation.py#L102) |
| function | `disable` | `(side_task_id, *, reason=…)` | — | [src](../../../core/services/task_continuation.py#L147) |
| function | `_owner_user_id` | `()` | — | [src](../../../core/services/task_continuation.py#L161) |
| function | `_mutation_tool_names` | `()` | The tools that change the world by NAME (the shell tools carry their own per-command `mutating` flag in the event payload). | [src](../../../core/services/task_continuation.py#L173) |
| function | `_is_mutating` | `(payload, names)` | The shell tools carry a per-COMMAND `mutating` flag, and when it is present it wins (a read-only command in a shell tool is not a | [src](../../../core/services/task_continuation.py#L183) |
| function | `run_tool_facts` | `(run_id)` | Facts about the tools a run executed, from `tool.completed` events (they carry run_id, status and `mutating`). | [src](../../../core/services/task_continuation.py#L191) |
| function | `_run_started_at` | `(run_id)` | — | [src](../../../core/services/task_continuation.py#L230) |
| function | `_user_wrote_after` | `(session_id, since)` | Conservative: if we cannot tell, assume the user is active (a missed continuation is cheap, a raced one is not). | [src](../../../core/services/task_continuation.py#L241) |
| function | `_wake_pending` | `(session_id, own_task_id=…)` | Is a wake for this conversation staged or running? One at a time, never two. | [src](../../../core/services/task_continuation.py#L253) |
| function | `_build_inputs` | `(*, task, run_id, session_id, exit_reason, terminal_state, recovery_task_id, check_user_activity=…)` | — | [src](../../../core/services/task_continuation.py#L272) |
| function | `build_message` | `(task, wave)` | — | [src](../../../core/services/task_continuation.py#L300) |
| function | `consider` | `(*, run_id, session_id, exit_reason, terminal_state, recovery_task_id=…)` | Called when a segment has been settled. Stages at most one continuation wake. Never raises, never blocks a run's exit. | [src](../../../core/services/task_continuation.py#L317) |
| function | `consider_text_only_wave` | `(*, run_id, session_id)` | A wave that answered without any tool call ends outside the segment exit, so it is settled here. Never raises. | [src](../../../core/services/task_continuation.py#L327) |
| function | `_consider` | `(*, run_id, session_id, exit_reason, terminal_state, recovery_task_id)` | — | [src](../../../core/services/task_continuation.py#L343) |
| function | `_apply` | `(task, decision, inputs, *, run_id, session_id, facts)` | — | [src](../../../core/services/task_continuation.py#L355) |
| function | `_record` | `(side_task_id, decision, *, wave)` | — | [src](../../../core/services/task_continuation.py#L397) |
| function | `preflight` | `(krav)` | Re-check authority and state at the moment the dispatcher is about to start the wave. Returns '' to proceed, or the stop reason. | [src](../../../core/services/task_continuation.py#L413) |
| function | `on_wave_started` | `(krav, run_id)` | Re-link the task to the wave's run so tool heartbeats update the task (best effort; never raises). | [src](../../../core/services/task_continuation.py#L446) |
| function | `record_preflight_stop` | `(krav, reason)` | — | [src](../../../core/services/task_continuation.py#L461) |
| function | `describe` | `(task)` | What the owner sees: is continuation on, who authorised it, where it stands, and why it last stopped or went on. | [src](../../../core/services/task_continuation.py#L471) |
| function | `status_line` | `(task)` | — | [src](../../../core/services/task_continuation.py#L484) |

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
| function | `prod_state_dirs` | `(environ=…, home=…)` | De state-mapper der kan rumme produktionsdatabasen, ud fra miljøet. | [src](../../../core/services/test_isolation.py#L53) |
| function | `prod_db_paths` | `(environ=…, home=…)` | Produktionsdatabasens fil pr. kandidat-mappe (inkl. WAL/SHM-søskende). | [src](../../../core/services/test_isolation.py#L79) |
| function | `prod_db_exists` | `(environ=…, home=…)` | Findes en produktionsdatabase på denne maskine? | [src](../../../core/services/test_isolation.py#L87) |
| function | `mount_fstype` | `(path)` | Fstype for det mount der dækker `path` (nærmeste mountpunkt), eller None. | [src](../../../core/services/test_isolation.py#L92) |
| function | `masking_verified` | `(prod_dirs=…)` | Er hver eksisterende produktions-state-mappe dækket af en tmpfs? | [src](../../../core/services/test_isolation.py#L123) |
| function | `_scope_env` | `(environ=…)` | Miljøet `systemd-run --user` skal bruge. | [src](../../../core/services/test_isolation.py#L137) |
| function | `scope_prefix` | `(limit=…)` | `systemd-run --user --scope -p TasksMax=N` — den SAMLEDE grænse for testtræet. | [src](../../../core/services/test_isolation.py#L153) |
| function | `current_pids_max` | `()` | `pids.max` for den cgroup processen står i (numerisk), eller None. | [src](../../../core/services/test_isolation.py#L165) |
| function | `scope_verified` | `(limit=…)` | Er den samlede grænse sat? `pids.max` ≤ limit betyder en overordnet cgroup | [src](../../../core/services/test_isolation.py#L181) |
| function | `nproc_fallback_allowed` | `()` | Er RLIMIT_NPROC-fallbacket tilladt i DENNE proces? | [src](../../../core/services/test_isolation.py#L195) |
| function | `bwrap_launcher` | `(bwrap=…)` | En bwrap-sti uden for AppArmor-profilen `bwrap//&unpriv_bwrap`. | [src](../../../core/services/test_isolation.py#L210) |
| function | `_worktree_under_shadowed` | `(cwd, dirs)` | Worktree-roden ``<state>/agent-worktrees/<agent>/<assignment>`` hvis ``cwd`` ligger i en. | [src](../../../core/services/test_isolation.py#L236) |
| function | `build_bwrap_argv` | `(python_exe, pytest_args, *, prod_dirs=…, cwd=…, bwrap=…, pids_limit=…)` | Byg bwrap-argv'en: ro-bind hele roden, tom read-only tmpfs over hver prod-state. | [src](../../../core/services/test_isolation.py#L260) |
| function | `_restore_original_fds` | `()` | Giv stdout/stderr tilbage til de oprindelige fds før exec. | [src](../../../core/services/test_isolation.py#L314) |
| function | `_cache_args` | `()` | Send pytest-cachen til /tmp (tmpfs inde i namespace'et, skrivbar). | [src](../../../core/services/test_isolation.py#L342) |
| function | `ensure_isolated` | `(pytest_args, *, python_exe=…)` | Re-exec pytest under bwrap hvis en produktionsdatabase findes og ikke er maskeret. | [src](../../../core/services/test_isolation.py#L351) |
| function | `build_acceptance_argv` | `(python_exe, pytest_args, *, prod_dirs=…, cwd=…, pids_limit=…)` | Sikkerhedsvejen: cgroup FØRST, så mount-maskering — UDEN pid-namespace. | [src](../../../core/services/test_isolation.py#L414) |
| function | `main_acceptance` | `(argv=…)` | Indgang for `scripts/run_pids_acceptance.sh`: sikkerhedsaccepttest af den | [src](../../../core/services/test_isolation.py#L449) |
| function | `main` | `(argv=…)` | Indgang for `scripts/run_tests_isolated.sh`: kør pytest under bwrap eksplicit. | [src](../../../core/services/test_isolation.py#L465) |

