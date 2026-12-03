# `core.services.20` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/nexus_collaboration.py`
_Nexus — the first bounded collaboration interface for an external principal._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/services/nexus_collaboration.py#L219) |
| function | `payload_hash` | `(payload)` | Stable hash of a proposal payload — the thing an approval binds to. | [src](../../../core/services/nexus_collaboration.py#L223) |
| function | `_indhold` | `(forslag)` | The canonical content an approval binds to. | [src](../../../core/services/nexus_collaboration.py#L233) |
| function | `_laas` | `()` | Serialise read-modify-write on the proposal store. | [src](../../../core/services/nexus_collaboration.py#L256) |
| function | `resolve_external` | `(principal_id)` | The effective mandate for an external principal — or ``None``. | [src](../../../core/services/nexus_collaboration.py#L290) |
| function | `may` | `(mandate, capability)` | Does this external mandate hold that capability? | [src](../../../core/services/nexus_collaboration.py#L356) |
| function | `er_verificeret_ejer` | `(role, principal_id)` | Owner = the role «owner» in a verified token AND a real identity. | [src](../../../core/services/nexus_collaboration.py#L376) |
| function | `_revocation_sti` | `()` | — | [src](../../../core/services/nexus_collaboration.py#L387) |
| function | `_revocations` | `()` | Identities revoked at runtime — or ``None`` when the state is UNKNOWN. | [src](../../../core/services/nexus_collaboration.py#L393) |
| function | `_revocation_laas` | `()` | Serialise read-modify-write on the revocation list. | [src](../../../core/services/nexus_collaboration.py#L440) |
| function | `_skriv_tilbagekaldelser` | `(revoked, *, reason=…)` | Atomic write: a crash mid-write must not leave a half-written list. | [src](../../../core/services/nexus_collaboration.py#L458) |
| function | `revoke_principal` | `(principal_id, *, reason=…)` | Revoke an external identity's access — effective on the next request. | [src](../../../core/services/nexus_collaboration.py#L475) |
| function | `restore_principal` | `(principal_id)` | Lift a runtime revocation. The register entry still governs the mandate. | [src](../../../core/services/nexus_collaboration.py#L497) |
| function | `er_ekstern_principal` | `(principal_id)` | Is this identity judged by the EXTERNAL contract? | [src](../../../core/services/nexus_collaboration.py#L514) |
| function | `_er_beviselig_ejer` | `(uid)` | Is this uid the house's owner — provable without the revocation list? | [src](../../../core/services/nexus_collaboration.py#L537) |
| function | `eksterne_kapabiliteter` | `(principal_id)` | The capabilities an external identity holds RIGHT NOW — possibly none. | [src](../../../core/services/nexus_collaboration.py#L554) |
| function | `_lager` | `()` | The proposal store — a JSON file under the runtime home. | [src](../../../core/services/nexus_collaboration.py#L582) |
| function | `_load` | `()` | — | [src](../../../core/services/nexus_collaboration.py#L594) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_collaboration.py#L608) |
| function | `submit_proposal` | `(mandate, *, title, prompt, rationale=…, kind=…)` | An external principal files a proposal. It has NO operational effect. | [src](../../../core/services/nexus_collaboration.py#L617) |
| function | `edit_proposal` | `(mandate, proposal_id, *, title=…, prompt=…)` | Edit an own proposal. An approved proposal is invalidated by an edit. | [src](../../../core/services/nexus_collaboration.py#L671) |
| function | `approve_proposal` | `(proposal_id, *, approver, expected_hash=…)` | Owner approval of ONE exact version. | [src](../../../core/services/nexus_collaboration.py#L717) |
| function | `hand_over` | `(proposal_id, *, actor)` | Turn an approved proposal into a real side task — the house's own register. | [src](../../../core/services/nexus_collaboration.py#L766) |
| function | `read_proposal` | `(mandate, proposal_id, *, ejer=…)` | Read one proposal — OWN only, unless the verified principal is the owner. | [src](../../../core/services/nexus_collaboration.py#L843) |
| function | `list_proposals` | `(mandate, *, limit=…, ejer=…)` | List proposals — the principal's own, or all of them for the owner. | [src](../../../core/services/nexus_collaboration.py#L877) |
| function | `task_status` | `(mandate, proposal_id, *, ejer=…)` | Status, result and evidence for the task an OWN proposal became. | [src](../../../core/services/nexus_collaboration.py#L894) |
| function | `_publish` | `(kind, forslag)` | Publish the step to the event bus — attribution comes from the actor context. | [src](../../../core/services/nexus_collaboration.py#L997) |

## `core/services/nexus_inbox.py`
_Nexus inbox: an external principal (ChatGPT) posts a message into Jarvis' existing inbox._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `InboxError` | `` | A refusal with a stable ``code``. Never carries the message body. | [src](../../../core/services/nexus_inbox.py#L64) |
| method | `InboxError.__init__` | `(self, code, message)` | — | [src](../../../core/services/nexus_inbox.py#L67) |
| method | `InboxError.as_dict` | `(self)` | — | [src](../../../core/services/nexus_inbox.py#L71) |
| function | `_root` | `()` | — | [src](../../../core/services/nexus_inbox.py#L75) |
| function | `_load` | `()` | — | [src](../../../core/services/nexus_inbox.py#L79) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_inbox.py#L84) |
| function | `_require` | `(mandate, capability)` | — | [src](../../../core/services/nexus_inbox.py#L88) |
| function | `_clean` | `(name, value, limit, *, required=…)` | — | [src](../../../core/services/nexus_inbox.py#L94) |
| function | `_validate` | `(*, message_type, summary, body, priority, thread_id, reply_to, task_id, run_id, assignment_id, evidence_refs, idempotency_key, correlation_id)` | — | [src](../../../core/services/nexus_inbox.py#L108) |
| function | `_content_hash` | `(fields)` | — | [src](../../../core/services/nexus_inbox.py#L131) |
| function | `_description` | `(principal, fields)` | — | [src](../../../core/services/nexus_inbox.py#L136) |
| function | `_register_in_inbox` | `(record, fields)` | — | [src](../../../core/services/nexus_inbox.py#L143) |
| function | `_write_body` | `(message_id, principal, fields)` | Create the private body file (0600 from the first byte). Idempotent: a retry after a crash replaces an old copy. | [src](../../../core/services/nexus_inbox.py#L155) |
| function | `_publish` | `(kind, payload)` | — | [src](../../../core/services/nexus_inbox.py#L173) |
| function | `post_to_jarvis` | `(mandate, *, message_type, summary, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, idempotency_key=…, correlation_id=…, now=…)` | Post one message from the authenticated external principal into Jarvis' inbox. | [src](../../../core/services/nexus_inbox.py#L182) |
| function | `status` | `(mandate, message_id)` | What became of one of the caller's OWN messages. A foreign id answers exactly like an unknown one. | [src](../../../core/services/nexus_inbox.py#L265) |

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
| function | `_load_all_sources` | `(*, db_path=…)` | — | [src](../../../core/services/nexus_observability.py#L277) |
| function | `_row_correlation_id` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L297) |
| function | `_row_log` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L306) |
| function | `_row_http_statuses` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L311) |
| function | `_row_has_2xx` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L319) |
| function | `_sanitize_outbox_row` | `(row)` | Projection of one outbox row. Never includes body text, signing keys or callback URLs. | [src](../../../core/services/nexus_observability.py#L329) |
| function | `_sanitize_inbox_msg` | `(msg, inbox_items)` | — | [src](../../../core/services/nexus_observability.py#L349) |
| function | `_build_correlation_trace` | `(correlation_id, sources, *, now)` | — | [src](../../../core/services/nexus_observability.py#L367) |
| function | `trace_correlation` | `(correlation_id, *, now=…, db_path=…)` | Trace one correlation_id across all 7 explicit stages, strictly read-only. | [src](../../../core/services/nexus_observability.py#L530) |
| function | `_effective_mandate_state` | `(principal_id, sources)` | — | [src](../../../core/services/nexus_observability.py#L542) |
| function | `_build_subscriptions_view` | `(sources, *, now, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L554) |
| function | `_collect_all_principals` | `(sources, principal_filter)` | — | [src](../../../core/services/nexus_observability.py#L599) |
| function | `_is_nexus_denial` | `(ev, known_principals)` | — | [src](../../../core/services/nexus_observability.py#L612) |
| function | `_build_mandate_denials` | `(sources, known_principals, *, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L631) |
| function | `_build_events_and_errors` | `(sources, *, now, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L649) |
| function | `_build_correlations_summary` | `(sources, *, now, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L788) |
| function | `_build_participants_and_activity` | `(sources, principal_ids, *, now, known_principals)` | — | [src](../../../core/services/nexus_observability.py#L845) |
| function | `snapshot` | `(*, correlation_id=…, principal_id=…, limit=…, now=…, db_path=…)` | Build the complete read-only Nexus observability projection from existing stores. | [src](../../../core/services/nexus_observability.py#L974) |

## `core/services/nexus_operation_contract.py`
_The Nexus operation contract — one type, no registry._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Operation` | `` | One explicitly allowlisted operation behind the Nexus gateway. | [src](../../../core/services/nexus_operation_contract.py#L20) |
| method | `Operation.public` | `(self)` | The contract as an external principal may see it — never the handler. | [src](../../../core/services/nexus_operation_contract.py#L41) |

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
| function | `_workspace_operations` | `()` | The §14 isolated-workspace operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L262) |
| function | `_context_operations` | `()` | The collaboration-context and workforce reads, built by their own module. | [src](../../../core/services/nexus_operations.py#L275) |
| function | `_evidence_review_operations` | `()` | The evidence, review and proposal operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L288) |
| function | `_review_operations` | `()` | The external review operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L300) |
| function | `_build` | `()` | — | [src](../../../core/services/nexus_operations.py#L314) |
| function | `_audit` | `(code, operation_id=…)` | — | [src](../../../core/services/nexus_operations.py#L332) |
| function | `_denied` | `(code, error, *, operation_id=…)` | — | [src](../../../core/services/nexus_operations.py#L342) |
| function | `_capabilities_for` | `(mandate)` | — | [src](../../../core/services/nexus_operations.py#L347) |
| function | `_holds` | `(capabilities, capability)` | Does the principal hold this capability? | [src](../../../core/services/nexus_operations.py#L353) |
| function | `_visible` | `(operation_id, capabilities)` | An operation is visible only if the principal holds its capability. | [src](../../../core/services/nexus_operations.py#L365) |
| function | `domains` | `(capabilities)` | Domain overview — counts of what THIS principal can actually reach. | [src](../../../core/services/nexus_operations.py#L374) |
| function | `search` | `(query, capabilities)` | Free-text match on id, summary and domain — filtered by capability. | [src](../../../core/services/nexus_operations.py#L389) |
| function | `describe` | `(operation_id, capabilities)` | The full contract for one operation the principal may reach. | [src](../../../core/services/nexus_operations.py#L404) |
| function | `catalogue` | `(capabilities)` | Every operation this principal may reach, contract included. | [src](../../../core/services/nexus_operations.py#L413) |
| function | `_execute` | `(op, mandate, params)` | — | [src](../../../core/services/nexus_operations.py#L422) |
| function | `read` | `(mandate, role, principal_uid, operation_id, params=…)` | Authorised read through the closed operation table. | [src](../../../core/services/nexus_operations.py#L447) |
| function | `act` | `(mandate, role, principal_uid, operation_id, params=…)` | Authorised mutation through the closed operation table. | [src](../../../core/services/nexus_operations.py#L468) |
| function | `self_view` | `(mandate)` | Principal, mandate, capabilities and what the gateway can reach for them. | [src](../../../core/services/nexus_operations.py#L492) |

## `core/services/nexus_ops_artifacts.py`
_Agent-pool and artifact reads for Nexus — §7 and §12 of the contract._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_run_dirs` | `()` | Every (agent_id, run_id, path) under the artifact root, newest first. | [src](../../../core/services/nexus_ops_artifacts.py#L54) |
| function | `_read_result` | `(run_dir)` | The safe subset of `result.json`, or a stated reason there is none. | [src](../../../core/services/nexus_ops_artifacts.py#L73) |
| function | `_assignment_list` | `(mandate, params)` | Assignments across the pool, newest first, with their terminal state. | [src](../../../core/services/nexus_ops_artifacts.py#L90) |
| function | `_assignment_read` | `(mandate, params)` | One run's metadata plus the names of the artifacts it left behind. | [src](../../../core/services/nexus_ops_artifacts.py#L101) |
| function | `_artifact_list` | `(mandate, params)` | Artifact inventory, optionally narrowed to one run. | [src](../../../core/services/nexus_ops_artifacts.py#L127) |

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

## `core/services/nexus_ops_evidence_review.py`
_Evidence and proposal handlers for Nexus — §7 evidence/proposal domains._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OperationRefused` | `` | Caller refused by the contract; ``code`` becomes the structured error code. | [src](../../../core/services/nexus_ops_evidence_review.py#L46) |
| method | `OperationRefused.__init__` | `(self, message, code=…)` | — | [src](../../../core/services/nexus_ops_evidence_review.py#L49) |
| function | `_require` | `(mandate, capability)` | Fail closed: active mandate, verified principal and the exact capability. | [src](../../../core/services/nexus_ops_evidence_review.py#L54) |
| function | `_evidence_list` | `(mandate, params)` | The caller's OWN submitted evidence, optionally for one correlation id. | [src](../../../core/services/nexus_ops_evidence_review.py#L69) |
| function | `_evidence_submit` | `(mandate, params)` | Submit evidence as external data via the inbox (which re-checks its own gate). | [src](../../../core/services/nexus_ops_evidence_review.py#L92) |
| function | `_proposal_submit` | `(mandate, params)` | File a proposal. No operational effect; hand-over needs owner approval. | [src](../../../core/services/nexus_ops_evidence_review.py#L105) |
| function | `_build_operations` | `()` | Contracts copied verbatim from `nexus_operations._declared_operations`. | [src](../../../core/services/nexus_ops_evidence_review.py#L113) |

## `core/services/nexus_ops_inbox.py`
_Nexus gateway operations for inbox, outbox, threads and side tasks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require` | `(mandate, capability)` | Verify mandate identity, active state and required capability fail-closed. | [src](../../../core/services/nexus_ops_inbox.py#L56) |
| function | `_ensure_params` | `(params)` | — | [src](../../../core/services/nexus_ops_inbox.py#L71) |
| function | `_parse_limit` | `(params, *, default=…)` | — | [src](../../../core/services/nexus_ops_inbox.py#L79) |
| function | `_parse_id` | `(params, key)` | — | [src](../../../core/services/nexus_ops_inbox.py#L90) |
| function | `_parse_optional_str` | `(params, key, *, max_len=…)` | — | [src](../../../core/services/nexus_ops_inbox.py#L102) |
| function | `_is_own_message` | `(record, principal)` | True only if the calling principal is sender or recipient of this message. | [src](../../../core/services/nexus_ops_inbox.py#L117) |
| function | `_message_summary_row` | `(record)` | Safe metadata projection of a nexus_messages row — never exposes paths or idempotency keys. | [src](../../../core/services/nexus_ops_inbox.py#L127) |
| function | `_read_message_body` | `(message_id)` | Read a message body strictly from ``nexus_inbox._root()`` — never from caller input. | [src](../../../core/services/nexus_ops_inbox.py#L152) |
| function | `_publish_event` | `(kind, payload)` | — | [src](../../../core/services/nexus_ops_inbox.py#L173) |
| function | `_outbox_correlation_id` | `(row)` | — | [src](../../../core/services/nexus_ops_inbox.py#L184) |
| function | `_outbox_row_projection` | `(row)` | Safe projection of a durable outbox row with its per-attempt log. | [src](../../../core/services/nexus_ops_inbox.py#L200) |
| function | `list_messages` | `(mandate, params)` | List the calling principal's own messages (metadata only, no bodies). | [src](../../../core/services/nexus_ops_inbox.py#L235) |
| function | `read_message` | `(mandate, params)` | Read one of the calling principal's own messages together with its body. | [src](../../../core/services/nexus_ops_inbox.py#L268) |
| function | `acknowledge` | `(mandate, params)` | Record an idempotent acknowledgement on the calling principal's own message. | [src](../../../core/services/nexus_ops_inbox.py#L293) |
| function | `list_outbox` | `(mandate, params)` | List the calling principal's own durable outbox rows with per-attempt delivery logs. | [src](../../../core/services/nexus_ops_inbox.py#L347) |
| function | `list_threads` | `(mandate, params)` | List collaboration threads the calling principal participates in. | [src](../../../core/services/nexus_ops_inbox.py#L383) |
| function | `read_thread` | `(mandate, params)` | Read one collaboration thread's ordered messages belonging to the calling principal. | [src](../../../core/services/nexus_ops_inbox.py#L426) |
| function | `_own_proposals_by_task` | `(principal)` | Map ``side_task_id -> proposal`` for handed-over proposals filed by ``principal``. | [src](../../../core/services/nexus_ops_inbox.py#L468) |
| function | `_is_authorised_task` | `(record, principal, own_proposals)` | True only if ``principal`` owns the task or filed the handed-over proposal behind it. | [src](../../../core/services/nexus_ops_inbox.py#L483) |
| function | `_task_row_projection` | `(record, proposal)` | Safe list-row projection of one side task — never exposes local storage paths. | [src](../../../core/services/nexus_ops_inbox.py#L496) |
| function | `_load_authorised_task` | `(principal, side_task_id)` | Verify and load one authorised side task, distinguishing unreadable store from not_found. | [src](../../../core/services/nexus_ops_inbox.py#L512) |
| function | `search_tasks` | `(mandate, params)` | Search side tasks authorised for the calling principal. | [src](../../../core/services/nexus_ops_inbox.py#L539) |
| function | `read_task` | `(mandate, params)` | Read one authorised side task with its full mandate (never exposing local paths). | [src](../../../core/services/nexus_ops_inbox.py#L597) |
| function | `task_history` | `(mandate, params)` | Read the lifecycle journal, edits and evidence for one authorised side task. | [src](../../../core/services/nexus_ops_inbox.py#L648) |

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
| function | `_review_list` | `(mandate, params)` | Reviews addressed to the caller, newest first; optional status filter. | [src](../../../core/services/nexus_ops_review.py#L28) |
| function | `_review_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_review.py#L41) |
| function | `_review_submit` | `(mandate, params)` | Decide one of the caller's own reviews. Verdict + rationale are required. | [src](../../../core/services/nexus_ops_review.py#L53) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_review.py#L68) |

## `core/services/nexus_ops_tests.py`
_Nexus §13 Test Execution — asynchronous, allowlisted pytest jobs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_principal` | `(mandate, capability)` | Verified principal, and defence in depth on the capability. | [src](../../../core/services/nexus_ops_tests.py#L96) |
| function | `_authorised_target` | `(raw)` | Return (repo-relative file, optional ::node selector) or refuse. | [src](../../../core/services/nexus_ops_tests.py#L112) |
| function | `_job_dir` | `(job_id)` | — | [src](../../../core/services/nexus_ops_tests.py#L137) |
| function | `_read_meta` | `(job_id)` | — | [src](../../../core/services/nexus_ops_tests.py#L143) |
| function | `_write_meta` | `(job_id, meta)` | — | [src](../../../core/services/nexus_ops_tests.py#L151) |
| function | `_own_job` | `(mandate, capability, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L158) |
| function | `_pid_alive` | `(pid)` | — | [src](../../../core/services/nexus_ops_tests.py#L168) |
| function | `_refresh` | `(job_id, meta)` | A 'running' job whose process is gone and never recorded an exit is 'lost'. | [src](../../../core/services/nexus_ops_tests.py#L178) |
| function | `_public` | `(meta)` | — | [src](../../../core/services/nexus_ops_tests.py#L188) |
| function | `_git` | `(*args)` | — | [src](../../../core/services/nexus_ops_tests.py#L195) |
| function | `_revision` | `()` | — | [src](../../../core/services/nexus_ops_tests.py#L201) |
| function | `_limits` | `()` | — | [src](../../../core/services/nexus_ops_tests.py#L211) |
| function | `_argv` | `(target, node, junit)` | — | [src](../../../core/services/nexus_ops_tests.py#L220) |
| function | `_env` | `(job_dir)` | — | [src](../../../core/services/nexus_ops_tests.py#L226) |
| function | `_watch` | `(job_id, proc, timeout_s)` | — | [src](../../../core/services/nexus_ops_tests.py#L233) |
| function | `_kill_group` | `(proc)` | — | [src](../../../core/services/nexus_ops_tests.py#L251) |
| function | `_test_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L261) |
| function | `_test_run` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L274) |
| function | `_safe_principal` | `(job_id)` | — | [src](../../../core/services/nexus_ops_tests.py#L310) |
| function | `_test_status` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L317) |
| function | `_tail` | `(path)` | — | [src](../../../core/services/nexus_ops_tests.py#L322) |
| function | `_test_output` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L332) |
| function | `_test_artifact` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L340) |
| function | `_test_history` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L353) |
| function | `_test_cancel` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L373) |
| function | `_op` | `(operation_id, summary, capability, mutation, *, boundary, service, evidence, params, load)` | — | [src](../../../core/services/nexus_ops_tests.py#L395) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_tests.py#L409) |
| function | `build_operations` | `()` | — | [src](../../../core/services/nexus_ops_tests.py#L446) |

## `core/services/nexus_ops_workspace.py`
_Isolated Nexus workspace operations (§14 Isoleret ChatGPT Workspace)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OperationRefused` | `` | Caller request refused by the workspace contract. | [src](../../../core/services/nexus_ops_workspace.py#L89) |
| method | `OperationRefused.__init__` | `(self, message, code=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L97) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/nexus_ops_workspace.py#L154) |
| function | `_is_secret_key` | `(name)` | — | [src](../../../core/services/nexus_ops_workspace.py#L158) |
| function | `_redact_secrets` | `(text, *, max_chars)` | Redact credential patterns and private-key blocks without corrupting normal code. | [src](../../../core/services/nexus_ops_workspace.py#L167) |
| function | `_canonical_hash` | `(payload)` | — | [src](../../../core/services/nexus_ops_workspace.py#L190) |
| function | `_require` | `(mandate, capability)` | Verify active mandate, principal identity and exact capability fail-closed. | [src](../../../core/services/nexus_ops_workspace.py#L196) |
| function | `_ensure_params` | `(params)` | — | [src](../../../core/services/nexus_ops_workspace.py#L211) |
| function | `_parse_workspace_id` | `(params, *, required=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L219) |
| function | `_parse_artifact_id` | `(raw, *, field, prefix)` | — | [src](../../../core/services/nexus_ops_workspace.py#L233) |
| function | `_parse_optional_text` | `(params, key, *, max_len)` | — | [src](../../../core/services/nexus_ops_workspace.py#L244) |
| function | `_parse_revision` | `(params, *, required=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L258) |
| function | `_parse_int` | `(params, key, *, default, minimum, maximum)` | — | [src](../../../core/services/nexus_ops_workspace.py#L272) |
| function | `_principal_dirname` | `(principal)` | Collision-free directory name for one verified principal. | [src](../../../core/services/nexus_ops_workspace.py#L284) |
| function | `_workspaces_base_root` | `()` | Return resolved WORKSPACES_ROOT after verifying it never overlaps REPOSITORY_ROOT. | [src](../../../core/services/nexus_ops_workspace.py#L291) |
| function | `_principal_root` | `(principal, *, create=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L300) |
| function | `_workspace_dir` | `(principal, workspace_id, *, must_exist=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L314) |
| function | `_is_refused_filename` | `(name)` | Refuse credential-style filenames inside the workspace. | [src](../../../core/services/nexus_ops_workspace.py#L331) |
| function | `_resolve_workspace_path` | `(ws_root, raw_path, *, must_exist=…, allow_root=…, allow_dir=…, refuse_metadata=…)` | Resolve one caller-supplied relative path strictly inside ``ws_root``. | [src](../../../core/services/nexus_ops_workspace.py#L337) |
| function | `_workspace_stats` | `(ws_root)` | Return ``(file_count, total_bytes)`` inside ``ws_root`` without following symlinks. | [src](../../../core/services/nexus_ops_workspace.py#L433) |
| function | `_ensure_parent_dirs` | `(ws_root, target)` | Create missing parent directories inside ``ws_root`` mode 0700 without traversing symlinks. | [src](../../../core/services/nexus_ops_workspace.py#L453) |
| function | `_open_nofollow` | `(target, flags, mode=…)` | Open a file descriptor with ``O_NOFOLLOW``, turning ``ELOOP`` into ``OperationRefused``. | [src](../../../core/services/nexus_ops_workspace.py#L469) |
| function | `_write_file_secure` | `(ws_root, target, data, *, overwrite=…, enforce_quota=…)` | Write ``data`` to ``target`` mode 0600 with ``O_NOFOLLOW`` and read-back verification. | [src](../../../core/services/nexus_ops_workspace.py#L479) |
| function | `_read_metadata` | `(ws_root)` | — | [src](../../../core/services/nexus_ops_workspace.py#L544) |
| function | `workspace_create` | `(mandate, params)` | Create a dedicated, isolated workspace directory for the verified principal. | [src](../../../core/services/nexus_ops_workspace.py#L558) |
| function | `workspace_list` | `(mandate, params)` | List the principal's own workspaces, or the entries inside one workspace. | [src](../../../core/services/nexus_ops_workspace.py#L609) |
| function | `workspace_read` | `(mandate, params)` | Read one regular file (or line range) from the principal's own workspace. | [src](../../../core/services/nexus_ops_workspace.py#L699) |
| function | `workspace_write` | `(mandate, params)` | Create or edit a working file strictly inside the principal's own workspace. | [src](../../../core/services/nexus_ops_workspace.py#L746) |
| function | `workspace_delete` | `(mandate, params)` | Delete ONE regular file owned by the calling principal inside its own workspace. | [src](../../../core/services/nexus_ops_workspace.py#L767) |
| function | `workspace_run` | `(mandate, params)` | Run authorised test code in an isolated bubblewrap sandbox (fail-closed). | [src](../../../core/services/nexus_ops_workspace.py#L785) |
| function | `workspace_report` | `(mandate, params)` | Produce and preserve a structured report artifact inside the principal's workspace. | [src](../../../core/services/nexus_ops_workspace.py#L896) |
| function | `workspace_patch_proposal` | `(mandate, params)` | Produce a version-bound patch proposal artifact inside the principal's workspace. | [src](../../../core/services/nexus_ops_workspace.py#L962) |
| function | `_is_snapshot_refused_path` | `(rel_posix)` | Credential-bearing filenames never enter a snapshot, whatever their content. | [src](../../../core/services/nexus_ops_workspace.py#L1052) |
| function | `_snapshot_member_path` | `(name)` | Validate one ``git archive`` member name; refuse anything that could escape the root. | [src](../../../core/services/nexus_ops_workspace.py#L1061) |
| function | `_resolve_repository_commit` | `(revision)` | Resolve ``revision`` to a full commit SHA in the authoritative repo (read-only). | [src](../../../core/services/nexus_ops_workspace.py#L1081) |
| function | `_export_snapshot` | `(ws_root, *, commit)` | Stream ``git archive`` for ``commit`` into the workspace, filtered and redacted. | [src](../../../core/services/nexus_ops_workspace.py#L1104) |
| function | `workspace_snapshot` | `(mandate, params)` | Attach a redacted, version-bound repository snapshot to the caller's own workspace. | [src](../../../core/services/nexus_ops_workspace.py#L1209) |
| function | `_schema` | `(props, *, required=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L1240) |
| function | `_op` | `(operation_id, summary, capability, *, mutation, approval=…, boundary, service, evidence, input_schema, limits, status, load)` | — | [src](../../../core/services/nexus_ops_workspace.py#L1247) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_workspace.py#L1259) |
| function | `build_operations` | `()` | Build the workspace operation table on demand. | [src](../../../core/services/nexus_ops_workspace.py#L1366) |

## `core/services/nexus_review_store.py`
_Authoritative review store for Nexus (table `nexus_reviews` in jarvis.db)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ReviewStoreError` | `` | Invalid input or illegal lifecycle transition. | [src](../../../core/services/nexus_review_store.py#L30) |
| function | `_now` | `()` | — | [src](../../../core/services/nexus_review_store.py#L34) |
| function | `_ensure` | `(conn)` | — | [src](../../../core/services/nexus_review_store.py#L38) |
| function | `_row` | `(row)` | — | [src](../../../core/services/nexus_review_store.py#L57) |
| function | `create_review` | `(*, principal_id, requested_by, target_kind, target_ref, base_commit=…)` | — | [src](../../../core/services/nexus_review_store.py#L61) |
| function | `list_reviews` | `(principal_id, status=…, limit=…)` | — | [src](../../../core/services/nexus_review_store.py#L80) |
| function | `get_review` | `(principal_id, review_id)` | — | [src](../../../core/services/nexus_review_store.py#L95) |
| function | `claim_review` | `(principal_id, review_id)` | requested -> claimed. Unknown/foreign -> ReviewStoreError('not found'). | [src](../../../core/services/nexus_review_store.py#L106) |
| function | `decide_review` | `(principal_id, review_id, decision, rationale)` | requested|claimed -> decided (a requested review is claimed implicitly). | [src](../../../core/services/nexus_review_store.py#L122) |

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
| function | `cheap_lane_execution_truth` | `()` | — | [src](../../../core/services/non_visible_lane_execution.py#L36) |
| function | `execute_cheap_lane` | `(*, message, task_kind=…)` | Run a message through the cheap lane. | [src](../../../core/services/non_visible_lane_execution.py#L56) |
| function | `_prompt_fra_messages` | `(messages)` | Fald tilbage til samtalen når kalderen kun gav `messages`. | [src](../../../core/services/non_visible_lane_execution.py#L75) |
| function | `_observeret_navn` | `(svar, bedt_om_provider)` | Hvem svarede — med udbyder foran hvis det ikke var den vi spurgte. | [src](../../../core/services/non_visible_lane_execution.py#L102) |
| function | `execute_with_role_or_fallback` | `(*, message=…, provider=…, model=…, requires_tools=…, messages=…, tools=…, lane=…, owner_user_id=…)` | Run the message on the role's preferred provider/model first, fall | [src](../../../core/services/non_visible_lane_execution.py#L112) |
| function | `local_lane_execution_truth` | `()` | — | [src](../../../core/services/non_visible_lane_execution.py#L398) |
| function | `coding_lane_execution_truth` | `()` | — | [src](../../../core/services/non_visible_lane_execution.py#L419) |
| function | `execute_coding_lane` | `(*, message)` | — | [src](../../../core/services/non_visible_lane_execution.py#L450) |
| function | `_lane_status` | `(target)` | — | [src](../../../core/services/non_visible_lane_execution.py#L454) |
| function | `_coding_lane_readiness` | `(target)` | — | [src](../../../core/services/non_visible_lane_execution.py#L468) |
| function | `_local_lane_readiness` | `(target)` | — | [src](../../../core/services/non_visible_lane_execution.py#L676) |
| function | `_coding_auth_path` | `(*, provider, auth_mode)` | — | [src](../../../core/services/non_visible_lane_execution.py#L737) |
| function | `_local_auth_path` | `(*, provider, auth_mode)` | — | [src](../../../core/services/non_visible_lane_execution.py#L753) |
| function | `_github_copilot_auth_state` | `(*, oauth_state)` | — | [src](../../../core/services/non_visible_lane_execution.py#L761) |
| function | `_github_copilot_status` | `(*, auth_state)` | — | [src](../../../core/services/non_visible_lane_execution.py#L785) |
| function | `_github_copilot_auth_status` | `(*, auth_state, exchange_readiness)` | — | [src](../../../core/services/non_visible_lane_execution.py#L809) |
| function | `_github_copilot_provider_status` | `(*, auth_state)` | — | [src](../../../core/services/non_visible_lane_execution.py#L841) |
| function | `_coding_lane_probe` | `(*, provider, model, auth_profile, credentials_ready, base_url)` | — | [src](../../../core/services/non_visible_lane_execution.py#L865) |
| function | `_probe_codex_cli_target` | `(*, model)` | — | [src](../../../core/services/non_visible_lane_execution.py#L907) |
| function | `_probe_ollama_local_target` | `(*, model, base_url)` | — | [src](../../../core/services/non_visible_lane_execution.py#L947) |
| function | `_probe_openai_coding_target` | `(*, provider, model, auth_profile, base_url)` | — | [src](../../../core/services/non_visible_lane_execution.py#L988) |
| function | `_execute_lane` | `(*, message, truth)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1031) |
| function | `_execute_codex_cli` | `(*, message, model)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1131) |
| function | `_resolve_codex_cli_executable` | `()` | — | [src](../../../core/services/non_visible_lane_execution.py#L1174) |
| function | `_load_provider_api_key` | `(*, provider, profile)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1189) |
| function | `_post_openai_responses` | `(*, base_url, payload, api_key)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1208) |
| function | `_post_openrouter_chat_completion` | `(*, base_url, payload, api_key)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1223) |
| function | `_extract_output_text` | `(data)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1240) |
| function | `_extract_openrouter_text` | `(data)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1260) |
| function | `_load_github_copilot_token` | `(*, profile)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1272) |
| function | `_github_copilot_request_headers` | `(session_token, *, accept=…)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1289) |
| function | `_post_github_copilot_chat_completion` | `(*, payload, profile)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1304) |
| function | `_extract_github_copilot_text` | `(data)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1322) |
| function | `fetch_github_copilot_models` | `(*, profile)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1334) |
| function | `_estimate_tokens` | `(text)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1361) |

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
| function | `_koe_afsender` | `(user_id, workspace_name)` | Kun de afsender-felter der faktisk er sat — se begrundelsen ved | [src](../../../core/services/notification_bridge.py#L107) |
| function | `send_session_notification` | `(content, *, source=…, urgent=…, session_id=…, user_id=…, workspace_name=…, push=…, importance=…, dedupe_key=…)` | Append a proactive message to the most recently active chat session. | [src](../../../core/services/notification_bridge.py#L119) |
| function | `_boredom_listener_loop` | `()` | Background thread that listens for boredom_productive events. | [src](../../../core/services/notification_bridge.py#L336) |
| function | `_reset_boredom_level_listener_loop` | `()` | Background thread that resets the boredom notification guard when level drops. | [src](../../../core/services/notification_bridge.py#L384) |
| function | `start_notification_bridge` | `()` | Start the boredom notification listener threads. | [src](../../../core/services/notification_bridge.py#L410) |
| function | `stop_notification_bridge` | `()` | Stop the boredom notification listener. | [src](../../../core/services/notification_bridge.py#L422) |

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
| function | `ack` | `(notif_id)` | Annullér eskalering for en leveret notifikation (kaldt af /notifications/ack). | [src](../../../core/services/notification_router.py#L670) |
| function | `_discord_connected` | `()` | — | [src](../../../core/services/notification_router.py#L683) |
| function | `_app_device_live` | `(uid)` | Er en app-enhed AKTIVT online (frisk ping), ikke bare en registreret token? | [src](../../../core/services/notification_router.py#L691) |
| function | `_deliver_content` | `(uid, channel, text)` | — | [src](../../../core/services/notification_router.py#L708) |
| function | `deliver_message` | `(user_id, text, ntype=…, importance=…)` | Lever proaktivt INDHOLD efter brugerens kanal-præference. | [src](../../../core/services/notification_router.py#L743) |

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
| function | `_hydrer_approval` | `(raekke)` | None = ejeren er faerdig, luk raekken. Kaster = ejeren er utilgaengelig. | [src](../../../core/services/notifikationer_hydrering.py#L43) |
| function | `_hydrer_run` | `(raekke)` | None = koerslen er ikke laengere i den tilstand der skabte raekken. | [src](../../../core/services/notifikationer_hydrering.py#L60) |
| function | `_hydrer_proposal` | `(raekke)` | None = forslaget er afgjort, luk raekken. | [src](../../../core/services/notifikationer_hydrering.py#L97) |
| function | `_hydrer` | `(raekke)` | (felter, foraeldet). felter=None betyder «luk raekken». | [src](../../../core/services/notifikationer_hydrering.py#L122) |
| function | `_luk_foraeldede_throttlet` | `()` | Luk foraeldede raekker FOER hydreringen, hoejst hvert FORAELDET_INTERVAL_S. | [src](../../../core/services/notifikationer_hydrering.py#L155) |
| function | `feed` | `(user_id, *, er_owner, aktiv_session=…)` | Aabne notifikationer, hydreret hos deres ejere. | [src](../../../core/services/notifikationer_hydrering.py#L173) |
| function | `tidligere` | `(user_id, *, er_owner, dage=…)` | KLAREDE notifikationer — ren laesning, ingen hydrering. | [src](../../../core/services/notifikationer_hydrering.py#L228) |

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

## `core/services/notifikations_opstart.py`
_Det notifikations-feeden skal have gjort ved hver opstart (spec 2026-09-21)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `koer_ved_opstart` | `()` | — | [src](../../../core/services/notifikations_opstart.py#L13) |

## `core/services/notifikations_valg.py`
_Push-valg per slags (spec 2026-09-21)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `kanal_for` | `(user_id, slags)` | — | [src](../../../core/services/notifikations_valg.py#L129) |
| function | `saet` | `(user_id, slags, kanal)` | — | [src](../../../core/services/notifikations_valg.py#L146) |
| function | `alle` | `(user_id)` | Alle slags med brugerens valg lagt oven paa standarden. | [src](../../../core/services/notifikations_valg.py#L157) |
| function | `migrer_kolonner` | `()` | Baer de gamle kolonner over som raekker. Idempotent. | [src](../../../core/services/notifikations_valg.py#L168) |

## `core/services/ntfy_gateway.py`
_Ntfy gateway — send push notifications via ntfy.sh or self-hosted server._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load_config` | `()` | — | [src](../../../core/services/ntfy_gateway.py#L13) |
| function | `is_configured` | `()` | — | [src](../../../core/services/ntfy_gateway.py#L31) |
| function | `_default_title` | `()` | — | [src](../../../core/services/ntfy_gateway.py#L35) |
| function | `_header_safe` | `(value)` | Goer en tekst sikker som HTTP-header (urllib koder headere som latin-1). | [src](../../../core/services/ntfy_gateway.py#L46) |
| function | `send_notification` | `(message, title=…, priority=…, tags=…)` | Send a push notification via ntfy. Returns status dict. | [src](../../../core/services/ntfy_gateway.py#L83) |

## `core/services/nudge_broend.py`
_Nudge-broend — daemons drop nudges, Jarvis inspects and decides._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/nudge_broend.py#L39) |
| function | `_save` | `(nudges)` | — | [src](../../../core/services/nudge_broend.py#L52) |
| function | `_cleanup` | `(nudges)` | Remove oldest non-pending nudges if over max. | [src](../../../core/services/nudge_broend.py#L63) |
| function | `push` | `(*, source=…, kind=…, message=…, importance=…, raw_payload=…, emne=…)` | Deposit a nudge in the broend. Returns nudge_id. | [src](../../../core/services/nudge_broend.py#L81) |
| function | `list_pending` | `(limit=…)` | List pending nudges, newest first. | [src](../../../core/services/nudge_broend.py#L134) |
| function | `_emne_for` | `(source, message)` | Udled en emne-nøgle når kalderen ikke giver en. | [src](../../../core/services/nudge_broend.py#L146) |
| function | `_parse_ts` | `(value)` | — | [src](../../../core/services/nudge_broend.py#L162) |
| function | `sidst_naevnt` | `(emne)` | Hvornår emnet sidst blev SAGT. None = aldrig. | [src](../../../core/services/nudge_broend.py#L170) |
| function | `kadence_tillader` | `(emne, *, nu=…)` | Må emnet nævnes nu? Højst én prik pr. emne pr. dag. | [src](../../../core/services/nudge_broend.py#L190) |
| function | `mark_venter` | `(nudge_id, *, grund=…)` | Trin 4: flyt en nudge til ``venter`` — ikke kasseret, ikke gentaget. | [src](../../../core/services/nudge_broend.py#L199) |
| function | `list_ventende` | `(limit=…)` | Nudges der venter på at verden flytter sig. | [src](../../../core/services/nudge_broend.py#L225) |
| function | `genoptag_ved_skift` | `(skift, *, nu=…)` | Trin 5: genoptag hvilende nudges NÅR et registreret skift er tilgængeligt. | [src](../../../core/services/nudge_broend.py#L232) |
| function | `trin_for` | `(emne, *, nu=…)` | Hvilket trin er emnet på? 0-3, beregnet af historikken. | [src](../../../core/services/nudge_broend.py#L324) |
| function | `formuler_for_trin` | `(trin, message, emne=…)` | Formulér beskeden efter trinnet. Grovheden er FORMEN, ikke indholdet. | [src](../../../core/services/nudge_broend.py#L352) |
| function | `count_pending` | `()` | Return count of pending nudges. | [src](../../../core/services/nudge_broend.py#L368) |
| function | `get` | `(nudge_id)` | Get a single nudge by ID. | [src](../../../core/services/nudge_broend.py#L374) |
| function | `mark_sent` | `(nudge_id, *, trin=…)` | Mark a nudge as sent. | [src](../../../core/services/nudge_broend.py#L383) |
| function | `mark_dismissed` | `(nudge_id, reason=…)` | Mark a single nudge as dismissed. | [src](../../../core/services/nudge_broend.py#L402) |
| function | `dismiss_all` | `(reason=…)` | Dismiss all pending nudges. Returns count. | [src](../../../core/services/nudge_broend.py#L416) |

## `core/services/oauth_expiry_watch.py`
_Vagt for OAuth-refresh-tokens der udloeber — den advarsel der aldrig fandtes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_probe_refresh_token` | `(provider, refresh_token)` | Afproev et refresh-token uden at gemme providerens svar. | [src](../../../core/services/oauth_expiry_watch.py#L42) |
| function | `_levetid_resterende` | `(tok, *, now=…)` | Sekunder tilbage af refresh-tokenet, eller None hvis provideren ikke oplyser det. | [src](../../../core/services/oauth_expiry_watch.py#L99) |
| function | `check_oauth_expiry` | `(*, now=…, live_probe=…)` | Rapportér sunde, snart udloebne og tilbagekaldte OAuth-forbindelser. | [src](../../../core/services/oauth_expiry_watch.py#L129) |
| function | `varsle_om_udloeb` | `(*, now=…)` | Kør checken og send advarslen til den durable indbakke. | [src](../../../core/services/oauth_expiry_watch.py#L267) |

## `core/services/oauth_flow.py`
_OAuth-flow-helper for plugin-connectors (16. jun 2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `is_known_provider` | `(provider)` | — | [src](../../../core/services/oauth_flow.py#L49) |
| function | `redirect_uri` | `(provider)` | — | [src](../../../core/services/oauth_flow.py#L53) |
| function | `_secret` | `(key, default=…)` | Runtime-noegle, ellers `default`. | [src](../../../core/services/oauth_flow.py#L57) |
| function | `_state_key` | `()` | — | [src](../../../core/services/oauth_flow.py#L74) |
| function | `sign_state` | `(user_id, provider, *, now=…)` | Signeret, selvstændigt state — binder bruger+provider, udløber, anti-CSRF. | [src](../../../core/services/oauth_flow.py#L85) |
| function | `verify_state` | `(state, *, now=…)` | Auth-cluster GENNEM Centralen (observe): anti-CSRF state-validering synlig — en fejlet | [src](../../../core/services/oauth_flow.py#L97) |
| function | `_verify_state_impl` | `(state, *, now=…)` | → (user_id, provider) hvis gyldig+ikke-udløbet, ellers None. | [src](../../../core/services/oauth_flow.py#L112) |
| function | `build_authorize_url` | `(provider, user_id, *, scopes=…, now=…)` | Authorize-URL til at åbne i brugerens browser. None hvis ukendt/ukonfigureret. | [src](../../../core/services/oauth_flow.py#L135) |
| function | `revoke_remote` | `(provider, token)` | Tilbagekald token hos provideren (best-effort). True hvis bekræftet revokeret. | [src](../../../core/services/oauth_flow.py#L157) |
| function | `refresh_token` | `(provider, refresh, *, now=…)` | Forny adgangstoken via grant_type=refresh_token. None ved fejl/ukendt provider. | [src](../../../core/services/oauth_flow.py#L188) |
| function | `exchange_code` | `(provider, code, *, now=…)` | Byt authorization code for token (BLOKERENDE netværk — kør i tråd). None ved fejl. | [src](../../../core/services/oauth_flow.py#L221) |
| function | `fetch_google_email` | `(token)` | Hent den verificerede Google-email via userinfo (BLOKERENDE — kør i tråd). | [src](../../../core/services/oauth_flow.py#L251) |

## `core/services/oauth_store.py`
_Per-bruger krypteret OAuth-token-hvælv — plugin-fundamentets privatlivs-spine._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_norm` | `(user_id, provider)` | — | [src](../../../core/services/oauth_store.py#L26) |
| function | `save_token` | `(user_id, provider, token)` | Krypter + gem `token` (fx {access_token, refresh_token, expires_at, scope}) | [src](../../../core/services/oauth_store.py#L30) |
| function | `get_token` | `(user_id, provider)` | Hent + dekrypter token for (bruger, provider). None hvis intet/fejl. Kan KUN | [src](../../../core/services/oauth_store.py#L57) |
| function | `has_token` | `(user_id, provider)` | Er der en (dekrypterbar) token for brugeren hos provideren? | [src](../../../core/services/oauth_store.py#L82) |
| function | `revoke_token` | `(user_id, provider)` | Fjern token for (bruger, provider). True hvis udført (eller intet at fjerne). | [src](../../../core/services/oauth_store.py#L87) |
| function | `remove_legacy_token_alias` | `(legacy_user_id, canonical_user_id, provider)` | Fjern en lokal aliaspost, men kun når den kanoniske token kan læses. | [src](../../../core/services/oauth_store.py#L107) |
| function | `get_fresh_token` | `(user_id, provider, *, now=…)` | Som get_token, men auto-fornyer hvis udløbet (≤60s buffer) og refresh_token findes. | [src](../../../core/services/oauth_store.py#L168) |
| function | `list_providers` | `(user_id)` | Providere brugeren har forbundet (har en gemt token for). | [src](../../../core/services/oauth_store.py#L194) |

## `core/services/offline_recomposition_engine.py`
_Offline recomposition: recombine recent cognitive material into candidates._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `run_offline_recomposition` | `()` | — | [src](../../../core/services/offline_recomposition_engine.py#L15) |
| function | `build_offline_recomposition_surface` | `(*, limit=…)` | — | [src](../../../core/services/offline_recomposition_engine.py#L42) |
| function | `build_offline_recomposition_prompt_section` | `()` | — | [src](../../../core/services/offline_recomposition_engine.py#L55) |
| function | `_candidate_pieces` | `(*, episodes, drive, curiosity, counterfactuals)` | — | [src](../../../core/services/offline_recomposition_engine.py#L67) |
| function | `_candidate_policy` | `(pieces)` | — | [src](../../../core/services/offline_recomposition_engine.py#L88) |
| function | `_feed_learning` | `(item)` | — | [src](../../../core/services/offline_recomposition_engine.py#L99) |
| function | `_runtime_state` | `(key)` | — | [src](../../../core/services/offline_recomposition_engine.py#L113) |
| function | `_load` | `()` | — | [src](../../../core/services/offline_recomposition_engine.py#L118) |

## `core/services/ollama_balance.py`
_Ollama-lanens tilstand — målt, aldrig gættet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OllamaReading` | `` | — | [src](../../../core/services/ollama_balance.py#L50) |
| method | `OllamaReading.blocked` | `(self)` | — | [src](../../../core/services/ollama_balance.py#L56) |
| function | `reset_cache` | `()` | — | [src](../../../core/services/ollama_balance.py#L63) |
| function | `_post` | `(base_url, model, timeout)` | — | [src](../../../core/services/ollama_balance.py#L68) |
| function | `probe_ollama` | `(model, *, base_url=…, timeout=…, prober=…, now=…)` | Ægte 1-token-kald, cachet i :data:`CACHE_TTL_SECONDS`. | [src](../../../core/services/ollama_balance.py#L111) |
| function | `render_reason` | `(reading)` | — | [src](../../../core/services/ollama_balance.py#L129) |

## `core/services/ollama_kvote_vagt.py`
_Kvote-vagt: skru ned for Ollama-forbruget FØR pro-planens grænse rammes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_nulstil_cache` | `()` | Kun til tests — ellers ville en måling lække ind i næste test. | [src](../../../core/services/ollama_kvote_vagt.py#L64) |
| function | `kvote_status` | `(*, force=…, timeout=…)` | Hvor meget af Ollamas månedlige kvote er brugt — og hvad skal vi gøre? | [src](../../../core/services/ollama_kvote_vagt.py#L70) |
| function | `skal_bremse` | `()` | Skal det ikke-kritiske arbejde skrues ned nu? | [src](../../../core/services/ollama_kvote_vagt.py#L165) |
| function | `skal_stoppe` | `()` | Er der kun plads til det der holder mig i live? | [src](../../../core/services/ollama_kvote_vagt.py#L174) |

## `core/services/ollama_model_names.py`
_Opløs et bart ollama-modelnavn til det tag ollama faktisk serverer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_base_url` | `()` | — | [src](../../../core/services/ollama_model_names.py#L41) |
| function | `served_tags` | `()` | De modelnavne ollama serverer lige nu. Cachet 120 s; tom maengde ved fejl. | [src](../../../core/services/ollama_model_names.py#L53) |
| function | `resolve_model_name` | `(model)` | `glm-5.2` → `glm-5.2:cloud` naar den variant findes. Ellers uaendret. | [src](../../../core/services/ollama_model_names.py#L75) |

## `core/services/ollama_usage.py`
_Ét sted at bogføre et Ollama-kald — så ingen sti kan glemme det._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `bogfoer_ollama_kald_status` | `(*, provider, model, input_tokens, output_tokens, cache_hit_tokens=…, cache_miss_tokens=…, lane, run_id=…)` | Bogfør ét Ollama-kald og sig BÅDE prisen og om rækken blev skrevet. | [src](../../../core/services/ollama_usage.py#L41) |
| function | `bogfoer_ollama_kald` | `(*, provider, model, input_tokens, output_tokens, cache_hit_tokens=…, cache_miss_tokens=…, lane, run_id=…)` | Bogfør ét Ollama-kald og returnér prisen — den gamle, ene kontrakt. | [src](../../../core/services/ollama_usage.py#L111) |
| function | `kvote_reference` | `(*, timeout=…, range_=…)` | Ollamas EGEN forbrugsmåling — det tal der styrer pro-planens 90%-grænse. | [src](../../../core/services/ollama_usage.py#L139) |

## `core/services/ollama_visible_prompt.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `serialize_ollama_visible_prompt` | `(items)` | — | [src](../../../core/services/ollama_visible_prompt.py#L14) |
| function | `_collect_visible_text_parts` | `(items)` | Del elementerne i en ledende system-blok og selve samtalen. | [src](../../../core/services/ollama_visible_prompt.py#L26) |
| function | `_serialize_system_block` | `(system_parts)` | — | [src](../../../core/services/ollama_visible_prompt.py#L63) |
| function | `serialize_ollama_chat_messages` | `(items)` | Convert visible input items to Ollama /api/chat messages format. | [src](../../../core/services/ollama_visible_prompt.py#L75) |
| function | `_serialize_conversation_block` | `(conversation_parts)` | — | [src](../../../core/services/ollama_visible_prompt.py#L132) |

## `core/services/open_loop_closure_proposal_tracking.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_open_loop_closure_proposals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L32) |
| function | `refresh_runtime_open_loop_closure_proposal_statuses` | `()` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L54) |
| function | `build_runtime_open_loop_closure_proposal_surface` | `(*, limit=…)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L85) |
| function | `_extract_open_loop_closure_proposal_candidates` | `()` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L114) |
| function | `_persist_open_loop_closure_proposals` | `(*, proposals, session_id, run_id)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L192) |
| function | `_build_proposal_snapshots` | `()` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L265) |
| function | `_with_runtime_view` | `(item, proposal)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L302) |
| function | `_with_surface_view` | `(item, *, snapshots)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L313) |
| function | `_build_proposal_type` | `(*, item, snapshot)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L334) |
| function | `_proposal_status` | `(*, proposal_type, loop_status)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L348) |
| function | `_build_proposal_reason` | `(*, proposal_type, loop_status, closure_confidence, loop_title=…)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L356) |
| function | `_build_review_anchor` | `(*, snapshot)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L369) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L384) |
| function | `_open_loop_domain_key` | `(canonical_key)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L393) |
| function | `_reflection_domain_key` | `(canonical_key)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L398) |
| function | `_witness_domain_key` | `(canonical_key)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L403) |
| function | `_review_domain_key` | `(canonical_key)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L408) |
| function | `_review_cadence_domain_key` | `(canonical_key)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L413) |
| function | `_proposal_domain_key` | `(canonical_key)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L418) |
| function | `_domain_title` | `(domain_key)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L423) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L428) |
| function | `_parse_dt` | `(raw)` | — | [src](../../../core/services/open_loop_closure_proposal_tracking.py#L438) |

## `core/services/open_loop_signal_tracking.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_open_loop_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L69) |
| function | `refresh_runtime_open_loop_signal_statuses` | `()` | — | [src](../../../core/services/open_loop_signal_tracking.py#L96) |
| function | `_open_loop_status_counts` | `()` | Tabelsandheden pr. status; aldrig en optælling af en UI-side. | [src](../../../core/services/open_loop_signal_tracking.py#L182) |
| function | `build_runtime_open_loop_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L199) |
| function | `_build_runtime_open_loop_signal_surface_uncached` | `(*, limit=…)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L207) |
| function | `get_open_loop_creation_readiness` | `()` | — | [src](../../../core/services/open_loop_signal_tracking.py#L274) |
| function | `_extract_open_loop_candidates` | `()` | — | [src](../../../core/services/open_loop_signal_tracking.py#L353) |
| function | `_materialize_from_creation_readiness` | `(readiness, existing_domain_keys)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L620) |
| function | `_extract_closure_maturation_candidates` | `(snapshots, existing_domain_keys)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L690) |
| function | `_build_governance_snapshots` | `()` | — | [src](../../../core/services/open_loop_signal_tracking.py#L778) |
| function | `_with_closure_governance` | `(item, *, snapshots)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L836) |
| function | `_topic_key` | `(title)` | Emnet som identitet ved SKRIVNING — eksakt normaliseret, ikke fuzzy. | [src](../../../core/services/open_loop_signal_tracking.py#L886) |
| function | `_existing_open_loop_keys` | `()` | Kort over emne → eksisterende ``canonical_key``, plus alle kendte nøgler. | [src](../../../core/services/open_loop_signal_tracking.py#L910) |
| function | `_persist_open_loop_signals` | `(*, signals, session_id, run_id)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L937) |
| function | `_build_candidate` | `(*, domain_key, signal_type, status, title, summary, rationale, status_reason, source_items)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L1036) |
| function | `_bucket` | `(snapshots, item, key_fn, slot)` | Registrér et lag under sit domæne — nøglen først, kørslen som fallback. | [src](../../../core/services/open_loop_signal_tracking.py#L1077) |
| function | `_run_domain` | `(item)` | Domænet er KØRSLEN når den findes — se ``internal_opposition_signal_tracking``. | [src](../../../core/services/open_loop_signal_tracking.py#L1110) |
| function | `_focus_domain_key` | `(canonical_key)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L1131) |
| function | `_critic_domain_key` | `(canonical_key)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L1147) |
| function | `_goal_domain_key` | `(canonical_key)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L1159) |
| function | `_reflection_domain_key` | `(canonical_key)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L1163) |
| function | `_temporal_domain_key` | `(canonical_key)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L1168) |
| function | `_open_loop_domain_key` | `(canonical_key)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L1173) |
| function | `_domain_title` | `(domain_key)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L1180) |
| function | `_strip_loop_label` | `(text)` | Fjern loop-etiketter der allerede står i emnet. | [src](../../../core/services/open_loop_signal_tracking.py#L1190) |
| function | `_bounded_loop_subject` | `(text, limit=…)` | Klip emnet til en hel saetningsdel — aldrig midt i et ord. | [src](../../../core/services/open_loop_signal_tracking.py#L1209) |
| function | `_loop_title` | `(*, label, subject, domain_key=…)` | Titlen formuleres her — den arves ikke fra det lag der skabte trykket. | [src](../../../core/services/open_loop_signal_tracking.py#L1234) |
| function | `_as_mid_sentence` | `(text)` | Saenk kun foerste bogstav — `str.lower()` paa hele emnet oedelagde egennavne. | [src](../../../core/services/open_loop_signal_tracking.py#L1246) |
| function | `_merge_fragments` | `(*values)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L1254) |
| function | `_match_live_pressure_item` | `(*, anchors, candidates, minimum_overlap)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L1263) |
| function | `_thread_overlap` | `(left, right)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L1287) |
| function | `_thread_tokens` | `(item)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L1291) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L1325) |
| function | `_thread_loop_key` | `(signal_type, thread_id)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L1343) |
| function | `_write_thread_loop` | `(*, thread, run_id, session_id, summary, signal_type=…, status=…)` | — | [src](../../../core/services/open_loop_signal_tracking.py#L1347) |
| function | `declare_open_loop_thread` | `(*, name, declared_by, run_id, session_id=…, summary=…)` | DET BEVIDSTE VALG-PUNKT: erklær at noget er en tråd, med et navn der sættes | [src](../../../core/services/open_loop_signal_tracking.py#L1392) |
| function | `touch_open_loop_thread` | `(thread_id, *, run_id, session_id=…, summary=…)` | En ny kørsel berører samme tråd: samme række, ``run_id`` flytter med, | [src](../../../core/services/open_loop_signal_tracking.py#L1419) |
| function | `close_open_loop_thread` | `(thread_id, *, evidence, answered_in_run_id)` | Luk en tråd KUN med bevis for at spørgsmålet blev besvaret. En kørsels | [src](../../../core/services/open_loop_signal_tracking.py#L1432) |

## `core/services/operator_allowlist.py`
_Operator app-allowlist (leak-kandidat #5, CHICAGO-guard-mønster, 2026-07-10)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_norm` | `(app)` | — | [src](../../../core/services/operator_allowlist.py#L26) |
| function | `list_allowlist` | `()` | — | [src](../../../core/services/operator_allowlist.py#L30) |
| function | `set_allowlist` | `(apps)` | — | [src](../../../core/services/operator_allowlist.py#L39) |
| function | `add_to_allowlist` | `(app)` | — | [src](../../../core/services/operator_allowlist.py#L45) |
| function | `remove_from_allowlist` | `(app)` | — | [src](../../../core/services/operator_allowlist.py#L53) |
| function | `is_enforced` | `()` | — | [src](../../../core/services/operator_allowlist.py#L58) |
| function | `set_enforced` | `(on)` | — | [src](../../../core/services/operator_allowlist.py#L65) |
| function | `_matches` | `(app, allowlist)` | En app matcher hvis dens navn/sti indeholder en allowlist-post (substring, | [src](../../../core/services/operator_allowlist.py#L70) |
| function | `check_app` | `(app)` | Vurdér om Jarvis må GUI-styre `app`. OBSERVE-by-default: | [src](../../../core/services/operator_allowlist.py#L77) |
| function | `build_operator_allowlist_surface` | `()` | Central-CLI: jc raw /central/operator-allowlist. | [src](../../../core/services/operator_allowlist.py#L102) |

## `core/services/operator_channel.py`
_Operator-kanalen — owner-gated bro fra containerens bash til Bjørns maskine._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/operator_channel.py#L48) |
| function | `_opdater_post` | `(session_id, post)` | Skriv ÉN sessions post — atomisk. | [src](../../../core/services/operator_channel.py#L64) |
| function | `_aktiv` | `(post)` | — | [src](../../../core/services/operator_channel.py#L106) |
| function | `_udloebet` | `(post)` | Posten siger stadig åben, men TTL er passeret — ingen lukkede den. | [src](../../../core/services/operator_channel.py#L113) |
| function | `status` | `(session_id)` | Læse-kun. Ingen owner-gate — at spørge er harmløst. | [src](../../../core/services/operator_channel.py#L126) |
| function | `is_open` | `(session_id)` | Er kanalen åben? KASTER ved læsefejl — med vilje. | [src](../../../core/services/operator_channel.py#L145) |
| function | `open_channel` | `(session_id, *, is_owner)` | — | [src](../../../core/services/operator_channel.py#L156) |
| function | `close_channel` | `(session_id, *, is_owner)` | — | [src](../../../core/services/operator_channel.py#L172) |
| function | `current_session_id` | `()` | Kanalens nøgle — og den SKAL være den samme som bash'ens. | [src](../../../core/services/operator_channel.py#L185) |
| function | `current_is_owner` | `()` | Owner-gaten. Fail-CLOSED: kan rollen ikke afgoeres, er svaret nej. | [src](../../../core/services/operator_channel.py#L212) |
| function | `er_agent_koersel` | `()` | Er kalderen en agent-worker — ikke Bjørn selv? | [src](../../../core/services/operator_channel.py#L226) |
| function | `_absolutte_stier` | `(command)` | — | [src](../../../core/services/operator_channel.py#L271) |
| function | `looks_like_workstation_path` | `(command, cwd=…)` | — | [src](../../../core/services/operator_channel.py#L284) |
| function | `_koer_over_broen` | `(command, cwd)` | Selve bro-kaldet — skilt fra BESLUTNINGEN om at kalde det. | [src](../../../core/services/operator_channel.py#L291) |
| function | `_naaede_frem` | `(r)` | Kom svaret fra hans maskine — eller var det broen der svigtede? | [src](../../../core/services/operator_channel.py#L309) |
| function | `_forny` | `(session_id)` | Genåbn en kanal der faldt af sig selv. Kaldes KUN når broen svarede. | [src](../../../core/services/operator_channel.py#L324) |
| function | `maybe_reroute_bash` | `(command, cwd, *, is_owner, session_id)` | Kør kommandoen på Bjørns maskine hvis kanalen er åben. Ellers None. | [src](../../../core/services/operator_channel.py#L330) |
| function | `closed_channel_hint` | `(command, cwd, *, is_owner, session_id)` | Én linje til modellen når et kald tydeligvis sigtede mod hans maskine. | [src](../../../core/services/operator_channel.py#L372) |
| function | `kanal_note` | `(session_id)` | Én linje når kanalen faldt af sig selv — til bash-svaret. | [src](../../../core/services/operator_channel.py#L389) |

