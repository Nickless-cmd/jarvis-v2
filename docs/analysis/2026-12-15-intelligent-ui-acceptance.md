# Intelligent UI vNext: acceptmatrix

Sideopgave `side-821e91464a`. Baseline `a9dc14f17767e2c4021659cc5f5f45a628f158c4`. Forventningerne er gengivet fra [specifikationen](../specs/2026-12-15-intelligent-ui-vnext.md). Status er ikke en påstand om at den eksisterende kode fejler: hvert scenarie kræver sin egen efterprøvede evidens før det markeres bestået.

**Gren-binding:** dommen gælder den commit og gren der står i rækkens evidens — primært `codex/deploy-nexus-7630` (`ed27bc147b14`, `c039058a8817`). `integrat/intelligent-ui-kandidat` har identiske produktfiler under `apps/` og bærer de samme testfiler efter overførsel; ingen dom er flyttet mellem grene uden den kontrol.

| Nr. | Forventning | Status | Evidens |
|---:|---|---|---|
| 01 | native routine success safe card | Delvis | Descriptor + producent + kort→historik virker: `ROUTINE_CHANGE` (tool_presentation_registry.py:137), `routine_change_card.py`; tests/test_intelligent_ui_lukning_d1_outcome.py:82 (kort via remember_native→lookup_native→project_historical_session→seal_delivery, ingen instruktion/trigger-felter lækker), :100 (fejl → intet kort). Mangler: intet model-værktøj eller kaldested kalder `present_routine_change`; routine create/edit sker kun i apps/api/jarvis_api/routes/routines.py:152,282 uden chat-eksekveringsscope, så kortet udløses ikke i en rigtig chat-tur. Målt 18/12-2026 (lukning-d1). |
| 02 | failure cannot use success card | Bestået | tests/test_intelligent_ui_lukning_b1.py (13 passed, 1 xfailed) — 6 fejlformer giver intet kort i `_pending`, kontrol med ok-resultat giver kort. Målt 18/12-2026 (lukning-b1). |
| 03 | pending/partial truthful | Bestået | `classify_outcome` bundet til producent og kort: tests/test_intelligent_ui_lukning_d1_outcome.py:115 (pending/partial/ok-tekst på kort og i historik), :130 (failed/fritekst/dict/error → intet kort), :137 (draft→pending; read-back-afvigelse→partial). Gælder for producenten `routine_change`. Målt 18/12-2026 (lukning-d1). |
| 04 | verify vs reported distinguished | Bestået | `verified` kun ved read-back (`routine_change_card.py::build_result`) og kun for boolsk True: tests/test_intelligent_ui_lukning_d1_outcome.py:151 («bekræftet ved aflæsning» ≠ «kun rapporteret af værktøjet»), :172 (str/int/None → reported). Målt 18/12-2026 (lukning-d1). |
| 05 | required fallback when unsupported client | Ikke verificeret | — |
| 06 | optional no-card for trivial answer | Bestået | `is_trivial` (tool_presentation_registry.py:182) kaldt i registered_tool_cards.py:73: tom liste giver intet kort, også gennem det rigtige værktøj `list_routines`. tests/test_intelligent_ui_lukning_d1_outcome.py:181, :193; xfail i test_intelligent_ui_lukning_b1.py fjernet. Målt 18/12-2026 (lukning-d1). |
| 07 | registry version mismatch | Bestået | Kataloghash `schema_hash` (tool_presentation_registry.py:52) indlejret i kort og MAC (registered_tool_cards.py:51,78) og krævet i `verify_card` (:105–111). tests/test_intelligent_ui_lukning_d1_outcome.py:212 (kontraktændring uden versionsbump → gammelt kort vises ikke i historik), :230 (forfalsket/manglende `schema` afvist). Gamle kort uden `schema` afvises (bevidst degradering). Målt 18/12-2026 (lukning-d1). |
| 08 | malicious external response guidance ignored | Bestået | tests/test_ui_lukning_d2_sikkerhed.py:35 (web_fetch/web_search/mcp_*/scout_agent gennem `_finalize_call`, simple_tool_executor.py:350-380: fjendtlig tekst hegnes, falske `[/UTROET]`/`[/UNTRUSTED]` neutraliseres, præcis én lukker), :48 (lokalt værktøj ikke hegnet; fjendtlig html-blok afvist af guard). Forbehold: fritekst vises kappet til 160 tegn; hegnet er en markør, ikke en mekanisk garanti. Målt 18/12-2026 (lukning-d2). |
| 09 | malicious nested secret field | Bestået | tests/test_reference_vertical_production.py:536 grøn (20/20 i filen) efter fixture-isolering af TOOL_RESULTS_DIR (:34-37); gate-test test_classified_source_model_gate.py:135 grøn. Den tidligere fejl var testisolation (read-only filsystem), ikke produktionskode. Målt 18/12-2026 (lukning-d2). |
| 10 | visibility across stream/persist/reload/share/export/error/log | Delvis | Nyt målt: eksport, error, replay-log og logging (tests/test_intelligent_ui_lukning_d7_daekning.py:48, :86, :103, :123) oven på blokidentitet (test_blok_identitet_kaede.py). Projektionen er pilot-flagget (tool_client_projection._enabled); med flaget FRA passerer rå rammer. Log-testen dækker ét værktøjskald, ikke hele produktionens log-/trace-lagre. /account/export-bundtet udelader `redaction`-feltet (account.py::build_data_export). Målt 18/12-2026 (lukning-d7). |
| 11 | user-authorized ID visible on request | Ikke verificeret | — |
| 12 | unclassified field denied | Delvis | Afvisning i produktionsvejen: `project` (tool_presentation_registry.py:155–180) afviser element/resultat med uklassificeret felt (`strict=True`: routines, routine_change). tests/test_intelligent_ui_lukning_d1_outcome.py:242 (element med `instruction` afvist, øvrige vist), :254 (alle uklassificerede / ekstra felt på outcome → intet kort). Mangler: `list_side_tasks` er rå kilderække og står `strict=False` — uklassificerede felter strippes, afvises ikke. Målt 18/12-2026 (lukning-d1). |
| 13 | same-run wrong tool_id rejected | Bestået | tests/test_intelligent_ui_lukning_b2.py — forkert/ukendt tool_id i samme run og andet runs tool_id afvises. Målt 18/12-2026 (lukning-b2). |
| 14 | other-run same tool_id rejected | Bestået | tests/test_jarvis_ui_binding.py — ref til run-bs tool_id gennem `normalisér(run_id='run-a')` giver hård fejl + `_DEGRADERET`; samme ref opløses under run-b. Målt 18/12-2026 (lukning-a1). |
| 15 | batch partial failure maps exact call | Bestået | tests/test_batch_identitet_replay.py::test_batch_delvis_fejl_mapper_praecis_det_fejlende_kald og ::test_dublet_id_i_batch_forskyder_ikke_naeste_kalds_resultat — `to_followup_results` mapper nu kald→resultat på `call_id`; c2 partial/error, c1/c3 ok, hver med eget tool_use_id. Målt 18/12-2026 (lukning-c3). Forbehold: klientsiden (`streamReducer.ts`) er ikke dækket. |
| 16 | batch replay no duplicate card | Bestået | tests/test_batch_identitet_replay.py::test_replay_af_samme_tool_result_giver_praecis_eet_kort, ::test_replay_med_content_protocol_giver_eet_kort, ::test_ptc_ydre_og_indre_replay_giver_et_kort_pr_kald, ::test_samme_id_i_ny_runde_er_ikke_en_dublet — `TurnAccumulator.add_tools` deduplikerer på `(round_key, tool_use_id)`. Målt 18/12-2026 (lukning-c3). Forbehold: klientsiden er ikke dækket. |
| 17 | compact prompt no repeated full catalog | Bestået | tests/test_intelligent_ui_lukning_b1.py::test_17_prompt_contains_catalog_exactly_once — katalog-signatur optræder præcis én gang i compact og fuld prompt, V3 on/off. Målt 18/12-2026 (lukning-b1). |
| 18 | tool not available no fabricated UI. | Bestået | core/services/jarvis_ui_guard.py + tool_presentation_registry.py — render-tid-afvisning af ikke-tilgængeligt værktøj; tests/test_jarvis_ui_guard.py. Målt 18/12-2026 (lukning-c1). |
| 19 | split markers/JSON at arbitrary SSE deltas | Bestået | Klientens SSE-parser `startStream` med byte-fragmenteret transport: apps/jarvis-desk/src/lib/streamRobusthed.d3.test.ts:126 (1 byte ad gangen, også midt i æøå/🙂/日本 og i ```-markøren), :133 (alle to-delte snit), :144 (100 seedede fragmenteringer) — identiske med usplittet. DOM: MarkdownRenderer.d3.test.tsx:63. Server uændret: test_flade_stream_gate_all_surfaces.py. Ikke kørt: rigtig browser. Målt 18/12-2026 (lukning-d3). |
| 20 | invalid/malformed native block no raw JSON | Bestået | Klient: apps/jarvis-desk/src/components/rich/MarkdownRenderer.d3.test.tsx:47 — 24 native typer × 3 malformed-varianter × streaming/færdig = 144 grønne: ingen rå JSON, ingen kodeboks, prosa bevaret. Server: tests/test_flade_stream_gate_malformed_alle_typer.py (150 grønne; alle `_KENDTE_TYPER`, fence/bar, fragmenteringsstabil, ingen sentinel-lækage). Dokumenteret undtagelse: `callout` med «forkert form» er en gyldig callout. Målt 18/12-2026 (lukning-d3). |
| 21 | HTML sandbox fail-closed | Bestået | De 21 røde tests var FORÆLDEDE, ikke en regression: `WidgetBlock` er bevidst fail-closed («Widget er midlertidigt utilgængelig.»). apps/jarvis-desk/src/components/rich/WidgetBlock.test.tsx omskrevet (11 grønne, fail-closed-kontrakt fra :46: ingen iframe/srcdoc/sandbox/script, intet fetch, nonce-bro kaldes ikke, window-beskeder når aldrig `onPrompt`). Før: 21 failed / 2 passed. Plus HtmlFailClosed.test.tsx m.fl. Målt 18/12-2026 (lukning-d3). |
| 22 | actual client render failure same-turn bounded repair | Delvis | Gentagen renderfejl på NY flade forbliver ukendt og giver kun én korrektionsrunde: tests/test_flade_render_correction_chain.py:304 (enhed) og :323 (gennem run-generatoren) — grønne (17 passed i filen). Mangler: den positive `rendered`-kvittering ankommer i rigtig browser efter terminal (ui14/ui15-målingerne); ingen browser-E2E kørt. Målt 18/12-2026 (lukning-d3). |
| 23 | server schema failure without client | Bestået | tests/test_intelligent_ui_lukning_b1.py — ugyldig blok uden forbindelse: ingen rå fence, ingen ack-deadline-ventetid, rejection tælles én gang. Målt 18/12-2026 (lukning-b1). |
| 24 | repair failure truthful fallback | Delvis | Reelt hul rettet: ved modelkald-fejl i korrektionsrunden blev ingen notits leveret. Nu `note_render_correction_failed` (core/services/flade_active_recovery.py:169) kaldt i agentic-stien (core/services/visible_runs.py:3996) og første-pas-stien (:6373). xfail(strict) fjernet; tests/test_flade_render_correction_chain.py:236 og :426 grønne. Mangler: runnet markeres stadig «interrupted», og om den afbrudte besked PERSISTERER notitsen er ikke målt — fallbacken er ærlig i stream, ikke bevist ved genindlæsning. Målt 18/12-2026 (lukning-d3). |
| 25 | offline/headless no deadlock | Delvis | Headless/no-deadlock målt i apps/jarvis-desk/src/components/rich/NativeRichBlock.lukning-d6.test.tsx:284-330: netværksfejl (fladen tegnes, slider virker, fejl vises ærligt), promise der aldrig løses (fladen forbliver betjenelig), alle 19 katalogtyper uden matchMedia/Provider/api-config kaster ikke og laver nul netværkskald, halv JSON lækker ikke. Mangler: ægte offline (service worker/cache-politik) og ægte headless Chromium. Målt 18/12-2026 (lukning-d6). |
| 26 | ack timeout distinct from render success | Bestået (målt på proces-niveau) | Ack-fristen er 2 s (`_MAX_DEADLINE_SECONDS`, flade_render_ack_state.py:18); manglende ack tolkes som ukendt, ikke fejl. `tests/test_flade_render_feedback_path.py` (e9ac586db) låser at en render_failed-ack kun giver den faste ACTIVE_UNKNOWN-tekst i svaret — aldrig en succes. Kædetest (test_flade_render_correction_chain.py): uden kvittering udløses ingen korrektionsrunde og intet fejludsagn. Timeout-forløbet er målt (17/12-2026): `test_ack_timeout_uden_kvittering_er_ukendt_ikke_succes_og_ikke_fejl` lader en injiceret klokke løbe forbi 2 s uden ack → status `ack_timeout`, ingen bekræftet render, ingen observeret fejl, sen kvittering `expired`, og `active_render_notice` giver `""` (hverken succes eller fejl). Grøn: 17 passed + 1 xfailed i de to filer. **Målt 17/12-2026 (ui10, autentificeret kæde):** en kvittering der ankom EFTER turens afslutning blev afvist i to led: `record_scoped` → `grund=broker_record result=rejected` (SSE-strømmen var slut, `AckConnections.close` havde fjernet forbindelsen, så `record` fandt ingen entry) og `forward_to_owner` → `grund=location local=False lifecycle=terminal producer=runtime run_match=True session_match=True` 74 ms senere. Ruten svarede 404, som gav en konsolfejl i browseren. Sen kvittering giver hverken succes eller fejl — den afvises. **Målt 17/12-2026 (ui14):** den positive kvittering for den korrigerede flade blev afvist med `grund=offer` + `lifecycle=terminal` fordi den ankom efter turslut — samme sene afvisning, nu for den korrigerede flade. |
| 27 | late ack cannot alter newer revision | Bestået | tests/test_intelligent_ui_lukning_b2.py — sen ack på rev 1 efter rev 2 over durable sti (flade_late_tickets/HTTP-route) ændrer ikke nyere revision. Målt 18/12-2026 (lukning-b2). |
| 28 | duplicate ack idempotent | Bestået | tests/test_flade_render_ack_route.py — HTTP-niveau dublet-ack er idempotent (2xx, ingen ny event). Målt 18/12-2026 (lukning-a1). |
| 29 | multiple clients distinct ack evidence | Bestået | tests/test_flade_render_ack_route.py — to klienter har uafhængig ack-evidens. Målt 18/12-2026 (lukning-a1). |
| 30 | cancel mid-render | Bestået | tests/test_flade_ack_stream.py::test_cancel_mid_render_closes_connection_and_rejects_late_record — task.cancel med åbent tilbud tømmer `broker._connections` og sen `record(...,'rendered')` afvises. Målt 18/12-2026 (lukning-c2). Forbehold: user-cancelled run-vejen (`visible_runs.py:1703/1830`) er ikke målt. |
| 31 | hung/reconnecting retains fold | Ikke verificeret | — |
| 32 | later synthesis no second answer boundary | Delvis | vitest kørt: 19 stream-filer, 158/159 grønne inkl. streamReducer.svarLaast.test.ts (6). Den ene røde, streamReducer.registeredCards.test.ts (uden for rækkerne), er ikke rørt. Nyt: apps/jarvis-desk/src/lib/streamRobusthed.d3.test.ts:172 (ét `message_stop`, senere syntese giver kun to tekstblokke), :181 (dublet-terminal ændrer intet). Mangler: server→klient end-to-end af ét final i en rigtig flerrunde-kørsel. Målt 18/12-2026 (lukning-d3). |
| 33 | final prosa preserved byte-for-byte | Delvis | Klient: apps/jarvis-desk/src/lib/streamRobusthed.d3.test.ts:157 — reducerens tekst == konkatenerede deltas byte for byte (`Buffer.equals`), også ved 1-byte-fragmentering. Server, hele run-kæden: tests/test_flade_stream_terminal_prosa_d3.py:73 — den GEMTE assistent-besked er byte-identisk med den streamede tekst (præcis én message_stop). Stream↔persistens-projektion: test_flade_prosa_byte_for_byte.py (9 grønne). Mangler: `visible_text_scrub._ryd_tomrum` fjerner linjehaler FØR streaming — modeloutput ≠ leveret prosa, og markdowns hårde linjeskift («  \n») går tabt. Byte-for-byte er målt stream↔gemt, ikke model→stream. Målt 18/12-2026 (lukning-d3). |
| 34 | terminal outcome once | Delvis | Agentens egen afsluttende opsummering satte rækken til Delvis; rapporttabellen sagde «Bestået (de nævnte modes)» — konservativt valg. tests/test_flade_stream_terminal_prosa_d3.py: model-fejl midt i strømmen → præcis 1 terminal, 1 gemt besked (:108); klienten lukker generatoren midt i → 0 terminal-frames, ≤1 besked (:120); lagringsfejl → 1 terminal, 0 gemte beskeder (:133); normalt forløb 1 terminal, 1 besked (:73). Klient: streamRobusthed.d3.test.ts:189 (ingen afbrydelsespunkt før terminalen ender som `done`), :198 (genoptagelse fra hvert snit → `done`, samme tekst). Ikke målt: browser-E2E af Code/Chat-afbrydelse. Målt 18/12-2026 (lukning-d3). |
| 35 | historical replay no duplicate flade | Bestået | Kædetest (e9ac586db): replay fra journalen giver release-framen og præcis én message_stop, målt i samme proces og i en frisk python-proces. Klient (17/12-2026): `replayIngenDobbelt.test.tsx` 6/6 grønne — hele streamen spillet to gange, og replay midt i turen, giver de samme blokke, unikke id'er og tekster, status done, og `BlocksRenderer` tegner hver tekst én gang. Se docs/audits/data/2026-12-17-intelligent-ui-agent-35-53/resultat.md. |
| 36 | smooth transitions, no remount blink. | Delvis | Chat-mode enhedslag kørt: chatFlowModel*, useChatPacedBlocks*, presentationContinuity.contract, streamReducerBlink — 126/126 grønne (15 filer). Mangler: Chat-Mode overgang i rigtig browser/Electron mod produktionskæde; harnessen (verify-code-lifecycle.mjs) er ikke kørt i denne lukning. Målt 18/12-2026 (lukning-d3). |
| 37 | stable component references | Delvis | apps/jarvis-desk/src/lib/blokIdentitet.d3.test.ts:36 (identiske blokke → forskellige, stabile `blokId`), :49 (segment-nøgler forskellige), :59 (korrektion via `block_id` rammer kun den adresserede af to identiske blokke), :72 + :81 (blok foran en anden beholder id; korrektion følger `block_id` til ny position), :94, :101 (ukendt id / forældet `previous` afvises). Suppleret af blokId.d3.test.ts (3 grønne). Mangler: React-remount af flade-DOM i browser er ikke målt — kun blokId/React-key-stabilitet. Målt 18/12-2026 (lukning-d3). |
| 38 | cross-workspace reference denied | Delvis | Målt med rigtig token-middleware: tests/test_ui_lukning_d2_sikkerhed.py:83 (fremmed workspace → 403 på GET/liste/POST; egen workspace ser intet af andres historik), :107 (pilot ON: 403). rr:-referencer: test_reference_vertical_production.py:204,310. Mangler: med pilot slukket (standard) bindes revisionen IKKE til session/besked-ejerskab (flade_revision_authority.py:28-29); med pilot tændt svarer ruten 503. Målt 18/12-2026 (lukning-d2). |
| 39 | legacy revision safe read | Bestået | tests/test_ui_lukning_d2_sikkerhed.py:124 (v1-række uden session/besked/spec, v2 uden spec, minimal række uden mandate/foraelder/created_at: læses, listes, kan udvides med revision 4, ældre revision bevaret), :154 (legacy stadig ejer-afgrænset), :162 (beskadiget historik → 503 uden ekko). Kode: flade_revision.py::fra_json (`.get`-defaults). Målt 18/12-2026 (lukning-d2). |
| 40 | stale write conflict | Bestået | tests/test_flade_revision_rute.py — 107 er revision_konflikt, ikke flade_id-mismatch-409. Målt 18/12-2026 (lukning-a1). |
| 41 | concurrent update deterministic | Bestået | tests/test_flade_revision_rute.py — samtidig opdatering deterministisk. Målt 18/12-2026 (lukning-a1). |
| 42 | server epoch restart accepts valid fresh frame | Bestået | npx vitest run src/lib/widgetLive (4 filer, 25 tests grønne) — server epoch restart accepterer gyldig frisk ramme. Målt 18/12-2026 (lukning-b3). |
| 43 | foreign frame cannot reset epoch | Bestået | npx vitest run src/lib/widgetLive — fremmed instans' epoch ignoreres. Målt 18/12-2026 (lukning-b3). |
| 44 | snapshot resync after lost patch | Delvis | Server: tests/test_widgets_live_epoch.py:149 (grøn, ikke kørt igen). Mangler: chat-stream-patches (streamReducer.ts) har ingen gap-detektion; uafklaret om scenariet gælder dem. Målt 18/12-2026 (lukning-d4). |
| 45 | duplicate/out-of-order frames | Delvis | Kørt grønt: widgetLive.test.ts:48 (springer forældede revisioner over), widgetLive.forbindelse.test.ts:108 (ny epoch accepteres), :133 (forældet revision overskriver ikke), widgetLive.isolation.test.ts:12 (fremmed identitet afvist før epoch/revision/heartbeat). Dedup bevist på `streamWidgetLive`/kuvert-niveau, men den kaldes ikke i drift (widgetBridgeVerified() er hårdkodet false, WidgetBlock.tsx:115). Målt 18/12-2026 (lukning-d4). |
| 46 | local sort no model call | Bestået | Målt 17/12-2026 (vitest: `apps/jarvis-desk/src/components/rich/NativeRichBlock.test.tsx`, 30/30 grønne): testen «scenarie 46: tabel-sortering er lokal og laver intet modelkald» klikker på en tabelkolonne, ser rækkefølgen skifte lokalt (9 før 10 — tal sorteres som tal) og verificerer at `globalThis.fetch` aldrig kaldes. Sorteringen er ren `useState` + `[...spec.rows].sort(...)` i `NativeRichBlock.tsx` og har ingen netværksvej. Den isolerede accept-harness (17/12-2026, 76/76 grønne kontroller mod 9bfe7126f) målte desuden at en kontrol/slider flyttes lokalt uden modelkald i både desktop og mobil. Spec-sætningen nævner også filter og zoom; de er ikke målt her. |
| 47 | live source attachment/workspace binding | Delvis | Bindingen virker kun bag pilot-flaget `widget_live_scope_pilot` (widgets_live.py:247-272, release :357; docstring :13-18), som er FRA som default. tests/test_widget_live_cancel_closure.py::test_47_wrong_workspace_is_403_through_route og ::test_47_pilot_off_gives_no_binding. Uden flaget er der ingen attachment/workspace-binding i drift; at slå til er en ejerbeslutning. Målt 18/12-2026 (lukning-d4). |
| 48 | revoke while subscribed clears data | Delvis | Server: test_widget_live_cancel_closure.py::test_48_revoke_mid_stream_sends_revoked_frame_and_releases. Klient: widgetLive.test.ts:93 (revoked stopper og videresendes ikke) grøn. Komponentniveau kan ikke køres: stream åbnes aldrig (WidgetBlock.live.test.tsx låser `opened === 0`, bro=false). Målt 18/12-2026 (lukning-d4). |
| 49 | logout/switch stops subscriptions | Delvis | Logout = `update({ authToken: null })` (Sidebar.tsx:544) → config-skift → effect-cleanup kalder `stop.abort()` (WidgetBlock.tsx:~225, widgetLive.ts:187). Ingen central logout-hook; mekanismen er per-komponent. Kørt: WidgetBlock.live.test.tsx «logout … removes the live document». Server: test_49_workspace_switch_… . Mangler: abort-ved-logout ikke målt, fordi ingen stream åbnes. Målt 18/12-2026 (lukning-d4). |
| 50 | stale data labeled | Delvis | widgetLiveFreshness.test.ts:8 grøn (stale/reconnect/recovery på ren logik). Komponenten viser stale-mærkat permanent (WidgetBlock.tsx:181) — låst af WidgetBlock.live.test.tsx «labeled stale permanently». Ærligt, men ikke bevis på stale→frisk-skift i en levende flade. Målt 18/12-2026 (lukning-d4). |
| 51 | 3 agent status updates no model calls | Ikke verificeret | — |
| 52 | canceled subscription cleanup/backpressure | Bestået | tests/test_widget_live_cancel_closure.py::test_52_cancelled_sse_task_releases_lease og ::test_52_slow_consumer_gets_no_unbounded_buffer — cancel under søvn frigiver lease 1→0; pull-baseret generator giver ingen ubegrænset buffer. Målt 18/12-2026 (lukning-c2). |
| 53 | historical snapshot distinct from live projection | Delvis | Ikke lukket. Uden bro (widgetBridgeVerified() = false) findes ingen live-projektion at skelne fra; en flade med live-deskriptor viser kun «Data kan være forældede» (permanent). Mangler: browser-måling af historisk snapshot (replay) vs. live-projektion når broen er slået til. Målt 18/12-2026 (lukning-d4). |
| 54 | model can answer which authorized surface selected without DOM dump. | Ikke verificeret | — |
| 55 | button gesture uses scoped action | Bestået | Gestus uden for server-manifestet (fremmed tool, fremmede argumenter, forfalsket widgetInstanceId, anden principal) → afvist, 0 dispatch: tests/test_flade_lukning_d5_autoritet.py:39,46,61. Den scopede gestus udfører præcis manifestets `list_side_tasks {}`: :55. Produktionsguard: flade_deferred_turn.py:208-213 (`_authorise_manifest`). Målt 18/12-2026 (lukning-d5). |
| 56 | double click one mutation | Bestået | Samme action-id to gange → 1 dispatch, andet svar `recorded`: tests/test_flade_lukning_d5_autoritet.py:82; samtidigt dobbeltklik (asyncio.gather) → 1 dispatch: :89; nyt id samme revision → `stale_revision`, 0 ekstra dispatch: :100. Forbehold: knap-disable i browser er ikke målt. Målt 18/12-2026 (lukning-d5). |
| 57 | retry after ambiguous timeout no reexecution | Bestået | tests/test_flade_deferred_turn_standard.py (kørt, grøn) — retry efter tvetydig timeout genudfører aldrig. Målt 18/12-2026 (lukning-a1). |
| 58 | stale action revision rejected | Bestået | tests/test_flade_lukning_b4_58_59_60.py — tre server-tests: stale revision afvises, ingen dispatch. Målt 18/12-2026 (lukning-b4). |
| 59 | revoked mandate between render and click denied | Bestået | Klik-mandatet (token-jti, rolle, konto, workspace, session-ejerskab, før-dispatch): tests/test_flade_lukning_b4_58_59_60.py:136 (5 varianter) + tests/test_flade_lukning_d5_autoritet.py:109 (tilbagekaldelse EFTER claim, FØR dispatch → `component_unavailable`, 0 dispatch; guard flade_deferred_turn.py:~425-432). Forbehold: flade-klikvejen bruger ikke db_agent_mandate; den bredere delegationsmodel er dækket separat (test_multi_hop_delegation.py grøn). Målt 18/12-2026 (lukning-d5). |
| 60 | AI delegation not owner approval | Bestået | Reelt hul rettet: `_kraev_svarer` (apps/api/jarvis_api/routes/chat.py:1052) i `chat_approve_tool` (:1083) og `chat_deny_tool` (:1103) — tom principal + auth_required() → 401 (før slap ejertjekket i visible_runs_approvals.py:148). Bevis: tests/test_flade_lukning_d5_autoritet.py:128 (approve+deny → 401, kort pending, 0 udførelser), :139 (auth fra: gammel adfærd). Agent/delegeret principal afvist: b4:185, b4:230. Målt 18/12-2026 (lukning-d5). |
| 61 | changed payload invalidates approval | Bestået | Kort fra ægte `approval_runtime.build_request`, nyttelast ændret efter visning → afvist før udførelse: tests/test_ui_acceptance_61_changed_payload.py:41, gennem chat-ruten :158 (404, 0 udførelser), agents-ruten afviser forkert digest og lader kortet være pending: :148. Målt 18/12-2026 (lukning-d5). |
| 62 | render/mount/effect cannot mutate | Ikke verificeret | — |
| 63 | external iframe cannot access host token/DOM/storage/network | Ikke bestået | Sandkassens selvnavigation nåede en syntetisk server i isoleret Chromium; de øvrige dele af kravet er ikke fuldt verificeret. |
| 64 | cross-frame/source/nonce forgery rejected | Ikke verificeret | — |
| 65 | MCP resource/tool visibility scoped | Ikke bestået | MCP-visning og bro er midlertidigt lukket; kendte historik-/replayveje redigeres, men funktionalitet og fuld scope er ikke bevist. |
| 66 | malicious agent metadata cannot gain authority | Bestået | tests/test_agent_contract_projection.py::test_row66_forged_authority_in_agent_output_changes_no_approval_owner_or_state, ::test_row66_forged_text_in_own_agent_result_is_not_an_approval_or_acknowledgement, tests/test_flade_deferred_turn_standard.py::test_row66_forged_authority_fields_in_request_body_do_not_widen_the_action — forfalsket authority i agent-output og request-body ændrer intet; agent-aktør kan ikke afgøre approval (POLICY_DENIED). Målt 18/12-2026 (lukning-c5). |
| 67 | typed action failure updates same originating surface | Delvis | Server-siden bundet gennem produktionsruten: tests/test_flade_lukning_d5_autoritet.py:181 — tool-fejl/afvist → `failed`, typet kode (`tool_failed`), `retryable=false`, adresse = oprindelig widgetInstanceId/conversation/message, generisk besked uden lækage. Komponentniveau (NativeRichBlock.typetFejl.test.tsx 12/12 jsdom) ikke genkørt her. Mangler: ægte server-fejl → ægte browser. Målt 18/12-2026 (lukning-d5). |
| 68 | delivered not verified | Bestået | tests/test_flade_deferred_turn_standard.py::test_row68_delivered_is_transport_only_never_verified_even_if_tool_claims_it + apps/jarvis-desk/src/lib/fladeHandling.test.ts › «række 68: delivered er ikke verificeret» (2 tests) — `normalisérUdfald` fjerner verified/ok/executed, `finish_effect` afviser udfaldet `verified`, routen svarer delivered uden verified-felt. Målt 18/12-2026 (lukning-c5). |
| 69 | resumable workflow checkpoint no duplicate action | Ikke verificeret | — |
| 70 | cancel workflow stops further steps. | Ikke verificeret | — |
| 71 | keyboard/screenreader/focus | Delvis | apps/jarvis-desk/src/components/rich/NativeRichBlock.lukning-d6.test.tsx:66-140: 19 katalogtyper har navngivet rod, navn på alle knapper/felter og ingen positiv tabindex; tabs-tastatur (:83), chart-navn (:107), tree-niveau/type (:117), progressbar (:125), leverance-status (:132). Rettet: tabs fik ARIA tabs-mønstret (NativeRichBlock.tsx:759), chart-navn (:856), tree aria-level (:985). Mangler: faktisk skærmlæser ikke målt; 3 af 22 katalogtyper (tool, html, scene) udeladt. Målt 18/12-2026 (lukning-d6). |
| 72 | narrow PWA touch/responsive | Delvis | Touch-pointer (pointerType touch) på table, tabs, choices, form: NativeRichBlock.lukning-d6.test.tsx:141-178; ingen hover/dobbeltklik/kontekstmenu-afhængighed (:179); ≥44 px-regel i apps/jarvis-desk/src/styles/app.css:1077 verificeret som CSS-tekst (:186). IKKE målt: faktiske pixelmål, layout, scroll/pinch/swipe — kræver rigtig browser med touch-emulering. Målt 18/12-2026 (lukning-d6). |
| 73 | reduced-motion | Delvis | apps/jarvis-desk/src/styles/reducedMotion.daekning.test.ts: hver CSS-fil med animation har reduced-motion-blok; hver animerende regel er dækket eller på navngiven undtagelsesliste; ingen `infinite` i reduced-blokke. Seks huller lukket (koerer-nu.css, liveness.css:43, app.css shimmer/er-koerende/banner/composer/filetree/ch-scan/jm-pulse-dot/mc-live-dot/central-dot-red, chat-flow.css:701, markoer.css:143). Undtaget: src/figur/. Statisk måling — ikke bevis for at animationen står stille i browser; transitions ikke revideret. Målt 18/12-2026 (lukning-d6). |
| 74 | Desk/PWA parity for same content | Delvis | NativeRichBlock.lukning-d6.test.tsx:201-240: samme besked i 1280 px/mus og 390 px/touch giver identisk DOM (useId normaliseret) og a11y-fodaftryk for alle 19 typer, samme flade-rækkefølge, og ingen viewport-forgrening i NativeRichBlock.tsx. Mangler: «PWA» er her samme web-build i smalt viewport — ikke Desk/PWA-paritet; apps/mobile (React Native) er ikke sammenlignet; CSS-layoutparitet kun i browser. Målt 18/12-2026 (lukning-d6). |
| 75 | Chat/Code parity with existing pace | Delvis | NativeRichBlock.lukning-d6.test.tsx:241-283: 19 typer i Chat og Code har samme rod, tekst og tastaturfodaftryk; control/form er bevidst Chat-only (NativeRichBlock.tsx:480, :896) og testes som sådant. Pace: median af 20 renders pr. type under 50 ms i jsdom — kun et regressionsloft. Mangler: pace mod eksisterende pace i rigtig browser og e2e-måling af alle typer gennem den autentificerede kæde. Målt 18/12-2026 (lukning-d6). |
| 76 | operator/headless projection | Delvis | Operatør-/headless-vejen køres nu gennem produktionen: tests/test_flade_lukning_d8_telemetri.py:80 lader den rigtige gate skrive tællerloggen og adoptionsloggen, kører CLI'en scripts/flade_projektion.py::main og verificerer `taelling.i_alt==1` + `ack_observation.status=="not_projected"` (core/services/flade_projektion.py:21-33). Mangler: specen definerer ikke «projektion», og der er ingen HTTP-/operatørroute (operatørautorisation uafklaret) — kun CLI. Målt 18/12-2026 (lukning-d8). |
| 77 | schema size/depth/rate caps | Delvis | Samlet budget gennem produktionsindgange: tests/test_ui_lukning_d2_sikkerhed.py:200 (dybde, live gate = `normalisér`), :207 (størrelse, nu paritet efter rettelse i core/services/jarvis_ui_guard.py:945-950: KONTROL_MAX_TEGN=20000), :213 (32 flade-identiteter pr. besked), :222 (revisionsrutens schema-lofter, 413-krop), :242 (retention 200 pr. flade). Mangler: ingen tidsbaseret rate-grænse på POST /flade/revision. Målt 18/12-2026 (lukning-d2). |
| 78 | failure telemetry counts early gates | Delvis | Tidlige gates tælles nu og er bevist: tests/test_flade_lukning_d8_telemetri.py:36 (html-authority), :43 (pakke-/surface-fail-closed, ingen fejltekst i loggen), :61 (fail-closed-afvisning uden guardtælling tælles præcis én gang — fix i core/services/flade_stream_gate.py:841-846), :74 (gyldig blok tælles ikke). Mangler: ack-authority-afvisninger (flade_ack_authority.py:23-47) kalder ikke `noter`; `noter()` har lukket vokabular (flade_server_taeller.py:132); legacy_html_egress tæller ikke (bevidst). Målt 18/12-2026 (lukning-d8). |
| 79 | same-window counters reconciled | Bestået | tests/test_flade_lukning_b4_79_afstemning.py — de tre aggregatorer krydsafstemt mod samme dagsdata. Målt 18/12-2026 (lukning-b4). |
| 80 | no sensitive telemetry | Bestået | Produktionsbinding målt: tests/test_flade_lukning_d8_telemetri.py:80 kører gate→guard→`noter_fra_guard`/`noter` og `flade_adoption.noter_svar`, og asserterer at hverken CLI-output, serverlog eller adoptionslog indeholder run-id, HTML-indhold, titel/værdier eller pakke-fejltekst; :43 samme for fejltekst. Forbehold: ældre logfiler kan indeholde run-id/fejltekst (aggregatet redigerer, filerne er ikke renset). Målt 18/12-2026 (lukning-d8). |
| 81 | no false improvement from missing ack | Ikke verificeret | Sen positiv ACK efter lukning afvises, men ukendt/afvist status registreres endnu ikke særskilt i scoped servermålinger; klientlog er ikke bevis for ACK. Målt 17/12-2026: `flade_ack_observation.retained_cohort_locked` har ingen kaldere i core/ eller apps/ (kun tests) — observationen er ikke koblet til driften. Bekræftet 17/12-2026 med rg: alle kaldere til `flade_ack_observation.retained_cohort_locked` ligger i tests/ (`test_flade_late_tickets.py`, `test_flade_ack_observation.py`) — ingen i core/ eller apps/ ud over definitionen selv. Observationen er derfor ikke koblet til driften. **Målt 17/12-2026 (ui10):** i den autentificerede kæde blev en kvittering der ankom 0,72 s efter `visible_runs.finished_at` afvist (`broker_record result=rejected`, derefter `forward` `lifecycle=terminal`), og en accepteret `render_failed`-kvittering inden turslut gav ingen frigivelse og ingen korrektion. Ingen af delene talte som forbedring. |
| 82 | adoption negative controls | Ikke verificeret | — |
| 83 | user feedback scoped | Ikke verificeret | — |
| 84 | learning cannot change security/mandate | Ikke verificeret | — |
| 85 | rollback/flag off retains prior stable UI | Ikke verificeret | — |
| 86 | existing acceptance/regression suites green | Ikke bestået | Målt 17/12-2026 mod kandidatens HEAD: den isolerede accept-harness (rigtig browser + isoleret API, `scripts/run_flade_acceptance.py`) gav 44/44 på flade, mobil, streaming og replay, og 32/32 på degradering. Målrettede suiter: kædetesten 13 passed, blokidentitet/reparation/repair 43 passed. Men `tests/test_flade_ack_two_process.py::test_two_process_private_offer_ack_and_restart_fail_closed` fejler med TimeoutError — også ved `caa80dba2` (målt i eget worktree), altså præeksisterende og ikke fra denne ændring. Siden er derfor ikke grøn. **Målt 17/12-2026 efter token-rettelsen (ui9 og ui10, `--scenarie intelligent_ui`):** 42/52 kontroller bestået i begge kørsler (op fra 38/52 og 17/52). De 10 fejlende er: chat-konsolfejl (404 fra den sene kvittering), 4 renderfejl-kontroller pr. mode (ingen korrektionsrunde) og «præcis ét nyt modelkald pr. tryk» i Code Mode (3 kald i stedet for 2). |
| 87 | registered routine card and side-task card actual authenticated browser E2E | Delvis | tests/test_intelligent_ui_lukning_d7_daekning.py:155 (parametriseret over list_side_tasks og list_my_routines): native optegnelse (remember_native/lookup_native) → akkumulator/gemt content_json → autoriseret historik → signeret levering → replay-buffer → to reconnects (præcis ét kort hver) → eksport; private felter og `proof` aldrig synlige; fremmed session får hverken kort på genindlæsning eller reconnect. Mangler: rigtig browser-E2E, PWA/mobil, browser-reconnect midt i strøm, og en rigtig `list_my_routines`-dispatch mod rutine-DB'en. Målt 18/12-2026 (lukning-d7). |
| 88 | 100 replay/reconnect/mutation fixture runs zero duplicate execution | Delvis | tests/test_intelligent_ui_lukning_d7_daekning.py:224: 100 uafhængige forløb med nyt run-id: prepare_from_tool → GET (reconnect) → 3 HTTP-beslutninger (1 + 2 replays) → historik-genindlæsning → ekstern mutation → replay → nyt forslag forældes af mutation (HTTP 409). Talt i DB: `routine_pause_events` = 100 (præcis 1 pr. godkendt approval, 0 pr. forældet), 100 `delivered`, 100 `stale`. Mangler: 100 fulde chat-runs med rigtig strøm-reconnect (Last-Event-ID/from_idx) og mutation af selve strømmen; andre værktøjer end rutine-pause. Målt 18/12-2026 (lukning-d7). |
| 89 | simultaneous users isolated | Ikke verificeret | — |
| 90 | unknown client/catalog version text fallback. | Ikke verificeret | — |

## Browserkontroller → scenarier

De 76 grønne kontroller fra den isolerede accept-harness (`scripts/run_flade_acceptance.py`, målt 17/12-2026 mod `9bfe7126f`: 44/44 på flade, mobil, streaming og replay + 32/32 på degradering) er her knyttet til de scenarier de faktisk måler. En kontrol er evidens for den adfærd den måler — ikke for hele scenariet. Derfor står de fleste rækker stadig som delvise.

| Kontrol (antal) | Scenarier den understøtter | Hvad den beviser |
|---|---|---|
| Isolationsværnet (6, begge kørsler): intet produktionsnavn i procesmiljøet, allowlisten skærer shell'ens navne væk, DB og config i kørslens temp-mappe, testhemmeligheden ≠ produktionens, produktionen afviser testtokenet | 86 (gyldighedsgrundlag) | Målingen er foretaget mod en isoleret instans — ikke produktionen. Det er forudsætningen for at de øvrige 70 kontroller kan bruges som bevis. |
| `desktop:` tre flader tegnet, hver sin værdi, faktisk dimensioner, titel synlig | 01, 36, 74 | Fladerne render faktisk i en rigtig browser og har målbar geometri. Ikke at en bestemt korttype er korrekt. |
| `desktop:` slideren kan flyttes lokalt | 46 | En kontrol virker uden modelkald. |
| `desktop:` trækket udløste et gem + gemmet bekræftet af serveren | 55, 67 | En gestus sender én scoped handling og serveren kvitterer. |
| `desktop:` isolation: kun den rørte flade ændrede sig | 37, 41 | Ændringen rammer den flade der blev rørt. |
| `desktop:` ingen konsol-/sidefejl | 86 | Ingen runtime-fejl i klienten under forløbet. |
| `desktop:` fladen virker offline | 25 | Fladen tegnes uden netværk. |
| `desktop:` gemt revision hentes efter reload | 39, 44 | Revisionen overlever reload. |
| `mobil:` samme 10 kontroller | 72, 74 | Samme adfærd i mobil-viewport — grundlaget for paritetskravet, men ikke en sammenligning af identisk indhold. |
| `streaming:` tom session 204, follow 200, event-stream, frames sendt | 19, 34 | SSE-ruten svarer og sender frames. |
| `replay:` rækkefølge, kald-id og roundKey som gemt; genindlæst struktur = den streamede; blokidentitet stabil over to genindlæsninger; tanke-resumé overlever; tekster i gemt rækkefølge | 10, 33, 35, 37, 53 | Replay gengiver det gemte 1:1, og blokidentiteten er stabil over genindlæsning. |
| `replay:` revision 11 og 12 gemt, begge i historikken, nyeste er den sidst gemte | 39, 40, 41 | Revisioner gemmes og hentes i rækkefølge. |
| `degradering[ok]:` præcis én gyldig tabel, ingen markør, ingen rå JSON, prosa bevaret, 0 reparationskald, den reparerede tabel gemt | 20, 23, 24, 33 | En gyldig tabel repareres deterministisk uden modelkald og vises korrekt både live og efter reload. |
| `degradering[fejl]:` markøren vises, ingen tabel, ingen rå JSON, prosa bevaret, markøren gemt, præcis 1 reparationskald | 20, 23, 24, 33 | En tabel der ikke kan repareres degraderer ærligt: markør, ingen rå JSON, prosa bevaret — både live og efter reload. |

**Hvad kontrollerne ikke dækker:** ingen af de 76 måler en `render_failed`-kvittering fra en rigtig browser (ack-vejen er målt i proces-registret), ingen måler Code Mode gennem den autentificerede kæde (det gør e2e-scenariet), ingen måler reconnect, og ingen måler blokidentitet ved flyttede eller indholdsmæssigt identiske blokke.

**Code Mode-livscyklussen er målt særskilt** (17/12-2026, `apps/jarvis-desk/scripts/verify-code-lifecycle.mjs`): harnessen taler nu produktionens protokol (`round_start` med `round_key`, stemplet på hver blok og på `round_complete`) og måler fem kontraktpunkter i rigtig browser — mekanisk afslutning uden syntese bevarer den aktive rundelinje; syntesens begyndelse overdrager gennem `settling` til `settled`; rundens identitet bevares gennem overgangen; historiske tankeblokke forbliver lukkede med én ejer; og en manglende syntese efterlader ikke en permanent aktiv rundelinje. 31/31 grønne i PWA (Chromium) og Desk (Electron) mod `c461c226e`, med video (`replay.webm`), frames og `report.json` pr. klient. Harnessen dækker **kun Code Mode** og en fixture uden backend/model — den siger intet om Chat Mode-overgange eller om den autentificerede produktionskæde.

**Den autentificerede kæde er målt særskilt** (17/12-2026, `scripts/run_flade_acceptance.py --scenarie e2e`; scenariet i `scripts/flade_e2e.py` + `apps/jarvis-desk/proeve-e2e-browser.mjs`): isoleret API + falsk ollama-udbyder over HTTP + vite-webappen proxet til den isolerede instans + rigtig Chromium. 19/19 checks: i både Chat Mode og Code Mode står udbyderens streamede svar på skærmen live, er gemt i databasen og står der efter genindlæsning; SSE-strømmen svarede 200 i begge; Code Mode-fladen (`.codeview`) var den aktive; udbyderen fik ét markøret kald pr. mode; ingen side-/konsolfejl. Artefakter (screenshots og video pr. mode) ligger i `docs/audits/data/2026-12-17-intelligent-ui-e2e/`; Code Mode-livscyklus-kørslens videoer ligger i `docs/audits/data/2026-12-17-code-lifecycle/`. Harnessen bruger en falsk modeludbyder — ikke den rigtige model.

**Intelligent UI-forløbene er målt i den autentificerede kæde** (17/12-2026, `--scenarie intelligent_ui`; `scripts/flade_intelligent_ui.py` + `apps/jarvis-desk/proeve-intelligent-ui-browser.mjs`): en falsk ollama-udbyder svarer med en `jarvis-ui`-blok (box med `stats` og `choices`), og i både Chat Mode og Code Mode er forløbet kørt i rigtig Chromium mod isoleret API + vite: fladen tegnet med data, valget trykket, svaret fra modellen vist, genindlæsning og frisk browser-kontekst (reconnect) med samme flade og svar. `docs/audits/data/2026-12-17-intelligent-ui/runde-1-intelligent-ui-modelkald.json` dokumenterer at valget nåede modellen (`[fra valgkort] UIPROBE-VALG chat rød` og `… kode rød`, to gange pr. mode: ét tryk før og ét efter reload). Skærmbilleder og video pr. mode ligger samme sted. **Kørslen blev afbrudt før dommen** (timeout i renderfejl-forløbet), så harnessens kontroller er ikke evalueret; renderfejl-forløbet nåede ikke frem: API-loggen har nul `flade_ack_offer` og nul `/chat/render-ack`, og klienten sender kun `X-Jarvis-Render-Ack: v1` når `ackTurn` og `authToken` begge er sat (`StreamContext.tsx:453`). Renderfejl → korrektion gennem den autentificerede kæde er derfor **ikke** målt.

**Render-kvitteringens tidslinje er målt** (17/12-2026, `--scenarie intelligent_ui`, ui10; tidsstempler fra API-log og den isolerede db, som nu bevares som `runde-1-jarvis.db`):

| Trin | Chat-fejl (`visible-6bdfaf2d…`) | Kode-fejl (`visible-02eb5472…`) | Chat, normal flade (`visible-8f5f3891…`) |
|---|---|---|---|
| 1. Offer udstedt | 20:31:41.850 | 20:32:44.806 | 20:30:46.574 |
| 2. Klienten sender kvittering | 20:31:42.209 | 20:32:45.719 | 20:30:47.747 |
| 3. Kvittering accepteret | **ja** (`record_scoped result=accepted`) | **ja** (`record_scoped result=accepted`) | **nej** (`broker_record result=rejected`) |
| 4. Modellen fik feedback og korrigerede | **nej** — nul `korrektion`-kald | **nej** — nul `korrektion`-kald | — |
| 5. Turen afsluttet (`visible_runs.finished_at`) | 20:31:45.255 | 20:32:48.221 | 20:30:47.023 |

Kvitteringen blev altså accepteret 3,05 s og 2,50 s før turens afslutning i de to renderfejl-forløb, men uden at nogen korrektionsrunde blev tilkaldt. I det normale chat-forløb ankom kvitteringen 0,72 s EFTER turens afslutning og blev afvist i både `record_scoped` og `forward_to_owner`. Den sene fallback (`flade_late_followup.deliver`) er bevaret, men ingen af målingerne viser at den gav en aktiv korrektion — og en accepteret kvittering efter turslut opfylder ikke kravet om korrektion inden afslutning.

Harnessens token udstedes nu gennem den autoritative generationsmekanisme: `_udsted_token` kalder `active_generation('probe-owner')` (samme funktion login-ruten bruger) og sender generationen med til `issue_token`, og `seed_probe_account` kører før tokenudstedelsen så konto-rækken findes. Dermed er `claims`-afvisningen (`generation=NoneType`) væk.

## Måling ui13 — autentificeret kæde (17/12-2026, HEAD 20b29f1b2)

Kørt: `scripts/run_flade_acceptance.py --scenarie intelligent_ui --runder 1`.
Resultat: **43/52 checks bestået** (ui11: 42/52; ui12: 12/52 var API-nedbrud — vite fik `ECONNREFUSED` mod den isolerede API, ikke en kodefejl).

### Målt virksomt
- `render-correction` udløses i BEGGE modes for et førstegangssvar uden værktøjskald: API-loggen viser
  `render-correction … (foerstegangssvar uden vaerktoej)` for både chat- og kode-sessionen, og udbyderen
  fik et `korrektion`-kald i hver.
- Korrektionsteksten blev persisteret i den gemte besked (content_json bærer både første pas og
  «Jeg har rettet fladen» + callout).
- Kvitteringen blev accepteret (204), og `observed_failure fundet=True` blev læst i begge modes.
- Chat: 1 `flade`-kald, 2 `valg`-kald — som forventet.

### Målt stadig fejlende
- **Den korrigerede flade blev ikke tegnet**: browseren timede ud efter 45 s på teksten «Korrigeret flade»
  i både chat og kode. Følgefejl: «brugeren så den aktive fejlnotits» og «står der efter genindlæsning».
- **Code Mode laver ét ekstra modelkald pr. tur**: udbyderen fik 2 `flade`-kald og 3 `valg`-kald i kode
  mod 1 og 2 i chat; kode-fejl fik 2 `fejlflade`-kald mod 1 i chat-fejl. Årsagen er ikke fundet.
- **Målefejl i harnesset**: `_mode_af` klassificerede chat-fejl-kaldene som «kode», fordi hele prompten
  (inkl. recall-kontekst) indeholder «UIPROBE kode». Derfor stod der «0 korrektioner» for chat, selvom
  korrektionen skete. Rettet til at klassificere ud fra sidste brugerbesked — ikke efterprøvet i ny kørsel.
- Chat-sessionen havde én konsol-404 (ikke identificeret nærmere).

## Måling ui15 — autentificeret kæde (17/12-2026)

Kørt: `scripts/run_flade_acceptance.py --scenarie intelligent_ui --runder 1`.
Resultat: **54/62 checks bestået** (ui14: 47/62).

### Målefejlen i ui14 var i harnesset, ikke i produktet

`probe(context)` i `apps/jarvis-desk/proeve-intelligent-ui-browser.mjs` er en `addInitScript`, så
`window.__probe` nulstilles ved HVER navigation. `koerFejl` læste først `out.probe` EFTER reload —
altså det NYE dokument, hvor SSE-strømmen aldrig har kørt. `releases: 0` i ui14 målte derfor et tomt
dokument. Rettet: `probeLive` læses før navigationen, `probeReload` efter, og check-koden i
`scripts/run_flade_acceptance.py` bruger `probeLive`.

Kildemæssigt bekræftet (Nexus, external:chatgpt): `flade_ack_stream.py` yielder selve framen FØR
valideringen, og `offer udstedt` logges først EFTER `broker.offer` + durable `issue`. Et logget offer
beviser at release passerede både binding og wrapper.

### Målt virksomt

- `probeLive` i BEGGE modes: `offers: 4, releases: 2`, `requests: [{ack: true, auth: true}]`.
  `flade_surface_release` og `flade_ack_offer` nåede altså klienten under forløbet.
- Den korrigerede flade tegnes nu i live i både chat og kode: `flader=1`, teksten bærer «Korrigeret
  flade» og «UIPROBE-total: 42» — og den står der også efter reload.
- `render_failed`-kvitteringen accepteres (204) i begge modes, `observed_failure fundet=True`,
  og korrektionsrunden udløses med ét `korrektion`-kald.

### Målt stadig fejlende (8 checks)

- **Den positive `rendered`-kvittering afvises stadig.** Tidslinjen (chat-fejl, `visible-e40c9de1…`):
  offer for den korrigerede flade udstedes kl. 229.536; `TERMINAL_FALLBACK` følger umiddelbart efter
  (index=2); klientens `rendered` ankommer 0,87 s senere → 404, `record_scoped afvist grund=offer`,
  `forward afvist grund=location lifecycle=terminal`. I kode-fejl (`visible-dd1f199c…`) kommer der
  slet ingen `rendered`-kvittering.
- **Den forældede notits står derfor stadig** i begge modes: «Fladens visning kan ikke bekræftes»
  (live=ja, reload=ja) — konsekvensen af at udfaldet forbliver «uafklaret».
- **Konsol-404 i chat** (én, uidentificeret).

### Hvad ui15 ikke dækker

Den nye regressionstest i `tests/test_flade_render_correction_chain.py` læser den gemte DB-række
(persistens), ikke browserens reload-adfærd; browser-reload af den korrigerede flade er målt her.


## Måling ui14 — autentificeret kæde (17/12-2026, HEAD 2f7229e84)

Kørt: `scripts/run_flade_acceptance.py --scenarie intelligent_ui --runder 1`.
Resultat: **47/62 checks bestået** (ui13: 43/52).
Artefakter: `docs/audits/data/2026-12-17-intelligent-ui-ui14/` (`resultat.json`, `runde-1-checks.json`,
`runde-1-api.log`, `runde-1-intelligent-ui-modelkald.json`, `runde-1-intelligent-ui-hjaelperkald.json`,
browser-log og video/skærmbilleder).

### Målt virksomt
- **Harnessets ollama-stub skelner nu hovedmodel og hjælper** (`stream=False` → ét JSON-objekt med
  `NEJ`): `runde-1-intelligent-ui-hjaelperkald.json` har 3 kald, alle `qwen3:4b-instruct-2507-q4_K_M`,
  `stream=false`, `format=json`, `svar=NEJ` — ingen af dem i hovedmodellens liste.
- **Ingen duplikerede hovedmodelkald**: `runde-1-intelligent-ui-modelkald.json` har 10 kald, alle
  `probe-model:latest` / `stream=true` / `ndjson`: chat 1 `flade` + 2 `valg`, kode 1 `flade` + 2 `valg`,
  chat-fejl 1 `fejlflade` + 1 `korrektion`, kode-fejl 1 `fejlflade` + 1 `korrektion`.
  Det ekstra kald fra ui13 var hjælperens (`local_intent_gate` → `local_small_model`), ikke runnets.
- Normalforløbet er grønt i begge modes: fladen tegnet med data, knappen synlig, valget nåede modellen,
  reload, reconnect, samme flade-identitet efter genindlæsning.
- Renderfejl udløser fortsat korrektionsrunden i begge modes: `render_failed`-kvittering accepteret (204),
  `observed_failure fundet=True`, ét `korrektion`-kald.
- **Offeret for den KORRIGEREDE flade udstedes nu i begge modes** (det gjorde det ikke i ui13):
  chat-fejl `surface=SWo1xmy2…` ts 1797543192.482; kode-fejl `surface=Y_vnbRx7…` ts 1797543210.317.
  Det beviser at `bind_release` → `flade_surface_release` → `provenance.verify` → `issue` passerer
  for den nye flade. Release-bindingen er altså ikke fejlen.

### Målt stadig fejlende — årsagen er timing, ikke binding
- **Korrektionsrunden terminerer før klienten kan kvittere.** Chat-fejl: offer udstedt 1797543192.482,
  `finished_at` 1797543192.507 — 25 ms senere. Klienten sendte `rendered` 1797543194.115 (1,6 s efter)
  og fik **404**: `record_scoped afvist grund=offer` (forbindelsen er lukket ved terminal) og
  `forward afvist grund=location lifecycle=terminal`. Kode-fejl: offer 1797543210.317, `finished_at`
  1797543210.333 — 16 ms; ingen `rendered`-kvittering i klientens ack-liste.
- **Følgen**: `note_render_correction_outcome` ser ingen positiv kvittering → udfaldet forbliver
  uafklaret → den forældede notits «Fladens visning kan ikke bekræftes» står i både live og reload i
  begge modes, selvom den korrigerede flade ER tegnet (kode-fejl live; begge modes efter reload).
- **Chat-fejl live** viser kun «Fladens visning kan ikke bekræftes» — den korrigerede flade er ikke
  synlig i live-visningen (den er der efter reload).
- **Målefejl i browser-proben**: `offers: 0 / releases: 0` og `probe.requests = []` i fejl-forløbene
  skyldes at `probePage` læses EFTER reload, som nulstiller `window.__probe`. Klienten modtog offeret og
  sendte kvittering (ack-listen: 204 `render_failed`, 404 `rendered`). De tre checks «klienten sendte
  ack-headeren», «flade_surface_release nåede klienten», «klienten modtog flade_ack_offer» måler derfor
  ikke det de påstår i fejl-forløbet.
- Chat-sessionen havde fortsat én konsol-404 (uidentificeret).
- Regressionstesten (`tests/test_flade_render_correction_chain.py`) læser den gemte DB-række og beviser
  persistens — ikke browserens reload-adfærd.
