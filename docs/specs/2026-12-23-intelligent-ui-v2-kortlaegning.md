# SPEC — Intelligent UI v2: Closed-Loop UI Awareness & Adaptive Delivery

Dato: 23. december 2026 · Forfatter: Jarvis (code mode) · Side-opgave: `side-d962583da3` (Nexus-intake fra `external:chatgpt`, proposal `nx-6776d683d386`)
Baseline: `f752beb55` på `origin/main` · **Read-only:** ingen kodeændringer, ingen flag, ingen deploy.

---

## 0. Metode og evidensgrænse

Undersøgelsen er read-only. Alt nedenfor er enten **målt** (fil:linje, symboler, tabelrækker fra denne session), **udledt** (læst kode, ikke kørt) eller **ikke målt** (eksplicit markeret).

**Målt:**
- 38 `core/services/flade_*.py` moduler (38–913 linjer), 116 testfiler i `tests/` med «flade» i navnet.
- Levende DB (`~/.jarvis-v2/state/jarvis.db`): `flade_action_receipts` **0 rækker**, `flade_late_tickets` **0 rækker**, `surface_feedback` **1 række**, `message_feedback` **27 rækker**.
- Revisions-historikken ligger i state-filen `flade_revisioner` (`flade_revision.py:44`), ikke i SQLite.
- `grep` efter `leveranceprojektion` / `delivery_projection` / `delivery projection` i `core/` og `apps/`: **0 træf**.
- Eksterne specs: ChatKit thread-stream-events og A2UI v1.0 er hentet og læst 23/12. Responses API, Anthropic content blocks, AG-UI og MCP Apps er **ikke** hentet i denne session.

**Ikke målt:** om ruterne faktisk er i brug i drift (kun tabelrækker og kaldesteder i kilden), om `flade_render_ack_pilot` er tændt, og om nogen klient i dag sender ACK.

---

## 1. Baseline — hvad der findes

### 1.1 Præsentationskæden (findes)
| Modul | Linjer | Ansvar |
|---|---:|---|
| `flade_stream_gate.py` | 913 | «Flade-frigivelsesgate — én autoritativ præsentationskontrakt på udgangen». `FladeFejl`, `SurfaceOccurrence`, `GateResult`, `FladeReleaseGate`. |
| `flade_korrektion.py` | 238 | Ret en ødelagt `jarvis-ui`-blok **før** svaret vises. `_mekanisk_reparation`, `_blok_vinduer`, `korriger_flader`. |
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
| `apps/api/jarvis_api/routes/flade_revision_rute.py` | — | `POST /flade/revision`, `GET /flade/revision`, `GET /flade/revisioner`. Owner fra token (`_owner_id`), workspace valideret som navn, `_afvis_fremmed_kilde` afviser fremmed kilde. |

### 1.3 ACK- og genopretningslaget (findes, pilot)
| Modul | Linjer | Ansvar |
|---|---:|---|
| `flade_render_ack_state.py` | 263 | Proces-lokal, **default-off** pilot bag nøglen `flade_render_ack_pilot`. Udfald: `rendered`, `interactive_ready`, `render_failed` (+ `server_accepted`). «No waiting, repair, persistence, SSE, or model invocation happens here.» |
| `flade_ack_connections.py` | 196 | Afgrænset proces-lokalt bevis for autentificerede live-forbindelser: `open`, `offer`, `record`, `close`, `was_recovered`, `observed_failure`, `confirmed_render`, `consume_failure`. |
| `flade_ack_authority.py` | 119 | Atomisk, konservativ autorisation for forbindelsesbundne render-rapporter. |
| `flade_ack_observation.py` | 39 | Delvise observationer af bevarede tilbud — aldrig ACK-autoritet. |
| `flade_ack_proxy.py` | 41 | Privat loopback-levering af ACK til live-stream-ejeren. |
| `flade_active_recovery.py` | 256 | `RenderFeedback` — tre tilstande holdt adskilt for ét aktivt run. `begin_render_correction` bygger den ENE begrænsede korrektionsrundes feedback; `note_render_correction_outcome`, `settle_render_correction_outcome`, `note_render_correction_failed`, `active_render_notice`. |

