# SPEC — Intelligent UI v2: Closed-Loop UI Awareness & Adaptive Delivery

Dato: 23. december 2026 (rev. 2) · Forfatter: Jarvis (code mode) · Side-opgave: `side-d962583da3` (Nexus-intake fra `external:chatgpt`, proposal `nx-6776d683d386`)
Baseline: `719f55678` på `origin/main` · **Read-only:** ingen kodeændringer, ingen flag, ingen deploy.
Rev. 2 er skrevet efter Bjørns ti præciseringer og lukker de evidenshuller rev. 1 markerede som «ikke målt».
**Rev. 3 (24/12-2026, Opus):** status- og evidensopdatering efter at P0.5, P1 (delvist) og P2 er bygget. Baseline for rev. 3: `bf5bdd16f` på `origin/main`. Rev. 3 ændrer **ingen kode og ingen flag**; alle tal er målt read-only på CT105 24/12 (git, `jarvis.db`, API-journal, `scripts/central_baseline.py`). Det, jeg ikke selv har set (klientens adfærd, modellens faktiske prompt), er markeret som «rapporteret» eller «ikke verificeret».

---

## Status (rev. 3, 24/12-2026)

| Fase | Status | Evidens |
|---|---|---|
| **P0** Kortlægning | **FÆRDIG** | denne spec (`719f55678`, `25f5be810`) |
| **P0.5** Centralen-baseline | **FÆRDIG** (7 af 10 målepunkter målbare) | `42eae4678` (23/12 18:02): `core/services/central_baseline.py`, `scripts/central_baseline.py`, owner-only `GET /central/baseline`, `tests/test_central_baseline.py`. Bygget **før** P2 blev tændt, som kravet var. |
| **P1** Ejer-id + ACK-verifikation | **DELVIST** — kæden virker for en del af sessionerne, men er ikke bevist end-to-end | `28edc48ac` (193 sessioner migreret), `86e2a2b2c` (kanonisk `RunScope.principal`), `71909c026` (subscribe-ruten binder log-id; afvisninger synlige), `1129e2988` (`interactive_ready` i klienten). Se Fund 11–13 og §12. |
| **P2** Leveranceprojektion | **BYGGET og TÆNDT som pilot, IKKE EVALUERET** | `18d2be1bd`, `0e3ef95d4`, `86e2a2b2c`; `flade_delivery_projection_v1 = true` i `runtime_state_kv` (sat 23/12 ca. 21:50). Ingen A/B, ingen baseline-sammenligning. |
| **P3** Revisions-op-vokabular | IKKE BEGYNDT | baseline: «op-vokabular (append/update/replace/remove/finalize) findes ikke» |
| **P4** ACK-durability + capability | IKKE BEGYNDT | `unknown`-tilstanden og per-klient/global mangler; `interactive_ready` er lavet i klienten |
| **P5** Eval | IKKE BEGYNDT | |
| **P6** Centralen-flade | IKKE BEGYNDT | P0.5 giver en owner-only JSON-rute, ikke en flade |

**Kort sagt:** de fire første faser er bygget, men det eneste der er *bevist virksomt* i drift er målingerne (P0.5). Projektionen (P2) er tændt uden at vi kan sige, om den hjælper. ACK-kæden (P1) kommer nu forbi det oprindelige blokerende ejer-id-problem for de fleste aktive sessioner, men har endnu ikke udstedt et eneste durable tilbud (`flade_late_tickets` 0).

---

## 0. Metode og evidensgrænse

Undersøgelsen er read-only. Alt nedenfor er enten **målt** (fil:linje, symboler, tabelrækker, journallinjer fra denne session), **udledt** (læst kode, ikke kørt) eller **ikke målt** (eksplicit markeret).

**Målt i rev. 2 (nyt siden rev. 1):**
- `flade_render_ack_pilot` er **TÆNDT** i drift (`runtime_state_kv`: `"true"`, sat ~19/12). `flade_action_manifest_pilot` ligeledes.
- API-journal 7 døgn: **652** `render-ack: gate=generation`, **2** `gate=terminal`, **160** `release afvist grund=lag_ikke_klar`, **0** tilbud udstedt, **0** sene positive kvitteringer.
- `capture_generation` returnerer `None` for den aktive session: `chat_sessions.owner_user_id = 1246415163603816499` findes ikke i `users` (Bjørns `users.user_id` er `cec46ec07fe35533beae2066ead70002`, workspace `bjorn`).
- **790** `chat_sessions` har en `owner_user_id` uden række i `users` (593 tom streng, 184 = discord-id, 5 + 4 + 4 andre); kun **427** matcher. Kodebasen kender selv id-format-mismatchet (`core/services/chat_sessions.py:141-144`).
- Runtime-journal: `render-ack: checkpoint … resultat=intet` for alle autonome runs — active recovery er wiret men har aldrig fyret.
- Klient: `RenderAckCoordinator` instantieres pr. tur (`StreamContext.tsx:561`); sender `X-Jarvis-Render-Ack: v1` (`streamClient.ts:524`) og POST `/chat/render-ack` med `rendered`/`render_failed` (intet `interactive_ready`-udfald i klienten; `offer()` afviser `revision !== 1`).
- Alle seks eksterne referencer er nu hentet og læst (se 2.3).

**Ikke målt:** om `flade_action_receipts` (0 rækker) er tom fordi deferred-turn-stien ikke er brugt eller fordi den aldrig er nået; om nogen anden klient (mobil/PWA) sender ACK.

---

## 1. Baseline — hvad der findes

