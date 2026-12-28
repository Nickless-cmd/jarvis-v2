# Dæmon-inventar — read-only kortlægning (Spec v1, fase 1)

**Dato:** 28. december 2026
**Status:** read-only måling mod koden og den levende state-fil. Ingen ændringer af prod, ingen deploy, ingen genstart.
**Formål:** fase 1 i Spec v1 — «read-only daemon inventory». Hvad findes, hvad kan måles, og hvad mangler for at en supervisor-adapter kan bygges.

---

## 1. Registret (målt)

`core/services/daemon_manager.py` → `_REGISTRY`:

| Mål | Tal |
|---|---|
| Dæmoner i registret | **67** |
| Pensionerede (`retired` sat) | **49** |
| Levende (ikke retired) | **18** |
| `default_enabled: True` | **15** |
| Felter pr. dæmon | `module`, `reset_var`, `reset_value`, `default_cadence_minutes`, `default_enabled`, `description`, `retired` |

**Det afgørende hul:** registret bærer **ingen** ejer, intet destination, intet forventet output og intet fejlsignal. Det er en køreplan, ikke et inventar.

## 2. Den levende state (målt)

`~/.jarvis-v2/shared/runtime/DAEMON_STATE.json` → **18 nøgler**, præcis de 18 levende dæmoner. Nul state-nøgler uden for registret, nul levende dæmoner uden state.

Felter pr. nøgle: `last_run_at`, `last_result_summary`. Det er **to** felter — ingen fejltæller, ingen sidste-fejl, ingen forventet-næste-kørsel.

| Dæmon | Kadence (min) | Enabled | Sidste kørsel | Summary-længde |
|---|---|---|---|---|
| `cluster_infra` | 2 | ja | 09:06:19 | 400 |
| `cluster_innervoice` | 2 | ja | 09:06:50 | 242 |
| `cluster_memory` | 2 | ja | 09:06:14 | 306 |
| `cluster_projects` | 2 | ja | 09:06:14 | 230 |
| `cluster_somatic` | 3 | ja | 09:06:39 | 175 |
| `cluster_affect` | 4 | ja | 09:03:19 | 225 |
| `cluster_cognition` | 5 | ja | 09:03:20 | 337 |
| `cluster_aesthetic` | 5 | ja | 09:03:20 | 241 |
| `cluster_relation` | 10 | ja | 09:03:20 | 349 |
| `cluster_narrative` | 1440 | ja | 09:03:19 | 241 |
| `decision_review` | 360 | ja | 08:50:16 | 99 |
| `ambient_sound` | 360 | ja | 09:03:20 | 34 |
| `peak_varsel` | 5 | ja | 09:05:05 | 73 |
| `provider_self_heal` | 60 | ja | 09:05:05 | 16 |
| `user_hensyn` | 60 | ja | 09:03:19 | **0** |
| `event_trigger_shadow` | 3 | null | 09:05:05 | 64 |
| `agentring_wake` | 1 | **nej** | — | 0 |
| `provider_autodiscovery` | 1440 | **nej** | — | 0 |

## 3. Tre dæmoner med tom summary — hvad betyder det

| Dæmon | Enabled | State | Forklaring (målt i koden) |
|---|---|---|---|
| `agentring_wake` | nej | ingen | `tick_agentring_wake()` findes i `core/services/agentring_wake.py:268`, men er ikke heartbeat-kaldt → ingen state |
| `provider_autodiscovery` | nej | ingen | `tick_provider_autodiscovery_daemon()` findes (`provider_autodiscovery.py:80`), default OFF med vilje (kommentar: «MANUEL … Default OFF; owner tænder») |
| `user_hensyn` | ja | **har** state | Kaldes fra `heartbeat_runtime_influence.py:537-545` og `record_daemon_tick` kaldes — men summary er tom. Det er en **målefejl i summary**, ikke en død dæmon |

## 4. Supervisoren findes halvt

`core/services/daemon_health.py` (målt, 60 linjer):

- `note_error(daemon, error, **data)` → `central().observe(cluster=system, nerve=daemon_health, ok=False)`
- `note_tick(daemon, ok=True, **data)` → samme nerve, ok=True
- `daemon_health_summary(window=1000)` → læser `central_trace.sink().recent()` og tæller fejl pr. dæmon

**Det er den halve supervisor.** Den kan modtage fejl og tælle dem — men:

1. **Den kaldes ikke.** `note_error`/`note_tick` er ikke kaldt fra `heartbeat_runtime_influence.py` eller `daemon_manager.record_daemon_tick`. Fejl i en dæmon når altså aldrig `daemon_health`-nerven.
2. **Den har ingen forventning.** Ingen kadence-sammenligning, ingen «stille for længe», ingen forfald. `daemon_health_summary` tæller kun hvad der *blev* rapporteret.
3. **Den har ingen ejer.** Ingen destination at eskalere til.

## 5. Hvad der mangler for en supervisor-adapter (Spec v1-krav)

| Krav | Status | Bevis |
|---|---|---|
| Ejer pr. dæmon | **Mangler** | `_REGISTRY` har intet ejer-felt |
| Destination / meningsfuldt output | **Mangler** | kun `last_result_summary` (fri tekst, 0–400 tegn) |
| Fejlsignal | **Delvist** | `daemon_health.note_error` findes, men kaldes ikke |
| Kadence | **Findes** | `default_cadence_minutes` |
| Forventet stilhed | **Mangler** | ingen — `cluster_narrative` (1440 min) og `ambient_sound` (360) er legit stille i timer |
| Forfald / stale-detektion | **Mangler** | ingen sammenligning af `last_run_at` mod kadence |
| Sidste reelle fremdrift | **Delvist** | `last_run_at` findes; «fremdrift» findes ikke |
| Bevis fra destinationen | **Mangler** | ingen |

## 6. Fase 1-anbefaling (read-only, ingen wiring)

1. **Berig registret** med `owner`, `destination`, `expected_silence_minutes` — som *data*, ikke adfærd. Det er den ene ændring der gør resten muligt.
2. **Kald `daemon_health.note_error`** fra `record_daemon_tick` når et tick fejler — én linje, ingen ny mekanisme.
3. **Byg stale-detektionen** som en read-only funktion: `last_run_at + cadence < now` → kandidat. Ingen eskalering endnu.
4. **Afprøv i skyggetilstand** (jf. GPT's input): kun observe, ingen vækning, ingen post i indbakken.

**Ikke i fase 1:** «Send til Jarvis»-flade, incident-livscyklus, eskalering, outbox med backoff.
