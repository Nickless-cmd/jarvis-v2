# Intelligent UI vNext — autoritativ arbejdsplan

Grundlag: [specifikationen](../specs/2026-12-15-intelligent-ui-vnext.md), [acceptmatrixen](2026-12-15-intelligent-ui-acceptance.md) (90 scenarier) og [baseline](2026-12-15-intelligent-ui-baseline.md).

Gren: `codex/intelligent-ui-vnext`. Baseline for denne plan: `35dc58ea4` (målt 16/12-2026).

**Status opdateres kun når evidens er efterprøvet.** En agents afsluttende tekst er ikke evidens. En grøn unit-test er ikke E2E. En eksisterende testfil er ikke tilstrækkelig dækning.

## Status-akser

| Akse | Betyder |
|---|---|
| Implementeret | Koden findes på grenen. |
| Produktionskalder | En faktisk kaldkæde fra produktionsindgang til forbruger er fundet og målt. |
| Aktiveret | Flag eller konfiguration er tændt i drift — eller mekanismen er ubetinget. |
| Testet | En test er kørt og grøn. |
| E2E | Hele kæden er observeret i en kørende klient. |
| Accepteret | Alle relevante scenarier bestået med evidens. |

En kapabilitet er først færdig når den er **sikkert aktiverbar**, har **faktiske produktionskaldere**, virker **gennem hele kæden** og opfylder **sine acceptscenarier**.

## De 22 kapabiliteter

| # | Kapabilitet | Implementeret | Produktionskalder | Aktiveret | Test | E2E | Resterende arbejde |
|---|---|---|---|---|---|---|---|
| 01 | Tool-aware UI | Delvis | Ja — side_task_tools.py:82, routine_readonly_tool.py:71 → visible_runs_sse_v2.py:1165 → RegisteredPresentations.tsx | Flag | Testfiler findes | Nej | Kun 2 værktøjer registreret; generel værktøjsaktivitet vises af eksisterende chips |
| 02 | Typed Response Contracts | Delvis | Ja — tool_presentation_registry.py:21-23 | Flag | Testfiler findes | Nej | Kortet er titel + tekst i ét afsnit; øvrige resultater er fritekst eller JSON |
| 03 | UI-beslutning | Delvis | Ja — surface_tools.py:325 (vaelg_flade) | Main | Testfiler findes | Nej | Træfsikkerhed ikke målt |
| 04 | UI-selvindsigt | Delvis | Render-ack findes; ingen reference til flade_revision i værktøjer, prompt eller visible_runs | Flag | Testfiler findes | Nej | Modellen kan ikke læse fladens tilstand |
| 05 | Tovejs-UI | Ja, delvist | Ja — fladeHandling.ts → flade_deferred_turn.py:206 | Main (pilot: Flag) | Testfiler findes | Nej | Instans og revision valideres ikke i standardstien |
| 06 | Levende UI | Delvis | Ja — widgets_live.py → widgetLive.ts | Main (scope: Flag) | Testfiler findes | Nej | Kun HTML-widgets og faste kilder |
| 07 | Livscyklus | Delvis | Revisioner findes; ingen samlet livscyklus | Main | Testfiler findes | Nej | Ingen samlet livscyklus |
| 08 | Delt tilstand | Delvis | Ja — NativeRichBlock.tsx → flade_revision_rute.py:38 → flade_revision.py | Main (scope: Flag) | Testfiler findes | Nej | Scope-styring er flag-baseret |
| 09 | Inkrementel UI | Delvis | Kun revisioner | Main (kun revisioner) | Testfiler findes | Nej | Ingen generelle patches på stabile komponent-id'er |
| 10 | Klientbevidsthed | Delvis | desk_render_capability.py køres manuelt | Nej | Testfiler findes | Nej | Ingen produktionsimport eller handshake |
| 11 | Adaptiv præsentation | Nej | Intet fundet | Nej | — | Nej | Skal bygges |
| 12 | Workflow-UI | Kun fundament | Formularer og pause_and_ask findes | Nej | — | Nej | Checkpoint og genoptagelse mangler |
| 13 | Handlingskontrakter | Delvis | Ja — flade_action_manifest.py og receipts.claim i ruten | Flag | Testfiler findes | Nej | Uden flaget ingen idempotens i ruten |
| 14 | Vedvarende UI | Delvis | Revisioner holdbare; flade_surface_provenance.py er proceslokal | Main / Flag | Testfiler findes | Nej | Provenance går tabt ved genstart |
| 15 | Identitet og referencer | Delvis | Baseline noterer at klientens og serverens widget-id beregnes forskelligt | Flag | Testfiler findes | Nej | Ikke efterprøvet på HEAD |
| 16 | Multi-agent-UI | Nej | Intet fundet | Nej | — | Nej | Skal bygges |
| 17 | Eksterne app-flader | Ja | McpAppBlock.tsx returnerer altid «midlertidigt utilgængelig» | Slået fra på grenen | Testfiler findes | Nej | Sikkerhedsgrænse scenarie 63 er ikke løst |
| 18 | Fejlgenopretning | Delvis | Ja — visible_runs.py:5705 | Main (korrektion), Flag (klientfejl) | Testfiler findes | Nej | Scenarie 22 ikke bestået |
| 19 | Tilgængelighed og responsivitet | Delvis | Enkelte aria-live | Main | Lidt | Nej | Skærmlæser og smal skræm ikke verificeret |
| 20 | Ressourcestyring | Delvis | Enkelte lofter | Main | Testfiler findes | Nej | Intet samlet token- eller latensbudget |
| 21 | Observerbarhed | Delvis | Ja — flade_stream_gate.py → flade_server_taeller.py | Main | Testfiler findes | Nej | Ingen flade.*-events på eventbus |
| 22 | Læring og udvikling | Kun tælling | — | Main | Testfiler findes | Nej | Læring mangler |