### 1.1 Præsentationskæden (findes)
| Modul | Linjer | Ansvar |
|---|---:|---|
| `flade_stream_gate.py` | 913 | «Flade-frigivelsesgate — én autoritativ præsentationskontrakt på udgangen». `FladeFejl`, `SurfaceOccurrence`, `GateResult`, `FladeReleaseGate`. |
| `flade_korrektion.py` | 238 | Ret en ødelagt `jarvis-ui`-blok **før** svaret vises. |
| `flade_repair.py` | 103 | Afgrænset repair for Chat Mode. |
| `flade_runde_repair.py` | 267 | Ét afgrænset reparationskald for flader degraderet i den agentiske gren. |
| `flade_semantic_fallback.py` | 322 | Konservativ, afgrænset tekstlig projektion af udvalgte native flader. |
| `flade_surface_provenance.py` | 170 | Proces-lokal beviskæde fra producent-gate til eksakt public v2-release. |
| `flade_surface_release_binding.py` | 51 | Én autoritet der binder producent-identitet til wire-placering. |
| `flade_surface_remap.py` | 104 | Ordensbevarende mapping af én gate-release. |
| `flade_surface_wire.py` | 25 | Oversæt verificeret terminal-release til v2-offsets. |
| `flade_terminal_provenance.py` | 109 | Privat objekt-identitetsbevis for en autoritativ terminal-frame. |

### 1.2 Revisionslaget (findes, delvist)
| Modul | Linjer | Ansvar |
|---|---:|---|
| `flade_revision.py` | 437 | Durable append-only revisioner. `gem_revision`, `hent_seneste`, `hent_revision`, `liste_revisioner`, `flade_identitet`. `RevisionKonflikt` ved forkert `expected_base_revision`, `RevisionUtilgaengelig` ved korrupt lager. Retention pr. owner/workspace (`_MAX_REVISIONER_PR_FLADE`). |
| `flade_revision_db.py` | 227 | Pilot-revisioner bundet til en gemt assistent-flade + live DB-autoritet. |
| `flade_revision_authority.py` | 52 | Revision-scope-pilot: verificér nuværende principal og assistent-kilde. |
| `apps/api/jarvis_api/routes/flade_revision_rute.py` | — | `POST /flade/revision`, `GET /flade/revision`, `GET /flade/revisioner`. Owner fra token, workspace valideret, `_afvis_fremmed_kilde` afviser fremmed kilde. |

Historikken ligger i state-filen `flade_revisioner` (`flade_revision.py:44`), ikke i SQLite.

### 1.3 ACK- og genopretningslaget (findes, **pilot tændt men blokeret**)
| Modul | Linjer | Ansvar |
|---|---:|---|
| `flade_render_ack_state.py` | 263 | Proces-lokal pilot bag nøglen `flade_render_ack_pilot`. Udfald: `rendered`, `interactive_ready`, `render_failed` (+ `server_accepted`). «No waiting, repair, persistence, SSE, or model invocation happens here.» |
| `flade_ack_connections.py` | 196 | Afgrænset proces-lokalt bevis for autentificerede live-forbindelser. |
| `flade_ack_authority.py` | 119 | Atomisk, konservativ autorisation for forbindelsesbundne render-rapporter. |
| `flade_ack_observation.py` | 39 | Delvise observationer af bevarede tilbud — aldrig ACK-autoritet. |
| `flade_ack_proxy.py` | 41 | Privat loopback-levering af ACK til live-stream-ejeren. |
| `flade_active_recovery.py` | 256 | `RenderFeedback` — tre tilstande holdt adskilt for ét aktivt run. `begin_render_correction`, `note_render_correction_outcome`, `settle_render_correction_outcome`, `note_render_correction_failed`, `active_render_notice`. |
| `apps/api/jarvis_api/routes/flade_ack_stream.py` | — | `with_private_offers` / `with_deferred_private_offers`: udsteder `flade_ack_offer`-frames og durable late-tickets. |
| `apps/api/jarvis_api/routes/chat_stream_v2.py:79` | — | `POST /chat/render-ack`. |

**Målt kæde 23/12:**
1. `flade_render_ack_pilot = true` → `enabled()` er sand → wrapperen kører.
2. `with_private_offers` kalder `capture_generation(scope)` → `None` fordi `chat_sessions.owner_user_id` ikke matcher `users.user_id` → `store_ready = False`, `gate = generation`.
3. Hver `flade_surface_release`-frame afvises med `lag_ikke_klar` (160 i 7 døgn). **Ingen offers udstedes.**
4. Uden offers → ingen ACK → `flade_late_tickets` 0 rækker → `begin_render_correction` ser ingen render-fejl → `resultat=intet` i runtime-loggen.
5. `flade_action_receipts` 0 rækker: deferred-turn-stien (`/flade/deferred-turn`, `/flade/action-manifest`) findes, men om den er nået er ikke målt.

**Konsekvens:** ACK-piloten er ikke «afprøvet og fundet virksom» — den er **tændt og strukturelt blokeret** af et ejer-id-mismatch der allerede er dokumenteret i kodebasen.

> **Rev. 3-note (24/12):** blokeringen er delvist løst. Siden er 193 sessioner migreret (`28edc48ac`) og `RunScope.principal` kanoniseret i stream-, recovery- og deliver-stien (`86e2a2b2c`); subscribe-ruten afviste desuden lydløst release-rammer fordi klienten abonnerer på run-id'et og releasen er bundet under log-id'et (`71909c026`, Fund 12). Journal 24 t: **70** `gate=klar`, **45** `gate=generation`, **29** `release afvist grund=lag_ikke_klar` (plus 19 `event_form`). `flade_late_tickets` er stadig **0** — se §12 og Fund 13.

