# `core.tools.03` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/tools/native_tool_gate.py`
_Native-tool lås/lås-op — en runtime allowlist Bjørn styrer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `disabled_tools` | `()` | Sættet af låste native tool-navne. Fail-open → tom mængde. | [src](../../../core/tools/native_tool_gate.py#L16) |
| function | `is_disabled` | `(name)` | — | [src](../../../core/tools/native_tool_gate.py#L26) |
| function | `set_tool_disabled` | `(name, disabled)` | Lås (disabled=True) eller lås-op (False) et native tool. Returnerer det nye sæt. | [src](../../../core/tools/native_tool_gate.py#L30) |

## `core/tools/nexus_post_tool.py`
_`nexus_post` — Jarvis' egen Nexus-post i ét værktøj._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_mandat` | `()` | — | [src](../../../core/tools/nexus_post_tool.py#L88) |
| function | `_alder` | `(created_at)` | — | [src](../../../core/tools/nexus_post_tool.py#L94) |
| function | `_linje` | `(record)` | — | [src](../../../core/tools/nexus_post_tool.py#L106) |
| function | `_nye` | `()` | — | [src](../../../core/tools/nexus_post_tool.py#L115) |
| function | `_ubesluttede` | `()` | — | [src](../../../core/tools/nexus_post_tool.py#L140) |
| function | `_rum` | `(mandat)` | — | [src](../../../core/tools/nexus_post_tool.py#L149) |
| function | `_laes` | `(mandat, message_id)` | — | [src](../../../core/tools/nexus_post_tool.py#L174) |
| function | `_tjek_ekstra` | `(original, ekstra)` | Fejltekst hvis `besvarer_ogsaa` rummer noget svaret ikke kan dække; ellers ''. | [src](../../../core/tools/nexus_post_tool.py#L190) |
| function | `_svar` | `(mandat, a)` | — | [src](../../../core/tools/nexus_post_tool.py#L212) |
| function | `_exec_nexus_post` | `(arguments=…, **_kw)` | — | [src](../../../core/tools/nexus_post_tool.py#L259) |

## `core/tools/no_reply_tools.py`
_no_reply — det terminale udfald: turen slutter med stilhed og et spor._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_nyeste_brugerbesked` | `(session_id)` | Den persisterede brugerbesked turen svarer på — eller "" hvis ingen. | [src](../../../core/tools/no_reply_tools.py#L44) |
| function | `_uafsluttet` | `(session_id)` | Er der noget uafsluttet i denne session? ``""`` = nej. | [src](../../../core/tools/no_reply_tools.py#L72) |
| function | `_exec_no_reply` | `(args)` | — | [src](../../../core/tools/no_reply_tools.py#L112) |

## `core/tools/notification_tools.py`
_Native tools til notifikations-præferencer (notif-routing spec §4)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_uid` | `(args)` | — | [src](../../../core/tools/notification_tools.py#L12) |
| function | `exec_get_notification_preferences` | `(args)` | — | [src](../../../core/tools/notification_tools.py#L23) |
| function | `exec_set_notification_preferences` | `(args)` | Args (alle valgfri): global, briefing, reminder, reach_out, team_invite, | [src](../../../core/tools/notification_tools.py#L36) |

## `core/tools/notify_out_tools.py`
_Unified outgoing notification pipeline — ntfy, Discord, Slack, generic webhooks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/tools/notify_out_tools.py#L14) |
| function | `_save` | `(data)` | — | [src](../../../core/tools/notify_out_tools.py#L26) |
| function | `_caller_uid` | `()` | user_id for medlem-kalderen, eller "" hvis kalderen er ejeren. | [src](../../../core/tools/notify_out_tools.py#L36) |
| function | `_bucket` | `(data, uid, *, create=…)` | Kanal-dict for ``uid`` ("" = ejer). Muterbar kun hvis den findes/create. | [src](../../../core/tools/notify_out_tools.py#L63) |
| function | `_send_ntfy` | `(message, title, priority)` | — | [src](../../../core/tools/notify_out_tools.py#L82) |
| function | `_send_discord` | `(url, message, title)` | — | [src](../../../core/tools/notify_out_tools.py#L90) |
| function | `_send_slack` | `(url, message, title)` | — | [src](../../../core/tools/notify_out_tools.py#L103) |
| function | `_send_generic` | `(url, message, title, extra)` | — | [src](../../../core/tools/notify_out_tools.py#L117) |
| function | `_send_ntfy_url` | `(url, message, title, priority)` | Medlems-ntfy: POST til medlemmets EGET topic-url (aldrig ejerens topic). | [src](../../../core/tools/notify_out_tools.py#L134) |
| function | `_dispatch` | `(channel_cfg, message, title, priority, *, member=…)` | — | [src](../../../core/tools/notify_out_tools.py#L146) |
| function | `_exec_notify_out` | `(args)` | — | [src](../../../core/tools/notify_out_tools.py#L167) |
| function | `_exec_notify_channel_add` | `(args)` | — | [src](../../../core/tools/notify_out_tools.py#L207) |
| function | `_exec_notify_channel_list` | `(args)` | — | [src](../../../core/tools/notify_out_tools.py#L231) |
| function | `_exec_notify_channel_delete` | `(args)` | — | [src](../../../core/tools/notify_out_tools.py#L243) |

## `core/tools/nudge_broend_tools.py`
_Nudge-brønd tools — Jarvis inspicerer, sender og afviser nudges._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_nudge_inspect` | `(args)` | Vis pending nudges. | [src](../../../core/tools/nudge_broend_tools.py#L12) |
| function | `_exec_nudge_send` | `(args)` | Send en nudge via notify_user (webchat/Discord). | [src](../../../core/tools/nudge_broend_tools.py#L53) |
| function | `_exec_nudge_dismiss` | `(args)` | Afvis ét eller alle nudges. | [src](../../../core/tools/nudge_broend_tools.py#L137) |
| function | `_exec_nudge_vent` | `(args)` | Trin 4: saet en nudge i venter — ikke afvist, ikke gentaget. | [src](../../../core/tools/nudge_broend_tools.py#L172) |

## `core/tools/nudge_tools.py`
_Tools Jarvis uses to surface or dismiss pending nudges._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_list_pending_nudges` | `(args)` | — | [src](../../../core/tools/nudge_tools.py#L22) |
| function | `_exec_surface_nudge` | `(args)` | — | [src](../../../core/tools/nudge_tools.py#L31) |
| function | `_exec_dismiss_nudge` | `(args)` | — | [src](../../../core/tools/nudge_tools.py#L43) |

## `core/tools/openrouter_image_tools.py`
_OpenRouter billed-generering — Gemini tegner, diffusion maler (målt 12/9-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_credentials` | `()` | Returnér (api_key, profil). Læses fra auth-laget — aldrig hardkodet. | [src](../../../core/tools/openrouter_image_tools.py#L89) |
| function | `_generated_dir` | `()` | — | [src](../../../core/tools/openrouter_image_tools.py#L132) |
| function | `_clamp` | `(value, lo, hi)` | — | [src](../../../core/tools/openrouter_image_tools.py#L137) |
| function | `_safe_filename` | `(prompt, gen_id, ext)` | — | [src](../../../core/tools/openrouter_image_tools.py#L141) |
| function | `_write_sidecar` | `(image_path, metadata)` | — | [src](../../../core/tools/openrouter_image_tools.py#L149) |
| function | `_as_reference` | `(source)` | Gør en sti/URL/data-URL til et ``input_references``-element. | [src](../../../core/tools/openrouter_image_tools.py#L159) |
| function | `_report_cost` | `(usage, *, model, run_id=…)` | Bogfør den FAKTISKE pris fra OpenRouter. Returnerer cost_usd. | [src](../../../core/tools/openrouter_image_tools.py#L194) |
| function | `_post` | `(body, *, timeout=…)` | Ét POST til billed-endpointet. Kaster aldrig — returnerer fejl-dict. | [src](../../../core/tools/openrouter_image_tools.py#L235) |
| function | `_save_images` | `(data, *, prompt, model, gen_id, save_dir=…, ekstra=…)` | Dekodér, gem og registrér billederne fra et svar. Delt af begge veje. | [src](../../../core/tools/openrouter_image_tools.py#L273) |
| function | `generate_image` | `(*, prompt, model=…, aspect_ratio=…, resolution=…, quality=…, output_format=…, n=…, seed=…, references=…, save_dir=…, timeout=…)` | Generér (eller redigér) et billede via OpenRouter. Betalt — se cost_usd. | [src](../../../core/tools/openrouter_image_tools.py#L404) |
| function | `edit_image` | `(*, reference, prompt, model=…, aspect_ratio=…, resolution=…, n=…, seed=…, save_dir=…, timeout=…)` | Redigér et eksisterende billede: reference + instruktion → nyt billede. | [src](../../../core/tools/openrouter_image_tools.py#L467) |
| function | `_haeng_paa_turen` | `(args, result)` | Læg det genererede billede på turen, så klienten kan vise det i tråden. | [src](../../../core/tools/openrouter_image_tools.py#L498) |
| function | `_synlighed_tekst` | `(haengt, result)` | Tom når alle billeder er synlige; ellers en ærlig advarsel til modellen. | [src](../../../core/tools/openrouter_image_tools.py#L550) |
| function | `_exec_openrouter_image` | `(args)` | — | [src](../../../core/tools/openrouter_image_tools.py#L562) |
| function | `_exec_openrouter_image_edit` | `(args)` | — | [src](../../../core/tools/openrouter_image_tools.py#L596) |

## `core/tools/operational_core_tools.py`
_Guaranteed operational native tool core and closed validation helpers._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OperationalCoreError` | `` | Base typed fail-closed error for guaranteed native-core invariants. | [src](../../../core/tools/operational_core_tools.py#L38) |
| class | `OperationalCoreCapacityError` | `` | Raised when the required native tool union exceeds the configured cap. | [src](../../../core/tools/operational_core_tools.py#L42) |
| method | `OperationalCoreCapacityError.__init__` | `(self, *, required_names, cap, operational_names=…)` | — | [src](../../../core/tools/operational_core_tools.py#L50) |
| class | `MissingRequiredToolDefinitionError` | `` | Raised when an authorized required tool lacks a valid callable definition. | [src](../../../core/tools/operational_core_tools.py#L69) |
| method | `MissingRequiredToolDefinitionError.__init__` | `(self, *, missing_definitions=…, unregistered_tools=…, malformed_definitions=…)` | — | [src](../../../core/tools/operational_core_tools.py#L72) |
| function | `tool_def_name` | `(tool_def)` | Extract canonical tool name from a tool schema dict, or '' if absent. | [src](../../../core/tools/operational_core_tools.py#L93) |
| function | `is_valid_tool_definition` | `(tool_def)` | Return True if ``tool_def`` has a valid callable tool schema structure. | [src](../../../core/tools/operational_core_tools.py#L105) |
| function | `discover_registered_tool_names` | `()` | Return executable tool names registered in this process. | [src](../../../core/tools/operational_core_tools.py#L127) |
| function | `index_catalog_definitions` | `(tools, *, registered_names=…)` | Index valid, callable definitions preserving supplied catalog order. | [src](../../../core/tools/operational_core_tools.py#L156) |
| function | `resolve_required_in_catalog` | `(required_names, by_name, *, authorized_names=…, registered_names=…, malformed_names=…, unregistered_names=…)` | Intersect required names with ``by_name`` and fail closed on missing | [src](../../../core/tools/operational_core_tools.py#L191) |
| function | `assert_required_within_cap` | `(required_in_catalog, cap)` | Fail closed with ``OperationalCoreCapacityError`` if required > cap. | [src](../../../core/tools/operational_core_tools.py#L245) |
| function | `validate_operational_definitions` | `(definitions, *, role, scope)` | Verify native operational availability at the real authorized catalog boundary. | [src](../../../core/tools/operational_core_tools.py#L261) |

## `core/tools/operator_background.py`
_Baggrunds-shells paa operatoerens maskine — paritet med jarvis-code._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_new_id` | `()` | — | [src](../../../core/tools/operator_background.py#L36) |
| function | `_valid` | `(shell_id)` | Kun vores egne id'er. Uden det kunne et id smugle sti-fragmenter ind i | [src](../../../core/tools/operator_background.py#L40) |
| function | `start_async` | `(*, command, user_id, cwd=…, titel=…, timeout_s=…)` | Start en loesrevet baggrunds-shell. Returnerer {shell_id, pid}. | [src](../../../core/tools/operator_background.py#L46) |
| function | `read_async` | `(*, shell_id, user_id, since=…, timeout_s=…)` | Laes NYT output siden byte-offset `since`. | [src](../../../core/tools/operator_background.py#L104) |
| function | `read_many_async` | `(*, offsets, user_id, max_bytes_per_job=…, timeout_s=…)` | Read bounded incremental output for several operator jobs in one hop. | [src](../../../core/tools/operator_background.py#L144) |
| function | `kill_async` | `(*, shell_id, user_id, timeout_s=…)` | Draeb en baggrunds-shell. Idempotent: en allerede doed shell er ikke en fejl. | [src](../../../core/tools/operator_background.py#L207) |

## `core/tools/operator_bash_session.py`
_operator_bash_session — vedvarende-FØLELSE bash-session på operatorens maskine._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/tools/operator_bash_session.py#L26) |
| function | `_q` | `(s)` | — | [src](../../../core/tools/operator_bash_session.py#L30) |
| function | `_reap` | `()` | — | [src](../../../core/tools/operator_bash_session.py#L34) |
| function | `_extract_cwd` | `(out)` | Pluk cwd-markøren ud af stdout og fjern den fra det Jarvis ser. | [src](../../../core/tools/operator_bash_session.py#L41) |
| function | `_exec_operator_bash_session_open` | `(args)` | — | [src](../../../core/tools/operator_bash_session.py#L52) |
| function | `_exec_operator_bash_session_run` | `(args)` | — | [src](../../../core/tools/operator_bash_session.py#L66) |
| function | `_render_text` | `(inner)` | Læsbart output som en `text`-nøgle — og dét er ikke kosmetik. | [src](../../../core/tools/operator_bash_session.py#L123) |
| function | `_exec_operator_bash_session_close` | `(args)` | — | [src](../../../core/tools/operator_bash_session.py#L162) |
| function | `_exec_operator_bash_session_list` | `(_args)` | — | [src](../../../core/tools/operator_bash_session.py#L178) |

## `core/tools/operator_tools.py`
_Operator-side tools — execute on operator's desktop via JarvisX bridge._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_workspace_scoped_args` | `(payload, workspace_root)` | — | [src](../../../core/tools/operator_tools.py#L26) |
| function | `_bridge_call` | `(*, tool, args, user_id, timeout_s=…, on_output=…, tool_use_id=…)` | Common dispatch helper. Raises RuntimeError on bridge failure. | [src](../../../core/tools/operator_tools.py#L34) |
| function | `operator_read_file_async` | `(*, path, user_id, workspace_root=…, timeout_s=…)` | Read a file from the operator's desktop. | [src](../../../core/tools/operator_tools.py#L63) |
| function | `operator_read_file` | `(*, path, user_id, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L77) |
| function | `operator_write_file_async` | `(*, path, content, user_id, timeout_s=…)` | Write content to a file on the operator's desktop. Creates parents | [src](../../../core/tools/operator_tools.py#L84) |
| function | `operator_file_snapshot_async` | `(*, path, user_id, timeout_s=…)` | Read a bounded text snapshot or an explicit missing-file marker. | [src](../../../core/tools/operator_tools.py#L103) |
| function | `operator_remove_file_async` | `(*, path, user_id, expected_sha256, expected_mode, timeout_s=…)` | Remove only a newly created file matching its last observed fingerprint. | [src](../../../core/tools/operator_tools.py#L111) |
| function | `operator_edit_file_async` | `(*, path, old_string, new_string, replace_all=…, user_id, timeout_s=…)` | Find/replace in a file on the operator's desktop. Returns | [src](../../../core/tools/operator_tools.py#L127) |
| function | `operator_multi_edit_async` | `(*, path, edits, user_id, timeout_s=…)` | Flere redigeringer i ÉN fil, ét bro-kald. Findes ikke i jarvis-code's | [src](../../../core/tools/operator_tools.py#L182) |
| function | `operator_multi_edit` | `(*, path, edits, user_id, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L236) |
| function | `operator_glob_async` | `(*, pattern, cwd=…, max_results=…, user_id, workspace_root=…, timeout_s=…)` | Find files matching a glob pattern on the operator's desktop. | [src](../../../core/tools/operator_tools.py#L245) |
| function | `operator_grep_async` | `(*, pattern, path=…, glob=…, case_insensitive=…, max_results=…, user_id, workspace_root=…, timeout_s=…)` | Search for regex pattern in files on the operator's desktop. | [src](../../../core/tools/operator_tools.py#L273) |
| function | `operator_list_dir_async` | `(*, path, user_id, workspace_root=…, timeout_s=…)` | List directory contents on the operator's desktop. | [src](../../../core/tools/operator_tools.py#L305) |
| function | `operator_webfetch_async` | `(*, url, method=…, headers=…, body=…, timeout_s=…, user_id)` | Fetch a URL from the operator's local network via the bridge. | [src](../../../core/tools/operator_tools.py#L327) |
| function | `operator_bash_async` | `(*, command, cwd=…, timeout_s=…, user_id, skip_approval=…, on_output=…, tool_use_id=…)` | Run a shell command on the operator's desktop. | [src](../../../core/tools/operator_tools.py#L363) |
| function | `operator_screenshot_async` | `(*, user_id, display_id=…, save_path=…, format=…, jpeg_quality=…, timeout_s=…)` | Capture a screenshot of the operator's desktop. | [src](../../../core/tools/operator_tools.py#L407) |
| function | `operator_open_url_async` | `(*, url, user_id, skip_approval=…, timeout_s=…)` | Open a URL in the operator s default browser. Returns {approved, opened, url}. | [src](../../../core/tools/operator_tools.py#L467) |
| function | `operator_launch_app_async` | `(*, path, user_id, args=…, cwd=…, skip_approval=…, timeout_s=…)` | Launch an installed app on the operator s machine. | [src](../../../core/tools/operator_tools.py#L487) |
| function | `operator_mouse_move_async` | `(*, x, y, user_id, smooth=…, timeout_s=…)` | Move the operator s mouse cursor to (x, y) screen coordinates. | [src](../../../core/tools/operator_tools.py#L524) |
| function | `operator_mouse_click_async` | `(*, user_id, button=…, double=…, x=…, y=…, timeout_s=…)` | Click the mouse on the operator s desktop, optionally moving first. | [src](../../../core/tools/operator_tools.py#L545) |
| function | `operator_mouse_position_async` | `(*, user_id, timeout_s=…)` | Get the current mouse cursor position on the operator s desktop. | [src](../../../core/tools/operator_tools.py#L572) |
| function | `operator_keyboard_type_async` | `(*, text, user_id, delay_ms=…, timeout_s=…)` | Type a string into the operator s currently focused window. | [src](../../../core/tools/operator_tools.py#L590) |
| function | `operator_keyboard_press_async` | `(*, keys, user_id, timeout_s=…)` | Press a single key or a hotkey combination on the operator s keyboard. | [src](../../../core/tools/operator_tools.py#L613) |
| function | `operator_screen_size_async` | `(*, user_id, timeout_s=…)` | Get the operator s primary display size in pixels. | [src](../../../core/tools/operator_tools.py#L639) |
| function | `operator_browser_open_async` | `(*, url, user_id, wait_until=…, timeout_ms=…, timeout_s=…)` | Navigate the browser session to URL. First call opens browser. | [src](../../../core/tools/operator_tools.py#L657) |
| function | `operator_browser_get_text_async` | `(*, user_id, selector=…, max_chars=…, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L671) |
| function | `operator_browser_get_links_async` | `(*, user_id, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L684) |
| function | `operator_browser_click_async` | `(*, selector, user_id, wait_navigation=…, wait_for_selector=…, timeout_ms=…, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L693) |
| function | `operator_browser_type_async` | `(*, selector, text, user_id, clear_first=…, delay_ms=…, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L711) |
| function | `operator_browser_screenshot_async` | `(*, user_id, full_page=…, format=…, jpeg_quality=…, timeout_s=…)` | Screenshot the active browser page. Decoded to a Jarvis-side temp file. | [src](../../../core/tools/operator_tools.py#L729) |
| function | `operator_browser_evaluate_async` | `(*, script, user_id, skip_approval=…, timeout_s=…)` | Run JS in the page context. Requires approval unless skip_approval. | [src](../../../core/tools/operator_tools.py#L761) |
| function | `operator_browser_status_async` | `(*, user_id, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L775) |
| function | `operator_browser_close_async` | `(*, user_id, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L784) |
| function | `operator_clipboard_read_async` | `(*, user_id, timeout_s=…)` | Return current clipboard text from the operator's desktop. | [src](../../../core/tools/operator_tools.py#L796) |
| function | `operator_clipboard_write_async` | `(*, text, user_id, timeout_s=…)` | Replace the operator's clipboard with the given text. | [src](../../../core/tools/operator_tools.py#L814) |
| function | `operator_list_windows_async` | `(*, user_id, timeout_s=…)` | List open windows on the operator's desktop. Returns {windows: [{title, id}]}. | [src](../../../core/tools/operator_tools.py#L833) |
| function | `operator_focus_window_async` | `(*, user_id, title_substring=…, handle=…, timeout_s=…)` | Bring a window to the foreground by title substring or handle/id. | [src](../../../core/tools/operator_tools.py#L851) |
| function | `operator_mouse_scroll_async` | `(*, direction, user_id, amount=…, timeout_s=…)` | Scroll the mouse wheel in the given direction. | [src](../../../core/tools/operator_tools.py#L876) |
| function | `operator_mouse_drag_async` | `(*, from_x, from_y, to_x, to_y, user_id, button=…, timeout_s=…)` | Drag the mouse from (from_x, from_y) to (to_x, to_y). | [src](../../../core/tools/operator_tools.py#L896) |
| function | `operator_list_processes_async` | `(*, user_id, filter=…, timeout_s=…)` | List running processes on the operator's machine. Returns {processes: [{pid, name, cpu, memMB}]}. | [src](../../../core/tools/operator_tools.py#L925) |
| function | `operator_kill_process_async` | `(*, pid, user_id, skip_approval=…, timeout_s=…)` | Kill a process by PID. Requires operator approval unless skip_approval=True. | [src](../../../core/tools/operator_tools.py#L947) |
| function | `operator_speak_async` | `(*, text, user_id, voice=…, rate=…, timeout_s=…)` | Say text aloud on the operator's machine via TTS (espeak-ng / SAPI). | [src](../../../core/tools/operator_tools.py#L967) |
| function | `operator_screenshot_window_async` | `(*, user_id, title_substring=…, handle=…, save_path=…, timeout_s=…)` | Capture a specific window on the operator's desktop. | [src](../../../core/tools/operator_tools.py#L991) |
| function | `operator_find_image_async` | `(*, template_path, user_id, confidence=…, timeout_s=…)` | Template-match a small image inside the current screen. Returns {found, x, y, confidence}. | [src](../../../core/tools/operator_tools.py#L1058) |
| function | `operator_ocr_region_async` | `(*, x, y, width, height, user_id, lang=…, timeout_s=…)` | Extract text from a screen region using Tesseract OCR. | [src](../../../core/tools/operator_tools.py#L1078) |
| function | `operator_notify_async` | `(*, title, body, user_id, icon=…, timeout_s=…)` | Show an OS notification toast on the operator's machine via Electron Notification. | [src](../../../core/tools/operator_tools.py#L1107) |
| function | `operator_watch_folder_async` | `(*, path, user_id, recursive=…, debounce_ms=…, timeout_s=…)` | Start watching a folder for changes on the operator's machine. Returns {watcher_id}. | [src](../../../core/tools/operator_tools.py#L1131) |
| function | `operator_unwatch_folder_async` | `(*, watcher_id, user_id, timeout_s=…)` | Stop a folder watcher by watcher_id. Returns {stopped: true}. | [src](../../../core/tools/operator_tools.py#L1149) |
| function | `operator_watch_events_async` | `(*, watcher_id, user_id, max=…, timeout_s=…)` | Poll buffered filesystem events for a watcher. Returns {events: [...]} and clears buffer. | [src](../../../core/tools/operator_tools.py#L1165) |
| function | `operator_record_audio_async` | `(*, duration_s, user_id, output_path=…, device=…, skip_approval=…, timeout_s=…)` | Record N seconds of microphone audio on the operator's machine. Requires approval. | [src](../../../core/tools/operator_tools.py#L1185) |
| function | `operator_reminder_async` | `(*, when, message, title=…, user_id, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L1216) |
| function | `operator_wakeup_async` | `(*, when, message=…, title=…, user_id, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L1229) |
| function | `operator_scheduled_list_async` | `(*, user_id, kind=…, include_fired=…, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L1244) |
| function | `operator_scheduled_cancel_async` | `(*, id, user_id, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L1257) |
| function | `operator_process_spawn_async` | `(*, cmd, user_id, cwd=…, label=…, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L1270) |
| function | `operator_process_status_async` | `(*, id, user_id, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L1285) |
| function | `operator_process_output_async` | `(*, id, user_id, since_offset=…, max_bytes=…, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L1295) |
| function | `operator_process_kill_async` | `(*, id, user_id, signal=…, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L1307) |
| function | `operator_process_list_async` | `(*, user_id, include_finished=…, timeout_s=…)` | — | [src](../../../core/tools/operator_tools.py#L1317) |
| function | `_op_sess_now` | `()` | — | [src](../../../core/tools/operator_tools.py#L1354) |
| function | `_op_sess_reap` | `()` | — | [src](../../../core/tools/operator_tools.py#L1358) |
| function | `_op_sess_owner_denied` | `()` | Denial reason if the caller is a real non-owner role, else None. | [src](../../../core/tools/operator_tools.py#L1366) |
| function | `_op_sess_user_id` | `(args)` | — | [src](../../../core/tools/operator_tools.py#L1382) |
| function | `_op_dispatch_bash` | `(command, *, user_id, cwd, timeout_s)` | Dispatch a command via the bridge with skip_approval=True (reuses the | [src](../../../core/tools/operator_tools.py#L1387) |
| function | `_exec_operator_session_open` | `(args)` | Open a persistent operator session. Owner-only. Probes the bridge with a | [src](../../../core/tools/operator_tools.py#L1401) |
| function | `_exec_operator_session_run` | `(args)` | Run a command in an operator session via the bridge WITHOUT an approval | [src](../../../core/tools/operator_tools.py#L1421) |
| function | `_exec_operator_session_close` | `(args)` | Close an operator session (owner-only). | [src](../../../core/tools/operator_tools.py#L1462) |

## `core/tools/owner_approval.py`
_Ejer-godkendelse — «Bjørn har set PRÆCIS denne kommando og sagt ja»._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ejer_godkendt_kald` | `()` | Marker at DETTE kald bærer en menneskelig godkendelse. | [src](../../../core/tools/owner_approval.py#L51) |
| function | `er_ejer_godkendt` | `()` | Har et menneske godkendt præcis dette kald? | [src](../../../core/tools/owner_approval.py#L66) |

## `core/tools/pause_and_ask_tools.py`
_pause_and_ask — structured clarification prompts mid-run._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_pause_and_ask` | `(args)` | — | [src](../../../core/tools/pause_and_ask_tools.py#L23) |

## `core/tools/personality_retire_tools.py`
_Pensionering af personligheds-poster — den indgang der manglede._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_retire_mistake` | `(args)` | — | [src](../../../core/tools/personality_retire_tools.py#L25) |
| function | `_exec_retire_strength` | `(args)` | — | [src](../../../core/tools/personality_retire_tools.py#L29) |
| function | `_retire` | `(args, funktion, navn)` | — | [src](../../../core/tools/personality_retire_tools.py#L33) |

## `core/tools/phone_adb.py`
_ADB over Wi-Fi — ægte skal på telefonen, uden om broen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_adb_sti` | `()` | — | [src](../../../core/tools/phone_adb.py#L43) |
| function | `_adresse` | `(args=…)` | Telefonens ``host:port``. Argument slår config, config slår ingenting. | [src](../../../core/tools/phone_adb.py#L47) |
| function | `_koer_adb` | `(argv, *, timeout_s=…)` | Kør adb og returnér resultatet. Kaster aldrig — fejl er data. | [src](../../../core/tools/phone_adb.py#L59) |
| function | `_forbundet` | `(adresse)` | Står telefonen som ``device`` (ikke ``offline``/``unauthorized``) i adb? | [src](../../../core/tools/phone_adb.py#L87) |
| function | `_exec_phone_adb_status` | `(args)` | Hvad adb ser lige nu. Ændrer intet, kræver derfor ingen godkendelse. | [src](../../../core/tools/phone_adb.py#L102) |
| function | `_exec_phone_adb_connect` | `(args)` | Forbind til telefonen. Kræver at der er parret én gang først. | [src](../../../core/tools/phone_adb.py#L116) |
| function | `_exec_phone_adb_pair` | `(args)` | Par med telefonen. Koden kommer fra Bjørn og gemmes ikke. | [src](../../../core/tools/phone_adb.py#L133) |
| function | `_exec_phone_adb_shell` | `(args)` | Kør en kommando på telefonen. **Kræver godkendelse.** | [src](../../../core/tools/phone_adb.py#L159) |
| function | `_exec_phone_adb_screenshot` | `(args)` | Tag et skærmbillede af telefonen og gem det på runtime-maskinen. | [src](../../../core/tools/phone_adb.py#L186) |
| function | `_f` | `(navn, beskrivelse, properties, required)` | — | [src](../../../core/tools/phone_adb.py#L242) |
| function | `_force_phone_adb_shell` | `(args)` | Koer kommandoen direkte efter chat-godkendelse. | [src](../../../core/tools/phone_adb.py#L292) |
| function | `_force_phone_adb_screenshot` | `(args)` | Tag skaermbilledet direkte efter chat-godkendelse. | [src](../../../core/tools/phone_adb.py#L297) |

## `core/tools/phone_tools.py`
_Telefon-vaerktoejer — Jarvis' organer paa Bjoerns telefon._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_phone_call` | `(*, tool, args, user_id, timeout_s=…)` | Send et kald til telefonen. Kaster ``RuntimeError`` med en LAESELIG grund. | [src](../../../core/tools/phone_tools.py#L47) |
| function | `phone_photo_async` | `(*, user_id, kamera=…, gem_sti=…, timeout_s=…)` | Tag et billede. **Kraever at appen er i forgrunden** — kameraet kan ikke | [src](../../../core/tools/phone_tools.py#L112) |
| function | `phone_location_async` | `(*, user_id, noejagtighed=…, timeout_s=…)` | Hvor telefonen er. Virker ogsaa i baggrunden. | [src](../../../core/tools/phone_tools.py#L126) |
| function | `phone_record_audio_async` | `(*, user_id, sekunder=…, timeout_s=…)` | Optag lyd fra mikrofonen. Virker ogsaa i baggrunden. | [src](../../../core/tools/phone_tools.py#L139) |
| function | `phone_speak_async` | `(*, user_id, tekst, sprog=…, timeout_s=…)` | Sig noget hoejt gennem telefonens hoejttaler. | [src](../../../core/tools/phone_tools.py#L160) |
| function | `phone_bubble_async` | `(*, user_id, tekst, timeout_s=…)` | Vis noget i den flydende boble oven paa andre apps. | [src](../../../core/tools/phone_tools.py#L173) |
| function | `phone_read_file_async` | `(*, user_id, sti, timeout_s=…)` | Laes en fil i appens eget omraade paa telefonen. | [src](../../../core/tools/phone_tools.py#L187) |
| function | `phone_write_file_async` | `(*, user_id, sti, indhold, timeout_s=…)` | Skriv en fil i appens eget omraade paa telefonen. | [src](../../../core/tools/phone_tools.py#L198) |
| function | `phone_list_files_async` | `(*, user_id, sti=…, timeout_s=…)` | Hvad ligger der i appens omraade. | [src](../../../core/tools/phone_tools.py#L210) |
| function | `phone_share_async` | `(*, user_id, tekst=…, sti=…, timeout_s=…)` | Send noget videre til en anden app via delings-arket. | [src](../../../core/tools/phone_tools.py#L221) |
| function | `phone_clipboard_read_async` | `(*, user_id, timeout_s=…)` | Hvad der ligger i telefonens udklipsholder. | [src](../../../core/tools/phone_tools.py#L237) |
| function | `phone_clipboard_write_async` | `(*, user_id, tekst, timeout_s=…)` | Laeg noget i telefonens udklipsholder. | [src](../../../core/tools/phone_tools.py#L247) |
| function | `_f` | `(navn, beskrivelse, properties, required)` | — | [src](../../../core/tools/phone_tools.py#L268) |
| function | `_bruger` | `(args)` | — | [src](../../../core/tools/phone_tools.py#L332) |
| function | `_koer` | `(coro_fn, *, tool_name, timeout_s)` | — | [src](../../../core/tools/phone_tools.py#L337) |
| function | `_exec_phone_photo` | `(args)` | — | [src](../../../core/tools/phone_tools.py#L342) |
| function | `_exec_phone_location` | `(args)` | — | [src](../../../core/tools/phone_tools.py#L350) |
| function | `_exec_phone_record_audio` | `(args)` | — | [src](../../../core/tools/phone_tools.py#L357) |
| function | `_exec_phone_speak` | `(args)` | — | [src](../../../core/tools/phone_tools.py#L365) |
| function | `_exec_phone_bubble` | `(args)` | — | [src](../../../core/tools/phone_tools.py#L373) |
| function | `_exec_phone_read_file` | `(args)` | — | [src](../../../core/tools/phone_tools.py#L379) |
| function | `_exec_phone_write_file` | `(args)` | — | [src](../../../core/tools/phone_tools.py#L385) |
| function | `_exec_phone_list_files` | `(args)` | — | [src](../../../core/tools/phone_tools.py#L393) |
| function | `_exec_phone_share` | `(args)` | — | [src](../../../core/tools/phone_tools.py#L399) |
| function | `_exec_phone_clipboard_read` | `(args)` | — | [src](../../../core/tools/phone_tools.py#L407) |
| function | `_exec_phone_clipboard_write` | `(args)` | — | [src](../../../core/tools/phone_tools.py#L413) |

## `core/tools/plan_revise_tool.py`
_Plan revision tool — revise_plan._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_revise_plan` | `(args)` | Tool handler for revise_plan. | [src](../../../core/tools/plan_revise_tool.py#L27) |

## `core/tools/pollinations_tools.py`
_Pollinations.ai tools — free, no-auth image + video generation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_api_key` | `()` | Read pollinations API key from runtime.json (never hardcoded). | [src](../../../core/tools/pollinations_tools.py#L83) |
| function | `_auth_headers` | `()` | — | [src](../../../core/tools/pollinations_tools.py#L95) |
| function | `_generated_dir` | `()` | — | [src](../../../core/tools/pollinations_tools.py#L103) |
| function | `_video_dir` | `()` | — | [src](../../../core/tools/pollinations_tools.py#L108) |
| function | `_clamp` | `(value, lo, hi)` | — | [src](../../../core/tools/pollinations_tools.py#L113) |
| function | `_safe_filename` | `(prompt, gen_id, ext)` | — | [src](../../../core/tools/pollinations_tools.py#L117) |
| function | `_write_sidecar` | `(image_path, metadata)` | — | [src](../../../core/tools/pollinations_tools.py#L126) |
| function | `generate_image` | `(*, prompt, model=…, width=…, height=…, seed=…, nologo=…, enhance=…, save_dir=…)` | Fetch an image from Pollinations and save to disk. Returns result dict. | [src](../../../core/tools/pollinations_tools.py#L135) |
| function | `_exec_pollinations_image` | `(args)` | — | [src](../../../core/tools/pollinations_tools.py#L248) |
| function | `generate_video` | `(*, prompt, model=…, duration=…, aspect_ratio=…, audio=…, image_url=…, save_dir=…)` | Generate a video via pollinations.ai. Requires pollinations_api_key | [src](../../../core/tools/pollinations_tools.py#L331) |
| function | `_hent_video` | `(*, url, model, prompt, save_dir=…)` | Hent, gem og beskriv en video. Faelles for generering og redigering. | [src](../../../core/tools/pollinations_tools.py#L373) |
| function | `_registrer_video` | `(result, args, *, hvad=…)` | Goer videoen synlig: registrér den, og laeg den paa turen. | [src](../../../core/tools/pollinations_tools.py#L458) |
| function | `edit_video` | `(*, prompt, video_url, model=…, duration=…, aspect_ratio=…, audio=…)` | Lav en NY video ud fra en eksisterende + en instruktion. | [src](../../../core/tools/pollinations_tools.py#L506) |
| function | `_exec_pollinations_video_edit` | `(args)` | — | [src](../../../core/tools/pollinations_tools.py#L571) |
| function | `_exec_pollinations_video` | `(args)` | — | [src](../../../core/tools/pollinations_tools.py#L595) |

## `core/tools/process_supervisor_tools.py`
_Tool wrappers for the process supervisor._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_process_spawn` | `(args)` | — | [src](../../../core/tools/process_supervisor_tools.py#L15) |
| function | `_exec_process_list` | `(args)` | — | [src](../../../core/tools/process_supervisor_tools.py#L25) |
| function | `_exec_process_stop` | `(args)` | — | [src](../../../core/tools/process_supervisor_tools.py#L29) |
| function | `_exec_process_tail` | `(args)` | — | [src](../../../core/tools/process_supervisor_tools.py#L36) |
| function | `_exec_process_remove` | `(args)` | — | [src](../../../core/tools/process_supervisor_tools.py#L43) |

## `core/tools/process_tools.py`
_Process and system health monitoring tools._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_service_status` | `(args)` | — | [src](../../../core/tools/process_tools.py#L8) |
| function | `_exec_process_list` | `(args)` | — | [src](../../../core/tools/process_tools.py#L28) |
| function | `_exec_disk_usage` | `(args)` | — | [src](../../../core/tools/process_tools.py#L55) |
| function | `_exec_memory_usage` | `(args)` | — | [src](../../../core/tools/process_tools.py#L88) |
| function | `_exec_tail_log` | `(args)` | Read recent journalctl lines for a systemd service. | [src](../../../core/tools/process_tools.py#L112) |
| function | `_exec_gpu_status` | `(_args)` | Snapshot of NVIDIA GPU state (memory, utilization, processes). | [src](../../../core/tools/process_tools.py#L142) |
| function | `_exec_run_pytest` | `(args)` | Run a specific pytest target so the model can verify behavior by test. | [src](../../../core/tools/process_tools.py#L177) |

## `core/tools/process_watcher_tools.py`
_Tool wrappers for the process_watcher service._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_add_process_watch` | `(args)` | — | [src](../../../core/tools/process_watcher_tools.py#L21) |
| function | `_exec_list_process_watches` | `(_args)` | — | [src](../../../core/tools/process_watcher_tools.py#L33) |
| function | `_exec_remove_process_watch` | `(args)` | — | [src](../../../core/tools/process_watcher_tools.py#L39) |
| function | `_exec_set_watch_enabled` | `(args)` | — | [src](../../../core/tools/process_watcher_tools.py#L44) |

## `core/tools/project_notes_tools.py`
_Tools for project-scoped persistent notes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_resolve_notes_path` | `()` | — | [src](../../../core/tools/project_notes_tools.py#L21) |
| function | `_exec_read_project_notes` | `(_args)` | — | [src](../../../core/tools/project_notes_tools.py#L31) |
| function | `_exec_update_project_notes` | `(args)` | — | [src](../../../core/tools/project_notes_tools.py#L58) |

## `core/tools/project_progress_tools.py`
_Værktøjs-indgange til to projekt-systemer der ellers ingen indgang havde._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_err` | `(message)` | — | [src](../../../core/tools/project_progress_tools.py#L23) |
| function | `_exec_sustained_project` | `(args)` | — | [src](../../../core/tools/project_progress_tools.py#L27) |
| function | `_exec_creative_project` | `(args)` | — | [src](../../../core/tools/project_progress_tools.py#L70) |

## `core/tools/projektion.py`
_Projektion af et svar til modellen — klippet, men aldrig tavst._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `projektion` | `(tekst, maks=…)` | Klip `tekst` til `maks` tegn og sig det, hvis der blev klippet. | [src](../../../core/tools/projektion.py#L37) |
| function | `med_projektion` | `(svar, felt, tekst, maks=…)` | Sæt `felt` i `svar` til en projektion af `tekst`, plus meta ved klip. | [src](../../../core/tools/projektion.py#L63) |

## `core/tools/publish_file_tool.py`
_`publish_file` — udskilt enhed, og nu per bruger._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_publish_file` | `(args)` | Copy or create a file in ~/.jarvis-v2/files/ and return a download URL. | [src](../../../core/tools/publish_file_tool.py#L36) |

## `core/tools/py_source_guard.py`
_py_source_guard — vaern mod en tilbagevendende LLM-skrive-artefakt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `guard_py_escapes` | `(content, path)` | Returnér (evt. rettet content, advarsels-note eller None). Se modul-docstring. | [src](../../../core/tools/py_source_guard.py#L22) |

## `core/tools/reasoning_store_tools.py`
_Reasoning Store tools for Jarvis — Phase 1 Generalized Learning._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_recall_reasoning` | `(args)` | Retrieve stored reasoning conclusions, ranked by relevance. | [src](../../../core/tools/reasoning_store_tools.py#L19) |

## `core/tools/recall_memory_tools.py`
_Semantic recall tools — Jarvis-facing recall across all memory surfaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_excerpt_for` | `(record, source_table)` | — | [src](../../../core/tools/recall_memory_tools.py#L30) |
| function | `_timestamp_for` | `(record, source_table)` | — | [src](../../../core/tools/recall_memory_tools.py#L44) |
| function | `_exec_recall_memories` | `(args)` | — | [src](../../../core/tools/recall_memory_tools.py#L54) |

## `core/tools/recall_tool.py`
_`recall` — the one memory-search tool (memory repair 2026-09-04, R5)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_recall` | `(args)` | — | [src](../../../core/tools/recall_tool.py#L52) |

## `core/tools/recurring_scheduler_tools.py`
_Recurring scheduler tools — Jarvis can schedule repeating tasks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_schedule_recurring` | `(args)` | — | [src](../../../core/tools/recurring_scheduler_tools.py#L6) |
| function | `_exec_list_recurring` | `(args)` | — | [src](../../../core/tools/recurring_scheduler_tools.py#L11) |
| function | `_exec_cancel_recurring` | `(args)` | — | [src](../../../core/tools/recurring_scheduler_tools.py#L16) |
| function | `_exec_set_recurring_channel` | `(args)` | — | [src](../../../core/tools/recurring_scheduler_tools.py#L28) |
| function | `_exec_set_recurring_weekday_times` | `(args)` | — | [src](../../../core/tools/recurring_scheduler_tools.py#L33) |
| function | `_exec_set_recurring_weekdays` | `(args)` | — | [src](../../../core/tools/recurring_scheduler_tools.py#L38) |

## `core/tools/repo_recall_tool.py`
_`repo_recall` — søgning i repoets DOKUMENTATION (ikke kildekoden)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_exec_repo_recall` | `(args)` | — | [src](../../../core/tools/repo_recall_tool.py#L66) |

## `core/tools/restart_self_tools.py`
_Schedule a version-pinned restart. Only verified outcomes reach the session._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_aktive_koersler` | `(graense=…)` | Hvilke synlige koersler LEVER lige nu? | [src](../../../core/tools/restart_self_tools.py#L90) |
| function | `_andre_aktive_koersler` | `(egen_run_id, graense=…)` | Levende koersler UD OVER min egen (13/10-2026). | [src](../../../core/tools/restart_self_tools.py#L145) |
| function | `_head` | `()` | Bind the request to the checkout at scheduling time, never to BOOT_COMMIT. | [src](../../../core/tools/restart_self_tools.py#L158) |
| function | `_exec_restart_self` | `(args)` | — | [src](../../../core/tools/restart_self_tools.py#L165) |
| function | `_wait_for_gateway_connected` | `(max_wait=…, interval=…)` | Vent på at Discord gateway er connected efter restart. | [src](../../../core/tools/restart_self_tools.py#L295) |
| function | `_send_discord_restart_msg` | `(base_msg)` | Send restart-bekræftelse til Bjørn via Discord DM. | [src](../../../core/tools/restart_self_tools.py#L321) |
| function | `_try_fallback_channels` | `(base_msg)` | Forsøg at sende restart-bekræftelse via Telegram eller ntfy som fallback. | [src](../../../core/tools/restart_self_tools.py#L342) |
| function | `_claim_restart_file` | `()` | Atomic claim af restart-confirmation-fil — kun én uvicorn worker vinder. | [src](../../../core/tools/restart_self_tools.py#L373) |
| function | `_genstart_bruger_id` | `(user_id=…)` | Bruger-id til indbakke-posten — fanget ved genstart, ellers ejeren. | [src](../../../core/tools/restart_self_tools.py#L404) |
| function | `_lever_til_samtalen` | `(besked, *, session_id, user_id, services)` | Verifikationen til den SAMTALE genstarten blev sendt fra. | [src](../../../core/tools/restart_self_tools.py#L421) |
| function | `send_pending_restart_confirmation` | `()` | On startup, check for a pending restart confirmation file and send it. | [src](../../../core/tools/restart_self_tools.py#L478) |
| function | `deliver_verified_restarts` | `()` | One claim per verified request, even with multiple API workers. | [src](../../../core/tools/restart_self_tools.py#L508) |
| function | `_deliver_restart_file` | `(claimed_path)` | Preserve the originating session, including on retry. | [src](../../../core/tools/restart_self_tools.py#L520) |

## `core/tools/routine_operation_tools.py`
_Canonical M3 routine tools for Chat/Code: schedule_recurring, routine_change, scoped list/cancel._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Fail` | `` | — | [src](../../../core/tools/routine_operation_tools.py#L32) |
| method | `_Fail.__init__` | `(self, code, message=…)` | — | [src](../../../core/tools/routine_operation_tools.py#L33) |
| function | `_error` | `(code, message=…)` | — | [src](../../../core/tools/routine_operation_tools.py#L39) |
| function | `_fail_result` | `(exc)` | — | [src](../../../core/tools/routine_operation_tools.py#L43) |
| function | `_denied` | `()` | — | [src](../../../core/tools/routine_operation_tools.py#L47) |
| function | `_public` | `(arguments)` | — | [src](../../../core/tools/routine_operation_tools.py#L51) |
| function | `retired_legacy` | `(name)` | — | [src](../../../core/tools/routine_operation_tools.py#L55) |
| function | `canonical_recurring_definitions` | `()` | — | [src](../../../core/tools/routine_operation_tools.py#L124) |
| function | `_parse_schedule` | `(schedule, timezone)` | — | [src](../../../core/tools/routine_operation_tools.py#L131) |
| function | `_authority` | `()` | (owner actor, exact current Chat/Code scope) from verified server context only. | [src](../../../core/tools/routine_operation_tools.py#L150) |
| function | `_record` | `(view)` | — | [src](../../../core/tools/routine_operation_tools.py#L159) |
| function | `_home` | `(view)` | — | [src](../../../core/tools/routine_operation_tools.py#L164) |
| function | `_revision` | `(view)` | — | [src](../../../core/tools/routine_operation_tools.py#L169) |
| function | `_home_view` | `(scope)` | — | [src](../../../core/tools/routine_operation_tools.py#L173) |
| function | `_schedule_view` | `(view)` | — | [src](../../../core/tools/routine_operation_tools.py#L178) |
| function | `_next_occurrence` | `(view)` | Only a persisted scheduler timestamp on an active routine is reported; never invented. | [src](../../../core/tools/routine_operation_tools.py#L189) |
| function | `_resolve` | `(service, actor, scope, routine_id)` | ID -> exact bound home equal to the CURRENT authenticated scope; uniform denial otherwise. | [src](../../../core/tools/routine_operation_tools.py#L215) |
| function | `_readback` | `(service, scope, current, delta)` | — | [src](../../../core/tools/routine_operation_tools.py#L236) |
| function | `_result` | `(action, back, scope)` | — | [src](../../../core/tools/routine_operation_tools.py#L243) |
| function | `_validate_schedule_args` | `(public)` | — | [src](../../../core/tools/routine_operation_tools.py#L252) |
| function | `schedule_recurring` | `(arguments)` | — | [src](../../../core/tools/routine_operation_tools.py#L286) |
| function | `routine_change` | `(arguments)` | — | [src](../../../core/tools/routine_operation_tools.py#L335) |
| function | `list_recurring` | `(arguments)` | — | [src](../../../core/tools/routine_operation_tools.py#L452) |
| function | `cancel_recurring` | `(arguments)` | — | [src](../../../core/tools/routine_operation_tools.py#L479) |

## `core/tools/routine_pause_producer.py`
_Narrow tool producer for an owner-approved routine pause surface._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `prepare_pause` | `(arguments)` | — | [src](../../../core/tools/routine_pause_producer.py#L13) |

## `core/tools/routine_readonly_tool.py`
_Owner- and workspace-scoped routine list for the opt-in chat pilot._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `enabled` | `()` | — | [src](../../../core/tools/routine_readonly_tool.py#L11) |
| function | `list_routines` | `(arguments)` | Use server-owned identity and the routine service, never requester arguments. | [src](../../../core/tools/routine_readonly_tool.py#L27) |

## `core/tools/routine_rename_tool.py`
_Compatibility export for the canonical scoped routine-management adapter._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `rename_routine` | `(arguments)` | Preserve the registered public handler while sharing canonical validation. | [src](../../../core/tools/routine_rename_tool.py#L6) |

## `core/tools/runtime_argumenter.py`
_`_runtime_`-navnerummet i værktøjsargumenter tilhører runtime, ikke afsenderen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `uden_runtime_noegler` | `(argumenter)` | Ny dict uden nøgler i `_runtime_`-navnerummet; inputtet røres ikke. | [src](../../../core/tools/runtime_argumenter.py#L18) |

## `core/tools/scheduled_task_tools.py`
_Tool handlers for Unified Inbox M2/M3 local reminders and optional opt-in mirror._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_mirror_text` | `(result)` | — | [src](../../../core/tools/scheduled_task_tools.py#L26) |
| function | `_verify_explicit_google_mirror_ready` | `(owner_id, workspace)` | Prove exact user's explicit Google Tasks mirror auth/config via single approved contract. | [src](../../../core/tools/scheduled_task_tools.py#L45) |
| function | `_run_optional_google_mirror` | `(*, action, opt_in, owner_id, workspace, task_id, task=…)` | Execute optional Google Tasks mirror ONLY on explicit opt-in with proven auth/config. | [src](../../../core/tools/scheduled_task_tools.py#L72) |
| function | `_require_owner_native_scope` | `()` | Enforce owner-only native reminder handlers consistent with the tool catalog. | [src](../../../core/tools/scheduled_task_tools.py#L138) |
| function | `_extract_optional_delivery_mode` | `(args)` | Read native ``delivery`` field (or non-conflicting legacy key). | [src](../../../core/tools/scheduled_task_tools.py#L158) |
| function | `_extract_delivery_mode` | `(args)` | Require unambiguous ``delivery`` choice ('notify_only' | 'wake_current_session'). | [src](../../../core/tools/scheduled_task_tools.py#L176) |
| function | `_exec_schedule_task` | `(args)` | Schedule an exact-home reminder after ``delay_minutes`` with explicit delivery choice. | [src](../../../core/tools/scheduled_task_tools.py#L190) |
| function | `_exec_list_scheduled_tasks` | `(_args)` | List reminders strictly scoped to the verified current Chat/Code home. | [src](../../../core/tools/scheduled_task_tools.py#L291) |
| function | `_exec_cancel_task` | `(args)` | Cancel a reminder within exact authenticated home/role and claim fence. | [src](../../../core/tools/scheduled_task_tools.py#L369) |
| function | `_exec_edit_task` | `(args)` | Edit a pending un-registered reminder in exact current home with revision increment. | [src](../../../core/tools/scheduled_task_tools.py#L408) |

## `core/tools/screen_tool.py`
_Screen control — turn Bjørn's monitors on/off/standby, or read their state._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_dpms_command` | `(action)` | Shell command that sets (or reads) DPMS on every connected DP output. | [src](../../../core/tools/screen_tool.py#L78) |
| function | `_run_on_operator` | `(command, args)` | Run `command` on the operator's desktop via the bridge. | [src](../../../core/tools/screen_tool.py#L85) |
| function | `_exec_screen_control` | `(args)` | Execute the screen control tool. | [src](../../../core/tools/screen_tool.py#L117) |

