# `core.services.32` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/routine_inbox.py`
_User-controlled projections of Routine lifecycle events into durable inbox._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RoutineInboxService` | `` | — | [src](../../../core/services/routine_inbox.py#L19) |
| method | `RoutineInboxService.set_user_defaults` | `(self, principal, policy)` | — | [src](../../../core/services/routine_inbox.py#L20) |
| method | `RoutineInboxService.set_override` | `(self, principal, routine_id, override)` | — | [src](../../../core/services/routine_inbox.py#L27) |
| method | `RoutineInboxService.effective_policy` | `(self, principal, routine_id)` | — | [src](../../../core/services/routine_inbox.py#L41) |
| method | `RoutineInboxService.project_event_to_inbox` | `(self, event)` | — | [src](../../../core/services/routine_inbox.py#L55) |
| function | `project_event_to_inbox` | `(event)` | — | [src](../../../core/services/routine_inbox.py#L124) |

## `core/services/routine_inbox_adapter.py`
_Fixed server-owned routine source resolver and lifecycle adapter for inbox._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `definition_occurrence_id` | `(version)` | — | [src](../../../core/services/routine_inbox_adapter.py#L24) |
| function | `parse_definition_occurrence` | `(occurrence_id)` | — | [src](../../../core/services/routine_inbox_adapter.py#L30) |
| function | `_extract_workspace` | `(record)` | — | [src](../../../core/services/routine_inbox_adapter.py#L37) |
| function | `_routine_version` | `(record)` | — | [src](../../../core/services/routine_inbox_adapter.py#L57) |
| function | `_extract_booking` | `(record, *, routine_id, owner)` | — | [src](../../../core/services/routine_inbox_adapter.py#L70) |
| function | `_time_ready` | `(auth)` | — | [src](../../../core/services/routine_inbox_adapter.py#L123) |
| function | `_check_live_principal` | `(owner, booked_role, routine_meta, run_meta)` | — | [src](../../../core/services/routine_inbox_adapter.py#L139) |
| function | `_authority_from_records` | `(routine, run, *, routine_id, run_id)` | — | [src](../../../core/services/routine_inbox_adapter.py#L159) |
| function | `_durable_notify_evidence` | `(routine_meta, *, routine_id, owner, occurrence_id)` | Verify occurrence_id against actual persisted routine/run lifecycle columns. | [src](../../../core/services/routine_inbox_adapter.py#L227) |
| function | `_resolve_notify_authority` | `(routine_id, occurrence_id)` | Read-only notify authority backed by actual persisted lifecycle records (never wakes). | [src](../../../core/services/routine_inbox_adapter.py#L274) |
| function | `_resolve_definition_authority` | `(routine_id, occurrence_id)` | Read-only authority for a live routine definition view occurrence (never wakes). | [src](../../../core/services/routine_inbox_adapter.py#L325) |
| function | `resolve_authority` | `(source_id, occurrence_id)` | Pure read-only authority check over current routine + durable occurrence. | [src](../../../core/services/routine_inbox_adapter.py#L388) |
| function | `wake_gate` | `(authority)` | — | [src](../../../core/services/routine_inbox_adapter.py#L413) |
| function | `_claim_fields` | `(post)` | — | [src](../../../core/services/routine_inbox_adapter.py#L428) |
| function | `_lease_holder` | `(token, epoch, ver, admitted)` | — | [src](../../../core/services/routine_inbox_adapter.py#L441) |
| function | `_receipt_digest` | `(token, epoch, ver, admitted, event)` | — | [src](../../../core/services/routine_inbox_adapter.py#L445) |
| function | `_parse_lease_holder` | `(holder)` | — | [src](../../../core/services/routine_inbox_adapter.py#L450) |
| function | `_project_event` | `(owner_id, routine_id, run_id, event_type, *, event_id=…)` | — | [src](../../../core/services/routine_inbox_adapter.py#L459) |
| function | `_handle_accepted` | `(expected, fields)` | — | [src](../../../core/services/routine_inbox_adapter.py#L478) |
| function | `_handle_terminal` | `(post, expected, fields)` | — | [src](../../../core/services/routine_inbox_adapter.py#L534) |
| function | `prepare_execution` | `(post)` | Decrypt & build execution prompt at effect time after live authority recheck. | [src](../../../core/services/routine_inbox_adapter.py#L585) |
| function | `build_execution_prompt` | `(post)` | — | [src](../../../core/services/routine_inbox_adapter.py#L625) |
| function | `reconcile_visible_terminal` | `(run_row, *, visible_status)` | Reconcile a definite terminal visible run via canonical settlement + lifecycle APIs. | [src](../../../core/services/routine_inbox_adapter.py#L630) |
| function | `source_event` | `(post, event)` | — | [src](../../../core/services/routine_inbox_adapter.py#L689) |

## `core/services/routine_mutation_generation.py`
_SQLite generation evidence for future approval-bound Routine mutations._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_normal` | `(sql)` | — | [src](../../../core/services/routine_mutation_generation.py#L31) |
| function | `verify` | `(conn)` | — | [src](../../../core/services/routine_mutation_generation.py#L35) |
| function | `install` | `()` | Install exactly once; a damaged existing barrier must never be repaired silently. | [src](../../../core/services/routine_mutation_generation.py#L42) |
| function | `current` | `(conn, routine_id)` | Read inside the caller's write transaction; validate barrier every time. | [src](../../../core/services/routine_mutation_generation.py#L61) |

## `core/services/routine_pause_authority_epoch.py`
_Durable session authority epoch for the opt-in pause/source pilots._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `migrate_late_triggers` | `(conn)` | Atomically replace known duplicate epoch triggers, preserving ticket cleanup. | [src](../../../core/services/routine_pause_authority_epoch.py#L37) |
| function | `_install_triggers` | `(conn, marker, triggers)` | — | [src](../../../core/services/routine_pause_authority_epoch.py#L56) |
| function | `_verify_triggers` | `(conn, marker, triggers)` | — | [src](../../../core/services/routine_pause_authority_epoch.py#L70) |
| function | `install_shared` | `(conn)` | — | [src](../../../core/services/routine_pause_authority_epoch.py#L80) |
| function | `install` | `(conn)` | — | [src](../../../core/services/routine_pause_authority_epoch.py#L97) |
| function | `verify_shared` | `(conn)` | — | [src](../../../core/services/routine_pause_authority_epoch.py#L102) |
| function | `verify` | `(conn)` | — | [src](../../../core/services/routine_pause_authority_epoch.py#L110) |
| function | `current` | `(conn, session_id)` | — | [src](../../../core/services/routine_pause_authority_epoch.py#L117) |

## `core/services/routine_pause_reconciliation.py`
_Transactional, owner-scoped reconciliation of a pause outbox entry._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `reconcile` | `(approval_id, *, require_source=…)` | Project one committed event and its receipt in the same transaction. | [src](../../../core/services/routine_pause_reconciliation.py#L17) |
| function | `_project_locked` | `(conn, intent, claims, routine, key, authority_valid)` | — | [src](../../../core/services/routine_pause_reconciliation.py#L35) |
| function | `reconcile_committed` | `(approval_id)` | Recover a committed source-bound event using current database authority. | [src](../../../core/services/routine_pause_reconciliation.py#L90) |
| function | `reconcile_batch` | `(after=…, *, limit=…, should_stop=…)` | Advance a bounded cursor even when individual events are invalid. | [src](../../../core/services/routine_pause_reconciliation.py#L126) |

## `core/services/routine_pause_run_scope.py`
_Capture the authenticated session instance before a pause-producing run._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RunScope` | `` | — | [src](../../../core/services/routine_pause_run_scope.py#L20) |
| function | `capture` | `(session_id)` | — | [src](../../../core/services/routine_pause_run_scope.py#L31) |
| function | `enabled` | `()` | — | [src](../../../core/services/routine_pause_run_scope.py#L41) |
| function | `capture_if_enabled` | `(session_id)` | Leave legacy runs untouched unless both opt-in flags are explicitly true. | [src](../../../core/services/routine_pause_run_scope.py#L57) |
| function | `verify` | `(conn, scope, claims, session_id)` | — | [src](../../../core/services/routine_pause_run_scope.py#L65) |
| function | `wrap` | `(source, scope)` | Carry a captured scope only while the native direct stream is running. | [src](../../../core/services/routine_pause_run_scope.py#L76) |

## `core/services/routine_pause_transaction.py`
_Unexposed, default-OFF SQLite pilot for one immutable pause decision._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_enable_writer` | `(conn)` | — | [src](../../../core/services/routine_pause_transaction.py#L47) |
| function | `_install_writer_barrier` | `(conn)` | — | [src](../../../core/services/routine_pause_transaction.py#L55) |
| class | `_PauseConnection` | `` | Dedicated, unpooled connection whose writer capability is not reused. | [src](../../../core/services/routine_pause_transaction.py#L66) |
| function | `_connect` | `()` | — | [src](../../../core/services/routine_pause_transaction.py#L70) |
| function | `_verify_schema` | `(conn)` | — | [src](../../../core/services/routine_pause_transaction.py#L77) |
| function | `install` | `()` | Install the immutable store after the generation migration, with workers stopped. | [src](../../../core/services/routine_pause_transaction.py#L114) |
| function | `_claims` | `()` | — | [src](../../../core/services/routine_pause_transaction.py#L165) |
| function | `_authority` | `(conn, claims, session_id)` | — | [src](../../../core/services/routine_pause_transaction.py#L187) |
| function | `_routine` | `(conn, claims, routine_id)` | — | [src](../../../core/services/routine_pause_transaction.py#L216) |
| function | `_prepare_locked` | `(conn, claims, session_id, routine_id, epoch)` | — | [src](../../../core/services/routine_pause_transaction.py#L241) |
| function | `prepare` | `(session_id, routine_id)` | — | [src](../../../core/services/routine_pause_transaction.py#L257) |
| function | `_source_matches` | `(conn, binding, workspace)` | — | [src](../../../core/services/routine_pause_transaction.py#L267) |
| function | `_check_bound_source` | `(conn, intent, *, required=…)` | — | [src](../../../core/services/routine_pause_transaction.py#L281) |
| function | `_event_mac` | `(key, intent, event)` | — | [src](../../../core/services/routine_pause_transaction.py#L289) |
| function | `verify_event_provenance` | `(conn, intent, event, key)` | — | [src](../../../core/services/routine_pause_transaction.py#L300) |
| function | `_denial_mac` | `(key, intent)` | — | [src](../../../core/services/routine_pause_transaction.py#L306) |
| function | `_verify_denial` | `(conn, intent, key)` | — | [src](../../../core/services/routine_pause_transaction.py#L314) |
| function | `_verify_pause_home` | `(conn, claims, session_id, row, key, *, expected_domain=…, require_booking=…)` | — | [src](../../../core/services/routine_pause_transaction.py#L323) |
| function | `prepare_from_tool` | `(routine_id, *, expected_tool=…, expected_version=…)` | Create one private intention for an authenticated native Chat/Code tool call. | [src](../../../core/services/routine_pause_transaction.py#L335) |
| function | `read_surface` | `(surface_id, *, require_source=…)` | Rebuild the fixed approval view from its server-owned immutable row. | [src](../../../core/services/routine_pause_transaction.py#L441) |
| function | `read_surface_for_message` | `(session_id, message_id)` | Resolve a persisted message only through the server-owned binding. | [src](../../../core/services/routine_pause_transaction.py#L488) |
| function | `has_live_tool_surface` | `(*, session_id, run_id, call_id)` | Verify a producer binding without releasing its approval identifier. | [src](../../../core/services/routine_pause_transaction.py#L500) |
| function | `decide` | `(approval_id, *, approved, revision, require_source=…)` | — | [src](../../../core/services/routine_pause_transaction.py#L535) |

## `core/services/routine_run_recorder.py`
_Session-neutral append-only recorder for observable Routine run events._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RoutineRunRecorder` | `` | — | [src](../../../core/services/routine_run_recorder.py#L9) |
| method | `RoutineRunRecorder.append` | `(self, run_id, *, kind, payload, terminal=…, event_id=…, generation=…)` | — | [src](../../../core/services/routine_run_recorder.py#L10) |
| method | `RoutineRunRecorder.list` | `(self, run_id, *, decrypt_for=…)` | — | [src](../../../core/services/routine_run_recorder.py#L24) |

## `core/services/routine_scheduler.py`
_Tidsstyring for Rutiner — én scheduler for ALLE brugere._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_til_dt` | `(vaerdi)` | — | [src](../../../core/services/routine_scheduler.py#L59) |
| function | `_positivt_tal` | `(vaerdi)` | — | [src](../../../core/services/routine_scheduler.py#L70) |
| function | `_parse_cron_felt` | `(felt, lo, hi, *, soendag_syv=…)` | Parse ét standard cron-felt (*, */n, a, a-b, a-b/n, komma-liste). | [src](../../../core/services/routine_scheduler.py#L82) |
| function | `_seneste_cron_forekomst` | `(expr, *, now)` | Seneste forekomst af et 5-felters UTC-cron-udtryk på eller før ``now``. | [src](../../../core/services/routine_scheduler.py#L119) |
| function | `_seneste_forekomst` | `(config, *, anchor, now)` | Den seneste planlagte forekomst der ligger på eller før ``now``. | [src](../../../core/services/routine_scheduler.py#L169) |
| function | `_service` | `()` | — | [src](../../../core/services/routine_scheduler.py#L222) |
| function | `fire_due` | `(*, now=…)` | Læg et run i kø for hver rutine hvis forekomst er passeret. | [src](../../../core/services/routine_scheduler.py#L231) |

## `core/services/routine_scoped_mutation.py`
_Server-owned owner+home mutation guard verified inside a dedicated BEGIN IMMEDIATE transaction._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ScopedMutationGuard` | `` | Opaque internal server capability for native owner-scoped routine mutations. | [src](../../../core/services/routine_scoped_mutation.py#L24) |
| function | `require_guard_token` | `(guard)` | — | [src](../../../core/services/routine_scoped_mutation.py#L36) |
| function | `capture_owner_authority` | `()` | Capture verified owner-only principal and exact Chat/Code scope from server context. | [src](../../../core/services/routine_scoped_mutation.py#L42) |
| function | `capture_owner_mutation_guard` | `(view, *, expected_version=…, expected_status=…)` | Build a server-owned mutation guard bound to the resolved routine and current home. | [src](../../../core/services/routine_scoped_mutation.py#L72) |
| function | `read_user_key_on_conn` | `(conn, owner_user_id)` | Read the existing headless user key directly through the active writer connection. | [src](../../../core/services/routine_scoped_mutation.py#L112) |
| function | `verify_booked_home_on_conn` | `(conn, *, owner_user_id, workspace, session_id, row, key, expected_domain=…, require_booking=…)` | Verify session and encrypted booking metadata strictly on the given transaction connection. | [src](../../../core/services/routine_scoped_mutation.py#L127) |
| function | `verify_update_changes` | `(guard, changes)` | Ensure a guarded definition update preserves home and increments booking revision by 1. | [src](../../../core/services/routine_scoped_mutation.py#L187) |
| function | `verify_in_transaction` | `(conn, row, guard)` | Re-verify durable owner role, exact home, version, status, and booking revision under BEGIN IMMEDIATE. | [src](../../../core/services/routine_scoped_mutation.py#L207) |

## `core/services/routine_service.py`
_Authorized lifecycle service for versioned Routine definitions and runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `StaleRoutineVersion` | `` | An edit lost the optimistic version race. | [src](../../../core/services/routine_service.py#L23) |
| class | `InvalidRoutineTransition` | `` | A requested lifecycle transition is not valid from the current state. | [src](../../../core/services/routine_service.py#L27) |
| class | `RoutineView` | `` | — | [src](../../../core/services/routine_service.py#L32) |
| method | `RoutineView.id` | `(self)` | — | [src](../../../core/services/routine_service.py#L57) |
| class | `RunView` | `` | — | [src](../../../core/services/routine_service.py#L62) |
| function | `_routine_view` | `(row)` | — | [src](../../../core/services/routine_service.py#L107) |
| function | `_som_tekst` | `(value)` | Gør et gemt resultat til tekst. | [src](../../../core/services/routine_service.py#L134) |
| function | `_run_view` | `(row)` | — | [src](../../../core/services/routine_service.py#L149) |
| function | `_command_values` | `(command)` | — | [src](../../../core/services/routine_service.py#L168) |
| function | `_apply_classification` | `(values)` | Validér oprettelsens valg og læg den udledte klassifikation i policy'en. | [src](../../../core/services/routine_service.py#L175) |
| class | `RoutineService` | `` | — | [src](../../../core/services/routine_service.py#L199) |
| method | `RoutineService.__init__` | `(self, principal=…)` | — | [src](../../../core/services/routine_service.py#L200) |
| method | `RoutineService._actor` | `(self, supplied=…)` | — | [src](../../../core/services/routine_service.py#L203) |
| method | `RoutineService._actor_and_rest` | `(self, args)` | — | [src](../../../core/services/routine_service.py#L209) |
| method | `RoutineService._project` | `(view, event_type)` | — | [src](../../../core/services/routine_service.py#L215) |
| method | `RoutineService.create_and_activate` | `(self, *args)` | — | [src](../../../core/services/routine_service.py#L225) |
| method | `RoutineService.create_proposal` | `(self, principal, *, for_owner, command)` | — | [src](../../../core/services/routine_service.py#L276) |
| method | `RoutineService.get` | `(self, *args)` | — | [src](../../../core/services/routine_service.py#L302) |
| method | `RoutineService.update` | `(self, *args, expected_version=…, patch=…, reactivate=…, expected_status=…, mutation_guard=…, **changes)` | — | [src](../../../core/services/routine_service.py#L314) |
| method | `RoutineService._transition` | `(self, operation, *args, expected_version=…, expected_status=…, mutation_guard=…)` | — | [src](../../../core/services/routine_service.py#L368) |
| method | `RoutineService.pause` | `(self, *args)` | — | [src](../../../core/services/routine_service.py#L419) |
| method | `RoutineService.resume` | `(self, *args, expected_version=…, expected_status=…, mutation_guard=…)` | — | [src](../../../core/services/routine_service.py#L422) |
| method | `RoutineService.archive` | `(self, *args)` | — | [src](../../../core/services/routine_service.py#L435) |
| method | `RoutineService.restore` | `(self, *args)` | — | [src](../../../core/services/routine_service.py#L438) |
| method | `RoutineService.stop` | `(self, *args, expected_version=…, expected_status=…, mutation_guard=…)` | — | [src](../../../core/services/routine_service.py#L441) |
| method | `RoutineService.restart` | `(self, *args)` | — | [src](../../../core/services/routine_service.py#L495) |
| method | `RoutineService.delete` | `(self, *args)` | — | [src](../../../core/services/routine_service.py#L519) |
| method | `RoutineService.enqueue_run` | `(self, *args, trigger_key, execution_context=…)` | — | [src](../../../core/services/routine_service.py#L534) |
| method | `RoutineService.get_run` | `(self, *args, decrypt=…)` | — | [src](../../../core/services/routine_service.py#L556) |
| method | `RoutineService.cancel_run` | `(self, *args)` | — | [src](../../../core/services/routine_service.py#L568) |
| method | `RoutineService.list` | `(self, *args)` | — | [src](../../../core/services/routine_service.py#L587) |
| method | `RoutineService.list_runs` | `(self, *args)` | — | [src](../../../core/services/routine_service.py#L597) |
| method | `RoutineService.get_run_activation` | `(self, *args)` | Ventegrund/claim for et uafsluttet run; ``None`` når der ingen er. | [src](../../../core/services/routine_service.py#L616) |
| method | `RoutineService.list_run_events` | `(self, *args)` | — | [src](../../../core/services/routine_service.py#L630) |
| method | `RoutineService.get_inbox_defaults` | `(self, *args)` | — | [src](../../../core/services/routine_service.py#L643) |
| method | `RoutineService.set_inbox_defaults` | `(self, policy, *args)` | — | [src](../../../core/services/routine_service.py#L649) |
| method | `RoutineService.get_redacted_diagnostic` | `(self, *args)` | — | [src](../../../core/services/routine_service.py#L659) |
| method | `RoutineService.archive_stopped_before` | `(self, *, now=…)` | — | [src](../../../core/services/routine_service.py#L682) |

## `core/services/routine_session.py`
_Rutinens egen samtale — fladen hvor man kan SE hvad den gjorde, og svare den._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `routine_session_id` | `(routine_id)` | Den deterministiske session for én rutine. | [src](../../../core/services/routine_session.py#L35) |
| function | `origin_for_routine` | `(routine_id, trigger_config=…)` | Hvilken autonom oprindelse rutinen arbejder under — eller ``''``. | [src](../../../core/services/routine_session.py#L40) |
| function | `ensure_routine_session` | `(routine_id, *, title, owner_user_id=…)` | Sikr at rutinens session findes. Idempotent (INSERT OR IGNORE). | [src](../../../core/services/routine_session.py#L58) |
| function | `create_routine_home` | `(conn, *, routine_id, title, origin_scope, home_choice, actor_role)` | Create/verify the actual home inside the definition booking transaction. | [src](../../../core/services/routine_session.py#L81) |
| function | `_felt` | `(obj, key)` | Læs et felt fra både en dataclass/række og en dict. | [src](../../../core/services/routine_session.py#L127) |
| function | `_har_identisk` | `(session_id, role, content)` | Findes beskeden allerede i sessionen? | [src](../../../core/services/routine_session.py#L134) |
| function | `_tom_tekst` | `(status, diagnostic_code=…)` | Hvad fladen siger når kørslen ikke efterlod et svar. | [src](../../../core/services/routine_session.py#L155) |
| function | `append_run` | `(session_id, *, run_id, instruction=…, result=…, created_at=…, status=…, diagnostic_code=…)` | Skriv én kørsel ind i rutinens session som opgave + svar. | [src](../../../core/services/routine_session.py#L172) |
| function | `backfill` | `(session_id, runs, *, instruction=…, limit=…)` | Skriv de seneste kørsler ind i en NY rutine-session. | [src](../../../core/services/routine_session.py#L223) |

## `core/services/routine_transcript_write.py`
_Fenced routine transcript preparation and connection-owned publication._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `PreparedRoutineTranscript` | `` | — | [src](../../../core/services/routine_transcript_write.py#L13) |
| method | `PreparedRoutineTranscript.write` | `(self, conn)` | Validate both leases and the owner inside the success transaction. | [src](../../../core/services/routine_transcript_write.py#L36) |
| method | `PreparedRoutineTranscript.finish` | `(self)` | — | [src](../../../core/services/routine_transcript_write.py#L88) |
| method | `PreparedRoutineTranscript.close` | `(self)` | — | [src](../../../core/services/routine_transcript_write.py#L112) |
| function | `prepare` | `(run_id, holder, generation, session_id, instruction, result)` | Prepare keys and session lease without nesting a connection in a transaction. | [src](../../../core/services/routine_transcript_write.py#L116) |

## `core/services/routine_types.py`
_Value objects shared by the Routine domain._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RoutineStatus` | `` | — | [src](../../../core/services/routine_types.py#L13) |
| class | `RunStatus` | `` | — | [src](../../../core/services/routine_types.py#L22) |
| class | `AccessScope` | `` | — | [src](../../../core/services/routine_types.py#L32) |
| class | `RoutineExecutionMode` | `` | Persisted execution classification; user session homes are booked exactly. | [src](../../../core/services/routine_types.py#L37) |
| class | `RoutineImportance` | `` | Hvor vigtigt et rutine-resultat er — styrer om indbakken fremhæver det. | [src](../../../core/services/routine_types.py#L54) |
| class | `RoutinePrincipal` | `` | — | [src](../../../core/services/routine_types.py#L69) |
| method | `RoutinePrincipal.user_id` | `(self)` | — | [src](../../../core/services/routine_types.py#L75) |
| class | `RoutineExecutionContext` | `` | — | [src](../../../core/services/routine_types.py#L80) |
| class | `RoutineClassification` | `` | Den udledte klassifikation — gemt i ``delivery_policy['classification']``. | [src](../../../core/services/routine_types.py#L101) |
| method | `RoutineClassification.as_dict` | `(self)` | — | [src](../../../core/services/routine_types.py#L117) |
| class | `RoutineCreate` | `` | — | [src](../../../core/services/routine_types.py#L129) |
| class | `RoutinePatch` | `` | — | [src](../../../core/services/routine_types.py#L158) |
| method | `RoutinePatch.changes` | `(self)` | — | [src](../../../core/services/routine_types.py#L174) |

## `core/services/routine_update_poll.py`
_Read only fenced routine assistant results for a verified session owner._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_legacy_key` | `(principal, workspace, stamp)` | — | [src](../../../core/services/routine_update_poll.py#L13) |
| function | `capture_scope_generation` | `(session_id, principal, account_generation)` | Capture the session incarnation before reading any result. | [src](../../../core/services/routine_update_poll.py#L67) |
| function | `confirm_scope` | `(session_id, principal, role, workspace, stamp, legacy_alias, *, account_generation, session_generation)` | Recheck account, routine and session after preparing the response. | [src](../../../core/services/routine_update_poll.py#L79) |
| function | `_read_encrypted_content` | `(encoded, key_id)` | — | [src](../../../core/services/routine_update_poll.py#L98) |
| function | `read_updates` | `(session_id, principal)` | — | [src](../../../core/services/routine_update_poll.py#L115) |

## `core/services/routine_visible_fence.py`
_Runtime lease, authority, tool-policy, and effect fence for visible routine runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RoutineFenceDenied` | `` | Active visible routine lost or lacks valid authority, lease, or tool mandate. | [src](../../../core/services/routine_visible_fence.py#L31) |
| class | `RoutineVisibleFence` | `` | — | [src](../../../core/services/routine_visible_fence.py#L36) |
| function | `current_fence` | `()` | — | [src](../../../core/services/routine_visible_fence.py#L68) |
| function | `system_runner_scope` | `()` | Mark verified system_owner RoutineRunner context (already fenced by dispatch_tool). | [src](../../../core/services/routine_visible_fence.py#L73) |
| class | `ApprovalIdentityDenied` | `` | Approval cannot prove exact run/call identity (raised on scope entry only). | [src](../../../core/services/routine_visible_fence.py#L82) |
| function | `_routine_membership` | `(visible_run_id)` | True/False only when proven; raises when the lookup cannot prove (fail closed). | [src](../../../core/services/routine_visible_fence.py#L86) |
| function | `note_visual_capture` | `(timestamp)` | Only the native camera handler can mark its currently dispatched effect. | [src](../../../core/services/routine_visible_fence.py#L94) |
| function | `bind_routine_camera_time` | `(metadata)` | Require one unambiguous successful camera effect in this exact chat wakeup. | [src](../../../core/services/routine_visible_fence.py#L101) |
| function | `note_definitely_no_effect` | `(*, tool=…)` | Runtime-owned evidence (never result/model fields) that a started handler had no effect. | [src](../../../core/services/routine_visible_fence.py#L126) |
| function | `_park_failed_prestart` | `(visible_run_id, reason)` | — | [src](../../../core/services/routine_visible_fence.py#L133) |
| function | `resolve_start_fence` | `(*, visible_run_id, session_id, owner_user_id, task_id, origin)` | (fence, must_reject). Fence membership derives from the durable admitted binding. | [src](../../../core/services/routine_visible_fence.py#L162) |
| function | `approval_retry_scope` | `(pending, *, approval_id)` | Bind exact persisted run & call identity for owner approval retries (no session guessing). | [src](../../../core/services/routine_visible_fence.py#L193) |
| function | `_allowed_tools_from_policy` | `(perm)` | Missing 'tools' keeps the existing origin-allowlist semantics (None). | [src](../../../core/services/routine_visible_fence.py#L226) |
| function | `routine_tools_payload_for_fence` | `(fence)` | Rutinens eget værktøjsskema til session-vækningen. | [src](../../../core/services/routine_visible_fence.py#L242) |
| function | `build_visible_routine_fence` | `(*, routine_run_id, visible_run_id, session_id, owner_user_id)` | Reconstruct and verify a routine fence solely from canonical persisted records. | [src](../../../core/services/routine_visible_fence.py#L283) |
| function | `_validate_live_authority` | `(fence)` | — | [src](../../../core/services/routine_visible_fence.py#L380) |
| function | `verify_live_fence` | `(fence)` | Fresh read-only verification of lease, inbox claim, role, mandate, and scope. | [src](../../../core/services/routine_visible_fence.py#L399) |
| function | `resolve_active_or_persisted_fence` | `(*, session_id=…)` | Resolve routine fence strictly by trusted run_id/origin/trace; never guess from session. | [src](../../../core/services/routine_visible_fence.py#L437) |
| function | `activate_visible_routine_fence` | `(fence)` | Bind ContextVar fence, run_identity_scope, and existing _LeaseKeeper for the full turn. | [src](../../../core/services/routine_visible_fence.py#L497) |
| function | `assert_model_round_allowed` | `(*, session_id=…)` | Pre-model guard called from stream_visible_model across all providers. | [src](../../../core/services/routine_visible_fence.py#L514) |
| function | `_sensory_booking_matches` | `(fence)` | Only the owner's configured routine revision may add senses to Chat. | [src](../../../core/services/routine_visible_fence.py#L533) |
| function | `chat_routine_read_or_archive_allowed` | `(name, arguments)` | Require a verified live routine, never a session id or a model claim alone. | [src](../../../core/services/routine_visible_fence.py#L549) |
| function | `tool_allowed_for_fence` | `(fence, name, arguments=…, *, disabled=…, senses_enabled=…)` | — | [src](../../../core/services/routine_visible_fence.py#L560) |
| function | `filter_tool_definitions` | `(definitions)` | Intersect model tool payload with active routine permission_policy['tools']. | [src](../../../core/services/routine_visible_fence.py#L597) |
| function | `_resolve_server_call_id` | `(fence, name, *, internal)` | Derive effect ledger call_id solely from server-bound current_execution_scope. | [src](../../../core/services/routine_visible_fence.py#L617) |
| function | `precheck_tool` | `(name, arguments)` | Pre-dispatch fence check for tool_execution_gateway (direct, nested, approval retry). | [src](../../../core/services/routine_visible_fence.py#L637) |
| function | `on_handler_dispatched` | `(name)` | Handler-boundary hook invoked by tool_execution_gateway.mark_dispatched. | [src](../../../core/services/routine_visible_fence.py#L667) |
| function | `_declared_read_only` | `(name)` | Kurateret læse-kontrakt: en fejlende læsning kan ikke have efterladt en mutation. | [src](../../../core/services/routine_visible_fence.py#L706) |
| function | `fenced_execute_tool` | `(fence, name, arguments, execute, *, internal=…)` | Wrap inner tool execution to record/settle routine_tool_effects truthfully. | [src](../../../core/services/routine_visible_fence.py#L722) |

## `core/services/rule_definitions.py`
_Rule definitions — production rules feeding the rule_engine._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_get` | `(s, *keys, default=…)` | Walk a nested dict; return default if any step is missing. | [src](../../../core/services/rule_definitions.py#L25) |
| function | `_len` | `(s, surface, key=…)` | Count items in a surface list field. | [src](../../../core/services/rule_definitions.py#L38) |
| function | `_open_loop_count` | `(s)` | Populationstallet fra open-loop-fladen, ikke den trunkerede item-side. | [src](../../../core/services/rule_definitions.py#L44) |

## `core/services/rule_engine.py`
_Rule Engine — forward-chaining symbolic inference over signal surfaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RuleConclusion` | `` | One conclusion from one rule firing. | [src](../../../core/services/rule_engine.py#L27) |
| class | `Rule` | `` | One production rule in the engine. | [src](../../../core/services/rule_engine.py#L49) |
| class | `RuleCycleResult` | `` | Result of one full evaluation cycle. | [src](../../../core/services/rule_engine.py#L61) |
| class | `RuleEngine` | `` | Forward-chaining rule engine. | [src](../../../core/services/rule_engine.py#L73) |
| method | `RuleEngine.__init__` | `(self)` | — | [src](../../../core/services/rule_engine.py#L80) |
| method | `RuleEngine.add_rule` | `(self, rule)` | — | [src](../../../core/services/rule_engine.py#L84) |
| method | `RuleEngine.register_rules` | `(self, rules)` | — | [src](../../../core/services/rule_engine.py#L88) |
| method | `RuleEngine.clear_rules` | `(self)` | — | [src](../../../core/services/rule_engine.py#L92) |
| method | `RuleEngine.rules` | `(self)` | — | [src](../../../core/services/rule_engine.py#L97) |
| method | `RuleEngine.evaluate` | `(self, signals)` | Evaluate all rules against current signal state. | [src](../../../core/services/rule_engine.py#L103) |
| method | `RuleEngine.get_rule` | `(self, name)` | — | [src](../../../core/services/rule_engine.py#L136) |
| method | `RuleEngine.rules_by_domain` | `(self, domain)` | — | [src](../../../core/services/rule_engine.py#L142) |
| function | `_get` | `(signals, *keys, default=…)` | Safely dig into nested signal dicts. | [src](../../../core/services/rule_engine.py#L149) |
| function | `signal_value` | `(signals, surface, field, default=…)` | Extract a scalar value from a named surface field. | [src](../../../core/services/rule_engine.py#L160) |
| function | `surface_has` | `(signals, surface)` | Check if a surface exists and has no error. | [src](../../../core/services/rule_engine.py#L170) |
| function | `get_engine` | `()` | — | [src](../../../core/services/rule_engine.py#L185) |
| function | `_load_default_rules` | `(engine)` | Import and register all default rule definitions. | [src](../../../core/services/rule_engine.py#L193) |
| function | `reset_engine` | `()` | Reset the engine (useful for testing or hot-reload). | [src](../../../core/services/rule_engine.py#L201) |
| function | `evaluate_rules` | `(signals)` | Convenience: get engine, evaluate, return result. | [src](../../../core/services/rule_engine.py#L207) |
| function | `get_all_rules` | `()` | Return all registered rules as serializable dicts (for tools). | [src](../../../core/services/rule_engine.py#L212) |
| function | `build_rule_engine_surface` | `()` | — | [src](../../../core/services/rule_engine.py#L224) |
| function | `_emit_rule_fired_event` | `(rule_name, urgency)` | — | [src](../../../core/services/rule_engine.py#L239) |

## `core/services/run_autonomy_context.py`
_Er DEN HER koersel uovervaaget? — run-scopet, ikke gaettet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `set_autonomous` | `(vaerdi)` | Markér koerslen. Returnerer token'et saa kalderen kan nulstille. | [src](../../../core/services/run_autonomy_context.py#L36) |
| function | `reset_autonomous` | `(token)` | — | [src](../../../core/services/run_autonomy_context.py#L41) |
| function | `is_autonomous` | `()` | Kaster aldrig. Ved vi det ikke, er svaret NEJ — og saa opfoerer alt sig | [src](../../../core/services/run_autonomy_context.py#L57) |
| function | `set_autonomous_budget` | `(*, max_tool_calls=…, max_seconds=…)` | — | [src](../../../core/services/run_autonomy_context.py#L81) |
| function | `consume_autonomous_tool_budget` | `()` | Reserve one tool call, or refuse it after the deadline/ceiling. | [src](../../../core/services/run_autonomy_context.py#L90) |
| function | `autonomous_budget_state` | `()` | — | [src](../../../core/services/run_autonomy_context.py#L105) |
| function | `set_user_present` | `(vaerdi)` | Markér om der er et menneske i den anden ende. Returnerer token'et. | [src](../../../core/services/run_autonomy_context.py#L131) |
| function | `reset_user_present` | `(token)` | — | [src](../../../core/services/run_autonomy_context.py#L136) |
| function | `user_present` | `()` | Er der et menneske i den anden ende af DENNE kørsel? Kaster aldrig. | [src](../../../core/services/run_autonomy_context.py#L143) |
| function | `set_run_identity` | `(run_id, origin=…)` | — | [src](../../../core/services/run_autonomy_context.py#L176) |
| function | `run_identity_scope` | `(run_id, origin=…)` | Bind one run while work is executed, then restore the caller's identity. | [src](../../../core/services/run_autonomy_context.py#L182) |
| function | `current_run_id` | `()` | "" naar ingen koersel har sat det. Kaster aldrig. | [src](../../../core/services/run_autonomy_context.py#L193) |
| function | `set_round_key` | `(round_key)` | — | [src](../../../core/services/run_autonomy_context.py#L210) |
| function | `reset_round_key` | `(token)` | — | [src](../../../core/services/run_autonomy_context.py#L214) |
| function | `current_round_key` | `()` | Rundens budget-nøgle, eller "" når kaldet ikke står i en runde. | [src](../../../core/services/run_autonomy_context.py#L218) |
| function | `current_origin` | `()` | "" for en almindelig brugertur, eller naar vi ikke ved det. | [src](../../../core/services/run_autonomy_context.py#L226) |

## `core/services/run_closure_gate.py`
_Run-closure gate — fang tomme replies og unstaged changes efter agentic runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_git_porcelain_status` | `(*, cwd=…)` | Return the set of path-strings reported by ``git status --porcelain``. | [src](../../../core/services/run_closure_gate.py#L68) |
| function | `_git_dirty_content_hashes` | `(*, cwd=…)` | Return {path: content_hash} for every file currently dirty in working tree. | [src](../../../core/services/run_closure_gate.py#L87) |
| function | `_record_pre_run_state` | `(run_id)` | — | [src](../../../core/services/run_closure_gate.py#L166) |
| function | `_pop_pre_run_state` | `(run_id)` | Return pre-run snapshot, or ``None`` if no snapshot was recorded. | [src](../../../core/services/run_closure_gate.py#L175) |
| function | `_set_current_run` | `(run_id)` | — | [src](../../../core/services/run_closure_gate.py#L204) |
| function | `_get_current_run` | `()` | — | [src](../../../core/services/run_closure_gate.py#L210) |
| function | `_set_current_origin` | `(origin)` | — | [src](../../../core/services/run_closure_gate.py#L218) |
| function | `aktuel_origin` | `()` | Hvad startede den koersel der er i gang? "" naar vi ikke ved det. | [src](../../../core/services/run_closure_gate.py#L224) |
| function | `_record_tool_call` | `(run_id, tool_name)` | — | [src](../../../core/services/run_closure_gate.py#L235) |
| function | `_pop_tool_calls` | `(run_id)` | — | [src](../../../core/services/run_closure_gate.py#L249) |
| function | `_summarize_unstaged` | `(diff, limit=…)` | Build a structured summary of new unstaged/untracked paths. | [src](../../../core/services/run_closure_gate.py#L257) |
| function | `_is_auto_commit_excluded` | `(path)` | True hvis en path er et arbejdsartefakt der aldrig skal committes. | [src](../../../core/services/run_closure_gate.py#L294) |
| function | `_git_staged_paths` | `(*, cwd=…)` | Return paths currently staged in the index. | [src](../../../core/services/run_closure_gate.py#L302) |
| function | `_er_docs_drift_fejl` | `(stderr)` | Nægtede commit'en fordi de genererede docs er forældede? | [src](../../../core/services/run_closure_gate.py#L338) |
| function | `_dirty_generated_docs` | `()` | De genererede docs der lige nu afviger fra HEAD. | [src](../../../core/services/run_closure_gate.py#L348) |
| function | `_regenerer_genererede_docs` | `()` | Kør doc-generatorerne og returnér de output-paths de ændrede. | [src](../../../core/services/run_closure_gate.py#L371) |
| function | `_commit_paths` | `(paths, *, run_id, session_id, focus)` | Stage og commit de givne paths. | [src](../../../core/services/run_closure_gate.py#L390) |
| function | `_try_auto_commit` | `(touched_paths, *, run_id, session_id, focus)` | Commit filer rørt under et autonomt run. Return short-hash eller None. | [src](../../../core/services/run_closure_gate.py#L426) |
| function | `_registrer_i_indbakken` | `(*, kildetype, kilde_id, beskrivelse, run_id=…, session_id=…, kilde_ejer=…)` | Læg gatens besked i INDBAKKEN i stedet for at sende den til Discord. | [src](../../../core/services/run_closure_gate.py#L570) |
| function | `_on_run_completed` | `(payload)` | Handle a runtime.autonomous_run_completed event. | [src](../../../core/services/run_closure_gate.py#L623) |
| function | `_on_run_started` | `(payload)` | Handle runtime.autonomous_run_started — snapshot git state. | [src](../../../core/services/run_closure_gate.py#L982) |
| function | `_on_tool_used` | `(payload)` | Track tool calls so we can detect silent runs. | [src](../../../core/services/run_closure_gate.py#L997) |
| function | `_listener_loop` | `(q)` | — | [src](../../../core/services/run_closure_gate.py#L1013) |
| function | `start_run_closure_gate` | `()` | Start the eventbus subscriber thread. Safe to call multiple times. | [src](../../../core/services/run_closure_gate.py#L1041) |
| function | `stop_run_closure_gate` | `()` | — | [src](../../../core/services/run_closure_gate.py#L1066) |

## `core/services/run_event_log.py`
_In-memory, append-only, offset-indekseret event-log PR. RUN._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_terminal_frame` | `(frame)` | Er denne SSE-frame en TERMINAL-frame (message_stop)? Klienterne forlader kun | [src](../../../core/services/run_event_log.py#L37) |
| function | `_is_ephemeral_frame` | `(frame)` | ping/retry-frames er KEEPALIVE-støj på den direkte stream — de er irrelevante | [src](../../../core/services/run_event_log.py#L44) |
| function | `unpersisted_release` | `(identities)` | (run_id, session_id) hvis et af id'erne har et ikke-gemt release. | [src](../../../core/services/run_event_log.py#L76) |
| function | `_flush_releases` | `(st)` | Gem og udsend tilbageholdte releases i rækkefølge. Kaldes UNDER _lock. | [src](../../../core/services/run_event_log.py#L84) |
| function | `_hold_release` | `(rid, st, frame)` | Fail closed: husk releaset og sæt en varig markør. Kaldes UNDER _lock. | [src](../../../core/services/run_event_log.py#L103) |
| class | `_DurableReplayFrame` | `` | Exact frame loaded from the strict restart journal, with local evidence. | [src](../../../core/services/run_event_log.py#L121) |
| method | `_DurableReplayFrame.__new__` | `(cls, value, run_id)` | — | [src](../../../core/services/run_event_log.py#L124) |
| function | `is_durable_surface_frame` | `(value, run_id)` | Whether ``value`` was loaded as an exact release from durable replay. | [src](../../../core/services/run_event_log.py#L131) |
| function | `_durable_snapshot` | `(run_id)` | — | [src](../../../core/services/run_event_log.py#L141) |
| function | `_journal_identity` | `(run_id)` | Find the existing in-flight record for a relay wrapper. | [src](../../../core/services/run_event_log.py#L151) |
| function | `_surface_release_payload` | `(frame, run_id)` | Return a currently proven release payload; malformed/foreign is unknown. | [src](../../../core/services/run_event_log.py#L166) |
| function | `_persist_replay_frame` | `(run_id, session_id, frame_index, frame, *, terminal, release_complete=…)` | — | [src](../../../core/services/run_event_log.py#L194) |
| function | `synthetic_terminal_frame` | `(run_id=…, session_id=…, reason=…)` | H1/G6: byg en syntetisk terminal-SSE-frame til en subscriber der GIVER OP uden | [src](../../../core/services/run_event_log.py#L218) |
| function | `create` | `(run_id, session_id, surface=…)` | — | [src](../../../core/services/run_event_log.py#L254) |
| function | `_hent` | `(run_id)` | Loggens tilstand for et id — log-id'et selv eller et alias. Kaldes UNDER _lock. | [src](../../../core/services/run_event_log.py#L293) |
| function | `alias` | `(extern_id, log_id)` | Lad `extern_id` (runnets eget id) pege paa loggen `log_id`. | [src](../../../core/services/run_event_log.py#L302) |
| function | `log_run_id` | `(run_id, *, session_id=…)` | Log-id'et for et klient-id — eller None når bindingen ikke kan bevises. | [src](../../../core/services/run_event_log.py#L314) |
| function | `klient_run_id` | `(run_id)` | Det id KLIENTEN kender for dette run — aliaset hvis der findes et. | [src](../../../core/services/run_event_log.py#L356) |
| function | `run_id_fra_ramme` | `(frame)` | run_id fra en system_event(kind=run)-ramme, ellers None. Kaster aldrig. | [src](../../../core/services/run_event_log.py#L370) |
| function | `ramme_ejerskab` | `(kandidat, vores_log_id)` | Hvem ejer dette run-id: os, en anden — eller kan det ikke afgoeres? | [src](../../../core/services/run_event_log.py#L391) |
| function | `append` | `(run_id, frame)` | — | [src](../../../core/services/run_event_log.py#L435) |
| function | `terminal_pending` | `(run_id)` | True mens en release- eller terminalframe ikke er gemt. | [src](../../../core/services/run_event_log.py#L509) |
| function | `retry_terminal` | `(run_id)` | Prøv at gemme og udsende det tilbageholdte. Idempotent. | [src](../../../core/services/run_event_log.py#L516) |
| function | `wait_for_terminal_commit` | `(run_id)` | Bloker producenten, til den tilbageholdte terminal er gemt. | [src](../../../core/services/run_event_log.py#L526) |
| function | `_emit_cap_nerve` | `(run_id)` | Observe (cluster='stream', nerve='relay_frame_cap') at ring-vinduet begyndte | [src](../../../core/services/run_event_log.py#L542) |
| function | `touch_liveness` | `(run_id)` | Opdatér et runs liveness (last_append_at) UDEN at persistere en frame. | [src](../../../core/services/run_event_log.py#L557) |
| function | `mark_done` | `(run_id)` | Luk loggen. False (og intet ændres) mens terminalen ikke er gemt. | [src](../../../core/services/run_event_log.py#L572) |
| function | `gap_frame` | `(resume_idx)` | Gap-markoeren MED den globale position rammerne efter den starter ved. | [src](../../../core/services/run_event_log.py#L595) |
| function | `er_gap_frame` | `(frame)` | Er rammen en gap-markoer (med eller uden position)? | [src](../../../core/services/run_event_log.py#L611) |
| function | `read` | `(run_id, from_idx)` | Bagudkompatibel læser (globalt from_idx). For ikke-rullede runs (base=0) | [src](../../../core/services/run_event_log.py#L616) |
| function | `read_from` | `(run_id, from_idx)` | Ring-bevidst læser: returnerer (frames, done, next_idx) hvor next_idx er det | [src](../../../core/services/run_event_log.py#L628) |
| function | `register_interactive_post` | `(run_id, key)` | Identify a normal chat POST in the existing single-flight registry. | [src](../../../core/services/run_event_log.py#L665) |
| function | `interactive_post_key` | `(session_id)` | Identify an open interactive producer, including pending terminal commits. | [src](../../../core/services/run_event_log.py#L673) |
| function | `active_run_for_session` | `(session_id)` | — | [src](../../../core/services/run_event_log.py#L682) |
| function | `is_live` | `(run_id)` | — | [src](../../../core/services/run_event_log.py#L693) |
| function | `is_open` | `(run_id)` | True while the detached producer still owns an unfinished run. | [src](../../../core/services/run_event_log.py#L704) |
| function | `last_activity_at` | `(run_id)` | Seneste livstegn (monotonic) for et run — eller None hvis loggen ikke kender det. | [src](../../../core/services/run_event_log.py#L716) |
| function | `live_run_ids` | `()` | — | [src](../../../core/services/run_event_log.py#L735) |
| function | `hale` | `(run_id, n=…)` | De seneste `n` frames for et run (tom liste hvis ukendt). Til | [src](../../../core/services/run_event_log.py#L747) |
| function | `aabne_run_ids` | `(max_alder_s=…)` | Runs der stadig er ÅBNE (ikke markeret færdige), og yngre end | [src](../../../core/services/run_event_log.py#L755) |
| function | `set_surface` | `(run_id, surface)` | Notér hvilken flade turen blev skrevet fra. Tom streng roerer intet. | [src](../../../core/services/run_event_log.py#L771) |
| function | `surface_for_run` | `(run_id)` | Fladen turen blev skrevet fra, eller "" naar den ikke er kendt. | [src](../../../core/services/run_event_log.py#L787) |
| function | `session_for_run` | `(run_id)` | — | [src](../../../core/services/run_event_log.py#L794) |
| function | `prune` | `()` | Behold alle ikke-done runs + de seneste _KEEP_DONE_PER_SESSION done-runs | [src](../../../core/services/run_event_log.py#L803) |
| function | `subscriber_opened` | `(run_id)` | — | [src](../../../core/services/run_event_log.py#L825) |
| function | `subscriber_closed` | `(run_id)` | — | [src](../../../core/services/run_event_log.py#L832) |
| function | `mark_consumed` | `(run_id)` | En subscriber yieldede message_stop -> nogen saa runnet til ende. | [src](../../../core/services/run_event_log.py#L839) |
| function | `was_consumed_or_active` | `(run_id)` | True hvis en levende subscriber saa/ser runnet til ende -> undertryk push. | [src](../../../core/services/run_event_log.py#L847) |
| function | `claim_or_create` | `(session_id, stale_cap_s=…, *, exclude=…)` | Atomisk find-eller-opret pr. session — under én laas, saa samtidige POSTs | [src](../../../core/services/run_event_log.py#L856) |

## `core/services/run_finding_accounting.py`
_Structured end-of-run findings and a conservative admission fallback._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_key` | `(kind, path, behavior)` | — | [src](../../../core/services/run_finding_accounting.py#L27) |
| function | `_ledger` | `()` | — | [src](../../../core/services/run_finding_accounting.py#L32) |
| function | `_afvisning` | `(fejl)` | En valideringsfejl HER er sket før nogen skrivning — sig det til rutine-ledgeren. | [src](../../../core/services/run_finding_accounting.py#L37) |
| function | `record_finding` | `(*, kind, disposition, path, behavior, evidence, title, next_step=…, reason=…, run_id=…, session_id=…, finding_key=…, existing_side_task_id=…, autonomy_mode=…, max_minutes=…, max_tool_calls=…, not_before=…)` | Account for one concrete finding; only deferred gaps create tasks. | [src](../../../core/services/run_finding_accounting.py#L49) |
| function | `audit_final_response` | `(*, run_id, session_id, text)` | Catch only explicit self-admissions with one identifiable code file. | [src](../../../core/services/run_finding_accounting.py#L115) |

## `core/services/run_follow.py`
_Follow-stream for runs → klienter kan token-streame dem live + liveness-kilde._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `begin_follow` | `(session_id, run_id=…)` | Nulstil buffer for en NY run i sessionen (catch-up starter forfra). | [src](../../../core/services/run_follow.py#L39) |
| function | `publish_follow_frame` | `(session_id, frame)` | Append en v2-SSE-frame til sessionens buffer (kaldt fra run-tråden). | [src](../../../core/services/run_follow.py#L54) |
| function | `end_follow` | `(session_id)` | Markér sessionens follow-stream som færdig → pollende endpoint stopper | [src](../../../core/services/run_follow.py#L73) |
| function | `_snapshot` | `(session_id, from_idx)` | Returnér (nye frames fra from_idx, done). | [src](../../../core/services/run_follow.py#L85) |
| function | `snapshot_from` | `(session_id, from_idx)` | Ring-aware snapshot with a monotonic global continuation offset. | [src](../../../core/services/run_follow.py#L91) |
| function | `has_active_follow` | `(session_id)` | True hvis der findes en (ikke-afsluttet) follow-buffer for sessionen. | [src](../../../core/services/run_follow.py#L108) |
| function | `session_is_live` | `(session_id, max_idle_s=…)` | Autoritativ: kører der et run i denne session LIGE NU? (ikke done OG | [src](../../../core/services/run_follow.py#L115) |
| function | `live_sessions` | `(max_idle_s=…)` | Alle sessioner med et run der aktivt streamer lige nu (desktop-prikker + | [src](../../../core/services/run_follow.py#L126) |

## `core/services/run_guard.py`
_Én fælles vagt: kører der et run i denne session lige nu?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `levende_run_i_session` | `(session_id)` | Run-id på et LEVENDE run i sessionen — cross-proces. "" hvis ingen. | [src](../../../core/services/run_guard.py#L56) |
| function | `blokeringsgrund` | `(origin, session_id)` | Årsag hvis et nyt BAGGRUNDS-run ikke må starte her. "" = fri bane. | [src](../../../core/services/run_guard.py#L89) |
| function | `parker_forpligtelse` | `(*, origin, session_id, beskrivelse, kilde_id=…)` | Læg en AFVIST forpligtelse i indbakken i stedet for at tabe den. | [src](../../../core/services/run_guard.py#L109) |

## `core/services/run_message_provenance.py`
_Name the source of model input without changing the user's stored text._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `current_run_source_notice` | `()` | Explicit system-level provenance for a scheduled model turn. | [src](../../../core/services/run_message_provenance.py#L7) |
| function | `current_message_for_model` | `(message)` | A scheduled task uses a request slot, but it did not come from the user now. | [src](../../../core/services/run_message_provenance.py#L19) |

## `core/services/run_owner_proof.py`
_One strict run-to-owner proof for private reads and derived deletion._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_has_columns` | `(conn, table, required)` | — | [src](../../../core/services/run_owner_proof.py#L5) |
| function | `_sources` | `(conn)` | — | [src](../../../core/services/run_owner_proof.py#L10) |
| function | `_links` | `(tables, *, candidate=…)` | — | [src](../../../core/services/run_owner_proof.py#L17) |
| function | `prompt_owner_predicate` | `(conn)` | Check one candidate from outer alias r, in the same SQLite snapshot. | [src](../../../core/services/run_owner_proof.py#L28) |
| function | `proven_owner_runs_sql` | `(conn)` | Return a run-id subquery using ``:owner``; unknown/conflicting runs fail closed. | [src](../../../core/services/run_owner_proof.py#L56) |

## `core/services/run_stream_locator.py`
_Locate replayable run streams across API/runtime process boundaries._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RunStreamLocation` | `` | — | [src](../../../core/services/run_stream_locator.py#L14) |
| function | `_role` | `(value)` | — | [src](../../../core/services/run_stream_locator.py#L23) |
| function | `_local_role` | `()` | — | [src](../../../core/services/run_stream_locator.py#L28) |
| function | `_unknown` | `(run_id)` | — | [src](../../../core/services/run_stream_locator.py#L37) |
| function | `_from_record` | `(run_id, record)` | — | [src](../../../core/services/run_stream_locator.py#L48) |
| function | `locate_run` | `(run_id)` | Resolve one stable run ID without mutating either authority. | [src](../../../core/services/run_stream_locator.py#L70) |
| function | `active_locations` | `(max_idle_s=…)` | All currently running streams, de-duplicated by stable run ID. | [src](../../../core/services/run_stream_locator.py#L95) |
| function | `live_run_for_session` | `(session_id)` | Newest authoritative live stream for a session, if one exists. | [src](../../../core/services/run_stream_locator.py#L119) |

## `core/services/run_stream_proxy.py`
_Local replay and authenticated cross-process proxying for run streams._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `stream_error` | `(status, code, retry_after=…, *, run_id=…)` | — | [src](../../../core/services/run_stream_proxy.py#L19) |
| function | `local_frame_generator` | `(run_id, from_idx)` | Replay and follow one process-local authoritative frame log. | [src](../../../core/services/run_stream_proxy.py#L34) |
| function | `proxy_owner_stream` | `(location, from_idx, *, render_scope=…, client_catalog=…, authorization=…)` | Open the owner process before committing a public 200 response. | [src](../../../core/services/run_stream_proxy.py#L90) |

## `core/services/run_stream_replay_store.py`
_Bounded terminal surface frames stored in the existing run journal._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `record_frame` | `(identity, *, replay_run_id, session_id, frame_index, frame, terminal=…, release_complete=…)` | Persist one release/terminal frame; false means no durable success. | [src](../../../core/services/run_stream_replay_store.py#L10) |
| function | `mark_release_missing` | `(identity, *, replay_run_id, session_id)` | Varig markør: et release mangler, så opgaven må ikke blive «completed». | [src](../../../core/services/run_stream_replay_store.py#L90) |
| function | `flag_release_missing` | `(rec, replay_run_id, session_id)` | Sæt markøren på en post (inde i journalens ``_mutate``). | [src](../../../core/services/run_stream_replay_store.py#L104) |
| function | `commit_orphaned_terminals` | `()` | Genstarts-retry: færdige runs hvis producent døde før terminalen blev gemt. | [src](../../../core/services/run_stream_replay_store.py#L116) |
| function | `load` | `(replay_run_id)` | Load a complete terminal replay, or ``None`` for partial/invalid state. | [src](../../../core/services/run_stream_replay_store.py#L149) |

## `core/services/run_trailing.py`
_Beskeder der hoerer EFTER historikken i en agentisk tur._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `runtime_instruction_message` | `(text)` | A model-facing runtime instruction with explicit non-user provenance. | [src](../../../core/services/run_trailing.py#L98) |
| class | `RundeHale` | `` | Turens hale. Ikke en liste, fordi de tre slags har hver sin levetid. | [src](../../../core/services/run_trailing.py#L103) |
| method | `RundeHale.__init__` | `(self)` | — | [src](../../../core/services/run_trailing.py#L108) |
| method | `RundeHale.tilfoej_vedvarende` | `(self, indhold, *, rolle=…, art=…)` | En besked der gaelder resten af turen. Tom tekst ignoreres — | [src](../../../core/services/run_trailing.py#L114) |
| method | `RundeHale.opdater_vedvarende` | `(self, noegle, *, nyt_indhold=…, aktuel_status=…, rolle=…, art=…)` | Hold én vedvarende blok pr. kilde og opdatér den mellem runder. | [src](../../../core/services/run_trailing.py#L126) |
| method | `RundeHale.fjern_vedvarende` | `(self, noegle)` | Fjern én vedvarende blok. Returnerer om den fandtes. | [src](../../../core/services/run_trailing.py#L165) |
| method | `RundeHale.stempl_vedvarende_alder` | `(self, noegle, *, runde)` | Lad en vedvarende blok baere sin egen alder (11/11-2026). | [src](../../../core/services/run_trailing.py#L184) |
| method | `RundeHale.tilfoej_naeste` | `(self, indhold, *, rolle=…, art=…)` | En besked der gaelder KUN den naeste runde. | [src](../../../core/services/run_trailing.py#L228) |
| method | `RundeHale.tilfoej_runde` | `(self, indhold, *, rolle=…, art=…)` | En besked der kun gaelder DENNE runde. | [src](../../../core/services/run_trailing.py#L249) |
| method | `RundeHale.ny_runde` | `(self)` | Ryd runde-beskederne; de vedvarende bliver, og de naeste rykker ind. | [src](../../../core/services/run_trailing.py#L265) |
| method | `RundeHale.som_liste` | `(self)` | Halen i afsendelses-raekkefoelge: vedvarende foerst, saa rundens. | [src](../../../core/services/run_trailing.py#L277) |
| method | `RundeHale.antal_vedvarende` | `(self)` | — | [src](../../../core/services/run_trailing.py#L287) |
| method | `RundeHale.antal_naeste` | `(self)` | — | [src](../../../core/services/run_trailing.py#L291) |
| method | `RundeHale.raadgivning_i_runden` | `(self)` | Hvor mange noter i den sendte hale der er raadgivning, ikke krav. | [src](../../../core/services/run_trailing.py#L295) |
| method | `RundeHale.__len__` | `(self)` | — | [src](../../../core/services/run_trailing.py#L306) |
| method | `RundeHale.telemetri` | `(self)` | Kompakt billede af halen, praecis som den sendes i denne runde. | [src](../../../core/services/run_trailing.py#L309) |

## `core/services/runtime_action_executor.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_classify_action_risk` | `(action)` | Classify runtime action risk for emotional gating. | [src](../../../core/services/runtime_action_executor.py#L72) |
| class | `RuntimeExecutionResult` | `` | — | [src](../../../core/services/runtime_action_executor.py#L87) |
| function | `_publish_gate_event` | `(*, input_action, gated_action, gate_reason, snapshot, risk)` | Emit emotional gate decision to eventbus for telemetry. | [src](../../../core/services/runtime_action_executor.py#L96) |
| function | `_feeling_for_reason` | `(reason)` | Oversæt emotional-controls' reason til det feeling-navn veto_events bærer. | [src](../../../core/services/runtime_action_executor.py#L130) |
| function | `_log_gate_block` | `(*, action, feeling, reason)` | Skriv blokeringen til veto_events — uden rækken findes intet event_id. | [src](../../../core/services/runtime_action_executor.py#L135) |
| function | `_gate_overstyret` | `(action, feeling)` | Er der en armeret one-shot for (action, feeling)? Forbruger den i så fald. | [src](../../../core/services/runtime_action_executor.py#L154) |
| class | `RegistryPolicyGateDecision` | `` | — | [src](../../../core/services/runtime_action_executor.py#L177) |
| function | `_resolve_visible_active` | `(payload, *, explicit=…)` | Afgør om den synlige lane er aktiv (eksplicit, payload eller runtime-state). | [src](../../../core/services/runtime_action_executor.py#L184) |
| function | `_resolve_idle_state` | `(payload, *, visible_active, explicit=…)` | Afgør om runtime er idle (eksplicit, payload/visible_state eller ``not visible_active``). | [src](../../../core/services/runtime_action_executor.py#L227) |
| function | `_count_recent_action_executions` | `(action_id, *, minutes=…)` | — | [src](../../../core/services/runtime_action_executor.py#L253) |
| function | `_callable_workspace_capability_ids` | `()` | — | [src](../../../core/services/runtime_action_executor.py#L265) |
| function | `evaluate_runtime_action_policy_gate` | `(action_spec, *, payload=…, visible_active=…, idle=…)` | Evaluer registry-politikken for ``action_spec`` FØR dispatch. | [src](../../../core/services/runtime_action_executor.py#L277) |
| function | `_log_registry_gate_block` | `(*, action, decision)` | Skriv registry-politik-blokeringen til veto_events så den efterlader spor i ledgeren. | [src](../../../core/services/runtime_action_executor.py#L373) |
| function | `_publish_registry_gate_event` | `(*, action, decision)` | Emit registry policy gate block to eventbus for telemetry. | [src](../../../core/services/runtime_action_executor.py#L400) |
| function | `execute_runtime_action` | `(*, action_id, payload)` | — | [src](../../../core/services/runtime_action_executor.py#L418) |
| function | `execute_refresh_memory_context` | `(payload)` | — | [src](../../../core/services/runtime_action_executor.py#L596) |
| function | `execute_follow_open_loop` | `(payload)` | — | [src](../../../core/services/runtime_action_executor.py#L612) |
| function | `execute_inspect_repo_context` | `(payload)` | — | [src](../../../core/services/runtime_action_executor.py#L660) |
| function | `execute_review_recent_conversations` | `(payload)` | — | [src](../../../core/services/runtime_action_executor.py#L721) |
| function | `execute_write_internal_work_note` | `(payload)` | — | [src](../../../core/services/runtime_action_executor.py#L733) |
| function | `execute_bounded_self_check` | `(payload)` | — | [src](../../../core/services/runtime_action_executor.py#L770) |
| function | `execute_propose_next_user_step` | `(payload)` | — | [src](../../../core/services/runtime_action_executor.py#L788) |
| function | `execute_promote_initiative_to_visible_lane` | `(payload)` | — | [src](../../../core/services/runtime_action_executor.py#L806) |
| function | `_publish_action_event` | `(result)` | — | [src](../../../core/services/runtime_action_executor.py#L840) |
| function | `_matching_loop_closure` | `(*, loop_id, canonical_key)` | — | [src](../../../core/services/runtime_action_executor.py#L854) |
| function | `_loop_domain_key` | `(*, loop_id, canonical_key)` | — | [src](../../../core/services/runtime_action_executor.py#L869) |
| function | `_repo_operation_from_focus` | `(focus)` | — | [src](../../../core/services/runtime_action_executor.py#L880) |
| function | `_repo_command_for_operation` | `(operation)` | — | [src](../../../core/services/runtime_action_executor.py#L893) |
| function | `_build_internal_work_note` | `(*, current_mode, emphasis)` | — | [src](../../../core/services/runtime_action_executor.py#L915) |

## `core/services/runtime_action_outcome_tracking.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `record_runtime_action_outcome` | `(*, action_id, mode, reason, score, payload, result, run_id=…, session_id=…)` | — | [src](../../../core/services/runtime_action_outcome_tracking.py#L13) |
| function | `build_runtime_action_outcome_surface` | `(*, limit=…)` | — | [src](../../../core/services/runtime_action_outcome_tracking.py#L58) |
| function | `recent_runtime_action_outcomes` | `(*, limit=…)` | — | [src](../../../core/services/runtime_action_outcome_tracking.py#L82) |
| function | `_persist_runtime_action_outcome` | `(outcome)` | — | [src](../../../core/services/runtime_action_outcome_tracking.py#L91) |
| function | `_persist_action_weight` | `(outcome)` | Skrive-vejen: udfaldet flytter vaegten (UPDATE, ikke INSERT). | [src](../../../core/services/runtime_action_outcome_tracking.py#L112) |
| function | `_persist_learning_signals` | `(outcome)` | — | [src](../../../core/services/runtime_action_outcome_tracking.py#L132) |
| function | `_completion_outcome_label` | `(status)` | — | [src](../../../core/services/runtime_action_outcome_tracking.py#L157) |
| function | `_consecutive_repetition_count` | `(items)` | — | [src](../../../core/services/runtime_action_outcome_tracking.py#L168) |

## `core/services/runtime_action_registry.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RuntimeActionSpec` | `` | — | [src](../../../core/services/runtime_action_registry.py#L12) |
| function | `list_runtime_action_specs` | `()` | — | [src](../../../core/services/runtime_action_registry.py#L109) |
| function | `get_runtime_action_spec` | `(action_id)` | — | [src](../../../core/services/runtime_action_registry.py#L113) |

## `core/services/runtime_awareness_signal_tracking.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_awareness_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L61) |
| function | `refresh_runtime_awareness_signal_statuses` | `()` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L85) |
| function | `build_runtime_awareness_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L114) |
| function | `_machine_available_signal` | `(*, heartbeat)` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L156) |
| function | `_extract_runtime_awareness_candidates` | `()` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L176) |
| function | `_visible_runtime_signal` | `(*, readiness)` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L221) |
| function | `_local_lane_signal` | `(*, local_lane)` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L286) |
| function | `_heartbeat_runtime_signal` | `(*, heartbeat, readiness)` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L327) |
| function | `_runtime_task_signal` | `()` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L354) |
| function | `_runtime_flow_signal` | `()` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L394) |
| function | `_runtime_hook_signal` | `()` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L434) |
| function | `_browser_body_signal` | `()` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L483) |
| function | `_layered_memory_signal` | `()` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L523) |
| function | `_persist_runtime_awareness_signals` | `(*, signals, session_id, run_id)` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L575) |
| function | `_latest_runtime_awareness_signal` | `(canonical_key)` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L654) |
| function | `_history_item_from_signal` | `(item)` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L661) |
| function | `_machine_state_summary` | `(*, constrained, active, recovered)` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L675) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/runtime_awareness_signal_tracking.py#L706) |

## `core/services/runtime_browser_body.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_browser_body` | `(*, profile_name=…, active_task_id=…, active_flow_id=…)` | — | [src](../../../core/services/runtime_browser_body.py#L12) |
| function | `record_tab_snapshot` | `(*, body_id, tab_id, url, title=…, status=…, summary=…, selected=…)` | — | [src](../../../core/services/runtime_browser_body.py#L50) |
| function | `get_browser_body` | `(body_id)` | — | [src](../../../core/services/runtime_browser_body.py#L90) |
| function | `list_browser_bodies` | `(limit=…)` | — | [src](../../../core/services/runtime_browser_body.py#L97) |
| function | `update_browser_body` | `(body_id, *, status=…, active_task_id=…, active_flow_id=…, focused_tab_id=…, tabs=…, last_url=…, last_title=…, summary=…)` | — | [src](../../../core/services/runtime_browser_body.py#L101) |
| function | `_find_browser_body_by_profile` | `(profile_name)` | — | [src](../../../core/services/runtime_browser_body.py#L139) |
| function | `_decode_browser_body` | `(body)` | — | [src](../../../core/services/runtime_browser_body.py#L146) |
| function | `set_browser_status` | `(status, *, url=…, title=…)` | Update the default browser body status — called from browser tool handlers. | [src](../../../core/services/runtime_browser_body.py#L156) |

## `core/services/runtime_cognitive_conductor.py`
_Cognitive conductor — Jarvis' bounded mental state assembler._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_classify_temporal_depth` | `(*, brain_count, open_loop_count, continuity_mode)` | Classify the dominant time horizon of the current mental state. | [src](../../../core/services/runtime_cognitive_conductor.py#L49) |
| function | `_select_mode` | `(*, visible_active, question_gate_active, approval_pending, brain_count, open_loop_count, liveness_state, contradiction_active, experiment_carry=…, cognitive_episode=…)` | Select the bounded mental mode from runtime state. | [src](../../../core/services/runtime_cognitive_conductor.py#L71) |
| function | `_select_salient_items` | `(*, brain_excerpts, open_loop_items, private_signal_items, inner_forces, gate_items, relation_items, world_model_items, remembered_fact_items, user_understanding_items, contradiction_items, meaning_items, metabolism_items, release_items, self_review_items, dream_items, experiment_carry=…)` | Select the most salient items across all sources. | [src](../../../core/services/runtime_cognitive_conductor.py#L130) |
| function | `_collect_private_signal_items` | `(*, tension_surface, private_state)` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L278) |
| function | `_select_affordances` | `(*, active_capabilities, gated_items, mode, contradiction_active)` | Build the current affordance map — what's possible, appropriate, or gated NOW. | [src](../../../core/services/runtime_cognitive_conductor.py#L324) |
| function | `build_cognitive_frame` | `(*, self_knowledge=…, heartbeat_state=…)` | Build the current bounded cognitive frame (short-TTL cached). | [src](../../../core/services/runtime_cognitive_conductor.py#L387) |
| function | `_build_cognitive_frame_uncached` | `(*, self_knowledge=…, heartbeat_state=…)` | Build the current bounded cognitive frame. | [src](../../../core/services/runtime_cognitive_conductor.py#L437) |
| function | `_build_frame_summary` | `(*, mode, salient, temporal, continuity_pressure, private_signal_pressure, brain_count, open_loop_count, experiment_carry=…)` | Build a compact one-line summary of the cognitive frame. | [src](../../../core/services/runtime_cognitive_conductor.py#L778) |
| function | `build_cognitive_frame_prompt_section` | `()` | Build a compact cognitive frame section for prompt inclusion. | [src](../../../core/services/runtime_cognitive_conductor.py#L809) |
| function | `_safe_brain_context` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L905) |
| function | `_safe_self_knowledge` | `(*, heartbeat_state=…)` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L913) |
| function | `_safe_open_loops` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L925) |
| function | `_safe_question_gates` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L933) |
| function | `_safe_initiative_tension` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L941) |
| function | `_safe_private_state` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L949) |
| function | `_safe_visible_status` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L957) |
| function | `_safe_experiential_support` | `()` | Read experiential carry-forward support surface. | [src](../../../core/services/runtime_cognitive_conductor.py#L965) |
| function | `_safe_liveness_snapshot` | `(*, heartbeat_state=…)` | Get a lightweight liveness snapshot without triggering full liveness build. | [src](../../../core/services/runtime_cognitive_conductor.py#L989) |
| function | `_safe_cognitive_core_experiments` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1018) |
| function | `_derive_cognitive_experiment_carry` | `(surface)` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1033) |
| function | `_safe_relation_state` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1132) |
| function | `_safe_cognitive_episode_surface` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1142) |
| function | `_safe_theory_of_mind_surface` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1150) |
| function | `_safe_learning_policy_surface` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1158) |
| function | `_safe_perception_surface` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1166) |
| function | `_safe_emotional_memory_surface` | `(*, context_features=…)` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1174) |
| function | `_extract_context_features_from_episode` | `(cognitive_episode)` | Pull retrieval-relevant fields from a cognitive_episode surface entry. | [src](../../../core/services/runtime_cognitive_conductor.py#L1188) |
| function | `_safe_relation_continuity` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1212) |
| function | `_safe_self_narrative_continuity` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1222) |
| function | `_safe_world_model` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1232) |
| function | `_safe_remembered_facts` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1242) |
| function | `_safe_user_understanding` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1252) |
| function | `_safe_executive_contradiction` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1262) |
| function | `_safe_meaning_significance` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1272) |
| function | `_safe_metabolism` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1282) |
| function | `_safe_release_markers` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1292) |
| function | `_safe_attachment_topology` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1302) |
| function | `_safe_loyalty_gradient` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1312) |
| function | `_safe_diary_synthesis` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1322) |
| function | `_safe_chronicle_consolidation` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1332) |
| function | `_safe_self_review` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1342) |
| function | `_safe_dream_family` | `()` | — | [src](../../../core/services/runtime_cognitive_conductor.py#L1397) |

## `core/services/runtime_decision_engine.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RuntimeDecisionInput` | `` | — | [src](../../../core/services/runtime_decision_engine.py#L13) |
| class | `RuntimeActionCandidate` | `` | — | [src](../../../core/services/runtime_decision_engine.py#L24) |
| class | `RuntimeDecision` | `` | — | [src](../../../core/services/runtime_decision_engine.py#L33) |
| function | `decide_next_action` | `(inputs)` | — | [src](../../../core/services/runtime_decision_engine.py#L42) |
| function | `build_action_candidates` | `(inputs)` | — | [src](../../../core/services/runtime_decision_engine.py#L47) |
| function | `choose_best_candidate` | `(candidates)` | — | [src](../../../core/services/runtime_decision_engine.py#L77) |
| function | `_open_loop_candidates` | `(inputs, *, visible_active)` | — | [src](../../../core/services/runtime_decision_engine.py#L98) |
| function | `_initiative_candidates` | `(inputs, *, visible_active)` | — | [src](../../../core/services/runtime_decision_engine.py#L142) |
| function | `_memory_candidates` | `(inputs, *, visible_active)` | — | [src](../../../core/services/runtime_decision_engine.py#L168) |
| function | `_reflection_candidates` | `(inputs, *, visible_active, approval_pending)` | — | [src](../../../core/services/runtime_decision_engine.py#L189) |
| function | `_looks_repo_focused` | `(loop)` | — | [src](../../../core/services/runtime_decision_engine.py#L237) |
| function | `_apply_feedback` | `(candidate, inputs)` | — | [src](../../../core/services/runtime_decision_engine.py#L248) |
| function | `_apply_persisted_weight` | `(candidate, *, score)` | Laese-vejen: den PERSISTEREDE vaegt konsulteres FOER valget traeffes. | [src](../../../core/services/runtime_decision_engine.py#L336) |
| function | `_matching_note_loop_synergy` | `(candidate, inputs)` | — | [src](../../../core/services/runtime_decision_engine.py#L389) |
| function | `_top_open_loop_title` | `(inputs)` | — | [src](../../../core/services/runtime_decision_engine.py#L408) |
| function | `_apply_semantic_feedback` | `(candidate, inputs, *, score, signal_stats)` | — | [src](../../../core/services/runtime_decision_engine.py#L416) |
| function | `_apply_persistent_learning` | `(candidate, runtime_learning_summary, *, score)` | — | [src](../../../core/services/runtime_decision_engine.py#L473) |
| function | `_signal_weight` | `(signal_stats, signal)` | — | [src](../../../core/services/runtime_decision_engine.py#L546) |
| function | `_candidate_is_repo_focused` | `(candidate)` | — | [src](../../../core/services/runtime_decision_engine.py#L551) |
| function | `_candidate_learning_domain` | `(candidate)` | — | [src](../../../core/services/runtime_decision_engine.py#L562) |

## `core/services/runtime_flows.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `create_flow` | `(*, task_id, current_step=…, step_state=…, plan=…, next_action=…)` | — | [src](../../../core/services/runtime_flows.py#L13) |
| function | `get_flow` | `(flow_id)` | — | [src](../../../core/services/runtime_flows.py#L41) |
| function | `list_flows` | `(*, status=…, task_id=…, limit=…)` | — | [src](../../../core/services/runtime_flows.py#L48) |
| function | `update_flow` | `(flow_id, *, status=…, current_step=…, step_state=…, plan=…, next_action=…, last_error=…, attempt_count=…)` | — | [src](../../../core/services/runtime_flows.py#L68) |
| function | `_decode_flow` | `(flow)` | — | [src](../../../core/services/runtime_flows.py#L103) |

## `core/services/runtime_guard.py`
_Vagt: rejs `jarvis-runtime` når den er død._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `laes_anon_bytes` | `(service=…)` | Læs `anon` fra service-cgroup'ens memory.stat — None hvis den ikke kan læses. | [src](../../../core/services/runtime_guard.py#L135) |
| function | `_registrér_memgenstart` | `(*, anon_bytes, health_after)` | Skriv den forebyggende genstart til Central, så den kan tælles over tid. | [src](../../../core/services/runtime_guard.py#L164) |
| function | `_aktiv_tur` | `()` | Run-id på en levende synlig tur, ``""`` hvis ingen, ``"?"`` hvis det ikke kan afgøres (så venter vi hellere). | [src](../../../core/services/runtime_guard.py#L181) |
| function | `_haandter_memtryk` | `(state)` | Forebyggende genstart når anon nærmer sig cgroup-loftet. | [src](../../../core/services/runtime_guard.py#L217) |
| function | `_nu` | `()` | — | [src](../../../core/services/runtime_guard.py#L305) |
| function | `_parse_int` | `(vaerdi)` | — | [src](../../../core/services/runtime_guard.py#L309) |
| function | `_parse_journal_ts` | `(raat)` | Konvertér journalctl's `__REALTIME_TIMESTAMP` (mikrosekunder) til ISO UTC. | [src](../../../core/services/runtime_guard.py#L321) |
| function | `probe_health` | `(port=…, timeout=…)` | Svarer runtime'ens `/health`? Netværksfejl betyder NEJ, ikke «ved det ikke». | [src](../../../core/services/runtime_guard.py#L332) |
| function | `systemd_tilstand` | `(service=…)` | `active`, `inactive`, `activating`, `deactivating` eller `unknown`. | [src](../../../core/services/runtime_guard.py#L348) |
| function | `laes_systemd_status` | `(service=…)` | Læs `Result`, `NRestarts`, `ExecMainStatus` (og `InvocationID`) fra systemd. | [src](../../../core/services/runtime_guard.py#L366) |
| function | `_er_systemd_oom_entry` | `(entry)` | — | [src](../../../core/services/runtime_guard.py#L425) |
| function | `laes_systemd_oom_journal` | `(service=…, *, siden_cursor=…, siden_sekunder=…)` | Læs systemd PID 1's egne livscyklus-linjer for enheden fra journalen. | [src](../../../core/services/runtime_guard.py#L440) |
| function | `_er_kernel_oom_linje` | `(linje)` | — | [src](../../../core/services/runtime_guard.py#L537) |
| function | `laes_kernel_oom_journal` | `(*, siden_sekunder=…)` | Læs kernens OOM-kill-linjer via `journalctl -k` (best-effort). | [src](../../../core/services/runtime_guard.py#L552) |
| function | `vurder_oom` | `(systemd_status, *, tidligere_n_restarts=…, systemd_journal=…, kernel_oom_linjer=…)` | Ren OOM-klassificering uden I/O — skelner `oom-kill` fra `success`/`signal`. | [src](../../../core/services/runtime_guard.py#L576) |
| function | `_format_status_del` | `(oom)` | Kort, maskinlæsbar statusdel til loglinjen — skelner `oom-kill` fra `success`/`signal`. | [src](../../../core/services/runtime_guard.py#L655) |
| function | `beslut` | `(aktiv, sund)` | Ren beslutningsfunktion — ingen I/O, så den kan testes uden systemd. | [src](../../../core/services/runtime_guard.py#L669) |
| function | `_laes_state` | `()` | — | [src](../../../core/services/runtime_guard.py#L695) |
| function | `_skriv_state` | `(state)` | — | [src](../../../core/services/runtime_guard.py#L702) |
| function | `_log` | `(linje)` | Skriv ALTID en linje — også ved «alt er fint». | [src](../../../core/services/runtime_guard.py#L712) |
| function | `_varsl` | `(besked, titel, *, state, noegle, tags=…)` | Send til Bjørns telefon — men ikke oftere end cooldown tillader. | [src](../../../core/services/runtime_guard.py#L726) |
| function | `_publicer_oom_event` | `(oom, *, service=…)` | Skriv `runtime.oom_kill_detected` til eventbussen og flush før oneshot afslutter. | [src](../../../core/services/runtime_guard.py#L760) |
| function | `_haandter_oom` | `(oom, *, state, tør_handle, service=…)` | Log, skriv event og varsl ved OOM-kill. Returnerer ``(event_skrevet, varslet)``. | [src](../../../core/services/runtime_guard.py#L791) |
| function | `_rejs` | `(handling, service=…)` | Kør systemctl. `sudo -n` fordi oneshot-servicen ikke må hænge på en prompt. | [src](../../../core/services/runtime_guard.py#L847) |
| function | `_rapportér_hængt_restart` | `(*, detected_at, recovered_at, health_after)` | Record an external guard restart after acting; never delay the restart itself. | [src](../../../core/services/runtime_guard.py#L863) |
| function | `tjek_og_rejs` | `(*, tør_handle=…)` | Én kørsel af vagten. Returnerer hvad den så og hvad den gjorde. | [src](../../../core/services/runtime_guard.py#L894) |
| function | `main` | `()` | Entry point for oneshot-servicen. Exit 0 uanset — en vagt må ikke crashe. | [src](../../../core/services/runtime_guard.py#L1102) |

## `core/services/runtime_hook_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `start_runtime_hook_runtime` | `()` | — | [src](../../../core/services/runtime_hook_runtime.py#L19) |
| function | `stop_runtime_hook_runtime` | `()` | — | [src](../../../core/services/runtime_hook_runtime.py#L36) |
| function | `_hook_runtime_loop` | `(*, subscriber)` | — | [src](../../../core/services/runtime_hook_runtime.py#L49) |

