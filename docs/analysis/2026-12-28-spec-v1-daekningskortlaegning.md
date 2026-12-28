# Spec v1 · Centralen og dæmoner → fælles inbox — dækningskortlægning

**Dato:** 28. december 2026
**Status:** read-only måling mod koden. Ingen ændringer af prod, ingen deploy, ingen genstart.
**Kilde til kravene:** Nexus `nxm_fcefee58e06b4bc0ba23` (Spec v1, afsnit 1–6).
**Formål:** trin 1 i spec'ens afsnit 6 — «read-only coverage map and proposed routing matrix».

---

## 1. Hvad der findes i dag (målt)

### Inbox-bindingen

`core/services/inbox_binding.py` — `SOURCE_DOMAINS` har **16 kildetyper**:

| Kildetype | Domæner |
|---|---|
| `ci_svar`, `routine`, `self_wakeup`, `reminder`, `proactive_transfer` | chat, code |
| `nexus`, `side_task`, `agent_result`, `task_continuation` | code, system |
| `recurring`, `agent_completion`, `living_executive` | chat, code, system |
| `message_feedback`, `baggrundsjob_vagt`, `system_job` | system |
| `central` | chat, code, system |

`InboxScope` bærer `owner_id`, `domain`, `session_id`, `workspace`.
`SourceAuthority` bærer `source_kind`, `source_id`, `occurrence_id`, `authority_ref`,
`revision`, `wake_allowed`, `active`, `due_at`, `expires_at`, `lineage`.

### Adaptere (59 filer i `core/` matcher `*inbox*`)

Adaptere med `SOURCE_KIND` og `resolve_authority` (målt ved søgning):
`reminder`, `recurring`, `agent_wake` (= `agent_result`), `task_continuation`,
`side_task`, `nexus`, `agent_completion`, `living_executive`, `message_feedback`,
`baggrundsjob_vagt`, `ci`, `central`, `routine`, `self_wakeup`.

### `central`-adapteren — den nye vej

`core/services/central_inbox_adapter.py` (93 linjer):

- Durable post i `state_store`-nøglen `central-inbox-posts` (JSON, låst med `med_laas`).
- `publish(source_id, text, owner, session_id, importance)` → gemmer scope+text →
  `wake_gateway.anmod_om_vaekning(...)`.
- `resolve_authority(source_id, occurrence_id)` → `SourceAuthority` fra record.
- `wake_gate`, `source_event` (accepted/terminal).
- **Ingen** incident-nøgle, ingen `correlation_id`, ingen retry/outbox, ingen deadline.

### Importance

`core/services/inbox_importance.py` — `LEVELS = (low, normal, high, critical)`,
`normalize_importance`, `is_round_worthy` (≥ high), `prompt_order` (unseen →
importance → created_at). Niveauerne findes; **escalation-regler og cooldown findes ikke**.

### Dæmon-inventar

`core/services/daemon_manager.py` — `_REGISTRY` har **68 dæmoner**, **15** med
`default_enabled: True`. Registry bærer `module`, `reset_var`, `default_cadence_minutes`,
`default_enabled`. `record_daemon_tick()` findes og kaldes fra
`heartbeat_runtime_influence.py`. Kommentar i kilden nævner «25 cadence-producers
(internal_cadence) + 81 heartbeat-tickede» — det tal er ikke efterprøvet her.

### Outbox / retry — findes delvist

- `agent_result_outbox` findes (agent-resultater), med `delivery_status`.
- `failed_delivery` og `dead_letter` optræder i **3 filer** hver (søgt i
  `core/services` + `core/runtime`).
- `retry_after` optræder i **24 filer** — men det er wake-/kontrakt-retry, ikke en
  generel inbox-outbox med backoff+jitter.
- `incident_key` optræder i **0 filer**.

### Lukning med bevis

`core/services/inbox_verified_closure.py` findes: afstemmer historiske projektioner
mod terminal kilde-evidens for `nexus` og `side_task`. Det er ikke en generel
incident-livscyklus.

---

## 2. Huller mod Spec v1 (afsnit 1–5)

