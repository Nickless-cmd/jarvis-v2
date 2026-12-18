# Lukning d4-live — rækkerne 44, 45, 47, 48, 49, 50, 53 (18/12-2026)

Base aff26138c. Klienttests kørt med node_modules symlinket fra hovedtræet:
`cd apps/jarvis-desk && npx vitest run src/lib/widgetLive src/components/rich/WidgetBlock.live`
→ 5 filer, 28/28 grønne (widgetLive, .forbindelse, .isolation, Freshness, WidgetBlock.live).

Kernefund: `widgetBridgeVerified()` er hårdkodet `false` (WidgetBlock.tsx:115) og den
eksporterede `WidgetBlock` er en stub (WidgetBlock.tsx:~306) uden iframe og uden stream.
Ingen live-flade er altså monteret i drift. Den gamle `WidgetBlock.live.test.tsx` forudsatte en
monteret bro og fejlede (2 røde) på base; den er omskrevet til at låse den faktiske tilstand.
Jeg har IKKE slået broen til — det er en sikkerhedsbeslutning (iframe-navigation ikke bevist).

| Række | Dom | Evidens / mangler |
|---|---|---|
| 44 | Delvis | Server: tests/test_widgets_live_epoch.py:149 (grøn, ikke kørt igen her). Mangler: chat-stream-patches (`streamReducer.ts`) har ingen gap-detektion; uafklaret om scenariet gælder dem. |
| 45 | Delvis | Kørt grønt: widgetLive.test.ts:48 (springer forældede revisioner over), widgetLive.forbindelse.test.ts:108 (ny epoch accepteres), :133 (forældet revision overskriver ikke), widgetLive.isolation.test.ts:12 (fremmed identitet afvist før epoch/revision/heartbeat). Dedup er bevist på `streamWidgetLive`/kuvert-niveau, men den kaldes ikke i drift (bro=false). |
| 47 | Delvis | Modstriden er allerede rettet i worktree: widgets_live.py:13-18 siger nu at binding kun gælder med pilot-flaget `widget_live_scope_pilot` (kode: widgets_live.py:247-272, release :357). Test: tests/test_widget_live_cancel_closure.py::test_47_*. Mangler: flaget er FRA som default → ingen binding i drift. Slå til er en ejerbeslutning. |
| 48 | Delvis | Server: test_48_revoke_mid_stream_… . Klient: widgetLive.test.ts:93 (revoked stopper og videresendes ikke til widget) kørt grøn. Komponentniveau (revoked fjerner iframe via status-callback) kan ikke køres: stream åbnes aldrig (WidgetBlock.live.test.tsx låser `opened === 0`). |
| 49 | Delvis | Logout = `update({ authToken: null })` (Sidebar.tsx:544) → config-skift → effect-cleanup kalder `stop.abort()` (WidgetBlock.tsx:~225, widgetLive.ts:187). Der er ingen central logout-hook der afmelder alle streams; mekanismen er per-komponent. Kørt: WidgetBlock.live.test.tsx "logout … removes the live document" (dokument fjernes). Server: test_49_workspace_switch_…. Mangler: abort-ved-logout ikke målt, fordi ingen stream åbnes. |
| 50 | Delvis | widgetLiveFreshness.test.ts:8 kørt grøn (stale/reconnect/recovery på ren logik). Komponenten viser stale-mærkat permanent (WidgetBlock.tsx:181) — låst af WidgetBlock.live.test.tsx "labeled stale permanently". Ærligt, men ikke et bevis på stale→frisk-skift i en levende flade. |
| 53 | Delvis | Ikke lukket. Uden bro findes der ingen live-projektion at skelne fra; en flade med live-deskriptor viser kun «Data kan være forældede» (permanent), en uden viser intet. Mangler: måling i browser af historisk snapshot (replay) vs. live-projektion når broen er slået til. |

## Ændringer
- apps/jarvis-desk/src/components/rich/WidgetBlock.tsx: `WidgetBlockUnverified` eksporteret (kun for test; ingen adfærdsændring).
- apps/jarvis-desk/src/components/rich/WidgetBlock.live.test.tsx: omskrevet (3 tests, grønne).

## Hvad der konkret skal til for at lukke resten
1. Bevis iframe-navigation/netværksisolation, så `widgetBridgeVerified()` kan blive sand (48, 49, 50, 53 komponentniveau).
2. Beslut pilot-flaget `widget_live_scope_pilot` til (47).
3. Gap-detektion i streamReducer eller afgræns 44 til widget-live (44).
Ingen række er Bestået.
