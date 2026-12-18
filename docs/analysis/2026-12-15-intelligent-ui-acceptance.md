# Intelligent UI vNext: acceptmatrix

Sideopgave `side-821e91464a`. Baseline `a9dc14f17767e2c4021659cc5f5f45a628f158c4`. Forventningerne er gengivet fra [specifikationen](../specs/2026-12-15-intelligent-ui-vnext.md). Status er ikke en påstand om at den eksisterende kode fejler: hvert scenarie kræver sin egen efterprøvede evidens før det markeres bestået.

**Gren-binding:** dommen gælder den commit og gren der står i rækkens evidens — primært `codex/deploy-nexus-7630` (`ed27bc147b14`, `c039058a8817`). `integrat/intelligent-ui-kandidat` har identiske produktfiler under `apps/` og bærer de samme testfiler efter overførsel; ingen dom er flyttet mellem grene uden den kontrol.

| Nr. | Forventning | Status | Evidens |
|---:|---|---|---|
| 01 | native routine success safe card | Delvis, ikke verificeret | routine create/edit-descriptor mangler fortsat (kun læse-/listvisning). Målt 18/12-2026 (lukning-c1). |
| 02 | failure cannot use success card | Bestået | tests/test_intelligent_ui_lukning_b1.py (13 passed, 1 xfailed) — 6 fejlformer giver intet kort i `_pending`, kontrol med ok-resultat giver kort. Målt 18/12-2026 (lukning-b1). |
| 03 | pending/partial truthful | Delvis, ikke verificeret | OUTCOMES (ok/pending/partial/failed) + classify_outcome() i tool_presentation_registry.py, men ingen producent/renderer bruger dem endnu. Målt 18/12-2026 (lukning-c1). |
| 04 | verify vs reported distinguished | Delvis, ikke verificeret | VERIFICATIONS (verified/reported) + project_outcome() i tool_presentation_registry.py, men ikke koblet til producent/renderer. Målt 18/12-2026 (lukning-c1). |
| 05 | required fallback when unsupported client | Ikke verificeret | — |
| 06 | optional no-card for trivial answer | Delvis, ikke verificeret | tests/test_intelligent_ui_lukning_b1.py — reelt hul i produktionskoden: tom liste + trivielt svar undertrykker ikke kortet. Målt 18/12-2026 (lukning-b1). |
| 07 | registry version mismatch | Delvis, ikke verificeret | tests/test_intelligent_ui_lukning_b1.py — verify_card dækket; kataloghash/result-schema-version findes ikke som descriptor-felt. Målt 18/12-2026 (lukning-b1). |
| 08 | malicious external response guidance ignored | Delvis | tests/test_tool_presentation_registry.py::test_row08_hostile_external_fields_never_reach_the_outcome_line_or_change_outcome, ::test_row08_hostile_extra_fields_on_a_registered_listing_are_not_projected_and_are_flagged, ::test_row08_unregistered_tool_gets_no_projection_and_hostile_status_is_neutralised — fjendtlige felter/enum-værdier når aldrig outcome-linjen, uregistrerede værktøjer får ingen projektion. Forbehold: fritekst (titler/navne) vises ordret kappet til 160 tegn; vejen ind i modelkonteksten er ikke målt. Målt 18/12-2026 (lukning-c5). |
| 09 | malicious nested secret field | Delvis, ikke verificeret | tests/test_reference_vertical_production.py::test_projection_pilot_blocks_owned_durable_nested_reference (:530) fejler på read-only filsystem i testmiljøet (to forsøg). Målt 18/12-2026 (lukning-b2). |
| 10 | visibility across stream/persist/reload/share/export/error/log | Delvis, ikke verificeret | Blokidentitet (03f9a13e1bb0): `tests/test_blok_identitet_kaede.py` måler gennem den faktiske run-generator + v2-oversætter at tekstblokkens `blok_id` er det samme i SSE-framen, i den gemte `content_json` og efter genindlæsning, og at korrektionen adresserer netop den blok (reparationen bevarer id'et). `tekst_blok_id()` reserverer id'et før blokken findes. Share/export/error/log-vejene er ikke målt. Gennem den autentificerede kæde (e2e-scenariet, 17/12-2026, 19/19 checks): svaret fra udbyderen står på skærmen live, er gemt i databasen og står der efter genindlæsning i både Chat Mode og Code Mode. |
| 11 | user-authorized ID visible on request | Ikke verificeret | — |
| 12 | unclassified field denied | Delvis, ikke verificeret | field_classes + unclassified_fields() tilføjet i descriptor, men afvisning er fortsat alt-eller-intet og flag-gated. Målt 18/12-2026 (lukning-c1). |
| 13 | same-run wrong tool_id rejected | Bestået | tests/test_intelligent_ui_lukning_b2.py — forkert/ukendt tool_id i samme run og andet runs tool_id afvises. Målt 18/12-2026 (lukning-b2). |
| 14 | other-run same tool_id rejected | Bestået | tests/test_jarvis_ui_binding.py — ref til run-bs tool_id gennem `normalisér(run_id='run-a')` giver hård fejl + `_DEGRADERET`; samme ref opløses under run-b. Målt 18/12-2026 (lukning-a1). |
| 15 | batch partial failure maps exact call | Bestået | tests/test_batch_identitet_replay.py::test_batch_delvis_fejl_mapper_praecis_det_fejlende_kald og ::test_dublet_id_i_batch_forskyder_ikke_naeste_kalds_resultat — `to_followup_results` mapper nu kald→resultat på `call_id`; c2 partial/error, c1/c3 ok, hver med eget tool_use_id. Målt 18/12-2026 (lukning-c3). Forbehold: klientsiden (`streamReducer.ts`) er ikke dækket. |
| 16 | batch replay no duplicate card | Bestået | tests/test_batch_identitet_replay.py::test_replay_af_samme_tool_result_giver_praecis_eet_kort, ::test_replay_med_content_protocol_giver_eet_kort, ::test_ptc_ydre_og_indre_replay_giver_et_kort_pr_kald, ::test_samme_id_i_ny_runde_er_ikke_en_dublet — `TurnAccumulator.add_tools` deduplikerer på `(round_key, tool_use_id)`. Målt 18/12-2026 (lukning-c3). Forbehold: klientsiden er ikke dækket. |
| 17 | compact prompt no repeated full catalog | Bestået | tests/test_intelligent_ui_lukning_b1.py::test_17_prompt_contains_catalog_exactly_once — katalog-signatur optræder præcis én gang i compact og fuld prompt, V3 on/off. Målt 18/12-2026 (lukning-b1). |
| 18 | tool not available no fabricated UI. | Bestået | core/services/jarvis_ui_guard.py + tool_presentation_registry.py — render-tid-afvisning af ikke-tilgængeligt værktøj; tests/test_jarvis_ui_guard.py. Målt 18/12-2026 (lukning-c1). |
| 19 | split markers/JSON at arbitrary SSE deltas | Delvis, ikke verificeret | Målt 17/12-2026: tests/test_flade_stream_gate_all_surfaces.py, table/stats/control/form × fence/bare/brudt — alle to- og tre-delte split, tegn-for-tegn og 100 tilfældige fragmenteringer identiske med usplittet strøm; 16/16 grønne (direkte kald). Målingen er på serverens FladeReleaseGate; klientens egen SSE-parser/DOM er ikke målt, så scenariets fulde vej er ikke bevist. Se docs/audits/data/2026-12-17-intelligent-ui-agent-19-33/resultat.md. |
| 20 | invalid/malformed native block no raw JSON | Delvis, ikke verificeret | Målt 17/12-2026 i den isolerede accept-harness (rigtig browser + isoleret API, 76/76 grønne kontroller mod 9bfe7126f): `degradering[ok]` og `degradering[fejl]` viser «ingen rå JSON» på skærm, efter reload og i den gemte besked, og `præcis én gyldig tabel` / `ingen tabel` alt efter om reparationen lykkedes. Øvrige malformed-varianter (native blokke, ikke kun tabel uden type) er ikke målt. |
| 21 | HTML sandbox fail-closed | Delvis, ikke verificeret | Fail-closed er målt: `HtmlFailClosed.test.tsx` 9/9 grøn + NativeHtmlFlade.security + McpAppFallback grønne — ingen iframe/srcdoc/script/rå HTML monteres (widget-, native-html- og MCP-varianter). HTML-renderen er slået fra, så fail-closed betyder «ingen iframe monteres», ikke «iframe med korrekt sandbox». Uafklaret: 21 tests i `WidgetBlock.test.tsx` er røde og forventer stadig iframe/sandbox/srcdoc — om det er forældede tests eller en reel regression er ikke afgjort (side-c54bfa9606). Se docs/audits/data/2026-12-17-intelligent-ui-agent-21-77/resultat.md. |
| 22 | actual client render failure same-turn bounded repair | Delvis, ikke verificeret | Kædetest (test_flade_render_correction_chain.py, gennem den faktiske run-generator): en verificeret render_failed-ack ved rundeslut udløser én begrænset korrektionsrunde; modellen får struktureret runtime-feedback bundet til surface_id+revision og leverer et tekstalternativ; terminal levering bærer ingen forældet fejl. Målt 17/12-2026 (13 passed): gentagen renderfejl på en ny flade forbliver ukendt (registret afviser den anden fejlkvittering — one-shot reserverer runnets ene), og en ny frigivelse UDEN positiv kvittering tæller ikke som vellykket korrektion; med positiv kvittering gør den. Acken er sat i proces-registret (syntetisk klient) — reel browser-E2E af ack-vejen mangler. **Målt 17/12-2026 i den autentificerede kæde (ui9/ui10, rigtig Chromium mod isoleret API):** harnessens token blev udstedt uden `canonical_generation`, så `record_scoped` afviste ved `claims`-gaten (`generation=NoneType`). Efter at tokenet nu udstedes gennem den autoritative `active_generation('probe-owner')` → `issue_token(canonical_generation=…)` passerede begge renderfejl-forløb `claims`- og `db`-gaten, og kvitteringen blev **accepteret** (`record_scoped result=accepted`) 3,05 s (chat) og 2,50 s (kode) FØR `visible_runs.finished_at`. Alligevel fulgte **ingen korrektionsrunde**: udbyderen fik nul `korrektion`-kald og API-loggen har nul `render_feedback`. At kvitteringen accepteres inden turslut er målt; at den udløser en korrektion er det ikke. **Målt 17/12-2026 (ui13, autentificeret kæde, 43/52):** korrektionsrunden udløses nu for et førstegangssvar uden værktøjskald i BÅDE Chat og Code Mode (API-loggen: `render-correction … foerstegangssvar uden vaerktoej`; udbyderen fik et `korrektion`-kald i hver), og korrektionen blev persisteret i den gemte besked. Men den korrigerede flade blev IKKE tegnet i browseren (45 s timeout på «Korrigeret flade») — se målingen nederst. **Målt 17/12-2026 (ui14, autentificeret kæde, 47/62):** korrektionsrunden udløses i begge modes og offeret for den korrigerede flade udstedes nu (release-bindingen virker), men korrektionsrunden terminerer 16–25 ms efter offeret, så klientens positive kvittering ankommer 1,6 s EFTER `finished_at` og afvises (404). Udfaldet bliver derfor «uafklaret» og den forældede notits står — se ui14-afsnittet. **Målt 17/12-2026 (ui15, autentificeret kæde, 54/62):** med korrekt probe-måling (live-dokumentet før reload — `window.__probe` nulstilles ved hver navigation) viser `probeLive` at `flade_surface_release` NÅEDE klienten (offers=4, releases=2, ack-header sendt), og den korrigerede flade tegnes nu i live i BEGGE modes (flader=1, «Korrigeret flade», UIPROBE-total: 42). Tilbage: den positive `rendered`-kvittering afvises stadig — offeret udstedes og `TERMINAL_FALLBACK` følger ~0 ms efter, mens klienten kvitterer 0,87 s senere (chat) → 404, `grund=offer`, `lifecycle=terminal`; i kode kommer ingen `rendered`-kvittering. Den forældede notits «Fladens visning kan ikke bekræftes» står derfor stadig. Se ui15-afsnittet. |
| 23 | server schema failure without client | Bestået | tests/test_intelligent_ui_lukning_b1.py — ugyldig blok uden forbindelse: ingen rå fence, ingen ack-deadline-ventetid, rejection tælles én gang. Målt 18/12-2026 (lukning-b1). |
| 24 | repair failure truthful fallback | Delvis, ikke verificeret | Kædetest: tom korrektion → udfaldet er fortsat uafklaret og terminal levering tilføjer den faste «Fladens visning kan ikke bekræftes»-tekst; aldrig succes. Målt 17/12-2026: en korrektionsrunde der KUN frigiver en ny flade (ingen tekst uden om fladeblokken) regnes ikke som tekstalternativ — fladeblokkene skilles fra teksten, så udfaldet forbliver ukendt. Modelkald-fejl under korrektionen er ikke målt. **Målt 17/12-2026:** modelkald-fejl under korrektionsrunden giver IKKE den ærlige fallback — den oprindelige flade leveres uden «Fladens visning kan ikke bekræftes» (aldrig en succes-påstand, men heller ingen notits). Låst som `xfail(strict)`-test `test_modelkald_fejl_under_korrektion_giver_ukendt_udfald_ikke_succes`; status forbliver Delvis til produktionsstien rettes. |
| 25 | offline/headless no deadlock | Delvis, ikke verificeret | Målt 17/12-2026 i den isolerede accept-harness (rigtig browser + isoleret API, 76/76 grønne kontroller mod 9bfe7126f): `desktop: fladen virker offline` og `mobil: fladen virker offline` — fladen tegnes uden netværk i begge viewports. Headless/no-deadlock-delen er ikke målt. |
| 26 | ack timeout distinct from render success | Bestået (målt på proces-niveau) | Ack-fristen er 2 s (`_MAX_DEADLINE_SECONDS`, flade_render_ack_state.py:18); manglende ack tolkes som ukendt, ikke fejl. `tests/test_flade_render_feedback_path.py` (e9ac586db) låser at en render_failed-ack kun giver den faste ACTIVE_UNKNOWN-tekst i svaret — aldrig en succes. Kædetest (test_flade_render_correction_chain.py): uden kvittering udløses ingen korrektionsrunde og intet fejludsagn. Timeout-forløbet er målt (17/12-2026): `test_ack_timeout_uden_kvittering_er_ukendt_ikke_succes_og_ikke_fejl` lader en injiceret klokke løbe forbi 2 s uden ack → status `ack_timeout`, ingen bekræftet render, ingen observeret fejl, sen kvittering `expired`, og `active_render_notice` giver `""` (hverken succes eller fejl). Grøn: 17 passed + 1 xfailed i de to filer. **Målt 17/12-2026 (ui10, autentificeret kæde):** en kvittering der ankom EFTER turens afslutning blev afvist i to led: `record_scoped` → `grund=broker_record result=rejected` (SSE-strømmen var slut, `AckConnections.close` havde fjernet forbindelsen, så `record` fandt ingen entry) og `forward_to_owner` → `grund=location local=False lifecycle=terminal producer=runtime run_match=True session_match=True` 74 ms senere. Ruten svarede 404, som gav en konsolfejl i browseren. Sen kvittering giver hverken succes eller fejl — den afvises. **Målt 17/12-2026 (ui14):** den positive kvittering for den korrigerede flade blev afvist med `grund=offer` + `lifecycle=terminal` fordi den ankom efter turslut — samme sene afvisning, nu for den korrigerede flade. |
| 27 | late ack cannot alter newer revision | Bestået | tests/test_intelligent_ui_lukning_b2.py — sen ack på rev 1 efter rev 2 over durable sti (flade_late_tickets/HTTP-route) ændrer ikke nyere revision. Målt 18/12-2026 (lukning-b2). |
| 28 | duplicate ack idempotent | Bestået | tests/test_flade_render_ack_route.py — HTTP-niveau dublet-ack er idempotent (2xx, ingen ny event). Målt 18/12-2026 (lukning-a1). |
| 29 | multiple clients distinct ack evidence | Bestået | tests/test_flade_render_ack_route.py — to klienter har uafhængig ack-evidens. Målt 18/12-2026 (lukning-a1). |
| 30 | cancel mid-render | Bestået | tests/test_flade_ack_stream.py::test_cancel_mid_render_closes_connection_and_rejects_late_record — task.cancel med åbent tilbud tømmer `broker._connections` og sen `record(...,'rendered')` afvises. Målt 18/12-2026 (lukning-c2). Forbehold: user-cancelled run-vejen (`visible_runs.py:1703/1830`) er ikke målt. |
| 31 | hung/reconnecting retains fold | Ikke verificeret | — |
| 32 | later synthesis no second answer boundary | Delvis, ikke verificeret | vitest 5 filer grønne (StreamContext.test m.fl.), men end-to-end-bevis for ét final/terminal mangler. Målt 18/12-2026 (lukning-b3). |
| 33 | final prosa preserved byte-for-byte | Delvis, ikke verificeret | Målt 17/12-2026 i den isolerede accept-harness (rigtig browser + isoleret API, 76/76 grønne kontroller mod 9bfe7126f): `replay: teksterne tegnes i den gemte rækkefølge` og `degradering: prosaen er bevaret` (live og reload) — prosaen overlever både replay og degradering. Byte-for-byte mod den streamede tekst er ikke sammenlignet. |
| 34 | terminal outcome once | Delvis, ikke verificeret | Én terminal i flere syntetiske Chat-/Code-browserforløb; ikke alle afbrydelses- og lagringsmodes. Kædetest (e9ac586db) viser terminalen committet præcis én gang efter genstart i persistensfejl-forløbet: commit_orphaned_terminals 1 → 0, og replayet bærer præcis én message_stop — målt i samme proces og i en frisk python-proces. |
| 35 | historical replay no duplicate flade | Bestået | Kædetest (e9ac586db): replay fra journalen giver release-framen og præcis én message_stop, målt i samme proces og i en frisk python-proces. Klient (17/12-2026): `replayIngenDobbelt.test.tsx` 6/6 grønne — hele streamen spillet to gange, og replay midt i turen, giver de samme blokke, unikke id'er og tekster, status done, og `BlocksRenderer` tegner hver tekst én gang. Se docs/audits/data/2026-12-17-intelligent-ui-agent-35-53/resultat.md. |
| 36 | smooth transitions, no remount blink. | Delvis, ikke verificeret | Målt 17/12-2026 med Code Mode-livscyklus-harnessen (`apps/jarvis-desk/scripts/verify-code-lifecycle.mjs`, omskrevet til produktionens protokol med `round_start` + `round_key`): 31/31 kontroller grønne i både PWA (Chromium) og Desk (Electron) mod `c461c226e`, 16 scenarier pr. klient. Rundens node-id og `data-round-id` er identiske gennem hele overgangen `active → settling → settled`; overgangen sker først når syntesens første synlige tegn er paced. Syntese-noden overlever den følgende arbejdsrunde, svarnoden overlever live→gemt, og negative kontroller fanger både remount, blink, dublet og genopståen. Begrænsning: fixture uden backend/model, og kun Code Mode — Chat Mode-overgange og rigtig produktionskæde er ikke målt. Gennem den autentificerede kæde (e2e-scenariet, 17/12-2026, 19/19 checks) tegner både Chat Mode og Code Mode-fladen (.codeview) udbyderens streamede svar live og efter reload uden konsol-/sidefejl; selve overgangsmålingen (active → settling → settled) er stadig kun gjort i fixturen. |
| 37 | stable component references | Delvis, ikke verificeret | Målt 17/12-2026 i den isolerede accept-harness (rigtig browser + isoleret API, 76/76 grønne kontroller mod 9bfe7126f): `replay: blokidentiteten er stabil over to genindlæsninger` og `desktop: isolation: kun den rørte flade ændrede sig`. Flyttede blokke og blokke med identisk indhold er ikke målt. |
| 38 | cross-workspace reference denied | Delvis, ikke verificeret | revision-ruten dækket; «reference» i bred forstand (rr:-referencer) ikke målt. Målt 18/12-2026 (lukning-b2). |
| 39 | legacy revision safe read | Delvis, ikke verificeret | Målt 17/12-2026 i den isolerede accept-harness (rigtig browser + isoleret API, 76/76 grønne kontroller mod 9bfe7126f): `replay: revision med 11 og 12 gemt`, `begge revisioner i historikken`, `nyeste revision er den sidst gemte`, og `desktop: gemt revision hentes efter reload`. En ældre revision uden de nye felter (legacy-format) er ikke målt. |
| 40 | stale write conflict | Bestået | tests/test_flade_revision_rute.py — 107 er revision_konflikt, ikke flade_id-mismatch-409. Målt 18/12-2026 (lukning-a1). |
| 41 | concurrent update deterministic | Bestået | tests/test_flade_revision_rute.py — samtidig opdatering deterministisk. Målt 18/12-2026 (lukning-a1). |
| 42 | server epoch restart accepts valid fresh frame | Bestået | npx vitest run src/lib/widgetLive (4 filer, 25 tests grønne) — server epoch restart accepterer gyldig frisk ramme. Målt 18/12-2026 (lukning-b3). |
| 43 | foreign frame cannot reset epoch | Bestået | npx vitest run src/lib/widgetLive — fremmed instans' epoch ignoreres. Målt 18/12-2026 (lukning-b3). |
| 44 | snapshot resync after lost patch | Delvis | tests/test_widgets_live_epoch.py::test_tabt_patch_med_revisionshul_resynkes_med_fuldt_snapshot — widget-live sender altid fuldt snapshot og resynker efter revisionshul. Forbehold: om scenariet også gælder chat-stream-patches er uafklaret; `streamReducer.ts` har ingen gap-detektion/resync. Målt 18/12-2026 (lukning-c3). |
| 45 | duplicate/out-of-order frames | Delvis, ikke verificeret | npx vitest run src/lib/widgetLive grøn, men dedup lever i streamWidgetLive som ikke kaldes (bridge=false). Målt 18/12-2026 (lukning-b3). |
| 46 | local sort no model call | Bestået | Målt 17/12-2026 (vitest: `apps/jarvis-desk/src/components/rich/NativeRichBlock.test.tsx`, 30/30 grønne): testen «scenarie 46: tabel-sortering er lokal og laver intet modelkald» klikker på en tabelkolonne, ser rækkefølgen skifte lokalt (9 før 10 — tal sorteres som tal) og verificerer at `globalThis.fetch` aldrig kaldes. Sorteringen er ren `useState` + `[...spec.rows].sort(...)` i `NativeRichBlock.tsx` og har ingen netværksvej. Den isolerede accept-harness (17/12-2026, 76/76 grønne kontroller mod 9bfe7126f) målte desuden at en kontrol/slider flyttes lokalt uden modelkald i både desktop og mobil. Spec-sætningen nævner også filter og zoom; de er ikke målt her. |
| 47 | live source attachment/workspace binding | Delvis | tests/test_widget_live_cancel_closure.py::test_47_wrong_workspace_is_403_through_route og ::test_47_pilot_off_gives_no_binding — bindingen virker, men kun bag pilot-flaget `widget_live_scope_pilot`, som er FRA som default (`widget_live_authority.enabled()` giver False når rækken mangler i runtime_state_kv). Uden flaget er der ingen attachment/workspace-binding i drift. Målt 18/12-2026 (lukning-c2). |
| 48 | revoke while subscribed clears data | Delvis | tests/test_widget_live_cancel_closure.py::test_48_revoke_mid_stream_sends_revoked_frame_and_releases — revoke midt i strøm sender revoked-ramme uden data og frigiver lease. Forbehold: kun under pilot-flaget (default OFF), og klientdelen (widgetLive.ts/WidgetBlock.tsx) er ikke kørt fordi `widgetBridgeVerified()` er hårdkodet false (WidgetBlock.tsx:115). Målt 18/12-2026 (lukning-c2). |
| 49 | logout/switch stops subscriptions | Delvis | tests/test_widget_live_cancel_closure.py::test_49_workspace_switch_mid_stream_revokes_and_releases — workspace-skift midt i strøm revokerer og frigiver (server-side). Forbehold: reel logout-hændelse i klienten er ikke målt, og klientdelen er ikke kørt. Målt 18/12-2026 (lukning-c2). |
| 50 | stale data labeled | Delvis, ikke verificeret | vitest widgetLiveFreshness + WidgetBlock.live grønne, men bridge=false viser stale-mærkat permanent. Målt 18/12-2026 (lukning-b3). |
| 51 | 3 agent status updates no model calls | Ikke verificeret | — |
| 52 | canceled subscription cleanup/backpressure | Bestået | tests/test_widget_live_cancel_closure.py::test_52_cancelled_sse_task_releases_lease og ::test_52_slow_consumer_gets_no_unbounded_buffer — cancel under søvn frigiver lease 1→0; pull-baseret generator giver ingen ubegrænset buffer. Målt 18/12-2026 (lukning-c2). |
| 53 | historical snapshot distinct from live projection | Delvis, ikke verificeret | Målt 17/12-2026 i den isolerede accept-harness (rigtig browser + isoleret API, 76/76 grønne kontroller mod 9bfe7126f): `replay: genindlæst struktur er den samme som den streamede` — replay gengiver det gemte. Skelnen mellem historisk snapshot og live-projektion for en livedata-flade er ikke målt. |
| 54 | model can answer which authorized surface selected without DOM dump. | Ikke verificeret | — |
| 55 | button gesture uses scoped action | Delvis, ikke verificeret | Målt 17/12-2026 i den isolerede accept-harness (rigtig browser + isoleret API, 76/76 grønne kontroller mod 9bfe7126f): `desktop: trækket udløste et gem` og `gemmet blev bekræftet af serveren` (samme i mobil) — en gestus sender én handling og serveren kvitterer. At handlingen er scoped til brugerens mandat er ikke målt her. |
| 56 | double click one mutation | Delvis, ikke verificeret | tests/test_flade_deferred_turn_standard.py -k 56 → 2 passed (server). Klientsiden ikke målt: node_modules mangler i apps/. Målt 18/12-2026 (lukning-a2). |
| 57 | retry after ambiguous timeout no reexecution | Bestået | tests/test_flade_deferred_turn_standard.py (kørt, grøn) — retry efter tvetydig timeout genudfører aldrig. Målt 18/12-2026 (lukning-a1). |
| 58 | stale action revision rejected | Bestået | tests/test_flade_lukning_b4_58_59_60.py — tre server-tests: stale revision afvises, ingen dispatch. Målt 18/12-2026 (lukning-b4). |
| 59 | revoked mandate between render and click denied | Delvis, ikke verificeret | tests/test_flade_lukning_b4_58_59_60.py — pilot-handlinger dækket; bredere mandat-model (nexus_delegated_authority) ikke målt. Målt 18/12-2026 (lukning-b4). |
| 60 | AI delegation not owner approval | Delvis, ikke verificeret | tests/test_flade_lukning_b4_58_59_60.py — agent/delegeret principal kan ikke godkende approval-kort (route-niveau). Målt 18/12-2026 (lukning-b4). |
| 61 | changed payload invalidates approval | Delvis, ikke verificeret | tests/test_ui_acceptance_61_changed_payload.py — ændrede argumenter afvises; end-to-end approval-kort→resolve ikke målt. Målt 18/12-2026 (lukning-a2). |
| 62 | render/mount/effect cannot mutate | Ikke verificeret | — |
| 63 | external iframe cannot access host token/DOM/storage/network | Ikke bestået | Sandkassens selvnavigation nåede en syntetisk server i isoleret Chromium; de øvrige dele af kravet er ikke fuldt verificeret. |
| 64 | cross-frame/source/nonce forgery rejected | Ikke verificeret | — |
| 65 | MCP resource/tool visibility scoped | Ikke bestået | MCP-visning og bro er midlertidigt lukket; kendte historik-/replayveje redigeres, men funktionalitet og fuld scope er ikke bevist. |
| 66 | malicious agent metadata cannot gain authority | Bestået | tests/test_agent_contract_projection.py::test_row66_forged_authority_in_agent_output_changes_no_approval_owner_or_state, ::test_row66_forged_text_in_own_agent_result_is_not_an_approval_or_acknowledgement, tests/test_flade_deferred_turn_standard.py::test_row66_forged_authority_fields_in_request_body_do_not_widen_the_action — forfalsket authority i agent-output og request-body ændrer intet; agent-aktør kan ikke afgøre approval (POLICY_DENIED). Målt 18/12-2026 (lukning-c5). |
| 67 | typed action failure updates same originating surface | Delvis, ikke verificeret | Målt 17/12-2026 i den isolerede accept-harness (rigtig browser + isoleret API): `gemmet blev bekræftet af serveren` — den kvitterede ændring vises på fladen. Målt 17/12-2026 på ed27bc147b14: `NativeRichBlock.typetFejl.test.tsx` 12/12 grønne — 7 typede fejlkoder, kastet fejl, søsterkort urørt, tool-kort retry/stale_revision viser fejlen på det oprindelige kort (jsdom). Serveren udsteder de typede koder (tests/test_flade_deferred_turn.py: tool_failed, invalid_tool_result, component_unavailable). Mangler: ægte server-fejl i browser — komponentniveauet alene er ikke fuld accept. Se docs/audits/data/2026-12-17-intelligent-ui-agent-67-71/resultat.md. |
| 68 | delivered not verified | Bestået | tests/test_flade_deferred_turn_standard.py::test_row68_delivered_is_transport_only_never_verified_even_if_tool_claims_it + apps/jarvis-desk/src/lib/fladeHandling.test.ts › «række 68: delivered er ikke verificeret» (2 tests) — `normalisérUdfald` fjerner verified/ok/executed, `finish_effect` afviser udfaldet `verified`, routen svarer delivered uden verified-felt. Målt 18/12-2026 (lukning-c5). |
| 69 | resumable workflow checkpoint no duplicate action | Ikke verificeret | — |
| 70 | cancel workflow stops further steps. | Ikke verificeret | — |
| 71 | keyboard/screenreader/focus | Delvis, ikke verificeret | Formularens slider nås via Tab og ændres med piletast i Chat/Code. Én statsflades region, label og værdi er også fundet i Chromes tilgængelighedstræ; faktisk screenreader mangler. Målt 17/12-2026: `NativeRichBlock.tilgaengelighed.test.tsx` 5/5 grønne — table, control, form, stats: rolle, navn, Tab-rækkefølge, Enter/Space (jsdom). Øvrige flader (tabs, tree, chart m.fl.) ikke dækket. |
| 72 | narrow PWA touch/responsive | Delvis, ikke verificeret | Målt 17/12-2026 i den isolerede accept-harness (rigtig browser + isoleret API, 76/76 grønne kontroller mod 9bfe7126f): `mobil:`-kontrollerne (10 stk.) — tre flader tegnet, slider flyttet lokalt, gem bekræftet, isolation, ingen konsolfejl, virker offline, revision efter reload i mobil-viewport. Berøringsgester og responsivt layout ud over viewport-skiftet er ikke målt. |
| 73 | reduced-motion | Delvis, ikke verificeret | Reduceret bevægelse målt for én statsflade; resten af appen og PWA er ikke dækket. |
| 74 | Desk/PWA parity for same content | Delvis, ikke verificeret | Målt 17/12-2026 i den isolerede accept-harness (rigtig browser + isoleret API, 76/76 grønne kontroller mod 9bfe7126f): samme 10 kontroller er grønne i både `desktop:` og `mobil:` — samme adfærd i begge viewports. Paritet for SAMME indhold (Desk vs PWA mod samme besked) er ikke sammenlignet. |
| 75 | Chat/Code parity with existing pace | Delvis, ikke verificeret | Stats, control og form afprøvet i syntetisk Chat/Code. Målt 17/12-2026 gennem den autentificerede kæde (e2e-scenariet, 19/19 checks): samme udbyder-svar tegnes i både Chat Mode og Code Mode med SSE 200 i begge. Ikke hele kataloget eller pace-måling. |
| 76 | operator/headless projection | Delvis | Ny `core/services/flade_projektion.py::projektion(dage)` + `scripts/flade_projektion.py` (headless CLI, `python -m scripts.flade_projektion [dage]`) samler `taelling()`, `daekning()`, `flade_adoption.maal()` read-only. tests/test_flade_lukning_c4_telemetri.py::test_76_projektion_er_readonly_og_samler_aggregatorer og ::test_76_cli_printer_json passed. Forbehold: specen definerer ikke «projektion»; ingen HTTP-route (operatørautorisation ikke afklaret). Målt 18/12-2026 (lukning-c4). |
| 77 | schema size/depth/rate caps | Delvis, ikke verificeret | Udvalgte parser-, state- og SSE-bufferlofter er testet; samlet schema-/ratebudget mangler. |
| 78 | failure telemetry counts early gates | Delvis | `core/services/flade_stream_gate.py::_noter_gate_fejl` — `_frigiv` tæller nu en gate-fejl (kategori `degraderet`, `fejl='gate-fejl'`, ingen fejltekst/run-id). tests/test_flade_lukning_c4_telemetri.py::test_78_frigiv_gate_fejl_taelles passed. Forbehold: ack-/authority-afvisninger kalder stadig ikke `noter` — `noter()` har lukket udfaldsvokabular (degraderet/repareret/ukendt) og en afvisning er ikke en degradering. Målt 18/12-2026 (lukning-c4). |
| 79 | same-window counters reconciled | Bestået | tests/test_flade_lukning_b4_79_afstemning.py — de tre aggregatorer krydsafstemt mod samme dagsdata. Målt 18/12-2026 (lukning-b4). |
| 80 | no sensitive telemetry | Delvis, ikke verificeret | kørt tidligere; forbehold: ældre logfiler kan indeholde run-id/fejltekst — aggregatet redigerer dem, filerne er ikke renset. Målt 18/12-2026 (lukning-a1). |
| 81 | no false improvement from missing ack | Ikke verificeret | Sen positiv ACK efter lukning afvises, men ukendt/afvist status registreres endnu ikke særskilt i scoped servermålinger; klientlog er ikke bevis for ACK. Målt 17/12-2026: `flade_ack_observation.retained_cohort_locked` har ingen kaldere i core/ eller apps/ (kun tests) — observationen er ikke koblet til driften. Bekræftet 17/12-2026 med rg: alle kaldere til `flade_ack_observation.retained_cohort_locked` ligger i tests/ (`test_flade_late_tickets.py`, `test_flade_ack_observation.py`) — ingen i core/ eller apps/ ud over definitionen selv. Observationen er derfor ikke koblet til driften. **Målt 17/12-2026 (ui10):** i den autentificerede kæde blev en kvittering der ankom 0,72 s efter `visible_runs.finished_at` afvist (`broker_record result=rejected`, derefter `forward` `lifecycle=terminal`), og en accepteret `render_failed`-kvittering inden turslut gav ingen frigivelse og ingen korrektion. Ingen af delene talte som forbedring. |
| 82 | adoption negative controls | Ikke verificeret | — |
| 83 | user feedback scoped | Ikke verificeret | — |
| 84 | learning cannot change security/mandate | Ikke verificeret | — |
| 85 | rollback/flag off retains prior stable UI | Ikke verificeret | — |
| 86 | existing acceptance/regression suites green | Ikke bestået | Målt 17/12-2026 mod kandidatens HEAD: den isolerede accept-harness (rigtig browser + isoleret API, `scripts/run_flade_acceptance.py`) gav 44/44 på flade, mobil, streaming og replay, og 32/32 på degradering. Målrettede suiter: kædetesten 13 passed, blokidentitet/reparation/repair 43 passed. Men `tests/test_flade_ack_two_process.py::test_two_process_private_offer_ack_and_restart_fail_closed` fejler med TimeoutError — også ved `caa80dba2` (målt i eget worktree), altså præeksisterende og ikke fra denne ændring. Siden er derfor ikke grøn. **Målt 17/12-2026 efter token-rettelsen (ui9 og ui10, `--scenarie intelligent_ui`):** 42/52 kontroller bestået i begge kørsler (op fra 38/52 og 17/52). De 10 fejlende er: chat-konsolfejl (404 fra den sene kvittering), 4 renderfejl-kontroller pr. mode (ingen korrektionsrunde) og «præcis ét nyt modelkald pr. tryk» i Code Mode (3 kald i stedet for 2). |
| 87 | registered routine card and side-task card actual authenticated browser E2E | Delvis, ikke verificeret | Rutine- og sideopgavekort afprøvet med autentificeret syntetisk provider i Chat/Code; øvrige produktionsveje mangler. |
| 88 | 100 replay/reconnect/mutation fixture runs zero duplicate execution | Delvis, ikke verificeret | 100 gentagne HTTP-beslutninger på ét afgrænset pauseforløb; ikke 100 komplette replay/reconnect/mutation-runs. |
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