| # | Spec-krav | Status | Bevis |
|---|---|---|---|
| 1 | «Send til Jarvis»-flade i Centralen (UI, kvittering, deep link, reply) | **Mangler** | Kun adapterens `publish`-API |
| 2 | Dæmon-inventar: ejer, destination, meningsfuldt output, fejlsignal, kadence, forventet stilhed | **Delvist** | Ejer + destination findes nu på alle 18 levende (`_REGISTRY`, commit `20635cf9b`, eksponeret i `get_all_daemon_states()`). Stadig mangler: meningsfuldt output pr. dæmon, fejlsignal, forventet stilhed |
| 3 | Supervisor-adapter for crash, timeout, manglende tick, stale worker | **Mangler** | Ingen supervisor-adapter i søgningen |
| 4 | Kontrakttyper: `event_id`, `correlation_id`, `incident_key`, `reply_to`, causation | **Mangler** | `incident_key` = 0 filer; `publish` tager kun text/owner/session/importance |
| 5 | Outbox med bounded retry, backoff+jitter, crash-safe replay, failed-delivery-kø | **Delvist** | `agent_result_outbox` + `failed_delivery`/`dead_letter` i 3 filer; ingen generel inbox-outbox |
| 6 | Incident-livscyklus (grouping, first/last occurrence, recovery-verifikation, reopen, snooze) | **Mangler** | Ingen incident-model; `inbox_verified_closure` er nexus/side_task-only |
| 7 | Eskalering: impact, persistens, gentagne fejl, cooldown, hysteresis, notification-budget | **Mangler** | Kun `is_round_worthy` (≥ high) |
| 8 | Operatør-observabilitet: latency, oldest unhandled, retry state, wake decision, trace IDs | **Delvist** | `inbox_view`/`inbox_query` findes; ingen af spec'ens måletal |
| 9 | Contextual actions i indbakken: inspect, reply, ack, snooze, request decision, create/link task, resolve, verify | **Delvist** | `inbox_attention` har investigate/retry/answer/needs_owner; `inbox_decisions` har done/drop |
| 10 | Quarantine af ukendt/ambiguøs ejer | **Delvist** | `resolve_authority` returnerer `None` ved ukendt scope (fail-closed) — ingen operatør-synlig quarantine-kø |
| 11 | Read-only routing-matrix | **Dette dokument, afsnit 3** | — |

---

## 3. Foreslået routing-matrix (udkast)

| Producer | Kildetype i dag | Kan i dag | Skal i fase 1 |
|---|---|---|---|
| Centralen (manuel «Send til Jarvis») | `central` | `publish` → wake_gateway | UI-flade + kvittering + deep link + reply |
| Dæmon-tick (68 i `_REGISTRY`) | ingen | telemetri only | supervisor-adapter for crash/timeout/manglende tick |
| `internal_cadence` (25) | ingen | telemetri only | inventar-række, forventet stilhed |
| Agent-resultat | `agent_result` | outbox + adapter | uændret (bevar nuværende adfærd) |
| Nexus | `nexus` | adapter | uændret |
| Side-opgave | `side_task` | adapter | uændret |
| Rutine / vækning / reminder | `routine`, `self_wakeup`, `reminder` | adapter | uændret |

---

## 4. Foreslået faset plan (afsnit 6)

1. **Fase 0 — dette dokument.** Read-only kortlægning + routing-matrix. ✅
2. **Fase 1 — kontrakt + inventar.** `event_id`, `correlation_id`, `incident_key`,
   `reply_to` i `central`-adapteren; dæmon-inventar som read-only tabel; quarantine-kø.
3. **Fase 2 — supervisor + outbox.** Supervisor-adapter (crash/timeout/manglende tick);
   bounded retry med backoff+jitter; failed-delivery-kø synlig i Centralen.
4. **Fase 3 — incident-livscyklus.** Grouping, first/last occurrence, recovery-verifikation
   (frisk observation, ikke stilhed), reopen, snooze.
5. **Fase 4 — eskalering + observabilitet.** Tærskler pr. producer, cooldown, hysteresis,
   notification-budget; måletal og trace IDs.
6. **Fase 5 — shadow + pilot.** Shadow-sammenligning med nul rigtige wakes; én
   report-producer og én fejlkilde i pilot; separat gated rollout for publish, wake, owner alerts.

---

## 5. Beslutninger — taget 28/12 (Bjørn: «beslutningerne er dine»)

1. **Prioritet:** Contextual Intelligence-mandatet (til 2/1) bevares som primært.
   Spec v1 fase 0–1 er read-only kortlægning + kontraktdesign og kræver hverken
   deploy, produktion, flag eller nye modelkørsler — det rum spærrer mandatet ikke.
   Ingen wiring i drift før 2/1 eller Bjørns ord.
2. **«Send til Jarvis»-flade:** nej i fase 1. `publish`-API'et bruges først
   (findes og er verificeret — 5 poster i nat). Fladen kommer i fase 2+.
3. **Dæmon-inventar:** read-only tabel først (fase 1). Supervisor-adapteren
   kommer i fase 2 — den kan ikke bygges oven på et inventar der ikke findes.
4. **Ejer-grænse:** kun owner (Bjørn) i fase 1. Medlems-workspaces ikke.
   Uafklarede poster routes ikke automatisk — de bliver liggende med deres ejer
   uden gæt. Udvidelse kræver et konkret behov og Bjørns ord (adgangsgrænse).

### Fase 1 — designkrav (GPT's input, taget til efterretning)

- Skelne mellem planlagt, hændelsesdrevet og langvarigt arbejde.
- For hver tjeneste: uafhængig kilde til forventet arbejde, dens friskhed,
  hvornår stilhed er legitim, forfald, sidste reelle fremdrift, bevis fra destinationen.
- Skelne mellem tom kø, manglende måledata og forsinket arbejde.
- Afprøv først i skyggetilstand med morgenbrief og Nexus-indbakke.

---

## 6. Forbehold

- Tallene er målt 28/12-2026 mod koden i `/media/projects/jarvis-v2` (arbejdstræ med
  12 ændrede filer — ikke committet).
- «25 cadence-producers + 81 heartbeat-tickede» er citeret fra en kildekommentar, ikke efterprøvet.
- `retry_after` i 24 filer er ikke ensbetydende med en inbox-outbox; det er målt som
  strengforekomst, ikke som funktion.
