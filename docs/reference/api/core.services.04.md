# `core.services.04` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/auto_improvement_proposer.py`
_Auto improvement proposer — close the self-improvement loop SAFELY._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_parse_iso` | `(value)` | Parse an ISO-8601 timestamp leniently; None on garbage. | [src](../../../core/services/auto_improvement_proposer.py#L39) |
| function | `_is_safe_target` | `(target)` | Reject only infrastructure-protected modules. Identity files now allowed | [src](../../../core/services/auto_improvement_proposer.py#L58) |
| function | `_check_tick_quality_degraded` | `()` | Returns proposal payload if tick quality is degrading. | [src](../../../core/services/auto_improvement_proposer.py#L69) |
| function | `_check_stale_goals` | `()` | Returns proposal payload if stale goals exist. | [src](../../../core/services/auto_improvement_proposer.py#L101) |
| function | `_check_decision_adherence` | `()` | — | [src](../../../core/services/auto_improvement_proposer.py#L131) |
| function | `_already_disabled_providers` | `()` | Providers der eksplicit er slaaet fra paa provider-niveau. | [src](../../../core/services/auto_improvement_proposer.py#L160) |
| function | `_check_provider_health_chronic` | `()` | If a provider is chronically down (>30 min), propose explicit demotion. | [src](../../../core/services/auto_improvement_proposer.py#L184) |
| function | `generate_improvement_proposals` | `(*, session_id=…)` | Run all checks, file plans for any that fire. | [src](../../../core/services/auto_improvement_proposer.py#L239) |
| function | `_exec_generate_improvement_proposals` | `(args)` | — | [src](../../../core/services/auto_improvement_proposer.py#L302) |

## `core/services/auto_remember_subscriber.py`
_Auto-remember subscriber — closes cross-session memory loop._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_SkipMemoryShadow` | `` | Sentinel: spring den valgfrie memory_write_policy-shadow over (ingen brugerkontekst). | [src](../../../core/services/auto_remember_subscriber.py#L42) |
| function | `_is_trivial_user_turn` | `(text)` | True hvis user-beskeden er en ren acknowledgment uden nyt indhold. | [src](../../../core/services/auto_remember_subscriber.py#L74) |
| function | `_is_trivial_assistant_turn` | `(text)` | True hvis assistant-svaret er en kort acknowledgment uden indhold. | [src](../../../core/services/auto_remember_subscriber.py#L93) |
| function | `_connect` | `()` | Frisk forbindelse der LUKKES ved `with`-exit (rettet 12/10-2026). | [src](../../../core/services/auto_remember_subscriber.py#L111) |
| function | `_parse_json_loose` | `(text)` | Find første gyldige JSON-objekt i tekst. Robust over for LLM | [src](../../../core/services/auto_remember_subscriber.py#L170) |
| function | `evaluate_turn_for_memory` | `(user_text, assistant_text)` | Spørg cheap LLM: "skal denne tur gemmes?" | [src](../../../core/services/auto_remember_subscriber.py#L201) |
| function | `_find_preceding_user_text` | `(session_id, before_message_id)` | Find seneste user-besked i session FØR den givne assistant-besked. | [src](../../../core/services/auto_remember_subscriber.py#L285) |
| function | `_process_visible_assistant_turn` | `(payload)` | Evaluér én assistant-tur og kald remember_this hvis salient. | [src](../../../core/services/auto_remember_subscriber.py#L319) |
| function | `_listener_loop` | `(_q_unused=…)` | DB-polling listener — samme pattern som metacognition_signal_tracker. | [src](../../../core/services/auto_remember_subscriber.py#L414) |
| function | `start_auto_remember_subscriber` | `()` | Start DB-polling listener. Idempotent. | [src](../../../core/services/auto_remember_subscriber.py#L456) |
| function | `stop_auto_remember_subscriber` | `()` | — | [src](../../../core/services/auto_remember_subscriber.py#L473) |

## `core/services/automation_dsl.py`
_Automation DSL — declarative triggers → actions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `TriggerSpec` | `` | — | [src](../../../core/services/automation_dsl.py#L33) |
| class | `ActionSpec` | `` | — | [src](../../../core/services/automation_dsl.py#L39) |
| class | `AutomationDSL` | `` | — | [src](../../../core/services/automation_dsl.py#L47) |
| class | `AutomationDSLValidationError` | `` | — | [src](../../../core/services/automation_dsl.py#L56) |
| function | `_storage_path` | `()` | — | [src](../../../core/services/automation_dsl.py#L67) |
| function | `_load` | `()` | — | [src](../../../core/services/automation_dsl.py#L71) |
| function | `_save` | `(items)` | — | [src](../../../core/services/automation_dsl.py#L85) |
| function | `validate_automation` | `(raw)` | Validate and construct an AutomationDSL from a raw dict. | [src](../../../core/services/automation_dsl.py#L97) |
| function | `register_automation` | `(dsl)` | Persist an AutomationDSL. Returns automation_id. | [src](../../../core/services/automation_dsl.py#L154) |
| function | `deactivate_automation` | `(automation_id)` | — | [src](../../../core/services/automation_dsl.py#L180) |
| function | `list_automations` | `(*, status=…)` | — | [src](../../../core/services/automation_dsl.py#L190) |
| function | `_expire_due` | `()` | Mark expired automations as inactive. Returns count of newly expired. | [src](../../../core/services/automation_dsl.py#L197) |
| function | `tick` | `(_seconds=…)` | Heartbeat hook — expire due automations, no other side-effects here. | [src](../../../core/services/automation_dsl.py#L222) |
| function | `build_automation_dsl_surface` | `()` | — | [src](../../../core/services/automation_dsl.py#L228) |
| function | `_emit_automation_dsl_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/automation_dsl.py#L257) |

## `core/services/autonomous_frame_relay.py`
_Shared frame-log lifecycle for autonomous visible runs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `AutonomousFrameRelay` | `` | Publish one autonomous run to the authoritative v2 frame log. | [src](../../../core/services/autonomous_frame_relay.py#L8) |
| method | `AutonomousFrameRelay.register` | `(self)` | — | [src](../../../core/services/autonomous_frame_relay.py#L22) |
| method | `AutonomousFrameRelay.publish` | `(self, frame)` | — | [src](../../../core/services/autonomous_frame_relay.py#L34) |
| method | `AutonomousFrameRelay.finish` | `(self)` | — | [src](../../../core/services/autonomous_frame_relay.py#L53) |

## `core/services/autonomous_goals.py`
_Autonomous goals — persistent top-level goals with decomposition._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_norm_title` | `(title)` | Normalisér til dedup: trim, lowercase, kollaps whitespace, cap 200. | [src](../../../core/services/autonomous_goals.py#L35) |
| function | `_load` | `()` | — | [src](../../../core/services/autonomous_goals.py#L40) |
| function | `_save` | `(goals)` | — | [src](../../../core/services/autonomous_goals.py#L47) |
| function | `_now` | `()` | — | [src](../../../core/services/autonomous_goals.py#L51) |
| function | `create_goal` | `(*, title, description=…, parent_id=…, priority=…, source=…)` | Create a new goal. Returns the created entry. | [src](../../../core/services/autonomous_goals.py#L55) |
| function | `update_goal_status` | `(goal_id, new_status)` | — | [src](../../../core/services/autonomous_goals.py#L108) |
| function | `list_goals` | `(*, status=…, priority=…, parent_id=…, limit=…)` | List goals matching filters. parent_id='any' = no filter, None = top-level only. | [src](../../../core/services/autonomous_goals.py#L129) |
| function | `decompose_goal` | `(goal_id)` | Use cheap-lane LLM to split a goal into 3-5 concrete sub-goals. | [src](../../../core/services/autonomous_goals.py#L150) |
| function | `goals_prompt_section` | `()` | Awareness section listing active high-priority goals. | [src](../../../core/services/autonomous_goals.py#L214) |
| function | `_exec_goal_create` | `(args)` | — | [src](../../../core/services/autonomous_goals.py#L231) |
| function | `_exec_goal_list` | `(args)` | — | [src](../../../core/services/autonomous_goals.py#L241) |
| function | `_exec_goal_decompose` | `(args)` | — | [src](../../../core/services/autonomous_goals.py#L251) |
| function | `_exec_goal_update_status` | `(args)` | — | [src](../../../core/services/autonomous_goals.py#L255) |

## `core/services/autonomous_lease.py`
_visible↔autonomous mutual-exclusion lease (marker-default)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `(now_ts)` | — | [src](../../../core/services/autonomous_lease.py#L37) |
| function | `acquire_visible` | `(ttl_s=…, now_ts=…)` | Visible lane claims the lease for ``ttl_s`` seconds (fail-open). | [src](../../../core/services/autonomous_lease.py#L41) |
| function | `release_visible` | `()` | Visible lane releases the lease (fail-open). | [src](../../../core/services/autonomous_lease.py#L52) |
| function | `visible_active` | `(now_ts=…)` | True if a visible lease is currently held and not expired (fail-open). | [src](../../../core/services/autonomous_lease.py#L60) |
| function | `_read_markers` | `()` | — | [src](../../../core/services/autonomous_lease.py#L75) |
| function | `_write_markers` | `(markers)` | — | [src](../../../core/services/autonomous_lease.py#L85) |
| function | `pending_markers` | `()` | Read (without draining) the deferred autonomous markers. | [src](../../../core/services/autonomous_lease.py#L92) |
| function | `consume_markers` | `()` | Read AND drain the deferred markers (a second call returns empty). | [src](../../../core/services/autonomous_lease.py#L97) |
| function | `try_autonomous_dispatch` | `(payload, now_ts=…, *, scope=…, session_id=…, control_plane=…)` | Gate an autonomous dispatch against the visible lane. | [src](../../../core/services/autonomous_lease.py#L105) |
| function | `_resolve_role` | `(user_id, role)` | Resolve the member role, preferring an explicit ``role``. | [src](../../../core/services/autonomous_lease.py#L149) |
| function | `nudge_allowed_for` | `(marker, *, user_id=…, session_id=…, role=…)` | Role- AND session-gate: may this nudge surface for this user/session? | [src](../../../core/services/autonomous_lease.py#L170) |
| function | `markers_for` | `(*, user_id=…, session_id=…, role=…, drain=…)` | Return the deferred markers this user/session/role is allowed to see. | [src](../../../core/services/autonomous_lease.py#L213) |

## `core/services/autonomous_outreach_daemon.py`
_Autonomous Outreach Daemon — Jarvis reaches out on his own initiative._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/autonomous_outreach_daemon.py#L39) |
| function | `_load_log` | `()` | — | [src](../../../core/services/autonomous_outreach_daemon.py#L43) |
| function | `_save_log` | `(items)` | — | [src](../../../core/services/autonomous_outreach_daemon.py#L57) |
| function | `_last_outreach_sent` | `()` | — | [src](../../../core/services/autonomous_outreach_daemon.py#L71) |
| function | `_is_quiet_hours` | `(now_local)` | — | [src](../../../core/services/autonomous_outreach_daemon.py#L81) |
| function | `_hours_since_last_user_contact` | `()` | — | [src](../../../core/services/autonomous_outreach_daemon.py#L87) |
| function | `_gather_interesting_events` | `()` | Collect potentially noteworthy signals from other services. | [src](../../../core/services/autonomous_outreach_daemon.py#L112) |
| function | `_compose_message` | `(events)` | Build a concrete, value-carrying outreach message from events. | [src](../../../core/services/autonomous_outreach_daemon.py#L177) |
| function | `_highest_priority` | `(events)` | — | [src](../../../core/services/autonomous_outreach_daemon.py#L189) |
| function | `_log_decision` | `(*, outcome, reason, events=…, message=…, priority=…, channel=…)` | — | [src](../../../core/services/autonomous_outreach_daemon.py#L196) |
| function | `_owner_uid` | `()` | — | [src](../../../core/services/autonomous_outreach_daemon.py#L218) |
| function | `_send_outreach` | `(message, *, priority=…)` | Deliver outreach via the canonical proactive router — device-aware | [src](../../../core/services/autonomous_outreach_daemon.py#L226) |
| function | `attempt_outreach` | `()` | Consider whether to reach out, do so if appropriate. Returns decision dict. | [src](../../../core/services/autonomous_outreach_daemon.py#L252) |
| function | `tick` | `(_seconds=…)` | Heartbeat hook — evaluate outreach candidacy. | [src](../../../core/services/autonomous_outreach_daemon.py#L347) |
| function | `recent_log` | `(*, limit=…)` | — | [src](../../../core/services/autonomous_outreach_daemon.py#L356) |
| function | `build_autonomous_outreach_surface` | `()` | — | [src](../../../core/services/autonomous_outreach_daemon.py#L360) |
| function | `_surface_summary` | `(sent, skipped, last)` | — | [src](../../../core/services/autonomous_outreach_daemon.py#L378) |

## `core/services/autonomous_run_digest.py`
_Referat af en autonom koersel — kort, i hans egen samtale._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_slags_af` | `(session_id)` | — | [src](../../../core/services/autonomous_run_digest.py#L55) |
| function | `_luk_markdown` | `(t)` | Fjern en uafsluttet markdown-token fra halen. | [src](../../../core/services/autonomous_run_digest.py#L66) |
| function | `_klippet_paent` | `(t)` | Trim halen til sidste HELE ord og markér at noget blev skaaret. | [src](../../../core/services/autonomous_run_digest.py#L84) |
| function | `_foerste_afsnit` | `(tekst)` | Hans egen konklusion, ikke hele udskriften. | [src](../../../core/services/autonomous_run_digest.py#L93) |
| function | `_pænt_vaerktoej` | `(navn)` | — | [src](../../../core/services/autonomous_run_digest.py#L125) |
| function | `byg_referat` | `(*, session_id, tool_calls=…, output=…, aendrede_filer=…, committet=…)` | Referatet, eller tom streng hvis der ikke er noget at fortaelle. | [src](../../../core/services/autonomous_run_digest.py#L129) |
| function | `post_referat` | `(*, run_id, session_id, tool_calls=…, output=…, aendrede_filer=…, committet=…)` | Læg referatet i INDBOKKEN. Returnerer postens kilde-id ('' = intet skrevet). | [src](../../../core/services/autonomous_run_digest.py#L166) |

## `core/services/autonomous_run_failures.py`
_Fejlede autonome kørsler — set af Jarvis selv, ikke gemt i hans mund._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/services/autonomous_run_failures.py#L45) |
| function | `_kv_get` | `(default)` | — | [src](../../../core/services/autonomous_run_failures.py#L49) |
| function | `_kv_set` | `(value)` | — | [src](../../../core/services/autonomous_run_failures.py#L58) |
| function | `_load` | `()` | — | [src](../../../core/services/autonomous_run_failures.py#L66) |
| function | `record_failure` | `(*, run_id, session_id=…, origin=…, provider=…, model=…, detail=…, kind=…)` | Journalisér at en autonom kørsel mislykkedes. Kaster aldrig. | [src](../../../core/services/autonomous_run_failures.py#L76) |
| function | `recent_failures` | `(limit=…)` | Nyeste først. | [src](../../../core/services/autonomous_run_failures.py#L109) |
| function | `_within_window` | `(post, hours)` | — | [src](../../../core/services/autonomous_run_failures.py#L114) |
| function | `request_retry` | `(failure_id)` | Marker at HAN vil forsøge igen. Runtime gør det ikke af sig selv. | [src](../../../core/services/autonomous_run_failures.py#L124) |
| function | `pending_retries` | `()` | — | [src](../../../core/services/autonomous_run_failures.py#L137) |
| function | `mark_retried` | `(failure_id)` | — | [src](../../../core/services/autonomous_run_failures.py#L141) |
| function | `clear` | `()` | — | [src](../../../core/services/autonomous_run_failures.py#L149) |
| function | `prompt_section` | `()` | Blokken Jarvis ser. Tom streng når der intet er at vide. | [src](../../../core/services/autonomous_run_failures.py#L153) |

## `core/services/autonomous_sessions.py`
_Autonome sessioner — rotér pr. oprindelse+dag, og gør historien synlig._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `normalize_origin` | `(origin)` | — | [src](../../../core/services/autonomous_sessions.py#L38) |
| function | `origin_label` | `(origin)` | Menneskets ord for en oprindelse — «heartbeat» → «Hjerteslag». | [src](../../../core/services/autonomous_sessions.py#L43) |
| function | `_today` | `()` | — | [src](../../../core/services/autonomous_sessions.py#L53) |
| function | `resolve_autonomous_session` | `(origin)` | Returnér (opret idempotent) sessionen for (oprindelse, i dag). | [src](../../../core/services/autonomous_sessions.py#L57) |
| function | `is_system_session` | `(session_id)` | Er sessionen en system-silo frem for et sted Bjørn kan være? | [src](../../../core/services/autonomous_sessions.py#L84) |
| function | `_origin_of_session` | `(session_id)` | Udled oprindelse fra et ``auto-{origin}-{dato}``-id. | [src](../../../core/services/autonomous_sessions.py#L97) |
| function | `build_autonomous_history_surface` | `(*, days=…, per_origin_limit=…)` | Projicér den autonome historie for owner-visning (§24.4-sikker). | [src](../../../core/services/autonomous_sessions.py#L107) |

## `core/services/autonomous_side_task_dispatcher.py`
_Lease and dispatch one explicitly autonomous side task while Jarvis is idle._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_daily_budget_allows` | `()` | At most two idle side-task starts per local runtime day; fail closed. | [src](../../../core/services/autonomous_side_task_dispatcher.py#L16) |
| function | `_note_daily_start` | `(task_id)` | — | [src](../../../core/services/autonomous_side_task_dispatcher.py#L30) |
| function | `_idle_long_enough` | `()` | Fail closed when recent human activity cannot be measured. | [src](../../../core/services/autonomous_side_task_dispatcher.py#L43) |
| function | `_something_running` | `()` | — | [src](../../../core/services/autonomous_side_task_dispatcher.py#L54) |
| function | `_session_for_task` | `(task)` | Compatibility read only: no fallback, relocation or session creation. | [src](../../../core/services/autonomous_side_task_dispatcher.py#L63) |
| function | `_directive` | `(task)` | — | [src](../../../core/services/autonomous_side_task_dispatcher.py#L71) |
| function | `_report_exhausted` | `()` | — | [src](../../../core/services/autonomous_side_task_dispatcher.py#L91) |
| function | `dispatch_one` | `()` | Register one exact-source occurrence; the canonical waker owns starts. | [src](../../../core/services/autonomous_side_task_dispatcher.py#L112) |

## `core/services/autonomous_stream_run.py`
_PENSIONERET — den autonome startvej er `visible_autonomous_run.start_autonomous_run`._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_trust_for_session` | `(session_id)` | Samtalens tilladelses-niveau — fail-closed til `ask`. | [src](../../../core/services/autonomous_stream_run.py#L27) |
| function | `_trust_for_autonomous` | `(session_id)` | Arv for et AUTONOMT run — en silo låner ejerens niveau (9/11-2026). | [src](../../../core/services/autonomous_stream_run.py#L43) |
| function | `start_autonomous_stream_run` | `(message, *, session_id, origin=…, task_id=…, permission_session=…)` | Start autonomous work and relay its v2 frames through ``run_event_log``. | [src](../../../core/services/autonomous_stream_run.py#L60) |

## `core/services/autonomous_supervisor.py`
_Autonom run-supervision (#3) — Centralen følger HVERT autonomt run, korrelerer det på tværs_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `supervise` | `(run_id, outcome, error=…)` | Vurdér ét autonomt run. outcome ∈ {completed, failed, interrupted}. Returnér verdict + | [src](../../../core/services/autonomous_supervisor.py#L23) |

## `core/services/autonomous_work_daemon.py`
_Autonomous Work Daemon — Jarvis works on his own when Bjørn is away._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/autonomous_work_daemon.py#L48) |
| function | `_load` | `()` | — | [src](../../../core/services/autonomous_work_daemon.py#L52) |
| function | `_save` | `(items)` | — | [src](../../../core/services/autonomous_work_daemon.py#L66) |
| function | `_proposals_last_hour` | `()` | — | [src](../../../core/services/autonomous_work_daemon.py#L80) |
| function | `_is_low_activity` | `()` | Low-activity = no visible runs in last _LOW_ACTIVITY_MINUTES. | [src](../../../core/services/autonomous_work_daemon.py#L96) |
| function | `_pending_initiatives` | `()` | — | [src](../../../core/services/autonomous_work_daemon.py#L117) |
| function | `_log_entry` | `(entry)` | — | [src](../../../core/services/autonomous_work_daemon.py#L125) |
| function | `_file_proposal` | `(*, proposal_type, title, details, rationale)` | Record a work proposal for later execution/approval. | [src](../../../core/services/autonomous_work_daemon.py#L131) |
| function | `_maybe_propose_memory_consolidate` | `()` | Propose a daily memory consolidation when ~end of day locally. | [src](../../../core/services/autonomous_work_daemon.py#L169) |
| function | `_maybe_nudge_incubator` | `()` | If incubator is sparse, nudge creative_instinct to generate. | [src](../../../core/services/autonomous_work_daemon.py#L189) |
| function | `_maybe_propose_research` | `()` | Vælg ét maturing seed der IKKE allerede har et ventende forslag. | [src](../../../core/services/autonomous_work_daemon.py#L213) |
| function | `_plan_once` | `()` | Run planning passes and return list of created proposal_ids. | [src](../../../core/services/autonomous_work_daemon.py#L251) |
| function | `_pending_count` | `()` | — | [src](../../../core/services/autonomous_work_daemon.py#L273) |
| function | `_forslag_noegle` | `(entry)` | Stabil identitet for et forslag. To forslag med samme nøgle er dubletter. | [src](../../../core/services/autonomous_work_daemon.py#L297) |
| function | `_grundlag_findes` | `(entry)` | Lever forslagets grundlag stadig? Returnerer (ok, begrundelse). | [src](../../../core/services/autonomous_work_daemon.py#L315) |
| function | `consume_proposals` | `(*, max_age_days=…)` | Behandl køen: luk det døde med begrundelse, bevar det levende. | [src](../../../core/services/autonomous_work_daemon.py#L369) |
| function | `_udfoer_memory_consolidate` | `(entry)` | Konsolidér den dag forslaget peger på. Returnerer (status, note). | [src](../../../core/services/autonomous_work_daemon.py#L476) |
| function | `_udfoer_research` | `(entry)` | Research kan ikke udføres autonomt — sig det med den faktiske grund. | [src](../../../core/services/autonomous_work_daemon.py#L514) |
| function | `execute_proposals` | `()` | Udfør de forslag hvis grundlag OG policy tillader det nu. | [src](../../../core/services/autonomous_work_daemon.py#L528) |
| function | `tick` | `(_seconds=…)` | Plan work proposals during low activity. | [src](../../../core/services/autonomous_work_daemon.py#L587) |
| function | `list_proposals` | `(*, status=…, limit=…)` | — | [src](../../../core/services/autonomous_work_daemon.py#L645) |
| function | `resolve_proposal` | `(proposal_id, *, outcome, note=…)` | Close a proposal. outcome in {'approved', 'rejected', 'completed'}. | [src](../../../core/services/autonomous_work_daemon.py#L652) |
| function | `build_autonomous_work_surface` | `()` | — | [src](../../../core/services/autonomous_work_daemon.py#L681) |
| function | `_surface_summary` | `(pending, all_items)` | Summarise the queue — og sig naar den ikke bliver forbruget. | [src](../../../core/services/autonomous_work_daemon.py#L714) |
| function | `build_autonomous_work_prompt_section` | `()` | Sig hvad der venter — med type, dato og hvad der blokerer. | [src](../../../core/services/autonomous_work_daemon.py#L773) |

## `core/services/autonomy_budget.py`
_Dagligt budget for selvvalgte handlinger + tælling af stilheden (blok E, 4/9)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_state_get` | `(key, default=…)` | — | [src](../../../core/services/autonomy_budget.py#L41) |
| function | `_state_set` | `(key, value)` | — | [src](../../../core/services/autonomy_budget.py#L50) |
| function | `daily_budget` | `()` | — | [src](../../../core/services/autonomy_budget.py#L58) |
| function | `set_daily_budget` | `(value)` | — | [src](../../../core/services/autonomy_budget.py#L65) |
| function | `_today` | `(now=…)` | — | [src](../../../core/services/autonomy_budget.py#L71) |
| function | `_spent_today` | `(now=…)` | — | [src](../../../core/services/autonomy_budget.py#L75) |
| function | `remaining` | `(now=…)` | — | [src](../../../core/services/autonomy_budget.py#L86) |
| function | `may_act` | `(action=…, *, now=…)` | Er der plads i dagens budget? Fail-open: enhver fejl → ja. | [src](../../../core/services/autonomy_budget.py#L90) |
| function | `note_action` | `(action, *, now=…)` | Registrér en selvvalgt handling. Synlig log, ikke en tavs bremse. | [src](../../../core/services/autonomy_budget.py#L102) |
| function | `note_silence` | `(*, outcome, reason_code=…)` | Han valgte at tie. Tæl det — det er den eneste måde vægten kan vurderes. | [src](../../../core/services/autonomy_budget.py#L122) |
| function | `silence_counts` | `()` | — | [src](../../../core/services/autonomy_budget.py#L135) |
| function | `build_weekly_summary` | `()` | Ugens stilhed i én linje — "" når han ikke har tiet nævneværdigt. | [src](../../../core/services/autonomy_budget.py#L142) |
| function | `run_weekly_review` | `(*, force=…, now=…)` | Ugentligt: læg stilheds-resuméet i den proaktive kø og nulstil tælleren. | [src](../../../core/services/autonomy_budget.py#L161) |
| function | `build_autonomy_budget_surface` | `()` | — | [src](../../../core/services/autonomy_budget.py#L190) |

## `core/services/autonomy_pressure_signal_tracking.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_autonomy_pressure_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/autonomy_pressure_signal_tracking.py#L60) |
| function | `refresh_runtime_autonomy_pressure_signal_statuses` | `()` | Mark signals as stale based on multiple criteria. | [src](../../../core/services/autonomy_pressure_signal_tracking.py#L83) |
| function | `retire_autonomy_pressure_signal` | `(signal_id, *, reason=…)` | Explicitly retire/close an autonomy pressure signal. | [src](../../../core/services/autonomy_pressure_signal_tracking.py#L143) |
| function | `build_runtime_autonomy_pressure_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/autonomy_pressure_signal_tracking.py#L170) |
| function | `_extract_autonomy_pressure_candidates` | `()` | — | [src](../../../core/services/autonomy_pressure_signal_tracking.py#L213) |
| function | `_persist_autonomy_pressure_signals` | `(*, signals, session_id, run_id)` | — | [src](../../../core/services/autonomy_pressure_signal_tracking.py#L549) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/autonomy_pressure_signal_tracking.py#L613) |
| function | `_candidate` | `(*, pressure_type, pressure_state, weight, confidence, title, summary, rationale, source_anchor, evidence_summary, support_summary, support_count, session_count, status_reason)` | — | [src](../../../core/services/autonomy_pressure_signal_tracking.py#L645) |
| function | `_source_anchor` | `(surface, *, fallback)` | — | [src](../../../core/services/autonomy_pressure_signal_tracking.py#L684) |
| function | `_question_continuity_support` | `(*, relation, meaning, witness, chronicle, attachment, loyalty)` | — | [src](../../../core/services/autonomy_pressure_signal_tracking.py#L693) |
| function | `_initiative_loop_question_support` | `(*, open_loops, initiative, regulation, awareness, witness, chronicle, attachment, loyalty)` | — | [src](../../../core/services/autonomy_pressure_signal_tracking.py#L734) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/autonomy_pressure_signal_tracking.py#L826) |
| function | `_find_support_value` | `(support_summary, key, default)` | — | [src](../../../core/services/autonomy_pressure_signal_tracking.py#L835) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/autonomy_pressure_signal_tracking.py#L843) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/autonomy_pressure_signal_tracking.py#L855) |

## `core/services/autonomy_proposal_queue.py`
_Autonomy proposal queue — Niveau 2 fundament._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `register_proposal_executor` | `(kind, fn)` | Register an executor for a proposal kind. | [src](../../../core/services/autonomy_proposal_queue.py#L50) |
| function | `get_registered_proposal_kinds` | `()` | — | [src](../../../core/services/autonomy_proposal_queue.py#L55) |
| function | `file_proposal` | `(*, kind, title, rationale=…, payload=…, created_by=…, session_id=…, run_id=…, tick_id=…, canonical_key=…)` | File a new proposal in the queue. | [src](../../../core/services/autonomy_proposal_queue.py#L59) |
| function | `_notify_discord_proposal` | `(proposal_id, kind, title)` | Send a DM to the owner when a proposal is filed — fire and forget. | [src](../../../core/services/autonomy_proposal_queue.py#L110) |
| function | `list_pending_proposals` | `(*, limit=…)` | — | [src](../../../core/services/autonomy_proposal_queue.py#L156) |
| function | `list_recent_proposals` | `(*, limit=…)` | — | [src](../../../core/services/autonomy_proposal_queue.py#L160) |
| function | `approve_proposal` | `(proposal_id, *, resolution_note=…)` | Bjørn approves a proposal — execute it immediately if we have an | [src](../../../core/services/autonomy_proposal_queue.py#L164) |
| function | `reject_proposal` | `(proposal_id, *, resolution_note=…)` | — | [src](../../../core/services/autonomy_proposal_queue.py#L280) |
| function | `build_autonomy_proposal_surface` | `(*, limit=…)` | MC-friendly view of the proposal queue. | [src](../../../core/services/autonomy_proposal_queue.py#L333) |
| function | `_execute_memory_rewrite_proposal` | `(payload)` | Execute an approved memory-rewrite proposal. | [src](../../../core/services/autonomy_proposal_queue.py#L356) |
| function | `_execute_source_edit_proposal` | `(payload)` | Execute an approved source-edit proposal. | [src](../../../core/services/autonomy_proposal_queue.py#L381) |
| function | `_auto_commit_after_source_edit` | `(proposal, result)` | Auto-commit the file changed by a source-edit proposal. | [src](../../../core/services/autonomy_proposal_queue.py#L508) |
| function | `_execute_git_commit_proposal` | `(payload)` | Execute an approved git-commit proposal. | [src](../../../core/services/autonomy_proposal_queue.py#L599) |
| function | `_execute_instrument_fix_proposal` | `(payload)` | Execute an approved instrument_fix proposal. | [src](../../../core/services/autonomy_proposal_queue.py#L710) |
| function | `_execute_prompt_evolution_proposal` | `(payload)` | Execute an approved prompt-evolution proposal. | [src](../../../core/services/autonomy_proposal_queue.py#L756) |
| function | `propose_prompt_evolution_apply` | `(proposal_id, *, target_file=…, created_by=…)` | Rejs et prompt-forslag til MENNESKETS godkendelse. | [src](../../../core/services/autonomy_proposal_queue.py#L868) |

## `core/services/avoidance_detector.py`
_Avoidance Detector — unbidden self-observation of patterns over time._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tokens_from_title` | `(title)` | — | [src](../../../core/services/avoidance_detector.py#L37) |
| function | `_cluster_key` | `(title)` | Pick a short cluster key from the first meaningful keyword(s). | [src](../../../core/services/avoidance_detector.py#L45) |
| function | `_parse_ts` | `(value)` | — | [src](../../../core/services/avoidance_detector.py#L54) |
| function | `_gather_signals` | `()` | Pull goal/dream/focus signals with common shape. | [src](../../../core/services/avoidance_detector.py#L63) |
| function | `detect_avoidances` | `()` | Identify clusters with real prior support that have gone silent. | [src](../../../core/services/avoidance_detector.py#L108) |
| function | `build_avoidance_surface` | `()` | — | [src](../../../core/services/avoidance_detector.py#L161) |
| function | `_surface_summary` | `(findings)` | — | [src](../../../core/services/avoidance_detector.py#L175) |
| function | `build_avoidance_prompt_section` | `()` | Only speaks when there's a real pattern to notice. | [src](../../../core/services/avoidance_detector.py#L185) |

## `core/services/background_attention.py`
_One durable exit path for findings from unattended runtime work._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_token` | `(value, fallback)` | — | [src](../../../core/services/background_attention.py#L28) |
| function | `_owner_user_id` | `()` | — | [src](../../../core/services/background_attention.py#L33) |
| function | `_publish` | `(payload)` | — | [src](../../../core/services/background_attention.py#L42) |
| function | `_write_inbox` | `(**kwargs)` | — | [src](../../../core/services/background_attention.py#L52) |
| function | `_existing_inbox` | `(*, owner, inbox_id)` | — | [src](../../../core/services/background_attention.py#L58) |
| function | `_nyeste_inbox` | `(*, owner, inbox_id)` | Nyeste post for kilden — ogsaa en der er gemt med generation-suffiks. | [src](../../../core/services/background_attention.py#L67) |
| function | `_luk_resterende` | `(*, owner, basis_id)` | Luk ALLE aabne poster for kilden — ikke kun den nyeste generation. | [src](../../../core/services/background_attention.py#L77) |
| function | `_write_side_task` | `(**kwargs)` | — | [src](../../../core/services/background_attention.py#L108) |
| function | `report_background_outcome` | `(*, source_kind, source_id, status, summary, severity=…, run_id=…, session_id=…, evidence_ref=…, suggested_next_step=…, requires_attention=…, create_side_task=…, autonomy_mode=…, safe_to_continue=…, max_minutes=…, max_tool_calls=…)` | Project one background outcome without granting it extra authority. | [src](../../../core/services/background_attention.py#L114) |
| function | `report_background_recovered` | `(*, source_kind, source_id)` | Kilden melder sig frisk igen — luk dens EGEN post, hvis den står åben. | [src](../../../core/services/background_attention.py#L243) |

## `core/services/background_job_watch.py`
_Færdige baggrunds-shells — set, ikke gættet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_nu` | `()` | — | [src](../../../core/services/background_job_watch.py#L76) |
| function | `_laes_tid` | `(vaerdi)` | ISO-tidsstempel fra state eller registry — eller None. | [src](../../../core/services/background_job_watch.py#L80) |
| function | `_grundlinje` | `()` | Tidsstemplet for hvornår vagtposten vågnede. Sættes én gang. | [src](../../../core/services/background_job_watch.py#L94) |
| function | `_rapporterede` | `()` | {noegle: iso-tidsstempel} for det vi allerede har sagt. | [src](../../../core/services/background_job_watch.py#L114) |
| function | `_husk` | `(noegler)` | Skriv noeglerne som rapporterede — atomisk, så api og runtime ikke | [src](../../../core/services/background_job_watch.py#L136) |
| function | `_noegle` | `(job)` | Stabil identitet for et job. | [src](../../../core/services/background_job_watch.py#L153) |
| function | `scan_finished` | `(*, uid)` | Nye fuldførte jobs siden sidst, plus om operator-siden var laesbar. | [src](../../../core/services/background_job_watch.py#L167) |
| function | `_beskriv` | `(job)` | — | [src](../../../core/services/background_job_watch.py#L211) |
| function | `_bruger_id` | `()` | Brugeren der ejer baggrunds-shellene. Tom streng når konteksten ikke | [src](../../../core/services/background_job_watch.py#L222) |
| function | `_sekunder_siden` | `(sidste)` | Sekunder siden forrige tjek — eller None når stemplet mangler eller er | [src](../../../core/services/background_job_watch.py#L237) |
| function | `tik` | `(*, uid=…)` | Tjek for færdige jobs og læg én followup. Kaster aldrig. | [src](../../../core/services/background_job_watch.py#L247) |

## `core/services/background_jobs.py`
_Alle kørende baggrundsopgaver — uanset hvor de kører._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_nu` | `()` | — | [src](../../../core/services/background_jobs.py#L100) |
| function | `glem_bro_cache` | `(uid=…)` | Glem det cachede bro-svar — kaldes efter en MUTATION. | [src](../../../core/services/background_jobs.py#L130) |
| function | `_bro_svar` | `(uid, exec_fn)` | Bro-svaret, cachet i `_CACHE_TTL_S`. Kun SUCCES caches. | [src](../../../core/services/background_jobs.py#L148) |
| function | `_operator_jobs` | `(uid, exec_fn)` | Baggrunds-shells på operatørens maskine. Tom liste hvis broen tier. | [src](../../../core/services/background_jobs.py#L175) |
| class | `BroTier` | `` | Broen svarede ikke — vi VED ikke hvad der kører på operatørens maskine. | [src](../../../core/services/background_jobs.py#L218) |
| function | `_tal` | `(v)` | — | [src](../../../core/services/background_jobs.py#L222) |
| function | `_sekunder` | `(v)` | Sekunder der kan komme som float. | [src](../../../core/services/background_jobs.py#L229) |
| function | `_supervisor_jobs` | `()` | — | [src](../../../core/services/background_jobs.py#L243) |
| function | `_iso_ts` | `(v)` | — | [src](../../../core/services/background_jobs.py#L278) |
| function | `_scout_jobs` | `(session_id=…, *, read_only=…)` | Scout-agenter der kører — og dem der blev færdige den seneste time. | [src](../../../core/services/background_jobs.py#L285) |
| function | `_scout_session` | `(agent_id, *, read_only=…)` | Samtalen en scout blev startet fra — "" når den ikke kan afgøres. | [src](../../../core/services/background_jobs.py#L337) |
| function | `_tool_jobs` | `(session_id=…)` | Værktøjskald fra et model-run — dem der kører lige nu. | [src](../../../core/services/background_jobs.py#L379) |
| function | `_default_bash_sid` | `()` | Id'et på den DELTE shell som det almindelige `bash`-værktøj bruger. | [src](../../../core/services/background_jobs.py#L518) |
| function | `_shell_kort` | `(sid, *, egen_maskine, idle, cwd=…, arbejds_shell=…, koerer=…, titel=…)` | Ét kort for en åben shell — samme form som de øvrige kilder. | [src](../../../core/services/background_jobs.py#L541) |
| function | `_lokale_shell_sessioner` | `()` | Åbne `bash_session`-shells — KUN hvis daemonen allerede kører. | [src](../../../core/services/background_jobs.py#L597) |
| function | `_operator_shell_sessioner` | `()` | Åbne `operator_bash_session`-shells på Bjørns maskine. | [src](../../../core/services/background_jobs.py#L658) |
| function | `_shell_sessioner` | `()` | Begge slags åbne shells. Den ene kilde må ikke kunne tie den anden. | [src](../../../core/services/background_jobs.py#L689) |
| function | `liste` | `(*, uid=…, exec_fn=…, kun_aktive=…, session_id=…)` | Alle jobs fra alle kilder. | [src](../../../core/services/background_jobs.py#L702) |
| function | `_skal_vises` | `(job)` | Kører den, eller gik den galt? | [src](../../../core/services/background_jobs.py#L767) |

## `core/services/background_resume.py`
_Turen maa ikke slutte mens en baggrunds-shell stadig producerer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/background_resume.py#L43) |
| function | `_save` | `(state)` | — | [src](../../../core/services/background_resume.py#L52) |
| function | `note_started` | `(session_id, shell_id)` | Husk at DENNE session har startet den shell. Self-safe. | [src](../../../core/services/background_resume.py#L60) |
| function | `forget_session` | `(session_id)` | Ryd op naar en session er faerdig, saa staten ikke vokser uendeligt. | [src](../../../core/services/background_resume.py#L75) |
| function | `tracked` | `(session_id)` | — | [src](../../../core/services/background_resume.py#L85) |
| function | `build_note` | `(deltas)` | Systemnoten der faar Jarvis til at forholde sig til det nye output. Ren. | [src](../../../core/services/background_resume.py#L89) |
| function | `_sig_til_hvis_lang` | `(shell, sidste_output)` | Push besked hvis shellen koerte >= 30 s. Self-safe: fejl → tavshed. | [src](../../../core/services/background_resume.py#L116) |
| function | `poll_async` | `(session_id, user_id)` | Er der nyt fra sessionens baggrunds-shells? Returnerer en note, ellers "". | [src](../../../core/services/background_resume.py#L137) |

## `core/services/background_start_reservation.py`
_Cross-process reservation for unattended run starts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `StartReservation` | `` | — | [src](../../../core/services/background_start_reservation.py#L24) |
| function | `_active_reason` | `(session_id)` | Return an active-run reason; raise when a sensor cannot be trusted. | [src](../../../core/services/background_start_reservation.py#L29) |
| function | `reserve_background_start` | `(session_id)` | Reserve the shared check/start section, or yield a refusal reason. | [src](../../../core/services/background_start_reservation.py#L44) |

## `core/services/baggrundsjob_vagt.py`
_Et faerdigt baggrundsjob melder sig selv — i inboxen, eller med en vaekning._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_nu_iso` | `()` | — | [src](../../../core/services/baggrundsjob_vagt.py#L64) |
| function | `_hent_state` | `()` | — | [src](../../../core/services/baggrundsjob_vagt.py#L68) |
| function | `_gem_state` | `(state)` | — | [src](../../../core/services/baggrundsjob_vagt.py#L80) |
| function | `_bro` | `(navn, args)` | Bro-kald til operatoerens maskine. Egen funktion, saa testen har en soem. | [src](../../../core/services/baggrundsjob_vagt.py#L90) |
| function | `_ejer_uid` | `()` | — | [src](../../../core/services/baggrundsjob_vagt.py#L96) |
| function | `_varighed` | `(sekunder)` | — | [src](../../../core/services/baggrundsjob_vagt.py#L104) |
| function | `beskedtekst` | `(job)` | Én linje der kan staa alene i en inbox. Udfaldet FOERST — det er det der | [src](../../../core/services/baggrundsjob_vagt.py#L118) |
| function | `_meld` | `(job)` | Levér meldingen. Returnerer (leveret, hvordan). | [src](../../../core/services/baggrundsjob_vagt.py#L140) |
| function | `tick_baggrundsjob_vagt` | `(*, trigger=…, last_visible_at=…)` | Kadence-producer: meld hvert nyligt afsluttet baggrundsjob ÉN gang. | [src](../../../core/services/baggrundsjob_vagt.py#L224) |

## `core/services/baggrundsjob_vagt_inbox_adapter.py`
_Inbox-adapter for `baggrundsjob_vagt`-vækninger (baggrundsjob færdigt)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_occurrence` | `(job_id, exit_code)` | — | [src](../../../core/services/baggrundsjob_vagt_inbox_adapter.py#L17) |
| function | `resolve_authority` | `(source_id, occurrence_id)` | — | [src](../../../core/services/baggrundsjob_vagt_inbox_adapter.py#L21) |
| function | `wake_gate` | `(auth)` | — | [src](../../../core/services/baggrundsjob_vagt_inbox_adapter.py#L32) |

## `core/services/bash_sandbox.py`
_bwrap-indespærring om én bash-kommando. SLUKKET som standard._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_conda_rod` | `(sti)` | Base-installationen bag et conda-env: `<rod>/envs/<navn>` → `<rod>`. | [src](../../../core/services/bash_sandbox.py#L65) |
| function | `_python_roedder` | `()` | Tolkens EGEN rod — oploest gennem symlinks. | [src](../../../core/services/bash_sandbox.py#L77) |
| function | `_runtime_hjem` | `()` | Jarvis' runtime-hjem, hvis det findes. | [src](../../../core/services/bash_sandbox.py#L103) |
| function | `is_available` | `()` | Findes bwrap på DENNE maskine? | [src](../../../core/services/bash_sandbox.py#L122) |
| function | `kan_koere` | `(*, tving=…)` | Kan bwrap FAKTISK starte her? (svar, grund) | [src](../../../core/services/bash_sandbox.py#L138) |
| function | `is_enabled` | `()` | Eksplicit tændt? Usat betyder SLUKKET — modsat central_switches' default. | [src](../../../core/services/bash_sandbox.py#L213) |
| function | `set_enabled` | `(on)` | — | [src](../../../core/services/bash_sandbox.py#L223) |
| function | `status` | `()` | Tilstanden — og «findes» holdes adskilt fra «kører». | [src](../../../core/services/bash_sandbox.py#L230) |
| function | `wrap_bwrap` | `(command, cwd, *, writable_roots=…, allow_egress=…, egen_workspace=…)` | Byg argv'en. Ren funktion — tjekker hverken flag eller tilgængelighed. | [src](../../../core/services/bash_sandbox.py#L258) |
| function | `maybe_wrap` | `(command, cwd, *, writable_roots=…, allow_egress=…, egen_workspace=…)` | argv hvis sandboxen er tændt OG mulig her — ellers None (kør normalt). | [src](../../../core/services/bash_sandbox.py#L307) |
| class | `ConfinementUnavailable` | `` | Der blev KRÆVET indespærring, og den kunne ikke leveres. | [src](../../../core/services/bash_sandbox.py#L363) |
| class | `Enforcement` | `` | Hvad der blev bedt om, og hvad der faktisk skete. | [src](../../../core/services/bash_sandbox.py#L368) |
| method | `Enforcement.honored` | `(self)` | Fik vi det vi bad om? | [src](../../../core/services/bash_sandbox.py#L379) |
| method | `Enforcement.as_dict` | `(self)` | — | [src](../../../core/services/bash_sandbox.py#L383) |
| function | `enforcement` | `(command, cwd, *, writable_roots=…, allow_egress=…, require=…, egen_workspace=…)` | Afgør indespærringen OG rapportér den. Kaster kun når `require` er sat. | [src](../../../core/services/bash_sandbox.py#L389) |

## `core/services/behavioral_decisions.py`
_Behavioral decisions — closing the reflection→behavior loop._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_spor_gate` | `(basis, valgt, ialt, ctx, ord_=…, valgte=…)` | Skriv ét spor pr. valg. Self-safe — maa aldrig vaelte prompt-stien. | [src](../../../core/services/behavioral_decisions.py#L58) |
| function | `_normalize_directive` | `(value)` | — | [src](../../../core/services/behavioral_decisions.py#L134) |
| function | `_commit_observe` | `(outcome, decision_id)` | Commit-cluster instrument: decision_create → central observe (best-effort). | [src](../../../core/services/behavioral_decisions.py#L138) |
| function | `_recently_revoked` | `(normalized)` | En revokeret beslutning med samme direktiv, revokeret for nylig. | [src](../../../core/services/behavioral_decisions.py#L160) |
| function | `_dedup_result` | `(existing, reason, source_type)` | Returnér den række der allerede dækker direktivet — uden at oprette. | [src](../../../core/services/behavioral_decisions.py#L171) |
| function | `create_decision` | `(*, directive, rationale=…, trigger_cue=…, priority=…, source_record_id=…, source_type=…, created_by=…)` | — | [src](../../../core/services/behavioral_decisions.py#L195) |
| function | `review_decision` | `(*, decision_id, verdict, note=…, evidence=…)` | — | [src](../../../core/services/behavioral_decisions.py#L243) |
| function | `update_decision` | `(decision_id, *, directive=…, rationale=…, trigger_cue=…, trigger_name=…, priority=…, status=…, revoked_reason=…, revoked_evidence=…)` | Update a decision's mutable fields (None = unchanged, "" = cleared). | [src](../../../core/services/behavioral_decisions.py#L293) |
| function | `change_status` | `(decision_id, new_status, *, reason=…, evidence=…)` | — | [src](../../../core/services/behavioral_decisions.py#L347) |
| function | `revoke_decision` | `(decision_id, *, reason=…, evidence=…)` | Træk en beslutning tilbage — MED sin grund. | [src](../../../core/services/behavioral_decisions.py#L375) |
| function | `delete_decision` | `(decision_id)` | — | [src](../../../core/services/behavioral_decisions.py#L415) |
| function | `get_decision` | `(decision_id)` | — | [src](../../../core/services/behavioral_decisions.py#L425) |
| function | `get_decision_with_reviews` | `(decision_id, *, review_limit=…)` | — | [src](../../../core/services/behavioral_decisions.py#L429) |
| function | `list_active_decisions` | `(*, limit=…)` | — | [src](../../../core/services/behavioral_decisions.py#L456) |
| function | `list_all_decisions` | `(*, limit=…)` | — | [src](../../../core/services/behavioral_decisions.py#L460) |
| function | `_idf` | `(ord_, freq, antal)` | Invers dokument-frekvens: sjældne ord vejer tungt, hyppige vejer næsten intet. | [src](../../../core/services/behavioral_decisions.py#L495) |
| function | `score_decision_relevance` | `(decision, *, context_text=…, context_tools=…, ord_frekvens=…, antal_beslutninger=…)` | Hvor relevant er denne beslutning for den aktuelle tur — og hvorfor? | [src](../../../core/services/behavioral_decisions.py#L512) |
| function | `select_relevant_decisions` | `(*, max_items=…, context_text=…, context_tools=…, context_age_seconds=…)` | Vælg de mest relevante aktive beslutninger for den aktuelle tur. | [src](../../../core/services/behavioral_decisions.py#L645) |
| function | `format_active_decisions_for_heartbeat` | `(*, max_items=…, context_text=…, context_tools=…, context_age_seconds=…)` | Compact line of the most RELEVANT active commitments for this turn. | [src](../../../core/services/behavioral_decisions.py#L796) |
| function | `get_stats` | `()` | — | [src](../../../core/services/behavioral_decisions.py#L855) |

## `core/services/besked_run_kobling.py`
_Hvilket run skrev denne besked? — så klienten ikke skal gætte ud fra prosa._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_laes` | `()` | — | [src](../../../core/services/besked_run_kobling.py#L84) |
| function | `noter` | `(message_id, run_id)` | Husk at ``run_id`` skrev ``message_id``. Self-safe: kaster aldrig. | [src](../../../core/services/besked_run_kobling.py#L91) |
| function | `run_for` | `(message_id)` | Run'et der skrev beskeden, eller "" hvis vi ikke ved det. | [src](../../../core/services/besked_run_kobling.py#L123) |
| function | `skrev_run` | `(run_id)` | Har DETTE run persisteret mindst én besked? | [src](../../../core/services/besked_run_kobling.py#L139) |
| function | `beskeder_for` | `(run_id)` | Message-id'erne DETTE run skrev (ældste først), eller [] når ukendt. | [src](../../../core/services/besked_run_kobling.py#L168) |
| function | `antal` | `()` | Hvor mange koblinger der huskes nu. Til test og diagnostik. | [src](../../../core/services/besked_run_kobling.py#L180) |
| function | `ryd` | `()` | Tøm kortet. Kun til test — ingen produktionsvej rydder det. | [src](../../../core/services/besked_run_kobling.py#L188) |

## `core/services/body_memory.py`
_Body Memory — Jarvis' kropslige erindringer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/body_memory.py#L51) |
| function | `_save` | `(snapshots)` | — | [src](../../../core/services/body_memory.py#L61) |
| function | `_fornemmelse` | `(fakta, belastning)` | Giver (ord, styrke, begrundelse) ud fra kroppens faktiske tal. | [src](../../../core/services/body_memory.py#L70) |
| function | `record_body_snapshot` | `(context, sensation=…, intensity=…)` | Gem en kropslig erindring. Kaster aldrig. | [src](../../../core/services/body_memory.py#L88) |
| function | `describe_body_memory` | `()` | — | [src](../../../core/services/body_memory.py#L124) |
| function | `format_body_for_prompt` | `()` | — | [src](../../../core/services/body_memory.py#L133) |
| function | `reset_body_memory` | `()` | — | [src](../../../core/services/body_memory.py#L138) |
| function | `build_body_memory_surface` | `()` | — | [src](../../../core/services/body_memory.py#L142) |
| function | `tick` | `(_seconds=…)` | Hjerteslags-krog: gem en erindring naar kroppen SKIFTER. | [src](../../../core/services/body_memory.py#L152) |

## `core/services/booking_dedup.py`
_Én nøgle for «er dette allerede booket?»._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `noegle` | `(tekst)` | Indholdet uden form: små bogstaver, ingen tegnsætning, ét mellemrum. | [src](../../../core/services/booking_dedup.py#L36) |
| function | `til_tid` | `(vaerdi)` | ISO-streng eller datetime → tidszone-bevidst datetime. Ellers ``None``. | [src](../../../core/services/booking_dedup.py#L43) |
| function | `find_dublet` | `(*, tekst, tid, eksisterende, tekst_felt, tid_felt, vindue_minutter=…, session=…, session_felt=…)` | Returnér den post der allerede DÆKKER denne booking, eller ``None``. | [src](../../../core/services/booking_dedup.py#L56) |

## `core/services/boredom_curiosity_bridge.py`
_Boredom to Curiosity Bridge — transforms boredom into curiosity._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Curiosity` | `` | A curiosity that emerges from boredom. | [src](../../../core/services/boredom_curiosity_bridge.py#L23) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/boredom_curiosity_bridge.py#L49) |
| function | `_fra_raa` | `(raa)` | — | [src](../../../core/services/boredom_curiosity_bridge.py#L53) |
| function | `_alder_s` | `(c, nu)` | — | [src](../../../core/services/boredom_curiosity_bridge.py#L68) |
| function | `_levende` | `(cs, nu=…)` | — | [src](../../../core/services/boredom_curiosity_bridge.py#L76) |
| function | `_synk` | `()` | Hent fra disk hvis filen er aendret siden sidste laesning. | [src](../../../core/services/boredom_curiosity_bridge.py#L81) |
| function | `_gem` | `()` | — | [src](../../../core/services/boredom_curiosity_bridge.py#L111) |
| function | `add_boredom` | `(duration)` | Add boredom based on elapsed duration. | [src](../../../core/services/boredom_curiosity_bridge.py#L124) |
| function | `_spawn_curiosity` | `()` | Spawn a curiosity when boredom is high enough. | [src](../../../core/services/boredom_curiosity_bridge.py#L185) |
| function | `should_spawn_curiosity` | `()` | Check if curiosity should spawn based on boredom level. | [src](../../../core/services/boredom_curiosity_bridge.py#L225) |
| function | `get_curiosity_prompt` | `()` | Get the most relevant curiosity prompt. | [src](../../../core/services/boredom_curiosity_bridge.py#L231) |
| function | `get_active_curiosities` | `()` | Get all active curiosities. | [src](../../../core/services/boredom_curiosity_bridge.py#L242) |
| function | `clear_curiosities` | `()` | Clear all active curiosities. | [src](../../../core/services/boredom_curiosity_bridge.py#L257) |
| function | `reset_boredom_curiosity_bridge` | `()` | Reset boredom curiosity bridge state (for testing). | [src](../../../core/services/boredom_curiosity_bridge.py#L266) |
| function | `get_boredom_curiosity_state` | `()` | Get current state of boredom curiosity bridge. | [src](../../../core/services/boredom_curiosity_bridge.py#L279) |
| function | `build_boredom_curiosity_bridge_surface` | `()` | Build MC surface for boredom curiosity bridge. | [src](../../../core/services/boredom_curiosity_bridge.py#L290) |

## `core/services/boredom_engine.py`
_Boredom Engine — productive restlessness as first-class experience._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `reset_boredom_state` | `()` | Forget all measurements (test isolation / explicit restart). | [src](../../../core/services/boredom_engine.py#L81) |
| function | `_evaluate` | `(now)` | — | [src](../../../core/services/boredom_engine.py#L88) |
| function | `update_boredom_state` | `(*, idle_hours=…, tick_monotony=…, novelty_score=…, open_loop_count=…, unavailable=…, source=…, now=…)` | Record the fields the caller measured and return the derived state. | [src](../../../core/services/boredom_engine.py#L177) |
| function | `get_boredom_state` | `(*, now=…)` | Read the derived state. A read is an observation, never a write. | [src](../../../core/services/boredom_engine.py#L232) |
| function | `build_boredom_surface` | `()` | — | [src](../../../core/services/boredom_engine.py#L253) |

## `core/services/boundary_awareness.py`
_Boundary Awareness — "Where do I end?"_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_boundary_model` | `()` | Build Jarvis' sense of his own boundaries. | [src](../../../core/services/boundary_awareness.py#L8) |
| function | `build_boundary_awareness_surface` | `()` | — | [src](../../../core/services/boundary_awareness.py#L37) |

## `core/services/bounded_action_continuity_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_bounded_action_continuity_surface` | `(tool_intent_surface, *, awareness_surface=…)` | — | [src](../../../core/services/bounded_action_continuity_runtime.py#L12) |
| function | `_derive_current_action_continuity_surface` | `(tool_intent_surface, *, awareness_surface)` | — | [src](../../../core/services/bounded_action_continuity_runtime.py#L40) |
| function | `_derive_followup_from_awareness` | `(*, execution_state, action_type, action_target, awareness_surface)` | — | [src](../../../core/services/bounded_action_continuity_runtime.py#L143) |
| function | `_derive_continuity_state` | `(*, execution_state, followup_state)` | — | [src](../../../core/services/bounded_action_continuity_runtime.py#L243) |
| function | `_continuity_id` | `(*, action_type, action_target, action_summary, action_outcome, approval_resolved_at, approval_source)` | — | [src](../../../core/services/bounded_action_continuity_runtime.py#L267) |
| function | `_default_action_continuity_surface` | `()` | — | [src](../../../core/services/bounded_action_continuity_runtime.py#L291) |
| function | `_normalize_action_continuity_surface` | `(surface)` | — | [src](../../../core/services/bounded_action_continuity_runtime.py#L323) |
| function | `_merge_unique` | `(left, right)` | — | [src](../../../core/services/bounded_action_continuity_runtime.py#L337) |

## `core/services/bounded_mutation_intent_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_bounded_mutation_intent_surface` | `(intent_surface, *, awareness_surface)` | — | [src](../../../core/services/bounded_mutation_intent_runtime.py#L25) |
| function | `_build_write_proposal_surface` | `(*, classification, mutation_near, intent_state, intent_type, approval_scope, target_files, target_paths, repo_scope, system_scope, sudo_required, mutation_critical)` | — | [src](../../../core/services/bounded_mutation_intent_runtime.py#L127) |
| function | `_derive_write_proposal_confidence` | `(*, proposal_type, target_files, repo_scope, system_scope)` | — | [src](../../../core/services/bounded_mutation_intent_runtime.py#L224) |
| function | `_write_proposal_reason` | `(*, proposal_type, approval_scope, target_files, repo_scope, system_scope, sudo_required, intent_type)` | — | [src](../../../core/services/bounded_mutation_intent_runtime.py#L240) |
| function | `_derive_classification` | `(*, intent_state, intent_type, approval_scope, awareness_surface, repo_observation)` | — | [src](../../../core/services/bounded_mutation_intent_runtime.py#L275) |
| function | `_derive_targets` | `(repo_observation)` | — | [src](../../../core/services/bounded_mutation_intent_runtime.py#L310) |
| function | `_derive_repo_mutation_scope` | `(*, classification, approval_scope, repo_observation)` | — | [src](../../../core/services/bounded_mutation_intent_runtime.py#L327) |
| function | `_derive_system_mutation_scope` | `(*, classification, approval_scope, intent_type)` | — | [src](../../../core/services/bounded_mutation_intent_runtime.py#L342) |
| function | `_derive_sudo_required` | `(*, classification, approval_scope, intent_type)` | — | [src](../../../core/services/bounded_mutation_intent_runtime.py#L355) |
| function | `_derive_deleted_paths` | `(repo_observation)` | — | [src](../../../core/services/bounded_mutation_intent_runtime.py#L367) |
| function | `_derive_modified_paths` | `(repo_observation)` | — | [src](../../../core/services/bounded_mutation_intent_runtime.py#L371) |
| function | `_derive_untracked_paths` | `(repo_observation)` | — | [src](../../../core/services/bounded_mutation_intent_runtime.py#L375) |
| function | `_bounded_path_list` | `(value)` | — | [src](../../../core/services/bounded_mutation_intent_runtime.py#L379) |
| function | `_approval_required_mutation_capability_summary` | `()` | — | [src](../../../core/services/bounded_mutation_intent_runtime.py#L385) |
| function | `_unique` | `(values)` | — | [src](../../../core/services/bounded_mutation_intent_runtime.py#L403) |

## `core/services/bounded_repo_tools_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_bounded_repo_tool_execution_surface` | `(intent_surface, *, awareness_surface=…)` | — | [src](../../../core/services/bounded_repo_tools_runtime.py#L14) |
| function | `_build_bounded_repo_tool_execution_surface` | `(intent_surface, *, awareness_surface)` | — | [src](../../../core/services/bounded_repo_tools_runtime.py#L40) |
| function | `_allowed_operation` | `(intent_type)` | — | [src](../../../core/services/bounded_repo_tools_runtime.py#L145) |
| function | `_inspect_repo_status` | `(*, repo_root, intent_target)` | — | [src](../../../core/services/bounded_repo_tools_runtime.py#L175) |
| function | `_inspect_working_tree` | `(*, repo_root, intent_target)` | — | [src](../../../core/services/bounded_repo_tools_runtime.py#L198) |
| function | `_inspect_local_changes` | `(*, repo_root, intent_target)` | — | [src](../../../core/services/bounded_repo_tools_runtime.py#L219) |
| function | `_inspect_upstream_divergence` | `(*, repo_root, intent_target)` | — | [src](../../../core/services/bounded_repo_tools_runtime.py#L236) |
| function | `_request_bounded_diagnostic` | `(*, repo_root, intent_target)` | — | [src](../../../core/services/bounded_repo_tools_runtime.py#L268) |
| function | `_git_status_observation` | `(repo_root)` | — | [src](../../../core/services/bounded_repo_tools_runtime.py#L293) |
| function | `_run_git_command` | `(repo_root, args)` | — | [src](../../../core/services/bounded_repo_tools_runtime.py#L374) |
| function | `_trim_lines` | `(value)` | — | [src](../../../core/services/bounded_repo_tools_runtime.py#L392) |
| function | `_safe_int` | `(value)` | — | [src](../../../core/services/bounded_repo_tools_runtime.py#L396) |
| function | `_merge_unique` | `(primary, secondary)` | — | [src](../../../core/services/bounded_repo_tools_runtime.py#L403) |

## `core/services/bounded_workspace_write_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_bounded_workspace_write_execution_surface` | `()` | — | [src](../../../core/services/bounded_workspace_write_runtime.py#L7) |

## `core/services/brain_archive.py`
_Arkivering uden for glemselsreglerne: undtagelser og genoprettelse._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `er_undtaget` | `(entry)` | Skal posten springes over af de automatiske arkiverere? Dict eller BrainEntry. | [src](../../../core/services/brain_archive.py#L24) |
| function | `sql_ikke_undtaget` | `()` | WHERE-led der holder undtagne poster UDE af en kandidatpulje. Uden det fylder de | [src](../../../core/services/brain_archive.py#L30) |
| function | `restore_entry` | `(entry_id, *, now=…)` | Hent en arkiveret post tilbage: «restored» | «not-archived» | «unknown». | [src](../../../core/services/brain_archive.py#L36) |
| function | `restore_exempt_archived` | `()` | Hent ALLE arkiverede poster med et undtaget tag tilbage. Idempotent. | [src](../../../core/services/brain_archive.py#L79) |

## `core/services/brain_edge_worker.py`
_Kant-udledningen for en ny hjerne-post flyttes ud af værktøjets ventetid._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_arbejd` | `()` | — | [src](../../../core/services/brain_edge_worker.py#L58) |
| function | `koesaet` | `(entry_id, now=…)` | Læg en post i kø til kant-udledning. `False` = køen er fuld. | [src](../../../core/services/brain_edge_worker.py#L74) |
| function | `venter` | `()` | Hvor mange poster der står i kø. Til test og til at se hvor langt bagud. | [src](../../../core/services/brain_edge_worker.py#L100) |

## `core/services/brain_embeddings.py`
_Embedding generation and float32 serialization for Jarvis Brain._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_brain_embed_provider` | `()` | Hvilken embedder brain-fladen bruger. Tom/ukendt → nomic (uændret). | [src](../../../core/services/brain_embeddings.py#L29) |
| function | `_brain_embed_model_name` | `()` | Navnet på den model brain-embedderen bruger lige nu — til cache-guards. | [src](../../../core/services/brain_embeddings.py#L42) |
| function | `_http_session` | `()` | Genbrugt forbindelse (keep-alive): undgaar TLS-haandtryk (ca. 100 ms) ved hvert kald. | [src](../../../core/services/brain_embeddings.py#L72) |
| function | `_breaker_open` | `()` | — | [src](../../../core/services/brain_embeddings.py#L85) |
| function | `_breaker_record` | `(ok)` | — | [src](../../../core/services/brain_embeddings.py#L91) |
| function | `_retry_delay` | `(resp, attempt)` | Vent efter ``Retry-After`` hvis udbyderen sagde det, ellers 2^forsoeg sekunder — dog højst 30. | [src](../../../core/services/brain_embeddings.py#L107) |
| function | `_taell_nulvektorer` | `(antal, aarsag)` | — | [src](../../../core/services/brain_embeddings.py#L124) |
| function | `_openai_embed_texts_checked` | `(texts)` | Som ``_openai_embed_texts``, men siger ogsaa HVILKE vektorer der er aegte. En fejlet tekst faar en | [src](../../../core/services/brain_embeddings.py#L136) |
| function | `_openai_embed_texts` | `(texts)` | Embed via OpenAI `text-embedding-3-large` (3072-dim float32). | [src](../../../core/services/brain_embeddings.py#L204) |
| function | `_persist_enabled` | `()` | — | [src](../../../core/services/brain_embeddings.py#L213) |
| function | `_openai_embed_cached` | `(texts)` | OpenAI-embedding med en proces-cache, som ALDRIG gemmer en fejlet (nul-)vektor. | [src](../../../core/services/brain_embeddings.py#L219) |
| function | `_brain_embed_texts` | `(texts)` | Brain-fladens batch-embedder: OpenAI når `brain_embed_provider=openai`, | [src](../../../core/services/brain_embeddings.py#L261) |
| function | `_brain_embed_text` | `(text)` | — | [src](../../../core/services/brain_embeddings.py#L271) |
| function | `_embed_text` | `(text)` | Wrapper around eksisterende embedder. Override in tests via monkeypatch. | [src](../../../core/services/brain_embeddings.py#L275) |
| function | `_embed_texts` | `(texts)` | Batch-variant af _embed_text: ÉT ollama round-trip for hele listen (via | [src](../../../core/services/brain_embeddings.py#L290) |
| function | `_embedding_to_blob` | `(v)` | — | [src](../../../core/services/brain_embeddings.py#L307) |
| function | `_embedding_from_blob` | `(blob, dim)` | — | [src](../../../core/services/brain_embeddings.py#L311) |

