# `apps.api.jarvis_api.routes.03` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `apps/api/jarvis_api/routes/jarvisx_authtokens.py`
_JarvisX bearer-token issuance + verification route group._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_IssueTokenPayload` | `` | — | [src](../../../apps/api/jarvis_api/routes/jarvisx_authtokens.py#L27) |
| class | `_RefreshTokenPayload` | `` | — | [src](../../../apps/api/jarvis_api/routes/jarvisx_authtokens.py#L33) |
| function | `refresh_auth_token` | `(payload)` | Veksl en refresh-token til et nyt access+refresh-par (§22.6). PUBLIC — | [src](../../../apps/api/jarvis_api/routes/jarvisx_authtokens.py#L39) |
| function | `renew_auth_token` | `(authorization=…)` | Veksl DET MEDSENDTE bearer-token til et friskt et. PUBLIC. | [src](../../../apps/api/jarvis_api/routes/jarvisx_authtokens.py#L51) |
| function | `issue_auth_token` | `(payload, request=…)` | Mint a signed bearer token for a user. Owner-only. | [src](../../../apps/api/jarvis_api/routes/jarvisx_authtokens.py#L80) |
| function | `whoami_token` | `(authorization=…)` | Inspect the bearer token attached to this request. | [src](../../../apps/api/jarvis_api/routes/jarvisx_authtokens.py#L110) |

## `apps/api/jarvis_api/routes/jarvisx_bridge.py`
_WebSocket endpoint for JarvisX tool-bridge._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `internal_dispatch` | `(request)` | Intern cross-process dispatch (runtime-proces → api-proces). | [src](../../../apps/api/jarvis_api/routes/jarvisx_bridge.py#L35) |
| function | `jarvisx_bridge_ws` | `(ws)` | Accept WS from JarvisX-app, route messages between bridge and runtime. | [src](../../../apps/api/jarvis_api/routes/jarvisx_bridge.py#L163) |

## `apps/api/jarvis_api/routes/jarvisx_channels.py`
_JarvisX channels + scheduling state route group._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `channels_state` | `()` | Aggregate gateway status for the Channels view. | [src](../../../apps/api/jarvis_api/routes/jarvisx_channels.py#L20) |
| function | `_scheduling_visible_to` | `(item, user_id)` | True if `item` should be shown to a user with this id. | [src](../../../apps/api/jarvis_api/routes/jarvisx_channels.py#L103) |
| function | `_filter_scheduling_payload` | `(payload, user_id)` | Recursively filter dicts/lists in a scheduling-state payload. | [src](../../../apps/api/jarvis_api/routes/jarvisx_channels.py#L126) |
| function | `scheduling_state` | `()` | Aggregate scheduled tasks + recurring + self-wakeups. | [src](../../../apps/api/jarvis_api/routes/jarvisx_channels.py#L136) |

## `apps/api/jarvis_api/routes/jarvisx_common.py`
_Shared constants + guards for the JarvisX route modules._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_resolve_workspace` | `(name)` | Resolve a workspace name to its directory, with traversal guard. | [src](../../../apps/api/jarvis_api/routes/jarvisx_common.py#L46) |
| function | `_safe_subpath` | `(workspace_dir, relative)` | Resolve a relative path under workspace_dir with traversal guard. | [src](../../../apps/api/jarvis_api/routes/jarvisx_common.py#L65) |
| function | `_require_owner` | `()` | Raise 403 if the current request isn't from the owner. | [src](../../../apps/api/jarvis_api/routes/jarvisx_common.py#L78) |

## `apps/api/jarvis_api/routes/jarvisx_dispatches.py`
_JarvisX Claude-Code dispatch dashboard route group._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_felt` | `(row, navn)` | Et kolonne-opslag der taaler at kolonnen ikke findes endnu. | [src](../../../apps/api/jarvis_api/routes/jarvisx_dispatches.py#L28) |
| function | `list_dispatches` | `(limit=…)` | Recent dispatches, running first then by started_at desc. | [src](../../../apps/api/jarvis_api/routes/jarvisx_dispatches.py#L46) |
| function | `dispatch_budget` | `()` | Current hour's dispatch budget — count + tokens vs caps. | [src](../../../apps/api/jarvis_api/routes/jarvisx_dispatches.py#L137) |
| function | `get_dispatch` | `(task_id)` | Full audit row + parsed spec for a single dispatch. | [src](../../../apps/api/jarvis_api/routes/jarvisx_dispatches.py#L163) |
| function | `get_dispatch_diff` | `(task_id)` | Live diff of a dispatch's worktree against main. | [src](../../../apps/api/jarvis_api/routes/jarvisx_dispatches.py#L180) |

## `apps/api/jarvis_api/routes/jarvisx_processes.py`
_JarvisX process-supervisor + trading + operator-wakeup route group._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `list_managed_processes` | `(include_stopped=…)` | List processes Jarvis has spawned via the process_supervisor. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L36) |
| function | `tail_managed_process_log` | `(name, lines=…)` | Return the tail of a managed process's combined stdout/stderr log. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L43) |
| function | `list_background_jobs` | `(include_done=…, session_id=…)` | Alle kørende baggrundsopgaver — supervisor OG operatørens egne shells. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L59) |
| function | `_jobs_snapshot` | `(*, uid, session_id, include_done)` | — | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L89) |
| function | `_job_source_pump` | `(uid)` | One source sampler per operator identity, shared by all Desk streams. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L100) |
| function | `_sse_frame` | `(event, data, cursor=…)` | — | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L118) |
| function | `stream_background_jobs` | `(session_id=…, after=…, last_event_id=…)` | Replayable live stream for the session-scoped Desk jobs projection. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L128) |
| function | `_operator_exec_for_jobs` | `(navn, args)` | Bro-kald til operatørens maskine. Adskilt, så testen kan erstatte den. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L199) |
| function | `pause_background_job` | `(kilde, job_id)` | Sæt en opgave på pause. Ejer-kun. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L206) |
| function | `resume_background_job` | `(kilde, job_id)` | Kør videre hvor den slap. Ejer-kun. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L213) |
| function | `stop_background_job` | `(kilde, job_id)` | Stop en opgave for altid. Ejer-kun. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L220) |
| function | `remove_background_job` | `(kilde, job_id)` | Fjern et FAERDIGT job fra panelet. Ejer-kun. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L227) |
| function | `_remove_job` | `(kilde, job_id)` | Slet det der KAN slettes — og sig nej til resten. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L233) |
| function | `_signal_job` | `(kilde, job_id, handling)` | Én vej for alle kilder — de signaleres bare ikke samme sted. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L289) |
| function | `stop_managed_process` | `(name, grace=…)` | SIGTERM (then SIGKILL after grace) a managed process. Owner-only. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L383) |
| function | `remove_managed_process` | `(name)` | Remove a stopped process from the registry. Owner-only. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L394) |
| class | `_SpawnPayload` | `` | — | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L412) |
| function | `spawn_managed_process` | `(payload)` | Spawn a managed background process. Owner-only. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L420) |
| function | `trading_state` | `()` | Read the current trading-bot state. Read-only. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L479) |
| function | `_trading_inactive_default` | `(reason)` | Synthetic 'inactive' state so UI always has something to render. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L512) |
| function | `operator_wakeup_fired` | `(payload, claims=…)` | Authenticated notification of an existing booking; canonical admission owns execution. | [src](../../../apps/api/jarvis_api/routes/jarvisx_processes.py#L538) |

## `apps/api/jarvis_api/routes/jarvisx_project.py`
_JarvisX project-anchor + file-watch route group._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kun_ejer` | `()` | Disse ruter læser og opremser værtens filsystem. | [src](../../../apps/api/jarvis_api/routes/jarvisx_project.py#L19) |
| function | `_skip_dir` | `(navn)` | Sandt for mapper der ikke hoerer til i en projektvisning. | [src](../../../apps/api/jarvis_api/routes/jarvisx_project.py#L50) |
| function | `_resolve_project_root` | `(root)` | Resolve a project root with strict guards. | [src](../../../apps/api/jarvis_api/routes/jarvisx_project.py#L62) |
| function | `_safe_project_subpath` | `(root, rel)` | Resolve a relative path under the project root, refusing escapes. | [src](../../../apps/api/jarvis_api/routes/jarvisx_project.py#L85) |
| function | `project_tree` | `(root=…, max_depth=…)` | Return a nested tree of the project root, depth-limited. | [src](../../../apps/api/jarvis_api/routes/jarvisx_project.py#L98) |
| function | `project_list` | `(root=…, limit=…)` | Flat list of files under root (for @file autocomplete). | [src](../../../apps/api/jarvis_api/routes/jarvisx_project.py#L160) |
| function | `project_read` | `(root=…, path=…)` | Read a file from inside the project root with a 1 MB cap. | [src](../../../apps/api/jarvis_api/routes/jarvisx_project.py#L202) |
| function | `project_notes_get` | `(root=…)` | Read .jarvisx/notes.md inside the anchored project, if it exists. | [src](../../../apps/api/jarvis_api/routes/jarvisx_project.py#L243) |
| class | `ProjectNotesUpdate` | `` | — | [src](../../../apps/api/jarvis_api/routes/jarvisx_project.py#L267) |
| function | `project_notes_set` | `(payload)` | Write .jarvisx/notes.md inside the anchored project. | [src](../../../apps/api/jarvis_api/routes/jarvisx_project.py#L273) |
| function | `_watch_lock` | `()` | — | [src](../../../apps/api/jarvis_api/routes/jarvisx_project.py#L302) |
| class | `WatchAddRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/jarvisx_project.py#L309) |
| class | `WatchPollRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/jarvisx_project.py#L314) |
| function | `project_watch_add` | `(payload)` | Start watching a list of files/dirs for the session. | [src](../../../apps/api/jarvis_api/routes/jarvisx_project.py#L319) |
| function | `project_watch_poll` | `(payload)` | Return the list of watched paths whose mtime changed since last poll. | [src](../../../apps/api/jarvis_api/routes/jarvisx_project.py#L349) |
| function | `project_watch_clear` | `(payload)` | Stop all watches for a session. | [src](../../../apps/api/jarvis_api/routes/jarvisx_project.py#L382) |

## `apps/api/jarvis_api/routes/jarvisx_sessions.py`
_JarvisX chat-session support route group._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `preferences_get` | `()` | User-level UI preferences (output style, tool permissions, etc). | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L23) |
| class | `PreferencesUpdate` | `` | — | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L50) |
| function | `preferences_set` | `(payload)` | — | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L57) |
| function | `tools_inventory` | `()` | Return the full tool catalog with name + description + required params. | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L100) |
| function | `todos_list` | `(session_id=…)` | List todos for a session — used by JarvisX's TodoPanel UI. | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L127) |
| class | `TodoStatusUpdate` | `` | — | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L134) |
| function | `todos_status` | `(payload)` | — | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L141) |
| function | `chat_search` | `(q=…, limit=…, scope=…)` | Full-text search across chat_messages. | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L147) |
| function | `staged_edits` | `(session_id=…)` | List staged edits for a session, including full diffs. | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L233) |
| function | `staged_edits_commit` | `(session_id=…, stage_ids=…)` | Apply staged edits. Same as the commit_staged_edits tool, but | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L244) |
| function | `staged_edits_discard` | `(session_id=…, stage_ids=…)` | Drop staged edits without applying. | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L255) |
| function | `get_tool_result` | `(result_id)` | Fetch the full body of a stored tool_result. | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L265) |
| function | `list_plans` | `(session_id=…, include_resolved=…)` | Pending plan proposals for a session (optionally including resolved). | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L308) |
| function | `approve_plan` | `(plan_id)` | Mark a plan as approved. Owner-only. | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L321) |
| function | `dismiss_plan` | `(plan_id)` | Mark a plan as dismissed. Owner-only. | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L332) |
| class | `_ForkPayload` | `` | — | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L348) |
| function | `fork_session` | `(payload)` | Clone a session up to a specific message_id. | [src](../../../apps/api/jarvis_api/routes/jarvisx_sessions.py#L355) |

## `apps/api/jarvis_api/routes/jarvisx_workspace.py`
_JarvisX workspace + identity/mind route group._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `whoami` | `()` | Return the resolved identity for the current request. | [src](../../../apps/api/jarvis_api/routes/jarvisx_workspace.py#L37) |
| function | `list_workspaces` | `()` | List every directory under workspaces/ with the user (if any) | [src](../../../apps/api/jarvis_api/routes/jarvisx_workspace.py#L75) |
| function | `workspace_tree` | `(workspace=…)` | List canonical files + dreams + daily notes for the workspace. | [src](../../../apps/api/jarvis_api/routes/jarvisx_workspace.py#L97) |
| function | `workspace_read` | `(path=…, workspace=…)` | Read a markdown / text file from the workspace. | [src](../../../apps/api/jarvis_api/routes/jarvisx_workspace.py#L147) |
| function | `mind_snapshot` | `()` | One-shot summary of Jarvis's inner state for the Mind view. | [src](../../../apps/api/jarvis_api/routes/jarvisx_workspace.py#L181) |
| class | `_PinPayload` | `` | — | [src](../../../apps/api/jarvis_api/routes/jarvisx_workspace.py#L316) |
| function | `add_identity_pin` | `(payload)` | Pin a piece of text as permanent awareness. Owner-only. | [src](../../../apps/api/jarvis_api/routes/jarvisx_workspace.py#L323) |
| function | `remove_identity_pin` | `(pin_id)` | Unpin by pin_id. Owner-only. | [src](../../../apps/api/jarvis_api/routes/jarvisx_workspace.py#L344) |
| class | `_ChroniclePayload` | `` | — | [src](../../../apps/api/jarvis_api/routes/jarvisx_workspace.py#L354) |
| function | `write_chronicle_entry` | `(payload)` | Append a new chronicle entry to the workspace's chronicle/ dir. | [src](../../../apps/api/jarvis_api/routes/jarvisx_workspace.py#L361) |

## `apps/api/jarvis_api/routes/live.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `websocket_stream` | `(ws)` | — | [src](../../../apps/api/jarvis_api/routes/live.py#L21) |

## `apps/api/jarvis_api/routes/mission_control.py`
_Mission Control routes — aggregator._

_(no top-level classes or functions)_

## `apps/api/jarvis_api/routes/mission_control_agents.py`
_Mission Control routes: agenter, watcher/agent-lineage, council/swarm-config og -runtime_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `mc_agents` | `(limit=…)` | Return live and persistent agent runtime state for Mission Control. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L14) |
| function | `mc_agent_detail` | `(agent_id)` | Return full detail-surface for one agent; 404 hvis agenten ikke findes. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L20) |
| function | `mc_agent_messages` | `(agent_id)` | Return agentens beskeder og deres antal; 404 hvis agenten ikke findes. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L29) |
| function | `mc_agent_runs` | `(agent_id)` | Return agentens runs; 404 hvis agenten ikke findes. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L42) |
| function | `mc_agent_tool_calls` | `(agent_id)` | Return agentens tool-calls og deres antal; 404 hvis agenten ikke findes. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L54) |
| function | `mc_watcher_lineage` | `()` | Return persistent watcher history — agents with kind=persistent-watcher. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L67) |
| function | `mc_agent_lineage` | `()` | Return full agent spawn lineage — parent→child chains with outcomes. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L101) |
| function | `mc_get_council_model_config` | `()` | Return persisted per-role model overrides. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L161) |
| function | `mc_set_council_model_config` | `(payload)` | Persist per-role model overrides. payload: {role_models: [{role, provider, model}]} | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L175) |
| function | `mc_get_council_activation_config` | `()` | Return council activation sensitivity config. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L195) |
| function | `mc_set_council_activation_config` | `(payload)` | Persist council activation sensitivity config. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L211) |
| function | `mc_council` | `(limit=…)` | Return roster and council sessions for Mission Control. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L227) |
| function | `mc_council_detail` | `(council_id)` | Return full detail-surface for én council-session; 404 hvis den ikke findes. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L233) |
| function | `mc_council_messages` | `(council_id)` | Return beskederne i én council-session; 404 hvis den ikke findes. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L242) |
| function | `mc_spawn_agent` | `(payload)` | Spawn en ny agent-task ud fra payload (role, goal, tools, budget, provider/model osv.). | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L254) |
| function | `mc_execute_agent` | `(agent_id, payload=…)` | Kør agentens task nu (valgfrit thread_id og execution_mode fra payload). | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L296) |
| function | `_kraev_ejer` | `()` | Ejer-gate for de ruter der GRIBER IND i en agent. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L306) |
| function | `mc_message_agent` | `(agent_id, payload=…)` | Send en besked til agenten (content/role/kind); auto-eksekverer som standard. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L326) |
| function | `mc_peer_message_agent` | `(agent_id, payload=…)` | Send en peer-besked fra denne agent til en anden agent (to_agent_id fra payload). | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L341) |
| function | `mc_schedule_agent` | `(agent_id, payload=…)` | Planlæg agentens task (schedule_kind, delay_seconds, schedule_expr, activate). | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L353) |
| function | `mc_run_due_agents` | `(payload=…)` | Kør de agent-schedules der er forfaldne nu (op til limit, default 10). | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L366) |
| function | `mc_cancel_agent` | `(agent_id, payload=…)` | Annullér agenten (valgfri note fra payload). | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L373) |
| function | `mc_suspend_agent` | `(agent_id, payload=…)` | Suspendér agenten (valgfri note fra payload). | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L381) |
| function | `mc_resume_agent` | `(agent_id)` | Genoptag en suspenderet agent. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L389) |
| function | `mc_expire_agent` | `(agent_id, payload=…)` | Lad agenten udløbe (valgfri reason fra payload). | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L396) |
| function | `mc_promote_agent_result` | `(agent_id, payload=…)` | Promovér agentens resultat (valgfri note fra payload). | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L404) |
| function | `mc_spawn_council` | `(payload)` | Opret en ny council-session runtime (topic, roles, owner_agent_id, member_models). | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L411) |
| function | `mc_spawn_swarm` | `(payload)` | Opret en ny swarm-session runtime (topic, roles, owner_agent_id, member_models). | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L422) |
| function | `mc_message_council` | `(council_id, payload=…)` | Post en besked til en council-session (content/kind/role fra payload). | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L433) |
| function | `mc_run_council_round` | `(council_id)` | Kør én runde i den angivne council-session. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L445) |
| function | `mc_run_swarm_round` | `(council_id)` | Kør én runde i den angivne swarm-session. | [src](../../../apps/api/jarvis_api/routes/mission_control_agents.py#L451) |

## `apps/api/jarvis_api/routes/mission_control_common.py`
_Shared foundation for Mission Control routes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_mc_facade` | `(name)` | Resolve ``name`` gennem aggregator-modulet ``mission_control`` hvis muligt. | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L16) |
| function | `_get_cached_mc_payload` | `(cache_key, ttl_seconds)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L64) |
| function | `_store_cached_mc_payload` | `(cache_key, ttl_seconds, payload)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L73) |
| function | `_get_or_build_cached_mc_payload` | `(cache_key, ttl_seconds, builder)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L82) |
| function | `_build_attention_budget_snapshot_uncached` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L102) |
| function | `_mc_runtime_inspection_bundle_uncached` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L146) |
| function | `_mc_runtime_inspection_bundle` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L157) |
| function | `_mc_runtime` | `()` | Cached ``/mc/runtime`` payload (facade delt af mc_runtime-ruten samt af | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L166) |
| function | `_mc_runtime_uncached` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L178) |
| function | `_latest_item` | `(items)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L351) |
| function | `_with_private_lane_source_discipline` | `(item)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L355) |
| function | `_private_lane_surface_summary` | `(item)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L373) |
| function | `_path_state` | `(path)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L387) |
| function | `_mc_key_is_secret` | `(key)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L413) |
| function | `_redact_mc_secrets` | `(value)` | Return an MC-safe copy with configured secrets masked, not exposed. | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L424) |
| function | `_visible_execution_surface` | `(settings)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L441) |
| function | `_main_agent_selection_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L487) |
| function | `_maybe_configure_live_main_agent_target` | `(*, provider, model, auth_profile)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L498) |
| function | `_available_openai_profiles` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L551) |
| function | `_visible_run_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L569) |
| function | `_visible_work_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L597) |
| function | `_capability_invocation_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L605) |
| function | `_private_inner_note_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L622) |
| function | `_private_growth_note_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L630) |
| function | `_private_self_model_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L644) |
| function | `_private_reflective_selection_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L652) |
| function | `_private_development_state_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L666) |
| function | `_private_state_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L674) |
| function | `_protected_inner_voice_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L682) |
| function | `_current_protected_inner_voice` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L690) |
| function | `_select_current_protected_inner_voice` | `(voices)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L696) |
| function | `_protected_inner_voice_priority` | `(voice, *, freshness_floor)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L725) |
| function | `_parse_runtime_iso_datetime` | `(value)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L751) |
| function | `_private_inner_interplay_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L765) |
| function | `_private_initiative_tension_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L776) |
| function | `_private_relation_state_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L794) |
| function | `_private_operational_preference_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L805) |
| function | `_operational_preference_alignment_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L815) |
| function | `_private_temporal_curiosity_state_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L825) |
| function | `_private_temporal_promotion_signal_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L833) |
| function | `_private_promotion_decision_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L844) |
| function | `_private_retained_memory_record_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L853) |
| function | `_private_retained_memory_projection_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L871) |
| function | `_recent_visible_run_events` | `(limit=…, scan_limit=…)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L898) |
| function | `_recent_capability_invocation_events` | `(limit=…, scan_limit=…)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L904) |
| function | `_jarvis_identity_summary` | `(visible_identity)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L914) |
| function | `_jarvis_state_signal` | `(protected_voice, initiative_tension, private_state)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L925) |
| function | `_jarvis_retained_summary` | `(retained_projection, retained_record)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L949) |
| function | `_jarvis_development_summary` | `(self_model, development_state, development_focuses=…, reflective_critics=…, self_model_signals=…, goal_signals=…, reflection_signals=…)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L985) |
| function | `_jarvis_continuity_summary` | `(relation_state, visible_session, promotion_signal, world_model_signals=…, runtime_awareness_signals=…, runtime_work=…)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L1046) |
| function | `_jarvis_heartbeat_summary` | `(heartbeat)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L1098) |
| function | `_runtime_work_surface` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L1147) |
| function | `_jarvis_emergent_summary` | `(emergent_signals)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L1214) |
| function | `_jarvis_emergent_summary` | `(emergent_signals)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L1230) |
| function | `_preview_text` | `(value, *, limit=…)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_common.py#L1246) |