### 1.4 Interaktion og leverance (findes, delvist)
| Modul | Linjer | Ansvar |
|---|---:|---|
| `flade_deferred_turn.py` | 352 | Kontrakt for handlende chat-flader: `DeferredTurnAddress`, `afslut_tool_resultat`, `kør_deferred_tool`, `aflæs_approval_resultat`, `handlings_noegle` (idempotens), `erklaerede_handlinger`. |
| `flade_action_receipt.py` | 376 | Durable at-most-once-admission for deferred flade-tool-kald. Tabel `flade_action_receipts` — **0 rækker**. |
| `flade_late_tickets.py` | 254 | Durable bevis for et tilbudt flade efter normal terminal. Tabel `flade_late_tickets` — **0 rækker** (forklaret: ingen offers). |
| `flade_late_followup.py` | 228 | Konservativ atomisk persistens for en scoped sen render-fejl. |
| `visible_delivery.py` | — | `DeliveryCommit`, `DeliveryDelta`, `DeliveryHeartbeat`, `DeliveryResult`. |
| `visible_content_phases.py` | — | Runtime-ejet fase (21 KB, 20/12). |

### 1.5 Styring og telemetri
| Modul | Linjer | Ansvar |
|---|---:|---|
| `flade_ui_kill_switch.py` | 117 | Master kill-switch for UI-feature-piloter (acceptrække 85). Fail-closed; `is_active_strict` kaster. |
| `flade_server_taeller.py` | 324 | Server-side tæller for degraderede `jarvis-ui`-flader. |
| `flade_adoption.py` | 289 | Adoption og ekspressivitet: `noter_svar`, `noter_valg`, `noter_widget`, `maal`. |
| `flade_negativ_kontrol.py` | 171 | Negativ kontrol og holdout for flade-valget. |
| `flade_llm_probe.py` | 146 | Live LLM-probe for acceptscenarie 82. |
| `flade_projektion.py` | 35 | Read-only operatør-/headless-projektion af flade-telemetrien. |
| `flade_log_reader.py` | 61 | Læs nuværende og forrige bounded JSONL-telemetrifil. |
| `desk_render_capability.py` | — | Måler desk-render-kapacitet via vitest-browserkørsler: `measure`, `record`, `koer_suiten`, `parse_vitest`. |

### 1.6 Live-broen (state reconciliation, findes for widgets)
`apps/api/jarvis_api/routes/widgets_live.py`: epoch (`_EPOCH`, `frame_epoch`), revisionsnummer (`_revision_for`, `_pilot_revision_for`), snapshots (`_system_snapshot`, `_visible_runs_snapshot`, `_heartbeat_snapshot`, `_agents_snapshot`), heling ved gammel epoch / stale klient / inkonsistent fremtidig revision.

---

## 2. Gap-matrix — de seks awareness-områder (rev. 2)

To akser, aldrig blandet: **runtime-infrastruktur** (findes koden og kører den?) og **model-awareness** (har modellen faktisk adgang til informationen i sin prompt?).

| Område | Infrastruktur | Model-awareness | Målt evidens | Mangler |
|---|---|---|---|---|
| **Capability awareness** | DELVIS | NEJ | `desk_render_capability` måler browser-suiten via vitest; ingen runtime-handshake pr. klient | Klient-rapport (version/platform/features) ved SSE-open |
| **Presentation awareness** | **EKSISTERER** | **DELVIS — ikke «eksisterende»** | `flade_stream_gate` (913L) er udgangs-infrastruktur. Modellen får: prompt-instruks, `vaelg_flade`-resultat, og `active_render_notice` **kun** efter verificeret render-fejl (`visible_runs.py:5716, 6473`). Ingen per-runde-projektion af hvad UI'et viser, hvilke flader der findes, deres revision eller ACK-status | En read-only leveranceprojektion mellem runder (P1) |
| **Render awareness** | FINDES (pilot TÆNDT, blokeret) | NEJ | Flag `true`; gate kører (652 `gate=generation`); 160 releases afvist `lag_ikke_klar`; 0 offers; `capture_generation` returnerer `None` pga. owner-id-mismatch; klient-koordinator findes | Ejer-id-mismatchet (790 sessioner) skal løses **først**; derefter durable ACK, cross-process, `interactive_ready` i klienten |
| **Delivery awareness** | DELVIS | NEJ | `visible_delivery.py` (4 klasser), `visible_content_phases.py`; `grep` efter `leveranceprojektion`/`delivery_projection`: 0 træf | Kompakt autoritativ read-only projektion til modellen (P1) |
| **Revision awareness** | EKSISTERER (delvist) | DELVIS | `flade_revision.py`: append-only, `expected_base_revision`, owner/workspace-binding; snapshot-baseret | Op-vokabular med **faktisk semantik** (append/update/replace/remove/finalize), idempotency, reason/evidence |
| **Interaction awareness** | DELVIS | NEJ | `flade_deferred_turn.py`, `flade_action_receipt.py`, `flade_late_tickets.py`; `flade_late_tickets` 0 rækker (forklaret); `flade_action_receipts` 0 rækker (uafklaret) | Mål deferred-turn-stien; gør receipt-stien observerbar |

### 2.1 De ti spec-punkter

