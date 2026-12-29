# `apps.api.jarvis_api` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `apps/api/jarvis_api/__init__.py`

_(no top-level classes or functions)_

## `apps/api/jarvis_api/app.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_runtime_services_enabled` | `()` | — | [src](../../../apps/api/jarvis_api/app.py#L182) |
| function | `wire_root_logging` | `()` | Giv modul-loggere et sted at lande. Uden dette er de ALLE stumme. | [src](../../../apps/api/jarvis_api/app.py#L187) |
| function | `create_app` | `()` | — | [src](../../../apps/api/jarvis_api/app.py#L242) |

## `apps/api/jarvis_api/chat_admission.py`
_Order ordinary chat submissions before they become visible to prompt assembly._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_busy` | `()` | — | [src](../../../apps/api/jarvis_api/chat_admission.py#L24) |
| function | `submission_key` | `(body)` | Detect overlapping copies across devices without retaining the message. | [src](../../../apps/api/jarvis_api/chat_admission.py#L28) |
| function | `admission` | `(session_id, request, ticket)` | Keep admission until the producer is registered, not until SSE disconnects. | [src](../../../apps/api/jarvis_api/chat_admission.py#L35) |

## `apps/api/jarvis_api/mcp_server.py`
_Jarvis MCP server — exposes memory, identity, state, and chat via Streamable HTTP._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `jarvis_memory_read` | `()` | Read Jarvis' cross-session memory (MEMORY.md). | [src](../../../apps/api/jarvis_api/mcp_server.py#L35) |
| function | `jarvis_memory_write` | `(content)` | Overwrite Jarvis' cross-session memory (MEMORY.md). | [src](../../../apps/api/jarvis_api/mcp_server.py#L48) |
| function | `jarvis_chat_sessions` | `(limit=…)` | List Jarvis' chat sessions with metadata. | [src](../../../apps/api/jarvis_api/mcp_server.py#L59) |
| function | `jarvis_chat_history` | `(session_id, limit=…)` | Get messages from a specific Jarvis chat session. | [src](../../../apps/api/jarvis_api/mcp_server.py#L78) |
| function | `jarvis_identity` | `()` | Read Jarvis' identity files (SOUL.md, IDENTITY.md, USER.md). | [src](../../../apps/api/jarvis_api/mcp_server.py#L117) |
| function | `jarvis_cognitive_state` | `()` | Get Jarvis' current cognitive state: inner voice, self-model, retained memory. | [src](../../../apps/api/jarvis_api/mcp_server.py#L133) |
| function | `jarvis_retained_memories` | `(limit=…)` | Get Jarvis' cross-session retained memory records. | [src](../../../apps/api/jarvis_api/mcp_server.py#L149) |
| function | `jarvis_events` | `(limit=…, kind=…)` | Get recent Jarvis eventbus events, optionally filtered by kind prefix. | [src](../../../apps/api/jarvis_api/mcp_server.py#L158) |
| function | `jarvis_chat` | `(message, session_id=…)` | Send a message to Jarvis through his visible run pipeline. | [src](../../../apps/api/jarvis_api/mcp_server.py#L174) |
| function | `resource_memory` | `()` | Jarvis' cross-session memory. | [src](../../../apps/api/jarvis_api/mcp_server.py#L290) |
| function | `resource_identity` | `()` | Jarvis' combined identity files. | [src](../../../apps/api/jarvis_api/mcp_server.py#L298) |
| function | `resource_chat_session` | `(session_id)` | A specific Jarvis chat session with all messages. | [src](../../../apps/api/jarvis_api/mcp_server.py#L313) |
| function | `_mcp_kontekst_id` | `(uid)` | Kørslens rå kontekst-id for principalen (spejler middlewaren; ukendt id bevares). | [src](../../../apps/api/jarvis_api/mcp_server.py#L348) |
| function | `_get_or_create_mcp_session` | `(principal_id)` | Return or create THIS principal's persistent MCP chat session. | [src](../../../apps/api/jarvis_api/mcp_server.py#L361) |
| function | `jarvis_central_status` | `()` | Central-helbred: status (green/yellow/red), uløste flag/incidents, degrading-clusters, | [src](../../../apps/api/jarvis_api/mcp_server.py#L408) |
| function | `jarvis_central_diagnostics` | `()` | Fuld central-diagnostik: uløste incidents (fuld besked), anomalier, root-causes, | [src](../../../apps/api/jarvis_api/mcp_server.py#L434) |
| function | `jarvis_central_timeseries` | `()` | Per-nerve tidsserie MERGET på tværs af processer (runtime+api). Lukker cross-proces- | [src](../../../apps/api/jarvis_api/mcp_server.py#L455) |
| function | `jarvis_central_nerve` | `(nerve)` | Seneste observationer/beslutninger for én central-nerve (fx central_meta, lifecycle, | [src](../../../apps/api/jarvis_api/mcp_server.py#L471) |
| function | `jarvis_central_resolve` | `()` | Luk (resolve) alle uløste central-flag/incidents. Rydder tavlen efter review. | [src](../../../apps/api/jarvis_api/mcp_server.py#L490) |
| function | `jarvis_memory_search` | `(query, limit=…)` | Søg Jarvis' sansninger/hukommelse (sensory memory) semantisk. Sparer at grave manuelt. | [src](../../../apps/api/jarvis_api/mcp_server.py#L509) |
| function | `jarvis_central_command` | `(line)` | FULD central-terminal (write): status/incidents/trace/nerve/toggle/resolve/scan/providers. | [src](../../../apps/api/jarvis_api/mcp_server.py#L523) |
| function | `jarvis_central_shadow` | `()` | M1 skygge-lag: hvad Centralen VILLE gøre (reaktioner fra lærings-forslag) + prædiktioner | [src](../../../apps/api/jarvis_api/mcp_server.py#L538) |
| function | `jarvis_chat_search` | `(query, limit=…)` | Søg Jarvis' chat-historik (samtaler med Bjørn) på tekst. Sparer manuel DB-gravning. | [src](../../../apps/api/jarvis_api/mcp_server.py#L554) |
| function | `_nexus_mandat` | `()` | Nexus-mandatet for DENNE request — eller None (fail-closed). | [src](../../../apps/api/jarvis_api/mcp_server.py#L601) |
| function | `central_discover` | `()` | List the named Central read areas allowed by your active Nexus mandate. | [src](../../../apps/api/jarvis_api/mcp_server.py#L616) |
| function | `central_read` | `(area)` | Read exactly one area returned by `central_discover`. | [src](../../../apps/api/jarvis_api/mcp_server.py#L628) |
| function | `central_message` | `(contribution_kind, summary, idempotency_key, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, correlation_id=…)` | Deliver a message, observation, finding or proposal as external DATA. | [src](../../../apps/api/jarvis_api/mcp_server.py#L640) |
| function | `_nexus_aktor` | `()` | (principal, rolle) for DENNE request — fra det verificerede token. | [src](../../../apps/api/jarvis_api/mcp_server.py#L690) |
| function | `nexus_discover` | `(query=…, domain=…, operation=…)` | Discover what YOUR mandate can actually reach — selectively, never as authorisation. | [src](../../../apps/api/jarvis_api/mcp_server.py#L696) |
| function | `nexus_self` | `()` | Your verified principal, active mandate, capabilities, and what the gateway can reach for you. | [src](../../../apps/api/jarvis_api/mcp_server.py#L731) |
| function | `nexus_read` | `(operation, params=…)` | Read through the closed operation registry. `nexus_discover` lists what you may call. | [src](../../../apps/api/jarvis_api/mcp_server.py#L751) |
| function | `nexus_act` | `(operation, params=…)` | Perform an authorised mutation through the closed operation registry. | [src](../../../apps/api/jarvis_api/mcp_server.py#L770) |
| function | `nexus_inbox_post` | `(message_type, summary, idempotency_key, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, correlation_id=…)` | Send a message to Jarvis' inbox. `idempotency_key` makes a retry safe: the same key is the same message. | [src](../../../apps/api/jarvis_api/mcp_server.py#L786) |
| function | `nexus_events_emit_probe` | `(principal_id=…, correlation_id=…)` | OWNER ONLY. Emit one harmless transport-probe event (nexus.message.created) to an external Nexus principal. | [src](../../../apps/api/jarvis_api/mcp_server.py#L818) |
| function | `nexus_events_redeliver` | `(event_id)` | OWNER ONLY. Deliver an already ACCEPTED event again with the SAME event id and body (a fresh signature timestamp). | [src](../../../apps/api/jarvis_api/mcp_server.py#L840) |
| function | `nexus_events_control` | `(action=…, reason=…)` | OWNER ONLY. Pause or resume Nexus event DELIVERY (`action`: pause | resume | status). | [src](../../../apps/api/jarvis_api/mcp_server.py#L851) |
| function | `nexus_events_status` | `(correlation_id=…, event_id=…)` | OWNER ONLY. Nexus Events observability: outbox counts, dead letters, subscriptions (never secrets), and, given a | [src](../../../apps/api/jarvis_api/mcp_server.py#L866) |
| function | `nexus_observability` | `(correlation_id=…, principal_id=…, limit=…)` | OWNER ONLY (read-only). Full Nexus observability projection from existing stores: participants and connection | [src](../../../apps/api/jarvis_api/mcp_server.py#L882) |
| function | `nexus_inbox_status` | `(message_id)` | What became of one of YOUR messages (processing status and Jarvis' response references). | [src](../../../apps/api/jarvis_api/mcp_server.py#L896) |
| function | `nexus_proposal_submit` | `(title, prompt, rationale=…, room_id=…)` | Indsend et read-only opgaveforslag. Har INGEN operationel virkning før ejerens godkendelse. | [src](../../../apps/api/jarvis_api/mcp_server.py#L904) |
| function | `nexus_proposal_edit` | `(proposal_id, title=…, prompt=…)` | Redigér eget forslag. En ændring efter godkendelse ophæver godkendelsen. | [src](../../../apps/api/jarvis_api/mcp_server.py#L915) |
| function | `nexus_proposals` | `(limit=…)` | List egne forslag med status og payload-hash. Ejeren ser alle. | [src](../../../apps/api/jarvis_api/mcp_server.py#L926) |
| function | `nexus_proposal_read` | `(proposal_id)` | Læs eget forslag. Ejeren ser alle; en ekstern principal kun sine egne. | [src](../../../apps/api/jarvis_api/mcp_server.py#L944) |
| function | `nexus_hand_over` | `(proposal_id, expected_hash=…)` | OWNER: godkend og overdrag et forslag til husets opgaveinfrastruktur. | [src](../../../apps/api/jarvis_api/mcp_server.py#L956) |
| function | `nexus_task_status` | `(proposal_id)` | Læs status, resultat og evidens for DEN opgave et eget forslag blev til. | [src](../../../apps/api/jarvis_api/mcp_server.py#L990) |
| function | `_safe_dict` | `(obj)` | Convert a DB record to a JSON-safe dict. | [src](../../../apps/api/jarvis_api/mcp_server.py#L1006) |
| function | `create_mcp_app` | `()` | Create the ASGI app for mounting in FastAPI. | [src](../../../apps/api/jarvis_api/mcp_server.py#L1020) |
| function | `_principal_fra_request` | `()` | (user_id, rolle) fra den verificerede request. Aldrig fra headers. | [src](../../../apps/api/jarvis_api/mcp_server.py#L1039) |
| function | `_samtale_adgang` | `(session_id)` | Må principalen i DENNE request læse denne samtale? (tilladt, grund). | [src](../../../apps/api/jarvis_api/mcp_server.py#L1052) |
| function | `_afvis` | `(grund)` | Byg den fejl klienten ser. Bruger FastMCP's egen type når den findes. | [src](../../../apps/api/jarvis_api/mcp_server.py#L1066) |
| function | `_publicer_afvisning` | `(slags, maal, grund, stage=…)` | Registrér en AFVIST handling i audit — den skal bære aktøren. | [src](../../../apps/api/jarvis_api/mcp_server.py#L1076) |
| class | `CapabilityGate` | `` | Fail-closed autorisation pr. værktøj og resource. | [src](../../../apps/api/jarvis_api/mcp_server.py#L1112) |
| method | `CapabilityGate.on_list_tools` | `(self, context, call_next)` | — | [src](../../../apps/api/jarvis_api/mcp_server.py#L1125) |
| method | `CapabilityGate.on_list_resources` | `(self, context, call_next)` | — | [src](../../../apps/api/jarvis_api/mcp_server.py#L1132) |
| method | `CapabilityGate.on_list_resource_templates` | `(self, context, call_next)` | — | [src](../../../apps/api/jarvis_api/mcp_server.py#L1139) |
| method | `CapabilityGate._aktor` | `(uid, rolle, navn, slags, tilstand)` | Aktøren ved eventets FØDSEL — fastholdt før asynkron persistens. | [src](../../../apps/api/jarvis_api/mcp_server.py#L1148) |
| method | `CapabilityGate.on_call_tool` | `(self, context, call_next)` | — | [src](../../../apps/api/jarvis_api/mcp_server.py#L1173) |
| method | `CapabilityGate.on_read_resource` | `(self, context, call_next)` | — | [src](../../../apps/api/jarvis_api/mcp_server.py#L1193) |

## `apps/api/jarvis_api/mcp_slash_rewrite.py`
_Rewrite the bare `/mcp` path to `/mcp/` before routing._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `McpSlashRewrite` | `` | ASGI middleware: ``/mcp`` becomes ``/mcp/``; nothing else is touched. | [src](../../../apps/api/jarvis_api/mcp_slash_rewrite.py#L23) |
| method | `McpSlashRewrite.__init__` | `(self, app)` | — | [src](../../../apps/api/jarvis_api/mcp_slash_rewrite.py#L26) |
| method | `McpSlashRewrite.__call__` | `(self, scope, receive, send)` | — | [src](../../../apps/api/jarvis_api/mcp_slash_rewrite.py#L29) |

## `apps/api/jarvis_api/nexus_request_metadata.py`
_Non-secret credential lifetime metadata from the verified request only._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `verified_token_metadata` | `(claims)` | Project already verified claims; never retain the bearer, jti or signing data. | [src](../../../apps/api/jarvis_api/nexus_request_metadata.py#L8) |
| function | `current_token_metadata` | `(principal)` | Bind metadata to the same verified principal used by the Nexus mandate. | [src](../../../apps/api/jarvis_api/nexus_request_metadata.py#L28) |

## `apps/api/jarvis_api/nexus_surface.py`
_The narrow Nexus surface: the ONLY thing the private tunnel is pointed at._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ExternalPrincipalOnly` | `` | Refuse (403) every request whose verified principal is not a registered, active external Nexus principal. | [src](../../../apps/api/jarvis_api/nexus_surface.py#L43) |
| method | `ExternalPrincipalOnly.__init__` | `(self, app)` | — | [src](../../../apps/api/jarvis_api/nexus_surface.py#L46) |
| method | `ExternalPrincipalOnly.__getattr__` | `(self, name)` | — | [src](../../../apps/api/jarvis_api/nexus_surface.py#L49) |
| method | `ExternalPrincipalOnly.__call__` | `(self, scope, receive, send)` | — | [src](../../../apps/api/jarvis_api/nexus_surface.py#L52) |
| method | `ExternalPrincipalOnly._is_internal_jit` | `(scope, uid)` | Does this request carry a server-minted, short-lived JIT token for *uid*? | [src](../../../apps/api/jarvis_api/nexus_surface.py#L77) |
| method | `ExternalPrincipalOnly._audit` | `(uid, role)` | — | [src](../../../apps/api/jarvis_api/nexus_surface.py#L102) |
| function | `build_nexus_mcp` | `()` | A FastMCP instance holding only the Nexus tools an external principal may call. | [src](../../../apps/api/jarvis_api/nexus_surface.py#L115) |
| function | `create_nexus_app` | `(*, discover=…)` | The ASGI app to mount: guard -> events layer -> the Nexus-only FastMCP app. ``.lifespan`` is the inner app's. | [src](../../../apps/api/jarvis_api/nexus_surface.py#L126) |

## `apps/api/jarvis_api/process_identity.py`
_Procesidentitet: hvilken commit blev koden i DENNE proces startet paa._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `read_head_sha` | `(repo=…)` | — | [src](../../../apps/api/jarvis_api/process_identity.py#L17) |

## `apps/api/jarvis_api/sse_v2_events.py`
_SSE v2 event-dataclasses — Anthropic-style streaming protocol._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sse_format` | `(event_name, data)` | SSE-format: event + data + blank line. | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L28) |
| class | `MessageStart` | `` | Markerer starten på et nyt assistant-svar. | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L34) |
| method | `MessageStart.to_sse_line` | `(self)` | Returnér message_start SSE-blokken med run-metadata og nul-usage. | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L47) |
| class | `ContentBlockStart` | `` | Markerer start på en content-block (text, thinking, eller tool_use). | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L64) |
| method | `ContentBlockStart.to_sse_line` | `(self)` | Returnér content_block_start SSE-blokken; content_block afhænger af block_type. | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L87) |
| class | `ContentBlockDelta` | `` | Inkrementelt indhold til en aktiv content-block. | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L121) |
| method | `ContentBlockDelta.to_sse_line` | `(self)` | Returnér content_block_delta SSE-blokken; delta-feltet afhænger af delta_type. | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L133) |
| class | `ContentBlockStop` | `` | Markerer at en bestemt content-block er færdig. | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L150) |
| method | `ContentBlockStop.to_sse_line` | `(self)` | Returnér content_block_stop SSE-blokken for den angivne block-index. | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L158) |
| class | `MessageDelta` | `` | Opdaterer message-level metadata mod slutningen. | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L167) |
| method | `MessageDelta.to_sse_line` | `(self)` | Returnér message_delta SSE-blokken med stop_reason og final usage-tal. | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L184) |
| class | `MessageStop` | `` | Sidste event — assistant-svaret er færdigt. | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L203) |
| method | `MessageStop.to_sse_line` | `(self)` | Returnér den afsluttende message_stop SSE-blok. | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L206) |
| class | `Ping` | `` | Keepalive event hver ~5s under streaming. | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L212) |
| method | `Ping.to_sse_line` | `(self)` | Returnér ping keepalive SSE-blokken. | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L219) |
| class | `SystemEvent` | `` | Jarvis-specifik extension der ikke passer i Anthropic-skema. | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L225) |
| method | `SystemEvent.to_sse_line` | `(self)` | Returnér system_event SSE-blokken med kind og payload. | [src](../../../apps/api/jarvis_api/sse_v2_events.py#L255) |

## `apps/api/jarvis_api/ui_static.py`
_Select the shared Desk web build and serve its static files with safe caching._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ui_build_dir` | `(repo_root)` | — | [src](../../../apps/api/jarvis_api/ui_static.py#L11) |
| function | `_med_csp_meta` | `(html)` | Web-widgetporten (widgetBridgeGate) kan ikke laese HTTP-headere — den | [src](../../../apps/api/jarvis_api/ui_static.py#L25) |
| class | `DeskUiFiles` | `` | — | [src](../../../apps/api/jarvis_api/ui_static.py#L37) |
| method | `DeskUiFiles.__init__` | `(self, *args, **kwargs)` | — | [src](../../../apps/api/jarvis_api/ui_static.py#L38) |
| method | `DeskUiFiles.get_response` | `(self, path, scope)` | — | [src](../../../apps/api/jarvis_api/ui_static.py#L46) |

