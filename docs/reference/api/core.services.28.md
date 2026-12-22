# `core.services.28` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/read_before_write_guard.py`
_Read-before-write guard — prevents overwrite of existing files without prior read._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_cache_key` | `(session_id, abs_path)` | — | [src](../../../core/services/read_before_write_guard.py#L71) |
| function | `record_read` | `(path, session_id=…)` | Record that a file has been read in this session. | [src](../../../core/services/read_before_write_guard.py#L75) |
| function | `_was_read` | `(abs_path, session_id)` | True if `abs_path` was read in this session within the TTL window. | [src](../../../core/services/read_before_write_guard.py#L93) |
| function | `is_protected` | `(path)` | True if the path's basename is in the protected set. | [src](../../../core/services/read_before_write_guard.py#L117) |
| function | `_kraever_laesning` | `(target)` | True hvis denne fil kraever laesning foerst. | [src](../../../core/services/read_before_write_guard.py#L132) |
| function | `was_read` | `(path, session_id=…)` | Offentlig, STI-baseret laese-status — uden navne-filter. | [src](../../../core/services/read_before_write_guard.py#L143) |
| function | `check_read_before_write` | `(path, session_id=…)` | Check whether a file write should be allowed for this path. | [src](../../../core/services/read_before_write_guard.py#L159) |
| function | `_normalize_path` | `(p, *, base=…)` | Best-effort resolve of a path token (may be ~/, relative, ./). | [src](../../../core/services/read_before_write_guard.py#L250) |
| function | `_samme_navn_andetsteds` | `(target)` | Findes en AEGTE fil med samme beskyttede navn i et kendt workspace? | [src](../../../core/services/read_before_write_guard.py#L262) |
| function | `check_bash_command_safe` | `(command, *, session_id=…, cwd=…)` | Sniff a bash command for protected-file overwrites without prior read. | [src](../../../core/services/read_before_write_guard.py#L288) |
| function | `clear_session` | `(session_id=…)` | Clear all recent-read entries for a session in shared_cache. | [src](../../../core/services/read_before_write_guard.py#L454) |
| function | `get_session_reads` | `(session_id=…)` | Return the set of paths read in this session (for debugging). | [src](../../../core/services/read_before_write_guard.py#L463) |
| function | `build_read_before_write_guard_surface` | `()` | MC surface — read-only meta-projection. | [src](../../../core/services/read_before_write_guard.py#L490) |
| function | `_emit_read_before_write_guard_event` | `(kind, payload=…)` | Efterlad et spor for hvert udfald af vagtens dom. | [src](../../../core/services/read_before_write_guard.py#L502) |
| function | `_normalize_operator_path` | `(path)` | Light normalization for cross-OS path consistency. | [src](../../../core/services/read_before_write_guard.py#L546) |
| function | `_operator_cache_key` | `(session_id, norm_path)` | — | [src](../../../core/services/read_before_write_guard.py#L559) |
| function | `record_operator_read` | `(path, session_id=…)` | Note that the operator side has read this path. Best-effort. | [src](../../../core/services/read_before_write_guard.py#L563) |
| function | `_operator_was_read` | `(norm_path, session_id)` | — | [src](../../../core/services/read_before_write_guard.py#L579) |
| function | `check_operator_read_before_write` | `(path, session_id=…, file_exists=…)` | Block operator_write_file / operator_edit_file on existing files | [src](../../../core/services/read_before_write_guard.py#L599) |
| function | `_session_edits_key` | `(session_id)` | — | [src](../../../core/services/read_before_write_guard.py#L660) |
| function | `record_operator_edit` | `(path, session_id=…, kind=…)` | Record that the operator side mutated this file. kind is 'edit' or 'write'. | [src](../../../core/services/read_before_write_guard.py#L664) |
| function | `get_session_edit_summary` | `(session_id=…)` | Return the running tally for this session. Empty dict if nothing yet. | [src](../../../core/services/read_before_write_guard.py#L697) |

## `core/services/reasoning_classifier.py`
_Reasoning classifier — router that picks fast / reasoning / deep tier._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_score_patterns` | `(text, patterns)` | — | [src](../../../core/services/reasoning_classifier.py#L65) |
| function | `classify_reasoning_tier` | `(message, *, task_hint=…)` | Pick reasoning tier for a user message (or task description). | [src](../../../core/services/reasoning_classifier.py#L75) |
| function | `reasoning_tier_section` | `(message)` | Format tier verdict as a prompt-awareness section. None for fast tier | [src](../../../core/services/reasoning_classifier.py#L210) |
| function | `_exec_reasoning_classify` | `(args)` | — | [src](../../../core/services/reasoning_classifier.py#L227) |
| function | `build_reasoning_classifier_surface` | `()` | — | [src](../../../core/services/reasoning_classifier.py#L275) |
| function | `_emit_tier_event` | `(tier, score)` | — | [src](../../../core/services/reasoning_classifier.py#L284) |

## `core/services/reasoning_continuity.py`
_Reasoning-kontinuitet gennem et forloeb — ét sted, ikke tre kopier._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ContinuityReport` | `` | Hvad der faktisk skete med reasoning-feltet i denne beskedliste. | [src](../../../core/services/reasoning_continuity.py#L115) |
| method | `ContinuityReport.state` | `(self)` | Den samlede tilstand: det vaerste der skete vinder. | [src](../../../core/services/reasoning_continuity.py#L131) |
| method | `ContinuityReport.complete` | `(self)` | Er hver eneste assistant-tur baaret af sin egen taenkning? | [src](../../../core/services/reasoning_continuity.py#L145) |
| method | `ContinuityReport.as_dict` | `(self)` | — | [src](../../../core/services/reasoning_continuity.py#L149) |
| function | `_thinking_block_info` | `(message)` | Læs native Messages ``thinking``-blokke i ``message["content"]``. | [src](../../../core/services/reasoning_continuity.py#L163) |
| function | `_reasoning_of` | `(message, *, extra_field=…)` | Turens eget reasoning — alle kendte feltnavne (og profilens eget felt). | [src](../../../core/services/reasoning_continuity.py#L187) |
| function | `is_placeholder` | `(text)` | Er teksten en kompatibilitets-placeholder frem for reasoning? | [src](../../../core/services/reasoning_continuity.py#L213) |
| function | `provenance_of` | `(message)` | Den vedvarende markering, hvis den findes og er gyldig. | [src](../../../core/services/reasoning_continuity.py#L218) |
| function | `classify` | `(message)` | Tilstanden for én assistant-tur — markeringen foerst, indholdet bagefter. | [src](../../../core/services/reasoning_continuity.py#L224) |
| function | `ensure_continuity` | `(messages, *, model=…, provider=…, translated=…, profile=…, strict_unknown=…)` | Udfyld manglende reasoning-felt ud fra :class:`HarnessProfile`, saet provenance og rapportér. | [src](../../../core/services/reasoning_continuity.py#L248) |
| function | `mark_translated` | `(messages)` | Markér en genbrugt beskedliste som oversat fra en anden provider. | [src](../../../core/services/reasoning_continuity.py#L361) |
| function | `carry_provenance` | `(source, rebuilt, *, key=…)` | Baer provenance fra en kilde-liste over i en genopbygget liste. | [src](../../../core/services/reasoning_continuity.py#L387) |

## `core/services/reasoning_detectors.py`
_Reasoning detectors for the reasoning-interceptor._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_downgrade_cognitive` | `(v, *, gate)` | Re-stamp a gate's verdict for the reasoning stage: keep GREEN/YELLOW, but a COGNITIVE RED | [src](../../../core/services/reasoning_detectors.py#L16) |
| function | `fact_gate_on_reasoning` | `(reasoning_text, ctx)` | fact_gate re-applied to reasoning. A number/status claim with NO backing tool-call in this | [src](../../../core/services/reasoning_detectors.py#L26) |
| function | `decision_gate_on_reasoning` | `(reasoning_text, ctx)` | decision_gate (commit cluster) re-applied to reasoning. Grounding = the active-decisions | [src](../../../core/services/reasoning_detectors.py#L43) |
| function | `veto_on_reasoning` | `(reasoning_text, ctx)` | ABSTAINER — veto-gaten kan ikke dømmes af agentens egen reasoning (målt 13/9-2026). | [src](../../../core/services/reasoning_detectors.py#L55) |
| function | `verification_on_reasoning` | `(reasoning_text, ctx)` | proactivity/verification gate re-applied. Grounding = the run's verification state (the gate | [src](../../../core/services/reasoning_detectors.py#L81) |
| function | `cross_user_share_on_reasoning` | `(reasoning_text, ctx)` | privacy/cross_user_share gate re-applied to reasoning. SECURITY — keeps RED (a leak forming | [src](../../../core/services/reasoning_detectors.py#L97) |
| function | `standing_orders_on_reasoning` | `(reasoning_text, ctx)` | Flag when the reasoning enters a risk class an active standing order governs. Grounding = | [src](../../../core/services/reasoning_detectors.py#L111) |
| function | `_drift_signal` | `(ctx)` | INDEPENDENT drift signal 0..1 from the Central's OWN affect/valence nerves + an | [src](../../../core/services/reasoning_detectors.py#L131) |
| function | `drift_on_reasoning` | `(reasoning_text, ctx)` | Affective drift (overconfidence). Grounding = the Central's own affect nerves + claim streak | [src](../../../core/services/reasoning_detectors.py#L151) |
| function | `tone_on_reasoning` | `(reasoning_text, ctx)` | Epistemic tone — a guess stated as fact. ANCHORED (invariant 3): runs ONLY if a truth/drift | [src](../../../core/services/reasoning_detectors.py#L169) |

## `core/services/reasoning_escalation.py`
_Reasoning escalation — compose tier + gate signals into a council recommendation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_safe_tier` | `(message)` | — | [src](../../../core/services/reasoning_escalation.py#L38) |
| function | `_safe_gate` | `()` | — | [src](../../../core/services/reasoning_escalation.py#L47) |
| function | `_recommend_path` | `(tier, failed, unverified, signals)` | Pick the escalation path that fits the situation. | [src](../../../core/services/reasoning_escalation.py#L62) |
| function | `evaluate_escalation` | `(message=…)` | Compose tier + gate into an escalation recommendation. | [src](../../../core/services/reasoning_escalation.py#L120) |
| function | `escalation_section` | `(message=…)` | Format escalation recommendation as a prompt-awareness section, or None. | [src](../../../core/services/reasoning_escalation.py#L176) |
| function | `_exec_recommend_escalation` | `(args)` | — | [src](../../../core/services/reasoning_escalation.py#L202) |
| function | `build_reasoning_escalation_surface` | `()` | — | [src](../../../core/services/reasoning_escalation.py#L232) |
| function | `_emit_escalation_event` | `(path, tier)` | — | [src](../../../core/services/reasoning_escalation.py#L241) |

## `core/services/reasoning_interceptor.py`
_Reasoning interceptor orchestrator. intercept_round() runs between a round's reasoning and the_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `InterceptOutcome` | `` | — | [src](../../../core/services/reasoning_interceptor.py#L15) |
| function | `_is_active` | `(grade)` | Active only if the per-grade kill-switch is EXPLICITLY flipped ON. DEFAULT OFF (shadow) — | [src](../../../core/services/reasoning_interceptor.py#L23) |
| function | `should_hold_tool_call` | `(outcome)` | True only for an ACTIVE RED outcome — the seam then holds the pending tool-call (via the | [src](../../../core/services/reasoning_interceptor.py#L44) |
| function | `_run_detectors` | `(ctx)` | Run the tripped cluster-gate adapters + standing-orders; return the WORST Verdict (GREEN if | [src](../../../core/services/reasoning_interceptor.py#L50) |
| function | `_observe` | `(outcome, *, run_id, round_num)` | Egress-free metadata-only pulse to the Central (never the reasoning text). Self-safe. | [src](../../../core/services/reasoning_interceptor.py#L101) |
| function | `build_reasoning_interceptor_surface` | `()` | Central-CLI view: recent interceptor verdicts. Self-safe, read-only. Returns static shape | [src](../../../core/services/reasoning_interceptor.py#L114) |
| function | `intercept_round_async` | `(*, run_id, round_num, reasoning_text, tool_calls_this_run, ctx=…, budget_ms=…)` | Async wrapper (invariant 4 — async/keepalive): runs the sync intercept in a thread with a | [src](../../../core/services/reasoning_interceptor.py#L140) |
| function | `intercept_round` | `(*, run_id, round_num, reasoning_text, tool_calls_this_run, ctx=…)` | — | [src](../../../core/services/reasoning_interceptor.py#L161) |

## `core/services/reasoning_prefilter.py`
_Deterministic pre-filter (interceptor invariant 5): cheap regex/heuristics over reasoning text →_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `prefilter` | `(reasoning_text, *, ctx=…, other_user_ids=…)` | Return the risk classes present in `reasoning_text`. Self-safe (never raises). | [src](../../../core/services/reasoning_prefilter.py#L15) |

## `core/services/reasoning_store.py`
_Reasoning Store — Phase 1 of Generalized Learning._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/services/reasoning_store.py#L34) |
| function | `_ensure_table` | `(conn)` | Idempotent table creation. | [src](../../../core/services/reasoning_store.py#L38) |
| function | `_cosine_similarity` | `(a, b)` | Cosine similarity between two equal-length vectors. | [src](../../../core/services/reasoning_store.py#L74) |
| function | `_parse_embedding` | `(raw)` | Safely parse embedding JSON, return empty list on failure. | [src](../../../core/services/reasoning_store.py#L86) |
| function | `_lexical_score` | `(query, text)` | — | [src](../../../core/services/reasoning_store.py#L97) |
| function | `capture_conclusion` | `(*, source, conclusion_text, context=…, confidence=…, embedding=…, source_record_id=…, metadata=…, emit_event=…, dedup_key=…, user_id=…)` | Store a reasoning conclusion and return its conclusion_id. | [src](../../../core/services/reasoning_store.py#L108) |
| function | `recall_reasoning` | `(*, query_text=…, query_embedding=…, source_filter=…, min_confidence=…, limit=…, days_back=…, user_id=…)` | Retrieve stored reasoning conclusions, ranked by relevance. | [src](../../../core/services/reasoning_store.py#L188) |
| function | `get_recent_conclusions` | `(*, source=…, limit=…, days_back=…)` | Quick access to recent conclusions, no embedding scoring. | [src](../../../core/services/reasoning_store.py#L299) |
| function | `is_enabled` | `()` | Check the killswitch setting. | [src](../../../core/services/reasoning_store.py#L314) |
| function | `set_enabled` | `(value)` | Set killswitch — toggle reasoning store on/off without restart. | [src](../../../core/services/reasoning_store.py#L320) |
| function | `compact_stale` | `(days=…, min_confidence=…)` | Delete stale low-confidence conclusions. Returns count removed. | [src](../../../core/services/reasoning_store.py#L326) |
| function | `compute_embedding` | `(text)` | Compute embedding vector for semantic search. | [src](../../../core/services/reasoning_store.py#L348) |

## `core/services/reboot_awareness_daemon.py`
_Reboot Awareness Daemon — proprioception: "I feel when I restart"._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_service_id` | `()` | Denne proces' service. Runtime tikker; API læser. | [src](../../../core/services/reboot_awareness_daemon.py#L65) |
| function | `_boot_id` | `()` | — | [src](../../../core/services/reboot_awareness_daemon.py#L78) |
| function | `_start_ticks` | `(pid=…)` | — | [src](../../../core/services/reboot_awareness_daemon.py#L87) |
| function | `_identity` | `()` | — | [src](../../../core/services/reboot_awareness_daemon.py#L96) |
| function | `_identity_key` | `(identity)` | — | [src](../../../core/services/reboot_awareness_daemon.py#L112) |
| function | `_storage_dir` | `()` | — | [src](../../../core/services/reboot_awareness_daemon.py#L119) |
| function | `_storage_path` | `(service_id=…)` | — | [src](../../../core/services/reboot_awareness_daemon.py#L123) |
| function | `_legacy_storage_path` | `()` | — | [src](../../../core/services/reboot_awareness_daemon.py#L127) |
| function | `_shutdown_path` | `(service_id=…)` | — | [src](../../../core/services/reboot_awareness_daemon.py#L131) |
| function | `_fsync_dir` | `(path)` | — | [src](../../../core/services/reboot_awareness_daemon.py#L137) |
| function | `_atomic_write_json` | `(path, data)` | Unik tmp i samme mappe + fsync + rename + fsync af mappe. | [src](../../../core/services/reboot_awareness_daemon.py#L145) |
| function | `_load_state` | `(path=…)` | (status, data). Status: missing|valid|corrupt|unavailable (R09). | [src](../../../core/services/reboot_awareness_daemon.py#L162) |
| function | `_load` | `()` | Bagudkompatibel læser (mortality_awareness m.fl.). | [src](../../../core/services/reboot_awareness_daemon.py#L183) |
| function | `_save` | `(data)` | Bagudkompatibel skriver til egen service-fil. Fejl meldes, sluges ikke tavst. | [src](../../../core/services/reboot_awareness_daemon.py#L196) |
| function | `_marker_lock` | `()` | Serialisér hele read-modify-write på tværs af tråde og processer. | [src](../../../core/services/reboot_awareness_daemon.py#L205) |
| function | `_transact` | `(mutator)` | Læs, mutér og gem under lås. Mutatoren returnerer transaktionens svar. | [src](../../../core/services/reboot_awareness_daemon.py#L218) |
| function | `_preserve_corrupt` | `(path)` | Bevar korrupt evidens i en sidefil i stedet for at overskrive den. | [src](../../../core/services/reboot_awareness_daemon.py#L238) |
| function | `_parse_ts` | `(value)` | — | [src](../../../core/services/reboot_awareness_daemon.py#L254) |
| function | `_parse_ts_quality` | `(value)` | (tid, kvalitet). Naive tider tolkes som UTC men markeres som naive. | [src](../../../core/services/reboot_awareness_daemon.py#L259) |
| function | `_process_start_at` | `()` | Denne proces' faktiske starttid fra /proc — ikke detektionstiden. | [src](../../../core/services/reboot_awareness_daemon.py#L273) |
| function | `_graceful_shutdown_marker` | `()` | Skriv shutdown-evidens i separat fil. Ingen lås, ingen RMW (R02/R07). | [src](../../../core/services/reboot_awareness_daemon.py#L298) |
| function | `_signal_handler` | `(signum, _frame)` | — | [src](../../../core/services/reboot_awareness_daemon.py#L313) |
| function | `_install_signal_handlers` | `()` | Installér tidligt, mål faktisk status, bevar eksisterende handlers. | [src](../../../core/services/reboot_awareness_daemon.py#L336) |
| function | `_shutdown_evidence` | `(data)` | Saml shutdown-evidens fra separat fil eller legacy-felter. | [src](../../../core/services/reboot_awareness_daemon.py#L366) |
| function | `_classify_restart` | `(data, prev_identity, prev_seen, prev_started, new_started)` | Adskilte evidensdimensioner (R05/R06). | [src](../../../core/services/reboot_awareness_daemon.py#L382) |
| function | `_stable_event_id` | `(service_id, prev_identity, new_identity)` | Uændret ved replay af samme overgang; forskellig for hver genstart. | [src](../../../core/services/reboot_awareness_daemon.py#L453) |
| function | `_incident_fields` | `(result)` | — | [src](../../../core/services/reboot_awareness_daemon.py#L466) |
| function | `_deliver_pending` | `()` | Forsøg at levere alle pending incidents; kvittér kun efter row-id. | [src](../../../core/services/reboot_awareness_daemon.py#L498) |
| function | `detect_reboot` | `()` | Registrér procesovergangen holdbart, lever pending, publicér event. | [src](../../../core/services/reboot_awareness_daemon.py#L531) |
| function | `_detect_reboot_locked` | `()` | — | [src](../../../core/services/reboot_awareness_daemon.py#L544) |
| function | `_deliver_pending_quietly` | `()` | — | [src](../../../core/services/reboot_awareness_daemon.py#L681) |
| function | `_update_last_seen` | `(pid)` | Heartbeat under lås. En forældet proces må ikke overskrive en nyere. | [src](../../../core/services/reboot_awareness_daemon.py#L692) |
| function | `tick` | `(_seconds=…)` | Heartbeat hook: første kald detekterer, derefter last_seen + retry. | [src](../../../core/services/reboot_awareness_daemon.py#L718) |
| function | `get_last_boot_event` | `()` | — | [src](../../../core/services/reboot_awareness_daemon.py#L732) |
| function | `_tikket_for_nylig` | `(last_seen, now)` | Levendetegn inden for vinduet. Fremtidige tider er ikke liveness. | [src](../../../core/services/reboot_awareness_daemon.py#L741) |
| function | `build_reboot_awareness_surface` | `()` | — | [src](../../../core/services/reboot_awareness_daemon.py#L750) |
| function | `_gap_text` | `(event)` | — | [src](../../../core/services/reboot_awareness_daemon.py#L780) |
| function | `_surface_summary` | `(event, uptime)` | — | [src](../../../core/services/reboot_awareness_daemon.py#L787) |
| function | `build_reboot_awareness_prompt_section` | `()` | Announce recent reboot once; stays silent after first ~10 min. | [src](../../../core/services/reboot_awareness_daemon.py#L806) |

## `core/services/reboot_repository_check.py`
_Bounded, read-only repository verification after an unexpected restart._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `check_repository` | `(repo, *, timeout=…)` | — | [src](../../../core/services/reboot_repository_check.py#L15) |
| function | `_check_and_report` | `(repo, reboot_at)` | — | [src](../../../core/services/reboot_repository_check.py#L41) |
| function | `schedule_check` | `(event)` | Called by the existing once-per-process reboot detector, never by ticks. | [src](../../../core/services/reboot_repository_check.py#L53) |

## `core/services/recall.py`
_One recall path over every memory source (memory repair 2026-09-04, R5)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_clip` | `(text, cap=…)` | — | [src](../../../core/services/recall.py#L63) |
| function | `_dedupe_key` | `(text)` | — | [src](../../../core/services/recall.py#L68) |
| function | `_terms` | `(text)` | — | [src](../../../core/services/recall.py#L73) |
| function | `_lexical_coverage` | `(query, text)` | — | [src](../../../core/services/recall.py#L85) |
| function | `_default_sources_for_query` | `(query)` | — | [src](../../../core/services/recall.py#L93) |
| function | `_source_workspace` | `(query, limit)` | — | [src](../../../core/services/recall.py#L103) |
| function | `_source_brain` | `(query, limit)` | — | [src](../../../core/services/recall.py#L119) |
| function | `_source_private_brain` | `(query, limit)` | — | [src](../../../core/services/recall.py#L145) |
| function | `_source_sensory` | `(query, limit)` | — | [src](../../../core/services/recall.py#L170) |
| function | `_rank_score` | `(index)` | FTS5 bm25() giver 0,05-0,09 efter 1/(1+|rank|) — aldrig konkurrencedygtig | [src](../../../core/services/recall.py#L188) |
| function | `_source_session_summary` | `(query, limit)` | — | [src](../../../core/services/recall.py#L198) |
| function | `_source_chat` | `(query, limit)` | — | [src](../../../core/services/recall.py#L212) |
| function | `_source_chronicle` | `(query, limit)` | — | [src](../../../core/services/recall.py#L228) |
| function | `fuse` | `(query, candidates)` | Re-score candidates: 0.6 × native + 0.4 × BM25 (over the candidate texts), | [src](../../../core/services/recall.py#L258) |
| function | `empty_message` | `(query)` | — | [src](../../../core/services/recall.py#L302) |
| function | `recall` | `(query, *, limit=…, sources=…, session_id=…, min_score=…, per_source=…, deadline_s=…)` | Search every memory source with one fused ranking. | [src](../../../core/services/recall.py#L306) |

## `core/services/recall_observability.py`
_Scalar-only outcome telemetry for scoped recall._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `emit_recall_outcome` | `(**metadata)` | — | [src](../../../core/services/recall_observability.py#L14) |

## `core/services/recall_ownership_migration.py`
_Signed, fail-closed ownership migration for legacy private recall data._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `InvalidRecallOwnershipReport` | `` | — | [src](../../../core/services/recall_ownership_migration.py#L20) |
| class | `RecallOwnershipSourceChanged` | `` | — | [src](../../../core/services/recall_ownership_migration.py#L24) |
| class | `MigrationDisabled` | `` | — | [src](../../../core/services/recall_ownership_migration.py#L28) |
| class | `OwnershipItem` | `` | — | [src](../../../core/services/recall_ownership_migration.py#L33) |
| class | `RecallOwnershipReport` | `` | — | [src](../../../core/services/recall_ownership_migration.py#L42) |
| method | `RecallOwnershipReport.authoritative_count` | `(self)` | — | [src](../../../core/services/recall_ownership_migration.py#L49) |
| method | `RecallOwnershipReport.owner_fallback_count` | `(self)` | — | [src](../../../core/services/recall_ownership_migration.py#L53) |
| method | `RecallOwnershipReport.conflict_count` | `(self)` | — | [src](../../../core/services/recall_ownership_migration.py#L57) |
| method | `RecallOwnershipReport.destination_for` | `(self, source_kind, source_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L60) |
| method | `RecallOwnershipReport.reason_for` | `(self, source_kind, source_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L67) |
| class | `ApplyResult` | `` | — | [src](../../../core/services/recall_ownership_migration.py#L75) |
| class | `RollbackResult` | `` | — | [src](../../../core/services/recall_ownership_migration.py#L82) |
| function | `ensure_recall_ownership_migration_tables` | `(conn)` | — | [src](../../../core/services/recall_ownership_migration.py#L96) |
| function | `_table_exists` | `(conn, table)` | — | [src](../../../core/services/recall_ownership_migration.py#L116) |
| function | `_columns` | `(conn, table)` | — | [src](../../../core/services/recall_ownership_migration.py#L122) |
| function | `_source_hash` | `(source_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L126) |
| function | `_state_path` | `()` | — | [src](../../../core/services/recall_ownership_migration.py#L130) |
| function | `_report_dir` | `()` | — | [src](../../../core/services/recall_ownership_migration.py#L136) |
| function | `report_path` | `(report_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L142) |
| function | `_master_key` | `()` | — | [src](../../../core/services/recall_ownership_migration.py#L149) |
| function | `_derived_key` | `(label)` | — | [src](../../../core/services/recall_ownership_migration.py#L158) |
| function | `_signature` | `(payload)` | — | [src](../../../core/services/recall_ownership_migration.py#L162) |
| function | `_seal` | `(report_id, value)` | — | [src](../../../core/services/recall_ownership_migration.py#L168) |
| function | `_open` | `(report_id, value)` | — | [src](../../../core/services/recall_ownership_migration.py#L174) |
| function | `_linked_users` | `(conn, *, session_id=…, run_id=…, explicit=…)` | — | [src](../../../core/services/recall_ownership_migration.py#L182) |
| function | `_classify` | `(users, owner_user_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L210) |
| function | `_candidate_rows` | `(conn, owner_user_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L218) |
| function | `_watermark` | `(rows)` | — | [src](../../../core/services/recall_ownership_migration.py#L303) |
| function | `classify_recall_ownership` | `(conn, *, owner_user_id=…)` | — | [src](../../../core/services/recall_ownership_migration.py#L314) |
| function | `_load_report` | `(report_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L354) |
| function | `_update_item` | `(conn, item, destination)` | — | [src](../../../core/services/recall_ownership_migration.py#L367) |
| function | `_observation_backup_path` | `(report_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L399) |
| function | `_apply_observation_items` | `(report_id, items)` | — | [src](../../../core/services/recall_ownership_migration.py#L404) |
| function | `apply_report` | `(report_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L434) |
| function | `rollback_report` | `(report_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L502) |

## `core/services/recall_scheduler.py`
_core/services/recall_scheduler.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `background_recall_enabled` | `()` | Er baggrunds-recall aktiv? Default True. Self-safe → True (den nye, hurtige sti). | [src](../../../core/services/recall_scheduler.py#L41) |
| function | `_build_emotional_state` | `()` | Byg emotionel baseline til scoringen (samme kilde som cognitive_state_assembly). | [src](../../../core/services/recall_scheduler.py#L51) |
| function | `_run_recall` | `(user_id, message_text, emotional_state)` | — | [src](../../../core/services/recall_scheduler.py#L64) |
| function | `trigger_background_recall` | `(user_message, emotional_state=…)` | Kør ``recall_for_message`` i en baggrundstråd, kædet på den rigtige besked. | [src](../../../core/services/recall_scheduler.py#L75) |

## `core/services/recurrence_loop_daemon.py`
_Recurrence Loop — feeds inner voice output back as context input (Experiment 1: IIT/Φ)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tick_recurrence_loop_daemon` | `()` | Run one recurrence iteration. Returns dict with generated/reason/stability. | [src](../../../core/services/recurrence_loop_daemon.py#L23) |
| function | `build_recurrence_surface` | `()` | MC surface for recurrence loop experiment. | [src](../../../core/services/recurrence_loop_daemon.py#L94) |
| function | `_call_recurrence_llm` | `(content)` | Call cheap lane (Groq/etc.) first, Ollama fallback. Timeout 15s. | [src](../../../core/services/recurrence_loop_daemon.py#L135) |
| function | `_extract_keywords` | `(text)` | Extract meaningful keywords from text (words >= 4 chars, deduped, max 20). | [src](../../../core/services/recurrence_loop_daemon.py#L212) |
| function | `_jaccard_similarity` | `(a, b)` | Jaccard similarity between two keyword sets. Returns 1.0 if both empty. | [src](../../../core/services/recurrence_loop_daemon.py#L218) |

## `core/services/recurring_inbox_adapter.py`
_Server-owned inbox source adapter for legacy `recurring_tasks` wakes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_read_task` | `(task_id)` | Pure SELECT på en dedikeret forbindelse. Ingen skrivning, ingen DDL. | [src](../../../core/services/recurring_inbox_adapter.py#L22) |
| function | `_scope_for` | `(task, owner)` | Session-scope når opgaven hører til en samtale, ellers ejerens silo. | [src](../../../core/services/recurring_inbox_adapter.py#L36) |
| function | `resolve_authority` | `(source_id, occurrence_id)` | Pure SELECT resolver for en recurring_tasks-forekomst. | [src](../../../core/services/recurring_inbox_adapter.py#L60) |
| function | `wake_gate` | `(auth)` | Fail-closed gate: kun en aktiv session-rutine må vække en samtale. | [src](../../../core/services/recurring_inbox_adapter.py#L96) |

## `core/services/recurring_tasks.py`
_Recurring tasks service — lets Jarvis schedule repeating reminders/actions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_table` | `()` | — | [src](../../../core/services/recurring_tasks.py#L34) |
| function | `set_execution_mode` | `(task_id, mode)` | Sæt hvor opgaven udføres: ``background`` eller ``session``. | [src](../../../core/services/recurring_tasks.py#L141) |
| function | `set_verified_owner` | `(task_id, user_id)` | Saet det efterproevede ejerbevis paa en recurring task. | [src](../../../core/services/recurring_tasks.py#L164) |
| function | `set_channel` | `(task_id, channel)` | Sæt leverings-kanal på en recurring task. Returnerer True hvis opdateret. | [src](../../../core/services/recurring_tasks.py#L186) |
| function | `set_weekdays` | `(task_id, weekdays)` | Sæt hvilke ugedage en task må fyre på. ``''`` = alle dage (uændret). | [src](../../../core/services/recurring_tasks.py#L202) |
| function | `parse_weekday_times` | `(raw)` | Normalisér en tidsplan til JSON med ISO-ugedage som nøgler. | [src](../../../core/services/recurring_tasks.py#L224) |
| function | `_weekday_tider` | `(raw)` | Læs den gemte JSON til ``{ugedag: (time, minut)}``. Skrald → tom. | [src](../../../core/services/recurring_tasks.py#L280) |
| function | `set_weekday_times` | `(task_id, spec)` | Sæt forskellige klokkeslæt på forskellige ugedage. | [src](../../../core/services/recurring_tasks.py#L311) |
| function | `set_inbox_on_complete` | `(task_id, flag)` | Sæt om opgavens resultat skal lægges i indbakken når den fyrer. | [src](../../../core/services/recurring_tasks.py#L339) |
| function | `skal_i_indbakken` | `(task_id)` | Skal DETTE runs resultat i indbakken? Slås op på opgaven, ikke på teksten. | [src](../../../core/services/recurring_tasks.py#L359) |
| function | `rutine_session_id` | `(task_id)` | Hvilken SAMTALE hører opgaven til? Tom streng = ingen. | [src](../../../core/services/recurring_tasks.py#L395) |
| function | `fire_session_id` | `(task_id)` | Hvor skal runnet faktisk LAND? Tom streng = baggrunds-siloen. | [src](../../../core/services/recurring_tasks.py#L451) |
| function | `er_session_rutine` | `(task_id)` | Skal DENNE opgave udføres hvor brugeren er — eller i baggrunden? | [src](../../../core/services/recurring_tasks.py#L502) |
| function | `_row_to_dict` | `(row)` | — | [src](../../../core/services/recurring_tasks.py#L581) |
| function | `_scope` | `()` | Bruger-id til streng per-bruger-scope (#154). "" = ingen scope (fallback). | [src](../../../core/services/recurring_tasks.py#L607) |
| function | `_create` | `(*, task_id, focus, source, interval_minutes, next_fire_at, now, weekdays=…, session_id=…, inbox_on_complete=…)` | — | [src](../../../core/services/recurring_tasks.py#L613) |
| function | `_get_due` | `(now_iso)` | — | [src](../../../core/services/recurring_tasks.py#L629) |
| function | `parse_weekdays` | `(raw)` | Normalisér ugedage til ``'1,2,3,4,5'`` (ISO: mandag = 1). ``''`` = alle. | [src](../../../core/services/recurring_tasks.py#L653) |
| function | `_ugedage` | `(raw)` | Ugedagene som et sæt ISO-tal (mandag = 1). Tomt sæt = alle dage. | [src](../../../core/services/recurring_tasks.py#L694) |
| function | `_ryk_til_ugedag` | `(tid, trin, ugedage)` | Ryk frem i hele INTERVALLER til en dag brugeren har valgt. | [src](../../../core/services/recurring_tasks.py#L714) |
| function | `_klokkeslaet_paa_dag` | `(tid, now, ugedage, weekday_tider)` | Flyt et tidspunkt til den klokke ugedagen har i tidsplanen. | [src](../../../core/services/recurring_tasks.py#L730) |
| function | `_naeste_tid` | `(planlagt_iso, interval_minutes, now, ugedage=…, weekday_tider=…)` | Næste affyring — regnet fra den PLANLAGTE tid, ikke fra den faktiske. | [src](../../../core/services/recurring_tasks.py#L763) |
| function | `_advance` | `(task_id, interval_minutes, now, planlagt_iso=…, ugedage=…, weekday_tider=…)` | — | [src](../../../core/services/recurring_tasks.py#L813) |
| function | `_advance_after_error` | `(task_id, interval_minutes, now, planlagt_iso=…, ugedage=…, weekday_tider=…)` | Ryk planlægningen frem efter en fejl — uden at tælle en levering. | [src](../../../core/services/recurring_tasks.py#L831) |
| function | `_cancel` | `(task_id, now_iso)` | — | [src](../../../core/services/recurring_tasks.py#L851) |
| function | `_list` | `(limit=…)` | — | [src](../../../core/services/recurring_tasks.py#L871) |
| function | `_get_one` | `(task_id)` | — | [src](../../../core/services/recurring_tasks.py#L887) |
| function | `create_recurring_task` | `(*, focus, interval_minutes, source=…, delay_minutes=…, weekdays=…, session_id=…, inbox_on_complete=…)` | Schedule a recurring task. Returns task info dict. | [src](../../../core/services/recurring_tasks.py#L904) |
| function | `cancel_recurring_task` | `(task_id)` | — | [src](../../../core/services/recurring_tasks.py#L998) |
| function | `list_recurring_tasks` | `()` | — | [src](../../../core/services/recurring_tasks.py#L1006) |
| function | `get_recurring_tasks_state` | `()` | Summary for observability / Mission Control. | [src](../../../core/services/recurring_tasks.py#L1011) |
| function | `_fire_due` | `()` | — | [src](../../../core/services/recurring_tasks.py#L1031) |
| function | `_enter_owner_context` | `(user_id)` | Sæt workspace-konteksten til task-ejeren for affyringen. Returnerer en | [src](../../../core/services/recurring_tasks.py#L1152) |
| function | `_exit_owner_context` | `(token)` | — | [src](../../../core/services/recurring_tasks.py#L1166) |
| function | `_poller_loop` | `()` | — | [src](../../../core/services/recurring_tasks.py#L1176) |
| function | `start_recurring_tasks_service` | `()` | — | [src](../../../core/services/recurring_tasks.py#L1195) |
| function | `stop_recurring_tasks_service` | `()` | — | [src](../../../core/services/recurring_tasks.py#L1204) |

## `core/services/recursion_guard.py`
_Recursion guard for autonomous agent dispatch._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tunable_int` | `(key, default)` | Read an int threshold from runtime-state; fall back to ``default``. | [src](../../../core/services/recursion_guard.py#L43) |
| function | `_tunable_float` | `(key, default)` | — | [src](../../../core/services/recursion_guard.py#L53) |
| function | `can_spawn` | `(current_depth, max_depth=…)` | True while a spawn chain still has depth budget. | [src](../../../core/services/recursion_guard.py#L63) |
| function | `fanout_allowed` | `(requested, max_fanout=…)` | True when a single dispatch's requested child count is within budget. | [src](../../../core/services/recursion_guard.py#L83) |
| function | `delegation_hop_allowed` | `(*, remaining_depth, used_fanout, max_fanout, requested_children=…)` | Fail-closed check for one onward delegation hop. | [src](../../../core/services/recursion_guard.py#L101) |
| function | `_load_entries` | `()` | — | [src](../../../core/services/recursion_guard.py#L143) |
| function | `_save_entries` | `(entries)` | — | [src](../../../core/services/recursion_guard.py#L159) |
| function | `_fresh_entries` | `(entries, now_ts, ttl)` | Drop entries older than ``ttl`` — reclaims slots left by crashed runs. | [src](../../../core/services/recursion_guard.py#L166) |
| function | `try_enter` | `(now_ts=…)` | Claim a concurrency slot. | [src](../../../core/services/recursion_guard.py#L171) |
| function | `exit` | `(now_ts=…)` | Release one concurrency slot (also reclaims stale entries). | [src](../../../core/services/recursion_guard.py#L194) |
| function | `effective_max_fanout` | `()` | The live fan-out ceiling (runtime-state override or default). Callers use it | [src](../../../core/services/recursion_guard.py#L206) |
| function | `active_count` | `(now_ts=…)` | Number of live (non-stale) concurrency slots currently held. | [src](../../../core/services/recursion_guard.py#L212) |

## `core/services/reference_contract.py`
_G2: den autoritative referencekontrakt (DATA-001..004)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `__getattr__` | `(name)` | ``JARVIS_HOME`` laeses DYNAMISK, ikke som en bundet kopi. | [src](../../../core/services/reference_contract.py#L48) |
| function | `_configured_int` | `(key, default)` | Læs en konfigureret grænse gennem husets retention-politik. | [src](../../../core/services/reference_contract.py#L84) |
| function | `_configured_min1` | `(key, default)` | Konfigureret graense med gulv paa 1 — til kvoter, TTL og pin-lofter. | [src](../../../core/services/reference_contract.py#L98) |
| function | `_enforce_quota` | `(db, owner_user_id, workspace_id, *, extra_bytes)` | Afvis skrivningen når (ejer, workspace) er over sit loft. Sletter intet. | [src](../../../core/services/reference_contract.py#L107) |
| class | `AccessContext` | `` | Samme felter som kontraktens; enhver strukturelt ens kontekst accepteres. | [src](../../../core/services/reference_contract.py#L177) |
| function | `test_harness` | `(active=…)` | Kør kontrakten som test-infrastrukturen gør: uden runtime-kontekst. | [src](../../../core/services/reference_contract.py#L207) |
| function | `_in_test_harness` | `()` | Kun en kørende pytest-test kan måle kontrakten isoleret. | [src](../../../core/services/reference_contract.py#L220) |
| function | `entrypoint_audience` | `(audience)` | Sæt audience for dette scope. Kun den autoritative entrypoint må kalde denne. | [src](../../../core/services/reference_contract.py#L242) |
| function | `_agent_id_from_scope` | `(actor)` | Barnets agent-id: aktøren først, ellers `child_authority`s ContextVar. | [src](../../../core/services/reference_contract.py#L253) |
| function | `_runtime_identity` | `()` | Den levende, autoritative identitet — læst ved HVERT kald. | [src](../../../core/services/reference_contract.py#L274) |
| function | `_verify_principal` | `(caller)` | Afvigelsesgrund, eller ``None`` hvis principalen er forenelig med runtime. | [src](../../../core/services/reference_contract.py#L306) |
| function | `_require_mandate` | `(caller, operation)` | Afvigelsesgrund hvis principalens mandat ikke dækker ``operation``. | [src](../../../core/services/reference_contract.py#L348) |
| function | `principal_from_runtime` | `(audience=…, *, lane=…)` | Byg principalen udelukkende fra autoritativ runtime-kontekst. | [src](../../../core/services/reference_contract.py#L390) |
| class | `ReferenceDescriptor` | `` | — | [src](../../../core/services/reference_contract.py#L432) |
| class | `ResolutionResult` | `` | — | [src](../../../core/services/reference_contract.py#L446) |
| class | `_Refused` | `` | Internt: afbryd et opslag med en typet status. | [src](../../../core/services/reference_contract.py#L456) |
| method | `_Refused.__init__` | `(self, status, reason)` | — | [src](../../../core/services/reference_contract.py#L459) |
| function | `_sha256` | `(raw)` | — | [src](../../../core/services/reference_contract.py#L465) |
| function | `_type_name` | `(v)` | JSON-typenavn for en vaerdi — bruges af projektionen. | [src](../../../core/services/reference_contract.py#L470) |
| function | `semantic_projection` | `(payload, *, max_fields=…, max_items=…, max_chars=…)` | Modellens semantiske projektion — deterministisk, uden modelinferens. | [src](../../../core/services/reference_contract.py#L491) |
| function | `_dumps` | `(value)` | — | [src](../../../core/services/reference_contract.py#L553) |
| function | `_encode` | `(payload)` | (encoding, tekst til lager, de præcise bytes digesten dækker). | [src](../../../core/services/reference_contract.py#L557) |
| function | `_row_ids` | `(selection)` | Eneste understøttede selektion er ``{"row_ids": [...]}`` — alt andet afvises. | [src](../../../core/services/reference_contract.py#L568) |
| function | `_select_rows` | `(payload, ids)` | — | [src](../../../core/services/reference_contract.py#L578) |
| function | `_walk` | `(payload, path)` | — | [src](../../../core/services/reference_contract.py#L586) |
| function | `_page` | `(payload, offset, limit)` | Udsnit af liste, tekst, bytes eller ``rows``. Returnerer (udsnit, alt med). | [src](../../../core/services/reference_contract.py#L600) |
| class | `ReferenceContract` | `` | Implementation af ``G2ReferenceContract``. Holder ingen tilladelser i RAM. | [src](../../../core/services/reference_contract.py#L616) |
| method | `ReferenceContract.__init__` | `(self, storage_root)` | — | [src](../../../core/services/reference_contract.py#L619) |
| method | `ReferenceContract._connect` | `(self, *, write=…)` | — | [src](../../../core/services/reference_contract.py#L631) |
| method | `ReferenceContract.put` | `(self, *, payload, kind, media_type, owner_user_id, workspace_id, provenance, model_projection=…, client_only=…, logical_id=…, ttl_seconds=…, metadata=…, caller=…)` | — | [src](../../../core/services/reference_contract.py#L645) |
| method | `ReferenceContract._identified` | `(caller)` | — | [src](../../../core/services/reference_contract.py#L809) |
| method | `ReferenceContract._row` | `(db, ref_id, revision)` | — | [src](../../../core/services/reference_contract.py#L818) |
| method | `ReferenceContract._is_producer` | `(row, caller)` | — | [src](../../../core/services/reference_contract.py#L828) |
| method | `ReferenceContract._direct` | `(self, row, caller)` | Adgang uden grant: ejer, eget workspace, og agenter kun til eget arbejde. | [src](../../../core/services/reference_contract.py#L831) |
| method | `ReferenceContract._grants` | `(self, db, row, caller)` | De af kalderens grant-strenge der faktisk gælder netop dette opslag. | [src](../../../core/services/reference_contract.py#L846) |
| method | `ReferenceContract._owned` | `(self, db, ref_id, caller)` | Den seneste revision som KALDEREN SELV råder over. | [src](../../../core/services/reference_contract.py#L872) |
| method | `ReferenceContract.grant` | `(self, ref_id, *, grantor, grantee_agent_id=…, grantee_workspace_id=…, audience=…, read_only=…, selection=…)` | Delegér læseadgang til den revision der er den seneste lige nu. | [src](../../../core/services/reference_contract.py#L895) |
| method | `ReferenceContract.revoke_grant` | `(self, grant_id, *, caller)` | — | [src](../../../core/services/reference_contract.py#L948) |
| method | `ReferenceContract.revoke` | `(self, ref_id, *, caller, reason=…)` | Tilbagekald alle revisioner. Kan ikke gøres af en model-kontekst. | [src](../../../core/services/reference_contract.py#L963) |
| method | `ReferenceContract.pin` | `(self, ref_id, *, caller, holder_kind, holder_id, ttl_seconds=…)` | Bind én konkret revision til en holder (samtale, artefakt, agentopgave). | [src](../../../core/services/reference_contract.py#L979) |
| method | `ReferenceContract.unpin` | `(self, pin_id, *, caller)` | Frigiv en pin når holderen slettes. Kun ejer/audit. | [src](../../../core/services/reference_contract.py#L1034) |
| method | `ReferenceContract._pinned` | `(db, row, *, now)` | — | [src](../../../core/services/reference_contract.py#L1049) |
| method | `ReferenceContract.run_retention` | `(self, *, now_epoch=…)` | Ryd udløbne og revokerede revisioner. Pinnede overlever til pinnen udløber. | [src](../../../core/services/reference_contract.py#L1055) |
| method | `ReferenceContract._payload_path` | `(self, storage_key)` | — | [src](../../../core/services/reference_contract.py#L1089) |
| method | `ReferenceContract._load` | `(self, row)` | Hent og verificér bytes mod INDEKSETS digest. Fail-closed. | [src](../../../core/services/reference_contract.py#L1092) |
| method | `ReferenceContract._scrub` | `(self, value, row)` | Fjern lagerroden og registrerede stier/URL'er fra det modellen får. | [src](../../../core/services/reference_contract.py#L1118) |
| method | `ReferenceContract._summary` | `(self, row)` | Metadata uden indhold. | [src](../../../core/services/reference_contract.py#L1140) |
| method | `ReferenceContract._model_view` | `(self, row, payload, *, path, offset, limit)` | Modellens syn: projektionen, ellers et afgrænset udsnit. | [src](../../../core/services/reference_contract.py#L1152) |
| method | `ReferenceContract.resolve` | `(self, ref_id, *, caller, revision=…, path=…, selection=…, limit=…, offset=…)` | Eneste læseport. Autoriserer forfra ved hvert kald. | [src](../../../core/services/reference_contract.py#L1192) |
| method | `ReferenceContract._descriptor` | `(self, row, *, redacted=…)` | — | [src](../../../core/services/reference_contract.py#L1298) |
| method | `ReferenceContract.render_model_token` | `(self, ref)` | Ren funktion af den uforanderlige kuvert — intet disk-opslag, ingen sti. | [src](../../../core/services/reference_contract.py#L1314) |
| method | `ReferenceContract.render_history_messages` | `(self, turns, *, compact_epoch=…)` | Fjern kun den interne ``ref``-nøgle. Alt andet bevares ordret. | [src](../../../core/services/reference_contract.py#L1321) |
| method | `ReferenceContract.hydrate_for_html` | `(self, ref_id, *, revision, caller)` | Datapakke som parent-vinduet rækker videre til widgetten (ingen URL'er). | [src](../../../core/services/reference_contract.py#L1335) |
| method | `ReferenceContract.bind_dil` | `(self, spec, *, caller)` | Indsæt skalarer for ``{ref:<id>@<rev>.<sti>}``. Én fejl => intet bindes. | [src](../../../core/services/reference_contract.py#L1357) |
| function | `reference_from_tool_result` | `(*, tool_name, result, contract=…, kind=…, media_type=…, logical_id=…, ttl_seconds=…, metadata=…, model_projection=…, client_only=…, caller=…)` | Gør et tool-resultat til en autoriseret reference — eller ``None``. | [src](../../../core/services/reference_contract.py#L1414) |
| class | `ReferenceViewRefused` | `` | En autoriseret reference blev afvist eller fejlede — den gamle vej maa IKKE aabnes. | [src](../../../core/services/reference_contract.py#L1476) |
| function | `model_view_for_result` | `(tool_name, result, *, limit=…)` | Afgraenset modelvisning for et resultat der er blevet en reference. | [src](../../../core/services/reference_contract.py#L1487) |
| function | `create_reference_contract` | `(storage_root)` | Kanonisk fabrik. I drift er ``storage_root`` Jarvis-hjemmet. | [src](../../../core/services/reference_contract.py#L1557) |

## `core/services/reflection_cycle_daemon.py`
_Reflection cycle daemon — pure experience without action, every 10 minutes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_text_signal` | `(value)` | Deterministic 0..1 proxy of a short text state so the event-gate can | [src](../../../core/services/reflection_cycle_daemon.py#L19) |
| function | `tick_reflection_cycle_daemon` | `(snapshot, *, skip_event_gate=…)` | Generate a pure experience reflection if cadence allows. | [src](../../../core/services/reflection_cycle_daemon.py#L27) |
| function | `_generate_reflection` | `(snapshot)` | — | [src](../../../core/services/reflection_cycle_daemon.py#L71) |
| function | `_store_reflection` | `(reflection)` | — | [src](../../../core/services/reflection_cycle_daemon.py#L110) |
| function | `get_latest_reflection` | `()` | — | [src](../../../core/services/reflection_cycle_daemon.py#L142) |
| function | `build_reflection_surface` | `()` | — | [src](../../../core/services/reflection_cycle_daemon.py#L146) |

## `core/services/reflection_signal_tracking.py`
_Reflection signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_reflection_signals_for_visible_turn` | `(*, session_id, run_id, user_message)` | — | [src](../../../core/services/reflection_signal_tracking.py#L36) |
| function | `refresh_runtime_reflection_signal_statuses` | `()` | — | [src](../../../core/services/reflection_signal_tracking.py#L47) |
| function | `build_runtime_reflection_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/reflection_signal_tracking.py#L51) |
| function | `_extract_reflection_candidates` | `(*_args, **_kwargs)` | — | [src](../../../core/services/reflection_signal_tracking.py#L56) |
| function | `_build_candidate` | `(*, domain_key, signal_type, status, title, summary, rationale, status_reason, source_items)` | — | [src](../../../core/services/reflection_signal_tracking.py#L157) |
| function | `_history_item_from_signal` | `(item)` | — | [src](../../../core/services/reflection_signal_tracking.py#L186) |
| function | `_reflection_early_retire` | `(item)` | — | [src](../../../core/services/reflection_signal_tracking.py#L205) |
| function | `_reflection_track_summary` | `(items, message)` | — | [src](../../../core/services/reflection_signal_tracking.py#L213) |
| function | `_domain_key_from_focus` | `(canonical_key)` | — | [src](../../../core/services/reflection_signal_tracking.py#L254) |
| function | `_domain_key_from_critic` | `(canonical_key)` | — | [src](../../../core/services/reflection_signal_tracking.py#L278) |
| function | `_domain_key_from_self_model` | `(canonical_key)` | — | [src](../../../core/services/reflection_signal_tracking.py#L303) |
| function | `_goal_domain_key` | `(canonical_key)` | — | [src](../../../core/services/reflection_signal_tracking.py#L312) |
| function | `_domain_title` | `(domain_key)` | — | [src](../../../core/services/reflection_signal_tracking.py#L316) |
| function | `_history_transition_label` | `(*, signal_type, status)` | — | [src](../../../core/services/reflection_signal_tracking.py#L324) |

## `core/services/reflection_to_plan.py`
_Reflection → Plan — konvertér reflection/tanke til eksekverbar plan._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/reflection_to_plan.py#L41) |
| function | `_ensure_tables` | `()` | — | [src](../../../core/services/reflection_to_plan.py#L45) |
| function | `_build_planning_prompt` | `(reflection_text, source_kind, available_tools)` | — | [src](../../../core/services/reflection_to_plan.py#L74) |
| function | `_extract_plan_json` | `(raw)` | — | [src](../../../core/services/reflection_to_plan.py#L104) |
| function | `_available_tools` | `()` | Get list of tool names from simple_tools registry. | [src](../../../core/services/reflection_to_plan.py#L130) |
| function | `create_reflective_plan` | `(*, reflection_text, source_kind=…, source_id=…, min_length=…)` | Generate a plan from a reflection using LLM. | [src](../../../core/services/reflection_to_plan.py#L139) |
| function | `accept_reflective_plan` | `(*, plan_id)` | Mark plan as accepted. Returns plan dict or None if not found. | [src](../../../core/services/reflection_to_plan.py#L248) |
| function | `complete_reflective_plan` | `(*, plan_id, outcome_note=…)` | — | [src](../../../core/services/reflection_to_plan.py#L276) |
| function | `reject_reflective_plan` | `(*, plan_id, reason=…)` | — | [src](../../../core/services/reflection_to_plan.py#L303) |
| function | `_row_to_plan` | `(row)` | — | [src](../../../core/services/reflection_to_plan.py#L322) |
| function | `list_reflective_plans` | `(*, status=…, limit=…)` | — | [src](../../../core/services/reflection_to_plan.py#L331) |
| function | `build_reflection_to_plan_surface` | `()` | — | [src](../../../core/services/reflection_to_plan.py#L351) |
| function | `plan_from_inner_voice_thought` | `(*, thought, voice_id=…)` | Convenience: convert inner_voice thought to plan if substantive enough. | [src](../../../core/services/reflection_to_plan.py#L372) |
| function | `plan_from_blind_spot` | `(*, description, blind_spot_id=…)` | — | [src](../../../core/services/reflection_to_plan.py#L382) |
| function | `plan_from_self_review` | `(*, lessons, review_id=…)` | — | [src](../../../core/services/reflection_to_plan.py#L391) |

## `core/services/reflective_critic_tracking.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_reflective_critics_for_visible_turn` | `(*, session_id, run_id, user_message)` | — | [src](../../../core/services/reflective_critic_tracking.py#L27) |
| function | `refresh_runtime_reflective_critic_statuses` | `()` | — | [src](../../../core/services/reflective_critic_tracking.py#L69) |
| function | `build_runtime_reflective_critic_surface` | `(*, limit=…)` | — | [src](../../../core/services/reflective_critic_tracking.py#L99) |
| function | `_extract_critic_candidates` | `(*, user_message, session_id)` | — | [src](../../../core/services/reflective_critic_tracking.py#L122) |
| function | `_repeated_correction_mismatch` | `(message, *, session_id)` | — | [src](../../../core/services/reflective_critic_tracking.py#L145) |
| function | `_matching_active_focus` | `(message)` | — | [src](../../../core/services/reflective_critic_tracking.py#L184) |
| function | `_persist_critics` | `(*, critics, session_id, run_id)` | — | [src](../../../core/services/reflective_critic_tracking.py#L195) |
| function | `_apply_resolution_signals` | `(*, user_message)` | — | [src](../../../core/services/reflective_critic_tracking.py#L271) |
| function | `_detect_resolution_context` | `(lower, active_critics)` | Detect which critic context the resolution message refers to. | [src](../../../core/services/reflective_critic_tracking.py#L339) |
| function | `_recent_user_message_history` | `(*, limit_sessions, per_session_limit)` | — | [src](../../../core/services/reflective_critic_tracking.py#L363) |
| function | `_message_matches_focus_key` | `(canonical_key, text)` | — | [src](../../../core/services/reflective_critic_tracking.py#L391) |
| function | `_quote` | `(text)` | — | [src](../../../core/services/reflective_critic_tracking.py#L403) |
| function | `_rank` | `(ranks, value)` | — | [src](../../../core/services/reflective_critic_tracking.py#L410) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/reflective_critic_tracking.py#L414) |

## `core/services/registered_tool_cards.py`
_Owner-scoped native card evidence, bound to the session instance._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_scope` | `(session_id)` | — | [src](../../../core/services/registered_tool_cards.py#L25) |
| function | `_encoded` | `(card, scope)` | — | [src](../../../core/services/registered_tool_cards.py#L48) |
| function | `remember_native` | `(tool, raw)` | — | [src](../../../core/services/registered_tool_cards.py#L55) |
| function | `lookup_native` | `(*, session_id, run_id, call_id)` | — | [src](../../../core/services/registered_tool_cards.py#L95) |
| function | `verify_card` | `(card, *, session_id)` | — | [src](../../../core/services/registered_tool_cards.py#L105) |
| function | `seal_delivery` | `(card, *, index, run_id)` | — | [src](../../../core/services/registered_tool_cards.py#L127) |
| function | `verify_delivery` | `(value, *, session_id, run_id)` | — | [src](../../../core/services/registered_tool_cards.py#L146) |

## `core/services/regret_engine.py`
_Regret Engine — systematisk tracking af fortrydelser og læring._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/regret_engine.py#L28) |
| function | `_clamp` | `(value, default=…, lo=…, hi=…)` | — | [src](../../../core/services/regret_engine.py#L32) |
| function | `_ensure_table` | `()` | — | [src](../../../core/services/regret_engine.py#L44) |
| function | `compute_regret_level` | `(*, expected_outcome, actual_outcome, confidence_before=…, confidence_after=…)` | Compute regret level ∈ [0, 1] from outcome mismatch + confidence drop. | [src](../../../core/services/regret_engine.py#L78) |
| function | `_row_to_dict` | `(row)` | — | [src](../../../core/services/regret_engine.py#L108) |
| function | `open_or_update_regret` | `(*, decision_id, context=…, expected_outcome, actual_outcome, lesson=…, confidence_before=…, confidence_after=…, linked_run_id=…, linked_session_id=…, linked_incident_id=…)` | Open a new regret, or update an existing open one for this decision_id. | [src](../../../core/services/regret_engine.py#L119) |
| function | `resolve_regret` | `(*, regret_id, actual_outcome=…, lesson=…, confidence_after=…)` | Mark a regret as resolved. Optionally update final outcome + lesson. | [src](../../../core/services/regret_engine.py#L256) |
| function | `list_regrets` | `(*, status=…, limit=…)` | — | [src](../../../core/services/regret_engine.py#L303) |
| function | `summarize_regrets` | `()` | — | [src](../../../core/services/regret_engine.py#L326) |
| function | `reconcile_open_regrets` | `(*, close_below=…)` | Auto-resolve regrets whose level has decayed below the threshold. | [src](../../../core/services/regret_engine.py#L359) |
| function | `build_regret_engine_surface` | `()` | MC surface — returns current regret state for Mission Control. | [src](../../../core/services/regret_engine.py#L400) |

## `core/services/regulation_homeostasis_signal_tracking.py`
_Regulation/homeostasis signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_regulation_homeostasis_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L43) |
| function | `refresh_runtime_regulation_homeostasis_signal_statuses` | `()` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L77) |
| function | `build_runtime_regulation_homeostasis_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L81) |
| function | `_extract_candidate_for_run` | `(*, run_id)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L85) |
| function | `_latest_private_state_snapshot` | `(*, run_id)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L216) |
| function | `_latest_initiative_tension_signal` | `(*, run_id, focus_key)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L226) |
| function | `_latest_temporal_curiosity_state` | `(*, run_id, focus_key)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L238) |
| function | `_latest_executive_contradiction_signal` | `(*, run_id, focus_key)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L250) |
| function | `_latest_inner_visible_support_signal` | `(*, run_id, focus_key)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L262) |
| function | `_derive_regulation_pressure` | `(*, state_pressure, tension_type, contradiction_pressure)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L274) |
| function | `_derive_regulation_watchfulness` | `(*, contradiction_status, contradiction_pressure, visible_watchfulness)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L285) |
| function | `_derive_regulation_pacing` | `(*, pressure, watchfulness, curiosity_pull)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L298) |
| function | `_derive_regulation_state` | `(*, state_tone, pressure, watchfulness, pacing)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L313) |
| function | `_bounded_regulation_summary` | `(*, focus, regulation_state, regulation_pressure, regulation_watchfulness, regulation_pacing)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L329) |
| function | `_grounding_mode` | `(*, has_tension, has_curiosity, has_executive_contradiction, has_inner_visible_support)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L344) |
| function | `_with_runtime_view` | `(record, signal)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L364) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L389) |
| function | `_regulation_homeostasis_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L411) |
| function | `_regulation_homeostasis_observe_surface` | `(surface)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L432) |
| function | `_focus_key` | `(item)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L446) |
| function | `_support_anchor` | `(item)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L450) |
| function | `_canonical_segment` | `(value, *, index)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L460) |
| function | `_merge_fragments` | `(*values)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L472) |
| function | `_grounding_mode_from_support_summary` | `(value)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L484) |
| function | `_source_anchor_from_support_summary` | `(value)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L492) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L506) |
| function | `_value` | `(*values, default)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L518) |

## `core/services/relation_continuity_signal_tracking.py`
_Relation-continuity signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_relation_continuity_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L38) |
| function | `refresh_runtime_relation_continuity_signal_statuses` | `()` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L64) |
| function | `build_runtime_relation_continuity_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L68) |
| function | `_extract_relation_continuity_candidates` | `(*, run_id)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L72) |
| function | `_latest_user_understanding_signal` | `(*, run_id)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L185) |
| function | `_latest_chronicle_brief` | `(*, run_id, focus_key)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L195) |
| function | `_latest_chronicle_signal` | `(*, run_id, focus_key)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L207) |
| function | `_latest_regulation_signal` | `(*, run_id, focus_key)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L219) |
| function | `_derive_continuity_watchfulness` | `(*, relation_watchfulness, regulation_watchfulness)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L231) |
| function | `_derive_continuity_weight` | `(*, chronicle_weight, relation_confidence)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L237) |
| function | `_derive_continuity_state` | `(*, relation_state, continuity_alignment, continuity_watchfulness, continuity_weight)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L245) |
| function | `_continuity_summary` | `(*, focus, continuity_state, continuity_alignment, continuity_watchfulness, continuity_weight)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L261) |
| function | `_grounding_mode` | `(*, has_chronicle_brief, has_chronicle_signal, has_regulation)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L276) |
| function | `_with_runtime_view` | `(record, signal)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L288) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L310) |
| function | `_relation_continuity_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L326) |
| function | `_focus_key` | `(item)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L347) |
| function | `_anchor` | `(item)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L351) |
| function | `_canonical_segment` | `(value, *, index)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L361) |
| function | `_merge_fragments` | `(*values)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L373) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L385) |
| function | `_value` | `(*values, default)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L397) |
| function | `_grounding_mode_from_support_summary` | `(value)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L405) |
| function | `_source_anchor_from_support_summary` | `(value)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L413) |

## `core/services/relation_creative_state_surface.py`
_Samlet flade for relation, bruger-model, kreativitet og temporal tilstand._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `producer_names` | `()` | Navnene i kald-raekkefoelge, paa tvaers af grupperne — til test. | [src](../../../core/services/relation_creative_state_surface.py#L84) |
| function | `group_names` | `()` | Gruppe-navnene i definitions-raekkefoelge. | [src](../../../core/services/relation_creative_state_surface.py#L89) |
| function | `_call` | `(name, mod_path, fn_attr)` | Kald én producent. En defekt maa ikke skjule de oevrige. | [src](../../../core/services/relation_creative_state_surface.py#L94) |
| function | `build_relation_creative_state_surface` | `()` | Kald alle producenter og returnér deres egne signaler, grupperet. Kaster ALDRIG. | [src](../../../core/services/relation_creative_state_surface.py#L108) |

## `core/services/relation_dynamics.py`
_Relation Dynamics — pattern-recognition on people, not just facts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/relation_dynamics.py#L32) |
| function | `_load` | `()` | — | [src](../../../core/services/relation_dynamics.py#L37) |
| function | `_save` | `(data)` | — | [src](../../../core/services/relation_dynamics.py#L51) |
| function | `_recent_runs` | `(days=…, limit=…)` | Kørsler for den relation profilen beskriver — ikke alle brugeres. | [src](../../../core/services/relation_dynamics.py#L63) |
| function | `_time_patterns` | `(runs)` | — | [src](../../../core/services/relation_dynamics.py#L93) |
| function | `_topic_patterns` | `(runs)` | — | [src](../../../core/services/relation_dynamics.py#L129) |
| function | `_message_length_stats` | `(runs)` | — | [src](../../../core/services/relation_dynamics.py#L141) |
| function | `_engagement_trend` | `(runs)` | Compare last-week run count vs previous-week. | [src](../../../core/services/relation_dynamics.py#L161) |
| function | `_warmth_from_sources` | `()` | Pull trust-trajectory tail from relationship_texture as warmth proxy. | [src](../../../core/services/relation_dynamics.py#L191) |
| function | `_vibe_from_recent` | `(runs)` | — | [src](../../../core/services/relation_dynamics.py#L206) |
| function | `_recompute` | `()` | — | [src](../../../core/services/relation_dynamics.py#L233) |
| function | `get_relation_dynamics` | `()` | — | [src](../../../core/services/relation_dynamics.py#L250) |
| function | `tick` | `(_seconds=…)` | — | [src](../../../core/services/relation_dynamics.py#L263) |
| function | `build_relation_dynamics_surface` | `()` | — | [src](../../../core/services/relation_dynamics.py#L271) |
| function | `_surface_summary` | `(r)` | — | [src](../../../core/services/relation_dynamics.py#L292) |
| function | `build_relation_dynamics_prompt_section` | `()` | Surface only when trend is noteworthy (rising, cooling, dormant). | [src](../../../core/services/relation_dynamics.py#L313) |

## `core/services/relation_map.py`
_Relation map — multi-tenant user theory of mind._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `get_relation_map` | `()` | Return full relation map. Auto-initializes primary user on first call. | [src](../../../core/services/relation_map.py#L59) |
| function | `ensure_primary_user` | `(*, user_id=…, display_name=…)` | Ensure primary user entry exists in relation map. | [src](../../../core/services/relation_map.py#L69) |
| function | `register_secondary_user` | `(*, user_id, display_name)` | Register a new secondary user in the relation map. | [src](../../../core/services/relation_map.py#L87) |
| function | `update_secondary_user_tom` | `(*, user_id, tom_snapshot)` | Update theory-of-mind snapshot for a secondary user. | [src](../../../core/services/relation_map.py#L118) |
| function | `get_user_theory_of_mind` | `(user_id)` | Return theory-of-mind for a user. | [src](../../../core/services/relation_map.py#L140) |
| function | `list_users` | `()` | Return all users in the relation map. Auto-initializes primary user. | [src](../../../core/services/relation_map.py#L164) |
| function | `build_relation_map_surface` | `()` | MC observability surface. | [src](../../../core/services/relation_map.py#L182) |
| function | `tick_relation_map_refresh` | `(*, trigger=…, last_visible_at=…)` | Periodisk opdatering af relation map. | [src](../../../core/services/relation_map.py#L197) |
| function | `_load_state` | `()` | — | [src](../../../core/services/relation_map.py#L280) |
| function | `_save_state` | `(state)` | — | [src](../../../core/services/relation_map.py#L285) |
| function | `_users` | `(state)` | — | [src](../../../core/services/relation_map.py#L289) |

## `core/services/relation_state_signal_tracking.py`
_Relation-state signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_relation_state_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L38) |
| function | `refresh_runtime_relation_state_signal_statuses` | `()` | — | [src](../../../core/services/relation_state_signal_tracking.py#L72) |
| function | `build_runtime_relation_state_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L76) |
| function | `_extract_candidate_for_run` | `(*, run_id)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L80) |
| function | `_latest_user_understanding_signal` | `(*, run_id)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L200) |
| function | `_latest_private_state_snapshot` | `(*, run_id)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L210) |
| function | `_latest_regulation_homeostasis_signal` | `(*, run_id)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L220) |
| function | `_latest_executive_contradiction_signal` | `(*, run_id, focus_key)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L230) |
| function | `_latest_inner_visible_support_signal` | `(*, run_id, focus_key)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L242) |
| function | `_derive_relation_alignment` | `(*, user_confidence, user_signal_type, regulation_state, contradiction_status)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L254) |
| function | `_derive_relation_watchfulness` | `(*, regulation_watchfulness, contradiction_pressure, visible_watchfulness)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L268) |
| function | `_derive_relation_pressure` | `(*, regulation_pressure, contradiction_pressure)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L281) |
| function | `_derive_relation_state` | `(*, alignment, watchfulness, pressure)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L291) |
| function | `_relation_summary` | `(*, focus, relation_state, relation_alignment, relation_watchfulness, relation_pressure)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L306) |
| function | `_grounding_mode` | `(*, has_private_state, has_regulation, has_executive_contradiction, has_inner_visible_support)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L321) |
| function | `_with_runtime_view` | `(record, signal)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L341) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L367) |
| function | `_relation_state_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L390) |
| function | `_focus_key` | `(*items)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L411) |
| function | `_support_anchor` | `(item)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L419) |
| function | `_canonical_segment` | `(value, *, index)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L429) |
| function | `_merge_fragments` | `(*values)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L441) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L453) |
| function | `_value` | `(*values, default)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L465) |
| function | `_grounding_mode_from_support_summary` | `(value)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L473) |
| function | `_source_anchor_from_support_summary` | `(value)` | — | [src](../../../core/services/relation_state_signal_tracking.py#L481) |

## `core/services/relational_warmth.py`
_Relational Warmth — felt quality of who I'm talking to._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/relational_warmth.py#L55) |
| function | `_load` | `()` | — | [src](../../../core/services/relational_warmth.py#L60) |
| function | `_save` | `(data)` | — | [src](../../../core/services/relational_warmth.py#L106) |
| function | `_has_cue` | `(text, cues)` | — | [src](../../../core/services/relational_warmth.py#L118) |
| function | `observe_incoming_text` | `(text, *, relation_id=…)` | Register an incoming text from the user. Returns signal breakdown. | [src](../../../core/services/relational_warmth.py#L123) |
| function | `observe_outgoing_text` | `(text, *, relation_id=…)` | Register an outgoing text from Jarvis. Detects care signals. | [src](../../../core/services/relational_warmth.py#L155) |
| function | `_decay_over_time` | `(rel)` | Slowly decay playfulness and trust if no recent interaction. | [src](../../../core/services/relational_warmth.py#L176) |
| function | `tick` | `(_seconds=…)` | — | [src](../../../core/services/relational_warmth.py#L194) |
| function | `get_relation` | `(relation_id=…)` | — | [src](../../../core/services/relational_warmth.py#L209) |
| function | `build_relational_warmth_surface` | `()` | — | [src](../../../core/services/relational_warmth.py#L214) |
| function | `_surface_summary` | `(rel)` | — | [src](../../../core/services/relational_warmth.py#L229) |
| function | `build_relational_warmth_prompt_section` | `()` | Surface register-shaping hint only when it should change tone. | [src](../../../core/services/relational_warmth.py#L237) |

## `core/services/relationship_texture.py`
_Relationship Texture — tracks the quality of the relationship over time._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `update_relationship_from_run` | `(*, fence=…, run_id, user_message, assistant_response, outcome_status, turn_count=…)` | Analyze a run and update relationship texture. | [src](../../../core/services/relationship_texture.py#L45) |
| function | `update_relationship_async` | `(**kwargs)` | Start opdateringen i en tråd og returnér tråden. | [src](../../../core/services/relationship_texture.py#L165) |
| function | `track_pushback_outcome` | `(*, jarvis_disagreed, user_was_right, topic=…)` | Track when Jarvis disagrees — and who was right. | [src](../../../core/services/relationship_texture.py#L180) |
| function | `derive_appropriate_autonomy_level` | `()` | Derive autonomy level from trust trajectory. | [src](../../../core/services/relationship_texture.py#L204) |
| function | `build_relationship_texture_surface` | `()` | — | [src](../../../core/services/relationship_texture.py#L223) |
| function | `_safe` | `(fn, **kwargs)` | — | [src](../../../core/services/relationship_texture.py#L240) |
| function | `_safe_json_list` | `(value)` | — | [src](../../../core/services/relationship_texture.py#L251) |
| function | `_safe_json_dict` | `(value)` | — | [src](../../../core/services/relationship_texture.py#L264) |

## `core/services/release_marker_signal_tracking.py`
_Release-marker signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_release_marker_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/release_marker_signal_tracking.py#L38) |
| function | `refresh_runtime_release_marker_signal_statuses` | `()` | — | [src](../../../core/services/release_marker_signal_tracking.py#L48) |
| function | `build_runtime_release_marker_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/release_marker_signal_tracking.py#L52) |
| function | `_extract_release_marker_candidates` | `(*, run_id)` | — | [src](../../../core/services/release_marker_signal_tracking.py#L56) |
| function | `_build_candidate` | `(*, domain_key, metabolism, witness, meaning, temperament, self_narrative, chronicle, relation_continuity)` | — | [src](../../../core/services/release_marker_signal_tracking.py#L153) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/release_marker_signal_tracking.py#L262) |
| function | `_release_marker_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/release_marker_signal_tracking.py#L289) |
| function | `_derive_release_state` | `(*, metabolism_state, witness_status, fading_count, softening_count, stale_count)` | — | [src](../../../core/services/release_marker_signal_tracking.py#L313) |
| function | `_derive_release_direction` | `(*, release_state, witness_status, stale_count)` | — | [src](../../../core/services/release_marker_signal_tracking.py#L328) |
| function | `_derive_release_weight` | `(*, fading_count, softening_count, stale_count)` | — | [src](../../../core/services/release_marker_signal_tracking.py#L345) |
| function | `_release_summary` | `(*, focus, release_state, release_direction, release_weight)` | — | [src](../../../core/services/release_marker_signal_tracking.py#L359) |
| function | `_domain_key` | `(canonical_key)` | — | [src](../../../core/services/release_marker_signal_tracking.py#L379) |
| function | `_anchor` | `(item)` | — | [src](../../../core/services/release_marker_signal_tracking.py#L386) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/release_marker_signal_tracking.py#L393) |
| function | `_find_support_value` | `(support_summary, key, default)` | — | [src](../../../core/services/release_marker_signal_tracking.py#L405) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/release_marker_signal_tracking.py#L416) |

## `core/services/remembered_fact_signal_tracking.py`
_Remembered-fact signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_remembered_fact_signals_for_visible_turn` | `(*, session_id, run_id, user_message)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L42) |
| function | `refresh_runtime_remembered_fact_signal_statuses` | `()` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L84) |
| function | `build_runtime_remembered_fact_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L88) |
| function | `_extract_remembered_fact_candidates` | `(*, user_message, session_id)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L92) |
| function | `_explicit_user_name_fact` | `(messages)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L125) |
| function | `_explicit_project_anchor_fact` | `(messages)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L155) |
| function | `_explicit_working_context_fact` | `(messages)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L184) |
| function | `_with_runtime_view` | `(item, signal)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L214) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L223) |
| function | `_remembered_fact_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L232) |
| function | `_recent_user_messages` | `(*, session_id, current_message)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L244) |
| function | `_extract_name_value` | `(message)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L268) |
| function | `_is_project_anchor_fact` | `(message)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L281) |
| function | `_is_working_context_fact` | `(message)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L294) |
| function | `_dimension_from_canonical_key` | `(canonical_key)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L328) |
| function | `_source_anchor` | `(text)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L335) |
| function | `_source_anchor_from_support_summary` | `(summary)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L340) |
| function | `_quote` | `(text, *, limit=…)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L347) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L356) |
| function | `_contains_any` | `(text, needles)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L368) |
| function | `_rank_confidence` | `(confidence)` | — | [src](../../../core/services/remembered_fact_signal_tracking.py#L372) |

## `core/services/reminder_inbox_adapter.py`
_Server-owned inbox source adapter for scheduled reminders (M2/M3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_reminder_authority_registered` | `()` | Ensure reminder resolver is discoverable without shadowing BUILTINS wake_gate. | [src](../../../core/services/reminder_inbox_adapter.py#L45) |
| function | `_parse_iso_utc` | `(raw)` | — | [src](../../../core/services/reminder_inbox_adapter.py#L58) |
| function | `_is_expired` | `(expires_at, now=…)` | — | [src](../../../core/services/reminder_inbox_adapter.py#L71) |
| function | `authority_from_task` | `(task, occurrence_id, *, conn=…)` | Reconstruct immutable SourceAuthority purely from durable scheduled_tasks fields. | [src](../../../core/services/reminder_inbox_adapter.py#L81) |
| function | `resolve_authority` | `(source_id, occurrence_id)` | Pure SELECT resolver for reminder authority. Zero DDL, zero writes. | [src](../../../core/services/reminder_inbox_adapter.py#L137) |
| function | `wake_gate` | `(auth)` | Fail-closed pre-wake source gate using pure SELECT. | [src](../../../core/services/reminder_inbox_adapter.py#L155) |
| function | `canonical_registration_text` | `(task)` | Immutable canonical registration text for wake_gateway dedup stability. | [src](../../../core/services/reminder_inbox_adapter.py#L185) |
| function | `deliver_notify_only_reminder` | `(authority, task, *, transport=…)` | Deliver notify_only reminder to exact verified user client; never admits/wakes. | [src](../../../core/services/reminder_inbox_adapter.py#L197) |
| function | `build_execution_prompt` | `(post)` | Build fresh execution prompt ONLY after exact source authorization. | [src](../../../core/services/reminder_inbox_adapter.py#L285) |
| function | `view_reader` | `(scope, *, limit=…, offset=…, include_terminal=…)` | Pure-SELECT scoped reminder collector matching M1/M4 ok|partial|unknown contract. | [src](../../../core/services/reminder_inbox_adapter.py#L338) |
| function | `_classify_canonical_terminal_outcome` | `(irow)` | Classify terminal outcome strictly from canonical inbox_items row under TX. | [src](../../../core/services/reminder_inbox_adapter.py#L470) |
| function | `_verify_canonical_inbox_claim` | `(conn, *, expected, kilde_id, claim_token, claim_epoch, binding_version, run_id, event)` | SELECT exact current inbox_items row under writer TX and verify claim/binding. | [src](../../../core/services/reminder_inbox_adapter.py#L489) |
| function | `source_event` | `(post, event)` | Serialized accepted/terminal receipt handler verified against canonical inbox_items under TX. | [src](../../../core/services/reminder_inbox_adapter.py#L536) |
| function | `_reject` | `(reason, error)` | — | [src](../../../core/services/reminder_inbox_adapter.py#L736) |
| function | `source_decision` | `(post, action, *, reason=…, bevis=…)` | Fenced manual done/drop decision per inbox-source-decision-contract.md. | [src](../../../core/services/reminder_inbox_adapter.py#L745) |

## `core/services/repeated_requests.py`
_Gentagne anmodninger → regel-forslag (lærings-sløjfe 2026-09-04, blok C)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/services/repeated_requests.py#L60) |
| function | `_stems` | `(text)` | Betydningsbærende ord, forkortet til deres første `_STEM_CHARS` tegn. | [src](../../../core/services/repeated_requests.py#L64) |
| function | `normalize` | `(text)` | Anmodningens stammer, sorteret — noeglen en anmodning gemmes under. | [src](../../../core/services/repeated_requests.py#L80) |
| function | `similarity` | `(a, b)` | Jaccard mellem to anmodningers stammer (0-1). | [src](../../../core/services/repeated_requests.py#L85) |
| function | `ensure_table` | `(conn)` | — | [src](../../../core/services/repeated_requests.py#L93) |
| function | `_row` | `(r)` | — | [src](../../../core/services/repeated_requests.py#L117) |
| function | `_sessions` | `(raw)` | — | [src](../../../core/services/repeated_requests.py#L121) |
| function | `note_request` | `(*, text, session_id=…, kind=…)` | Tæl én anmodning. Returnerer rækken plus ``matured`` når den nu er en regel-kandidat. | [src](../../../core/services/repeated_requests.py#L125) |
| function | `build_question` | `(*, text, mention_count, session_count, kind)` | Det ene spørgsmål Bjørn får at se. Konkret, med tallet der udløste det. | [src](../../../core/services/repeated_requests.py#L209) |
| function | `mark_asked` | `(request_id)` | — | [src](../../../core/services/repeated_requests.py#L224) |
| function | `record_decision` | `(*, request_id, accepted)` | Bjørns svar. Ja → linjen skrives i `## Kerne` med begrundelse. | [src](../../../core/services/repeated_requests.py#L236) |
| function | `surface_matured` | `(result, *, kind=…, session_id=…)` | Læg et modnet regel-forslag i den proaktive kø. Ét spørgsmål, én gang. | [src](../../../core/services/repeated_requests.py#L273) |
| function | `note_and_surface` | `(*, text, session_id=…, kind=…)` | Tæl, og stil spørgsmålet hvis anmodningen netop modnede. Self-safe. | [src](../../../core/services/repeated_requests.py#L303) |
| function | `counts` | `()` | — | [src](../../../core/services/repeated_requests.py#L315) |
| function | `build_repeated_requests_surface` | `()` | — | [src](../../../core/services/repeated_requests.py#L325) |

## `core/services/repetition_guard.py`
_Gentagelses-vagt (5/11-2026) — fang "sagde det samme igen, intet er ændret"._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_fact_tokens` | `(text)` | Konkrete fakta i teksten: tal, filnavne, hashes (lowercased). | [src](../../../core/services/repetition_guard.py#L53) |
| function | `_normaliser` | `(text)` | Tegnsætning væk, så «færdig.» og «færdig» ikke tæller som forskellige ord. | [src](../../../core/services/repetition_guard.py#L62) |
| function | `is_repetition` | `(final_text, previous_texts, nudged_already=…, window=…, threshold=…, min_words=…)` | Gentagelse = svaret ligner et af de seneste svar + ingen ny information. | [src](../../../core/services/repetition_guard.py#L67) |
| function | `previous_assistant_texts` | `(session_id, limit=…)` | Jarvis' seneste svar i sessionen, ældste først. Self-safe → [] ved fejl. | [src](../../../core/services/repetition_guard.py#L103) |
| function | `should_nudge` | `(final_text, session_id)` | Produktions-indgangen: flag + sessionens seneste svar + is_repetition. | [src](../../../core/services/repetition_guard.py#L113) |
| function | `repetition_guard_enabled` | `()` | Default TRUE. Env `JARVIS_REPETITION_GUARD` vinder; ellers runtime-state | [src](../../../core/services/repetition_guard.py#L119) |

## `core/services/reply_decision.py`
_Reply decision — Jarvis må vælge IKKE at svare._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ReplyDecision` | `` | Udfaldet af svar-beslutningen for én indkommende besked. | [src](../../../core/services/reply_decision.py#L89) |
| class | `SvarKontekst` | `` | Det minimale, autoriserede billede af sessionens ventende tilstand. | [src](../../../core/services/reply_decision.py#L153) |
| method | `SvarKontekst.ingen_ventende` | `(cls, session_id=…)` | Test-/nødkontekst: alle opslag lykkedes, intet venter. | [src](../../../core/services/reply_decision.py#L197) |
| method | `SvarKontekst.veto_aarsag` | `(self)` | Første veto-begrundelse, eller ``None`` hvis intet venter. | [src](../../../core/services/reply_decision.py#L205) |
| function | `reply_skip_enabled` | `()` | Settings-flag for skip-reply. Ved enhver fejl: slået fra (svar). | [src](../../../core/services/reply_decision.py#L233) |
| function | `reaktion_er_tillaadt` | `(user_id)` | Må Jarvis kvittere med en reaktion for denne bruger? | [src](../../../core/services/reply_decision.py#L242) |
| function | `decide_reply` | `(text, *, has_attachments=…, enabled=…, context=…)` | Afgør om en indkommende besked kræver et svar. ERSTATTER v1. | [src](../../../core/services/reply_decision.py#L271) |
| function | `spring_er_garanteret` | `(reaktion, *, reaktioner_tillaadt, registreret)` | Må springet ske? Kun når stilheden efterlader et spor (Bjørn 10/12-2026). | [src](../../../core/services/reply_decision.py#L343) |
| function | `_normalisér` | `(text)` | Små bogstaver, samlet whitespace, tegnsætning i slutningen væk. | [src](../../../core/services/reply_decision.py#L369) |
| function | `_kun_emoji` | `(text)` | Returnér emojien hvis teksten kun er ét understøttet emoji, ellers None. | [src](../../../core/services/reply_decision.py#L375) |
| function | `samle_svar_kontekst` | `(session_id, *, user_id=…, message_id=…)` | Samle sessionens ventende tilstand i ét billigt, afgrænset opslag. | [src](../../../core/services/reply_decision.py#L393) |
| function | `_sidste_assistent_tur` | `(session_id, *, message_id)` | Den sidste assistent-tur før den indkommende besked: spørgsmål? | [src](../../../core/services/reply_decision.py#L565) |
| function | `_toolraekke_er_pause_and_ask` | `(indhold)` | Er denne tool-række et pause_and_ask-resultat? | [src](../../../core/services/reply_decision.py#L685) |

## `core/services/repo_change_coordination.py`
_Koordination af samtidige aendringer i hovedrepoet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RepoBusy` | `` | En anden aktor holder skriveretten til arbejdstraeet. | [src](../../../core/services/repo_change_coordination.py#L63) |
| method | `RepoBusy.__init__` | `(self, holder)` | — | [src](../../../core/services/repo_change_coordination.py#L66) |
| class | `StaleBase` | `` | Grenen er baseret paa en HEAD der ikke laengere er den gaeldende. | [src](../../../core/services/repo_change_coordination.py#L75) |
| method | `StaleBase.__init__` | `(self, *, base_commit, head, ahead, files_changed)` | — | [src](../../../core/services/repo_change_coordination.py#L78) |
| function | `_now` | `()` | — | [src](../../../core/services/repo_change_coordination.py#L89) |
| function | `_iso` | `(dt)` | — | [src](../../../core/services/repo_change_coordination.py#L93) |
| function | `_pid_alive` | `(pid)` | Lever processen? En doed holders lease skal kunne overtages, ellers blokerer | [src](../../../core/services/repo_change_coordination.py#L97) |
| function | `holder_identity` | `(actor)` | Hvem er «jeg» i denne lease? Aktørnavn + pid, saa en efterladt lease kan | [src](../../../core/services/repo_change_coordination.py#L118) |
| function | `_read` | `()` | — | [src](../../../core/services/repo_change_coordination.py#L128) |
| function | `_is_stale` | `(lease, *, now=…)` | Er leasen efterladt? Returnerer (stale, grund) saa afvisningen kan begrundes. | [src](../../../core/services/repo_change_coordination.py#L133) |
| function | `acquire` | `(*, actor, intent, ttl_s=…, repo=…)` | Tag skriveretten til arbejdstraeet. | [src](../../../core/services/repo_change_coordination.py#L153) |
| function | `release` | `(lease, *, actor=…)` | Frigiv KUN hvis det stadig er min lease. En aktor der frigiver en andens | [src](../../../core/services/repo_change_coordination.py#L185) |
| function | `status` | `()` | Hvem holder skriveretten lige nu — eller hvem der efterlod den. | [src](../../../core/services/repo_change_coordination.py#L206) |
| function | `_git` | `(repo, *args)` | — | [src](../../../core/services/repo_change_coordination.py#L222) |
| function | `head_of` | `(repo)` | HEAD som sha, eller tom streng naar repoet ikke kan laeses. | [src](../../../core/services/repo_change_coordination.py#L229) |
| function | `commits_ahead` | `(repo, *, base_commit, head)` | Hvor mange commits HEAD er foran basen. 0 = basen ER HEAD eller nyere. | [src](../../../core/services/repo_change_coordination.py#L238) |
| function | `files_changed_between` | `(repo, *, base_commit, head)` | — | [src](../../../core/services/repo_change_coordination.py#L247) |
| function | `check_base_current` | `(repo, *, base_commit)` | Er grenens base stadig den gaeldende HEAD? | [src](../../../core/services/repo_change_coordination.py#L252) |
| function | `assert_base_current` | `(repo, *, base_commit)` | Som ``check_base_current``, men rejser ``StaleBase`` naar basen er bagud. | [src](../../../core/services/repo_change_coordination.py#L284) |
| function | `tree_fingerprint` | `(repo)` | HEAD + de aendrede filer lige nu. Sammenlign to fingerprints for at se om | [src](../../../core/services/repo_change_coordination.py#L302) |
| function | `detect_foreign_mutation` | `(repo, before, *, mine=…)` | Sammenlign to fingerprints og navngiv hvad der aendrede sig uden om ``mine``. | [src](../../../core/services/repo_change_coordination.py#L319) |

