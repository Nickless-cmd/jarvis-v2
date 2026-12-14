# Brugerrutiner og wakeups: audit og design

**Dato:** 2026-12-04

**Status:** Audit og design; ingen implementering

**Afgrænsning:** Kun brugeroprettede rutiner, tidsindstillede brugeropgaver og brugerbundne wakeups. Jarvis' heartbeat, dreams, council, interne cadence, Centralen, routing, prompt/adfærd og Chat/Code Mode-præsentation ændres ikke.

**Evidensgrænse:** Assignment-runtime tillod kun læsning inden for worktree. Det fulde `prompt`-felt i den eksterne runtime-state `~/.jarvis-v2/state/side_tasks.json` kunne derfor ikke læses i denne audit. Dokumentet bygger på task-briefen i assignmenten og den verificerede repository-kode. Før implementering skal designet sammenholdes med hele mandatet for `side-69b23670dc`; uoverensstemmelser skal stoppe implementeringen, ikke udfyldes med gæt.

## Konklusion

Repositoryet har allerede de rigtige byggesten, men ikke én entydig kontrakt. `scheduled_tasks`, `recurring_tasks`, `side_tasks.not_before`, `self_wakeups`, `inbox_items` og den nyere Routine-motor fordeler trigger, udførelsessted, aktivering, opmærksomhed og levering over flere lag. Flere legacy-stier gemmer desuden flere af dimensionerne i samme række eller samme policy-objekt.

Den anbefalede retning er at gøre den eksisterende Routine-motor til den eneste definition og occurrence-ledger for **brugerrelaterede** rutiner, med præcis to eksplicitte execution contexts:

- `workspace`: kør isoleret i brugerens workspace; væk aldrig en chatsession.
- `in_session`: kør kun i en ved occurrence-tidspunktet positivt verificeret, eksisterende ejersession.

En occurrence må aldrig skifte context for at komme videre. Ukendt ejer, manglende mandat, slettet/ugyldig session, ukendt presence eller en optaget session giver en persisteret og synlig ventetilstand. Især skal den nuværende `adaptive`-adfærd, der falder fra session til background, ikke migreres automatisk.

## Mål, ikke-mål og sikkerhedsinvariant

### Mål

1. Én brugerdefinition kan beskrive tid/recurrence/event/manuel trigger uden samtidig at bestemme aktivering eller levering.
2. Execution context vælges eksplicit og ændres ikke af runtime-heuristik.
3. Wakeup betyder kun aktivering af en allerede autoriseret `in_session` occurrence; det er ikke trigger, prioritet eller levering.
4. Importance/attention bestemmer synlighed og eventuel læsepligt, aldrig hvor arbejdet kører.
5. Delivery sender resultat eller en pointer efter udførelse; delivery må aldrig starte eller genstarte arbejde.
6. Migration kan bevises række for række og kan rulles tilbage per kilde.

### Ikke-mål

- Ingen flytning eller ændring af `system_owner`-rutiner eller producenterne `heartbeat`, `heartbeat_runtime`, `dream`, `council` og `wakeup` (`core/services/routine_trigger_adapters.py:16-18`).
- Ingen ændring af autonome side-opgavers dispatcher, heartbeat, Centralen, kanalrouting eller model-/promptpolitik.
- Ingen sammensmeltning af brugerens rutiner med Jarvis' egne initiativer.
- Ingen implementering i dette dokument.

### Sikkerhedsinvariant

> En occurrence må kun køre med den ejer, det mandat, det workspace og den execution context, som definitionen og occurrence-snapshottet beviser. Manglende bevis skaber en synlig ventetilstand; runtime må ikke gætte eller vælge en anden session/context.

## De fem dimensioner

