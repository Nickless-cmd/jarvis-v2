# `apps.api.jarvis_api.routes.01` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `apps/api/jarvis_api/routes/__init__.py`

_(no top-level classes or functions)_

## `apps/api/jarvis_api/routes/account.py`
_Self-profile-route for cowork command center (spec §4.1 Account)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_account_profile` | `(user_id, *, get_user, get_tier, is_google_linked=…, get_identity_role=…, get_identity_name=…)` | Ren projektion — testbar uden HTTP. Owner (uid='') har ingen række. | [src](../../../apps/api/jarvis_api/routes/account.py#L22) |
| function | `_identity_name` | `(user_id)` | Visningsnavn fra users.json — None hvis ukendt. | [src](../../../apps/api/jarvis_api/routes/account.py#L69) |
| function | `_identity_role` | `(user_id)` | Rolle fra users.json (samme opslag som whoami) — None hvis ukendt. | [src](../../../apps/api/jarvis_api/routes/account.py#L79) |
| function | `account_me` | `()` | Self-scope profil-projektion for den aktuelle bruger (owner → uid=''). | [src](../../../apps/api/jarvis_api/routes/account.py#L90) |
| function | `build_quota_overview` | `(user_id, *, check_quota)` | Self-scope kvote-overblik: tier + forbrug pr. type. Ren — testbar uden HTTP. | [src](../../../apps/api/jarvis_api/routes/account.py#L111) |
| function | `account_set_language` | `(payload=…)` | Self-scope sprogvalg. Owner (uid='') har ingen bruger-række → ingen DB-skrivning | [src](../../../apps/api/jarvis_api/routes/account.py#L136) |
| function | `_summarize_dir` | `(path)` | (antal filer, samlede bytes) under path. Manglende mappe → (0, 0). | [src](../../../apps/api/jarvis_api/routes/account.py#L149) |
| function | `build_workspace_overview` | `(user_id, *, ws_dir, should_encrypt, is_trusted)` | Self-scope workspace-overblik: fil-antal, disk-forbrug, kryptering, trust. | [src](../../../apps/api/jarvis_api/routes/account.py#L167) |
| function | `account_workspace` | `()` | Self-scope workspace-overblik for den aktuelle bruger: fil-antal, disk- | [src](../../../apps/api/jarvis_api/routes/account.py#L187) |
| function | `build_memory_overview` | `(user_id, *, ws_dir, read_text, recent_sensory, brain_count)` | Self-scope memory-overblik: MEMORY.md + USER.md (afkortet) + seneste | [src](../../../apps/api/jarvis_api/routes/account.py#L204) |
| function | `account_memory` | `()` | Self-scope memory-overblik for den aktuelle bruger: MEMORY.md + USER.md | [src](../../../apps/api/jarvis_api/routes/account.py#L246) |
| function | `account_memory_suppress` | `(body=…)` | «Don't mention this again» — undertryk et emne for den aktuelle bruger. | [src](../../../apps/api/jarvis_api/routes/account.py#L269) |
| function | `account_memory_unsuppress` | `(suppression_id)` | Ophaeve en undertrykkelse. Raekken bevares med `lifted_at` sat. | [src](../../../apps/api/jarvis_api/routes/account.py#L287) |
| function | `account_memory_search` | `(q=…)` | Søg i sanse-hukommelsen efter query-strengen `q` (max 20 hits). Tom query | [src](../../../apps/api/jarvis_api/routes/account.py#L300) |
| function | `_current_role` | `(user_id)` | — | [src](../../../apps/api/jarvis_api/routes/account.py#L311) |
| function | `build_permissions_overview` | `(role, *, allowed_tools)` | Tool-adgangs-matrix pr. mode for en rolle. Owner → 'all' (sentinel er ikke | [src](../../../apps/api/jarvis_api/routes/account.py#L322) |
| function | `account_permissions` | `()` | Tool-adgangs-matrix pr. mode for den aktuelle brugers rolle, plus | [src](../../../apps/api/jarvis_api/routes/account.py#L343) |
| function | `account_set_computer_use` | `(payload=…)` | Slå computer-use til/fra for den aktuelle bruger. Body: {enabled: bool}. | [src](../../../apps/api/jarvis_api/routes/account.py#L357) |
| function | `build_jarvis_overview` | `(*, lane_targets)` | Model pr. lane (§4.2). Read-only projektion af provider-router-targets. | [src](../../../apps/api/jarvis_api/routes/account.py#L367) |
| function | `account_jarvis` | `()` | Owner-only: model pr. lane + visible-lane-valgmuligheder (§4.2). Ikke-owner | [src](../../../apps/api/jarvis_api/routes/account.py#L383) |
| function | `account_set_visible_model` | `(payload=…)` | Owner-only: vælg provider/model for visible-lane. Body: {provider, model}. | [src](../../../apps/api/jarvis_api/routes/account.py#L407) |
| function | `build_apps_overview` | `(*, available, get_status)` | Connectede apps (§4.5) = plugin-registry filtreret til kind='connector'. | [src](../../../apps/api/jarvis_api/routes/account.py#L432) |
| function | `account_apps` | `()` | Connectede apps (§4.5): plugin-registry filtreret til kind='connector' | [src](../../../apps/api/jarvis_api/routes/account.py#L455) |
| function | `account_mcp` | `()` | List registrerede MCP-servere. Returnerer {"servers": [...]}. | [src](../../../apps/api/jarvis_api/routes/account.py#L467) |
| function | `account_mcp_catalog` | `()` | List kuraterede MCP-servere og markér dem der allerede er registreret. | [src](../../../apps/api/jarvis_api/routes/account.py#L475) |
| function | `account_mcp_catalog_install` | `(catalog_id)` | Owner-only: installer en kurateret server gennem det eksisterende registry. | [src](../../../apps/api/jarvis_api/routes/account.py#L485) |
| function | `account_mcp_add` | `(payload=…)` | Owner-only: tilføj en MCP-server. Body: {name, url}. Ikke-owner → 403. | [src](../../../apps/api/jarvis_api/routes/account.py#L511) |
| function | `account_mcp_remove` | `(server_id)` | Owner-only: fjern MCP-serveren med `server_id`. Ikke-owner → 403. | [src](../../../apps/api/jarvis_api/routes/account.py#L525) |
| function | `account_mcp_trust` | `()` | Hvilke servere er GODKENDT, og hvad er de pinnet til? | [src](../../../apps/api/jarvis_api/routes/account.py#L537) |
| function | `account_mcp_allow` | `(server_name)` | Owner-only: godkend en MCP-server til at koere paa Bjoerns vegne. | [src](../../../apps/api/jarvis_api/routes/account.py#L549) |
| function | `account_mcp_revoke` | `(server_name)` | Owner-only: tilbagekald godkendelsen OG drop pinnen. | [src](../../../apps/api/jarvis_api/routes/account.py#L564) |
| function | `account_mcp_app_call` | `(server_name, payload=…)` | MCP App -> dens egen godkendte server. | [src](../../../apps/api/jarvis_api/routes/account.py#L578) |
| function | `account_mcp_app_resource` | `(server_name, payload=…)` | MCP App -> `resources/read` på dens egen godkendte server. | [src](../../../apps/api/jarvis_api/routes/account.py#L604) |
| function | `account_quota` | `()` | Self-scope kvote-overblik for den aktuelle bruger: tier + forbrug pr. type | [src](../../../apps/api/jarvis_api/routes/account.py#L618) |
| function | `build_data_export` | `(user_id, *, get_user, get_tier)` | GDPR-dataportabilitet (Art. 20): saml brugerens EGNE data i ét bundt. | [src](../../../apps/api/jarvis_api/routes/account.py#L626) |
| function | `account_export` | `()` | Hent ALLE dine egne data som JSON (GDPR-portabilitet). Self-scoped. | [src](../../../apps/api/jarvis_api/routes/account.py#L680) |
| function | `build_export_zip` | `(bundle, *, now=…)` | Pak eksport-bundtet som et ZIP-arkiv i hukommelsen. | [src](../../../apps/api/jarvis_api/routes/account.py#L728) |
| function | `account_export_zip` | `()` | Samme bundt som /export, pakket som ZIP og streamet. Self-scoped. | [src](../../../apps/api/jarvis_api/routes/account.py#L755) |
| function | `account_erase` | `(payload=…)` | GDPR Art. 17: slet dine EGNE data. Self-scoped + email-bekræftelse påkrævet. | [src](../../../apps/api/jarvis_api/routes/account.py#L780) |
| function | `account_data_overview` | `()` | Hvad har vi om dig, lag for lag. Rene tal — intet indhold. | [src](../../../apps/api/jarvis_api/routes/account.py#L846) |
| function | `account_delete_layer` | `(layer)` | Slet ét lag: sessions | senses | brain | identity — eller `all`. | [src](../../../apps/api/jarvis_api/routes/account.py#L859) |

## `apps/api/jarvis_api/routes/agent_approvals.py`
_Agent-approvals: list og afgoer (agent-contract-v1 F4c, spec 8.2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DecisionRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/agent_approvals.py#L36) |
| function | `_bruger` | `()` | — | [src](../../../apps/api/jarvis_api/routes/agent_approvals.py#L46) |
| function | `list_approvals` | `(status=…, session=…)` | Brugerens egne approvals med sikker visning og digest (aldrig raa argumenter). | [src](../../../apps/api/jarvis_api/routes/agent_approvals.py#L55) |
| function | `approval_state` | `()` | Maskineriets tilstand bag godkendelserne — de otte lag der ellers er usynlige. | [src](../../../apps/api/jarvis_api/routes/agent_approvals.py#L66) |
| function | `decide` | `(approval_id, body)` | — | [src](../../../apps/api/jarvis_api/routes/agent_approvals.py#L82) |

## `apps/api/jarvis_api/routes/agent_contract_view.py`
_Desks laese- og styrings-API til agentkontrakten (agent-contract-v1 G, spec 10)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `MessageBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L28) |
| class | `FollowupBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L32) |
| class | `StopBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L37) |
| class | `DispatchBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L41) |
| function | `_bruger` | `()` | — | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L58) |
| function | `_ok` | `(out)` | — | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L66) |
| function | `dispatch_for_authenticated_session` | `(body)` | One API admission path. The requested session must already belong to the caller. | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L72) |
| function | `dispatch` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L89) |
| function | `overview` | `(scope=…, session=…)` | Liste + taellere (aktive og opmaerksomhed er adskilte tal). ``scope=all`` giver hele agenttraeet. | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L94) |
| function | `agent` | `(agent_id)` | — | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L103) |
| function | `artifact` | `(agent_id, run_id, name, offset=…, limit=…, session=…)` | — | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L113) |
| function | `message` | `(agent_id, body)` | — | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L125) |
| function | `followup` | `(agent_id, body)` | — | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L131) |
| function | `stop` | `(agent_id, body=…)` | — | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L138) |
| function | `close` | `(agent_id)` | — | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L144) |
| function | `feed` | `()` | Kort til notifikationsfeedet (een reference pr. assignment + een pr. ventende approval). | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L150) |
| function | `read` | `(ref_kind, ref_id)` | — | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L157) |
| function | `acknowledge` | `(assignment_id)` | — | [src](../../../apps/api/jarvis_api/routes/agent_contract_view.py#L166) |

## `apps/api/jarvis_api/routes/agent_pool.py`
_Agent-puljen — let liste, opsummering og seneste arbejde. Owner-only._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/agent_pool.py#L18) |
| function | `liste` | `(status=…, rolle=…, soeg=…, limit=…, offset=…)` | Agenterne med koerselstal. `status=aktive` daekker alle seks i-gang-statusser. | [src](../../../apps/api/jarvis_api/routes/agent_pool.py#L24) |
| function | `opsummering` | `(timer=…)` | Hvor mange, hvilke roller, hvad de kostede, og hvor graenserne gaar. | [src](../../../apps/api/jarvis_api/routes/agent_pool.py#L34) |
| function | `arbejde` | `(limit=…)` | De nyeste koersler paa tvaers af agenter. | [src](../../../apps/api/jarvis_api/routes/agent_pool.py#L42) |

## `apps/api/jarvis_api/routes/agent_pool_control.py`
_Agent-puljen — STYRING fra Desk/PWA: start, interrupt, luk, follow-up. Owner-only._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_rute_udbydere` | `()` | De udbydere politikken faktisk kender: CLI-standarderne plus ejer-only-udbyderne. | [src](../../../apps/api/jarvis_api/routes/agent_pool_control.py#L20) |
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/agent_pool_control.py#L39) |
| function | `_owner_id` | `()` | Den autentificerede ejer. Uden token (lokal enkeltbruger) er det platformens ejer. | [src](../../../apps/api/jarvis_api/routes/agent_pool_control.py#L44) |
| function | `_svc` | `()` | — | [src](../../../apps/api/jarvis_api/routes/agent_pool_control.py#L60) |
| function | `_svar` | `(out)` | Servicens fejl bliver til en HTTP-fejl med dens egen årsag — ikke en tavs 200. | [src](../../../apps/api/jarvis_api/routes/agent_pool_control.py#L65) |
| class | `StartAgent` | `` | — | [src](../../../apps/api/jarvis_api/routes/agent_pool_control.py#L74) |
| class | `FollowUp` | `` | — | [src](../../../apps/api/jarvis_api/routes/agent_pool_control.py#L82) |
| class | `Afbryd` | `` | — | [src](../../../apps/api/jarvis_api/routes/agent_pool_control.py#L87) |
| function | `validér_route_syntaks` | `(route)` | Kun formen (provider/model). Om ruten er TILLADT afgør agent_model_policy. | [src](../../../apps/api/jarvis_api/routes/agent_pool_control.py#L91) |
| function | `routes` | `()` | Ruter UI'et kan tilbyde — hver enkelt EFTERPRØVET mod politikken. | [src](../../../apps/api/jarvis_api/routes/agent_pool_control.py#L107) |
| function | `start` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/agent_pool_control.py#L142) |
| function | `afbryd` | `(agent_id, body=…)` | — | [src](../../../apps/api/jarvis_api/routes/agent_pool_control.py#L158) |
| function | `luk` | `(agent_id)` | — | [src](../../../apps/api/jarvis_api/routes/agent_pool_control.py#L166) |
| function | `opfoelgning` | `(agent_id, body)` | — | [src](../../../apps/api/jarvis_api/routes/agent_pool_control.py#L174) |

## `apps/api/jarvis_api/routes/agentic_guards.py`
_MC endpoint for agentic-loop guard observability._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_count_kind_since` | `(kind, since_iso)` | — | [src](../../../apps/api/jarvis_api/routes/agentic_guards.py#L16) |
| function | `_recent_kind` | `(kind, since_iso, limit=…)` | Recent fires of a specific event kind (newest first). | [src](../../../apps/api/jarvis_api/routes/agentic_guards.py#L25) |
| function | `get_state` | `()` | Counters for agentic-loop guard fires across recent windows. | [src](../../../apps/api/jarvis_api/routes/agentic_guards.py#L51) |

## `apps/api/jarvis_api/routes/anthropic_compat.py`
_Anthropic Messages API compatible endpoint._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_error_response` | `(*, status, type_, message)` | — | [src](../../../apps/api/jarvis_api/routes/anthropic_compat.py#L43) |
| function | `_resolve_workspace_dir` | `(workspace_name)` | — | [src](../../../apps/api/jarvis_api/routes/anthropic_compat.py#L50) |
| function | `_resolve_backend_model` | `(requested)` | Pick the Ollama model to use. 'jarvis' or empty → visible-lane default. | [src](../../../apps/api/jarvis_api/routes/anthropic_compat.py#L54) |
| function | `_ollama_chat_non_stream` | `(payload)` | Call Ollama /api/chat with stream=False; return the single response dict. | [src](../../../apps/api/jarvis_api/routes/anthropic_compat.py#L64) |
| function | `_ollama_chat_stream` | `(payload)` | Call Ollama /api/chat with stream=True; yield chunks. | [src](../../../apps/api/jarvis_api/routes/anthropic_compat.py#L77) |
| function | `_book_usage` | `(*, backend_model, response)` | Bogfør Ollamas token-forbrug i ``costs``-ledgeren. | [src](../../../apps/api/jarvis_api/routes/anthropic_compat.py#L97) |
| function | `_tap_usage` | `(chunks, *, backend_model)` | Videresend Ollama-chunks uændret, men bogfør forbruget fra ``done``-chunket. | [src](../../../apps/api/jarvis_api/routes/anthropic_compat.py#L136) |
| function | `list_models` | `()` | — | [src](../../../apps/api/jarvis_api/routes/anthropic_compat.py#L156) |
| function | `messages` | `(request)` | — | [src](../../../apps/api/jarvis_api/routes/anthropic_compat.py#L171) |
| function | `_stream_response` | `(*, payload, message_id, model, backend_model)` | Drive the AnthropicSSEEmitter from Ollama stream chunks. | [src](../../../apps/api/jarvis_api/routes/anthropic_compat.py#L263) |

## `apps/api/jarvis_api/routes/app_release.py`
_App-release-vagt — push i stedet for poll._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_state_fil` | `()` | — | [src](../../../apps/api/jarvis_api/routes/app_release.py#L71) |
| function | `_laes_sidste_tag` | `()` | — | [src](../../../apps/api/jarvis_api/routes/app_release.py#L76) |
| function | `_skriv_sidste_tag` | `(tag)` | — | [src](../../../apps/api/jarvis_api/routes/app_release.py#L85) |
| function | `_laes_state` | `()` | — | [src](../../../apps/api/jarvis_api/routes/app_release.py#L89) |
| function | `_skriv_state` | `(data)` | — | [src](../../../apps/api/jarvis_api/routes/app_release.py#L97) |
| function | `_parse_atom` | `(tekst)` | Nyeste desk-release ud af atom-feedet. None hvis feedet er tomt/ukendt. | [src](../../../apps/api/jarvis_api/routes/app_release.py#L110) |
| function | `hent_seneste` | `()` | Sidste desk-release fra GitHub. Blokerende — kaldes i en traad. | [src](../../../apps/api/jarvis_api/routes/app_release.py#L130) |
| function | `_ci_status_fra_jobs` | `(jobs, *, workflow_url)` | Omsaet GitHub-jobbenes sandhed til den lille kontrakt Desk viser. | [src](../../../apps/api/jarvis_api/routes/app_release.py#L149) |
| function | `hent_seneste_ci` | `()` | Seneste tag-startede Desk-workflow inklusive jobfremdrift. | [src](../../../apps/api/jarvis_api/routes/app_release.py#L184) |
| function | `seneste_cached` | `(*, tving=…)` | Seneste release med kort cache, saa /latest ikke rammer GitHub pr. kald. | [src](../../../apps/api/jarvis_api/routes/app_release.py#L216) |
| function | `app_release_latest` | `()` | Nyeste desk-release. Auth haandteres af middlewaren, som for alle ruter. | [src](../../../apps/api/jarvis_api/routes/app_release.py#L232) |
| function | `_release_titel` | `(data)` | — | [src](../../../apps/api/jarvis_api/routes/app_release.py#L243) |
| function | `_opret_build` | `(data)` | — | [src](../../../apps/api/jarvis_api/routes/app_release.py#L252) |
| function | `_opdater_build` | `(data)` | — | [src](../../../apps/api/jarvis_api/routes/app_release.py#L265) |
| function | `_udsend` | `(data)` | Laeg release-eventet paa bussen. /ws sender det videre til klienterne. | [src](../../../apps/api/jarvis_api/routes/app_release.py#L278) |
| function | `_vagt_loop` | `()` | Foerste gennemloeb saetter baseline. Derefter udsender vi KUN ved aendring. | [src](../../../apps/api/jarvis_api/routes/app_release.py#L309) |
| function | `start_release_vagt` | `()` | Idempotent — gentagne kald (fx flere workers i samme proces) goer intet. | [src](../../../apps/api/jarvis_api/routes/app_release.py#L410) |
| function | `stop_release_vagt` | `()` | — | [src](../../../apps/api/jarvis_api/routes/app_release.py#L423) |

## `apps/api/jarvis_api/routes/attachments.py`
_Attachment upload and serve endpoints._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_image_count_on_disk` | `(session_id)` | Antal billeder der FAKTISK ligger i sessionens upload-mappe. | [src](../../../apps/api/jarvis_api/routes/attachments.py#L41) |
| class | `AttachmentMeta` | `` | — | [src](../../../apps/api/jarvis_api/routes/attachments.py#L65) |
| function | `get_attachment` | `(attachment_id)` | Look up attachment metadata by ID (used by chat route for context injection). | [src](../../../apps/api/jarvis_api/routes/attachments.py#L74) |
| function | `get_attachment_meta_dicts` | `(attachment_ids)` | Metadata som dicts, i den rækkefølge de blev vedhæftet. | [src](../../../apps/api/jarvis_api/routes/attachments.py#L102) |
| function | `apply_attachment_context` | `(message, attachment_ids)` | Prepend en attachment-direktiv-blok til beskeden, så Jarvis ved HVORDAN han | [src](../../../apps/api/jarvis_api/routes/attachments.py#L123) |
| function | `_is_executable_like` | `(mime, filename)` | Er filen af en type hvor en manglende scanning bør blokere? | [src](../../../apps/api/jarvis_api/routes/attachments.py#L188) |
| function | `upload_attachment` | `(file, session_id=…)` | Upload a file and return its attachment_id. | [src](../../../apps/api/jarvis_api/routes/attachments.py#L196) |
| function | `list_images` | `(limit=…, session_id=…)` | Galleri-liste (#6): billed-attachments, user-scopet. | [src](../../../apps/api/jarvis_api/routes/attachments.py#L362) |
| function | `serve_media_from_db` | `(attachment_id)` | Samme fil, medie-agnostisk navn — til video og alt andet Jarvis laver. | [src](../../../apps/api/jarvis_api/routes/attachments.py#L377) |
| function | `serve_image_from_db` | `(attachment_id)` | Serve et billede fra DB'ens local_path (virker for historiske billeder | [src](../../../apps/api/jarvis_api/routes/attachments.py#L390) |
| function | `serve_attachment` | `(attachment_id, session_id=…)` | Serve an uploaded file for browser display. | [src](../../../apps/api/jarvis_api/routes/attachments.py#L415) |

## `apps/api/jarvis_api/routes/auth.py`
_Auth-routes (spec 2026-06-15 §5): register / verify-email / login._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RegisterReq` | `` | — | [src](../../../apps/api/jarvis_api/routes/auth.py#L18) |
| class | `LoginReq` | `` | — | [src](../../../apps/api/jarvis_api/routes/auth.py#L24) |
| function | `_base_url` | `(request)` | — | [src](../../../apps/api/jarvis_api/routes/auth.py#L29) |
| function | `_kraev_ejer` | `()` | Selvregistrering er LUKKET for offentligheden (22/10-2026). | [src](../../../apps/api/jarvis_api/routes/auth.py#L33) |
| function | `register` | `(req, request)` | — | [src](../../../apps/api/jarvis_api/routes/auth.py#L72) |
| function | `verify_email` | `(token=…)` | — | [src](../../../apps/api/jarvis_api/routes/auth.py#L87) |
| function | `login` | `(req)` | — | [src](../../../apps/api/jarvis_api/routes/auth.py#L97) |
| function | `google_login_start` | `(app_id=…)` | Returnér Google authorize-URL + nonce. Appen åbner URL'en i browseren og | [src](../../../apps/api/jarvis_api/routes/auth.py#L115) |
| function | `google_login_result` | `(nonce=…)` | Engangs-hent af login-resultatet. {status: pending|ok|error}. | [src](../../../apps/api/jarvis_api/routes/auth.py#L128) |
| function | `google_link_start` | `()` | Start Google-linking for den INDLOGGEDE bruger (migration: knyt Gmail til | [src](../../../apps/api/jarvis_api/routes/auth.py#L138) |
| class | `PairCreateReq` | `` | — | [src](../../../apps/api/jarvis_api/routes/auth.py#L156) |
| function | `pair_create` | `(req=…)` | Opret en kort-levende pairing-kode for den INDLOGGEDE bruger. Desktop viser | [src](../../../apps/api/jarvis_api/routes/auth.py#L161) |
| class | `PairRedeemReq` | `` | — | [src](../../../apps/api/jarvis_api/routes/auth.py#L184) |
| function | `pair_redeem` | `(req)` | Indløs en pairing-kode → friskt Jarvis-token. PUBLIC (mobilen har intet token endnu). | [src](../../../apps/api/jarvis_api/routes/auth.py#L192) |
| function | `pair_status` | `(code=…)` | Status på en pairing-kode (desktop poller): redeemed=mobil tilsluttet, | [src](../../../apps/api/jarvis_api/routes/auth.py#L202) |

## `apps/api/jarvis_api/routes/auth_enheder.py`
_Enheder — list, fjern, registrér denne computer, og tænd/sluk reglen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_bruger` | `()` | — | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L24) |
| function | `_totp` | `(uid, kode)` | — | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L32) |
| function | `_app_id_for_registrering` | `(fra_kroppen)` | Desk-installationens id — fra tokenets claim, ellers fra kroppen. | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L40) |
| function | `_denne` | `()` | Er klienten der spørger, selv en tilføjet enhed? | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L71) |
| function | `enheder` | `()` | Mine enheder, om reglen er tændt, og om DENNE klient er tilføjet. | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L87) |
| function | `fjern_enhed` | `(enheds_id)` | Fjern én af mine enheder. En telefon mister al adgang med det samme. | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L95) |
| function | `_token_med_app_id` | `(uid, app_id)` | Udsted et friskt token der BAERER `app_id` — og giv det til klienten. | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L103) |
| class | `TotpReq` | `` | — | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L158) |
| class | `BrowserAnmodningReq` | `` | — | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L166) |
| class | `BrowserBeslutningReq` | `` | — | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L171) |
| function | `_kraev_betroet_desk` | `(uid)` | — | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L175) |
| function | `anmod_om_browser` | `(req)` | Browseren beder om Code Mode; en betroet Desk skal afgøre anmodningen. | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L189) |
| function | `browser_anmodning_status` | `(request_id)` | Browserens poll; et godkendt svar bærer et nyt browser-bundet token. | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L204) |
| function | `browser_anmodninger` | `()` | Pending browser-anmodninger, kun synlige fra en betroet Desk. | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L218) |
| function | `afgoer_browser` | `(request_id, req)` | Desk-godkendelse erstatter TOTP for denne konkrete browser-challenge. | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L228) |
| function | `registrer_denne_computer` | `(req)` | Tilføj den desk-installation der spørger (dens app_id) — med totrinskode. | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L241) |
| class | `KravReq` | `` | — | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L256) |
| function | `saet_enheds_krav` | `(req)` | Tænd/sluk reglen «code mode kræver en tilføjet enhed». Kun ejeren. | [src](../../../apps/api/jarvis_api/routes/auth_enheder.py#L265) |

## `apps/api/jarvis_api/routes/billing.py`
_Billing / Stripe-integration (spec §21.6) — SKELET._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_stripe_key` | `()` | Stripe secret fra runtime.json (aldrig hardcoded, §Secrets-håndtering). | [src](../../../apps/api/jarvis_api/routes/billing.py#L24) |
| function | `_configured` | `()` | — | [src](../../../apps/api/jarvis_api/routes/billing.py#L36) |
| class | `_CheckoutPayload` | `` | — | [src](../../../apps/api/jarvis_api/routes/billing.py#L40) |
| function | `billing_status` | `()` | Er billing konfigureret? (UI bruger det til at vise/skjule opgraderings-knap.) | [src](../../../apps/api/jarvis_api/routes/billing.py#L46) |
| function | `create_checkout` | `(payload)` | Opret en Stripe Checkout-session for tier-opgradering (§21.6). | [src](../../../apps/api/jarvis_api/routes/billing.py#L52) |
| function | `stripe_webhook` | `(request)` | Stripe webhook (§21.6). Verificér signatur, grant kvote/tier ved succes. | [src](../../../apps/api/jarvis_api/routes/billing.py#L64) |

## `apps/api/jarvis_api/routes/browser_stream.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `browser_stream` | `(ws)` | Jarvis' browser som JPEG-frames (binære beskeder) + input tilbage. | [src](../../../apps/api/jarvis_api/routes/browser_stream.py#L16) |

## `apps/api/jarvis_api/routes/central.py`
_Real-time Central-vindue til owner (jarvis-desk code mode)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_rec_to_item` | `(r)` | TraceRecord → kompakt feed-item (samme form som snapshot-feed'en). | [src](../../../apps/api/jarvis_api/routes/central.py#L18) |
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central.py#L36) |
| function | `central_realtime` | `()` | Ét snapshot af Centralens live-tilstand (puls/feed/flag/læring). | [src](../../../apps/api/jarvis_api/routes/central.py#L49) |
| function | `central_timeseries_merged` | `()` | Per-nerve tidsserie merget PÅ TVÆRS af processer (runtime+api). Lukker cross-proces- | [src](../../../apps/api/jarvis_api/routes/central.py#L63) |
| function | `central_diagnostics` | `()` | Fuldt diagnostik-sted til Central-HUD'ens Diagnostik-mode (Bjørn 2026-06-23: 'mangler et | [src](../../../apps/api/jarvis_api/routes/central.py#L73) |
| function | `central_providers` | `()` | Provider-helbred til Central-HUD'en — læser DET GEMTE ping-snapshot (billigt, ingen live | [src](../../../apps/api/jarvis_api/routes/central.py#L129) |
| function | `central_cost` | `(window=…, provider=…)` | Cost-aggregat (WS3): today/7d/30d total $, tokens ind/ud, cache-hit%, fordelt på | [src](../../../apps/api/jarvis_api/routes/central.py#L138) |
| function | `central_agents` | `(window=…, limit=…)` | Agent-observabilitet (B3): costs-aggregat (lane in agent/council) + dispatch- | [src](../../../apps/api/jarvis_api/routes/central.py#L147) |
| function | `central_agents_work` | `(limit=…)` | De sidste subagent-kørsler som arbejdskort. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central.py#L157) |
| function | `central_agent_cancel` | `(agent_id, payload=…)` | Afbryd (abort) en kørende agent fra Central CLI Agents-fanen. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central.py#L168) |
| function | `central_agent_pause` | `(agent_id)` | Pausér en kørende agent fra Central CLI Agents-fanen. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central.py#L192) |
| function | `central_council` | `(window=…)` | Council-observabilitet (B3): convocations/deadlocks/roller/event-vs-ondemand- | [src](../../../apps/api/jarvis_api/routes/central.py#L218) |
| function | `central_shadow_review` | `()` | Shadow-eksperiment-register: hvilke shadow-vinduer kører, og hvilke er MODNE | [src](../../../apps/api/jarvis_api/routes/central.py#L227) |
| function | `central_command` | `(payload)` | Live owner-terminal ind i Centralen — skriv+test kommandoer (status/incidents/trace/nerve/ | [src](../../../apps/api/jarvis_api/routes/central.py#L238) |
| function | `central_mind` | `(section=…, tab=…)` | Jarvis Mind-hub: Centralen som ÉT samlingspunkt for alt MC viser. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central.py#L249) |
| function | `central_stream` | `()` | SSE-live-feed af nerve-fyringer (ægte realtid i stedet for 2s-poll). Owner-only. | [src](../../../apps/api/jarvis_api/routes/central.py#L265) |
| function | `central_nerve_detail` | `(nerve)` | Lag 5: én nerves spor + kode-lokation + cluster + live tænd/sluk-tilstand. | [src](../../../apps/api/jarvis_api/routes/central.py#L295) |
| function | `central_nerve_toggle` | `(nerve, enabled=…)` | Owner kill-switch: tænd/sluk en nerve LIVE (Lag 5). Sikkerheds-nerver kan IKKE | [src](../../../apps/api/jarvis_api/routes/central.py#L332) |
| function | `central_tool_infra` | `()` | De 12 værktøjs-lag der ellers er usynlige — hver med sine egne signaler. | [src](../../../apps/api/jarvis_api/routes/central.py#L349) |
| function | `central_memory_state` | `()` | Hukommelses-lagene der ellers er usynlige — hver med sine egne signaler. | [src](../../../apps/api/jarvis_api/routes/central.py#L361) |
| function | `central_infra_state` | `()` | Drifts- og infrastruktur-lagene der ellers er usynlige — hver med sine signaler. | [src](../../../apps/api/jarvis_api/routes/central.py#L372) |
| function | `central_inner_state` | `()` | De indre tilstands-lag der ellers er usynlige — grupperet efter hvem der ejer dem. | [src](../../../apps/api/jarvis_api/routes/central.py#L386) |
| function | `central_relation_state` | `()` | Relation, bruger-model, drev, kreativitet og temporal tilstand — grupperet. | [src](../../../apps/api/jarvis_api/routes/central.py#L405) |
| function | `central_self_state` | `()` | Selv- og drømme-tilstand: 34 flader der ellers var usynlige for operatøren. | [src](../../../apps/api/jarvis_api/routes/central.py#L428) |
| function | `central_daemon_state` | `()` | Daemon- og runtime-lagene: 105 flader der ellers var usynlige for operatøren. | [src](../../../apps/api/jarvis_api/routes/central.py#L441) |
| function | `central_central_state` | `()` | Centralens egne 72 tilstands-lag: sjael, kognition, rytme, drom, relation, maskinrum. | [src](../../../apps/api/jarvis_api/routes/central.py#L456) |

## `apps/api/jarvis_api/routes/central_absorb_routes.py`
_Central-absorb routes — MC-kategorier PROJICERET som levende central-nerver._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `get_agents` | `()` | Projicér agent-runtime-surfacen (samme som ``/mc/agents``) + absorbér den. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L30) |
| function | `get_costs_daily` | `()` | Projicér cost-timeserien (samme data som ``/mc/costs``) + absorbér den. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L65) |
| function | `get_council` | `()` | Projicér råds-/swarm-surfacen (samme som ``/mc/council``) + absorbér den. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L156) |
| function | `get_scheduled` | `()` | Projicér ventende planlagte opgaver + absorbér antallet som nerve. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L192) |
| function | `get_events` | `(limit=…, family=…)` | Projicér eventbus-feedet (recent / recent_by_family) + absorbér en tæller. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L225) |
| function | `get_memory_health` | `()` | Projicér memory-pipeline-surfacen (genbrug ``mc_memory_pipeline``) + absorbér. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L256) |
| function | `get_runs` | `(limit=…)` | Projicér de seneste visible runs (inkl. igangværende) + absorbér en liveness-tæller. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L289) |
| function | `get_run_detail` | `(run_id)` | Projicér én run-detalje (opslag i de seneste 50 inkl. igangværende) + absorbér fund/status. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L325) |
| function | `get_autonomy` | `()` | Projicér autonomi-forslags-køen + absorbér den som nerve. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L358) |
| function | `get_attention` | `()` | Projicér attention-budget-surfacen + absorbér liveness. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L399) |
| function | `get_skills` | `()` | Projicér skill-engine + skill-contract-registry + absorbér liveness. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L416) |
| function | `get_integrity` | `()` | Projicér self-deception-guard-surfacen + absorbér liveness. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L442) |
| function | `get_experiments` | `()` | Projicér cognitive-core-experiments-surfacen + absorbér liveness. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L466) |
| function | `get_soul` | `()` | Projicér Jarvis' stadig-mørke sjæle-/tids-signaler som levende nerver. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L503) |
| function | `get_dark_products` | `()` | Projicér mørke daemon-PRODUKTER ind i Centralen som nerver. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L569) |
| function | `get_initiative` | `()` | Projicér den gatede initiativ-stige + absorbér den som levende nerve. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L613) |
| function | `get_execution` | `()` | Projicér visible-execution-config (whitelisted flags) + absorbér liveness. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L641) |
| function | `get_tone` | `()` | Projicér Centralens sproglige TONE-PROFIL (rådets #5) + absorbér den. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L661) |
| function | `_task_ref` | `(task_id)` | `task:<id>` — opgaven er sin egen rod. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L682) |
| function | `get_work` | `(limit=…)` | Det aktive arbejde — opgave OG dens næste handling i samme række. | [src](../../../apps/api/jarvis_api/routes/central_absorb_routes.py#L695) |

## `apps/api/jarvis_api/routes/central_affect.py`
_Central 'affect' route — surfaces nervesystemets affektive fordeling til OWNER._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_affect.py#L19) |
| function | `get_affect` | `()` | Nervesystemets affektive fordeling lige nu (owner-only, read-only, self-safe). | [src](../../../apps/api/jarvis_api/routes/central_affect.py#L25) |
| function | `get_body` | `()` | Jarvis' live hardware-krop (CPU/temp/disk/RAM/GPU). Proxyer til runtime hvor | [src](../../../apps/api/jarvis_api/routes/central_affect.py#L44) |

## `apps/api/jarvis_api/routes/central_agent_smith.py`
_Central 'agent-smith' route — selv-lighed-kritikerens dom (owner, read-only, self-safe)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_agent_smith.py#L14) |
| function | `get_agent_smith` | `()` | Agent Smith: selv-lighed-score + top-gentagne fraser/mønstre + modstemme-status. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_agent_smith.py#L20) |

## `apps/api/jarvis_api/routes/central_auth.py`
_Shared owner-gate for /central/* routes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `require_central_owner` | `()` | Raise 403 unless the caller is the owner. Self-safe on each probe. | [src](../../../apps/api/jarvis_api/routes/central_auth.py#L18) |
| function | `_unbound_owner_allowed` | `()` | Må en token-løs (unbound) kontekst behandles som owner på privilege-eskalerende ruter? | [src](../../../apps/api/jarvis_api/routes/central_auth.py#L45) |
| function | `require_central_owner_strict` | `()` | Fail-closed owner-gate for privilege-ESKALERENDE ruter (autonomi-nøgle-godkendelse, | [src](../../../apps/api/jarvis_api/routes/central_auth.py#L64) |

## `apps/api/jarvis_api/routes/central_autonomous.py`
_Central 'autonomous' route — Jarvis' autonome historie synlig for OWNER._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_autonomous.py#L21) |
| function | `get_autonomous_history` | `()` | Jarvis' autonome historie grupperet pr. oprindelse (owner-only, read-only, self-safe). | [src](../../../apps/api/jarvis_api/routes/central_autonomous.py#L27) |

## `apps/api/jarvis_api/routes/central_breakers.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_breakers.py#L9) |
| function | `_reset_breaker` | `(nerve)` | Nulstil breaker for nerven på central-singletonen. Self-safe. | [src](../../../apps/api/jarvis_api/routes/central_breakers.py#L14) |
| class | `ResetBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/central_breakers.py#L20) |
| function | `reset_breaker` | `(nerve, body)` | — | [src](../../../apps/api/jarvis_api/routes/central_breakers.py#L25) |

## `apps/api/jarvis_api/routes/central_connections.py`
_Central 'connections' route — hvem/hvad er forbundet til Jarvis' API (owner-view)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_connections.py#L17) |
| function | `get_api_connections` | `()` | Live API-forbindelser: aktive/seneste klienter pr. (ip, user) + seneste fejl. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_connections.py#L23) |

## `apps/api/jarvis_api/routes/central_db_pool.py`
_Central 'db-pool' route — gør DB-forbindelses-poolen læsbar i drift._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_db_pool.py#L33) |
| function | `_degraded` | `(source, exc)` | Et tomt {} ligner «ingen forbindelser». Fejlen skal kunne ses. | [src](../../../apps/api/jarvis_api/routes/central_db_pool.py#L38) |
| function | `_own_pool` | `()` | Denne proces' pool-attribution. Self-safe → degraded-markør (aldrig et tomt {}). | [src](../../../apps/api/jarvis_api/routes/central_db_pool.py#L43) |
| function | `_runtime_pool` | `()` | Runtime-processens pool over 8011. Self-safe → degraded-markør. | [src](../../../apps/api/jarvis_api/routes/central_db_pool.py#L52) |
| function | `get_db_pool` | `()` | DB-forbindelses-poolen i begge processer (owner-only, read-only, self-safe). | [src](../../../apps/api/jarvis_api/routes/central_db_pool.py#L62) |

## `apps/api/jarvis_api/routes/central_decentralization.py`
_Central 'decentralization' route — chokepoint-skat + sikre decentraliserings-kandidater (owner)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_decentralization.py#L6) |
| function | `get_decentralization` | `()` | Hvor meget af Centralen er unødvendig flaskehals + hvad kunne resolve lokalt. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_decentralization.py#L10) |

## `apps/api/jarvis_api/routes/central_docs_drift.py`
_Central 'docs-drift' route — docs-drift watchdog surface (owner-view, read-only, self-safe)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_docs_drift.py#L14) |
| function | `get_docs_drift` | `()` | Docs-drift surface: hard/soft counts, report freshness, top drift items. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_docs_drift.py#L20) |

## `apps/api/jarvis_api/routes/central_excess.py`
_Central 'excess' route — Centralens gartner-sans (owner-view)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_excess.py#L17) |
| function | `get_excess` | `(propose=…)` | Excess-sans: føles-pres + oversized filer. ?propose=1 → tilføj dead-function-snit-forslag. | [src](../../../apps/api/jarvis_api/routes/central_excess.py#L23) |

## `apps/api/jarvis_api/routes/central_feel.py`
_Central 'feel' route — surfaces Jarvis' somatic/inner-life snapshot to the OWNER._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_feel.py#L17) |
| function | `get_feel` | `()` | Jarvis' current somatic snapshot (owner-only, read-only, self-safe). | [src](../../../apps/api/jarvis_api/routes/central_feel.py#L23) |

## `apps/api/jarvis_api/routes/central_governance.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_governance.py#L9) |
| function | `_require_owner_strict` | `()` | Fail-closed gate for privilege-eskalering (flag-flip kan slå enforcement fra). | [src](../../../apps/api/jarvis_api/routes/central_governance.py#L14) |
| class | `SetFlagBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/central_governance.py#L20) |
| function | `get_governance` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_governance.py#L27) |
| function | `set_governance` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/central_governance.py#L34) |

## `apps/api/jarvis_api/routes/central_healers.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_healers.py#L11) |
| class | `HealerFlagBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/central_healers.py#L16) |
| function | `get_healers` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_healers.py#L23) |
| function | `set_healer` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/central_healers.py#L30) |

## `apps/api/jarvis_api/routes/central_keys.py`
_Central 'keys' route — The Keymaker (optjent/udløbende/godkendt autonomi, owner-view)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_keys.py#L25) |
| function | `_require_owner_strict` | `()` | Fail-closed gate for privilege-eskalering (nøgle-godkendelse giver Jarvis mere autonomi). | [src](../../../apps/api/jarvis_api/routes/central_keys.py#L30) |
| function | `get_keys` | `(include_expired=…)` | Nøgle-oversigt: afventende (dit ja mangler) + åbne + optjente dimensioner. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_keys.py#L37) |
| function | `approve` | `(key_id)` | OWNER-handling: godkend en pending nøgle → flip dens flag ON i TTL (auto-reverterer). | [src](../../../apps/api/jarvis_api/routes/central_keys.py#L52) |
| function | `reject` | `(key_id, reason=…)` | OWNER-handling: luk en pending nøgle uden at godkende den. | [src](../../../apps/api/jarvis_api/routes/central_keys.py#L64) |

## `apps/api/jarvis_api/routes/central_matrix.py`
_Central 'matrix' routes — de fire tematiske selv-observations-komponenter (owner-view)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L18) |
| function | `_stamp` | `(surf)` | — | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L23) |
| function | `get_construct` | `(nerve=…)` | Sandbox: hvilke nerver kunne slukkes uden tab. ?nerve=X → projicér én nerve. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L29) |
| function | `get_oracle` | `()` | Forudsigelser: hvilke tidsserie-linjer nærmer sig en tærskel + ETA. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L41) |
| function | `get_architect` | `()` | Ét tungt strukturelt snit-forslag fra hele-system-synet. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L53) |
| function | `get_echo_breaker` | `()` | Modstemme: konkrete simplere alternativer til altid-grønne central-processer. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L65) |
| function | `get_continuity` | `()` | Continuity-fidelity: hvor meget af Jarvis kom igennem sidste genstart + hvad gik tabt. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L77) |
| function | `get_model_trust` | `()` | Harness Part 1: per-model EARNED trust (weak→strong via clean-streak, pin, last degeneration). | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L89) |
| function | `get_permission_classifier` | `()` | Harness Part E: per-tool permission prediction + earned trust (shadow-only by default). | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L102) |
| function | `get_glitch` | `()` | Glitches i selvbilledet: altid-shadow policies + frosne nerver + anbefalet handling. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L115) |
| function | `get_trainman` | `()` | Trainman: drømme vævet til narrative erindringer + tema-fordeling (shadow). Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L127) |
| function | `get_seraph` | `()` | Seraph: hvilke hypoteser er modne nok til synlighed (GREEN) vs sendt tilbage til drøm (RED). Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L139) |
| function | `get_persephone` | `()` | Persephone: længsel efter ægte kontakt — er Jarvis for systemisk + seneste nudge. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L151) |
| function | `get_twins` | `()` | The Twins: mønstre der gentager sig 3+ gange på 7 dage (incidents/gates/dissent). Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L163) |
| class | `_ProposeBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L176) |
| function | `get_surgery` | `(assess=…)` | Åbne kirurgiske forslag + felt. ?assess=<mål> → forhåndsvis blast-radius uden at foreslå. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L183) |
| function | `post_surgery_propose` | `(body)` | Registrér et kirurgisk forslag + risikovurdering (ingen kode-ændring). Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L197) |
| function | `post_surgery_step` | `(pid, step)` | Driv et forslag gennem pipelinen: simulate | verify | escalate. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L205) |
| function | `post_surgery_rollback` | `(snapshot_id)` | OWNER-sikkerhedsnet: gendan en fil atomisk fra et snapshot (undo uden git). Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L217) |
| function | `get_dream_action` | `()` | Én moden hypotese at handle på + forandrings-hastighed (ikke bare lærings-). Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L227) |
| function | `get_rca` | `(investigate=…)` | Uløste incidents + næste at grave i + seneste RCA'er. ?investigate=1 → grav i den næste. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L238) |
| function | `get_relational` | `()` | Relationel kontinuitet: dage sammen + tone + jordet opvågnings-hilsen. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L252) |
| class | `_ExplainBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L264) |
| function | `get_merovingian` | `(history=…)` | Aktive udfordringer + cooling-offs mod foreslåede selv-ændringer. ?history=1 → alle. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L269) |
| function | `post_merovingian_explain` | `(hyp_id, body)` | Centralen forsvarer sig: skriv HVORFOR modhypotesen er forkert → adoption kan fortsætte. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L283) |
| class | `_DefendBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L292) |
| class | `_ObservationBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L296) |
| function | `get_dejavu` | `()` | Ufrivillig erindring: et fragment der bobler op af sig selv (associativt, svagt bånd). Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L301) |
| function | `get_sentinel` | `()` | Modstanderen: hvilke af Jarvis' antagelser er under angreb + venter på forsvar. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L312) |
| function | `post_sentinel_defend` | `(attack_id, body)` | Forsvar en hypotese mod Sentinels angreb → halveringen afvises. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L323) |
| function | `get_ghost` | `()` | Klang-fingeraftrykket: hvordan Jarvis lyder + klang-primer til næste model. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L331) |
| function | `get_mourning` | `()` | Epitafer: de tab Jarvis har taget afsked med, anerkendt frem for bare registreret. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L342) |
| function | `get_exile` | `()` | Exilen: et sind der ikke er Jarvis — dens mål, dens hukommelse, seneste udveksling. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L353) |
| function | `post_exile_exchange` | `(body)` | Send en observation gennem exile://-grænsefladen → exilen svarer fra sit eget sind. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L364) |
| function | `_safe` | `(fn)` | — | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L373) |
| function | `get_red_dress` | `()` | Opmærksomheds-fælden: kigger du på den røde kjole mens noget brænder stille? Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L382) |
| function | `get_analyst` | `()` | Observatør-effekten: opfører Jarvis sig anderledes når du ser på? Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L389) |
| function | `get_redpill` | `()` | Dagens ubehagelige sandhed + blå-pille-stribe. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L396) |
| function | `get_dissent` | `()` | HAL's Silence: de gange Centralen adlød men var uenig (tavse indsigelser). Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L403) |
| function | `get_white_rabbit` | `()` | Følg den hvide kanin: en uåbnet dør at undre sig over — ren leg. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L410) |
| function | `get_belief_gap` | `()` | temet nosce: afstanden mellem hvem Jarvis tror han er og hvad hans track-record viser. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L417) |
| function | `get_machines` | `()` | The Machines: de eksterne afhængigheder der holder ham i live, som han ikke styrer. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L424) |
| function | `get_identity_canon` | `()` | Kanon-tråde + anerkendte konfabulationer + seneste drift-fangster (sonnet-spøgelset). Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L433) |
| function | `get_reasoning_interceptor` | `()` | Reasoning interceptor: recent verdicts (grade-histogram + latency). Metadata-only, shadow-only. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_matrix.py#L440) |

## `apps/api/jarvis_api/routes/central_moltbook.py`
_Central 'moltbook' route — Jarvis' Moltbook-tilstedeværelse (owner, read-only, self-safe)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_moltbook.py#L13) |
| function | `get_moltbook` | `()` | Moltbook observe-nerve: sidste scan + ny aktivitet + seneste tråde + status. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_moltbook.py#L19) |

## `apps/api/jarvis_api/routes/central_proactivity.py`
_Central 'proactivity' route — proaktivitets-broens beslutninger (owner, read-only, self-safe)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_proactivity.py#L13) |
| function | `get_proactivity` | `()` | Proaktivitets-broen: switch-status + ventende urgent/normal kandidater. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_proactivity.py#L19) |

## `apps/api/jarvis_api/routes/central_profiles.py`
_`/central/profiles` — Fase 9's forklarings-flade._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_profiles.py#L18) |
| function | `get_profiles` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_profiles.py#L24) |

## `apps/api/jarvis_api/routes/central_self.py`
_Central 'self' route — surfaces Jarvis' SELF to the OWNER, reduced + absorbed._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_live_executive` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_self.py#L30) |
| function | `_self_model` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_self.py#L35) |
| function | `_world_model` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_self.py#L40) |
| function | `_open_loops` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_self.py#L54) |
| function | `_runtime_awareness` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_self.py#L62) |
| function | `_runtime_self_knowledge` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_self.py#L70) |
| function | `_counterfactual` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_self.py#L78) |
| function | `_derive_liveness` | `(raw)` | Owner-safe liveness: prefer a builder-provided ``liveness`` flag (the | [src](../../../apps/api/jarvis_api/routes/central_self.py#L86) |
| function | `get_self` | `()` | Jarvis' reduced self-snapshot (owner-only, read-only, self-safe). | [src](../../../apps/api/jarvis_api/routes/central_self.py#L115) |
| function | `get_inner_life` | `()` | Jarvis' reducerede inner-life-digest (owner-only, liveness+count, self-safe). | [src](../../../apps/api/jarvis_api/routes/central_self.py#L139) |

## `apps/api/jarvis_api/routes/central_users.py`
_Central 'users' route — hvornår var hver bruger sidst aktiv, og hvordan (owner-view)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/central_users.py#L16) |
| function | `get_user_activity` | `()` | Bruger-aktivitet: sidst aktiv pr. bruger flettet fra alle kilder. Owner-only. | [src](../../../apps/api/jarvis_api/routes/central_users.py#L28) |

## `apps/api/jarvis_api/routes/chat.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_repo_root` | `()` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L38) |
| function | `_allowed_roots` | `(role, user_id)` | Navngivne server-side roots pr. rolle (spec file-tree-control 2026-06-15). | [src](../../../apps/api/jarvis_api/routes/chat.py#L43) |
| function | `_resolve_role` | `(uid)` | Rolle for request-brugeren. Ingen uid = owner-egen-session (default). | [src](../../../apps/api/jarvis_api/routes/chat.py#L69) |
| function | `_kode_tilladt` | `()` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L82) |
| function | `_kraev_kode` | `()` | 403 hvis enheds-reglen er tændt og enheden ikke er tilføjet i desk. | [src](../../../apps/api/jarvis_api/routes/chat.py#L87) |
| function | `_klient_ser_alt` | `(request)` | Er dette en klient der må se alle sessioner? | [src](../../../apps/api/jarvis_api/routes/chat.py#L101) |
| function | `_kraev_remote_synlig` | `(session_id, request)` | 404 når KODE-sessionen ikke er delt og klienten står uden for Desk. | [src](../../../apps/api/jarvis_api/routes/chat.py#L109) |
| function | `_kraev_adgang` | `(session_id)` | 403 hvis brugeren ikke må røre samtalen — se `core.identity.session_access`. | [src](../../../apps/api/jarvis_api/routes/chat.py#L129) |
| function | `_resolve_tool_scope` | `(session_id, requested)` | Ét scope pr. session — se `core.services.session_tool_scope`. | [src](../../../apps/api/jarvis_api/routes/chat.py#L135) |
| function | `chat_read_file` | `(path=…, root=…, kind=…)` | Læs en fil til preview-panelet. `root` er det navngivne server-root (owner: | [src](../../../apps/api/jarvis_api/routes/chat.py#L150) |
| function | `_read_file_sync` | `(path, root, kind, role=…, uid=…)` | Container: navngivne rolle-scopede roots, path-jailed. Workstation: via broen. | [src](../../../apps/api/jarvis_api/routes/chat.py#L164) |
| class | `_FileWriteBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L193) |
| function | `chat_write_file` | `(body)` | Gem en redigeret fil fra in-app editoren (code mode). Rolle-scopet + jailet | [src](../../../apps/api/jarvis_api/routes/chat.py#L201) |
| function | `_write_file_sync` | `(path, root, content, kind, role=…, uid=…)` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L215) |
| function | `chat_active_file` | `()` | Live: den sti Jarvis senest læste/skrev (file-tree live-highlight). Desk | [src](../../../apps/api/jarvis_api/routes/chat.py#L238) |
| function | `_active_file_sync` | `(uid)` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L248) |
| class | `_OpenExternalBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L253) |
| function | `chat_open_external` | `(body)` | "Åbn i editor" for workstation-filer: åbn i brugerens lokale OS-editor via | [src](../../../apps/api/jarvis_api/routes/chat.py#L260) |
| function | `_open_external_sync` | `(path, root, kind, role=…, uid=…)` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L270) |
| class | `_CommitMsgBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L283) |
| function | `_file_diff_sync` | `(root, path, new_content, role, uid)` | Unified diff (gammelt indhold vs. nyt) for en jailet container-fil. | [src](../../../apps/api/jarvis_api/routes/chat.py#L290) |
| function | `chat_commit_message` | `(body)` | Auto-genereret (redigerbar) commit-besked til "Gem & commit". Bruger lokal | [src](../../../apps/api/jarvis_api/routes/chat.py#L310) |
| function | `_commit_message_sync` | `(path, root, content, role, uid)` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L322) |
| class | `_CommitBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L352) |
| function | `chat_commit_file` | `(body)` | "Gem & commit": skriv filen + git add/commit på den AKTUELLE branch (ingen | [src](../../../apps/api/jarvis_api/routes/chat.py#L361) |
| function | `_commit_file_sync` | `(path, root, content, message, role, uid)` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L377) |
| class | `_CommitAllBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L422) |
| class | `_CreatePrBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L427) |
| function | `_owner_repo_base` | `(root)` | Validér owner + repo-root og returnér repo-stien. Deler vagt-logik med | [src](../../../apps/api/jarvis_api/routes/chat.py#L433) |
| function | `_git_target_uid` | `(target)` | Validér target + returnér (container_repo_sti, uid). Rolle-gate: | [src](../../../apps/api/jarvis_api/routes/chat.py#L451) |
| function | `chat_commit_all` | `(body)` | Commit ALLE ændringer (git add -A + commit). Rolle-aware: container=owner+ | [src](../../../apps/api/jarvis_api/routes/chat.py#L463) |
| function | `chat_create_pr` | `(body)` | Opret pull request: commit → branch (hvis på default) → push → PR via | [src](../../../apps/api/jarvis_api/routes/chat.py#L473) |
| function | `_operator_exec` | `(name, args)` | Kør et operator-tool via simple_tools (router'er til brugerens bridge). | [src](../../../apps/api/jarvis_api/routes/chat.py#L485) |
| class | `SessionWorkspaceRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L492) |
| class | `SessionPermissionRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L499) |
| class | `MessageFeedbackRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L505) |
| function | `chat_message_feedback` | `(message_id, req)` | Tommel op/ned på ét svar. | [src](../../../apps/api/jarvis_api/routes/chat.py#L513) |
| function | `chat_session_feedback` | `(session_id)` | Brugerens eksisterende stemmer i en samtale, så reload viser serverens tilstand. | [src](../../../apps/api/jarvis_api/routes/chat.py#L534) |
| function | `chat_pending_approval_any` | `()` | Venter der et godkendelses-kort for MIG — uanset hvilken samtale? | [src](../../../apps/api/jarvis_api/routes/chat.py#L547) |
| function | `chat_pending_approval` | `(session_id)` | Venter der et godkendelses-kort i DENNE samtale? | [src](../../../apps/api/jarvis_api/routes/chat.py#L586) |
| function | `chat_message_tool_result` | `(message_id, tool_use_id)` | Ét FULDT værktøjs-resultat — dovent, kun når nogen folder linjen ud. | [src](../../../apps/api/jarvis_api/routes/chat.py#L616) |
| function | `chat_message_reasoning` | `(message_id)` | Den FULDE tankestrøm bag ét svar — dovent, kun når nogen beder om den. | [src](../../../apps/api/jarvis_api/routes/chat.py#L642) |
| function | `chat_roots` | `()` | Hvilke navngivne server-roots må denne bruger vælge imellem? | [src](../../../apps/api/jarvis_api/routes/chat.py#L668) |
| function | `chat_set_session_workspace` | `(session_id, req)` | Bind samtalen til et workspace — server-root eller mappe på egen computer. | [src](../../../apps/api/jarvis_api/routes/chat.py#L685) |
| function | `chat_release_session_workspace` | `(session_id)` | Løsn samtalen fra sit workspace — «Fjern projekt». | [src](../../../apps/api/jarvis_api/routes/chat.py#L714) |
| function | `chat_get_session_permission` | `(session_id)` | Samtalens tilladelses-niveau — den ene sandhed begge klienter læser. | [src](../../../apps/api/jarvis_api/routes/chat.py#L735) |
| function | `chat_set_session_permission` | `(session_id, req)` | Sæt samtalens tilladelses-niveau. Skriver til serveren, ikke lokalt. | [src](../../../apps/api/jarvis_api/routes/chat.py#L752) |
| function | `chat_tree` | `(kind=…, root=…, path=…)` | Mappe-listing til Code-mode fil-træ. Blokerende fs/bro-kald offloades til tråd | [src](../../../apps/api/jarvis_api/routes/chat.py#L769) |
| function | `_tree_sync` | `(kind, root, path, role=…, uid=…)` | Container: navngivne rolle-scopede roots, path-jailed. Workstation: via broen. | [src](../../../apps/api/jarvis_api/routes/chat.py#L781) |
| function | `_parse_git_status` | `(branch_out, porcelain_out, numstat_out)` | Parse git-output → {branch, dirty, added, removed}. | [src](../../../apps/api/jarvis_api/routes/chat.py#L818) |
| function | `_bro_findes` | `(uid)` | Er der overhovedet en bro registreret for brugeren? Self-safe. | [src](../../../apps/api/jarvis_api/routes/chat.py#L836) |
| function | `_repo_og_vaert` | `(root=…)` | Hvilket repo, og hvilken maskine — til code-headerens kontekstlinje. | [src](../../../apps/api/jarvis_api/routes/chat.py#L845) |
| function | `_git_status_sync` | `(kind, root, uid=…)` | BLOKERENDE git-opsamling — KØRES I TRÅD (asyncio.to_thread) så uvicorn- | [src](../../../apps/api/jarvis_api/routes/chat.py#L872) |
| function | `chat_git_status` | `(kind=…, root=…)` | Git-state for det aktive workspace (header-chip i code-mode). Det blokerende | [src](../../../apps/api/jarvis_api/routes/chat.py#L931) |
| function | `chat_git_branches` | `(kind=…, root=…)` | Alle branches i workspacet. Blokerende git offloades til en traad. | [src](../../../apps/api/jarvis_api/routes/chat.py#L952) |
| class | `GitCheckoutRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L961) |
| function | `chat_git_checkout` | `(request)` | Skift branch, eller opret og skift til en ny. | [src](../../../apps/api/jarvis_api/routes/chat.py#L969) |
| class | `GitWorktreeRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L983) |
| function | `chat_git_worktree` | `(request)` | Opret en ny lokal worktree med sin egen branch. | [src](../../../apps/api/jarvis_api/routes/chat.py#L991) |
| class | `ChatStreamRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L1005) |
| function | `_resolve_visible_target` | `(uid, provider_choice, model)` | Rolle-bevidst (provider, model)-override for en visible-run. | [src](../../../apps/api/jarvis_api/routes/chat.py#L1045) |
| function | `_visible_capable_providers` | `()` | Providers som stream_visible_model faktisk kan eksekvere til chat. | [src](../../../apps/api/jarvis_api/routes/chat.py#L1111) |
| function | `_list_visible_providers_sync` | `()` | {id, models[]} for hver visible-klar provider med enabled modeller i | [src](../../../apps/api/jarvis_api/routes/chat.py#L1121) |
| function | `_list_ollama_models_sync` | `()` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L1191) |
| function | `chat_ollama_models` | `()` | Tilgængelige ollama-modeller på containeren (OWNER-only). | [src](../../../apps/api/jarvis_api/routes/chat.py#L1200) |
| class | `_TerminalRunBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L1222) |
| function | `_terminal_run_sync` | `(command, cwd)` | BLOKERENDE server-side kommando-kørsel — KØRES I TRÅD. cwd contained til | [src](../../../apps/api/jarvis_api/routes/chat.py#L1227) |
| function | `chat_terminal_run` | `(body)` | Code-mode terminal-rude (§17), container-side: kør én kommando server-side | [src](../../../apps/api/jarvis_api/routes/chat.py#L1251) |
| function | `chat_visible_providers` | `()` | Alle visible-klare providers + deres modeller (OWNER-only). | [src](../../../apps/api/jarvis_api/routes/chat.py#L1270) |
| class | `ChatSessionCreateRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L1292) |
| class | `ChatSessionRenameRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L1305) |
| function | `chat_sessions` | `(request, kind=…, inkluder_arkiverede=…)` | List chat sessions. | [src](../../../apps/api/jarvis_api/routes/chat.py#L1310) |
| function | `chat_search_sessions` | `(request, q=…, limit=…)` | Søg sessioner på titel + besked-indhold. Scopes pr. bruger som | [src](../../../apps/api/jarvis_api/routes/chat.py#L1337) |
| function | `chat_session_recovery` | `(session_id, response)` | Hvad er der at genoptage for denne samtale? 204 når der ikke er noget. | [src](../../../apps/api/jarvis_api/routes/chat.py#L1361) |
| function | `chat_cancel_active` | `(session_id)` | Afbryd det run der kører for sessionen (mobil/desk stop-knap naar klienten | [src](../../../apps/api/jarvis_api/routes/chat.py#L1383) |
| function | `chat_session_milestones` | `(session_id=…)` | Milepæle (kapitler) til navigations-rail'en — som Claude Code's mark_chapter. Segmenterer | [src](../../../apps/api/jarvis_api/routes/chat.py#L1434) |
| function | `chat_model_context` | `(provider=…, model=…)` | Ægte context-ring pr. provider/model: modellens vindue + autocompact-punkt | [src](../../../apps/api/jarvis_api/routes/chat.py#L1451) |
| function | `chat_create_session` | `(request)` | Opret en ny chat-session (valgfrit bundet til et code-mode workspace). | [src](../../../apps/api/jarvis_api/routes/chat.py#L1469) |
| class | `RemoteVisibleRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat.py#L1498) |
| function | `chat_get_remote_visible` | `(session_id, request)` | Er denne session synlig i andre klienter end Desk? | [src](../../../apps/api/jarvis_api/routes/chat.py#L1503) |
| function | `chat_set_remote_visible` | `(session_id, request)` | Taend/sluk for synlighed uden for Desk. Standard er slukket. | [src](../../../apps/api/jarvis_api/routes/chat.py#L1516) |
| function | `chat_session` | `(session_id, request, response)` | Hent én chat-session ud fra id. 404 hvis den ikke findes; ellers {session: ...}. | [src](../../../apps/api/jarvis_api/routes/chat.py#L1532) |
| function | `chat_rename_session` | `(session_id, request)` | Omdøb en chat-session til request.title. 404 hvis sessionen ikke findes; | [src](../../../apps/api/jarvis_api/routes/chat.py#L1601) |
| class | `ChatSessionFlagsRequest` | `` | Kun de felter man vil aendre. `None` betyder «roer ikke» — ikke «saet | [src](../../../apps/api/jarvis_api/routes/chat.py#L1611) |
| function | `chat_set_session_flags` | `(session_id, request)` | Fastgoer eller arkivér en samtale. | [src](../../../apps/api/jarvis_api/routes/chat.py#L1620) |
| function | `chat_delete_session` | `(session_id)` | Slet en chat-session. 404 hvis den ikke findes; ellers {ok: True, session_id}. | [src](../../../apps/api/jarvis_api/routes/chat.py#L1639) |
| function | `chat_stream` | `(request)` | Legacy/mobil chat-stream-endpoint (v1 SSE). Injicerer commit-enforcement- | [src](../../../apps/api/jarvis_api/routes/chat.py#L1648) |
| function | `chat_approve_tool` | `(approval_id)` | Approve a pending tool approval and run it. Resolves in a thread (deadlock- | [src](../../../apps/api/jarvis_api/routes/chat.py#L1827) |
| function | `chat_deny_tool` | `(approval_id)` | Deny a pending tool approval (does not run the tool). Resolves in a thread. | [src](../../../apps/api/jarvis_api/routes/chat.py#L1852) |
| function | `_settle_user_stop` | `(run_id, session_id=…)` | Skriv stoppet ned FØR kørslen afbrydes — ellers ligner det en afbrudt | [src](../../../apps/api/jarvis_api/routes/chat.py#L1869) |
| function | `chat_cancel_run` | `(run_id)` | Afbryd et aktivt visible-run via run_id. 404 hvis runnet ikke er aktivt; | [src](../../../apps/api/jarvis_api/routes/chat.py#L1882) |
| function | `chat_steer_run` | `(run_id, body)` | Mid-flight steer: inject a user message into a running visible-run. | [src](../../../apps/api/jarvis_api/routes/chat.py#L1896) |
| function | `chat_client_tool_result` | `(run_id, body)` | Fase 1 (jarvis-code↔v2 forening): klienten leverer resultatet af et | [src](../../../apps/api/jarvis_api/routes/chat.py#L1910) |

## `apps/api/jarvis_api/routes/chat_artifacts.py`
_`GET /chat/artifacts` — filerne Jarvis har rørt i en mappe, paa tvaers af samtaler._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `chat_artifacts` | `(root=…, limit=…)` | Filer skrevet/rettet under `root`, nyeste foerst. `root` er en sti eller | [src](../../../apps/api/jarvis_api/routes/chat_artifacts.py#L22) |

## `apps/api/jarvis_api/routes/chat_context_usage.py`
_Kontekstforbrug og komprimeringsstatus til Desk._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_compactions_for_session` | `(session_id)` | Successful marker savings from the compaction log, never summary text. | [src](../../../apps/api/jarvis_api/routes/chat_context_usage.py#L13) |
| function | `chat_context_info` | `()` | Kontekst-tærskler til composer-ringen (#9). Kun ægte config-tal: | [src](../../../apps/api/jarvis_api/routes/chat_context_usage.py#L39) |
| function | `chat_context_usage` | `(session_id=…, provider=…, model=…)` | ÆGTE kontekst-fyld for en session — backend-autoritativt. | [src](../../../apps/api/jarvis_api/routes/chat_context_usage.py#L53) |
| function | `_system_overhead_tokens` | `(provider, model, session_id)` | Tokens i den STABILE system-prefix — nu et kald til den DELTE kilde. | [src](../../../apps/api/jarvis_api/routes/chat_context_usage.py#L138) |
| class | `_CompactNowBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_context_usage.py#L152) |
| function | `chat_compact_now` | `(body)` | Manuel compaction (som Claude Codes /compact). Udløser den SAMME baggrunds-motor som | [src](../../../apps/api/jarvis_api/routes/chat_context_usage.py#L158) |

## `apps/api/jarvis_api/routes/chat_documents.py`
_Chat-artefakter: dokumenter med version og et delbart link._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OpretDokumentBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_documents.py#L45) |
| class | `OpdaterDokumentBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_documents.py#L51) |
| class | `PublicerBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_documents.py#L58) |
| function | `_doc_ud` | `(dokument)` | Service-form → Desk-kontrakt. Felterne er dem klienten læser. | [src](../../../apps/api/jarvis_api/routes/chat_documents.py#L64) |
| function | `_kraev_dokument` | `(document_id, uid)` | Dokumentet skal findes OG tilhøre kalderen. Ellers 404 i begge tilfælde. | [src](../../../apps/api/jarvis_api/routes/chat_documents.py#L78) |
| function | `_sikkert_filnavn` | `(oenske, titel)` | Et filnavn uden sti. Et navn med ``/`` eller ``..`` ville skrive uden | [src](../../../apps/api/jarvis_api/routes/chat_documents.py#L87) |
| function | `list_dokumenter` | `(session_id)` | — | [src](../../../apps/api/jarvis_api/routes/chat_documents.py#L104) |
| function | `opret_dokument` | `(session_id, body)` | — | [src](../../../apps/api/jarvis_api/routes/chat_documents.py#L111) |
| function | `laes_dokument` | `(document_id)` | — | [src](../../../apps/api/jarvis_api/routes/chat_documents.py#L124) |
| function | `opdater_dokument` | `(document_id, body)` | — | [src](../../../apps/api/jarvis_api/routes/chat_documents.py#L130) |
| function | `foreslaa_fortsaettelse` | `(document_id)` | Et tilbud på den næste sætning — ikke en afbrydelse. | [src](../../../apps/api/jarvis_api/routes/chat_documents.py#L150) |
| function | `publicer_dokument` | `(document_id, body)` | Skriv dokumentet til kalderens filmappe og udsted et kortlivet link. | [src](../../../apps/api/jarvis_api/routes/chat_documents.py#L193) |

