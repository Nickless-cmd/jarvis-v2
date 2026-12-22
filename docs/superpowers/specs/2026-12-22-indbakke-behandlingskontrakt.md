# Indbakkens behandlingskontrakt — revision og design (rev. 3)

Status: **forslag; intet bygget ud over et skrivebeskyttet revisionsværktøj.** 22/12-2026.
Bygger på `2026-10-03-indbakke-som-kontrolflade-design.md` (Opgave 1-14) og `inbox-source-decision-contract.md`.
Den spec er kontrakten for hvordan indbakken virker; dette dokument foreslår kun det der mangler **ovenpå** den.
Performance- og telemetriarbejde er holdt ude og ligger i `docs/notes/2026-12-22-api-performance-maaling.md`, så de to
kan vurderes hver for sig.

**Ingen masseafslutning.** Hver post afgøres på sit eget bevis (afsnit 8, fase 5). Alder alene afslutter ingen forpligtelse.

## 0. Rettelser til mine egne tidligere konklusioner

1. «`kraever_handling` er 0 på alle poster, så gaten har intet at håndhæve.» **Forkert** — koden nulstiller flaget ved
   afslutning. Eventbussen viser at gaten lever (afsnit 1.5).
2. «Rutinerne leverer ikke til indbakken.» **Halvt forkert**: `routine_event` findes (8 siden oktober) men bærer
   diagnostik, ikke resultatet.
3. «123 poster er aldrig vist.» **Delvist uobserverbart.** `vist_at` bliver ikke længere stemplet af nogen (afsnit 1.2),
   så «ikke vist» er kun en gyldig påstand for poster der kom *før* 21/12 kl. 11:25.
4. «Autonome referater skrives både som chatbesked og som post.» **Forkert i dag.** Modulets docstring er forældet; koden
   skriver kun posten (afsnit 1.6). 0 af 532 referater har en chatbesked med samme tekst.