| Dimension | Spørgsmål | Foreslået autoritativ værdi | Må ikke afgøre |
|---|---|---|---|
| Trigger | Hvornår bliver en occurrence `ready`? | `trigger_kind` + `trigger_config` og en unik occurrence key | Session, attention, delivery |
| Execution context | Hvor udføres arbejdet? | `workspace` eller `in_session` på definitionen og kopieret til occurrence-snapshot | Trigger eller leveringskanal |
| Wakeup/aktivering | Må en klar `in_session` occurrence aktivere en session nu? | Occurrence-tilstand + verificeret sessionbinding + presence-gate | Importance eller resultatlevering |
| Importance/attention | Hvor hurtigt og hvor tydeligt skal mennesket se tilstanden/resultatet? | `importance` + separat `attention_policy` | Execution context eller run-start |
| Delivery | Hvor og hvordan formidles resultatet efter terminal udførelse? | `delivery_policy` + outbox-række | Trigger, wakeup eller re-execution |

## Audit: lagre og mekanismer i dag

### Databaser og state-filer

| Mekanisme | Autoritativ lagring | Nøglefelter og evidens |
|---|---|---|
| Engangsplaner | SQLite `scheduled_tasks` | DDL i `core/runtime/db_scheduled_tasks.py:22-53`; `run_at`, `scheduled_for_user_id`, `initiated_by` og `session_id` ligger sammen med status og instruktion (`:25-40`). |
| Gentagne planer | SQLite `recurring_tasks` | DDL i `core/services/recurring_tasks.py:38-57`; senere kolonner `channel`, `weekdays`, `session_id`, `inbox_on_complete`, `verified_owner_user_id`, `execution_mode`, `weekday_times` tilføjes i `:60-137`. |
| Side-opgaver | JSON-state `side_tasks` (ikke DB-tabel) | `flag()` persisterer prompt, ejer, origin-session, autonomy, budget og eventuelt `not_before` i `core/services/side_tasks.py:468-606`. |
| `not_before` | Felt på samme `side_tasks`-record | `not_before` er sandheden, mens wakeup kun er påmindelsesmekanismen (`core/services/side_tasks.py:144-161`); fejeren rydder det ved forfald (`:1865-1898`). |
| Self-wakeups | JSON-state `self_wakeups` (ikke DB-tabel) | `_STATE_KEY` og livscyklus i `core/services/self_wakeup.py:55-60,141-158`; recorden samler tidspunkt, prompt, channel, session, bruger/workspace og task-lineage i `:161-219`. |
| Session-wakeup digest | JSON-state `session_wakeup_marks` + eventbus | `core/services/session_wakeup.py:20-45,64-105`. Dette er en per-session event-cursor og prompt-digest, ikke en scheduler eller run-aktivator (`wakeup_digest`, `:106-176`). |
| Wakeup-/attention-kø | SQLite `inbox_items` | DDL i `core/runtime/db_inbox.py:78-122`; senere kolonner blander `session_id`, `importance`, `task_id`, `permission_session`, `origin` og run-budget i samme post (`:143-209`). |
| Førsteklasses rutiner | SQLite `routines`, `routine_versions`, `routine_runs`, `routine_tool_effects`, `routine_run_events`, `routine_deliveries`, `routine_legacy_links`, `routine_migration_quarantine`, `routine_inbox_preferences`, `routine_tombstones` | Samlet DDL i `core/runtime/db_routines.py:45-202`; session/run-binding tilføjes på `routine_runs` i `:204-228`. |

### Kørende mekanismer

#### `scheduled_tasks`

- Polleren finder due-rækker og kører legacy delivery/start i `core/services/scheduled_tasks.py:280-505`.
- Samme fire-path sender notification/nudge, markerer DB-rækken fired, opretter inbox-spor, skubber initiative og anmoder wake-gatewayen om et autonomt run (`:280-505`). Trigger, delivery, attention og aktivering er derfor i samme kontrolflow.
- Poller-loopet driver samtidig inbox-waker, Nexus-rutine og autonom side-task-dispatch (`core/services/scheduled_tasks.py:510-567`). `scheduled_tasks` er dermed også en generel daemon-ticker, ikke kun en scheduled-task executor.

#### `recurring_tasks`