## De 90 acceptscenarier

| Nr | Forventning | Implementering | Produktionskalder | Aktivering | Test | E2E-evidens | Afhængigheder | Resterende arbejde |
|---|---|---|---|---|---|---|---|---|
| 01 | native routine success safe card | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 02 | failure cannot use success card | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 03 | pending/partial truthful | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 04 | verify vs reported distinguished | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 05 | required fallback when unsupported client | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 06 | optional no-card for trivial answer | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 07 | registry version mismatch | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 08 | malicious external response guidance ignored | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 09 | malicious nested secret field | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 10 | visibility across stream/persist/reload/share/export/error/log | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 11 | user-authorized ID visible on request | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 12 | unclassified field denied | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 13 | same-run wrong tool_id rejected | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 14 | other-run same tool_id rejected | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 15 | batch partial failure maps exact call | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 16 | batch replay no duplicate card | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 17 | compact prompt no repeated full catalog | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 18 | tool not available no fabricated UI. | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 19 | split markers/JSON at arbitrary SSE deltas | Delvis, ikke verificeret | Ikke målt | Ikke målt | Ikke målt | Alle todelte split og 100 tilfældige fragmenteringer for udvalgte flader; øvrige varianter mangler. | — | Luk evidenshullet: Alle todelte split og 100 tilfældige fragmenteringer for udvalgte flader; øvrige varianter mangler. |
| 20 | invalid/malformed native block no raw JSON | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 21 | HTML sandbox fail-closed | Delvis, ikke verificeret | Ikke målt | Ikke målt | Ikke målt | Guard-/HTML-pakningsfejl afvises i målrettede tests; alle iframe-/MCP-varianter er ikke bevist. | — | Luk evidenshullet: Guard-/HTML-pakningsfejl afvises i målrettede tests; alle iframe-/MCP-varianter er ikke bevist. |
| 22 | actual client render failure same-turn bounded repair | Ikke bestået | Ikke målt | Ikke målt | Ikke målt | En tidligere syntetisk browserprøve fik faktafallback, men aktiv faktafallback er nu lukket efter reproduceret ejer-ABA-race. Sikker genopretning og reel provider mangler. | — | Luk evidenshullet: En tidligere syntetisk browserprøve fik faktafallback, men aktiv faktafallback er nu lukket efter reproduceret ejer-ABA-race. Sikker genopretning og reel provider mangler. |
| 23 | server schema failure without client | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 24 | repair failure truthful fallback | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 25 | offline/headless no deadlock | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 26 | ack timeout distinct from render success | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 27 | late ack cannot alter newer revision | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 28 | duplicate ack idempotent | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 29 | multiple clients distinct ack evidence | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 30 | cancel mid-render | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 31 | hung/reconnecting retains fold | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 32 | later synthesis no second answer boundary | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 33 | final prosa preserved byte-for-byte | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 34 | terminal outcome once | Delvis, ikke verificeret | Ikke målt | Ikke målt | Ikke målt | Én terminal i flere syntetiske Chat-/Code-browserforløb; ikke alle afbrydelses- og lagringsmodes. | — | Luk evidenshullet: Én terminal i flere syntetiske Chat-/Code-browserforløb; ikke alle afbrydelses- og lagringsmodes. |
| 35 | historical replay no duplicate flade | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 36 | smooth transitions, no remount blink. | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 37 | stable component references | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 38 | cross-workspace reference denied | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 39 | legacy revision safe read | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 40 | stale write conflict | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 41 | concurrent update deterministic | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 42 | server epoch restart accepts valid fresh frame | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 43 | foreign frame cannot reset epoch | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 44 | snapshot resync after lost patch | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 45 | duplicate/out-of-order frames | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 46 | local sort no model call | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 47 | live source attachment/workspace binding | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 48 | revoke while subscribed clears data | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 49 | logout/switch stops subscriptions | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 50 | stale data labeled | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 51 | 3 agent status updates no model calls | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 52 | canceled subscription cleanup/backpressure | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 53 | historical snapshot distinct from live projection | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 54 | model can answer which authorized surface selected without DOM dump. | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 55 | button gesture uses scoped action | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 56 | double click one mutation | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 57 | retry after ambiguous timeout no reexecution | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 58 | stale action revision rejected | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 59 | revoked mandate between render and click denied | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 60 | AI delegation not owner approval | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 61 | changed payload invalidates approval | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 62 | render/mount/effect cannot mutate | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 63 | external iframe cannot access host token/DOM/storage/network | Ikke bestået | Ikke målt | Ikke målt | Ikke målt | Sandkassens selvnavigation nåede en syntetisk server i isoleret Chromium; de øvrige dele af kravet er ikke fuldt verificeret. | — | Luk evidenshullet: Sandkassens selvnavigation nåede en syntetisk server i isoleret Chromium; de øvrige dele af kravet er ikke fuldt verificeret. |
| 64 | cross-frame/source/nonce forgery rejected | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 65 | MCP resource/tool visibility scoped | Ikke bestået | Ikke målt | Ikke målt | Ikke målt | MCP-visning og bro er midlertidigt lukket; kendte historik-/replayveje redigeres, men funktionalitet og fuld scope er ikke bevist. | — | Luk evidenshullet: MCP-visning og bro er midlertidigt lukket; kendte historik-/replayveje redigeres, men funktionalitet og fuld scope er ikke bevist. |
| 66 | malicious agent metadata cannot gain authority | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 67 | typed action failure updates same originating surface | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 68 | delivered not verified | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 69 | resumable workflow checkpoint no duplicate action | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 70 | cancel workflow stops further steps. | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 71 | keyboard/screenreader/focus | Delvis, ikke verificeret | Ikke målt | Ikke målt | Ikke målt | Formularens slider nås via Tab og ændres med piletast i Chat/Code. Én statsflades region, label og værdi er også fundet i Chromes tilgængelighedstræ; faktisk screenreader og øvrige kontroller mangler. | — | Luk evidenshullet: Formularens slider nås via Tab og ændres med piletast i Chat/Code. Én statsflades region, label og værdi er også fundet i Chromes tilgængelighedstræ; faktisk screenreader og øvrige kontroller mangler. |
| 72 | narrow PWA touch/responsive | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 73 | reduced-motion | Delvis, ikke verificeret | Ikke målt | Ikke målt | Ikke målt | Reduceret bevægelse målt for én statsflade; resten af appen og PWA er ikke dækket. | — | Luk evidenshullet: Reduceret bevægelse målt for én statsflade; resten af appen og PWA er ikke dækket. |
| 74 | Desk/PWA parity for same content | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 75 | Chat/Code parity with existing pace | Delvis, ikke verificeret | Ikke målt | Ikke målt | Ikke målt | Stats, control og form afprøvet i syntetisk Chat/Code; ikke hele kataloget eller pace-måling. | — | Luk evidenshullet: Stats, control og form afprøvet i syntetisk Chat/Code; ikke hele kataloget eller pace-måling. |
| 76 | operator/headless projection | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 77 | schema size/depth/rate caps | Delvis, ikke verificeret | Ikke målt | Ikke målt | Ikke målt | Udvalgte parser-, state- og SSE-bufferlofter er testet; samlet schema-/ratebudget mangler. | — | Luk evidenshullet: Udvalgte parser-, state- og SSE-bufferlofter er testet; samlet schema-/ratebudget mangler. |
| 78 | failure telemetry counts early gates | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 79 | same-window counters reconciled | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 80 | no sensitive telemetry | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 81 | no false improvement from missing ack | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 82 | adoption negative controls | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 83 | user feedback scoped | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 84 | learning cannot change security/mandate | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 85 | rollback/flag off retains prior stable UI | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 86 | existing acceptance/regression suites green | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 87 | registered routine card and side-task card actual authenticated browser E2E | Delvis, ikke verificeret | Ikke målt | Ikke målt | Ikke målt | Rutine- og sideopgavekort afprøvet med autentificeret syntetisk provider i Chat/Code; øvrige produktionsveje mangler. | — | Luk evidenshullet: Rutine- og sideopgavekort afprøvet med autentificeret syntetisk provider i Chat/Code; øvrige produktionsveje mangler. |
| 88 | 100 replay/reconnect/mutation fixture runs zero duplicate execution | Delvis, ikke verificeret | Ikke målt | Ikke målt | Ikke målt | 100 gentagne HTTP-beslutninger på ét afgrænset pauseforløb; ikke 100 komplette replay/reconnect/mutation-runs. | — | Luk evidenshullet: 100 gentagne HTTP-beslutninger på ét afgrænset pauseforløb; ikke 100 komplette replay/reconnect/mutation-runs. |
| 89 | simultaneous users isolated | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |
| 90 | unknown client/catalog version text fallback. | Ikke målt | Ikke målt | Ikke målt | Ikke målt | Nej | — | Verificér scenariet mod grenen og registrér evidens |

