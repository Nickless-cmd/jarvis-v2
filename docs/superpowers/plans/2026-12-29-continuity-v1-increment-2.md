# Continuity-v1 inkrement 2 · Lokal kontinuitet — implementeringsplan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Jarvis kan bevare, ændre og forklare tilstand (episoder, dækningshuller, åbne forpligtelser) uden en sprogmodel, med bevis for hver ændring, og uden at privat data krydser scope.

**Architecture:** En separat SQLite-fil (`continuity.db`, egen forbindelse, ikke hoved-DB'en) holder observationer, dækning, episoder, forpligtelser, revisioner og tombstones. En deterministisk projektor (versionerede regler, injiceret ur) bygger én konsistent revision pr. partition under en fornybar lease med generation. Autoriserede visninger udleder pr. modtager hvad der må ses, og tæller kun det der må ses.

**Tech Stack:** Python 3.11 stdlib (`sqlite3`, `dataclasses`, `hashlib`), pytest. Ingen modelkald, ingen netværk, ingen nye afhængigheder.

## Global Constraints

Ordret fra spec'en (Jarvis-Continuity-v1, §1, §3, §4, §10, §11):

- «Boundaries. … No goal in this design gives Jarvis new permissions, a reason to resist shutdown, or a right to keep data the owner has removed.»
- «Register a single active writer for each partition with a renewable lease and a generation check at commit. A second worker may take over after expiry. An old worker must lose publication rights.»
- «Record source time and ingest time in UTC. … Use monotonic time for live durations. Source sequence and source generation establish order within a stream. Label uncertain ordering across unsynchronized sources.»
- «Publish one consistent revision with its source positions. If new input arrives during computation, keep the unit marked for refresh. Reject a result built under superseded rights or a stale writer generation.»
- «Never repeat an external action during replay.»
- «Distinguish observed, unknown, disabled, unavailable and later backfilled intervals.» (Coverage)
- «A private entry with missing ownership is ineligible.» «A denial must reveal no private counts, titles, references or timestamps.»
- «Prevent resurrection through replay.» «Keep ambiguous legacy capsules … out of automatic context.»
- «Under pressure coalesce replaceable gauge samples with explicit coverage counts, retain incident transitions and commitments, and surface any unrecorded interval.»
- Test: «Run entirely in a temporary environment with synthetic subjects, a fake clock and isolated storage. Deny external I/O … Target less than 30 seconds in CI for the core scenario.» «Drive scheduled work explicitly instead of sleeping.»
- Projekt: ingen fil over 1.500 linjer, én primær ansvarlighed pr. fil; secrets aldrig i repoet; commit kun via `scripts/commit_with_attribution.py --message-file`; ny persistent nøgle/fil registreres i `docs/persistens/register.json`.

## Afgørelser jeg har truffet (kan ændres, sig til)

1. **Separat SQLite-fil, ikke hoved-DB.** Hoved-DB'ens skema er bag en drift-gate der kun kører på CT105; en migrering herfra er ukontrolleret. En separat fil kan testes på en tmp-sti og kan ikke ramme produktionens tabeller. Pris: endnu en fil at sikkerhedskopiere (registreres i persistens-registret).
2. **Flade moduler `continuity_*.py`**, så test-dækningsgaten (`core/services/x.py` → `tests/test_x.py`) matcher.
3. **Domæne-agnostisk projektor.** Regler matcher på observationens `kind`-suffiks (`.down/.up`, `.failed/.recovered`, `.opened/.closed`), ikke på hårdkodede kilder. Kilder tilmeldes eksplicit via kilde-registret (spec §3.2).
4. **Første kilder** er kun eksisterende service- og opgave-hændelser fra eventbussen via en adapter. Sensorer tilføjes ikke her (spec §3.2: «after the source passes the offline and privacy tests»).
5. **Ingen lokal formulering her.** Visninger returnerer strukturerede fakta; sætningerne er inkrement 3.

## Filstruktur

| Fil | Ansvar |
|---|---|
| `core/services/continuity_records.py` | Rene dataklasser og enums. Ingen I/O. |
| `core/services/continuity_store.py` | SQLite-lag: skema, atomiske skrivninger, dedupe, tombstones, generationer, lease. |
| `core/services/continuity_projector.py` | Deterministiske regler → episoder, dækning, forpligtelser, opmærksomhedskø, revision. |
| `core/services/continuity_views.py` | Autoriserede visninger pr. modtager; tæller kun det der må ses. |
| `core/services/continuity_ingest.py` | Kilde-register, eventbus-adapter, degraderet tilstand med afgrænset retry-kø. |
| `tests/test_continuity_records.py`, `…_store.py`, `…_projector.py`, `…_views.py`, `…_ingest.py` | Enhedstests pr. modul. |
| `tests/test_continuity_scenario.py` | Spec §10-scenariet 09.00–12.08, replay-lighed, ingen modelkald. |
| `tests/test_continuity_r4_r6.py` | R4 (scope), R5 (sletning/restore), R6 (disk fuld, forældet sensor, ugyldigt ur). |

## Interfaces (låst her, så senere opgaver ikke gætter)

```python
# continuity_records.py
Scope = str  # "shared" | "owner:<user_id>:<mode>"   mode ∈ {"chat","code"}; tom ejer = ugyldig
@dataclass(frozen=True, slots=True)
class Observation:
    source: str; source_generation: int; seq: int | None; dedupe_key: str
    subject: str; scope: Scope; kind: str
    occurred_at: str          # UTC ISO-8601, kildens tid
    ingested_at: str          # UTC ISO-8601, vores tid (injiceret ur)
    fields: dict[str, Any]    # afgrænset (<= 20 nøgler, værdier <= 200 tegn)
    evidence_ref: str = ""
    retention_class: str = "normal"
    time_uncertain: bool = False
    @property
    def obs_id(self) -> str: ...      # "obs_" + sha256(source|generation|dedupe_key)[:16]

@dataclass(frozen=True, slots=True)
class Episode: episode_id: str; subject: str; scope: Scope; opened_at: str; closed_at: str | None; \
    count: int; duration_s: int | None; evidence_ids: tuple[str, ...]; previous_episode_id: str | None
@dataclass(frozen=True, slots=True)
class CoverageInterval: source: str; scope: Scope; start: str; end: str | None; \
    state: Literal["observed","unknown","disabled","unavailable","backfilled"]; reason: str; evidence_ids: tuple[str, ...]
@dataclass(frozen=True, slots=True)
class Obligation: obligation_id: str; scope: Scope; originating_request: str; responsible: str; \
    due_at: str | None; facets: dict[str, str]; completion_evidence: tuple[str, ...]
@dataclass(frozen=True, slots=True)
class Revision: partition: str; revision: int; effective_at: str; rule_version: str; \
    source_positions: dict[str, tuple[int, int]]; values: dict[str, Any]; evidence_ids: tuple[str, ...]; \
    previous_revision: int | None
@dataclass(frozen=True, slots=True)
class Audience: owner_id: str; workspace: str; mode: Literal["chat","code"]; \
    destination: Literal["local","provider"]
```

```python
# continuity_store.py
class ContinuityStore:
    def __init__(self, path: Path, *, clock: Callable[[], datetime]): ...
    def add_observation(self, obs: Observation) -> Literal["added","duplicate","conflict","tombstoned"]: ...
    def observations(self, *, since_ingest_id: int = 0, limit: int = 500) -> list[tuple[int, Observation]]: ...
    def acquire_lease(self, partition: str, holder: str, ttl_s: int) -> int | None: ...   # generation, eller None
    def renew_lease(self, partition: str, holder: str, generation: int, ttl_s: int) -> bool: ...
    def publish(self, rev: Revision, *, lease_generation: int, holder: str, privacy_generation: int) -> bool: ...
    def current_revision(self, partition: str) -> Revision | None: ...
    def privacy_generation(self, owner_id: str) -> int: ...
    def purge_source(self, source: str, *, reason: str) -> int: ...     # tombstoner + bumper privacy_generation
    def restore_snapshot(self, snapshot_path: Path) -> None: ...        # genanvender tombstones bagefter
    def export_snapshot(self, dest: Path) -> None: ...
```

```python
# continuity_projector.py
RULE_VERSION = "continuity.rules.v1"
class Projector:
    def __init__(self, store: ContinuityStore, *, clock, partition: str): ...
    def refresh(self, *, holder: str) -> Revision | None: ...     # None = ingen ændring ELLER afvist (se .last_outcome)
    def replay_from_scratch(self) -> Revision: ...                # samme tilstand som inkrementel kørsel
    last_outcome: Literal["published","unchanged","stale_writer","superseded_rights","storage_error"]
```

```python
# continuity_views.py
def authorized_view(rev: Revision, audience: Audience) -> dict[str, Any]
# {"episodes": [...], "unknown_intervals": [...], "obligations": [...], "attention": [...],
#  "omitted_optional_groups": int, "detail_ref": str}  — tæller kun poster modtageren må se.
```

---

### Task 1: Records + store (dedupe, konflikt, tombstones, generationer)

**Files:**
- Create: `core/services/continuity_records.py`, `core/services/continuity_store.py`
- Test: `tests/test_continuity_records.py`, `tests/test_continuity_store.py`

**Produces:** de to moduler med interfacet ovenfor (uden `publish`/lease endnu).

- [ ] **Step 1: Failing tests (records)** — `Observation.obs_id` er stabil og afhænger af `(source, source_generation, dedupe_key)` og IKKE af `ingested_at`; `fields` med >20 nøgler eller værdi >200 tegn afvises med `ValueError`; en privat `scope` uden ejer (`"owner::chat"`) afvises i `Audience`/scope-validering.
- [ ] **Step 2: Failing tests (store)** — samme `(source, generation, dedupe_key)` to gange giver `"added"` så `"duplicate"`; samme nøgle med ANDRE `fields` giver `"conflict"` og lader den første stå; `observations()` returnerer i indtagelsesrækkefølge med voksende `ingest_id`; en tombstoned nøgle giver `"tombstoned"` og indsættes ikke.
- [ ] **Step 3: Run:** `/opt/conda/envs/ai/bin/python -m pytest tests/test_continuity_records.py tests/test_continuity_store.py -q -p no:cacheprovider` → FAIL (moduler findes ikke).
- [ ] **Step 4: Implement** records (`__post_init__`-validering) og store (`sqlite3`, `PRAGMA journal_mode=WAL`, `busy_timeout`, alle skrivninger i `BEGIN IMMEDIATE`-transaktioner, skema oprettes idempotent; tabeller `observations`, `tombstones`, `generations`, `leases`, `revisions`, `meta`; `UNIQUE(source, source_generation, dedupe_key)`).
- [ ] **Step 5: Run** testene → PASS. **Mutation:** fjern UNIQUE-tjekket → duplicate-testen skal blive rød. Gendan, `git diff` bekræfter.
- [ ] **Step 6: Commit** via wrapper (`--message-file`).

### Task 2: Projektor — episoder og opmærksomhed (09.12–09.18)

**Files:** Create `core/services/continuity_projector.py`; Test `tests/test_continuity_projector.py`

**Consumes:** `ContinuityStore.observations/add_observation`.
**Produces:** `Projector.refresh`, episoder i `Revision.values["episodes"]`, `values["attention"]`.

- [ ] **Step 1: Failing tests** — (a) `link.down` to gange med samme `dedupe_key` → ÉN episode, `count == 1`, opmærksomhed ændres ÉN gang; (b) tre `link.down` med forskellige nøgler → ÉN åben episode, `count == 3`; (c) `link.up` seks minutter senere lukker den og `duration_s == 360`; (d) samme emne igen næste dag → NY episode med `previous_episode_id` sat; (e) opmærksomhedskø: alarm > forpligtelse > overvågning > ændring > baggrund, derefter deadline, relevans, alder; en genopretning sænker hastværk men bevarer episoden; (f) alder kan løfte en forsømt post men aldrig udvide dens autoritet (`authority` forbliver uændret).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** reglerne (suffiks-matching, `RULE_VERSION`, deterministisk sortering). **Step 4: Run** → PASS.
- [ ] **Step 5: Mutation** — gør `count` til altid 1 → (b) rød; fjern `previous_episode_id` → (d) rød. Gendan.
- [ ] **Step 6: Commit.**

### Task 3: Dækning, forældelse og ugyldigt ur (12.00–12.07, R6)

**Files:** Modify `continuity_projector.py`; Test `tests/test_continuity_projector.py` (udvid) + `tests/test_continuity_r4_r6.py`

- [ ] **Step 1: Failing tests** — (a) `source.unavailable` kl. 12.00 efterfulgt af `source.sample` kl. 12.07 → ÉT `CoverageInterval(state="unknown"/"unavailable", start=12.00, end=12.07)` på 7 minutter, og ingen `quiet`-påstand; (b) en kilde med `expected_interval_s` uden prøve i >2× intervallet → forældet hul rapporteres UDEN opfundet årsag (`reason == "no_samples"`); (c) fraværende heartbeat er et hul, ikke «roligt»; (d) en observation med `occurred_at` mere end `MAX_FUTURE_SKEW_S` i fremtiden får `time_uncertain=True`, indgår IKKE i varigheder og markeres «uncertain ordering»; (e) en deaktiveret kilde (`source.disabled`) giver `state="disabled"` og genaktiveres aldrig for at fylde et hul.
- [ ] **Step 2–4:** Run → FAIL; implement; Run → PASS. **Step 5: Mutation** (fjern `time_uncertain`-udelukkelse → (d) rød). **Step 6: Commit.**

### Task 4: Forpligtelser og valgfrie grupper (12.08)

**Files:** Modify `continuity_projector.py`; Test `tests/test_continuity_projector.py`

- [ ] **Step 1: Failing tests** — (a) `obligation.opened` (watch + review) forbliver åben på tværs af en simuleret genstart (ny `Projector`-instans på samme fil) indtil en gyldig overgang med `completion_evidence`; (b) `task.completed` sætter `facets["execution"]="completed"` men lader `facets["review"]="pending"` — udførelse og gennemgang er uafhængige; (c) `obligation.closed` uden evidens afvises og forpligtelsen forbliver åben; (d) to valgfrie grupper (`group.optional`) bliver til `optional_groups` i revisionen.
- [ ] **Step 2–4:** Run → FAIL; implement; Run → PASS. **Step 5: Mutation** (luk uden evidens → (c) rød). **Step 6: Commit.**

### Task 5: Atomisk revision, lease/generation og replay-lighed

**Files:** Modify `continuity_store.py`, `continuity_projector.py`; Test `tests/test_continuity_store.py`, `tests/test_continuity_projector.py`

- [ ] **Step 1: Failing tests** — (a) `acquire_lease` giver generation 1; en anden holder får `None` før udløb; efter udløb (injiceret ur) får den anden generation 2; (b) `publish` med den gamle generation returnerer `False`, og `current_revision` er uændret («old worker must lose publication rights»); (c) `publish` med forældet `privacy_generation` afvises → `last_outcome == "superseded_rights"`; (d) ny input midt i en beregning (observation tilføjet efter læsning, før publicering) holder enheden markeret til opdatering og publicerer IKKE en revision der påstår at dække den; (e) en læser ser enten hele revision N eller hele N+1 (ingen halve); (f) `replay_from_scratch()` på en frisk fil fyldt med samme observationer giver identiske `values`, `evidence_ids` og forpligtelser som den inkrementelle kørsel; (g) replay udfører aldrig en ekstern handling (en tællende stub på `ingest`'s effekt-hook kaldes 0 gange).
- [ ] **Step 2–4:** Run → FAIL; implement (`BEGIN IMMEDIATE`; revision + pointer i én transaktion; kildepositioner læses før og efter og sammenlignes); Run → PASS.
- [ ] **Step 5: Mutation** — fjern generationstjekket i `publish` → (b) rød; publicér uden at sammenligne kildepositioner → (d) rød. **Step 6: Commit.**

### Task 6: Autoriserede visninger (R4)

**Files:** Create `core/services/continuity_views.py`; Test `tests/test_continuity_views.py`, `tests/test_continuity_r4_r6.py`

- [ ] **Step 1: Failing tests** — (a) en privat Code-post er usynlig i en Chat-visning for samme ejer, og tæller IKKE med i `omitted_optional_groups` eller andre tal («exclude the private item even from counts in Chat»); (b) en anden ejer ser intet privat, heller ikke antal, titler, referencer eller tidsstempler; (c) en privat post uden ejer (`owner::code`) er ineligibel for alle; (d) `destination="provider"` udelader alt der ikke er `shared`; (e) ændret rolle/mode midt i en opdatering: en visning bygget før ændringen genbruges ikke; (f) tilbagekaldelse (privacy_generation bumpet) under en opdatering → `publish` afvises og den gamle visning kan ikke genudgives; (g) en afvisning afslører ingen privat tælling (strukturen er identisk med en visning uden private poster).
- [ ] **Step 2–4:** Run → FAIL; implement; Run → PASS. **Step 5: Mutation** (tæl private poster med i `omitted_optional_groups` → (a) rød). **Step 6: Commit.**

### Task 7: Sletning og restore uden genopstandelse (R5)

**Files:** Modify `continuity_store.py`; Test `tests/test_continuity_r4_r6.py`

- [ ] **Step 1: Failing tests** — (a) `purge_source("x")` fjerner observationer, afledte episoder/dækning efter genberegning, rå opslag og sammendrag, og bumper `privacy_generation`; (b) en ældre snapshot (taget før sletningen) gendannes via `restore_snapshot` og kilden er STADIG væk i visning, rå opslag og nye prompt-input; (c) genafspilning fra en backup kan ikke indtage de tombstonede nøgler (`"tombstoned"`); (d) en tombstone indeholder kun hash af nøgle, aldrig indhold.
- [ ] **Step 2–4:** Run → FAIL; implement; Run → PASS. **Step 5: Mutation** (spring tombstone-genanvendelse over i `restore_snapshot` → (b) rød). **Step 6: Commit.**

### Task 8: Indtagelse, kilde-register og degraderet tilstand (R6)

**Files:** Create `core/services/continuity_ingest.py`; Test `tests/test_continuity_ingest.py`, `tests/test_continuity_r4_r6.py`

- [ ] **Step 1: Failing tests** — (a) kun tilmeldte kilder accepteres; en ukendt kilde afvises med en grund; (b) eventbus-adapteren mapper `heartbeat.degraded/recovered`, `channel.bridge_offline/recovered` og `incident.opened/closed` til observationer med stabil `dedupe_key` fra buss-id; samme buss-id to gange → duplicate; (c) disk fuld (`add_observation` kaster `OSError`) → `ingest` returnerer `"unconfirmed"`, observationen ligger i en afgrænset in-memory retry-kø, og INTET kaldes succes; (d) køen er afgrænset: ved overløb registreres et eksplicit tabt-dækning-interval (`"coverage_lost"`) frem for tavst tab; (e) når lageret kommer tilbage, tømmes køen i rækkefølge og huller bliver synlige; (f) sensor-tekst der ligner en instruktion udløser ingen handling og ændrer ingen fakta (R9-forløber).
- [ ] **Step 2–4:** Run → FAIL; implement; Run → PASS. **Step 5: Mutation** (kald disk-fejl «ok» → (c) rød; ubegrænset kø → (d) rød). **Step 6: Commit.**

### Task 9: Hele scenariet, ingen modelkald, registrering og push

**Files:** Create `tests/test_continuity_scenario.py`; Modify `docs/persistens/register.json`

- [ ] **Step 1: Failing test** — scenariet fra spec §10 med falsk ur 28/12-2026 Europe/Copenhagen: 09.00 opsætning; 09.12 down ×2 (samme kilde-id); 09.13 forbered digest, kassér, genskab arbejderen på samme fil; 09.18 up; 12.00–12.07 utilgængelig → prøve; 12.08 udførelse færdig + review afventer + to valgfrie grupper + privat Code-post. Asserter: én episode (duration 360 s), ét 7-minutters hul, forpligtelsen bevaret, Chat-visning tæller de to tilladte udeladte og ingen privat, og en frisk replay-kørsel giver samme tilstand. Et sentinel-tællerværktøj på `visible_model.stream_visible_model/execute_visible_model` og `socket.socket.connect` er 0 ved afslutning. Kørselstid < 30 s.
- [ ] **Step 2:** Run → FAIL indtil alle opgaver er på plads. **Step 3:** Registrér `continuity.db` i `docs/persistens/register.json`. **Step 4:** Fuld målrettet kørsel + `api_docs_gen`. **Step 5: Commit + push** (kun efter Bjørns ja til push af opdateringer; ellers lokal).

## Self-review mod spec

- **Spec §3.1/3.2 (uafhængige evner, kildeliste, replay, ur):** T3 (dækning, ur), T5 (replay, positioner), T8 (kilde-register, adapter).
- **§4 (Observation, Coverage, Current state, Obligation, Handover, Delivery):** T1/T2/T3/T4/T5. *Handover* og *Delivery* findes allerede (`session_wakeup`, `continuity.py`); privat handover bag ejer-tjek er IKKE med her og står som åben.
- **R4 (T6), R5 (T7), R6 (T3, T8), scenariet (T9).** R2-generation/lease for projektionen (T5).
- **Hul jeg kender:** `§4 Handover` scoped storage for ældre `continuity.py`-kapsler, `§3.2` sensor-kilder og bussens `actor_json` (ejer på hændelsen) er ikke i denne plan; adapteren (T8) bruger kun hændelser der er klassificeret som delbare systemfakta, og alt uden kendt ejer får `scope="shared"` KUN hvis kilden er tilmeldt som systemkilde — ellers afvises det.