- Rækken indeholder trigger (`interval_minutes`, `next_fire_at`, `weekdays`, `weekday_times`), execution (`execution_mode`, `session_id`) og delivery (`channel`, `inbox_on_complete`) i samme tabel (`core/services/recurring_tasks.py:38-137`).
- `fire_session_id()` resolver dynamisk en owner-app-session for session-mode og falder ellers til tom/background (`core/services/recurring_tasks.py:451-499`).
- `_fire_due()` beregner recurrence, vælger owner-kontekst, vælger execution path, sender wakeup-signalet og avancerer næste forekomst i samme loop (`core/services/recurring_tasks.py:1031-1135`).

#### `side_tasks.not_before`

- `flag()` og `snooze()` gemmer `not_before` og booker en aktiveringspost efter state-write (`core/services/side_tasks.py:584-603,609-681`).
- `_book_vaekning()` kobler timeren direkte til `wake_gateway` og bærer task/session videre (`core/services/side_tasks.py:255-303`). Gateway-fejl giver bevidst ingen self-wakeup fallback (`:304-321`).
- Side-taskens egentlige autonome start styres separat af `autonomy_mode`, mandatgate og idle dispatcher. Almindelige records har `autonomy_mode="none"` (`core/services/side_tasks.py:500-506,561-577`; claim-gate `:746-781`). `not_before` er derfor ikke i sig selv et mandat til execution.

#### Self-wakeups

- `schedule_self_wakeup()` opretter én state-record, der både beskriver trigger (`fire_at`), delivery channel, sessiontarget, identitet/workspace og task-lineage (`core/services/self_wakeup.py:161-219`).
- `dispatch_due_wakeups()` laver først nudge/notification og sender derefter instruktionen til wake-gatewayen (`core/services/wakeup_dispatcher.py:337-403,419-481`). Feltet `dispatched` betyder afleveret til inbox, ikke startet run (`:473-477`).
- Target-resolveren kan køre med `allow_guess=False`; uden adresse returnerer den `None`, og auto-siloer afvises (`core/services/wakeup_dispatcher.py:241-302`). Det er den rigtige fail-closed retning for bruger-wakeups.

#### Inbox som eneste faktiske session-waker

- `wake_gateway.anmod_om_vaekning()` skriver/deduper en `inbox_items`-post og starter aldrig selv et run (`core/services/wake_gateway.py:1-31,134-270`).
- `inbox_idle_waker._maal_session()` bruger postens eksplicitte adresse og `allow_guess=False`; ingen adresse betyder vent (`core/services/inbox_idle_waker.py:350-408`).
- `vaek_paa_aabne_poster()` afviser adresseløse/forbudte/aktive mål og skriver først claim umiddelbart før start (`core/services/inbox_idle_waker.py:725-925`).
- Efter fem minutters venten i en aktiv session kan posten gøres `kraever_handling`/high og dermed blande wakeup med attention/gating (`core/services/inbox_idle_waker.py:828-882`).

#### Session-wakeups

`core/services/session_wakeup.py` bør ikke migreres som en rutine. Den gemmer kun "sidst sete event-id" per session og bygger et kort event-resumé ved næste synlige tur. Den aktiverer ikke en session, har ingen occurrence og leverer ikke et rutineresultat. Navnet ligner wakeup-domænet, men semantikken er continuity/attention.

#### Eksisterende Routine-motor

- Definition og occurrence er allerede adskilt i `routines`/`routine_versions` og `routine_runs` (`core/runtime/db_routines.py:50-118`).
- Trigger-scheduler opretter idempotente occurrences og undgår legacy-linkede definitioner, så legacy og ny scheduler ikke begge fyrer (`core/services/routine_scheduler.py:127-178`).
- Delivery har egen outbox og må ikke skabe nye runs (`core/services/routine_delivery.py:142-217`).
- Inbox-projektion læser importance/blocks fra klassifikation og bruger brugerens event-policy (`core/services/routine_inbox.py:55-96`).
- Migration har dry-run watermark, signatur, quarantine og per-source legacy-links (`core/services/routine_migration.py:382-601`; tabeller i `core/runtime/db_routines.py:162-186`).

