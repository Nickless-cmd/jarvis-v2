# SPEC — Intelligent UI v2: Closed-Loop UI Awareness & Adaptive Delivery

Dato: 23. december 2026 (rev. 2) · Forfatter: Jarvis (code mode) · Side-opgave: `side-d962583da3` (Nexus-intake fra `external:chatgpt`, proposal `nx-6776d683d386`)
Baseline: `719f55678` på `origin/main` · **Read-only:** ingen kodeændringer, ingen flag, ingen deploy.
Rev. 2 er skrevet efter Bjørns ti præciseringer og lukker de evidenshuller rev. 1 markerede som «ikke målt».
**Rev. 3.3 (24/12-2026): §17 = arbejdsplan efter skrivepiloten (session-oprettelse, release-kontrakt, klient-tidslinje, revisionsrodårsag, Session/Interaction Awareness).** Rev. 3.2: §16 (kontrolleret Desk-tur).

**Rev. 3.1 (24/12-2026, Opus, efter Bjørns retning — se §15):** retter Fund 14 (ejerløse sessioner er *ikke* døde), forklarer `event_form`-afvisningerne, opdeler ACK-målingerne pr. kodeidentitet, klassificerer P0.5 som færdig infrastruktur med delvis måledækning, opdaterer gap-matrix og dataflow (P2 er implementeret), og fastlægger arbejdsrækkefølgen. Stadig ingen kodeændringer og ingen flag.

**Rev. 3 (24/12-2026, Opus):** status- og evidensopdatering efter at P0.5, P1 (delvist) og P2 er bygget. Baseline for rev. 3: `bf5bdd16f` på `origin/main`. Rev. 3 ændrer **ingen kode og ingen flag**; alle tal er målt read-only på CT105 24/12 (git, `jarvis.db`, API-journal, `scripts/central_baseline.py`). Det, jeg ikke selv har set (klientens adfærd, modellens faktiske prompt), er markeret som «rapporteret» eller «ikke verificeret».

---

## Status (rev. 3, 24/12-2026)

| Fase | Status | Evidens |
|---|---|---|
| **P0** Kortlægning | **FÆRDIG** | denne spec (`719f55678`, `25f5be810`) |
| **P0.5** Centralen-baseline | **FÆRDIG som baseline-infrastruktur, DELVIS måledækning** (7 af 10 målepunkter målbare; tre mangler instrumentering, se §15.4) | `42eae4678` (23/12 18:02): `core/services/central_baseline.py`, `scripts/central_baseline.py`, owner-only `GET /central/baseline`, `tests/test_central_baseline.py`. Bygget **før** P2 blev tændt, som kravet var. |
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
| **Render awareness** | FINDES (pilot tændt; gaten `klar` siden `86e2a2b2c`) | NEJ — ingen observeret ACK-runde i drift endnu | Rev. 2: blokeret af ejer-id-mismatch. **Aktuelt (rev. 3.1):** `gate=klar` 100 % efter 23/12 ca. 22:00, 0 `lag_ikke_klar`, 0 `gate=generation` (§15.2); men `flade_late_tickets` 0 | End-to-end ACK-bevis (§15.3); `unknown`-tilstand, durable ACK (P4) |
| **Delivery awareness** | **FINDES (P2, pilot tændt 23/12 ca. 21:50)** | **DELVIST / RAPPORTERET** — projektionen er injiceret i halen; at modellen *anvender* den er ikke demonstreret | `flade_delivery_projection.py` (`18d2be1bd`, `0e3ef95d4`, `86e2a2b2c`), flag `flade_delivery_projection_v1 = true`. *Rev. 2-rækken sagde «0 træf» og «mangler projektion» — historisk, ikke aktuelt.* | Funktionel demonstration (§15.3) og evaluering (§15.1) før P3 |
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
    W -.->|HISTORISK rev. 2: gate=generation, capture_generation None| X[160 releases afvist lag_ikke_klar — løst fra 86e2a2b2c]
    W -->|hvis store_ready| O[flade_ack_offer + late ticket]
    O -->|ACK rendered/render_failed| A[flade_ack_connections]
    A --> R[flade_active_recovery: RenderFeedback]
    R -->|active_render_notice / begin_render_correction| M
    S --> PJ[flade_delivery_projection P2: tekstblokke + flader + ACK-status]
    A --> PJ
    PJ -->|vedvarende RAADGIVNING i runde-halen| M
    K -->|handling| D[flade_deferred_turn]
    D --> T[flade_action_receipt: at-most-once]
    S --> V[visible_delivery: DeliveryCommit / Delta / Heartbeat]
    V --> C[Centralen: taeller / adoption / projektion / timeseries]
