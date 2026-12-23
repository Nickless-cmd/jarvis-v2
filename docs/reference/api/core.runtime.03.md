# `core.runtime.03` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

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

## `core/runtime/db_routine_migration.py`
_Private quarantine and migrated-source lookups._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `put_quarantine` | `(*, source_kind, source_id_hash, source_reference, classifier_evidence, reason_code, sealed_for=…)` | — | [src](../../../core/runtime/db_routine_migration.py#L7) |
| function | `get_legacy_routine_id` | `(*, source_kind, source_id)` | — | [src](../../../core/runtime/db_routine_migration.py#L33) |
| function | `hidden_migrated_source_ids` | `(*, source_kind, source_ids)` | Return only legacy rows covered by applied migration artifacts. | [src](../../../core/runtime/db_routine_migration.py#L43) |

## `core/runtime/db_routine_park.py`
_Park routine occurrences with uncertain tool effects; never settle them._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_writer` | `()` | — | [src](../../../core/runtime/db_routine_park.py#L8) |
| function | `has_uncertain_effects` | `(conn, run_id)` | — | [src](../../../core/runtime/db_routine_park.py#L14) |
| function | `park_uncertain_effects` | `(conn, run_id, *, now=…)` | Caller owns the writer TX. True when uncertain effects exist (run diagnosed, not settled). | [src](../../../core/runtime/db_routine_park.py#L27) |
| function | `is_parked_diagnostic` | `(code)` | True when a routine_runs diagnostic indicates an already-parked occurrence. | [src](../../../core/runtime/db_routine_park.py#L43) |
| function | `park_routine_run_for_visible` | `(visible_run_id, reason)` | — | [src](../../../core/runtime/db_routine_park.py#L51) |
| function | `park_visible_run_interrupted` | `(visible_run_id)` | Mark an existing running visible_runs row interrupted so reconcile never renews forever. | [src](../../../core/runtime/db_routine_park.py#L64) |
| function | `record_unledgered_effect_unknown` | `(*, run_id, call_id, tool_name, owner_user_id, lease_generation, now=…)` | — | [src](../../../core/runtime/db_routine_park.py#L89) |

## `core/runtime/db_routine_preferences.py`
_Owner-scoped routine inbox preferences._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `set_inbox_preference` | `(owner_user_id, *, routine_id=…, policy)` | — | [src](../../../core/runtime/db_routine_preferences.py#L6) |
| function | `get_inbox_preference` | `(owner_user_id, *, routine_id=…)` | — | [src](../../../core/runtime/db_routine_preferences.py#L25) |

## `core/runtime/db_routine_reconciliation.py`
_Reconcile leased routine runs with their visible execution._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_visible_run_status` | `(visible_run_id)` | Status paa det visible run et rutine-run blev bundet til — eller "". | [src](../../../core/runtime/db_routine_reconciliation.py#L8) |
| function | `_settle_from_visible` | `(row, *, visible, now)` | Afregn et rutine-run ud fra det visible runs terminale status. | [src](../../../core/runtime/db_routine_reconciliation.py#L26) |
| function | `bind_session` | `(run_id, *, session_id, holder=…, expected_generation=…)` | Write-once session bind; inbox-leased runs require atomic accept_inbox_run. | [src](../../../core/runtime/db_routine_reconciliation.py#L57) |
| function | `bind_visible_run` | `(run_id, *, visible_run_id, session_id=…, holder=…, expected_generation=…)` | Write-once visible_run bind; inbox-leased runs require atomic accept_inbox_run. | [src](../../../core/runtime/db_routine_reconciliation.py#L80) |
| function | `_writer_connection` | `()` | Dedicated writer connection so nested pooled reads never rollback BEGIN IMMEDIATE. | [src](../../../core/runtime/db_routine_reconciliation.py#L107) |
| function | `reconcile_expired_runs` | `(*, now)` | — | [src](../../../core/runtime/db_routine_reconciliation.py#L114) |

## `core/runtime/db_routine_schema.py`
_SQLite schema for owner-scoped routine state._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_tables` | `(conn)` | — | [src](../../../core/runtime/db_routine_schema.py#L7) |

## `core/runtime/db_routines.py`
_SQLite repository for first-class, owner-scoped Routines._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sql_values` | `(values)` | — | [src](../../../core/runtime/db_routines.py#L32) |
| function | `_now` | `()` | — | [src](../../../core/runtime/db_routines.py#L36) |
| function | `_id` | `(prefix)` | — | [src](../../../core/runtime/db_routines.py#L40) |
| function | `_json_bytes` | `(value)` | — | [src](../../../core/runtime/db_routines.py#L44) |
| function | `_open_json` | `(owner_user_id, blob)` | — | [src](../../../core/runtime/db_routines.py#L48) |
| function | `_definition_snapshot` | `(values)` | — | [src](../../../core/runtime/db_routines.py#L55) |
| function | `_routine_values` | `(row, decrypt_for=…)` | — | [src](../../../core/runtime/db_routines.py#L75) |
| function | `get_routine` | `(routine_id, *, decrypt_for=…)` | — | [src](../../../core/runtime/db_routines.py#L101) |
| function | `clear_list_cache` | `()` | — | [src](../../../core/runtime/db_routines.py#L114) |
| function | `list_routines` | `(*, owner_user_id, include_deleted=…, include_legacy_history=…, decrypt_for=…)` | — | [src](../../../core/runtime/db_routines.py#L119) |
| function | `routine_has_legacy_link` | `(routine_id)` | Har rutinen en oprindelig (legacy) kilde der selv styrer dens tidsplan? | [src](../../../core/runtime/db_routines.py#L165) |
| function | `list_schedulable_routines` | `()` | Alle AKTIVE rutiner med en tids-trigger — på tværs af ALLE ejere. | [src](../../../core/runtime/db_routines.py#L183) |
| function | `_dedicated_connect` | `()` | — | [src](../../../core/runtime/db_routines.py#L206) |
| function | `transition_routine` | `(routine_id, *, to_status, expected_version=…, expected_status=…, mutation_guard=…)` | — | [src](../../../core/runtime/db_routines.py#L211) |
| function | `update_routine_definition` | `(routine_id, *, expected_version, changes, reactivate=…, expected_status=…, mutation_guard=…)` | Atomically write a new immutable definition version. | [src](../../../core/runtime/db_routines.py#L258) |
| function | `transfer_ownership` | `(routine_id, *, to_owner_user_id)` | Move a Routine and its entire history to another owner. | [src](../../../core/runtime/db_routines.py#L366) |
| function | `stop_routine` | `(routine_id, *, expected_version=…)` | Stop a definition and revoke/cancel all unfinished work atomically. | [src](../../../core/runtime/db_routines.py#L491) |
| function | `create_run` | `(*, routine_id, idempotency_key, trigger_source=…, execution_context=…)` | — | [src](../../../core/runtime/db_routines.py#L526) |
| function | `get_run` | `(run_id, *, decrypt_for=…)` | — | [src](../../../core/runtime/db_routines.py#L571) |
| function | `list_runs` | `(routine_id, *, decrypt_for=…)` | Rutinens kørsler, ældste først. | [src](../../../core/runtime/db_routines.py#L591) |
| function | `cancel_run` | `(run_id)` | — | [src](../../../core/runtime/db_routines.py#L629) |
| function | `list_stopped_routines` | `(*, before)` | — | [src](../../../core/runtime/db_routines.py#L650) |
| function | `delete_routine_content` | `(routine_id, *, reason_code=…)` | Erase all private material and retain only a content-free audit tombstone. | [src](../../../core/runtime/db_routines.py#L660) |
| function | `read_run_events` | `(run_id, *, decrypt_for=…)` | — | [src](../../../core/runtime/db_routines.py#L704) |
| function | `claim_run` | `(run_id, *, holder, now=…, lease_seconds=…)` | — | [src](../../../core/runtime/db_routines.py#L720) |
| function | `renew_run_lease` | `(run_id, *, holder, expected_generation, now=…, lease_seconds=…)` | — | [src](../../../core/runtime/db_routines.py#L750) |
| function | `release_run_claim` | `(run_id, *, holder, expected_generation)` | Return an unstarted dispatch to the queue without changing occurrence identity. | [src](../../../core/runtime/db_routines.py#L768) |
| function | `reclaim_run` | `(run_id, *, expected_generation, holder, now=…, lease_seconds=…)` | — | [src](../../../core/runtime/db_routines.py#L787) |
| function | `assert_current_run_lease` | `(run_id, *, expected_generation, holder=…, now=…)` | — | [src](../../../core/runtime/db_routines.py#L806) |
| function | `list_active_runs` | `(*, owner_user_id, limit=…)` | Kørsler der er i gang LIGE NU for én ejer — på tværs af alle rutiner. | [src](../../../core/runtime/db_routines.py#L826) |
| function | `list_origin_sessions` | `(origin, *, limit=…)` | De autonome sessioner for én oprindelse, nyeste først. | [src](../../../core/runtime/db_routines.py#L866) |
| function | `next_queued_run` | `(exclude=…)` | Den aeldste koersel der ikke er sat til side i denne tick. | [src](../../../core/runtime/db_routines.py#L892) |
| function | `record_tool_effect_started` | `(*, run_id, call_id, tool_name, expected_generation, holder=…, now=…)` | — | [src](../../../core/runtime/db_routines.py#L925) |
| function | `settle_tool_effect` | `(*, run_id, call_id, expected_generation, succeeded, holder=…, now=…)` | — | [src](../../../core/runtime/db_routines.py#L966) |
| function | `list_open_tool_effects` | `(run_id)` | — | [src](../../../core/runtime/db_routines.py#L1008) |
| function | `append_run_event` | `(*, run_id, kind, payload, terminal=…, event_id=…, expected_generation=…)` | — | [src](../../../core/runtime/db_routines.py#L1056) |
| function | `transition_run` | `(run_id, *, to_status, expected_generation=…, result=…, diagnostic_code=…)` | — | [src](../../../core/runtime/db_routines.py#L1089) |
| function | `complete_run_success` | `(run_id, *, expected_generation, result, delivery_channel, transcript=…)` | Atomically persist success, its terminal event, and private outbox row. | [src](../../../core/runtime/db_routines.py#L1118) |
| function | `count_runs` | `(routine_id)` | — | [src](../../../core/runtime/db_routines.py#L1207) |
| function | `run_exists_for_trigger` | `(*, routine_id, idempotency_key)` | — | [src](../../../core/runtime/db_routines.py#L1223) |

## `core/runtime/db_run_alias.py`
_Wrapper- og indre run-id for samme tur — den eksisterende relation, gjort varig._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure` | `(conn)` | — | [src](../../../core/runtime/db_run_alias.py#L85) |
| function | `gem_alias` | `(wrapper_run_id, inner_run_id)` | Gem parret. Returnerer True hvis wrapperen peger på ``inner_run_id``. | [src](../../../core/runtime/db_run_alias.py#L117) |
| function | `indre_for` | `(wrapper_run_id)` | Det indre id for en wrapper — tom streng når parret ikke kendes. | [src](../../../core/runtime/db_run_alias.py#L181) |
| function | `wrapper_for` | `(inner_run_id)` | Alle wrapper-id'er der peger på dette indre run — nyeste først. | [src](../../../core/runtime/db_run_alias.py#L199) |
| function | `konflikter` | `(*, limit=…)` | Registrerede kontraktbrud — MED målingens udfald skilt ud. | [src](../../../core/runtime/db_run_alias.py#L223) |
| function | `seneste` | `(*, limit=…)` | De nyeste par, nyeste først. | [src](../../../core/runtime/db_run_alias.py#L274) |

## `core/runtime/db_runtime_browser.py`
_Persistence for the `runtime_browser_bodies` table — Jarvis' browser bodies._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_runtime_browser_tables` | `(conn)` | — | [src](../../../core/runtime/db_runtime_browser.py#L13) |
| function | `get_runtime_browser_body` | `(body_id)` | — | [src](../../../core/runtime/db_runtime_browser.py#L41) |
| function | `upsert_runtime_browser_body` | `(*, body_id, profile_name, status, active_task_id=…, active_flow_id=…, focused_tab_id=…, tabs_json=…, last_url=…, last_title=…, summary=…, created_at, updated_at)` | — | [src](../../../core/runtime/db_runtime_browser.py#L82) |
| function | `list_runtime_browser_bodies` | `(limit=…)` | — | [src](../../../core/runtime/db_runtime_browser.py#L149) |

## `core/runtime/db_runtime_chronicle.py`
_Persistence for Jarvis' runtime chronicle-consolidation signal cluster._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_runtime_consolidation_target_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_chronicle.py#L23) |
| function | `_ensure_runtime_chronicle_consolidation_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_chronicle.py#L64) |
| function | `_ensure_runtime_chronicle_consolidation_brief_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_chronicle.py#L107) |
| function | `_ensure_runtime_chronicle_consolidation_proposal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_chronicle.py#L150) |
| function | `_runtime_consolidation_target_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_chronicle.py#L193) |
| function | `_runtime_chronicle_consolidation_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_chronicle.py#L219) |
| function | `_runtime_chronicle_consolidation_brief_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_chronicle.py#L245) |
| function | `_runtime_chronicle_consolidation_proposal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_chronicle.py#L271) |
| function | `upsert_runtime_consolidation_target_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Insert or merge a consolidation-target signal keyed on ``signal_id``. | [src](../../../core/runtime/db_runtime_chronicle.py#L297) |
| function | `list_runtime_consolidation_target_signals` | `(*, status=…, limit=…)` | Return consolidation-target signals newest-first as row dicts. | [src](../../../core/runtime/db_runtime_chronicle.py#L369) |
| function | `get_runtime_consolidation_target_signal` | `(signal_id)` | Return the consolidation-target signal row dict for ``signal_id``, or None if absent. | [src](../../../core/runtime/db_runtime_chronicle.py#L419) |
| function | `update_runtime_consolidation_target_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Set status/status_reason/updated_at on a consolidation-target signal. | [src](../../../core/runtime/db_runtime_chronicle.py#L456) |
| function | `supersede_runtime_consolidation_target_signals_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Mark all live consolidation-target signals in a domain as 'superseded'. | [src](../../../core/runtime/db_runtime_chronicle.py#L492) |
| function | `upsert_runtime_chronicle_consolidation_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Insert or merge a chronicle-consolidation signal keyed on ``signal_id``. | [src](../../../core/runtime/db_runtime_chronicle.py#L528) |
| function | `list_runtime_chronicle_consolidation_signals` | `(*, status=…, limit=…)` | Return chronicle-consolidation signals newest-first as row dicts. | [src](../../../core/runtime/db_runtime_chronicle.py#L599) |
| function | `get_runtime_chronicle_consolidation_signal` | `(signal_id)` | Return the chronicle-consolidation signal row dict for ``signal_id``, or None if absent. | [src](../../../core/runtime/db_runtime_chronicle.py#L649) |
| function | `update_runtime_chronicle_consolidation_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Set status/status_reason/updated_at on a chronicle-consolidation signal. | [src](../../../core/runtime/db_runtime_chronicle.py#L688) |
| function | `supersede_runtime_chronicle_consolidation_signals_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Mark all live chronicle-consolidation signals in a domain as 'superseded'. | [src](../../../core/runtime/db_runtime_chronicle.py#L724) |
| function | `upsert_runtime_chronicle_consolidation_brief` | `(*, brief_id, brief_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Insert or merge a chronicle-consolidation brief keyed on ``brief_id``. | [src](../../../core/runtime/db_runtime_chronicle.py#L760) |
| function | `list_runtime_chronicle_consolidation_briefs` | `(*, status=…, limit=…)` | Return chronicle-consolidation briefs newest-first as row dicts. | [src](../../../core/runtime/db_runtime_chronicle.py#L842) |
| function | `get_runtime_chronicle_consolidation_brief` | `(brief_id)` | Return the chronicle-consolidation brief row dict for ``brief_id``, or None if absent. | [src](../../../core/runtime/db_runtime_chronicle.py#L892) |
| function | `update_runtime_chronicle_consolidation_brief_status` | `(brief_id, *, status, updated_at, status_reason=…)` | Set status/status_reason/updated_at on a chronicle-consolidation brief. | [src](../../../core/runtime/db_runtime_chronicle.py#L931) |
| function | `supersede_runtime_chronicle_consolidation_briefs_for_domain` | `(*, domain_key, exclude_brief_id, updated_at, status_reason)` | Mark all live chronicle-consolidation briefs in a domain as 'superseded'. | [src](../../../core/runtime/db_runtime_chronicle.py#L967) |
| function | `upsert_runtime_chronicle_consolidation_proposal` | `(*, proposal_id, proposal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Insert or merge a chronicle-consolidation proposal keyed on ``proposal_id``. | [src](../../../core/runtime/db_runtime_chronicle.py#L1003) |
| function | `list_runtime_chronicle_consolidation_proposals` | `(*, status=…, limit=…)` | Return chronicle-consolidation proposals newest-first as row dicts. | [src](../../../core/runtime/db_runtime_chronicle.py#L1074) |
| function | `get_runtime_chronicle_consolidation_proposal` | `(proposal_id)` | Return the chronicle-consolidation proposal row dict for ``proposal_id``, or None if absent. | [src](../../../core/runtime/db_runtime_chronicle.py#L1124) |
| function | `update_runtime_chronicle_consolidation_proposal_status` | `(proposal_id, *, status, updated_at, status_reason=…)` | Set status/status_reason/updated_at on a chronicle-consolidation proposal. | [src](../../../core/runtime/db_runtime_chronicle.py#L1163) |
| function | `supersede_runtime_chronicle_consolidation_proposals_for_domain` | `(*, domain_key, exclude_proposal_id, updated_at, status_reason)` | Mark all live chronicle-consolidation proposals in a domain as 'superseded'. | [src](../../../core/runtime/db_runtime_chronicle.py#L1199) |

## `core/runtime/db_runtime_cognition_signals.py`
_Persistence for Jarvis' runtime cognition-* signal cluster._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `upsert_runtime_reflective_critic` | `(*, critic_id, critic_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a runtime reflective-critic row keyed by ``canonical_key``. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L32) |
| function | `list_runtime_reflective_critics` | `(*, status=…, limit=…)` | Return reflective-critic rows (dicts), newest first, optionally filtered by status. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L254) |
| function | `get_runtime_reflective_critic` | `(critic_id)` | Return the reflective-critic row for ``critic_id`` as a dict, or None if absent. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L304) |
| function | `update_runtime_reflective_critic_status` | `(critic_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one reflective critic. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L342) |
| function | `supersede_runtime_reflective_critics` | `(*, critic_type, exclude_critic_id, updated_at, status_reason)` | Mark all active/stale critics of ``critic_type`` (except ``exclude_critic_id``) superseded. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L380) |
| function | `upsert_runtime_awareness_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a runtime awareness-signal row keyed by ``canonical_key``. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L415) |
| function | `list_runtime_awareness_signals` | `(*, status=…, limit=…)` | Return awareness-signal rows (dicts), newest first, optionally filtered by status. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L631) |
| function | `get_runtime_awareness_signal` | `(signal_id)` | Return the awareness-signal row for ``signal_id`` as a dict, or None if absent. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L681) |
| function | `update_runtime_awareness_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one awareness signal. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L719) |
| function | `supersede_runtime_awareness_signals` | `(*, signal_type, exclude_signal_id, updated_at, status_reason)` | Mark all live awareness signals of ``signal_type`` (except ``exclude_signal_id``) superseded. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L757) |
| function | `upsert_runtime_reflection_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a runtime reflection-signal row via the shared _upsert_signal helper. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L793) |
| function | `list_runtime_reflection_signals` | `(*, status=…, limit=…)` | Return reflection-signal rows (dicts), newest first, optionally filtered by status. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L865) |
| function | `get_runtime_reflection_signal` | `(signal_id)` | Return the reflection-signal row for ``signal_id`` as a dict, or None if absent. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L915) |
| function | `update_runtime_reflection_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one reflection signal. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L953) |
| function | `supersede_runtime_reflection_signals_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Mark active reflection signals for a domain (except one) superseded. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L991) |
| function | `upsert_runtime_witness_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a runtime witness-signal row via the shared _upsert_signal helper. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1028) |
| function | `list_runtime_witness_signals` | `(*, status=…, limit=…)` | Return witness-signal rows (dicts), newest first, optionally filtered by status. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1099) |
| function | `get_runtime_witness_signal` | `(signal_id)` | Return the witness-signal row for ``signal_id`` as a dict, or None if absent. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1149) |
| function | `update_runtime_witness_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one witness signal. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1187) |
| function | `supersede_runtime_witness_signals_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Mark fresh/carried/fading witness signals for a domain (except one) superseded. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1225) |
| function | `upsert_runtime_internal_opposition_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a runtime internal-opposition-signal row via _upsert_signal. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1261) |
| function | `list_runtime_internal_opposition_signals` | `(*, status=…, limit=…)` | Return internal-opposition-signal rows (dicts), newest first, optionally by status. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1332) |
| function | `get_runtime_internal_opposition_signal` | `(signal_id)` | Return the internal-opposition-signal row for ``signal_id`` as a dict, or None if absent. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1382) |
| function | `update_runtime_internal_opposition_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one internal-opposition signal. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1420) |
| function | `supersede_runtime_internal_opposition_signals_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Mark active/softening/stale internal-opposition signals for a domain (except one) superseded. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1458) |
| function | `upsert_runtime_meaning_significance_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Insert or merge a runtime meaning-significance-signal row via _upsert_signal. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1494) |
| function | `list_runtime_meaning_significance_signals` | `(*, status=…, limit=…)` | Return meaning-significance-signal rows (dicts), newest first, optionally by status. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1565) |
| function | `get_runtime_meaning_significance_signal` | `(signal_id)` | Return the meaning-significance-signal row for ``signal_id`` as a dict, or None if absent. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1615) |
| function | `update_runtime_meaning_significance_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one meaning-significance signal. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1653) |
| function | `supersede_runtime_meaning_significance_signals_for_focus` | `(*, focus_key, exclude_signal_id, updated_at, status_reason)` | Mark active/softening/stale meaning-significance signals for a focus (except one) superseded. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1691) |
| function | `upsert_runtime_metabolism_state_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Insert or merge a runtime metabolism-state-signal row via _upsert_signal. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1727) |
| function | `list_runtime_metabolism_state_signals` | `(*, status=…, limit=…)` | Return metabolism-state-signal rows (dicts), newest first, optionally by status. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1798) |
| function | `get_runtime_metabolism_state_signal` | `(signal_id)` | Return the metabolism-state-signal row for ``signal_id`` as a dict, or None if absent. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1848) |
| function | `update_runtime_metabolism_state_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one metabolism-state signal. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1886) |
| function | `supersede_runtime_metabolism_state_signals_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Mark active/softening/stale metabolism-state signals for a domain (except one) superseded. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1924) |
| function | `upsert_runtime_executive_contradiction_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Insert or merge a runtime executive-contradiction-signal row via _upsert_signal. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L1960) |
| function | `list_runtime_executive_contradiction_signals` | `(*, status=…, limit=…)` | Return executive-contradiction-signal rows (dicts), newest first, optionally by status. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2031) |
| function | `get_runtime_executive_contradiction_signal` | `(signal_id)` | Return the executive-contradiction-signal row for ``signal_id`` as a dict, or None if absent. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2081) |
| function | `update_runtime_executive_contradiction_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one executive-contradiction signal. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2121) |
| function | `supersede_runtime_executive_contradiction_signals_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Mark active/softening/stale executive-contradiction signals for a domain (except one) superseded. | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2159) |
| function | `_ensure_runtime_reflective_critic_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2195) |
| function | `_ensure_runtime_awareness_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2237) |
| function | `_ensure_runtime_reflection_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2279) |
| function | `_ensure_runtime_witness_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2321) |
| function | `_ensure_runtime_internal_opposition_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2363) |
| function | `_ensure_runtime_meaning_significance_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2405) |
| function | `_ensure_runtime_metabolism_state_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2447) |
| function | `_ensure_runtime_executive_contradiction_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2489) |
| function | `_runtime_meaning_significance_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2533) |
| function | `_runtime_metabolism_state_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2560) |
| function | `_runtime_executive_contradiction_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2585) |
| function | `_runtime_reflective_critic_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2612) |
| function | `_runtime_awareness_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2637) |
| function | `_runtime_reflection_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2662) |
| function | `_runtime_witness_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2687) |
| function | `_runtime_internal_opposition_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_cognition_signals.py#L2712) |

## `core/runtime/db_runtime_diary.py`
_Persistence for the runtime diary-synthesis signal cluster._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `list_runtime_diary_synthesis_signals` | `(*, status=…, limit=…)` | — | [src](../../../core/runtime/db_runtime_diary.py#L16) |
| function | `get_diary_synthesis_signal` | `(signal_id)` | — | [src](../../../core/runtime/db_runtime_diary.py#L61) |
| function | `update_diary_synthesis_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | — | [src](../../../core/runtime/db_runtime_diary.py#L97) |
| function | `supersede_diary_synthesis_signals_for_focus` | `(*, focus_key, exclude_signal_id, updated_at, status_reason)` | — | [src](../../../core/runtime/db_runtime_diary.py#L131) |
| function | `upsert_diary_synthesis_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | — | [src](../../../core/runtime/db_runtime_diary.py#L161) |
| function | `_runtime_diary_synthesis_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_diary.py#L324) |
| function | `_ensure_runtime_diary_synthesis_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_diary.py#L350) |

## `core/runtime/db_runtime_dream.py`
_Persistence for Jarvis' runtime dream signal cluster._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_runtime_dream_hypothesis_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_dream.py#L22) |
| function | `_ensure_runtime_dream_adoption_candidate_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_dream.py#L64) |
| function | `_ensure_runtime_dream_influence_proposal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_dream.py#L106) |
| function | `_runtime_dream_hypothesis_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_dream.py#L148) |
| function | `_runtime_dream_adoption_candidate_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_dream.py#L172) |
| function | `_runtime_dream_influence_proposal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_dream.py#L196) |
| function | `upsert_runtime_dream_hypothesis_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a dream hypothesis signal into runtime_dream_hypothesis_signals. | [src](../../../core/runtime/db_runtime_dream.py#L220) |
| function | `list_runtime_dream_hypothesis_signals` | `(*, status=…, limit=…)` | Return dream hypothesis signals as row dicts, newest first. | [src](../../../core/runtime/db_runtime_dream.py#L291) |
| function | `get_runtime_dream_hypothesis_signal` | `(signal_id)` | Return the dream hypothesis signal with this signal_id as a row dict, or None if absent. | [src](../../../core/runtime/db_runtime_dream.py#L349) |
| function | `update_runtime_dream_hypothesis_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at of one dream hypothesis signal. | [src](../../../core/runtime/db_runtime_dream.py#L386) |
| function | `supersede_runtime_dream_hypothesis_signals_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Mark all still-live dream hypothesis signals for a domain as 'superseded'. | [src](../../../core/runtime/db_runtime_dream.py#L423) |
| function | `upsert_runtime_dream_adoption_candidate` | `(*, candidate_id, candidate_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a dream adoption candidate into runtime_dream_adoption_candidates. | [src](../../../core/runtime/db_runtime_dream.py#L459) |
| function | `list_runtime_dream_adoption_candidates` | `(*, status=…, limit=…)` | Return dream adoption candidates as row dicts, newest first. | [src](../../../core/runtime/db_runtime_dream.py#L530) |
| function | `get_runtime_dream_adoption_candidate` | `(candidate_id)` | Return the dream adoption candidate with this candidate_id as a row dict, or None if absent. | [src](../../../core/runtime/db_runtime_dream.py#L588) |
| function | `update_runtime_dream_adoption_candidate_status` | `(candidate_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at of one dream adoption candidate. | [src](../../../core/runtime/db_runtime_dream.py#L625) |
| function | `supersede_runtime_dream_adoption_candidates_for_domain` | `(*, domain_key, exclude_candidate_id, updated_at, status_reason)` | Mark all still-live dream adoption candidates for a domain as 'superseded'. | [src](../../../core/runtime/db_runtime_dream.py#L662) |
| function | `upsert_runtime_dream_influence_proposal` | `(*, proposal_id, proposal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a dream influence proposal into runtime_dream_influence_proposals. | [src](../../../core/runtime/db_runtime_dream.py#L698) |
| function | `list_runtime_dream_influence_proposals` | `(*, status=…, limit=…)` | Return dream influence proposals as row dicts, newest first. | [src](../../../core/runtime/db_runtime_dream.py#L769) |
| function | `get_runtime_dream_influence_proposal` | `(proposal_id)` | Return the dream influence proposal with this proposal_id as a row dict, or None if absent. | [src](../../../core/runtime/db_runtime_dream.py#L827) |
| function | `update_runtime_dream_influence_proposal_status` | `(proposal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at of one dream influence proposal. | [src](../../../core/runtime/db_runtime_dream.py#L864) |
| function | `supersede_runtime_dream_influence_proposals_for_domain` | `(*, domain_key, exclude_proposal_id, updated_at, status_reason)` | Mark all still-live dream influence proposals for a domain as 'superseded'. | [src](../../../core/runtime/db_runtime_dream.py#L901) |

## `core/runtime/db_runtime_executive_signals.py`
_Persistence for Jarvis' runtime executive-* signal cluster._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `upsert_runtime_goal_signal` | `(*, goal_id, goal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a runtime goal signal, keyed on ``canonical_key``. | [src](../../../core/runtime/db_runtime_executive_signals.py#L52) |
| function | `list_runtime_goal_signals` | `(*, status=…, limit=…)` | Return runtime goal signals ordered newest-first, optionally filtered by status. | [src](../../../core/runtime/db_runtime_executive_signals.py#L273) |
| function | `get_runtime_goal_signal` | `(goal_id)` | Return the goal-signal row dict for ``goal_id``, or None if absent. | [src](../../../core/runtime/db_runtime_executive_signals.py#L322) |
| function | `update_runtime_goal_signal_status` | `(goal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one goal signal. | [src](../../../core/runtime/db_runtime_executive_signals.py#L359) |
| function | `supersede_runtime_goal_signals` | `(*, goal_type, exclude_goal_id, updated_at, status_reason)` | Mark all active/blocked/stale goal signals of ``goal_type`` as superseded, | [src](../../../core/runtime/db_runtime_executive_signals.py#L395) |
| function | `_ensure_runtime_goal_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L428) |
| function | `_runtime_goal_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L469) |
| function | `upsert_runtime_world_model_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a runtime world-model signal, keyed on ``canonical_key``. | [src](../../../core/runtime/db_runtime_executive_signals.py#L493) |
| function | `list_runtime_world_model_signals` | `(*, status=…, limit=…)` | Return runtime world-model signals newest-first, optionally filtered by status. | [src](../../../core/runtime/db_runtime_executive_signals.py#L714) |
| function | `get_runtime_world_model_signal` | `(signal_id)` | Return the world-model signal row dict for ``signal_id``, or None if absent. | [src](../../../core/runtime/db_runtime_executive_signals.py#L763) |
| function | `update_runtime_world_model_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one world-model signal. | [src](../../../core/runtime/db_runtime_executive_signals.py#L800) |
| function | `supersede_runtime_world_model_signals` | `(*, signal_type, exclude_signal_id, updated_at, status_reason)` | Mark all active/uncertain/stale world-model signals of ``signal_type`` as | [src](../../../core/runtime/db_runtime_executive_signals.py#L836) |
| function | `_ensure_runtime_world_model_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L869) |
| function | `_runtime_world_model_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L910) |
| function | `upsert_runtime_development_focus` | `(*, focus_id, focus_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a runtime development-focus row, keyed on ``canonical_key``. | [src](../../../core/runtime/db_runtime_executive_signals.py#L934) |
| function | `list_runtime_development_focuses` | `(*, status=…, limit=…)` | Return runtime development focuses newest-first, optionally filtered by status. | [src](../../../core/runtime/db_runtime_executive_signals.py#L1155) |
| function | `get_runtime_development_focus` | `(focus_id)` | Return the development-focus row dict for ``focus_id``, or None if absent. | [src](../../../core/runtime/db_runtime_executive_signals.py#L1204) |
| function | `update_runtime_development_focus_status` | `(focus_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one development focus. | [src](../../../core/runtime/db_runtime_executive_signals.py#L1241) |
| function | `supersede_runtime_development_focuses` | `(*, focus_type, exclude_focus_id, updated_at, status_reason)` | Mark all active/stale development focuses of ``focus_type`` as superseded, | [src](../../../core/runtime/db_runtime_executive_signals.py#L1277) |
| function | `_ensure_runtime_development_focus_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L1310) |
| function | `_runtime_development_focus_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L1351) |
| function | `upsert_runtime_autonomy_pressure_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Insert or merge a runtime autonomy-pressure signal via the shared | [src](../../../core/runtime/db_runtime_executive_signals.py#L1375) |
| function | `list_runtime_autonomy_pressure_signals` | `(*, status=…, limit=…)` | Return runtime autonomy-pressure signals newest-first, optionally filtered | [src](../../../core/runtime/db_runtime_executive_signals.py#L1446) |
| function | `get_runtime_autonomy_pressure_signal` | `(signal_id)` | Return the autonomy-pressure signal row dict for ``signal_id``, or None if absent. | [src](../../../core/runtime/db_runtime_executive_signals.py#L1494) |
| function | `update_runtime_autonomy_pressure_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one autonomy-pressure signal. | [src](../../../core/runtime/db_runtime_executive_signals.py#L1531) |
| function | `supersede_runtime_autonomy_pressure_signals_for_type` | `(*, pressure_type, exclude_signal_id, updated_at, status_reason)` | Mark all active/softening/stale autonomy-pressure signals whose | [src](../../../core/runtime/db_runtime_executive_signals.py#L1567) |
| function | `_ensure_runtime_autonomy_pressure_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L1601) |
| function | `_runtime_autonomy_pressure_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L1642) |
| function | `upsert_runtime_open_loop_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…, thread_id=…, source_run_id=…, thread_name=…, thread_declared_by=…)` | Insert or merge a runtime open-loop signal via the shared ``_upsert_signal`` | [src](../../../core/runtime/db_runtime_executive_signals.py#L1666) |
| function | `list_runtime_open_loop_signals` | `(*, status=…, limit=…)` | Return runtime open-loop signals newest-first, optionally filtered by status. | [src](../../../core/runtime/db_runtime_executive_signals.py#L1790) |
| function | `get_runtime_open_loop_signal` | `(signal_id)` | Return the open-loop signal row dict for ``signal_id``, or None if absent. | [src](../../../core/runtime/db_runtime_executive_signals.py#L1841) |
| function | `update_runtime_open_loop_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one open-loop signal. | [src](../../../core/runtime/db_runtime_executive_signals.py#L1880) |
| function | `supersede_runtime_open_loop_signals_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Mark all open/softening/closed/stale open-loop signals whose canonical_key | [src](../../../core/runtime/db_runtime_executive_signals.py#L1921) |
| function | `close_runtime_thread` | `(thread_id, *, evidence, answered_in_run_id, closed_at)` | Luk en tråd og dens loop-rækker. Kræver bevis: en ikke-tom ``evidence`` | [src](../../../core/runtime/db_runtime_executive_signals.py#L1964) |
| function | `expire_runtime_thread_for_inactivity` | `(thread_id, *, expired_at, status_reason)` | Expire a silent thread without claiming that its question was answered. | [src](../../../core/runtime/db_runtime_executive_signals.py#L2021) |
| function | `_ensure_runtime_open_loop_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L2059) |
| function | `_runtime_open_loop_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L2126) |
| function | `upsert_runtime_open_loop_closure_proposal` | `(*, proposal_id, proposal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a runtime open-loop closure proposal via the shared | [src](../../../core/runtime/db_runtime_executive_signals.py#L2152) |
| function | `list_runtime_open_loop_closure_proposals` | `(*, status=…, limit=…)` | Return runtime open-loop closure proposals newest-first, optionally filtered | [src](../../../core/runtime/db_runtime_executive_signals.py#L2223) |
| function | `get_runtime_open_loop_closure_proposal` | `(proposal_id)` | Return the closure-proposal row dict for ``proposal_id``, or None if absent. | [src](../../../core/runtime/db_runtime_executive_signals.py#L2271) |
| function | `update_runtime_open_loop_closure_proposal_status` | `(proposal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one open-loop closure proposal. | [src](../../../core/runtime/db_runtime_executive_signals.py#L2310) |
| function | `supersede_runtime_open_loop_closure_proposals_for_domain` | `(*, domain_key, exclude_proposal_id, updated_at, status_reason)` | Mark all fresh/active/fading/stale closure proposals whose canonical_key | [src](../../../core/runtime/db_runtime_executive_signals.py#L2346) |
| function | `_ensure_runtime_open_loop_closure_proposal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L2380) |
| function | `_runtime_open_loop_closure_proposal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L2421) |
| function | `upsert_runtime_contract_candidate` | `(*, candidate_id, candidate_type, target_file, status, source_kind, source_mode, actor, session_id, run_id, canonical_key, summary, reason, evidence_summary, support_summary, confidence, evidence_class, support_count, session_count, created_at, updated_at, status_reason=…, proposed_value=…, write_section=…, owner_workspace=…)` | Insert or merge a runtime contract candidate, keyed on | [src](../../../core/runtime/db_runtime_executive_signals.py#L2445) |
| function | `list_runtime_contract_candidates` | `(*, candidate_type=…, target_file=…, status=…, limit=…)` | Return runtime contract candidates newest-first, optionally filtered by | [src](../../../core/runtime/db_runtime_executive_signals.py#L2737) |
| function | `runtime_contract_candidate_status_for_key` | `(*, candidate_type, target_file, canonical_key)` | Returnér status for den nyeste kandidat med præcis denne nøgle, ellers None. | [src](../../../core/runtime/db_runtime_executive_signals.py#L2800) |
| function | `get_runtime_contract_candidate` | `(candidate_id)` | Return the contract-candidate row dict for ``candidate_id``, or None if absent. | [src](../../../core/runtime/db_runtime_executive_signals.py#L2834) |
| function | `runtime_contract_candidate_counts` | `()` | Return per-(candidate_type, status) row counts keyed as ``"{type}:{status}"``. | [src](../../../core/runtime/db_runtime_executive_signals.py#L2877) |
| function | `update_runtime_contract_candidate_status` | `(candidate_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one contract candidate. | [src](../../../core/runtime/db_runtime_executive_signals.py#L2898) |
| function | `supersede_runtime_contract_candidates` | `(*, candidate_type, target_file, canonical_key, exclude_candidate_id, updated_at, status_reason)` | Mark all proposed/approved contract candidates matching | [src](../../../core/runtime/db_runtime_executive_signals.py#L2934) |
| function | `_ensure_runtime_contract_candidate_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L2977) |
| function | `_runtime_contract_candidate_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L3046) |
| function | `upsert_runtime_proactive_loop_lifecycle_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Insert or merge a runtime proactive-loop lifecycle signal via the shared | [src](../../../core/runtime/db_runtime_executive_signals.py#L3076) |
| function | `list_runtime_proactive_loop_lifecycle_signals` | `(*, status=…, limit=…)` | Return runtime proactive-loop lifecycle signals newest-first, optionally | [src](../../../core/runtime/db_runtime_executive_signals.py#L3147) |
| function | `get_runtime_proactive_loop_lifecycle_signal` | `(signal_id)` | Return the proactive-loop lifecycle signal row dict for ``signal_id``, or None if absent. | [src](../../../core/runtime/db_runtime_executive_signals.py#L3195) |
| function | `update_runtime_proactive_loop_lifecycle_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one proactive-loop lifecycle signal. | [src](../../../core/runtime/db_runtime_executive_signals.py#L3234) |
| function | `supersede_runtime_proactive_loop_lifecycle_signals_for_kind` | `(*, loop_kind, exclude_signal_id, updated_at, status_reason)` | Mark all active/softening/stale proactive-loop lifecycle signals whose | [src](../../../core/runtime/db_runtime_executive_signals.py#L3270) |
| function | `_ensure_runtime_proactive_loop_lifecycle_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L3304) |
| function | `_runtime_proactive_loop_lifecycle_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L3347) |
| function | `upsert_runtime_proactive_question_gate` | `(*, gate_id, gate_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Insert or merge a runtime proactive-question gate via the shared | [src](../../../core/runtime/db_runtime_executive_signals.py#L3373) |
| function | `list_runtime_proactive_question_gates` | `(*, status=…, limit=…)` | Return runtime proactive-question gates newest-first, optionally filtered by | [src](../../../core/runtime/db_runtime_executive_signals.py#L3444) |
| function | `get_runtime_proactive_question_gate` | `(gate_id)` | Return the proactive-question gate row dict for ``gate_id``, or None if absent. | [src](../../../core/runtime/db_runtime_executive_signals.py#L3492) |
| function | `update_runtime_proactive_question_gate_status` | `(gate_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one proactive-question gate. | [src](../../../core/runtime/db_runtime_executive_signals.py#L3529) |
| function | `supersede_runtime_proactive_question_gates_for_kind` | `(*, gate_type, exclude_gate_id, updated_at, status_reason)` | Mark all active/softening/stale proactive-question gates whose canonical_key | [src](../../../core/runtime/db_runtime_executive_signals.py#L3565) |
| function | `_ensure_runtime_proactive_question_gate_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L3600) |
| function | `_runtime_proactive_question_gate_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_executive_signals.py#L3641) |

## `core/runtime/db_runtime_flows.py`
_Persistence for the `runtime_flows` table — multi-step flow state per task._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_runtime_flows_tables` | `(conn)` | — | [src](../../../core/runtime/db_runtime_flows.py#L13) |
| function | `_runtime_flow_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_flows.py#L40) |
| function | `create_runtime_flow` | `(*, flow_id, task_id, status, current_step=…, step_state=…, plan_json=…, next_action=…, last_error=…, attempt_count=…, created_at, updated_at)` | — | [src](../../../core/runtime/db_runtime_flows.py#L56) |
| function | `get_runtime_flow` | `(flow_id)` | — | [src](../../../core/runtime/db_runtime_flows.py#L109) |
| function | `list_runtime_flows` | `(*, status=…, task_id=…, limit=…)` | — | [src](../../../core/runtime/db_runtime_flows.py#L136) |
| function | `update_runtime_flow` | `(flow_id, *, status=…, current_step=…, step_state=…, plan_json=…, next_action=…, last_error=…, attempt_count=…, updated_at)` | — | [src](../../../core/runtime/db_runtime_flows.py#L176) |

## `core/runtime/db_runtime_hooks.py`
_Persistence for the `runtime_hook_dispatches` table._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_runtime_hooks_tables` | `(conn)` | — | [src](../../../core/runtime/db_runtime_hooks.py#L13) |
| function | `record_runtime_hook_dispatch` | `(*, event_id, event_kind, status, task_id=…, flow_id=…, summary=…, created_at)` | — | [src](../../../core/runtime/db_runtime_hooks.py#L36) |
| function | `get_runtime_hook_dispatch` | `(event_id)` | — | [src](../../../core/runtime/db_runtime_hooks.py#L84) |
| function | `list_runtime_hook_dispatches` | `(*, status=…, limit=…)` | — | [src](../../../core/runtime/db_runtime_hooks.py#L115) |

## `core/runtime/db_runtime_initiatives.py`
_Persistence for the runtime-initiatives cluster._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_runtime_initiatives_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_initiatives.py#L16) |
| function | `_runtime_initiative_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_initiatives.py#L93) |
| function | `create_runtime_initiative` | `(*, initiative_id, initiative_type=…, focus, why_text=…, source=…, source_id=…, status=…, priority=…, detected_at, first_seeded_at=…, next_attempt_at=…, updated_at, scheduled_for_user_id=…, initiated_by=…, session_id=…, success_criterion=…)` | — | [src](../../../core/runtime/db_runtime_initiatives.py#L125) |
| function | `get_runtime_initiative` | `(initiative_id)` | — | [src](../../../core/runtime/db_runtime_initiatives.py#L203) |
| function | `find_pending_runtime_initiative_by_focus` | `(focus, *, initiative_type=…)` | — | [src](../../../core/runtime/db_runtime_initiatives.py#L246) |
| function | `list_runtime_initiatives` | `(*, status=…, initiative_type=…, limit=…)` | — | [src](../../../core/runtime/db_runtime_initiatives.py#L302) |
| function | `update_runtime_initiative` | `(initiative_id, *, status=…, initiative_type=…, priority=…, detected_at=…, why_text=…, first_seeded_at=…, attempt_count=…, last_attempt_at=…, next_attempt_at=…, blocked_reason=…, acted_at=…, last_action_at=…, abandoned_at=…, action_summary=…, disposition=…, disposition_reason=…, user_approved_at=…, outcome_note=…, updated_at)` | — | [src](../../../core/runtime/db_runtime_initiatives.py#L365) |
| function | `approve_runtime_initiative` | `(initiative_id, *, outcome_note=…, updated_at)` | Mark an initiative as user-approved. Sets user_approved_at and outcome='approved'. | [src](../../../core/runtime/db_runtime_initiatives.py#L441) |
| function | `reject_runtime_initiative` | `(initiative_id, *, outcome_note=…, updated_at)` | Mark an initiative as user-rejected. Sets outcome='rejected' and expires it. | [src](../../../core/runtime/db_runtime_initiatives.py#L468) |

## `core/runtime/db_runtime_misc.py`
_Persistence for small self-contained runtime CRUD domains._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `get_relevant_experiential_memories` | `(*, context, limit=…)` | Find experiential memories relevant to the given context. | [src](../../../core/runtime/db_runtime_misc.py#L44) |
| function | `list_session_distillation_records` | `(*, limit=…, session_id=…)` | Return session-distillation records as dicts, newest first. | [src](../../../core/runtime/db_runtime_misc.py#L137) |
| function | `_ensure_cached_affective_state_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_misc.py#L167) |
| function | `save_cached_affective_state` | `(rendered_text, signals_json)` | Insert a cached affective-state row (rendered text + signals JSON, timestamped now). | [src](../../../core/runtime/db_runtime_misc.py#L180) |
| function | `get_cached_affective_state` | `(max_age_seconds=…)` | Return the most recent cached affective-state text, or None if none is newer than max_age_seconds. | [src](../../../core/runtime/db_runtime_misc.py#L192) |
| function | `_ensure_experiment_settings_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_misc.py#L213) |
| function | `get_experiment_enabled` | `(experiment_id)` | Return True if experiment is enabled. Defaults to True if no row exists. | [src](../../../core/runtime/db_runtime_misc.py#L223) |
| function | `set_experiment_enabled` | `(experiment_id, enabled)` | Enable or disable an experiment. Creates row if absent. | [src](../../../core/runtime/db_runtime_misc.py#L236) |
| function | `_ensure_recurrence_iterations_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_misc.py#L252) |
| function | `insert_recurrence_iteration` | `(*, iteration_id, content, keywords, stability_score, iteration_number)` | Upsert one recurrence-loop iteration (content truncated to 500 chars) keyed by iteration_id. | [src](../../../core/runtime/db_runtime_misc.py#L265) |
| function | `get_latest_recurrence_iteration` | `()` | Return the most recent recurrence iteration as a dict, or None if the table is empty. | [src](../../../core/runtime/db_runtime_misc.py#L285) |
| function | `list_recurrence_iterations` | `(limit=…)` | Return up to `limit` recurrence iterations as dicts, newest first ([] if none). | [src](../../../core/runtime/db_runtime_misc.py#L305) |
| function | `_ensure_broadcast_events_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_misc.py#L331) |
| function | `insert_broadcast_event` | `(*, event_id, topic_cluster, sources, source_count, payload_summary)` | Upsert one global-workspace broadcast event (payload_summary truncated to 300 chars) keyed by event_id. | [src](../../../core/runtime/db_runtime_misc.py#L344) |
| function | `list_broadcast_events` | `(limit=…)` | Return up to `limit` broadcast events as dicts, newest first ([] if none). | [src](../../../core/runtime/db_runtime_misc.py#L364) |
| function | `_ensure_meta_cognition_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_misc.py#L390) |
| function | `insert_meta_cognition_record` | `(*, record_id, meta_observation, meta_meta_observation, meta_depth, input_state_summary)` | Upsert one meta-cognition record (observation/meta-observation/input summary truncated) keyed by record_id. | [src](../../../core/runtime/db_runtime_misc.py#L403) |
| function | `list_meta_cognition_records` | `(limit=…)` | Return up to `limit` meta-cognition records as dicts, newest first ([] if none). | [src](../../../core/runtime/db_runtime_misc.py#L423) |
| function | `_ensure_attention_blink_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_misc.py#L449) |
| function | `insert_attention_blink_result` | `(*, test_id, t1_baseline, t1_response, t2_response, blink_ratio, interpretation)` | Upsert one attention-blink test result (T1/T2 responses, blink ratio, interpretation) keyed by test_id. | [src](../../../core/runtime/db_runtime_misc.py#L463) |
| function | `list_attention_blink_results` | `(limit=…)` | Return up to `limit` attention-blink results as dicts, newest first ([] if none). | [src](../../../core/runtime/db_runtime_misc.py#L484) |
| function | `_ensure_session_summaries_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_misc.py#L512) |
| function | `session_summary_insert` | `(*, session_id, run_id=…, summary, key_topics=…, decisions_made=…)` | Insert one session summary row (summary/topics/decisions truncated, timestamped now). | [src](../../../core/runtime/db_runtime_misc.py#L534) |
| function | `session_summary_recent` | `(limit=…)` | Return the most recent session summaries FOR THIS USER. | [src](../../../core/runtime/db_runtime_misc.py#L555) |
| function | `session_summary_for_session` | `(session_id)` | Return the latest summary for a specific session. | [src](../../../core/runtime/db_runtime_misc.py#L605) |
| function | `session_summary_cleanup` | `(max_age_days=…)` | Delete session summaries older than max_age_days. | [src](../../../core/runtime/db_runtime_misc.py#L626) |
| function | `_ensure_signal_archive_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_misc.py#L641) |
| function | `signal_decay_archive_and_delete` | `(*, stale_hours=…, batch_limit=…)` | Archive and delete signals marked stale for longer than stale_hours. | [src](../../../core/runtime/db_runtime_misc.py#L675) |
| function | `signal_archive_cleanup` | `(max_age_days=…)` | Delete archived signals older than max_age_days. | [src](../../../core/runtime/db_runtime_misc.py#L747) |
| function | `signal_archive_recent` | `(limit=…)` | Return recent archived signals for debugging. | [src](../../../core/runtime/db_runtime_misc.py#L757) |
| function | `_ensure_aesthetic_motif_log_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_misc.py#L776) |
| function | `aesthetic_motif_log_insert` | `(*, source, motif, confidence)` | Insert one aesthetic-motif observation (source, motif, confidence) timestamped now. | [src](../../../core/runtime/db_runtime_misc.py#L793) |
| function | `aesthetic_motif_log_unique_motifs` | `()` | Return the distinct motif strings from the aesthetic-motif log, sorted alphabetically ([] if none). | [src](../../../core/runtime/db_runtime_misc.py#L812) |
| function | `aesthetic_motif_log_summary` | `()` | Return per-motif aggregates (motif, count, avg_confidence) ordered by count desc ([] if none). | [src](../../../core/runtime/db_runtime_misc.py#L822) |
| function | `_ensure_channel_attachments_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_misc.py#L844) |
| function | `store_channel_attachment` | `(*, conn, attachment_id, session_id, channel_type, filename, mime_type, size_bytes, local_path, source_url)` | Insert a channel-attachment metadata row on the given connection (no-op if attachment_id already exists). | [src](../../../core/runtime/db_runtime_misc.py#L867) |
| function | `get_channel_attachment` | `(*, conn, attachment_id)` | Return the channel attachment matching attachment_id as a dict, or None if absent (uses caller's conn). | [src](../../../core/runtime/db_runtime_misc.py#L898) |
| function | `list_channel_attachments` | `(*, conn, session_id, limit=…)` | Return up to `limit` attachments for `session_id` as dicts, newest first ([] if none; uses caller's conn). | [src](../../../core/runtime/db_runtime_misc.py#L916) |

## `core/runtime/db_runtime_open_loop_threads.py`
_Persistence primitives for the runtime open-loop thread registry._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OpenLoopLimitReached` | `` | Raised before a thread/signal pair would exceed the active ceiling. | [src](../../../core/runtime/db_runtime_open_loop_threads.py#L26) |
| method | `OpenLoopLimitReached.__init__` | `(self, *, active_signals, open_threads)` | — | [src](../../../core/runtime/db_runtime_open_loop_threads.py#L29) |
| function | `_ensure_runtime_thread_registry_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_open_loop_threads.py#L39) |
| function | `_thread_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_open_loop_threads.py#L63) |
| function | `_require_open_thread` | `(conn, thread_id)` | — | [src](../../../core/runtime/db_runtime_open_loop_threads.py#L67) |
| function | `_declare_runtime_thread_in_conn` | `(conn, *, name, declared_by, opened_at, opened_in_run_id=…, thread_id=…)` | Declare a thread on the caller's transaction. | [src](../../../core/runtime/db_runtime_open_loop_threads.py#L81) |
| function | `declare_runtime_thread` | `(*, name, declared_by, opened_at, opened_in_run_id=…, thread_id=…)` | Declare a named thread by Jarvis or Bjorn. | [src](../../../core/runtime/db_runtime_open_loop_threads.py#L149) |
| function | `get_runtime_thread` | `(thread_id)` | — | [src](../../../core/runtime/db_runtime_open_loop_threads.py#L171) |
| function | `get_open_runtime_thread_by_name` | `(name)` | Look up the exact, case-insensitive assigned name; never fuzzy text. | [src](../../../core/runtime/db_runtime_open_loop_threads.py#L180) |
| function | `list_runtime_threads` | `(*, status=…, limit=…)` | — | [src](../../../core/runtime/db_runtime_open_loop_threads.py#L192) |

## `core/runtime/db_runtime_private.py`
_Persistence for Jarvis' runtime private-* signal cluster._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `upsert_runtime_private_inner_note_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Upsert (insert-or-merge) et private inner-note-signal via _upsert_signal. | [src](../../../core/runtime/db_runtime_private.py#L31) |
| function | `list_runtime_private_inner_note_signals` | `(*, status=…, limit=…)` | List private inner-note-signaler, nyeste først (ORDER BY id DESC). | [src](../../../core/runtime/db_runtime_private.py#L104) |
| function | `get_runtime_private_inner_note_signal` | `(signal_id)` | Hent ét private inner-note-signal på signal_id, eller None hvis ukendt. | [src](../../../core/runtime/db_runtime_private.py#L154) |
| function | `update_runtime_private_inner_note_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Opdatér status/status_reason/updated_at på ét inner-note-signal. | [src](../../../core/runtime/db_runtime_private.py#L191) |
| function | `supersede_runtime_private_inner_note_signals_for_focus` | `(*, focus_key, exclude_signal_id, updated_at, status_reason)` | Markér øvrige active/stale inner-note-signaler for et fokus som superseded. | [src](../../../core/runtime/db_runtime_private.py#L228) |
| function | `upsert_runtime_private_initiative_tension_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Upsert (insert-or-merge) et private initiative-tension-signal via _upsert_signal. | [src](../../../core/runtime/db_runtime_private.py#L264) |
| function | `list_runtime_private_initiative_tension_signals` | `(*, status=…, limit=…)` | List private initiative-tension-signaler, nyeste først (ORDER BY id DESC). | [src](../../../core/runtime/db_runtime_private.py#L337) |
| function | `get_runtime_private_initiative_tension_signal` | `(signal_id)` | Hent ét private initiative-tension-signal på signal_id, eller None hvis ukendt. | [src](../../../core/runtime/db_runtime_private.py#L387) |
| function | `update_runtime_private_initiative_tension_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Opdatér status/status_reason/updated_at på ét initiative-tension-signal. | [src](../../../core/runtime/db_runtime_private.py#L426) |
| function | `supersede_runtime_private_initiative_tension_signals_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Markér øvrige active/stale initiative-tension-signaler for et domæne som superseded. | [src](../../../core/runtime/db_runtime_private.py#L463) |
| function | `upsert_runtime_private_inner_interplay_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Upsert (insert-or-merge) et private inner-interplay-signal via _upsert_signal. | [src](../../../core/runtime/db_runtime_private.py#L498) |
| function | `list_runtime_private_inner_interplay_signals` | `(*, status=…, limit=…)` | List private inner-interplay-signaler, nyeste først (ORDER BY id DESC). | [src](../../../core/runtime/db_runtime_private.py#L569) |
| function | `get_runtime_private_inner_interplay_signal` | `(signal_id)` | Hent ét private inner-interplay-signal på signal_id, eller None hvis ukendt. | [src](../../../core/runtime/db_runtime_private.py#L619) |
| function | `update_runtime_private_inner_interplay_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Opdatér status/status_reason/updated_at på ét inner-interplay-signal. | [src](../../../core/runtime/db_runtime_private.py#L658) |
| function | `supersede_runtime_private_inner_interplay_signals_for_relation` | `(*, relation_key, exclude_signal_id, updated_at, status_reason)` | Markér øvrige active/stale inner-interplay-signaler for en relation som superseded. | [src](../../../core/runtime/db_runtime_private.py#L695) |
| function | `upsert_runtime_private_state_snapshot` | `(*, snapshot_id, snapshot_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Upsert (insert-or-merge) et private state-snapshot via _upsert_signal. | [src](../../../core/runtime/db_runtime_private.py#L730) |
| function | `list_runtime_private_state_snapshots` | `(*, status=…, limit=…)` | List private state-snapshots, nyeste først (ORDER BY id DESC). | [src](../../../core/runtime/db_runtime_private.py#L801) |
| function | `get_runtime_private_state_snapshot` | `(snapshot_id)` | Hent ét private state-snapshot på snapshot_id, eller None hvis ukendt. | [src](../../../core/runtime/db_runtime_private.py#L851) |
| function | `update_runtime_private_state_snapshot_status` | `(snapshot_id, *, status, updated_at, status_reason=…)` | Opdatér status/status_reason/updated_at på ét state-snapshot. | [src](../../../core/runtime/db_runtime_private.py#L888) |
| function | `supersede_runtime_private_state_snapshots_for_focus` | `(*, focus_key, exclude_snapshot_id, updated_at, status_reason)` | Markér øvrige active/stale state-snapshots for et fokus som superseded. | [src](../../../core/runtime/db_runtime_private.py#L925) |
| function | `upsert_runtime_private_temporal_curiosity_state` | `(*, state_id, state_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Upsert (insert-or-merge) et private temporal-curiosity-state via _upsert_signal. | [src](../../../core/runtime/db_runtime_private.py#L960) |
| function | `list_runtime_private_temporal_curiosity_states` | `(*, status=…, limit=…)` | List private temporal-curiosity-states, nyeste først (ORDER BY id DESC). | [src](../../../core/runtime/db_runtime_private.py#L1031) |
| function | `get_runtime_private_temporal_curiosity_state` | `(state_id)` | Hent ét private temporal-curiosity-state på state_id, eller None hvis ukendt. | [src](../../../core/runtime/db_runtime_private.py#L1081) |
| function | `update_runtime_private_temporal_curiosity_state_status` | `(state_id, *, status, updated_at, status_reason=…)` | Opdatér status/status_reason/updated_at på ét temporal-curiosity-state. | [src](../../../core/runtime/db_runtime_private.py#L1120) |
| function | `supersede_runtime_private_temporal_curiosity_states_for_focus` | `(*, focus_key, exclude_state_id, updated_at, status_reason)` | Markér øvrige active/stale temporal-curiosity-states for et fokus som superseded. | [src](../../../core/runtime/db_runtime_private.py#L1157) |
| function | `upsert_runtime_private_temporal_promotion_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Upsert (insert-or-merge) et private temporal-promotion-signal via _upsert_signal. | [src](../../../core/runtime/db_runtime_private.py#L1192) |
| function | `list_runtime_private_temporal_promotion_signals` | `(*, status=…, limit=…)` | List private temporal-promotion-signaler, nyeste først (ORDER BY id DESC). | [src](../../../core/runtime/db_runtime_private.py#L1265) |
| function | `get_runtime_private_temporal_promotion_signal` | `(signal_id)` | Hent ét private temporal-promotion-signal på signal_id, eller None hvis ukendt. | [src](../../../core/runtime/db_runtime_private.py#L1315) |
| function | `update_runtime_private_temporal_promotion_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Opdatér status/status_reason/updated_at på ét temporal-promotion-signal. | [src](../../../core/runtime/db_runtime_private.py#L1354) |
| function | `supersede_runtime_private_temporal_promotion_signals_for_focus` | `(*, focus_key, exclude_signal_id, updated_at, status_reason)` | Markér øvrige active/stale temporal-promotion-signaler for et fokus som superseded. | [src](../../../core/runtime/db_runtime_private.py#L1391) |
| function | `_ensure_runtime_private_inner_note_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_private.py#L1426) |
| function | `_ensure_runtime_private_initiative_tension_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_private.py#L1467) |
| function | `_ensure_runtime_private_inner_interplay_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_private.py#L1510) |
| function | `_ensure_runtime_private_state_snapshot_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_private.py#L1553) |
| function | `_ensure_runtime_private_temporal_curiosity_state_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_private.py#L1594) |
| function | `_ensure_runtime_private_temporal_promotion_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_private.py#L1637) |
| function | `_runtime_private_inner_note_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_private.py#L1680) |
| function | `_runtime_private_initiative_tension_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_private.py#L1704) |
| function | `_runtime_private_inner_interplay_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_private.py#L1730) |
| function | `_runtime_private_state_snapshot_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_private.py#L1756) |
| function | `_runtime_private_temporal_curiosity_state_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_private.py#L1780) |
| function | `_runtime_private_temporal_promotion_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_private.py#L1806) |

## `core/runtime/db_runtime_relational_signals.py`
_Persistence for Jarvis' runtime relational-* signal cluster._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `upsert_runtime_user_md_update_proposal` | `(*, proposal_id, proposal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Upsert a runtime user-MD update proposal into runtime_user_md_update_proposals. | [src](../../../core/runtime/db_runtime_relational_signals.py#L32) |
| function | `list_runtime_user_md_update_proposals` | `(*, status=…, limit=…)` | List runtime user-MD update proposals, newest first (ORDER BY id DESC). | [src](../../../core/runtime/db_runtime_relational_signals.py#L105) |
| function | `get_runtime_user_md_update_proposal` | `(proposal_id)` | Fetch a single user-MD update proposal by proposal_id, or None if not found. | [src](../../../core/runtime/db_runtime_relational_signals.py#L155) |
| function | `update_runtime_user_md_update_proposal_status` | `(proposal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one proposal by proposal_id. | [src](../../../core/runtime/db_runtime_relational_signals.py#L193) |
| function | `supersede_runtime_user_md_update_proposals_for_dimension` | `(*, dimension_key, exclude_proposal_id, updated_at, status_reason)` | Mark all open proposals for a dimension as 'superseded' except one. | [src](../../../core/runtime/db_runtime_relational_signals.py#L230) |
| function | `upsert_runtime_user_understanding_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Upsert a runtime user-understanding signal into runtime_user_understanding_signals. | [src](../../../core/runtime/db_runtime_relational_signals.py#L267) |
| function | `list_runtime_user_understanding_signals` | `(*, status=…, limit=…)` | List runtime user-understanding signals, newest first, optionally filtered by status. | [src](../../../core/runtime/db_runtime_relational_signals.py#L339) |
| function | `get_runtime_user_understanding_signal` | `(signal_id)` | Fetch a single user-understanding signal by signal_id, or None if not found. | [src](../../../core/runtime/db_runtime_relational_signals.py#L389) |
| function | `update_runtime_user_understanding_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one user-understanding signal by signal_id. | [src](../../../core/runtime/db_runtime_relational_signals.py#L427) |
| function | `supersede_runtime_user_understanding_signals_for_dimension` | `(*, dimension_key, exclude_signal_id, updated_at, status_reason)` | Mark all open user-understanding signals for a dimension as 'superseded' except one. | [src](../../../core/runtime/db_runtime_relational_signals.py#L464) |
| function | `upsert_runtime_inner_visible_support_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Upsert an inner-visible-support signal into runtime_inner_visible_support_signals. | [src](../../../core/runtime/db_runtime_relational_signals.py#L500) |
| function | `list_runtime_inner_visible_support_signals` | `(*, status=…, limit=…)` | List inner-visible-support signals, newest first, optionally filtered by status. | [src](../../../core/runtime/db_runtime_relational_signals.py#L572) |
| function | `get_runtime_inner_visible_support_signal` | `(signal_id)` | Fetch a single inner-visible-support signal by signal_id, or None if not found. | [src](../../../core/runtime/db_runtime_relational_signals.py#L622) |
| function | `update_runtime_inner_visible_support_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one inner-visible-support signal by signal_id. | [src](../../../core/runtime/db_runtime_relational_signals.py#L662) |
| function | `supersede_runtime_inner_visible_support_signals_for_focus` | `(*, focus_key, exclude_signal_id, updated_at, status_reason)` | Mark all open inner-visible-support signals for a focus as 'superseded' except one. | [src](../../../core/runtime/db_runtime_relational_signals.py#L699) |
| function | `upsert_runtime_relation_state_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Upsert a relation-state signal into runtime_relation_state_signals. | [src](../../../core/runtime/db_runtime_relational_signals.py#L735) |
| function | `list_runtime_relation_state_signals` | `(*, status=…, limit=…)` | List relation-state signals, newest first, optionally filtered by status. | [src](../../../core/runtime/db_runtime_relational_signals.py#L807) |
| function | `get_runtime_relation_state_signal` | `(signal_id)` | Fetch a single relation-state signal by signal_id, or None if not found. | [src](../../../core/runtime/db_runtime_relational_signals.py#L857) |
| function | `update_runtime_relation_state_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one relation-state signal by signal_id. | [src](../../../core/runtime/db_runtime_relational_signals.py#L895) |
| function | `supersede_runtime_relation_state_signals_for_focus` | `(*, focus_key, exclude_signal_id, updated_at, status_reason)` | Mark all open relation-state signals for a focus as 'superseded' except one. | [src](../../../core/runtime/db_runtime_relational_signals.py#L932) |
| function | `upsert_runtime_relation_continuity_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Upsert a relation-continuity signal into runtime_relation_continuity_signals. | [src](../../../core/runtime/db_runtime_relational_signals.py#L968) |
| function | `list_runtime_relation_continuity_signals` | `(*, status=…, limit=…)` | List relation-continuity signals, newest first, optionally filtered by status. | [src](../../../core/runtime/db_runtime_relational_signals.py#L1040) |
| function | `get_runtime_relation_continuity_signal` | `(signal_id)` | Fetch a single relation-continuity signal by signal_id, or None if not found. | [src](../../../core/runtime/db_runtime_relational_signals.py#L1090) |
| function | `update_runtime_relation_continuity_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one relation-continuity signal by signal_id. | [src](../../../core/runtime/db_runtime_relational_signals.py#L1128) |
| function | `supersede_runtime_relation_continuity_signals_for_focus` | `(*, focus_key, exclude_signal_id, updated_at, status_reason)` | Mark all open relation-continuity signals for a focus as 'superseded' except one. | [src](../../../core/runtime/db_runtime_relational_signals.py#L1165) |
| function | `upsert_runtime_attachment_topology_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Upsert an attachment-topology signal into runtime_attachment_topology_signals. | [src](../../../core/runtime/db_runtime_relational_signals.py#L1201) |
| function | `upsert_runtime_loyalty_gradient_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Upsert a loyalty-gradient signal into runtime_loyalty_gradient_signals. | [src](../../../core/runtime/db_runtime_relational_signals.py#L1273) |
| function | `list_runtime_attachment_topology_signals` | `(*, status=…, limit=…)` | List attachment-topology signals, newest first, optionally filtered by status. | [src](../../../core/runtime/db_runtime_relational_signals.py#L1345) |
| function | `list_runtime_loyalty_gradient_signals` | `(*, status=…, limit=…)` | List loyalty-gradient signals, newest first, optionally filtered by status. | [src](../../../core/runtime/db_runtime_relational_signals.py#L1395) |
| function | `get_runtime_attachment_topology_signal` | `(signal_id)` | Fetch a single attachment-topology signal by signal_id, or None if not found. | [src](../../../core/runtime/db_runtime_relational_signals.py#L1445) |
| function | `get_runtime_loyalty_gradient_signal` | `(signal_id)` | Fetch a single loyalty-gradient signal by signal_id, or None if not found. | [src](../../../core/runtime/db_runtime_relational_signals.py#L1483) |
| function | `update_runtime_attachment_topology_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one attachment-topology signal by signal_id. | [src](../../../core/runtime/db_runtime_relational_signals.py#L1521) |
| function | `update_runtime_loyalty_gradient_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one loyalty-gradient signal by signal_id. | [src](../../../core/runtime/db_runtime_relational_signals.py#L1558) |
| function | `supersede_runtime_attachment_topology_signals_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Mark all open attachment-topology signals for a domain as 'superseded' except one. | [src](../../../core/runtime/db_runtime_relational_signals.py#L1595) |
| function | `supersede_runtime_loyalty_gradient_signals_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Mark all open loyalty-gradient signals for a domain as 'superseded' except one. | [src](../../../core/runtime/db_runtime_relational_signals.py#L1631) |
| function | `_ensure_runtime_user_md_update_proposal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_relational_signals.py#L1667) |
| function | `_ensure_runtime_user_understanding_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_relational_signals.py#L1709) |
| function | `_ensure_runtime_inner_visible_support_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_relational_signals.py#L1751) |
| function | `_ensure_runtime_relation_state_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_relational_signals.py#L1795) |
| function | `_ensure_runtime_relation_continuity_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_relational_signals.py#L1837) |
| function | `_ensure_runtime_attachment_topology_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_relational_signals.py#L1879) |
| function | `_ensure_runtime_loyalty_gradient_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_relational_signals.py#L1921) |
| function | `_runtime_user_understanding_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_relational_signals.py#L1963) |
| function | `_runtime_inner_visible_support_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_relational_signals.py#L1988) |
| function | `_runtime_relation_state_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_relational_signals.py#L2015) |
| function | `_runtime_relation_continuity_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_relational_signals.py#L2040) |
| function | `_runtime_attachment_topology_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_relational_signals.py#L2065) |
| function | `_runtime_loyalty_gradient_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_relational_signals.py#L2090) |
| function | `_runtime_user_md_update_proposal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_relational_signals.py#L2115) |

## `core/runtime/db_runtime_self.py`
_Persistence for Jarvis' runtime self-* signal cluster._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `upsert_runtime_self_model_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a runtime self-model signal into runtime_self_model_signals. | [src](../../../core/runtime/db_runtime_self.py#L33) |
| function | `list_runtime_self_model_signals` | `(*, status=…, limit=…)` | Return runtime self-model signals as row dicts, newest first. | [src](../../../core/runtime/db_runtime_self.py#L254) |
| function | `get_runtime_self_model_signal` | `(signal_id)` | Return the runtime self-model signal for `signal_id` as a row dict, or None. | [src](../../../core/runtime/db_runtime_self.py#L303) |
| function | `update_runtime_self_model_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one self-model signal. | [src](../../../core/runtime/db_runtime_self.py#L340) |
| function | `supersede_runtime_self_model_signals` | `(*, signal_type, exclude_signal_id, updated_at, status_reason)` | Mark all active/uncertain/stale self-model signals of `signal_type` as superseded. | [src](../../../core/runtime/db_runtime_self.py#L376) |
| function | `upsert_runtime_self_authored_prompt_proposal` | `(*, proposal_id, proposal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…, candidate_fragment=…)` | Insert or merge a self-authored prompt proposal via the shared _upsert_signal. | [src](../../../core/runtime/db_runtime_self.py#L411) |
| function | `list_runtime_self_authored_prompt_proposals` | `(*, status=…, limit=…)` | Return self-authored prompt proposals as row dicts, newest first. | [src](../../../core/runtime/db_runtime_self.py#L484) |
| function | `get_runtime_self_authored_prompt_proposal` | `(proposal_id)` | Return the self-authored prompt proposal for `proposal_id` as a row dict, or None. | [src](../../../core/runtime/db_runtime_self.py#L534) |
| function | `update_runtime_self_authored_prompt_proposal_status` | `(proposal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one self-authored prompt proposal. | [src](../../../core/runtime/db_runtime_self.py#L574) |
| function | `supersede_runtime_self_authored_prompt_proposals_for_domain` | `(*, domain_key, exclude_proposal_id, updated_at, status_reason)` | Mark all live self-authored prompt proposals for a domain as superseded. | [src](../../../core/runtime/db_runtime_self.py#L610) |
| function | `upsert_runtime_self_narrative_continuity_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Insert or merge a self-narrative-continuity signal via the shared _upsert_signal. | [src](../../../core/runtime/db_runtime_self.py#L646) |
| function | `list_runtime_self_narrative_continuity_signals` | `(*, status=…, limit=…)` | Return self-narrative-continuity signals as row dicts, newest first. | [src](../../../core/runtime/db_runtime_self.py#L717) |
| function | `get_runtime_self_narrative_continuity_signal` | `(signal_id)` | Return the self-narrative-continuity signal for `signal_id` as a row dict, or None. | [src](../../../core/runtime/db_runtime_self.py#L766) |
| function | `update_runtime_self_narrative_continuity_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one self-narrative-continuity signal. | [src](../../../core/runtime/db_runtime_self.py#L805) |
| function | `supersede_runtime_self_narrative_continuity_signals_for_focus` | `(*, focus_key, exclude_signal_id, updated_at, status_reason)` | Mark all live self-narrative-continuity signals for a focus as superseded. | [src](../../../core/runtime/db_runtime_self.py#L841) |
| function | `upsert_runtime_selfhood_proposal` | `(*, proposal_id, proposal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a runtime selfhood proposal via the shared _upsert_signal. | [src](../../../core/runtime/db_runtime_self.py#L877) |
| function | `list_runtime_selfhood_proposals` | `(*, status=…, limit=…)` | Return runtime selfhood proposals as row dicts, newest first. | [src](../../../core/runtime/db_runtime_self.py#L948) |
| function | `get_runtime_selfhood_proposal` | `(proposal_id)` | Return the runtime selfhood proposal for `proposal_id` as a row dict, or None. | [src](../../../core/runtime/db_runtime_self.py#L997) |
| function | `update_runtime_selfhood_proposal_status` | `(proposal_id, *, status, updated_at, status_reason=…)` | Update status/status_reason/updated_at for one runtime selfhood proposal. | [src](../../../core/runtime/db_runtime_self.py#L1034) |
| function | `supersede_runtime_selfhood_proposals_for_domain` | `(*, domain_key, exclude_proposal_id, updated_at, status_reason)` | Mark all live runtime selfhood proposals for a domain as superseded. | [src](../../../core/runtime/db_runtime_self.py#L1070) |
| function | `_ensure_runtime_self_model_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_self.py#L1106) |
| function | `_ensure_runtime_self_authored_prompt_proposal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_self.py#L1147) |
| function | `_ensure_runtime_self_narrative_continuity_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_self.py#L1207) |
| function | `_ensure_runtime_selfhood_proposal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_self.py#L1250) |
| function | `_runtime_self_narrative_continuity_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_self.py#L1291) |
| function | `_runtime_self_model_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_self.py#L1324) |
| function | `_runtime_self_authored_prompt_proposal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_self.py#L1348) |
| function | `_runtime_selfhood_proposal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_self.py#L1374) |

## `core/runtime/db_runtime_self_review.py`
_Persistence for Jarvis' runtime self-review signal cluster._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_runtime_self_review_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_self_review.py#L22) |
| function | `_ensure_runtime_self_review_record_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_self_review.py#L63) |
| function | `_ensure_runtime_self_review_run_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_self_review.py#L104) |
| function | `_ensure_runtime_self_review_outcome_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_self_review.py#L145) |
| function | `_ensure_runtime_self_review_cadence_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_self_review.py#L186) |
| function | `_runtime_self_review_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_self_review.py#L227) |
| function | `_runtime_self_review_record_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_self_review.py#L251) |
| function | `_runtime_self_review_run_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_self_review.py#L275) |
| function | `_runtime_self_review_outcome_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_self_review.py#L299) |
| function | `_runtime_self_review_cadence_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_self_review.py#L323) |
| function | `upsert_runtime_self_review_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a runtime self-review signal into runtime_self_review_signals. | [src](../../../core/runtime/db_runtime_self_review.py#L347) |
| function | `list_runtime_self_review_signals` | `(*, status=…, limit=…)` | Return up to `limit` runtime self-review signals, newest first (ORDER BY id DESC). | [src](../../../core/runtime/db_runtime_self_review.py#L418) |
| function | `get_runtime_self_review_signal` | `(signal_id)` | Return the runtime self-review signal row dict for `signal_id`, or None if absent. | [src](../../../core/runtime/db_runtime_self_review.py#L467) |
| function | `update_runtime_self_review_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Set status/status_reason/updated_at on the signal `signal_id`. | [src](../../../core/runtime/db_runtime_self_review.py#L504) |
| function | `supersede_runtime_self_review_signals_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Mark all still-live signals in `domain_key` as 'superseded' except `exclude_signal_id`. | [src](../../../core/runtime/db_runtime_self_review.py#L541) |
| function | `upsert_runtime_self_review_record` | `(*, record_id, record_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a runtime self-review record into runtime_self_review_records. | [src](../../../core/runtime/db_runtime_self_review.py#L576) |
| function | `list_runtime_self_review_records` | `(*, status=…, limit=…)` | Return up to `limit` runtime self-review records, newest first (ORDER BY id DESC). | [src](../../../core/runtime/db_runtime_self_review.py#L646) |
| function | `get_runtime_self_review_record` | `(record_id)` | Return the runtime self-review record row dict for `record_id`, or None if absent. | [src](../../../core/runtime/db_runtime_self_review.py#L695) |
| function | `update_runtime_self_review_record_status` | `(record_id, *, status, updated_at, status_reason=…)` | Set status/status_reason/updated_at on the record `record_id`. | [src](../../../core/runtime/db_runtime_self_review.py#L732) |
| function | `supersede_runtime_self_review_records_for_domain` | `(*, domain_key, exclude_record_id, updated_at, status_reason)` | Mark all still-live records in `domain_key` as 'superseded' except `exclude_record_id`. | [src](../../../core/runtime/db_runtime_self_review.py#L769) |
| function | `upsert_runtime_self_review_run` | `(*, run_id, run_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, record_run_id=…, session_id=…)` | Insert or merge a runtime self-review run into runtime_self_review_runs. | [src](../../../core/runtime/db_runtime_self_review.py#L804) |
| function | `list_runtime_self_review_runs` | `(*, status=…, limit=…)` | Return up to `limit` runtime self-review runs, newest first (ORDER BY id DESC). | [src](../../../core/runtime/db_runtime_self_review.py#L874) |
| function | `get_runtime_self_review_run` | `(run_id)` | Return the runtime self-review run row dict for `run_id`, or None if absent. | [src](../../../core/runtime/db_runtime_self_review.py#L923) |
| function | `update_runtime_self_review_run_status` | `(run_id, *, status, updated_at, status_reason=…)` | Set status/status_reason/updated_at on the run `run_id`. | [src](../../../core/runtime/db_runtime_self_review.py#L960) |
| function | `supersede_runtime_self_review_runs_for_domain` | `(*, domain_key, exclude_run_id, updated_at, status_reason)` | Mark all still-live runs in `domain_key` as 'superseded' except `exclude_run_id`. | [src](../../../core/runtime/db_runtime_self_review.py#L997) |
| function | `upsert_runtime_self_review_outcome` | `(*, outcome_id, outcome_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, review_run_id=…, session_id=…)` | Insert or merge a runtime self-review outcome into runtime_self_review_outcomes. | [src](../../../core/runtime/db_runtime_self_review.py#L1032) |
| function | `list_runtime_self_review_outcomes` | `(*, status=…, outcome_type=…, exclude_outcome_types=…, limit=…)` | Return up to `limit` runtime self-review outcomes, newest first (ORDER BY id DESC). | [src](../../../core/runtime/db_runtime_self_review.py#L1102) |
| function | `get_runtime_self_review_outcome` | `(outcome_id)` | Return the runtime self-review outcome row dict for `outcome_id`, or None if absent. | [src](../../../core/runtime/db_runtime_self_review.py#L1170) |
| function | `update_runtime_self_review_outcome_status` | `(outcome_id, *, status, updated_at, status_reason=…)` | Set status/status_reason/updated_at on the outcome `outcome_id`. | [src](../../../core/runtime/db_runtime_self_review.py#L1207) |
| function | `supersede_runtime_self_review_outcomes_for_domain` | `(*, domain_key, exclude_outcome_id, updated_at, status_reason)` | Mark all still-live outcomes in `domain_key` as 'superseded' except `exclude_outcome_id`. | [src](../../../core/runtime/db_runtime_self_review.py#L1244) |
| function | `upsert_runtime_self_review_cadence_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert or merge a cadence signal into runtime_self_review_cadence_signals. | [src](../../../core/runtime/db_runtime_self_review.py#L1279) |
| function | `list_runtime_self_review_cadence_signals` | `(*, status=…, limit=…)` | Return up to `limit` cadence signals, newest first (ORDER BY id DESC). | [src](../../../core/runtime/db_runtime_self_review.py#L1349) |
| function | `get_runtime_self_review_cadence_signal` | `(signal_id)` | Return the cadence-signal row dict for `signal_id`, or None if absent. | [src](../../../core/runtime/db_runtime_self_review.py#L1398) |
| function | `update_runtime_self_review_cadence_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Set status/status_reason/updated_at on the cadence signal `signal_id`. | [src](../../../core/runtime/db_runtime_self_review.py#L1435) |
| function | `supersede_runtime_self_review_cadence_signals_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Mark all still-live cadence signals in `domain_key` as 'superseded' except `exclude_signal_id`. | [src](../../../core/runtime/db_runtime_self_review.py#L1472) |

## `core/runtime/db_runtime_signals.py`
_Persistence for the runtime learning/outcome signal tables._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_runtime_signals_tables` | `(conn)` | — | [src](../../../core/runtime/db_runtime_signals.py#L17) |
| function | `_runtime_action_outcome_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_signals.py#L116) |
| function | `_runtime_learning_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_signals.py#L143) |
| function | `recent_runtime_action_outcomes` | `(limit=…)` | — | [src](../../../core/runtime/db_runtime_signals.py#L164) |
| function | `recent_heartbeat_outcome_counts` | `(*, minutes=…)` | Antal udfald pr. status inden for de sidste ``minutes`` minutter. | [src](../../../core/runtime/db_runtime_signals.py#L190) |
| function | `count_recent_runtime_action_executions` | `(action_id, *, minutes=…)` | Antal udførelser/forsøg for ``action_id`` inden for de sidste ``minutes`` minutter. | [src](../../../core/runtime/db_runtime_signals.py#L221) |
| function | `recent_runtime_learning_signals` | `(limit=…)` | — | [src](../../../core/runtime/db_runtime_signals.py#L250) |
| function | `record_runtime_action_outcome` | `(*, action_id, decision_mode, decision_reason, decision_score, payload_json, result_status, result_summary, result_json, recorded_at, run_id=…, session_id=…)` | — | [src](../../../core/runtime/db_runtime_signals.py#L275) |
| function | `record_runtime_learning_signal` | `(*, outcome_id, source_action_id, target_action_id, target_family, target_domain, signal_key, signal_weight, signal_count, metadata_json, recorded_at)` | — | [src](../../../core/runtime/db_runtime_signals.py#L351) |
| function | `outcome_target` | `(status)` | Et udfalds retning som tal i [0,1]. Ukendt status giver 0.5 (neutral). | [src](../../../core/runtime/db_runtime_signals.py#L445) |
| function | `load_action_weights` | `(terms=…)` | Laese-vejen: persisterede vaegte pr. term (action_id). | [src](../../../core/runtime/db_runtime_signals.py#L450) |
| function | `apply_action_weight_update` | `(*, term, outcome_status, recorded_at)` | Skrive-vejen: udfaldet flytter vaegten — UPDATE, ikke INSERT. | [src](../../../core/runtime/db_runtime_signals.py#L480) |

## `core/runtime/db_runtime_tasks.py`
_Persistence for the `runtime_tasks` table — Jarvis' durable task queue._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_omdoeb_run_id_til_origin_ref` | `(conn)` | Kolonnen hed `run_id` og indeholdt ikke et run. | [src](../../../core/runtime/db_runtime_tasks.py#L13) |
| function | `_tilfoej_lease_kolonne` | `(conn)` | — | [src](../../../core/runtime/db_runtime_tasks.py#L45) |
| function | `_tilfoej_arbejdsfingeraftryk` | `(conn)` | Arbejdsidentitet + unik-indeks: to workers kan ikke begge eje samme handling. | [src](../../../core/runtime/db_runtime_tasks.py#L53) |
| function | `lease_expiry_from` | `(now_iso, seconds=…)` | — | [src](../../../core/runtime/db_runtime_tasks.py#L74) |
| function | `ensure_runtime_tasks_tables` | `(conn)` | — | [src](../../../core/runtime/db_runtime_tasks.py#L80) |
| function | `_runtime_task_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_tasks.py#L123) |
| function | `create_runtime_task` | `(*, task_id, kind, origin, status, goal, scope=…, priority=…, flow_id=…, session_id=…, origin_ref=…, owner=…, retry_at=…, blocked_reason=…, result_summary=…, artifact_ref=…, work_fingerprint=…, created_at, updated_at)` | — | [src](../../../core/runtime/db_runtime_tasks.py#L146) |
| function | `get_runtime_task` | `(task_id)` | — | [src](../../../core/runtime/db_runtime_tasks.py#L220) |
| function | `list_runtime_tasks` | `(*, status=…, kind=…, limit=…)` | — | [src](../../../core/runtime/db_runtime_tasks.py#L254) |
| function | `update_runtime_task` | `(task_id, *, status=…, flow_id=…, session_id=…, origin_ref=…, owner=…, retry_at=…, blocked_reason=…, result_summary=…, artifact_ref=…, updated_at)` | — | [src](../../../core/runtime/db_runtime_tasks.py#L301) |
| function | `claim_runtime_task` | `(task_id, *, owner, updated_at)` | Atomisk compare-and-set: queued -> running med lease. None hvis tabt. | [src](../../../core/runtime/db_runtime_tasks.py#L362) |
| function | `reap_expired_runtime_task_leases` | `(*, now_iso)` | Requeue `running`-rækker hvis lease er udløbet eller manglende (arv). | [src](../../../core/runtime/db_runtime_tasks.py#L381) |

## `core/runtime/db_runtime_temporal_memory_signals.py`
_Persistence for Jarvis' runtime temporal/memory-* signal cluster._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `upsert_runtime_temporal_recurrence_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert-or-merge a temporal-recurrence signal into | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L35) |
| function | `list_runtime_temporal_recurrence_signals` | `(*, status=…, limit=…)` | Return temporal-recurrence signals as row dicts, newest first, optionally | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L106) |
| function | `get_runtime_temporal_recurrence_signal` | `(signal_id)` | Return the temporal-recurrence signal with this signal_id as a row dict, | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L153) |
| function | `update_runtime_temporal_recurrence_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Set status/status_reason/updated_at on the temporal-recurrence signal | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L191) |
| function | `supersede_runtime_temporal_recurrence_signals_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Mark all still-live (active/softening/stale) temporal-recurrence signals | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L226) |
| function | `_ensure_runtime_temporal_recurrence_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L260) |
| function | `_runtime_temporal_recurrence_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L301) |
| function | `upsert_runtime_remembered_fact_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert-or-merge a remembered-fact signal into | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L325) |
| function | `list_runtime_remembered_fact_signals` | `(*, status=…, limit=…)` | Return remembered-fact signals as row dicts, newest first, optionally | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L396) |
| function | `get_runtime_remembered_fact_signal` | `(signal_id)` | Return the remembered-fact signal with this signal_id as a row dict, or | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L443) |
| function | `update_runtime_remembered_fact_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Set status/status_reason/updated_at on the remembered-fact signal with | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L481) |
| function | `supersede_runtime_remembered_fact_signals_for_dimension` | `(*, dimension_key, exclude_signal_id, updated_at, status_reason)` | Mark all still-live (active/softening/stale) remembered-fact signals | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L516) |
| function | `_ensure_runtime_remembered_fact_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L550) |
| function | `_runtime_remembered_fact_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L591) |
| function | `upsert_runtime_memory_md_update_proposal` | `(*, proposal_id, proposal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, support_count, session_count, created_at, updated_at, status_reason=…, run_id=…, session_id=…)` | Insert-or-merge a MEMORY.md-update proposal into | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L615) |
| function | `list_runtime_memory_md_update_proposals` | `(*, status=…, limit=…)` | Return MEMORY.md-update proposals as row dicts, newest first, optionally | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L686) |
| function | `get_runtime_memory_md_update_proposal` | `(proposal_id)` | Return the MEMORY.md-update proposal with this proposal_id as a row dict, | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L733) |
| function | `update_runtime_memory_md_update_proposal_status` | `(proposal_id, *, status, updated_at, status_reason=…)` | Set status/status_reason/updated_at on the MEMORY.md-update proposal with | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L771) |
| function | `supersede_runtime_memory_md_update_proposals_for_dimension` | `(*, dimension_key, exclude_proposal_id, updated_at, status_reason)` | Mark all still-live (fresh/active/fading/stale) MEMORY.md-update | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L806) |
| function | `_ensure_runtime_memory_md_update_proposal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L840) |
| function | `_runtime_memory_md_update_proposal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L881) |
| function | `upsert_runtime_release_marker_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Insert-or-merge a release-marker signal into | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L905) |
| function | `list_runtime_release_marker_signals` | `(*, status=…, limit=…)` | Return release-marker signals as row dicts, newest first, optionally | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L976) |
| function | `get_runtime_release_marker_signal` | `(signal_id)` | Return the release-marker signal with this signal_id as a row dict, or | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1023) |
| function | `update_runtime_release_marker_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Set status/status_reason/updated_at on the release-marker signal with | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1061) |
| function | `supersede_runtime_release_marker_signals_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Mark all still-live (active/softening/stale) release-marker signals whose | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1096) |
| function | `_ensure_runtime_release_marker_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1130) |
| function | `_runtime_release_marker_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1171) |
| function | `upsert_runtime_selective_forgetting_candidate` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Insert-or-merge a selective-forgetting candidate into | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1195) |
| function | `list_runtime_selective_forgetting_candidates` | `(*, status=…, limit=…)` | Return selective-forgetting candidates as row dicts, newest first, | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1266) |
| function | `get_runtime_selective_forgetting_candidate` | `(signal_id)` | Return the selective-forgetting candidate with this signal_id as a row | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1314) |
| function | `update_runtime_selective_forgetting_candidate_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Set status/status_reason/updated_at on the selective-forgetting candidate | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1354) |
| function | `supersede_runtime_selective_forgetting_candidates_for_domain` | `(*, domain_key, exclude_signal_id, updated_at, status_reason)` | Mark all still-live (active/softening/stale) selective-forgetting | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1389) |
| function | `_ensure_runtime_selective_forgetting_candidate_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1423) |
| function | `_runtime_selective_forgetting_candidate_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1466) |
| function | `upsert_runtime_regulation_homeostasis_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Insert-or-merge a regulation/homeostasis signal into | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1492) |
| function | `list_runtime_regulation_homeostasis_signals` | `(*, status=…, limit=…)` | Return regulation/homeostasis signals as row dicts, newest first, | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1563) |
| function | `get_runtime_regulation_homeostasis_signal` | `(signal_id)` | Return the regulation/homeostasis signal with this signal_id as a row | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1611) |
| function | `update_runtime_regulation_homeostasis_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Set status/status_reason/updated_at on the regulation/homeostasis signal | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1651) |
| function | `supersede_runtime_regulation_homeostasis_signals_for_focus` | `(*, focus_key, exclude_signal_id, updated_at, status_reason)` | Mark all still-live (active/stale) regulation/homeostasis signals whose | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1686) |
| function | `_ensure_runtime_regulation_homeostasis_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1720) |
| function | `_runtime_regulation_homeostasis_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1763) |
| function | `upsert_runtime_temperament_tendency_signal` | `(*, signal_id, signal_type, canonical_key, status, title, summary, rationale, source_kind, confidence, evidence_summary, support_summary, status_reason=…, run_id=…, session_id=…, support_count=…, session_count=…, created_at, updated_at)` | Insert-or-merge a temperament-tendency signal into | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1789) |
| function | `list_runtime_temperament_tendency_signals` | `(*, status=…, limit=…)` | Return temperament-tendency signals as row dicts, newest first, | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1860) |
| function | `get_runtime_temperament_tendency_signal` | `(signal_id)` | Return the temperament-tendency signal with this signal_id as a row dict, | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1908) |
| function | `update_runtime_temperament_tendency_signal_status` | `(signal_id, *, status, updated_at, status_reason=…)` | Set status/status_reason/updated_at on the temperament-tendency signal | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1946) |
| function | `supersede_runtime_temperament_tendency_signals_for_focus` | `(*, focus_key, exclude_signal_id, updated_at, status_reason)` | Mark all still-live (active/softening/stale) temperament-tendency signals | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L1981) |
| function | `_ensure_runtime_temperament_tendency_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L2015) |
| function | `_runtime_temperament_tendency_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_runtime_temporal_memory_signals.py#L2056) |

## `core/runtime/db_scheduled_tasks.py`
_Scheduled tasks — durable one-shot reminder store with Unified Inbox M2/M3 binding._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ejere` | `(owner_id)` | (ejer, *verificerede aliaser) når flaget ``inbox_alias_laesning`` er tændt; ellers kun ejeren (uændret adfærd). | [src](../../../core/runtime/db_scheduled_tasks.py#L60) |
| function | `_dedicated_connection` | `()` | Dedicated non-pooled connection for writer fences and isolated reads. | [src](../../../core/runtime/db_scheduled_tasks.py#L65) |
| function | `_ensure_scheduled_tasks_table` | `(conn)` | — | [src](../../../core/runtime/db_scheduled_tasks.py#L74) |
| function | `_row_get` | `(row, key, default=…)` | Safe column access — returns default if column missing from row. | [src](../../../core/runtime/db_scheduled_tasks.py#L136) |
| function | `_parse_receipts` | `(raw)` | — | [src](../../../core/runtime/db_scheduled_tasks.py#L144) |
| function | `_scheduled_task_from_row` | `(row)` | — | [src](../../../core/runtime/db_scheduled_tasks.py#L158) |
| function | `_is_valid_aware_iso` | `(value)` | — | [src](../../../core/runtime/db_scheduled_tasks.py#L206) |
| function | `is_bound_reminder_row` | `(task)` | Return True iff row carries complete durable M2/M3 home + authority fields. | [src](../../../core/runtime/db_scheduled_tasks.py#L216) |
| function | `read_scheduled_task_readonly` | `(task_id, conn=…)` | Pure-SELECT task lookup. Zero DDL and zero writes. | [src](../../../core/runtime/db_scheduled_tasks.py#L243) |
| function | `_verify_durable_scope_on_conn` | `(conn, scope, durable_role)` | Re-verify durable user, role, workspace, and session on the active connection. | [src](../../../core/runtime/db_scheduled_tasks.py#L268) |
| function | `_task_matches_exact_scope` | `(task, scope, durable_role)` | — | [src](../../../core/runtime/db_scheduled_tasks.py#L308) |
| function | `_scope_from_task` | `(task)` | — | [src](../../../core/runtime/db_scheduled_tasks.py#L325) |
| function | `_inspect_inbox_claim_fence` | `(conn, *, owner_id, task_id, occurrence_id=…, inbox_kilde_id=…)` | Pure-SELECT inbox fence lookup scoped strictly to this reminder's keys/task_id. | [src](../../../core/runtime/db_scheduled_tasks.py#L338) |
| function | `_has_blocking_inbox_claim` | `(rows, now_iso)` | — | [src](../../../core/runtime/db_scheduled_tasks.py#L408) |
| function | `create_scheduled_task` | `(*, task_id, focus, source=…, run_at, created_at, updated_at, session_id=…)` | Legacy compatibility insert (leaves M2/M3 binding fields unset/unbound). | [src](../../../core/runtime/db_scheduled_tasks.py#L432) |
| function | `create_bound_scheduled_task` | `(*, task_id, focus, source, run_at, expires_at, due_timezone, created_at, updated_at, scope, durable_role, delivery_mode, occurrence_id, authority_ref, lineage, mirror_opt_in=…, max_pending=…)` | Atomically validate scope/dedup/cap and persist an immutable bound reminder. | [src](../../../core/runtime/db_scheduled_tasks.py#L456) |
| function | `get_scheduled_task` | `(task_id)` | Pure-SELECT task lookup. Zero DDL and zero writes. | [src](../../../core/runtime/db_scheduled_tasks.py#L600) |
| function | `get_due_scheduled_tasks` | `(now_iso)` | DDL-free pure-SELECT poller read of due pending reminders. | [src](../../../core/runtime/db_scheduled_tasks.py#L605) |
| function | `mark_scheduled_task_registered` | `(task_id, *, occurrence_id, revision, inbox_kilde_id, registered_at, updated_at)` | Fence registration under BEGIN IMMEDIATE with fresh live scope + inbox row proof. | [src](../../../core/runtime/db_scheduled_tasks.py#L624) |
| function | `reserve_notify_inflight` | `(task_id, *, occurrence_id, revision, now_iso)` | Atomically reserve occurrence-specific notify_inflight before external send. | [src](../../../core/runtime/db_scheduled_tasks.py#L709) |
| function | `finalize_notify_inflight` | `(task_id, *, occurrence_id, revision, attempt_key, outcome, reason=…, now_iso, max_no_effect_retries=…)` | Finalize notify_inflight under fresh live authority; unknown outcomes park needs_reconcile. | [src](../../../core/runtime/db_scheduled_tasks.py#L773) |
| function | `mark_scheduled_task_needs_reconcile` | `(task_id, *, occurrence_id, revision, reason, updated_at, expected_statuses=…)` | — | [src](../../../core/runtime/db_scheduled_tasks.py#L885) |
| function | `record_scheduled_task_dispatch_error` | `(task_id, *, occurrence_id, revision, dispatch_state, error, updated_at)` | — | [src](../../../core/runtime/db_scheduled_tasks.py#L917) |
| function | `mark_scheduled_task_parked` | `(task_id, *, occurrence_id, revision, reason, updated_at, expected_statuses=…)` | — | [src](../../../core/runtime/db_scheduled_tasks.py#L949) |
| function | `mark_scheduled_task_expired` | `(task_id, *, occurrence_id, revision, expired_at, updated_at)` | — | [src](../../../core/runtime/db_scheduled_tasks.py#L986) |
| function | `update_scheduled_task_mirror_status` | `(task_id, *, mirror_status, updated_at)` | — | [src](../../../core/runtime/db_scheduled_tasks.py#L1028) |
| function | `mark_scheduled_task_fired` | `(task_id, fired_at, updated_at)` | Fenced legacy writer: can only affect unbound legacy pending rows (revision=0). | [src](../../../core/runtime/db_scheduled_tasks.py#L1049) |
| function | `mark_scheduled_task_cancelled` | `(task_id, cancelled_at, updated_at)` | Fenced legacy writer: can only affect unbound legacy pending rows (revision=0). | [src](../../../core/runtime/db_scheduled_tasks.py#L1069) |
| function | `cancel_bound_scheduled_task` | `(task_id, *, scope, durable_role, cancelled_at)` | Atomically cancel a reminder within exact home/role while enforcing claim fences. | [src](../../../core/runtime/db_scheduled_tasks.py#L1090) |
| function | `edit_bound_scheduled_task` | `(task_id, *, scope, durable_role, focus=…, run_at=…, expires_at=…, delivery_mode=…, due_timezone=…, updated_at)` | Edit a pending un-registered reminder with explicit revision/authority update. | [src](../../../core/runtime/db_scheduled_tasks.py#L1237) |
| function | `update_scheduled_task` | `(task_id, *, focus=…, run_at=…, updated_at)` | Legacy compatibility wrapper — delegates to verified scoped revision edit. | [src](../../../core/runtime/db_scheduled_tasks.py#L1414) |
| function | `list_scheduled_tasks_for_scope` | `(scope, *, limit=…, status=…, statuses=…)` | List bound scheduled tasks strictly for one exact verified Chat/Code home. | [src](../../../core/runtime/db_scheduled_tasks.py#L1438) |
| function | `count_scheduled_tasks_for_scope` | `(scope, status=…)` | — | [src](../../../core/runtime/db_scheduled_tasks.py#L1483) |
| function | `list_scheduled_tasks` | `(limit=…, status=…)` | List scheduled tasks strictly scoped to the verified current Chat/Code home. | [src](../../../core/runtime/db_scheduled_tasks.py#L1515) |
| function | `count_scheduled_tasks` | `(status=…)` | Count scheduled tasks, optionally filtered by status. Observability helper. | [src](../../../core/runtime/db_scheduled_tasks.py#L1529) |

## `core/runtime/db_schema.py`
_Schema layer for core.runtime.db — init_db + all _ensure_*/_migrate_* helpers._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_multiuser_columns` | `(conn)` | Additive: tag scheduling tables with scheduled_for_user_id + | [src](../../../core/runtime/db_schema.py#L90) |
| function | `_ensure_user_scope_154` | `(conn)` | Additivt: tilføj user_id-kolonne + BACKFILL eksisterende NULL-rækker til | [src](../../../core/runtime/db_schema.py#L144) |
| function | `_migrate_default_workspace_to_bjorn` | `(conn)` | Flyt rækker skrevet under ``default`` til ``bjorn`` — ejerens workspace. | [src](../../../core/runtime/db_schema.py#L190) |
| function | `_ensure_skill_audit_table` | `(conn)` | Create skill_audit_log table for skills versionering (C1). | [src](../../../core/runtime/db_schema.py#L230) |
| function | `_ensure_skill_usage_table` | `(conn)` | Create skill_usage_stats table for auto-learning (C4). | [src](../../../core/runtime/db_schema.py#L253) |
| function | `_ensure_chat_session_workspace_columns` | `(conn)` | Tilføj nyere sessionfelter idempotent. | [src](../../../core/runtime/db_schema.py#L283) |
| function | `_ensure_notification_tables` | `(conn)` | Unified notification routing (spec 2026-06-20 §3.1): per-bruger-præferencer | [src](../../../core/runtime/db_schema.py#L324) |
| function | `_ensure_chat_flow_preferences_table` | `(conn)` | Per-authenticated-user Desk Chat presentation preferences. | [src](../../../core/runtime/db_schema.py#L397) |
| function | `_ensure_security_guard_tables` | `(conn)` | Identity-verification-guard & abuse-monitoring (spec 2026-06-21). Idempotent. | [src](../../../core/runtime/db_schema.py#L441) |
| function | `init_db` | `()` | — | [src](../../../core/runtime/db_schema.py#L488) |
| function | `_ensure_decision_trigger_column` | `(conn)` | Add behavioral_decisions.trigger_name column and wire known decisions. | [src](../../../core/runtime/db_schema.py#L1222) |
| function | `_ensure_decision_scope_column` | `(conn)` | Add ``behavioral_decisions.scope_tools`` — hvilke værktøjer en beslutning gælder. | [src](../../../core/runtime/db_schema.py#L1256) |
| function | `_ensure_chat_messages_reasoning_column` | `(conn)` | Add chat_messages.reasoning_content column. Idempotent. | [src](../../../core/runtime/db_schema.py#L1285) |
| function | `_ensure_chat_messages_content_json_column` | `(conn)` | Add chat_messages.content_json column. Idempotent. | [src](../../../core/runtime/db_schema.py#L1311) |
| function | `_ensure_chat_messages_encrypted_column` | `(conn)` | Tilføj `chat_messages.encrypted`. Idempotent. (Spec §16.2, task 3.3.) | [src](../../../core/runtime/db_schema.py#L1324) |
| function | `_ensure_chat_messages_run_id_column` | `(conn)` | Tilfoej `chat_messages.run_id`. Idempotent. | [src](../../../core/runtime/db_schema.py#L1345) |
| function | `_ensure_causal_edges_table` | `(conn)` | Create causal_edges table for the causal graph layer. | [src](../../../core/runtime/db_schema.py#L1367) |
| function | `_ensure_tool_router_tables` | `(conn)` | — | [src](../../../core/runtime/db_schema.py#L1404) |
| function | `_ensure_counterfactuals_table` | `(conn)` | Create counterfactuals table with UNIQUE(cf_key) constraint. | [src](../../../core/runtime/db_schema.py#L1444) |
| function | `_ensure_absence_traces_table` | `(conn)` | Create absence_traces table for Lag 11 forgetting (added 2026-05-10). | [src](../../../core/runtime/db_schema.py#L1482) |
| function | `_ensure_reasoning_conclusions_table` | `(conn)` | Create reasoning_conclusions table for Phase 1 Generalized Learning. | [src](../../../core/runtime/db_schema.py#L1520) |
| function | `_ensure_soft_deleted_at_columns` | `(conn)` | Add soft_deleted_at column to episodic tables (Lag 11 Phase 1). | [src](../../../core/runtime/db_schema.py#L1562) |
| function | `_ensure_dream_bias_active_table` | `(conn)` | Create dream_bias_active table for Lag 2 dream-bias (added 2026-05-10). | [src](../../../core/runtime/db_schema.py#L1595) |
| function | `_ensure_user_temperature_active_table` | `(conn)` | Create user_temperature_active table for Lag 10 (added 2026-05-10). | [src](../../../core/runtime/db_schema.py#L1635) |
| function | `_ensure_experience_episodes_table` | `(conn)` | Append-only log of (context, tool_choice, outcome) episodes. | [src](../../../core/runtime/db_schema.py#L1691) |
| function | `_ensure_tool_intent_approval_request_columns` | `(conn)` | — | [src](../../../core/runtime/db_schema.py#L1747) |
| function | `_ensure_runtime_webchat_execution_pilot_table` | `(conn)` | — | [src](../../../core/runtime/db_schema.py#L1805) |
| function | `_migrate_chronicle_table_add_affective_signature` | `()` | Add affective_signature column to existing tables missing it. | [src](../../../core/runtime/db_schema.py#L1847) |

## `core/runtime/db_self_repair.py`
_DB helpers for self_repair_patterns + self_repair_attempts tables._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_self_repair_tables` | `(conn)` | — | [src](../../../core/runtime/db_self_repair.py#L14) |
| function | `insert_self_repair_pattern` | `(*, pattern_id, name, trigger_event_kind, trigger_match_json=…, action_type, action_params_json=…, enabled=…, cooldown_seconds=…, max_attempts_per_window=…, window_seconds=…, auto_disable_after_escalations=…, auto_disable_window_hours=…, source=…, source_evidence_json=…)` | UPSERT a self-repair pattern. Idempotent on pattern_id. | [src](../../../core/runtime/db_self_repair.py#L104) |
| function | `get_self_repair_pattern` | `(pattern_id)` | — | [src](../../../core/runtime/db_self_repair.py#L173) |
| function | `list_self_repair_patterns` | `(*, enabled=…, trigger_event_kind=…)` | — | [src](../../../core/runtime/db_self_repair.py#L183) |
| function | `update_self_repair_pattern` | `(pattern_id, **fields)` | Update specific fields. Supports `<field>_increment` for atomic counters. | [src](../../../core/runtime/db_self_repair.py#L206) |
| function | `delete_self_repair_pattern` | `(pattern_id)` | — | [src](../../../core/runtime/db_self_repair.py#L247) |
| function | `insert_self_repair_attempt` | `(*, pattern_id, attempted_at, triggered_by_event_id, outcome, error_summary, elapsed_ms)` | — | [src](../../../core/runtime/db_self_repair.py#L257) |
| function | `count_recent_attempts` | `(*, pattern_id, since_iso, outcome=…)` | — | [src](../../../core/runtime/db_self_repair.py#L287) |
| function | `list_recent_self_repair_attempts` | `(*, pattern_id=…, limit=…)` | — | [src](../../../core/runtime/db_self_repair.py#L305) |
| function | `_pattern_row_to_dict` | `(row)` | — | [src](../../../core/runtime/db_self_repair.py#L336) |

## `core/runtime/db_sensory.py`
_Sensory memories — persistent archive of Jarvis's sensory experiences._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_scope` | `()` | Bruger-id til streng per-bruger-scope (#154). "" = ingen scope (fallback). | [src](../../../core/runtime/db_sensory.py#L23) |
| function | `_scope_ids` | `()` | Alle user_id-former der hører til den aktuelle bruger. | [src](../../../core/runtime/db_sensory.py#L29) |
| function | `_scope_clause` | `(clauses, params)` | Tilføj ``user_id IN (...)`` for alle brugerens identiteter, hvis nogen. | [src](../../../core/runtime/db_sensory.py#L67) |
| function | `_now_iso` | `()` | — | [src](../../../core/runtime/db_sensory.py#L75) |
| function | `_ensure_sensory_memories_table` | `(conn)` | — | [src](../../../core/runtime/db_sensory.py#L79) |
| function | `insert_sensory_memory` | `(*, modality, content, mood_tone=…, metadata=…, embedding=…, timestamp=…)` | — | [src](../../../core/runtime/db_sensory.py#L104) |
| function | `_row_to_dict` | `(row)` | — | [src](../../../core/runtime/db_sensory.py#L139) |
| function | `list_sensory_memories` | `(*, modality=…, limit=…, offset=…, since=…)` | — | [src](../../../core/runtime/db_sensory.py#L160) |
| function | `search_sensory_memories` | `(*, query, modality=…, limit=…)` | Simple LIKE-based substring search over content and mood_tone. | [src](../../../core/runtime/db_sensory.py#L188) |
| function | `count_sensory_memories` | `(*, modality=…)` | — | [src](../../../core/runtime/db_sensory.py#L218) |
| function | `get_sensory_memory` | `(memory_id)` | — | [src](../../../core/runtime/db_sensory.py#L232) |

## `core/runtime/db_session_ledger.py`
_Append-only session-ledger — Fase 1 af DeepSeek-harness-spec'en._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/runtime/db_session_ledger.py#L60) |
| function | `_iso` | `(dt)` | — | [src](../../../core/runtime/db_session_ledger.py#L64) |
| function | `_ensure_session_ledger_table` | `(conn)` | — | [src](../../../core/runtime/db_session_ledger.py#L68) |
| function | `acquire_write_lease` | `(session_id, *, owner, ttl_s=…, now=…)` | Tag skrive-ejerskabet over én session. Returnér møntet, eller None. | [src](../../../core/runtime/db_session_ledger.py#L124) |
| function | `release_write_lease` | `(session_id, *, owner, token)` | Giv ejerskabet fra sig. Kun den nuværende ejer med den rigtige mønt kan. | [src](../../../core/runtime/db_session_ledger.py#L166) |
| function | `lease_state` | `(session_id)` | Diagnostik: hvem ejer sessionen, med hvilken mønt, hvor længe. | [src](../../../core/runtime/db_session_ledger.py#L181) |
| class | `LeaseLost` | `` | Skrivningen blev afvist: leasen er væk eller møntet er forældet. | [src](../../../core/runtime/db_session_ledger.py#L200) |
| function | `append_prepared_events` | `(conn, session_id, *, owner, token, events, keys, members, now=…, expected_session_generation=…, expected_session_owner=…, expected_session_workspace=…)` | Append a fenced batch inside the caller's existing transaction. | [src](../../../core/runtime/db_session_ledger.py#L204) |
| function | `append_session_events` | `(session_id, *, owner, token, events, now=…, expected_session_generation=…, expected_session_owner=…, expected_session_workspace=…)` | Tilføj hændelser ATOMISK og IDEMPOTENT. | [src](../../../core/runtime/db_session_ledger.py#L310) |
| function | `_annoncer` | `(session_id, skrevet, seq)` | Fortæl bussen at der er kommet hændelser — EFTER commit, og aldrig fatalt. | [src](../../../core/runtime/db_session_ledger.py#L410) |
| function | `append_unowned` | `(session_id, *, events, now=…)` | Tilføj hændelser i ÉN transaktion, uden lease. Kun for skygge-sessioner. | [src](../../../core/runtime/db_session_ledger.py#L434) |
| function | `read_session_events` | `(session_id, *, from_seq=…, to_seq=…, safe_stamped=…, require_known_scope=…)` | Læs hændelser i rækkefølge. Halvåbent interval: (from_seq, to_seq]. | [src](../../../core/runtime/db_session_ledger.py#L530) |
| function | `current_seq` | `(session_id)` | Sessionens højeste sekvensnummer — 0 hvis ledgeren er tom for den. | [src](../../../core/runtime/db_session_ledger.py#L578) |
| function | `_parse` | `(value)` | — | [src](../../../core/runtime/db_session_ledger.py#L589) |
| function | `_ensure_storage_mode_column` | `(conn)` | — | [src](../../../core/runtime/db_session_ledger.py#L615) |
| function | `storage_mode` | `(session_id, *, conn=…)` | Hvilken kilde er kanonisk for denne session? | [src](../../../core/runtime/db_session_ledger.py#L624) |
| function | `_storage_mode_on` | `(conn, session_id)` | — | [src](../../../core/runtime/db_session_ledger.py#L645) |
| function | `advance_storage_mode` | `(session_id, *, to)` | Ryk EN session fremad. Envejs — der er ingen vej tilbage. | [src](../../../core/runtime/db_session_ledger.py#L657) |
| function | `abandon_shadow` | `(session_id)` | Sluk skyggen igen: `shadow` → `legacy`. Aldrig fra `ledger`. | [src](../../../core/runtime/db_session_ledger.py#L684) |

## `core/runtime/db_tempo.py`
_TTFT og tok/s pr. run — målt hos OS, gemt så det kan måles over tid._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure` | `(conn)` | — | [src](../../../core/runtime/db_tempo.py#L36) |
| function | `gem` | `(run_id, *, ttft_ms, tok_per_sek, output_tokens=…)` | Gem én måling. Returnerer True hvis den landede. | [src](../../../core/runtime/db_tempo.py#L54) |
| function | `seneste` | `(*, limit=…)` | De nyeste målinger, nyeste først. | [src](../../../core/runtime/db_tempo.py#L100) |

## `core/runtime/db_user_contradiction.py`
_DB helpers for user_contradictions + user_statements tables._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_user_contradiction_tables` | `(conn)` | — | [src](../../../core/runtime/db_user_contradiction.py#L19) |
| function | `upsert_user_statement` | `(*, statement_id, user_id, text, topic, session_id, source, created_at, updated_at)` | Gem eller opdater et user statement. | [src](../../../core/runtime/db_user_contradiction.py#L72) |
| function | `get_user_statement_by_text` | `(*, text, user_id=…, topic=…)` | Find et eksisterende statement med samme tekst (case-insensitive). | [src](../../../core/runtime/db_user_contradiction.py#L148) |
| function | `list_user_statements` | `(*, user_id=…, topic=…, limit=…)` | Hent statements for en bruger, filtreret på topic hvis angivet. | [src](../../../core/runtime/db_user_contradiction.py#L175) |
| function | `insert_user_contradiction` | `(*, contradiction_id, user_id, statement_a_id, statement_a_text, statement_a_source, statement_a_created_at, statement_b_text, statement_b_source, statement_b_created_at, topic, overlap_tokens, created_at, updated_at)` | Gem en fundet bruger-modsigelse. | [src](../../../core/runtime/db_user_contradiction.py#L211) |
| function | `list_user_contradictions` | `(*, user_id=…, topic=…, limit=…, status=…)` | Hent lagrede modsigelser for en bruger. | [src](../../../core/runtime/db_user_contradiction.py#L262) |
| function | `update_user_contradiction_status` | `(*, contradiction_id, status, notes=…, updated_at=…)` | Opdater status på en modsigelse (fx 'resolved' eller 'dismissed'). | [src](../../../core/runtime/db_user_contradiction.py#L309) |

## `core/runtime/db_user_temperature.py`
_DB helpers for user_temperature_active (Lag 10 user temperature field)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/runtime/db_user_temperature.py#L16) |
| function | `upsert_active_field` | `(*, workspace_id, struct, struct_signals, llm, combined, baseline)` | INSERT or UPDATE the single active field row for a workspace. | [src](../../../core/runtime/db_user_temperature.py#L20) |
| function | `get_active_field_raw` | `(*, workspace_id)` | Read the active field row, parsed JSON columns expanded. | [src](../../../core/runtime/db_user_temperature.py#L106) |
| function | `set_llm_trigger_pending` | `(*, workspace_id)` | Mark LLM stream as needing a refresh on next daemon cycle. | [src](../../../core/runtime/db_user_temperature.py#L156) |
| function | `consume_llm_trigger_pending` | `(*, workspace_id)` | Read+clear the trigger flag atomically. Returns True if was pending. | [src](../../../core/runtime/db_user_temperature.py#L169) |

## `core/runtime/db_users.py`
_DB helpers for users-tabellen (spec 2026-06-15)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_users_table` | `(conn)` | — | [src](../../../core/runtime/db_users.py#L23) |
| function | `_create_users_table` | `(conn)` | Idempotent: brugerstyring. Følsomme felter lagres krypteret | [src](../../../core/runtime/db_users.py#L33) |
| function | `get_user_row_by_google_email_hash` | `(h)` | — | [src](../../../core/runtime/db_users.py#L76) |
| function | `_ensure_google_links_table` | `(conn)` | — | [src](../../../core/runtime/db_users.py#L94) |
| function | `set_google_link` | `(email_hash, user_id, role, updated_at)` | — | [src](../../../core/runtime/db_users.py#L108) |
| function | `get_google_link` | `(email_hash)` | — | [src](../../../core/runtime/db_users.py#L123) |
| function | `has_google_link_for_user` | `(user_id)` | Har brugeren (user_id) en Google-konto linket? (vedvarende indikator). | [src](../../../core/runtime/db_users.py#L135) |
| function | `update_google_link_role` | `(user_ids, role)` | Opdatér rollen på alle Google-links der peger på en af `user_ids`. | [src](../../../core/runtime/db_users.py#L147) |
| function | `insert_user_row` | `(*, user_id, email_hash, email_enc, name, role, workspace, password_hash, discord_id_enc, totp_seed_enc, created_at, updated_at)` | — | [src](../../../core/runtime/db_users.py#L173) |
| function | `get_user_row` | `(user_id)` | — | [src](../../../core/runtime/db_users.py#L194) |
| function | `get_user_row_by_email_hash` | `(email_hash)` | — | [src](../../../core/runtime/db_users.py#L201) |
| function | `get_user_row_by_workspace` | `(workspace)` | Opslag pr. workspace-mappenavn (omvendt lookup). Bruges af cutover-resolveren | [src](../../../core/runtime/db_users.py#L208) |
| function | `update_user_row` | `(user_id, fields)` | — | [src](../../../core/runtime/db_users.py#L234) |
| function | `soft_delete_user_row` | `(user_id, *, deleted_at)` | — | [src](../../../core/runtime/db_users.py#L247) |
| function | `hard_delete_user_row` | `(user_id)` | — | [src](../../../core/runtime/db_users.py#L251) |
| function | `list_user_rows` | `(*, include_deleted=…)` | — | [src](../../../core/runtime/db_users.py#L259) |

## `core/runtime/db_view_requests.py`
_Visnings-forespørgsler: Jarvis spørger desk, desk SVARER._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_laes` | `()` | — | [src](../../../core/runtime/db_view_requests.py#L36) |
| function | `_gem` | `(tilstand)` | — | [src](../../../core/runtime/db_view_requests.py#L44) |
| function | `opret` | `(op, args, *, session_id)` | — | [src](../../../core/runtime/db_view_requests.py#L48) |
| function | `ventende` | `()` | Ubesvarede, ikke-forældede forespørgsler. | [src](../../../core/runtime/db_view_requests.py#L66) |
| function | `hent` | `(request_id)` | — | [src](../../../core/runtime/db_view_requests.py#L73) |
| function | `svar` | `(request_id, resultat)` | Desk svarer. Kun én gang: et andet vindue må ikke overskrive svaret. | [src](../../../core/runtime/db_view_requests.py#L80) |
| function | `vent_paa_svar` | `(request_id, *, frist_s, interval_s=…)` | — | [src](../../../core/runtime/db_view_requests.py#L94) |

## `core/runtime/db_visible.py`
_Persistence for the visible-lane projection tables._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_visible_tables` | `(conn)` | — | [src](../../../core/runtime/db_visible.py#L16) |
| function | `_run_user_scope` | `(user_id, include_unassigned)` | WHERE-fragment + parametre for bruger-scoping af runs. | [src](../../../core/runtime/db_visible.py#L161) |
| function | `recent_visible_runs` | `(limit=…, *, user_id=…, include_unassigned=…, include_running=…)` | De seneste runs. UDEN `user_id` er der intet filter. | [src](../../../core/runtime/db_visible.py#L181) |
| function | `recent_visible_work_notes` | `(limit=…)` | — | [src](../../../core/runtime/db_visible.py#L256) |
| function | `recent_visible_work_units` | `(limit=…)` | — | [src](../../../core/runtime/db_visible.py#L304) |
| function | `record_visible_work_note` | `(*, note_id, work_id, run_id, status, lane, provider, model, user_message_preview=…, capability_id=…, work_preview=…, projection_source=…, created_at, finished_at)` | — | [src](../../../core/runtime/db_visible.py#L346) |
| function | `visible_session_continuity` | `()` | — | [src](../../../core/runtime/db_visible.py#L460) |
| function | `stamp_recovery_chain` | `(run_id, *, recovery_attempt=…, recovery_limit=…, recovery_task_id=…, wake_kind=…, reason=…)` | Skriv genoptagelses-kaeden paa kørslens række, så den kan måles bagefter. | [src](../../../core/runtime/db_visible.py#L522) |
| function | `claim_post_run` | `(run_id)` | Tag post-run-kæden for én kørsel — atomisk på tværs af processer. | [src](../../../core/runtime/db_visible.py#L570) |
| function | `post_run_stages_done` | `(run_id)` | Hvilke post-run-stages er FAERDIGE for denne koersel? | [src](../../../core/runtime/db_visible.py#L614) |
| function | `mark_post_run_stage_done` | `(run_id, stage)` | Stempl ÉN stage som faerdig — atomisk, og kun hvis den ikke er der. | [src](../../../core/runtime/db_visible.py#L651) |
| function | `claim_post_run_stage` | `(run_id, stage, owner, lease_seconds=…)` | Tag ÉN post-run-stage — atomisk på tværs af processer. | [src](../../../core/runtime/db_visible.py#L716) |
| function | `mark_post_run_stage_fenced` | `(run_id, stage, fencing_token)` | Stempl ÉN stage færdig — kun hvis fencing-tokenet stadig er vores. | [src](../../../core/runtime/db_visible.py#L820) |
| function | `release_post_run_stage` | `(run_id, stage, fencing_token)` | Giv en stage fri med det samme — kun hvis tokenet stadig er vores. | [src](../../../core/runtime/db_visible.py#L863) |
| function | `stale_post_run_stages` | `(limit=…)` | Stages der er uafsluttede OG har en udløbet lease — H3's arbejdsliste. | [src](../../../core/runtime/db_visible.py#L899) |
| function | `orphaned_post_run_runs` | `(*, limit=…, min_age_seconds=…, lookback_hours=…)` | Terminale runs der aldrig fik en post-run-kæde — H8, 7/12-2026. | [src](../../../core/runtime/db_visible.py#L934) |
| function | `exhausted_post_run_stages` | `(limit=…)` | Stages der har brugt alle forsøg — terminale, ikke genoptagelige. | [src](../../../core/runtime/db_visible.py#L1023) |
| function | `abandon_post_run_stage` | `(run_id, stage, reason)` | Giv en stage op — den kan ikke genoptages, og den skal ikke prøve igen. | [src](../../../core/runtime/db_visible.py#L1054) |
| function | `fenced_stages_done` | `(run_id)` | Hvilke stages er færdige — laest fra lease-tabellen. | [src](../../../core/runtime/db_visible.py#L1108) |

## `core/runtime/db_world_self_truth.py`
_Persistence for conversation topics and evidence-bounded world facts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `upsert_conversation_topic` | `(*, topic_id, canonical_key, title, summary, source_kind, session_id, run_id, created_at, updated_at)` | — | [src](../../../core/runtime/db_world_self_truth.py#L14) |
| function | `select_conversation_topics` | `(*, limit=…)` | — | [src](../../../core/runtime/db_world_self_truth.py#L109) |
| function | `insert_world_fact` | `(*, fact_id, canonical_key, statement, status, confidence, source_kind, source_ref, observed_at, valid_from, valid_until, contradicts_fact_id, supersedes_fact_id, evidence_count, distinct_source_count, created_at, updated_at)` | — | [src](../../../core/runtime/db_world_self_truth.py#L126) |
| function | `select_world_facts` | `(*, statuses=…, limit=…)` | — | [src](../../../core/runtime/db_world_self_truth.py#L185) |
| function | `list_legacy_world_model_signals_excluding_topics` | `(*, status=…, limit=…)` | Read the old signal store without allowing conversation topics through. | [src](../../../core/runtime/db_world_self_truth.py#L223) |
| function | `quarantine_legacy_world_topics` | `(batch_size=…)` | Quarantine at most ``batch_size`` old conversation-topic signal rows. | [src](../../../core/runtime/db_world_self_truth.py#L255) |
| function | `_ensure_conversation_topic_evidence_table` | `(conn)` | Én raekke pr. (emne, koersel). Primaernoeglen ER afvisningen af dubletter: | [src](../../../core/runtime/db_world_self_truth.py#L349) |
| function | `_ensure_conversation_topics_table` | `(conn)` | — | [src](../../../core/runtime/db_world_self_truth.py#L366) |
| function | `_ensure_runtime_world_facts_table` | `(conn)` | — | [src](../../../core/runtime/db_world_self_truth.py#L386) |
| function | `_ensure_world_self_truth_migrations_table` | `(conn)` | — | [src](../../../core/runtime/db_world_self_truth.py#L423) |
| function | `_table_exists` | `(conn, table_name)` | — | [src](../../../core/runtime/db_world_self_truth.py#L436) |
| function | `_sqlite_now` | `(conn)` | — | [src](../../../core/runtime/db_world_self_truth.py#L443) |
| function | `_conversation_topic_from_row` | `(row)` | — | [src](../../../core/runtime/db_world_self_truth.py#L447) |
| function | `_world_fact_from_row` | `(row)` | — | [src](../../../core/runtime/db_world_self_truth.py#L470) |
| function | `_legacy_world_signal_from_row` | `(row)` | — | [src](../../../core/runtime/db_world_self_truth.py#L477) |

## `core/runtime/heartbeat_triggers.py`
_Heartbeat trigger queue._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_triggers_path` | `(workspace_dir)` | — | [src](../../../core/runtime/heartbeat_triggers.py#L20) |
| function | `_read` | `(workspace_dir)` | — | [src](../../../core/runtime/heartbeat_triggers.py#L24) |
| function | `_write` | `(workspace_dir, triggers)` | — | [src](../../../core/runtime/heartbeat_triggers.py#L35) |
| function | `set_trigger` | `(workspace_dir, *, reason, source, text=…)` | — | [src](../../../core/runtime/heartbeat_triggers.py#L44) |
| function | `peek_trigger` | `(workspace_dir)` | — | [src](../../../core/runtime/heartbeat_triggers.py#L63) |
| function | `consume_trigger` | `(workspace_dir)` | — | [src](../../../core/runtime/heartbeat_triggers.py#L68) |
| function | `clear_triggers` | `(workspace_dir)` | — | [src](../../../core/runtime/heartbeat_triggers.py#L77) |
| function | `set_trigger_for_default_workspace` | `(*, reason, source, text=…)` | Resolve the default workspace and queue a trigger. | [src](../../../core/runtime/heartbeat_triggers.py#L83) |

## `core/runtime/jarvisx_auth.py`
_JarvisX bearer-token authentication._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `AuthError` | `` | Raised when a token is missing, malformed, expired, or forged. | [src](../../../core/runtime/jarvisx_auth.py#L60) |
| class | `_UlaeseligConfig` | `` | runtime.json FINDES, men kunne ikke læses som et settings-dokument. | [src](../../../core/runtime/jarvisx_auth.py#L64) |
| function | `_load_settings` | `()` | Læs runtime.json. | [src](../../../core/runtime/jarvisx_auth.py#L74) |
| function | `_save_settings` | `(data)` | Bevaret for bagudkompatibilitet; skriver nu gennem husets centrale skriver (0600, lås, unik tmp) og FLETTER, så en stale ``data`` ikke | [src](../../../core/runtime/jarvisx_auth.py#L94) |
| function | `_read_secret` | `()` | Read the auth secret, generating one on first use. | [src](../../../core/runtime/jarvisx_auth.py#L101) |
| function | `issue_token` | `(*, user_id, role=…, ttl_days=…, ttl_seconds=…, app_id=…, extra_claims=…, canonical_generation=…)` | Mint a signed bearer token for a user. | [src](../../../core/runtime/jarvisx_auth.py#L152) |
| function | `verify_token` | `(token)` | Verify signature + expiry, return the parsed claims. | [src](../../../core/runtime/jarvisx_auth.py#L264) |
| function | `session_needs_override` | `(claims, *, owner_app_id, session_id, now=…)` | True hvis owner-autoritet i denne session KRÆVER en TOTP-override (§6.1). | [src](../../../core/runtime/jarvisx_auth.py#L365) |
| function | `auth_required` | `()` | Should the API reject requests without a valid bearer token? | [src](../../../core/runtime/jarvisx_auth.py#L395) |
| function | `require_owner` | `(request)` | Raise 401/403 unless the caller carries an owner bearer token. | [src](../../../core/runtime/jarvisx_auth.py#L436) |
| function | `require_household` | `(request)` | Raise 401/403 unless the caller lives in the household (owner|partner). | [src](../../../core/runtime/jarvisx_auth.py#L469) |

