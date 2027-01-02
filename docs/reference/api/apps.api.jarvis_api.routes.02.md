# `apps.api.jarvis_api.routes.02` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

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
| function | `opdater_dokument` | `(document_id, body)` | — | [src](../../../apps/api/jarvis_api/routes/chat_documents.py#L150) |
| function | `foreslaa_fortsaettelse` | `(document_id)` | Et tilbud på den næste sætning — ikke en afbrydelse. | [src](../../../apps/api/jarvis_api/routes/chat_documents.py#L170) |
| function | `publicer_dokument` | `(document_id, body)` | Skriv dokumentet til kalderens filmappe og udsted et kortlivet link. | [src](../../../apps/api/jarvis_api/routes/chat_documents.py#L213) |

## `apps/api/jarvis_api/routes/chat_feedback.py`
_Authenticated message feedback routes; target identity comes from stored messages._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `MessageFeedbackRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_feedback.py#L8) |
| class | `MessageReactionRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_feedback.py#L15) |
| function | `chat_message_feedback` | `(message_id, req)` | Tommel op/ned på ét svar. | [src](../../../apps/api/jarvis_api/routes/chat_feedback.py#L23) |
| class | `SurfaceFeedbackRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_feedback.py#L60) |
| function | `chat_surface_feedback` | `(message_id, req)` | Tommel op/ned på ÉN flade i et svar — scopet til besked, flade og bruger. | [src](../../../apps/api/jarvis_api/routes/chat_feedback.py#L70) |
| function | `chat_session_surface_feedback` | `(session_id)` | Brugerens egne flade-stemmer i en samtale. | [src](../../../apps/api/jarvis_api/routes/chat_feedback.py#L102) |
| function | `chat_surface_preferences` | `()` | Brugerens egne afledte flade-præferencer fra ``surface_feedback``. | [src](../../../apps/api/jarvis_api/routes/chat_feedback.py#L114) |
| function | `chat_session_feedback` | `(session_id)` | Brugerens eksisterende stemmer i en samtale, så reload viser serverens tilstand. | [src](../../../apps/api/jarvis_api/routes/chat_feedback.py#L125) |
| function | `chat_message_reaction` | `(message_id, req)` | Set, replace or remove the current user's emoji reaction to a reply. | [src](../../../apps/api/jarvis_api/routes/chat_feedback.py#L138) |
| function | `chat_session_reactions` | `(session_id)` | Read the authenticated user's current reactions for one session. | [src](../../../apps/api/jarvis_api/routes/chat_feedback.py#L174) |
| function | `chat_session_assistant_reactions` | `(session_id)` | Read Jarvis expressions separately from human learning evidence. | [src](../../../apps/api/jarvis_api/routes/chat_feedback.py#L187) |
| function | `chat_session_reaction_state` | `(session_id)` | Authenticated tombstones for optimistic concurrency; no message text. | [src](../../../apps/api/jarvis_api/routes/chat_feedback.py#L199) |
| function | `chat_session_reaction_reviews` | `(session_id)` | Private tentative review provenance, revalidated against live evidence. | [src](../../../apps/api/jarvis_api/routes/chat_feedback.py#L211) |

## `apps/api/jarvis_api/routes/chat_flow_preferences.py`
_Self-scoped API for Desk Chat Flow presentation preferences._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_StrictModel` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_flow_preferences.py#L23) |
| class | `PreferenceUpdate` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_flow_preferences.py#L27) |
| class | `OnboardingClaim` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_flow_preferences.py#L39) |
| class | `OnboardingAck` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_flow_preferences.py#L43) |
| class | `Observation` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_flow_preferences.py#L47) |
| class | `SuggestionOutcome` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_flow_preferences.py#L53) |
| function | `_principal` | `()` | — | [src](../../../apps/api/jarvis_api/routes/chat_flow_preferences.py#L58) |
| function | `preferences_get` | `()` | — | [src](../../../apps/api/jarvis_api/routes/chat_flow_preferences.py#L66) |
| function | `preferences_patch` | `(payload)` | — | [src](../../../apps/api/jarvis_api/routes/chat_flow_preferences.py#L71) |
| function | `onboarding_claim` | `(payload)` | — | [src](../../../apps/api/jarvis_api/routes/chat_flow_preferences.py#L99) |
| function | `onboarding_ack` | `(payload)` | — | [src](../../../apps/api/jarvis_api/routes/chat_flow_preferences.py#L104) |
| function | `observations_post` | `(payload)` | — | [src](../../../apps/api/jarvis_api/routes/chat_flow_preferences.py#L112) |
| function | `suggestion_outcome` | `(payload)` | — | [src](../../../apps/api/jarvis_api/routes/chat_flow_preferences.py#L122) |

## `apps/api/jarvis_api/routes/chat_git_routes.py`
_Tree and Git endpoints; chat.py retains the router and monkeypatch facade._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `chat_tree` | `(kind=…, root=…, path=…)` | Mappe-listing til Code-mode fil-træ. Blokerende fs/bro-kald offloades til tråd | [src](../../../apps/api/jarvis_api/routes/chat_git_routes.py#L11) |
| function | `_tree_sync` | `(kind, root, path, role=…, uid=…)` | Container: navngivne rolle-scopede roots, path-jailed. Workstation: via broen. | [src](../../../apps/api/jarvis_api/routes/chat_git_routes.py#L23) |
| function | `_parse_git_status` | `(branch_out, porcelain_out, numstat_out)` | Parse git-output → {branch, dirty, added, removed}. | [src](../../../apps/api/jarvis_api/routes/chat_git_routes.py#L60) |
| function | `_bro_findes` | `(uid)` | Er der overhovedet en bro registreret for brugeren? Self-safe. | [src](../../../apps/api/jarvis_api/routes/chat_git_routes.py#L78) |
| function | `_repo_og_vaert` | `(root=…)` | Hvilket repo, og hvilken maskine — til code-headerens kontekstlinje. | [src](../../../apps/api/jarvis_api/routes/chat_git_routes.py#L87) |
| function | `_git_status_sync` | `(kind, root, uid=…)` | BLOKERENDE git-opsamling — KØRES I TRÅD (asyncio.to_thread) så uvicorn- | [src](../../../apps/api/jarvis_api/routes/chat_git_routes.py#L114) |
| function | `chat_git_status` | `(kind=…, root=…)` | Git-state for det aktive workspace (header-chip i code-mode). Det blokerende | [src](../../../apps/api/jarvis_api/routes/chat_git_routes.py#L173) |
| function | `chat_git_branches` | `(kind=…, root=…)` | Alle branches i workspacet. Blokerende git offloades til en traad. | [src](../../../apps/api/jarvis_api/routes/chat_git_routes.py#L194) |
| class | `GitCheckoutRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_git_routes.py#L203) |
| function | `chat_git_checkout` | `(request)` | Skift branch, eller opret og skift til en ny. | [src](../../../apps/api/jarvis_api/routes/chat_git_routes.py#L211) |
| class | `GitWorktreeRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_git_routes.py#L225) |
| function | `chat_git_worktree` | `(request)` | Opret en ny lokal worktree med sin egen branch. | [src](../../../apps/api/jarvis_api/routes/chat_git_routes.py#L233) |

## `apps/api/jarvis_api/routes/chat_history_response.py`
_Owner-checked, cached HTTP session history presentation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `render_session_history` | `(session_id, request, response, *, access_check, remote_check, get_version, get_session, recent=…)` | Hent én chat-session ud fra id. 404 hvis den ikke findes; ellers {session: ...}. | [src](../../../apps/api/jarvis_api/routes/chat_history_response.py#L16) |
| function | `_render_session_history` | `(session_id, request, response, *, access_check, remote_check, get_version, get_session, recent=…)` | — | [src](../../../apps/api/jarvis_api/routes/chat_history_response.py#L49) |

## `apps/api/jarvis_api/routes/chat_inbox.py`
_Bjørns egen vej ind i indbakken — den fjerde skriver._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `InboxFlagRequest` | `` | Det et menneske flagger. | [src](../../../apps/api/jarvis_api/routes/chat_inbox.py#L39) |
| function | `flag_i_indbakken` | `(req)` | Opret en post i den autentificerede brugers indbakke. | [src](../../../apps/api/jarvis_api/routes/chat_inbox.py#L53) |

## `apps/api/jarvis_api/routes/chat_projects.py`
_Projekt-kontekst og CI-status til Desk._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `BindProjektBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_projects.py#L26) |
| class | `OpretProjektBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_projects.py#L30) |
| function | `_bruger` | `()` | — | [src](../../../apps/api/jarvis_api/routes/chat_projects.py#L35) |
| function | `_kraev_session` | `(session_id, uid)` | Samtalen skal tilhøre kalderen. Ellers 404 — ikke 403, så et gæt ikke kan bekræftes. | [src](../../../apps/api/jarvis_api/routes/chat_projects.py#L44) |
| function | `_filstoerrelse` | `(sti)` | — | [src](../../../apps/api/jarvis_api/routes/chat_projects.py#L54) |
| function | `_projekt_ud` | `(projekt)` | Service-form (project_id/materials) → Desk-kontrakt (id/files). | [src](../../../apps/api/jarvis_api/routes/chat_projects.py#L61) |
| function | `list_projekter` | `()` | — | [src](../../../apps/api/jarvis_api/routes/chat_projects.py#L80) |
| function | `opret_projekt` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/chat_projects.py#L89) |
| function | `hent_session_projekt` | `(session_id)` | — | [src](../../../apps/api/jarvis_api/routes/chat_projects.py#L105) |
| function | `bind_session_projekt` | `(session_id, body)` | — | [src](../../../apps/api/jarvis_api/routes/chat_projects.py#L115) |
| function | `_git` | `(root, *args)` | Kør git i ``root`` uden shell. Fejler lukket — tom streng, ingen gæt. | [src](../../../apps/api/jarvis_api/routes/chat_projects.py#L133) |
| function | `_repo_fra_root` | `(root)` | ``git@github.com:eier/rep.git`` eller https-URL → ``eier/rep``. | [src](../../../apps/api/jarvis_api/routes/chat_projects.py#L149) |
| function | `git_ci_status` | `(root=…, branch=…, kind=…)` | CI-status for en branch i et lokalt repo. | [src](../../../apps/api/jarvis_api/routes/chat_projects.py#L164) |

## `apps/api/jarvis_api/routes/chat_provider_routes.py`
_Chat provider selection and model discovery routes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_resolve_visible_target` | `(uid, provider_choice, model)` | Rolle-bevidst (provider, model)-override for en visible-run. | [src](../../../apps/api/jarvis_api/routes/chat_provider_routes.py#L10) |
| function | `_visible_capable_providers` | `()` | Providers som stream_visible_model faktisk kan eksekvere til chat. | [src](../../../apps/api/jarvis_api/routes/chat_provider_routes.py#L76) |
| function | `_list_visible_providers_sync` | `()` | {id, models[]} for hver visible-klar provider med enabled modeller i | [src](../../../apps/api/jarvis_api/routes/chat_provider_routes.py#L86) |
| function | `_list_ollama_models_sync` | `()` | — | [src](../../../apps/api/jarvis_api/routes/chat_provider_routes.py#L156) |
| function | `chat_ollama_models` | `()` | Tilgængelige ollama-modeller på containeren (OWNER-only). | [src](../../../apps/api/jarvis_api/routes/chat_provider_routes.py#L165) |
| function | `chat_visible_providers` | `()` | Alle visible-klare providers + deres modeller (OWNER-only). | [src](../../../apps/api/jarvis_api/routes/chat_provider_routes.py#L188) |

## `apps/api/jarvis_api/routes/chat_rewind.py`
_`POST /chat/sessions/{id}/rewind` og `…/rewind/{rewind_id}/undo`._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RewindRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_rewind.py#L19) |
| function | `chat_rewind` | `(session_id, request)` | Fjern en af dine beskeder og alt efter den. Svaret bærer beskedens tekst | [src](../../../apps/api/jarvis_api/routes/chat_rewind.py#L24) |
| function | `chat_rewind_undo` | `(session_id, rewind_id)` | Læg beskederne tilbage — kun så længe der ikke er skrevet siden. | [src](../../../apps/api/jarvis_api/routes/chat_rewind.py#L36) |

## `apps/api/jarvis_api/routes/chat_run_streams.py`
_Active-run discovery and replayable SSE follow routes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_katalog_svar` | `(request)` | — | [src](../../../apps/api/jarvis_api/routes/chat_run_streams.py#L26) |
| function | `disclose_surface_identities` | `(session_id, run_id, request)` | Explicit request for technical IDs of proven, released surfaces. | [src](../../../apps/api/jarvis_api/routes/chat_run_streams.py#L34) |
| function | `_journal_sessions` | `()` | Sessioner med et levende run i den delte journal. | [src](../../../apps/api/jarvis_api/routes/chat_run_streams.py#L57) |
| function | `chat_active_runs` | `()` | Sessioner med et aktivt visible-run lige nu. | [src](../../../apps/api/jarvis_api/routes/chat_run_streams.py#L78) |
| function | `_katalog` | `(request)` | — | [src](../../../apps/api/jarvis_api/routes/chat_run_streams.py#L142) |
| function | `subscribe_authorized` | `(location, from_idx, request=…)` | Authorize and resolve one stream without inventing completion. | [src](../../../apps/api/jarvis_api/routes/chat_run_streams.py#L147) |
| function | `chat_run_subscribe` | `(run_id, from_idx=…, request=…)` | Gen-abonner paa et server-autoritativt run fra et offset. | [src](../../../apps/api/jarvis_api/routes/chat_run_streams.py#L219) |
| function | `chat_session_live` | `(session_id, request=…)` | Attach til sessionens aktive run fra offset nul. | [src](../../../apps/api/jarvis_api/routes/chat_run_streams.py#L225) |
| function | `chat_session_follow` | `(session_id)` | Token-stream det aktive autonome run i sessionen. | [src](../../../apps/api/jarvis_api/routes/chat_run_streams.py#L237) |
| function | `routine_updates` | `(session_id, request)` | Owner-scoped, freshly authenticated routine assistant results. | [src](../../../apps/api/jarvis_api/routes/chat_run_streams.py#L281) |

## `apps/api/jarvis_api/routes/chat_session_routes.py`
_Session endpoints; chat.py retains the router and monkeypatch facade._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ChatSessionCreateRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_session_routes.py#L11) |
| class | `ChatSessionRenameRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_session_routes.py#L24) |
| function | `chat_sessions` | `(request, kind=…, inkluder_arkiverede=…)` | List chat sessions. | [src](../../../apps/api/jarvis_api/routes/chat_session_routes.py#L29) |
| function | `chat_search_sessions` | `(request, q=…, limit=…)` | Søg sessioner på titel + besked-indhold. Scopes pr. bruger som | [src](../../../apps/api/jarvis_api/routes/chat_session_routes.py#L56) |
| function | `chat_session_recovery` | `(session_id, response)` | Hvad er der at genoptage for denne samtale? 204 når der ikke er noget. | [src](../../../apps/api/jarvis_api/routes/chat_session_routes.py#L80) |
| function | `chat_cancel_active` | `(session_id)` | Afbryd det run der kører for sessionen (mobil/desk stop-knap naar klienten | [src](../../../apps/api/jarvis_api/routes/chat_session_routes.py#L102) |
| function | `chat_create_session` | `(request)` | Opret en ny chat-session (valgfrit bundet til et code-mode workspace). | [src](../../../apps/api/jarvis_api/routes/chat_session_routes.py#L146) |
| class | `RemoteVisibleRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_session_routes.py#L179) |
| function | `chat_get_remote_visible` | `(session_id, request)` | Er denne session synlig i andre klienter end Desk? | [src](../../../apps/api/jarvis_api/routes/chat_session_routes.py#L184) |
| function | `chat_set_remote_visible` | `(session_id, request)` | Taend/sluk for synlighed uden for Desk. Standard er slukket. | [src](../../../apps/api/jarvis_api/routes/chat_session_routes.py#L197) |
| function | `chat_session` | `(session_id, request, response, history=…)` | Return authorized history. history=recent requests the latest 120 Code rows. | [src](../../../apps/api/jarvis_api/routes/chat_session_routes.py#L219) |
| function | `chat_rename_session` | `(session_id, request)` | Omdøb en chat-session til request.title. 404 hvis sessionen ikke findes; | [src](../../../apps/api/jarvis_api/routes/chat_session_routes.py#L228) |
| class | `ChatSessionFlagsRequest` | `` | Kun de felter man vil aendre. `None` betyder «roer ikke» — ikke «saet | [src](../../../apps/api/jarvis_api/routes/chat_session_routes.py#L238) |
| function | `chat_set_session_flags` | `(session_id, request)` | Fastgoer eller arkivér en samtale. | [src](../../../apps/api/jarvis_api/routes/chat_session_routes.py#L247) |
| function | `chat_delete_session` | `(session_id)` | Slet en chat-session. 404 hvis den ikke findes; ellers {ok: True, session_id}. | [src](../../../apps/api/jarvis_api/routes/chat_session_routes.py#L266) |

## `apps/api/jarvis_api/routes/chat_session_view.py`
_`GET/PUT /chat/sessions/{id}/view` — samtalens visningstilstand._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SessionViewRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_session_view.py#L17) |
| function | `kraev_adgang` | `(session_id)` | 403 hvis den nuværende bruger ikke må røre samtalen. | [src](../../../apps/api/jarvis_api/routes/chat_session_view.py#L21) |
| function | `chat_session_view` | `(session_id)` | Samtalens visningstilstand: normal, thinking eller verbose. | [src](../../../apps/api/jarvis_api/routes/chat_session_view.py#L33) |
| function | `chat_set_session_view` | `(session_id, request)` | Skift samtalens visningstilstand. Gælder fra næste runde, også midt i et svar. | [src](../../../apps/api/jarvis_api/routes/chat_session_view.py#L41) |

## `apps/api/jarvis_api/routes/chat_steer.py`
_Authenticated, optionally idempotent delivery to a visible turn._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `enqueue_steer` | `(run_id, body, access_check)` | — | [src](../../../apps/api/jarvis_api/routes/chat_steer.py#L7) |

## `apps/api/jarvis_api/routes/chat_stream_v2.py`
_POST /chat/stream/v2 — Anthropic-style SSE protokol._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `VoiceReply` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L37) |
| function | `voice_reply` | `(body)` | A spoken follow-up does not enter the ordinary single-flight tool queue. | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L44) |
| class | `RenderAckBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L62) |
| function | `_verified_render_scope` | `(request, session_id, run_id)` | — | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L72) |
| function | `_late_positive_ack_for_terminal_run` | `(location, scope, outcome)` | En positiv kvittering for et run der allerede er terminalt. | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L96) |
| function | `chat_render_ack` | `(request)` | — | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L111) |
| function | `_note_ack_udfald` | `(body, niveau, scope)` | Tre ting må ikke forveksles: (1) ACK MODTAGET (HTTP-svaret), (2) observation ACCEPTERET (aktiv tur, i hukommelsen + ticketens observation) og | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L179) |
| function | `_render_offer_stream` | `(source, request, session_id, run_id, *, terminal_subscriber=…, terminal_origin=…)` | Opt in only a verified, authorized client; capability is not identity. | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L192) |
| function | `_deferred_render_offer_stream` | `(source, request, session_id, *, stream_capability=…)` | — | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L205) |
| function | `udled_tool_scope` | `(mode, kind)` | Mode + samtalens art → tool-scope. Ren funktion, så reglen kan testes. | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L217) |
| function | `_ollama_model_tags` | `()` | Set of model names ollama currently serves. Cached 120s; fail-open (empty set). | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L258) |
| function | `_resolve_ollama_model_name` | `(model)` | Resolve a (possibly bare) ollama model name to an actually-served tag. | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L285) |
| class | `_ToolResultItem` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L305) |
| class | `_ToolResultsBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L317) |
| function | `chat_tool_results` | `(body)` | Client submits locally-executed tool results; resolve the paused visible run. | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L323) |
| class | `_WarmBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L346) |
| function | `chat_warm` | `(body)` | Varm den aktive sessions prefix i DeepSeeks cache (prewarm-on-return). | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L354) |
| function | `maybe_handle_override` | `(text, session_id)` | Owner-override (§6.3) i webchat/desk-kanalen: `!override <TOTP>` / | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L388) |
| function | `_override_v2_response` | `(reply, *, session_id, model, provider, lane)` | Byg et minimalt men protokol-korrekt v2-SSE-svar for en override-kvittering, | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L408) |
| function | `_skipped_v2_response` | `(reason, reaction, *, session_id, model, provider, lane, message_id=…, reaction_registered=…)` | Protokol-korrekt v2-SSE-svar for en sprunget tur (ingen content-blok). | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L440) |
| function | `_klient_katalog` | `(http_request)` | Klientens annoncerede UI-katalogversion (None = ingen handshake). | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L487) |
| function | `_katalog_svar` | `(http_request)` | Handshake-svar til klienten (cards|text + understøttede versioner). | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L493) |
| function | `_start_tidslinje` | `(request, session_id)` | TTFT-målingens S0. Svælger alle fejl: et måleværktøj må aldrig kunne afvise eller forsinke en besked. | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L499) |
| function | `chat_stream_v2` | `(request, http_request=…)` | Anthropic-style streaming alternative til /chat/stream. | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L513) |
| function | `_start_stream` | `(request, http_request, session_id, settings, post_key=…)` | — | [src](../../../apps/api/jarvis_api/routes/chat_stream_v2.py#L551) |

## `apps/api/jarvis_api/routes/chat_terminal_routes.py`
_Chat terminal route._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_TerminalRunBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_terminal_routes.py#L10) |
| function | `_terminal_run_sync` | `(command, cwd)` | BLOKERENDE server-side kommando-kørsel — KØRES I TRÅD. cwd contained til | [src](../../../apps/api/jarvis_api/routes/chat_terminal_routes.py#L15) |
| function | `chat_terminal_run` | `(body)` | Code-mode terminal-rude (§17), container-side: kør én kommando server-side | [src](../../../apps/api/jarvis_api/routes/chat_terminal_routes.py#L39) |

## `apps/api/jarvis_api/routes/chat_turn_timeline.py`
_Klientens egen del af TTFT-målingen: ``POST /chat/turn-timeline/client`` (jarvis-ttft-20261230)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Client` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_turn_timeline.py#L16) |
| class | `_Marks` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_turn_timeline.py#L22) |
| class | `_Matched` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_turn_timeline.py#L30) |
| class | `_Flags` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_turn_timeline.py#L36) |
| class | `TurnTimelineClientBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_turn_timeline.py#L44) |
| function | `turn_timeline_client` | `(body)` | Flet klientens måling ind i ejerens egen post. 404 når posten ikke findes for DIG (også når målingen er slukket): ingen lækage. | [src](../../../apps/api/jarvis_api/routes/chat_turn_timeline.py#L55) |

## `apps/api/jarvis_api/routes/chat_workspace_trust.py`
_Workspace-tillid som sin egen rute-flade — udskilt fra `chat.py` 3/10-2026._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `WorkspaceTrustRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/chat_workspace_trust.py#L20) |
| function | `get_workspace_trust` | `(kind=…, root=…)` | Er det aktuelle workspace betroet for den indloggede bruger? | [src](../../../apps/api/jarvis_api/routes/chat_workspace_trust.py#L27) |
| function | `list_workspace_trust` | `(kind=…)` | De mapper brugeren har betroet — grundlaget for workstation-vaelgeren. | [src](../../../apps/api/jarvis_api/routes/chat_workspace_trust.py#L36) |
| function | `set_workspace_trust` | `(request)` | Markér/afmarkér et workspace som betroet (skrive/exec-gate i code-mode). | [src](../../../apps/api/jarvis_api/routes/chat_workspace_trust.py#L49) |

## `apps/api/jarvis_api/routes/cheap_balancer.py`
_Mission Control endpoints for cheap_lane_balancer telemetry + controls._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `get_state` | `()` | Return full snapshot: pool, slot states, recent calls. | [src](../../../apps/api/jarvis_api/routes/cheap_balancer.py#L12) |
| function | `reset` | `(slot_id)` | Clear breaker, cooldown, and consecutive_failures for a slot. | [src](../../../apps/api/jarvis_api/routes/cheap_balancer.py#L19) |
| function | `disable` | `(slot_id)` | Force a slot's weight to 0 (excluded from selection until enabled). | [src](../../../apps/api/jarvis_api/routes/cheap_balancer.py#L26) |
| function | `enable` | `(slot_id)` | Restore a manually-disabled slot to selection eligibility. | [src](../../../apps/api/jarvis_api/routes/cheap_balancer.py#L33) |
| function | `refresh` | `()` | Rebuild slot pool from provider_router.json. | [src](../../../apps/api/jarvis_api/routes/cheap_balancer.py#L40) |
| function | `history` | `(timer=…, lane=…)` | Pr. udbyder+model i vinduet: kald, fejl, succesrate, latens, pris. | [src](../../../apps/api/jarvis_api/routes/cheap_balancer.py#L53) |
| function | `errors` | `(timer=…, lane=…, loft=…)` | De nyeste fejl med besked. `antal_i_vinduet` taelles separat fra loftet. | [src](../../../apps/api/jarvis_api/routes/cheap_balancer.py#L60) |
| function | `timeseries` | `(timer=…, lane=…, spand_minutter=…)` | Kald, fejl og latens pr. tidsspand. | [src](../../../apps/api/jarvis_api/routes/cheap_balancer.py#L67) |

## `apps/api/jarvis_api/routes/cheap_lane_control.py`
_Owner-only read surface for the Cheap Lane control center._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_ControlBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L37) |
| class | `_SimulationBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L45) |
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L50) |
| function | `_since` | `(hours)` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L56) |
| function | `_safe_row` | `(row)` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L60) |
| function | `_filtered_logs` | `(*, hours, provider=…, model=…, auth_profile=…, daemon=…, status=…, error_class=…, correlation_id=…, query=…, cursor=…, limit=…)` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L69) |
| function | `_export_rows` | `(*, hours)` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L93) |
| function | `_config_fingerprints` | `()` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L108) |
| function | `dashboard` | `(hours=…)` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L117) |
| function | `capacity` | `()` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L123) |
| function | `logs` | `(hours=…, provider=…, model=…, auth_profile=…, daemon=…, status=…, error_class=…, correlation_id=…, query=…, cursor=…, limit=…)` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L129) |
| function | `export_logs` | `(format=…, hours=…)` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L155) |
| function | `log_detail` | `(invocation_id)` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L177) |
| function | `diagnostics` | `()` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L186) |
| function | `audit` | `(limit=…)` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L192) |
| function | `export_diagnostics` | `(hours=…)` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L198) |
| function | `control` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L218) |
| function | `simulate` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/cheap_lane_control.py#L246) |

## `apps/api/jarvis_api/routes/companion.py`
_Companion-endpoints — Jarvis' tre ønsker til mobil-appen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `companion_presence` | `()` | Er han vågen — og hvad lavede han sidst? | [src](../../../apps/api/jarvis_api/routes/companion.py#L35) |
| function | `companion_senses` | `(limit=…)` | Sansernes Arkiv — hvad Jarvis har set i hjemmet. Kun husstanden. | [src](../../../apps/api/jarvis_api/routes/companion.py#L46) |
| function | `companion_senses_summary` | `(response)` | Antal og seneste minut fra arkivet, kun for husstanden. | [src](../../../apps/api/jarvis_api/routes/companion.py#L66) |
| function | `companion_thoughts` | `(limit=…)` | Jarvis' initiativer — også dem der blev holdt tilbage. | [src](../../../apps/api/jarvis_api/routes/companion.py#L83) |
| function | `companion_weather` | `(request, response, city=…)` | Kun en udtrykkeligt valgt by. Ingen profilplacering eller samtaletur. | [src](../../../apps/api/jarvis_api/routes/companion.py#L103) |
| function | `companion_important_mail` | `(request, response)` | Vis kun den indloggede brugers vigtige, ulæste Gmail-overskrifter. | [src](../../../apps/api/jarvis_api/routes/companion.py#L141) |

## `apps/api/jarvis_api/routes/composer_suggest_routes.py`
_`/composer/suggest` — hvad der kunne skrives videre i komponisten._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Udkast` | `` | — | [src](../../../apps/api/jarvis_api/routes/composer_suggest_routes.py#L36) |
| class | `Valg` | `` | Hvad der skete med et forslag. Se `core.runtime.db_composer_choice`. | [src](../../../apps/api/jarvis_api/routes/composer_suggest_routes.py#L46) |
| function | `suggest` | `(krop)` | Et forslag, eller tom streng. Fejler aldrig. | [src](../../../apps/api/jarvis_api/routes/composer_suggest_routes.py#L59) |
| function | `moenster` | `()` | Hvad forslaget har lært af hans valg — i klartekst. | [src](../../../apps/api/jarvis_api/routes/composer_suggest_routes.py#L79) |
| function | `choice` | `(krop)` | Registrér hvad der skete med et forslag. Fejler aldrig. | [src](../../../apps/api/jarvis_api/routes/composer_suggest_routes.py#L106) |
| class | `FollowupClaim` | `` | — | [src](../../../apps/api/jarvis_api/routes/composer_suggest_routes.py#L135) |
| function | `_followup_user` | `(session_id)` | — | [src](../../../apps/api/jarvis_api/routes/composer_suggest_routes.py#L140) |
| function | `followups_get` | `(session_id)` | — | [src](../../../apps/api/jarvis_api/routes/composer_suggest_routes.py#L152) |
| function | `followups_claim` | `(session_id, payload)` | — | [src](../../../apps/api/jarvis_api/routes/composer_suggest_routes.py#L158) |

## `apps/api/jarvis_api/routes/connectors.py`
_Connectors-API til jarvis-desk Marketplace (16. jun 2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_uid` | `()` | — | [src](../../../apps/api/jarvis_api/routes/connectors.py#L17) |
| class | `_EnabledBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/connectors.py#L22) |
| function | `get_connectors` | `()` | — | [src](../../../apps/api/jarvis_api/routes/connectors.py#L27) |
| function | `post_enabled` | `(connector_id, body)` | — | [src](../../../apps/api/jarvis_api/routes/connectors.py#L35) |
| function | `delete_connector` | `(connector_id)` | — | [src](../../../apps/api/jarvis_api/routes/connectors.py#L46) |

## `apps/api/jarvis_api/routes/cowork.py`
_Cowork-dashboard routes. Tynde — al opsamling sker i core.services.cowork_feed,_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_role_owner` | `()` | (is_owner, user_id) for den indloggede bruger. Owner afgøres af bruger- | [src](../../../apps/api/jarvis_api/routes/cowork.py#L17) |
| function | `_resolve_item` | `(item_id, decision)` | Router en godkendelses-beslutning til den rette eksisterende resolver. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L33) |
| function | `cowork_queue` | `()` | Godkendelses-kø for den indloggede bruger (owner ser alt). Bygges via | [src](../../../apps/api/jarvis_api/routes/cowork.py#L69) |
| function | `cowork_opmaerksomhed` | `()` | Tilstands-hjernen: ÉN samlet tilstand for den indloggede brugers | [src](../../../apps/api/jarvis_api/routes/cowork.py#L78) |
| function | `cowork_opmaerksomhed_set` | `(session_id)` | Brugeren har åbnet samtalen — dens «færdig»/«fejlede» forsvinder. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L88) |
| function | `cowork_side_tasks` | `(scope=…)` | Jarvis' flaggede sideopgaver. `scope=open` (standard) er de åbne; | [src](../../../apps/api/jarvis_api/routes/cowork.py#L99) |
| function | `cowork_side_task_kommentarer` | `(side_task_id, limit=…)` | Kommentartråden på én sideopgave — den fælles faglige diskussion. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L127) |
| function | `cowork_side_task_kommentar` | `(side_task_id, payload=…)` | Svar i tråden — som Bjørn, eller som Jarvis med `som="jarvis"`. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L156) |
| function | `cowork_side_tasks_stream` | `()` | SSE: ét signal når sideopgave-listen ændrer sig — i stedet for tre pollere. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L193) |
| function | `cowork_side_task_opret` | `(payload=…)` | Opret en sideopgave fra Desk — den flade Bjørn bad om 15/10-2026. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L263) |
| function | `cowork_side_task_rediger` | `(side_task_id, payload=…)` | Redigér en sideopgave der endnu ikke er taget op. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L304) |
| function | `cowork_side_task_tildel` | `(side_task_id, payload=…)` | Tildel en åben sideopgave til en agent — den flade Bjørn bad om 6/12-2026. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L349) |
| function | `cowork_side_task_status` | `(side_task_id, payload=…)` | Skift sideopgavens runtime-status; terminale opgaver kan ikke genåbnes. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L451) |
| function | `cowork_side_task_snooze` | `(side_task_id, payload=…)` | Udskyd en sideopgave til et tidspunkt — eller væk den før tid. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L481) |
| function | `cowork_side_task_skjul` | `(side_task_id, payload=…)` | Skjul eller vis en sideopgave i chatkortet — uden at lukke den. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L509) |
| function | `cowork_plans` | `()` | Planer for den indloggede bruger (owner ser alt) via cowork_feed.list_plans | [src](../../../apps/api/jarvis_api/routes/cowork.py#L533) |
| function | `cowork_todos` | `()` | Todo-feed for den indloggede bruger (owner ser alt) via | [src](../../../apps/api/jarvis_api/routes/cowork.py#L542) |
| function | `cowork_create_todo` | `(payload=…)` | Opret en cowork-todo fra payload["content"]. Owner-only (403 ellers); | [src](../../../apps/api/jarvis_api/routes/cowork.py#L554) |
| function | `cowork_set_todo_status` | `(todo_id, payload=…)` | Sæt status på en todo. Owner-only (403 ellers); status skal være en af | [src](../../../apps/api/jarvis_api/routes/cowork.py#L568) |
| function | `cowork_delete_todo` | `(todo_id)` | Slet en todo. Owner-only (403 ellers). Kalder remove_todo_anywhere i to_thread. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L582) |
| function | `cowork_set_todo_expiry` | `(todo_id, payload=…)` | Sæt (eller ryd) udløbstidspunkt på en todo fra payload["expires_at"] — tom | [src](../../../apps/api/jarvis_api/routes/cowork.py#L592) |
| function | `cowork_channels` | `()` | Kanal-status via cowork_feed.channel_status i to_thread. Owner-only (403 | [src](../../../apps/api/jarvis_api/routes/cowork.py#L605) |
| function | `cowork_agents` | `()` | Aktive dispatch-agenter (§19.5 command center). Owner-only. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L616) |
| function | `cowork_approve` | `(item_id)` | Godkend et kø-item (proposal/initiative/capability) via _resolve_item i to_thread. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L626) |
| function | `cowork_reject` | `(item_id)` | Afvis et kø-item (proposal/initiative/capability) via _resolve_item i to_thread. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L632) |
| function | `cowork_share_guard` | `()` | Ventende "privat eller del?"-beslutninger via share_guard_store.list_pending | [src](../../../apps/api/jarvis_api/routes/cowork.py#L641) |
| function | `cowork_share_guard_resolve` | `(decision_id, shared)` | Afgør en share-beslutning. shared=true → okay at dele; false → hold privat. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L653) |
| function | `cowork_ui_panel_pending` | `()` | Ventende UI-panel-åbnings-kald via ui_panel_store.list_pending i to_thread; | [src](../../../apps/api/jarvis_api/routes/cowork.py#L669) |
| function | `cowork_ui_panel_ack` | `(request_id)` | Kvittér et UI-panel-kald som håndteret via ui_panel_store.ack_panel i to_thread. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L678) |
| function | `cowork_app_dispatch_pending` | `()` | Ventende runtime→app-instruktioner via app_dispatch_store.list_pending i | [src](../../../apps/api/jarvis_api/routes/cowork.py#L691) |
| function | `cowork_app_dispatch_ack` | `(dispatch_id)` | Kvittér en app-dispatch som udført via app_dispatch_store.ack i to_thread. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L700) |
| function | `cowork_nexus_observability` | `(correlation_id=…, principal_id=…, limit=…)` | Read-only Nexus-projektion for den indloggede owner. | [src](../../../apps/api/jarvis_api/routes/cowork.py#L714) |

## `apps/api/jarvis_api/routes/desk_operations.py`
_Small Desk-facing operational routers grouped for app registration._

_(no top-level classes or functions)_

## `apps/api/jarvis_api/routes/desktop_stream.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_bruger_id` | `(krav, privilege)` | Hvem sessionen tilhører. Uden token (auth slået fra) er det ejeren. | [src](../../../apps/api/jarvis_api/routes/desktop_stream.py#L15) |
| function | `desktop_stream` | `(ws)` | Jarvis' Linux-desktop som JPEG-frames (binære beskeder) + input tilbage. | [src](../../../apps/api/jarvis_api/routes/desktop_stream.py#L38) |

## `apps/api/jarvis_api/routes/family_sharing.py`
_Fase 2 familie over API. Kun chat_document er aktiveret._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Recipient` | `` | — | [src](../../../apps/api/jarvis_api/routes/family_sharing.py#L17) |
| class | `CreateShare` | `` | — | [src](../../../apps/api/jarvis_api/routes/family_sharing.py#L22) |
| function | `_uid` | `()` | — | [src](../../../apps/api/jarvis_api/routes/family_sharing.py#L30) |
| function | `_document_source` | `(document_id, uid)` | (owner, version) fra kilden. 404 hvis ikke kalderens dokument. | [src](../../../apps/api/jarvis_api/routes/family_sharing.py#L38) |
| function | `create_share_route` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/family_sharing.py#L52) |
| function | `who_can_see_route` | `(item_id)` | — | [src](../../../apps/api/jarvis_api/routes/family_sharing.py#L69) |
| function | `access_log_route` | `(item_id=…)` | — | [src](../../../apps/api/jarvis_api/routes/family_sharing.py#L79) |
| function | `revoke_route` | `(item_id)` | — | [src](../../../apps/api/jarvis_api/routes/family_sharing.py#L88) |

## `apps/api/jarvis_api/routes/files.py`
_Udgivne filer — per bruger._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_min_mappe` | `(*, opret=…)` | Den autentificerede brugers filmappe, eller 401. | [src](../../../apps/api/jarvis_api/routes/files.py#L52) |
| function | `ensure_files_dir` | `()` | Den autentificerede brugers mappe, oprettet. Bevarer det gamle navn, | [src](../../../apps/api/jarvis_api/routes/files.py#L70) |
| class | `LinkOenske` | `` | Hvilken fil, og hvor længe. | [src](../../../apps/api/jarvis_api/routes/files.py#L76) |
| function | `udsted_link` | `(req)` | Et kortlivet signeret link til én af MINE filer. | [src](../../../apps/api/jarvis_api/routes/files.py#L88) |
| function | `download_file` | `(filename, ws=…)` | Hent én fil — min egen, eller en andens via et gyldigt signeret link. | [src](../../../apps/api/jarvis_api/routes/files.py#L124) |
| function | `list_files` | `()` | MINE filer. Aldrig nogen andens, og aldrig de gamle faelles. | [src](../../../apps/api/jarvis_api/routes/files.py#L173) |

## `apps/api/jarvis_api/routes/flade_ack_stream.py`
_Per-subscriber private render offers, never appended to the run replay log._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_er_release_ramme` | `(frame)` | Er rammen EN release (system_event, kind ``flade_surface_release``) — og ikke blot en ramme der NÆVNER ordet? | [src](../../../apps/api/jarvis_api/routes/flade_ack_stream.py#L22) |
| function | `_note_render_ack` | `(event, reason, scope, **detail)` | En afvist release-frame forsvinder ikke lydløst: journal + Centralen. | [src](../../../apps/api/jarvis_api/routes/flade_ack_stream.py#L36) |
| function | `with_deferred_private_offers` | `(source, scope, broker, *, stream_capability=…)` | Forward unbound streams without claiming an authenticated offer. | [src](../../../apps/api/jarvis_api/routes/flade_ack_stream.py#L62) |
| function | `_forbered_gate` | `(initialize, capture_generation, scope)` | ``initialize`` + ``capture_generation`` med op til tre forsøg ved en kortvarig skrivelås (``BEGIN IMMEDIATE`` på den store DB). | [src](../../../apps/api/jarvis_api/routes/flade_ack_stream.py#L76) |
| function | `with_private_offers` | `(source, scope, broker, *, terminal_subscriber=…, terminal_origin=…)` | — | [src](../../../apps/api/jarvis_api/routes/flade_ack_stream.py#L90) |

## `apps/api/jarvis_api/routes/flade_deferred_turn.py`
_Chat-fladers direkte, adresserede tool-turns._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DeferredTurnAddressBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L38) |
| class | `DeferredToolTurnBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L46) |
| class | `DeferredApprovalStatusBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L53) |
| function | `_current_user_id` | `()` | — | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L58) |
| function | `_current_workspace` | `()` | — | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L63) |
| function | `_kraev_adgang` | `(session_id)` | — | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L68) |
| function | `_source_message_belongs` | `(message_id, session_id)` | — | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L73) |
| function | `_source_message_content` | `(message_id, session_id)` | — | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L84) |
| function | `_adresse` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L99) |
| function | `_validér_adresse` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L109) |
| function | `_register_approval` | `(adresse, tool_name, arguments, raw, approval_id=…)` | Byg kortet gennem samme approval-runtime som synlige model-runs. | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L130) |
| function | `_execute_chat_tool` | `(tool_name, arguments)` | Bind chat-scope omkring BÅDE katalogopslag og udførelse. | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L165) |
| function | `_revalidate_token` | `(request, principal)` | — | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L184) |
| function | `_authorise_manifest` | `(request, adresse, workspace, body)` | — | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L208) |
| function | `flade_action_manifest` | `(body, request)` | — | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L218) |
| function | `_kort_id` | `(principal, workspace, conversation, action_id)` | Kortets id udledes af reservationen, så et nyt tryk kan finde det igen. | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L236) |
| function | `_kort_udfald` | `(kort_id)` | Hvad godkendelseskortet beviser om reservationen. | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L242) |
| function | `_standard_deferred_turn` | `(adresse, body)` | Standardstien: erklæret handling, aktuel revision, højst én udførelse. | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L267) |
| function | `flade_deferred_tool_turn` | `(body, request)` | — | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L373) |
| function | `flade_deferred_tool_status` | `(body, request)` | — | [src](../../../apps/api/jarvis_api/routes/flade_deferred_turn.py#L473) |

## `apps/api/jarvis_api/routes/flade_log.py`
_Klientlog ved renderbeslutningen — fire målepunkter, ingen guard._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FladeSnapshot` | `` | Ét øjebliksbillede af en renderbeslutning. | [src](../../../apps/api/jarvis_api/routes/flade_log.py#L65) |
| function | `_tael_i_dag_fra_halen` | `(dato, loft)` | Tæl dagens linjer bagfra — filen er kronologisk, så de ligger i halen. | [src](../../../apps/api/jarvis_api/routes/flade_log.py#L94) |
| function | `_antal_i_dag` | `()` | Antal linjer skrevet i dag — talt én gang pr. dag, ikke pr. request. | [src](../../../apps/api/jarvis_api/routes/flade_log.py#L131) |
| function | `_noter_skrivning` | `()` | Hold dagens tælling ajour uden at læse filen igen. | [src](../../../apps/api/jarvis_api/routes/flade_log.py#L142) |
| function | `_rotér_hvis_stor` | `()` | Rotér en fyldt fil væk — men kun hvis dens sidste linje er fra i går. | [src](../../../apps/api/jarvis_api/routes/flade_log.py#L150) |
| function | `flade_log` | `(snapshot)` | Modtag ét snapshot og skriv kun den tilladte kategori. Svarer altid 202. | [src](../../../apps/api/jarvis_api/routes/flade_log.py#L173) |

## `apps/api/jarvis_api/routes/flade_revision_rute.py`
_G5 lag 2: HTTP-fladen for durable flade-revisioner._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_owner_id` | `()` | Den autentificerede ejer. Samme kilde som `agent_pool_control._owner_id`. | [src](../../../apps/api/jarvis_api/routes/flade_revision_rute.py#L54) |
| class | `RevisionGem` | `` | En redigeret flades state, sendt fra klienten. | [src](../../../apps/api/jarvis_api/routes/flade_revision_rute.py#L84) |
| class | `RevisionSvar` | `` | — | [src](../../../apps/api/jarvis_api/routes/flade_revision_rute.py#L112) |
| function | `_kraev_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/flade_revision_rute.py#L120) |
| function | `_kraev_workspace` | `(navn)` | Det AUTORISEREDE workspace for denne request — ikke et felt fra kroppen. | [src](../../../apps/api/jarvis_api/routes/flade_revision_rute.py#L127) |
| function | `_afvis_fremmed_kilde` | `(session_id, besked_id, workspace, owner)` | Afvis kendte fremmede session-/beskedreferencer på tværs af workspace/ejer. | [src](../../../apps/api/jarvis_api/routes/flade_revision_rute.py#L153) |
| function | `_flade_identitet` | `(typ, binds, *, session_id, besked_id, instans)` | — | [src](../../../apps/api/jarvis_api/routes/flade_revision_rute.py#L187) |
| function | `_rate_graense` | `(owner)` | 429 når en ejer overskrider `_RATE_MAX_PR_VINDUE` skrivninger pr. `_RATE_VINDUE_S`. | [src](../../../apps/api/jarvis_api/routes/flade_revision_rute.py#L204) |
| function | `gem_flade_revision` | `(krop)` | Gem en ny revision af fladens state. | [src](../../../apps/api/jarvis_api/routes/flade_revision_rute.py#L223) |
| function | `hent_flade_revision` | `(typ, binds, session_id, besked_id, workspace=…, instans=…, revision=…)` | Hent seneste (eller en bestemt) revision for en flade. | [src](../../../apps/api/jarvis_api/routes/flade_revision_rute.py#L291) |
| function | `liste_flade_revisioner` | `(typ, binds, session_id, besked_id, workspace=…, instans=…, limit=…)` | Historikken for én flade, nyeste først — til revisionsvælgeren. | [src](../../../apps/api/jarvis_api/routes/flade_revision_rute.py#L342) |

## `apps/api/jarvis_api/routes/flade_validation.py`
_Bound input and private validation failures for surface requests._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `PrivateRevisionRoute` | `` | — | [src](../../../apps/api/jarvis_api/routes/flade_validation.py#L13) |
| method | `PrivateRevisionRoute.get_route_handler` | `(self)` | — | [src](../../../apps/api/jarvis_api/routes/flade_validation.py#L18) |
| class | `PrivateFladeLogRoute` | `` | Bound diagnostics input and never echo client-provided values. | [src](../../../apps/api/jarvis_api/routes/flade_validation.py#L41) |

## `apps/api/jarvis_api/routes/geo.py`
_HTTP-indgang til Nominatim-opslagene (PWA har ingen Electron-bro)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_label` | `(res, precise)` | Samme label som Electron-broen: «vej, by» (præcis) eller «by». | [src](../../../apps/api/jarvis_api/routes/geo.py#L18) |
| function | `geo_reverse` | `(lat=…, lon=…, precise=…)` | — | [src](../../../apps/api/jarvis_api/routes/geo.py#L27) |
| function | `geo_search` | `(q=…)` | — | [src](../../../apps/api/jarvis_api/routes/geo.py#L40) |

## `apps/api/jarvis_api/routes/git_panel.py`
_Git-panelets ruter: status, diff, stage, unstage, commit, log, push, worktrees._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_afkvot` | `(sti)` | `git status` citerer stier med mellemrum/specialtegn: "a b.txt". | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L46) |
| function | `parse_status` | `(tekst)` | `git status --porcelain=v1 --branch` → branch, tracking og filliste. | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L54) |
| function | `parse_log` | `(tekst)` | Format `%H\x1f%h\x1f%an\x1f%aI\x1f%s\x1e` → liste af commits. | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L109) |
| function | `parse_github_repo` | `(url)` | GitHub remote URL → owner/repo; andre remotes giver tom streng. | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L123) |
| function | `parse_worktrees` | `(tekst)` | `git worktree list --porcelain` → liste. Første post er hovedtræet. | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L134) |
| function | `rens_sti` | `(sti)` | Afvis stier der kunne læses som flag eller bryde ud af repoet. | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L158) |
| function | `_mål` | `(kind, root)` | Validér target → (kind, rod, uid). Container = owner + server-repo. | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L174) |
| function | `_git` | `(kind, rod, uid, *args)` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L188) |
| function | `_fejl` | `(ud, standard=…)` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L193) |
| function | `_status_sync` | `(kind, rod, uid)` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L198) |
| function | `_diff_sync` | `(kind, rod, uid, path, mode)` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L208) |
| function | `_stage_sync` | `(kind, rod, uid, paths, alle)` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L237) |
| function | `_unstage_sync` | `(kind, rod, uid, paths, alle)` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L243) |
| function | `_commit_sync` | `(kind, rod, uid, besked)` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L258) |
| function | `_log_sync` | `(kind, rod, uid, grænse)` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L281) |
| function | `_push_sync` | `(kind, rod, uid)` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L293) |
| function | `_worktrees_sync` | `(kind, rod, uid)` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L317) |
| class | `_PathsBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L330) |
| class | `_CommitBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L337) |
| class | `_PushBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L343) |
| function | `git_panel_status` | `(kind=…, root=…)` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L349) |
| function | `git_panel_diff` | `(kind=…, root=…, path=…, mode=…)` | Diff for én fil (`path`) eller samlet (uden `path`). | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L355) |
| function | `_paths_eller_alle` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L370) |
| function | `git_panel_stage` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L379) |
| function | `git_panel_unstage` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L386) |
| function | `git_panel_commit` | `(body)` | Commit KUN det staged, med serverens attribution-trailere. | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L393) |
| function | `git_panel_log` | `(kind=…, root=…, limit=…)` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L403) |
| function | `git_panel_push` | `(body)` | Push den aktuelle branch (sætter upstream til origin første gang). | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L409) |
| function | `git_panel_worktrees` | `(kind=…, root=…)` | — | [src](../../../apps/api/jarvis_api/routes/git_panel.py#L419) |

## `apps/api/jarvis_api/routes/github.py`
_Direct Desk adapter for existing GitHub PR/CI tool handlers._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `CreatePrBody` | `` | — | [src](../../../apps/api/jarvis_api/routes/github.py#L14) |
| function | `_bruger` | `()` | — | [src](../../../apps/api/jarvis_api/routes/github.py#L23) |
| function | `_result` | `(result)` | — | [src](../../../apps/api/jarvis_api/routes/github.py#L32) |
| function | `github_prs` | `(repo)` | — | [src](../../../apps/api/jarvis_api/routes/github.py#L39) |
| function | `github_ci` | `(repo, pull_number=…, commit_sha=…)` | — | [src](../../../apps/api/jarvis_api/routes/github.py#L46) |
| function | `github_create_pr` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/github.py#L54) |

## `apps/api/jarvis_api/routes/health.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `health` | `()` | — | [src](../../../apps/api/jarvis_api/routes/health.py#L11) |

## `apps/api/jarvis_api/routes/heap_profile.py`
_Heap-profil for runtime-processen: hvad der faktisk ligger i hukommelsen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kun_ejer` | `()` | — | [src](../../../apps/api/jarvis_api/routes/heap_profile.py#L50) |
| function | `_snapshot` | `(limit)` | — | [src](../../../apps/api/jarvis_api/routes/heap_profile.py#L62) |
| function | `_gc_snapshot` | `(limit=…, budget_s=…)` | Gruppér trackede objekter efter type — letvaegts, uden tracemalloc. | [src](../../../apps/api/jarvis_api/routes/heap_profile.py#L97) |
| function | `_egen_cgroup_sti` | `()` | Processens egen cgroup-sti fra /proc/self/cgroup (cgroup v2). | [src](../../../apps/api/jarvis_api/routes/heap_profile.py#L163) |
| function | `_native_memory` | `()` | Processens egne native-tal fra /proc og cgroup — uden at gætte. | [src](../../../apps/api/jarvis_api/routes/heap_profile.py#L182) |
| function | `_bytes_snapshot` | `(limit=…, budget_s=…)` | Størrelsen paa bytes/str-buffere der hænger paa trackede objekter. | [src](../../../apps/api/jarvis_api/routes/heap_profile.py#L218) |
| class | `_Mallinfo2` | `` | glibc's ``struct mallinfo2`` — ti size_t-felter i samme raekkefoelge som i C. | [src](../../../apps/api/jarvis_api/routes/heap_profile.py#L335) |
| function | `_libc` | `()` | glibc med ``malloc_info`` — None hvis biblioteket ikke findes her. | [src](../../../apps/api/jarvis_api/routes/heap_profile.py#L352) |
| function | `_malloc_info_xml` | `(libc)` | Hent glibc's malloc_info-XML gennem en memstream — intet filsystem. | [src](../../../apps/api/jarvis_api/routes/heap_profile.py#L364) |
| function | `_parse_malloc_info` | `(raw)` | Parse glibc's malloc_info-XML til i-brug vs. free pr. arena. | [src](../../../apps/api/jarvis_api/routes/heap_profile.py#L399) |
| function | `_malloc_snapshot` | `()` | glibc's egne tal: hvor meget af arenaerne er i brug, og hvor meget er spild. | [src](../../../apps/api/jarvis_api/routes/heap_profile.py#L455) |
| function | `heap_snapshot` | `(limit=…)` | — | [src](../../../apps/api/jarvis_api/routes/heap_profile.py#L494) |
| function | `heap_gc` | `(limit=…, budget_s=…)` | — | [src](../../../apps/api/jarvis_api/routes/heap_profile.py#L499) |
| function | `heap_bytes` | `(limit=…, budget_s=…)` | — | [src](../../../apps/api/jarvis_api/routes/heap_profile.py#L507) |
| function | `heap_malloc` | `()` | — | [src](../../../apps/api/jarvis_api/routes/heap_profile.py#L515) |

## `apps/api/jarvis_api/routes/interlanguage_blind.py`
_Interlanguage validation — Bjørn blind dommer UI route._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_fetch_expressions_by_peer` | `(peer_id, limit)` | Hent op til limit random expressions fra peer. | [src](../../../apps/api/jarvis_api/routes/interlanguage_blind.py#L57) |
| function | `_generate_alpha_trials` | `(session_id, mode)` | Generér 50 α-trials — 10 fra hver af 5 peers, shuffled. | [src](../../../apps/api/jarvis_api/routes/interlanguage_blind.py#L70) |
| function | `_generate_delta_trials` | `(session_id, mode, start_idx)` | Generér 25 δ-trials — anchor (jarvis) + 2 candidates (1 +JP, 1 -alone). | [src](../../../apps/api/jarvis_api/routes/interlanguage_blind.py#L91) |
| function | `_strip_peer_from_trial` | `(trial)` | Fjern peer-id og other-metadata fra trial-dict før vi sender til frontend. | [src](../../../apps/api/jarvis_api/routes/interlanguage_blind.py#L136) |
| class | `StartSessionRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/interlanguage_blind.py#L154) |
| function | `start_session` | `(body)` | Start ny blind-dommer session. | [src](../../../apps/api/jarvis_api/routes/interlanguage_blind.py#L160) |
| function | `next_trial` | `(session_id=…)` | Hent næste ubevarede trial i sessionen — uden true-peer-id leak. | [src](../../../apps/api/jarvis_api/routes/interlanguage_blind.py#L187) |
| class | `AnswerRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/interlanguage_blind.py#L195) |
| function | `submit_answer_route` | `(body)` | Submit svar. Returnerer correctness men IKKE forkert/rigtigt-besked. | [src](../../../apps/api/jarvis_api/routes/interlanguage_blind.py#L201) |
| function | `progress` | `(session_id=…)` | — | [src](../../../apps/api/jarvis_api/routes/interlanguage_blind.py#L222) |
| class | `FinishRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/interlanguage_blind.py#L226) |
| function | `finish_session` | `(body)` | — | [src](../../../apps/api/jarvis_api/routes/interlanguage_blind.py#L232) |
| function | `confusion` | `(session_id=…)` | — | [src](../../../apps/api/jarvis_api/routes/interlanguage_blind.py#L240) |
| function | `serve_phase4_ui` | `()` | Phase 4 binary blind test: jarvis_full vs jarvis_bare. | [src](../../../apps/api/jarvis_api/routes/interlanguage_blind.py#L253) |
| function | `serve_ui` | `()` | — | [src](../../../apps/api/jarvis_api/routes/interlanguage_blind.py#L269) |

## `apps/api/jarvis_api/routes/internal_discord.py`
_Internal loopback endpoint for cross-process Discord dispatch._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DispatchRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/internal_discord.py#L30) |
| function | `dispatch` | `(req, request)` | — | [src](../../../apps/api/jarvis_api/routes/internal_discord.py#L36) |

