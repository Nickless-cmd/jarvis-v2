# Lukning B-scenarier 32, 42, 43, 45, 50

Basis: HEAD 71d59456f. Ingen produktionskode, matrix eller commit ændret.
Vitest-miljø: `apps/jarvis-desk/node_modules` var symlinket til hovedcheckoutens (`/media/projects/jarvis-v2/apps/jarvis-desk/node_modules`, gitignored). vitest 2.1.9 kører. Ingen live-DB.

Kørt (apps/jarvis-desk):
- `npx vitest run src/lib/widgetLive` → 4 filer, 25 tests grønne (freshness 2, forbindelse 9, isolation 4, widgetLive 10).
- 5 svarLaast/chatFlow-filer → 5 filer, 24 tests grønne.
- `npx vitest run src/components/rich/WidgetBlock.live.test.tsx` → **2/2 FEJLER** (også isoleret).
  Årsag: `WidgetBlock.tsx:309-312` eksporterer `WidgetBlock` som fail-closed placeholder («Widget er midlertidigt utilgængelig»); der monteres ingen iframe og `streamWidgetLive` kaldes ikke. Testen venter på `callbacks.frame` → null.
- Fuld `npx vitest run src/lib/widgetLive src/components`: 24 failed / 2127 passed i alt (3 filer fejler); kun WidgetBlock.live er analyseret her.

| Række | Kriterium | Kørt test | Manglende kontrol | Anbefalet |
|---|---|---|---|---|
| 32 | later synthesis no second answer boundary | `streamReducer.svarLaast.test.ts` (6), `RaekkeTranskript.svarLaast.test.tsx` (2), `ChatFlowPresentation.svarLaast.test.tsx` (3), `chatFlowModel.senRunde.test.ts` (5), `chatFlowModel.gruppeId.test.ts` (8) — alle grønne | Det krævede end-to-end-bevis (sen syntese efter låst svar → ét final/terminal, ingen anden svar-boundary) findes ikke. Testene viser klient-reducerens opførsel (nyt arbejde → `arbejdeEfterSvar`, ikke ny svarblok); ingen server-/stream-test asserter ét autoritativt final-event. Ikke bygget her (ingen produktionskode/ny test tilladt). | **Delvis** |
| 42 | server epoch restart accepts valid fresh frame | `widgetLive.forbindelse.test.ts::…en ny servergeneration accepteres selv om revisionen starter forfra` — grøn (hele filen 9/9) | Test kører mod den delte frame-/epoch-logik; ingen manglende kontrol identificeret for kriteriet. Forbehold: stien er kun nået via `streamWidgetLive`, som WidgetBlock i dag ikke monterer (placeholder). | **Bestået** (på logikniveau; forbehold noteret) |
| 43 | foreign frame cannot reset epoch | `widgetLive.isolation.test.ts::Desk … rejects foreign/missing identity before epoch, revision and heartbeat handling` og `::mobile …` (grønne); `forbindelse::rejects foreign instance data and heartbeat` (object+string) grønne. Vagtlinje findes i begge: desk `widgetLive.ts:149-150`, mobil `apps/mobile/src/lib/widgetLive.ts:138-139` (`if (r.kilde !== kilde \|\| r.instans !== instans) continue` før epoch-opdatering). | Mobil-testen læser/verificerer kopien via isolation-testen; mobilens egen vitest-konfiguration er ikke kørt separat. | **Bestået** |
| 45 | duplicate/out-of-order frames | `widgetLive.test.ts::streamWidgetLive > kalder onRamme for hver ramme og springer foraeldede revisioner over` (grøn); `forbindelse::en foraeldet revision overskriver ikke en nyere` (grøn) | Dedup lever i `streamWidgetLive`, som ikke monteres i dag (WidgetBlock er placeholder/bridge=false). Ingen bevis i en monteret flade; dubletter (samme revision) er ikke eksplicit adskilt fra out-of-order i en testnavn. | **Delvis** |
| 50 | stale data labeled | `widgetLiveFreshness.test.ts::desk` og `::mobile > marks silent streams stale, keeps reconnect stale until a frame, and recovers` (grønne) | `WidgetBlock.live.test.tsx` (2 tests: stale-label «Data kan være forældede», revocation/logout) **fejler** fordi WidgetBlock er deaktiveret. Mærkningen i UI er derfor ikke bevist; kun ren freshness-logik. | **Delvis** |

## Konklusion
Anbefalet: 42 og 43 Bestået; 32, 45, 50 Delvis. Kriteriet er ikke sænket.
Nødvendige næste skridt: (a) genaktivér/ret WidgetBlock (eller bevidst opdatér testen) så 45/50 kan bevises i monteret flade; (b) skriv/kør én stream-test for 32 (sen syntese → ét final). Disse kræver kode/testændringer uden for denne opgaves ramme.
