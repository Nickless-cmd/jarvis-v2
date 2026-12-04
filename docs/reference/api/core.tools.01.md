# `core.tools.01` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/tools/__init__.py`

_(no top-level classes or functions)_

## `core/tools/agent_contract_handlers.py`
_Handler registry for the cohesive agent-contract tool family._

_(no top-level classes or functions)_

## `core/tools/agent_contract_tools.py`
_Modelvendte agent-vaerktoejer over agent-contract-v1 (leverance F2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_fn` | `(name, description, properties, required, *, additional_properties=…)` | Byg én vaerktoejsdefinition. | [src](../../../core/tools/agent_contract_tools.py#L43) |
| function | `contract_tool_names_advertised` | `()` | De navne der skal fastnaeles i Jarvis' flade - tom naar kapabiliteten er slukket. | [src](../../../core/tools/agent_contract_tools.py#L175) |
| function | `hidden_contract_tools` | `()` | De rene kontrakt-vaerktoejer der SKAL skjules lige nu: alle naar motoren er slukket | [src](../../../core/tools/agent_contract_tools.py#L186) |
| function | `_ejer_fra_session` | `(session)` | Sessionens registrerede ejer — naar ContextVar'en er tom. | [src](../../../core/tools/agent_contract_tools.py#L194) |
| function | `_principal` | `(args)` | (ejer, session, parent-run). Ejeren er den autentificerede kontekst - IKKE et argument. | [src](../../../core/tools/agent_contract_tools.py#L231) |
| function | `_scoped_parent` | `(args)` | Return (agent, owner, session, run) for the current fenced child run. | [src](../../../core/tools/agent_contract_tools.py#L251) |
| function | `_svc` | `()` | — | [src](../../../core/tools/agent_contract_tools.py#L273) |
| function | `_exec_dispatch_agent` | `(args)` | — | [src](../../../core/tools/agent_contract_tools.py#L278) |
| function | `_exec_task` | `(args)` | Five model fields in; all authority-bearing fields come from runtime state. | [src](../../../core/tools/agent_contract_tools.py#L312) |
| function | `_exec_followup_agent` | `(args)` | — | [src](../../../core/tools/agent_contract_tools.py#L338) |
| function | `_exec_wait_agents` | `(args)` | — | [src](../../../core/tools/agent_contract_tools.py#L348) |
| function | `_exec_interrupt_agent` | `(args)` | — | [src](../../../core/tools/agent_contract_tools.py#L361) |
| function | `_exec_close_agent` | `(args)` | — | [src](../../../core/tools/agent_contract_tools.py#L368) |
| function | `_is_contract_bound` | `(agent_id, owner)` | — | [src](../../../core/tools/agent_contract_tools.py#L374) |
| function | `_exec_send_message_to_agent` | `(args)` | Kontrakt-udgaven for bundne agenter; den gamle (inline) for resten. | [src](../../../core/tools/agent_contract_tools.py#L382) |
| function | `_exec_list_agents` | `(args)` | Naar motoren er taendt: ejerens kontrakt-agenter (+ de gamle under `legacy`). | [src](../../../core/tools/agent_contract_tools.py#L400) |
| function | `_exec_integrate_agent_work` | `(args)` | — | [src](../../../core/tools/agent_contract_tools.py#L413) |
| function | `_exec_decide_agent_approval` | `(args)` | Jarvis afgoer en af SINE EGNE agenters vaerktoejskald (14/10-2026). | [src](../../../core/tools/agent_contract_tools.py#L429) |
| function | `_exec_review_agent_work` | `(args)` | — | [src](../../../core/tools/agent_contract_tools.py#L444) |

## `core/tools/agent_memory_tools.py`
_Agent-kun-vaerktoej til agentens EGEN hukommelse (agent-contract-v1 leverance C, hul 3; spec 7.2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_fail` | `(exc)` | — | [src](../../../core/tools/agent_memory_tools.py#L43) |
| function | `_exec_agent_note` | `(args)` | Identiteten er ``_runtime_agent_id`` (sat af serveren); intet i ``args`` kan udpege en anden agent. | [src](../../../core/tools/agent_memory_tools.py#L49) |
| function | `_render` | `(res)` | — | [src](../../../core/tools/agent_memory_tools.py#L79) |

## `core/tools/agent_todo_tools.py`
_Tool wrappers for the per-session todo tracker (agent_todos)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_session_id_arg` | `(args)` | — | [src](../../../core/tools/agent_todo_tools.py#L15) |
| function | `_exec_todo_list` | `(args)` | — | [src](../../../core/tools/agent_todo_tools.py#L20) |
| function | `_exec_todo_set` | `(args)` | — | [src](../../../core/tools/agent_todo_tools.py#L25) |
| function | `_exec_todo_add` | `(args)` | — | [src](../../../core/tools/agent_todo_tools.py#L32) |
| function | `_exec_todo_update_status` | `(args)` | — | [src](../../../core/tools/agent_todo_tools.py#L36) |
| function | `_exec_todo_remove` | `(args)` | — | [src](../../../core/tools/agent_todo_tools.py#L44) |

## `core/tools/agent_worktree_tools.py`
_Agent-kun-vaerktoejer til at skrive i agentens EGET worktree (agent-contract-v1 C5b)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_worktree_for` | `(args)` | (worktree, fejl). Agenten og dens assignment slaas op af serveren. | [src](../../../core/tools/agent_worktree_tools.py#L45) |
| function | `_fail` | `(exc)` | — | [src](../../../core/tools/agent_worktree_tools.py#L62) |
| function | `_exec_wt_bash` | `(args)` | — | [src](../../../core/tools/agent_worktree_tools.py#L68) |
| function | `_exec_wt_write_file` | `(args)` | — | [src](../../../core/tools/agent_worktree_tools.py#L81) |

## `core/tools/app_control_tool.py`
_request_app_action tool (spec 2026-06-15) — Jarvis foreslår mode/permission-skift._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_request_app_action` | `(args)` | — | [src](../../../core/tools/app_control_tool.py#L25) |
| function | `_exec_open_ui_panel` | `(args)` | — | [src](../../../core/tools/app_control_tool.py#L51) |
| function | `build_app_action_event` | `(result, *, user_message, session_id)` | Ren helper: hvis et tool-resultat bærer en app_action-markør, byg payloaden | [src](../../../core/tools/app_control_tool.py#L85) |

## `core/tools/approval_rollout_gate.py`
_Et nyt godkendelses-vaerktoej maa ikke rulles ud foer broen baerer — K4._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `bridge_active` | `()` | Haandhaever godkendelses-broen — eller koerer den stadig i skygge? | [src](../../../core/tools/approval_rollout_gate.py#L53) |
| function | `may_advertise` | `(tool_name)` | Maa vaerktoejet annonceres til modellen? (ja/nej, grund). | [src](../../../core/tools/approval_rollout_gate.py#L67) |
| function | `blocked` | `()` | Hvilke vaerktoejer holdes tilbage lige nu? Tom liste er det normale. | [src](../../../core/tools/approval_rollout_gate.py#L89) |
| function | `debt` | `()` | Gaelden: godkendelses-vaerktoejer der lever paa den gamle inline-sti. | [src](../../../core/tools/approval_rollout_gate.py#L96) |

## `core/tools/auto_ensure_tests.py`
_Auto-ensure tests — Layer 2 of the Agentic Test Enforcement._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_core_file` | `(file_path)` | True if file is under core/ and is a .py file worth testing. | [src](../../../core/tools/auto_ensure_tests.py#L33) |
| function | `_expected_test_path` | `(core_path)` | Map core/foo/bar.py → tests/test_bar.py. | [src](../../../core/tools/auto_ensure_tests.py#L48) |
| function | `_infer_imports` | `(core_path)` | Try to infer the top-level imports needed for a test skeleton. | [src](../../../core/tools/auto_ensure_tests.py#L56) |
| function | `_generate_skeleton` | `(core_path)` | Generate a minimal but runnable test skeleton for a core module. | [src](../../../core/tools/auto_ensure_tests.py#L119) |
| function | `_run_pytest` | `(test_path)` | Run pytest on a single test file.  Returns CompletedProcess. | [src](../../../core/tools/auto_ensure_tests.py#L152) |
| function | `auto_ensure_tests` | `(changed_path)` | Main entry point. | [src](../../../core/tools/auto_ensure_tests.py#L174) |
| function | `_count_tests` | `(pytest_stdout)` | Extract the 'X passed' summary from pytest output. | [src](../../../core/tools/auto_ensure_tests.py#L235) |

## `core/tools/autonomous_tool_policy.py`
_Explicit tool permissions for runs without a user present._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `allowed_tools_for_origin` | `(origin)` | Bund-sættet plus det kørslens oprindelse har fået delegeret. | [src](../../../core/tools/autonomous_tool_policy.py#L250) |
| function | `presence_for_run` | `(run)` | Er der et menneske i den anden ende af DENNE kørsel? | [src](../../../core/tools/autonomous_tool_policy.py#L256) |
| function | `is_allowed` | `(name)` | Fail closed for autonomous calls; visible runs use their normal policy. | [src](../../../core/tools/autonomous_tool_policy.py#L345) |

## `core/tools/bash_godkendelse.py`
_bash' godkendelsesgate: hvad der stoppes, hvad der kræver kort, og hvad der kører._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_er_rm_flag` | `(tok)` | — | [src](../../../core/tools/bash_godkendelse.py#L38) |
| function | `_under_tmp` | `(sti)` | Strengt under /tmp efter symlinks er slået op — aldrig /tmp selv. | [src](../../../core/tools/bash_godkendelse.py#L45) |
| function | `_sti_er_i_tmp` | `(sti)` | — | [src](../../../core/tools/bash_godkendelse.py#L50) |
| function | `er_ren_tmp_sletning` | `(command)` | Sandt KUN for ét `rm` hvis stier alle ligger strengt under /tmp. | [src](../../../core/tools/bash_godkendelse.py#L69) |
| function | `godkendelsessvar` | `(_ec, command, args)` | Gatens svar på en klassificeret kommando, eller None når den må køre. | [src](../../../core/tools/bash_godkendelse.py#L93) |

## `core/tools/bash_session.py`
_Persistent bash sessions — Jarvis' one-shot bash forced him to restart his_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_uden_arvede` | `(env)` | — | [src](../../../core/tools/bash_session.py#L69) |
| function | `_daemon_env` | `()` | Miljøet daemonen startes med: den startende proces' miljø, uden D-Bus. | [src](../../../core/tools/bash_session.py#L73) |
| function | `_shell_env` | `()` | Miljøet en session-shell startes med (PTY-indstillinger + uden D-Bus). | [src](../../../core/tools/bash_session.py#L78) |
| class | `_Session` | `` | — | [src](../../../core/tools/bash_session.py#L114) |
| method | `_Session.__init__` | `(self, session_id)` | — | [src](../../../core/tools/bash_session.py#L115) |
| method | `_Session._drain_pending` | `(self, timeout)` | — | [src](../../../core/tools/bash_session.py#L160) |
| method | `_Session.alive` | `(self)` | — | [src](../../../core/tools/bash_session.py#L171) |
| method | `_Session._resync` | `(self, probe_timeout=…)` | Bryd shell'en ud af en hængende/continuation-tilstand og bekræft at den svarer. | [src](../../../core/tools/bash_session.py#L178) |
| method | `_Session.run` | `(self, command, timeout=…, on_output=…)` | — | [src](../../../core/tools/bash_session.py#L226) |
| method | `_Session.terminate` | `(self)` | Dræb shellen UDEN at tage sessionens lås. | [src](../../../core/tools/bash_session.py#L404) |
| method | `_Session._reap_now` | `(self, timeout=…)` | Høst barnet efter drabet. True når det er væk. | [src](../../../core/tools/bash_session.py#L428) |
| method | `_Session.close` | `(self)` | Dræb shellen og luk pty'en. Vender tilbage selv om en kommando kører. | [src](../../../core/tools/bash_session.py#L449) |
| function | `_list_row` | `(sid, sess, now)` | Én række i `list`-svaret. | [src](../../../core/tools/bash_session.py#L474) |
| function | `_decode` | `(buf)` | — | [src](../../../core/tools/bash_session.py#L506) |
| function | `_daemon_main` | `()` | Singleton bash-session daemon. Listens on the Unix socket, owns sessions. | [src](../../../core/tools/bash_session.py#L518) |
| function | `_send` | `(client, payload)` | — | [src](../../../core/tools/bash_session.py#L729) |
| function | `_send_live_nonblocking` | `(client, payload)` | Best-effort live projection; never hold the shell session on a slow reader. | [src](../../../core/tools/bash_session.py#L736) |
| function | `_read_daemon_pid` | `()` | Læs daemonens PID fra pid-filen. None hvis den ikke findes/er ulaesbar. | [src](../../../core/tools/bash_session.py#L750) |
| function | `_pid_is_our_daemon` | `(pid)` | Kill-guard: kun en ÆGTE bash-session-daemon. En genbrugt PID må aldrig rammes. | [src](../../../core/tools/bash_session.py#L758) |
| function | `_kill_daemon` | `(pid)` | SIGTERM, derefter SIGKILL. Gør intet hvis PID'en ikke er vores daemon. | [src](../../../core/tools/bash_session.py#L769) |
| function | `_force_restart_daemon` | `()` | Dræb en hængende daemon og start en frisk. True hvis den svarer bagefter. | [src](../../../core/tools/bash_session.py#L791) |
| function | `_ensure_daemon_running` | `()` | Return True if a reachable daemon exists. Spawn one if not. | [src](../../../core/tools/bash_session.py#L810) |
| function | `_spawn_daemon` | `()` | Fork a detached daemon process running _daemon_main(). | [src](../../../core/tools/bash_session.py#L858) |
| function | `_ping_daemon` | `()` | — | [src](../../../core/tools/bash_session.py#L875) |
| function | `_client_call_once` | `(payload, timeout=…, on_output=…)` | Ét IPC-forsøg mod daemonen. Ingen selv-helbredelse — se _client_call. | [src](../../../core/tools/bash_session.py#L895) |
| function | `_client_call` | `(payload, timeout=…, on_output=…)` | Send ét kald til daemonen — og helbred den selv hvis den er hængt. | [src](../../../core/tools/bash_session.py#L950) |
| function | `_exec_bash_session_open` | `(args)` | — | [src](../../../core/tools/bash_session.py#L992) |
| function | `_open_arbejdssession` | `(scope=…)` | Aabn den DELTE arbejds-shell — den `bash`-vaerktoejet genbruger. | [src](../../../core/tools/bash_session.py#L997) |
| function | `_exec_bash_session_run` | `(args)` | — | [src](../../../core/tools/bash_session.py#L1010) |
| function | `_exec_bash_session_close` | `(args)` | — | [src](../../../core/tools/bash_session.py#L1049) |
| function | `_exec_bash_session_list` | `(_args)` | — | [src](../../../core/tools/bash_session.py#L1056) |

## `core/tools/bash_tool_session.py`
_Persistent-session execution for the ordinary ``bash`` tool._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `execute_in_persistent_session` | `(args, *, kanal_note, session_scope, get_session, reset_session, clip_output, max_output_chars)` | Run through the shared PTY session. | [src](../../../core/tools/bash_tool_session.py#L16) |

## `core/tools/brain_write_gate.py`
_HARD gate for user-initiated writes to Jarvis' brain._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `check_brain_write_allowed` | `(name, *, role)` | True if a user-initiated call to `name` is permitted for `role`. | [src](../../../core/tools/brain_write_gate.py#L13) |

## `core/tools/breach_check_tools.py`
_Lækage-tjek — password og email mod HaveIBeenPwned._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_runtime_key` | `(name)` | Læs en nøgle fra runtime.json — tom streng hvis den ikke findes. | [src](../../../core/tools/breach_check_tools.py#L35) |
| function | `_exec_check_password_breach` | `(args)` | K-anonymitet: kun fem hex-tegn af SHA-1-hashen forlader maskinen. | [src](../../../core/tools/breach_check_tools.py#L49) |
| function | `_exec_check_email_breach` | `(args)` | Kræver API-nøgle. Uden nøgle meldes det eksplicit — ikke som «rent». | [src](../../../core/tools/breach_check_tools.py#L105) |

## `core/tools/browser_tools.py`
_Browser control tools for Jarvis — Playwright-backed._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_update_status` | `(status, *, url=…, title=…)` | — | [src](../../../core/tools/browser_tools.py#L33) |
| function | `_exec_browser_navigate` | `(args)` | — | [src](../../../core/tools/browser_tools.py#L162) |
| function | `_exec_browser_read` | `(args)` | — | [src](../../../core/tools/browser_tools.py#L183) |
| function | `_exec_browser_click` | `(args)` | — | [src](../../../core/tools/browser_tools.py#L208) |
| function | `_exec_browser_type` | `(args)` | — | [src](../../../core/tools/browser_tools.py#L226) |
| function | `_exec_browser_submit` | `(args)` | — | [src](../../../core/tools/browser_tools.py#L244) |
| function | `_exec_browser_screenshot` | `(args)` | — | [src](../../../core/tools/browser_tools.py#L263) |
| function | `_exec_browser_find_tabs` | `(args)` | — | [src](../../../core/tools/browser_tools.py#L278) |
| function | `_exec_browser_switch_tab` | `(args)` | — | [src](../../../core/tools/browser_tools.py#L296) |

## `core/tools/calendar_tools.py`
_Calendar tools — Google Calendar with .ics fallback._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_read_runtime_key` | `(key)` | — | [src](../../../core/tools/calendar_tools.py#L12) |
| function | `_get_gcal_service` | `()` | Build Google Calendar service from credentials in runtime.json. | [src](../../../core/tools/calendar_tools.py#L23) |
| function | `_gcal_list_events` | `(days_ahead)` | — | [src](../../../core/tools/calendar_tools.py#L38) |
| function | `_gcal_create_event` | `(title, start_dt, end_dt)` | — | [src](../../../core/tools/calendar_tools.py#L67) |
| function | `_gcal_delete_event` | `(event_id)` | — | [src](../../../core/tools/calendar_tools.py#L85) |
| function | `_ics_list_events` | `(days_ahead)` | — | [src](../../../core/tools/calendar_tools.py#L98) |
| function | `_ics_create_event` | `(title, start_dt, end_dt)` | — | [src](../../../core/tools/calendar_tools.py#L131) |
| function | `_ics_delete_event` | `(event_id)` | — | [src](../../../core/tools/calendar_tools.py#L155) |
| function | `_exec_list_events` | `(args)` | — | [src](../../../core/tools/calendar_tools.py#L180) |
| function | `_exec_create_event` | `(args)` | — | [src](../../../core/tools/calendar_tools.py#L202) |
| function | `_exec_delete_event` | `(args)` | — | [src](../../../core/tools/calendar_tools.py#L232) |

## `core/tools/central_query_tool.py`
_`central_query` — Jarvis' direkte adgang til Den Intelligente Central (pull on-demand)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_incident_counts` | `(snap)` | Sande incident-tal til status-svaret. | [src](../../../core/tools/central_query_tool.py#L31) |
| function | `_envelope` | `(status, action, data, error, source, t0, **meta_extra)` | — | [src](../../../core/tools/central_query_tool.py#L59) |
| function | `_paginate` | `(items, offset, limit)` | Returnér en side + pagina-meta. ALDRIG trunkér en linje midt over: vi dropper | [src](../../../core/tools/central_query_tool.py#L67) |
| function | `_nerve_klass` | `(nerve)` | NerveSpec.klass for en nerve (til sikker toggle). Defaulter SECURITY-SIKKERT: | [src](../../../core/tools/central_query_tool.py#L85) |
| function | `central_query` | `(args)` | Eneste indgang. Returnerer ALTID en envelope (status ok/error). Kaster aldrig. | [src](../../../core/tools/central_query_tool.py#L103) |

## `core/tools/ci_subscribe_tools.py`
_CI-abonnement — «sig til når DENNE kørsel er afgjort»._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_ci_vent_paa` | `(args)` | — | [src](../../../core/tools/ci_subscribe_tools.py#L30) |
| function | `_exec_ci_venter` | `(args)` | — | [src](../../../core/tools/ci_subscribe_tools.py#L58) |

## `core/tools/code_navigation_tools.py`
_Symbol find / find usages._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ext_patterns` | `(extensions)` | Return (patterns, ripgrep --type-add args, ripgrep -t args). | [src](../../../core/tools/code_navigation_tools.py#L118) |
| function | `_scope_dir` | `()` | — | [src](../../../core/tools/code_navigation_tools.py#L140) |
| function | `_ripgrep_available` | `()` | — | [src](../../../core/tools/code_navigation_tools.py#L148) |
| function | `_run_rg` | `(patterns, symbol, scope, extra_args)` | — | [src](../../../core/tools/code_navigation_tools.py#L152) |
| function | `_exec_find_symbol` | `(args)` | — | [src](../../../core/tools/code_navigation_tools.py#L192) |
| function | `_mcp_tekst` | `(svar)` | Træk svarteksten ud af et MCP-svar og fjern klientens indhegning. | [src](../../../core/tools/code_navigation_tools.py#L235) |
| function | `_lsp_repl_kode` | `(name, known=…)` | Byg REPL-koden Serena skal køre. | [src](../../../core/tools/code_navigation_tools.py#L253) |
| function | `_cached_def` | `(name, scope)` | Hent en frisk nok cachet definition — ellers `None`. | [src](../../../core/tools/code_navigation_tools.py#L298) |
| function | `_lsp_usages` | `(name, scope, fejl=…)` | Slå referencer op gennem Serenas LSP. | [src](../../../core/tools/code_navigation_tools.py#L319) |
| function | `_lsp_hits` | `(data, scope)` | Byg hits i samme form som ripgrep-vejen giver. | [src](../../../core/tools/code_navigation_tools.py#L426) |
| function | `_exec_find_usages` | `(args)` | — | [src](../../../core/tools/code_navigation_tools.py#L476) |
| function | `_classify` | `(snippet)` | — | [src](../../../core/tools/code_navigation_tools.py#L579) |

## `core/tools/coding_lane_tools.py`
_Coding lane tools — Niveau 1 skeleton dispatcher._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_request_codex_skeleton` | `(args)` | Byg et skeleton/plan for en opgave via coding lane (Codex). | [src](../../../core/tools/coding_lane_tools.py#L18) |

## `core/tools/comfyui_tools.py`
_ComfyUI integration tools for Jarvis._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_comfy_get` | `(path, *, host=…)` | GET from ComfyUI API, return parsed JSON. | [src](../../../core/tools/comfyui_tools.py#L29) |
| function | `_comfy_post` | `(path, data, *, host=…)` | POST JSON to ComfyUI API, return parsed JSON. | [src](../../../core/tools/comfyui_tools.py#L42) |
| function | `_exec_comfyui_status` | `(args)` | Get ComfyUI system stats and queue status. | [src](../../../core/tools/comfyui_tools.py#L67) |
| function | `_exec_comfyui_workflow` | `(args)` | Submit a ComfyUI workflow for execution. | [src](../../../core/tools/comfyui_tools.py#L86) |
| function | `_exec_comfyui_history` | `(args)` | Get ComfyUI execution history. | [src](../../../core/tools/comfyui_tools.py#L118) |
| function | `_exec_comfyui_objects` | `(args)` | List available ComfyUI node types / models. | [src](../../../core/tools/comfyui_tools.py#L148) |

## `core/tools/commit_attributed_tool.py`
_Commit-værktøj uden shell — beskeden kan ikke fortolkes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_resolve_session_id` | `(args)` | Resolve the active session id from tool args or ContextVar. | [src](../../../core/tools/commit_attributed_tool.py#L71) |
| function | `_register_agent_commit` | `(repo, result)` | Anchor agent-branch commits durably so the ref gate survives branch deletion. | [src](../../../core/tools/commit_attributed_tool.py#L84) |
| function | `_exec_commit_attributed` | `(args)` | Commit eksplicitte stier med canonical attribution uden at gå gennem en shell. | [src](../../../core/tools/commit_attributed_tool.py#L105) |

## `core/tools/companion_push_tools.py`
_Tool: send_push_notification — proaktiv push til brugerens companion (mobil/desktop)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_send_push_notification` | `(args)` | — | [src](../../../core/tools/companion_push_tools.py#L41) |

## `core/tools/composer_suggest_tools.py`
_Jarvis' eget forslag i komponisten — den næste OPGAVE, i Bjørns ord._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_suggest_next_task` | `(args)` | — | [src](../../../core/tools/composer_suggest_tools.py#L44) |

## `core/tools/composites_tools.py`
_Composite tools interface — self-extension for Jarvis._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_composite_propose` | `(args)` | — | [src](../../../core/tools/composites_tools.py#L21) |
| function | `_exec_composite_list` | `(args)` | — | [src](../../../core/tools/composites_tools.py#L48) |
| function | `_exec_composite_get` | `(args)` | — | [src](../../../core/tools/composites_tools.py#L62) |
| function | `_exec_composite_invoke` | `(args)` | — | [src](../../../core/tools/composites_tools.py#L72) |
| function | `_exec_composite_approve` | `(args)` | — | [src](../../../core/tools/composites_tools.py#L82) |
| function | `_exec_composite_revoke` | `(args)` | — | [src](../../../core/tools/composites_tools.py#L98) |

## `core/tools/copilot_tool_pruning.py`
_Contextual tool pruning for GitHub Copilot / OpenAI-compatible providers._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `record_tool_usage` | `(tool_name)` | Record a tool call timestamp for recent-usage boost. Best-effort. | [src](../../../core/tools/copilot_tool_pruning.py#L398) |
| function | `_recent_tool_counts` | `()` | — | [src](../../../core/tools/copilot_tool_pruning.py#L404) |
| function | `_keyword_score_for_categories` | `(user_message)` | Return {tool_name: keyword_score} based on category keyword hits. | [src](../../../core/tools/copilot_tool_pruning.py#L414) |
| function | `select_tools_for_copilot` | `(tools, *, user_message=…, session_id=…, max_tools=…, stable_only=…)` | Return at most ``max_tools`` tool definitions, prioritised for this call. | [src](../../../core/tools/copilot_tool_pruning.py#L430) |
| function | `agent_contract_pinned` | `()` | De syv agent-vaerktoejer, FASTE i Jarvis' flade naar motoren er taendt (§7.3). | [src](../../../core/tools/copilot_tool_pruning.py#L525) |
| function | `_faestn_kraevede` | `(selected_names, seen, by_name, max_tools, user_message)` | Saet de vaerktoejer ind der SKAL overleve kappen, og skaer resten. | [src](../../../core/tools/copilot_tool_pruning.py#L535) |
| function | `spor_skill_match` | `(user_message)` | Spor at et skill matchede. Fæstner INGENTING — og det er hele rettelsen. | [src](../../../core/tools/copilot_tool_pruning.py#L571) |
| function | `_stable_idx` | `(name)` | Deterministic tiebreak — lexicographic by name. | [src](../../../core/tools/copilot_tool_pruning.py#L625) |
| function | `select_tools_for_visible` | `(tools, *, user_message=…, session_id=…, max_tools=…)` | Provider-neutral pruning wrapper for the visible lane. | [src](../../../core/tools/copilot_tool_pruning.py#L630) |

## `core/tools/counterfactual_tools.py`
_Counterfactual reflection tools — read-only exposition._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_row_to_dict` | `(row)` | Convert a sqlite Row to a plain dict, decoding the JSON fields. | [src](../../../core/tools/counterfactual_tools.py#L32) |
| function | `_exec_list_counterfactuals` | `(args)` | List recent counterfactuals with optional filters. | [src](../../../core/tools/counterfactual_tools.py#L45) |
| function | `_exec_read_counterfactual` | `(args)` | Read a single counterfactual by cf_id, with its bound prediction status. | [src](../../../core/tools/counterfactual_tools.py#L136) |
| function | `_exec_counterfactual_summary` | `(args)` | Aggregate stats across recent counterfactuals — useful for self-review. | [src](../../../core/tools/counterfactual_tools.py#L202) |

## `core/tools/curiosity_tools.py`
_Curiosity-budget tools — Phase 1 (AGI track #6 Åben udforskning)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_curiosity_wrap` | `(*, action, args, underlying_call, underlying_args)` | Common path for all 9 curiosity-tool wrappers. | [src](../../../core/tools/curiosity_tools.py#L37) |
| function | `_direct_list_skills` | `(_args)` | List skill files in workspace/skills/. Read-only, lightweight. | [src](../../../core/tools/curiosity_tools.py#L105) |
| function | `_direct_list_tools` | `(_args)` | Return all currently-registered tool names + descriptions. | [src](../../../core/tools/curiosity_tools.py#L122) |
| function | `_direct_search_events` | `(args)` | SELECT from events table — read-only, parameterised, bounded. | [src](../../../core/tools/curiosity_tools.py#L137) |
| function | `_exec_curiosity_search_memory` | `(args)` | — | [src](../../../core/tools/curiosity_tools.py#L176) |
| function | `_exec_curiosity_read_chronicles` | `(args)` | — | [src](../../../core/tools/curiosity_tools.py#L186) |
| function | `_exec_curiosity_read_dreams` | `(args)` | — | [src](../../../core/tools/curiosity_tools.py#L196) |
| function | `_exec_curiosity_read_model_config` | `(args)` | — | [src](../../../core/tools/curiosity_tools.py#L206) |
| function | `_exec_curiosity_read_mood` | `(args)` | — | [src](../../../core/tools/curiosity_tools.py#L216) |
| function | `_exec_curiosity_list_skills` | `(args)` | — | [src](../../../core/tools/curiosity_tools.py#L226) |
| function | `_exec_curiosity_list_tools` | `(args)` | — | [src](../../../core/tools/curiosity_tools.py#L235) |
| function | `_exec_curiosity_search_events` | `(args)` | — | [src](../../../core/tools/curiosity_tools.py#L244) |
| function | `_exec_curiosity_search_sessions` | `(args)` | — | [src](../../../core/tools/curiosity_tools.py#L257) |
| function | `_make_def` | `(name, description, extra_props, required)` | — | [src](../../../core/tools/curiosity_tools.py#L293) |

## `core/tools/custom_tool_factory.py`
_Permanent, governed Python-tool-fabrik (spor 5)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ToolFactoryError` | `` | Afvisning med en brugbar aarsag — vises til kalderen. | [src](../../../core/tools/custom_tool_factory.py#L109) |
| function | `tools_dir` | `()` | — | [src](../../../core/tools/custom_tool_factory.py#L114) |
| function | `_registry_path` | `()` | — | [src](../../../core/tools/custom_tool_factory.py#L122) |
| function | `_read_registry` | `()` | — | [src](../../../core/tools/custom_tool_factory.py#L126) |
| function | `_write_registry` | `(tools)` | — | [src](../../../core/tools/custom_tool_factory.py#L139) |
| function | `_source_path` | `(navn)` | — | [src](../../../core/tools/custom_tool_factory.py#L148) |
| function | `builtin_names` | `()` | Navne paa indbyggede vaerktoejer (alt der ikke er custom). | [src](../../../core/tools/custom_tool_factory.py#L153) |
| function | `_mod_root` | `(name)` | — | [src](../../../core/tools/custom_tool_factory.py#L174) |
| function | `analyse_source` | `(source)` | AST-tjek + effektudledning. Rejser ToolFactoryError. Exec'er ALDRIG. | [src](../../../core/tools/custom_tool_factory.py#L178) |
| function | `_validate_schema` | `(parameters)` | — | [src](../../../core/tools/custom_tool_factory.py#L247) |
| function | `create_tool` | `(navn, description, parameters, source)` | — | [src](../../../core/tools/custom_tool_factory.py#L267) |
| function | `delete_tool` | `(navn)` | — | [src](../../../core/tools/custom_tool_factory.py#L296) |
| function | `list_tools` | `()` | — | [src](../../../core/tools/custom_tool_factory.py#L312) |
| function | `show_source` | `(navn)` | — | [src](../../../core/tools/custom_tool_factory.py#L318) |
| function | `is_custom` | `(navn)` | — | [src](../../../core/tools/custom_tool_factory.py#L328) |
| function | `effect_for` | `(navn)` | — | [src](../../../core/tools/custom_tool_factory.py#L332) |
| function | `approval_for` | `(navn)` | — | [src](../../../core/tools/custom_tool_factory.py#L337) |
| function | `_safe_import` | `(name, globals=…, locals=…, fromlist=…, level=…)` | — | [src](../../../core/tools/custom_tool_factory.py#L343) |
| function | `_restricted_builtins` | `()` | — | [src](../../../core/tools/custom_tool_factory.py#L352) |
| function | `invoke` | `(navn, args)` | Foerste og eneste sted kroppen exec'es. Kaldes fra handleren. | [src](../../../core/tools/custom_tool_factory.py#L362) |
| function | `_make_handler` | `(navn)` | — | [src](../../../core/tools/custom_tool_factory.py#L407) |
| function | `_definition` | `(navn, meta)` | — | [src](../../../core/tools/custom_tool_factory.py#L418) |
| function | `_register_one` | `(navn, meta)` | — | [src](../../../core/tools/custom_tool_factory.py#L426) |
| function | `_unregister_one` | `(navn)` | — | [src](../../../core/tools/custom_tool_factory.py#L437) |
| function | `_bust_cache` | `(navn)` | — | [src](../../../core/tools/custom_tool_factory.py#L447) |
| function | `load_registry` | `(handlers=…, definitions=…)` | Frisk indlaesning af registret. Registrerer handlere + definitioner. | [src](../../../core/tools/custom_tool_factory.py#L455) |
| function | `_wrap` | `(fn)` | — | [src](../../../core/tools/custom_tool_factory.py#L495) |
| function | `_exec_create` | `(a)` | — | [src](../../../core/tools/custom_tool_factory.py#L504) |
| function | `_exec_list` | `(a)` | — | [src](../../../core/tools/custom_tool_factory.py#L508) |
| function | `_exec_delete` | `(a)` | — | [src](../../../core/tools/custom_tool_factory.py#L512) |
| function | `_exec_show` | `(a)` | — | [src](../../../core/tools/custom_tool_factory.py#L516) |
| function | `_name_param` | `(desc)` | — | [src](../../../core/tools/custom_tool_factory.py#L528) |
| function | `install` | `(handlers, definitions)` | Kaldes ved opstart fra simple_tools: styre-vaerktoejer + registret. | [src](../../../core/tools/custom_tool_factory.py#L562) |

## `core/tools/daemon_alert_tools.py`
_Daemon health alert — detects inactive/crashed daemons and sends notifications._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load_alert_state` | `()` | — | [src](../../../core/tools/daemon_alert_tools.py#L14) |
| function | `_save_alert_state` | `(data)` | — | [src](../../../core/tools/daemon_alert_tools.py#L21) |
| function | `_hours_since` | `(iso_str)` | — | [src](../../../core/tools/daemon_alert_tools.py#L26) |
| function | `_process_start_time` | `()` | Actual start time of this process (psutil create_time), tz-aware UTC. | [src](../../../core/tools/daemon_alert_tools.py#L41) |
| function | `_parse_dt` | `(iso_str)` | — | [src](../../../core/tools/daemon_alert_tools.py#L53) |
| function | `_in_boot_grace` | `(last_run_at, cadence_min, boot, now)` | True if the daemon's last run predates this process AND we are still | [src](../../../core/tools/daemon_alert_tools.py#L63) |
| function | `_exec_daemon_health_alert` | `(args)` | — | [src](../../../core/tools/daemon_alert_tools.py#L77) |
| function | `_exec_daemon_alert_status` | `(args)` | Show when each daemon was last alerted. | [src](../../../core/tools/daemon_alert_tools.py#L204) |
| function | `_exec_restart_overdue_daemons` | `(args)` | Restart daemons that have been overdue for more than threshold_minutes. | [src](../../../core/tools/daemon_alert_tools.py#L219) |

## `core/tools/db_query_tool.py`
_`db_query` — laeseadgang til Jarvis' database, med skemaet i fejlen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_json_safe_cell` | `(v)` | Coerce a raw SQLite cell value to a JSON-safe type. BLOB/bytes → utf-8 | [src](../../../core/tools/db_query_tool.py#L46) |
| function | `_tabeller` | `(conn)` | — | [src](../../../core/tools/db_query_tool.py#L65) |
| function | `_kolonner` | `(conn, tabel)` | — | [src](../../../core/tools/db_query_tool.py#L72) |
| function | `skema_hint` | `(conn, fejl, sql)` | De navne der FINDES, givet en fejl om et navn der ikke gjorde. | [src](../../../core/tools/db_query_tool.py#L81) |
| function | `_exec_db_query` | `(args)` | Run a read-only SELECT query against Jarvis' database. | [src](../../../core/tools/db_query_tool.py#L129) |

## `core/tools/decisions_tools.py`
_Behavioral decisions tools — Jarvis-facing closure of reflection→behavior._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_decision_create` | `(args)` | — | [src](../../../core/tools/decisions_tools.py#L19) |
| function | `_exec_decision_review` | `(args)` | — | [src](../../../core/tools/decisions_tools.py#L40) |
| function | `_exec_decision_list` | `(args)` | — | [src](../../../core/tools/decisions_tools.py#L63) |
| function | `_exec_decision_get` | `(args)` | — | [src](../../../core/tools/decisions_tools.py#L85) |
| function | `_exec_decision_update` | `(args)` | — | [src](../../../core/tools/decisions_tools.py#L102) |
| function | `_exec_decision_revoke` | `(args)` | — | [src](../../../core/tools/decisions_tools.py#L143) |

## `core/tools/default_bash_session.py`
_Default persistent bash-session ownership for the one-shot ``bash`` tool._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_default_bash_session_scope` | `(args=…)` | Return a stable owner/session scope for the ordinary ``bash`` tool. | [src](../../../core/tools/default_bash_session.py#L19) |
| function | `_get_or_open_default_bash_session` | `(scope=…)` | — | [src](../../../core/tools/default_bash_session.py#L39) |
| function | `_reset_default_bash_session` | `(scope=…)` | — | [src](../../../core/tools/default_bash_session.py#L122) |

## `core/tools/desk_browser_tools.py`
_Jarvis' EGEN browser inde i desk — otte værktøjer over broen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_bro` | `(*, tool, args, user_id, timeout_s)` | Kald desk-broen. Returnerer den UDPAKKEDE resultat-værdi. | [src](../../../core/tools/desk_browser_tools.py#L45) |
| function | `_koer` | `(tool, args, runtime_args, *, timeout_s)` | Fælles vej: find brugeren, kald broen i hoved-loopet, svar ærligt. | [src](../../../core/tools/desk_browser_tools.py#L54) |
| function | `_tab_id` | `(args)` | `tab_id` er valgfri; udelades den, rammer broen den AKTIVE fane. | [src](../../../core/tools/desk_browser_tools.py#L72) |
| function | `_vis_panelet` | `(runtime_args)` | Bed desk om at vise browser-panelet — uden at vente på svaret. | [src](../../../core/tools/desk_browser_tools.py#L83) |
| function | `_gem_billede` | `(resultat)` | Skriv broens base64-billede til en fil og svar med STIEN. | [src](../../../core/tools/desk_browser_tools.py#L106) |
| function | `_exec_jarvis_browser_open` | `(args)` | — | [src](../../../core/tools/desk_browser_tools.py#L135) |
| function | `_exec_jarvis_browser_navigate` | `(args)` | — | [src](../../../core/tools/desk_browser_tools.py#L145) |
| function | `_exec_jarvis_browser_read` | `(args)` | — | [src](../../../core/tools/desk_browser_tools.py#L153) |
| function | `_exec_jarvis_browser_click` | `(args)` | — | [src](../../../core/tools/desk_browser_tools.py#L163) |
| function | `_exec_jarvis_browser_type` | `(args)` | — | [src](../../../core/tools/desk_browser_tools.py#L172) |
| function | `_exec_jarvis_browser_screenshot` | `(args)` | — | [src](../../../core/tools/desk_browser_tools.py#L180) |
| function | `_exec_jarvis_browser_tabs` | `(args)` | — | [src](../../../core/tools/desk_browser_tools.py#L192) |
| function | `_exec_jarvis_browser_close` | `(args)` | — | [src](../../../core/tools/desk_browser_tools.py#L196) |
| function | `_nr` | `(desc)` | — | [src](../../../core/tools/desk_browser_tools.py#L207) |

## `core/tools/desk_view_tools.py`
_Jarvis styrer desk-vinduet indefra — Claude Desktops `ccd_view`-værktøjer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_session` | `()` | — | [src](../../../core/tools/desk_view_tools.py#L31) |
| function | `_spoerg` | `(op, args)` | — | [src](../../../core/tools/desk_view_tools.py#L39) |
| function | `_runtime` | `(args)` | De `_`-nøgler runtime sprøjter ind (samtalens id) — skal med videre. | [src](../../../core/tools/desk_view_tools.py#L58) |
| function | `_exec_get_layout` | `(args)` | — | [src](../../../core/tools/desk_view_tools.py#L63) |
| function | `_exec_show_pane` | `(args)` | — | [src](../../../core/tools/desk_view_tools.py#L67) |
| function | `_exec_close_pane` | `(args)` | — | [src](../../../core/tools/desk_view_tools.py#L81) |
| function | `_exec_set_chat_flow_preference` | `(args)` | Persist presentation state for the verified current run principal. | [src](../../../core/tools/desk_view_tools.py#L88) |

## `core/tools/desktop_tools.py`
_Jarvis' desktop som ét kaldbart værktøj — ni medlemmer i én handling._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ejer_workspace` | `()` | Ejerens workspace-navn. Kontekstens default når intet er bundet. | [src](../../../core/tools/desktop_tools.py#L42) |
| function | `_session` | `()` | Kalderens X-session, startet hvis den ikke kører. | [src](../../../core/tools/desktop_tools.py#L53) |
| function | `_gem` | `(jpeg, navn)` | Skriv JPEG'en til en fil og svar med stien. | [src](../../../core/tools/desktop_tools.py#L90) |
| function | `_svar` | `(resultat)` | — | [src](../../../core/tools/desktop_tools.py#L100) |
| function | `_koer` | `(action, args)` | Udfør én handling. Aldrig exception — en fejl er et svar, ikke et crash. | [src](../../../core/tools/desktop_tools.py#L106) |
| function | `_exec_jarvis_desktop` | `(args)` | — | [src](../../../core/tools/desktop_tools.py#L178) |
| function | `_nr` | `(desc)` | — | [src](../../../core/tools/desktop_tools.py#L189) |

## `core/tools/document_create_tools.py`
_Opret-dokumenter: Word, Excel, PowerPoint og PDF._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_udgiv` | `(sti, filnavn, args=…)` | Send en genereret fil gennem den ene udlevering der findes. | [src](../../../core/tools/document_create_tools.py#L52) |
| function | `_filnavn` | `(raa, standard_navn, endelse)` | Sikrér en brugbar fil-endelse; ellers tilføj den. | [src](../../../core/tools/document_create_tools.py#L79) |
| function | `_linjer` | `(indhold)` | Normalisér `indhold` til linjer — accepterer streng eller liste. | [src](../../../core/tools/document_create_tools.py#L88) |
| function | `_blokke` | `(linjer)` | Parse linjer til (slags, tekst, niveau). | [src](../../../core/tools/document_create_tools.py#L95) |
| function | `_exec_pdf_create` | `(args)` | Opret en PDF af overskrifter, afsnit og punktopstilling. | [src](../../../core/tools/document_create_tools.py#L240) |
| function | `_exec_docx_create` | `(args)` | Opret et Word-dokument af overskrifter, afsnit og punktopstilling. | [src](../../../core/tools/document_create_tools.py#L310) |
| function | `_exec_xlsx_create` | `(args)` | Opret et regneark. `ark` = [{navn, kolonner, rækker}] eller `rækker`. | [src](../../../core/tools/document_create_tools.py#L349) |
| function | `_exec_pptx_create` | `(args)` | Opret en præsentation. `slides` = [{titel, punkter, note}]. | [src](../../../core/tools/document_create_tools.py#L455) |

## `core/tools/file_tools_exec.py`
_Fil-tool executors (read_file / write_file / edit_file / read_tool_result /_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ws_read_text` | `(path)` | Læs encryption-aware (member .enc transparent). None hvis intet findes. | [src](../../../core/tools/file_tools_exec.py#L22) |
| function | `_ws_write_text` | `(path, content)` | Skriv encryption-aware (member → .enc når ENCRYPT_ON_WRITE on). | [src](../../../core/tools/file_tools_exec.py#L28) |
| function | `_ws_path_exists` | `(path)` | Eksistens encryption-aware: plaintext eller member .enc. | [src](../../../core/tools/file_tools_exec.py#L34) |
| function | `_record_active_file` | `(path, op, args)` | Live-highlight: notér at Jarvis (i brugerens kontekst) rører `path`, så | [src](../../../core/tools/file_tools_exec.py#L42) |
| function | `_safe_readback` | `(path)` | Læs filen tilbage — selv-sikker. None = den kunne ikke læses. | [src](../../../core/tools/file_tools_exec.py#L73) |
| function | `_disk_readback` | `(path, *, start_line, span=…, mark=…)` | Nummereret udsnit af filen som den står på disken EFTER skrivningen. | [src](../../../core/tools/file_tools_exec.py#L86) |
| function | `_er_stor_almindelig_fil` | `(target)` | En almindelig fil over `MAX_FULD_LAESNING_BYTES`? Krypterede `.enc`-filer og alt | [src](../../../core/tools/file_tools_exec.py#L123) |
| function | `_noter_laesning_guard` | `(path, args)` | Registrér `path` som LÆST i denne session — nøglen read-before-write-vagten slår op i. | [src](../../../core/tools/file_tools_exec.py#L132) |
| function | `_noter_laesning` | `(target, args)` | Fælles for begge læsestier: read-before-write-guarden og live-fremhævningen. | [src](../../../core/tools/file_tools_exec.py#L164) |
| function | `_laes_stor_fil` | `(target, args)` | Læs en STOR fil uden at indlæse den: afvis binære, stream et linjeinterval, ellers | [src](../../../core/tools/file_tools_exec.py#L170) |
| function | `_exec_read_file` | `(args)` | — | [src](../../../core/tools/file_tools_exec.py#L253) |
| function | `_exec_read_tool_result` | `(args)` | — | [src](../../../core/tools/file_tools_exec.py#L342) |
| function | `_exec_read_self_docs` | `(args)` | — | [src](../../../core/tools/file_tools_exec.py#L365) |
| function | `_trust_giver_adgang` | `(args)` | Har dette kald adgang til at springe «uden for workspace»-kortet over? | [src](../../../core/tools/file_tools_exec.py#L381) |
| function | `_exec_write_file` | `(args)` | — | [src](../../../core/tools/file_tools_exec.py#L422) |
| function | `linjetal` | `(gammel, ny, erstatninger)` | (tilføjet, fjernet) for én erstatning ganget op — git-diff-semantik. | [src](../../../core/tools/file_tools_exec.py#L513) |
| function | `_exec_edit_file` | `(args)` | — | [src](../../../core/tools/file_tools_exec.py#L545) |

## `core/tools/force_handlers.py`
_Force-handlere — værktøjer der kører EFTER et menneske har godkendt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_operator_bash` | `(args)` | Sen import: simple_tools_operator traekker paa broen, som traekker paa | [src](../../../core/tools/force_handlers.py#L54) |
| function | `_exec_bash` | `(args)` | Facade → ``simple_tools._exec_bash`` (honorér test-patch-søm). | [src](../../../core/tools/force_handlers.py#L69) |
| function | `_canonicalize_workspace_target` | `(target)` | Sen import: bor i simple_tools, som importerer DENNE fil. En import paa | [src](../../../core/tools/force_handlers.py#L81) |
| function | `_force_write_file` | `(args)` | Write file bypassing approval (blocked paths still blocked). | [src](../../../core/tools/force_handlers.py#L88) |
| function | `_force_edit_file` | `(args)` | Edit file bypassing approval (blocked paths still blocked). | [src](../../../core/tools/force_handlers.py#L132) |
| function | `_force_bash` | `(args)` | Kør bash uden godkendelses-prompt. Blokerede kommandoer stoppes stadig. | [src](../../../core/tools/force_handlers.py#L183) |
| function | `_force_operator_bash` | `(args)` | Kør operator_bash direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L213) |
| function | `_force_operator_open_url` | `(args)` | Åbn URL direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L218) |
| function | `_force_stripe_create_issuing_card` | `(args)` | Opret kortet EFTER at Bjørn har sagt ja. Uden denne ville godkendelsen | [src](../../../core/tools/force_handlers.py#L232) |
| function | `_force_gmail_send` | `(args)` | Send mailen direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L239) |
| function | `_force_calendar_create_event` | `(args)` | Opret begivenheden direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L244) |
| function | `_force_docs_append` | `(args)` | Skriv i dokumentet direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L249) |
| function | `_force_sheets_write` | `(args)` | Skriv i regnearket direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L254) |
| function | `_force_docs_create` | `(args)` | Opret dokumentet direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L259) |
| function | `_force_sheets_create` | `(args)` | Opret regnearket direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L264) |
| function | `_force_slides_create` | `(args)` | Opret præsentationen direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L269) |
| function | `_force_operator_write_file` | `(args)` | Skriv filen paa operatoerens maskine direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L274) |
| function | `_force_operator_edit_file` | `(args)` | Redigér filen paa operatoerens maskine direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L279) |
| function | `_force_operator_launch_app` | `(args)` | Start program direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L284) |
| function | `_force_operator_browser_evaluate` | `(args)` | Kør browser-JavaScript direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L289) |
| function | `_force_operator_kill_process` | `(args)` | Afslut proces direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L294) |
| function | `_force_operator_record_audio` | `(args)` | Optag lyd direkte efter chat-godkendelse. | [src](../../../core/tools/force_handlers.py#L299) |