**Kaldesteder (målt):** `core/services/visible_runs.py:4017, 4532, 4538, 5716, 5717, 6327, 6333, 6473, 6474` — `active_render_notice` og `begin_render_correction` er wiret ind i den synlige run-løkke.

### 1.4 Interaktion og leverance (findes, delvist)
| Modul | Linjer | Ansvar |
|---|---:|---|
| `flade_deferred_turn.py` | 352 | Kontrakt for handlende chat-flader: `DeferredTurnAddress`, `afslut_tool_resultat` (gør et ægte tool-resultat til en revision af samme flade), `kør_deferred_tool`, `aflæs_approval_resultat`, `handlings_noegle` (idempotens), `erklaerede_handlinger`. |
| `flade_action_receipt.py` | 376 | Durable at-most-once-admission for deferred flade-tool-kald. Tabel `flade_action_receipts` — **0 rækker**. |
| `flade_late_tickets.py` | 254 | Durable bevis for et tilbudt flade efter normal terminal. Tabel `flade_late_tickets` — **0 rækker**. |
| `flade_late_followup.py` | 228 | Konservativ atomisk persistens for en scoped sen render-fejl. |
| `visible_delivery.py` | — | `DeliveryCommit`, `DeliveryDelta`, `DeliveryHeartbeat`, `DeliveryResult`. |
| `visible_content_phases.py` | — | Runtime-ejet fase (21 KB, 20/12). |

### 1.5 Styring og telemetri
| Modul | Linjer | Ansvar |
|---|---:|---|
| `flade_ui_kill_switch.py` | 117 | Master kill-switch for UI-feature-piloter (acceptrække 85). Fail-closed ved læsefejl/korrupt værdi; `is_active_strict` kaster. |
| `flade_server_taeller.py` | 324 | Server-side tæller for degraderede `jarvis-ui`-flader: `noter`, `noter_fra_guard`, `taelling`, `daekning`. |
| `flade_adoption.py` | 289 | Adoption og ekspressivitet: `noter_svar`, `noter_valg`, `noter_widget`, `maal`. |
| `flade_negativ_kontrol.py` | 171 | Negativ kontrol og holdout for flade-valget (acceptscenarie 82). |
| `flade_llm_probe.py` | 146 | Live LLM-probe for acceptscenarie 82. |
| `flade_projektion.py` | 35 | Read-only operatør-/headless-projektion af flade-telemetrien. |
| `flade_log_reader.py` | 61 | Læs nuværende og forrige bounded JSONL-telemetrifil. |
| `desk_render_capability.py` | — | Måler desk-render-kapacitet via vitest-browserkørsler: `measure`, `record`, `koer_suiten`, `parse_vitest`. |

### 1.6 Live-broen (state reconciliation, findes for widgets)
`apps/api/jarvis_api/routes/widgets_live.py`: epoch (`_EPOCH`, `frame_epoch`), revisionsnummer (`_revision_for`, `_pilot_revision_for`), snapshots (`_system_snapshot`, `_visible_runs_snapshot`, `_heartbeat_snapshot`, `_agents_snapshot`), heling ved gammel epoch / stale klient / inkonsistent fremtidig revision.

---

## 2. Gap-matrix — de seks awareness-områder