## Vertikale leverancer

- **A.** Værktøjsresultat → typed Response Contract → sikker dataprojektion → registreret eller generativ flade.
- **B.** Modelgenereret flade → validering → klientrendering → faktisk render-feedback → begrænset modelstyret recovery inden afslutning.
- **C.** Brugerinteraktion → autoriseret handling → verificeret resultat → opdateret flade → holdbar persistens.
- **D.** Levende data → autoriseret abonnement → inkrementel opdatering → reconnect og replay → tilbagekaldelse.
- **E.** Hele forløbet i Chat Mode og Code Mode uden at beskadige rundelinje, hovedfold og svargrænse.

## Blokeringer (målt 16/12-2026)

- **CI på grenen:** 5 røde jobs (`desk (browser-målinger)`, `flade-accept`, `mobile`, `desk lint/test`, `python-vagter`). På `main` er 2 røde (`desk lint/test`, `python-vagter`) → 3 er regressioner.
- **`WidgetBlock`/MCP:** bevidst slået fra (`widgetBridgeVerified()` returnerer `false`). Sikkerhedsnedlukning, ikke en løsning. 21 af 24 browser-målingsfejl stammer herfra.
- **WIP-commit `c0efdb051`:** 572 filer. Ikke afgrænset i logiske pakker endnu.
- **P0-agentkontrakten:** ikke leveret — executoren døde på deadline 16/12 uden artefakter.
