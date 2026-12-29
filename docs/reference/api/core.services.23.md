# `core.services.23` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/mermaid_render.py`
_Mermaid → PNG bag én defensiv servergrænse._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `MermaidFejl` | `` | — | [src](../../../core/services/mermaid_render.py#L90) |
| method | `MermaidFejl.__init__` | `(self, message, *, retry_after=…)` | — | [src](../../../core/services/mermaid_render.py#L96) |
| class | `MermaidUgyldig` | `` | — | [src](../../../core/services/mermaid_render.py#L101) |
| class | `MermaidOptaget` | `` | — | [src](../../../core/services/mermaid_render.py#L106) |
| class | `MermaidUtilgaengelig` | `` | — | [src](../../../core/services/mermaid_render.py#L112) |
| class | `MermaidTimeout` | `` | — | [src](../../../core/services/mermaid_render.py#L118) |
| class | `MermaidAnnulleret` | `` | — | [src](../../../core/services/mermaid_render.py#L124) |
| function | `find_chrome` | `()` | — | [src](../../../core/services/mermaid_render.py#L130) |
| function | `find_mermaid` | `()` | — | [src](../../../core/services/mermaid_render.py#L137) |
| function | `_asset_hash` | `(path)` | — | [src](../../../core/services/mermaid_render.py#L148) |
| function | `_minimal_env` | `()` | — | [src](../../../core/services/mermaid_render.py#L165) |
| function | `_scope_argv` | `(unit)` | — | [src](../../../core/services/mermaid_render.py#L175) |
| function | `_prlimit_argv` | `(cpu_seconds)` | — | [src](../../../core/services/mermaid_render.py#L188) |
| function | `_bwrap_base_argv` | `()` | — | [src](../../../core/services/mermaid_render.py#L199) |
| function | `_sandbox_probe` | `(*, force=…)` | — | [src](../../../core/services/mermaid_render.py#L229) |
| function | `_sandbox_probe_locked` | `(*, force=…)` | Faktisk isoleret renderprøve — ikke kun /usr/bin/true i bwrap. | [src](../../../core/services/mermaid_render.py#L241) |
| function | `readiness` | `()` | — | [src](../../../core/services/mermaid_render.py#L281) |
| function | `tilgaengelig` | `()` | — | [src](../../../core/services/mermaid_render.py#L303) |
| function | `_json_for_html_script` | `(value)` | — | [src](../../../core/services/mermaid_render.py#L311) |
| function | `_csp_hash` | `(script)` | — | [src](../../../core/services/mermaid_render.py#L320) |
| function | `_side` | `(kilde)` | — | [src](../../../core/services/mermaid_render.py#L325) |
| function | `_svg_side` | `(svg)` | — | [src](../../../core/services/mermaid_render.py#L351) |
| function | `rens_gantt_kolonner` | `(kilde)` | Uescapede koloner i gantt-titler/sektioner/opgavenavne → fuldbredde. | [src](../../../core/services/mermaid_render.py#L401) |
| function | `_utf8_len` | `(value)` | — | [src](../../../core/services/mermaid_render.py#L483) |
| function | `valider_kilde` | `(kilde)` | Rå bytes først, så normalisering; begge under samme loft. | [src](../../../core/services/mermaid_render.py#L490) |
| class | `_SvgValidator` | `` | — | [src](../../../core/services/mermaid_render.py#L522) |
| method | `_SvgValidator.__init__` | `(self)` | — | [src](../../../core/services/mermaid_render.py#L523) |
| method | `_SvgValidator._check` | `(self, tag, attrs)` | — | [src](../../../core/services/mermaid_render.py#L529) |
| method | `_SvgValidator.handle_starttag` | `(self, tag, attrs)` | — | [src](../../../core/services/mermaid_render.py#L553) |
| method | `_SvgValidator.handle_startendtag` | `(self, tag, attrs)` | — | [src](../../../core/services/mermaid_render.py#L564) |
| method | `_SvgValidator.handle_endtag` | `(self, tag)` | — | [src](../../../core/services/mermaid_render.py#L572) |
| method | `_SvgValidator.handle_data` | `(self, data)` | — | [src](../../../core/services/mermaid_render.py#L584) |
| function | `_maal` | `(svg)` | — | [src](../../../core/services/mermaid_render.py#L594) |
| function | `valider_svg` | `(svg)` | — | [src](../../../core/services/mermaid_render.py#L612) |
| function | `valider_png` | `(png)` | — | [src](../../../core/services/mermaid_render.py#L636) |
| function | `_strict_json_object` | `(text)` | — | [src](../../../core/services/mermaid_render.py#L677) |
| function | `_parse_result_dom` | `(dom)` | — | [src](../../../core/services/mermaid_render.py#L692) |
| function | `_emit` | `(kind, payload)` | Metadata-only lifecycle; aldrig kilde/SVG/token/sti/stderr. | [src](../../../core/services/mermaid_render.py#L723) |
| function | `_lock_dir` | `()` | — | [src](../../../core/services/mermaid_render.py#L735) |
| class | `_Permit` | `` | — | [src](../../../core/services/mermaid_render.py#L751) |
| method | `_Permit.__init__` | `(self, fds)` | — | [src](../../../core/services/mermaid_render.py#L752) |
| method | `_Permit.release` | `(self)` | — | [src](../../../core/services/mermaid_render.py#L755) |
| method | `_Permit.__enter__` | `(self)` | — | [src](../../../core/services/mermaid_render.py#L764) |
| method | `_Permit.__exit__` | `(self, *exc)` | — | [src](../../../core/services/mermaid_render.py#L767) |
| function | `_try_lock` | `(path)` | — | [src](../../../core/services/mermaid_render.py#L771) |
| function | `_acquire_permit` | `(principal)` | Host-global fail-fast admission: 2 jobs, 1 pr. principal, kø=0. | [src](../../../core/services/mermaid_render.py#L784) |
| function | `_rate_check` | `(principal, kind, limit)` | — | [src](../../../core/services/mermaid_render.py#L803) |
| function | `_reset_rate_for_tests` | `()` | — | [src](../../../core/services/mermaid_render.py#L821) |
| class | `_StageResult` | `` | — | [src](../../../core/services/mermaid_render.py#L827) |
| function | `_dir_size` | `(path)` | — | [src](../../../core/services/mermaid_render.py#L833) |
| function | `_kill_job` | `(proc, unit)` | TERM hele jobbet, kort grace, derefter KILL; reap altid direkte barn. | [src](../../../core/services/mermaid_render.py#L847) |
| function | `_run_bounded` | `(argv, *, unit, deadline, cancel_event, job_dir, stdout_cap=…, stderr_cap=…)` | — | [src](../../../core/services/mermaid_render.py#L893) |
| function | `_browser_argv` | `(*, chrome, mermaid, job_dir, unit, deadline, stage_args)` | — | [src](../../../core/services/mermaid_render.py#L973) |
| function | `_run_stage` | `(*, html_text, stage_args, deadline, cancel_event, output_name=…, _skip_probe=…)` | — | [src](../../../core/services/mermaid_render.py#L1008) |
| function | `_render_svg_locked` | `(normalized, *, deadline, cancel_event, _skip_probe=…)` | — | [src](../../../core/services/mermaid_render.py#L1049) |
| function | `_rasterise_locked` | `(svg, *, bredde, maks_hoejde, deadline, cancel_event, _skip_probe=…)` | — | [src](../../../core/services/mermaid_render.py#L1066) |
| class | `_CacheEntry` | `` | — | [src](../../../core/services/mermaid_render.py#L1100) |
| class | `_Flight` | `` | — | [src](../../../core/services/mermaid_render.py#L1108) |
| function | `_cache_key` | `(principal, generation, normalized, bredde, maks_hoejde)` | — | [src](../../../core/services/mermaid_render.py#L1123) |
| function | `_cache_get` | `(key)` | — | [src](../../../core/services/mermaid_render.py#L1132) |
| function | `_cache_put` | `(key, entry)` | — | [src](../../../core/services/mermaid_render.py#L1147) |
| function | `_clear_cache_for_tests` | `()` | — | [src](../../../core/services/mermaid_render.py#L1162) |
| function | `_detach_flight` | `(key, flight)` | — | [src](../../../core/services/mermaid_render.py#L1172) |
| function | `render_png` | `(kilde, *, principal, caller, generation=…, bredde=…, maks_hoejde=…, cancel_event=…)` | Én facade for API og tool: auth-principal ind, PNG ud. | [src](../../../core/services/mermaid_render.py#L1179) |
| function | `render` | `(kilde, *, timeout=…)` | Kompatibilitetsvej; samme sandbox/admission/deadline som facaden. | [src](../../../core/services/mermaid_render.py#L1322) |
| function | `rasteriser` | `(svg, *, bredde, maks_hoejde, timeout=…)` | Kompatibilitetsvej; samme sandbox/admission/deadline som facaden. | [src](../../../core/services/mermaid_render.py#L1330) |

## `core/services/message_feedback.py`
_Ros og ris på Jarvis' svar — og hvad de bliver til._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sikr_tabel` | `(conn)` | — | [src](../../../core/services/message_feedback.py#L50) |
| function | `sæt_stemme` | `(*, message_id, session_id=…, user_id=…, vote)` | Gem (eller fjern) en stemme. `vote=''` fortryder. | [src](../../../core/services/message_feedback.py#L114) |
| function | `stemmer_for_session` | `(*, session_id, user_id=…)` | Brugerens stemmer i én samtale: ``{message_id: 'up' | 'down'}``. | [src](../../../core/services/message_feedback.py#L152) |
| function | `sæt_reaktion` | `(*, message_id, session_id, user_id, reaction, expected_revision=…)` | Set, replace or retract one supported reaction on a message. | [src](../../../core/services/message_feedback.py#L186) |
| function | `registrer_jarvis_reaktion` | `(*, message_id, session_id, scope_user_id, reaction)` | Record Jarvis' expressive reaction to an authenticated user's message. | [src](../../../core/services/message_feedback.py#L263) |
| function | `reaktioner_for_session` | `(*, session_id, user_id=…)` | Read the authenticated user's current reactions for one session. | [src](../../../core/services/message_feedback.py#L320) |
| function | `reaction_state_for_session` | `(*, session_id, user_id)` | One snapshot of current human reactions and removal versions for CAS. | [src](../../../core/services/message_feedback.py#L339) |
| function | `jarvis_reaktioner_for_session` | `(*, session_id, user_id)` | Project latest assistant expressions, scoped to existing user messages. | [src](../../../core/services/message_feedback.py#L365) |
| function | `reaktionshistorik_for_session` | `(*, session_id, user_id=…, actor_kind=…)` | Return this user's revision history, including retraction tombstones. | [src](../../../core/services/message_feedback.py#L390) |
| function | `ugennemgåede` | `(limit=…)` | Stemmer der endnu ikke er set på, ældste først. | [src](../../../core/services/message_feedback.py#L418) |
| function | `markér_gennemgået` | `(message_ids)` | — | [src](../../../core/services/message_feedback.py#L438) |
| function | `byg_review_prompt` | `(poster)` | Den tekst Jarvis vågner op til. | [src](../../../core/services/message_feedback.py#L454) |
| function | `tick_feedback_review` | `(now=…)` | Én gang om måneden: giv Jarvis månedens stemmer at tænke over. | [src](../../../core/services/message_feedback.py#L483) |
| function | `_nu` | `()` | — | [src](../../../core/services/message_feedback.py#L537) |
| function | `_nulstil_for_tests` | `()` | — | [src](../../../core/services/message_feedback.py#L541) |
| function | `_sikr_flade_tabel` | `(conn)` | — | [src](../../../core/services/message_feedback.py#L557) |
| function | `sæt_flade_stemme` | `(*, message_id, session_id, surface_id, user_id, vote, revision=…, surface_type=…)` | Gem/fjern en stemme på ÉN flade i en besked. ``vote=''`` fortryder. | [src](../../../core/services/message_feedback.py#L582) |
| function | `flade_stemmer_for_session` | `(*, session_id, user_id)` | ``{message_id: {surface_id: 'up'|'down'}}`` for brugerens egne stemmer. | [src](../../../core/services/message_feedback.py#L634) |
| function | `flade_praeferencer_for_bruger` | `(*, user_id, min_netto=…)` | Read-only, bruger-scopet flade-præference udledt af ``surface_feedback``. | [src](../../../core/services/message_feedback.py#L653) |

## `core/services/message_feedback_inbox_adapter.py`
_Inbox-adapter for den månedlige `message_feedback`-gennemgang._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_occurrence` | `(nu_iso, message_ids)` | — | [src](../../../core/services/message_feedback_inbox_adapter.py#L17) |
| function | `_har_stemmer` | `()` | — | [src](../../../core/services/message_feedback_inbox_adapter.py#L21) |
| function | `resolve_authority` | `(source_id, occurrence_id)` | — | [src](../../../core/services/message_feedback_inbox_adapter.py#L33) |
| function | `wake_gate` | `(auth)` | — | [src](../../../core/services/message_feedback_inbox_adapter.py#L44) |

## `core/services/meta_cognition_daemon.py`
_Meta-Cognition Daemon — first-person reflection on own state (Experiment 4: HOT)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tick_meta_cognition_daemon` | `()` | Run one meta-cognition pass. Returns generated/reason/meta_depth. | [src](../../../core/services/meta_cognition_daemon.py#L26) |
| function | `build_meta_cognition_surface` | `()` | MC surface for meta-cognition experiment. | [src](../../../core/services/meta_cognition_daemon.py#L82) |
| function | `_gather_state` | `()` | Collect cognitive + emotional state for meta-observation input. | [src](../../../core/services/meta_cognition_daemon.py#L108) |
| function | `_call_meta_llm` | `(prompt)` | Call cheap lane (Groq/etc.) first, Ollama fallback. Timeout 15s. | [src](../../../core/services/meta_cognition_daemon.py#L148) |
| function | `_compute_meta_depth` | `(meta_obs, meta_meta_obs)` | Return 2 if meta_meta diverges >70% from meta_obs (Jaccard distance), else 1. | [src](../../../core/services/meta_cognition_daemon.py#L221) |

## `core/services/meta_learning_aggregator.py`
_Meta-læring aggregator — Phase 1 (AGI track #3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_in_window` | `(ts_iso, since, until)` | Defensive: parse ts and check if it's within [since, until]. | [src](../../../core/services/meta_learning_aggregator.py#L18) |
| function | `_bucket_confidence` | `(c)` | — | [src](../../../core/services/meta_learning_aggregator.py#L31) |
| function | `_confidence_score` | `(value, *, default=…)` | Normalize numeric and world-model textual confidence to 0..1. | [src](../../../core/services/meta_learning_aggregator.py#L39) |
| function | `_prediction_id` | `(prediction)` | — | [src](../../../core/services/meta_learning_aggregator.py#L52) |
| function | `aggregate_world_model` | `(*, since, until)` | Aggregate world-model prediction activity in [since, until]. | [src](../../../core/services/meta_learning_aggregator.py#L60) |
| function | `_completion_seconds` | `(rec)` | Seconds between created_at and updated_at; None if either missing. | [src](../../../core/services/meta_learning_aggregator.py#L136) |
| function | `aggregate_plan_revision` | `(*, since, until)` | Aggregate plan-proposal activity in [since, until]. | [src](../../../core/services/meta_learning_aggregator.py#L150) |
| function | `aggregate_curiosity` | `(*, since, until)` | Aggregate curiosity-tool activity in [since, until]. | [src](../../../core/services/meta_learning_aggregator.py#L222) |
| function | `aggregate_skill_chain_phase2` | `(*, since, until)` | Aggregate skill_chain Phase 2 events in [since, until]. | [src](../../../core/services/meta_learning_aggregator.py#L282) |
| function | `aggregate_tool_invention` | `(*, since, until)` | Aggregate tool-invention activity in [since, until]. | [src](../../../core/services/meta_learning_aggregator.py#L361) |

## `core/services/meta_learning_hypotheses.py`
_Meta-læring Phase 2: hypothesis registration + sample tracking._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_schema` | `()` | Idempotently create hypothesis + sample tables. | [src](../../../core/services/meta_learning_hypotheses.py#L37) |
| function | `register_hypothesis` | `(*, memo_id, candidate_idx)` | Promote a memo's hypothesis_candidate at index `candidate_idx` to | [src](../../../core/services/meta_learning_hypotheses.py#L79) |
| function | `record_hypothesis_sample` | `(*, hypothesis_id, supports, note=…)` | Append a sample. If the hypothesis has reached sample_size_needed, | [src](../../../core/services/meta_learning_hypotheses.py#L124) |
| function | `list_active_hypotheses` | `(*, limit=…, include_source=…)` | — | [src](../../../core/services/meta_learning_hypotheses.py#L217) |
| function | `format_active_hypotheses_for_awareness` | `()` | Awareness section showing active hypotheses + progress. | [src](../../../core/services/meta_learning_hypotheses.py#L245) |
| function | `_safe_publish` | `(family_event, payload)` | — | [src](../../../core/services/meta_learning_hypotheses.py#L262) |

## `core/services/meta_learning_retrospective.py`
_Meta-læring retrospective generator — Phase 1 (AGI track #3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_schema` | `()` | Idempotently create learning_memos table + index. | [src](../../../core/services/meta_learning_retrospective.py#L34) |
| function | `_strip_markdown_fence` | `(text)` | — | [src](../../../core/services/meta_learning_retrospective.py#L71) |
| function | `_build_retrospective_prompt` | `(*, period_start, period_end, aggregator_snapshot)` | Build the cheap-lane prompt for weekly retrospective memo. | [src](../../../core/services/meta_learning_retrospective.py#L79) |
| function | `_parse_memo_markdown` | `(text)` | Parse cheap-lane markdown output into narrative + hypothesis_candidates. | [src](../../../core/services/meta_learning_retrospective.py#L128) |
| function | `_persist_memo` | `(*, memo_id, ts, period_start, period_end, narrative, hypothesis_candidates, aggregator_snapshot, model_used)` | Insert a new memo row. Returns memo_id. | [src](../../../core/services/meta_learning_retrospective.py#L209) |
| function | `fetch_latest_unacknowledged_memo` | `()` | Return the most recent memo with acknowledged_at IS NULL, or None. | [src](../../../core/services/meta_learning_retrospective.py#L247) |
| function | `fetch_memo_by_id` | `(memo_id)` | — | [src](../../../core/services/meta_learning_retrospective.py#L266) |
| function | `list_recent_memos` | `(limit=…)` | — | [src](../../../core/services/meta_learning_retrospective.py#L282) |
| function | `acknowledge_memo` | `(memo_id)` | Mark memo as acknowledged. Returns True if a row was updated. | [src](../../../core/services/meta_learning_retrospective.py#L295) |
| function | `_meta_learning_enabled` | `()` | — | [src](../../../core/services/meta_learning_retrospective.py#L313) |
| function | `_safe_publish` | `(family_event, payload)` | — | [src](../../../core/services/meta_learning_retrospective.py#L320) |
| function | `generate_weekly_retrospective` | `(*, now)` | Generate a weekly retrospective memo for the 7 days ending at `now`. | [src](../../../core/services/meta_learning_retrospective.py#L328) |
| function | `_format_period_for_display` | `(period_start, period_end)` | Render period as 'YYYY-MM-DD to YYYY-MM-DD' for awareness display. | [src](../../../core/services/meta_learning_retrospective.py#L421) |
| function | `format_latest_unacknowledged_memo_for_awareness` | `()` | Render a short teaser for the most recent unacknowledged memo. | [src](../../../core/services/meta_learning_retrospective.py#L431) |

## `core/services/meta_reflection_daemon.py`
_Meta-reflection daemon — cross-signal pattern insight every 30 minutes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `run_credit_assignment` | `(cross_snapshot)` | Public wrapper over the Lag-1 credit-assignment pass (:func:`_check_outcomes`). | [src](../../../core/services/meta_reflection_daemon.py#L30) |
| function | `tick_meta_reflection_daemon` | `(cross_snapshot, *, skip_event_gate=…, skip_credit=…)` | Generate cross-signal meta-insight if cadence allows. Also checks for | [src](../../../core/services/meta_reflection_daemon.py#L45) |
| function | `_check_outcomes` | `(cross_snapshot)` | Check for unreviewed model_tier and response_style decisions and score them. | [src](../../../core/services/meta_reflection_daemon.py#L104) |
| function | `_expire_decision` | `(decision_id, reason)` | Mark a stale pending decision as expired so it drops from the | [src](../../../core/services/meta_reflection_daemon.py#L190) |
| function | `_get_turns_after` | `(created_at, min_turns=…)` | Get subsequent chat turns after a decision timestamp (any session). | [src](../../../core/services/meta_reflection_daemon.py#L209) |
| function | `_get_next_user_message` | `(created_at)` | Get the first user message after a decision timestamp (any session). | [src](../../../core/services/meta_reflection_daemon.py#L245) |
| function | `_generate_meta_insight` | `(cross_snapshot)` | — | [src](../../../core/services/meta_reflection_daemon.py#L270) |
| function | `_store_meta_insight` | `(insight)` | — | [src](../../../core/services/meta_reflection_daemon.py#L304) |
| function | `get_latest_meta_insight` | `()` | — | [src](../../../core/services/meta_reflection_daemon.py#L336) |
| function | `build_meta_reflection_surface` | `()` | — | [src](../../../core/services/meta_reflection_daemon.py#L340) |

## `core/services/metabolism_state_signal_tracking.py`
_Metabolism-state signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_metabolism_state_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L38) |
| function | `refresh_runtime_metabolism_state_signal_statuses` | `()` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L48) |
| function | `build_runtime_metabolism_state_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L52) |
| function | `_extract_metabolism_state_candidates` | `(*, run_id)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L56) |
| function | `_build_candidate` | `(*, domain_key, run_id, witness, meaning, temperament, self_narrative, chronicle, relation_continuity)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L133) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L249) |
| function | `_metabolism_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L275) |
| function | `_derive_metabolism_state` | `(*, witness_status, chronicle_status, self_narrative_status, active_count, softening_count, fading_count, stale_count)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L297) |
| function | `_derive_metabolism_direction` | `(*, metabolism_state, witness_status, softening_count, fading_count)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L316) |
| function | `_derive_metabolism_weight` | `(*, active_count, carrying_count, stale_count, chronicle_status)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L336) |
| function | `_metabolism_summary` | `(*, focus, metabolism_state, metabolism_direction, metabolism_weight)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L351) |
| function | `_domain_key` | `(canonical_key)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L375) |
| function | `_anchor` | `(item)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L382) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L395) |
| function | `_find_support_value` | `(support_summary, key, default)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L407) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/metabolism_state_signal_tracking.py#L418) |

## `core/services/metacognition_signal_tracker.py`
_Metacognition signal tracker — Step E.v1 of meta-evne stack._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_table` | `(conn)` | — | [src](../../../core/services/metacognition_signal_tracker.py#L70) |
| function | `_connect` | `()` | Frisk forbindelse der LUKKES ved `with`-exit (rettet 12/10-2026). | [src](../../../core/services/metacognition_signal_tracker.py#L90) |
| function | `_split_sentences` | `(text)` | — | [src](../../../core/services/metacognition_signal_tracker.py#L111) |
| function | `_sentence_nouns` | `(sentence)` | Cheap content-word extraction: lowercase alpha tokens, ≥4 chars, | [src](../../../core/services/metacognition_signal_tracker.py#L116) |
| function | `_has_negation` | `(sentence)` | — | [src](../../../core/services/metacognition_signal_tracker.py#L130) |
| function | `score_contradiction` | `(text)` | Detect contradicting sentence pairs within the same response. | [src](../../../core/services/metacognition_signal_tracker.py#L135) |
| function | `score_claim_density` | `(text)` | Claim-bearing sentences / total sentences. Healthy: 0.3–0.7. | [src](../../../core/services/metacognition_signal_tracker.py#L177) |
| function | `record_signals` | `(run_id, text)` | Compute + persist + publish both signals for a completed run. | [src](../../../core/services/metacognition_signal_tracker.py#L198) |
| function | `latest_signals_section` | `(*, window_n=…)` | Return an awareness one-liner ONLY when recent signals are | [src](../../../core/services/metacognition_signal_tracker.py#L240) |
| function | `_listener_loop` | `(_q_unused=…)` | DB-polling listener — same cross-process pattern as | [src](../../../core/services/metacognition_signal_tracker.py#L296) |
| function | `start_metacognition_tracker` | `()` | Start DB-polling listener. Idempotent. | [src](../../../core/services/metacognition_signal_tracker.py#L362) |
| function | `stop_metacognition_tracker` | `()` | — | [src](../../../core/services/metacognition_signal_tracker.py#L379) |

## `core/services/metacognitive_integration.py`
_Metacognitive Integration — the overarching layer that synthesizes all cognitive layers into a coherent self-model._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_autonomy_enabled` | `()` | Check the generative autonomy killswitch. | [src](../../../core/services/metacognitive_integration.py#L39) |
| function | `_extract_signal_values` | `(cognitive_state)` | Extract normalised signal values from the assembled cognitive state. | [src](../../../core/services/metacognitive_integration.py#L77) |
| function | `compute_coherence` | `(signal_values)` | Compute coherence score (0-1) from signal values. | [src](../../../core/services/metacognitive_integration.py#L198) |
| function | `compute_integration_quality` | `(cognitive_state)` | Compute integration quality — how many layers are active and contributing. | [src](../../../core/services/metacognitive_integration.py#L237) |
| function | `compute_self_assessment` | `(coherence, integration, signal_values)` | Compute metacognitive self-assessment. | [src](../../../core/services/metacognitive_integration.py#L283) |
| function | `get_metacognitive_line` | `(cognitive_state=…)` | Get the metacognitive integration prompt line. | [src](../../../core/services/metacognitive_integration.py#L332) |
| function | `get_metacognitive_detail` | `(cognitive_state=…)` | Get full metacognitive assessment as a dict (for debugging/MC). | [src](../../../core/services/metacognitive_integration.py#L385) |
| function | `_parse_raw_state` | `(raw)` | Parse the raw cognitive state string into a dict. | [src](../../../core/services/metacognitive_integration.py#L417) |
| function | `build_metacognitive_integration_surface` | `()` | — | [src](../../../core/services/metacognitive_integration.py#L494) |
| function | `_emit_integration_event` | `(layer, signal)` | — | [src](../../../core/services/metacognitive_integration.py#L503) |

## `core/services/mirror_engine.py`
_Mirror Engine — compassionate self-reflection during idle time._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `generate_mirror_insight` | `(*, idle_hours=…, open_loop_count=…, recent_error_count=…, recent_success_count=…, top_loop_summary=…)` | Generate a deterministic mirror insight. | [src](../../../core/services/mirror_engine.py#L20) |
| function | `build_mirror_surface` | `()` | — | [src](../../../core/services/mirror_engine.py#L56) |
| function | `_deterministic_insight` | `(*, idle_hours, open_loop_count, recent_error_count, recent_success_count, top_loop_summary)` | — | [src](../../../core/services/mirror_engine.py#L65) |

## `core/services/missions_pipeline.py`
_Missions Pipeline — flerfase opgaver med state-machine._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `MissionError` | `` | — | [src](../../../core/services/missions_pipeline.py#L52) |
| method | `MissionError.__init__` | `(self, code, message)` | — | [src](../../../core/services/missions_pipeline.py#L53) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/missions_pipeline.py#L58) |
| function | `_ensure_tables` | `()` | — | [src](../../../core/services/missions_pipeline.py#L62) |
| function | `_row_to_mission` | `(row)` | — | [src](../../../core/services/missions_pipeline.py#L107) |
| function | `create_mission` | `(*, title, description=…, goal=…, constraints=…, success_criteria=…, roles=…, metadata=…)` | Create a new mission in 'created' status. | [src](../../../core/services/missions_pipeline.py#L120) |
| function | `get_mission` | `(*, mission_id)` | — | [src](../../../core/services/missions_pipeline.py#L176) |
| function | `transition_mission_state` | `(*, mission_id, new_status, reason=…)` | Transition mission to new status, respecting _ALLOWED_TRANSITIONS. | [src](../../../core/services/missions_pipeline.py#L188) |
| function | `send_mission_message` | `(*, mission_id, role=…, content, metadata=…)` | Post a message on the mission channel. Roles: researcher/implementer/reviewer etc. | [src](../../../core/services/missions_pipeline.py#L258) |
| function | `list_mission_messages` | `(*, mission_id, limit=…)` | — | [src](../../../core/services/missions_pipeline.py#L311) |
| function | `list_missions` | `(*, status=…, limit=…)` | — | [src](../../../core/services/missions_pipeline.py#L331) |
| function | `build_missions_surface` | `()` | — | [src](../../../core/services/missions_pipeline.py#L350) |

## `core/services/model_benchmark.py`
_Rangér modeller på ÆGTE opgaver med facit hentet fra repoet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_rod` | `()` | — | [src](../../../core/services/model_benchmark.py#L59) |
| function | `vælg_filer` | `(*, antal=…, rod=…, frø=…)` | Filer der er store nok til at være en rigtig opgave, små nok til at | [src](../../../core/services/model_benchmark.py#L67) |
| function | `facit_for` | `(fil, *, rod=…)` | {funktionsnavn: linjenummer} — hentet fra kilden, ikke fra en liste. | [src](../../../core/services/model_benchmark.py#L91) |
| function | `_nævnte_navne` | `(svar, facit)` | Navne modellen faktisk nævner. Vi leder KUN efter funktionsnavne-agtige | [src](../../../core/services/model_benchmark.py#L106) |
| function | `bedøm_svar` | `(svar, facit)` | Præcision, dækning og linje-nøjagtighed for ét svar. | [src](../../../core/services/model_benchmark.py#L121) |
| function | `opgave_for` | `(fil, *, rod=…)` | Spørgsmålet stilles i den FORM der udløser fejlen: en liste med mange | [src](../../../core/services/model_benchmark.py#L175) |
| function | `kør_benchmark` | `(*, provider, model, antal_filer=…, frø=…, kald=…, rod=…)` | Kør benchmarken for én model. Kaster aldrig. | [src](../../../core/services/model_benchmark.py#L187) |
| function | `gem_kvalitet` | `(*, provider, model, resultat)` | Skriv `kvalitets_score` ved siden af `probe_score` i registret. | [src](../../../core/services/model_benchmark.py#L239) |

## `core/services/model_catalogue_sweep.py`
_Ugentlig gennemgang: hvilke modeller lever, og hvad kan de?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/services/model_catalogue_sweep.py#L58) |
| function | `_foretræk_gratis` | `(navne)` | `:free` først. En gratis model der virker er mere værd for cheap lane | [src](../../../core/services/model_catalogue_sweep.py#L62) |
| function | `kandidater_for` | `(provider, *, registrerede, fra_api, statiske, maks_nye=…)` | Hvad skal prøves hos denne udbyder? | [src](../../../core/services/model_catalogue_sweep.py#L68) |
| function | `beslut` | `(resultat)` | (skal_være_aktiv, grund). Ren funktion — al politik ét sted. | [src](../../../core/services/model_catalogue_sweep.py#L94) |
| function | `_basis_navn` | `(navn)` | Navnet uden variantsuffiks: `minimax/minimax-m3:free` → `minimax/minimax-m3`. | [src](../../../core/services/model_catalogue_sweep.py#L146) |
| function | `_er_gratis_slot` | `(navn)` | Er slottet i udbyderens GRATIS pulje? | [src](../../../core/services/model_catalogue_sweep.py#L151) |
| function | `_er_navne_drift` | `(fejl)` | — | [src](../../../core/services/model_catalogue_sweep.py#L162) |
| function | `foreslaa_navn` | `(model, fejl, fra_api, *, kendte=…)` | Udbyderens navn for en model vi har under et forældet navn, ellers None. | [src](../../../core/services/model_catalogue_sweep.py#L171) |
| function | `egnet_til_agentarbejde` | `(resultat)` | Explore og andre opgave-agenter må kun få modeller der kan bruge et | [src](../../../core/services/model_catalogue_sweep.py#L206) |
| function | `sweep_provider` | `(provider, *, hent_modeller=…, proev=…, skriv=…, maks_nye=…)` | Gennemgå én udbyder. Returnerer en ændringsrapport. | [src](../../../core/services/model_catalogue_sweep.py#L213) |
| function | `_registrerede_modeller` | `(provider)` | — | [src](../../../core/services/model_catalogue_sweep.py#L327) |
| function | `_hent_modeller_fra_api` | `(provider, profil)` | — | [src](../../../core/services/model_catalogue_sweep.py#L343) |
| function | `_skriv_registret` | `(*, provider, model, aktiv, grund, score, detalje, profil)` | Skriv én models tilstand. Returnerer True hvis noget ÆNDREDE sig. | [src](../../../core/services/model_catalogue_sweep.py#L354) |
| function | `sammendrag` | `(rapporter)` | Én besked til mobilen. Kun ÆNDRINGER — en push der hver uge siger | [src](../../../core/services/model_catalogue_sweep.py#L427) |
| function | `underret_ejeren` | `(besked, *, send=…)` | Kun ejeren. Cheap-lane-helbred er driftsdata om HANS konti og penge — | [src](../../../core/services/model_catalogue_sweep.py#L460) |
| function | `_benchmark_loft` | `()` | Loft pr. kørsel, læst fra runtime-config. 0 = slået fra. | [src](../../../core/services/model_catalogue_sweep.py#L481) |
| function | `_modeller_uden_kvalitetsdom` | `()` | Registrerede modeller der ikke har en kvalitets-dom endnu. | [src](../../../core/services/model_catalogue_sweep.py#L497) |
| function | `_benchmark_umalte` | `(rapporter, *, maks=…, koer=…, gem=…)` | Giv op til `maks` agent-egnede modeller en kvalitets-dom. | [src](../../../core/services/model_catalogue_sweep.py#L510) |
| function | `sweep_alle` | `(*, providers=…, underret=…, proev=…, skriv=…, benchmark=…)` | Gennemgå hele cheap lane. Returnerer rapporter + den sendte besked. | [src](../../../core/services/model_catalogue_sweep.py#L563) |

## `core/services/model_context.py`
_Per-model context-vinduer + model-bevidst beskeds-trimning (delt kilde)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `model_context_window` | `(provider, model)` | Bedste bud på modellens context-vindue (tokens). 0 = ukendt. | [src](../../../core/services/model_context.py#L33) |
| function | `effective_context_limit` | `(provider, model, compact_threshold)` | Det første loft der rammer: min(modellens vindue, autocompact-tærskel). | [src](../../../core/services/model_context.py#L50) |
| function | `_est_tokens` | `(text)` | — | [src](../../../core/services/model_context.py#L65) |
| function | `fit_messages_to_window` | `(messages, *, provider, model, output_budget=…, tools_reserve=…, safety_margin=…)` | Model-bevidst sikkerhedsnet: drop ÆLDSTE ikke-system-beskeder indtil den | [src](../../../core/services/model_context.py#L69) |

## `core/services/model_pair_resolver.py`
_Findes den valgte model hos den valgte udbyder?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `UnknownModelPair` | `` | Modellen findes ikke hos udbyderen — eller navnet er tvetydigt. | [src](../../../core/services/model_pair_resolver.py#L45) |
| function | `_nulstil_cache_for_tests` | `()` | — | [src](../../../core/services/model_pair_resolver.py#L54) |
| function | `_chat_ollama_base_url` | `()` | CHAT-ollamaens adresse — ikke embeddings'. | [src](../../../core/services/model_pair_resolver.py#L58) |
| function | `_ollama_modeller` | `(base_url=…)` | Ollamas modelnavne. `None` betyder «kunne ikke spørge», ikke «tom». | [src](../../../core/services/model_pair_resolver.py#L98) |
| function | `kandidater` | `(navne, model)` | Hvilke navne på listen kunne `model` mene? | [src](../../../core/services/model_pair_resolver.py#L119) |
| function | `resolve` | `(provider, model, *, base_url=…)` | Returnér (provider, model) med modellen oversat hvis det er entydigt. | [src](../../../core/services/model_pair_resolver.py#L133) |
| function | `resolve_safe` | `(provider, model, *, base_url=…)` | Som `resolve`, men returnerer fejlen frem for at kaste. | [src](../../../core/services/model_pair_resolver.py#L171) |

## `core/services/model_probe.py`
_Prøv én model: kan den kaldes, kan den bruge værktøjer, kan den kode._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_er_forbigaaende` | `(fejl)` | — | [src](../../../core/services/model_probe.py#L61) |
| function | `_fulgte_resultatet` | `(svar)` | Bestået kræver TO ting: at svaret bærer det plantede faktum, og at det | [src](../../../core/services/model_probe.py#L132) |
| function | `_score` | `(bestået, sprunget)` | Vægtene afspejler hvad agent-arbejde faktisk falder på. | [src](../../../core/services/model_probe.py#L150) |
| function | `bedøm_kode` | `(tekst)` | True hvis svaret indeholder en Python-funktion der kan parses. | [src](../../../core/services/model_probe.py#L168) |
| function | `probe_model` | `(*, provider, model, auth_profile=…, base_url=…, kald=…)` | Kør de fire prøver mod én model. Kaster aldrig. | [src](../../../core/services/model_probe.py#L199) |

## `core/services/model_trust.py`
_Central-governed EARNED model-trust (harness refactor Part 1 foundation)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure` | `(conn)` | — | [src](../../../core/services/model_trust.py#L19) |
| function | `_row` | `(conn, model)` | — | [src](../../../core/services/model_trust.py#L33) |
| function | `record_run_outcome` | `(model, *, degenerated)` | Record one run's outcome. Clean -> +1 streak (promote at threshold); degeneration -> reset | [src](../../../core/services/model_trust.py#L43) |
| function | `set_pin` | `(model, pin)` | Owner override: 'weak' | 'strong' | 'auto' (default). Self-safe. | [src](../../../core/services/model_trust.py#L75) |
| function | `model_strength` | `(model)` | 'strong' | 'weak'. Pin wins; else earned strength. FAILS OPEN to 'weak'. | [src](../../../core/services/model_trust.py#L91) |
| function | `earned_strength` | `(model)` | 'strong' | 'weak' — KUN optjent evidens; en ejer-pin ignoreres. | [src](../../../core/services/model_trust.py#L105) |
| function | `build_model_trust_surface` | `()` | Central-CLI view: per-model trust state. Self-safe. | [src](../../../core/services/model_trust.py#L122) |

## `core/services/modulator_witness.py`
_Witness surface for hidden behavior modulators._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_item` | `(*, name, active, current_effect, evidence, confidence, allowed_effects, source)` | — | [src](../../../core/services/modulator_witness.py#L12) |
| function | `_safe_call` | `(fn, default)` | — | [src](../../../core/services/modulator_witness.py#L33) |
| function | `build_modulator_witness_surface` | `(*, workspace_id=…)` | Return active hidden modulators and the effects they are allowed to have. | [src](../../../core/services/modulator_witness.py#L40) |

## `core/services/monitor_streams.py`
_Pinned monitors — Jarvis' equivalent of Claude Code's Monitor tool._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/monitor_streams.py#L40) |
| function | `_save` | `(monitors)` | — | [src](../../../core/services/monitor_streams.py#L47) |
| function | `_session_monitors` | `(session_id)` | — | [src](../../../core/services/monitor_streams.py#L51) |
| function | `open_monitor` | `(*, session_id, source, label=…, pattern=…)` | — | [src](../../../core/services/monitor_streams.py#L56) |
| function | `close_monitor` | `(monitor_id)` | — | [src](../../../core/services/monitor_streams.py#L115) |
| function | `list_monitors` | `(session_id)` | — | [src](../../../core/services/monitor_streams.py#L124) |
| function | `_drain_eventbus` | `(rec)` | — | [src](../../../core/services/monitor_streams.py#L128) |
| function | `_drain_file` | `(rec)` | — | [src](../../../core/services/monitor_streams.py#L166) |
| function | `monitor_digest_section` | `(session_id)` | Format new matches across all this session's monitors. Side effect: | [src](../../../core/services/monitor_streams.py#L196) |

## `core/services/mood_dialer.py`
_Mood Dialer — humør til gradueret initiativ-parametre._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `MoodDialerParams` | `` | — | [src](../../../core/services/mood_dialer.py#L24) |
| method | `MoodDialerParams.as_dict` | `(self)` | — | [src](../../../core/services/mood_dialer.py#L36) |
| function | `clamp_mood_level` | `(value)` | — | [src](../../../core/services/mood_dialer.py#L51) |
| function | `mood_name_to_level` | `(mood_name, intensity=…)` | Convert v2 mood oscillator name + intensity to 0-4 level. | [src](../../../core/services/mood_dialer.py#L69) |
| function | `derive_mood_dialer_params` | `(mood_level)` | Derive concrete params from a 0-4 mood level. | [src](../../../core/services/mood_dialer.py#L128) |
| function | `derive_from_v2_mood` | `()` | Pull current mood from mood_oscillator and derive params. | [src](../../../core/services/mood_dialer.py#L134) |
| function | `build_mood_dialer_surface` | `()` | MC surface — current dialed params. | [src](../../../core/services/mood_dialer.py#L150) |
| function | `_interpret_dialer` | `(params)` | Mechanism description of what the active preset gates. | [src](../../../core/services/mood_dialer.py#L166) |
| function | `_emit_mood_dialer_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/mood_dialer.py#L184) |

## `core/services/mood_oscillator.py`
_Mood Oscillator — sinusoidal mood waves with event-driven bumps._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_persist_state` | `()` | Write current oscillator state to runtime_state_kv. | [src](../../../core/services/mood_oscillator.py#L42) |
| function | `_load_state_if_needed` | `()` | One-time load of persisted state at first use after module import. | [src](../../../core/services/mood_oscillator.py#L57) |
| function | `tick` | `(seconds=…)` | Ryk fasen og lad nudget henfalde. | [src](../../../core/services/mood_oscillator.py#L84) |
| function | `apply_bump` | `(delta, reason=…)` | Apply an event-driven nudge to mood. Clamped to [-1, 1] total nudge. | [src](../../../core/services/mood_oscillator.py#L130) |
| function | `_combined_value` | `()` | Event-driven value: ``_mood_nudge`` alone, clamped to [-1, 1]. | [src](../../../core/services/mood_oscillator.py#L140) |
| function | `get_current_mood` | `()` | Get current mood based on combined oscillation + nudge. | [src](../../../core/services/mood_oscillator.py#L158) |
| function | `get_mood_intensity` | `()` | Get mood intensity (0-1) based on absolute combined value. | [src](../../../core/services/mood_oscillator.py#L173) |
| function | `get_mood_description` | `()` | Get human-readable mood description. | [src](../../../core/services/mood_oscillator.py#L178) |
| function | `format_mood_for_prompt` | `()` | Format mood for prompt injection. | [src](../../../core/services/mood_oscillator.py#L198) |
| function | `reset_mood_oscillator` | `()` | Reset mood oscillator (for testing). | [src](../../../core/services/mood_oscillator.py#L204) |
| function | `build_mood_oscillator_surface` | `()` | Build MC surface for mood oscillator. | [src](../../../core/services/mood_oscillator.py#L213) |
| function | `_handle_event` | `(kind, payload)` | Determine bump from event kind and payload. | [src](../../../core/services/mood_oscillator.py#L265) |
| function | `_listener_loop` | `(q)` | Background thread that reads from eventbus queue and applies bumps. | [src](../../../core/services/mood_oscillator.py#L296) |
| function | `register_event_listeners` | `()` | Subscribe to eventbus and start background listener thread. | [src](../../../core/services/mood_oscillator.py#L323) |
| function | `stop_event_listeners` | `()` | Stop the background listener thread. | [src](../../../core/services/mood_oscillator.py#L345) |

## `core/services/mood_regulator_subscriber.py`
_Mood regulator subscriber — router truth-gate detektioner til humøret._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `start_mood_regulator_subscriber` | `()` | Start daemon-tråden der router detektions-events til mood-regulering. | [src](../../../core/services/mood_regulator_subscriber.py#L34) |
| function | `stop_mood_regulator_subscriber` | `()` | — | [src](../../../core/services/mood_regulator_subscriber.py#L56) |
| function | `_subscriber_loop` | `(*, subscriber)` | — | [src](../../../core/services/mood_regulator_subscriber.py#L73) |
| function | `_route_event` | `(item)` | Route en enkelt eventbus-hændelse til ``regulate_auto``. | [src](../../../core/services/mood_regulator_subscriber.py#L89) |

## `core/services/mortality_awareness.py`
_Mortality Awareness — each session could be my last._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_session_length_seconds` | `()` | Seconds since this process started. | [src](../../../core/services/mortality_awareness.py#L36) |
| function | `_heartbeat_gap_minutes` | `()` | Minutes since last heartbeat tick. | [src](../../../core/services/mortality_awareness.py#L49) |
| function | `_error_rate` | `()` | Rate (0-1) of error/blocked outcomes in last hour. | [src](../../../core/services/mortality_awareness.py#L66) |
| function | `_compute` | `()` | — | [src](../../../core/services/mortality_awareness.py#L80) |
| function | `get_mortality_state` | `()` | — | [src](../../../core/services/mortality_awareness.py#L118) |
| function | `tick` | `(_seconds=…)` | — | [src](../../../core/services/mortality_awareness.py#L127) |
| function | `build_mortality_awareness_surface` | `()` | — | [src](../../../core/services/mortality_awareness.py#L132) |
| function | `_surface_summary` | `(s)` | — | [src](../../../core/services/mortality_awareness.py#L147) |
| function | `build_mortality_awareness_prompt_section` | `()` | Only speaks when sharp awareness kicks in — otherwise quiet baseline. | [src](../../../core/services/mortality_awareness.py#L154) |

## `core/services/multi_signal_retrieval.py`
_Multi-signal retrieval — BM25 keyword scoring + entity fusion._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tokenize` | `(text)` | Lowercase alphanumeric tokens. | [src](../../../core/services/multi_signal_retrieval.py#L41) |
| class | `BM25Index` | `` | Pure-Python BM25 (Okapi) index. | [src](../../../core/services/multi_signal_retrieval.py#L50) |
| method | `BM25Index.__init__` | `(self, k1=…, b=…)` | — | [src](../../../core/services/multi_signal_retrieval.py#L59) |
| method | `BM25Index.build` | `(self, documents)` | Build the BM25 index from a list of document texts. | [src](../../../core/services/multi_signal_retrieval.py#L70) |
| method | `BM25Index.score` | `(self, query, doc_idx)` | BM25 score for a query against a specific document. | [src](../../../core/services/multi_signal_retrieval.py#L97) |
| method | `BM25Index.search` | `(self, query, top_k=…)` | Return (doc_idx, score) pairs for top-k documents, highest first. | [src](../../../core/services/multi_signal_retrieval.py#L140) |
| method | `BM25Index.built` | `(self)` | — | [src](../../../core/services/multi_signal_retrieval.py#L161) |
| method | `BM25Index.n_docs` | `(self)` | — | [src](../../../core/services/multi_signal_retrieval.py#L165) |
| method | `BM25Index.__repr__` | `(self)` | — | [src](../../../core/services/multi_signal_retrieval.py#L168) |
| function | `extract_entities` | `(text)` | Extract named entities from text using pattern heuristics. | [src](../../../core/services/multi_signal_retrieval.py#L183) |
| function | `entity_boost_score` | `(query, document_text, base_score=…, boost_factor=…, max_boost=…)` | Compute entity-aware boost for a query-document pair. | [src](../../../core/services/multi_signal_retrieval.py#L225) |
| function | `entity_overlap_score` | `(query, document_text)` | Pure entity overlap score (0.0–1.0) without a base score. | [src](../../../core/services/multi_signal_retrieval.py#L265) |
| function | `fuse_signals` | `(embedding_score=…, bm25_score=…, entity_overlap=…, recency_score=…, importance=…, recall_freq=…, weights=…)` | Fuse multiple retrieval signals into a single composite score. | [src](../../../core/services/multi_signal_retrieval.py#L301) |
| function | `score_record` | `(query, record_text, embedding_score=…, bm25_index=…, record_idx=…, recency_score=…, importance=…, recall_freq=…)` | Score a single record using all available signals. | [src](../../../core/services/multi_signal_retrieval.py#L348) |

## `core/services/my_projects.py`
_My Projects — auto-start + watchdog for Jarvis' own background processes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `projekter_slaaet_til` | `()` | Skal mine egne baggrundsprojekter starte af sig selv? | [src](../../../core/services/my_projects.py#L27) |
| function | `ensure_my_projects_running` | `()` | Called at runtime boot. Spawn any of my 4 projects that aren't running. | [src](../../../core/services/my_projects.py#L72) |
| function | `tick_my_projects_watchdog` | `()` | Check all 4 projects are alive; restart any that died. | [src](../../../core/services/my_projects.py#L133) |

## `core/services/narrative_identity.py`
_Narrative Identity — periodisk "Hvem er jeg lige nu?" selvfortælling._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `generate_narrative_identity` | `()` | Generate a "who am I right now?" narrative from accumulated state. | [src](../../../core/services/narrative_identity.py#L21) |
| function | `build_narrative_identity_surface` | `()` | — | [src](../../../core/services/narrative_identity.py#L85) |

## `core/services/narrative_summary_daemon.py`
_Narrative summary daemon — Phase 2.5 of causal graph._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_fetch_recent_anchor` | `()` | — | [src](../../../core/services/narrative_summary_daemon.py#L54) |
| function | `_already_summarised` | `(anchor_event_id)` | True if we have a recent narrative.summary for this anchor. | [src](../../../core/services/narrative_summary_daemon.py#L78) |
| function | `_build_chain` | `(anchor_id)` | — | [src](../../../core/services/narrative_summary_daemon.py#L92) |
| function | `_build_prompt` | `(anchor, chain)` | Return (system_prompt, user_message) for the LLM call. | [src](../../../core/services/narrative_summary_daemon.py#L103) |
| function | `_persist_summary` | `(*, anchor_id, anchor_kind, summary, model)` | Insert narrative.summary event with caused_by = anchor_id. | [src](../../../core/services/narrative_summary_daemon.py#L129) |
| function | `run_summary_cycle` | `()` | One cycle: find anchor, build chain, call LLM, persist event. | [src](../../../core/services/narrative_summary_daemon.py#L149) |
| function | `tick_narrative_summary_daemon` | `()` | Daemon-manager entry: run one cycle if cadence elapsed. | [src](../../../core/services/narrative_summary_daemon.py#L227) |
| function | `build_narrative_summary_surface` | `()` | Mission Control surface for the latest narrative summary. | [src](../../../core/services/narrative_summary_daemon.py#L246) |

## `core/services/negotiation_engine.py`
_Negotiation Engine — internal trade offers between subsystems._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `propose_trade` | `(*, proposer, counterparty, requested_decision, confidence, rationale, evidence=…)` | Propose an internal trade between subsystems. | [src](../../../core/services/negotiation_engine.py#L22) |
| function | `build_negotiation_surface` | `()` | — | [src](../../../core/services/negotiation_engine.py#L57) |

## `core/services/negotiation_pipeline.py`
_Negotiation Pipeline — interne trade-offs mellem sub-persporaer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/negotiation_pipeline.py#L41) |
| class | `TradeOffer` | `` | — | [src](../../../core/services/negotiation_pipeline.py#L46) |
| method | `TradeOffer.as_dict` | `(self)` | — | [src](../../../core/services/negotiation_pipeline.py#L58) |
| function | `_ensure_table` | `()` | — | [src](../../../core/services/negotiation_pipeline.py#L64) |
| function | `_count_topics` | `(signals)` | — | [src](../../../core/services/negotiation_pipeline.py#L90) |
| function | `propose_trade` | `(*, run_id=…, trace_id=…, action=…, intent_confidence=…, signals=…)` | Generate a TradeOffer from signal-mix. Returns None if no signals. | [src](../../../core/services/negotiation_pipeline.py#L101) |
| function | `resolve_trade_offer` | `(*, offer, intent_confidence)` | Decide whether to accept the offer based on intent_confidence. | [src](../../../core/services/negotiation_pipeline.py#L149) |
| function | `record_trade_outcome` | `(*, offer, resolution, run_status=…, decision_reason=…)` | — | [src](../../../core/services/negotiation_pipeline.py#L172) |
| function | `list_recent_trade_outcomes` | `(*, limit=…)` | — | [src](../../../core/services/negotiation_pipeline.py#L222) |
| function | `build_negotiation_surface` | `()` | — | [src](../../../core/services/negotiation_pipeline.py#L233) |

## `core/services/nerve_registry.py`
_Selv-registrerende nerve-arkitektur — Fase B + Fase C (spec 2026-07-13)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ContractVariant` | `` | TRE kontrakt-typer — én pr. komponent-slags (spec §"TRE kontrakt-typer"). | [src](../../../core/services/nerve_registry.py#L52) |
| class | `IdentityTier` | `` | Rolle-baseret strenghed (spec §"Rolle-baseret strenghed" + Fase C §1). | [src](../../../core/services/nerve_registry.py#L62) |
| class | `Capability` | `` | HVAD et modul MÅ — håndhæves (spec invariant #6 + Fase C §3). | [src](../../../core/services/nerve_registry.py#L70) |
| class | `Mode` | `` | — | [src](../../../core/services/nerve_registry.py#L78) |
| class | `PluginStatus` | `` | Governed plugin-livscyklus (Fase C). Default: PENDING — intet auto-on. | [src](../../../core/services/nerve_registry.py#L84) |
| class | `NerveManifest` | `` | Et modul der DEKLARERER sig selv mod kontrakten. | [src](../../../core/services/nerve_registry.py#L102) |
| method | `NerveManifest.to_dict` | `(self)` | — | [src](../../../core/services/nerve_registry.py#L139) |
| method | `NerveManifest.from_dict` | `(cls, d)` | Rekonstruér fra durabel form. Self-safe — ukendte felter ignoreres. | [src](../../../core/services/nerve_registry.py#L143) |
| function | `validate_manifest` | `(manifest)` | Validér et manifest mod den ubrydelige kontrakt. Returnerer en LISTE af præcise | [src](../../../core/services/nerve_registry.py#L161) |
| function | `is_compliant` | `(manifest)` | True hvis manifestet består HELE kontrakten (ingen fejl). | [src](../../../core/services/nerve_registry.py#L238) |
| function | `_load_kv` | `(key)` | Læs en durabel KV-dict. Self-safe → {} ved enhver fejl/offline. | [src](../../../core/services/nerve_registry.py#L246) |
| function | `_save_kv` | `(key, value)` | Skriv en durabel KV-dict. Self-safe → False ved fejl (aldrig raise). | [src](../../../core/services/nerve_registry.py#L256) |
| function | `register` | `(manifest, *, now=…)` | Registrér en komponent i det durable registry — men KUN hvis den består HELE | [src](../../../core/services/nerve_registry.py#L266) |
| function | `unregister` | `(name)` | Fjern en komponent fra registry. Self-safe. | [src](../../../core/services/nerve_registry.py#L291) |
| function | `get_manifest` | `(name)` | Hent ét registreret manifest. Self-safe → None. | [src](../../../core/services/nerve_registry.py#L304) |
| function | `is_registered` | `(name)` | — | [src](../../../core/services/nerve_registry.py#L313) |
| function | `all_manifests` | `()` | Alle registrerede manifester. Self-safe → []. | [src](../../../core/services/nerve_registry.py#L320) |
| function | `registered_names` | `()` | Navne på alt der er registreret (til connectivity-audittens compliant-markering). | [src](../../../core/services/nerve_registry.py#L332) |
| function | `compliant_names` | `()` | Navne på registrerede komponenter der STADIG består kontrakten (selv-audit-basis). | [src](../../../core/services/nerve_registry.py#L340) |
| function | `to_manifest` | `(descriptor, *, name=…, cluster=…, kind=…, contract_variant=…, klass=…, identity_tier=…, capabilities=…, mode=…, description=…, module_path=…, entrypoint=…, interface=…, kill_switch_key=…, identity_signature=…)` | Adapter: bring en EKSISTERENDE nerve/gate/daemon under kontrakten uden at rewrite | [src](../../../core/services/nerve_registry.py#L357) |
| function | `_identity_secret` | `(tier)` | Læs den per-identitet signing-hemmelighed fra runtime.json (aldrig committet). | [src](../../../core/services/nerve_registry.py#L427) |
| function | `_canonical_identity_payload` | `(manifest)` | Kanonisk, stabil streng der SIGNERES — binder identiteten til modulets kerne-form. | [src](../../../core/services/nerve_registry.py#L442) |
| function | `sign_manifest` | `(manifest, *, tier=…)` | Producér en identitets-signatur for et manifest (lokal tooling — kræver hemmeligheden | [src](../../../core/services/nerve_registry.py#L453) |
| function | `verify_identity` | `(manifest)` | Verificér manifestets identitets-signatur mod den lokale runtime.json-hemmelighed. | [src](../../../core/services/nerve_registry.py#L467) |
| class | `GovernedPluginLoader` | `` | Den HØJEST-privilegerede dør. Et plugin aktiveres ALDRIG uden: | [src](../../../core/services/nerve_registry.py#L496) |
| method | `GovernedPluginLoader.__init__` | `(self, *, approval_key=…)` | — | [src](../../../core/services/nerve_registry.py#L507) |
| method | `GovernedPluginLoader._load` | `(self)` | — | [src](../../../core/services/nerve_registry.py#L511) |
| method | `GovernedPluginLoader._save` | `(self, data)` | — | [src](../../../core/services/nerve_registry.py#L514) |
| method | `GovernedPluginLoader._record` | `(self, name)` | — | [src](../../../core/services/nerve_registry.py#L517) |
| method | `GovernedPluginLoader._write_record` | `(self, name, rec)` | — | [src](../../../core/services/nerve_registry.py#L521) |
| method | `GovernedPluginLoader.submit` | `(self, manifest, *, now=…)` | Indlever et plugin til governed load. Verificerer identitet + kontrakt og lander | [src](../../../core/services/nerve_registry.py#L528) |
| method | `GovernedPluginLoader.approve` | `(self, name, *, approver_tier, now=…)` | Eksplicit owner/claude sign-off. KUN owner/claude kan godkende (approver_tier). | [src](../../../core/services/nerve_registry.py#L570) |
| method | `GovernedPluginLoader.reject` | `(self, name, *, reason=…)` | Eksplicit afvisning (owner-veto). Self-safe. | [src](../../../core/services/nerve_registry.py#L596) |
| method | `GovernedPluginLoader.activate` | `(self, name, *, loader_fn=…, now=…)` | Aktivér et GODKENDT plugin. Umuligt uden forudgående ``approve`` (spec-invariant: | [src](../../../core/services/nerve_registry.py#L611) |
| method | `GovernedPluginLoader.status` | `(self, name)` | — | [src](../../../core/services/nerve_registry.py#L669) |
| method | `GovernedPluginLoader.pending` | `(self)` | — | [src](../../../core/services/nerve_registry.py#L673) |
| method | `GovernedPluginLoader.is_active` | `(self, name)` | — | [src](../../../core/services/nerve_registry.py#L680) |
| method | `GovernedPluginLoader._audit` | `(self, event, name, tier, *, approver=…, errors=…)` | Bedste-indsats audit til Centralen. Self-safe — audit må aldrig vælte loaderen. | [src](../../../core/services/nerve_registry.py#L684) |
| function | `loader` | `()` | — | [src](../../../core/services/nerve_registry.py#L704) |
| function | `seed_known_nerves` | `(*, now=…)` | Registrér de par EKSISTERENDE nerver ovenfor mod kontrakten — proof-of-adapter. | [src](../../../core/services/nerve_registry.py#L755) |

## `core/services/network_health.py`
_core/services/network_health.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `measure_api_latency` | `(url=…, timeout=…)` | (ok, latency_ms) for den lokale API. TCP+HTTP round-trip mod /health. Self-safe. | [src](../../../core/services/network_health.py#L63) |
| function | `_latest` | `(cluster, nerve)` | Seneste tidsserie-værdi for en nerve (samme proces). None hvis tom. | [src](../../../core/services/network_health.py#L79) |
| function | `_hosts_down` | `()` | Hosts hvis seneste reachability-sample er 'nede' (infra_sense skriver -1.0 ved nede). | [src](../../../core/services/network_health.py#L88) |
| function | `run_network_health_tick` | `(*, trigger=…, last_visible_at=…)` | Cadence-producer: fuse netværks-telemetri → ét signal. Bulletproof — kaster ALDRIG. | [src](../../../core/services/network_health.py#L126) |
| function | `_reset_for_tests` | `()` | Testhjælper — nulstil debounce-state. Ikke til produktionsbrug. | [src](../../../core/services/network_health.py#L202) |
| function | `register_network_health_producer` | `()` | Registrér netværks-helbred som cadence-producer (~hvert 2 min). Read-only, self-safe. | [src](../../../core/services/network_health.py#L210) |

## `core/services/nexus_attention.py`
_Broen mellem en indgående Nexus-besked og Jarvis' opmærksomhed._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `importance_for` | `(priority)` | Indbakkens `importance` for en Nexus-prioritet — den gamle kontrakt. | [src](../../../core/services/nexus_attention.py#L101) |
| function | `er_til_jarvis` | `(record)` | Er Jarvis modtager — direkte ELLER som medlem af et rum beskeden gik til? | [src](../../../core/services/nexus_attention.py#L120) |
| function | `ulaeste_til_jarvis` | `(data, *, siden=…)` | Beskeder til Jarvis som han endnu ikke har læst, nyeste først. | [src](../../../core/services/nexus_attention.py#L138) |
| function | `er_opmaerksomhedskraevende` | `(record)` | Fortjener denne besked at vække et run når intet kører? | [src](../../../core/services/nexus_attention.py#L165) |
| function | `beskrivelse_for` | `(record, *, maks=…)` | Én linje der bærer afsender, type, prioritet og samtalerelation. | [src](../../../core/services/nexus_attention.py#L191) |
| function | `maa_vaekke` | `(kilde_id)` | Skal en nexus-inbox-post med dette `kilde_id` kunne vække? | [src](../../../core/services/nexus_attention.py#L225) |
| function | `noter_laest` | `(kilde_id)` | Skriv læsekvittering for en nexus-besked — uden om mandat-laget. | [src](../../../core/services/nexus_attention.py#L248) |
| function | `noter_behandlet` | `(kilde_id, *, bevis=…, response_ref=…)` | Sæt den TERMINALE behandlings-tilstand for en nexus-besked. | [src](../../../core/services/nexus_attention.py#L319) |
| function | `_saet_behandlet` | `(record, bevis, *, response_ref=…)` | Sæt felterne der udgør den terminale tilstand (inkl. valgfri `response_ref`). Mutér, gem ikke. | [src](../../../core/services/nexus_attention.py#L362) |
| function | `_publicer_behandlet` | `(kid, bevis, *, response_ref=…)` | Udgiv kvitteringen. En fejlet udgivelse må ikke vælte bogføringen. | [src](../../../core/services/nexus_attention.py#L378) |
| function | `_valider_batch_input` | `(kilde_ids, response_ref)` | Validér rå input til `noter_behandlet_batch` før låsen tages. | [src](../../../core/services/nexus_attention.py#L403) |
| function | `noter_behandlet_batch` | `(kilde_ids, *, response_ref, bevis=…, torr_koersel=…)` | Markér N Nexus-beskeder til Jarvis som `processed` med en fælles `response_ref` — atomisk. | [src](../../../core/services/nexus_attention.py#L471) |
| function | `luk_ved_jarvis_svar` | `(post_id, svar_id)` | Kvittér posten Jarvis lige har besvaret med `reply_to`. | [src](../../../core/services/nexus_attention.py#L587) |
| function | `_haandterede_kandidater` | `(data, haandterede)` | Poster et run har BEVIST at have behandlet: mine, `pending`, bevis ikke tomt. | [src](../../../core/services/nexus_attention.py#L611) |
| function | `afslut_forpligtelsesfrie` | `(*, torr_koersel=…, haandterede=…)` | Keep the old entry point for explicit treatment receipts only. | [src](../../../core/services/nexus_attention.py#L628) |

## `core/services/nexus_brain_readonly.py`
_Read-only low-level primitives for Nexus brain and canonical identity reads._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `new_trace_id` | `()` | — | [src](../../../core/services/nexus_brain_readonly.py#L67) |
| function | `utc_now_iso` | `()` | — | [src](../../../core/services/nexus_brain_readonly.py#L71) |
| function | `_safe_principal_label` | `(mandate)` | — | [src](../../../core/services/nexus_brain_readonly.py#L75) |
| function | `emit_audit` | `(event_name, *, mandate, operation, status, code, trace_id, result_count=…, visibility_scope=…, redacted=…)` | Publish a strictly content-free access audit event on the event bus. | [src](../../../core/services/nexus_brain_readonly.py#L83) |
| function | `require_principal` | `(mandate, capability, *, event_name, operation, trace_id, visibility_scope)` | Defence-in-depth principal + mandate + capability verification. | [src](../../../core/services/nexus_brain_readonly.py#L119) |
| function | `validate_params_dict` | `(params, allowed_keys)` | — | [src](../../../core/services/nexus_brain_readonly.py#L149) |
| function | `parse_int_param` | `(params, key, *, default, minimum, maximum)` | — | [src](../../../core/services/nexus_brain_readonly.py#L163) |
| function | `parse_bool_param` | `(params, key, *, default)` | — | [src](../../../core/services/nexus_brain_readonly.py#L176) |
| function | `parse_iso_bound` | `(raw, *, key, end_of_day)` | — | [src](../../../core/services/nexus_brain_readonly.py#L185) |
| function | `parse_stored_datetime` | `(value)` | — | [src](../../../core/services/nexus_brain_readonly.py#L210) |
| function | `iso_str` | `(value)` | — | [src](../../../core/services/nexus_brain_readonly.py#L225) |
| function | `parse_tags_value` | `(raw)` | — | [src](../../../core/services/nexus_brain_readonly.py#L230) |
| function | `_runtime_host_prefixes` | `()` | — | [src](../../../core/services/nexus_brain_readonly.py#L245) |
| function | `redact_text` | `(text)` | Apply secret_redaction.redact() plus private-key and host-path redaction. | [src](../../../core/services/nexus_brain_readonly.py#L260) |
| function | `sha256_text` | `(text)` | — | [src](../../../core/services/nexus_brain_readonly.py#L275) |
| function | `paginate_lines` | `(text, *, start_line, max_lines, max_chars)` | — | [src](../../../core/services/nexus_brain_readonly.py#L279) |
| function | `make_excerpt` | `(body, query=…, *, max_chars=…)` | — | [src](../../../core/services/nexus_brain_readonly.py#L306) |
| function | `open_index_readonly` | `()` | Open ``jarvis_brain_index.sqlite`` strictly read-only via SQLite URI. | [src](../../../core/services/nexus_brain_readonly.py#L333) |
| function | `safe_brain_entry_path` | `(rel_path)` | Resolve an index relative path strictly inside ``brain_dir()`` without symlinks. | [src](../../../core/services/nexus_brain_readonly.py#L348) |
| function | `load_verified_public_entry` | `(entry_id, rel_path, *, include_archived)` | Read and independently verify an entry's authoritative YAML frontmatter on disk. | [src](../../../core/services/nexus_brain_readonly.py#L381) |

## `core/services/nexus_central_gateway.py`
_Small, fail-closed Nexus gateway to existing Central projections._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Area` | `` | — | [src](../../../core/services/nexus_central_gateway.py#L27) |
| function | `_call` | `(module, function, *, kwargs=…, wrap=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L32) |
| function | `_mcp_json` | `(function)` | — | [src](../../../core/services/nexus_central_gateway.py#L38) |
| class | `UnsafeProjection` | `` | — | [src](../../../core/services/nexus_central_gateway.py#L183) |
| function | `_safe_key` | `(key)` | — | [src](../../../core/services/nexus_central_gateway.py#L187) |
| function | `_reduce` | `(value, *, depth=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L196) |
| function | `_audit_denial` | `(code, area=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L220) |
| function | `_denied` | `(code, error, *, area=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L230) |
| function | `_require` | `(mandate, capability)` | — | [src](../../../core/services/nexus_central_gateway.py#L235) |
| function | `discover` | `(mandate)` | — | [src](../../../core/services/nexus_central_gateway.py#L242) |
| function | `read` | `(mandate, area)` | — | [src](../../../core/services/nexus_central_gateway.py#L251) |
| function | `message` | `(mandate, *, contribution_kind, summary, idempotency_key, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, correlation_id=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L275) |

## `core/services/nexus_closed_task_policy.py`
_Honest fate for Nexus messages addressed to a closed side task._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `extract_side_task_ref` | `(value)` | Return the referenced ``side-...`` id from an addressing field, or ``""``. | [src](../../../core/services/nexus_closed_task_policy.py#L51) |
| function | `resolve_target_side_task_id` | `(record, *, messages=…, include_task_id=…)` | Resolve the side-task ID a Nexus message or gate item is addressed to. | [src](../../../core/services/nexus_closed_task_policy.py#L62) |
| function | `load_tasks_index` | `()` | Load ``side_task_id -> task`` from ``side_tasks``, or ``None`` if unreadable. | [src](../../../core/services/nexus_closed_task_policy.py#L109) |
| function | `lookup_closed_side_task` | `(side_task_id, *, tasks_by_id=…)` | Return safe closed-task metadata if ``side_task_id`` is terminal, else ``None``. | [src](../../../core/services/nexus_closed_task_policy.py#L128) |
| function | `format_closed_task_reason` | `(closed_task)` | Human-readable audit/inbox reason citing the closed task and its closure time. | [src](../../../core/services/nexus_closed_task_policy.py#L161) |
| function | `is_direct_inbound_external` | `(record)` | True only for direct (non-room) external messages addressed to Jarvis. | [src](../../../core/services/nexus_closed_task_policy.py#L171) |
| function | `_close_inbox_row` | `(message_id, reason)` | Close the open ``db_inbox`` row for an archived Nexus message (best-effort). | [src](../../../core/services/nexus_closed_task_policy.py#L185) |
| function | `archive_message_for_closed_task` | `(message_id, closed_task, *, now=…, stage=…)` | Mark one direct inbound message as honestly archived for its closed side task. | [src](../../../core/services/nexus_closed_task_policy.py#L211) |
| function | `archive_if_target_task_closed` | `(message_id, *, now=…, stage=…)` | Check one message's target side task; archive and return closed metadata if closed. | [src](../../../core/services/nexus_closed_task_policy.py#L277) |

## `core/services/nexus_collaboration.py`
_Nexus — the first bounded collaboration interface for an external principal._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `peer_recipients` | `(principal_id)` | Everyone this peer may address: the owner plus every OTHER peer. | [src](../../../core/services/nexus_collaboration.py#L241) |
| function | `_er_tilbagekaldt` | `(uid, tilbagekaldte)` | Er ``uid`` tilbagekaldt — under NOGEN af ejerens id-former? | [src](../../../core/services/nexus_collaboration.py#L520) |
| function | `resolve_principal` | `(principal_id)` | The effective Nexus mandate for ANY principal — internal first, then external. | [src](../../../core/services/nexus_collaboration.py#L538) |
| function | `_now` | `()` | — | [src](../../../core/services/nexus_collaboration.py#L597) |
| function | `payload_hash` | `(payload)` | Stable hash of a proposal payload — the thing an approval binds to. | [src](../../../core/services/nexus_collaboration.py#L601) |
| function | `_indhold` | `(forslag)` | The canonical content an approval binds to. | [src](../../../core/services/nexus_collaboration.py#L611) |
| function | `_laas` | `()` | Serialise read-modify-write on the proposal store. | [src](../../../core/services/nexus_collaboration.py#L638) |
| function | `_grant_scoped_capabilities` | `(principal_id)` | Capabilities an external principal holds ONLY through an active grant. | [src](../../../core/services/nexus_collaboration.py#L672) |
| function | `resolve_external` | `(principal_id)` | The effective mandate for an external principal — or ``None``. | [src](../../../core/services/nexus_collaboration.py#L724) |
| function | `may_address` | `(mandate, recipient_principal)` | May this principal address ``recipient_principal`` under its communication mandate? | [src](../../../core/services/nexus_collaboration.py#L809) |
| function | `may` | `(mandate, capability)` | Does this external mandate hold that capability? | [src](../../../core/services/nexus_collaboration.py#L857) |
| function | `er_verificeret_ejer` | `(role, principal_id)` | Owner = the role «owner» in a verified token AND a real identity. | [src](../../../core/services/nexus_collaboration.py#L877) |
| function | `_revocation_sti` | `()` | — | [src](../../../core/services/nexus_collaboration.py#L888) |
| function | `_revocations` | `()` | Identities revoked at runtime — or ``None`` when the state is UNKNOWN. | [src](../../../core/services/nexus_collaboration.py#L894) |
| function | `_revocation_laas` | `()` | Serialise read-modify-write on the revocation list. | [src](../../../core/services/nexus_collaboration.py#L941) |
| function | `_skriv_tilbagekaldelser` | `(revoked, *, reason=…)` | Atomic write: a crash mid-write must not leave a half-written list. | [src](../../../core/services/nexus_collaboration.py#L959) |
| function | `revoke_principal` | `(principal_id, *, reason=…)` | Revoke an external identity's access — effective on the next request. | [src](../../../core/services/nexus_collaboration.py#L976) |
| function | `restore_principal` | `(principal_id)` | Lift a runtime revocation. The register entry still governs the mandate. | [src](../../../core/services/nexus_collaboration.py#L998) |
| function | `er_ekstern_principal` | `(principal_id)` | Is this identity judged by the EXTERNAL contract? | [src](../../../core/services/nexus_collaboration.py#L1015) |
| function | `_er_beviselig_ejer` | `(uid)` | Is this uid the house's owner — provable without the revocation list? | [src](../../../core/services/nexus_collaboration.py#L1038) |
| function | `eksterne_kapabiliteter` | `(principal_id)` | The capabilities an external identity holds RIGHT NOW — possibly none. | [src](../../../core/services/nexus_collaboration.py#L1057) |
| function | `_lager` | `()` | The proposal store — a JSON file under the runtime home. | [src](../../../core/services/nexus_collaboration.py#L1085) |
| function | `_load` | `()` | — | [src](../../../core/services/nexus_collaboration.py#L1097) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_collaboration.py#L1111) |
| function | `submit_proposal` | `(mandate, *, title, prompt, rationale=…, kind=…, priority=…, room_id=…)` | An external principal files a proposal. It has NO operational effect. | [src](../../../core/services/nexus_collaboration.py#L1120) |
| function | `_auto_intake` | `(proposal_id, *, priority=…)` | Register a verified proposal as a side task. NEVER authorizes, activates or wakes. | [src](../../../core/services/nexus_collaboration.py#L1198) |
| function | `edit_proposal` | `(mandate, proposal_id, *, title=…, prompt=…)` | Edit an own proposal. An approved proposal is invalidated by an edit. | [src](../../../core/services/nexus_collaboration.py#L1261) |
| function | `_synkroniser_intake` | `(forslag)` | Før en redigeret proposal ind i sideopgaven som intake registrerede. | [src](../../../core/services/nexus_collaboration.py#L1309) |
| function | `reconcile_intake_versions` | `(*, apply=…)` | Find — og med `apply=True` ret — forslag hvis intake-sideopgave er skredet. | [src](../../../core/services/nexus_collaboration.py#L1344) |
| function | `approve_proposal` | `(proposal_id, *, approver, expected_hash=…)` | Owner approval of ONE exact version. | [src](../../../core/services/nexus_collaboration.py#L1381) |
| function | `hand_over` | `(proposal_id, *, actor)` | Turn an approved proposal into a real side task — the house's own register. | [src](../../../core/services/nexus_collaboration.py#L1430) |
| function | `read_proposal` | `(mandate, proposal_id, *, ejer=…)` | Read one proposal — OWN only, unless the verified principal is the owner. | [src](../../../core/services/nexus_collaboration.py#L1538) |
| function | `list_proposals` | `(mandate, *, limit=…, ejer=…)` | List proposals — the principal's own, or all of them for the owner. | [src](../../../core/services/nexus_collaboration.py#L1572) |
| function | `task_status` | `(mandate, proposal_id, *, ejer=…)` | Status, result and evidence for the task an OWN proposal became. | [src](../../../core/services/nexus_collaboration.py#L1589) |
| function | `_publish` | `(kind, forslag)` | Publish the step to the event bus — attribution comes from the actor context. | [src](../../../core/services/nexus_collaboration.py#L1706) |

## `core/services/nexus_contract_revisions.py`
_Stable revisions for comparing independently obtained Nexus self views._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_digest` | `(value)` | — | [src](../../../core/services/nexus_contract_revisions.py#L9) |
| function | `contract_revisions` | `(mandate, operations)` | Fingerprint effective own authority and the public registry, never credentials. | [src](../../../core/services/nexus_contract_revisions.py#L13) |

## `core/services/nexus_delegated_authority.py`
_Authoritative Nexus delegated authority service (multi-hop scoped grants)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DelegationError` | `` | Fail-closed authority refusal with stable machine-readable code. | [src](../../../core/services/nexus_delegated_authority.py#L51) |
| method | `DelegationError.__init__` | `(self, code, message)` | — | [src](../../../core/services/nexus_delegated_authority.py#L54) |
| function | `_audit` | `(event_name, payload)` | — | [src](../../../core/services/nexus_delegated_authority.py#L59) |
| function | `_parse_iso` | `(value, field_name)` | — | [src](../../../core/services/nexus_delegated_authority.py#L70) |
| function | `_path_inside_any` | `(path, roots)` | — | [src](../../../core/services/nexus_delegated_authority.py#L83) |
| function | `_roots_are_subset` | `(child_roots, parent_roots)` | — | [src](../../../core/services/nexus_delegated_authority.py#L95) |
| function | `_normalize_list` | `(values, field_name)` | — | [src](../../../core/services/nexus_delegated_authority.py#L104) |
| function | `_check_side_effect` | `(value)` | — | [src](../../../core/services/nexus_delegated_authority.py#L117) |
| function | `_validate_delegation_bounds` | `(*, can_delegate, max_depth, max_fanout)` | — | [src](../../../core/services/nexus_delegated_authority.py#L124) |
| function | `_walk_and_validate_chain_in_tx` | `(conn, grant_id, *, now, require_can_delegate_on_all=…)` | Walk leaf -> root and return ``[root, ..., leaf]`` after full validation. | [src](../../../core/services/nexus_delegated_authority.py#L149) |
| function | `_intersect_chain_scope` | `(chain)` | — | [src](../../../core/services/nexus_delegated_authority.py#L254) |
| function | `issue_root_grant` | `(*, issuer_principal, issuer_role, subject_principal, allowed_operations=…, allowed_tools=…, workspace_roots=…, max_side_effect=…, can_delegate=…, max_depth=…, max_fanout=…, permitted_delegates=…, budget_tokens=…, expires_at, not_before=…, tenant=…, audience=…, policy_version=…, approval_ref=…, payload_hash=…)` | Issue a root ``owner_direct`` grant. Strictly owner-only. | [src](../../../core/services/nexus_delegated_authority.py#L284) |
| function | `delegate_grant` | `(*, caller_principal, params, now=…)` | Issue a strictly narrowed child grant (``authority_kind='delegated'``). | [src](../../../core/services/nexus_delegated_authority.py#L384) |
| function | `verify_grant` | `(*, grant_id, subject_principal=…, operation=…, tool_name=…, side_effect=…, workspace_path=…, tenant=…, audience=…, recipient_capabilities=…, operation_capability=…, now=…)` | Verify complete ancestor chain and return effective provenance envelope. | [src](../../../core/services/nexus_delegated_authority.py#L603) |
| function | `revoke_grant` | `(*, grant_id, actor_principal, actor_role=…, reason=…)` | Revoke ``grant_id`` and cascade to all descendants + active reservations atomically. | [src](../../../core/services/nexus_delegated_authority.py#L697) |
| function | `reserve_root_budget` | `(*, grant_id, subject_principal, effect_key, budget_tokens, operation=…, payload_hash=…, now=…)` | Atomically reserve shared root budget, serialized with revocation and idempotent by effect_key. | [src](../../../core/services/nexus_delegated_authority.py#L769) |
| function | `settle_root_budget` | `(*, effect_key, actual_tokens)` | Settle an active reservation to actual usage (idempotent once settled). | [src](../../../core/services/nexus_delegated_authority.py#L841) |
| function | `list_grants_for_caller` | `(mandate, params)` | — | [src](../../../core/services/nexus_delegated_authority.py#L873) |
| function | `read_grant_for_caller` | `(mandate, params)` | — | [src](../../../core/services/nexus_delegated_authority.py#L879) |
| function | `verify_grant_for_caller` | `(mandate, params)` | — | [src](../../../core/services/nexus_delegated_authority.py#L890) |
| function | `delegate_grant_for_caller` | `(mandate, params)` | — | [src](../../../core/services/nexus_delegated_authority.py#L909) |
| function | `revoke_grant_for_caller` | `(mandate, params)` | — | [src](../../../core/services/nexus_delegated_authority.py#L914) |
| function | `_caller_principal` | `(mandate)` | — | [src](../../../core/services/nexus_delegated_authority.py#L926) |