| Område | Status | Evidens | Mangler |
|---|---|---|---|
| **Capability awareness** | DELVIS | `desk_render_capability.py` måler browser-suiten via vitest; `measure`/`record` | Ingen runtime-handshake pr. klient (version/platform/features). Målingen er en CI-suite, ikke en klient-rapport. |
| **Presentation awareness** | EKSISTERER | `flade_stream_gate.py` (913L), `vaelg_flade`, `flade_korrektion.py` | — (kontrakten er på udgangen) |
| **Render awareness** | DELVIS | `flade_render_ack_state.py` (flag `flade_render_ack_pilot`, default off, proces-lokal, ingen persistens, ingen vent) | Durable ACK, cross-process, per-klient-status, skel mellem `received` og `rendered` som selvstændig akse |
| **Delivery awareness** | DELVIS | `visible_delivery.py` (4 klasser), `visible_content_phases.py` | **Ingen leveranceprojektion mellem modelrunder** (grep: 0 træf). Noten der injiceres er kun render-fejl (`active_render_notice`), ikke en samlet leverancestatus. |
| **Revision awareness** | EKSISTERER (delvist) | `flade_revision.py`: append-only, `expected_base_revision`, owner/workspace-binding, retention | Intet op-vokabular (`append`/`update`/`replace`/`remove`/`finalize`); hver revision er et fuldt state-snapshot. Ingen idempotency-nøgle på revisionen, ingen `reason`/`evidence`-relation. |
| **Interaction awareness** | DELVIS | `flade_deferred_turn.py`, `flade_action_receipt.py`, `flade_late_tickets.py` | `flade_action_receipts` 0 rækker, `flade_late_tickets` 0 rækker → stierne er ikke målt i brug. |

### 2.1 De ti spec-punkter

| # | Krav | Status | Målt/udledt |
|---|---|---|---|
| 1 | Capability/Presentation/Render/Delivery/Revision/Interaction Awareness | DELVIS | Se 2. |
| 2 | Progressive delivery (første substantielle syntese før terminal) | DELVIS | Frontend har `svarLaast`, `nyRundeEfterSvar`, `roundKey` (`chatFlowModel.ts:313`, `sseProtocol.ts:245`); `visible_content_phases.py` findes. **Konflikt:** aktivt direktiv `dec_3f1756a144a4` siger «Tegn fladerne i SLUTSVARET, aldrig i arbejdsrunden». |
| 3 | Revisionskontrakt (append/update/replace/remove/finalize, idempotency, reason/evidence) | DELVIS | `gem_revision` = fuldt snapshot + `expected_base_revision` + `flade_identitet` (typ + sorterede binds + session + besked + instans). Ingen op-vokabular, ingen `reason`/`evidence`. |
| 4 | Closed-loop feedback (leveranceprojektion, ACK, strukturerede fejl til model) | DELVIS | `flade_active_recovery` giver én bounded korrektion + note; ACK-pilot med tre udfald. **Mangler:** samlet projektion mellem runder; strukturerede fejl med `path`/`code`/alternativer; deterministisk succes uden ekstra runde er ikke målt. |
| 5 | State reconciliation (snapshot+delta, reconnect, multi-klient) | DELVIS | `widgets_live.py` har epoch + revision + snapshot-heling. ACK-forbindelser er proces-lokale. Ingen global leverancestatus pr. klient vs. per-klient. |
| 6 | Eksterne referencer | VERIFICERET (2 af 6) | ChatKit thread-stream-events (Added/Updated/Done/Removed/Replaced; ProgressUpdateEvent; ClientEffectEvent; StreamOptionsEvent) og A2UI v1.0 (createSurface/updateComponents/updateDataModel/deleteSurface + `callRendererFunction`/`agentFunctionResponse`; renderer→agent: `action`, `callAgentFunction`, `rendererFunctionResponse`, `error`; capability exchange; standard validation error format). Responses API, Anthropic, AG-UI, MCP Apps: **ikke hentet**. |
| 7 | Hukommelse/relationsaudit | DELVIS | Se 2.2. |
| 8 | Centralen (målepunkter, tidsserie) | DELVIS | `flade_server_taeller`, `flade_adoption`, `flade_projektion`, `flade_log_reader`, `central_timeseries`. Ingen samlet UI-awareness-flade. |
| 9 | Eval baseline vs awareness vs revisionskontrakt | DELVIS | `flade_negativ_kontrol.py` (acceptscenarie 82), `flade_llm_probe.py`, frosset corpus 24 requests (IU2-A04). Ingen A/B/C/D-måling for UI-awareness. |
| 10 | Leverance (gap-matrix, dataflow, kontrakter, roadmap, regressionsmatrix, accept, rollback) | DETTE DOKUMENT | — |

