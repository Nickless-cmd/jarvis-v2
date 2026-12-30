# `core.services.25` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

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

## `core/services/nexus_ops_inspect.py`
_Nexus inspect-operationer (fase 1) — read-only adgang til inspect-workeren på Nexus._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_worker` | `()` | — | [src](../../../core/services/nexus_ops_inspect.py#L25) |
| function | `_principal` | `(mandate)` | — | [src](../../../core/services/nexus_ops_inspect.py#L32) |
| function | `_run` | `(mandate, operation, params)` | — | [src](../../../core/services/nexus_ops_inspect.py#L38) |
| function | `_op_status` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_inspect.py#L62) |
| function | `_op_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_inspect.py#L66) |
| function | `_op_log` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_inspect.py#L70) |
| function | `_op_diff` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_inspect.py#L74) |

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
| function | `_principal` | `(mandate, capability)` | Verified principal, and defence in depth on the capability. | [src](../../../core/services/nexus_ops_tests.py#L95) |
| function | `_authorised_target` | `(raw)` | Return (repo-relative file, optional ::node selector) or refuse. | [src](../../../core/services/nexus_ops_tests.py#L111) |
| function | `_job_dir` | `(job_id)` | — | [src](../../../core/services/nexus_ops_tests.py#L136) |
| function | `_read_meta` | `(job_id)` | — | [src](../../../core/services/nexus_ops_tests.py#L142) |
| function | `_write_meta` | `(job_id, meta)` | — | [src](../../../core/services/nexus_ops_tests.py#L150) |
| function | `_own_job` | `(mandate, capability, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L157) |
| function | `_pid_alive` | `(pid)` | — | [src](../../../core/services/nexus_ops_tests.py#L167) |
| function | `_refresh` | `(job_id, meta)` | A 'running' job whose process is gone and never recorded an exit is 'lost'. | [src](../../../core/services/nexus_ops_tests.py#L177) |
| function | `_public` | `(meta)` | — | [src](../../../core/services/nexus_ops_tests.py#L187) |
| function | `_git` | `(*args)` | — | [src](../../../core/services/nexus_ops_tests.py#L194) |
| function | `_revision` | `()` | — | [src](../../../core/services/nexus_ops_tests.py#L200) |
| function | `_argv` | `(target, node, junit)` | — | [src](../../../core/services/nexus_ops_tests.py#L212) |
| function | `_spawn` | `(argv, job_dir, out, err)` | Start jobbet i bwrap-sandboxen (genbrug af ``agent_sandbox``, samme moenster som ``workspace.run``). | [src](../../../core/services/nexus_ops_tests.py#L223) |
| function | `_watch` | `(job_id, proc, timeout_s)` | — | [src](../../../core/services/nexus_ops_tests.py#L243) |
| function | `_kill_group` | `(proc)` | — | [src](../../../core/services/nexus_ops_tests.py#L261) |
| function | `_test_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L271) |
| function | `_test_run` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L284) |
| function | `_safe_principal` | `(job_id)` | — | [src](../../../core/services/nexus_ops_tests.py#L330) |
| function | `_test_status` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L337) |
| function | `_tail` | `(path)` | — | [src](../../../core/services/nexus_ops_tests.py#L342) |
| function | `_test_output` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L352) |
| function | `_test_artifact` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L360) |
| function | `_test_history` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L373) |
| function | `_test_cancel` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L393) |
| function | `_op` | `(operation_id, summary, capability, mutation, *, boundary, service, evidence, params, load)` | — | [src](../../../core/services/nexus_ops_tests.py#L415) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_tests.py#L429) |
| function | `build_operations` | `()` | — | [src](../../../core/services/nexus_ops_tests.py#L468) |

## `core/services/nexus_ops_visible_audit.py`
_Read-only Nexus operations for the owner-approved visible-conversation audit (v2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_parse_utc` | `(value, key)` | — | [src](../../../core/services/nexus_ops_visible_audit.py#L62) |
| function | `_window` | `(params, default_days=…)` | — | [src](../../../core/services/nexus_ops_visible_audit.py#L76) |
| function | `_require_run` | `(conn, run_id, scope)` | — | [src](../../../core/services/nexus_ops_visible_audit.py#L94) |
| function | `_session_ref` | `(session_id)` | — | [src](../../../core/services/nexus_ops_visible_audit.py#L107) |
| function | `_connect` | `()` | — | [src](../../../core/services/nexus_ops_visible_audit.py#L113) |
| function | `_runs` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_visible_audit.py#L118) |
| function | `_rounds` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_visible_audit.py#L228) |
| function | `_calls` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_visible_audit.py#L299) |
| function | `_classify` | `(tool, command)` | — | [src](../../../core/services/nexus_ops_visible_audit.py#L418) |
| function | `_script` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_visible_audit.py#L430) |
| function | `_summary` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_visible_audit.py#L510) |
| function | `_op` | `(operation_id, summary, *, boundary, evidence, load)` | — | [src](../../../core/services/nexus_ops_visible_audit.py#L633) |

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

## `core/services/nexus_principal_exec_worker.py`
_Exec-worker på Nexus for agent-principaler (muse, finch, chatgpt)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `WorkerError` | `` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L74) |
| method | `WorkerError.__init__` | `(self, code, reason=…)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L75) |
| function | `_bwrap` | `()` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L81) |
| function | `_argv_from_params` | `(params)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L88) |
| function | `_principal` | `(session)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L104) |
| function | `_work_name` | `(principal)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L120) |
| function | `_repo_root` | `(principal)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L127) |
| function | `_scratch_root` | `(principal)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L131) |
| function | `_proposals_root` | `(principal)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L135) |
| function | `_build_bwrap` | `(argv, *, repo, scratch)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L139) |
| function | `_prepare_worktree` | `(session)` | Validér principalens worktree og returnér (repo, scratch). | [src](../../../core/services/nexus_principal_exec_worker.py#L166) |
| function | `_git` | `(repo, scratch, args)` | Kør git mod /repo inde i sandkassen — workeren læser aldrig repoet udenfor bwrap. | [src](../../../core/services/nexus_principal_exec_worker.py#L180) |
| function | `_identity` | `(repo, scratch)` | Læs worktreets commit, tree og renhed inde i sandkassen. | [src](../../../core/services/nexus_principal_exec_worker.py#L191) |
| function | `_text_param` | `(params, key, *, max_len)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L209) |
| function | `_changed_paths` | `(diff_text)` | Udled de berørte stier fra diff-teksten (b-siden), dedupliceret og afgrænset. | [src](../../../core/services/nexus_principal_exec_worker.py#L218) |
| function | `_run` | `(session, params)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L233) |
| function | `_patch_proposal` | `(session, params)` | Gem en version-bundet diff som artefakt under principalens proposals-mappe. | [src](../../../core/services/nexus_principal_exec_worker.py#L275) |
| function | `_patch_read` | `(session, params)` | Læs en gemt proposal tilbage fra principalens proposals-mappe. | [src](../../../core/services/nexus_principal_exec_worker.py#L355) |
| function | `_jobs_root` | `(principal)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L380) |
| function | `_job_log_bytes` | `(root)` | Samlet logdisk (stdout.log + stderr.log) på tværs af principalens jobmapper. | [src](../../../core/services/nexus_principal_exec_worker.py#L384) |
| function | `_live_job_count` | `(root)` | Jobmapper uden exit.json hvis runner lever: deres logplads er reserveret. | [src](../../../core/services/nexus_principal_exec_worker.py#L406) |
| function | `_log_reservation` | `()` | Plads et nyt job reserverer: begge streams op til loftet hver. | [src](../../../core/services/nexus_principal_exec_worker.py#L430) |
| function | `_job_dir` | `(principal, job_id)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L435) |
| function | `_pid_alive` | `(pid)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L441) |
| function | `_job_meta` | `(job_dir)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L453) |
| function | `_truncated_marker` | `(job_dir)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L460) |
| function | `_mark_truncated` | `(job_dir)` | Sæt en synlig markør mens jobbet lever — exit.json findes først ved afslutning. | [src](../../../core/services/nexus_principal_exec_worker.py#L464) |
| function | `_output_truncated` | `(job_dir)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L472) |
| function | `_job_status` | `(job_dir, meta)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L482) |
| function | `_start` | `(session, params)` | Start én argv i sandkassen som et baggrundsjob og returnér straks. | [src](../../../core/services/nexus_principal_exec_worker.py#L518) |
| function | `_status` | `(session, params)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L604) |
| function | `_output` | `(session, params)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L613) |
| function | `_cancel` | `(session, params)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L659) |
| function | `_list` | `(session, params)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L698) |
| function | `_pump` | `(stream, dst_path, truncated)` | Skriv barnets output til logfilen mens jobbet kører, højst MAX_JOB_LOG_BYTES. | [src](../../../core/services/nexus_principal_exec_worker.py#L721) |
| function | `_job_runner` | `(job_dir_raw)` | Intern runner: kører ét job i sandkassen og skriver exit.json. | [src](../../../core/services/nexus_principal_exec_worker.py#L751) |
| function | `main` | `(argv=…)` | — | [src](../../../core/services/nexus_principal_exec_worker.py#L830) |

## `core/services/nexus_response_gate.py`
_Nexus External Response Completion Gate._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/nexus_response_gate.py#L79) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_response_gate.py#L84) |
| function | `_ts` | `(now)` | — | [src](../../../core/services/nexus_response_gate.py#L88) |
| function | `_audit` | `(rec, event, now, **detail)` | — | [src](../../../core/services/nexus_response_gate.py#L92) |
| function | `_message` | `(message_id)` | — | [src](../../../core/services/nexus_response_gate.py#L96) |
| function | `classify_inbound` | `(record)` | ``task_request`` | ``relevant_finding`` | ``ordinary``. Pure: reads only the message's own fields (plus a | [src](../../../core/services/nexus_response_gate.py#L105) |
| function | `_is_our_reply` | `(message_id)` | — | [src](../../../core/services/nexus_response_gate.py#L129) |
| function | `intake` | `(message_id, *, now=…)` | Called after a message is stored in the inbox. Idempotent: the same message is one gate item. | [src](../../../core/services/nexus_response_gate.py#L136) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/nexus_response_gate.py#L200) |
| class | `_ActivityWindowOverflow` | `` | Truncation could hide a newer instant in a different time zone. | [src](../../../core/services/nexus_response_gate.py#L214) |
| function | `_owner_activity` | `(*, summary_only=…, since=…)` | Per proven owner app session: when the OWNER last wrote a message himself (default: real chat tables). | [src](../../../core/services/nexus_response_gate.py#L218) |
| function | `resolve_owner_session` | `(*, now=…, window_s=…, activity=…)` | The ONE session where the owner was last active himself, or ``valid=False`` (fail closed). | [src](../../../core/services/nexus_response_gate.py#L282) |
| function | `_default_task_creator` | `(rec)` | — | [src](../../../core/services/nexus_response_gate.py#L312) |
| function | `_default_notifier` | `(rec, notice)` | Orient the owner through his existing inbox (kind ``nexus_owner_notice``): informs, never asks. | [src](../../../core/services/nexus_response_gate.py#L346) |
| function | `_notify_owner` | `(rec, decision, now, notifier)` | — | [src](../../../core/services/nexus_response_gate.py#L360) |
| function | `decide` | `(message_id, decision, *, reason, consequences=…, acting_session=…, priority=…, delegate_to=…, assignment_id=…, now=…, activity=…, task_creator=…, notifier=…, sender=…)` | Jarvis' own decision on a gated request. No approval is requested for any of them. | [src](../../../core/services/nexus_response_gate.py#L372) |
| function | `_compose` | `(outcome, *, summary, evidence, reason, next_step, condition)` | — | [src](../../../core/services/nexus_response_gate.py#L453) |
| function | `_queue_reply` | `(rec, outcome, ts, *, summary=…, evidence=…, reason=…, next_step=…, condition=…)` | — | [src](../../../core/services/nexus_response_gate.py#L464) |
| function | `_send_pending` | `(rec, ts, sender)` | Send the queued reply. Touches ONLY the communication fields — never ``work_status``. | [src](../../../core/services/nexus_response_gate.py#L475) |
| function | `report_outcome` | `(message_id, outcome, *, summary=…, evidence=…, reason=…, next_step=…, condition=…, actor=…, now=…, sender=…)` | Record the WORK outcome and send the matching reply. Idempotent; works for a delegate too (the | [src](../../../core/services/nexus_response_gate.py#L508) |
| function | `_last_transition_reason` | `(task, target_status)` | — | [src](../../../core/services/nexus_response_gate.py#L556) |
| function | `_last_failure_reason` | `(task)` | — | [src](../../../core/services/nexus_response_gate.py#L563) |
| function | `_last_blocked_reason` | `(task)` | — | [src](../../../core/services/nexus_response_gate.py#L567) |
| function | `_compose_accept_notice` | `(proposal)` | — | [src](../../../core/services/nexus_response_gate.py#L571) |
| function | `_compose_outcome_notice` | `(proposal, task)` | — | [src](../../../core/services/nexus_response_gate.py#L587) |
| function | `dispatch_proposal_notifications` | `(*, proposal_id=…, side_task_id=…, now=…, sender=…)` | Deliver pending accept and terminal-outcome system notices for handed-over Nexus proposals. | [src](../../../core/services/nexus_response_gate.py#L611) |
| function | `archive_for_closed_task` | `(side_task_id=…, *, now=…, stage=…)` | Archive undecided gate items and pending inbound messages targeting closed side tasks. | [src](../../../core/services/nexus_response_gate.py#L697) |
| function | `reconcile` | `(*, now=…, sender=…, notifier=…, activity=…)` | Retry unsent replies and owner notices, confirm reads, promote queued items. Never re-runs work. | [src](../../../core/services/nexus_response_gate.py#L780) |
| function | `_phases` | `(rec)` | — | [src](../../../core/services/nexus_response_gate.py#L828) |
| function | `open_assessments` | `(*, now=…)` | Gate items still in awaiting_assessment: an open, visible commitment (nothing decides them automatically). | [src](../../../core/services/nexus_response_gate.py#L857) |
| function | `mission_control_surface` | `()` | — | [src](../../../core/services/nexus_response_gate.py#L871) |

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

## `core/services/nexus_revision_binding.py`
_Fælles revisions-binding for Nexus exec- og test-operationer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `BindingError` | `` | Revisions-bindingen afviste kaldet (samme koder i exec og test). | [src](../../../core/services/nexus_revision_binding.py#L17) |
| method | `BindingError.__init__` | `(self, code, reason=…)` | — | [src](../../../core/services/nexus_revision_binding.py#L20) |
| function | `parse_expected` | `(params)` | Læs og validér expected_commit/expected_tree/require_clean_tree fra params. | [src](../../../core/services/nexus_revision_binding.py#L26) |
| function | `_matches` | `(actual, expected)` | — | [src](../../../core/services/nexus_revision_binding.py#L44) |
| function | `verify` | `(expected, *, revision, tree, dirty)` | Afvis når det faktiske snapshot ikke matcher det forventede. | [src](../../../core/services/nexus_revision_binding.py#L48) |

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
| class | `AuditWriteError` | `` | Fail-closed: audit kunne ikke skrives, og adgang skal afvises. | [src](../../../core/services/nexus_worker_audit.py#L66) |
| function | `state_dir` | `()` | Resolvér state-roden ved kald, så JARVIS_STATE_DIR i tests virker. | [src](../../../core/services/nexus_worker_audit.py#L70) |
| function | `_audit_dir` | `()` | — | [src](../../../core/services/nexus_worker_audit.py#L76) |
| function | `audit_path` | `()` | — | [src](../../../core/services/nexus_worker_audit.py#L80) |
| function | `_validate` | `(event)` | — | [src](../../../core/services/nexus_worker_audit.py#L84) |
| function | `_lock_file` | `(fd)` | — | [src](../../../core/services/nexus_worker_audit.py#L111) |
| function | `_append_line` | `(fd, line)` | — | [src](../../../core/services/nexus_worker_audit.py#L124) |
| function | `append_event` | `(event)` | Skriv én audit-linje og fsync. Enhver fejl rejser AuditWriteError. | [src](../../../core/services/nexus_worker_audit.py#L141) |

## `core/services/nexus_worker_binding.py`
_Server-side binding mellem en Nexus-principal og et delegeret grant (fase 1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `BindingError` | `` | Fail-closed: bindingen kunne ikke oprettes eller læses. | [src](../../../core/services/nexus_worker_binding.py#L25) |
| function | `_bindings_path` | `()` | — | [src](../../../core/services/nexus_worker_binding.py#L29) |
| function | `_read_all` | `()` | — | [src](../../../core/services/nexus_worker_binding.py#L33) |
| function | `_write_all` | `(data)` | — | [src](../../../core/services/nexus_worker_binding.py#L46) |
| function | `bind_grant` | `(*, principal, grant_id, host, workspace_root, allowed_operations, created_by, session_max_seconds=…, idle_seconds=…)` | Bind én principal til ét grant. Kun ejeren kalder denne. | [src](../../../core/services/nexus_worker_binding.py#L71) |
| function | `get_binding` | `(principal)` | Slå principalens binding op — eller ``None``. Aldrig gættet fra et kald. | [src](../../../core/services/nexus_worker_binding.py#L114) |
| function | `list_bindings` | `()` | — | [src](../../../core/services/nexus_worker_binding.py#L122) |
| function | `revoke_binding` | `(principal, *, reason=…)` | Tilbagekald bindingen. Den slettes ikke — tidspunktet og grunden gemmes. | [src](../../../core/services/nexus_worker_binding.py#L126) |

## `core/services/nexus_worker_gateway.py`
_Gateway for Nexus worker-adgang (fase 1: inspect)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_side_effect_for` | `(operation)` | — | [src](../../../core/services/nexus_worker_gateway.py#L54) |
| function | `_result_audit_fields` | `(result)` | Udtræk de sikre resultatfelter til audit-linjen (job-tilstand, ressourcebrug). | [src](../../../core/services/nexus_worker_gateway.py#L65) |
| class | `GatewayError` | `` | Fail-closed afvisning med stabil kode. | [src](../../../core/services/nexus_worker_gateway.py#L88) |
| method | `GatewayError.__init__` | `(self, code, reason=…)` | — | [src](../../../core/services/nexus_worker_gateway.py#L91) |
| function | `_now` | `(now)` | — | [src](../../../core/services/nexus_worker_gateway.py#L97) |
| function | `_audit_event` | `(event, **fields)` | — | [src](../../../core/services/nexus_worker_gateway.py#L101) |
| function | `_deny` | `(event, code, reason, *, principal=…, grant_id=…, operation=…, session_id=…, host=…)` | Skriv afslaget til audit og returnér fejlen. Audit-fejl boble som AuditWriteError. | [src](../../../core/services/nexus_worker_gateway.py#L116) |
| function | `_reset_sessions` | `()` | Kun til tests: luk alle sessioner uden audit. | [src](../../../core/services/nexus_worker_gateway.py#L141) |
| function | `_safe_rel_path` | `(params)` | Returnér den relative sti fra params — eller afvis en eskapende sti. | [src](../../../core/services/nexus_worker_gateway.py#L147) |
| function | `open_session` | `(principal, *, host=…, now=…)` | Åbn en session for en principal med en gyldig, server-side binding. | [src](../../../core/services/nexus_worker_gateway.py#L160) |
| function | `execute` | `(session_id, principal, operation, params=…, *, worker=…, now=…)` | Udfør én inspect-operation efter grant-tjek og audit. Fail-closed. | [src](../../../core/services/nexus_worker_gateway.py#L243) |
| function | `close_session` | `(session_id, principal, *, now=…)` | Luk en session. En ukendt session er en no-op der svarer lukket. | [src](../../../core/services/nexus_worker_gateway.py#L374) |
| function | `revoke_principal` | `(principal, *, reason=…)` | Tilbagekald bindingen og luk alle principalens sessioner straks. | [src](../../../core/services/nexus_worker_gateway.py#L397) |

## `core/services/non_visible_fallback.py`
_Non-visible (autonomous) LLM fallback chain._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ubrugeligt_svar` | `(result)` | True hvis poolen svarede med noget der ikke er et svar. | [src](../../../core/services/non_visible_fallback.py#L26) |
| function | `_fallback_enabled` | `()` | Læs feature-flag; default False. Monkeypatchbar i tests. | [src](../../../core/services/non_visible_fallback.py#L39) |
| function | `_rate_cap_enabled` | `()` | Læs rate-cap feature-flag; default False. Monkeypatchbar i tests. | [src](../../../core/services/non_visible_fallback.py#L44) |
| function | `_observe_central` | `(payload)` | Task 15: let observabilitet på ON-stien → Centralens system/cheap_pool. | [src](../../../core/services/non_visible_fallback.py#L49) |
| function | `run_non_visible_with_fallback` | `(*, message, primary_call, run_is_autonomous, task_kind=…)` | Prøv primary_call() (ollama). Ved fejl: fald til den gratis cheap-lane | [src](../../../core/services/non_visible_fallback.py#L59) |

## `core/services/non_visible_lane_execution.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_target_ready` | `(target)` | — | [src](../../../core/services/non_visible_lane_execution.py#L39) |
| function | `cheap_lane_can_execute` | `()` | Run the same selection without rendering the per-provider operator report. | [src](../../../core/services/non_visible_lane_execution.py#L45) |
| function | `cheap_lane_execution_truth` | `()` | — | [src](../../../core/services/non_visible_lane_execution.py#L50) |
| function | `execute_cheap_lane` | `(*, message, task_kind=…)` | Run a message through the cheap lane. | [src](../../../core/services/non_visible_lane_execution.py#L68) |
| function | `_prompt_fra_messages` | `(messages)` | Fald tilbage til samtalen når kalderen kun gav `messages`. | [src](../../../core/services/non_visible_lane_execution.py#L87) |
| function | `_observeret_navn` | `(svar, bedt_om_provider)` | Hvem svarede — med udbyder foran hvis det ikke var den vi spurgte. | [src](../../../core/services/non_visible_lane_execution.py#L114) |
| function | `execute_with_role_or_fallback` | `(*, message=…, provider=…, model=…, requires_tools=…, messages=…, tools=…, lane=…, owner_user_id=…)` | Run the message on the role's preferred provider/model first, fall | [src](../../../core/services/non_visible_lane_execution.py#L124) |
| function | `local_lane_execution_truth` | `()` | — | [src](../../../core/services/non_visible_lane_execution.py#L431) |
| function | `coding_lane_execution_truth` | `()` | — | [src](../../../core/services/non_visible_lane_execution.py#L452) |
| function | `execute_coding_lane` | `(*, message)` | — | [src](../../../core/services/non_visible_lane_execution.py#L483) |
| function | `_lane_status` | `(target)` | — | [src](../../../core/services/non_visible_lane_execution.py#L487) |
| function | `_coding_lane_readiness` | `(target)` | — | [src](../../../core/services/non_visible_lane_execution.py#L501) |
| function | `_local_lane_readiness` | `(target)` | — | [src](../../../core/services/non_visible_lane_execution.py#L709) |
| function | `_coding_auth_path` | `(*, provider, auth_mode)` | — | [src](../../../core/services/non_visible_lane_execution.py#L770) |
| function | `_local_auth_path` | `(*, provider, auth_mode)` | — | [src](../../../core/services/non_visible_lane_execution.py#L786) |
| function | `_github_copilot_auth_state` | `(*, oauth_state)` | — | [src](../../../core/services/non_visible_lane_execution.py#L794) |
| function | `_github_copilot_status` | `(*, auth_state)` | — | [src](../../../core/services/non_visible_lane_execution.py#L818) |
| function | `_github_copilot_auth_status` | `(*, auth_state, exchange_readiness)` | — | [src](../../../core/services/non_visible_lane_execution.py#L842) |
| function | `_github_copilot_provider_status` | `(*, auth_state)` | — | [src](../../../core/services/non_visible_lane_execution.py#L874) |
| function | `_coding_lane_probe` | `(*, provider, model, auth_profile, credentials_ready, base_url)` | — | [src](../../../core/services/non_visible_lane_execution.py#L898) |
| function | `_probe_codex_cli_target` | `(*, model)` | — | [src](../../../core/services/non_visible_lane_execution.py#L940) |
| function | `_probe_ollama_local_target` | `(*, model, base_url)` | — | [src](../../../core/services/non_visible_lane_execution.py#L980) |
| function | `_probe_openai_coding_target` | `(*, provider, model, auth_profile, base_url)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1021) |
| function | `_execute_lane` | `(*, message, truth)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1064) |
| function | `_execute_codex_cli` | `(*, message, model)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1189) |
| function | `_resolve_codex_cli_executable` | `()` | — | [src](../../../core/services/non_visible_lane_execution.py#L1232) |
| function | `_load_provider_api_key` | `(*, provider, profile)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1247) |
| function | `_post_openai_responses` | `(*, base_url, payload, api_key)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1266) |
| function | `_post_openrouter_chat_completion` | `(*, base_url, payload, api_key)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1281) |
| function | `_extract_output_text` | `(data)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1298) |
| function | `_extract_openrouter_text` | `(data)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1318) |
| function | `_load_github_copilot_token` | `(*, profile)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1330) |
| function | `_github_copilot_request_headers` | `(session_token, *, accept=…)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1347) |
| function | `_post_github_copilot_chat_completion` | `(*, payload, profile)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1362) |
| function | `_extract_github_copilot_text` | `(data)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1383) |
| function | `fetch_github_copilot_models` | `(*, profile)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1395) |
| function | `_estimate_tokens` | `(text)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1422) |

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

