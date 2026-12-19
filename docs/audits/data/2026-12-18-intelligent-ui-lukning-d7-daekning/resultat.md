# Lukning d7 — række 10, 87, 88 (2026-12-18)

Base aff26138c. Ingen commit, ingen merge, ingen live-DB. **Ingen produktionskode ændret** — hullerne var manglende måling;
adfærden findes allerede (whitelist-projektion i `core/services/projected_sse_output.py`, `account_data_controls.export_all`,
signeret kort-levering i `registered_tool_cards`, CAS/stale i `routine_pause_transaction.decide`).

Test: `tests/test_intelligent_ui_lukning_d7_daekning.py` — **7 passed** (36 s). Kun denne fil er kørt.
Testmiljøet har skrivebeskyttet `~/.jarvis-v2`; filens autouse-fixture peger `tool_result_store.TOOL_RESULTS_DIR` på tmp (kun test).

## Domme

### 10 — visibility across stream/persist/reload/share/export/error/log: **Delvis**
Nyt målt (ud over `test_blok_identitet_kaede.py`, som dækker stream/persist/reload):
- export/share: `test_row10_export_http_json_and_zip_hide_tool_rows_and_content_json` (:48) — rigtige ruter `/account/export` og
  `/account/export.zip` over rigtig gemt session (tool-række + assistent-`content_json` med sentinel); sentinel væk i begge,
  synligt svar bevaret, lageret urørt (modelstien ser stadig rækken).
- error: `test_row10_error_and_unknown_frames_never_carry_payload_to_client` (:86) — error-/tool_result-/ukendt system_event-/done-ramme
  med sentinel → tre `projection_omitted`, ingen nyttelast.
- log/replay: `test_row10_replay_log_buffer_is_projected_on_reconnect` (:103) — `run_event_log` indeholder rå sentinel (bevist), men
  reconnect gennem `project_sse_stream` viser den ikke.
- log (logging): `test_row10_log_records_do_not_carry_classified_result` (:123) — rigtig `execute_tool('list_side_tasks')`, ingen sentinel i caplog (DEBUG).
Hvorfor ikke Bestået:
- Der findes ingen separat «share»-rute for chat-indhold i koden; `/account/export(.zip)` er den eneste udleveringsvej, og den er målt. Hvis «share» betyder noget andet (fx cowork `share-guard` eller `nexus_shared_files`), er det ikke målt.
- Projektionen er pilot-flagget (`tool_client_projection._enabled`); alle målinger kører med flaget TIL. Med flaget FRA passerer rå rammer (målt tidligere i testen: uden flag fandtes sentinel i output) — det er design, men «synlighed» er altså kun lukket under pilot.
- Log-testen dækker kun logger-output under ét værktøjskald, ikke hele produktionens log-/trace-lagre (fx `tool_execution_trace`, `run_event_log` rå buffer læses internt).
- `/account/export`-bundtet udelader `redaction`-feltet (`account.py:build_data_export` kopierer det ikke) — set under måling, ikke rettet (uden for de tre rækker).

### 87 — rutine- og sideopgavekort, produktionsveje: **Delvis**
`test_row87_card_through_every_production_path` (:155), parametriseret over `list_side_tasks` og `list_my_routines`: native optegnelse
(`remember_native`/`lookup_native`) → akkumulator/gemt `content_json` → autoriseret historik (genindlæsning) → signeret levering →
replay-buffer → to reconnects (præcis ét kort hver) → eksport. Private felter (`prompt`/`instruction`) og `proof` aldrig synlige;
fremmed session får hverken kort på genindlæsning eller reconnect.
Hvorfor ikke Bestået: rækken kræver «actual authenticated browser E2E». Ingen browser er kørt her; Chat/Code er tidligere målt
(e2e 17/12, 19/19). Mine veje er server-/protokolveje uden browser. Manglende: PWA/mobil, browser-reconnect midt i strøm, og en
rigtig `list_my_routines`-dispatch (testen bruger `remember_native` med syntetisk rå resultat, ikke rutine-DB'en).

### 88 — 100 replay/reconnect/mutation runs, nul dobbeltudførelse: **Delvis**
`test_row88_100_complete_pause_runs_with_replay_reconnect_and_mutation` (:224): 100 uafhængige forløb, hver med nyt run-id:
`prepare_from_tool` → GET (reconnect) → 3 HTTP-beslutninger (1 + 2 replays) → historik-genindlæsning (hver 10.) → ekstern mutation
→ replay → nyt forslag der forældes af mutation (HTTP 409). Tællet i DB: `routine_pause_events` = 100 (præcis 1 pr. godkendt approval,
0 pr. forældet), 100 `delivered`, 100 `stale`; rutinen genpauses aldrig af replay/mutation.
Hvorfor ikke Bestået: forløbene er deterministiske HTTP-/DB-fixtures, ikke 100 browser-/SSE-runs med rigtig strøm-reconnect
(`Last-Event-ID`/`from_idx` midt i et levende run) og mutation af selve strømmen. Ikke kørt: 100 fulde chat-runs med udbyder og
streamende reconnect; dobbeltudførelse af andre værktøjer end rutine-pause.

## Hvad der ikke blev kørt
Ingen browser/PWA, ingen live-udbyder, ingen fuld test-suite (kun den nye fil), ingen 100 streamende runs.
Kendt præeksisterende (fra tidligere rapporter, ikke genmålt): `test_every_identical_visible_node_is_pressable_exactly_once` fejler på base.