### 2.2 Hukommelses-/relationsaudit — konflikter fundet

| Kilde | Indhold | Konflikt med |
|---|---|---|
| `behavioral_decisions` `dec_3f1756a144a4` (active) | «Tegn fladerne i SLUTSVARET, aldrig i arbejdsrunden — den afsluttende tekstblok er altid sidste handling…» | Punkt 2: «første substantielle syntese kan være synlig før terminal delivery». Direktivet låser flader til slutblokken. |
| `behavioral_decisions` `dec_e5e5866a7f43` (active) | «Sæt ikke et tool-kald efter den afsluttende tekstblok. Book opfølgningen før jeg rapporterer…» | Samme spænding: progressiv levering kræver at arbejde kan fortsætte efter en synlig syntese. |
| `core/services/prompt_contract.py:4356` `_flade_paamindelse_section` | Én linje når forrige svar bar en sammenligningstabel uden flade (målt 5/11-2026: 578 af 591 tabel-svar var ren prosa). | Ikke en konflikt — en feedback-mekanisme der bør bevares og måles. |
| `prompt_contract.py:3156` (kommentar) | «Maalt over 740 runder: 75 % kaldte praecis» | Historisk måling; skal ikke citeres som gældende tal. |

**Anbefaling:** direkte konflikt mellem `dec_3f1756a144a4` og progressiv levering skal afklares af ejeren — enten lempes direktivet (flader må vises i en tidlig substantiel syntese), eller punkt 2 afgrænses til tekst. Historikken bevares; ingen automatisk sletning.

---

## 3. Autoritativt dataflow (målt kæde)

```mermaid
flowchart TD
    M[Model: vaelg_flade / jarvis-ui blok] --> G[flade_stream_gate: én frigivelsesgate]
    G -->|release| P[flade_surface_provenance: bind + digest]
    P --> S[SSE: visible_runs]
    S --> K[Klient: Desk / PWA / mobil]
    K -->|ACK: rendered / interactive_ready / render_failed| A[flade_ack_connections + flade_render_ack_state]
    A --> R[flade_active_recovery: RenderFeedback]
    R -->|active_render_notice / begin_render_correction| M
    K -->|handling| D[flade_deferred_turn: DeferredTurnAddress]
    D --> T[flade_action_receipt: at-most-once]
    T --> M
    S --> V[visible_delivery: DeliveryCommit / Delta / Heartbeat]
    V --> C[Centralen: taeller / adoption / projektion / timeseries]
```

**Målt at findes:** gate → provenance → SSE → ACK → recovery → næste modelrunde.
**Målt at MANGLER:** et samlet leverance-projektion-objekt mellem modelrunderne (grep: 0 træf). Det der sendes tilbage til modellen i dag er `active_render_notice` (render-fejl), ikke en projektion af alle flader, deres revision og ACK-status.

---

## 4. Kontrakter pr. punkt — minimal ændring pr. modul