Det er derfor denne motor, ikke inboxen eller en ny scheduler, der bør være target.

## Hvor dimensionerne er smeltet sammen

| Sted | Sammenblanding | Konsekvens |
|---|---|---|
| `core/services/scheduled_tasks.py:280-505` | Trigger, notification, DB-terminalisering, inbox, initiative og wakeup/start i én `_dispatch` | Et delivery- eller routingproblem kan ændre om en trigger regnes som fired; retry-semantik er uklar. |
| `core/services/recurring_tasks.py:38-137` | Trigger, execution context og delivery er kolonner på samme legacy-række | Migration kan tabe én dimension uden at SQL-rækken ser ugyldig ud. |
| `core/services/recurring_tasks.py:1031-1135` | Recurrence-beregning, owner-context, wakeup og schedule advance i samme loop | `next_fire_at` kan avanceres uden et beviseligt startet run; kodekommentaren ved `:1124-1128` siger, at legacy-returværdien ikke kan ses af kalderen. |
| `core/services/self_wakeup.py:161-219` | Tid, instruktion, delivery-channel, target-session, identity/workspace og task-lineage i én wakeup-record | En "wakeup" er både plan, transport, authority-context og aktiveringsordre. |
| `core/services/wakeup_dispatcher.py:371-481` | Nudge/notification (delivery) sker før inbox-handoff (activation) | Brugeren kan blive notificeret, selv om occurrence ikke kan aktiveres. |
| `core/services/wake_gateway.py:134-270` + `core/runtime/db_inbox.py:143-209` | Activation request, target, attention, permission-source, origin og run-budget gemmes på samme inbox-post | Inboxen bliver en skjult execution envelope i stedet for ren attention/wakeup-kø. |
| `core/services/inbox_idle_waker.py:828-882` | En optaget session transformerer efter tid activation-wait til attention/gating | Importance er ikke længere definitionens vurdering, men et produkt af wakeup-forsinkelse. |
| `core/services/routine_types.py:108-132` | `execution_mode`, `importance`, handling, blocking, highlighting og cooldown gemmes samlet under `delivery_policy['classification']` | Execution og attention bor i et delivery-objekt, selv om runner, inbox og UI har forskellige ansvar. |
| `core/services/routine_dispatch.py:191-215` | `adaptive` vælger execution context ud fra session/presence | Samme definition kan køre in-session én dag og workspace næste dag; dette bryder krav om eksplicit context og gør side effects svære at forudsige. |

## Design

### 1. Canonical definition

Genbrug `routines` som source of truth, men giv brugerdefinitionen fem uafhængige, validerede dele. Felterne kan først ligge i de allerede krypterede policy/config blobs; før implementering skal deres typed schema fastlåses og versionsnummereres.

```text
RoutineDefinition
  owner_user_id             canonical, required
  mandate_ref               required for mutating/user-delegated work
  trigger_spec              {kind, config, timezone, misfire_policy}
  execution_context         workspace | in_session
  activation_policy         {session_binding, busy_policy, expiry}
  attention_policy          {importance, requires_ack, escalation_after}
  delivery_policy           {surface, channel, notify, retry_policy}
  permission_policy         existing bounded capability/approval policy
```

`created_by` og `access_scope` bevares. Kun `access_scope=user_private` indgår i denne migration. `system_owner` forbliver på nuværende systemvej.

### 2. Trigger og occurrence

Trigger-adaptere producerer kun en occurrence:

```text
(routine_id, routine_version, occurrence_key, triggered_at, trigger_snapshot)
```

- `manual`: unik request-id.
- `time`: absolut tid + timezone/misfire policy.
- `recurrence`: canonical recurrence-spec, inklusive ugedage og klokkeslæt per ugedag.
- `event`: stabil event-id + event-type allowlist.

`UNIQUE(routine_id, idempotency_key)` i `routine_runs` er allerede den rigtige grundmekanisme (`core/runtime/db_routines.py:87-118`). Triggeren må ikke resolve session, sende notification eller vælge importance.

### 3. Execution context

