# `core.services.24` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/nexus_observability.py`
_Read-only Nexus observability projection across existing durable stores._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SourceResult` | `` | Outcome of reading one existing authoritative store without side effects. | [src](../../../core/services/nexus_observability.py#L54) |
| method | `SourceResult.ok` | `(self)` | — | [src](../../../core/services/nexus_observability.py#L62) |
| function | `_iso_utc` | `(ts=…)` | — | [src](../../../core/services/nexus_observability.py#L69) |
| function | `_parse_iso_ts` | `(value)` | — | [src](../../../core/services/nexus_observability.py#L74) |
| function | `_callback_host` | `(url)` | Hostname only; never exposes callback path, query or credentials. | [src](../../../core/services/nexus_observability.py#L86) |
| function | `_sanitize_text` | `(value, *, limit=…)` | Strip secrets, bearer tokens and URL paths from any diagnostic string. | [src](../../../core/services/nexus_observability.py#L94) |
| function | `_safe_float` | `(value)` | — | [src](../../../core/services/nexus_observability.py#L107) |
| function | `_lag` | `(later, earlier)` | — | [src](../../../core/services/nexus_observability.py#L116) |
| function | `_latency_stats` | `(values)` | — | [src](../../../core/services/nexus_observability.py#L120) |
| function | `_stage` | `(reached, basis, at, source, meaning, **extra)` | — | [src](../../../core/services/nexus_observability.py#L129) |
| function | `_read_json_file` | `(path, *, expected_type, absent_default=…)` | Read one JSON file strictly read-only. Never creates dirs, locks or chmods. | [src](../../../core/services/nexus_observability.py#L136) |
| function | `_read_revocations` | `()` | — | [src](../../../core/services/nexus_observability.py#L157) |
| function | `_read_lifecycle` | `()` | — | [src](../../../core/services/nexus_observability.py#L178) |
| function | `_open_ro_sqlite` | `(path)` | — | [src](../../../core/services/nexus_observability.py#L188) |
| function | `_read_eventbus` | `(db_path, *, limit=…)` | — | [src](../../../core/services/nexus_observability.py#L195) |
| function | `_read_inbox_items` | `(db_path, *, limit=…)` | — | [src](../../../core/services/nexus_observability.py#L239) |
| function | `_read_reviews` | `(db_path, *, limit=…)` | Rows of ``nexus_review_store`` (table nexus_reviews), strictly read-only. | [src](../../../core/services/nexus_observability.py#L277) |
| function | `_load_all_sources` | `(*, db_path=…)` | — | [src](../../../core/services/nexus_observability.py#L309) |
| function | `_row_correlation_id` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L330) |
| function | `_row_log` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L339) |
| function | `_row_http_statuses` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L344) |
| function | `_row_has_2xx` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L352) |
| function | `_sanitize_outbox_row` | `(row)` | Projection of one outbox row. Never includes body text, signing keys or callback URLs. | [src](../../../core/services/nexus_observability.py#L362) |
| function | `_sanitize_inbox_msg` | `(msg, inbox_items)` | — | [src](../../../core/services/nexus_observability.py#L382) |
| function | `_build_correlation_trace` | `(correlation_id, sources, *, now)` | — | [src](../../../core/services/nexus_observability.py#L400) |
| function | `trace_correlation` | `(correlation_id, *, now=…, db_path=…)` | Trace one correlation_id across all 7 explicit stages, strictly read-only. | [src](../../../core/services/nexus_observability.py#L571) |
| function | `_effective_mandate_state` | `(principal_id, sources)` | — | [src](../../../core/services/nexus_observability.py#L583) |
| function | `_build_subscriptions_view` | `(sources, *, now, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L595) |
| function | `_collect_all_principals` | `(sources, principal_filter)` | — | [src](../../../core/services/nexus_observability.py#L640) |
| function | `_is_nexus_denial` | `(ev, known_principals)` | — | [src](../../../core/services/nexus_observability.py#L653) |
| function | `_build_mandate_denials` | `(sources, known_principals, *, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L672) |
| function | `_build_events_and_errors` | `(sources, *, now, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L690) |
| function | `_build_correlations_summary` | `(sources, *, now, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L829) |
| function | `_build_participants_and_activity` | `(sources, principal_ids, *, now, known_principals)` | — | [src](../../../core/services/nexus_observability.py#L886) |
| function | `_review_bucket` | `(rows)` | — | [src](../../../core/services/nexus_observability.py#L1015) |
| function | `_build_reviews_view` | `(sources, *, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L1033) |
| function | `_build_quota_view` | `(*, include)` | Plan quota per external AI backend, reusing ``dispatch_quota.quota_advisory``. | [src](../../../core/services/nexus_observability.py#L1049) |
| function | `snapshot` | `(*, correlation_id=…, principal_id=…, limit=…, now=…, db_path=…, include_quota=…)` | Build the complete read-only Nexus observability projection from existing stores. | [src](../../../core/services/nexus_observability.py#L1097) |

## `core/services/nexus_operation_contract.py`
_The Nexus operation contract — one type, no registry._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Operation` | `` | One explicitly allowlisted operation behind the Nexus gateway. | [src](../../../core/services/nexus_operation_contract.py#L20) |
| method | `Operation.applies_to` | `(self, principal_id)` | Known principal boundary for discovery; service authorization still applies. | [src](../../../core/services/nexus_operation_contract.py#L43) |
| method | `Operation.public` | `(self)` | The contract as an external principal may see it — never the handler. | [src](../../../core/services/nexus_operation_contract.py#L52) |

## `core/services/nexus_operations.py`
_The authoritative Nexus operation registry._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_central_operations` | `()` | One operation per named Central area, built from the gateway's own catalog. | [src](../../../core/services/nexus_operations.py#L52) |
| function | `_implemented_operations` | `()` | Operations whose authoritative service already exists today. | [src](../../../core/services/nexus_operations.py#L82) |
| function | `_declared` | `(operation_id, domain, summary, capability, *, mutation=…, approval=…, boundary, service, evidence, params=…)` | A registered-but-not-yet-built operation. The functional scope stays visible. | [src](../../../core/services/nexus_operations.py#L157) |
| function | `_declared_operations` | `()` | The rest of the agreed functional scope, declared with contracts. | [src](../../../core/services/nexus_operations.py#L171) |
| function | `_repo_operations` | `()` | The repository/git/runtime operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L209) |
| function | `_inbox_operations` | `()` | The inbox/thread/task operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L226) |
| function | `_artifact_operations` | `()` | The agent-pool and artifact reads, built by their own module. | [src](../../../core/services/nexus_operations.py#L238) |
| function | `_test_operations` | `()` | The §13 test-execution operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L250) |
| function | `_read_operations` | `()` | The detail read operations (evidence, workforce, decisions, outbox). | [src](../../../core/services/nexus_operations.py#L262) |
| function | `_workspace_operations` | `()` | The §14 isolated-workspace operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L274) |
| function | `_context_operations` | `()` | The collaboration-context and workforce reads, built by their own module. | [src](../../../core/services/nexus_operations.py#L287) |
| function | `_evidence_review_operations` | `()` | The evidence, review and proposal operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L300) |
| function | `_review_operations` | `()` | The external review operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L312) |
| function | `_task_shared_operations` | `()` | The shared-queue read and the task comment, built by their own module. | [src](../../../core/services/nexus_operations.py#L326) |
| function | `_peer_operations` | `()` | Direct principal-to-principal messaging and shared rooms (Phase 1). | [src](../../../core/services/nexus_operations.py#L340) |
| function | `_agent_pool_operations` | `()` | External Agent Pool fase 1, built by its own module. | [src](../../../core/services/nexus_operations.py#L350) |
| function | `_shared_workspace_operations` | `()` | Nexus Shared Workspace & share-link operations (side-018223b90f). | [src](../../../core/services/nexus_operations.py#L362) |
| function | `_brain_operations` | `()` | Read-only Jarvis Brain and canonical identity operations (side-18033ef0d1). | [src](../../../core/services/nexus_operations.py#L373) |
| function | `_inbox_change_operations` | `()` | — | [src](../../../core/services/nexus_operations.py#L385) |
| function | `_event_operations` | `()` | — | [src](../../../core/services/nexus_operations.py#L390) |
| function | `_grant_operations` | `()` | Versioned delegated authority grant operations (2026-12-08 spec). | [src](../../../core/services/nexus_operations.py#L395) |
| function | `_build` | `()` | — | [src](../../../core/services/nexus_operations.py#L402) |
| function | `_audit` | `(code, operation_id=…)` | — | [src](../../../core/services/nexus_operations.py#L425) |
| function | `_denied` | `(code, error, *, operation_id=…)` | — | [src](../../../core/services/nexus_operations.py#L435) |
| function | `_capabilities_for` | `(mandate)` | — | [src](../../../core/services/nexus_operations.py#L440) |
| function | `_holds` | `(capabilities, capability)` | Does the principal hold this capability? | [src](../../../core/services/nexus_operations.py#L446) |
| function | `_visible` | `(operation_id, capabilities, principal_id=…)` | An operation is visible only if the principal holds its capability. | [src](../../../core/services/nexus_operations.py#L458) |
| function | `domains` | `(capabilities, *, principal_id=…)` | Domain overview — counts of what THIS principal can actually reach. | [src](../../../core/services/nexus_operations.py#L467) |
| function | `search` | `(query, capabilities, *, principal_id=…)` | Free-text match on id, summary and domain — filtered by capability. | [src](../../../core/services/nexus_operations.py#L482) |
| function | `describe` | `(operation_id, capabilities, *, principal_id=…)` | The full contract for one operation the principal may reach. | [src](../../../core/services/nexus_operations.py#L497) |
| function | `catalogue` | `(capabilities, *, principal_id=…)` | Every operation this principal may reach, contract included. | [src](../../../core/services/nexus_operations.py#L506) |
| function | `_execute` | `(op, mandate, params)` | — | [src](../../../core/services/nexus_operations.py#L515) |
| function | `_verify_delegated_grant_if_present` | `(op, mandate, principal_uid)` | Intersect any server-bound ``delegated_grant_id`` on the mandate fail-closed. | [src](../../../core/services/nexus_operations.py#L540) |
| function | `read` | `(mandate, role, principal_uid, operation_id, params=…)` | Authorised read through the closed operation table. | [src](../../../core/services/nexus_operations.py#L565) |
| function | `act` | `(mandate, role, principal_uid, operation_id, params=…)` | Authorised mutation through the closed operation table. | [src](../../../core/services/nexus_operations.py#L590) |
| function | `self_view` | `(mandate)` | Principal, mandate, capabilities and what the gateway can reach for them. | [src](../../../core/services/nexus_operations.py#L618) |

## `core/services/nexus_ops_agent_pool.py`
_External Agent Pool fase 1 as Nexus operations — a door, not a second engine._

_(no top-level classes or functions)_

## `core/services/nexus_ops_artifacts.py`
_Agent-pool and artifact reads for Nexus — §7 and §12 of the contract._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_run_dirs` | `()` | Every (agent_id, run_id, path) under the artifact root, newest first. | [src](../../../core/services/nexus_ops_artifacts.py#L54) |
| function | `_read_result` | `(run_dir)` | The safe subset of `result.json`, or a stated reason there is none. | [src](../../../core/services/nexus_ops_artifacts.py#L73) |
| function | `_assignment_list` | `(mandate, params)` | Assignments across the pool, newest first, with their terminal state. | [src](../../../core/services/nexus_ops_artifacts.py#L90) |
| function | `_assignment_read` | `(mandate, params)` | One run's metadata plus the names of the artifacts it left behind. | [src](../../../core/services/nexus_ops_artifacts.py#L101) |
| function | `_artifact_list` | `(mandate, params)` | Artifact inventory, optionally narrowed to one run. | [src](../../../core/services/nexus_ops_artifacts.py#L127) |

## `core/services/nexus_ops_brain.py`
_Read-only Nexus operations for Jarvis Brain and canonical identity files._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_text_match_score` | `(query, title, tags, body)` | — | [src](../../../core/services/nexus_ops_brain.py#L75) |
| function | `_cosine_similarity` | `(qv, qn, blob, dim)` | — | [src](../../../core/services/nexus_ops_brain.py#L98) |
| function | `_parse_search_params` | `(params)` | — | [src](../../../core/services/nexus_ops_brain.py#L120) |
| function | `brain_search` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_brain.py#L204) |
| function | `_refuse_brain_unavailable` | `(mandate, trace_id)` | Generic anti-oracle refusal for any missing, private, or unauthorised entry. | [src](../../../core/services/nexus_ops_brain.py#L429) |
| function | `brain_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_brain.py#L438) |
| function | `_read_canonical_identity_file` | `(base, filename, *, start_line, max_lines)` | — | [src](../../../core/services/nexus_ops_brain.py#L535) |
| function | `identity_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_brain.py#L587) |

## `core/services/nexus_ops_context.py`
_Collaboration-context and workforce reads for Nexus — §7 of the contract._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `NotAuthorized` | `` | The principal's mandate does not hold the capability. | [src](../../../core/services/nexus_ops_context.py#L44) |
| function | `_require` | `(mandate, capability)` | Fail closed. Returns the authenticated principal id. | [src](../../../core/services/nexus_ops_context.py#L48) |
| function | `_own_proposals` | `(mandate, principal, limit)` | — | [src](../../../core/services/nexus_ops_context.py#L59) |
| function | `_own_messages` | `(principal)` | — | [src](../../../core/services/nexus_ops_context.py#L65) |
| function | `_proposal_view` | `(p)` | — | [src](../../../core/services/nexus_ops_context.py#L71) |
| function | `_message_view` | `(m)` | — | [src](../../../core/services/nexus_ops_context.py#L77) |
| function | `_context_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_context.py#L84) |
| function | `_parse_ts` | `(value)` | ISO-8601 or epoch seconds -> epoch, or None if unparseable. | [src](../../../core/services/nexus_ops_context.py#L97) |
| function | `_changes_since` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_context.py#L121) |
| function | `_workforce_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_context.py#L150) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_context.py#L172) |

## `core/services/nexus_ops_events.py`
_Registry access to the existing external MCP Events protocol, without a second store._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_call` | `(method, mandate, params)` | — | [src](../../../core/services/nexus_ops_events.py#L9) |
| function | `_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_events.py#L19) |
| function | `_subscribe` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_events.py#L23) |
| function | `_unsubscribe` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_events.py#L27) |
| function | `_operation` | `(name, summary, loader, schema, mutation)` | — | [src](../../../core/services/nexus_ops_events.py#L46) |

## `core/services/nexus_ops_evidence_review.py`
_Evidence and proposal handlers for Nexus — §7 evidence/proposal domains._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OperationRefused` | `` | Caller refused by the contract; ``code`` becomes the structured error code. | [src](../../../core/services/nexus_ops_evidence_review.py#L46) |
| method | `OperationRefused.__init__` | `(self, message, code=…)` | — | [src](../../../core/services/nexus_ops_evidence_review.py#L49) |
| function | `_require` | `(mandate, capability)` | Fail closed: active mandate, verified principal and the exact capability. | [src](../../../core/services/nexus_ops_evidence_review.py#L54) |
| function | `_evidence_list` | `(mandate, params)` | The caller's OWN submitted evidence, optionally for one correlation id. | [src](../../../core/services/nexus_ops_evidence_review.py#L69) |
| function | `_evidence_submit` | `(mandate, params)` | Submit evidence as external data via the inbox (which re-checks its own gate). | [src](../../../core/services/nexus_ops_evidence_review.py#L90) |
| function | `_proposal_submit` | `(mandate, params)` | File a proposal. No operational effect; hand-over needs owner approval. | [src](../../../core/services/nexus_ops_evidence_review.py#L103) |
| function | `_build_operations` | `()` | Contracts copied verbatim from `nexus_operations._declared_operations`. | [src](../../../core/services/nexus_ops_evidence_review.py#L112) |

## `core/services/nexus_ops_grants.py`
_Nexus delegated authority grant operations in the closed operation registry._

_(no top-level classes or functions)_

## `core/services/nexus_ops_inbox.py`
_Nexus gateway operations for inbox, outbox, threads and side tasks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require` | `(mandate, capability)` | Verify mandate identity, active state and required capability fail-closed. | [src](../../../core/services/nexus_ops_inbox.py#L57) |
| function | `_ensure_params` | `(params)` | — | [src](../../../core/services/nexus_ops_inbox.py#L72) |
| function | `_parse_limit` | `(params, *, default=…)` | — | [src](../../../core/services/nexus_ops_inbox.py#L80) |
| function | `_parse_id` | `(params, key)` | — | [src](../../../core/services/nexus_ops_inbox.py#L91) |
| function | `_parse_optional_str` | `(params, key, *, max_len=…)` | — | [src](../../../core/services/nexus_ops_inbox.py#L103) |
| function | `_format_cursor` | `(key)` | — | [src](../../../core/services/nexus_ops_inbox.py#L117) |
| function | `_parse_cursor` | `(raw)` | Cursor = ``<created_at>|<message_id>``. ``0|`` starts from the beginning. Opaque to callers. | [src](../../../core/services/nexus_ops_inbox.py#L121) |
| function | `_is_own_message` | `(record, principal)` | True only if the calling principal is sender or recipient of this message. | [src](../../../core/services/nexus_ops_inbox.py#L134) |
| function | `_message_summary_row` | `(record)` | Safe metadata projection of a nexus_messages row — never exposes paths or idempotency keys. | [src](../../../core/services/nexus_ops_inbox.py#L147) |
| function | `_read_message_body` | `(message_id)` | Read a message body strictly from ``nexus_inbox._root()`` — never from caller input. | [src](../../../core/services/nexus_ops_inbox.py#L189) |
| function | `_publish_event` | `(kind, payload)` | — | [src](../../../core/services/nexus_ops_inbox.py#L210) |
| function | `_outbox_correlation_id` | `(row)` | — | [src](../../../core/services/nexus_ops_inbox.py#L221) |
| function | `_outbox_row_projection` | `(row)` | Safe projection of a durable outbox row with its per-attempt log. | [src](../../../core/services/nexus_ops_inbox.py#L237) |
| function | `list_messages` | `(mandate, params)` | List the calling principal's own messages (metadata only, no bodies). | [src](../../../core/services/nexus_ops_inbox.py#L272) |
| function | `read_message` | `(mandate, params)` | Read one of the calling principal's own messages together with its body. | [src](../../../core/services/nexus_ops_inbox.py#L339) |
| function | `acknowledge` | `(mandate, params)` | Record an idempotent acknowledgement on the calling principal's own message. | [src](../../../core/services/nexus_ops_inbox.py#L364) |
| function | `list_outbox` | `(mandate, params)` | List the calling principal's own durable outbox rows with per-attempt delivery logs. | [src](../../../core/services/nexus_ops_inbox.py#L418) |
| function | `list_threads` | `(mandate, params)` | List collaboration threads the calling principal participates in. | [src](../../../core/services/nexus_ops_inbox.py#L454) |
| function | `read_thread` | `(mandate, params)` | Read one collaboration thread's ordered messages belonging to the calling principal. | [src](../../../core/services/nexus_ops_inbox.py#L497) |
| function | `_own_proposals_by_task` | `(principal)` | Map ``side_task_id -> proposal`` for handed-over proposals filed by ``principal``. | [src](../../../core/services/nexus_ops_inbox.py#L558) |
| function | `_is_authorised_task` | `(record, principal, own_proposals)` | True only if ``principal`` owns the task or filed the handed-over proposal behind it. | [src](../../../core/services/nexus_ops_inbox.py#L573) |
| function | `_task_row_projection` | `(record, proposal)` | Safe list-row projection of one side task — never exposes local storage paths. | [src](../../../core/services/nexus_ops_inbox.py#L586) |
| function | `_load_authorised_task` | `(principal, side_task_id)` | Verify and load one authorised side task, distinguishing unreadable store from not_found. | [src](../../../core/services/nexus_ops_inbox.py#L602) |
| function | `search_tasks` | `(mandate, params)` | Search side tasks authorised for the calling principal. | [src](../../../core/services/nexus_ops_inbox.py#L629) |
| function | `read_task` | `(mandate, params)` | Read one authorised side task with its full mandate (never exposing local paths). | [src](../../../core/services/nexus_ops_inbox.py#L687) |
| function | `task_history` | `(mandate, params)` | Read the lifecycle journal, edits and evidence for one authorised side task. | [src](../../../core/services/nexus_ops_inbox.py#L738) |
| function | `_lift_task_relations` | `()` | — | [src](../../../core/services/nexus_ops_inbox.py#L1098) |

## `core/services/nexus_ops_peer.py`
_Nexus gateway operations for direct principal-to-principal messaging and shared rooms (Phase 1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_op_peer_discover` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L20) |
| function | `_op_peer_send` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L27) |
| function | `_op_peer_status` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L54) |
| function | `_op_peer_mark_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L66) |
| function | `_op_room_create` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L78) |
| function | `_op_room_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L91) |
| function | `_op_room_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L103) |
| function | `_op_room_post` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L125) |

## `core/services/nexus_ops_reads.py`
_Nexus read operations for evidence, workforce, decisions and outbox._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_principal` | `(mandate, capability)` | Verify principal identity, active mandate state and capability fail-closed. | [src](../../../core/services/nexus_ops_reads.py#L59) |
| function | `_ensure_params` | `(params)` | — | [src](../../../core/services/nexus_ops_reads.py#L80) |
| function | `_require_id` | `(params, key)` | — | [src](../../../core/services/nexus_ops_reads.py#L88) |
| function | `_optional_id` | `(params, key)` | — | [src](../../../core/services/nexus_ops_reads.py#L100) |
| function | `_parse_int` | `(params, key, *, default, minimum, maximum)` | — | [src](../../../core/services/nexus_ops_reads.py#L106) |
| function | `_safe_text` | `(value, *, max_chars=…)` | Redact credentials, URLs, emails, IPs and host paths from one text field. | [src](../../../core/services/nexus_ops_reads.py#L119) |
| function | `_is_own_message` | `(record, principal)` | — | [src](../../../core/services/nexus_ops_reads.py#L126) |
| function | `_read_evidence_body` | `(message_id)` | Read an evidence body strictly inside ``nexus_inbox._root()`` and redact it. | [src](../../../core/services/nexus_ops_reads.py#L134) |
| function | `_evidence_read` | `(mandate, params)` | Read one evidence record owned by or addressed to the calling principal. | [src](../../../core/services/nexus_ops_reads.py#L155) |
| function | `_project_run` | `(run)` | — | [src](../../../core/services/nexus_ops_reads.py#L197) |
| function | `_project_schedule` | `(schedule)` | — | [src](../../../core/services/nexus_ops_reads.py#L216) |
| function | `_workforce_read` | `(mandate, params)` | Read one agent's reduced workforce detail without prompts, messages or paths. | [src](../../../core/services/nexus_ops_reads.py#L226) |
| function | `_project_review` | `(review)` | — | [src](../../../core/services/nexus_ops_reads.py#L287) |
| function | `_project_decision` | `(record, *, include_reviews)` | — | [src](../../../core/services/nexus_ops_reads.py#L298) |
| function | `_decisions_read` | `(mandate, params)` | Read one behavioral decision with reviews, or list decisions via ``behavioral_decisions``. | [src](../../../core/services/nexus_ops_reads.py#L333) |
| function | `_outbox_body_fields` | `(raw)` | Extract correlation_id and reduced payload from an outbox body string. | [src](../../../core/services/nexus_ops_reads.py#L381) |
| function | `_project_outbox_row` | `(row)` | — | [src](../../../core/services/nexus_ops_reads.py#L401) |
| function | `_outbox_read` | `(mandate, params)` | Read one durable outbox event's delivery rows and attempt logs for the calling principal. | [src](../../../core/services/nexus_ops_reads.py#L436) |
| function | `_op` | `(operation_id, domain, summary, capability, *, boundary, service, evidence, params, required=…, limits=…, load)` | — | [src](../../../core/services/nexus_ops_reads.py#L462) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_reads.py#L502) |
| function | `build_operations` | `()` | — | [src](../../../core/services/nexus_ops_reads.py#L567) |

## `core/services/nexus_ops_repo.py`
_Credential-aware Nexus operations for repository, Git and runtime reads._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OperationRefused` | `` | The caller asked for something the contract does not allow. | [src](../../../core/services/nexus_ops_repo.py#L25) |
| method | `OperationRefused.__init__` | `(self, message, code=…)` | — | [src](../../../core/services/nexus_ops_repo.py#L32) |
| function | `_is_refused` | `(relative)` | Return whether a repo-relative path is credential or runtime material. | [src](../../../core/services/nexus_ops_repo.py#L48) |
| function | `_authorised_path` | `(raw_path, *, file_required=…)` | Resolve one caller path inside the single explicit repository allowlist. | [src](../../../core/services/nexus_ops_repo.py#L57) |
| function | `_redact_text` | `(text, *, max_chars)` | Reduce text line-by-line, including env assignments and key blocks. | [src](../../../core/services/nexus_ops_repo.py#L75) |
| function | `_relative` | `(path)` | — | [src](../../../core/services/nexus_ops_repo.py#L104) |
| function | `_repo_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_repo.py#L108) |
| function | `_walk_entries` | `(base, depth)` | — | [src](../../../core/services/nexus_ops_repo.py#L132) |
| function | `_repo_tree` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_repo.py#L161) |
| function | `_stream_command` | `(arguments, *, max_chars=…, allowed_returncodes=…, error_label=…)` | Run one fixed local executable and bound its captured stdout. | [src](../../../core/services/nexus_ops_repo.py#L175) |
| function | `_repo_search` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_repo.py#L217) |
| function | `_git_log` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_repo.py#L237) |
| function | `_git_diff` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_repo.py#L246) |
| function | `_area_loader` | `(area_name)` | — | [src](../../../core/services/nexus_ops_repo.py#L260) |
| function | `_contracts` | `()` | The §6 contracts, owned here. | [src](../../../core/services/nexus_ops_repo.py#L280) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_repo.py#L345) |
| function | `build_operations` | `()` | Build the table on demand. | [src](../../../core/services/nexus_ops_repo.py#L370) |

## `core/services/nexus_ops_review.py`
_Review handlers for Nexus: review.list, review.read, review.submit._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `resolve_delivery` | `(row)` | The concrete delivery a review points at, with its actual outcome. | [src](../../../core/services/nexus_ops_review.py#L28) |
| function | `_review_list` | `(mandate, params)` | Reviews addressed to the caller, newest first; optional status filter. | [src](../../../core/services/nexus_ops_review.py#L73) |
| function | `_review_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_review.py#L86) |
| function | `_review_submit` | `(mandate, params)` | Decide one of the caller's own reviews. Verdict + rationale are required. | [src](../../../core/services/nexus_ops_review.py#L98) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_review.py#L113) |

## `core/services/nexus_ops_shared_workspace.py`
_Closed Nexus gateway operation table for Shared Workspaces and Share Links._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_params` | `(raw)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L24) |
| function | `_decode_content` | `(p, *, max_bytes)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L32) |
| function | `_op_workspace_create` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L54) |
| function | `_op_workspace_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L66) |
| function | `_op_workspace_members` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L71) |
| function | `_op_file_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L81) |
| function | `_op_file_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L92) |
| function | `_op_file_write` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L104) |
| function | `_op_file_move` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L119) |
| function | `_op_file_delete` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L135) |
| function | `_op_file_history` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L150) |
| function | `_op_file_version` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L160) |
| function | `_op_file_restore` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L173) |
| function | `_op_file_ref` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L186) |
| function | `_op_file_stage_input` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L191) |
| function | `_op_upload_init` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L205) |
| function | `_op_upload_chunk` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L219) |
| function | `_op_upload_commit` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L241) |
| function | `_op_link_create_private` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L246) |
| function | `_op_link_create_public` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L261) |
| function | `_op_link_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L274) |
| function | `_op_link_revoke` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L283) |
| function | `_schema` | `(props, *, required=…)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L288) |
| function | `_op` | `(op_id, summary, capability, *, mutation, boundary, service, evidence, input_schema, limits=…, load)` | — | [src](../../../core/services/nexus_ops_shared_workspace.py#L295) |

## `core/services/nexus_ops_task_relations.py`
_`task.relations` for Nexus — parent and children of one side task._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OperationRefused` | `` | Caller refused by the contract; ``code`` becomes the structured error code. | [src](../../../core/services/nexus_ops_task_relations.py#L29) |
| method | `OperationRefused.__init__` | `(self, message, code=…)` | — | [src](../../../core/services/nexus_ops_task_relations.py#L32) |
| function | `_require` | `(mandate, capability)` | Fail closed: active mandate, verified principal and the exact capability. | [src](../../../core/services/nexus_ops_task_relations.py#L37) |
| function | `_task_relations` | `(mandate, params)` | Parent + children of one side task the principal is authorised for. | [src](../../../core/services/nexus_ops_task_relations.py#L52) |
| function | `_task_relations_checked` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_task_relations.py#L66) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_task_relations.py#L98) |

## `core/services/nexus_ops_task_shared.py`
_Shared side-task reads and comments for Nexus — the shared work queue._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_visible_task` | `(principal, side_task_id)` | Load a task the principal may SEE — owned by it, or open and not hidden. | [src](../../../core/services/nexus_ops_task_shared.py#L68) |
| function | `_shared_row` | `(record, principal, own_proposals)` | One row of the shared queue — metadata only, never another principal's content. | [src](../../../core/services/nexus_ops_task_shared.py#L91) |
| function | `list_shared_tasks` | `(mandate, params)` | List the shared queue of open side tasks (metadata only). | [src](../../../core/services/nexus_ops_task_shared.py#L105) |
| function | `submit_comment` | `(mandate, params)` | Attach one durable comment to an existing side task. | [src](../../../core/services/nexus_ops_task_shared.py#L169) |
| function | `_comment_projection` | `(row)` | One comment as the shared discussion shows it — never a task field. | [src](../../../core/services/nexus_ops_task_shared.py#L243) |
| function | `read_comments` | `(mandate, params)` | Read the comment thread on a task the caller may SEE. | [src](../../../core/services/nexus_ops_task_shared.py#L257) |
| function | `_schema` | `(props, required=…)` | — | [src](../../../core/services/nexus_ops_task_shared.py#L333) |

## `core/services/nexus_ops_tests.py`
_Nexus §13 Test Execution — asynchronous, allowlisted pytest jobs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_principal` | `(mandate, capability)` | Verified principal, and defence in depth on the capability. | [src](../../../core/services/nexus_ops_tests.py#L94) |
| function | `_authorised_target` | `(raw)` | Return (repo-relative file, optional ::node selector) or refuse. | [src](../../../core/services/nexus_ops_tests.py#L110) |
| function | `_job_dir` | `(job_id)` | — | [src](../../../core/services/nexus_ops_tests.py#L135) |
| function | `_read_meta` | `(job_id)` | — | [src](../../../core/services/nexus_ops_tests.py#L141) |
| function | `_write_meta` | `(job_id, meta)` | — | [src](../../../core/services/nexus_ops_tests.py#L149) |
| function | `_own_job` | `(mandate, capability, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L156) |
| function | `_pid_alive` | `(pid)` | — | [src](../../../core/services/nexus_ops_tests.py#L166) |
| function | `_refresh` | `(job_id, meta)` | A 'running' job whose process is gone and never recorded an exit is 'lost'. | [src](../../../core/services/nexus_ops_tests.py#L176) |
| function | `_public` | `(meta)` | — | [src](../../../core/services/nexus_ops_tests.py#L186) |
| function | `_git` | `(*args)` | — | [src](../../../core/services/nexus_ops_tests.py#L193) |
| function | `_revision` | `()` | — | [src](../../../core/services/nexus_ops_tests.py#L199) |
| function | `_argv` | `(target, node, junit)` | — | [src](../../../core/services/nexus_ops_tests.py#L209) |
| function | `_spawn` | `(argv, job_dir, out, err)` | Start jobbet i bwrap-sandboxen (genbrug af ``agent_sandbox``, samme moenster som ``workspace.run``). | [src](../../../core/services/nexus_ops_tests.py#L220) |
| function | `_watch` | `(job_id, proc, timeout_s)` | — | [src](../../../core/services/nexus_ops_tests.py#L240) |
| function | `_kill_group` | `(proc)` | — | [src](../../../core/services/nexus_ops_tests.py#L258) |
| function | `_test_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L268) |
| function | `_test_run` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L281) |
| function | `_safe_principal` | `(job_id)` | — | [src](../../../core/services/nexus_ops_tests.py#L318) |
| function | `_test_status` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L325) |
| function | `_tail` | `(path)` | — | [src](../../../core/services/nexus_ops_tests.py#L330) |
| function | `_test_output` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L340) |
| function | `_test_artifact` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L348) |
| function | `_test_history` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L361) |
| function | `_test_cancel` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L381) |
| function | `_op` | `(operation_id, summary, capability, mutation, *, boundary, service, evidence, params, load)` | — | [src](../../../core/services/nexus_ops_tests.py#L403) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_tests.py#L417) |
| function | `build_operations` | `()` | — | [src](../../../core/services/nexus_ops_tests.py#L454) |

## `core/services/nexus_ops_workspace.py`
_Isolated Nexus workspace operations (§14 Isoleret ChatGPT Workspace)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OperationRefused` | `` | Caller request refused by the workspace contract. | [src](../../../core/services/nexus_ops_workspace.py#L90) |
| method | `OperationRefused.__init__` | `(self, message, code=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L98) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/nexus_ops_workspace.py#L155) |
| function | `_is_secret_key` | `(name)` | — | [src](../../../core/services/nexus_ops_workspace.py#L159) |
| function | `_redact_secrets` | `(text, *, max_chars)` | Redact credential patterns and private-key blocks without corrupting normal code. | [src](../../../core/services/nexus_ops_workspace.py#L168) |
| function | `_canonical_hash` | `(payload)` | — | [src](../../../core/services/nexus_ops_workspace.py#L191) |
| function | `_require` | `(mandate, capability)` | Verify active mandate, principal identity and exact capability fail-closed. | [src](../../../core/services/nexus_ops_workspace.py#L197) |
| function | `_ensure_params` | `(params)` | — | [src](../../../core/services/nexus_ops_workspace.py#L212) |
| function | `_parse_workspace_id` | `(params, *, required=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L220) |
| function | `_parse_artifact_id` | `(raw, *, field, prefix)` | — | [src](../../../core/services/nexus_ops_workspace.py#L234) |
| function | `_parse_optional_text` | `(params, key, *, max_len)` | — | [src](../../../core/services/nexus_ops_workspace.py#L245) |
| function | `_parse_revision` | `(params, *, required=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L259) |
| function | `_parse_int` | `(params, key, *, default, minimum, maximum)` | — | [src](../../../core/services/nexus_ops_workspace.py#L273) |
| function | `_principal_dirname` | `(principal)` | Collision-free directory name for one verified principal. | [src](../../../core/services/nexus_ops_workspace.py#L285) |
| function | `_workspaces_base_root` | `()` | Return resolved WORKSPACES_ROOT after verifying it never overlaps REPOSITORY_ROOT. | [src](../../../core/services/nexus_ops_workspace.py#L292) |
| function | `_principal_root` | `(principal, *, create=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L301) |
| function | `_workspace_dir` | `(principal, workspace_id, *, must_exist=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L315) |
| function | `_is_refused_filename` | `(name)` | Refuse credential-style filenames inside the workspace. | [src](../../../core/services/nexus_ops_workspace.py#L332) |
| function | `_resolve_workspace_path` | `(ws_root, raw_path, *, must_exist=…, allow_root=…, allow_dir=…, refuse_metadata=…)` | Resolve one caller-supplied relative path strictly inside ``ws_root``. | [src](../../../core/services/nexus_ops_workspace.py#L338) |
| function | `_workspace_stats` | `(ws_root, *, include_snapshots=…)` | Return ``(file_count, total_bytes)`` inside ``ws_root`` without following symlinks. | [src](../../../core/services/nexus_ops_workspace.py#L434) |
| function | `_ensure_parent_dirs` | `(ws_root, target)` | Create missing parent directories inside ``ws_root`` mode 0700 without traversing symlinks. | [src](../../../core/services/nexus_ops_workspace.py#L464) |
| function | `_open_nofollow` | `(target, flags, mode=…)` | Open a file descriptor with ``O_NOFOLLOW``, turning ``ELOOP`` into ``OperationRefused``. | [src](../../../core/services/nexus_ops_workspace.py#L480) |
| function | `_write_file_secure` | `(ws_root, target, data, *, overwrite=…, enforce_quota=…)` | Write ``data`` to ``target`` mode 0600 with ``O_NOFOLLOW`` and read-back verification. | [src](../../../core/services/nexus_ops_workspace.py#L490) |
| function | `_read_metadata` | `(ws_root)` | — | [src](../../../core/services/nexus_ops_workspace.py#L555) |
| function | `workspace_create` | `(mandate, params)` | Create a dedicated, isolated workspace directory for the verified principal. | [src](../../../core/services/nexus_ops_workspace.py#L569) |
| function | `workspace_list` | `(mandate, params)` | List the principal's own workspaces, or the entries inside one workspace. | [src](../../../core/services/nexus_ops_workspace.py#L620) |
| function | `workspace_read` | `(mandate, params)` | Read one regular file (or line range) from the principal's own workspace. | [src](../../../core/services/nexus_ops_workspace.py#L710) |
| function | `workspace_write` | `(mandate, params)` | Create or edit a working file strictly inside the principal's own workspace. | [src](../../../core/services/nexus_ops_workspace.py#L757) |
| function | `workspace_delete` | `(mandate, params)` | Delete ONE regular file owned by the calling principal inside its own workspace. | [src](../../../core/services/nexus_ops_workspace.py#L778) |
| function | `workspace_remove` | `(mandate, params)` | Remove a directory tree inside the principal's OWN workspace, with a receipt. | [src](../../../core/services/nexus_ops_workspace.py#L796) |
| function | `workspace_run` | `(mandate, params)` | Run authorised test code in an isolated bubblewrap sandbox (fail-closed). | [src](../../../core/services/nexus_ops_workspace.py#L860) |
| function | `workspace_report` | `(mandate, params)` | Produce and preserve a structured report artifact inside the principal's workspace. | [src](../../../core/services/nexus_ops_workspace.py#L971) |
| function | `workspace_patch_proposal` | `(mandate, params)` | Produce a version-bound patch proposal artifact inside the principal's workspace. | [src](../../../core/services/nexus_ops_workspace.py#L1037) |
| function | `_is_snapshot_refused_path` | `(rel_posix)` | Credential-bearing filenames never enter a snapshot, whatever their content. | [src](../../../core/services/nexus_ops_workspace.py#L1134) |
| function | `_snapshot_member_path` | `(name)` | Validate one ``git archive`` member name; refuse anything that could escape the root. | [src](../../../core/services/nexus_ops_workspace.py#L1143) |
| function | `_resolve_repository_commit` | `(revision)` | Resolve ``revision`` to a full commit SHA in the authoritative repo (read-only). | [src](../../../core/services/nexus_ops_workspace.py#L1163) |
| function | `_export_snapshot_into` | `(ws_root, staging_root, *, commit)` | Stream ``git archive`` for ``commit`` into ``staging_root``, filtered and redacted. | [src](../../../core/services/nexus_ops_workspace.py#L1186) |
| function | `_publish_snapshot` | `(staging_root, snap_root)` | Move a fully written snapshot into place; restore the previous one if the move fails. | [src](../../../core/services/nexus_ops_workspace.py#L1288) |
| function | `_export_snapshot` | `(ws_root, *, commit)` | Export ``commit`` into a staging directory and publish it atomically. | [src](../../../core/services/nexus_ops_workspace.py#L1304) |
| function | `workspace_snapshot` | `(mandate, params)` | Attach a redacted, version-bound repository snapshot to the caller's own workspace. | [src](../../../core/services/nexus_ops_workspace.py#L1338) |
| function | `_schema` | `(props, *, required=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L1369) |
| function | `_op` | `(operation_id, summary, capability, *, mutation, approval=…, boundary, service, evidence, input_schema, limits, status, load)` | — | [src](../../../core/services/nexus_ops_workspace.py#L1376) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_workspace.py#L1388) |
| function | `build_operations` | `()` | Build the workspace operation table on demand. | [src](../../../core/services/nexus_ops_workspace.py#L1503) |

## `core/services/nexus_peer_messaging.py`
_Direct principal-to-principal messaging and shared discussion rooms for Nexus (Phase 1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_mandate` | `(mandate, capability)` | Fail-closed mandate and capability check. | [src](../../../core/services/nexus_peer_messaging.py#L69) |
| function | `_iso_utc` | `(ts)` | — | [src](../../../core/services/nexus_peer_messaging.py#L90) |
| function | `_recipients_of` | `(record)` | — | [src](../../../core/services/nexus_peer_messaging.py#L94) |
| function | `_is_participant` | `(record, principal)` | — | [src](../../../core/services/nexus_peer_messaging.py#L104) |
| function | `_is_recipient` | `(record, principal)` | — | [src](../../../core/services/nexus_peer_messaging.py#L121) |
| function | `_reconcile_status` | `(record, outbox_rows=…)` | Compute honest three-field status without ever conflating delivery with read or model activation. | [src](../../../core/services/nexus_peer_messaging.py#L129) |
| function | `_peer_info` | `(principal_id)` | — | [src](../../../core/services/nexus_peer_messaging.py#L174) |
| function | `discover_peers` | `(mandate)` | List the active principals this caller's individual mandate allows it to address. | [src](../../../core/services/nexus_peer_messaging.py#L195) |
| function | `_check_reply_loop` | `(data, sender, thread_id, parent, *, auto_reply, now)` | Enforce reply-loop protection. Returns ``(reply_depth, auto_reply_hops, error_dict)``. | [src](../../../core/services/nexus_peer_messaging.py#L228) |
| function | `_emit_notifications` | `(record, recipients, *, auto_reply, now)` | Emit ``nexus.message.created`` for non-Jarvis recipients unless suppressed by loop guard. | [src](../../../core/services/nexus_peer_messaging.py#L358) |
| function | `_deliver_message` | `(mandate, *, recipient_label, recipients, room_id, default_thread_id, message_type, summary, body, priority, thread_id, reply_to, task_id, run_id, assignment_id, evidence_refs, idempotency_key, correlation_id, auto_reply, now, automatic=…, suppress_notifications=…, _origin_token=…)` | — | [src](../../../core/services/nexus_peer_messaging.py#L404) |
| function | `post_system_message` | `(*, recipient_principal, summary, body, idempotency_key, room_id=…, thread_id=…, task_id=…, correlation_id=…, evidence_refs=…, now=…)` | Internal-only system notification authored by Centralen (``system:central``). | [src](../../../core/services/nexus_peer_messaging.py#L738) |
| function | `send_message` | `(mandate, *, recipient_principal, message_type, summary, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, idempotency_key=…, correlation_id=…, auto_reply=…, now=…)` | Send a direct message from the verified calling principal to another allowed principal. | [src](../../../core/services/nexus_peer_messaging.py#L802) |
| function | `message_status` | `(mandate, message_id)` | Return separate delivery, read, and model-activation status for a message the caller participates in. | [src](../../../core/services/nexus_peer_messaging.py#L858) |
| function | `mark_read` | `(mandate, message_id, *, now=…)` | Record an explicit read receipt by a recipient. Never changes delivery or model activation status. | [src](../../../core/services/nexus_peer_messaging.py#L900) |

## `core/services/nexus_peer_rooms.py`
_Shared discussion rooms with explicit membership for Nexus (Phase 1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load_rooms` | `()` | — | [src](../../../core/services/nexus_peer_rooms.py#L33) |
| function | `_save_rooms` | `(data)` | — | [src](../../../core/services/nexus_peer_rooms.py#L38) |
| function | `_clean_text` | `(name, value, limit, *, required=…)` | — | [src](../../../core/services/nexus_peer_rooms.py#L42) |
| function | `create_room` | `(mandate, *, title, members, topic=…, now=…)` | Create a shared discussion room with explicit membership bounded by the creator's mandate. | [src](../../../core/services/nexus_peer_rooms.py#L56) |
| function | `add_room_member` | `(mandate, *, room_id, member_principal)` | Explicitly add a member to a room (creator or owner only; bounded by caller's mandate). | [src](../../../core/services/nexus_peer_rooms.py#L135) |
| function | `remove_room_member` | `(mandate, *, room_id, member_principal)` | Explicitly remove a member from a room (creator, owner, or the member leaving voluntarily). | [src](../../../core/services/nexus_peer_rooms.py#L178) |
| function | `list_rooms` | `(mandate, *, limit=…)` | List shared discussion rooms the calling principal is an explicit member of. | [src](../../../core/services/nexus_peer_rooms.py#L212) |
| function | `read_room` | `(mandate, *, room_id, limit=…, include_bodies=…, offset=…, order=…)` | Read a shared discussion room and its ordered messages. Non-members get ``not_found``. | [src](../../../core/services/nexus_peer_rooms.py#L259) |
| function | `post_to_room` | `(mandate, *, room_id, message_type, summary, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, idempotency_key=…, correlation_id=…, auto_reply=…, now=…)` | Post a message into a shared room. Caller must be a member and authorised to address all other members. | [src](../../../core/services/nexus_peer_rooms.py#L328) |

## `core/services/nexus_response_gate.py`
_Nexus External Response Completion Gate._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/nexus_response_gate.py#L78) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_response_gate.py#L83) |
| function | `_ts` | `(now)` | — | [src](../../../core/services/nexus_response_gate.py#L87) |
| function | `_audit` | `(rec, event, now, **detail)` | — | [src](../../../core/services/nexus_response_gate.py#L91) |
| function | `_message` | `(message_id)` | — | [src](../../../core/services/nexus_response_gate.py#L95) |
| function | `classify_inbound` | `(record)` | ``task_request`` | ``relevant_finding`` | ``ordinary``. Pure: reads only the message's own fields (plus a | [src](../../../core/services/nexus_response_gate.py#L104) |
| function | `_is_our_reply` | `(message_id)` | — | [src](../../../core/services/nexus_response_gate.py#L128) |
| function | `intake` | `(message_id, *, now=…)` | Called after a message is stored in the inbox. Idempotent: the same message is one gate item. | [src](../../../core/services/nexus_response_gate.py#L135) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/nexus_response_gate.py#L199) |
| function | `_owner_activity` | `()` | Per proven owner app session: when the OWNER last wrote a message himself (default: real chat tables). | [src](../../../core/services/nexus_response_gate.py#L209) |
| function | `resolve_owner_session` | `(*, now=…, window_s=…, activity=…)` | The ONE session where the owner was last active himself, or ``valid=False`` (fail closed). | [src](../../../core/services/nexus_response_gate.py#L241) |
| function | `_default_task_creator` | `(rec)` | — | [src](../../../core/services/nexus_response_gate.py#L268) |
| function | `_default_notifier` | `(rec, notice)` | Orient the owner through his existing inbox (kind ``nexus_owner_notice``): informs, never asks. | [src](../../../core/services/nexus_response_gate.py#L302) |
| function | `_notify_owner` | `(rec, decision, now, notifier)` | — | [src](../../../core/services/nexus_response_gate.py#L316) |
| function | `decide` | `(message_id, decision, *, reason, consequences=…, acting_session=…, priority=…, delegate_to=…, assignment_id=…, now=…, activity=…, task_creator=…, notifier=…, sender=…)` | Jarvis' own decision on a gated request. No approval is requested for any of them. | [src](../../../core/services/nexus_response_gate.py#L328) |
| function | `_compose` | `(outcome, *, summary, evidence, reason, next_step, condition)` | — | [src](../../../core/services/nexus_response_gate.py#L409) |
| function | `_queue_reply` | `(rec, outcome, ts, *, summary=…, evidence=…, reason=…, next_step=…, condition=…)` | — | [src](../../../core/services/nexus_response_gate.py#L420) |
| function | `_send_pending` | `(rec, ts, sender)` | Send the queued reply. Touches ONLY the communication fields — never ``work_status``. | [src](../../../core/services/nexus_response_gate.py#L431) |
| function | `report_outcome` | `(message_id, outcome, *, summary=…, evidence=…, reason=…, next_step=…, condition=…, actor=…, now=…, sender=…)` | Record the WORK outcome and send the matching reply. Idempotent; works for a delegate too (the | [src](../../../core/services/nexus_response_gate.py#L464) |
| function | `_last_transition_reason` | `(task, target_status)` | — | [src](../../../core/services/nexus_response_gate.py#L512) |
| function | `_last_failure_reason` | `(task)` | — | [src](../../../core/services/nexus_response_gate.py#L519) |
| function | `_last_blocked_reason` | `(task)` | — | [src](../../../core/services/nexus_response_gate.py#L523) |
| function | `_compose_accept_notice` | `(proposal)` | — | [src](../../../core/services/nexus_response_gate.py#L527) |
| function | `_compose_outcome_notice` | `(proposal, task)` | — | [src](../../../core/services/nexus_response_gate.py#L543) |
| function | `dispatch_proposal_notifications` | `(*, proposal_id=…, side_task_id=…, now=…, sender=…)` | Deliver pending accept and terminal-outcome system notices for handed-over Nexus proposals. | [src](../../../core/services/nexus_response_gate.py#L567) |
| function | `archive_for_closed_task` | `(side_task_id=…, *, now=…, stage=…)` | Archive undecided gate items and pending inbound messages targeting closed side tasks. | [src](../../../core/services/nexus_response_gate.py#L653) |
| function | `reconcile` | `(*, now=…, sender=…, notifier=…, activity=…)` | Retry unsent replies and owner notices, confirm reads, promote queued items. Never re-runs work. | [src](../../../core/services/nexus_response_gate.py#L736) |
| function | `_phases` | `(rec)` | — | [src](../../../core/services/nexus_response_gate.py#L784) |
| function | `open_assessments` | `(*, now=…)` | Gate items still in awaiting_assessment: an open, visible commitment (nothing decides them automatically). | [src](../../../core/services/nexus_response_gate.py#L813) |
| function | `mission_control_surface` | `()` | — | [src](../../../core/services/nexus_response_gate.py#L827) |

## `core/services/nexus_review_store.py`
_Authoritative review store for Nexus (table `nexus_reviews` in jarvis.db)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ReviewStoreError` | `` | Invalid input or illegal lifecycle transition. | [src](../../../core/services/nexus_review_store.py#L35) |
| function | `_now` | `()` | — | [src](../../../core/services/nexus_review_store.py#L39) |
| function | `_ensure` | `(conn)` | — | [src](../../../core/services/nexus_review_store.py#L43) |
| function | `_row` | `(row)` | — | [src](../../../core/services/nexus_review_store.py#L62) |
| function | `create_review` | `(*, principal_id, requested_by, target_kind, target_ref, base_commit=…)` | — | [src](../../../core/services/nexus_review_store.py#L66) |
| function | `list_reviews` | `(principal_id, status=…, limit=…)` | — | [src](../../../core/services/nexus_review_store.py#L85) |
| function | `get_review` | `(principal_id, review_id)` | — | [src](../../../core/services/nexus_review_store.py#L100) |
| function | `claim_review` | `(principal_id, review_id)` | requested -> claimed. Unknown/foreign -> ReviewStoreError('not found'). | [src](../../../core/services/nexus_review_store.py#L111) |
| function | `decide_review` | `(principal_id, review_id, decision, rationale)` | requested|claimed -> decided (a requested review is claimed implicitly). | [src](../../../core/services/nexus_review_store.py#L127) |

## `core/services/nexus_sender_proof.py`
_Afsender-bevis: en signatur der binder en besked til den principal der skrev den._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_master_key` | `()` | Husets master-secret. Samme vej som recall-ownership bruger. | [src](../../../core/services/nexus_sender_proof.py#L53) |
| function | `_signing_key` | `(principal_id)` | Én nøgle pr. principal, afledt — aldrig delt mellem principaler. | [src](../../../core/services/nexus_sender_proof.py#L63) |
| function | `key_id` | `(principal_id)` | Et offentligt, ikke-hemmeligt id for nøglen, så en post kan siges at | [src](../../../core/services/nexus_sender_proof.py#L69) |
| function | `_canonical` | `(record)` | — | [src](../../../core/services/nexus_sender_proof.py#L75) |
| function | `sign_record` | `(record)` | Tilføj `sender_signature` og `sender_key_id` til en post. Muterer og returnerer den. | [src](../../../core/services/nexus_sender_proof.py#L80) |
| function | `verify_record` | `(record)` | Genberegn signaturen og sig hvad posten faktisk er. | [src](../../../core/services/nexus_sender_proof.py#L98) |

## `core/services/nexus_shared_links.py`
_Private and public share links + owner standing public-share mandate for Nexus Shared Workspaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `reset_rate_limits` | `()` | Clear in-memory public link rate-limit buckets (for isolated tests). | [src](../../../core/services/nexus_shared_links.py#L75) |
| function | `_check_public_rate_limit` | `(key, *, now=…, limit=…)` | — | [src](../../../core/services/nexus_shared_links.py#L81) |
| function | `_links_path` | `(root)` | — | [src](../../../core/services/nexus_shared_links.py#L96) |
| function | `_policy_path` | `(root)` | — | [src](../../../core/services/nexus_shared_links.py#L100) |
| function | `_load_links` | `(root)` | — | [src](../../../core/services/nexus_shared_links.py#L104) |
| function | `_save_links` | `(root, links)` | — | [src](../../../core/services/nexus_shared_links.py#L111) |
| function | `_load_policy` | `(root)` | — | [src](../../../core/services/nexus_shared_links.py#L115) |
| function | `_save_policy` | `(root, policy)` | — | [src](../../../core/services/nexus_shared_links.py#L125) |
| function | `_parse_iso_ts` | `(value)` | — | [src](../../../core/services/nexus_shared_links.py#L129) |
| function | `_require_human_owner` | `(mandate)` | — | [src](../../../core/services/nexus_shared_links.py#L142) |
| function | `get_public_policy` | `(mandate, *, root=…)` | Read the standing public-share mandate policy (owner only). | [src](../../../core/services/nexus_shared_links.py#L153) |
| function | `set_public_policy` | `(mandate, *, enabled=…, principal_id=…, allowed_workspaces=…, allow_live_links=…, max_ttl_seconds=…, expires_at=…, root=…)` | Configure the owner's standing public-share mandate (owner only). | [src](../../../core/services/nexus_shared_links.py#L160) |
| function | `revoke_public_policy` | `(mandate, *, principal_id, root=…)` | Revoke one principal's standing public-share mandate immediately (owner only). | [src](../../../core/services/nexus_shared_links.py#L223) |
| function | `_check_standing_public_mandate` | `(sroot, mandate, principal, workspace_id, *, target_mode, ttl_seconds, now_ts=…)` | Enforce owner's standing public-share mandate for non-human-owner principals. | [src](../../../core/services/nexus_shared_links.py#L248) |
| function | `_public_link_projection` | `(rec)` | Safe metadata projection for list/create responses. NEVER carries raw token or hash. | [src](../../../core/services/nexus_shared_links.py#L310) |
| function | `_resolve_target_file_and_revision` | `(sroot, mandate, principal, workspace_id, *, file_id, path, target_mode, revision)` | — | [src](../../../core/services/nexus_shared_links.py#L334) |
| function | `create_private_link` | `(mandate, *, workspace_id, file_id=…, path=…, allowed_principals=…, allowed_room_id=…, target_mode=…, revision=…, expires_in_seconds=…, now_ts=…, root=…)` | Create a private/closed share link requiring explicit authenticated recipients or room. | [src](../../../core/services/nexus_shared_links.py#L370) |
| function | `create_public_link` | `(mandate, *, workspace_id, file_id=…, path=…, target_mode=…, revision=…, expires_in_seconds=…, now_ts=…, root=…)` | Create an explicit public read-only link (requires share_public capability + standing mandate). | [src](../../../core/services/nexus_shared_links.py#L487) |
| function | `list_links` | `(mandate, *, workspace_id, include_revoked=…, root=…)` | List share links for a shared workspace (metadata only; never raw tokens). | [src](../../../core/services/nexus_shared_links.py#L592) |
| function | `revoke_link` | `(mandate, *, link_id, root=…)` | Revoke a private or public share link immediately. | [src](../../../core/services/nexus_shared_links.py#L618) |
| function | `_fetch_link_payload` | `(sroot, rec, *, public)` | — | [src](../../../core/services/nexus_shared_links.py#L664) |
| function | `resolve_private_link` | `(mandate, *, link_id, now_ts=…, root=…)` | Resolve a closed/private share link with live ongoing authorization checks. | [src](../../../core/services/nexus_shared_links.py#L708) |
| function | `resolve_public_link` | `(token, *, client_ip=…, now_ts=…, rate_limit_max=…, root=…)` | Resolve an unauthenticated public share link by raw token (NEVER logged!). | [src](../../../core/services/nexus_shared_links.py#L794) |

## `core/services/nexus_shared_security.py`
_Security primitives for the Nexus Shared Workspace._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SharedWorkspaceError` | `` | Structured refusal error carrying a stable machine-readable code. | [src](../../../core/services/nexus_shared_security.py#L133) |
| method | `SharedWorkspaceError.__init__` | `(self, message, code=…)` | — | [src](../../../core/services/nexus_shared_security.py#L136) |
| function | `now_iso` | `()` | — | [src](../../../core/services/nexus_shared_security.py#L141) |
| function | `sha256_bytes` | `(data)` | — | [src](../../../core/services/nexus_shared_security.py#L145) |
| function | `sha256_file` | `(path)` | — | [src](../../../core/services/nexus_shared_security.py#L149) |
| function | `generate_share_token` | `()` | Generate a cryptographically unpredictable 256-bit URL-safe share token. | [src](../../../core/services/nexus_shared_security.py#L157) |
| function | `hash_share_token` | `(token)` | Hash a raw share token with SHA-256; only the hash is ever persisted. | [src](../../../core/services/nexus_shared_security.py#L162) |
| function | `constant_time_equal` | `(a, b)` | — | [src](../../../core/services/nexus_shared_security.py#L167) |
| function | `validate_workspace_id` | `(raw)` | — | [src](../../../core/services/nexus_shared_security.py#L171) |
| function | `validate_file_id` | `(raw)` | — | [src](../../../core/services/nexus_shared_security.py#L183) |
| function | `validate_link_id` | `(raw)` | — | [src](../../../core/services/nexus_shared_security.py#L192) |
| function | `validate_upload_id` | `(raw)` | — | [src](../../../core/services/nexus_shared_security.py#L201) |
| function | `is_credential_filename` | `(name)` | — | [src](../../../core/services/nexus_shared_security.py#L210) |
| function | `validate_rel_path` | `(raw, *, allow_root=…)` | Validate and normalize a logical POSIX path inside a shared workspace. | [src](../../../core/services/nexus_shared_security.py#L223) |
| function | `ensure_no_symlink_chain` | `(root, target)` | Verify neither ``root`` nor any component between ``root`` and ``target`` is a symlink. | [src](../../../core/services/nexus_shared_security.py#L273) |
| function | `is_binary_bytes` | `(data)` | Heuristic check: NUL byte or invalid UTF-8 indicates binary data. | [src](../../../core/services/nexus_shared_security.py#L301) |
| function | `guess_mime_type` | `(rel_path, data, supplied_mime=…)` | Resolve a normalized MIME type without blindly trusting active web types. | [src](../../../core/services/nexus_shared_security.py#L314) |
| function | `detect_secrets_in_bytes` | `(data, rel_path=…)` | Return a non-empty reason if ``data`` or ``rel_path`` appears to carry secrets/credentials. | [src](../../../core/services/nexus_shared_security.py#L325) |
| function | `is_unsafe_executable` | `(rel_path, mime_type, data=…)` | — | [src](../../../core/services/nexus_shared_security.py#L356) |
| function | `is_active_web_content` | `(rel_path, mime_type, data=…)` | — | [src](../../../core/services/nexus_shared_security.py#L367) |
| function | `check_public_content_safety` | `(rel_path, mime_type, data)` | Refuse secrets, executables, and active web content before public publication. | [src](../../../core/services/nexus_shared_security.py#L379) |
| function | `scan_blob_for_malware` | `(path, *, fail_closed=…)` | Run existing malware scanner contract when available; infected ALWAYS refused. | [src](../../../core/services/nexus_shared_security.py#L399) |
| function | `safe_download_headers` | `(filename, mime_type, *, sha256, revision, file_id, public=…)` | Build safe download MIME type and security headers preventing XSS / active execution. | [src](../../../core/services/nexus_shared_security.py#L419) |
| function | `sanitize_audit_payload` | `(payload)` | Strip any forbidden token/secret keys before emitting to EventBus or audit log. | [src](../../../core/services/nexus_shared_security.py#L460) |
| function | `write_private_atomic` | `(path, data)` | Atomically write bytes with mode 0600 and fsync so crashes never leave half-files. | [src](../../../core/services/nexus_shared_security.py#L478) |
| function | `audit_shared_event` | `(event_type, payload, *, audit_log_path=…)` | Publish a sanitized, token-free audit event to EventBus and optional private JSONL log. | [src](../../../core/services/nexus_shared_security.py#L498) |

## `core/services/nexus_shared_store.py`
_Authoritative persistent storage and versioning engine for Nexus Shared Workspaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `shared_root` | `(override=…)` | Resolve the authoritative shared workspace storage root (never repo or private workspaces). | [src](../../../core/services/nexus_shared_store.py#L104) |
| function | `audit_log_path` | `(root=…)` | — | [src](../../../core/services/nexus_shared_store.py#L121) |
| function | `_audit` | `(event_type, payload, *, root=…)` | — | [src](../../../core/services/nexus_shared_store.py#L125) |
| function | `_file_lock` | `(lock_path)` | Re-entrant cross-process exclusive flock keyed by lock_path. | [src](../../../core/services/nexus_shared_store.py#L130) |
| function | `_index_path` | `(root)` | — | [src](../../../core/services/nexus_shared_store.py#L153) |
| function | `_workspace_dir` | `(root, workspace_id)` | — | [src](../../../core/services/nexus_shared_store.py#L157) |
| function | `_manifest_path` | `(root, workspace_id)` | — | [src](../../../core/services/nexus_shared_store.py#L161) |
| function | `_blob_path` | `(root, sha256)` | — | [src](../../../core/services/nexus_shared_store.py#L165) |
| function | `_upload_dir` | `(root, upload_id)` | — | [src](../../../core/services/nexus_shared_store.py#L171) |
| function | `_load_json` | `(path, default)` | — | [src](../../../core/services/nexus_shared_store.py#L175) |
| function | `_save_json` | `(path, data)` | — | [src](../../../core/services/nexus_shared_store.py#L184) |
| function | `is_owner_mandate` | `(mandate)` | True for owner-level internal mandates (human owner or jarvis with '*'). | [src](../../../core/services/nexus_shared_store.py#L190) |
| function | `is_human_owner` | `(mandate)` | True ONLY for the verified human owner (never external peers, never jarvis). | [src](../../../core/services/nexus_shared_store.py#L201) |
| function | `require_mandate` | `(mandate, capability)` | Verify active mandate, principal identity, and exact capability fail-closed. | [src](../../../core/services/nexus_shared_store.py#L212) |
| function | `_normalize_members_input` | `(mandate, principal, raw_members, *, creator_role=…)` | Parse explicit membership map or list. Wildcards are forbidden. | [src](../../../core/services/nexus_shared_store.py#L227) |
| function | `_member_role` | `(manifest, mandate, principal)` | — | [src](../../../core/services/nexus_shared_store.py#L275) |
| function | `_require_workspace_access` | `(root, workspace_id, mandate, principal, *, require_write=…, require_admin=…)` | Load manifest and enforce explicit workspace membership (anti-probing NOT_FOUND for non-members). | [src](../../../core/services/nexus_shared_store.py#L285) |
| function | `_workspace_unique_bytes` | `(manifest)` | — | [src](../../../core/services/nexus_shared_store.py#L320) |
| function | `_total_archive_blob_bytes` | `(root)` | — | [src](../../../core/services/nexus_shared_store.py#L330) |
| function | `_store_blob` | `(root, data, *, scan=…, fail_closed_scan=…)` | Store immutable bytes in CAS with atomic write (0600, fsync, replace). | [src](../../../core/services/nexus_shared_store.py#L349) |
| function | `read_blob_verified` | `(root, sha256)` | Read a CAS blob and verify its SHA-256 digest before returning. | [src](../../../core/services/nexus_shared_store.py#L385) |
| function | `_check_quotas` | `(root, manifest, new_bytes, new_sha)` | — | [src](../../../core/services/nexus_shared_store.py#L396) |
| function | `format_file_ref` | `(workspace_id, file_id, revision, sha256)` | — | [src](../../../core/services/nexus_shared_store.py#L423) |
| function | `parse_file_ref` | `(ref)` | — | [src](../../../core/services/nexus_shared_store.py#L427) |
| function | `_find_file` | `(manifest, *, file_id=…, path=…)` | — | [src](../../../core/services/nexus_shared_store.py#L439) |
| function | `_file_summary` | `(workspace_id, entry)` | — | [src](../../../core/services/nexus_shared_store.py#L461) |
| function | `create_workspace` | `(mandate, *, workspace_id, members, description=…, room_id=…, quota_bytes=…, root=…)` | Create a persistent shared workspace with explicit membership. | [src](../../../core/services/nexus_shared_store.py#L486) |
| function | `list_workspaces` | `(mandate, *, root=…)` | List shared workspaces the caller is an explicit member of (or all for human owner). | [src](../../../core/services/nexus_shared_store.py#L575) |
| function | `update_members` | `(mandate, *, workspace_id, add=…, remove=…, root=…)` | Add, update, or remove explicit members in a shared workspace (admin/owner only). | [src](../../../core/services/nexus_shared_store.py#L610) |
| function | `list_files` | `(mandate, *, workspace_id, prefix=…, include_deleted=…, limit=…, root=…)` | List files and virtual folder prefixes in a shared workspace. | [src](../../../core/services/nexus_shared_store.py#L660) |
| function | `_commit_bytes_locked` | `(sroot, ws_id, manifest, *, principal, rel_path, data, mime_type, expected_revision, message, origin_ref=…)` | Internal helper executed while holding the workspace flock. | [src](../../../core/services/nexus_shared_store.py#L704) |
| function | `write_file` | `(mandate, *, workspace_id, path, data, mime_type=…, expected_revision=…, message=…, origin_ref=…, root=…)` | Write (create or update) a text or binary file with optimistic concurrency. | [src](../../../core/services/nexus_shared_store.py#L825) |
| function | `read_file` | `(mandate, *, workspace_id, file_id=…, path=…, revision=…, inline_limit=…, root=…)` | Read a file's metadata and bytes/text (current or specific revision). | [src](../../../core/services/nexus_shared_store.py#L866) |
| function | `read_file_bytes` | `(mandate, *, workspace_id, file_id=…, path=…, revision=…, root=…)` | Read raw verified bytes for HTTP binary download (no inline size cap). | [src](../../../core/services/nexus_shared_store.py#L947) |
| function | `move_file` | `(mandate, *, workspace_id, file_id=…, path=…, new_path, expected_revision, message=…, root=…)` | Move or rename a file while preserving its file_id and full revision history. | [src](../../../core/services/nexus_shared_store.py#L978) |
| function | `delete_file` | `(mandate, *, workspace_id, file_id=…, path=…, expected_revision, message=…, root=…)` | Soft-delete a file (recoverable via restore_file; preserves full history). | [src](../../../core/services/nexus_shared_store.py#L1043) |

## `core/services/nexus_shared_transfer.py`
_History/restore, chunked uploads, sandbox input staging, and backup/recovery for Nexus Shared Workspaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_st` | `()` | — | [src](../../../core/services/nexus_shared_transfer.py#L35) |
| function | `file_history` | `(mandate, *, workspace_id, file_id=…, path=…, root=…)` | Return full ordered revision history of a file (including soft-deleted files). | [src](../../../core/services/nexus_shared_transfer.py#L42) |
| function | `lookup_version` | `(mandate, *, workspace_id, file_id=…, path=…, revision=…, sha256=…, include_content=…, root=…)` | Look up a specific file version by revision number or SHA-256 hash. | [src](../../../core/services/nexus_shared_transfer.py#L67) |
| function | `restore_file` | `(mandate, *, workspace_id, file_id=…, path=…, target_revision=…, expected_revision=…, message=…, root=…)` | Restore a prior revision (or undelete) as a NEW revision preserving history & authorship. | [src](../../../core/services/nexus_shared_transfer.py#L112) |
| function | `init_chunked_upload` | `(mandate, *, workspace_id, path, total_size, expected_sha256=…, expected_revision=…, mime_type=…, message=…, root=…)` | Initialize a resumable chunked upload session for binary or large files. | [src](../../../core/services/nexus_shared_transfer.py#L204) |
| function | `append_upload_chunk` | `(mandate, *, upload_id, offset, chunk, root=…)` | Append one verified sequential chunk to an active upload session. | [src](../../../core/services/nexus_shared_transfer.py#L264) |
| function | `commit_chunked_upload` | `(mandate, *, upload_id, root=…)` | Verify completed upload session and atomically commit it as a file revision. | [src](../../../core/services/nexus_shared_transfer.py#L318) |
| function | `resolve_file_ref` | `(mandate, *, ref, root=…)` | Verify and resolve a canonical ``nexus-file://...`` collaboration reference. | [src](../../../core/services/nexus_shared_transfer.py#L370) |
| function | `stage_versioned_input` | `(mandate, *, workspace_id, file_id, revision, target_private_workspace_id, root=…)` | Copy ONE explicit immutable file revision into the caller's OWN isolated workspace. | [src](../../../core/services/nexus_shared_transfer.py#L402) |
| function | `verify_integrity_and_recover` | `(root=…)` | Clean stale ``.tmp`` crash debris and verify SHA-256 of every referenced blob. | [src](../../../core/services/nexus_shared_transfer.py#L461) |
| function | `backup_archive` | `(backup_path, *, root=…)` | Create a verified, atomic 0600 tar.gz snapshot of the shared workspace archive. | [src](../../../core/services/nexus_shared_transfer.py#L509) |
| function | `restore_archive` | `(backup_path, *, target_root)` | Safely restore a backup archive into ``target_root`` and verify all checksums. | [src](../../../core/services/nexus_shared_transfer.py#L560) |

## `core/services/nexus_task_comment_store.py`
_Persistent comment store for Nexus side tasks (table `nexus_task_comments`)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `CommentStoreError` | `` | Invalid input. Raised before anything is written. | [src](../../../core/services/nexus_task_comment_store.py#L55) |
| function | `_now` | `()` | — | [src](../../../core/services/nexus_task_comment_store.py#L59) |
| function | `_ensure` | `(conn)` | — | [src](../../../core/services/nexus_task_comment_store.py#L63) |
| function | `_row` | `(row)` | — | [src](../../../core/services/nexus_task_comment_store.py#L85) |
| function | `_clean_evidence` | `(refs)` | — | [src](../../../core/services/nexus_task_comment_store.py#L94) |
| function | `add_comment` | `(*, side_task_id, principal_id, body, kind=…, evidence_refs=…, reply_to=…, idempotency_key=…)` | Write one comment. Returns the row, with ``deduplicated`` on a retry. | [src](../../../core/services/nexus_task_comment_store.py#L114) |
| function | `get_comment` | `(principal_id, comment_id)` | One comment, only if it belongs to ``principal_id``. Foreign = unknown. | [src](../../../core/services/nexus_task_comment_store.py#L183) |
| function | `list_comments` | `(side_task_id, *, limit=…)` | Every comment on one task, oldest first. | [src](../../../core/services/nexus_task_comment_store.py#L197) |
| function | `count_comments` | `(side_task_id)` | How many comments a task carries — used for the list projection. | [src](../../../core/services/nexus_task_comment_store.py#L217) |
| function | `page_comments` | `(side_task_id, *, limit, order, cursor=…)` | Read a bounded stable-key page and count from one SQLite snapshot. | [src](../../../core/services/nexus_task_comment_store.py#L230) |

## `core/services/nexus_worker_audit.py`
_Append-only audit receiver for Nexus worker access (fase 1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `AuditWriteError` | `` | Fail-closed: audit kunne ikke skrives, og adgang skal afvises. | [src](../../../core/services/nexus_worker_audit.py#L37) |
| function | `_audit_dir` | `()` | Resolvér state-roden ved kald, så JARVIS_STATE_DIR i tests virker. | [src](../../../core/services/nexus_worker_audit.py#L41) |
| function | `audit_path` | `()` | — | [src](../../../core/services/nexus_worker_audit.py#L48) |
| function | `_validate` | `(event)` | — | [src](../../../core/services/nexus_worker_audit.py#L52) |
| function | `append_event` | `(event)` | Skriv én audit-linje og fsync. Enhver fejl rejser AuditWriteError. | [src](../../../core/services/nexus_worker_audit.py#L77) |

## `core/services/non_visible_fallback.py`
_Non-visible (autonomous) LLM fallback chain._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ubrugeligt_svar` | `(result)` | True hvis poolen svarede med noget der ikke er et svar. | [src](../../../core/services/non_visible_fallback.py#L25) |
| function | `_fallback_enabled` | `()` | Læs feature-flag; default False. Monkeypatchbar i tests. | [src](../../../core/services/non_visible_fallback.py#L38) |
| function | `_rate_cap_enabled` | `()` | Læs rate-cap feature-flag; default False. Monkeypatchbar i tests. | [src](../../../core/services/non_visible_fallback.py#L43) |
| function | `_observe_central` | `(payload)` | Task 15: let observabilitet på ON-stien → Centralens system/cheap_pool. | [src](../../../core/services/non_visible_fallback.py#L48) |
| function | `run_non_visible_with_fallback` | `(*, message, primary_call, run_is_autonomous, task_kind=…)` | Prøv primary_call() (ollama). Ved fejl: fald til den gratis cheap-lane | [src](../../../core/services/non_visible_fallback.py#L58) |

## `core/services/non_visible_lane_execution.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `cheap_lane_execution_truth` | `()` | — | [src](../../../core/services/non_visible_lane_execution.py#L39) |
| function | `execute_cheap_lane` | `(*, message, task_kind=…)` | Run a message through the cheap lane. | [src](../../../core/services/non_visible_lane_execution.py#L59) |
| function | `_prompt_fra_messages` | `(messages)` | Fald tilbage til samtalen når kalderen kun gav `messages`. | [src](../../../core/services/non_visible_lane_execution.py#L78) |
| function | `_observeret_navn` | `(svar, bedt_om_provider)` | Hvem svarede — med udbyder foran hvis det ikke var den vi spurgte. | [src](../../../core/services/non_visible_lane_execution.py#L105) |
| function | `execute_with_role_or_fallback` | `(*, message=…, provider=…, model=…, requires_tools=…, messages=…, tools=…, lane=…, owner_user_id=…)` | Run the message on the role's preferred provider/model first, fall | [src](../../../core/services/non_visible_lane_execution.py#L115) |
| function | `local_lane_execution_truth` | `()` | — | [src](../../../core/services/non_visible_lane_execution.py#L422) |
| function | `coding_lane_execution_truth` | `()` | — | [src](../../../core/services/non_visible_lane_execution.py#L443) |
| function | `execute_coding_lane` | `(*, message)` | — | [src](../../../core/services/non_visible_lane_execution.py#L474) |
| function | `_lane_status` | `(target)` | — | [src](../../../core/services/non_visible_lane_execution.py#L478) |
| function | `_coding_lane_readiness` | `(target)` | — | [src](../../../core/services/non_visible_lane_execution.py#L492) |
| function | `_local_lane_readiness` | `(target)` | — | [src](../../../core/services/non_visible_lane_execution.py#L700) |
| function | `_coding_auth_path` | `(*, provider, auth_mode)` | — | [src](../../../core/services/non_visible_lane_execution.py#L761) |
| function | `_local_auth_path` | `(*, provider, auth_mode)` | — | [src](../../../core/services/non_visible_lane_execution.py#L777) |
| function | `_github_copilot_auth_state` | `(*, oauth_state)` | — | [src](../../../core/services/non_visible_lane_execution.py#L785) |
| function | `_github_copilot_status` | `(*, auth_state)` | — | [src](../../../core/services/non_visible_lane_execution.py#L809) |
| function | `_github_copilot_auth_status` | `(*, auth_state, exchange_readiness)` | — | [src](../../../core/services/non_visible_lane_execution.py#L833) |
| function | `_github_copilot_provider_status` | `(*, auth_state)` | — | [src](../../../core/services/non_visible_lane_execution.py#L865) |
| function | `_coding_lane_probe` | `(*, provider, model, auth_profile, credentials_ready, base_url)` | — | [src](../../../core/services/non_visible_lane_execution.py#L889) |
| function | `_probe_codex_cli_target` | `(*, model)` | — | [src](../../../core/services/non_visible_lane_execution.py#L931) |
| function | `_probe_ollama_local_target` | `(*, model, base_url)` | — | [src](../../../core/services/non_visible_lane_execution.py#L971) |
| function | `_probe_openai_coding_target` | `(*, provider, model, auth_profile, base_url)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1012) |
| function | `_execute_lane` | `(*, message, truth)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1055) |
| function | `_execute_codex_cli` | `(*, message, model)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1180) |
| function | `_resolve_codex_cli_executable` | `()` | — | [src](../../../core/services/non_visible_lane_execution.py#L1223) |
| function | `_load_provider_api_key` | `(*, provider, profile)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1238) |
| function | `_post_openai_responses` | `(*, base_url, payload, api_key)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1257) |
| function | `_post_openrouter_chat_completion` | `(*, base_url, payload, api_key)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1272) |
| function | `_extract_output_text` | `(data)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1289) |
| function | `_extract_openrouter_text` | `(data)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1309) |
| function | `_load_github_copilot_token` | `(*, profile)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1321) |
| function | `_github_copilot_request_headers` | `(session_token, *, accept=…)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1338) |
| function | `_post_github_copilot_chat_completion` | `(*, payload, profile)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1353) |
| function | `_extract_github_copilot_text` | `(data)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1374) |
| function | `fetch_github_copilot_models` | `(*, profile)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1386) |
| function | `_estimate_tokens` | `(text)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1413) |

## `core/services/non_visible_rate_cap.py`
_Global leaky-bucket rate cap FORAN den non-visible cheap-lane pool._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | Wall-clock i sekunder. Monkeypatchbar i tests. | [src](../../../core/services/non_visible_rate_cap.py#L34) |
| function | `reset` | `()` | Nulstil alle buckets (til tests + boot). | [src](../../../core/services/non_visible_rate_cap.py#L39) |
| function | `allow` | `(tokens=…)` | Forbrug 1 request + `tokens` tokens hvis begge buckets har plads; ellers | [src](../../../core/services/non_visible_rate_cap.py#L49) |

## `core/services/notes_connector.py`
_Huskesedler-connector (lokal) — simple per-bruger notater._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_store` | `()` | — | [src](../../../core/services/notes_connector.py#L68) |
| function | `_bucket` | `(user_id)` | — | [src](../../../core/services/notes_connector.py#L73) |
| function | `_save` | `(user_id, notes)` | — | [src](../../../core/services/notes_connector.py#L78) |
| function | `add_note` | `(user_id, text, *, now=…)` | — | [src](../../../core/services/notes_connector.py#L84) |
| function | `list_notes` | `(user_id, *, limit=…)` | — | [src](../../../core/services/notes_connector.py#L96) |
| function | `search_notes` | `(user_id, query)` | — | [src](../../../core/services/notes_connector.py#L105) |
| function | `delete_note` | `(user_id, note_id)` | — | [src](../../../core/services/notes_connector.py#L114) |

## `core/services/notification_bridge.py`
_Notification bridge — lets Jarvis push messages to the active session._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `pin_session` | `(session_id)` | Record which session the user is currently viewing. Call on every user message. | [src](../../../core/services/notification_bridge.py#L30) |
| function | `get_pinned_session_id` | `()` | Return the currently pinned session ID, or empty string if none. | [src](../../../core/services/notification_bridge.py#L44) |
| function | `_push_proactive` | `(session_id, text)` | Spejl en proaktiv session-notifikation som mobil-push til sessionens ejer. | [src](../../../core/services/notification_bridge.py#L74) |
| function | `delivery_succeeded` | `(result)` | True når notifikationen er ANTAGET til levering. | [src](../../../core/services/notification_bridge.py#L94) |
| function | `delivery_confirmed` | `(result)` | True KUN når beskeden er skrevet ind i sessionen nu (status "ok"). | [src](../../../core/services/notification_bridge.py#L107) |
| function | `_koe_afsender` | `(user_id, workspace_name)` | Kun de afsender-felter der faktisk er sat — se begrundelsen ved | [src](../../../core/services/notification_bridge.py#L118) |
| function | `send_session_notification` | `(content, *, source=…, urgent=…, session_id=…, user_id=…, workspace_name=…, push=…, importance=…, dedupe_key=…)` | Append a proactive message to the most recently active chat session. | [src](../../../core/services/notification_bridge.py#L130) |
| function | `_boredom_listener_loop` | `()` | Background thread that listens for boredom_productive events. | [src](../../../core/services/notification_bridge.py#L347) |
| function | `_reset_boredom_level_listener_loop` | `()` | Background thread that resets the boredom notification guard when level drops. | [src](../../../core/services/notification_bridge.py#L395) |
| function | `start_notification_bridge` | `()` | Start the boredom notification listener threads. | [src](../../../core/services/notification_bridge.py#L421) |
| function | `stop_notification_bridge` | `()` | Stop the boredom notification listener. | [src](../../../core/services/notification_bridge.py#L433) |

## `core/services/notification_router.py`
_Unified proactive notification routing (spec docs/specs/2026-06-20-...)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/notification_router.py#L41) |
| function | `get_preferences` | `(user_id)` | Returnér brugerens præferencer (defaults hvis ingen række). | [src](../../../core/services/notification_router.py#L46) |
| function | `set_preferences` | `(user_id, **kwargs)` | Upsert. Kun kendte nøgler ('global' + per-type + quiet_start/end). Validerer | [src](../../../core/services/notification_router.py#L62) |
| function | `resolve_channel` | `(prefs, notification_type)` | Prioritet: type-specifik override → global → 'auto'. | [src](../../../core/services/notification_router.py#L90) |
| function | `is_quiet_hours` | `(prefs, now_hm=…)` | Er vi i quiet hours? now_hm = 'HH:MM' (server-lokal hvis None). Håndterer | [src](../../../core/services/notification_router.py#L98) |
| function | `_next_delivery_iso` | `(deliver_after_hm, *, now=…)` | Næste lokale forekomst af ``HH:MM`` som fuldt UTC-tidsstempel. | [src](../../../core/services/notification_router.py#L112) |
| function | `_enqueue_delayed` | `(user_id, ntype, payload, importance, deliver_after_hm)` | Gem en notifikation til næste forekomst af quiet_end. | [src](../../../core/services/notification_router.py#L127) |
| function | `_alder_timer` | `(created_at, nu)` | Timer siden rækken blev lagt i kø. None hvis tidspunktet er ulæseligt — | [src](../../../core/services/notification_router.py#L156) |
| function | `_effective_now` | `(now_hm)` | — | [src](../../../core/services/notification_router.py#L169) |
| function | `_delivery_due` | `(deliver_after, *, now_local)` | — | [src](../../../core/services/notification_router.py#L180) |
| function | `_digest_line` | `(ntype, payload)` | — | [src](../../../core/services/notification_router.py#L195) |
| function | `_quiet_digest` | `(rows)` | — | [src](../../../core/services/notification_router.py#L209) |
| function | `_mark_delivered` | `(ids, delivered_at)` | — | [src](../../../core/services/notification_router.py#L229) |
| function | `fire_due_delayed` | `(now_hm=…, *, max_per_run=…)` | Lever forfaldne udskudte notifikationer (kaldes af heartbeat-poll'en). | [src](../../../core/services/notification_router.py#L237) |
| function | `_deliver_ntfy` | `(payload)` | — | [src](../../../core/services/notification_router.py#L306) |
| function | `_deliver_to_channel` | `(uid, channel, payload, ntype)` | Lever til én konkret kanal. Returnerer True ved succes. | [src](../../../core/services/notification_router.py#L316) |
| function | `_feed_titel_og_tekst` | `(notification_type, payload)` | Payloads er ikke ens — nogle sender title+body, andre title+preview+body, | [src](../../../core/services/notification_router.py#L396) |
| function | `_foed_feed_raekke` | `(user_id, notification_type, payload)` | Læg én åben række i notifikations-feeden for en router-drevet slags. | [src](../../../core/services/notification_router.py#L410) |
| function | `route_proactive_notification` | `(user_id, notification_type, payload, importance=…, *, _skip_quiet=…, feed=…)` | Samlet routing for alle proaktive notifikationer — B-batch 2: leverings-udfald | [src](../../../core/services/notification_router.py#L426) |
| function | `_route_proactive_notification_impl` | `(user_id, notification_type, payload, importance=…, *, _skip_quiet=…)` | Samlet routing for alle proaktive notifikationer. | [src](../../../core/services/notification_router.py#L484) |
| function | `reset_delivery` | `()` | — | [src](../../../core/services/notification_router.py#L543) |
| function | `_new_id` | `()` | — | [src](../../../core/services/notification_router.py#L552) |
| function | `_send_fcm` | `(user_id, device_key, data)` | — | [src](../../../core/services/notification_router.py#L556) |
| function | `_send_desktop` | `(user_id, item)` | — | [src](../../../core/services/notification_router.py#L561) |
| function | `_fallback_blast` | `(user_id, data)` | — | [src](../../../core/services/notification_router.py#L566) |
| function | `_deliver` | `(user_id, target, notif_id, payload)` | — | [src](../../../core/services/notification_router.py#L571) |
| function | `_arm_timer` | `(notif_id)` | — | [src](../../../core/services/notification_router.py#L593) |
| function | `_ordn_efter_flade` | `(ranked, surface)` | Saet enhederne paa DEN flade turen blev skrevet fra forrest. | [src](../../../core/services/notification_router.py#L607) |
| function | `route_device_aware` | `(user_id, payload, kind)` | Lever en notifikation til brugerens bedste enhed + arm eskalering. | [src](../../../core/services/notification_router.py#L632) |
| function | `_escalate` | `(notif_id)` | — | [src](../../../core/services/notification_router.py#L658) |
| function | `ack` | `(notif_id, user_id)` | Annullér eskalering for en leveret notifikation (kaldt af /notifications/ack). | [src](../../../core/services/notification_router.py#L670) |
| function | `_discord_connected` | `()` | — | [src](../../../core/services/notification_router.py#L696) |
| function | `_app_device_live` | `(uid)` | Er en app-enhed AKTIVT online (frisk ping), ikke bare en registreret token? | [src](../../../core/services/notification_router.py#L704) |
| function | `_deliver_content` | `(uid, channel, text)` | — | [src](../../../core/services/notification_router.py#L721) |
| function | `deliver_message` | `(user_id, text, ntype=…, importance=…)` | Lever proaktivt INDHOLD efter brugerens kanal-præference. | [src](../../../core/services/notification_router.py#L756) |

## `core/services/notifikationer.py`
_Notifikations-feedens lager (spec docs/superpowers/specs/2026-09-21-...)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_udsend` | `(slags_haendelse, nid, user_id, slags)` | Live-vejen til klokken. Fejler den, skal FEEDEN stadig virke — men den | [src](../../../core/services/notifikationer.py#L27) |
| function | `_nu` | `()` | — | [src](../../../core/services/notifikationer.py#L44) |
| function | `opret` | `(*, user_id, slags, kilde, titel, tekst=…, ref=…, session_id=…, data=…)` | Laeg en notifikation. Returnerer id. | [src](../../../core/services/notifikationer.py#L48) |
| function | `aabne` | `(user_id, *, er_owner)` | Aabne raekker for denne bruger. RAA — se hydreringen for den rigtige feed. | [src](../../../core/services/notifikationer.py#L100) |
| function | `afsluttede` | `(user_id, *, dage=…)` | KLAREDE raekker for denne bruger — de sidste `dage`. RAA. | [src](../../../core/services/notifikationer.py#L123) |
| function | `_med_data` | `(raekke)` | — | [src](../../../core/services/notifikationer.py#L150) |
| function | `opdater` | `(slags, ref, *, titel, tekst=…, data=…)` | Opdater den samme feed-post, fx mens et release gaar gennem CI. | [src](../../../core/services/notifikationer.py#L159) |
| function | `luk` | `(notif_id, udfald)` | Klaret — vaek fra fladen. Raekken bliver liggende til `ryd_gamle`. | [src](../../../core/services/notifikationer.py#L178) |
| function | `genaabn` | `(slags, ref)` | Genaabn en LUKKET raekke for (slags, ref). Returnerer True hvis en | [src](../../../core/services/notifikationer.py#L196) |
| function | `luk_foraeldede` | `(dage=…, *, slags=…)` | Luk AABNE raekker der er blevet foraeldede. Returnerer antal lukkede. | [src](../../../core/services/notifikationer.py#L243) |
| function | `ryd_gamle` | `(dage=…)` | Fjern KLAREDE raekker aeldre end `dage`. Returnerer antal fjernede. | [src](../../../core/services/notifikationer.py#L290) |

## `core/services/notifikationer_hydrering.py`
_Feedens laesning — den slaar op hos EJEREN, ikke i sin egen kopi._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_hydrer_approval` | `(raekke)` | None = ejeren er faerdig, luk raekken. Kaster = ejeren er utilgaengelig. | [src](../../../core/services/notifikationer_hydrering.py#L45) |
| function | `uden_flade_hegn` | `(tekst)` | Notifikationens forhaandsvisning maa ikke vise en flades raa JSON (maalt i Electron-Desk 25/12-2026: toasten viste | [src](../../../core/services/notifikationer_hydrering.py#L65) |
| function | `_hydrer_run` | `(raekke)` | None = koerslen er ikke laengere i den tilstand der skabte raekken. | [src](../../../core/services/notifikationer_hydrering.py#L71) |
| function | `_hydrer_proposal` | `(raekke)` | None = forslaget er afgjort, luk raekken. | [src](../../../core/services/notifikationer_hydrering.py#L108) |
| function | `_hydrer` | `(raekke)` | (felter, foraeldet). felter=None betyder «luk raekken». | [src](../../../core/services/notifikationer_hydrering.py#L133) |
| function | `_luk_foraeldede_throttlet` | `()` | Luk foraeldede raekker FOER hydreringen, hoejst hvert FORAELDET_INTERVAL_S. | [src](../../../core/services/notifikationer_hydrering.py#L166) |
| function | `feed` | `(user_id, *, er_owner, aktiv_session=…)` | Aabne notifikationer, hydreret hos deres ejere. | [src](../../../core/services/notifikationer_hydrering.py#L184) |
| function | `tidligere` | `(user_id, *, er_owner, dage=…)` | KLAREDE notifikationer — ren laesning, ingen hydrering. | [src](../../../core/services/notifikationer_hydrering.py#L239) |

## `core/services/notifikations_emittere.py`
_Hvor notifikationer foedes (spec 2026-09-21)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_owner_id` | `()` | Ejeren. Systemraekker hoerer til ham — de handler om maskinen. | [src](../../../core/services/notifikations_emittere.py#L22) |
| function | `_maaske_push` | `(user_id, slags, titel, tekst, *, session_id=…, ref=…)` | — | [src](../../../core/services/notifikations_emittere.py#L44) |
| function | `_foed` | `(*, user_id, slags, kilde, titel, tekst=…, ref=…, session_id=…, data=…)` | — | [src](../../../core/services/notifikations_emittere.py#L112) |
| function | `paa_godkendelse` | `(approval_id, *, user_id, session_id, vaerktoej)` | — | [src](../../../core/services/notifikations_emittere.py#L121) |
| function | `paa_koersel_fejlet` | `(run_id, *, user_id, session_id, titel)` | — | [src](../../../core/services/notifikations_emittere.py#L131) |
| function | `paa_koersel_faerdig` | `(run_id, *, user_id, session_id, titel)` | — | [src](../../../core/services/notifikations_emittere.py#L137) |
| function | `fra_jarvis` | `(user_id, slags, titel, tekst=…)` | Det Jarvis selv sender. Har ingen ejer — raekken ER sandheden. | [src](../../../core/services/notifikations_emittere.py#L143) |
| function | `system` | `(slags, titel, tekst=…, *, ref=…, data=…)` | — | [src](../../../core/services/notifikations_emittere.py#L148) |
| function | `_forslag_er_foraeldet` | `(forslag)` | Er forslagets anker stadig i koden? (Bjørn 2/11-2026) | [src](../../../core/services/notifikations_emittere.py#L157) |
| function | `paa_forslag` | `(forslag, *, user_id)` | Én raekke pr. ventende forslag. `ref` = proposal_id, saa `opret()` | [src](../../../core/services/notifikations_emittere.py#L201) |
| function | `afstem_forslag` | `(user_id)` | Laeg raekker for ALLE ventende forslag der mangler. Returnerer antal | [src](../../../core/services/notifikations_emittere.py#L222) |
| function | `afstem_godkendelser` | `(user_id)` | Laeg raekker for ALLE ventende godkendelser der mangler. Returnerer | [src](../../../core/services/notifikations_emittere.py#L257) |