| # | Krav | Status | Målt/udledt |
|---|---|---|---|
| 1 | Capability/Presentation/Render/Delivery/Revision/Interaction Awareness | DELVIS | Se 2. To akser. |
| 2 | Progressiv levering (første substantielle syntese før terminal) | **AFKLARET** | Bjørn 23/12: flader må vises i en tidlig substantiel syntese; substantiel syntese ≠ arbejdsrunde ≠ terminal delivery. Beslutningerne `dec_3f1756a144a4` og `dec_e5e5866a7f43` er revideret 23/12 med historikken bevaret. |
| 3 | Revisionskontrakt (append/update/replace/remove/finalize, idempotency, reason/evidence) | DELVIS | `gem_revision` = fuldt snapshot + `expected_base_revision`. Snapshots bevares som persistens; **operationerne skal have faktisk semantik** — ikke metadata på et snapshot. |
| 4 | Closed-loop feedback (leveranceprojektion, ACK, strukturerede fejl) | DELVIS | `flade_active_recovery` giver én bounded korrektion + note; ACK-pilot tændt men blokeret. **Mangler:** samlet projektion mellem runder. |
| 5 | State reconciliation (snapshot+delta, reconnect, multi-klient) | DELVIS | `widgets_live.py` har epoch + revision + snapshot-heling. ACK-forbindelser er proces-lokale. |
| 6 | Eksterne referencer | **VERIFICERET (6 af 6)** | Se 2.3. |
| 7 | Hukommelse/relationsaudit | **AFKLARET** | Se 2.2 — begge beslutninger revideret med historik. |
| 8 | Centralen (målepunkter, tidsserie) | DELVIS | `flade_server_taeller`, `flade_adoption`, `flade_projektion`, `flade_log_reader`, `central_timeseries`. **Baseline skal måles fra start (P0/P1), ikke først i P5.** |
| 9 | Eval baseline vs awareness vs revisionskontrakt | DELVIS | `flade_negativ_kontrol.py`, `flade_llm_probe.py`, frosset corpus 24 requests. Ingen isoleret awareness-måling. |
| 10 | Leverance (gap-matrix, dataflow, kontrakter, roadmap, regressionsmatrix, accept, rollback) | DETTE DOKUMENT | — |

### 2.2 Hukommelses-/relationsaudit — revidert 23/12

| Kilde | Før | Efter (23/12) |
|---|---|---|
| `dec_3f1756a144a4` | «Tegn fladerne i SLUTSVARET, aldrig i arbejdsrunden…» | **Revideret:** flader må tegnes i en substantiel syntese undervejs; substantiel syntese er en selvstændig svarblok, ikke en arbejdsrunde og ikke terminal delivery; efter en substantiel syntese må arbejdet fortsætte; efter terminal delivery er turen afsluttet. Oprindelig ordlyd + begrundelse bevaret i `rationale` med dato og «REVIDERET 23/12-2026». |
| `dec_e5e5866a7f43` | «Sæt ikke et tool-kald efter den afsluttende tekstblok…» | **Revideret:** reglen gælder terminal delivery; efter en substantiel syntese må arbejdet fortsætte med tool-kald. Historik bevaret i `rationale`. |
| `core/services/prompt_contract.py:4356` `_flade_paamindelse_section` | Én linje når forrige svar bar en sammenligningstabel uden flade | Bevares og måles. |
| `prompt_contract.py:3156` (kommentar) | «Maalt over 740 runder: 75 % kaldte præcis» | Historisk måling; ikke gældende tal. |

**Målt:** begge rækker er opdateret (`updated_at 2026-12-23T15:56:07Z`) og `rationale` indeholder «REVIDERET 23/12-2026» for begge.

### 2.3 Eksterne referencer — alle seks verificeret 23/12

| Reference | Verificeret indhold (læst 23/12) |
|---|---|
| **ChatKit** thread stream events | `Added`/`Updated`/`Done`/`Removed`/`Replaced` item-events, `ProgressUpdateEvent`, `ClientEffectEvent`, `StreamOptionsEvent` |
| **A2UI v1.0** | `createSurface`/`updateComponents`/`updateDataModel`/`deleteSurface`; `callRendererFunction`/`agentFunctionResponse`; renderer→agent: `action`, `callAgentFunction`, `rendererFunctionResponse`, `error`; capability exchange; standard validation error format |
| **OpenAI Responses streaming events** | `response.created`/`in_progress`/`completed`/`failed`/`incomplete`; `response.output_item.added`/`done` (`output_index`); `response.content_part.added`; `sequence_number` som rækkefølge-garanti; `response.incomplete_details.reason` |
| **Anthropic streaming messages** | `message_start`, `content_block_start`/`delta`/`stop` med `index`, `message_delta` (kumulative usage), `message_stop`; `ping`; `error` (fx `overloaded_error`); delta-typer `text_delta`, `input_json_delta`, `thinking_delta`, `signature_delta`; ukendte event-typer skal håndteres gracefuldt |
| **AG-UI events** | Lifecycle `RunStarted`/`RunFinished`/`RunError`, `StepStarted`/`StepFinished`; `TextMessageStart`/`Content`/`End`/`Chunk`; `ToolCallStart`/`Args`/`End`/`Result`/`Chunk`; `StateSnapshot`/`StateDelta` (**RFC 6902 JSON Patch**), `MessagesSnapshot`; `ActivitySnapshot`/`ActivityDelta`; `Raw`/`Custom`; reasoning-events; `interrupts`; `metadata`; `parentRunId`; `subagentRunId` |
| **MCP Apps** | `ui://`-resource, `_meta.ui.resourceUri`, `_meta.ui.csp`, sandboxed iframe, postMessage JSON-RPC-dialekt (`ui/initialize`, `tools/call`, `ui/`-metoder), host-medieret capability; `@modelcontextprotocol/ext-apps` AppBridge |

**Fælles principper på tværs af alle seks:** item-identitet + livscyklus (added/updated/done/removed), snapshot+delta (JSON Patch), kumulativ/rækkefølge-garanti, struktureret fejlformat, capability-udveksling, graceful håndtering af ukendte typer.

---

## 3. Autoritativt dataflow (målt kæde)