#### `workspace`

- Kører i ownerens verificerede workspace med occurrence-snapshottets permission/mandate.
- Har ingen chat-session som execution target.
- Resultatet skrives til Routine-run og håndteres efterfølgende af delivery/attention.
- En workspace-rutine må gerne levere en pointer til en session eller push, men delivery må ikke gøre runnet til et in-session run.

#### `in_session`

- Definitionen vælger én session-binding policy eksplicit:
  - `origin_session`: kun den verificerede session hvor definitionen blev oprettet.
  - `latest_verified_owner_session`: slå op ved occurrence; ingen match betyder vent.
- Occurrence gemmer det resolvede `session_id` og en owner/session verification stamp før activation claim.
- Findes sessionen ikke længere, tilhører den ikke længere ejeren, er den ekstern/forbudt, eller er presence ukendt/optaget, bliver occurrence ventende. Der må hverken oprettes en ny chat, vælges en anden chat eller faldes tilbage til workspace.

`routine_session.py`'s `routine-{id}` transcript er en resultatoverflade, ikke et execution target, og må ikke bruges som fallback.

### 4. Wakeup/activation state machine

Udvid occurrence-livscyklussen med eksplicitte, synlige wait reasons. Det kan implementeres som nye run-statusser eller som en separat `activation_state` med event-log; en separat state er mest bagudkompatibel med nuværende `RunStatus`.

```text
queued
  -> ready
  -> waiting_owner
  -> waiting_mandate
  -> waiting_session
  -> waiting_presence
  -> activation_claimed
  -> running
  -> terminal
```

Hver waiting-state skal have:

- maskinlæsbar `reason_code`;
- `since`, `last_checked_at`, `next_check_at`;
- den forventede owner/context/session-policy, men ingen privat payload i fælles projektioner;
- en synlig Routine-/Mission Control-projektion;
- ingen automatisk context-ændring.

Inbox-wakeren kan fortsat være den eneste komponent, der føder synlige runs, men dens input skal være en typed occurrence activation request. `inbox_items` er kun projektion/attention; den må ikke være eneste lager for mandate, permission eller run-budget.

### 5. Importance/attention

Flyt `importance`, `requires_ack`, `blocks_mutations`, `highlights` og escalation til `attention_policy`; de må ikke ligge under `delivery_policy.classification`.

- `low`/`normal`: synlig history eller valgfri notification.
- `high`: fremhævet og eventuelt krævet læst efter definitionens policy.
- `critical`: kan kun gate, hvis en eksisterende policy og verificeret owner/mandat udtrykkeligt tillader det.
- En occurrence, der venter på session/presence, må ikke automatisk blive mere vigtig. Runtime kan eskalere **synligheden af ventetilstanden**, men må ikke mutere definitionens importance eller execution rights.

### 6. Delivery

Bevar `routine_deliveries` som outbox. Delivery-rækken oprettes først, når runnet er terminalt, eller når en waiting-state efter policy skal gøres synlig.

- Retry genbruger samme delivery-række og skaber aldrig et nyt run.
- `desk`/Routine-surface leverer en pointer; privat resultattekst forbliver owner-scoped.
- Push/notifikation er en sideeffekt af delivery, ikke bevis for execution.
- Ukendt channel giver synlig `delivery_failed`; den må ikke falde tilbage til en anden channel uden eksplicit policy.

## Fail-closed regler

| Tilstand | Påkrævet udfald | Forbudt fallback |
|---|---|---|
| Tom/ukendt owner | `waiting_owner` eller migration quarantine | Owner-default, workspace-navn eller en anden bruger |
| Identitetskonflikt | Quarantine med reason code | Tekst-/titelbaseret identity inference |
| Manglende, udløbet eller revoked mandat | `waiting_mandate` | Lavere capability, anden session eller implicit Jarvis-mandat |
| `origin_session` slettet | `waiting_session:deleted` | Latest session, ny session eller workspace |
| `latest_verified_owner_session` giver nul eller flere tvetydige matches | `waiting_session:no_unique_verified_target` | Første række, senest opdaterede uden ejerbevis eller auto-silo |
| Session er ekstern/forbudt | `waiting_session:channel_not_allowed` | App-session eller workspace |
| Presence-sensor fejler | `waiting_presence:unknown` | Antag idle |
| Session er busy | `waiting_presence:busy` | Workspace/background (`adaptive`-fallback) |
| Ukendt execution context | `waiting_configuration` og deaktiver definition | Default `workspace`/`background` |
| Ukendt delivery channel | `delivery_failed:unsupported_channel` | `auto` eller desk |
| Source ændret efter dry-run | Afvis apply og generér ny rapport | Delvis migration |

