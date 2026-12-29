# `core.services.22` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/loop_runtime.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_loop_runtime_surface` | `()` | — | [src](../../../core/services/loop_runtime.py#L14) |
| function | `_build_loop_runtime_surface_uncached` | `()` | — | [src](../../../core/services/loop_runtime.py#L22) |
| function | `build_loop_runtime_from_sources` | `(*, open_loop_surface, proactive_loop_surface, quiet_initiative, previous=…, now=…)` | — | [src](../../../core/services/loop_runtime.py#L45) |
| function | `build_loop_runtime_prompt_section` | `(surface=…)` | — | [src](../../../core/services/loop_runtime.py#L110) |
| function | `_open_loop_items` | `(surface, *, previous_items)` | — | [src](../../../core/services/loop_runtime.py#L142) |
| function | `_proactive_loop_items` | `(surface, *, previous_items)` | — | [src](../../../core/services/loop_runtime.py#L179) |
| function | `_quiet_initiative_item` | `(quiet, *, previous_items, built_at)` | — | [src](../../../core/services/loop_runtime.py#L217) |
| function | `_loop_item_sort_key` | `(item)` | — | [src](../../../core/services/loop_runtime.py#L260) |
| function | `_reason_code_for_open_loop` | `(status)` | — | [src](../../../core/services/loop_runtime.py#L271) |
| function | `_reason_code_for_proactive_loop` | `(status, loop_state)` | — | [src](../../../core/services/loop_runtime.py#L279) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/loop_runtime.py#L288) |

## `core/services/loyalty_gradient_signal_tracking.py`
_Loyalty-gradient signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_loyalty_gradient_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L43) |
| function | `refresh_runtime_loyalty_gradient_signal_statuses` | `()` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L91) |
| function | `build_runtime_loyalty_gradient_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L95) |
| function | `_extract_loyalty_gradient_candidates` | `(*, run_id)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L99) |
| function | `_build_candidate` | `(*, domain_key, attachment_topology, relation_continuity, meaning, witness, chronicle_brief, metabolism, forgetting_candidate)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L185) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L332) |
| function | `_loyalty_gradient_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L357) |
| function | `_derive_gradient_score` | `(*, attachment_weight, attachment_state, relation_weight, meaning_weight, witness_status, witness_persistence, brief_weight, metabolism_state, metabolism_weight, forgetting_state)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L384) |
| function | `_score_to_weight` | `(score)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L419) |
| function | `_derive_gradient_state` | `(*, attachment_state, gradient_weight, witness_status, forgetting_state)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L427) |
| function | `_gradient_summary` | `(*, focus, gradient_state, gradient_weight, forgetting_candidate)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L443) |
| function | `_domain_key` | `(canonical_key)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L476) |
| function | `_humanize_focus` | `(value)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L483) |
| function | `_anchor` | `(item)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L487) |
| function | `_merge_fragments` | `(*fragments)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L493) |
| function | `_find_support_value` | `(summary, key, default)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L506) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/loyalty_gradient_signal_tracking.py#L515) |

## `core/services/mail_checker_daemon.py`
_Mail checker daemon — checks jarvis@srvlab.dk inbox for new mail._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_automated` | `(sender, subject)` | True for bounces og autosvar — maskinstøj, ikke post der skal svares på. | [src](../../../core/services/mail_checker_daemon.py#L68) |
| function | `_is_stale` | `(date_header, now=…)` | True hvis mailen er ældre end _MAX_AGE_HOURS. | [src](../../../core/services/mail_checker_daemon.py#L73) |
| function | `_evaluate_mail` | `(sender, subject, snippet)` | Use LLM to evaluate whether a mail needs a response and draft one. | [src](../../../core/services/mail_checker_daemon.py#L93) |
| function | `_send_auto_reply` | `(to_addr, subject, reply_body)` | Send an auto-reply email via SMTP. Returns True on success. | [src](../../../core/services/mail_checker_daemon.py#L169) |
| function | `_extract_email_address` | `(sender)` | Extract bare email address from 'Name <email>' or plain email. | [src](../../../core/services/mail_checker_daemon.py#L191) |
| function | `_imap_connect` | `()` | Return an open IMAP connection. | [src](../../../core/services/mail_checker_daemon.py#L198) |
| function | `_fetch_recent` | `(conn, limit=…)` | Fetch up to `limit` most recent UNSEEN emails. | [src](../../../core/services/mail_checker_daemon.py#L207) |
| function | `_mark_as_seen` | `(imap_uids)` | Mark the given IMAP message IDs as \Seen. Returns count successfully marked. | [src](../../../core/services/mail_checker_daemon.py#L247) |
| function | `_load_mail_state` | `()` | Laes delt tilstand. Self-safe: tom dict ved enhver fejl. | [src](../../../core/services/mail_checker_daemon.py#L289) |
| function | `_save_mail_state` | `(*, check_at, new_count, senders, subjects, seen_ids)` | Skriv delt tilstand. Self-safe: en fejl her maa ikke vaelte tick'et. | [src](../../../core/services/mail_checker_daemon.py#L299) |
| function | `tick_mail_checker_daemon` | `()` | Main daemon tick — check for new mail, publish events for unseen messages. | [src](../../../core/services/mail_checker_daemon.py#L315) |
| function | `build_mail_checker_surface` | `()` | Return surface state for heartbeat context. | [src](../../../core/services/mail_checker_daemon.py#L526) |
| function | `get_latest_mail_info` | `()` | Return latest check info for other consumers. | [src](../../../core/services/mail_checker_daemon.py#L550) |
| function | `mail_awareness_section` | `()` | Ny post som en KENDSGERNING i prompten. "" naar der intet er. | [src](../../../core/services/mail_checker_daemon.py#L565) |
| function | `_mail_time_label` | `(timer)` | — | [src](../../../core/services/mail_checker_daemon.py#L608) |

## `core/services/malware_scan.py`
_Malware-scanning af uploads/vedhæftninger (spec §15.3.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ScanReport` | `` | — | [src](../../../core/services/malware_scan.py#L21) |
| method | `ScanReport.safe` | `(self)` | — | [src](../../../core/services/malware_scan.py#L27) |
| method | `ScanReport.as_dict` | `(self)` | — | [src](../../../core/services/malware_scan.py#L30) |
| function | `clamav_available` | `()` | — | [src](../../../core/services/malware_scan.py#L35) |
| function | `scan_file` | `(path)` | Scan en fil med clamscan. Returnerer ScanReport. Blokerer aldrig på | [src](../../../core/services/malware_scan.py#L39) |
| function | `is_upload_allowed` | `(path, *, block_on_unavailable=…)` | Politik-helper: må denne upload gemmes/behandles? (§15.3.1) | [src](../../../core/services/malware_scan.py#L68) |

## `core/services/markdown_structure.py`
_Rekonstruér markdown-blokstruktur fra inline-markører._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_split_protected` | `(text)` | — | [src](../../../core/services/markdown_structure.py#L43) |
| function | `_split_cells` | `(region)` | Split en `|`-afgrænset region i celler; drop ydre tomme (før første / | [src](../../../core/services/markdown_structure.py#L124) |
| function | `_reflow_line_table` | `(line)` | Hvis `line` indeholder en HEL tabel mast sammen på én linje | [src](../../../core/services/markdown_structure.py#L135) |
| function | `_reflow_crammed_tables` | `(text)` | Genskab tabeller hvis hele rækken er mast sammen på én linje. | [src](../../../core/services/markdown_structure.py#L195) |
| function | `_is_bullet_line` | `(line)` | — | [src](../../../core/services/markdown_structure.py#L206) |
| function | `_is_structured_line` | `(line)` | En eksisterende markdownblok må ikke omskrives som flad prosa. | [src](../../../core/services/markdown_structure.py#L214) |
| function | `_ensure_blank_before_lists` | `(text)` | Indsæt en blank linje før første bullet i en liste der følger prosa, så | [src](../../../core/services/markdown_structure.py#L219) |
| function | `_split_lange_linjer` | `(text)` | Bryd sætninger i prosa-linjer over tærsklen ud som egne afsnit. | [src](../../../core/services/markdown_structure.py#L263) |
| function | `_split_slaaet_til` | `()` | Skal lange prosa-linjer braekkes op i afsnit? | [src](../../../core/services/markdown_structure.py#L289) |
| function | `_normalize_segment` | `(text)` | — | [src](../../../core/services/markdown_structure.py#L303) |
| function | `normalize_markdown_structure` | `(text)` | Genskab blokstruktur fra inline-markører. Beskytter kode-fences. | [src](../../../core/services/markdown_structure.py#L352) |

## `core/services/matrix_karakterer.py`
_Matrix-karaktererne som en MÅLING — ikke en navneliste (13/11-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `matrix_navne` | `(register_fn=…)` | Navnene på det Matrix-modulet registrerer — uden at røre registret. | [src](../../../core/services/matrix_karakterer.py#L56) |
| function | `udled_udfald` | `(result)` | Udfaldet i et producer-svar: `landing.outcome`, dernæst `outcome`. | [src](../../../core/services/matrix_karakterer.py#L66) |
| function | `beskriv_udfald` | `(outcome)` | — | [src](../../../core/services/matrix_karakterer.py#L81) |
| function | `noter_udfald` | `(name, result, *, at)` | Gem seneste udfald holdbart (deles af API- og runtime-processen). | [src](../../../core/services/matrix_karakterer.py#L88) |
| function | `_laes_udfald` | `(name)` | — | [src](../../../core/services/matrix_karakterer.py#L106) |
| function | `funktion_af` | `(name)` | Første linje af `central_<name>.py`s docstring. Læses som tekst (ast) — | [src](../../../core/services/matrix_karakterer.py#L118) |
| function | `byg_raekker` | `(specs, navne, *, tempo, effektiv_cooldown, sidste_koersel, udfald_af, funktion)` | Ren sammenstilling: registrets specs filtreret til karaktererne. | [src](../../../core/services/matrix_karakterer.py#L135) |
| function | `build_matrix_karakterer_surface` | `()` | Flade til Desk → Systemstatus. Self-safe: tom liste ved fejl. | [src](../../../core/services/matrix_karakterer.py#L166) |

## `core/services/mcp_app_legacy_redaction.py`
_Remove disabled MCP App descriptors from historical client-facing data._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `is_mcp_profile` | `(mime)` | — | [src](../../../core/services/mcp_app_legacy_redaction.py#L16) |
| function | `redact` | `(value)` | — | [src](../../../core/services/mcp_app_legacy_redaction.py#L20) |
| function | `redact_frame` | `(frame)` | — | [src](../../../core/services/mcp_app_legacy_redaction.py#L44) |

## `core/services/mcp_apps.py`
_MCP Apps host-bro: `ui://` resource -> sikker widget i samtalen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `resource_uri` | `(tool)` | Foretræk den endelige nested form; behold legacy-interoperabilitet. | [src](../../../core/services/mcp_apps.py#L38) |
| function | `tool_visible_to` | `(tool, audience)` | Håndhæv MCP Apps' model/app-skel; manglende metadata betyder begge. | [src](../../../core/services/mcp_apps.py#L49) |
| function | `extract_html` | `(resource, *, expected_uri=…)` | Hent den første HTML-tekstblok fra et `resources/read`-resultat. | [src](../../../core/services/mcp_apps.py#L63) |
| function | `harden_html` | `(html)` | Indsæt en fail-closed CSP uden at omskrive appens dokument. | [src](../../../core/services/mcp_apps.py#L82) |
| function | `_result_for_block` | `(result)` | Bevar MCP-resultatet til View'et, men aldrig ubegrænset. | [src](../../../core/services/mcp_apps.py#L91) |
| function | `publish` | `(*, server, tool_name, arguments, result, html, run_id, tool_use_id, principal=…, resource=…)` | Gem HTML'en og hæft en MCP App-blok på det synlige run. | [src](../../../core/services/mcp_apps.py#L102) |
| function | `bind_app_instance` | `(*, principal, server, tool_name, resource, run_id=…, now=…)` | Opret en ugætbar instans-id bundet til principal+server+tool+resource. | [src](../../../core/services/mcp_apps.py#L161) |
| function | `verify_app_instance` | `(instance_id, *, principal, server, now=…)` | Returnér bindingen kun hvis id, principal og server alle passer. | [src](../../../core/services/mcp_apps.py#L181) |
| function | `release_app_instances` | `(*, server=…)` | Fjern bindinger (fx når en server tilbagekaldes). | [src](../../../core/services/mcp_apps.py#L197) |

## `core/services/mcp_auth.py`
_OAuth/bearer til remote MCP-servere._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tokens_path` | `()` | Token-filen — løst ved KALDSTID, ikke ved import. | [src](../../../core/services/mcp_auth.py#L27) |
| function | `_expand_env` | `(value)` | `${MIN_NOEGLE}` slaas op i miljoeet, saa en config kan deles uden token. | [src](../../../core/services/mcp_auth.py#L53) |
| function | `_load` | `()` | — | [src](../../../core/services/mcp_auth.py#L58) |
| function | `_save` | `(data)` | — | [src](../../../core/services/mcp_auth.py#L65) |
| function | `get_token` | `(name)` | — | [src](../../../core/services/mcp_auth.py#L75) |
| function | `set_token` | `(name, *, access_token, refresh_token=…, expires_in=…, token_url=…, client_id=…, client_secret=…)` | — | [src](../../../core/services/mcp_auth.py#L80) |
| function | `needs_refresh` | `(name)` | — | [src](../../../core/services/mcp_auth.py#L102) |
| function | `refresh` | `(name)` | Kør refresh_token-grantet. False = intet at fornye, eller det fejlede. | [src](../../../core/services/mcp_auth.py#L117) |
| function | `resolve_headers` | `(name, config)` | Headers til en request mod *name*. | [src](../../../core/services/mcp_auth.py#L143) |

## `core/services/mcp_capabilities.py`
_Autoritativ kapabilitetsklassifikation for MCP-fladen (A2/A3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `CapabilityDenied` | `` | Rejst når principalen ikke har kapabiliteten. Fail-closed. | [src](../../../core/services/mcp_capabilities.py#L341) |
| function | `_normaliser` | `(role)` | Én normalisering for HELE filen. | [src](../../../core/services/mcp_capabilities.py#L345) |
| function | `capabilities_for_role` | `(role)` | Kapabiliteter for en rolle. Ukendt eller tom rolle giver INGEN. | [src](../../../core/services/mcp_capabilities.py#L359) |
| function | `required_for_tool` | `(name)` | (kapabilitet, mutation) for et værktøj — eller None hvis ukendt. | [src](../../../core/services/mcp_capabilities.py#L367) |
| function | `required_for_operation` | `(operation_id)` | (kapabilitet, mutation) for en gateway-operation — eller None hvis ukendt. | [src](../../../core/services/mcp_capabilities.py#L372) |
| function | `required_for_resource` | `(uri)` | Kapabilitet for en resource-URI, med template-match for parametre. | [src](../../../core/services/mcp_capabilities.py#L383) |
| function | `allowed` | `(role, capability)` | Har rollen kapabiliteten? Ukendt rolle → False. | [src](../../../core/services/mcp_capabilities.py#L398) |
| function | `principal_er_verificeret` | `(rolle, principal_uid)` | Er der en VERIFICERET principal? Kaldes før nogen kapabilitet evalueres. | [src](../../../core/services/mcp_capabilities.py#L407) |
| function | `maa_laese_session` | `(rolle, principal_uid, ejer_uid)` | Må principalen læse DENNE samtale? Returnerer (tilladt, grund). | [src](../../../core/services/mcp_capabilities.py#L450) |
| function | `maa_soege_i_samtaler` | `(rolle)` | Må principalen søge på tværs af samtaler? | [src](../../../core/services/mcp_capabilities.py#L483) |
| function | `_ekstern_afgoerelse` | `(rolle, principal_uid, kapabilitet, maal)` | Er principalen ekstern? Så afgør MANDATET, ikke rollen. | [src](../../../core/services/mcp_capabilities.py#L496) |
| function | `_afgoer` | `(role, principal_uid, krav, maal, *, kind)` | Den fælles afgørelse for et værktøj OG en gateway-operation. | [src](../../../core/services/mcp_capabilities.py#L539) |
| function | `authorize_tool` | `(role, name, principal_uid=…)` | Afgør om et værktøjskald må fortsætte. Returnerer (tilladt, grund). | [src](../../../core/services/mcp_capabilities.py#L566) |
| function | `authorize_operation` | `(role, operation_id, principal_uid=…)` | Afgør om en gateway-operation må udføres. Returnerer (tilladt, grund). | [src](../../../core/services/mcp_capabilities.py#L583) |
| function | `authorize_resource` | `(role, uri, principal_uid=…)` | Afgør om en resource-læsning må fortsætte. Returnerer (tilladt, grund). | [src](../../../core/services/mcp_capabilities.py#L599) |

## `core/services/mcp_catalog.py`
_Kurateret katalog over vedligeholdte MCP-reference-servere._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `list_mcp_catalog` | `()` | Returner katalogposter som kopier, så kaldere ikke kan ændre kataloget. | [src](../../../core/services/mcp_catalog.py#L63) |
| function | `get_mcp_catalog_entry` | `(catalog_id)` | Find én katalogpost på dens stabile id. | [src](../../../core/services/mcp_catalog.py#L68) |
| function | `catalog_with_installation_status` | `(installed_servers)` | Tilføj ``installed`` ud fra den registrerede transportkonfiguration. | [src](../../../core/services/mcp_catalog.py#L77) |
| function | `_same_server` | `(catalog_entry, installed)` | — | [src](../../../core/services/mcp_catalog.py#L89) |

## `core/services/mcp_client.py`
_MCP-klient — stdio og HTTP, med trust-gate foran hver forbindelse._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `parse_mcp_http_body` | `(tekst, content_type=…)` | Læs et MCP-over-HTTP-svar — JSON *eller* SSE. | [src](../../../core/services/mcp_client.py#L48) |
| class | `MCPClient` | `` | Én forbindelse til én MCP-server. | [src](../../../core/services/mcp_client.py#L91) |
| method | `MCPClient.__init__` | `(self, name, config)` | — | [src](../../../core/services/mcp_client.py#L94) |
| method | `MCPClient.connect` | `(self)` | Trust-gate først, DERNÆST forbindelse. Rækkefølgen er hele pointen. | [src](../../../core/services/mcp_client.py#L116) |
| method | `MCPClient._connect_stdio` | `(self)` | — | [src](../../../core/services/mcp_client.py#L133) |
| method | `MCPClient._connect_http` | `(self)` | — | [src](../../../core/services/mcp_client.py#L159) |
| method | `MCPClient.disconnect` | `(self)` | — | [src](../../../core/services/mcp_client.py#L175) |
| method | `MCPClient.connected` | `(self)` | — | [src](../../../core/services/mcp_client.py#L191) |
| method | `MCPClient._send_request` | `(self, method, params=…)` | — | [src](../../../core/services/mcp_client.py#L200) |
| method | `MCPClient._send_stdio` | `(self, req)` | — | [src](../../../core/services/mcp_client.py#L209) |
| method | `MCPClient._send_stdio_locked` | `(self, req)` | — | [src](../../../core/services/mcp_client.py#L218) |
| method | `MCPClient._http_headers` | `(self)` | — | [src](../../../core/services/mcp_client.py#L249) |
| method | `MCPClient._send_http` | `(self, req)` | — | [src](../../../core/services/mcp_client.py#L274) |
| method | `MCPClient._send_notification` | `(self, method)` | — | [src](../../../core/services/mcp_client.py#L299) |
| method | `MCPClient._initialize` | `(self)` | MCP kræver dette håndtryk før alt andet — mange servere afviser | [src](../../../core/services/mcp_client.py#L312) |
| method | `MCPClient._discover_tools` | `(self)` | — | [src](../../../core/services/mcp_client.py#L333) |
| method | `MCPClient.tool` | `(self, tool_name)` | Den fulde tool-definition, inkl. MCP Apps `_meta`. | [src](../../../core/services/mcp_client.py#L340) |
| method | `MCPClient.read_resource` | `(self, uri)` | Læs én MCP-resource i dens rå protokolform. | [src](../../../core/services/mcp_client.py#L345) |
| method | `MCPClient.call_tool_raw` | `(self, tool_name, arguments)` | Kald et tool og behold MCP-strukturen urørt. | [src](../../../core/services/mcp_client.py#L359) |
| method | `MCPClient.call_tool` | `(self, tool_name, arguments)` | — | [src](../../../core/services/mcp_client.py#L379) |

## `core/services/mcp_manager.py`
_MCP-manager — forbinder registerets servere og eksponerer deres værktøjer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_server_config` | `(navn)` | — | [src](../../../core/services/mcp_manager.py#L27) |
| function | `get_client` | `(navn, *, connect=…)` | Hent (og evt. forbind) klienten for *navn*. None hvis ukendt server. | [src](../../../core/services/mcp_manager.py#L40) |
| function | `disconnect_all` | `()` | — | [src](../../../core/services/mcp_manager.py#L63) |
| function | `status` | `()` | Hvilke servere kendes, hvilke er godkendt, hvilke er forbundet? | [src](../../../core/services/mcp_manager.py#L73) |
| function | `list_tools` | `(navn)` | — | [src](../../../core/services/mcp_manager.py#L94) |
| function | `call` | `(navn, vaerktoej, arguments=…)` | — | [src](../../../core/services/mcp_manager.py#L106) |
| function | `call_with_app` | `(navn, vaerktoej, arguments=…)` | Modelkald + evt. MCP App-resource, uden at blande de to datastrømme. | [src](../../../core/services/mcp_manager.py#L122) |
| function | `_bound_client` | `(navn, app_instance, principal)` | (klient, binding) hvis instansen er verificeret; ellers (None, fejl). | [src](../../../core/services/mcp_manager.py#L163) |
| function | `call_raw` | `(navn, vaerktoej, arguments=…, *, app_instance=…, principal=…)` | App->server-værktøjskald. Kræver en verificeret app-instans; værktøjet skal | [src](../../../core/services/mcp_manager.py#L175) |
| function | `read_resource` | `(navn, uri, *, app_instance=…, principal=…)` | App->server resource-læsning. Kun instansens egen ui://-resource. | [src](../../../core/services/mcp_manager.py#L193) |

## `core/services/mcp_registry.py`
_MCP-server-registry (§4.6) — brugerens konfigurerede MCP-endpoints._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/mcp_registry.py#L17) |
| function | `list_mcp_servers` | `()` | — | [src](../../../core/services/mcp_registry.py#L24) |
| function | `add_mcp_server` | `(name, url=…, *, command=…, args=…, env=…, transport=…, extra=…)` | Tilføj en server — HTTP (`url`) eller stdio (`command` + `args`). | [src](../../../core/services/mcp_registry.py#L28) |
| function | `remove_mcp_server` | `(server_id)` | — | [src](../../../core/services/mcp_registry.py#L81) |

## `core/services/mcp_trust.py`
_MCP-tillid: allowliste + TOFU-pinning._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/mcp_trust.py#L35) |
| function | `_save` | `(data)` | — | [src](../../../core/services/mcp_trust.py#L44) |
| function | `is_allowlisted` | `(name)` | — | [src](../../../core/services/mcp_trust.py#L48) |
| function | `allow` | `(name)` | Godkend et servernavn. Idempotent. | [src](../../../core/services/mcp_trust.py#L52) |
| function | `revoke` | `(name)` | Fjern fra allowlisten OG drop pinnen. Idempotent. | [src](../../../core/services/mcp_trust.py#L65) |
| function | `list_trust` | `()` | — | [src](../../../core/services/mcp_trust.py#L85) |
| function | `_sha256_file` | `(path)` | — | [src](../../../core/services/mcp_trust.py#L90) |
| function | `check_pin_stdio` | `(name, command)` | Pin en stdio-servers binær (sti + sha256). Første syn pinner. | [src](../../../core/services/mcp_trust.py#L101) |
| function | `check_pin_http` | `(name, url)` | Pin en HTTP-servers vaert. Første syn pinner. | [src](../../../core/services/mcp_trust.py#L122) |

## `core/services/meaning_significance_signal_tracking.py`
_Meaning/significance signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_meaning_significance_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L39) |
| function | `refresh_runtime_meaning_significance_signal_statuses` | `()` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L65) |
| function | `build_runtime_meaning_significance_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L69) |
| function | `_extract_meaning_significance_candidates` | `(*, run_id)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L73) |
| function | `_build_candidate` | `(*, run_id, focus, relation_continuity, chronicle_brief, chronicle_proposal, executive_contradiction, temporal_promotion, regulation)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L103) |
| function | `_latest_chronicle_brief` | `(*, run_id, focus_key)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L240) |
| function | `_latest_chronicle_proposal` | `(*, run_id, focus_key)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L252) |
| function | `_latest_executive_contradiction` | `(*, run_id, focus_key)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L264) |
| function | `_latest_temporal_promotion` | `(*, run_id, focus_key)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L276) |
| function | `_latest_regulation` | `(*, run_id, focus_key)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L288) |
| function | `_focus_key` | `(item)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L300) |
| function | `_derive_meaning_type` | `(*, has_proposal, continuity_state, contradiction_pressure, promotion_pull)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L308) |
| function | `_derive_meaning_weight` | `(*, chronicle_weight, continuity_weight, contradiction_pressure, promotion_pull)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L324) |
| function | `_derive_status` | `(*, proposal_status, brief_status, continuity_status)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L343) |
| function | `_grounding_mode` | `(*, has_brief, has_proposal, has_contradiction, has_promotion, has_regulation)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L351) |
| function | `_meaning_summary` | `(*, focus, meaning_type, meaning_weight, continuity_alignment, continuity_watchfulness, regulation_pressure)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L373) |
| function | `_value` | `(*values, default=…)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L390) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L398) |
| function | `_merge_fragments` | `(*values)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L409) |
| function | `_anchor` | `(item)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L421) |
| function | `_with_runtime_view` | `(item, signal)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L433) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L450) |
| function | `_meaning_significance_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L493) |
| function | `_canonical_segment` | `(value, *, index)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L513) |
| function | `_grounding_mode_from_support_summary` | `(value)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L520) |
| function | `_weight_from_summary` | `(value, *, canonical_key)` | — | [src](../../../core/services/meaning_significance_signal_tracking.py#L528) |

## `core/services/media_artifact.py`
_Fælles media-artifact-kontrakt for billede- og videoværktøjer + DIL/HTML-bro._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `generated_dir` | `()` | — | [src](../../../core/services/media_artifact.py#L53) |
| function | `safe_filename` | `(prompt, gen_id, ext)` | — | [src](../../../core/services/media_artifact.py#L58) |
| function | `detect_image_info` | `(raw, fallback_mime=…)` | Udled (width, height, mime_type) fra billedets header i ren Python. | [src](../../../core/services/media_artifact.py#L66) |
| function | `_resolve_published_files_root` | `()` | Resolve aktiv brugers ``files/u/<workspace>`` (med owner-fallback kun når ingen bruger er sat). | [src](../../../core/services/media_artifact.py#L130) |
| function | `_default_authorized_roots` | `()` | — | [src](../../../core/services/media_artifact.py#L158) |
| function | `_forbidden_roots` | `()` | — | [src](../../../core/services/media_artifact.py#L205) |
| function | `_is_under` | `(path, root)` | — | [src](../../../core/services/media_artifact.py#L231) |
| function | `validate_authorized_media_path` | `(raw_path, *, allowed_media_prefix=…, extra_allowed_roots=…, max_bytes=…)` | Validér at ``raw_path`` er en autoriseret lokal mediefil (ingen SSRF/traversal/secrets). | [src](../../../core/services/media_artifact.py#L239) |
| function | `write_sidecar` | `(media_path, metadata)` | — | [src](../../../core/services/media_artifact.py#L297) |
| function | `save_media_artifact` | `(raw, *, prompt, gen_id, provider, model, mime_type, funding_source, cost_usd=…, job_id=…, duration_seconds=…, save_dir=…, extra=…, index=…, total_count=…, session_id=…)` | Gem mediebytes i artifact-lageret med hash, sidecar og attachment-registrering. | [src](../../../core/services/media_artifact.py#L308) |
| function | `note_media_on_turn` | `(args, items)` | Læg genererede billeder/videoer på turen så Desk/PWA/mobil viser dem inline. | [src](../../../core/services/media_artifact.py#L443) |
| function | `visibility_warning` | `(attached, total, *, noun=…)` | — | [src](../../../core/services/media_artifact.py#L475) |
| function | `resolve_attachment_data_uri` | `(attachment_id, *, user_id=…, max_bytes=…)` | Opløs en autoriseret vedhæftning til en CSP-sikker ``data:``-URI til DIL/HTML. | [src](../../../core/services/media_artifact.py#L485) |
| function | `build_media_html_fragment` | `(attachment_id, *, user_id=…, alt=…, caption=…, poster_attachment_id=…, max_bytes=…)` | Byg et sikkert HTML-fragment (``<img>`` eller ``<video controls muted>``) til DIL/HTML. | [src](../../../core/services/media_artifact.py#L545) |

## `core/services/media_observation.py`
_Visuel observation af filer Jarvis selv har adgang til — uden upload._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ObservationDenied` | `` | Filen må ikke observeres — ukendt ejerskab eller uden for autoriserede rødder. | [src](../../../core/services/media_observation.py#L76) |
| function | `_ffmpeg` | `()` | — | [src](../../../core/services/media_observation.py#L80) |
| function | `_ffprobe` | `()` | — | [src](../../../core/services/media_observation.py#L84) |
| function | `_allowed_roots` | `()` | De rødder en fil må observeres fra — samme som udlevering bruger. | [src](../../../core/services/media_observation.py#L88) |
| function | `resolve_observable_path` | `(path)` | Returnér den resolvede sti, eller kast `ObservationDenied`. | [src](../../../core/services/media_observation.py#L100) |
| function | `probe_media` | `(path)` | Tekniske egenskaber ved filen — varighed, format, frame-antal. | [src](../../../core/services/media_observation.py#L128) |
| function | `_plan_timestamps` | `(*, duration_s, frames, count, start, end)` | Hvilke tidspunkter skal der samples på? Eksplicitte vinder over fordeling. | [src](../../../core/services/media_observation.py#L175) |
| function | `extract_frames` | `(path, timestamps, *, out_dir=…)` | Træk ÉN frame pr. tidsstempel. Returnerer sti + tidsstempel pr. frame. | [src](../../../core/services/media_observation.py#L194) |
| function | `build_contact_sheet` | `(frames, *, cols=…, cell_w=…)` | Læg frames i ét grid med tidsstempler — ét billede, hele forløbet. | [src](../../../core/services/media_observation.py#L230) |
| function | `_data_url_for_file` | `(path)` | `data:`-URL for en billedfil — samme form som `image_data_url`. | [src](../../../core/services/media_observation.py#L293) |
| function | `_describe_frame` | `(path, *, question, model, provider)` | Send én frame gennem de øjne der er valgt lige nu. | [src](../../../core/services/media_observation.py#L312) |
| function | `observe_media` | `(path, *, question=…, frames=…, count=…, start=…, end=…, model=…, provider=…, run_id=…, session_id=…)` | Se på en fil — ét billede eller et forløb af frames. | [src](../../../core/services/media_observation.py#L323) |
| function | `_record_observation` | `(*, path, kind, frames, model, provider, run_id, session_id, ok, extra=…)` | Observability: ét spor pr. observation, uden billeddata i loggen. | [src](../../../core/services/media_observation.py#L536) |
| function | `build_media_observation_surface` | `()` | — | [src](../../../core/services/media_observation.py#L590) |

## `core/services/memory_breathing.py`
_Memory Breathing — use-strengthens, disuse-fades._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_get_record_salience` | `(record_id)` | — | [src](../../../core/services/memory_breathing.py#L33) |
| function | `reinforce` | `(record_ids, *, boost=…)` | Raise salience of the given records. | [src](../../../core/services/memory_breathing.py#L45) |
| function | `record_access` | `(record_ids, *, context=…, boost=…)` | Log access and reinforce simultaneously. | [src](../../../core/services/memory_breathing.py#L75) |
| function | `recent_access_stats` | `(*, limit=…)` | Return stats about recent access pattern. | [src](../../../core/services/memory_breathing.py#L97) |
| function | `build_memory_breathing_surface` | `()` | — | [src](../../../core/services/memory_breathing.py#L114) |
| function | `reset_memory_breathing` | `()` | Reset access log (for testing). | [src](../../../core/services/memory_breathing.py#L130) |

## `core/services/memory_consolidation_nudge.py`
_Memory consolidation nudge — unconditional prompt section._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `memory_consolidation_nudge_section` | `()` | Return a short prompt section that fires every turn unconditionally. | [src](../../../core/services/memory_consolidation_nudge.py#L13) |

## `core/services/memory_decay_daemon.py`
_Memory decay daemon — selective forgetting and re-discovery._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tick_memory_decay_daemon` | `()` | Run daily decay cycle. Returns {decayed, records_updated}. | [src](../../../core/services/memory_decay_daemon.py#L58) |
| function | `hold_fast` | `(record_id)` | Prevent a memory from decaying by resetting its salience to 1.0. | [src](../../../core/services/memory_decay_daemon.py#L96) |
| function | `maybe_rediscover` | `(force=…)` | Possibly surface a near-forgotten memory into the re-discovery buffer. | [src](../../../core/services/memory_decay_daemon.py#L101) |
| function | `get_latest_rediscovery` | `()` | — | [src](../../../core/services/memory_decay_daemon.py#L142) |
| function | `build_memory_decay_surface` | `()` | — | [src](../../../core/services/memory_decay_daemon.py#L146) |

## `core/services/memory_density.py`
_Memory Density — memories with emotional weight, not just facts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/memory_density.py#L41) |
| function | `_density_dir` | `()` | — | [src](../../../core/services/memory_density.py#L45) |
| function | `_load` | `()` | — | [src](../../../core/services/memory_density.py#L49) |
| function | `_save` | `(items)` | — | [src](../../../core/services/memory_density.py#L63) |
| function | `_slug` | `(text)` | — | [src](../../../core/services/memory_density.py#L75) |
| function | `write_density_note` | `(*, title, what_happened, what_it_meant, how_it_felt, what_it_changed, trigger_type=…, metadata=…)` | Record a density memory: what + meaning + feeling + change. | [src](../../../core/services/memory_density.py#L81) |
| function | `confirm_density_note` | `(note_id, *, by=…)` | Increment confirmation count when a density note is re-referenced. | [src](../../../core/services/memory_density.py#L162) |
| function | `list_promotable` | `()` | Return density notes confirmed >= threshold and not yet promoted. | [src](../../../core/services/memory_density.py#L175) |
| function | `mark_promoted` | `(note_id)` | — | [src](../../../core/services/memory_density.py#L185) |
| function | `list_recent` | `(*, limit=…)` | — | [src](../../../core/services/memory_density.py#L196) |
| function | `tick` | `(_seconds=…)` | No periodic work — memory_density is event-driven. | [src](../../../core/services/memory_density.py#L200) |
| function | `build_memory_density_surface` | `()` | — | [src](../../../core/services/memory_density.py#L206) |
| function | `_surface_summary` | `(items, promotable, promoted)` | — | [src](../../../core/services/memory_density.py#L237) |
| function | `build_memory_density_prompt_section` | `()` | — | [src](../../../core/services/memory_density.py#L252) |

## `core/services/memory_emotional_context.py`
_Backwards-compatible shim — emotional memory now lives in emotional_memory_engine._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_normalize` | `(heading)` | — | [src](../../../core/services/memory_emotional_context.py#L27) |
| function | `capture_mood_for_heading` | `(heading, *, source=…, notes=…)` | Snapshot mood for a MEMORY.md heading. Returns legacy dict shape. | [src](../../../core/services/memory_emotional_context.py#L31) |
| function | `get_mood_for_heading` | `(heading)` | — | [src](../../../core/services/memory_emotional_context.py#L61) |
| function | `enrich_headings_with_mood` | `(text)` | Annotate MEMORY.md headings with [felt: mood, intensity X.X] suffixes. | [src](../../../core/services/memory_emotional_context.py#L85) |
| function | `build_memory_emotional_context_surface` | `()` | Mission Control-surface: hvilke MEMORY.md-overskrifter bærer en følelse? | [src](../../../core/services/memory_emotional_context.py#L125) |

## `core/services/memory_graph.py`
_Lightweight graph memory layer over MEMORY.md and chat history._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_tables` | `()` | — | [src](../../../core/services/memory_graph.py#L41) |
| function | `_canonical` | `(name)` | — | [src](../../../core/services/memory_graph.py#L92) |
| function | `_upsert_entity` | `(name, kind=…, owner_user_id=…)` | Insert or refresh an entity. Returns its id, or None on failure. | [src](../../../core/services/memory_graph.py#L96) |
| function | `_add_edge` | `(src_id, dst_id, relation, *, evidence=…, weight=…, owner_user_id=…)` | Add a directed edge. Returns True on success. | [src](../../../core/services/memory_graph.py#L133) |
| function | `record_triple` | `(src_name, relation, dst_name, *, src_kind=…, dst_kind=…, evidence=…, owner_user_id=…)` | Convenience: upsert two entities and add the edge between them. | [src](../../../core/services/memory_graph.py#L170) |
| function | `extract_from_text` | `(text, *, max_chars=…)` | Use the cheap LLM lane to extract entity triples from text. | [src](../../../core/services/memory_graph.py#L208) |
| function | `ingest_text` | `(text, *, evidence_label=…, owner_user_id=…)` | Extract triples from text and persist them. Returns count of edges added. | [src](../../../core/services/memory_graph.py#L272) |
| function | `neighbors` | `(name, *, limit=…)` | Return everything directly connected to the named entity. | [src](../../../core/services/memory_graph.py#L290) |
| function | `related_facts` | `(name, *, limit=…)` | Return human-readable sentences for an entity's edges. | [src](../../../core/services/memory_graph.py#L333) |
| function | `stats` | `()` | Quick health check — entity count, edge count, top entities. | [src](../../../core/services/memory_graph.py#L344) |
| function | `build_memory_graph_surface` | `()` | Mission Control-surface: hvad står der faktisk i vidensgrafen? | [src](../../../core/services/memory_graph.py#L371) |

## `core/services/memory_hierarchy.py`
_Memory hierarchy — explicit hot/warm/cold tiers + recall-before-act._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_hot_tier_snapshot` | `()` | In-context-now: signals + active state. | [src](../../../core/services/memory_hierarchy.py#L33) |
| function | `_warm_tier_snapshot` | `(*, query=…)` | Curated, always-available: workspace files + active goals + chronicle excerpt + identity sketch. | [src](../../../core/services/memory_hierarchy.py#L49) |
| function | `_cold_tier_search` | `(*, query, max_results=…)` | Semantic-search across full archive with quality scoring. | [src](../../../core/services/memory_hierarchy.py#L93) |
| function | `recall_before_act` | `(*, query=…, include_cold=…, cold_max=…)` | Compose hot+warm+(optional cold) tier snapshot before an action. | [src](../../../core/services/memory_hierarchy.py#L174) |
| function | `recall_before_act_summary` | `(query=…)` | Compact text summary of recall-before-act for prompt awareness. | [src](../../../core/services/memory_hierarchy.py#L193) |
| function | `_exec_recall_before_act` | `(args)` | — | [src](../../../core/services/memory_hierarchy.py#L234) |
| function | `_exec_hot_tier` | `(args)` | — | [src](../../../core/services/memory_hierarchy.py#L248) |
| function | `_exec_warm_tier` | `(args)` | — | [src](../../../core/services/memory_hierarchy.py#L252) |
| function | `_exec_cold_tier` | `(args)` | — | [src](../../../core/services/memory_hierarchy.py#L256) |

## `core/services/memory_hygiene.py`
_Measured, reversible hygiene for per-user ``MEMORY.md`` files._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/memory_hygiene.py#L45) |
| function | `_section_key` | `(heading)` | — | [src](../../../core/services/memory_hygiene.py#L49) |
| function | `_ensure_tables` | `(conn)` | — | [src](../../../core/services/memory_hygiene.py#L54) |
| function | `record_section_selections` | `(workspace, headings, *, selected_at=…)` | Persist actual prompt selections; one transaction per prompt build. | [src](../../../core/services/memory_hygiene.py#L90) |
| function | `auto_write_allowed` | `(workspace, *, path=…)` | Backpressure only: candidates remain proposed when the file is over cap. | [src](../../../core/services/memory_hygiene.py#L125) |
| function | `_workspace_memory_path` | `(workspace)` | — | [src](../../../core/services/memory_hygiene.py#L152) |
| function | `_parse_h2_sections` | `(text)` | — | [src](../../../core/services/memory_hygiene.py#L158) |
| function | `_normalize_heading` | `(heading)` | — | [src](../../../core/services/memory_hygiene.py#L180) |
| function | `_usage_summary` | `(workspace)` | — | [src](../../../core/services/memory_hygiene.py#L184) |
| function | `_atomic_json` | `(path, payload)` | — | [src](../../../core/services/memory_hygiene.py#L204) |
| function | `audit_workspace` | `(workspace, *, path=…, publish_inbox=…)` | Create a read-only hygiene report.  Never moves or rewrites memory. | [src](../../../core/services/memory_hygiene.py#L220) |
| function | `_publish_inbox` | `(workspace, report)` | — | [src](../../../core/services/memory_hygiene.py#L310) |
| function | `build_memory_hygiene_surface` | `()` | Mission Control-surface: hvad fandt hygiejne-auditten sidst, pr. workspace? | [src](../../../core/services/memory_hygiene.py#L341) |

## `core/services/memory_maintenance_daemon.py`
_Memory maintenance daemon — periodic dedup and health of every user's MEMORY.md._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_memory_md` | `(workspace)` | Stien til ÉN brugers MEMORY.md. | [src](../../../core/services/memory_maintenance_daemon.py#L50) |
| function | `_target_workspaces` | `()` | Alle registrerede brugeres workspace-navne. | [src](../../../core/services/memory_maintenance_daemon.py#L61) |
| function | `tick_memory_maintenance_daemon` | `(now=…)` | Run the 12h maintenance cycle on EVERY registered user's MEMORY.md. | [src](../../../core/services/memory_maintenance_daemon.py#L97) |
| function | `_maintain_workspace` | `(workspace)` | Tier A + Tier B for ÉN brugers MEMORY.md. Tom dict = intet at gøre. | [src](../../../core/services/memory_maintenance_daemon.py#L162) |
| function | `build_memory_maintenance_surface` | `()` | — | [src](../../../core/services/memory_maintenance_daemon.py#L201) |
| function | `_read_memory` | `(workspace)` | — | [src](../../../core/services/memory_maintenance_daemon.py#L213) |
| function | `_parse_sections` | `(text)` | Parse MEMORY.md into sections: [{heading, level, content, start_line, end_line}]. | [src](../../../core/services/memory_maintenance_daemon.py#L220) |
| function | `_jaccard` | `(a, b)` | Word-level Jaccard similarity between two strings. | [src](../../../core/services/memory_maintenance_daemon.py#L258) |
| function | `_tier_a_duplicate_candidates` | `(sections)` | Find duplicate top-level headings without mutating ``MEMORY.md``. | [src](../../../core/services/memory_maintenance_daemon.py#L267) |
| function | `_tier_b_flag_overlaps` | `(sections)` | Flag sections with different headings but overlapping content. | [src](../../../core/services/memory_maintenance_daemon.py#L320) |

## `core/services/memory_md_update_proposal_tracking.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_memory_md_update_proposals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L27) |
| function | `_looks_like_sentence` | `(domain_key)` | A slugified user message ("det-er-fordi-du-prompt-er-rodet") — not a topic. | [src](../../../core/services/memory_md_update_proposal_tracking.py#L53) |
| function | `refresh_runtime_memory_md_update_proposal_statuses` | `()` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L59) |
| function | `build_runtime_memory_md_update_proposal_surface` | `(*, limit=…)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L95) |
| function | `_extract_memory_md_update_proposals` | `()` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L123) |
| function | `_persist_memory_md_update_proposals` | `(*, proposals, session_id, run_id)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L313) |
| function | `_with_runtime_view` | `(item, proposal)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L382) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L392) |
| function | `_build_proposed_update` | `(*, proposal_type, domain_key, item=…)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L403) |
| function | `_build_proposal_reason` | `(*, proposal_type, source_summary, proposal_confidence)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L415) |
| function | `_build_proposal_confidence` | `(*, source_confidence, proposal_type)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L425) |
| function | `_build_source_anchor` | `(*, source_type, domain_key, support_summary)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L435) |
| function | `_build_status_reason` | `(*, proposal_type, source_status)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L440) |
| function | `_title_suffix` | `(domain_key)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L454) |
| function | `_domain_from_canonical_key` | `(canonical_key)` | Sidste led af witness-nøglen, foldet til en STABIL domæne-nøgle. | [src](../../../core/services/memory_md_update_proposal_tracking.py#L458) |
| function | `_raw_tail_from_canonical_key` | `(canonical_key)` | Sidste led af nøglen UDEN foldning — til sætnings-tjekket. | [src](../../../core/services/memory_md_update_proposal_tracking.py#L470) |
| function | `_memory_kind_from_canonical_key` | `(canonical_key)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L487) |
| function | `_source_anchor_from_support_summary` | `(support_summary)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L499) |
| function | `_merge_fragments` | `(*parts)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L506) |
| function | `_stronger_confidence` | `(left, right)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L516) |
| function | `_rank_confidence` | `(value)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L520) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/memory_md_update_proposal_tracking.py#L524) |

## `core/services/memory_pruning_daemon.py`
_Memory pruning daemon — arkiverer entries med meget lav salience._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tick_memory_pruning_daemon` | `()` | Run pruning cycle if cadence elapsed. Returns stats dict. | [src](../../../core/services/memory_pruning_daemon.py#L53) |
| function | `_prune_brain_entries` | `(now)` | Find brain entries med effektiv salience under tærskel og arkivér dem. | [src](../../../core/services/memory_pruning_daemon.py#L103) |
| function | `_prune_private_brain_records` | `()` | Find private_brain_records med salience under tærskel og arkivér dem. | [src](../../../core/services/memory_pruning_daemon.py#L164) |
| function | `build_memory_pruning_surface` | `()` | — | [src](../../../core/services/memory_pruning_daemon.py#L210) |

## `core/services/memory_recall_engine.py`
_Unified memory recall — bridge across all memory sources with mood-weighting._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_current_mood` | `()` | — | [src](../../../core/services/memory_recall_engine.py#L79) |
| function | `_mood_keywords_for_boost` | `(mood, threshold=…)` | For each mood dimension above threshold, collect keywords to boost. | [src](../../../core/services/memory_recall_engine.py#L91) |
| function | `_apply_mood_boost` | `(text, base_score, boost_keywords, boost_factor=…)` | — | [src](../../../core/services/memory_recall_engine.py#L101) |
| function | `compute_recall_score` | `(*, query_embedding, record_embedding, created_at, importance=…, recall_freq=…, now=…, config=…)` | Composite quality score for cold-tier memory filtering. | [src](../../../core/services/memory_recall_engine.py#L114) |
| function | `_gather_private_brain_quality` | `(query, limit, quality_threshold=…)` | Embedding-based private brain search with quality scoring. | [src](../../../core/services/memory_recall_engine.py#L192) |
| function | `_gather_failed` | `(source, exc)` | Memory-cluster trace (2026-06-22): en recall-kilde fejlede. FØR sluttede | [src](../../../core/services/memory_recall_engine.py#L301) |
| function | `_gather_workspace` | `(query, limit)` | — | [src](../../../core/services/memory_recall_engine.py#L317) |
| function | `_gather_private_brain` | `(query, limit)` | — | [src](../../../core/services/memory_recall_engine.py#L336) |
| function | `_gather_chronicle` | `(query, limit)` | — | [src](../../../core/services/memory_recall_engine.py#L379) |
| function | `cold_tier_recall` | `(*, query, max_results=…, with_mood=…, quality_threshold=…, include_private_brain=…)` | Cold-tier recall across curated sources + quality-scored private brain. | [src](../../../core/services/memory_recall_engine.py#L413) |
| function | `unified_recall` | `(*, query, sources=…, limit_per_source=…, total_limit=…, with_mood=…)` | Search across all configured memory sources, mood-weighted. | [src](../../../core/services/memory_recall_engine.py#L538) |
| function | `unified_recall_section` | `(query, *, max_results=…)` | Format unified recall as a prompt-awareness section. Optional callsite. | [src](../../../core/services/memory_recall_engine.py#L627) |
| function | `_compute_multi_signal_scores` | `(query, records, recency_fn=…)` | Re-score gathered records with BM25 + entity fusion + embedding. | [src](../../../core/services/memory_recall_engine.py#L646) |
| function | `_observe_recall_quality` | `(top, sources)` | Fase 3 (§23.3 #4): meld recall-KVALITET til Centralen — kun scalar-metadata, aldrig | [src](../../../core/services/memory_recall_engine.py#L711) |
| function | `multi_signal_recall` | `(*, query, sources=…, limit_per_source=…, total_limit=…, with_mood=…, min_score=…)` | Multi-signal recall: BM25 + entity fusion + embedding + recency. | [src](../../../core/services/memory_recall_engine.py#L739) |
| function | `multi_signal_recall_section` | `(query, *, max_results=…)` | Format multi-signal recall as a prompt-awareness section. | [src](../../../core/services/memory_recall_engine.py#L931) |
| function | `_exec_unified_recall` | `(args)` | — | [src](../../../core/services/memory_recall_engine.py#L978) |
| function | `build_memory_recall_engine_surface` | `()` | Mission Control-surface: hvad har recall-motoren faktisk hentet frem? | [src](../../../core/services/memory_recall_engine.py#L1024) |

## `core/services/memory_recall_provenance.py`
_Compact source identity for already-authorized same-turn recall results._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `source_label` | `(item)` | Preserve available lineage without inventing timestamps or authorship. | [src](../../../core/services/memory_recall_provenance.py#L4) |

## `core/services/memory_recall_telemetry.py`
_Memory recall telemetry — Phase 2 data collection for Lag 11 forgetting._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `emit_recall_empty` | `(*, tool, query, workspace_id=…)` | Publish a memory.recall_empty event. Best-effort — never raises. | [src](../../../core/services/memory_recall_telemetry.py#L38) |
| function | `count_recent_recall_empty` | `(*, hours=…, by_tool=…)` | Aggregate recall-empty events over the last N hours. | [src](../../../core/services/memory_recall_telemetry.py#L62) |
| function | `build_memory_recall_telemetry_surface` | `()` | MC surface — read-only meta-projection. | [src](../../../core/services/memory_recall_telemetry.py#L109) |
| function | `_emit_memory_recall_telemetry_event` | `(kind, payload=…)` | Defensive scoped event emitter. | [src](../../../core/services/memory_recall_telemetry.py#L124) |

## `core/services/memory_resurfacing.py`
_Proactive memory resurfacing — pull old MEMORY.md headings back into focus._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_memory_md` | `()` | MEMORY.md for den kontekst der er bundet — ellers owner'ens. | [src](../../../core/services/memory_resurfacing.py#L40) |
| function | `_ensure_table` | `()` | — | [src](../../../core/services/memory_resurfacing.py#L58) |
| function | `_normalize` | `(heading)` | — | [src](../../../core/services/memory_resurfacing.py#L76) |
| function | `_list_memory_headings` | `()` | Return [(level_str, heading_text), ...] from MEMORY.md. | [src](../../../core/services/memory_resurfacing.py#L80) |
| function | `_recently_touched_headings` | `()` | Headings touched in the last _FRESH_DAYS days — skip these for resurfacing. | [src](../../../core/services/memory_resurfacing.py#L96) |
| function | `_recently_resurfaced_headings` | `()` | Last N resurfaced headings — don't repeat them. | [src](../../../core/services/memory_resurfacing.py#L114) |
| function | `_content_for_heading` | `(heading)` | Return the content under the matching heading (up to next heading or EOF). | [src](../../../core/services/memory_resurfacing.py#L129) |
| function | `_log_resurfacing` | `(heading, trigger=…)` | — | [src](../../../core/services/memory_resurfacing.py#L145) |
| function | `pick_resurfacing_candidate` | `(*, trigger=…, seed=…)` | Choose a stale heading to surface, log the choice, return its detail. | [src](../../../core/services/memory_resurfacing.py#L160) |
| function | `format_for_prompt` | `(candidate)` | Render a resurfacing candidate as a single soft prompt line. | [src](../../../core/services/memory_resurfacing.py#L211) |
| function | `build_memory_resurfacing_surface` | `()` | Mission Control-surface: hvilke minder har der faktisk været resurfacet? | [src](../../../core/services/memory_resurfacing.py#L233) |

## `core/services/memory_search.py`
_Semantic memory search — embeddings-based search over Jarvis's workspace memory files._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_model_tag` | `()` | Modellen indekset er bygget med: nomic som standard, OpenAI (1024-dim) naar ``memory_search_embed_provider=openai``. | [src](../../../core/services/memory_search.py#L28) |
| function | `_ollama_base` | `()` | Hvor embeddings skal hen — SAMME sandhed som resten af systemet. | [src](../../../core/services/memory_search.py#L32) |
| class | `Chunk` | `` | — | [src](../../../core/services/memory_search.py#L74) |
| function | `_workspace_dir` | `()` | Workspace for the current user, falling back to the owner's workspace. | [src](../../../core/services/memory_search.py#L80) |
| function | `_memory_files` | `(ws=…)` | — | [src](../../../core/services/memory_search.py#L162) |
| function | `_file_mtime` | `(path)` | — | [src](../../../core/services/memory_search.py#L197) |
| function | `_chunk_fakta` | `(text, source)` | Del en fakta-fil i chunks pr. PUNKT, så én fakta bliver én vektor. | [src](../../../core/services/memory_search.py#L227) |
| function | `_chunk_markdown` | `(text, source)` | Del markdown i chunks der hver BÆRER sin overskrifts-sti i teksten. | [src](../../../core/services/memory_search.py#L279) |
| function | `_embed_ollama` | `(texts)` | Embed a list of texts via Ollama. Returns (N, D) array or None on failure. | [src](../../../core/services/memory_search.py#L351) |
| function | `_embed_single` | `(text)` | Query-vektor i SAMME rum som memory_search-indekset (OpenAI eller nomic efter flade-nøglen). | [src](../../../core/services/memory_search.py#L427) |
| function | `_embed_corpus` | `(texts)` | — | [src](../../../core/services/memory_search.py#L433) |
| function | `_embed_single_nomic` | `(text)` | — | [src](../../../core/services/memory_search.py#L438) |
| function | `_cosine_sim` | `(query_vec, matrix)` | Cosine similarity between query (D,) and matrix (N, D). | [src](../../../core/services/memory_search.py#L450) |
| function | `_tfidf_model` | `(texts)` | (vectorizer, matrix) for ``texts``; fittes kun naar korpus er nyt. | [src](../../../core/services/memory_search.py#L468) |
| function | `_tfidf_search` | `(query, chunks, limit)` | Fallback TF-IDF search when Ollama is unavailable. | [src](../../../core/services/memory_search.py#L493) |
| function | `_cache_path` | `(ws=…)` | — | [src](../../../core/services/memory_search.py#L523) |
| function | `_chunk_all_files` | `(files, ws=…)` | Læs + chunk alle memory-filer. HURTIGT — kun fil-I/O, INGEN embedding. | [src](../../../core/services/memory_search.py#L534) |
| function | `_load_cached_vectors` | `(ws=…)` | chunk-tekst → vektor fra den eksisterende cache, til INKREMENTEL reindex. | [src](../../../core/services/memory_search.py#L556) |
| function | `_progress_path` | `(ws=…)` | Checkpoint-fil for en rebuild der ikke er færdig. Ligger ved siden af cachen, | [src](../../../core/services/memory_search.py#L579) |
| function | `_load_progress_vectors` | `(ws=…)` | Vektorer fra en AFBRUDT rebuild, så den genoptages i stedet for at starte forfra. | [src](../../../core/services/memory_search.py#L586) |
| function | `_save_progress_vectors` | `(vecs, ws=…)` | Atomisk checkpoint, så en afbrudt rebuild højst mister én portion. | [src](../../../core/services/memory_search.py#L610) |
| function | `_clear_progress_vectors` | `(ws=…)` | Fjern checkpointet når cachen er skrevet — ellers vokser det ubrugt. | [src](../../../core/services/memory_search.py#L629) |
| function | `_build_and_cache_index` | `(files, current_mtimes, ws=…)` | Byg indeks og skriv cache. Kaldes KUN fra baggrunds-tråden. | [src](../../../core/services/memory_search.py#L638) |
| function | `_schedule_background_rebuild` | `(files, current_mtimes, ws=…)` | Kør en fuld re-embed i BAGGRUNDEN (fire-and-forget, kun én ad gangen). Så en bruger-søgning | [src](../../../core/services/memory_search.py#L744) |
| function | `_load_or_build_index` | `(ws=…)` | Returnér (chunks, embeddings, mtimes). BLOKERER ALDRIG på et fuldt re-embed: | [src](../../../core/services/memory_search.py#L782) |
| function | `_is_quarantined` | `(text)` | True if a chunk has been marked as retracted/false. | [src](../../../core/services/memory_search.py#L837) |
| function | `_candidate_er_primaer` | `(text)` | True når `[CANDIDATE→`-markøren er chunkens PRIMÆRE indhold. | [src](../../../core/services/memory_search.py#L856) |
| function | `_source_matches` | `(chunk_source, sources)` | — | [src](../../../core/services/memory_search.py#L893) |
| function | `search_memory` | `(query, *, limit=…, sources=…, workspace_dir=…)` | Search workspace memory files by semantic similarity. | [src](../../../core/services/memory_search.py#L900) |
| function | `invalidate_index` | `()` | Force index rebuild on next search (call after memory file writes). | [src](../../../core/services/memory_search.py#L981) |
| function | `get_index_stats` | `()` | Return stats about the current index (without rebuilding). | [src](../../../core/services/memory_search.py#L990) |

## `core/services/memory_state_surface.py`
_Samlet flade for hukommelses-lagene — de build_*_surface ingen rute kaldte._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `producer_names` | `()` | Navnene i kald-rækkefølge — til test og introspektion. | [src](../../../core/services/memory_state_surface.py#L49) |
| function | `_is_live` | `(surface)` | — | [src](../../../core/services/memory_state_surface.py#L54) |
| function | `build_memory_state_surface` | `()` | Kald alle producenter og returnér deres egne signaler. Kaster ALDRIG. | [src](../../../core/services/memory_state_surface.py#L64) |

## `core/services/memory_tattoos.py`
_Memory Tattoos — de mærker der bliver siddende._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/memory_tattoos.py#L65) |
| function | `_save` | `(maerker)` | — | [src](../../../core/services/memory_tattoos.py#L75) |
| function | `create_tattoo` | `(event, emotion, intensity, anchor_id=…, captured_at=…)` | Saet et maerke. `intensity` skal komme fra et maalt anker. | [src](../../../core/services/memory_tattoos.py#L79) |
| function | `_laeseligt` | `(notes, kontekst)` | Ankrets egen note naar den findes; ellers dens udloeser. | [src](../../../core/services/memory_tattoos.py#L98) |
| function | `tick` | `(_seconds=…)` | Hjerteslags-krog: saet hoejst ét maerke i doegnet. Kaster aldrig. | [src](../../../core/services/memory_tattoos.py#L111) |
| function | `describe_tattoo` | `()` | — | [src](../../../core/services/memory_tattoos.py#L156) |
| function | `format_tattoo_for_prompt` | `()` | — | [src](../../../core/services/memory_tattoos.py#L164) |
| function | `reset_memory_tattoos` | `()` | — | [src](../../../core/services/memory_tattoos.py#L169) |
| function | `build_memory_tattoos_surface` | `()` | — | [src](../../../core/services/memory_tattoos.py#L173) |

## `core/services/memory_write_policy.py`
_Memory Write Policy — gating + review queue for inferred memory writes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/memory_write_policy.py#L34) |
| function | `_load_queue` | `()` | — | [src](../../../core/services/memory_write_policy.py#L39) |
| function | `_save_queue` | `(queue)` | — | [src](../../../core/services/memory_write_policy.py#L53) |
| function | `_prune_rate_window` | `()` | — | [src](../../../core/services/memory_write_policy.py#L70) |
| function | `_rate_limit_block` | `()` | — | [src](../../../core/services/memory_write_policy.py#L77) |
| function | `_cooldown_block` | `(key)` | — | [src](../../../core/services/memory_write_policy.py#L84) |
| class | `PolicyDecision` | `` | — | [src](../../../core/services/memory_write_policy.py#L95) |
| function | `evaluate_write` | `(*, key, content, confidence=…, write_reason=…, metadata=…)` | Decide whether to allow, block, or queue this memory candidate. | [src](../../../core/services/memory_write_policy.py#L102) |
| function | `_enqueue_for_review` | `(*, key, content, confidence, write_reason, metadata)` | — | [src](../../../core/services/memory_write_policy.py#L150) |
| function | `list_pending_reviews` | `(*, limit=…)` | — | [src](../../../core/services/memory_write_policy.py#L176) |
| function | `approve_review` | `(item_id, *, decided_by=…)` | — | [src](../../../core/services/memory_write_policy.py#L182) |
| function | `reject_review` | `(item_id, *, decided_by=…)` | — | [src](../../../core/services/memory_write_policy.py#L194) |
| function | `build_memory_write_policy_surface` | `()` | — | [src](../../../core/services/memory_write_policy.py#L206) |
| function | `build_memory_write_policy_prompt_section` | `()` | — | [src](../../../core/services/memory_write_policy.py#L230) |
| function | `_emit_memory_write_policy_event` | `(kind, payload=…)` | Emit a scoped event for cartographer observability. | [src](../../../core/services/memory_write_policy.py#L241) |

## `core/services/memory_write_queue.py`
_Memory Write Queue — async write queue for sensory/brain memories._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_table` | `(conn)` | — | [src](../../../core/services/memory_write_queue.py#L62) |
| function | `enqueue_write` | `(queue_type, payload, priority=…)` | Enqueue a memory write for async processing. | [src](../../../core/services/memory_write_queue.py#L98) |
| function | `process_queue` | `(batch_size=…)` | Process pending write queue items. Called by the daemon tick. | [src](../../../core/services/memory_write_queue.py#L158) |
| function | `requeue_orphaned_processing` | `(now=…)` | Frigoer `processing`-poster hvis ejer er vaek. → `pending` eller `failed`. | [src](../../../core/services/memory_write_queue.py#L261) |
| function | `queue_size` | `()` | Return counts by status. | [src](../../../core/services/memory_write_queue.py#L337) |
| function | `build_memory_write_queue_surface` | `()` | Mission Control surface. | [src](../../../core/services/memory_write_queue.py#L359) |
| function | `_run_queue_drain` | `(started_at)` | Drain the queue outside the heartbeat thread, one worker at a time. | [src](../../../core/services/memory_write_queue.py#L382) |
| function | `tick_memory_write_queue_daemon` | `(now=…)` | Start one non-blocking queue drain at most every 120 seconds. | [src](../../../core/services/memory_write_queue.py#L416) |
| function | `_max_retries_for` | `(queue_type)` | — | [src](../../../core/services/memory_write_queue.py#L461) |
| function | `_process_item` | `(queue_type, payload, retry_count)` | Execute one write. Returns (ok, error_message). | [src](../../../core/services/memory_write_queue.py#L469) |
| function | `_process_sensory` | `(payload, retry_count)` | Process a sensory memory write. | [src](../../../core/services/memory_write_queue.py#L503) |
| function | `_process_brain` | `(payload, retry_count)` | Process a brain entry write. | [src](../../../core/services/memory_write_queue.py#L522) |
| function | `_process_sidecar` | `(payload, retry_count)` | Process a MEMORY.md sidecar: mood capture + graph ingestion. | [src](../../../core/services/memory_write_queue.py#L555) |
| function | `retry_failed` | `(limit=…)` | Reset failed items back to pending for retry. | [src](../../../core/services/memory_write_queue.py#L598) |
| function | `clean_old_done` | `(hours=…)` | Delete 'done' items older than N hours. | [src](../../../core/services/memory_write_queue.py#L622) |

## `core/services/mermaid_render.py`
_Mermaid → PNG bag én defensiv servergrænse._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `MermaidFejl` | `` | — | [src](../../../core/services/mermaid_render.py#L90) |
| method | `MermaidFejl.__init__` | `(self, message, *, retry_after=…)` | — | [src](../../../core/services/mermaid_render.py#L96) |
| class | `MermaidUgyldig` | `` | — | [src](../../../core/services/mermaid_render.py#L101) |
| class | `MermaidOptaget` | `` | — | [src](../../../core/services/mermaid_render.py#L106) |
| class | `MermaidUtilgaengelig` | `` | — | [src](../../../core/services/mermaid_render.py#L112) |
| class | `MermaidTimeout` | `` | — | [src](../../../core/services/mermaid_render.py#L118) |
| class | `MermaidAnnulleret` | `` | — | [src](../../../core/services/mermaid_render.py#L124) |
| function | `find_chrome` | `()` | — | [src](../../../core/services/mermaid_render.py#L130) |
| function | `find_mermaid` | `()` | — | [src](../../../core/services/mermaid_render.py#L137) |
| function | `_asset_hash` | `(path)` | — | [src](../../../core/services/mermaid_render.py#L148) |
| function | `_minimal_env` | `()` | — | [src](../../../core/services/mermaid_render.py#L165) |
| function | `_scope_argv` | `(unit)` | — | [src](../../../core/services/mermaid_render.py#L175) |
| function | `_prlimit_argv` | `(cpu_seconds)` | — | [src](../../../core/services/mermaid_render.py#L188) |
| function | `_bwrap_base_argv` | `()` | — | [src](../../../core/services/mermaid_render.py#L199) |
| function | `_sandbox_probe` | `(*, force=…)` | — | [src](../../../core/services/mermaid_render.py#L229) |
| function | `_sandbox_probe_locked` | `(*, force=…)` | Faktisk isoleret renderprøve — ikke kun /usr/bin/true i bwrap. | [src](../../../core/services/mermaid_render.py#L241) |
| function | `readiness` | `()` | — | [src](../../../core/services/mermaid_render.py#L281) |
| function | `tilgaengelig` | `()` | — | [src](../../../core/services/mermaid_render.py#L303) |
| function | `_json_for_html_script` | `(value)` | — | [src](../../../core/services/mermaid_render.py#L311) |
| function | `_csp_hash` | `(script)` | — | [src](../../../core/services/mermaid_render.py#L320) |
| function | `_side` | `(kilde)` | — | [src](../../../core/services/mermaid_render.py#L325) |
| function | `_svg_side` | `(svg)` | — | [src](../../../core/services/mermaid_render.py#L351) |
| function | `rens_gantt_kolonner` | `(kilde)` | Uescapede koloner i gantt-titler/sektioner/opgavenavne → fuldbredde. | [src](../../../core/services/mermaid_render.py#L401) |
| function | `_utf8_len` | `(value)` | — | [src](../../../core/services/mermaid_render.py#L483) |
| function | `valider_kilde` | `(kilde)` | Rå bytes først, så normalisering; begge under samme loft. | [src](../../../core/services/mermaid_render.py#L490) |
| class | `_SvgValidator` | `` | — | [src](../../../core/services/mermaid_render.py#L522) |
| method | `_SvgValidator.__init__` | `(self)` | — | [src](../../../core/services/mermaid_render.py#L523) |
| method | `_SvgValidator._check` | `(self, tag, attrs)` | — | [src](../../../core/services/mermaid_render.py#L529) |
| method | `_SvgValidator.handle_starttag` | `(self, tag, attrs)` | — | [src](../../../core/services/mermaid_render.py#L553) |
| method | `_SvgValidator.handle_startendtag` | `(self, tag, attrs)` | — | [src](../../../core/services/mermaid_render.py#L564) |
| method | `_SvgValidator.handle_endtag` | `(self, tag)` | — | [src](../../../core/services/mermaid_render.py#L572) |
| method | `_SvgValidator.handle_data` | `(self, data)` | — | [src](../../../core/services/mermaid_render.py#L584) |
| function | `_maal` | `(svg)` | — | [src](../../../core/services/mermaid_render.py#L594) |
| function | `valider_svg` | `(svg)` | — | [src](../../../core/services/mermaid_render.py#L612) |
| function | `valider_png` | `(png)` | — | [src](../../../core/services/mermaid_render.py#L636) |
| function | `_strict_json_object` | `(text)` | — | [src](../../../core/services/mermaid_render.py#L677) |
| function | `_parse_result_dom` | `(dom)` | — | [src](../../../core/services/mermaid_render.py#L692) |
| function | `_emit` | `(kind, payload)` | Metadata-only lifecycle; aldrig kilde/SVG/token/sti/stderr. | [src](../../../core/services/mermaid_render.py#L723) |
| function | `_lock_dir` | `()` | — | [src](../../../core/services/mermaid_render.py#L735) |
| class | `_Permit` | `` | — | [src](../../../core/services/mermaid_render.py#L751) |
| method | `_Permit.__init__` | `(self, fds)` | — | [src](../../../core/services/mermaid_render.py#L752) |
| method | `_Permit.release` | `(self)` | — | [src](../../../core/services/mermaid_render.py#L755) |
| method | `_Permit.__enter__` | `(self)` | — | [src](../../../core/services/mermaid_render.py#L764) |
| method | `_Permit.__exit__` | `(self, *exc)` | — | [src](../../../core/services/mermaid_render.py#L767) |
| function | `_try_lock` | `(path)` | — | [src](../../../core/services/mermaid_render.py#L771) |
| function | `_acquire_permit` | `(principal)` | Host-global fail-fast admission: 2 jobs, 1 pr. principal, kø=0. | [src](../../../core/services/mermaid_render.py#L784) |
| function | `_rate_check` | `(principal, kind, limit)` | — | [src](../../../core/services/mermaid_render.py#L803) |
| function | `_reset_rate_for_tests` | `()` | — | [src](../../../core/services/mermaid_render.py#L821) |
| class | `_StageResult` | `` | — | [src](../../../core/services/mermaid_render.py#L827) |
| function | `_dir_size` | `(path)` | — | [src](../../../core/services/mermaid_render.py#L833) |
| function | `_kill_job` | `(proc, unit)` | TERM hele jobbet, kort grace, derefter KILL; reap altid direkte barn. | [src](../../../core/services/mermaid_render.py#L847) |
| function | `_run_bounded` | `(argv, *, unit, deadline, cancel_event, job_dir, stdout_cap=…, stderr_cap=…)` | — | [src](../../../core/services/mermaid_render.py#L893) |
| function | `_browser_argv` | `(*, chrome, mermaid, job_dir, unit, deadline, stage_args)` | — | [src](../../../core/services/mermaid_render.py#L973) |
| function | `_run_stage` | `(*, html_text, stage_args, deadline, cancel_event, output_name=…, _skip_probe=…)` | — | [src](../../../core/services/mermaid_render.py#L1008) |
| function | `_render_svg_locked` | `(normalized, *, deadline, cancel_event, _skip_probe=…)` | — | [src](../../../core/services/mermaid_render.py#L1049) |
| function | `_rasterise_locked` | `(svg, *, bredde, maks_hoejde, deadline, cancel_event, _skip_probe=…)` | — | [src](../../../core/services/mermaid_render.py#L1066) |
| class | `_CacheEntry` | `` | — | [src](../../../core/services/mermaid_render.py#L1100) |
| class | `_Flight` | `` | — | [src](../../../core/services/mermaid_render.py#L1108) |
| function | `_cache_key` | `(principal, generation, normalized, bredde, maks_hoejde)` | — | [src](../../../core/services/mermaid_render.py#L1123) |
| function | `_cache_get` | `(key)` | — | [src](../../../core/services/mermaid_render.py#L1132) |
| function | `_cache_put` | `(key, entry)` | — | [src](../../../core/services/mermaid_render.py#L1147) |
| function | `_clear_cache_for_tests` | `()` | — | [src](../../../core/services/mermaid_render.py#L1162) |
| function | `_detach_flight` | `(key, flight)` | — | [src](../../../core/services/mermaid_render.py#L1172) |
| function | `render_png` | `(kilde, *, principal, caller, generation=…, bredde=…, maks_hoejde=…, cancel_event=…)` | Én facade for API og tool: auth-principal ind, PNG ud. | [src](../../../core/services/mermaid_render.py#L1179) |
| function | `render` | `(kilde, *, timeout=…)` | Kompatibilitetsvej; samme sandbox/admission/deadline som facaden. | [src](../../../core/services/mermaid_render.py#L1322) |
| function | `rasteriser` | `(svg, *, bredde, maks_hoejde, timeout=…)` | Kompatibilitetsvej; samme sandbox/admission/deadline som facaden. | [src](../../../core/services/mermaid_render.py#L1330) |

## `core/services/message_feedback.py`
_Ros og ris på Jarvis' svar — og hvad de bliver til._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sikr_tabel` | `(conn)` | — | [src](../../../core/services/message_feedback.py#L50) |
| function | `sæt_stemme` | `(*, message_id, session_id=…, user_id=…, vote)` | Gem (eller fjern) en stemme. `vote=''` fortryder. | [src](../../../core/services/message_feedback.py#L114) |
| function | `stemmer_for_session` | `(*, session_id, user_id=…)` | Brugerens stemmer i én samtale: ``{message_id: 'up' | 'down'}``. | [src](../../../core/services/message_feedback.py#L152) |
| function | `sæt_reaktion` | `(*, message_id, session_id, user_id, reaction, expected_revision=…)` | Set, replace or retract one supported reaction on a message. | [src](../../../core/services/message_feedback.py#L186) |
| function | `registrer_jarvis_reaktion` | `(*, message_id, session_id, scope_user_id, reaction)` | Record Jarvis' expressive reaction to an authenticated user's message. | [src](../../../core/services/message_feedback.py#L263) |
| function | `reaktioner_for_session` | `(*, session_id, user_id=…)` | Read the authenticated user's current reactions for one session. | [src](../../../core/services/message_feedback.py#L320) |
| function | `reaction_state_for_session` | `(*, session_id, user_id)` | One snapshot of current human reactions and removal versions for CAS. | [src](../../../core/services/message_feedback.py#L339) |
| function | `jarvis_reaktioner_for_session` | `(*, session_id, user_id)` | Project latest assistant expressions, scoped to existing user messages. | [src](../../../core/services/message_feedback.py#L365) |
| function | `reaktionshistorik_for_session` | `(*, session_id, user_id=…, actor_kind=…)` | Return this user's revision history, including retraction tombstones. | [src](../../../core/services/message_feedback.py#L390) |
| function | `ugennemgåede` | `(limit=…)` | Stemmer der endnu ikke er set på, ældste først. | [src](../../../core/services/message_feedback.py#L418) |
| function | `markér_gennemgået` | `(message_ids)` | — | [src](../../../core/services/message_feedback.py#L438) |
| function | `byg_review_prompt` | `(poster)` | Den tekst Jarvis vågner op til. | [src](../../../core/services/message_feedback.py#L454) |
| function | `tick_feedback_review` | `(now=…)` | Én gang om måneden: giv Jarvis månedens stemmer at tænke over. | [src](../../../core/services/message_feedback.py#L483) |
| function | `_nu` | `()` | — | [src](../../../core/services/message_feedback.py#L537) |
| function | `_nulstil_for_tests` | `()` | — | [src](../../../core/services/message_feedback.py#L541) |
| function | `_sikr_flade_tabel` | `(conn)` | — | [src](../../../core/services/message_feedback.py#L557) |
| function | `sæt_flade_stemme` | `(*, message_id, session_id, surface_id, user_id, vote, revision=…, surface_type=…)` | Gem/fjern en stemme på ÉN flade i en besked. ``vote=''`` fortryder. | [src](../../../core/services/message_feedback.py#L582) |
| function | `flade_stemmer_for_session` | `(*, session_id, user_id)` | ``{message_id: {surface_id: 'up'|'down'}}`` for brugerens egne stemmer. | [src](../../../core/services/message_feedback.py#L634) |
| function | `flade_praeferencer_for_bruger` | `(*, user_id, min_netto=…)` | Read-only, bruger-scopet flade-præference udledt af ``surface_feedback``. | [src](../../../core/services/message_feedback.py#L653) |