```mermaid
flowchart TD
    M[Model: vaelg_flade / jarvis-ui blok] --> G[flade_stream_gate: én frigivelsesgate]
    G -->|release| P[flade_surface_provenance: bind + digest]
    P --> S[SSE: visible_runs]
    S --> K[Klient: Desk / PWA / mobil]
    K -->|X-Jarvis-Render-Ack: v1| W[with_private_offers: capture_generation]
    W -->|gate=generation: capture_generation None| X[160 releases afvist lag_ikke_klar]
    W -->|hvis store_ready| O[flade_ack_offer + late ticket]
    O -->|ACK rendered/render_failed| A[flade_ack_connections]
    A --> R[flade_active_recovery: RenderFeedback]
    R -->|active_render_notice / begin_render_correction| M
    K -->|handling| D[flade_deferred_turn]
    D --> T[flade_action_receipt: at-most-once]
    S --> V[visible_delivery: DeliveryCommit / Delta / Heartbeat]
    V --> C[Centralen: taeller / adoption / projektion / timeseries]
```

**Målt at findes:** gate → provenance → SSE → klient-koordinator → rute → recovery → næste modelrunde.
**Målt blokeret:** `capture_generation` → `store_ready=False` (owner-id-mismatch) → ingen offers → ingen ACK → recovery fyrer aldrig.
**Målt at MANGLER:** et samlet leverance-projektion-objekt mellem modelrunderne (grep: 0 træf).

---

## 4. Kontrakter pr. punkt — minimal ændring pr. modul

| # | Kontrakt | Genbrug | Minimal ændring | Fil |
|---|---|---|---|---|
| 1 | Capability-handshake | `desk_render_capability` | Runtime-rapport pr. klient (version/platform/features) ved SSE-open; læs i `flade_projektion` | `desk_render_capability.py`, `widgets_live.py` |
| 2 | Progressiv levering | `svarLaast`, `nyRundeEfterSvar`, `visible_content_phases` | Mål tid til første substantielle svar og antal synteser (baseline før awareness) | `visible_content_phases.py` |
| 3 | Revisionskontrakt | `flade_revision.gem_revision` | Bevar snapshot-persistensen. Tilføj `op` med **faktisk semantik** (anvendt på forrige state → ny snapshot): `append` (tilføj items), `update` (patch felter/items), `replace` (fuldt state), `remove` (fjern items, fejl hvis fraværende), `finalize` (lås; afvis senere revisioner uden ny autoriseret leverance). + `idempotency_key` + `reason`/`evidence`. Ukendt `op` = fail-closed | `flade_revision.py`, `flade_revision_rute.py` |
| 4 | Closed-loop feedback | `flade_active_recovery`, `flade_render_ack_state` | **Først:** løs ejer-id-mismatchet så `capture_generation` virker. **Derefter:** én kompakt `delivery_projection` (flade-id, revision, ACK-status, fejl) injiceret mellem runder; genbrug `begin_render_correction` som bounded korrektion | `flade_late_tickets.py` / `chat_sessions`, `flade_active_recovery.py`, `visible_runs.py` |
| 5 | State reconciliation | `widgets_live.py` (epoch/revision/snapshot), `AckConnections` | Gør ACK-forbindelser durable (eller eksplicit «ukendt» ved genstart); skel per-klient fra global leverance | `flade_render_ack_state.py`, `widgets_live.py` |
| 6 | Eksterne principper | — | Genbrug: item-livscyklus, snapshot+delta, capability exchange, standard fejlformat | — |
| 7 | Hukommelse | `behavioral_decisions` | **Udført 23/12:** begge beslutninger revideret med historik | `behavioral_decisions` |
| 8 | Centralen | `flade_server_taeller`, `flade_adoption`, `central_timeseries` | Baseline-målepunkter **fra P0/P1** — ikke P5 | `central_*`, `flade_projektion.py` |
| 9 | Eval | `flade_negativ_kontrol`, `flade_llm_probe`, frosset corpus | Isoleret awareness-måling (flag on/off, samme corpus) | `flade_negativ_kontrol.py` |
| 10 | Rollback | `flade_ui_kill_switch.py` | Alle nye flag bag master-kill-switch; **rollback skal håndtere allerede persisterede revisioner** (se 9) | `flade_ui_kill_switch.py` |

---

## 5. Prioriteret roadmap (rev. 2)

| Fase | Indhold | Afhængighed | Størrelse |
|---|---|---|---|
| **P0 — Read-only kortlægning + evidenshuller** | Dette dokument; ACK-rodårsag målt; 6/6 eksterne refs; beslutninger revideret | — | FÆRDIG |
| **P0.5 — Centralen-baseline** | Instrumentér de 10 målepunkter read-only **før** awareness ændres (tid til første syntese, synteser pr. tur, runder, flade-brug, ACK-status, revisioner, tid til terminal) | P0 | Lille |
| **P1 — Ejer-id-mismatch + ACK-verifikation** | Løs `chat_sessions.owner_user_id` vs `users.user_id` (790 sessioner) så `capture_generation` virker; verificér ACK end-to-end i drift (offer → ACK → recovery) | P0.5 | Mellem |
| **P2 — Leveranceprojektion** | Kompakt, autoritativ, read-only projektion til modellen mellem runder; genbrug identiteter, revisioner, provenance, feedback; flag `flade_delivery_projection_v1`; mål awareness isoleret (A/B) | P1 | Mellem |
| **P3 — Revisions-op-vokabular** | `op` med faktisk semantik + idempotency + reason/evidence; snapshot-persistens bevaret | P2 | Mellem |
| **P4 — ACK-durability + capability** | Durable ACK / eksplicit «ukendt»; per-klient vs global; runtime-klientrapport | P3 | Mellem |
| **P5 — Eval** | Baseline vs awareness vs revisionskontrakt på samme corpus; ingen belønning af flere flader | P1–P4 | Mellem |
| **P6 — Centralen-flade** | Samlet UI-awareness-flade oven på baseline-målingerne fra P0.5 | P2 | Lille |