5. «Gaten kan nægte `bash` på grund af poster visningen skjuler» (rev. 2, afsnit 1.2/1.5). **Forkert.** `inbox_gate.blocked`-
   hændelserne med `ukvitteret_agent_*` kommer fra **agent-kvitteringsgaten** (`_agent_kvittering_gate`), som nægter
   mutationer indtil afsluttede agentkørslers resultater er kvitteret med `inbox_ack(id)`. Id'erne er tildelings-id'er
   (`asg-…`) og falder blot sammen med kilde-id'et på `worktree_decision`-posterne. Indbakke-gaten selv (`_gatende_poster`)
   læser samme scopede visning som alt andet og kan derfor aldrig gate på en ubunden post (den fail-open'er).

## 1. Evidens

Reproducér med `python scripts/inbox_backlog_audit.py` (skriver aldrig; `tests/test_inbox_backlog_audit.py`).

### 1.1 Udtømmende regnskab — 227 åbne poster (22/12 ca. 22:30)

| kildetype | antal | klasse | ældste | bundet i visningen? |
|---|---:|---|---:|---|
| `vaekning` (origin `agent-wake`) | 88 | kilde terminal, post åben | 34 t | nej |
| `scheduled` | 13 | kilde terminal, post åben | 114 t | nej |
| `nexus` | 65 | ikke vist | 119 t | nej |
| `nexus` | 2 | behandlet uden afslutning | 105 t | nej |
| `digest` | 23 | ikke vist | 34 t | nej |
| `vaekning` (øvrige) | 18 | ikke vist | 401 t | 6 bundne (3 tilladt, 3 afvist som `unbound`), 12 ubundne |
| `worktree_decision` | 10 | ikke vist | 31 t | nej |
| `genstart` | 4 | ikke vist | 406 t | nej |
| `run_closure` | 2 | ikke vist | 48 t | nej |
| `routine_event` | 1 | ikke vist | 58 t | nej |
| `wakeup` | 1 | ikke vist | 405 t | nej |

Regnskab (værktøjet kaster hvis det ikke går op): **227 = 101 kilde-terminal + 2 behandlet-uden-afslutning + 0
vist-uden-stillingtagen + 124 ikke-vist.** Af de 124 er 53 **ikke observerbare** (poster oprettet efter at stemplingen
forsvandt) og 71 observerbare. 221 af 227 er ubundne (`admission_state='unassigned'`).

De små grupper post for post (så intet gemmer sig i en sum):

* **`routine_event` (1):** `run_e0778089ef6c8f6f:routine_execution_failed`, 20/12 — en *rutinefejl* (RuntimeError, retry 0,
  «health unknown»). Det er en forpligtelse, ikke støj.
* **`wakeup` (1):** `wake-dc5e6c368f`, 6/12 — «Fuld suite er kørt. Læs rapporten … og giv Bjørn den fulde rapport».
  Et uindfriet selv-løfte på 16 dage. **Samme forpligtelse står også som en åben `vaekning`-post** (400 t): dubleret i
  to kildetyper uden at de kender hinanden.
* **`run_closure` (2):** «Run autonomous-c efterlod 4 ucommittede filer …», «… tests/test_semantic_memory.py» — tekniske.
* **`genstart` (4):** tre «tilbage»-kvitteringer (5/12, 22/12 ×2) og en «Genstart UDSKUDT» (14/12). Orientering.
* **`worktree_decision` (10):** `asg-18e3a3d3…`, `asg-170b38e4…`, `asg-fcfb9944…`, `asg-bcd5ae07…`, `asg-882a8de0…`,
  `asg-97500f40…`, `asg-db1a09b8…`, `asg-079aa349…`, `asg-0378325c…`, `asg-c88e66b8…` — 158-290 MB hver.
  **De gater `bash`** (afsnit 1.5) og venter på «merged / afvist / gem».

### 1.2 Fase 0: hele kæden, autentificeret og scopet (22/12)

Kørt som en rigtig ejer-tur i PWA'en (rolle `owner`, scope `cec46ec0…`, ny samtale `chat-cdb91e3b…`) og som en
skrivebeskyttet offline-gentagelse med samme kontekst (`set_context(role='owner', session_id=…)`, `marker_vist` stubbet i
den egen proces).

| Led | Resultat |
|---|---|
| Posten findes og er åben | 227 åbne |
| **Eligibility** (`inbox_binding.decision_for_item(post, action='read')`) | **221 afvist som `unbound`**: ingen `binding`, `admission_state='unassigned'`. 3 bundne er tilladt, 3 bundne afvises alligevel som `unbound` |
| Visningen (`inbox_view.byg_indbakke`, scope-før-optælling) | `status ok`, `completeness partial`, **0 poster** — selv om 227 er åbne |
| Prompt-sektionen | «📥 DIN INDBAKKE — status: delvis … Kald `inbox` for aktuel visning». Ingen poster |
| Modelkontekst (Jarvis' eget svar i turen) | «Jeg har ingen indbakke i konteksten lige nu … den ligger ikke i prompten denne tur» |
| `vist_at` efter turen | **uændret** (2.524 stemplede rækker før og efter; seneste stempel 21/12 10:47 UTC) |
| Registreret afgørelse | umulig: posten kan ikke ses, så den kan ikke afgøres |

Kæden knækker flere steder, uafhængigt af hinanden (1-4 nedenfor):

1. **Producenterne binder ikke.** Kun wake-poster fra de verificerede adaptere har nogensinde haft binding (41 af 4.305 rækker: 7 `bound`, 34 `terminal`).
   `nexus`, `digest`, `worktree_decision`, `scheduled`, `genstart`, `run_closure`, `routine_event` oprettes via
   `registrer_kilde` uden binding og er derfor *usynlige for den scopede visning*. Det gælder også poster oprettet i dag.
   `inbox_legacy_repair` (bind kun hvis kilden verificeres) findes men **har ingen kaldere uden for tests**.
2. **«Vist» stemples ikke længere.** Unified inbox rev3 (`4352c412e`, merget 21/12 11:25) fjernede
   `marker_vist(viste_ids, …)` fra prompt-sektionen og tilføjede testen `test_ingen_marker_vist_sideeffekt_ved_prompt_samling`
   (prompt-samling skal være skrivebeskyttet). Intet kald erstattede det. `marker_vist` har nul kaldere; kun
   `claim_high_for_run` (high/critical) stempler stadig. Stemplinger pr. dag: ~70 (8-20/12), 24 (21/12), 0 (22/12) mod
   75-268 nye poster om dagen. Følgen: den 6-timers fejer der lukker *informerende* poster er gået i tomgang, så
   `digest` (23) og `nexus` hober sig op.

Dertil kommer to årsager til usynlighed som jeg først fandt senere (i alt **tre** for synligheden — binding, hjem, ejer-id — plus den manglende stempling):

3. **Visningen er eksakt hjemmehørende.** `scoped_items` vælger kun `WHERE bruger_id = <kanonisk ejer> AND session_id = <den
   aktuelle session>`. Af de 227 åbne har 199 **intet hjem** (`session_id=''`) og kan derfor ikke vælges af *nogen* sessions-
   scope; kun 28 er knyttet til en session (23 `digest` til den autonome session de kom fra, 2 `nexus`, 3 `vaekning`).
4. **Ejer-id er splittet.** 4.118 af 4.305 rækker nogensinde (96 %) ligger under Discord-id'et `1246415163603816499`, kun 137
   under det kanoniske `cec46ec0…`, 43 under workspace-navnet `bjorn`. Af de 227 åbne: 121 Discord-id, 101 kanonisk, 3
   `bjorn`, 2 andre. Visningen kræver det kanoniske id, så de 121 + 3 + 2 er usynlige selv hvis de var bundet — og
   **producenterne skriver stadig Discord-id'et** (nexus og worktree_decision fra i dag).

Dry-run af den eksisterende reparation (`repair_legacy_unbound(owner=<kanonisk>, dry_run=True)`) er kørt: **0 kan bindes**
(88 `legacy_unbound:unbound` — de fyrede, terminale kilder — og 9 `no_durable_source`); den scanner kun rækker under det
kanoniske id, så de 121 under Discord-id'et rører den ikke. Reparationen er altså ikke vejen til synlighed.

### 1.3 De 65 (+2) Nexus-poster, besked for besked

Nexus-beskeder lever i `state_store['nexus_messages']` (2.300 poster) med egen livscyklus (`processing_status`,
`read_by`, `acknowledged`, `processed_evidence`, `response_refs`). Indbakkeposten er et spejl med en kort labelled linje;
selve teksten ligger i `output_sti`. Afsendere: `external:chatgpt` 48, `external:codex` 14, `external:muse` 3,
`external:claude` 1, `external:gemini` 1. Prioritet: 40 normal, 25 high, 1 urgent, 1 low. Jarvis har svaret senere i
tråden for 50 af 67.

Nexus-tilstand for de 67 åbne spejlposter (alle `acknowledged`):

| Nexus-side | antal | tolkning |
|---|---:|---|
| `processed` + evidens, **læst** af Jarvis | 45 | spejlet er forældet; kilden er afsluttet med evidens |
| `processed` + evidens, **ulæst** (`read_status=unread`) | 10 | **mistænkelig**: behandlet uden læsning (batch-markering?) |
| `pending`, læst af Jarvis | 4 | åben, men Jarvis har set den |
| `pending`, **ikke læst** af Jarvis | 8 | åben og aldrig læst |
| `pending`, i alt | 12 | `nxm_d44601673df94d99b13d`, `nxm_e0dbe00ae61b4cef9b14`, `nxm_3e2c6914f97b43cc93a2`, `nxm_be582ec8ec9b4f5ca5d3`, `nxm_14c1a30ffded4ff4a0cf`, `nxm_54777ea95f4a49f0a6fd`, `nxm_f20ef01852474dddbf93`, `nxm_175288f7a3d646819bc6`, `nxm_ef60b84ee7704140b659`, `nxm_6cb504953fad4470895f`, `nxm_411dc1820d0040dbb257`, `nxm_f713b2ad837e464d916e` |
| processed men ulæst | 10 | `nxm_04120806e34e4a118ed7`, `nxm_45c373a763174cae9876`, `nxm_46081632cdc147bda4ac`, `nxm_f6003a9450334b56b4c2`, `nxm_3ce0efe5c8284b7f96dc`, `nxm_359b61edb5f7421a9556`, `nxm_2936c909c4d64dfc910f`, `nxm_40451e163e0e44728bcd`, `nxm_1fc16207f71b40ee9bd4`, `nxm_759a13fa8afc4f9bb80d` |
| pending og ulæst | 8 | `nxm_e0dbe00ae61b4cef9b14`, `nxm_be582ec8ec9b4f5ca5d3`, `nxm_54777ea95f4a49f0a6fd`, `nxm_f20ef01852474dddbf93`, `nxm_175288f7a3d646819bc6`, `nxm_ef60b84ee7704140b659`, `nxm_6cb504953fad4470895f`, `nxm_411dc1820d0040dbb257` |

De 12 `pending` er 2026-12-18 til 22/12 21:15 (10 normal, 2 high; chatgpt 6, codex 4, gemini 1, muse 1). Leveringssporet i
Nexus er `delivery_status` (`stored` / `notification_queued`), ikke inbox-levering.

Til sammenligning har den 6-timers fejer (aktiv indtil 21/12) lukket **561** Nexus-spejlposter: 389 behandlet+læst,
81 pending+læst, 58 behandlet+ulæst, **33 pending og aldrig læst af Jarvis** (heraf 1 high). Spejlet lukkede, mens
beskeden i Nexus stadig ventede. «Vist» betyder at den korte linje lå i prompten, ikke at brødteksten er læst.

### 1.4 Efterslæbet fordelt på hvad vi *kan* sige

| Spørgsmål | Svar |
|---|---|
| Kilden er terminal og posten åben | 101 (88 fyrede agentvækninger, 13 `scheduled` uden kilderække) |
| Af de 88: rapporten leveret og kvitteret? | agent-outbox `acknowledged` for **81** af 87 tildelinger; **6** (`integration:appr-…`) står `claimed_by_model_step` — ikke afsluttet. Feed-ref kvitteret kun for 42 af 87 (45 ikke): **to sandhedskilder uenige** |
| Hvem af de øvrige kunne være set | de 71 «ikke vist, observerbar» (oprettet før 21/12 11:25): 65 `nexus`, 3 `vaekning`, 1 hver `routine_event`, `run_closure`, `wakeup`, 2 `genstart`, … — de var ikke stemplet *mens stemplingen virkede* |
| Vist uden stillingtagen | 0 (kan ikke måles efter 21/12) |

### 1.5 Gate-blokeringer og afgørelser — korreleret pr. post (8/12-22/12)

Eventbussen: `inbox_gate.blocked` 311, `inbox.afgjort` 248, `inbox_gate.reminded` 14, `inbox_gate.fail_open` 91.

* **Alle 311 blokeringer er agent-kvitteringsgaten** (`ukvitteret_agent_fejl`/`_resultat`, eller samme gate uden årsagsfelt),
  ikke indbakke-gaten på indbakkeposter; se rettelse 5. Frigives kun af `inbox_ack(id)`. Feed-ref er kvitteret for 42 af 87
  tildelinger, ikke for 45.
* De 311 blokeringer nævner **521 distinkte id'er** (op til 26 pr. blokering). **329 af dem har ingen række i
  `inbox_items`** — det er agent-tildelinger (`asg-…`) fra agent-gaten (`ukvitteret_agent_fejl` 128,
  `ukvitteret_agent_resultat` 14), ikke indbakkeposter. Værktøj: `bash` 264, `edit_file` 19, `wait_agents` 10.
* Af de 192 med indbakkerække: **41 afgjort efter blokeringen** (median 18 s fra første blokering til afgørelse,
  p90 20 s, max 79 s), **140 lukket af kilden** («kilden meldte exit 0»), 6 `drop` af fejeren, 1 `done`/«kvitteret»
  uden event, **4 stadig åbne** (alle `worktree_decision`).
* Differencen mellem 1.196 lukkede poster (tabellen: done 304 + drop 892) og 248 afgørelses-events er forklaret:
  **988 lukninger uden event** = 869 `drop` af 6-timers-fejeren (nexus 450, digest 356, run_closure 33, vaekning 11,
  afvist_run 10, worktree 9), 57 `done` («kilden ejer den»), 19 `done` («completed»), 8 `done` («kvitteret», nexus).
  `inbox.afgjort` skrives kun for eksplicitte afgørelser, og den er altså ikke en tæller for lukninger.
* **Korrelation pr. run er ikke mulig i dag:** hverken `inbox_gate.blocked` eller `inbox.afgjort` bærer `run_id`, og
  `actor_json` er tom. Det er et krav i afsnit 7 (A10), ikke en antagelse.
* `fail_open` (91) har ingen markering på posten; hændelsen findes kun på bussen.

### 1.6 Autonome referater (`digest`) og 6-timers-reglen

* Kun posten skrives (`autonomous_run_digest.registrer_kilde(kildetype='digest', expires_at=+7 d)`); koden er «tavs og
  self-safe» (fejl logges på debug). Docstringen foroven siger fortsat «skrives direkte som en chat-besked» — forældet.
* Af 532 referater siden 1/12 har **0** en chatbesked med samme tekst. Referatet når kun ejeren hvis Jarvis formidler det.
* 509 lukket som `drop`/«informerende post — vist og udsat efter 6 timer», 23 åbne.
  Typen står i `IKKE_GATENDE_KILDETYPER` og behandles som *informerende*. Der er ingen registreret stillingtagen til hvad
  der blev integreret, handlet på eller formidlet.
* Konklusion: et referat er en **formidlingsforpligtelse** og må ikke tælle som informerende.

### 1.7 Hændelsesfloden `inbox.registreret`

Målt (det er telemetri og ikke indbakkelogik; detaljer og tiltag står i performance-notatet):
980.310 events i alt, **125.584 sidste døgn, 57 unikke poster, 125.538 (99,96 %) fra `worktree_decision`**; hver af de
åbne worktree-poster re-registreres **15.728 gange i døgnet** (≈ hvert 5,5 s). Producenten er
`agent_contract_service._surface_worktree_decisions`, kaldt uden drosling fra `supervise()` (kører i begge processer).
Eventet skrives uanset om posten er ny. `events` har 2,02 mio. rækker.

## 2. Kortlægning — hvad der findes (genbruges)

| Behov | Findes | Sted |
|---|---|---|
| Registrering, idempotens | `registrer_kilde` → `opret_eller_hent` på `(bruger_id, kilde_id)`; `payload_hash` | `inbox_state.py`, `db_inbox.py` |
| Tilstande | `aaben`, `done`, `drop`, `afsluttet_af_kilde`, `afgjort`, `udloebet`; genåbning `genaabn_af_kilde` | `db_inbox.py` |
| «Set» | `vist_at` via `marker_vist` (**ikke kaldt**); `claim_high_for_run` stempler high/critical | `db_inbox.py` |
| Eligibility/binding | `binding_json`, `admission_state`, `decision_for_item(action='read')`, scope-før-optælling | `inbox_binding.py`, `inbox_view_scope.py` |
| Legacy-binding | `inbox_legacy_repair` (binder kun med verificeret kilde, ellers `legacy_unbound:<hvorfor>`) — **ingen kaldere** | `inbox_legacy_repair.py` |
| Claim/lease | `claim_token/epoch/expires_at`, `admitted_run_id`, `source_*_ack` | `db_inbox_admission.py` |
| Gatende post | `kraever_handling`, `bloker`, `kraev_laesning`, frist 30 d (`_FRIST_DAGE`) | `db_inbox.py`, `inbox_gate.py` |
| To-trins gate | påmindelse (`paamindelser`), nægt mutation, fail-open ved DB-fejl | `inbox_gate.py` |
| Afgørelser | `done`/`drop` under durabel fence, `needs_reconcile` | `inbox_decisions.py` |
| Vækning | `inbox_idle_waker`, `wake_gateway` (stabil `vaek-<sag>`, status `deduped`), `self_wakeup`: `_MAX_PENDING=20`, `_MAX_PR_SAMTALE_PR_DOEGN=30`, `_MAX_DELAY_SECONDS=86400`, `booking_dedup.find_dublet` | `wake_gateway.py`, `self_wakeup.py` |
| Adaptere | rutiner, planlagte, tilbagevendende, påmindelser, agentresultater, agentvækninger, Nexus, selv-vækning, baggrundsjob, side-tasks, scout, task-continuation, living-executive, feedback | `core/services/*_inbox_adapter.py` |
| Rutine-leveringshistorik | `routine_deliveries` (`auto` 195, `desk` 25) | `db_routines.py` |
| Agent-leverance | `agent_result_outbox.delivery_status` (acknowledged/claimed_by_model_step), `agent_feed_refs` | `agent_*` |
| Nexus | `nexus_messages`: `read_by`, `processing_status`, `processed_evidence`, `acknowledged` | `nexus_inbox*.py`, `nexus_attention.py` |
| Observerbarhed | `inbox.registreret/afgjort`, `inbox_gate.*`, MC-visning | `inbox_view*.py` |

Låste beslutninger der gælder videre: Opgave 8 (udløb som beregnet tilstand + fejer, kun for poster der kan gate),
Opgave 9, Opgave 10 (8 linjer/sektion, ældste først), Opgave 11 (30 dages læse-retention), Opgave 13, og Bjørns regel
5/10-2026: indbakken siger «der er noget nyt» uden at dumpe indhold i chatten.

## 3. Behandlingskontrakten

### 3.1 Synlighed før alt andet — et designvalg, ikke en fejlrettelse

Ingen lukkekode, gate eller udsættelse har værdi for en post Jarvis ikke kan se. Men synlighed er ikke ét hul der kan
lappes. Visningen er bygget til **session-hjemmehørende, kilde-verificerede arbejdsposter** (en rutine, en selv-vækning, en
agentventende vækning, hver med en reviewet adapter der genopbygger authority fra en durabel kilde ved hver læsning).
De poster der er usynlige er **en anden slags**: ejer-niveau-meddelelser uden session-hjem og uden en kilde-adapter
(`nexus`-spejl, referater, genstarts-kvitteringer, worktree-beslutninger, `scheduled`, `run_closure`).

Tre årsager skal løses sammen, ellers bliver intet synligt:

| Årsag | Løsning |
|---|---|
| Ejer-id splittet (Discord-id / kanonisk / `bjorn`) | skriv kanonisk id fra producenterne; læs alias-bevidst (samme mønster som `semantic_memory._scope_ids`); migrér de eksisterende rækker som **én reviewet, idempotent omskrivning** (ikke oprydning) |
| Ingen binding | se valgene herunder |
| Intet session-hjem | se valgene herunder |

**Valg (kræver Bjørns/Jarvis' beslutning, fordi det flytter en sikkerhedsgrænse i `inbox_view_scope`):**

* **A. Nye reviewede kildetyper** (`digest`, `worktree_decision`, `genstart`, `run_closure`, `scheduled`) med hver sin adapter og
  et hjem-regel (f.eks. «ejerens seneste aktive chat-session»). Mest konsekvent med rev3; mest arbejde, og et hjem der
  skifter betyder at posten flytter sig.
* **B. En eksplicit, ubunden ejer-niveau-bane**: en reviewet liste af *ikke-gatende, ikke-vækkende* kildetyper vises for den
  verificerede ejer i alle ejerens chat/code-sessioner i en egen, afgrænset sektion («REFERATER / ORIENTERING»), læst
  skrivebeskyttet, kun hvis kanonisk(`bruger_id`) = scope.owner_id. Ingen authority følger med (kan hverken gate eller
  vække), og det er præcis dét `IKKE_GATENDE_KILDETYPER` allerede garanterer. Mindst ændring; en bevidst undtagelse fra
  «eksakt hjem», begrænset til ejeren.
* **C. Blandet** *(min anbefaling)*: **B** for de informerende og formidlings-typer (`digest`, `genstart`, `run_closure`,
  `afvist_run`), **A** for de to der kræver en beslutning eller har en kilde (`nexus` har allerede en adapter og kan bindes;
  `worktree_decision` og `scheduled` får egne adaptere), så en forpligtelse aldrig ligger i en bane der ikke kan bære den.

**Ikke en del af valget (kan gøres uafhængigt):** at stemple «vist» efter afsendelse (fase 2) og at lade `inbox_legacy_repair` køre (0 kan
bindes i dag). Prompt-samlingen forbliver skrivebeskyttet.

### 3.2 Ingen nye tilstande, men et lukket ordforråd for *hvorfor*

Statusværdierne bevares. En forpligtelses-post lukkes kun med en kode i `afgjort_grund` (i dag fri tekst):

| Kode | Betydning | Bevis der kræves |
|---|---|---|
| `behandlet:<run_id>` | Jarvis har arbejdet på den | run der findes og tilhører ejeren |
| `leveret:<ref>` | ejeren har fået indholdet | `routine_deliveries.delivery_id`, notifikations- eller besked-id |
| `erstattet_af:<post_id>` | en nyere post dækker den | post i samme lineage |
| `irrelevant:<begrundelse>` | Jarvis har vurderet og begrundet | ≥ 20 tegn, gemmes |
| `kilde_afsluttet:<kilde>=<tilstand>` | kilden er afsluttet **og** forpligtelsen er opfyldt eller ophævet | se 3.3 |
| `semantisk_udloeb:<bevis>` | indholdet er forældet af en senere kendsgerning, ikke af tid | reference til kendsgerningen |

### 3.3 `kilde_afsluttet` — kun når kildens tilstand opfylder eller ophæver forpligtelsen

Terminal er ikke det samme som opfyldt. Pr. kildetype:

| Kilde | Terminal tilstand | Opfylder/ophæver forpligtelsen? | Bevis |
|---|---|---|---|
| agentvækning (`agent_wait_contracts`) | `fired` | **kun hvis** hver tildelings outbox er `acknowledged` (eller `resolved`) | `agent_result_outbox.delivery_status`; `claimed_by_model_step` = *ikke* afsluttet |
| `scheduled` | ingen kilderække | ophæver kun hvis opgaven er `cancelled`/`done`; en række der **mangler** er uafklaret | `scheduled_tasks.status`; forældreløs = manuel afgørelse med `semantisk_udloeb` hvis indholdet er målt forældet |
| Nexus | `processing_status='processed'` | kun hvis `processed_evidence` findes **og** beskeden er læst (`read_by`) eller har `response_refs` | `nexus_messages` |
| `worktree_decision` | worktree ikke længere venter | ja, når beslutningen er registreret (merged/afvist/gem) | `agent_worktrees` |
| `routine_event` (fejl) | rutinen kørte igen med succes | ophæver fejlen; **ikke** hvis ejeren aldrig fik beskeden | `routine_runs`, `routine_deliveries` |
| `run_closure` | altid terminal | teknisk; ingen leveringsforpligtelse | — |

Af de 88: **81 er kandidater** (outbox acknowledged), **6 forbliver åbne**. Feed-ref og outbox er uenige for 45; en
sandhedskilde må vælges (outbox er den med lease og kvittering).

### 3.4 Forpligtelsesklasser

Kildetypen afgør klassen: **informerende** (`genstart`, `run_closure`, `afvist_run`), **forpligtende** (agentresultater,
rutineleverancer, **`digest`**, **`nexus`**, påmindelser, `scheduled`, selv-vækning, rutinefejl), **gatende**
(`kraever_handling`/`bloker`, `worktree_decision`). Kun *informerende* må lukkes af tid efter visning. `digest` og
`nexus` flyttes fra informerende til forpligtende; deres 6-timers-regel udgår for disse typer.

**Digest — to ting der ikke må blandes (rev. 3).** *Ejerorientering*: «dette skete mens du var væk» — informativ, ejerens
egen overblik, kan efter en afgørelse (4.1) lukkes. *Leveringsforpligtelse*: et pålagt resultat der SKAL behandles eller
leveres (rutinerapport, agentresultat). Samme kildetype kan bære begge; klassen afgøres af forpligtelsen på den enkelte
post (binding/afsender/rutine-policy), ikke af navnet `digest`. Indtil en adapter skelner dem pr. post forbliver `digest`
beskyttet mod tidsfejning (som nu, `FORPLIGTENDE_KILDETYPER`); den fjernes fra listen først når en reviewet adapter kan
bevise at en given digest-post er ren orientering.

**Eksakt-én ekstern levering (rev. 3).** «Præcis én» må kun påstås hvor der findes verificeret idempotens (en stabil
leveringsnøgle som modtageren dedupliker på) eller kvitteringsafstemning (leveringen slås op efter en fejl før et nyt
forsøg). Uden en af dem er den ærlige garanti **mindst én** med synlig dublet-risiko, og posten SKAL bære status «leveret,
uafstemt». Ingen adapter må love mere end dens kanal kan bevise.

### 3.5 Gate og forpligtelse skilles

Opgave 8 lader en gatende post **udløbe** (frist 30 dage) så den ikke låser mutationer for evigt. Det er rigtigt for
*gaten*; forkert for *forpligtelsen*. Forslag: ved fristens udløb **frigives gaten** (`kraever_handling=0`, ingen
mutationsblok), men posten forbliver `aaben` mærket «forfalden» og vises med forrang. Forpligtelsen lukkes kun med en
kode fra 3.2. **Frigivelse af en gate medfører aldrig tab af formidlingsforpligtelsen.**

## 4. Obligatorisk stillingtagen

### 4.1 Kæden

| Led | I dag | Hul |
|---|---|---|
| Producent | `kraever_handling=0` ved oprettelse; `kraev_laesning` opgraderer når en vækning ikke kunne starte; `bloker` fra enkelte | forpligtende typer bliver aldrig gatende af sig selv |
| Eligibility | scopet visning kræver binding | **221/227 usynlige** (1.2) |
| Gate | trin 1 påmindelse, trin 2 nægt; fail-open ved DB-fejl; deler visningens eligibility (kan ikke gate på ubundne poster); agent-kvitteringsgate separat | `fail_open` uden spor på posten; 45 agent-feed-refs aldrig kvitteret |
| Prompt | 8 linjer/sektion, 3500 tegn, `decision` udeladt, intet i autonome runs; viser kun «delvis» når intet er synligt | indholdet når ikke modellen |
| Beslutning | `done`/`drop` | **ingen udsættelse** |
| Persistens | `paamindelser`, `sidste_paamindelse_*`, `sidste_vaekning_*` | ingen grund, intet næste punkt |
| Genvurdering | idle-waker, kun verificerede Jarvis-poster med `kraever_handling` | forpligtende ikke-gatende poster vækkes aldrig |
| Afslutning | `afgoer()` nulstiller flaget; fri tekst | ingen kode |

### 4.2 `udsaet(post, grund, næste_vurdering)` — persistent, begrænset, deduplikeret

Stillingtagen er ikke øjeblikkelig levering. Tre valg: *samme tur*, *næste naturlige tur*, *selvstændig vækning*; det
sidste er `udsaet`.

* **Persistens:** næste vurderingspunkt er en selv-vækning med stabil nøgle `sag = udsaet:<post_id>` →
  `vaek-udsaet:<post_id>` (`wake_gateway.vaekning_kilde_id`). Gatewayens `deduped` gør at gentagne `udsaet` på samme post
  er **én** vækning. Posten forbliver `aaben` med `afgjort_grund='udsat:<grund>'` og mærket «udsat til <tid>».
* **Genvurdering:** når vækningen fyrer, kommer posten tilbage i visningen med forrang og en tæller (`udsat 2/5`).
* **Beskyttelse mod gentagne udskydelser:** højst **5** udsættelser pr. post og højst **7 dage** samlet; derefter
  eskaleres den til ejeren (synlig i MC) i stedet for at lukkes. Hver udsættelse kræver en *ny* begrundelse (ikke
  identisk med forrige) og et tidspunkt ≤ 24 t (`_MAX_DELAY_SECONDS`).
* **Kapacitet:** udsættelser konkurrerer med andre bookinger om `_MAX_PENDING=20` / 30 pr. samtale pr. døgn. De får en
  reserveret kvote (f.eks. 10 af 20), ellers kan et stort efterslæb sulte almindelige selv-vækninger.
* **`udsaet` lukker aldrig posten** (rev. 3): ingen status ændres, intet `done`/`drop`/`afgjort_*` skrives, og sweeperen og
  fristudløb rører den ikke. Kun en afgørelse (`done`/`drop`/`afgjort`) eller en dokumenteret kilde-opfyldelse lukker.
* **Ombooking efter en gennemført udsættelsesvækning** (rev. 3): nøglen får en løbende sekvens `vaek-udsaet:<post_id>:<n>`.
  Når vækning *n* har fyret (status `fired`/`consumed`), må vækning *n+1* bestilles; mens *n* er `pending` afviser gatewayen
  (`deduped`). Invariant: højst **én** aktiv vækning pr. post, og tælleren (`udsat k/5`) følger sekvensen, ikke gatewayens dedup.
* **Gaten tæller `udsaet` som stillingtagen**; den frigiver ikke et mutationsblok der er forfalden (3.5).
* **Invariant:** en `udsat` post uden levende vækning er en overtrædelse (6).

## 5. Rutiner og autonome runs som producenter

### 5.1 Workspace-rutiner — én livscyklus, to hændelser

`kilde_id = routine:<routine_id>:run:<run_id>`. Bestilling ved forfald oprettes (admission går allerede via indbakken);
resultatet **opdaterer samme post** og peger på `routine_deliveries.delivery_id`. Lukkes først med `leveret:<id>`,
`udsat` eller `irrelevant`. `routine_deliveries` bevares som historik. Dobbeltlevering undgås ved at indbakken kun bærer
«der er noget nyt» + reference; indholdet ligger i leveringen. Rutinefejl (`routine_event`, 1 åben) følger samme livscyklus.

**Processtop** — hvert skarpt punkt testes ved at dræbe processen og genstarte, og kontrollere invarianterne:

| Stop mellem | Forventet efter genstart |
|---|---|
| bestilling oprettet → admission | posten findes præcis én gang; kørslen startes højst én gang (idempotens-nøgle) |
| admission → udførelse startet | lease udløber; kørsel genoptages eller markeres fejlet; ingen skjult dubletkørsel |
| udførelse færdig → resultat registreret | resultatet registreres præcis én gang (`run_id`-idempotens); posten er stadig åben |
| resultat registreret → levering påbegyndt | levering køres; `routine_deliveries` får én række |
| levering sendt → kvittering skrevet | ingen gen-levering (kvittering afstemmes mod leverandørens `receipt`); posten lukkes `leveret:<id>` |
| kvittering → post lukket | posten lukkes ved næste afstemning |

Invarianter for alle: **0 tabte, 0 dobbelte leverancer**; owner-isolation uændret (poster og leveringer adresseres på
`owner_user_id`).

### 5.2 Autonome producenter (fra kode og data; ikke bevist udtømmende)

| Producent | Skriver | Bærer posten en behandlingsbar leverance? |
|---|---|---|
| heartbeat / autonome sessioner | `run_closure` (168), `digest` (885) | `run_closure`: nej (alle 168 «efterlod N ucommittede filer», ingen `output_sti`). `digest`: ja (referatet) |
| side-tasks | `side_task`, `vaekning` (`side-task-inspect`) | delvis |
| agenter | `agent_result`, `vaekning` (`agent-wake`), `worktree_decision` | resultat i outbox; posten er en vækning |
| rutiner | `routine_event` (diagnostik) + `routine_deliveries` | resultat ikke koblet |
| baggrundsanalyser | `background_attention` (266), `baggrundsjob_vagt` | afhænger af producent |
| drømme / tilbagevendende | `dream` (44), `recurring` (41) | referat |
| Nexus | `nexus` (787) | ja |
| afviste runs | `afvist_run` | teknisk |

`run_closure` er en teknisk afslutningsregistrering og skal mærkes sådan. Runtime-kontrakt (efterprøvelig): *hvert
autonomt run med output eller ændringer har præcis én forpligtende post med lineage til run-id.*

## 6. Beskyttelse og observerbarhed

| Trussel | Eksisterende værn | Tilføjes |
|---|---|---|
| Rekursive sløjfer | autonome runs får ikke sektionen; `oprettende_run_id` | test: behandling af en post skaber ikke post med samme lineage (dybde ≤ 1) |
| Dobbeltlevering | `kilde_id`-idempotens, `payload_hash`, `(run_id, kanal)` | test: samme run leverer via rutinekanal og indbakke → præcis én formidling |
| Sultning | ældste først | aldersboost for forpligtende poster; `_skjult`-tæller i MC |
| Ubegrænset kontekst | 8 linjer/sektion, 3500 tegn | uændret; forfaldne forpligtende poster har forrang inden for loftet |
| Gentagne vækninger | `sidste_vaekning_*`, `paamindelser` | loft pr. post og døgn, logget; udsættelsesgrænser (4.2) |
| Owner-isolation | `bruger_id`, `verificeret_ejer`, scope-før-optælling | **uændret**; ingen ny læsesti uden for scopet; test: ejer A ser aldrig B's post, heller ikke via udsættelse, vækning eller MC |
| **Svargrænsen** | prompten bygges ved turens start | se nedenfor |
| Fail-open | slipper igennem ved DB-fejl | spor på posten |

**Svargrænsen** (`final_answer`-markøren). Kontrakten er at en tur der har erklæret sit afsluttende svar ikke genåbnes.
Indbakken har to veje ind i en igangværende tur: prompt-samlingen (ved turens start — ingen risiko) og
`claim_high_for_run` (kaldt fra `agent_result_inbox:169` i en agentisk runde — **ikke bundet til svarmarkøren**).
Krav: poster der ankommer eller claimes efter markøren persisteres til næste beslutningspunkt og må ikke ændre den
igangværende turs svar. **Test:** en high/critical post registreret efter `final_answer` påvirker ikke den turs
modelkontekst og bliver claimet af næste tur. Ikke verificeret i dag.

**Invarianter** (skrivebeskyttet sweeper + MC, aldrig en lukker):
1. En åben forpligtende post er enten *synlig* (bundet) eller har en registreret årsag til at den ikke er.
2. En `udsat` post har en levende vækning.
3. En post hvis kilde er terminal har en afslutningskode eller en åben afvigelsesmarkering.
4. Hver forpligtende post har lineage til oprindelig session, run og evidens.
5. En gatende post er synlig for Jarvis (indbakke-gaten opfylder det allerede, fordi den deler visningens eligibility; agent-kvitteringsgatens id'er skal kunne slås op via `inbox`).

**Mission Control** viser kæden pr. post: *modtaget → synlig (bundet) → vist (hvilken tur) → stillingtagen (hvem/hvornår/
valg) → udsat (grund, næste punkt, tæller) → leveret (reference) → afsluttet (kode)*, og et «hvorfor ikke vist»-felt. Kilde:
eksisterende felter og `inbox.*`-events, nu med `run_id`.

## 6b. Migreringen af ejer-id (trin 1a, rev. 2 efter review) — kontrakten

Se `core/services/inbox_owner_migration.py` (docstring er kontrakten). Kort:

* **Planen er kontrakten.** Digesten binder pr. kildeidentitet: ejer + verificerede aliaser, hvert medlems id og en hash over
  HELE rækken, samt den valgte kollisionsløsning. En ændret kolonne = en anden digest. `anvend` genlæser medlemmerne før
  hver gruppe og STOPPER (`afbrudt_drift`) ved enhver afvigelse; den vælger aldrig en ny survivor.
* **Ingen automatisk kollisionsafgørelse.** Rev. 1's `_rang` (åben = 0, alt andet = 1) er fjernet: en droppet/lukket række kan
  bære en uopfyldt forpligtelse, og en afsluttet kan bære leveringsevidens. Hver kollision kræver en eksplicit `behold`;
  kasseres en åben række til fordel for en ikke-åben kræves en skriftlig bekræftelse. Ukendt status vinder aldrig.
* **Kandidater grupperes pr. kildeidentitet** på tværs af ALLE verificerede aliaser og det kanoniske id.
* **Frisk identitet.** `kanonisk_ejer`/`er_samme_ejer` er friske som standard (den 60 s-positive cache har ingen
  invalidering på tværs af jarvis-api/jarvis-runtime); cachen findes kun som `kanonisk_ejer_cachet` til ikke-autoritative
  formål. Identiteten genvalideres ved starten af hver portion og lige før den committes (tilbagekaldt alias, slettet
  bruger, aliasændring, resolverfejl → stop).
* **Genoptagelse efter delvis migrering.** Hver portion er én transaktion. Rapporten (`MigreringAfbrudt.rapport`) angiver
  `committede_portioner`/`committede_raekker`. En ny kørsel laver en NY plan med en NY digest og skal gennemgås igen;
  **den gamle digest godkender aldrig restplanen**. `forelder_digest` er lineage i loggen, ikke godkendelse.
* **Samtidighed:** `flock` (`LOCK_NB`); en anden kørsel afvises.
* **Log:** fuld række (JSON) pr. omskrevet/kasseret række, samme følsomhed og lagring som `inbox_items` (ingen separat
  kryptering — beskrivelsen er klartekst i kilden), læsbar kun via `laes_log` for den autentificerede ejer, ingen automatisk
  retention (loggen er lineage), og `slet_log_for(owner)` SKAL kaldes fra erasure-vejen før apply godkendes.
* **Dry-run** kører på en EGEN `mode=ro` + `query_only`-forbindelse; ingen skema-initialisering.
* **Referencer til række-id'er (scannet 23/12 på produktion).** Ingen fremmednøgler, triggere eller views. `scheduled_tasks.
  inbox_kilde_id` og `recurring_tasks.inbox_on_complete` peger på `kilde_id`, ikke række-id (migreringen ændrer kun
  `bruger_id`); `scheduled_tasks.inbox_receipts` er tekst («accepted:<id>:…») uden række-id'er; `routines.inbox_policy_enc` er
  krypteret og ikke inspiceret. `db_scheduled_tasks` slår op på `bruger_id = task.owner_id AND kilde_id`, så den læser
  afhænger af at normaliseringen af producenterne (trin 1b) sker FØR eller sammen med migreringen.
* **Den ene produktionskollision** (se commit-beskrivelsen): `vaekning:vaek-run_d29e517a…`, række 209728 (legacy, `drop`,
  leveret til `autonomous-51f7d8e8…` 24/11 15:17:41) og 212469 (kanonisk, `afsluttet_af_kilde`, andet hjem). Ingen af dem er
  åben, så ingen åben forpligtelse kasseres. Forslag til review (IKKE anvendt): behold 212469 (kildeafslutningen er den
  autoritative livscyklus) og lad 209728 stå fuldt i loggen med sin leveringsevidens. Ejerens valg.


**Tilføjelser efter anden review (23/12):**

* **Erasure-kæden.** `user_erasure_jobs.cleanup_explicit_owner_rows` sletter nu `inbox_owner_migration_log WHERE owner = <kanonisk id>`
  i samme `BEGIN IMMEDIATE`/savepoint som de øvrige eksplicit-ejede lagre (kun når tabellen findes; fejl ruller alle lagre tilbage,
  retry giver 0). Loggen er nøglet på det kanoniske id, så verificerede aliaser dækkes uden resolver (som er utilgængelig efter
  tombstone). Migreringen nægter at starte/commit'e for en tombstonet ejer. **Fund:** erasure-kæden rører slet ikke `inbox_items`
  (kolonnen hedder `bruger_id`, ikke `user_id`, og to-lagrene er eksplicitte) — en brugers indbakkeposter bliver altså stående ved
  hård sletning; det er en eksisterende mangel uden for dette trin og skal afgøres særskilt. **Backups:** rsync-kopierne på
  Proxmox (`/mnt/backup-ext`) rummer loggen indtil de roterer; sletning når kun den levende database. Retention: ingen automatisk.
* **Lås og transaktion.** Lås-identiteten er databasefilen (`<db>.inbox-owner-migration.lock`, opløst sti), ikke HOME/cache-mappen;
  testet på tværs af processer og miljøer. Låsen udelukker kun samtidige migreringer. Mod almindelige producenter beskytter
  `BEGIN IMMEDIATE` (skrivelås FØR læsning, kontrol og skrivning — Pythons implicitte BEGIN kom ellers først ved første DML);
  testet: en producent-INSERT og en `users`-tilbagekaldelse under en portion får «database is locked».
* **Identitet ved commit-grænsen.** Identitetstilstand (users-rækken, krypteret ekstern id, DEK-markør) ligger i samme database; skrivelåsen
  holdes fra BEGIN til COMMIT, så en tilbagekaldelse/sletning/aliasændring ikke kan committes mellem sidste kontrol og commit — den
  venter og rammer næste portions kontrol (stop `afbrudt_identitet`) eller migreringens afslutning. Ikke serialiseret: nøglemateriale i
  keyring (uden for databasen); en nøgle der bliver ulæselig gør aliaset utilgængeligt (fail-closed) men kan slå igennem først ved næste
  kontrol. En samtidig erasure (`block_for_unknown_keys`, timeout 0,1 s) kan i en portions varighed få «database is locked» og skal prøves igen.
* **`routines.inbox_policy_enc`.** Læst gennem `read_routine_readonly(decrypt_for=owner)`: 207/207 dekrypteret, 17 nøgle/værdi-par
  i alt, alle `bool`, ingen indlejrede værdier eller strenge, 0 matcher et række-id/kilde_id. Ingen værdier gengivet.
* **Regnskab (produktion 23/12).** `i_alt` tæller ALLE medlemmer i berørte grupper: **4.119 legacy-rækker + 1 kanonisk kollisionspartner
  = 4.120**; **4.119 grupper** = 4.118 uden kollision + 1 kollisionsgruppe; faktiske mutationer hvis kollisionen løses ved at beholde 212469:
  **4.118 omskrivninger (UPDATE bruger_id) + 1 sletning (209728, fuld kopi i loggen) = 4.119**; uafklaret (som nu): 4.118 + 0. Planen
  viser tallene som `regnskab`; testen `test_regnskabet_stemmer_med_det_der_faktisk_skrives` afstemmer dem mod `anvend`.
* **Konkret kollision (212469 beholdes — Bjørns tilbøjelighed, ikke en apply-godkendelse).** Betingelsen: begge rækkers session-lineage og
  leveringsevidens skal kunne findes bagefter. Den kasserede række (`session_id`, `leveret_til_run_id`, `leveret_at`, `binding_json`,
  status) står fuldt i `inbox_owner_migration_log.row_json` og kan læses via `laes_log` (kun den autentificerede ejer); overleveren
  beholder sine felter i `inbox_items`. Testet (`..._laeses_via_ejerens_revisionssti`).
* **Baseline for de historiske sweeps (rettet).** `scripts/inbox_sweep_baseline.py` (read-only) måler **1.748** sweeps, hvoraf **1.510**
  (ikke 1.500 som jeg skrev først — jeg summerede forkert) ligger i nu beskyttede typer: digest 848, nexus 561, vaekning 33, scheduled 24,
  worktree_decision 19, agent_result 17, wakeup 5, routine_event 2, ci_svar 1; 238 i stadig fejede typer. Intet genåbnes. «aldrig leveret
  til et run» er kun en svag ledetråd (feltet blev først skrevet af alle veje 12/11): digest 848/848, nexus 428/561, øvrige 100 %. Uopfyldte
  forpligtelser undersøges særskilt pr. kildetype; baselinen ændrer intet.

## 7. Acceptkriterier og regressionstests

Måles på produktion med `inbox_backlog_audit.py` og eventbussen.

| # | Kriterium | Mål (i dag) |
|---|---|---|
| A1 | Åbne poster med terminal kilde uden afslutningskode **og uden en dokumenteret, stadig åben forpligtelse** | 0 (101). En terminal kilde kan efterlade en forpligtelse der ikke er opfyldt (3.3: `fired` uden kvitteret outbox); en sådan post må blive åben, men SKAL bære en navngiven grund og en ejer af forpligtelsen — ellers tæller den |
| A2 | Åbne forpligtende poster som den scopede visning **ikke** kan se | 0 (221 ubundne, 199 uden hjem, 124 under et andet ejer-id) |
| A3 | Forpligtende poster lukket udelukkende af tid | 0 efter ændringen |
| A4 | `udsat` uden levende vækning | 0 |
| A5 | Autonome runs med output uden forpligtende post | 0 over 7 dage |
| A6 | Rutinekørsler uden kobling bestilling↔resultat↔levering | 0 (30 kørsler, 3 uden levering) |
| A7 | Agent-kvitteringsgaten: tid fra første blokering til `inbox_ack`; ukvitterede resultater ældre end 24 t | p90 < 5 min (i dag p50 18 s men 45 feed-refs aldrig kvitteret) |
| A8 | Rekursionsdybde / dobbeltleveringer / tabte leverancer | 0 / 0 / 0 (processtop-matrix) |
| A9 | `vist_at` stemples for poster der lå i en afsendt prompt | 100 % (0 siden 21/12) |
| A10 | `inbox_gate.blocked` og `inbox.afgjort` bærer `run_id` og post-id | ja |
| A11 | Svargrænse: post efter markøren ændrer ikke igangværende tur | testet |

Regressionstests (hver mutationsprøves): `test_inbox_backlog_audit` (findes, 7), `test_regnskabet_er_udtoemmende` (findes),
`test_prompt_samling_er_skrivebeskyttet` (findes via rev3), `test_viste_poster_stemples_efter_afsendelse`,
`test_ubundet_forpligtende_post_er_synlig`, `test_gate_naegter_ikke_paa_usynlig_post`,
`test_lukkekoder_afviser_fri_tekst_for_forpligtende`, `test_alder_alene_lukker_ikke_forpligtende`,
`test_kilde_afsluttet_kraever_opfyldt_forpligtelse` (agent: acknowledged vs claimed_by_model_step; nexus: processed uden læsning),
`test_udloeb_frigiver_gate_men_lukker_ikke_posten`, `test_udsaet_er_persistent_dedupet_og_begraenset`
(5 udsættelser, 7 dage, ny begrundelse, én vækning), `test_gate_taeller_udsaettelse_som_stillingtagen`,
`test_digest_er_forpligtende_og_lukkes_ikke_af_6_timer`, `test_rutine_bestilling_og_resultat_er_samme_post`,
`test_processtop_matrix_rutine` (seks stoppunkter), `test_ingen_dobbeltlevering_rutine_og_indbakke`,
`test_hvert_autonomt_run_med_output_har_en_post`, `test_run_closure_er_informerende`,
`test_behandling_skaber_ikke_ny_post_med_samme_lineage`, `test_owner_isolation_gennem_hele_kaeden`,
`test_claim_efter_svarmarkoeren_aendrer_ikke_turen`, `test_invariant_sweeper_er_skrivebeskyttet`.

## 8. Faser (hver for sig, hver målt)

0. **Diagnostik — gennemført for kæden** (afsnit 1). Resterende: «hvorfor ikke vist» som felt i MC; `run_id` på events (A10).
1. **Synlighed** (forudsætning; **afventer valget A/B/C i 3.1**): ejer-id normaliseres (producenter + alias-bevidst læsning +
   én reviewet migrering), derefter bane/binding efter valget. Måles med A2. Ingen post lukkes.
2. **Genopret «vist»**: stempl efter afsendelse (A9). Måles først, så den gamle 6-timers fejer ikke vågner og lukker
   `digest`/`nexus` før fase 3 har flyttet dem til forpligtende.
3. **Lukkeordforråd + forpligtelsesklasser** bag runtime-flag; `digest`/`nexus` forpligtende; gate og forpligtelse skilles.
4. **`udsaet`-verbet** med persistens, loft og dedupe.
5. **Rutine-livscyklus og processtop-tests**; **autonome producenter** (`run_closure` teknisk; forpligtende post pr. run).
6. **Efterslæbet, post for post, på bevis** (afsnit 3.3): de 81 kandidater kun efter outbox-kvittering pr. tildeling; de 6 forbliver
   åbne; de 65+2 Nexus-poster efter beskedens egen tilstand (12 `pending` leveres/afgøres, 10 «processed men ulæst»
   verificeres først); de 13 `scheduled` efter at Jarvis har set dem; `wake-dc5e6c368f` og den dublerede vækning forenes;
   rutinefejlen afgøres; 10 worktree-beslutninger er et valg for Bjørn eller Jarvis.

Performance og telemetri (`inbox.registreret`-floden, `supervise`-drosling, skriveforstærkning) er et **separat spor** med egne
acceptkriterier og ændres uafhængigt af ovenstående.

## 9. Hvad jeg ikke har verificeret

* Hvorfor 3 af 30 rutinekørsler (7 dage) ingen levering har.
* Om rev3-binding er tænkt som *kun* for wake-typer, med de øvrige bevidst uden for den scopede visning (så er svaret
  en eksplicit visning for dem, ikke binding). Beslutningen er designets, ikke min.
* Svargrænsen for `claim_high_for_run` (testen findes ikke).
* Om de 10 «processed men ulæst» Nexus-beskeder er batch-markeret uden læsning (kræver `nexus_attention`-sporet).
* Fuldstændigheden af producentlisten (afledt af `kildetype=`-grep og data).
* Skriveforstærkningen i databasen (antal UPDATE pr. `registrer_kilde`-kald) — kun eventtallet er målt.