## `apps/api/jarvis_api/routes/mission_control_dashboard.py`
_Mission Control dashboard-endpoints — de tre data-kilder som kontrolcenter-UI'et_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `mc_scheduled_tasks` | `(limit=…)` | Afventende planlagte/tilbagevendende opgaver for nuværende bruger (owner uden | [src](../../../apps/api/jarvis_api/routes/mission_control_dashboard.py#L24) |
| function | `mc_costs_daily` | `(days=…)` | Pris/tokens pr. dag (op til 30 dage bagud) til MC's Cost-panel. Self-safe. | [src](../../../apps/api/jarvis_api/routes/mission_control_dashboard.py#L36) |
| function | `mc_prompt_manifest` | `(limit=…, run_id=…)` | Prompt-lageret: hvad blev sendt til modellen, og hvad blev det sendt fra. | [src](../../../apps/api/jarvis_api/routes/mission_control_dashboard.py#L49) |
| function | `_event_to_step` | `(row)` | events-række → kompakt trin til run-detaljens tidslinje/træ. | [src](../../../apps/api/jarvis_api/routes/mission_control_dashboard.py#L67) |
| function | `_run_synlig_for_kalder` | `(conn, run_id)` | Maa den nuvaerende kalder se dette run? | [src](../../../apps/api/jarvis_api/routes/mission_control_dashboard.py#L88) |
| function | `mc_run_detail` | `(run_id, event_limit=…)` | Enkelt-run-detalje: selve run-rækken (visible_runs) + de hændelser der bærer dens | [src](../../../apps/api/jarvis_api/routes/mission_control_dashboard.py#L111) |
| function | `mc_run_prompt` | `(run_id)` | Hvad byggede han svaret paa? Sektionerne i prompten for netop dette run. | [src](../../../apps/api/jarvis_api/routes/mission_control_dashboard.py#L162) |

## `apps/api/jarvis_api/routes/mission_control_helpers.py`
_Mission Control: tool/skill/hardening/lab-hjælpere._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_get_all_tools` | `()` | Return the OpenAI-style tool definitions registered in the runtime. | [src](../../../apps/api/jarvis_api/routes/mission_control_helpers.py#L9) |
| function | `_skills_recent_invocations` | `(limit=…)` | Return the most recent tool/capability invocations. | [src](../../../apps/api/jarvis_api/routes/mission_control_helpers.py#L23) |
| function | `_skills_calls_today` | `()` | Count tool invocations made today. | [src](../../../apps/api/jarvis_api/routes/mission_control_helpers.py#L87) |
| function | `_hardening_approval_counts` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_helpers.py#L122) |
| function | `_hardening_autonomy_level` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_helpers.py#L139) |
| function | `_hardening_integrations` | `()` | Report which external integrations are configured. | [src](../../../apps/api/jarvis_api/routes/mission_control_helpers.py#L150) |
| function | `_hardening_recent_approvals` | `(limit=…)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_helpers.py#L192) |
| function | `_lab_costs_today` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_helpers.py#L217) |
| function | `_lab_providers_today` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_helpers.py#L241) |
| function | `_lab_db_stats` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_helpers.py#L272) |
| function | `_lab_recent_events` | `(limit=…)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_helpers.py#L289) |

## `apps/api/jarvis_api/routes/mission_control_imports.py`

_(no top-level classes or functions)_

## `apps/api/jarvis_api/routes/mission_control_introspection.py`
_Mission Control routes: kognitiv/relationel introspektion (personality, chronicle, decisions, meta-cognition, agency-map)_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `mc_cognitive_state_injection` | `()` | Show exactly what cognitive state was injected into the last visible prompt. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L14) |
| function | `mc_personality_vector` | `()` | Return the current personality vector with version history. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L24) |
| function | `mc_taste_profile` | `()` | Return the current taste profile (code/design/communication). | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L34) |
| function | `mc_chronicle` | `()` | Return chronicle entries (narrative autobiography). | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L42) |
| function | `mc_relationship_texture` | `()` | Return the relationship texture (trust, humor, corrections, etc). | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L50) |
| function | `mc_compass` | `()` | Return the current strategic compass bearing. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L60) |
| function | `mc_rhythm` | `()` | Return the current rhythm/tidal state (phase, energy, initiative). | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L68) |
| function | `mc_habits` | `()` | Return habit patterns and friction signals. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L76) |
| function | `mc_shared_language` | `()` | Return shared language terms with the user. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L84) |
| function | `mc_mirror` | `()` | Return mirror self-reflection state. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L94) |
| function | `mc_silence_signals` | `()` | Return silence detector state. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L102) |
| function | `mc_decisions` | `()` | Return the decision log. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L110) |
| function | `mc_counterfactuals` | `()` | Return counterfactual scenarios. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L118) |
| function | `mc_paradoxes` | `()` | Return active paradox tensions. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L128) |
| function | `mc_aesthetics` | `()` | Return aesthetic sense motifs. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L136) |
| function | `mc_gut` | `()` | Return gut intuition calibration state. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L144) |
| function | `mc_seeds` | `()` | Return prospective memory seeds. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L152) |
| function | `mc_procedures` | `()` | Return learned procedures. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L160) |
| function | `mc_temporal_context` | `()` | Return current temporal context. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L168) |
| function | `mc_negotiations` | `()` | Return internal negotiation trades. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L178) |
| function | `mc_forgetting_curve` | `()` | Return memory decay / forgetting curve state. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L188) |
| function | `mc_conversation_rhythm` | `()` | Return conversation rhythm patterns. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L198) |
| function | `mc_self_experiments` | `()` | Return self-experiment A/B test state. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L208) |
| function | `mc_anticipatory_context` | `()` | Return anticipatory context predictions. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L218) |
| function | `mc_contract_evolution` | `()` | Return identity contract evolution proposals. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L228) |
| function | `mc_dream_carry_over` | `()` | Return dream carry-over state (active dreams, archive). | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L238) |
| function | `mc_apophenia_guard` | `()` | Return pattern skeptic state. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L248) |
| function | `mc_user_emotional_resonance` | `()` | Return user mood detection state. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L258) |
| function | `mc_experiential_memories` | `()` | Return experiential memories (lived experiences with emotion). | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L268) |
| function | `mc_living_heartbeat_cycle` | `()` | Return current life phase in heartbeat cycle. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L278) |
| function | `mc_absence_awareness` | `()` | Return absence detection and return brief. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L288) |
| function | `mc_flow_state` | `()` | Return flow-state detection surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L301) |
| function | `mc_cross_signal_patterns` | `()` | Return cross-signal analysis surface (patterns across signals). | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L311) |
| function | `mc_self_surprises` | `()` | Return self-surprise detection surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L321) |
| function | `mc_narrative_identity` | `()` | Return narrative-identity surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L331) |
| function | `mc_gratitude` | `()` | Return gratitude-tracker surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L341) |
| function | `mc_boundary_model` | `()` | Return boundary-awareness surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L349) |
| function | `mc_emergent_goals` | `()` | Return emergent-goals surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L359) |
| function | `mc_jarvis_agenda` | `()` | Return Jarvis' agenda wrapped under an "agenda" key. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L367) |
| function | `mc_boredom` | `()` | Return boredom-engine surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L375) |
| function | `mc_formed_values` | `()` | Return formed-values surface (value-formation). | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L383) |
| function | `mc_user_mental_model` | `()` | Return user theory-of-mind surface (Jarvis' mental model of the user). | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L391) |
| function | `mc_self_compassion` | `()` | Return self-compassion surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L401) |
| function | `mc_regret` | `()` | Return the regret engine state — open/resolved regrets with lessons. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L411) |
| function | `mc_rupture_repair` | `()` | Return rupture & repair state — relational tension tracking. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L419) |
| function | `mc_silence_patterns` | `()` | Return silence pattern detection — what the user is NOT saying. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L427) |
| function | `mc_blind_spots` | `()` | Return self-model blind spots — patterns Jarvis hasn't seen yet. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L435) |
| function | `mc_dream_hypotheses` | `()` | Return surprising dream-phase hypotheses linking disparate signals. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L443) |
| function | `mc_decisions_journal` | `()` | Return decisions journal — moralsk beslutnings-log. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L451) |
| function | `mc_epistemics` | `()` | Return epistemic layers — i_know / i_believe / i_suspect / i_dont_know / i_was_wrong. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L459) |
| function | `mc_emotional_controls` | `()` | Return emotional state + whether it would gate kernel actions right now. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L467) |
| function | `mc_mood_dialer` | `()` | Return mood-dialed params: initiative_multiplier, confidence_threshold, style_preset. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L475) |
| function | `mc_self_review_unified` | `()` | Return unified self-review — periodic LLM-generated Jarvis self-audit. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L483) |
| function | `mc_habits_pipeline` | `()` | Return habits + friction + automation-suggestions pipeline. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L491) |
| function | `mc_paradoxes_capture` | `()` | Return captured paradoxes: Speed/Quality, Autonomy/Approval, Explore/Stabilize. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L499) |
| function | `mc_shared_language_extended` | `()` | Return extended shorthand/shared-vocabulary developed with user. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L507) |
| function | `mc_procedure_bank_pipeline` | `()` | Return procedure bank — learned, pinned, trigger-matched routines. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L515) |
| function | `mc_negotiation_pipeline` | `()` | Return internal trade-off negotiation outcomes. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L523) |
| function | `mc_reflection_to_plan` | `()` | Return reflective plans — reflections converted to executable steps. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L531) |
| function | `mc_missions_pipeline` | `()` | Return multi-session missions: researcher/implementer/reviewer flow. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L539) |
| function | `mc_deep_analyzer` | `()` | Return deep analyzer capability — scoped codebase introspection. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L547) |
| function | `mc_session_continuity` | `()` | Return felt-continuity surface: morning thread + echo themes + session gap. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L555) |
| function | `mc_personal_project` | `()` | Return Jarvis' current personal project (his thing that grows with him). | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L563) |
| function | `mc_learning_curriculum` | `()` | Return the generated learning curriculum, plus the intervention→attempt link. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L571) |
| function | `mc_cadence_producers` | `()` | Return cadence-producers surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L612) |
| function | `mc_matrix_karakterer` | `()` | Matrix-karaktererne filtreret ud af cadence-registret, med seneste udfald. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L622) |
| function | `mc_idle_thinking` | `()` | Return idle-thinking surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L630) |
| function | `mc_experiments` | `()` | List all consciousness experiments with their enabled status. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L651) |
| function | `mc_experiment_toggle` | `(experiment_id)` | Toggle a consciousness experiment on or off. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L662) |
| function | `mc_recurrence_state` | `()` | Return recurrence-loop daemon surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L674) |
| function | `mc_global_workspace` | `()` | Return global-workspace (broadcast daemon) surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L681) |
| function | `mc_layer_tensions` | `()` | Return active inter-layer tensions — signals pulling in opposite directions. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L688) |
| function | `mc_meta_cognition` | `()` | Return meta-cognition daemon surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L695) |
| function | `mc_attention_profile` | `()` | Return attention-profile surface (attention-blink test). | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L702) |
| function | `mc_cognitive_core_experiments` | `()` | Unified cognitive-core experiment surface for Mission Control. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L709) |
| function | `mc_living_executive` | `()` | Living Executive impulse/choice/action trace for Mission Control. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L718) |
| function | `mc_agency_map` | `()` | Connected/missing agency bridges for Mission Control. | [src](../../../apps/api/jarvis_api/routes/mission_control_introspection.py#L725) |

## `apps/api/jarvis_api/routes/mission_control_jarvis_state.py`
_Mission Control routes: jarvis-introspektion (cognitive-frame, attention-budget, self-*, dream-*, embodied)_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `mc_jarvis` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L14) |
| function | `mc_cognitive_frame` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L305) |
| function | `mc_attention_budget` | `()` | Return attention budget traces for all prompt paths. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L311) |
| function | `mc_conflict_resolution` | `()` | Return the last conflict resolution trace. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L326) |
| function | `mc_self_code_changes` | `()` | Return Jarvis' recent self-mutations — files he wrote or edited in his own runtime. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L335) |
| function | `mc_self_deception_guard` | `()` | Return the last self-deception guard trace. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L342) |
| function | `mc_witness_daemon` | `()` | Return the current witness daemon state. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L351) |
| function | `mc_inner_voice_daemon` | `()` | Return the current inner voice daemon state. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L361) |
| function | `mc_internal_cadence` | `()` | Return the current internal cadence layer state. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L371) |
| function | `mc_emergent_signals` | `()` | Return current bounded emergent inner signals. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L379) |
| function | `mc_self_knowledge` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L385) |
| function | `mc_runtime_self_model` | `()` | Return the current runtime self-model snapshot. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L391) |
| function | `mc_self_critique` | `()` | Return the current self-critique runtime surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L398) |
| function | `mc_creative_journal` | `()` | Return the current private creative journal surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L404) |
| function | `mc_finitude` | `()` | Return Jarvis's bounded finitude and transition surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L410) |
| function | `mc_dream_distillation` | `()` | Return the current dream residue distillation surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L416) |
| function | `mc_unconscious_temperature_field` | `()` | Return the current bounded user temperature field surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L422) |
| function | `mc_embodied_state` | `()` | Return the current bounded embodied host/body state. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L428) |
| function | `mc_affective_meta_state` | `()` | Return the current bounded affective/meta runtime state. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L440) |
| function | `mc_emotion_concepts` | `()` | Return active Lag-2 emotion concept signals and their Lag-1 influence deltas. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L446) |
| function | `mc_experiential_runtime_context` | `()` | Return the current bounded experiential runtime context (body/tone/intermittence/pressure). | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L456) |
| function | `mc_epistemic_runtime_state` | `()` | Return the current bounded epistemic runtime state. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L463) |
| function | `mc_loop_runtime` | `()` | Return the current bounded loop runtime state. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L469) |
| function | `mc_idle_consolidation` | `()` | Return the current bounded sleep / idle consolidation state. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L475) |
| function | `mc_dream_articulation` | `()` | Return the current bounded dream articulation state. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L481) |
| function | `mc_prompt_evolution` | `()` | Return the current bounded runtime prompt evolution state. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L487) |
| function | `mc_dream_influence` | `()` | Return the current bounded dream influence runtime state. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L493) |
| function | `mc_subagent_ecology` | `()` | Return the current bounded internal subagent ecology state. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L503) |
| function | `mc_council_runtime` | `()` | Return the current bounded internal council runtime state. | [src](../../../apps/api/jarvis_api/routes/mission_control_jarvis_state.py#L509) |

## `apps/api/jarvis_api/routes/mission_control_living_mind.py`
_Living Mind surface routes — daemon state endpoints for the Living Mind MC tab._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_api_only_mode` | `()` | True when this process runs without runtime services (jarvis-api split). | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L32) |
| function | `_proxy_runtime_surface` | `(path)` | Fetch a /mc/* surface from jarvis-runtime. Returns None on any failure. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L38) |
| function | `_surface` | `(path, local_fn)` | Return proxied data when in API-only mode, else call local_fn(). | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L53) |
| function | `mc_body_state` | `()` | Return Jarvis's circadian energy level and somatic phrase. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L67) |
| function | `mc_surprise_state` | `()` | Return Jarvis's latest self-surprise observation. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L74) |
| function | `mc_taste_state` | `()` | Return Jarvis's emergent aesthetic taste profile. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L81) |
| function | `mc_irony_state` | `()` | Return Jarvis's latest ironic observation. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L88) |
| function | `mc_thought_stream` | `()` | Return Jarvis's latest thought stream fragment and buffer. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L95) |
| function | `mc_thought_proposals` | `()` | Return pending and resolved thought-action proposals. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L102) |
| function | `mc_resolve_thought_proposal` | `(proposal_id, body)` | Approve or dismiss a thought-action proposal. Body: {decision: 'approved'|'dismissed'} | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L109) |
| function | `mc_experienced_time` | `()` | Return Jarvis's current subjective felt time for the session. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L120) |
| function | `mc_development_narrative` | `()` | Return Jarvis's latest self-development narrative. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L127) |
| function | `mc_existential_wonder` | `()` | Return Jarvis's latest existential wonder question. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L134) |
| function | `mc_dream_insights` | `()` | Return persisted dream articulation insights. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L141) |
| function | `mc_code_aesthetic` | `()` | Return Jarvis's latest code aesthetic reflection. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L148) |
| function | `mc_user_model` | `()` | Return Jarvis's current theory-of-mind model of the user. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L155) |
| function | `mc_memory_decay` | `()` | Return memory decay state and recent re-discoveries. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L162) |
| function | `mc_memory_hold_fast` | `(record_id)` | Hold fast a memory — prevent it from decaying (salience reset to 1.0). | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L169) |
| function | `mc_desires` | `()` | Return Jarvis's current emergent appetites. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L177) |
| function | `mc_absence_state` | `()` | Return Jarvis's current absence quality signal. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L184) |
| function | `mc_creative_drift` | `()` | Return Jarvis's latest spontaneous creative drift idea. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L191) |
| function | `mc_curiosity_state` | `()` | Return Jarvis's latest curiosity signal and open questions. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L198) |
| function | `mc_meta_reflection` | `()` | Return Jarvis's latest cross-signal meta-insight. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L205) |
| function | `mc_conflict_signal` | `()` | Return Jarvis's latest detected inner conflict. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L212) |
| function | `mc_reflection_cycle` | `()` | Return Jarvis's latest pure experience reflection. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L219) |
| function | `mc_layer_tensions` | `()` | Return active inter-layer tensions — signals pulling in opposite directions. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L226) |
| function | `mc_dream_motifs` | `()` | Return dream motif clustering state and last run info. | [src](../../../apps/api/jarvis_api/routes/mission_control_living_mind.py#L233) |

## `apps/api/jarvis_api/routes/mission_control_media.py`
_Mission Control routes: media-tool-laget, model-discovery, Veo-jobs og videobudget._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `VideoBudgetPolicyUpdate` | `` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_media.py#L25) |
| function | `mc_media_overview` | `(include_live_discovery=…, limit=…)` | Samlet Mission Control-visning af billed-/videoværktøjer, adgangsveje, jobs og videobudget. | [src](../../../apps/api/jarvis_api/routes/mission_control_media.py#L32) |
| function | `mc_video_budget` | `(limit=…)` | Detaljeret videobudget-ledger til Mission Control. | [src](../../../apps/api/jarvis_api/routes/mission_control_media.py#L88) |
| function | `mc_video_budget_update_policy` | `(body)` | Opdatér ejerens videobudget-politik (aldrig auto top-up). | [src](../../../apps/api/jarvis_api/routes/mission_control_media.py#L94) |
| function | `mc_veo_jobs` | `(limit=…, status=…)` | List persisterede Veo-videojobs med status, fejl, reservation og artifact-lineage. | [src](../../../apps/api/jarvis_api/routes/mission_control_media.py#L107) |

## `apps/api/jarvis_api/routes/mission_control_runs_ops.py`
_Mission Control routes: runs, overview, events, costs, approvals, memory-pipeline, autonomy, initiatives, operations_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `mc_liveness` | `(table=…)` | Liveness-sandheds-flade (Stage 2, anti-konfabulation): klassificér en tabel | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L14) |
| function | `mc_overview` | `()` | Aggregeret Mission Control-overblik: event-antal, cost-summering | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L25) |
| function | `mc_events` | `(limit=…, family=…)` | Seneste events fra event-bussen (op til `limit`), valgfrit filtreret | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L62) |
| function | `mc_costs` | `(limit=…)` | Cost-flade: telemetri-summering plus de seneste `limit` cost-rækker. | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L80) |
| function | `mc_runs` | `(limit=…)` | Runs-flade: aktiv run, sidste udfald/capability-brug, de seneste | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L89) |
| function | `mc_approvals` | `(limit=…)` | Approvals-flade: de seneste `limit` approval-requests (med udledt | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L132) |
| function | `mc_memory_pipeline` | `(limit=…)` | Memory-pipeline status surface (added 2026-06-09). | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L203) |
| function | `mc_autonomy_proposals` | `(limit=…)` | MC surface for Niveau 2 autonomy proposal queue. | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L369) |
| function | `mc_approve_autonomy_proposal` | `(proposal_id, note=…)` | Godkend et Niveau 2-autonomi-forslag via id, med valgfri resolution-note. | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L383) |
| function | `mc_reject_autonomy_proposal` | `(proposal_id, note=…)` | Afvis et Niveau 2-autonomi-forslag via id, med valgfri resolution-note. | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L393) |
| function | `mc_initiatives` | `(limit=…)` | MC surface for the persistent initiative queue — pending, acted, approved, rejected. | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L403) |
| function | `mc_approve_initiative` | `(initiative_id, note=…)` | Approve a pending initiative so the heartbeat may act on it. | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L420) |
| function | `mc_reject_initiative` | `(initiative_id, note=…)` | Reject and expire a pending initiative. | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L430) |
| function | `mc_life_projects` | `()` | Mission Control surface for Jarvis-owned long-term intentions. | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L440) |
| function | `mc_endorse_life_project` | `(initiative_id, note=…)` | Sig god for en langsigtet hensigt uden at afslutte den. | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L446) |
| function | `mc_abandon_life_project` | `(initiative_id, note=…)` | Abandon a long-term intention without deleting its record. | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L456) |
| function | `mc_operations` | `(limit=…)` | Samlet operations-flade (3s cached): runtime-config, tool-intent, runs, | [src](../../../apps/api/jarvis_api/routes/mission_control_runs_ops.py#L465) |

## `apps/api/jarvis_api/routes/mission_control_runtime_config.py`
_Mission Control routes: adaptive/tool-intent, runtime-contract, heartbeat, visible-execution, capability-approval_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_capability_request_scope` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L16) |
| function | `_stored_capability_execution_args` | `(request)` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L23) |
| function | `mc_adaptive_planner` | `()` | Return the current bounded adaptive planner runtime state. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L35) |
| function | `mc_adaptive_reasoning` | `()` | Return the current bounded adaptive reasoning runtime state. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L41) |
| function | `mc_guided_learning` | `()` | Return the current bounded guided learning runtime state. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L51) |
| function | `mc_adaptive_learning` | `()` | Return the current bounded adaptive learning runtime state. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L61) |
| function | `mc_self_system_code_awareness` | `()` | Return the current bounded self system / code awareness runtime state. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L71) |
| function | `mc_tool_intent` | `()` | Return the current bounded approval-gated tool intent runtime state. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L77) |
| function | `mc_approval_feedback` | `()` | Return the approval-feedback surface (learning signal from past approvals/denials). | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L83) |
| function | `mc_approve_tool_intent` | `()` | Approve the current pending tool intent from Mission Control. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L89) |
| function | `mc_deny_tool_intent` | `()` | Deny the current pending tool intent from Mission Control. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L116) |
| function | `mc_private_brain` | `()` | Return the private-brain overview plus recent session-distillation entries. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L143) |
| function | `mc_runtime_contract` | `()` | Return the current runtime-contract state (active contract + candidates). | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L152) |
| function | `mc_heartbeat` | `()` | Return the heartbeat runtime surface (current heartbeat state and policy). | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L158) |
| function | `mc_emotional_memory` | `(limit=…)` | Closes cartographer dark-edge (2026-05-13): emotional_memory_engine | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L164) |
| function | `mc_heartbeat_tick` | `()` | Manually trigger one heartbeat tick and return its resulting state/tick/policy. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L173) |
| function | `mc_approve_runtime_contract_candidate` | `(candidate_id)` | Approve a runtime-contract candidate by id; returns the updated candidate. Raises 400 on invalid id. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L185) |
| function | `mc_reject_runtime_contract_candidate` | `(candidate_id)` | Reject a runtime-contract candidate by id; returns the updated candidate. Raises 400 on invalid id. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L198) |
| function | `mc_apply_runtime_contract_candidate` | `(candidate_id)` | Apply an approved runtime-contract candidate by id; returns the apply result. Raises 400 on invalid id. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L211) |
| function | `mc_runtime` | `()` | Return the aggregate Mission Control runtime surface. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L224) |
| function | `mc_visible_execution` | `()` | Return the visible-execution surface (current visible model/provider/auth) from live settings. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L230) |
| function | `mc_main_agent_selection` | `()` | Return the current main-agent selection surface (selected provider/model/auth profile). | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L237) |
| function | `mc_ollama_models` | `()` | Return the Ollama models available for use as the visible target. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L243) |
| function | `mc_provider_models` | `(provider=…, auth_profile=…)` | Return the models available for the given provider (optionally scoped to an auth profile). | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L249) |
| function | `mc_invoke_workspace_capability` | `(capability_id, approved=…, write_content=…, target_path=…, command_text=…)` | Invoke a workspace capability by id, passing through the approval flag and optional | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L263) |
| function | `mc_approve_capability_request` | `(request_id)` | Approve a capability-approval request by id (stamping approved_at now). | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L286) |
| function | `mc_execute_capability_request` | `(request_id, write_content=…, command_text=…)` | Execute a previously approved capability-approval request. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L309) |
| function | `mc_approve_and_execute_capability_request` | `(request_id)` | Atomically approve, claim and execute a stored capability request once. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L426) |
| function | `mc_complete_development_focus` | `(focus_id)` | Manually mark a development focus as completed. | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L506) |
| function | `mc_update_visible_execution` | `(payload)` | Update the visible-execution settings (visible model provider/name/auth profile). | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L538) |
| function | `mc_update_main_agent_selection` | `(payload)` | Select the main-agent target (provider/model, optional auth_profile). | [src](../../../apps/api/jarvis_api/routes/mission_control_runtime_config.py#L593) |

## `apps/api/jarvis_api/routes/mission_control_skills_hardening_lab.py`
_Mission Control routes: skills, memory, hardening, lab_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `mc_skills` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_skills_hardening_lab.py#L14) |
| function | `mc_memory` | `(q=…, limit=…, scope=…)` | Search/list private retained memory records. | [src](../../../apps/api/jarvis_api/routes/mission_control_skills_hardening_lab.py#L40) |
| function | `mc_hardening` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_skills_hardening_lab.py#L119) |
| function | `mc_lab` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mission_control_skills_hardening_lab.py#L133) |

## `apps/api/jarvis_api/routes/mobile_memory.py`
_«Brug denne besked som hukommelse» — fra telefonen ind i hans hjerne._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `GemSomHukommelse` | `` | — | [src](../../../apps/api/jarvis_api/routes/mobile_memory.py#L31) |
| function | `_titel_af` | `(tekst)` | Foerste meningsfulde linje, klippet. En huskeseddel skal kunne skimmes. | [src](../../../apps/api/jarvis_api/routes/mobile_memory.py#L38) |
| function | `gem_som_hukommelse` | `(body)` | Gem en besked som en post i hjernen. Owner-only via global auth. | [src](../../../apps/api/jarvis_api/routes/mobile_memory.py#L48) |

## `apps/api/jarvis_api/routes/mobile_update.py`
_Mobil auto-updater: manifest + APK-download. Auth-scopet til en bruger._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_current_user` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mobile_update.py#L19) |
| function | `_mobile_dir` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mobile_update.py#L24) |
| function | `mobile_latest` | `()` | — | [src](../../../apps/api/jarvis_api/routes/mobile_update.py#L30) |
| function | `mobile_download` | `(version_code=…, sha256=…)` | — | [src](../../../apps/api/jarvis_api/routes/mobile_update.py#L46) |

## `apps/api/jarvis_api/routes/nexus_shared_files.py`
_Authorized HTTP binary file service + private/public share link endpoints for Nexus Shared Workspaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_client_ip` | `(request)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L38) |
| function | `_resolve_http_mandate` | `(request)` | Resolve verified caller mandate from middleware-populated request.state. | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L47) |
| function | `_http_error` | `(exc)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L88) |
| class | `CreateWorkspaceBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L116) |
| class | `InitUploadBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L124) |
| class | `RestoreBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L133) |
| class | `PrivateLinkBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L139) |
| class | `PublicLinkBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L149) |
| class | `PublicPolicyBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L157) |
| function | `http_list_workspaces` | `(request)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L168) |
| function | `http_create_workspace` | `(request, body)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L177) |
| function | `http_list_files` | `(request, workspace_id, prefix=…, include_deleted=…, limit=…)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L194) |
| function | `http_upload_file_binary` | `(request, workspace_id, path=…, expected_revision=…, message=…, mime_type=…)` | Direct binary HTTP upload (avoids base64 inflation in model context). | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L216) |
| function | `http_init_chunked_upload` | `(request, workspace_id, body)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L249) |
| function | `http_append_chunk_binary` | `(request, workspace_id, upload_id, offset=…)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L272) |
| function | `http_commit_chunked_upload` | `(request, workspace_id, upload_id)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L294) |
| function | `http_download_file_binary` | `(request, workspace_id, file_id, revision=…)` | Authenticated binary HTTP download with strict XSS/attachment headers. | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L308) |
| function | `http_file_history` | `(request, workspace_id, file_id)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L340) |
| function | `http_file_restore` | `(request, workspace_id, file_id, body)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L349) |
| function | `http_create_private_link` | `(request, workspace_id, body)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L372) |
| function | `http_create_public_link` | `(request, workspace_id, body)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L396) |
| function | `http_list_links` | `(request, workspace_id, include_revoked=…)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L418) |
| function | `http_revoke_link` | `(request, link_id)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L433) |
| function | `http_download_private_link` | `(request, link_id)` | Closed/private share link download (authenticated + live ongoing recipient/room check). | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L442) |
| function | `http_download_public_link` | `(request, token)` | Unauthenticated read-only single-file public share link download. | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L453) |
| function | `http_get_public_policy` | `(request)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L471) |
| function | `http_set_public_policy` | `(request, body)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L480) |
| function | `http_revoke_public_policy` | `(request, principal_id)` | — | [src](../../../apps/api/jarvis_api/routes/nexus_shared_files.py#L498) |

## `apps/api/jarvis_api/routes/notifikationer.py`
_Notifikations-feeden. Scoper til den auth'ede bruger._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `AfgoerBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/notifikationer.py#L22) |
| function | `_oversaet_fejl` | `(raa_fejl)` | Oversaet en teknisk/engelsk fejltekst til noget en almindelig bruger | [src](../../../apps/api/jarvis_api/routes/notifikationer.py#L34) |
| function | `_nuvaerende_bruger` | `()` | (user_id, er_owner). | [src](../../../apps/api/jarvis_api/routes/notifikationer.py#L41) |
| function | `_min_raekke` | `(notif_id, user_id)` | Raekken — kun hvis den er brugerens egen. Et gaettet id fra en anden | [src](../../../apps/api/jarvis_api/routes/notifikationer.py#L71) |
| function | `feed` | `(aktiv=…)` | Feedet. `aktiv` = den samtale klienten SIDDER I lige nu. | [src](../../../apps/api/jarvis_api/routes/notifikationer.py#L81) |
| function | `tidligere_feed` | `()` | Historikken. Samme form som feed() — én klient-type, to lister. | [src](../../../apps/api/jarvis_api/routes/notifikationer.py#L108) |
| function | `afgoer` | `(notif_id, body)` | — | [src](../../../apps/api/jarvis_api/routes/notifikationer.py#L125) |
| function | `set_` | `(notif_id)` | — | [src](../../../apps/api/jarvis_api/routes/notifikationer.py#L189) |

## `apps/api/jarvis_api/routes/notifikations_valg.py`
_Push-valg per slags. Scoper til den auth'ede bruger._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SaetBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/notifikations_valg.py#L13) |
| function | `_bruger` | `()` | — | [src](../../../apps/api/jarvis_api/routes/notifikations_valg.py#L18) |
| function | `hent` | `()` | — | [src](../../../apps/api/jarvis_api/routes/notifikations_valg.py#L24) |
| function | `saet` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/notifikations_valg.py#L35) |

## `apps/api/jarvis_api/routes/oauth.py`
_OAuth connect-flow til plugin-connectors (16. jun 2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_close_page` | `(ok, msg)` | — | [src](../../../apps/api/jarvis_api/routes/oauth.py#L17) |
| function | `oauth_start` | `(provider)` | Returnér authorize-URL for den indloggede bruger. Desk åbner den i browseren. | [src](../../../apps/api/jarvis_api/routes/oauth.py#L32) |
| function | `oauth_callback` | `(provider, code=…, state=…, error=…)` | Browser-callback. Verificér state → byt code → gem token krypteret pr. bruger. | [src](../../../apps/api/jarvis_api/routes/oauth.py#L53) |

## `apps/api/jarvis_api/routes/openai_auth.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `openai_oauth_launch` | `(profile=…)` | — | [src](../../../apps/api/jarvis_api/routes/openai_auth.py#L14) |
| function | `openai_oauth_callback` | `(profile, request)` | — | [src](../../../apps/api/jarvis_api/routes/openai_auth.py#L29) |

## `apps/api/jarvis_api/routes/openai_compat.py`
_OpenAI-compatible proxy: /v1/chat/completions wrapping Jarvis visible lane._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `list_models` | `()` | OpenAI-compatible model list — exposes Jarvis as a single model. | [src](../../../apps/api/jarvis_api/routes/openai_compat.py#L32) |
| function | `chat_completions` | `(request)` | OpenAI-compatible chat completion endpoint wrapping Jarvis' visible lane. | [src](../../../apps/api/jarvis_api/routes/openai_compat.py#L48) |
| function | `_stream_response` | `(*, run_id, message, provider, model, session_id)` | Yield OpenAI-format SSE chunks from Jarvis' visible run. | [src](../../../apps/api/jarvis_api/routes/openai_compat.py#L124) |
| function | `_drain_visible_run_text` | `(*, message, session_id)` | Run the visible pipeline to completion and return the assembled prose. | [src](../../../apps/api/jarvis_api/routes/openai_compat.py#L179) |
| function | `_parse_sse_frame` | `(frame)` | Parse a webchat SSE frame ``event: <type>\ndata: <json>\n\n``. | [src](../../../apps/api/jarvis_api/routes/openai_compat.py#L203) |
| function | `_resolve_model_provider` | `(model_param)` | Map a model parameter to (provider, model) tuple. | [src](../../../apps/api/jarvis_api/routes/openai_compat.py#L224) |
| function | `_build_completion_response` | `(*, run_id, model, content, input_tokens, output_tokens)` | Build a standard OpenAI chat.completion response. | [src](../../../apps/api/jarvis_api/routes/openai_compat.py#L259) |
| function | `_build_stream_chunk` | `(*, run_id, model, delta_content)` | Build a standard OpenAI chat.completion.chunk for streaming. | [src](../../../apps/api/jarvis_api/routes/openai_compat.py#L288) |
| function | `_get_or_create_proxy_session` | `()` | Return the shared proxy chat session id. | [src](../../../apps/api/jarvis_api/routes/openai_compat.py#L317) |

## `apps/api/jarvis_api/routes/paste.py`
_Paste-store endpoints: eksternalisér store bruger-pastes + lazy resolve._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `PasteSaveRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/paste.py#L23) |
| function | `save_paste_endpoint` | `(request)` | Gem en paste og returnér id + kompakt reference-streng. | [src](../../../apps/api/jarvis_api/routes/paste.py#L28) |
| function | `get_paste_endpoint` | `(paste_id)` | Slå fuld paste-tekst op (lazy resolve). 404 på ukendt id. | [src](../../../apps/api/jarvis_api/routes/paste.py#L45) |

## `apps/api/jarvis_api/routes/peak.py`
_Myldretids-tilstand til desk-headerens badge (30/9-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `peak_state_endpoint` | `()` | Myldretids-tilstanden lige nu — grundlaget for desk-badgen. | [src](../../../apps/api/jarvis_api/routes/peak.py#L25) |

## `apps/api/jarvis_api/routes/plugins.py`
_Plugins & Kanaler routes (spec §5.4, Fase 6 #2). Tynde — blokerende arbejde_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/plugins.py#L14) |
| function | `plugins_overview` | `()` | Oversigt: tilgængelige plugins (manifester) + status + regelsæt. | [src](../../../apps/api/jarvis_api/routes/plugins.py#L29) |
| function | `channel_status` | `(plugin_id, status, detail=…)` | Lokal gateway rapporterer sin forbindelses-status (connected|failed|offline). | [src](../../../apps/api/jarvis_api/routes/plugins.py#L49) |
| function | `channel_inbound_ep` | `(plugin_id, body)` | Lokal gateway ruter en indkommende besked hertil. Serveren HÅNDHÆVER | [src](../../../apps/api/jarvis_api/routes/plugins.py#L58) |
| function | `channel_response` | `(plugin_id, session_id, after_ts=…)` | Gateway poller: seneste assistant-svar i sessionen nyere end after_ts. | [src](../../../apps/api/jarvis_api/routes/plugins.py#L88) |
| function | `get_plugin_ruleset` | `(plugin_id)` | — | [src](../../../apps/api/jarvis_api/routes/plugins.py#L110) |
| function | `put_plugin_ruleset` | `(plugin_id, ruleset)` | Gem regelsæt for et kanal-plugin. Hardblock for ALLE inkl. owner (§5.3). | [src](../../../apps/api/jarvis_api/routes/plugins.py#L118) |

## `apps/api/jarvis_api/routes/presence.py`
_Device-presence + proaktive desktop-notifikationer. Scoper til auth'et bruger._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `PingBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/presence.py#L18) |
| class | `AckBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/presence.py#L47) |
| function | `_current_user` | `()` | — | [src](../../../apps/api/jarvis_api/routes/presence.py#L51) |
| function | `presence_ping` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/presence.py#L57) |
| function | `notifications_pending` | `()` | — | [src](../../../apps/api/jarvis_api/routes/presence.py#L103) |
| function | `notifications_ack` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/presence.py#L111) |
| function | `notification_preferences_get` | `()` | Notif-routing §6: app-UI læser brugerens kanal-præferencer. | [src](../../../apps/api/jarvis_api/routes/presence.py#L120) |
| function | `notification_preferences_set` | `(body)` | app-UI sætter kanal-præferencer (global + per-type + quiet hours). | [src](../../../apps/api/jarvis_api/routes/presence.py#L130) |
| function | `presence_debug` | `()` | — | [src](../../../apps/api/jarvis_api/routes/presence.py#L146) |
| function | `presence_state` | `()` | Spec E / E0 — TILSTANDS-KONTRAKTEN: Centralens ægte valens + selv-tilstand → jarvis-desk kan | [src](../../../apps/api/jarvis_api/routes/presence.py#L176) |
| class | `OpeningBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/presence.py#L206) |
| function | `presence_opening` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/presence.py#L212) |

## `apps/api/jarvis_api/routes/protected_attachment_stream.py`
_Opt-in attachment delivery with bounded, repeated authority checks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `StreamAuthorityLost` | `` | — | [src](../../../apps/api/jarvis_api/routes/protected_attachment_stream.py#L22) |
| class | `_Binding` | `` | — | [src](../../../apps/api/jarvis_api/routes/protected_attachment_stream.py#L27) |
| function | `_flag` | `(conn, name)` | — | [src](../../../apps/api/jarvis_api/routes/protected_attachment_stream.py#L42) |
| function | `_principal` | `(bearer)` | — | [src](../../../apps/api/jarvis_api/routes/protected_attachment_stream.py#L47) |
| function | `_binding` | `(attachment_id, bearer)` | — | [src](../../../apps/api/jarvis_api/routes/protected_attachment_stream.py#L62) |
| function | `_chunks` | `(attachment_id, bearer, binding)` | — | [src](../../../apps/api/jarvis_api/routes/protected_attachment_stream.py#L96) |
| function | `open_checked_chunks` | `(attachment_id, bearer)` | — | [src](../../../apps/api/jarvis_api/routes/protected_attachment_stream.py#L118) |
| function | `protected_attachment` | `(attachment_id, request)` | — | [src](../../../apps/api/jarvis_api/routes/protected_attachment_stream.py#L124) |

## `apps/api/jarvis_api/routes/provider_registry.py`
_Registret over udbydere og modeller — laesning OG skrivning. Owner-only._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/provider_registry.py#L21) |
| class | `_ModelBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/provider_registry.py#L26) |
| class | `_ProviderBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/provider_registry.py#L33) |
| class | `_GendanBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/provider_registry.py#L39) |
| class | `_TilfoejBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/provider_registry.py#L43) |
| class | `_LaneBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/provider_registry.py#L55) |
| function | `registret` | `()` | HELE registret: alle udbydere, alle modeller, pr. lane. | [src](../../../apps/api/jarvis_api/routes/provider_registry.py#L62) |
| function | `saet_model` | `(body)` | Slaa én model til eller fra. | [src](../../../apps/api/jarvis_api/routes/provider_registry.py#L70) |
| function | `saet_provider` | `(body)` | Slaa en hel udbyder til eller fra. | [src](../../../apps/api/jarvis_api/routes/provider_registry.py#L80) |
| function | `fjern_model_route` | `(provider, model)` | Fjern én model fra registret. Legitimationen roeres ikke. | [src](../../../apps/api/jarvis_api/routes/provider_registry.py#L89) |
| function | `fjern_provider_route` | `(provider)` | Fjern en udbyder og dens modeller. Legitimationen roeres ikke. | [src](../../../apps/api/jarvis_api/routes/provider_registry.py#L97) |
| function | `liste_backups` | `()` | Hvilke tilbagerulninger kan vaelges. | [src](../../../apps/api/jarvis_api/routes/provider_registry.py#L105) |
| function | `gendan` | `(body)` | Rul registret tilbage. Tom sti = nyeste backup. | [src](../../../apps/api/jarvis_api/routes/provider_registry.py#L113) |
| function | `tilfoej_route` | `(body)` | Tilfoej en udbyder + model. `api_key` er valgfri og returneres aldrig. | [src](../../../apps/api/jarvis_api/routes/provider_registry.py#L121) |
| function | `lane_route` | `(body)` | Flyt en model til en anden lane. Flytning er ikke en slukning. | [src](../../../apps/api/jarvis_api/routes/provider_registry.py#L132) |

## `apps/api/jarvis_api/routes/push.py`
_Push token-registrering. Scoper til den auth'ede bruger._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RegisterBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/push.py#L12) |
| class | `UnregisterBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/push.py#L17) |
| function | `_current_user` | `()` | — | [src](../../../apps/api/jarvis_api/routes/push.py#L21) |
| function | `register` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/push.py#L27) |
| function | `unregister` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/push.py#L36) |
| class | `WebSubscribeBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/push.py#L41) |
| function | `web_vapid` | `()` | Den offentlige VAPID-nøgle — klienten skal bruge den til at abonnere. | [src](../../../apps/api/jarvis_api/routes/push.py#L48) |
| function | `web_subscribe` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/push.py#L59) |
| function | `web_unsubscribe` | `(body)` | Afmeld et web-abonnement. ``token`` bærer her abonnementets endpoint — | [src](../../../apps/api/jarvis_api/routes/push.py#L69) |

## `apps/api/jarvis_api/routes/review.py`
_Review: hvad er der faktisk ændret, og hvad bør man kigge efter?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kun_ejer` | `()` | Ruten laeser repoets arbejdstrae og filstoerrelser paa vaerten. | [src](../../../apps/api/jarvis_api/routes/review.py#L20) |
| function | `_repo_root` | `()` | — | [src](../../../apps/api/jarvis_api/routes/review.py#L44) |
| function | `_kør` | `(rod, *args)` | — | [src](../../../apps/api/jarvis_api/routes/review.py#L48) |
| function | `_linjer_i` | `(sti)` | — | [src](../../../apps/api/jarvis_api/routes/review.py#L59) |
| function | `_risici` | `(rod, filer, test_koert)` | Flag udledt af repoets EGNE regler. Ingen regel → intet flag. | [src](../../../apps/api/jarvis_api/routes/review.py#L67) |
| function | `review_changes` | `(test_koert=…, diff=…, kilde=…, rod=…)` | Hvad er ændret i arbejdstræet — pr. fil, med diff og regel-baserede flag. | [src](../../../apps/api/jarvis_api/routes/review.py#L109) |
| function | `_seneste_commit` | `(rod, med_diff)` | Den seneste commit — så panelet ikke bliver tomt i det øjeblik man committer. | [src](../../../apps/api/jarvis_api/routes/review.py#L136) |
| function | `_saml` | `(rod_til_laesning, gren, numstat, porcelain, diff_tekst, test_koert, med_diff, laes_fil)` | Fælles opsamling for begge træer — så de to veje ikke kan svare i | [src](../../../apps/api/jarvis_api/routes/review.py#L170) |
| function | `_aendringer_paa_serveren` | `(test_koert, med_diff)` | — | [src](../../../apps/api/jarvis_api/routes/review.py#L211) |
| function | `_aendringer_paa_maskinen` | `(rod, test_koert, med_diff)` | Bjørns eget træ, læst over broen med ÉN compound-kommando. | [src](../../../apps/api/jarvis_api/routes/review.py#L240) |
| function | `review_lessons` | `(limit=…)` | Lektier der venter paa en dom — og dem der allerede er i brug. | [src](../../../apps/api/jarvis_api/routes/review.py#L272) |
| function | `review_lesson_set` | `(lesson_id, payload=…)` | Godkend (`active`), afvis (`rejected`) eller send tilbage (`proposed`). | [src](../../../apps/api/jarvis_api/routes/review.py#L296) |

## `apps/api/jarvis_api/routes/review_traeer.py`
_Hvilket arbejdstræ kigger vi i — serverens eller Bjørns egen maskine?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `kommando_for` | `(rod)` | Én kommando, fire svar: gren, numstat, status, diff. | [src](../../../apps/api/jarvis_api/routes/review_traeer.py#L30) |
| function | `parse_segmenter` | `(stdout)` | Del svaret op i (gren, numstat, status, diff). | [src](../../../apps/api/jarvis_api/routes/review_traeer.py#L47) |
| function | `_er_binaer` | `(indhold)` | — | [src](../../../apps/api/jarvis_api/routes/review_traeer.py#L60) |
| function | `utrackede_fra_status` | `(porcelain)` | Stierne bag `??` i `git status --porcelain`. | [src](../../../apps/api/jarvis_api/routes/review_traeer.py#L64) |
| function | `numstat_til_filer` | `(numstat)` | — | [src](../../../apps/api/jarvis_api/routes/review_traeer.py#L82) |
| function | `ny_fil_post` | `(sti, indhold)` | En utracket fil som en fil-post. | [src](../../../apps/api/jarvis_api/routes/review_traeer.py#L99) |
| function | `ny_fil_diff` | `(sti, indhold)` | En diff-blok for en ny fil, i samme form som git selv skriver den. | [src](../../../apps/api/jarvis_api/routes/review_traeer.py#L114) |