---

## 6. Regressionsmatrix — negative tests (udvidede, rev. 2)

| # | Negativt scenarie | Forventet |
|---|---|---|
| 1 | Stale revision (`expected_base_revision` forkert) | `RevisionKonflikt`, ingen overskrivning |
| 2 | Forkert owner/workspace | Afvist ved læsning og skrivning |
| 3 | Fremmed kilde (`_afvis_fremmed_kilde`) | Afvist |
| 4 | Ukendt `op` | Fail-closed, ingen revision |
| 5 | Cross-run/cross-owner ændring | Afvist |
| 6 | Ændring efter `finalize` uden ny autoriseret leverance | Afvist |
| 7 | Offline klient / ingen ACK | «ukendt», ingen falsk render-success, ingen uendelig venten |
| 8 | ACK-timeout | Skel fra render-success |
| 9 | Sen ACK mod nyere revision | Kan ikke ændre nyere revision |
| 10 | Duplikat ACK | Idempotent |
| 11 | Flere klienter | Distinkt ACK-bevis pr. klient |
| 12 | Out-of-order / duplikat event | Håndteret, ingen dublet-flade |
| 13 | Crash/genstart | Epoch-helbredelse, ingen falsk stale |
| 14 | Render-fejl | Én bounded korrektion, ellers tekst-fallback |
| 15 | Korrektion fejler | Ærlig fallback, ingen succespåstand |
| 16 | Budget udtømt | Terminal garanti |
| 17 | Prompt injection i klientdata | Ignoreret, ingen privilegieudvidelse |
| 18 | Tekst/flade uenighed efter ændrede data | Synlig faktuel rettelse |
| 19 | Modelvariation | Ingen belønning for flere flader/revisioner |
| 20 | Kill-switch aktiv | Alle piloter slukket, fail-closed |
| **21** | **Tidlig flade i en substantiel syntese, derefter tool-kald** | Fladen vises; arbejdet fortsætter; ingen fold-skjulning |
| **22** | **Flere substantielle synteser i én tur** | Alle vises i rækkefølge; kun den terminale afslutter turen |
| **23** | **Revision af tidligere tekst og flade** | `update`/`replace` producerer ny revision; gammel tekst og flade opdateres konsistent |
| **24** | **Reconnect og reload midt i turen** | Samme leverance genskabes fra revision + snapshot; ingen dublet eller tabt flade |
| **25** | **Spontan, kontekstafhængig fladeanvendelse** | Uændret adfærd — awareness må ikke gøre flade-brug til en pligt |
| **26** | **Flag-off med allerede persisterede revisioner** | Ældre klient kan stadig fortolke gældende leverance (se 9) |

---

## 7. Acceptkriterier (målbare)