```

**Målt at findes:** gate → provenance → SSE → klient-koordinator → rute → recovery → næste modelrunde; **(rev. 3.1) leveranceprojektionen** (`flade_delivery_projection`) mellem modelrunderne.
**Historisk (rev. 2, ikke aktuelt):** `capture_generation` → `store_ready=False` (owner-id-mismatch) → ingen offers → ingen ACK → recovery fyrer aldrig; og «et samlet leverance-projektion-objekt mangler (grep: 0 træf)».
**Aktuelt (rev. 3.1):** gaten er `klar`; offers *kan* udstedes, men er ikke observeret udstedt (`flade_late_tickets` 0). Projektionen er injiceret; modellens *anvendelse* af den og af ACK-feedback er ikke demonstreret.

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
3. ~~Er `flade_action_receipts` tom fordi deferred-turn-stien ikke er i brug?~~ **DELVIST BESVARET:** stien er ikke kaldt (0 kald i 7 døgn på `/chat/flade/action-manifest` og `/chat/flade/deferred-turn`), men *hvorfor* er uafklaret (Fund 19). API-journalen har **0** kald til `/flade/deferred-turn` og `/flade/action-manifest` over 7 døgn, selv om `flade_action_manifest_pilot` er tændt (siden ca. 19/12). Tabellen er tom af den grund og ikke fordi noget fejler.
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

**Fund 14 (RETTET i rev. 3.1) — de 593 ejerløse sessioner er IKKE døde.** Rev. 3 kaldte dem «næsten alle døde» på baggrund af opdateringstid og 7-dages aktivitet. Kortlægning 24/12 (read-only) viser det modsatte:
- **Aktivitet:** 326 af 593 har beskeder (47.405 i alt); **142** har haft beskeder de seneste 30 dage, **177** de seneste 90, 2 de seneste 7. Opdelt: 386 `chat` (19/4–10/12), 205 `routine` (15/11–20/12), 2 øvrige.
- **Ejer kan i mange tilfælde udledes:** beskedernes `user_id` er Bjørns Discord-id i 72 sessioner (33.831 beskeder), kanonisk id i 72 (7.858), tom i 153 (3.768), og 3+3+1 andre brugere (819/376/310 beskeder). Manglende ejer på sessionen er altså ikke manglende ejer i data.
- **Afhængigheder** (rækker der peger på de ejerløse sessioner): `private_brain_records` 15.934 (79 sessioner), `partner_knowledge_facts` 10.049 (205), `session_distillation_records` 4.091 (95), `session_summaries` 3.958 (79), `runtime_self_review_runs` 2.619 (180), `runtime_action_outcomes` 2.561 (124), `approval_claims` 2.406 (27), `session_topics` 2.103 (264), `runtime_chronicle_consolidation_proposals` 1.754 (107), `user_statements` 1.440 (2), samt flere (`conversation_topic_evidence`, `cognitive_episodes`, `experience_episodes` m.fl.).
- **Routine-sessionerne:** kun 1 af 88 `recurring_tasks` peger direkte på en; relationen til `routines`/`routine_runs` er ikke kortlagt.
- **Konklusion:** arkivér dem ikke. De bærer hukommelse, læring og godkendelseshistorik. Næste skridt er en kortlægning pr. gruppe (oprindelse, ejer udledt af beskeder, afhængigheder, bevaringskrav) og først derefter en beslutning om migrering eller bevaring; se §15.6. Konsekvensen for ACK er mindre end rev. 3 antydede, men ikke nul: de 2 sessioner med seneste 7-dages aktivitet er routine-sessioner.

**Fund 15 — «verificeret leverance» er ikke sammenlignelig mellem dagene.** Baseline 23/12 18:02: 11/168 (6,5 %); 24/12: 83/150 (55,3 %). `verified_delivery`-markøren blev indført 23/12 kl. 16:04 (`cc15fb196`), så første måling dækkede mest kørsler uden markør. Springet er sandsynligvis dækning og ikke kvalitet (ikke bevist). Samme forbehold for synteser pr. tur (median 2 → 6) og runder pr. run (8 → 10): to forskellige døgn, 23/12 aften var tung udvikling. **Konsekvens for P5:** baselinevinduet skal fastlægges (forslag: mindst 7 døgn) før en A/B giver mening.

**Fund 16 — tre målepunkter kan ikke måles, og et af dem er acceptkriterium 6.** `tid_til_foerste_syntese` (intet tidsstempel pr. tekstblok), `revisionsdrift` (P3) og `reconnect_konvergens` (ingen klient-reconnect-telemetri).

**Fund 17 — `event_form`-afvisningerne er en falsk positiv, og det gør «afvist»-tallene til en øvre grænse.** `with_private_offers` afviser en ramme som «release» hvis `'flade_surface_release' in frame` (tekstsøgning i hele rammen), og først derefter parses den. Rammer der blot *nævner* ordet — `tool_result`, `tool_output_delta`, `working_step`, `content_block_start/delta` — bliver talt som afviste releases. Alle **21** `event_form`-linjer ligger i ét vindue, 23/12 **22:18:58–22:49:44**, mens Jarvis læste og diskuterede netop denne kode i chatten; **ingen** efter 22:49 (SHA `4096d4814` 12, `71909c026` 9). De fortsætter altså ikke efter `71909c026`. Konsekvens: også rev. 2's «160 releases afvist `lag_ikke_klar`» kan indeholde rammer der aldrig var releases (loggen skriver kun `bytes`, ikke rammens type). Rettelsen er lille (parse først, sammenlign `type`/`kind`, log `kind` ved enhver afvisning) og ligger i §15.4.

**Fund 18 — ACK-målinger kan ikke opdeles pr. kodeidentitet eller klientversion uden ny telemetri.** Journalen logger ikke proces-boot-commit, og ACK-protokollen bærer kun `X-Jarvis-Render-Ack: v1`, ikke klientversion. SHA kan rekonstrueres ud fra pilotvagtens 5-minutters `kodeidentitet` (fra 23/12 09:10) — brugt i §15.2 — men kun med den opløsning og kun for api'et.

**Fund 19 — action-manifest-piloten har et snævert, bevidst formål.** `flade_action_manifest.py`: «fail-closed, owner-only pilot for one registered, immutable surface action». Kun en komplet enkelt-node-flade i en gemt assistentbesked kan give et manifest; allowlisten er read-only handlinger uden argumenter (`PILOT_TOOLS = {list_side_tasks, list_my_routines}`), rutinehandlingen kræver eget flag, og ingen ekstern metadata eller modelstreng kan tilføje rettigheder. Klienten er koblet på (`apps/jarvis-desk/src/lib/fladeHandling.ts` → `/chat/flade/action-manifest` og `/chat/flade/deferred-turn`, brugt af `NativeRichBlock`). Introduceret 15–18/12 (Intelligent UI vNext, acceptrækker 82–90 og kill-switchen). **0 kald i 7 døgn** — årsagen er ikke undersøgt: mulige forklaringer (ikke verificeret) er at ingen flade med en registreret handling er genereret, at ingen har klikket, eller at allowlisten kun har to læse-handlinger. Ingen flagændring på baggrund af nul kald.

---

## 14. Hvad der mangler, og beslutninger (rev. 3)

**Små, afgrænsede skridt (ingen produktions-risiko):**
1. **Tidsstempel pr. tekstblok** i `TurnAccumulator`/`visible_content_phases`, så `tid_til_foerste_syntese` bliver målbar (kriterium 6).
2. **Reconnect-telemetri** fra klienten (epoch/revision efter reconnect), så `reconnect_konvergens` kan måles.
3. **ACK-verifikation end-to-end** efter Q4: en kontrolleret render i Desk, der giver ét offer, ét ACK og en række i `flade_late_tickets`/observation i Centralen, plus én kontrolleret `render_failed` → én bounded korrektion.
4. **Fastlæg baselinevinduet** (≥ 7 døgn) før P2 evalueres.

**Beslutninger (Bjørn):**
- Skal P2 evalueres (A/B med flaget til/fra på samme corpus) før P3 startes? Anbefaling: ja, ellers bygger P3 videre på en projektion, vi ikke ved virker.
- ~~Skal de døde tomme-ejer-sessioner arkiveres?~~ **Afgjort (Bjørn 24/12):** nej, ikke endnu; kortlæg først (§15.6).
- ~~Skal `flade_action_manifest_pilot` stå tændt?~~ **Afgjort (Bjørn 24/12):** ingen flagændring alene på baggrund af nul kald; undersøg formålet (§15.7, Fund 19).

**Ikke-mål i denne rev.:** P3–P6 er ikke planlagt i detaljer ud over §4/§5; de afhænger af resultatet af P1-verifikationen og P2-evalueringen.

---

## 15. Retning og arbejdsrækkefølge (Bjørn, 24/12-2026)

**Endgame (uændret):** Jarvis skal kende sin egen leverance, modtage faktisk klientfeedback og selv anvende informationen til bedre beslutninger. **Ingen P3-aktivering, før dette er funktionelt demonstreret.**

### 15.1 P2 evalueres isoleret før P3
Prioritet: (a) den faktiske end-to-end ACK-kæde, (b) modellens *anvendelse* af feedbacken. Evalueringen er funktionel først (kan vi vise, at en konkret feedback ændrer en konkret beslutning), statistisk bagefter. Syv døgn er **ikke** en blokering for funktionel verifikation; baselinevinduet fastlægges parallelt (Fund 15).

### 15.2 ACK-målinger pr. kodeidentitet og tidsvindue (målt 24/12)
Kilde: api-journalen (72 t) mod pilotvagtens `kodeidentitet` (api, 5-min-opløsning). Klientversion kan ikke opdeles (Fund 18).

| Api-SHA (fra) | gate=generation | gate=klar | lag_ikke_klar | event_form |
|---|---:|---:|---:|---:|
| før vagtens log (21/12 16:19 –) | 266 (+1 OperationalError) | 0 | 60 | 0 |
| `713a9ca9c` (23/12 09:10) | 6 | 0 | 0 | 0 |
| `e071957ba` (12:48) | 27 | 0 | 1 | 0 |
| `99fea07c3` (14:55) | 17 (+1) | 0 | 5 | 0 |
| `f752beb55` (16:15) | 40 | 0 | 23 | 0 |
| `5a5b205a0` (21:10) | 3 | 1 | 5 | 0 |
| `86e2a2b2c` (21:58) | 0 | 1 | 0 | 0 |
| `4096d4814` (22:00) | 0 (+1 terminal.herkomst) | 2 | 0 | 12 |
| `71909c026` (22:47) | 0 | 16 | 0 | 9 |
| alle senere SHA (23:17 – 24/12 16:12; 10 SHA'er) | 0 | 52 | 0 | 0 |

**Aflæsning:** `gate=generation` hver gang indtil `86e2a2b2c`; derefter `gate=klar` hver gang. `lag_ikke_klar` forsvinder samtidig. `event_form` findes kun 22:18–22:49 (Fund 17). Journalen kan ikke vise, om *offers* er udstedt (der logges kun gaten), og `flade_late_tickets` er 0.

### 15.3 Kontrolleret Desk-tur (demonstrationsprotokol — KØRT DELVIST 24/12 16:30–16:39, se §16)
Skal gennemføres i det rigtige Desk (Bjørns klient) eller en dokumenteret headless-ækvivalent, og **efter** skrivepilotens observationsvindue (§15.8). Tre scenarier i samme eller tre sammenhængende ture:

1. **Positiv render-ACK:** en flade vises; forventet: ét `flade_ack_offer`, ét ACK `rendered`, observation i Centralen (`flade_ack`/`render_ack`) og en række i `flade_late_tickets` (hvis fladen leveres efter normal terminal).
2. **Interaktiv flade** (`control`/`form`/`scene`): forventet `rendered` efterfulgt af `interactive_ready` (samme nonce og revision); et for tidligt eller gentaget kald forbruger ikke tilbuddet.
3. **Kontrolleret render-fejl:** forventet `render_failed`, én bounded korrektion (`begin_render_correction`), ellers ærlig tekst-fallback.

**Verifikation i modellens efterfølgende kontekst (påkrævet, ellers er scenariet ikke bestået):** for hvert scenarie udtrækkes den faktiske runde-hale i den *næste* modelrunde og det vises, at (a) projektionen viser fladens eksakte ACK-udfald og `ack_current`, (b) en uløst aktuel fejl vægtes højest, (c) en historisk ACK ikke bekræfter en nyere revision, og (d) modellens næste handling faktisk følger feedbacken (fx korrigerer, ikke gentager, eller siger ærligt at den ikke kunne vises). Hvordan halen udtrækkes uden at ændre koden skal afklares (turn-trace/`run_event_log`); ellers kræver det et lille, read-only dump-værktøj.

### 15.4 Instrumentering gennem eksisterende event-infrastruktur (design, ikke implementeret)
- **Første substantielle svarblok:** tidsstempel (server-ur, monoton) for den første tekstblok der er en selvstændig svarblok (jf. `dec_3f1756a144a4`: substantiel syntese ≠ arbejdsrunde ≠ terminal), via en `central().observe`/event ved blokkens afslutning i `visible_content_phases` — ikke afledt af `chat_messages.created_at`. **TTFT skal være en adskilt måling** (første token) og må ikke bruges som proxy for første substantielle levering. Tærskel/definition af «substantiel» fastlægges eksplicit og logges med målingen.
- **Reconnect-telemetri:** serverside først (ingen klientændring): `subscribe_authorized` kender run, session, `Last-Event-ID`/replay-start; log pr. genåbning (run, antal replayede frames, hul i tid, om første frame efter reconnect var forventet sekvens). Klient-reconnect (epoch/revision) kan komme senere.
- **Klientversion og boot-commit:** `X-Jarvis-Client` (app, version) på `/chat/render-ack` og stream-open; ét startlogged boot-commit pr. proces. Gør ACK-opdelingen i §15.2 mulig for fremtiden.
- **`event_form`-rettelsen (Fund 17):** parse først, sammenlign `type`/`kind`, og log altid `type`/`kind` ved afvisning.
- Alt dette er kodeændringer med deploy og genstart; se §15.8 for hvornår.

### 15.5 Klassifikation af P0.5
Færdig **baseline-infrastruktur** (7 af 10 målepunkter målbare; tre — `tid_til_foerste_syntese`, `revisionsdrift`, `reconnect_konvergens` — meldes eksplicit som ikke-målbare i stedet for nul). **Delvis måledækning** indtil §15.4 er implementeret. Syv døgn bruges som baselinevindue for en senere A/B, ikke som blokering for funktionel verifikation.

### 15.6 Ejerløse sessioner — kortlægning, ingen arkivering
Mål: pr. gruppe (386 `chat`, 205 `routine`, 2 øvrige) kortlæg oprindelse, ejer udledt af beskeder (`user_id`), aktivitet, afhængigheder og bevaringskrav, og relationen til `routines`/`routine_runs`/`recurring_tasks` (kun 1 direkte). Første resultater i Fund 14. **Manglende ejer er ikke bevis for, at sessionen er død.** Ingen ændring af data før kortlægningen er gennemgået.

### 15.7 Action-manifest-piloten
Formål og begrænsninger i Fund 19. Næste: find ud af *hvorfor* ingen kald (genereres der flader med registrerede handlinger? klikkes der? er allowlisten for snæver?) ved at læse `flade_adoption`/flade-katalog og køre den kontrollerede tur (§15.3, scenarie 2). Ingen flagændring alene på baggrund af nul kald.

### 15.8 Isolation fra skrivepiloten
Skrivepilotens observationsvindue (planlagt start ca. 17:33, slut ca. 22:30, fail-safe 23:00) skal være sammenligneligt. Derfor, mens den kører: **ingen deploy eller genstart, ingen flagændring, ingen ny belastning af værten, ingen ændring af inbox-/alias-/identitetskode**. UI-arbejde i den periode er begrænset til read-only måling og dokumenter; kodeændringer udvikles og testes i en separat worktree og deployes først efter skrivepilotens slutrapport (eller efter Bjørns udtrykkelige godkendelse). Den kontrollerede Desk-tur (§15.3) lægges efter vinduet.

---

## 16. Resultat af den kontrollerede Desk-tur (24/12-2026 16:30–16:39, rev. 3.2)

Udført af Opus med Bjørns mandat i hans egen Chrome-klient (web-bygget af Desk på `https://api.srvlab.dk`, bundle `index-D6sxhNfF.js`, som indeholder ACK-klienten, `interactive_ready` og action-manifest). Ny, tydeligt mærket samtale (`[Test af Opus …]`), 7 ture. Serverside målt via API-journal, `flade_late_tickets` og `chat_messages`. Skrivepilotens vindue var endnu ikke begyndt. **Ingen kode, flag, deploy eller genstart; eneste dataændring: én række i `chat_sessions` (se Fund 20).**

