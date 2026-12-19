# Række 47 — beslutningsgrundlag: obligatorisk live-binding i produktion (spec §6)

Målt 18/12-2026, base `8e37e7710`. Intet produktionsflag, default eller gate er ændret; default-flippet nedenfor blev kun prøvet midlertidigt i worktreen og rullet tilbage (`git checkout`).

## Mindste diff (to veje)

**A. Reversibel, anbefalet:** ingen kodeændring. Sæt `widget_live_scope_pilot=true` i prod-`runtime_state_kv`. Rollback = slet/sæt `false`. Flaget er i `PROTECTED_SECURITY_FLAG_KEYS` (`core/services/flade_ui_kill_switch.py`), så UI-kill-switchen slukker det ikke.

**B. Kode-default (kun efter A har kørt stabilt):** `core/services/widget_live_authority.py::enabled()`, `if row is None: return False` → `return True` (1 linje). Forbrugerne følger automatisk: `core/tools/widget_tools.py` (kilde-filter ~l.134 + `register` ~l.198) og `apps/api/jarvis_api/routes/widgets_live.py` (authorize/lease). Ved en fejl returnerer `enabled()` allerede `True` (fail-closed); ikke-bool-værdi → `True`.
Skal også opdateres ved B: docstring `widgets_live.py` punkt 4 («Uden flaget (default) er der INGEN binding»), og `tests/test_widget_live_authority.py::test_enabled_false_when_row_missing` (forventer False).
Gates der ikke må røres: `authorize` (bearer/jti, owner-rolle, workspace, instans/kilde/attachment/session, sessionsejer), lease-kapacitet 32/4, 65 KB-ramme, revalidering hvert 2. s.

## Måling af default-flip (midlertidig, worktree)
Kørt: widget_live_scope_pilot, widget_live_authority, widget_live_cancel_closure, flag_off_rollback_85, agent_contract_projection, ui_lukning_d2_sikkerhed, samtidige_brugere_89, ui_fallback_og_hul_e2e → **137 passed, 2 failed**; vis_widget-nære suiter (classified_source_model_gate, flade_negative_porter, live_billedblok, medie_i_dil_og_html, output_discipline, praesentation_graense, tool_call_telemetry) → **206 passed**.
De 2 fejl:
1. `test_widget_live_authority.py::test_enabled_false_when_row_missing` — forventet (hardkoder default False).
2. `test_agent_contract_projection.py::test_row51_tre_agentopdateringer_gennem_rigtig_sse_endpoint_uden_modelkald` — **reel konsekvens**: testen kalder `/widgets/live/agents` uden verificeret bearer; med scope slået til svarer ruten 403 («Verified identity required»). Row 51 (agent-opdateringer over live-SSE) forudsætter altså flaget FRA eller en scoped agents-kilde. Skal afklares/omskrives før B.

## Konsekvens (målt)
- **Historiske ubundne live-widgets:** i prod-DB (`channel_attachments`, 228 `text/html`, alle filer findes) har **0** et `id="jarvis-live"`-deskriptorelement; 1 widget (2026-12-08, `widget-20261208T194649916500.html`) kalder `window.jarvis.live.abonner` men har ingen deskriptor og åbner derfor aldrig en stream. Tabellen `widget_live_bindings` findes ikke endnu. → I dag rammes ingen eksisterende widget i praksis. Hypotetiske ubundne live-widgets (fx fra anden instans/backup) får permanent 403 og skal regenereres via `vis_widget`; ingen autoritet rekonstrueres fra HTML.
- **Ruter der svarer 403 efter aktivering:** `GET /widgets/live/{kilde}` når (a) ingen bindingsrække for instans+kilde+workspace+attachment, (b) kilde ≠ `system`, (c) bearer revokeret/ugyldig/ikke owner/forkert workspace, (d) ikke verificeret principal (inkl. kald uden token, som dev/test-stier i dag slipper igennem), (e) fremmed sessionsejer. Ukendt kilde forbliver 404, ugyldigt instans-id 400, lease fuld 429. Midt i en stream: ramme `revoked` → klienten (`apps/jarvis-desk|mobile/src/lib/widgetLive.ts`) sætter `stoppet` og kalder `onStatus('revoked')` på 401/403 — **ingen retry**.
- **Oprettelse:** `vis_widget` med `live.kilde` ∈ {`visible_runs`,`heartbeat`,`agents`} afvises med «Live-kilden er ikke tilgængelig med sikker scope.»; kun `system` kan bindes. Klienten sender `attachment`-parameteren (`widgetLive.ts` l.119/108).
- **`visible_runs` / `heartbeat` / `agents`:** afvist både ved oprettelse og (selv med gyldig bearer på bundet instans) ved abonnement, indtil der findes separat scoped kildebevis. Kendt kollateral: row 51-testen ovenfor.
- **`system` under pilot:** serveres af `_pilot_system_snapshot` — kun load1/mem; feltet `tool_usage` (top-8 værktøjstællere) udgår. Widgets der tegner `tool_usage` mister den del.
- **Flag-flip midt i strøm:** `_still_authorized` lukker åbne streams (`enabled() != pilot` → `revoked`), så aktivering/rollback kræver at klienter genåbner.

## Anbefaling
Vej A nu, i et kontrolleret vindue, og **ikke** B endnu: (1) afklar row 51/`agents` (omskriv test til verificeret bearer + beslut om agents skal være en scoped kilde eller bevidst afvist); (2) sæt flaget i prod; (3) mål i mål-runtime: ny `system`-widget bundet + positivt stream-svar i en rigtig browser, samt 403 på fremmed bearer; (4) først efter stabil drift flip kode-default (B) og ret docstring/test. Rækken forbliver **Delvis**, indtil ejeren har accepteret og aktiveringen er målt i mål-runtime.

## Ikke målt
Ingen browser-/Chromium-måling i denne runde, ingen aktivering i prod, ingen ægte HTTP-SSE-stream. Prod-DB kun læst (`mode=ro`).