Vigtigt: den nuværende owner/session resolver er allerede konservativ ved ukendt ejer (`core/services/routine_dispatch.py:31-62`), og wakeup-target med `allow_guess=False` er allerede konservativ ved manglende adresse (`core/services/wakeup_dispatcher.py:257-302`). De regler skal løftes ind i occurrence-kontrakten, ikke genopfindes i hver producer.

## Migration

### Fase 0: inventory uden mutation

Generér en signed dry-run rapport per legacy source og klassificér kun:

- `scheduled_tasks` med struktureret owner;
- `recurring_tasks` med `verified_owner_user_id`;
- brugerbundne `self_wakeups`, når owner, mandate/task-lineage og context kan bevises;
- `side_tasks.not_before` kun som trigger på den eksisterende side-task obligation, ikke som ny rutinedefinition, medmindre brugeren eksplicit vælger at konvertere den.

Ekskludér alle registrerede system producers og autonome sessioner fra bruger-cutover.

### Fase 1: tabsløs normalisering

Dry-run artifact skal indeholde en hash og normaliseret værdi for **hver** dimension. Ingen source kan markeres migrerbar, hvis et felt er uafklaret.

Særligt skal recurring-exporten bære:

- `interval_minutes`, `next_fire_at`, `weekdays`, `weekday_times`;
- `execution_mode`, `session_id` og session-binding policy;
- `channel`, `inbox_on_complete`;
- `verified_owner_user_id`, `user_id`;
- `focus`, status og source.

Den nuværende `_source_rows()` vælger kun et subset og udelader blandt andet `execution_mode`, `session_id`, `weekdays`, `weekday_times` og `inbox_on_complete` (`core/services/routine_migration.py:169-186`), selv om `_definition()` forsøger at læse `execution_mode` og `session_id` (`:330-360`). Det skal rettes før nogen bruger-cutover.

### Fase 2: quarantine og brugerafklaring

Quarantine alt med:

- ukendt/tvetydig owner;
- `adaptive` execution;
- session-mode uden valgt binding policy;
- special recurrence, der ikke kan udtrykkes tabsløst;
- delivery semantics uden direkte mapping;
- manglende mandat for muterende instruktion.

Quarantine-rækken skal være synlig som "afventer afklaring" og må ikke aktiveres.

### Fase 3: paused materialisering

Opret definitioner `paused`, skriv `routine_legacy_links`, og sammenlign definition, næste occurrence og policies mod source. Ingen scheduler-cutover endnu.

### Fase 4: shadow og én pilot

- Beregn occurrences i shadow-mode uden execution.
- Sammenlign occurrence keys/tidspunkter gennem mindst to forventede forekomster.
- Aktivér én eksplicit valgt brugerdefinition med per-source cutover (`core/services/routine_trigger_adapters.py:38-73`).
- Legacy-kilden er fortsat rollback-source, men kun én path må fire ad gangen.

### Fase 5: cutover og rollback

- Cutover-token og legacy-link skal pege på samme source hash/version.
- Rollback slår kun adapteren tilbage for den ene source; den sletter ikke Routine-runs eller migration evidence.
- Først efter observeret stabilitet kan legacy-rækken arkiveres. System producers røres ikke.

## Adaptive og specialiserede brugerdefinitioner, der kan brase

Følgende er dokumenterede risikoklasser. Den runtime-specifikke liste af faktiske rækker skal komme fra dry-run inventory; den må ikke udledes af navne.