| # | Kontrakt | Genbrug | Minimal ændring | Fil |
|---|---|---|---|---|
| 1 | Capability-handshake | `desk_render_capability` | Tilføj en runtime-rapport pr. klient (version/platform/features) ved SSE-open; læs den i `flade_projektion` | `desk_render_capability.py`, `apps/api/.../widgets_live.py` |
| 2 | Progressiv levering | `svarLaast`, `nyRundeEfterSvar`, `visible_content_phases` | Afklar `dec_3f1756a144a4`; mål tid til første substantielle svar (ny metrik, ingen ny mekanik) | `visible_content_phases.py`, `behavioral_decisions` |
| 3 | Revisionskontrakt | `flade_revision.gem_revision` | Tilføj valgfrit `op` (`append`/`update`/`replace`/`remove`/`finalize`) + `idempotency_key` + `reason`/`evidence` på `FladeRevision`; afvis ukendt `op` fail-closed | `flade_revision.py`, `flade_revision_rute.py` |
| 4 | Closed-loop feedback | `flade_active_recovery`, `flade_render_ack_state` | Byg én kompakt `delivery_projection` (flade-id, revision, ACK-status, fejl) og injicér den mellem runder; genbrug `begin_render_correction` som den bounded korrektion | `flade_active_recovery.py`, `visible_runs.py` |
| 5 | State reconciliation | `widgets_live.py` (epoch/revision/snapshot), `AckConnections` | Gør ACK-forbindelser durable (eller eksplicit «ukendt» ved genstart); skel per-klient-status fra global leverance | `flade_render_ack_state.py`, `widgets_live.py` |
| 6 | Eksterne principper | — | Genbrug: ChatKit `ThreadItemUpdated/Replaced/Removed`, A2UI `createSurface/updateComponents/updateDataModel/deleteSurface`, capability exchange, standard validation error format | — |
| 7 | Hukommelse | `behavioral_decisions` | Afklar konflikt (2.2); bevar historik; bind erfaringer til version/gyldighed | `behavioral_decisions`, `prompt_contract.py` |
| 8 | Centralen | `flade_server_taeller`, `flade_adoption`, `central_timeseries` | Tilføj UI-awareness-flade med de 10 målepunkter fra punkt 8 i spec'en | `central_*`, `flade_projektion.py` |
| 9 | Eval | `flade_negativ_kontrol`, `flade_llm_probe`, frosset corpus | Kør baseline vs awareness vs revisionskontrakt på samme 24-opgave-corpus; mål unødvendige korrektioner | `flade_negativ_kontrol.py` |
| 10 | Rollback | `flade_ui_kill_switch.py` | Alle nye flag bag master-kill-switch; fail-closed | `flade_ui_kill_switch.py` |

---

## 5. Prioriteret roadmap

| Fase | Indhold | Afhængighed | Størrelse |
|---|---|---|---|
| **P0 — Read-only kortlægning** | Dette dokument | — | FÆRDIG |
| **P1 — Revisions-op-vokabular** | `op` + `idempotency_key` + `reason`/`evidence` i `flade_revision`; bag flag | P0 | Lille |
| **P2 — Leveranceprojektion** | Kompakt `delivery_projection` mellem modelrunder; genbrug `flade_active_recovery` | P1 | Mellem |
| **P3 — ACK-durability** | Durable ACK / eksplicit «ukendt» ved genstart; per-klient vs global | P2 | Mellem |
| **P4 — Capability-handshake** | Runtime-klientrapport | P3 | Lille |
| **P5 — Centralen-flade** | UI-awareness-flade med 10 målepunkter | P2 | Mellem |
| **P6 — Eval** | Baseline vs awareness vs revisionskontrakt | P1–P5 | Mellem |
| **P7 — Konflikt-afklaring** | `dec_3f1756a144a4` vs progressiv levering | Ejers beslutning | Lille |

---

## 6. Regressionsmatrix — negative tests (udvalgte)

| # | Negativt scenarie | Forventet |
|---|---|---|
| 1 | Stale revision (`expected_base_revision` forkert) | `RevisionKonflikt`, ingen overskrivning |
| 2 | Forkert owner/workspace | Afvist ved læsning og skrivning |
| 3 | Fremmed kilde (`_afvis_fremmed_kilde`) | Afvist |
| 4 | Ukendt `op` | Fail-closed, ingen revision |
| 5 | Cross-run/cross-owner ændring | Afvist |
| 6 | Ændring efter terminal uden ny autoriseret leverance | Afvist |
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

---

## 7. Acceptkriterier (målbare)

