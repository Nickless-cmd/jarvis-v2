# `core.runtime.02` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/runtime/db_cognitive_utility.py`
_Persistence for the cognitive-domain utility caches._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_web_cache_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive_utility.py#L27) |
| function | `web_cache_store` | `(*, conn, cache_key, query_raw, query_normalized, source_url, title, body, ttl_policy, expires_at)` | — | [src](../../../core/runtime/db_cognitive_utility.py#L52) |
| function | `web_cache_lookup` | `(*, conn, cache_key)` | — | [src](../../../core/runtime/db_cognitive_utility.py#L87) |
| function | `web_cache_cleanup` | `(*, conn)` | — | [src](../../../core/runtime/db_cognitive_utility.py#L122) |
| function | `_ensure_session_topics_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive_utility.py#L132) |
| function | `session_topic_accumulate` | `(session_id, topic_label, mention_count=…, first_seen=…, last_seen=…)` | Upsert a topic for a session — merge if exists, insert if not. | [src](../../../core/runtime/db_cognitive_utility.py#L157) |
| function | `session_topics_for_session` | `(session_id)` | Return all accumulated topics for a session, ordered by mention_count DESC. | [src](../../../core/runtime/db_cognitive_utility.py#L198) |
| function | `session_topic_cleanup` | `(max_age_days=…)` | Delete session topics not seen for max_age_days. | [src](../../../core/runtime/db_cognitive_utility.py#L219) |
| function | `_ensure_daemon_output_log_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive_utility.py#L229) |
| function | `daemon_output_log_insert` | `(*, daemon_name, raw_llm_output, parsed_result, success, provider=…)` | — | [src](../../../core/runtime/db_cognitive_utility.py#L248) |
| function | `daemon_output_log_recent` | `(daemon_name=…, limit=…)` | — | [src](../../../core/runtime/db_cognitive_utility.py#L275) |
| function | `daemon_output_log_cleanup` | `(max_age_days=…)` | — | [src](../../../core/runtime/db_cognitive_utility.py#L302) |

## `core/runtime/db_composer_choice.py`
_Hvad Bjørn gjorde ved komponistens forslag — tog han det, eller skrev han selv?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sikr_tabel` | `(conn)` | — | [src](../../../core/runtime/db_composer_choice.py#L53) |
| function | `noter_vist` | `(*, forslag_id, session_id, forslag, kilde_besked_id=…, nu=…)` | Forslaget kom på skærmen. Returnerer False hvis kaldet var ubrugeligt. | [src](../../../core/runtime/db_composer_choice.py#L72) |
| function | `er_vist` | `(*, forslag_id)` | Kom NETOP dette forslag på skærmen? (målt 16/10-2026) | [src](../../../core/runtime/db_composer_choice.py#L109) |
| function | `valg_for` | `(*, forslag_id)` | Hvad der skete med netop dette forslag — `""` hvis rækken ikke findes. | [src](../../../core/runtime/db_composer_choice.py#L134) |
| function | `noter_valg` | `(*, forslag_id, valg, nu=…)` | Hvad der skete med forslaget. Returnerer False ved et ukendt valg. | [src](../../../core/runtime/db_composer_choice.py#L153) |
| function | `seneste_valg` | `(*, session_id=…, limit=…)` | De seneste forslag og hvad der skete med dem. Til fase 3 og til at kigge. | [src](../../../core/runtime/db_composer_choice.py#L179) |
| function | `optaelling` | `(*, session_id=…)` | Hvor mange forslag endte hvor. Grundlaget for «virker det?». | [src](../../../core/runtime/db_composer_choice.py#L197) |

## `core/runtime/db_composer_jarvis.py`
_Jarvis' EGET forslag til Bjørns næste besked — skrevet i hans egen tur._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sikr_tabel` | `(conn)` | — | [src](../../../core/runtime/db_composer_jarvis.py#L69) |
| function | `_rens` | `(tekst)` | Én linje, uden omsluttende anførselstegn, afkortet ved et ordskel. | [src](../../../core/runtime/db_composer_jarvis.py#L87) |
| function | `gem_forslag` | `(*, session_id, forslag, kilde_besked_id=…, nu=…)` | Læg Jarvis' forslag ned for sessionen. Returnerer `forslag_id` (""=ugyldigt). | [src](../../../core/runtime/db_composer_jarvis.py#L100) |
| function | `tag_forslag` | `(*, session_id)` | Tag det nyeste forslag for sessionen — og SLET det. Éngangsbrug. | [src](../../../core/runtime/db_composer_jarvis.py#L146) |
| function | `ryd_forslag` | `(*, session_id)` | Slet sessionens forslag. Returnerer antal slettede raekker. | [src](../../../core/runtime/db_composer_jarvis.py#L182) |
| function | `kig_forslag` | `(*, session_id)` | Det nyeste forslag UDEN at forbruge det — til bekræftelse efter skriv. | [src](../../../core/runtime/db_composer_jarvis.py#L203) |
| function | `kig_forslag_til_klient` | `(*, session_id)` | Forslaget klienten skal vise: eget først, ellers et USET autonomt. | [src](../../../core/runtime/db_composer_jarvis.py#L230) |

## `core/runtime/db_composites.py`
_Composite tools store — Jarvis proposals of new tool sequences._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_tables` | `(conn)` | — | [src](../../../core/runtime/db_composites.py#L24) |
| function | `_now_iso` | `()` | — | [src](../../../core/runtime/db_composites.py#L48) |
| function | `propose_composite` | `(*, name, description, input_schema, steps, created_by=…)` | Insert a new proposal. Name must be unique. | [src](../../../core/runtime/db_composites.py#L52) |
| function | `approve_composite` | `(name, *, approved_by=…)` | — | [src](../../../core/runtime/db_composites.py#L86) |
| function | `revoke_composite` | `(name)` | — | [src](../../../core/runtime/db_composites.py#L103) |
| function | `get_composite` | `(name)` | — | [src](../../../core/runtime/db_composites.py#L116) |
| function | `list_composites` | `(*, status=…, limit=…)` | — | [src](../../../core/runtime/db_composites.py#L127) |
| function | `record_invocation` | `(name)` | — | [src](../../../core/runtime/db_composites.py#L146) |
| function | `delete_composite` | `(name)` | — | [src](../../../core/runtime/db_composites.py#L158) |
| function | `count_composites` | `(*, status=…)` | — | [src](../../../core/runtime/db_composites.py#L168) |
| function | `_decode` | `(row)` | — | [src](../../../core/runtime/db_composites.py#L183) |

## `core/runtime/db_concept_baseline.py`
_DB helpers for concept_baseline_stats table._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_concept_baseline_table` | `(conn)` | — | [src](../../../core/runtime/db_concept_baseline.py#L11) |
| function | `upsert_concept_baseline_stat` | `(*, concept, cluster, total_triggers=…, triggers_7d=…, triggers_30d=…, mean_intensity_7d=…, last_triggered_at=…, first_triggered_at=…)` | — | [src](../../../core/runtime/db_concept_baseline.py#L29) |
| function | `increment_concept_baseline_total` | `(*, concept, intensity, triggered_at)` | Increment total_triggers and update last_triggered_at for an existing concept. | [src](../../../core/runtime/db_concept_baseline.py#L74) |
| function | `get_concept_baseline_stat` | `(concept)` | — | [src](../../../core/runtime/db_concept_baseline.py#L99) |
| function | `list_concept_baseline_stats` | `()` | — | [src](../../../core/runtime/db_concept_baseline.py#L110) |
| function | `_row_to_dict` | `(row)` | — | [src](../../../core/runtime/db_concept_baseline.py#L120) |

## `core/runtime/db_core.py`
_Core infrastructure for core.runtime.db modulet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ClosingConnection` | `` | — | [src](../../../core/runtime/db_core.py#L80) |
| method | `ClosingConnection.__exit__` | `(self, exc_type, exc_value, traceback)` | — | [src](../../../core/runtime/db_core.py#L81) |
| class | `PooledConnection` | `` | Som ClosingConnection men LUKKER IKKE ved __exit__/close() — poolen ejer | [src](../../../core/runtime/db_core.py#L88) |
| method | `PooledConnection.set_authorizer` | `(self, callback)` | — | [src](../../../core/runtime/db_core.py#L91) |
| method | `PooledConnection.__exit__` | `(self, exc_type, exc_value, traceback)` | — | [src](../../../core/runtime/db_core.py#L97) |
| method | `PooledConnection.close` | `(self)` | — | [src](../../../core/runtime/db_core.py#L105) |
| function | `_journal_size_limit` | `()` | WAL-filens loft i bytes efter et reset. Kan tunes uden commit. | [src](../../../core/runtime/db_core.py#L117) |
| function | `_test_guard_active` | `()` | Vægten er aktiv i testprocesser: flaget ELLER pytest's egen markør. | [src](../../../core/runtime/db_core.py#L159) |
| function | `_test_guard_targets` | `()` | Produktionsbasens sti + WAL/SHM-søskende, eller tomt sæt når vægten er inaktiv. | [src](../../../core/runtime/db_core.py#L173) |
| function | `_test_guard_check` | `(database)` | Rejs AssertionError hvis `database` er produktionsbasen og vægten er aktiv. | [src](../../../core/runtime/db_core.py#L189) |
| function | `_has_sqlite_guard` | `(attr)` | — | [src](../../../core/runtime/db_core.py#L216) |
| function | `_install_sqlite_worktree_guard` | `()` | Gør sqlite3.connect fail-closed mod den delte live-DB i en agent-worktree. | [src](../../../core/runtime/db_core.py#L227) |
| function | `_install_sqlite_test_guard` | `()` | Gør sqlite3.connect selv fail-closed i testprocesser (arves af børn). | [src](../../../core/runtime/db_core.py#L246) |
| function | `_make_connection` | `(_factory)` | Åbn ÉN ny sqlite-forbindelse + sæt PRAGMAs (busy_timeout, WAL-once, synchronous). | [src](../../../core/runtime/db_core.py#L267) |
| function | `_note_pool_birth` | `()` | Registrér at DENNE tråd netop fik en NY pool-forbindelse. Self-safe. | [src](../../../core/runtime/db_core.py#L323) |
| function | `_note_pool_death` | `()` | Registrér at DENNE tråds pool-forbindelse blev lukket rigtigt. Self-safe. | [src](../../../core/runtime/db_core.py#L353) |
| function | `_sweep_orphaned_pool_connections` | `()` | Ryd bogholderiet for døde trådes poster. Self-safe. | [src](../../../core/runtime/db_core.py#L369) |
| function | `pool_connection_stats` | `()` | Øjebliksbillede: hvilke LEVENDE tråde ejer en pool-forbindelse. | [src](../../../core/runtime/db_core.py#L420) |
| function | `close_pooled_connection` | `()` | Luk DENNE tråds pooled forbindelse rigtigt (shutdown/tests). Self-safe. | [src](../../../core/runtime/db_core.py#L451) |
| function | `connect` | `()` | DEL 1 — connection pooling (2026-07-12): genbrug ÉN thread-local forbindelse i | [src](../../../core/runtime/db_core.py#L463) |
| function | `_rank_for` | `(ranks, value)` | — | [src](../../../core/runtime/db_core.py#L509) |
| function | `_stronger_ranked_value` | `(current, proposed, ranks)` | — | [src](../../../core/runtime/db_core.py#L513) |
| function | `_merge_text_fragments` | `(current, proposed, *, limit=…)` | — | [src](../../../core/runtime/db_core.py#L519) |
| function | `_accumulated_counts` | `(existing, *, support_count, session_count, session_id=…)` | Akkumulér support- og session-tal ved merge — addition, ikke ``max()``. | [src](../../../core/runtime/db_core.py#L534) |
| function | `_upsert_signal` | `(*, conn, table, id_col, type_col, id_val, type_val, canonical_key, lookup_statuses, overwrite_cols, rank_cols, merge_text_cols, accumulate_cols, created_at, updated_at)` | Generic merge-forward upsert for the runtime_*_signal families. | [src](../../../core/runtime/db_core.py#L581) |
| function | `_rs_cache_put` | `(key, value)` | — | [src](../../../core/runtime/db_core.py#L769) |
| function | `clear_runtime_state_cache` | `()` | Ryd hele read-cachen (til tests / tvungen frisk læsning). Self-safe. | [src](../../../core/runtime/db_core.py#L774) |
| function | `set_runtime_state_value` | `(key, value, *, updated_at=…)` | — | [src](../../../core/runtime/db_core.py#L780) |
| function | `get_runtime_state_value` | `(key, default=…)` | — | [src](../../../core/runtime/db_core.py#L800) |
| class | `RuntimeStateUnreadable` | `` | Nøglen findes i ``runtime_state_kv``, men dens værdi kan ikke læses sikkert. | [src](../../../core/runtime/db_core.py#L827) |
| function | `get_runtime_state_value_strict` | `(key, default=…)` | Som :func:`get_runtime_state_value`, men en korrupt værdi KASTER. | [src](../../../core/runtime/db_core.py#L831) |
| function | `get_runtime_state_bool` | `(key, default=…)` | Read a runtime-state flag and coerce it to bool ROBUSTLY. | [src](../../../core/runtime/db_core.py#L874) |
| function | `skriv_med_genforsoeg` | `(skriv, *, forsoeg=…, pause=…)` | Kør `skriv()`; ved «database is locked/busy» prøv igen med voksende pause. | [src](../../../core/runtime/db_core.py#L906) |
| function | `_now_iso` | `()` | — | [src](../../../core/runtime/db_core.py#L925) |
| function | `fence_effect_guard` | `(conn, run_id, stage, fencing_token)` | Tag skrivelåsen og verificér fencing-tokenet — FØR effekten skrives. | [src](../../../core/runtime/db_core.py#L930) |
| function | `_conn_db_id` | `(conn)` | Stable identifier for a sqlite connection's underlying database. | [src](../../../core/runtime/db_core.py#L1021) |
| function | `_install_ensure_once_cache` | `()` | Bagudkompat-shim: wrapper _ensure_*_table funcs på core.runtime.db | [src](../../../core/runtime/db_core.py#L1045) |
| function | `invalidate_ensure_once_cache` | `(table_name=…)` | Force re-run of `_ensure_*_table` on next call. | [src](../../../core/runtime/db_core.py#L1055) |
| function | `_install_ensure_once_cache_for` | `(module_name)` | Wrap _ensure_*_table funcs i target-modul med once-cache. | [src](../../../core/runtime/db_core.py#L1073) |

## `core/runtime/db_credit_assignment.py`
_Credit assignment — schema migration, choice recording, and outcome querying._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/runtime/db_credit_assignment.py#L24) |
| function | `ensure_credit_assignment_tables` | `(conn=…)` | Add credit-assignment columns to existing tables + pending index. | [src](../../../core/runtime/db_credit_assignment.py#L30) |
| function | `_migrate_table` | `(conn, table, columns)` | Add columns to *table* if they don't already exist. | [src](../../../core/runtime/db_credit_assignment.py#L74) |
| function | `record_choice` | `(*, kind=…, title, options, decision, why=…, context=…)` | Record a choice in cognitive_decisions with a kind tag. | [src](../../../core/runtime/db_credit_assignment.py#L105) |
| function | `record_agent_outcome_choice` | `(*, assignment_id, agent_id, parent_run_id, status, summary=…, error_code=…, error_phase=…, attempt_run_ids=…)` | Frys beslutningsgrundlaget i det øjeblik et agentresultat bliver terminalt. | [src](../../../core/runtime/db_credit_assignment.py#L160) |
| function | `list_unreviewed_decisions` | `(*, kind=…, limit=…)` | Find decisions of a given *kind* that have no linked outcome yet. | [src](../../../core/runtime/db_credit_assignment.py#L256) |
| function | `link_outcome_to_decision` | `(*, decision_id, credit_score, rationale, evidence_summary=…, run_id=…)` | Link a self-review outcome to a decision and update outcome_aggregate. | [src](../../../core/runtime/db_credit_assignment.py#L284) |
| function | `score_provider_outcome` | `(decision_id, result)` | Score a provider_routing decision based on actual call result. | [src](../../../core/runtime/db_credit_assignment.py#L399) |
| function | `score_tier_outcome` | `(decision_id, tier_used, next_turns)` | Score a model_tier decision after observing subsequent turns. | [src](../../../core/runtime/db_credit_assignment.py#L459) |
| function | `score_response_outcome` | `(decision_id, style_used, user_reply)` | Score a response_style decision based on user engagement. | [src](../../../core/runtime/db_credit_assignment.py#L532) |
| function | `_get_median_provider_cost` | `()` | Approximate median cost-per-token across recent cheap-lane calls. | [src](../../../core/runtime/db_credit_assignment.py#L610) |
| function | `get_credit_trend` | `(*, kind=…, limit=…)` | Show decisions with their outcomes for oversight. | [src](../../../core/runtime/db_credit_assignment.py#L635) |

## `core/runtime/db_curriculum_attempts.py`
_Curriculum run attempts — the persistent link intervention → execution attempt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure` | `(conn)` | — | [src](../../../core/runtime/db_curriculum_attempts.py#L76) |
| function | `record_attempt` | `(task_id, run_id, *, domain=…, session_id=…, started_at=…)` | Append one execution attempt. Returner ``created`` / ``existing`` / ``failed``. | [src](../../../core/runtime/db_curriculum_attempts.py#L101) |
| function | `list_attempts` | `(*, task_id=…, domain=…, limit=…)` | Returnér forsøg, ældste først. Tom liste = ingen verificerbar run-identitet. | [src](../../../core/runtime/db_curriculum_attempts.py#L162) |
| function | `attempt_count` | `(task_id)` | Antal registrerede udførelsesforsøg for én intervention. | [src](../../../core/runtime/db_curriculum_attempts.py#L199) |

## `core/runtime/db_decisions.py`
_Behavioral decisions store — commitments Jarvis makes to himself._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_add_column_if_missing` | `(conn, table, column, ddl_type)` | Idempotent ALTER TABLE — _ensure_tables kaldes ved HVERT opslag. | [src](../../../core/runtime/db_decisions.py#L28) |
| function | `_ensure_tables` | `(conn)` | — | [src](../../../core/runtime/db_decisions.py#L42) |
| function | `_now_iso` | `()` | — | [src](../../../core/runtime/db_decisions.py#L132) |
| function | `_new_id` | `(prefix)` | — | [src](../../../core/runtime/db_decisions.py#L136) |
| function | `create_decision` | `(*, directive, rationale=…, trigger_cue=…, priority=…, source_record_id=…, source_type=…, created_by=…)` | — | [src](../../../core/runtime/db_decisions.py#L140) |
| function | `append_review` | `(*, decision_id, verdict, note=…, evidence=…)` | Record a self-assessment: how am I doing on this? | [src](../../../core/runtime/db_decisions.py#L179) |
| function | `_window_adherence_stats` | `(conn, decision_id)` | Compute rolling 20-review adherence score, coverage, and exclusion reason. | [src](../../../core/runtime/db_decisions.py#L241) |
| function | `_verified_adherence` | `(conn, decision_id)` | — | [src](../../../core/runtime/db_decisions.py#L301) |
| function | `decision_adherence_coverage` | `(decision_ids)` | Compute adherence coverage and unknown-dilution breakdown for decisions. | [src](../../../core/runtime/db_decisions.py#L308) |
| function | `format_adherence_coverage_summary` | `(*, score, reviewed, total, excluded_unknown, insufficient_verdicts=…, never_reviewed=…)` | Render an explicit coverage line so the denominator cannot be read as the fleet. | [src](../../../core/runtime/db_decisions.py#L375) |
| function | `repair_legacy_auto_adherence` | `()` | Rebuild stored scores after legacy automatic suspicions polluted them. | [src](../../../core/runtime/db_decisions.py#L400) |
| function | `update_decision` | `(decision_id, *, directive=…, rationale=…, trigger_cue=…, trigger_name=…, priority=…, status=…, revoked_reason=…, revoked_evidence=…)` | Update mutable fields on a decision. | [src](../../../core/runtime/db_decisions.py#L421) |
| function | `set_status` | `(decision_id, new_status, *, reason=…, evidence=…)` | Sæt status. Ved 'revoked' SKAL reason følge med og persisteres. | [src](../../../core/runtime/db_decisions.py#L491) |
| function | `get_decision` | `(decision_id)` | — | [src](../../../core/runtime/db_decisions.py#L528) |
| function | `list_decisions` | `(*, status=…, limit=…)` | List decisions, newest priority first. | [src](../../../core/runtime/db_decisions.py#L540) |
| function | `list_reviews` | `(decision_id, *, limit=…)` | — | [src](../../../core/runtime/db_decisions.py#L571) |
| function | `delete_decision` | `(decision_id)` | — | [src](../../../core/runtime/db_decisions.py#L582) |
| function | `count_decisions` | `(*, status=…)` | — | [src](../../../core/runtime/db_decisions.py#L597) |

## `core/runtime/db_delegated_grants.py`
_Durable SQLite persistence for versioned Nexus delegated authority grants._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_delegated_grant_tables` | `(conn)` | — | [src](../../../core/runtime/db_delegated_grants.py#L19) |
| function | `_conn` | `()` | — | [src](../../../core/runtime/db_delegated_grants.py#L93) |
| function | `decode_grant` | `(row)` | — | [src](../../../core/runtime/db_delegated_grants.py#L105) |
| function | `get_grant_in_tx` | `(conn, grant_id)` | — | [src](../../../core/runtime/db_delegated_grants.py#L117) |
| function | `get_grant` | `(grant_id)` | — | [src](../../../core/runtime/db_delegated_grants.py#L125) |
| function | `list_grants_for_principal` | `(principal_id, *, limit=…)` | — | [src](../../../core/runtime/db_delegated_grants.py#L129) |
| function | `count_direct_children_in_tx` | `(conn, parent_grant_id)` | — | [src](../../../core/runtime/db_delegated_grants.py#L140) |
| function | `insert_grant_in_tx` | `(conn, record)` | — | [src](../../../core/runtime/db_delegated_grants.py#L148) |
| function | `list_descendant_ids_in_tx` | `(conn, grant_id)` | Iterative BFS collecting grant_id and all descendants without infinite loops. | [src](../../../core/runtime/db_delegated_grants.py#L201) |
| function | `root_reserved_tokens_in_tx` | `(conn, root_owner_grant_id)` | — | [src](../../../core/runtime/db_delegated_grants.py#L223) |
| function | `get_reservation_by_effect_key_in_tx` | `(conn, effect_key)` | — | [src](../../../core/runtime/db_delegated_grants.py#L235) |
| function | `insert_reservation_in_tx` | `(conn, record)` | — | [src](../../../core/runtime/db_delegated_grants.py#L245) |

## `core/runtime/db_devices.py`
_Enheder — hvem må styre denne computer, og hvem må bruge code mode._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sikr` | `(conn)` | — | [src](../../../core/runtime/db_devices.py#L51) |
| function | `_raekke` | `(r)` | — | [src](../../../core/runtime/db_devices.py#L73) |
| function | `registrer_telefon` | `(user_id, *, navn=…, platform=…)` | En ny telefon. Id'et bliver tokenets `enhed`-claim. | [src](../../../core/runtime/db_devices.py#L78) |
| function | `registrer_computer` | `(user_id, app_id, *, navn=…, platform=…)` | En desk-installation. Idempotent pr. bruger og app_id (genaktiverer en fjernet). | [src](../../../core/runtime/db_devices.py#L95) |
| function | `liste` | `(user_id)` | Brugerens aktive enheder, nyeste først. | [src](../../../core/runtime/db_devices.py#L123) |
| function | `fjern` | `(enheds_id, user_id)` | Fjern én enhed — kun brugerens egen. En telefons tokens dør med det samme. | [src](../../../core/runtime/db_devices.py#L135) |
| function | `telefon_status` | `(enheds_id)` | 'aktiv' / 'fjernet' for en telefon-post, None hvis ukendt. | [src](../../../core/runtime/db_devices.py#L146) |
| function | `maa_bruge_kode` | `(user_id, *, enhed=…, app_id=…)` | Matcher tokenet en AKTIV post for brugeren? | [src](../../../core/runtime/db_devices.py#L159) |
| function | `er_betroet_desk` | `(user_id, app_id)` | Kun en aktiv Electron-installation må godkende en browser. | [src](../../../core/runtime/db_devices.py#L185) |
| function | `_browser_request_row` | `(row)` | — | [src](../../../core/runtime/db_devices.py#L200) |
| function | `opret_browser_anmodning` | `(user_id, app_id, *, navn=…, ttl_seconds=…)` | Opret eller genbrug en kortlivet pending anmodning for samme browser. | [src](../../../core/runtime/db_devices.py#L213) |
| function | `browser_anmodning` | `(request_id, user_id)` | — | [src](../../../core/runtime/db_devices.py#L248) |
| function | `ventende_browser_anmodninger` | `(user_id)` | Ventende anmodninger; udloebne markeres som 'expired' undervejs. | [src](../../../core/runtime/db_devices.py#L259) |
| function | `afgoer_browser_anmodning` | `(request_id, user_id, *, godkend)` | Afgør kun en stadig-gyldig pending anmodning; beslutningen er endelig. | [src](../../../core/runtime/db_devices.py#L292) |
| function | `kraev_aktivt` | `()` | — | [src](../../../core/runtime/db_devices.py#L336) |
| function | `saet_kraev` | `(aktiv, *, af=…)` | — | [src](../../../core/runtime/db_devices.py#L345) |

## `core/runtime/db_dream_bias.py`
_DB helpers for dream_bias_active (Lag 2 dream-bias)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/runtime/db_dream_bias.py#L17) |
| function | `_future_iso` | `(*, hours)` | — | [src](../../../core/runtime/db_dream_bias.py#L21) |
| function | `insert_new_bias` | `(*, workspace_id, attention_bias, threshold_bias, intensity, ttl_hours, dream_text, source_event_ids, source_kinds)` | INSERT a fresh bias row for a workspace. | [src](../../../core/runtime/db_dream_bias.py#L25) |
| function | `update_existing_bias` | `(*, workspace_id, attention_bias, threshold_bias, intensity, ttl_hours, dream_text, accumulated_count, source_event_ids, source_kinds)` | Update existing row in place. Returns True if a row was updated. | [src](../../../core/runtime/db_dream_bias.py#L76) |
| function | `get_active_bias_raw` | `(*, workspace_id)` | Read the single active bias row for a workspace. | [src](../../../core/runtime/db_dream_bias.py#L112) |
| function | `delete_expired_bias_rows` | `()` | Hard-delete rows whose TTL has passed. Returns count. | [src](../../../core/runtime/db_dream_bias.py#L149) |

## `core/runtime/db_embeddings.py`
_Embeddings store — unified vector index across all memory surfaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_memory_embeddings_table` | `(conn)` | — | [src](../../../core/runtime/db_embeddings.py#L21) |
| function | `upsert_embedding` | `(*, source_table, source_id, modality, content_hash, embedding_bytes, model_version)` | Insert or overwrite the embedding for a given source row. | [src](../../../core/runtime/db_embeddings.py#L42) |
| function | `get_embedding` | `(source_table, source_id)` | — | [src](../../../core/runtime/db_embeddings.py#L81) |
| function | `delete_embedding` | `(source_table, source_id)` | — | [src](../../../core/runtime/db_embeddings.py#L96) |
| function | `_scope_ids` | `(user_id)` | Alle lagrede principaler for én konto — kanonisk id OG dets eksterne login. | [src](../../../core/runtime/db_embeddings.py#L107) |
| function | `_embedding_filter` | `(*, modalities, source_tables, user_id, private_statuses)` | WHERE-klausul + parametre. Delt af list_embeddings og iter_embedding_batches, | [src](../../../core/runtime/db_embeddings.py#L130) |
| function | `list_embeddings` | `(*, modalities=…, source_tables=…, limit=…, user_id=…, private_statuses=…)` | Return raw embedding rows (including blobs). Caller decodes. | [src](../../../core/runtime/db_embeddings.py#L176) |
| function | `_scan_query` | `(*, modalities=…, source_tables=…, user_id=…, private_statuses=…)` | SQL til en blob-scanning. BEVIDST uden ORDER BY. | [src](../../../core/runtime/db_embeddings.py#L203) |
| function | `iter_embedding_batches` | `(*, modalities=…, source_tables=…, user_id=…, private_statuses=…, batch_size=…)` | Generator af blokke (lister af raekke-dicts) — aldrig hele tabellen paa een gang. | [src](../../../core/runtime/db_embeddings.py#L223) |
| function | `count_embeddings` | `(*, modality=…, source_table=…)` | — | [src](../../../core/runtime/db_embeddings.py#L250) |
| function | `list_indexed_source_ids` | `(source_table)` | Return the set of source_ids already indexed for a given table. | [src](../../../core/runtime/db_embeddings.py#L273) |

## `core/runtime/db_emotional_memory.py`
_DB helpers for emotional_memory_anchors table._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_emotional_memory_anchors_table` | `(conn)` | — | [src](../../../core/runtime/db_emotional_memory.py#L15) |
| function | `insert_emotional_memory_anchor` | `(*, anchor_type, anchor_id, captured_at, mood, intensity, confidence=…, curiosity=…, frustration=…, fatigue=…, trust=…, outcome_score=…, outcome_source=…, context_features_json=…, source=…, notes=…)` | UPSERT an emotional memory anchor. Idempotent on (anchor_type, anchor_id). | [src](../../../core/runtime/db_emotional_memory.py#L54) |
| function | `get_emotional_memory_anchor` | `(anchor_type, anchor_id)` | — | [src](../../../core/runtime/db_emotional_memory.py#L141) |
| function | `list_emotional_memory_anchors` | `(*, anchor_type=…, since=…, min_intensity=…, outcome=…, limit=…)` | Return anchors filtered and ordered by captured_at DESC. | [src](../../../core/runtime/db_emotional_memory.py#L153) |
| function | `update_emotional_memory_outcome` | `(*, anchor_type, anchor_id, score, source, force=…)` | Update outcome score. Returns True if updated, False if blocked. | [src](../../../core/runtime/db_emotional_memory.py#L190) |
| function | `delete_emotional_memory_anchor` | `(anchor_type, anchor_id)` | — | [src](../../../core/runtime/db_emotional_memory.py#L234) |
| function | `_row_to_dict` | `(row)` | — | [src](../../../core/runtime/db_emotional_memory.py#L244) |
| function | `aggregate_emotional_memory_anchors` | `()` | Tællinger over HELE tabellen — ikke over de seneste N rækker. | [src](../../../core/runtime/db_emotional_memory.py#L265) |

## `core/runtime/db_experiential_memory.py`
_User-scoped persistence for experiential memories._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/runtime/db_experiential_memory.py#L10) |
| function | `_scope` | `(user_id)` | — | [src](../../../core/runtime/db_experiential_memory.py#L14) |
| function | `_ensure_cognitive_experiential_memories_table` | `(conn)` | — | [src](../../../core/runtime/db_experiential_memory.py#L22) |
| function | `insert_cognitive_experiential_memory` | `(*, fence=…, memory_id, session_id=…, run_id=…, narrative=…, user_mood=…, jarvis_mood=…, key_lesson=…, emotion_arc=…, topic=…, importance=…, user_id=…)` | — | [src](../../../core/runtime/db_experiential_memory.py#L46) |
| function | `reinforce_experiential_memory` | `(memory_id, *, user_id=…)` | — | [src](../../../core/runtime/db_experiential_memory.py#L72) |
| function | `list_cognitive_experiential_memories` | `(*, limit=…, user_id=…)` | — | [src](../../../core/runtime/db_experiential_memory.py#L81) |
| function | `get_experiential_memory_candidates` | `(*, limit=…, user_id=…)` | — | [src](../../../core/runtime/db_experiential_memory.py#L101) |

## `core/runtime/db_external_pool.py`
_Durable register for the External Agent Pool — delegations and their lineage._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_tables` | `(conn)` | — | [src](../../../core/runtime/db_external_pool.py#L33) |
| function | `_conn` | `()` | — | [src](../../../core/runtime/db_external_pool.py#L88) |
| function | `_row` | `(r)` | — | [src](../../../core/runtime/db_external_pool.py#L96) |
| function | `new_delegation_id` | `()` | — | [src](../../../core/runtime/db_external_pool.py#L100) |
| function | `insert_delegation` | `(row)` | — | [src](../../../core/runtime/db_external_pool.py#L104) |
| function | `get` | `(delegation_id)` | — | [src](../../../core/runtime/db_external_pool.py#L121) |
| function | `get_for_principal` | `(delegation_id, principal_id)` | The delegation — but ONLY if it belongs to this principal. | [src](../../../core/runtime/db_external_pool.py#L127) |
| function | `find_by_key` | `(principal_id, idempotency_key)` | — | [src](../../../core/runtime/db_external_pool.py#L138) |
| function | `list_for_principal` | `(principal_id, *, limit=…)` | — | [src](../../../core/runtime/db_external_pool.py#L146) |
| function | `update` | `(delegation_id, **fields)` | — | [src](../../../core/runtime/db_external_pool.py#L154) |
| function | `usage_since` | `(principal_id, since_iso)` | Tokens BUDGETED to this principal's delegations since a time. | [src](../../../core/runtime/db_external_pool.py#L170) |
| function | `active_count` | `(principal_id=…)` | — | [src](../../../core/runtime/db_external_pool.py#L184) |
| function | `add_lineage` | `(delegation_id, principal_id, stage, *, ref=…, data=…)` | — | [src](../../../core/runtime/db_external_pool.py#L194) |
| function | `lineage` | `(delegation_id)` | — | [src](../../../core/runtime/db_external_pool.py#L207) |

## `core/runtime/db_fts.py`
_FTS5 full-text search over session summaries and chat messages._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_db_key` | `(conn)` | Identiteten på den database forbindelsen peger på. | [src](../../../core/runtime/db_fts.py#L46) |
| function | `reset_fts_ready_cache` | `()` | Glem den proces-lokale 'tabellerne findes'-cache (til tests / efter rebuild). | [src](../../../core/runtime/db_fts.py#L66) |
| function | `fts5_available` | `(conn)` | — | [src](../../../core/runtime/db_fts.py#L74) |
| function | `_base_table_exists` | `(conn, table)` | — | [src](../../../core/runtime/db_fts.py#L83) |
| function | `ensure_fts_tables` | `(conn, *, force=…)` | Create the FTS tables + sync triggers for every base table that exists. | [src](../../../core/runtime/db_fts.py#L90) |
| function | `rebuild_fts` | `()` | Rebuild every FTS table from its base table. Returns row counts. | [src](../../../core/runtime/db_fts.py#L156) |
| function | `_query_terms` | `(query, *, max_terms=…)` | De enkelte søgeord bag `to_match_query`, uden FTS-syntaks. | [src](../../../core/runtime/db_fts.py#L171) |
| function | `to_match_query` | `(query, *, max_terms=…)` | Turn free text into a tolerant FTS5 MATCH expression. | [src](../../../core/runtime/db_fts.py#L191) |
| function | `_bm25_to_score` | `(rank)` | FTS5 bm25() returns lower-is-better negative numbers; map to (0, 1]. | [src](../../../core/runtime/db_fts.py#L200) |
| function | `_equivalent_principals` | `(_conn, canonical_uid)` | Return stored principals that resolve to the current canonical user. | [src](../../../core/runtime/db_fts.py#L208) |
| function | `search_session_summaries` | `(query, *, limit=…)` | Keyword search over session_summaries FOR THIS USER. | [src](../../../core/runtime/db_fts.py#L226) |
| function | `_search_encrypted_for_owner` | `(conn, *, query, limit, session_id, role, principals)` | Søg i den kaldendes EGNE krypterede beskeder ved at dekryptere i hukommelsen. | [src](../../../core/runtime/db_fts.py#L320) |
| function | `search_chat_messages` | `(query, *, limit=…, session_id=…, role=…)` | Keyword search over chat_messages FOR THIS USER. Each hit: id, message_id, | [src](../../../core/runtime/db_fts.py#L418) |

## `core/runtime/db_gate_verdicts.py`
_Gate-verdict-ledger — PERSISTENT optælling af hvert governet gate-udfald._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_table` | `(conn)` | — | [src](../../../core/runtime/db_gate_verdicts.py#L28) |
| function | `apply_deltas` | `(deltas)` | UPSERT en batch af akkumulerede tæller-deltas. Returnerer antal rækker rørt. | [src](../../../core/runtime/db_gate_verdicts.py#L48) |
| function | `read_counts` | `(nerve=…)` | Læs aggregerede tællere. Filtrér på nerve hvis givet. Selv-sikker → [] ved fejl. | [src](../../../core/runtime/db_gate_verdicts.py#L91) |
| function | `summary` | `()` | Aggregér pr. nerve: {nerve: {cluster, total, green, yellow, red, skip, | [src](../../../core/runtime/db_gate_verdicts.py#L112) |
| function | `_ensure_claim_audit_table` | `(conn)` | — | [src](../../../core/runtime/db_gate_verdicts.py#L140) |
| function | `record_claim_audit` | `(*, run_id, session_id, pattern_name, matched_text, tools_in_run)` | Gem ÉN dom med sit match. Kaster ValueError hvis match/mønster mangler — | [src](../../../core/runtime/db_gate_verdicts.py#L156) |

## `core/runtime/db_goal_pursuit.py`
_SQLite-lager for Active Pursuit — fra langsigtet mål til arbejdsskridt og evaluering._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/runtime/db_goal_pursuit.py#L37) |
| function | `_new_step_id` | `()` | — | [src](../../../core/runtime/db_goal_pursuit.py#L41) |
| function | `_ensure_tables` | `(conn)` | — | [src](../../../core/runtime/db_goal_pursuit.py#L45) |
| function | `_row_to_step` | `(row)` | — | [src](../../../core/runtime/db_goal_pursuit.py#L88) |
| function | `create_pursuit_step` | `(*, goal_id, step_title, rationale=…, initiative_id=…, baseline_progress_pct=…, baseline_update_count=…, baseline_axis=…, baseline_measured=…)` | Opret ét nyt åbent arbejdsskridt for et langsigtet mål. | [src](../../../core/runtime/db_goal_pursuit.py#L94) |
| function | `attach_initiative` | `(step_id, initiative_id)` | Bind det registrerede runtime_initiatives-id til et pursuit-skridt. | [src](../../../core/runtime/db_goal_pursuit.py#L146) |
| function | `get_pursuit_step` | `(step_id)` | — | [src](../../../core/runtime/db_goal_pursuit.py#L165) |
| function | `get_open_pursuit_step` | `(goal_id=…)` | Returnér seneste åbne skridt — for ét mål eller på tværs af alle mål. | [src](../../../core/runtime/db_goal_pursuit.py#L177) |
| function | `list_pursuit_steps` | `(*, goal_id=…, status=…, limit=…)` | — | [src](../../../core/runtime/db_goal_pursuit.py#L203) |
| function | `record_pursuit_evaluation` | `(*, step_id, evaluated_progress_pct, progress_delta, initiative_status, moved_goal, outcome, evaluation_note, next_step_hint, new_status=…)` | Gem målingen af om skridtet flyttede målet, samt næste-skridt-hint til næste tur. | [src](../../../core/runtime/db_goal_pursuit.py#L229) |
| function | `count_pursuit_steps` | `(goal_id)` | Antal pursuit-skridt NOGENSINDE oprettet for målet. | [src](../../../core/runtime/db_goal_pursuit.py#L285) |
| function | `count_progress_updates` | `(goal_id)` | Antal målte fremskridtsopdateringer (``progress_delta IS NOT NULL``) for et mål. | [src](../../../core/runtime/db_goal_pursuit.py#L303) |

## `core/runtime/db_goals.py`
_Long-horizon goals store — persistent objectives Jarvis carries across sessions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_column` | `(conn, table, column, decl)` | Tilføj en kolonne til en tabel der allerede findes. | [src](../../../core/runtime/db_goals.py#L24) |
| function | `_ensure_tables` | `(conn)` | — | [src](../../../core/runtime/db_goals.py#L36) |
| function | `_now_iso` | `()` | — | [src](../../../core/runtime/db_goals.py#L93) |
| function | `_new_id` | `(prefix)` | — | [src](../../../core/runtime/db_goals.py#L97) |
| function | `create_goal` | `(*, title, description=…, priority=…, target_date=…, tags=…, created_by=…)` | — | [src](../../../core/runtime/db_goals.py#L101) |
| function | `append_goal_update` | `(*, goal_id, note, progress_delta=…, source=…, new_status=…, axis=…, absolute_progress=…, measured=…)` | Append a progress note and optionally bump progress/status. | [src](../../../core/runtime/db_goals.py#L138) |
| function | `_last_axis` | `(goal_id)` | Nævneren for den seneste opdatering der NAVNGAV en akse. | [src](../../../core/runtime/db_goals.py#L233) |
| function | `get_goal` | `(goal_id)` | — | [src](../../../core/runtime/db_goals.py#L253) |
| function | `list_goals` | `(*, status=…, limit=…)` | — | [src](../../../core/runtime/db_goals.py#L265) |
| function | `list_goal_updates` | `(goal_id, *, limit=…)` | — | [src](../../../core/runtime/db_goals.py#L286) |
| function | `last_progress_map` | `(goal_ids)` | Sidste REELLE fremskridt pr. mål — ISO-tidsstempel, kun rækker med delta. | [src](../../../core/runtime/db_goals.py#L297) |
| function | `update_goal_fields` | `(goal_id, *, title=…, description=…, priority=…, target_date=…, tags=…)` | — | [src](../../../core/runtime/db_goals.py#L327) |
| function | `delete_goal` | `(goal_id)` | — | [src](../../../core/runtime/db_goals.py#L371) |
| function | `count_goals` | `(*, status=…)` | — | [src](../../../core/runtime/db_goals.py#L384) |
| function | `_row_to_goal` | `(row)` | — | [src](../../../core/runtime/db_goals.py#L399) |

## `core/runtime/db_governance.py`
_Persistence for governance-adjacent CRUD domains._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `recent_tool_intent_approval_requests` | `(limit=…, *, user_id, include_unassigned=…)` | — | [src](../../../core/runtime/db_governance.py#L32) |
| function | `create_tool_intent_approval_request` | `(*, intent_key, intent_type, intent_target, approval_scope, approval_required, approval_reason, requested_at, expires_at, execution_state=…)` | — | [src](../../../core/runtime/db_governance.py#L80) |
| function | `get_tool_intent_approval_request` | `(intent_key)` | — | [src](../../../core/runtime/db_governance.py#L148) |
| function | `resolve_tool_intent_approval_request` | `(intent_key, *, approval_state, approval_source, resolved_at, resolution_reason, resolution_message=…, session_id=…)` | — | [src](../../../core/runtime/db_governance.py#L183) |
| function | `expire_tool_intent_approval_request` | `(intent_key, *, expired_at, resolution_reason)` | — | [src](../../../core/runtime/db_governance.py#L223) |
| function | `_tool_intent_approval_request_from_row` | `(row)` | — | [src](../../../core/runtime/db_governance.py#L255) |
| function | `record_runtime_contract_file_write` | `(*, write_id, candidate_id, target_file, canonical_key, write_status, actor, summary, content_line, created_at)` | — | [src](../../../core/runtime/db_governance.py#L289) |
| function | `get_runtime_contract_file_write` | `(write_id)` | — | [src](../../../core/runtime/db_governance.py#L337) |
| function | `recent_runtime_contract_file_writes` | `(limit=…)` | — | [src](../../../core/runtime/db_governance.py#L363) |
| function | `runtime_contract_file_write_counts` | `()` | — | [src](../../../core/runtime/db_governance.py#L387) |
| function | `_ensure_runtime_contract_file_write_table` | `(conn)` | — | [src](../../../core/runtime/db_governance.py#L404) |
| function | `_runtime_contract_file_write_from_row` | `(row)` | — | [src](../../../core/runtime/db_governance.py#L429) |
| function | `record_runtime_webchat_execution_pilot` | `(*, pilot_id, canonical_key, status, execution_type, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, delivery_channel=…, delivery_state=…, created_at, updated_at)` | — | [src](../../../core/runtime/db_governance.py#L452) |
| function | `list_runtime_webchat_execution_pilots` | `(*, status=…, limit=…)` | — | [src](../../../core/runtime/db_governance.py#L534) |
| function | `get_runtime_webchat_execution_pilot` | `(pilot_id)` | — | [src](../../../core/runtime/db_governance.py#L581) |
| function | `_runtime_webchat_execution_pilot_from_row` | `(row)` | — | [src](../../../core/runtime/db_governance.py#L619) |

## `core/runtime/db_governance_ledger.py`
_Governance-ledger — PERSISTENT log af governerede mutationer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_table` | `()` | Opret governance_ledger-tabellen hvis den ikke findes. Idempotent. | [src](../../../core/runtime/db_governance_ledger.py#L23) |
| function | `record_mutation` | `(area, key, value)` | Skriv én række til governance_ledger. Self-safe — sluger fejl. | [src](../../../core/runtime/db_governance_ledger.py#L50) |
| function | `read_ledger` | `(area=…, limit=…)` | Læs seneste mutationer. Filtrér på area hvis givet. Selv-sikker → [] ved fejl. | [src](../../../core/runtime/db_governance_ledger.py#L73) |
| function | `summary` | `()` | Aggregér pr. area: {area: {total, latest_ts, keys: [distinkte nøgler]}}. | [src](../../../core/runtime/db_governance_ledger.py#L110) |

## `core/runtime/db_heartbeat.py`
_Persistence for the heartbeat runtime tables — Jarvis' tick rhythm._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_heartbeat_tables` | `(conn)` | — | [src](../../../core/runtime/db_heartbeat.py#L18) |
| function | `_ensure_heartbeat_runtime_state_columns` | `(conn)` | — | [src](../../../core/runtime/db_heartbeat.py#L103) |
| function | `_ensure_heartbeat_runtime_tick_columns` | `(conn)` | — | [src](../../../core/runtime/db_heartbeat.py#L248) |
| function | `_backfill_tick_purposes` | `(conn)` | Sæt formålet på rækker der blev skrevet før kolonnen fandtes. | [src](../../../core/runtime/db_heartbeat.py#L313) |
| function | `_heartbeat_runtime_state_from_row` | `(row)` | — | [src](../../../core/runtime/db_heartbeat.py#L341) |
| function | `_heartbeat_runtime_tick_from_row` | `(row)` | — | [src](../../../core/runtime/db_heartbeat.py#L380) |
| function | `get_heartbeat_runtime_state` | `()` | — | [src](../../../core/runtime/db_heartbeat.py#L414) |
| function | `upsert_heartbeat_runtime_state` | `(*, state_id, last_tick_id, last_tick_at, next_tick_at, schedule_state, due, last_decision_type, last_result, blocked_reason, currently_ticking, last_trigger_source, scheduler_active, scheduler_started_at, scheduler_stopped_at, scheduler_health, recovery_status, last_recovery_at, provider, model, lane, model_source, resolution_status, fallback_used, execution_status, parse_status, budget_status, last_ping_eligible, last_ping_result, last_action_type, last_action_status, last_action_summary, last_action_artifact, updated_at, last_successful_ping_at=…)` | — | [src](../../../core/runtime/db_heartbeat.py#L462) |
| function | `record_heartbeat_runtime_tick` | `(*, tick_id, trigger, tick_status, decision_type, decision_summary, decision_reason, blocked_reason, provider, model, lane, model_source, resolution_status, fallback_used, execution_status, parse_status, budget_status, ping_eligible, ping_result, action_status, action_summary, action_type, action_artifact, raw_response, input_tokens, output_tokens, cost_usd, started_at, finished_at)` | — | [src](../../../core/runtime/db_heartbeat.py#L639) |
| function | `get_heartbeat_runtime_tick` | `(tick_id)` | — | [src](../../../core/runtime/db_heartbeat.py#L745) |
| function | `recent_heartbeat_runtime_ticks` | `(limit=…)` | — | [src](../../../core/runtime/db_heartbeat.py#L790) |

## `core/runtime/db_inbox.py`
_Lageret bag indbakken: `inbox_items`._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_nu` | `()` | — | [src](../../../core/runtime/db_inbox.py#L74) |
| function | `_ensure_skema` | `(conn)` | DDL ÉN gang pr. proces — se modulets docstring om den eksklusive lås. | [src](../../../core/runtime/db_inbox.py#L78) |
| function | `_ensure_kolonner` | `(conn)` | Tilføj kolonner der kom senere. Idempotent; kaster ikke på en dublet. | [src](../../../core/runtime/db_inbox.py#L215) |
| function | `_post_fra_raekke` | `(r)` | Rækken som en typet post. `output_bytes` bevarer sin NULL. | [src](../../../core/runtime/db_inbox.py#L231) |
| function | `_felt` | `(r, navn)` | Læs en kolonne der måske ikke findes i DENNE række endnu. | [src](../../../core/runtime/db_inbox.py#L306) |
| function | `opret_eller_hent` | `(*, bruger_id, kildetype, kilde_id, oprettende_run_id=…, verificeret_ejer=…, kraever_handling=…, beskrivelse=…, output_sti=…, output_bytes=…, bloker=…, expires_at=…, session_id=…, importance=…, task_id=…, permission_session=…, origin=…, max_tool_calls=…, max_seconds=…, tool_scope=…)` | Idempotent registrering. Findes posten, returneres DEN — urørt. | [src](../../../core/runtime/db_inbox.py#L328) |
| function | `hent` | `(*, bruger_id, kilde_id)` | Én post for ÉN bruger. Ingen bruger ⇒ None, aldrig en anden brugers. | [src](../../../core/runtime/db_inbox.py#L428) |
| function | `nyeste_for_kilde` | `(*, bruger_id, kilde_id)` | Nyeste post for en kilde — ogsaa naar den er gemt med generation-suffiks. | [src](../../../core/runtime/db_inbox.py#L443) |
| function | `liste` | `(*, bruger_id, kun_aabne=…, maks=…)` | Poster for ÉN bruger. Tom bruger ⇒ tom liste, ALDRIG alle brugeres. | [src](../../../core/runtime/db_inbox.py#L481) |
| function | `afgoer` | `(*, bruger_id, kilde_id, ny_status, grund=…)` | Sæt en terminal status. Idempotent: en allerede afgjort post ændres IKKE. | [src](../../../core/runtime/db_inbox.py#L509) |
| function | `genaabn_af_kilde` | `(*, bruger_id, kilde_id)` | Genåbn en post der blev UDSAT, når dens kilde stadig melder den aktuel. | [src](../../../core/runtime/db_inbox.py#L568) |
| function | `opdater_beskrivelse` | `(*, bruger_id, kilde_id, beskrivelse)` | Lad kilden rette TEKSTEN på en post der ikke er afgjort. | [src](../../../core/runtime/db_inbox.py#L641) |
| function | `noter_paamindelse` | `(*, bruger_id, kilde_id, tur)` | Tæl ÉN leveret påmindelse. Samme tur to gange tæller ÉN gang. | [src](../../../core/runtime/db_inbox.py#L723) |
| function | `nulstil_paamindelse` | `(*, bruger_id, kilde_id)` | Ryd påmindelses-sporet, så posten kan vækkes igen. | [src](../../../core/runtime/db_inbox.py#L764) |
| function | `noter_vaekning` | `(*, bruger_id, kilde_id, tur)` | Notér at vækkeren har fyret for posten. Samme tur to gange tæller ÉN gang. | [src](../../../core/runtime/db_inbox.py#L802) |
| function | `nulstil_vaekning` | `(*, bruger_id, kilde_id)` | Ryd vækningens spor, så posten kan vækkes igen. | [src](../../../core/runtime/db_inbox.py#L836) |
| function | `er_udloebet` | `(post, nu=…)` | Er posten udløbet? Beregnet, så den dør uden at et job skal køre. | [src](../../../core/runtime/db_inbox.py#L891) |
| function | `saet_udloeb` | `(*, bruger_id, kilde_id, expires_at)` | Sæt (eller fjern, med tom streng) en posts frist. | [src](../../../core/runtime/db_inbox.py#L920) |
| function | `kraev_laesning` | `(*, bruger_id, kilde_id, importance=…)` | Gør en ÅBEN post gatende: «den skal LÆSES, ikke bare ligge». | [src](../../../core/runtime/db_inbox.py#L936) |
| function | `fej_udloebne` | `(*, maks=…)` | Skriv den terminale tilstand for åbne poster hvis frist er passeret. | [src](../../../core/runtime/db_inbox.py#L984) |
| function | `marker_vist` | `(poster, *, bruger_id=…)` | Stempl «denne post er nu vist til Jarvis». Idempotent. | [src](../../../core/runtime/db_inbox.py#L1070) |
| function | `noter_leveret_til_run` | `(*, bruger_id, kilde_id, run_id, session_id=…)` | Bind posten til det run den startede — varigt, ikke kun i hukommelsen. | [src](../../../core/runtime/db_inbox.py#L1104) |
| function | `vaeknings_forbrug_siden` | `(*, bruger_id, siden_iso)` | Hvad vækningerne har kostet siden et tidspunkt — målt, ikke gættet. | [src](../../../core/runtime/db_inbox.py#L1142) |
| function | `claim_high_for_run` | `(*, bruger_id, session_id, run_id, maks=…)` | Atomically claim unseen high/critical items for one visible run. | [src](../../../core/runtime/db_inbox.py#L1179) |
| function | `brugere_med_vaekkespor` | `()` | Brugere der har mindst én åben post med et vækkespor. | [src](../../../core/runtime/db_inbox.py#L1220) |
| function | `luk_forældede_informerende` | `(*, timer=…, dage=…, maks=…)` | Udsæt informerende poster der har været VIST og er blevet forældede. | [src](../../../core/runtime/db_inbox.py#L1240) |
| function | `meld_kilde_faerdig` | `(*, bruger_id, kilde_id, exit_kode)` | Kilden melder sig færdig. Nedgradér posten — hvis den gik GODT. | [src](../../../core/runtime/db_inbox.py#L1296) |
| function | `liste_aktiv` | `(*, bruger_id, maks=…)` | Den AKTIVE visning: åbne poster plus nyligt lukkede. | [src](../../../core/runtime/db_inbox.py#L1357) |

## `core/runtime/db_inbox_admission.py`
_Binding/claim transitions on inbox_items, not a second queue or scheduler._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_json` | `(value)` | — | [src](../../../core/runtime/db_inbox_admission.py#L26) |
| function | `occurrence_key` | `(owner, kind, source_id, occurrence)` | — | [src](../../../core/runtime/db_inbox_admission.py#L30) |
| function | `register_occurrence` | `(*, owner, kind, source_id, occurrence, payload, authority=…, reason=…)` | — | [src](../../../core/runtime/db_inbox_admission.py#L36) |
| function | `_same_claim` | `(row, claim)` | — | [src](../../../core/runtime/db_inbox_admission.py#L75) |
| function | `_authority_connection` | `()` | Keep the writer reservation separate from nested source/identity reads. | [src](../../../core/runtime/db_inbox_admission.py#L80) |
| function | `claim_item` | `(post, *, lease_seconds=…)` | — | [src](../../../core/runtime/db_inbox_admission.py#L92) |
| function | `start_claim` | `(claim)` | Record ambiguity BEFORE entering the starter. Age never retries it. | [src](../../../core/runtime/db_inbox_admission.py#L137) |
| function | `accept_claim` | `(claim, *, run_id, session_id)` | — | [src](../../../core/runtime/db_inbox_admission.py#L142) |
| function | `prepare_accept_claim` | `(claim, *, run_id, session_id)` | Reserve the allocated identity before source effects, not a started run. | [src](../../../core/runtime/db_inbox_admission.py#L149) |
| function | `confirm_accept_claim` | `(claim, *, run_id)` | Only a durably acknowledged source bind may finish canonical admission. | [src](../../../core/runtime/db_inbox_admission.py#L161) |
| function | `park_prestart_claim` | `(claim, *, run_id)` | Pre-start caller proves no thread started; source/confirm may have committed. | [src](../../../core/runtime/db_inbox_admission.py#L167) |
| function | `_transition` | `(claim, *, expected, state, validate=…, run_id=…, require_source_ack=…)` | — | [src](../../../core/runtime/db_inbox_admission.py#L189) |
| function | `release_claim` | `(claim, *, start_rejected=…)` | Only definite no-start may release starting; accepted/unknown stays fenced. | [src](../../../core/runtime/db_inbox_admission.py#L214) |
| function | `settle_claim` | `(claim, *, run_id, outcome)` | — | [src](../../../core/runtime/db_inbox_admission.py#L231) |
| function | `rebind_item` | `(post, authority, *, reason)` | Explicit authenticated owner repair, under the same start reservation. | [src](../../../core/runtime/db_inbox_admission.py#L275) |

## `core/runtime/db_inbox_decisions.py`
_Fenced SQLite transactions for bounded inbox done/drop decisions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_authority_connection` | `()` | Dedicated non-pooled connection for BEGIN IMMEDIATE decision fences. | [src](../../../core/runtime/db_inbox_decisions.py#L20) |
| function | `_denied` | `(post_id)` | — | [src](../../../core/runtime/db_inbox_decisions.py#L26) |
| function | `capture_verified_decision_scope` | `(conn=…)` | Verify authenticated scope AND fresh durable user role == authenticated role. | [src](../../../core/runtime/db_inbox_decisions.py#L35) |
| function | `_parse_trusted_binding` | `(row, fresh)` | — | [src](../../../core/runtime/db_inbox_decisions.py#L70) |
| function | `_terminal_authority_matches` | `(fresh, stored_auth, scope)` | Authorize idempotent same-decision retries only for exact binding (except active). | [src](../../../core/runtime/db_inbox_decisions.py#L89) |
| function | `reserve_or_settle_decision` | `(*, bruger_id, post_id, action, target_status, grund, plan_source_effect)` | Authorize and either settle immediately (no source effect) or reserve a durable fence. | [src](../../../core/runtime/db_inbox_decisions.py#L121) |
| function | `commit_decision_fence` | `(reserved, *, target_status, action, grund)` | Commit terminal receipt only for the exact reserved decision fence. | [src](../../../core/runtime/db_inbox_decisions.py#L313) |
| function | `release_decision_fence` | `(reserved, *, reason)` | Release fence ONLY after a definite pre-effect rejection with zero source write. | [src](../../../core/runtime/db_inbox_decisions.py#L348) |
| function | `park_decision_fence` | `(reserved, *, action, reason, error)` | Park uncertain/failed source outcomes in needs_reconcile; never fake success or replay. | [src](../../../core/runtime/db_inbox_decisions.py#L369) |
| function | `reconcile_pending_decisions` | `(owner)` | Park orphaned manual decision reservations without touching canonical prestart runs. | [src](../../../core/runtime/db_inbox_decisions.py#L397) |

## `core/runtime/db_inbox_source_lifecycle.py`
_Replayable source receipts on the canonical inbox occurrence, never a queue._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_read` | `(claim, run_id, event)` | — | [src](../../../core/runtime/db_inbox_source_lifecycle.py#L8) |
| function | `_ack` | `(post, event)` | — | [src](../../../core/runtime/db_inbox_source_lifecycle.py#L20) |
| function | `_failure` | `(claim, run_id, reason)` | — | [src](../../../core/runtime/db_inbox_source_lifecycle.py#L30) |
| function | `deliver` | `(claim, *, run_id, event)` | Callback is idempotent by exact claim/run/event; failed ack stays replayable. | [src](../../../core/runtime/db_inbox_source_lifecycle.py#L42) |
| function | `reconcile` | `(owner)` | Replay admitted receipts only; incomplete/rejected pre-start stays held. | [src](../../../core/runtime/db_inbox_source_lifecycle.py#L73) |

## `core/runtime/db_instrument.py`
_Persistens for central_instrument — selv-instrumenterings-motorens fund + scan-cache._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_tables` | `(conn)` | — | [src](../../../core/runtime/db_instrument.py#L20) |
| function | `get_file_hash` | `(file)` | Sidst-scannede indholds-hash for en fil (til incremental skip). Self-safe → None. | [src](../../../core/runtime/db_instrument.py#L54) |
| function | `set_file_hash` | `(file, content_hash, n_findings)` | — | [src](../../../core/runtime/db_instrument.py#L68) |
| function | `replace_file_findings` | `(file, findings)` | Erstat ALLE åbne fund for én fil (idempotent pr. scan). Bevarer status (fx 'dismissed') | [src](../../../core/runtime/db_instrument.py#L84) |
| function | `prune_missing_files` | `(existing)` | Slet fund for filer der ikke længere findes i træet. Returnerer antal ryddede filer. | [src](../../../core/runtime/db_instrument.py#L120) |
| function | `list_findings` | `(*, status=…, min_score=…, limit=…, exclude_signatures=…)` | Fund (højeste score først). Self-safe → []. | [src](../../../core/runtime/db_instrument.py#L155) |
| function | `set_finding_status` | `(signature, status)` | Sæt status på ét fund — lukker hagen. | [src](../../../core/runtime/db_instrument.py#L183) |
| function | `summary` | `()` | Hurtig optælling pr. severity + total (til observe/central_query). Self-safe. | [src](../../../core/runtime/db_instrument.py#L210) |

## `core/runtime/db_interlanguage_blind.py`
_DB layer for interlanguage validation blind-dommer UI._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_interlanguage_blind_trials_table` | `(conn)` | Idempotently create blind-trials tabel + index. | [src](../../../core/runtime/db_interlanguage_blind.py#L22) |
| function | `create_alpha_trial` | `(*, session_id, trial_index, expression_id, expression_text, true_peer_id, mode=…)` | Opret en α-trial (expression vist, brugeren skal vælge forfatter). | [src](../../../core/runtime/db_interlanguage_blind.py#L73) |
| function | `create_delta_trial` | `(*, session_id, trial_index, anchor_id, anchor_text, candidate_a_id, candidate_a_text, candidate_a_peer_id, candidate_b_id, candidate_b_text, candidate_b_peer_id, jp_position, mode=…)` | Opret en δ-trial (anchor + 2 candidates, pair-comparison). | [src](../../../core/runtime/db_interlanguage_blind.py#L106) |
| function | `submit_answer` | `(*, trial_id, user_answer)` | Gem Bjørn's svar + beregn correctness. | [src](../../../core/runtime/db_interlanguage_blind.py#L150) |
| function | `get_progress` | `(*, session_id)` | Returnér antal besvarede + total + accuracy per type. | [src](../../../core/runtime/db_interlanguage_blind.py#L196) |
| function | `get_next_unanswered` | `(*, session_id)` | Returnér næste ubevarede trial i sessions trial_index-orden, eller None hvis færdig. | [src](../../../core/runtime/db_interlanguage_blind.py#L221) |
| function | `store_free_text_observations` | `(*, session_id, text)` | Gem free-text noter ved slutningen af session. | [src](../../../core/runtime/db_interlanguage_blind.py#L237) |
| function | `get_confusion_matrix` | `(*, session_id)` | Confusion-matrix for α-trials: true_peer × user_answer counts. | [src](../../../core/runtime/db_interlanguage_blind.py#L257) |

## `core/runtime/db_lessons.py`
_`lessons` — the one store for what Jarvis learns from mistakes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/runtime/db_lessons.py#L62) |
| function | `signature_key` | `(signature)` | Lowercase, punctuation-free, stopword-free, first 12 tokens. | [src](../../../core/runtime/db_lessons.py#L66) |
| function | `ensure_lessons_table` | `(conn)` | — | [src](../../../core/runtime/db_lessons.py#L72) |
| function | `_row` | `(r)` | — | [src](../../../core/runtime/db_lessons.py#L95) |
| function | `_jaccard` | `(a, b)` | — | [src](../../../core/runtime/db_lessons.py#L105) |
| function | `_find_match` | `(conn, key)` | — | [src](../../../core/runtime/db_lessons.py#L112) |
| function | `upsert_lesson` | `(*, signature, lesson, source, user_words=…, jarvis_words=…, activate=…, now=…)` | Insert or reinforce a lesson. Returns the stored row plus ``outcome``: | [src](../../../core/runtime/db_lessons.py#L128) |
| function | `get_lesson` | `(lesson_id)` | — | [src](../../../core/runtime/db_lessons.py#L186) |
| function | `list_lessons` | `(*, status=…, limit=…, source=…)` | — | [src](../../../core/runtime/db_lessons.py#L193) |
| function | `count_lessons` | `(*, status=…)` | — | [src](../../../core/runtime/db_lessons.py#L213) |
| function | `find_similar_lessons` | `(text, *, limit=…, status=…)` | Active lessons most similar to ``text`` (BM25 over signature + lesson). | [src](../../../core/runtime/db_lessons.py#L223) |
| function | `record_repeat` | `(lesson_id, *, now=…)` | — | [src](../../../core/runtime/db_lessons.py#L250) |
| function | `retire_stale` | `(*, days=…, min_evidence=…, now=…)` | Retire proposed/active lessons with evidence < min_evidence, no repeat, | [src](../../../core/runtime/db_lessons.py#L263) |
| function | `set_lesson_status` | `(lesson_id, status)` | Saet en lektions status. Returnerer raekken bagefter, eller None. | [src](../../../core/runtime/db_lessons.py#L279) |

## `core/runtime/db_memory_suppressions.py`
_Undertrykkelse af erindringer — «don't mention this again»._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/runtime/db_memory_suppressions.py#L33) |
| function | `ensure_table` | `()` | Opret tabellen hvis den ikke findes. Idempotent. | [src](../../../core/runtime/db_memory_suppressions.py#L37) |
| function | `suppress` | `(*, user_id, emne, grund=…)` | Undertryk et emne for en bruger. Returnerer rækken som den blev skrevet. | [src](../../../core/runtime/db_memory_suppressions.py#L56) |
| function | `lift` | `(*, user_id, suppression_id)` | Ophæv en undertrykkelse. Rækken bevares med `lifted_at` sat. | [src](../../../core/runtime/db_memory_suppressions.py#L73) |
| function | `list_active` | `(*, user_id)` | Aktive undertrykkelser for brugeren, nyeste først. | [src](../../../core/runtime/db_memory_suppressions.py#L88) |
| function | `er_undertrykt` | `(*, user_id, tekst)` | Hvilke aktive undertrykkelser rammer `tekst`? Tom liste = ingen. | [src](../../../core/runtime/db_memory_suppressions.py#L103) |

## `core/runtime/db_private_brain.py`
_Private brain records — Jarvis' EGNE private lag (private-carry-erindringer med_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_private_brain_records_table` | `(conn)` | — | [src](../../../core/runtime/db_private_brain.py#L26) |
| function | `_private_brain_record_from_row` | `(row)` | — | [src](../../../core/runtime/db_private_brain.py#L97) |
| function | `_is_boilerplate_carry` | `(summary, detail)` | True hvis en record er ren skabelon uden informationsindhold ud over det der allerede | [src](../../../core/runtime/db_private_brain.py#L158) |
| function | `insert_private_brain_record` | `(*, record_id, record_type, layer, session_id, run_id, focus, summary, detail, source_signals, confidence, created_at, domain=…)` | — | [src](../../../core/runtime/db_private_brain.py#L179) |
| function | `list_private_brain_records` | `(*, limit=…, session_id=…, status=…, record_type=…, exclude_record_types=…)` | — | [src](../../../core/runtime/db_private_brain.py#L219) |
| function | `list_private_brain_records_older_than` | `(*, status, older_than_iso, limit=…, max_salience=…)` | Records i ``status`` med ``created_at < older_than_iso``, ÆLDSTE først. | [src](../../../core/runtime/db_private_brain.py#L257) |
| function | `search_private_brain_records` | `(query, *, limit=…, exclude_status=…)` | Tekst-søgning (LIKE) over HELE private_brain_records — focus/summary/detail. | [src](../../../core/runtime/db_private_brain.py#L291) |
| function | `update_private_brain_record_status` | `(record_id, *, status, updated_at)` | Lifecycle-overgang (active|settling|fading|released). Non-destruktiv. | [src](../../../core/runtime/db_private_brain.py#L338) |
| function | `get_private_brain_record` | `(record_id)` | — | [src](../../../core/runtime/db_private_brain.py#L355) |
| function | `update_private_brain_record_salience` | `(record_id, salience)` | Sæt salience (0.0–1.0) for en private-brain-record. | [src](../../../core/runtime/db_private_brain.py#L375) |
| function | `private_brain_salience_stats` | `()` | Henfaldet over HELE den aktive population — ikke over prompt-vinduet. | [src](../../../core/runtime/db_private_brain.py#L387) |
| function | `get_salient_private_brain_records` | `(threshold=…, limit=…)` | Aktive records med salience >= threshold, salience-sorteret. | [src](../../../core/runtime/db_private_brain.py#L431) |
| function | `decay_private_brain_records` | `(decay_rate=…, limit=…)` | Reducér salience på gamle aktive records. Returnerer antal opdaterede. | [src](../../../core/runtime/db_private_brain.py#L454) |
| function | `decay_private_brain_records_by_domain` | `(domain_decay_rates, default_rate=…, limit=…)` | Per-domæne salience-decay på aktive records. Returnerer {domæne: antal}. | [src](../../../core/runtime/db_private_brain.py#L475) |

## `core/runtime/db_private_notes.py`
_Persistence for the private/protected inner-layer note tables._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_private_notes_tables` | `(conn)` | — | [src](../../../core/runtime/db_private_notes.py#L15) |
| function | `_ensure_private_inner_note_columns` | `(conn)` | — | [src](../../../core/runtime/db_private_notes.py#L75) |
| function | `_ensure_enriched_columns` | `(conn)` | Add enriched column to private layer tables if missing. | [src](../../../core/runtime/db_private_notes.py#L91) |
| function | `record_private_inner_note` | `(*, note_id, source, run_id, work_id, status, note_kind, focus, uncertainty, identity_alignment, work_signal, private_summary, created_at)` | — | [src](../../../core/runtime/db_private_notes.py#L100) |
| function | `update_private_inner_note_enriched` | `(*, run_id, enriched_summary)` | Replace template summary with LLM-enriched text. | [src](../../../core/runtime/db_private_notes.py#L154) |
| function | `recent_private_inner_notes` | `(limit=…)` | — | [src](../../../core/runtime/db_private_notes.py#L171) |
| function | `record_private_growth_note` | `(*, record_id, source, run_id, work_id, learning_kind, lesson, mistake_signal, helpful_signal, identity_signal, confidence, created_at)` | — | [src](../../../core/runtime/db_private_notes.py#L213) |
| function | `update_private_growth_note_enriched` | `(*, run_id, enriched_lesson, enriched_helpful_signal)` | Replace template lesson and helpful_signal with LLM-enriched text. | [src](../../../core/runtime/db_private_notes.py#L264) |
| function | `recent_private_growth_notes` | `(limit=…)` | — | [src](../../../core/runtime/db_private_notes.py#L276) |
| function | `record_protected_inner_voice` | `(*, voice_id, source, run_id, work_id, mood_tone, self_position, current_concern, current_pull, voice_line, created_at)` | — | [src](../../../core/runtime/db_private_notes.py#L316) |
| function | `update_protected_inner_voice_enriched` | `(*, run_id, enriched_voice_line)` | Replace template voice_line with LLM-enriched text. | [src](../../../core/runtime/db_private_notes.py#L364) |
| function | `get_protected_inner_voice` | `(*, offset=…)` | Seneste beskyttede indre stemme. ``offset`` går et skridt længere tilbage. | [src](../../../core/runtime/db_private_notes.py#L374) |
| function | `list_recent_protected_inner_voices` | `(*, limit=…)` | — | [src](../../../core/runtime/db_private_notes.py#L416) |

## `core/runtime/db_private_signals.py`
_Persistence for the private inner-life signal tables._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_private_signals_tables` | `(conn)` | — | [src](../../../core/runtime/db_private_signals.py#L16) |
| function | `_ensure_private_retained_memory_record_columns` | `(conn)` | — | [src](../../../core/runtime/db_private_signals.py#L87) |
| function | `record_private_reflective_selection` | `(*, signal_id, source, run_id, work_id, selection_kind, reinforce, reconsider, fade, identity_relevance, confidence, created_at)` | — | [src](../../../core/runtime/db_private_signals.py#L101) |
| function | `recent_private_reflective_selections` | `(limit=…)` | — | [src](../../../core/runtime/db_private_signals.py#L152) |
| function | `record_private_development_state` | `(*, state_id, source, retained_pattern, preferred_direction, recurring_tension, identity_thread, confidence, created_at, updated_at)` | — | [src](../../../core/runtime/db_private_signals.py#L192) |
| function | `get_private_development_state` | `()` | — | [src](../../../core/runtime/db_private_signals.py#L237) |
| function | `get_private_reflective_selection` | `()` | — | [src](../../../core/runtime/db_private_signals.py#L271) |
| function | `record_private_temporal_promotion_signal` | `(*, signal_id, source, run_id, work_id, rhythm_state, rhythm_window, promotion_target, promotion_action, promotion_confidence, created_at)` | — | [src](../../../core/runtime/db_private_signals.py#L309) |
| function | `get_private_temporal_promotion_signal` | `()` | — | [src](../../../core/runtime/db_private_signals.py#L357) |
| function | `_norm_retained` | `(value)` | Normalisér til novelty-sammenligning: trim, lowercase, kollaps whitespace. | [src](../../../core/runtime/db_private_signals.py#L393) |
| function | `record_private_retained_memory_record` | `(*, record_id, source, run_id, work_id, retained_value, retained_kind, retention_scope, retention_horizon, confidence, created_at)` | — | [src](../../../core/runtime/db_private_signals.py#L398) |
| function | `update_private_retained_memory_record_enriched` | `(*, run_id, enriched_value)` | Replace template retained_value with LLM-enriched lesson text. | [src](../../../core/runtime/db_private_signals.py#L464) |
| function | `get_private_retained_memory_record` | `()` | — | [src](../../../core/runtime/db_private_signals.py#L476) |
| function | `recent_private_retained_memory_records` | `(limit=…)` | — | [src](../../../core/runtime/db_private_signals.py#L512) |

## `core/runtime/db_private_states.py`
_Persistence for the private self-model / mood / promotion-decision tables._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_private_states_tables` | `(conn)` | — | [src](../../../core/runtime/db_private_states.py#L14) |
| function | `record_private_self_model` | `(*, model_id, source, identity_focus, preferred_work_mode, recurring_tension, growth_direction, confidence, created_at, updated_at)` | — | [src](../../../core/runtime/db_private_states.py#L64) |
| function | `get_private_self_model` | `()` | — | [src](../../../core/runtime/db_private_states.py#L109) |
| function | `record_private_state` | `(*, state_id, source, frustration, fatigue, confidence, curiosity, created_at, updated_at)` | — | [src](../../../core/runtime/db_private_states.py#L143) |
| function | `get_private_state` | `()` | — | [src](../../../core/runtime/db_private_states.py#L185) |
| function | `record_private_promotion_decision` | `(*, decision_id, source, run_id, work_id, promotion_target, promotion_action, promotion_scope, confidence, created_at)` | — | [src](../../../core/runtime/db_private_states.py#L217) |
| function | `get_private_promotion_decision` | `()` | — | [src](../../../core/runtime/db_private_states.py#L262) |

## `core/runtime/db_routine_activation.py`
_Ventetilstand for en Routine-occurrence der endnu ikke må aktiveres._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_writer_connection` | `()` | Dedicated writer connection so nested pooled reads never roll back | [src](../../../core/runtime/db_routine_activation.py#L15) |
| function | `record_activation` | `(run_id, *, state, reason_code=…, execution_context=…, session_policy=…, now=…)` | Upsert tilstanden. ``since`` flytter sig kun når tilstand/grund skifter. | [src](../../../core/runtime/db_routine_activation.py#L30) |
| function | `get_activation` | `(run_id)` | — | [src](../../../core/runtime/db_routine_activation.py#L69) |
| function | `clear_activation` | `(run_id)` | — | [src](../../../core/runtime/db_routine_activation.py#L78) |

## `core/runtime/db_routine_booking.py`
_Atomic routine booking and definition creation, on the existing routine tables._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_id` | `(prefix)` | — | [src](../../../core/runtime/db_routine_booking.py#L16) |
| function | `_now` | `()` | — | [src](../../../core/runtime/db_routine_booking.py#L20) |
| function | `_json_bytes` | `(value)` | — | [src](../../../core/runtime/db_routine_booking.py#L24) |
| function | `_definition_snapshot` | `(values)` | — | [src](../../../core/runtime/db_routine_booking.py#L28) |
| function | `_routine_values` | `(row, decrypt_for=…)` | — | [src](../../../core/runtime/db_routine_booking.py#L32) |
| function | `_insert_routine` | `(conn, *, owner_user_id, access_scope, name, instruction, capability_scope, trigger_kind, trigger_config, permission_policy, delivery_policy, inbox_policy, retention_policy, failure_policy, created_by=…, status=…, workspace_name=…, workspace_kind=…, workspace_root=…, jarvis_restart_allowed=…, routine_id=…)` | — | [src](../../../core/runtime/db_routine_booking.py#L36) |
| function | `create_routine` | `(**values)` | — | [src](../../../core/runtime/db_routine_booking.py#L94) |
| class | `BookingConflict` | `` | The owner already used this booking identity for a different payload. | [src](../../../core/runtime/db_routine_booking.py#L100) |
| function | `create_booked_routine` | `(*, owner_user_id, booking_key, booking_payload_hash, values, prepare_home)` | — | [src](../../../core/runtime/db_routine_booking.py#L104) |
| function | `mark_booking_projected` | `(routine_id, *, owner_user_id, booking_key, booking_payload_hash)` | Clear only the acknowledged booking's repair marker, never another owner's. | [src](../../../core/runtime/db_routine_booking.py#L133) |

## `core/runtime/db_routine_delivery.py`
_Durable routine delivery and lease transitions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `create_delivery` | `(*, run_id, channel, payload=…)` | — | [src](../../../core/runtime/db_routine_delivery.py#L7) |
| function | `claim_delivery_for_run` | `(run_id, *, holder)` | — | [src](../../../core/runtime/db_routine_delivery.py#L34) |
| function | `claim_next_delivery` | `(*, holder)` | Claim the oldest due outbox item across all Routine runs. | [src](../../../core/runtime/db_routine_delivery.py#L77) |
| function | `settle_delivery` | `(delivery_id, *, holder, outcome, next_attempt_at=…, receipt=…)` | — | [src](../../../core/runtime/db_routine_delivery.py#L102) |

## `core/runtime/db_routine_health.py`
_Routine execution health counters._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `update_execution_failure_count` | `(routine_id, *, success)` | — | [src](../../../core/runtime/db_routine_health.py#L5) |
| function | `get_execution_failure_count` | `(routine_id)` | — | [src](../../../core/runtime/db_routine_health.py#L26) |

## `core/runtime/db_routine_inbox.py`
_Atomic inbox admission & settlement repository helpers for Routines._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_writer_connection` | `()` | Dedicated writer connection separate from the thread-local reader pool. | [src](../../../core/runtime/db_routine_inbox.py#L21) |
| function | `_run_values` | `(row, *, decrypt_for=…)` | — | [src](../../../core/runtime/db_routine_inbox.py#L28) |
| function | `_open_json_readonly` | `(owner_user_id, blob, *, key)` | — | [src](../../../core/runtime/db_routine_inbox.py#L43) |
| function | `_routine_values_readonly` | `(row, *, decrypt_for=…, conn=…, key=…)` | — | [src](../../../core/runtime/db_routine_inbox.py#L49) |
| function | `_run_values_readonly` | `(row, *, decrypt_for=…, conn=…, key=…)` | — | [src](../../../core/runtime/db_routine_inbox.py#L79) |
| function | `_routine_fp` | `(row)` | — | [src](../../../core/runtime/db_routine_inbox.py#L103) |
| function | `_run_fp` | `(row)` | — | [src](../../../core/runtime/db_routine_inbox.py#L117) |
| function | `_read_raw_pair` | `(routine_id, run_id)` | — | [src](../../../core/runtime/db_routine_inbox.py#L129) |
| function | `read_routine_readonly` | `(routine_id, *, decrypt_for=…)` | Pure SELECT read of one routine; never runs DDL, creates keys, or writes. | [src](../../../core/runtime/db_routine_inbox.py#L148) |
| function | `read_run_readonly` | `(run_id)` | Pure SELECT read of one routine_runs row; never runs DDL or writes. | [src](../../../core/runtime/db_routine_inbox.py#L166) |
| function | `read_run_for_routine_readonly` | `(routine_id, run_id, owner_user_id)` | Pure SELECT read of one routine_runs row verified to belong to (routine_id, owner). | [src](../../../core/runtime/db_routine_inbox.py#L180) |
| function | `run_exists_for_routine_readonly` | `(routine_id, run_id, owner_user_id)` | Pure SELECT check that a durable run belongs to (routine_id, owner). | [src](../../../core/runtime/db_routine_inbox.py#L197) |
| function | `read_run_by_visible_run_id_readonly` | `(visible_run_id)` | Pure SELECT lookup of a routine_runs row strictly by exact visible_run_id. | [src](../../../core/runtime/db_routine_inbox.py#L202) |
| function | `find_inbox_post_by_visible_run_id_readonly` | `(visible_run_id)` | Pure SELECT lookup of an inbox_items row strictly by exact admitted_run_id. | [src](../../../core/runtime/db_routine_inbox.py#L219) |
| function | `has_failed_delivery_readonly` | `(run_id)` | Pure SELECT check for a durable failed delivery on routine_deliveries. | [src](../../../core/runtime/db_routine_inbox.py#L238) |
| function | `bind_notify_inbox_item` | `(*, owner_user_id, kilde_id, authority, payload_text)` | Atomically attach verified notify-only SourceAuthority to one routine_event row. | [src](../../../core/runtime/db_routine_inbox.py#L253) |
| function | `record_fenced_tool_effect_started` | `(*, run_id, routine_id, owner_user_id, session_id, visible_run_id, routine_version, call_id, tool_name, expected_generation, holder, claim_token, claim_epoch, binding_version, expected_binding, validate_live, now=…)` | Atomically validate live routine/version/mandate/claim and insert 'dispatching' effect. | [src](../../../core/runtime/db_routine_inbox.py#L310) |
| function | `settle_fenced_tool_effect` | `(*, run_id, call_id, expected_generation, holder, visible_run_id, succeeded, now=…)` | Atomically settle a dispatching tool effect on a dedicated writer connection. | [src](../../../core/runtime/db_routine_inbox.py#L397) |
| function | `read_routine_and_run_readonly` | `(routine_id, run_id, *, decrypt_for=…)` | Pure SELECT read for resolvers; never runs DDL, creates keys, or writes. | [src](../../../core/runtime/db_routine_inbox.py#L445) |
| function | `has_run_event_readonly` | `(run_id, event_id)` | Pure SELECT existence check on routine_run_events. | [src](../../../core/runtime/db_routine_inbox.py#L484) |
| function | `find_inbox_post_readonly` | `(owner_user_id, kilde_id)` | Pure SELECT lookup on inbox_items without schema DDL or writer locks. | [src](../../../core/runtime/db_routine_inbox.py#L499) |
| function | `_verify_canonical_inbox_row` | `(conn, *, owner_user_id, routine_id, run_id, session_id, visible_run_id, claim_token, claim_epoch, binding_version, expected_binding, allowed_states, require_open=…, require_accepted_ack=…, expected_grund=…)` | Verify the current canonical inbox_items row under the active writer TX. | [src](../../../core/runtime/db_routine_inbox.py#L516) |
| function | `_write_accept_activation` | `(conn, run_id, now_str)` | — | [src](../../../core/runtime/db_routine_inbox.py#L574) |
| function | `accept_inbox_run` | `(run_id, *, routine_id, owner_user_id, session_id, visible_run_id, holder, claim_token, claim_epoch, binding_version, expected_binding, receipt_event_id, receipt_payload, validate_snapshot, validate_live, lease_seconds=…, now=…)` | Atomically verify canonical inbox accepting state + bind lease/session/visible/event/activation. | [src](../../../core/runtime/db_routine_inbox.py#L590) |
| function | `settle_inbox_run` | `(run_id, *, routine_id, owner_user_id, session_id, visible_run_id, holder, claim_token, claim_epoch, binding_version, expected_binding, expected_grund, outcome, diagnostic_code, booking_revision, receipt_event_id, delivery_id, now=…)` | Atomically settle an inbox-admitted routine run fenced by canonical inbox_items. | [src](../../../core/runtime/db_routine_inbox.py#L735) |

