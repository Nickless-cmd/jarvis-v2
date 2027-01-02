# `apps.api.jarvis_api.routes.04` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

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

## `apps/api/jarvis_api/routes/routine_pause_approval.py`
_Narrow HTTP boundary for server-issued Routine pause approvals._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `PrivatePauseRoute` | `` | — | [src](../../../apps/api/jarvis_api/routes/routine_pause_approval.py#L11) |
| class | `Decision` | `` | — | [src](../../../apps/api/jarvis_api/routes/routine_pause_approval.py#L20) |
| function | `_require_projection` | `()` | — | [src](../../../apps/api/jarvis_api/routes/routine_pause_approval.py#L27) |
| function | `read_approval` | `(approval_id, response)` | — | [src](../../../apps/api/jarvis_api/routes/routine_pause_approval.py#L34) |
| function | `decide_approval` | `(approval_id, decision, response)` | — | [src](../../../apps/api/jarvis_api/routes/routine_pause_approval.py#L46) |

## `apps/api/jarvis_api/routes/sensory.py`
_Sansernes Arkiv HTTP endpoints._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SensoryRecordPayload` | `` | — | [src](../../../apps/api/jarvis_api/routes/sensory.py#L23) |
| function | `list_memories` | `(modality=…, limit=…, offset=…, since=…)` | — | [src](../../../apps/api/jarvis_api/routes/sensory.py#L31) |
| function | `search_memories` | `(q=…, modality=…, limit=…)` | — | [src](../../../apps/api/jarvis_api/routes/sensory.py#L44) |
| function | `summary` | `()` | — | [src](../../../apps/api/jarvis_api/routes/sensory.py#L54) |
| function | `get_memory` | `(memory_id)` | — | [src](../../../apps/api/jarvis_api/routes/sensory.py#L59) |
| function | `record_memory` | `(payload)` | — | [src](../../../apps/api/jarvis_api/routes/sensory.py#L67) |

## `apps/api/jarvis_api/routes/speech_engine.py`
_Ephemeral owner-initiated Speech Engine relay on the single API worker._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_verified` | `(raw)` | ElevenLabs Speech Engine SDK authentication, using PyJWT. | [src](../../../apps/api/jarvis_api/routes/speech_engine.py#L38) |
| function | `_issue` | `()` | — | [src](../../../apps/api/jarvis_api/routes/speech_engine.py#L62) |
| function | `token` | `()` | — | [src](../../../apps/api/jarvis_api/routes/speech_engine.py#L89) |
| function | `_read` | `(ws, limit)` | — | [src](../../../apps/api/jarvis_api/routes/speech_engine.py#L103) |
| function | `_send` | `(ws, frame)` | — | [src](../../../apps/api/jarvis_api/routes/speech_engine.py#L116) |
| class | `_Call` | `` | — | [src](../../../apps/api/jarvis_api/routes/speech_engine.py#L121) |
| method | `_Call.drop` | `(self)` | — | [src](../../../apps/api/jarvis_api/routes/speech_engine.py#L138) |
| method | `_Call.attach` | `(self, ws, mobile)` | — | [src](../../../apps/api/jarvis_api/routes/speech_engine.py#L150) |
| method | `_Call.deliver` | `(self)` | — | [src](../../../apps/api/jarvis_api/routes/speech_engine.py#L163) |
| method | `_Call.settle` | `(self, delay)` | — | [src](../../../apps/api/jarvis_api/routes/speech_engine.py#L168) |
| method | `_Call.transcript` | `(self, frame)` | — | [src](../../../apps/api/jarvis_api/routes/speech_engine.py#L179) |
| method | `_Call.answer` | `(self, frame)` | — | [src](../../../apps/api/jarvis_api/routes/speech_engine.py#L227) |
| method | `_Call.pump` | `(self, ws, mobile)` | — | [src](../../../apps/api/jarvis_api/routes/speech_engine.py#L243) |
| function | `_connect` | `(ws, *, mobile)` | — | [src](../../../apps/api/jarvis_api/routes/speech_engine.py#L272) |
| function | `mobile_socket` | `(ws)` | — | [src](../../../apps/api/jarvis_api/routes/speech_engine.py#L333) |
| function | `provider_socket` | `(ws)` | — | [src](../../../apps/api/jarvis_api/routes/speech_engine.py#L338) |

## `apps/api/jarvis_api/routes/status.py`
_Status-endpoints til forsiden — én rig og én offentlig._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_format_uptime` | `(seconds)` | — | [src](../../../apps/api/jarvis_api/routes/status.py#L36) |
| function | `_running_commit` | `()` | Commit-SHA læst én gang (første kald). Kun til den rige /status. | [src](../../../apps/api/jarvis_api/routes/status.py#L51) |
| function | `_daemon_count` | `()` | — | [src](../../../apps/api/jarvis_api/routes/status.py#L59) |
| function | `_visible_model_label` | `()` | — | [src](../../../apps/api/jarvis_api/routes/status.py#L67) |
| function | `status` | `()` | Den RIGE status. Kræver token — bærer model og daemons. | [src](../../../apps/api/jarvis_api/routes/status.py#L77) |
| function | `status_public` | `()` | Den OFFENTLIGE status: online + uptime, intet andet. | [src](../../../apps/api/jarvis_api/routes/status.py#L92) |

## `apps/api/jarvis_api/routes/system_health.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `system_health` | `()` | — | [src](../../../apps/api/jarvis_api/routes/system_health.py#L19) |
| function | `system_git` | `()` | Return current git branch and diff stats (insertions/deletions since HEAD). | [src](../../../apps/api/jarvis_api/routes/system_health.py#L39) |
| class | `CommitRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/system_health.py#L85) |
| function | `system_git_commit` | `(body)` | Stage tracked changes and commit with the given message. | [src](../../../apps/api/jarvis_api/routes/system_health.py#L90) |

## `apps/api/jarvis_api/routes/tool_hooks.py`
_Owner-facing read/reload surface for configured shell hooks and their JSONL log._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_log_metadata` | `()` | — | [src](../../../apps/api/jarvis_api/routes/tool_hooks.py#L17) |
| function | `_timestamp` | `(entry)` | — | [src](../../../apps/api/jarvis_api/routes/tool_hooks.py#L33) |
| function | `_confinement` | `(entry)` | — | [src](../../../apps/api/jarvis_api/routes/tool_hooks.py#L46) |
| function | `_normalise_entry` | `(entry)` | — | [src](../../../apps/api/jarvis_api/routes/tool_hooks.py#L58) |
| function | `_coverage` | `(entries)` | — | [src](../../../apps/api/jarvis_api/routes/tool_hooks.py#L75) |
| function | `_read_entries` | `()` | — | [src](../../../apps/api/jarvis_api/routes/tool_hooks.py#L91) |
| function | `get_tool_hooks` | `()` | — | [src](../../../apps/api/jarvis_api/routes/tool_hooks.py#L114) |
| function | `reload_tool_hooks` | `()` | — | [src](../../../apps/api/jarvis_api/routes/tool_hooks.py#L120) |
| function | `get_tool_hook_log` | `(limit=…)` | — | [src](../../../apps/api/jarvis_api/routes/tool_hooks.py#L126) |
| function | `get_tool_hook_config` | `()` | Det rå dokument redigeringen arbejder på — med kommandoerne. | [src](../../../apps/api/jarvis_api/routes/tool_hooks.py#L138) |
| function | `_kraev_ejer` | `()` | En hook-regel er en shell-kommando på hvert tool-kald — kun ejeren rører den. | [src](../../../apps/api/jarvis_api/routes/tool_hooks.py#L144) |
| class | `HookRule` | `` | — | [src](../../../apps/api/jarvis_api/routes/tool_hooks.py#L158) |
| class | `HooksConfigBody` | `` | Body for gem og tør-kørsel. | [src](../../../apps/api/jarvis_api/routes/tool_hooks.py#L167) |
| function | `put_tool_hooks` | `(body)` | Erstat hook-konfigurationen. Validering sker før filen røres. | [src](../../../apps/api/jarvis_api/routes/tool_hooks.py#L185) |
| function | `validate_tool_hooks` | `(body)` | Tør kørsel: svarer hvad der ville fejle, uden at skrive noget. | [src](../../../apps/api/jarvis_api/routes/tool_hooks.py#L202) |

## `apps/api/jarvis_api/routes/tool_router.py`
_MC observability for tool_router._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_bucket_count` | `(values, n_buckets=…)` | — | [src](../../../apps/api/jarvis_api/routes/tool_router.py#L14) |
| function | `get_state` | `()` | — | [src](../../../apps/api/jarvis_api/routes/tool_router.py#L25) |

## `apps/api/jarvis_api/routes/totp.py`
_TOTP-setup — hver bruger sætter sin EGEN anden faktor._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_bruger_eller_403` | `()` | Returnér den indloggede bruger. Ubundet (no-auth) → owner. | [src](../../../apps/api/jarvis_api/routes/totp.py#L43) |
| function | `totp_status` | `()` | — | [src](../../../apps/api/jarvis_api/routes/totp.py#L62) |
| function | `_do_setup` | `()` | — | [src](../../../apps/api/jarvis_api/routes/totp.py#L67) |
| function | `totp_setup` | `()` | Generér + gem en ny TOTP-seed for den indloggede bruger. Returnér secret | [src](../../../apps/api/jarvis_api/routes/totp.py#L84) |
| function | `totp_revoke` | `()` | Fjern kalderens EGEN TOTP-seed (deaktivér til ny setup, §9 kompromittering). | [src](../../../apps/api/jarvis_api/routes/totp.py#L92) |

## `apps/api/jarvis_api/routes/transcribe.py`
_POST /transcribe — diktering-transskription til jarvis-desk's mic-knap._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `transcribe` | `(file, response, language=…, provider=…)` | — | [src](../../../apps/api/jarvis_api/routes/transcribe.py#L21) |

## `apps/api/jarvis_api/routes/tts.py`
_MP3 synthesis. Mobile auto selects Danish ElevenLabs then OpenAI._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_elevenlabs_voice_id` | `()` | Jarvis' stemme-id — ÉT sted, nemlig i voice-skillen. | [src](../../../apps/api/jarvis_api/routes/tts.py#L23) |
| class | `TTSRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/tts.py#L41) |
| function | `_elevenlabs_preferred` | `()` | Runtime-flag så credits kan spares uden kode-ændring. Default True (ElevenLabs primær). | [src](../../../apps/api/jarvis_api/routes/tts.py#L67) |
| function | `_synthesize_elevenlabs_bytes` | `(text, *, mobile=…)` | Jarvis' stemme. Mobilen har kort timeout og dansk udtale. | [src](../../../apps/api/jarvis_api/routes/tts.py#L79) |
| function | `_openai_speech` | `(text)` | — | [src](../../../apps/api/jarvis_api/routes/tts.py#L94) |
| function | `synthesize` | `(req)` | Synthesize text into MP3 with the configured provider and fallbacks. | [src](../../../apps/api/jarvis_api/routes/tts.py#L118) |
| function | `list_voices` | `(lang=…)` | List available Edge-TTS voices, optionally filtered by language tag. | [src](../../../apps/api/jarvis_api/routes/tts.py#L195) |

## `apps/api/jarvis_api/routes/ui_view_requests.py`
_`GET /ui/view-requests/pending` og `POST /ui/view-requests/{id}/svar`._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ViewSvar` | `` | — | [src](../../../apps/api/jarvis_api/routes/ui_view_requests.py#L22) |
| function | `_ventende` | `()` | — | [src](../../../apps/api/jarvis_api/routes/ui_view_requests.py#L26) |
| function | `view_requests_pending` | `()` | Ubesvarede visnings-forespørgsler for samtaler brugeren må røre. | [src](../../../apps/api/jarvis_api/routes/ui_view_requests.py#L36) |
| function | `view_request_svar` | `(request_id, body)` | Desk's svar. Kun det første svar tæller. | [src](../../../apps/api/jarvis_api/routes/ui_view_requests.py#L42) |

## `apps/api/jarvis_api/routes/users.py`
_Owner-only user-administration (spec 2026-06-15 §4/§6). CRUD + GDPR-erasure._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `PatchUserReq` | `` | — | [src](../../../apps/api/jarvis_api/routes/users.py#L20) |
| class | `DeleteUserReq` | `` | — | [src](../../../apps/api/jarvis_api/routes/users.py#L30) |
| function | `list_all` | `(claims=…)` | — | [src](../../../apps/api/jarvis_api/routes/users.py#L35) |
| function | `get_one` | `(user_id, claims=…)` | — | [src](../../../apps/api/jarvis_api/routes/users.py#L40) |
| function | `patch_one` | `(user_id, req, claims=…)` | — | [src](../../../apps/api/jarvis_api/routes/users.py#L48) |
| function | `delete_one` | `(user_id, req, claims=…)` | — | [src](../../../apps/api/jarvis_api/routes/users.py#L94) |

## `apps/api/jarvis_api/routes/visning.py`
_Visning — serverer et lokalt billede til desk' rækkevisning._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_gammelt_analysebillede` | `(sti, besked_id, tool_use_id)` | Allow one old temp image only when the stored tool call names that path. | [src](../../../apps/api/jarvis_api/routes/visning.py#L66) |
| function | `vis_billede` | `(request, sti=…, besked_id=…, tool_use_id=…, attachment_id=…, session_id=…)` | — | [src](../../../apps/api/jarvis_api/routes/visning.py#L104) |

## `apps/api/jarvis_api/routes/voice_live.py`
_POST /voice/samtale — åbn en ægte stemme-samtale med Jarvis (LiveKit/WebRTC)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SamtaleRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/voice_live.py#L49) |
| function | `_livekit_noegler` | `()` | — | [src](../../../apps/api/jarvis_api/routes/voice_live.py#L53) |
| function | `livekit_billet` | `(api_key, api_secret, *, identitet, rum, navn=…, admin=…, ttl=…)` | LiveKit-adgangsbillet (JWT HS256, LiveKits eget format). | [src](../../../apps/api/jarvis_api/routes/voice_live.py#L61) |
| function | `_send_agent` | `(api_key, api_secret, rum, metadata)` | Bed LiveKit sende voice-agenten ind i rummet med sin hemmelige metadata. | [src](../../../apps/api/jarvis_api/routes/voice_live.py#L75) |
| function | `aabn_samtale` | `(body, request)` | — | [src](../../../apps/api/jarvis_api/routes/voice_live.py#L91) |

## `apps/api/jarvis_api/routes/widgets_live.py`
_Levende ressource-bro for flader: klienten ejer forbindelsen, fladen ser intet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/widgets_live.py#L47) |
| function | `_system_snapshot` | `()` | Én laesning af systemets tilstand. | [src](../../../apps/api/jarvis_api/routes/widgets_live.py#L59) |
| function | `_pilot_system_snapshot` | `()` | Fixed host metrics only; no unscoped tool or user-derived text. | [src](../../../apps/api/jarvis_api/routes/widgets_live.py#L116) |
| function | `_visible_runs_snapshot` | `()` | Seneste synlige runs fra runtime-DB'en, inklusive igangvaerende. | [src](../../../apps/api/jarvis_api/routes/widgets_live.py#L139) |
| function | `_heartbeat_snapshot` | `()` | Den persistente heartbeat-tilstand uden at udloese et tick. | [src](../../../apps/api/jarvis_api/routes/widgets_live.py#L149) |
| function | `_agents_snapshot` | `()` | Ejerens agentstatus fra DB-projektionen. Ren laesning — ingen modelkald. | [src](../../../apps/api/jarvis_api/routes/widgets_live.py#L159) |
| function | `_revision_for` | `(kilde, snapshot)` | — | [src](../../../apps/api/jarvis_api/routes/widgets_live.py#L215) |
| function | `_pilot_revision_for` | `(principal, workspace, source, snapshot)` | — | [src](../../../apps/api/jarvis_api/routes/widgets_live.py#L226) |
| function | `widgets_live` | `(kilde, interval_s=…, instans=…, attachment=…, epoch=…, siden_revision=…, request=…)` | SSE: strukturerede opdateringer fra en autoriseret kilde. Owner-only. | [src](../../../apps/api/jarvis_api/routes/widgets_live.py#L242) |

## `apps/api/jarvis_api/routes/workbench.py`
_Ruter til de værktøjer der blev bygget 6/9 men aldrig kunne nås fra en app._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kraev_owner` | `(hvad)` | — | [src](../../../apps/api/jarvis_api/routes/workbench.py#L26) |
| function | `_session_id` | `(payload=…, *, kraev=…)` | — | [src](../../../apps/api/jarvis_api/routes/workbench.py#L32) |
| function | `operator_channel_status` | `(session_id=…)` | Er kanalen åben, og hvor længe endnu? Læse-kun, ingen owner-gate. | [src](../../../apps/api/jarvis_api/routes/workbench.py#L52) |
| function | `operator_channel_open` | `(payload=…)` | Owner-only: åbn kanalen. Herefter kører bash på Bjørns maskine. | [src](../../../apps/api/jarvis_api/routes/workbench.py#L60) |
| function | `operator_channel_close` | `(payload=…)` | — | [src](../../../apps/api/jarvis_api/routes/workbench.py#L69) |
| function | `checkpoints_list` | `(session_id=…)` | Hvad kan fortrydes? Nyeste først. | [src](../../../apps/api/jarvis_api/routes/workbench.py#L79) |
| function | `checkpoints_rollback` | `(payload=…)` | Owner-only: rul den seneste redigeringsrunde tilbage som helhed. | [src](../../../apps/api/jarvis_api/routes/workbench.py#L96) |
| function | `undo_message_edits` | `(message_id, payload=…)` | Owner-only: restore only this message's recorded file writes. | [src](../../../apps/api/jarvis_api/routes/workbench.py#L108) |
| function | `switches_status` | `()` | Tilstand for de to kontakter der styrer runtime-adfærd fra UI'et. | [src](../../../apps/api/jarvis_api/routes/workbench.py#L121) |
| function | `switch_set` | `(navn, payload=…)` | Owner-only: tænd/sluk `bash_sandbox` eller `env_block`. Body: {enabled: bool}. | [src](../../../apps/api/jarvis_api/routes/workbench.py#L135) |
| function | `context_summary` | `(session_id=…)` | Hvad gik der ind i sidste tur? Filer, kilder, størrelse. | [src](../../../apps/api/jarvis_api/routes/workbench.py#L160) |