### 16.1 Hvad der blev vist

| Tur | Hvad | Gate | Tilbud | Klient-ACK |
|---|---|---|---|---|
| 1 | `form` (tekstfelt) via `vaelg_flade` | `generation` (ny session, ejer-mismatch) | nej | — |
| 2 | `form` med valgfelt (Ja/Nej) via `vaelg_flade` | klar | **ja** (`offer udstedt`, `surface=c50hGR…`, rev 1; første række nogensinde i `flade_late_tickets`) | **ikke observeret** (ingen `POST /chat/render-ack` fra fanen; netværkslog var aktiv) |
| 3 | `form` (A/B/C), skrevet direkte som ```` ```jarvis-ui ```` | klar | nej | — |
| 4 | `form` (Ja/Nej), skrevet direkte | klar | nej | — |
| 5 | `choices` (to knapper) via `vaelg_flade` | klar | nej | — |
| 6 | `form` med valgfelt via `vaelg_flade` | klar | nej | — |
| 7 | ingen flade; spørgsmål til modellen | klar | — | — |

I klienten blev alle flader tegnet og var betjenelige (valgfelt; to-knaps-valg). Det er **render**-udfaldet vi ikke kan se kvitteret.

### 16.2 Fund
**Fund 20 — P1 er ikke afsluttet: en NY session får Discord-id som ejer.** Min nye session (`chat-9f26d357…`) blev oprettet med `owner_user_id = 1246…99` (matcher ingen `users.user_id`) → `render-ack: gate grund=generation` → ingen tilbud. P1-migreringen (`28edc48ac`) var en engangsrettelse af eksisterende rækker; oprettelsesstien skriver stadig det rå id for denne klient/token. Tørkørsel af migreringen før mit indgreb: `would_update: 1, total: 1219` — dvs. jeg var den eneste nye række siden 23/12 18:17. Jeg kørte den eksisterende migrering (`--apply`, 1 række, rapport `~/.jarvis-v2/state/chat_session_owner_migration/20261224T153202Z-b900.json`, rollback med `--rollback <rapport>`) og testsessionen fik derefter `gate=klar` i alle følgende ture. **Rettelsen mangler i oprettelsesstien** (kode, deploy, uden for skrivepilotens vindue).

**Fund 21 — tilbud udstedes kun for en del af flade-leverancerne.** 1 tilbud i 5 interaktive ture med klar gate. Ture 3–4 (flade skrevet direkte som fence, ingen `vaelg_flade`) gav ingen tilbud og ingen `flade_surface_release`-ramme. Ture 5–6 brugte `vaelg_flade`, men gav alligevel intet tilbud; kun tur 2 gav det, og den gik gennem to værktøjskald og en `checkpoint-entry`-sti. Hvad der afgør, om en release frigives og tilbydes, er **ikke afklaret** (næste skridt: læs release-udsendelsen i `visible_runs`/`flade_stream_gate`). Konsekvens: selv med en åben ACK-kæde dækker den kun en del af leverancerne.

**Fund 22 — klientens ACK er ikke observeret.** For tilbuddet i tur 2 sendte fanen ingen `POST /chat/render-ack` (netværkslog filtreret på `render-ack` og `/chat/`). Mulig forklaring (ikke bevist): klienten giver et tilbud 2 s (`expires: clock() + 2000` i `RenderAckCoordinator.offer`), og kvitteringen kræver at `NativeRichBlock` når at montere og matche `renderSource` (`turn`, `blockIndex`, `start`, `end`) inden da. Jeg havde ikke min side-logger på under tur 2; i de senere ture udstedtes der ikke tilbud, så logikken kunne ikke genfindes.

**Fund 23 — projektionen står i modellens kontekst, men er kun tur-lokal.** Tur 7: Jarvis gengav den injicerede blok ord for ord: `LEVERANCEPROJEKTION — runde 1 (hvad der allerede er leveret i denne tur): Tekstblokke (1): blk_… «commentary» 205 tegn · ack=ukendt betyder at der ikke findes klient-evidens — ikke at fladen fejlede.` Han oplyste selv, at der **ikke findes flade-id'er, revision eller kvitteringsstatus** for fladerne fra tidligere ture. Dermed er acceptkriterium 1 (§12) **opfyldt som verificeret** (injektion), men målet «Jarvis kender sin egen leverance» er det ikke: projektionen dækker kun den igangværende tur og kun tekstblokke, ikke fladeleverancer på tværs af ture og ikke revisionstilstand.

**Fund 24 — fladerne bærer teksten «Revisionshistorik er midlertidigt utilgængelig. Ændringer gemmes ikke.»** Vist under hver flade i alle ture. Årsag ikke undersøgt (mulig sammenhæng med ejer-id/`flade_revisioner`-laget); skal afklares før P3, fordi P3 bygger på revisionslaget.

### 16.3 Status for de tre scenarier
1. **Positiv render-ACK:** **ikke opnået** (tilbud udstedt én gang; ingen klient-ACK).
2. **Interaktiv flade:** **delvist** (betjenelige flader tegnet; `interactive_ready` kan ikke forekomme uden `rendered`).
3. **Kontrolleret render-fejl:** **ikke gennemført** (kræver et udstedt tilbud; en klientside-fejl kan fremprovokeres med CSS-clipping, jf. `inspectVisualSurface`, men kun hvis et tilbud findes).
Funktionel demonstration er dermed **ikke** nået. P3 forbliver blokeret.

### 16.4 Næste skridt (rækkefølge)
1. Afklar hvad der frigiver en `flade_surface_release` (Fund 21) og hvorfor tur 5–6 ikke gjorde det.
2. Ret oprettelsesstien, så nye sessioner får kanonisk ejer (Fund 20) — kode + deploy efter skrivepilotens vindue.
3. Gentag tur 2-forløbet med klient-logger fra start (offer-modtagelse, tid til `rendered`, `POST /chat/render-ack`) og afgør, om 2-sekunders-vinduet er årsagen (Fund 22).
4. Udvid projektionen til fladeleverancer på tværs af ture med revision og eksakt ACK-udfald (Fund 23) — først når ACK-kæden virker.
5. Afklar «Revisionshistorik utilgængelig» (Fund 24).

---

## 17. Arbejdsplan efter skrivepiloten (rev. 3.3, Bjørns retning 24/12)

**Rammer.** Skrivepilotens målevindue (ca. 17:33–22:30) forurenes ikke: ingen deploy, genstart, flagændring, UI-test eller inbox-/identitetskodeændring i vinduet. Kode udvikles i separate worktrees og deployes først derefter. Ingen nye parallelle subsystemer, ingen lempelse af sikkerhedskrav, ingen tvang af modellen til én produktionsform for flader, og Jarvis' spontane, kontekstafhængige fladebrug bevares. **P3 er blokeret** til positiv ACK, `interactive_ready`, kontrolleret render-fejl og feedback til modellen er demonstreret (§16.3).

### 17.1 Session-oprettelse — kortlægning (read-only, 24/12)
Mål: nye sessioner får kanonisk ejer **ved skrivning**; ingen løbende reparationsmigration som erstatning. Alle `INSERT INTO chat_sessions` i kodebasen (grep) er:

| # | Producent | Ejer skrives som | Målt/udledt |
|---|---|---|---|
| 1 | `chat_sessions.create_chat_session` (tragt for 8 kaldere: `POST /chat/sessions` (`chat_session_routes`), `jarvisx_sessions.fork_session` (kloning), `session_spawn.start_session` (2 steder), `visible_autonomous_run` («Autonomous»), `discord_sessions`, `telegram_gateway`, `openai_compat`, `mcp_server`) | `current_user_id()` fra middleware-konteksten | **Målt:** web-klientens token giver rå Discord-id (min testsession). De øvrige kaldere ikke målt enkeltvis. |
| 2 | `chat_named_session.get_or_create_named_session` (autonome/system-sessioner) | `_system_silo_ejer(session_id)` | auto-sessioner siden 1/12: 54, alle kanoniske (målt) |
| 3 | `routine_session` | `origin_scope.owner_id` | udledt kanonisk (scope); routine-sessioner fra nov. har dog tom ejer (205) |
| 4 | `routine_attachment_authority` | ejer fra run-claim | ikke målt |
| 5 | `routine_booking_repair` | `owner` (parameter) | ikke målt |
| 6 | `discord_dm_authority` | `principal` fra DM-registret | ikke målt |
| 7 | `scripts/ledger_rehearsal.py` | kopi (øvelse) | uden for produktion |

**Resume og import:** ingen separat producent fundet ved navnesøgning (`resume_session`/`import_session`/`clone_session` findes ikke); kloning sker via `fork_session` → `create_chat_session`. Skal efterprøves med en bred søgning (andre SQL-former end `INSERT INTO`, `REPLACE`, `ATTACH`) før rettelsen.
**Rettelsespunkt (forslag):** kanoniser ejeren ét sted — i `create_chat_session` via den eksisterende `resolve_canonical_identity` (fail-closed: en ukendt eller tvetydig identitet **afvises** med en typet fejl og logges; aldrig et gæt og aldrig et tomt stempel; eksplicit autoriserede systemidentiteter bevares — se §17.9) — og lad rutine-/DM-producenterne verificere, at deres ejer allerede er kanonisk (assert + test). Alternativ (kontekst-niveau): middleware sætter kanonisk `user_id` i konteksten; større blast radius (`chat_messages.user_id` m.fl.), derfor ikke første valg. Test: for hver producent, en ny session har `owner_user_id` = `users.user_id`.

### 17.2 `vaelg_flade` kontra direkte `jarvis-ui` — kortlægning
Begge former ender som tekst-delta gennem samme `FladeReleaseGate`; en `flade_surface_release`-ramme (og dermed et ACK-tilbud) udsendes i `visible_runs_sse_v2` kun når **alle** gælder: (1) `flade_render_ack_state.enabled()` (flag `flade_render_ack_pilot`), (2) gaten leverer en verificeret, ikke-degraderet release (`_surface_fields` → `flade_release`), (3) `_marker_clean` (ingen answer-markør i deltaet), (4) `_emitted[3]` (blokken er udsendt som svartekst), (5) `provenance.verify` og binding (`bind_release`), (6) rammen ≤ 16.000 tegn, (7) `store_ready` (gate=klar) og en åben forbindelse. Forskellen mellem de to produktionsformer ligger altså **ikke** i en separat sti, men i hvilket delta fladen leveres i. **Mål:** begge former konvergerer på samme release-, provenance- og ACK-kontrakt; modellen tvinges ikke. Åbent: hvilken af 1–7 der brød i ture 3–6 (§17.3).

### 17.3 De fire ture uden tilbud — fremgangsmåde
For hver af tur 3, 4, 5, 6 findes den *første brudte invariant* af 1–7 ved at genafspille gate-trinnet mod den persisterede assistent-tekst (read-only; ingen ny tur) og ved at sammenligne med tur 2 (eneste tilbud, `checkpoint-entry`-sti, to `vaelg_flade`-kald og en select-flade). Mistanke (ikke bevist): fladeblokken lå i et delta der ikke gav `_emitted[3]` eller gav en degraderet release. **Genafspilning af persisteret tekst er kun diagnostisk evidens, ikke en reproduktion af den oprindelige live-stream** (se §17.9, punkt 3); den første brudte invariant skal instrumenteres live. Resultatet bliver en tabel pr. tur med navngivet invariant.

### 17.4 Klient-tidslinje (instrumentering, før 2 s-grænsen røres)
Mål hændelser med tidsstempel (klientens monotone ur) og identitet: release-ramme modtaget → `flade_ack_offer` modtaget → `offer()` accepteret/afvist (afvisningsårsag) → `renderSource` (turn/blockIndex/start/end) matchet → DOM monteret → `inspectVisualSurface`-udfald → `POST /chat/render-ack` sendt/svar → udløb (`expires`). Sendes som event til Centralen via den eksisterende `/flade-log` (klienten POSTede allerede dertil under testen). **Ingen vilkårlig forlængelse af 2 s-vinduet før tidslinjen er målt.**

### 17.5 «Revisionshistorik er midlertidigt utilgængelig» — rodårsag (hypotese, stærk)
Serveren er ikke årsagen: under mine syv ture kom der kun ét `GET /flade/revision` (200). Klienten viser teksten via `onUtilgaengelig`, som `hentFladeRevision` og `gemFladeRevision` kalder **uden netværkskald** når `_identitetOk(identitet)` er falsk, dvs. når `sessionId`, `beskedId` eller `instans` er tom (`NativeRichBlock.tsx`: `pBes = praesentation?.beskedId ?? ''`). Mens svaret streames har den endnu ikke en persisteret besked-id, så fladen sætter `revisionUtilgaengelig` ved montering, og flaget nulstilles kun efter et vellykket gem. Verifikation (næste test, uden for pilotvinduet): log `pSes/pBes/pIns` ved montering under streaming og igen efter genindlæsning; forventning: tom `beskedId` under streaming, udfyldt efter persistering, og teksten forsvinder ikke af sig selv. **P3 bygges ikke oven på dette før kontrakten er verificeret.** Autorisation, identitetsbinding, API-svar, persistens og fallback efterprøves hver for sig.

### 17.6 Session Awareness og Interaction Awareness (tilføjelse til gap-matrixen)
- **Turn Awareness (findes, P2):** kompakt, løbende projektion af den *aktuelle* tur: tekstblokke, frigivne flader, ACK-status. Tur-lokal, vedvarende RAADGIVNING i runde-halen. **Bevares uændret** og holdes adskilt fra sessionens historiske tilstand (Fund 23).
- **Session Awareness (ny):** Jarvis skal kunne identificere *relevante tidligere flader* i samtalen, deres *gældende revision* og *relation til brugerens aktuelle henvendelse*. Genbrug: `flade_identitet`/`flade_bindinger` (fladeidentiteter), `flade_revision` (gældende revision), `flade_late_tickets` (ACK-bevis), og den eksisterende retrieval (`recall`/`semantic_memory`/`memory_search`). **Ingen fuld historikinjektion:** modellen får højst en kompakt, afkortet liste (id, type/titel, gældende revision, sidste ACK-udfald, relevansgrund), og kan hente detaljer på forespørgsel.
- **Interaction Awareness (udvidet):** hvilke af fladerne brugeren har betjent (valg/handling), hvornår, mod hvilken revision, og om handlingen nåede sin deferred-turn/receipt-sti. Afhænger af at `interactive_ready` og `/chat/flade/deferred-turn` virkelig bruges (Fund 19, 21).
- Rækkefølge: efter ACK-kæden er demonstreret (§16.3) og revisionskontrakten er verificeret (§17.5). Ikke et nyt subsystem: en læsende projektion oven på eksisterende identiteter, revisioner og retrieval.

### 17.7 Centralen — hele release/offer/ACK-kæden
Registrér pr. led med korrekt identitet (run, producer-run/log-id, session, surface, revision, forbindelse, klientversion/-id) og en konkret afvisningsårsag: gate (`klar`/`generation`/`terminal.herkomst`), release afvist (`lag_ikke_klar`, `forbindelse`, `ramme_for_stor`, `event_form`, `provenance`, `item_koordinat`, `digest`, `broker_offer`, `issue`, `parse`), **pre-gate-afvisninger** (invarianterne 1–4 i §17.2 — mangler i dag), tilbud udstedt, tilbud modtaget i klient, ACK modtaget (udfald), sen ACK/ticket, korrektion/fallback. Eksisterende kanal: `central().observe` (`flade_ack`/`render_ack`) + klientens `/flade-log`. Rettelsen af `event_form` (Fund 17) og boot-commit/klientversion (Fund 18) hører herunder.

### 17.8 Rækkefølge efter skrivepilotens slutrapport
1. Rettelse af oprettelsesstien (§17.1) + test pr. producent. 2. Pre-gate-observation og `event_form`-rettelsen (§17.7, §17.2). 3. Klient-tidslinje (§17.4) og gentagelse af tur 2-forløbet. 4. Verifikation af revisionshypotesen (§17.5). 5. Efterprøvelse af ture 3–6 (§17.3). 6. Demonstrationsprotokollen (§16.3) til ende. 7. Først derefter: Session/Interaction Awareness (§17.6). P3 forbliver blokeret.

### 17.9 Præciseringer til implementeringen (Bjørn, 24/12)
Bindende krav til punkterne ovenfor. Rækkefølgen i §17.8 fastholdes, og der laves **ikke** UI-arbejde i skrivepilotens målevindue.

1. **Kanonisk ejeridentitet er en invariant ved session-persistens, på tværs af alle producenter** (§17.1), ikke kun i `create_chat_session`. Genbrug den eksisterende identitetsresolver; **bevar eksplicit autoriserede systemidentiteter** (fx `system` og de navngivne system-siloer); **afvis ukendte eller tvetydige identiteter** (typet fejl, logget). **Ingen ændring i middleware** med utilsigtede konsekvenser for øvrige identitetsrelationer (`chat_messages.user_id`, tokens, scopes). Test pr. producent, og en ny producent der skriver en ikke-kanonisk ejer skal få en test til at fejle.
2. **Manglende `beskedId` under streaming er ikke «utilgængelig revisionshistorik».** Klienten skal skelne fire tilstande: **afventende identitet** (streaming, endnu ingen persisteret besked-id), **indlæsning** (identitet kendt, opslag i gang), **tilgængelig historik** (svar modtaget, med eller uden tidligere revisioner) og **faktisk fejl** (netværk/HTTP/semantisk fejl). Kun den sidste må vise «utilgængelig». Verifikation: overgangen til permanent beskedidentitet sker **uden reload**, uden tab af fladetilstand (valgt værdi, fokus) og uden dubletter (ét revisionsopslag og ingen dobbeltflade). Gemmer før identiteten er klar køres i kø eller afvises eksplicit som «afventer», ikke som fejl.
3. **Genafspilning af persisteret tekst er diagnostisk evidens, ikke en reproduktion af den oprindelige live-stream.** Undersøg derudover **delta-grænser** (hvor i strømmen fladens fence deles), **eventrækkefølge**, **terminalmarkører** (`delivery=terminal`, grænsen i `_emit_terminal_boundary`), **run-binding** (klientens run-id kontra log-id/wrapper, jf. `71909c026`) og **provenance** (`provenance.verify`, `bind_release`). **Instrumentér den første brudte invariant live** og log den med run, delta-indeks og invariant-navn i stedet for at udlede årsagen alene af slutteksten.
4. **Et HTTP 200 fra revisionsruten udelukker ikke semantiske fejl** (forkert/tomt `state`, forkert revision, fladeidentitet der slår op på en anden flade) **eller fejl for andre fladeidentiteter.** Det ene `GET /flade/revision` under testen (200) er derfor kun evidens for, at *dette* opslag ikke fejlede på transportniveau. Revisionskontrakten verificeres på svarindholdet, pr. fladeidentitet, før P3.