1. **`adaptive` Routine-definitioner.** `RoutineExecutionMode.ADAPTIVE` betyder i dag session når muligt og background ellers (`core/services/routine_types.py:38-58`). Dispatcheren falder konkret til background ved manglende eller busy session (`core/services/routine_dispatch.py:200-214`). De kan ikke mappes til én af de to contexts uden brugerens valg.
2. **Session-recurring med tom `session_id`.** Tom betyder i dag "find aktiv owner-app-session ved fire time", ikke background (`core/services/recurring_tasks.py:451-499`). En mekanisk mapping af tom session til workspace ændrer adfærd. Kodekommentarerne nævner specifikt medicinpåmindelser som denne klasse (`:463-468`).
3. **Morgenbrief/medicin med forskellige tider per ugedag.** `weekday_times` kan udtrykke hverdage 06:15 og weekend 07:30 (`core/services/recurring_tasks.py:119-137,224-337`). Migration til et enkelt interval eller ét klokkeslæt ændrer triggeren.
4. **Weekday-filterede reminders.** `weekdays` springer fridage over og bevarer klokkeslæt (`core/services/recurring_tasks.py:638-719,1031-1062`). En simpel interval-mapping giver weekend-affyringer eller drift.
5. **Explicit delivery channel.** `channel != auto` er et bruger-valg (`core/services/recurring_tasks.py:186-200,1063-1068`). Mapping til Routine `desk`/push uden afklaring kan levere et andet sted.
6. **`inbox_on_complete`.** Feltet skelner background-resultater, der skal i inbox, fra resultater der kun ligger i run-siloen (`core/services/recurring_tasks.py:339-389,926-994`). Det må ikke forveksles med importance eller in-session execution.
7. **Legacy session-binding.** En udfyldt `session_id` kan være en gammel fast origin-session; en tom session-mode kan være dynamisk. Begge kan ikke mappes til samme `latest_verified_owner_session` uden afklaring.
8. **Self-wakeups med explicit `channel="discord"`.** Discord er tilladt kun ved eksplicit channel (`core/services/wakeup_dispatcher.py:250-282,392-401`). En generel in-session mapping må ikke flytte dem til app eller omvendt.
9. **Side-task `not_before`.** `not_before` er en pause på en eksisterende obligation, mens `autonomy_mode`/mandat afgør execution (`core/services/side_tasks.py:144-161,468-577`). Konverteres den til en selvstændig rutine, kan samme arbejde køre to gange eller uden mandat.
10. **Systemlignende recurring rows.** Runtime-inspektioner og andre interne producers kan ligge i legacy `recurring_tasks`. Kun registreret system producer + canonical owner-evidence må klassificeres system; ellers quarantine. Navnet/instruktionen er aldrig identitetsbevis (`core/services/routine_migration.py:270-314`).

## Testplan for de svære sikkerhedsgrænser

Kun målrettede tests; aldrig fuld suite.

### A. Schema og typed separation

- Test at en definition ikke kan oprettes med ukendt context, trigger kind, importance eller delivery channel.
- Test at occurrence snapshot bærer de fem policies separat og er immutable efter enqueue.
- Test at `routine_deliveries` retry ikke opretter nyt run.
- Test at private felter fortsat er krypteret og owner-scoped.

Målrettet base:

```bash
pytest -q tests/routines/test_schema_repository.py tests/routines/test_classification.py tests/routines/test_projections_delivery.py
```

### B. Fail-closed owner, mandate og session

- Ukendt owner -> `waiting_owner`, nul run og nul fallback.
- To identity matches -> quarantine/wait, ikke første match.
- Revoked/expired/manglende mandate -> `waiting_mandate`, ingen tool effects.
- Slettet `origin_session` -> `waiting_session:deleted`, ingen ny/latest session.
- Session skifter ejer mellem resolve og claim -> claim afvises atomisk.
- External/auto/routine transcript session -> waiting, ikke omdirigering.

Målrettet base:

