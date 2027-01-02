# `core.services.visible_runs_sections` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/visible_runs_sections/__init__.py`
_visible_runs_sections — Boy Scout-udtrækninger fra visible_runs.py._

_(no top-level classes or functions)_

## `core/services/visible_runs_sections/approval_wait.py`
_Vent på brugerens godkendelse — uden at runnet dør imens._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kortets_levetid_s` | `()` | Kortets TTL — den ENESTE kilde til hvor længe et kort kan besvares. | [src](../../../core/services/visible_runs_sections/approval_wait.py#L76) |
| function | `register_live_approval` | `(approval_id, *, call_id, run_id, output_buffer)` | Attach same-process ephemeral output state to an approval wait. | [src](../../../core/services/visible_runs_sections/approval_wait.py#L96) |
| function | `unregister_live_approval` | `(approval_id)` | — | [src](../../../core/services/visible_runs_sections/approval_wait.py#L113) |
| function | `_live_approval` | `(approval_id)` | — | [src](../../../core/services/visible_runs_sections/approval_wait.py#L118) |
| function | `execute_approved_tool` | `(approval_id, tool, arguments, executor)` | Run an approved tool inside its original trace/output binding when local. | [src](../../../core/services/visible_runs_sections/approval_wait.py#L123) |
| function | `_drain_live_frames` | `(approval_id)` | — | [src](../../../core/services/visible_runs_sections/approval_wait.py#L145) |
| function | `wait_for_approval` | `(*, approval_id, tool_name, run_id, round_no, out, window_s=…, heartbeat_interval_s=…)` | Poll godkendelsestilstanden og yield keepalive imens. | [src](../../../core/services/visible_runs_sections/approval_wait.py#L169) |
| function | `_varsko_om_udloeb` | `(*, approval_id, tool_name, run_id, waited_s, outcome)` | Fortæl ejeren at et godkendelses-kort faldt på gulvet. Kaster aldrig. | [src](../../../core/services/visible_runs_sections/approval_wait.py#L303) |

## `core/services/visible_runs_sections/client_tool_delegation.py`
_Klient-tool-delegering — udskilt enhed (Boy Scout: holder visible_runs.py lille)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `begin_client_tool` | `(call_id, *, tool_name, arguments, run_id, session_id)` | Registrér en delegeret klient-tool som pending, før loopet emitterer tool_use. | [src](../../../core/services/visible_runs_sections/client_tool_delegation.py#L36) |
| function | `await_client_tool_result` | `(call_id, *, timeout_s=…)` | Blokér (poll) til klienten leverer resultatet, eller deadline rammes. | [src](../../../core/services/visible_runs_sections/client_tool_delegation.py#L56) |

## `core/services/visible_runs_sections/delivery_settlement.py`
_Cancel-prefix persistence and terminal delivery settlement for visible runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `persist_cancelled_prefix` | `(run, *, turn, outcome_state, cancel_reason, fallback_text=…, update_first_pass_trace=…)` | Persist already-streamed prefix + turn blocks on cancel before returning. | [src](../../../core/services/visible_runs_sections/delivery_settlement.py#L19) |
| function | `stream_terminal_delivery` | `(run, *, turn, outcome_state, controller, work_text, reason, base_messages=…, exchanges=…, tool_scope=…, provider=…, model=…, empty_fallback=…)` | Run ``complete_delivery`` and settle failure/cancel without replaying text. | [src](../../../core/services/visible_runs_sections/delivery_settlement.py#L78) |
| function | `book_run_cost_before_exit` | `(run, *, input_tokens, output_tokens, cache_hit_tokens, cache_miss_tokens)` | Bogfør et runs token-forbrug FØR en tidlig exit fra den agentiske gren. | [src](../../../core/services/visible_runs_sections/delivery_settlement.py#L177) |

## `core/services/visible_runs_sections/desk_timing.py`
_Mellemstatus på Desk uden at ændre valg af værktøjer, model eller runder._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `interactive_desk` | `(run)` | — | [src](../../../core/services/visible_runs_sections/desk_timing.py#L18) |
| function | `add_progress_note` | `(tail, progress, turn, run, *, pause, required)` | Bevar den eksisterende pause. Et tidligere vink er kun til en fri arbejdsrunde. | [src](../../../core/services/visible_runs_sections/desk_timing.py#L24) |
| function | `tool_heartbeat` | `(run_id, phase, extra, elapsed, beat)` | Den eksisterende puls er uafhængig af om Desk viser ventetiden. | [src](../../../core/services/visible_runs_sections/desk_timing.py#L39) |
| function | `wait_step` | `(run, round_key, elapsed, last, step)` | Et tidsstempel på arbejdslinjen. Ingen påstand om hvor langt opgaven er nået. | [src](../../../core/services/visible_runs_sections/desk_timing.py#L48) |

## `core/services/visible_runs_sections/detached_run.py`
_Detached (request-uafhængig) bruger-run → server-autoritativt via run_event_log._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_afregn_genoptaget_run` | `(task_id, inner_run_id, *, generation, wrapper_run_id=…)` | Close or retry the *same* task using the synchronous run journal. | [src](../../../core/services/visible_runs_sections/detached_run.py#L18) |
| function | `_hold_recovery_lease` | `(task_id, generation, owner, stop)` | Hold et langt levende run claimet, indtil det selv afregner opgaven. | [src](../../../core/services/visible_runs_sections/detached_run.py#L100) |
| function | `_foedselsvagt` | `(*, run_id, sid, task_id, generation, owner, birth, stop)` | Luk et run der blev ANONNCERET men aldrig født. | [src](../../../core/services/visible_runs_sections/detached_run.py#L190) |
| function | `start_user_run_detached` | `(*, message, original_message=…, session_id, approval_mode=…, thinking_mode=…, force_user_id=…, tool_scope=…, provider_override=…, model_override=…, eff_model=…, eff_provider=…, lane=…, run_id=…, local_tool_exec=…, research_mode=…, plan_mode=…, recovery_task_id=…, recovery_generation=…, recovery_attempt=…, surface=…, origin=…, consent_text=…)` | Start et server-autoritativt run. Returnerer run_id (klienten abonnerer | [src](../../../core/services/visible_runs_sections/detached_run.py#L262) |
| function | `_har_aktiv_recovery_forpligtelse` | `(run_id)` | Vil recovery-journalen stadig genoptage dette run? | [src](../../../core/services/visible_runs_sections/detached_run.py#L646) |
| function | `_runnet_er_afsluttet` | `(run_id)` | Er runnet faktisk afsluttet — ikke bare uden en aktiv stream? | [src](../../../core/services/visible_runs_sections/detached_run.py#L672) |
| class | `DeliveryRejected` | `` | Neither live steering nor the durable queue accepted a persisted message. | [src](../../../core/services/visible_runs_sections/detached_run.py#L711) |
| function | `start_or_attach_user_run` | `(*, message, session_id, nudge_enabled=…, reject_unaccepted=…, **kw)` | Single-flight pr. session for server-autoritative runs. | [src](../../../core/services/visible_runs_sections/detached_run.py#L715) |

## `core/services/visible_runs_sections/first_pass_action.py`
_One opportunity for native first-pass calls, one guarded recovery on a bare promise._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_eligible` | `(run)` | — | [src](../../../core/services/visible_runs_sections/first_pass_action.py#L31) |
| function | `action_context` | `(run, *, recovery=…)` | Only the live Desk pump or its one recovery can supply a runtime note. | [src](../../../core/services/visible_runs_sections/first_pass_action.py#L38) |
| function | `_matches` | `(provider, session_id, *, recovery)` | — | [src](../../../core/services/visible_runs_sections/first_pass_action.py#L48) |
| function | `initial_desk_run` | `(provider, session_id)` | Only the live first request, excluding replays and recovery attempts. | [src](../../../core/services/visible_runs_sections/first_pass_action.py#L55) |
| function | `recovering` | `(provider, session_id)` | — | [src](../../../core/services/visible_runs_sections/first_pass_action.py#L62) |
| function | `desk_first_pass_active` | `(session_id)` | True inside the bound interactive Desk pump or its single recovery. | [src](../../../core/services/visible_runs_sections/first_pass_action.py#L66) |
| function | `with_action_note` | `(messages, provider, session_id, tools)` | Keep the original user, replayed reasoning, stable prefix and tool definitions. | [src](../../../core/services/visible_runs_sections/first_pass_action.py#L72) |
| function | `_record_recovery` | `(run, result, attempt_id)` | The first answer keeps its own usage, even when recovery produced no calls. | [src](../../../core/services/visible_runs_sections/first_pass_action.py#L100) |
| function | `_retry` | `(run, tool_scope, controller, target)` | — | [src](../../../core/services/visible_runs_sections/first_pass_action.py#L113) |
| function | `resolve_first_action` | `(run, result, tool_scope, collected, controller, target=…)` | Forward heartbeats and append native calls only once, before normal approval. | [src](../../../core/services/visible_runs_sections/first_pass_action.py#L142) |

## `core/services/visible_runs_sections/prompt_scope.py`
_Read-only run targets for recovery and the three post-tool prompt paths._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `PromptTarget` | `` | An expected identity only. It cannot supply credentials, role or a tool session. | [src](../../../core/services/visible_runs_sections/prompt_scope.py#L18) |
| method | `PromptTarget.matches` | `(self, actor, sid, mode)` | — | [src](../../../core/services/visible_runs_sections/prompt_scope.py#L29) |
| function | `_live` | `(target, principal, latest)` | — | [src](../../../core/services/visible_runs_sections/prompt_scope.py#L42) |
| function | `capture_prompt_target` | `(run, tool_scope)` | Capture in the first pump, never by looking for the latest run in a session. | [src](../../../core/services/visible_runs_sections/prompt_scope.py#L51) |
| function | `_verified` | `(target, actor, sid, mode)` | — | [src](../../../core/services/visible_runs_sections/prompt_scope.py#L73) |
| function | `worker_scope` | `(target, actor, sid, mode)` | Bind run telemetry only. Never set session_id, role, device, workspace or trust. | [src](../../../core/services/visible_runs_sections/prompt_scope.py#L84) |
| function | `still_current` | `()` | Check again immediately before recovery dispatch and before handing calls back. | [src](../../../core/services/visible_runs_sections/prompt_scope.py#L97) |
| function | `recall_matches` | `(session, principal, latest)` | Revalidate each consumer and each shared copy, even with a populated session. | [src](../../../core/services/visible_runs_sections/prompt_scope.py#L104) |
| function | `_build_visible_input_with_scope` | `(tool_scope, *args, run_user_id=…, prompt_target=…, **kwargs)` | Set the normal tool scope only after checking for a conflicting incoming context. | [src](../../../core/services/visible_runs_sections/prompt_scope.py#L114) |

## `core/services/visible_runs_sections/recovery_context.py`
_Identity for a recovered stream, separate from interactive device authority._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `bind_recovery` | `(session_id, user_id, mode, local_exec)` | Bind the parent context of the stream, not just its first __anext__ task. | [src](../../../core/services/visible_runs_sections/recovery_context.py#L13) |
| function | `verified_recovery_reader` | `()` | Revalidate the same session for an owner-only cognitive read. | [src](../../../core/services/visible_runs_sections/recovery_context.py#L34) |

## `core/services/visible_runs_sections/round_prompt.py`
_Freeze one prompt per tool round. Retries reuse it unchanged._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_read_inbox` | `(actor, session_id)` | — | [src](../../../core/services/visible_runs_sections/round_prompt.py#L14) |
| function | `_inbox_slots` | `(messages)` | — | [src](../../../core/services/visible_runs_sections/round_prompt.py#L26) |
| function | `_refresh_inbox` | `(messages, run, slots)` | — | [src](../../../core/services/visible_runs_sections/round_prompt.py#L39) |
| function | `_read_guard` | `(run, target)` | — | [src](../../../core/services/visible_runs_sections/round_prompt.py#L65) |
| function | `_guarded_messages` | `(messages, run, target, *, round_number=…)` | Read fresh evidence only for the original Desk owner. Keep the tool-free base untouched. | [src](../../../core/services/visible_runs_sections/round_prompt.py#L79) |
| function | `_round_prompt` | `(base_messages, run, round_index, *, approval_snapshot=…, prompt_target=…)` | Guard the final snapshot after inbox refresh and lean selection, once per round. | [src](../../../core/services/visible_runs_sections/round_prompt.py#L114) |
| function | `_inbox_snapshot` | `(base_messages, run, round_index, approval_snapshot)` | Refresh the selected inbox once and measure the final round input. | [src](../../../core/services/visible_runs_sections/round_prompt.py#L120) |
| function | `_lean_snapshot` | `(base_messages, run, _agentic_round)` | — | [src](../../../core/services/visible_runs_sections/round_prompt.py#L146) |
| function | `observe_base_prefix` | `(run, base_messages)` | Record the static prefix without altering the follow-up input. | [src](../../../core/services/visible_runs_sections/round_prompt.py#L192) |

## `core/services/visible_runs_sections/round_tool_scope_log.py`
_Observe the actual tools of each visible tool round._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_log_round_tool_scope` | `(run_id, round_num, run_scope, tool_defs)` | Log hvilket tool-scope den agentiske runde FAKTISK koerte med. | [src](../../../core/services/visible_runs_sections/round_tool_scope_log.py#L10) |

## `core/services/visible_runs_sections/run_control_state.py`
_Visible-run control state — udskilt fra visible_runs.py (Boy Scout)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_visible_run_control_key` | `(run_id)` | — | [src](../../../core/services/visible_runs_sections/run_control_state.py#L33) |
| function | `_visible_run_approval_key` | `(approval_id)` | — | [src](../../../core/services/visible_runs_sections/run_control_state.py#L37) |
| function | `_set_visible_run_control` | `(run_id, payload)` | — | [src](../../../core/services/visible_runs_sections/run_control_state.py#L41) |
| function | `_get_visible_run_control` | `(run_id)` | — | [src](../../../core/services/visible_runs_sections/run_control_state.py#L45) |
| function | `_set_active_visible_run` | `(payload)` | — | [src](../../../core/services/visible_runs_sections/run_control_state.py#L50) |
| function | `_get_active_visible_run_state` | `()` | — | [src](../../../core/services/visible_runs_sections/run_control_state.py#L54) |
| function | `_turn_closed_key` | `(session_id)` | — | [src](../../../core/services/visible_runs_sections/run_control_state.py#L78) |
| function | `mark_turn_closed` | `(session_id, run_id=…)` | Kvittér at turen i denne session er HELT afsluttet. | [src](../../../core/services/visible_runs_sections/run_control_state.py#L82) |
| function | `turn_is_open` | `(session_id)` | Kører der stadig en tur i denne session? Spørger journalen, ikke et ur. | [src](../../../core/services/visible_runs_sections/run_control_state.py#L104) |
| function | `turn_closed_at` | `(session_id)` | Hvornår blev turen i denne session kvitteret HELT lukket? ``""`` = ukendt. | [src](../../../core/services/visible_runs_sections/run_control_state.py#L145) |
| function | `relay_owns_open_run` | `(run_id)` | Whether the detached relay still owns this run, independent of age. | [src](../../../core/services/visible_runs_sections/run_control_state.py#L164) |
| function | `touch_active_visible_run` | `(run_id)` | Heartbeat: opdatér last_activity_at i den DELTE active-run state (DB), | [src](../../../core/services/visible_runs_sections/run_control_state.py#L173) |
| function | `_visible_run_cancelled` | `(run_id)` | — | [src](../../../core/services/visible_runs_sections/run_control_state.py#L207) |
| function | `_mark_visible_run_cancelled` | `(run_id, *, cancelled=…)` | — | [src](../../../core/services/visible_runs_sections/run_control_state.py#L211) |
| function | `visible_steer_session` | `(run_id)` | — | [src](../../../core/services/visible_runs_sections/run_control_state.py#L220) |
| function | `append_visible_run_steer` | `(run_id, content, *, owner=…, idempotency_key=…, session_id=…)` | — | [src](../../../core/services/visible_runs_sections/run_control_state.py#L224) |
| function | `consume_visible_run_steers` | `(run_id)` | — | [src](../../../core/services/visible_runs_sections/run_control_state.py#L234) |
| function | `_set_visible_approval_state` | `(approval_id, payload)` | — | [src](../../../core/services/visible_runs_sections/run_control_state.py#L238) |
| function | `_get_visible_approval_state` | `(approval_id)` | — | [src](../../../core/services/visible_runs_sections/run_control_state.py#L242) |
| function | `_visible_run_client_tool_key` | `(call_id)` | — | [src](../../../core/services/visible_runs_sections/run_control_state.py#L250) |
| function | `_set_visible_client_tool_state` | `(call_id, payload)` | Sæt state for en delegeret klient-tool (cross-worker via DB). | [src](../../../core/services/visible_runs_sections/run_control_state.py#L254) |
| function | `_get_visible_client_tool_state` | `(call_id)` | — | [src](../../../core/services/visible_runs_sections/run_control_state.py#L259) |
| function | `resolve_visible_client_tool` | `(call_id, result_text)` | Klienten leverer resultatet af en delegeret tool. Flip pending → resolved | [src](../../../core/services/visible_runs_sections/run_control_state.py#L264) |

## `core/services/visible_runs_sections/run_finalization.py`
_Hvad der skal ske NÅR et visible run er slut — samlet ét sted._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `advance_tool_lifecycle` | `(session_id)` | Ryk tool-result cold_floor frem (spec 2026-07-16). Self-safe. | [src](../../../core/services/visible_runs_sections/run_finalization.py#L49) |
| function | `status_for_run` | `(run_id)` | Koerslens status, eller "" hvis den ikke findes. | [src](../../../core/services/visible_runs_sections/run_finalization.py#L74) |
| function | `svar_for_run` | `(run_id)` | Kørslens svar — den tekst assistenten skrev — eller "". | [src](../../../core/services/visible_runs_sections/run_finalization.py#L130) |
| function | `finalize_run` | `(session_id, *, status)` | Kaldes fra run-afslutningens finally — uanset hvordan runnet endte. | [src](../../../core/services/visible_runs_sections/run_finalization.py#L185) |
| function | `finalize_in_flight` | `(*, run_id, session_id, status, error=…)` | Resolve durable recovery state without erasing resumable work. | [src](../../../core/services/visible_runs_sections/run_finalization.py#L196) |
| function | `_ejer_og_titel` | `(session_id)` | (ejer, samtale-titel). | [src](../../../core/services/visible_runs_sections/run_finalization.py#L228) |

## `core/services/visible_runs_sections/run_liveness.py`
_Stuck-run liveness and cross-process activity checks for visible runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_stilhed_siden_aktivitet` | `(run_id, age_s)` | Sekunder siden runnet sidst rørte sig — eller alderen, hvis vi intet ved. | [src](../../../core/services/visible_runs_sections/run_liveness.py#L14) |
| function | `_stuck_run_dom` | `(*, age_s, stilhed_s, still_alive, relay_open, levende_ude)` | Skal den aktive kørsel ryddes? ``(bool, grund)``. | [src](../../../core/services/visible_runs_sections/run_liveness.py#L43) |
| function | `_lever_i_anden_proces` | `(run_id, session_id)` | Kører DETTE run stadig — set fra en proces der ikke ejer det? (27/10-2026) | [src](../../../core/services/visible_runs_sections/run_liveness.py#L70) |

## `core/services/visible_runs_sections/silent_progress.py`
_Vis kun optællinger i Desk. Modellens egne ord bliver på tekstkanalen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SilentProgress` | `` | Tæl reelle resultater én gang, uafhængigt af løkkens budget og promptens historik. | [src](../../../core/services/visible_runs_sections/silent_progress.py#L20) |
| method | `SilentProgress.observe` | `(self, text, results)` | — | [src](../../../core/services/visible_runs_sections/silent_progress.py#L29) |
| method | `SilentProgress.step` | `(self, round_number, step)` | — | [src](../../../core/services/visible_runs_sections/silent_progress.py#L39) |
| class | `PauseText` | `` | Vent på første synlige tegn i en statuspause. Bevar indrykning og metadata. | [src](../../../core/services/visible_runs_sections/silent_progress.py#L54) |
| method | `PauseText.feed` | `(self, event)` | — | [src](../../../core/services/visible_runs_sections/silent_progress.py#L60) |

## `core/services/visible_runs_sections/steer_queue.py`
_Atomic delivery of mid-run steers in the existing per-run control row._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SteerConflict` | `` | The same logical intervention already has a different payload. | [src](../../../core/services/visible_runs_sections/steer_queue.py#L14) |
| function | `_read` | `(conn, key)` | — | [src](../../../core/services/visible_runs_sections/steer_queue.py#L18) |
| function | `session_for` | `(key)` | Read the actual binding across processes. append rechecks it under lock. | [src](../../../core/services/visible_runs_sections/steer_queue.py#L28) |
| function | `_write` | `(conn, key, state)` | — | [src](../../../core/services/visible_runs_sections/steer_queue.py#L35) |
| function | `store_control` | `(key, payload)` | A heartbeat or lifecycle update may have read before append or drain. | [src](../../../core/services/visible_runs_sections/steer_queue.py#L44) |
| function | `append` | `(key, content, *, owner=…, attempt=…, session=…)` | — | [src](../../../core/services/visible_runs_sections/steer_queue.py#L75) |
| function | `_fresh` | `(state)` | — | [src](../../../core/services/visible_runs_sections/steer_queue.py#L109) |
| function | `consume` | `(key)` | — | [src](../../../core/services/visible_runs_sections/steer_queue.py#L113) |
| function | `poll` | `(key, *, session=…, expire=…)` | Drain or seal a timed-out question under the same lock as append. | [src](../../../core/services/visible_runs_sections/steer_queue.py#L118) |

## `core/services/visible_runs_sections/stream_observers.py`
_Stream-observabilitets-nerver — Boy Scout-udtrækning fra visible_runs.py._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `observe_persist_failed` | `(run, exc)` | H5 (spec §2/§4.5): persistering af assistant-beskeden fejlede MENS svaret | [src](../../../core/services/visible_runs_sections/stream_observers.py#L18) |
| function | `observe_streamed_text_recovered` | `(run, *, chars, source)` | DAG-ÉT DIVERGENS-NERVE (2026-06-30, Bjørn: provider-agnostisk cutoff fra | [src](../../../core/services/visible_runs_sections/stream_observers.py#L41) |

## `core/services/visible_runs_sections/terminal_frames.py`
_Terminale SSE-frames for et synligt run: fejlet og annulleret._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_fail_visible_run` | `(run, error_message, *, partial_text=…)` | — | [src](../../../core/services/visible_runs_sections/terminal_frames.py#L18) |
| function | `_cancel_visible_run` | `(run)` | — | [src](../../../core/services/visible_runs_sections/terminal_frames.py#L94) |

## `core/services/visible_runs_sections/workspace_binding.py`
_Bind the active Code workspace before the first tool or command._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_workspace` | `(session_id)` | — | [src](../../../core/services/visible_runs_sections/workspace_binding.py#L7) |
| function | `bind_run_workspace` | `(run, tool_scope, force_user_id)` | Read the current binding after admission and recheck trust for this user. | [src](../../../core/services/visible_runs_sections/workspace_binding.py#L23) |