1. `delivery_projection` findes, er read-only og injiceres mellem modelrunder — målt i prompt/log.
2. Revision med `op` har faktisk semantik (anvendt på forrige state), afvises fail-closed ved ukendt værdi; `expected_base_revision`-konflikt giver `RevisionKonflikt`.
3. ACK: `rendered`/`interactive_ready`/`render_failed`/`unknown` er fire skarpe tilstande; `unknown` ved manglende eller cross-process ACK.
4. Deterministisk succes (ingen fejl) giver **0** ekstra modelrunder — målt.
5. Én bounded korrektion pr. aktivt run — målt.
6. Tid til første substantielle svar måles (baseline fra P0.5 vs. awareness).
7. Centralen-baseline findes **før** awareness ændres; hver måling har korrekt denominator.
8. Kill-switch slukker alt nyt fail-closed (test).
9. Eval: baseline vs awareness vs revisionskontrakt på samme corpus; ingen belønning af flere flader.
10. Ingen hemmeligheder eller rå private payloads i telemetri.
11. Rollback med persisterede revisioner: ældre klient fortolker gældende leverance (test #26).
12. Spontan flade-brug uændret (test #25).

---

## 8. Centralen / Nexus

- **Baseline fra start (P0.5):** instrumentér read-only før nogen awareness-ændring.
- Målepunkter: tid til første substantielle svar, runder før/efter svargrænse, antal synteser, append/update/replace/remove/finalize, render-/valideringsfejl, korrektion succes/fallback, ACK ukendt, revisionsdrift, reconnect-konvergens, tid til terminal, ekstra modelrunder/tokens/latens, verificeret leverancekvalitet.
- Genbrug `central_timeseries` og `flade_server_taeller`/`flade_adoption`/`flade_projektion`.
- Nexus: read-only evidens; ingen hemmeligheder.

---

## 9. Rollback / feature-flag (rev. 2)

- Alt nyt bag `flade_ui_kill_switch.py` (master, fail-closed).
- Nye flag: `flade_revision_ops_v1`, `flade_delivery_projection_v1`, `flade_ack_durable_v1`, `flade_client_capability_v1`.
- **Rollback skal også håndtere allerede persisterede revisioner.** At slukke flaget er ikke nok hvis ældre klienter derefter ikke kan fortolke den gældende leverance. Krav:
  1. Nye revisioner skriver `format_version`; v1-formatet forbliver læsbart.
  2. Flag-off fryser (finalize) eller bevarer seneste kompatible snapshot som gældende leverance.
  3. Test #26 verificerer at en klient uden det nye flag kan læse/fortolke den gældende leverance.
  4. Kill-switch aktiv → alle UI-feature-piloter tvangsslukkes; persisterede revisioner forbliver læsbare.

---

## 10. Kritisk self-review (fund og rettelser, rev. 2)

**Fund 1 — «leveranceprojektion» findes ikke.** Grep: 0 træf. Det betyder ikke at intet findes: `active_render_notice` injiceres mellem runder (`visible_runs.py:5716, 6473`). Rettelse: punkt 4 er DELVIS.

**Fund 2 — revisionslaget er ikke DB-baseret.** Historikken ligger i state-filen `flade_revisioner` (`flade_revision.py:44`).

**Fund 3 — ACK-piloten er tændt men strukturelt blokeret.** Flaget er `true`; gaten kører; alle 160 releases afvises `lag_ikke_klar` fordi `capture_generation` returnerer `None` — `chat_sessions.owner_user_id` matcher ikke `users.user_id` (790 sessioner). Det er ikke «pilot uden data» men «pilot der aldrig har udstedt et tilbud». Rettet i 1.3.

**Fund 4 — konflikt i hukommelsen var reel og er løst.** `dec_3f1756a144a4` og `dec_e5e5866a7f43` er revideret 23/12 med historik bevaret; substantiel syntese er skilt fra terminal delivery.

**Fund 5 — 0 rækker i to tabeller.** `flade_late_tickets` 0 er forklaret (ingen offers). `flade_action_receipts` 0 er uafklaret.

**Fund 6 — alle 6 eksterne specs er nu verificeret.** Rev. 1 havde kun 2/6.

**Fund 7 — Presentation Awareness var fejlklassificeret.** Rev. 1 kaldte området «EKSISTERER» alene på baggrund af `flade_stream_gate`. Rettet: infrastruktur EKSISTERER, model-awareness DELVIS — modellen ser kun fejl-noten.

**Fund 8 — revisions-op må ikke være metadata.** Bjørn: operationer som append/update/replace/remove/finalize skal have faktisk semantik. Snapshot-persistensen bevares; op'en anvendes på forrige state og producerer ny snapshot.

**Fund 9 — rollback uden persisterede revisioner er utæt.** Rettet i 9 og test #26.

**Fund 10 — Centralen-baseline skal være fra start.** Flyttet fra P5 til P0.5.

---

## 11. Åbne spørgsmål (rev. 3: tre besvaret, ét nyt)

1. ~~Hvordan skal ejer-id-mismatchet løses?~~ **BESVARET (24/12):** begge veje blev brugt. Data: de 193 entydige sessioner (184 Bjørn, 5 Mikkel, 4 Michelle) er migreret via `resolve_canonical_identity` (`28edc48ac`; dry-run → apply → rollback). Kode: `RunScope.principal` kanoniseres i stream-scope, recovery-scope, `record_scoped` og `deliver` (`86e2a2b2c`), fordi live-scope bar Discord-id mens sessionen nu var kanonisk (→ `capture_generation` `None`). **Rest:** 593 sessioner har tom ejer (se Fund 14) og 4 er `system`; de er urørt.
2. ~~Skal `interactive_ready` tilføjes i klienten?~~ **BESVARET:** ja, gjort (`1129e2988`): sendes som opfølgning på det forbrugte tilbud (samme nonce og revision), kun for `control`/`form`/`scene` og kun når et input/select/textarea findes i DOM'en. 13 `renderAck`-tests + 11 tilstødende tests grønne (rapporteret i commit-beskeden).
3. ~~Er `flade_action_receipts` tom fordi deferred-turn-stien ikke er i brug?~~ **BESVARET:** ja, stien bruges ikke. API-journalen har **0** kald til `/flade/deferred-turn` og `/flade/action-manifest` over 7 døgn, selv om `flade_action_manifest_pilot` er tændt (siden ca. 19/12). Tabellen er tom af den grund og ikke fordi noget fejler.
4. **NY — hvordan afgøres det, at ACK er bevist end-to-end?** Forslag til kriterium (se §12, punkt 3): mindst ét `flade_ack_offer` udstedt og ét ACK `rendered` modtaget i drift, målt som rækker i `flade_late_tickets` eller som observation i Centralen (`cluster=flade_ack`, `nerve=render_ack`), plus én kontrolleret `render_failed` der giver én bounded korrektion.

---

## 12. Acceptkriterier — status mod produktionen (rev. 3)

Skala: **OPFYLDT** (målt), **DELVIST**, **IKKE MÅLT**, **IKKE BEGYNDT**, **RAPPORTERET** (kun set i commit-beskeder/Jarvis' rapporter).

| # | Kriterium (§7) | Status | Evidens / hul |
|---|---|---|---|
| 1 | `delivery_projection` read-only og injiceret mellem runder | **DELVIST / RAPPORTERET** | Bygget (`flade_delivery_projection.py`), injiceret som vedvarende RAADGIVNING i halen, flag tændt. At den ses i modellens faktiske kontekst er rapporteret af Jarvis (23/12 21:00), ikke verificeret her. |
| 2 | Revision med `op` har faktisk semantik | **IKKE BEGYNDT** | P3. |
| 3 | ACK: fire skarpe tilstande | **DELVIST** | `rendered`, `interactive_ready`, `render_failed` findes (klient + server). `unknown` ved manglende/cross-process ACK mangler (P4). |
| 4 | Succes giver 0 ekstra modelrunder | **IKKE MÅLT** | Projektionen er designet til at ride med på runden (RAADGIVNING). Ingen måling. |
| 5 | Én bounded korrektion pr. aktivt run | **IKKE MÅLT i drift** | Mekanismen findes (`begin_render_correction`); runtime-loggen viser `resultat=intet` fordi der ikke har været en render-fejl via ACK. |
| 6 | Tid til første substantielle svar måles | **IKKE MÅLBAR** | P0.5 melder punktet som ikke-målbart: intet tidsstempel pr. tekstblok (`chat_messages.created_at` er persisteringstid; TTFT er første token). Kræver instrumentering (se §13). |
| 7 | Baseline findes før awareness ændres, korrekt denominator | **OPFYLDT** (for 7 af 10) | `42eae4678` kl. 18:02; projektionen blev tændt ca. 21:50. Tre punkter er eksplicit ikke-målbare i stedet for nul. |
| 8 | Kill-switch slukker alt nyt fail-closed | **DELVIST** | Gælder kun projektionen: `enabled()` læser kill-switchen først, også før env-override, og er fail-closed ved læsefejl (`0e3ef95d4`, tests i `tests/test_flade_delivery_projection.py`; jeg har ikke selv læst testene). De øvrige nye flag (`flade_revision_ops_v1`, `flade_ack_durable_v1`, `flade_client_capability_v1`) findes ikke endnu. |
| 9 | Eval: baseline vs awareness vs revisionskontrakt | **IKKE BEGYNDT** | P5. |
| 10 | Ingen hemmeligheder/rå private payloads i telemetri | **DELVIST** | Projektionens metadata er renset og afkortet (`86e2a2b2c`), baseline er aggregater. Ingen separat audit. |
| 11 | Rollback med persisterede revisioner | **IKKE BEGYNDT** | Afhænger af P3 (`format_version`, test #26). |
| 12 | Spontan flade-brug uændret | **IKKE MÅLT** | «Leverede blokke kan revideres» er fjernet fra projektionen for ikke at love P3. Flade-dækning målt 17,6 % (23/12) og 18,1 % (24/12) — forskellige døgn, ikke en A/B. |

---

## 13. Fund (rev. 3)

**Fund 11 — P1 blev løst på to niveauer, ikke ét.** Rev. 2 stillede valget mellem migration og kode. Begge var nødvendige: efter migrationen var `chat_sessions.owner_user_id` kanonisk, men live-scope bar stadig Discord-id'et, så `capture_generation` returnerede fortsat `None` (`86e2a2b2c`, målt af Jarvis).

**Fund 12 — subscribe-ruten afviste lydløst.** Klienten abonnerer på run-id'et (aliasets inner-side); flade-frigivelsen er bundet under log-id'et (wrapperen). Subscribe-ruten projicerede med klient-id'et, så release-rammen blev afvist som fremmed uden offer og uden log. Rettet: `run_event_log.log_run_id` er fail-closed med session-binding (ukendt, tvetydig, fremmed og stale relation → `None`), `subscribe_authorized` giver 404 `run_unknown`, og hver afvist release observeres i Centralen (`flade_ack`/`render_ack`) med årsag (`71909c026`).

**Fund 13 — ACK-kæden er åbnet, men ikke bevist.** 24 t: 70 `gate=klar` mod 45 `gate=generation`; men `flade_late_tickets` 0 og `flade_action_receipts` 0 (Q3: stien bruges ikke). Der er altså ingen observeret ACK-runde i drift endnu. «Piloten er blokeret» er blevet til «piloten kører, men har ikke bevist noget».

**Fund 14 — de 593 sessioner uden ejer er næsten alle døde.** 386 `chat` (19/4–10/12), 205 `routine` (15–28/11) og 2 øvrige; 454 af dem er ikke opdateret i 14 dage, og kun **2** havde beskeder de seneste 7 døgn. 596 af 1.198 ikke-arkiverede sessioner matcher ingen bruger, men det rammer reelt få aktive samtaler. Beslutning for Bjørn: lad dem stå, eller arkivér de døde.

**Fund 15 — «verificeret leverance» er ikke sammenlignelig mellem dagene.** Baseline 23/12 18:02: 11/168 (6,5 %); 24/12: 83/150 (55,3 %). `verified_delivery`-markøren blev indført 23/12 kl. 16:04 (`cc15fb196`), så første måling dækkede mest kørsler uden markør. Springet er sandsynligvis dækning og ikke kvalitet (ikke bevist). Samme forbehold for synteser pr. tur (median 2 → 6) og runder pr. run (8 → 10): to forskellige døgn, 23/12 aften var tung udvikling. **Konsekvens for P5:** baselinevinduet skal fastlægges (forslag: mindst 7 døgn) før en A/B giver mening.

**Fund 16 — tre målepunkter kan ikke måles, og et af dem er acceptkriterium 6.** `tid_til_foerste_syntese` (intet tidsstempel pr. tekstblok), `revisionsdrift` (P3) og `reconnect_konvergens` (ingen klient-reconnect-telemetri).

---

## 14. Hvad der mangler, og beslutninger (rev. 3)

**Små, afgrænsede skridt (ingen produktions-risiko):**
1. **Tidsstempel pr. tekstblok** i `TurnAccumulator`/`visible_content_phases`, så `tid_til_foerste_syntese` bliver målbar (kriterium 6).
2. **Reconnect-telemetri** fra klienten (epoch/revision efter reconnect), så `reconnect_konvergens` kan måles.
3. **ACK-verifikation end-to-end** efter Q4: en kontrolleret render i Desk, der giver ét offer, ét ACK og en række i `flade_late_tickets`/observation i Centralen, plus én kontrolleret `render_failed` → én bounded korrektion.
4. **Fastlæg baselinevinduet** (≥ 7 døgn) før P2 evalueres.

**Beslutninger (Bjørn):**
- Skal P2 evalueres (A/B med flaget til/fra på samme corpus) før P3 startes? Anbefaling: ja, ellers bygger P3 videre på en projektion, vi ikke ved virker.
- Skal de døde tomme-ejer-sessioner arkiveres (Fund 14)?
- Skal `flade_action_manifest_pilot` stå tændt, når stien ikke bruges (Q3)?

**Ikke-mål i denne rev.:** P3–P6 er ikke planlagt i detaljer ud over §4/§5; de afhænger af resultatet af P1-verifikationen og P2-evalueringen.