```bash
pytest -q tests/routines/test_identity_authorization.py tests/routines/test_identity_migration.py tests/test_routine_dispatch.py tests/test_wakeup_dispatcher.py
```

### C. Presence og samtidighed

- Busy session -> `waiting_presence`; en `adaptive`-lignende definition må ikke køre workspace.
- Presence sensor exception -> waiting, ikke idle.
- To pollere må højst claime én occurrence/start.
- Session slettes efter preflight men før start -> ingen start og synlig wait reason.
- Restart med activation claim -> reconciler genoptager/venter uden dobbelt execution.

Målrettet base:

```bash
pytest -q tests/test_routine_dispatch.py tests/test_inbox_idle_waker.py tests/routines/test_runner_reconciliation.py tests/e2e/test_wakeup_guard_e2e.py
```

### D. Trigger-paritet og migration

- Recurring med weekdays/weekday_times producerer identiske næste occurrences før/efter migration, inklusive DST.
- Scheduled absolute time og timezone bevares.
- Source watermark ændres mellem dry-run/apply -> hele apply afvises.
- Manglende owner, adaptive context og ukendt producer -> quarantine.
- Per-source cutover fyrer aldrig legacy og Routine samtidigt.
- Rollback på én source påvirker ikke andre eller system producers.

Målrettet base:

```bash
pytest -q tests/routines/test_migration.py tests/routines/test_cutover_per_source.py tests/routines/test_trigger_cutover.py tests/test_recurring_tasks.py tests/test_recurring_weekday_times.py
```

### E. Attention og delivery må ikke aktivere arbejde

- Escalation ændrer kun attention-state, ikke execution context/mandat.
- Delivery retry skaber ingen occurrence og starter intet run.
- Unsupported channel giver synlig delivery failure uden fallback.
- Notification før/efter activation kan ikke markere occurrence running eller succeeded.
- En waiting occurrence er synlig, men gater kun hvis dens eksplicitte attention policy tillader det.

Målrettet base:

```bash
pytest -q tests/routines/test_projections_delivery.py tests/test_routine_inbox.py tests/test_inbox_idle_waker.py tests/test_routine_delivery.py
```

### F. Non-regression for autonome systemer

- System-producer registry er uændret og lukket.
- Heartbeat/dream/wakeup bruger fortsat deres nuværende path, når bruger-cutover er aktiv for en enkelt source.
- Ingen brugerdefinition kan blive `system_owner` via navn, instruktion eller session-prefix.

Målrettet base:

```bash
pytest -q tests/routines/test_trigger_cutover.py tests/routines/test_migration.py tests/routines/test_cutover_per_source.py
```

## Acceptkriterier før implementering

1. Dry-run kan for hver migrerbar source vise de fem dimensioner uden `unknown`.
2. Alle uafklarede/adaptive sources ender i quarantine/visible waiting, aldrig med default context.
3. En slettet eller forkert ejet session giver nul starts og en maskinlæsbar synlig reason.
4. Per-source shadow viser samme occurrences for recurrence-specialiteter gennem mindst to planlagte forekomster.
5. Delivery retry og attention escalation kan beviseligt ikke enqueue execution.
6. En bruger-cutover ændrer ingen `system_owner` definition, system-producer eller autonom session.
7. Rollback kan udføres for én source uden at slette historik eller påvirke andre sources.

## Beslutninger, der kræver eksplicit afklaring før kode

- Skal en eksisterende `adaptive` definition blive `workspace` eller `in_session`? Der er bevidst ingen default.
- For hver in-session definition: fast `origin_session` eller `latest_verified_owner_session`?
- Skal en manglende/slettet fast session kunne rebindes manuelt, og hvem må godkende det?
- Hvilke eksisterende `channel`/`inbox_on_complete` kombinationer svarer til de nye delivery/attention policies?
- Hvilket mandat-format og hvilken revoke/expiry-kilde er autoritativ for allerede eksisterende brugerdefinitioner?

Indtil de svar findes, er den sikre tilstand `paused`/quarantined/waiting—not fallback.
