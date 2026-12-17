# Intelligent UI vNext: acceptmatrix

Sideopgave `side-821e91464a`. Baseline `a9dc14f17767e2c4021659cc5f5f45a628f158c4`. Forventningerne er gengivet fra [specifikationen](../specs/2026-12-15-intelligent-ui-vnext.md). Status er ikke en påstand om at den eksisterende kode fejler: hvert scenarie kræver sin egen efterprøvede evidens før det markeres bestået.

| Nr. | Forventning | Status | Evidens |
|---:|---|---|---|
| 01 | native routine success safe card | Ikke verificeret | — |
| 02 | failure cannot use success card | Ikke verificeret | — |
| 03 | pending/partial truthful | Ikke verificeret | — |
| 04 | verify vs reported distinguished | Ikke verificeret | — |
| 05 | required fallback when unsupported client | Ikke verificeret | — |
| 06 | optional no-card for trivial answer | Ikke verificeret | — |
| 07 | registry version mismatch | Ikke verificeret | — |
| 08 | malicious external response guidance ignored | Ikke verificeret | — |
| 09 | malicious nested secret field | Ikke verificeret | — |
| 10 | visibility across stream/persist/reload/share/export/error/log | Delvis, ikke verificeret | Blokidentitet (03f9a13e1bb0): `tests/test_blok_identitet_kaede.py` måler gennem den faktiske run-generator + v2-oversætter at tekstblokkens `blok_id` er det samme i SSE-framen, i den gemte `content_json` og efter genindlæsning, og at korrektionen adresserer netop den blok (reparationen bevarer id'et). `tekst_blok_id()` reserverer id'et før blokken findes. Share/export/error/log-vejene er ikke målt. |
| 11 | user-authorized ID visible on request | Ikke verificeret | — |
| 12 | unclassified field denied | Ikke verificeret | — |
| 13 | same-run wrong tool_id rejected | Ikke verificeret | — |
| 14 | other-run same tool_id rejected | Ikke verificeret | — |
| 15 | batch partial failure maps exact call | Ikke verificeret | — |
| 16 | batch replay no duplicate card | Ikke verificeret | — |
| 17 | compact prompt no repeated full catalog | Ikke verificeret | — |
| 18 | tool not available no fabricated UI. | Ikke verificeret | — |
| 19 | split markers/JSON at arbitrary SSE deltas | Delvis, ikke verificeret | Alle todelte split og 100 tilfældige fragmenteringer for udvalgte flader; øvrige varianter mangler. |
| 20 | invalid/malformed native block no raw JSON | Ikke verificeret | — |
| 21 | HTML sandbox fail-closed | Delvis, ikke verificeret | Guard-/HTML-pakningsfejl afvises i målrettede tests; alle iframe-/MCP-varianter er ikke bevist. |
| 22 | actual client render failure same-turn bounded repair | Delvis, ikke verificeret | Kædetest (test_flade_render_correction_chain.py, gennem den faktiske run-generator): en verificeret render_failed-ack ved rundeslut udløser én begrænset korrektionsrunde; modellen får struktureret runtime-feedback bundet til surface_id+revision og leverer et tekstalternativ; terminal levering bærer ingen forældet fejl. Målt 17/12-2026 (13 passed): gentagen renderfejl på en ny flade forbliver ukendt (registret afviser den anden fejlkvittering — one-shot reserverer runnets ene), og en ny frigivelse UDEN positiv kvittering tæller ikke som vellykket korrektion; med positiv kvittering gør den. Acken er sat i proces-registret (syntetisk klient) — reel browser-E2E af ack-vejen mangler. |
| 23 | server schema failure without client | Ikke verificeret | — |
| 24 | repair failure truthful fallback | Delvis, ikke verificeret | Kædetest: tom korrektion → udfaldet er fortsat uafklaret og terminal levering tilføjer den faste «Fladens visning kan ikke bekræftes»-tekst; aldrig succes. Målt 17/12-2026: en korrektionsrunde der KUN frigiver en ny flade (ingen tekst uden om fladeblokken) regnes ikke som tekstalternativ — fladeblokkene skilles fra teksten, så udfaldet forbliver ukendt. Modelkald-fejl under korrektionen er ikke målt. |
| 25 | offline/headless no deadlock | Ikke verificeret | — |
| 26 | ack timeout distinct from render success | Delvis, ikke verificeret | Ack-fristen er 2 s (`_MAX_DEADLINE_SECONDS`, flade_render_ack_state.py:18); manglende ack tolkes som ukendt, ikke fejl. `tests/test_flade_render_feedback_path.py` (e9ac586db) låser at en render_failed-ack kun giver den faste ACTIVE_UNKNOWN-tekst i svaret — aldrig en succes. Kædetest (test_flade_render_correction_chain.py): uden kvittering udløses ingen korrektionsrunde og intet fejludsagn. Selve timeout-forløbet (klokke uden ack) er ikke målt ende-til-ende. |
| 27 | late ack cannot alter newer revision | Ikke verificeret | — |
| 28 | duplicate ack idempotent | Ikke verificeret | — |
| 29 | multiple clients distinct ack evidence | Ikke verificeret | — |
| 30 | cancel mid-render | Ikke verificeret | — |
| 31 | hung/reconnecting retains fold | Ikke verificeret | — |
| 32 | later synthesis no second answer boundary | Ikke verificeret | — |
| 33 | final prosa preserved byte-for-byte | Ikke verificeret | — |
| 34 | terminal outcome once | Delvis, ikke verificeret | Én terminal i flere syntetiske Chat-/Code-browserforløb; ikke alle afbrydelses- og lagringsmodes. Kædetest (e9ac586db) viser terminalen committet præcis én gang efter genstart i persistensfejl-forløbet: commit_orphaned_terminals 1 → 0, og replayet bærer præcis én message_stop — målt i samme proces og i en frisk python-proces. |
| 35 | historical replay no duplicate flade | Delvis, ikke verificeret | Kædetest (e9ac586db): replay fra journalen giver release-framen og præcis én message_stop, målt i samme proces og i en frisk python-proces. Klientens replay-vej er ikke dækket. |
| 36 | smooth transitions, no remount blink. | Ikke verificeret | — |
| 37 | stable component references | Ikke verificeret | — |
| 38 | cross-workspace reference denied | Ikke verificeret | — |
| 39 | legacy revision safe read | Ikke verificeret | — |
| 40 | stale write conflict | Ikke verificeret | — |
| 41 | concurrent update deterministic | Ikke verificeret | — |
| 42 | server epoch restart accepts valid fresh frame | Ikke verificeret | — |
| 43 | foreign frame cannot reset epoch | Ikke verificeret | — |
| 44 | snapshot resync after lost patch | Ikke verificeret | — |
| 45 | duplicate/out-of-order frames | Ikke verificeret | — |
| 46 | local sort no model call | Ikke verificeret | — |
| 47 | live source attachment/workspace binding | Ikke verificeret | — |
| 48 | revoke while subscribed clears data | Ikke verificeret | — |
| 49 | logout/switch stops subscriptions | Ikke verificeret | — |
| 50 | stale data labeled | Ikke verificeret | — |
| 51 | 3 agent status updates no model calls | Ikke verificeret | — |
| 52 | canceled subscription cleanup/backpressure | Ikke verificeret | — |
| 53 | historical snapshot distinct from live projection | Ikke verificeret | — |
| 54 | model can answer which authorized surface selected without DOM dump. | Ikke verificeret | — |
| 55 | button gesture uses scoped action | Ikke verificeret | — |
| 56 | double click one mutation | Ikke verificeret | — |
| 57 | retry after ambiguous timeout no reexecution | Ikke verificeret | — |
| 58 | stale action revision rejected | Ikke verificeret | — |
| 59 | revoked mandate between render and click denied | Ikke verificeret | — |
| 60 | AI delegation not owner approval | Ikke verificeret | — |
| 61 | changed payload invalidates approval | Ikke verificeret | — |
| 62 | render/mount/effect cannot mutate | Ikke verificeret | — |
| 63 | external iframe cannot access host token/DOM/storage/network | Ikke bestået | Sandkassens selvnavigation nåede en syntetisk server i isoleret Chromium; de øvrige dele af kravet er ikke fuldt verificeret. |
| 64 | cross-frame/source/nonce forgery rejected | Ikke verificeret | — |
| 65 | MCP resource/tool visibility scoped | Ikke bestået | MCP-visning og bro er midlertidigt lukket; kendte historik-/replayveje redigeres, men funktionalitet og fuld scope er ikke bevist. |
| 66 | malicious agent metadata cannot gain authority | Ikke verificeret | — |
| 67 | typed action failure updates same originating surface | Ikke verificeret | — |
| 68 | delivered not verified | Ikke verificeret | — |
| 69 | resumable workflow checkpoint no duplicate action | Ikke verificeret | — |
| 70 | cancel workflow stops further steps. | Ikke verificeret | — |
| 71 | keyboard/screenreader/focus | Delvis, ikke verificeret | Formularens slider nås via Tab og ændres med piletast i Chat/Code. Én statsflades region, label og værdi er også fundet i Chromes tilgængelighedstræ; faktisk screenreader og øvrige kontroller mangler. |
| 72 | narrow PWA touch/responsive | Ikke verificeret | — |
| 73 | reduced-motion | Delvis, ikke verificeret | Reduceret bevægelse målt for én statsflade; resten af appen og PWA er ikke dækket. |
| 74 | Desk/PWA parity for same content | Ikke verificeret | — |
| 75 | Chat/Code parity with existing pace | Delvis, ikke verificeret | Stats, control og form afprøvet i syntetisk Chat/Code; ikke hele kataloget eller pace-måling. |
| 76 | operator/headless projection | Ikke verificeret | — |
| 77 | schema size/depth/rate caps | Delvis, ikke verificeret | Udvalgte parser-, state- og SSE-bufferlofter er testet; samlet schema-/ratebudget mangler. |
| 78 | failure telemetry counts early gates | Ikke verificeret | — |
| 79 | same-window counters reconciled | Ikke verificeret | — |
| 80 | no sensitive telemetry | Ikke verificeret | — |
| 81 | no false improvement from missing ack | Ikke verificeret | Sen positiv ACK efter lukning afvises, men ukendt/afvist status registreres endnu ikke særskilt i scoped servermålinger; klientlog er ikke bevis for ACK. Målt 17/12-2026: `flade_ack_observation.retained_cohort_locked` har ingen kaldere i core/ eller apps/ (kun tests) — observationen er ikke koblet til driften. |
| 82 | adoption negative controls | Ikke verificeret | — |
| 83 | user feedback scoped | Ikke verificeret | — |
| 84 | learning cannot change security/mandate | Ikke verificeret | — |
| 85 | rollback/flag off retains prior stable UI | Ikke verificeret | — |
| 86 | existing acceptance/regression suites green | Ikke bestået | Målt 17/12-2026 mod kandidatens HEAD: den isolerede accept-harness (rigtig browser + isoleret API, `scripts/run_flade_acceptance.py`) gav 44/44 på flade, mobil, streaming og replay, og 32/32 på degradering. Målrettede suiter: kædetesten 13 passed, blokidentitet/reparation/repair 43 passed. Men `tests/test_flade_ack_two_process.py::test_two_process_private_offer_ack_and_restart_fail_closed` fejler med TimeoutError — også ved `caa80dba2` (målt i eget worktree), altså præeksisterende og ikke fra denne ændring. Siden er derfor ikke grøn. |
| 87 | registered routine card and side-task card actual authenticated browser E2E | Delvis, ikke verificeret | Rutine- og sideopgavekort afprøvet med autentificeret syntetisk provider i Chat/Code; øvrige produktionsveje mangler. |
| 88 | 100 replay/reconnect/mutation fixture runs zero duplicate execution | Delvis, ikke verificeret | 100 gentagne HTTP-beslutninger på ét afgrænset pauseforløb; ikke 100 komplette replay/reconnect/mutation-runs. |
| 89 | simultaneous users isolated | Ikke verificeret | — |
| 90 | unknown client/catalog version text fallback. | Ikke verificeret | — |