1. `delivery_projection` findes og injiceres mellem modelrunder — målt ved at den optræder i prompten (log/events).
2. Revision med `op` afvises fail-closed ved ukendt værdi; `expected_base_revision`-konflikt giver `RevisionKonflikt` (test).
3. ACK: `rendered`/`interactive_ready`/`render_failed`/`unknown` er fire skarpe tilstande; `unknown` ved manglende eller cross-process ACK.
4. Deterministisk succes (ingen fejl) giver **0** ekstra modelrunder — målt.
5. Én bounded korrektion pr. aktivt run — målt.
6. Tid til første substantielle svar måles (baseline vs. awareness).
7. Centralen-flade med de 10 målepunkter, hver med korrekt denominator.
8. Kill-switch slukker alt nyt fail-closed (test).
9. Eval: baseline vs awareness vs revisionskontrakt på samme corpus; ingen belønning af flere flader.
10. Ingen hemmeligheder eller rå private payloads i telemetri.

---

## 8. Centralen / Nexus

- Genbrug `central_timeseries` og `flade_server_taeller`/`flade_adoption`/`flade_projektion`.
- Målepunkter: tid til første substantielle svar, runder før/efter svargrænse, antal synteser, append/update/replace/remove, render-/valideringsfejl, korrektion succes/fallback, ACK ukendt, revisionsdrift, reconnect-konvergens, tid til terminal, ekstra modelrunder/tokens/latens, verificeret leverancekvalitet.
- Nexus: read-only evidens; ingen hemmeligheder.

---

## 9. Rollback / feature-flag

- Alt nyt bag `flade_ui_kill_switch.py` (master, fail-closed).
- Nye flag: `flade_revision_ops_v1`, `flade_delivery_projection_v1`, `flade_ack_durable_v1`, `flade_client_capability_v1`.
- Rollback: slå flag fra → nuværende stabile adfærd (dagens gate + revision + ACK-pilot) bevares.
- Kill-switch aktiv → alle UI-feature-piloter tvangsslukkes (målt i `parse_value`).

---

## 10. Kritisk self-review (fund og rettelser)

**Fund 1 — «leveranceprojektion» findes ikke.** Jeg søgte efter navnet og fik 0 træf. Det betyder ikke at der intet findes: `active_render_notice` injiceres mellem runder (`visible_runs.py:5716, 6473`). Rettelse: punkt 4 er **DELVIS**, ikke «mangler».

**Fund 2 — revisionslaget er ikke DB-baseret.** Jeg antog først en tabel; målt ligger historikken i state-filen `flade_revisioner` (`flade_revision.py:44`). Rettet i 1.2.

**Fund 3 — ACK-piloten er default-off.** `flade_render_ack_pilot` er ikke målt tændt. Derfor kan «render awareness» ikke kaldes «eksisterende i drift» — kun «findes, pilot».

**Fund 4 — konflikt i hukommelsen.** `dec_3f1756a144a4` («Tegn fladerne i SLUTSVARET, aldrig i arbejdsrunden») modarbejder punkt 2. Det er ikke en kodefejl men en policy-konflikt der kræver ejerens beslutning.

**Fund 5 — 0 rækker i to tabeller.** `flade_action_receipts` og `flade_late_tickets` er tomme. Det kan betyde «ikke brugt» eller «ikke målt» — jeg kan ikke skelne uden længere tidsvindue. Markeret som ikke målt.

**Fund 6 — kun 2 af 6 eksterne specs verificeret.** ChatKit og A2UI er hentet; Responses API, Anthropic, AG-UI og MCP Apps er ikke. De må ikke citeres som verificerede.

---

## 11. Åbne spørgsmål

1. Skal `dec_3f1756a144a4` lempes så flader kan vises i en tidlig substantiel syntese?
2. Skal ACK-piloten tændes før eller efter durable ACK?
3. Skal revisioner fortsat være fulde snapshots, eller skal `op` være en delta-kontrakt?
4. Er `flade_action_receipts` tom fordi stien ikke er i brug, eller fordi ingen har handlet endnu?
