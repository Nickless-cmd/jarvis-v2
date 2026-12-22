# Indbakkens behandlingskontrakt — revision og design

Status: **forslag, intet bygget ud over et skrivebeskyttet revisionsværktøj.** 22/12-2026.
Bygger på `2026-10-03-indbakke-som-kontrolflade-design.md` (Opgave 1-14) og
`inbox-source-decision-contract.md`. Den spec er kontrakten for hvordan indbakken virker; dette dokument
foreslår kun det der mangler **ovenpå den**.

**Ingen masseafslutning.** Hver post i efterslæbet afgøres på sit eget bevis (afsnit 8, fase 5). Alder alene
afslutter ingen forpligtelse.

## 0. Rettelser til min egen første revision

To påstande i min første, mundtlige revision var forkerte og er rettet her:

1. «`kraever_handling` er 0 på alle poster, så gaten har intet at håndhæve.» **Forkert.** Koden nulstiller
   flaget når posten afsluttes (`db_inbox.py` ved hver `UPDATE … kraever_handling = 0`), så 0 i tabellen
   beviser intet om fortiden. Eventbussen viser at kæden lever: 14 dage, `inbox_gate.blocked` 313,
   `inbox_gate.reminded` 14, `inbox_gate.fail_open` 91, `inbox.afgjort` 249.
2. «Rutinerne leverer ikke til indbakken.» **Halvt forkert.** `routine_event`-poster findes (8 siden oktober),
   men bærer diagnostik/blokeringer, ikke resultatet. Resultatet går til `routine_deliveries`.

## 1. Evidens — efterslæbet (226 åbne poster, produktionsdatabasen 22/12 ca. 22:00)

Reproducér med `python scripts/inbox_backlog_audit.py` (skriver aldrig; tests i
`tests/test_inbox_backlog_audit.py`).

| kildetype | antal | klasse | ældste | bevis |
|---|---:|---|---:|---|
| `vaekning` (origin `agent-wake`) | 88 | **kilde terminal, post åben** | 34 t | alle 88 `agent_wait_contracts.status='fired'`; ingen `vist_at`, ingen claim |
| `scheduled` | 13 | **kilde terminal, post åben** | 113 t | ingen række i `scheduled_tasks` (kilden findes ikke); indholdet er forældede «MÅL OOM igen»-opgaver fra 18/12 |
| `nexus` | 65 | ikke vist | 119 t | eksterne ChatGPT-opfølgninger til Bjørn, delvis `high`; kilde-tilstand ukendt |
| `nexus` | 2 | behandlet uden afslutning | 104 t | leveret/claimet til et run, aldrig afgjort |
| `digest` | 23 | ikke vist | 34 t | autonome referater, alle med `session_id` |
| `vaekning` (øvrige) | 17 | ikke vist | 400 t | bl.a. «Eftermiddagsmedicin: 50 mg ritalin» (18/12) og et gammelt selv-vækningsløfte (6/12) |
| `worktree_decision` | 10 | ikke vist | 31 t | |
| `genstart` | 4 | ikke vist | 406 t | |
| `run_closure` | 2 | ikke vist | 48 t | |
| `routine_event`, `wakeup` | 1+1 | ikke vist | 58 / 404 t | |

Tværgående fund på de 226: `vist_at` sat på **0**; `sidste_vaekning_at` og `sidste_paamindelse_at` på **0**; ingen
`claim_token`/`admitted_run_id`; kun 2 har `leveret_til_run_id`. Ingen ligger som «vist uden stillingtagen».

Hvad dette **beviser**: 101 af 226 har en terminal eller forsvundet kilde mens posten står åben (lukningen
fra kilden mangler). 123 er aldrig kommet i en prompt.

Hvad det **ikke** beviser (og må måles før noget lukkes):

* *Hvorfor* de 123 aldrig blev vist. Visningen lukker fra uden for en request (scope-før-optælling,
  `inbox_view_scope`), så jeg kan ikke bygge den offline. Kandidater: kilde-filtrering/autoritet, cap på 8 linjer
  pr. sektion med ældste først (Opgave 10), at autonome runs slet ikke får sektionen
  (`inbox_prompt_section` returnerer `None` når `is_autonomous()`), eller 3500-tegns-loftet.
* Om de 88 fyrede agentvækninger faktisk blev behandlet af Jarvis. Der er svar i oprindelsessessionerne efter
  `fired_at`, men det er for svagt (en levende session svarer altid). Kun `leveret_til_run_id`/receipts er bevis.
* Hvorfor 3 af 30 rutinekørsler (7 dage) ingen levering har.

Historisk lukning, som er relevant for princippet «alder alene»: 1.706 poster er lukket med grunden
*«informerende post — vist og udsat efter 6 timer»*. Reglen tæller fra `vist_at` og rører aldrig en post der ikke er
vist (Bjørn 21/10: «du kan sku da ikk bare feje dem uden og læse dem!»). Den er altså allerede i tråd med
princippet for det der ikke er vist. Svagheden er den modsatte: en `digest` (autonomt referat) er **ikke**
bare information — den er en formidlingsforpligtelse over for ejeren — men lukkes som `drop` efter 6 timer uden at
en stillingtagen er registreret.

Uafhængigt fund: `inbox.registreret` blev skrevet **978.813 gange på 14 dage** (≈70.000/dag). Det er en
hændelsesflod, ikke trafik, og koster databaseskrivninger. Skal undersøges separat (fase 0).

## 2. Kortlægning — hvad der findes (genbruges)

| Behov | Findes allerede | Sted |
|---|---|---|
| Registrering, idempotens | `registrer_kilde` → `opret_eller_hent` på `(bruger_id, kilde_id)`; `payload_hash` | `inbox_state.py`, `db_inbox.py` |
| Tilstande | `aaben`, `done`, `drop`, `afsluttet_af_kilde`, `afgjort`, `udloebet`; genåbning `genaabn_af_kilde` | `db_inbox.py` |
| «Set» | `vist_at` stemples af `marker_vist` for præcis de poster prompten viste | `db_inbox.marker_vist` |
| Claim/lease/binding | `admission_state` (`unassigned/bound/terminal`), `claim_token`, `claim_epoch`, `claim_expires_at`, `admitted_run_id`, `binding_json`, `source_*_ack` | `inbox_binding.py`, `db_inbox.py` |
| Levering til run | `leveret_til_run_id`, `leveret_at`, `noter_leveret_til_run` | `db_inbox.py` |
| Gatende post | `kraever_handling`, `bloker`; opgradering `kraev_laesning`; frist `expires_at` | `db_inbox.py`, `inbox_gate.py` |
| To-trins gate | trin 1 påmindelse (`paamindelser`), trin 2 nægter mutation; fail-open ved DB-fejl | `inbox_gate.py` |
| Afgørelser | `done`/`drop` under durabel fence, `needs_reconcile` | `inbox_decisions.py` |
| Vækning | `inbox_idle_waker`, `wake_gateway`, `sidste_vaekning_*`; kun verificerede Jarvis-poster | `inbox_idle_waker.py` |
| Kilde-adaptere | rutiner, planlagte, tilbagevendende, påmindelser, agentresultater, agentvækninger, Nexus, selv-vækning, baggrundsjob, side-tasks, scout, task-continuation, living-executive, feedback | `core/services/*_inbox_adapter.py` |
| Autonomt referat | `digest` → chat-besked i sidste aktive samtale **og** indbakkepost; pinger ikke | `autonomous_run_digest.py` |
| Rutine-leveringshistorik | `routine_deliveries` (kanal `auto`/`desk`, 220 rækker) | `db_routines.py` |
| Ejer-isolation, lineage | `bruger_id`, `verificeret_ejer`, `oprettende_run_id`, `inbox_binding` | |
| Observerbarhed | `inbox.registreret`, `inbox.afgjort`, `inbox_gate.*`, MC-visning | `inbox_view*.py` |

Låste beslutninger der gælder videre (fra den eksisterende spec): Opgave 8 (udløb som beregnet tilstand + fejer,
kun for poster der kan gate), Opgave 9 (indholdsregel nedgraderer ved lukning), Opgave 10 (8 linjer pr. sektion,
ældste først), Opgave 11 (30 dages læse-retention, ingen sletning), Opgave 13 (prosa-løfter er et navngivet fravalg).
Og Bjørns regel 5/10-2026: indbakken siger «der er noget nyt» uden at dumpe indhold i chatten.

## 3. Behandlingskontrakten

### 3.1 Ingen nye tilstande, men et lukket ordforråd for *hvorfor*

Statusværdierne bevares. Nyt er et kontrolleret ordforråd i `afgjort_grund` (i dag fri tekst; «kvitteret» 1.068,
«kilden meldte exit 0» 628, …), som en forpligtelses-post kun må lukkes med:

| Kode (præfiks i `afgjort_grund`) | Betydning | Kræver bevis |
|---|---|---|
| `behandlet:<run_id>` | Jarvis har arbejdet på den | run-id der findes og tilhører ejeren |
| `leveret:<ref>` | ejeren har fået indholdet | `routine_deliveries.delivery_id`, notifikations-id eller besked-id |
| `erstattet_af:<post_id>` | en nyere post dækker den | post i samme `lineage` |
| `irrelevant:<begrundelse>` | Jarvis har vurderet og begrundet | fritekst ≥ 20 tegn, gemmes |
| `kilde_terminal:<kilde>=<tilstand>` | kilden er afsluttet/væk **og** intet krævede levering | kilde-opslag |
| `semantisk_udloeb:<bevis>` | indholdet er forældet af en senere kendsgerning, ikke af tid | reference til det der gør den forældet |

`udloebet` (tid) forbliver kun for poster der **ikke** bærer en leveringsforpligtelse (se 3.3).

### 3.2 Forpligtelsesklasser

Kildetypen afgør klassen, ikke et nyt felt: **informerende** (orientering, genstart-note), **forpligtende**
(agentresultater, rutineleverancer, `digest`/referater, `nexus` til ejeren, påmindelser, `scheduled`, selv-vækning),
**gatende** (`kraever_handling`/`bloker`). Kun *informerende* må lukkes af tid efter visning. Det er allerede
reglen; ændringen er at `digest` og de øvrige forpligtende typer flyttes ud af «informerende».

### 3.3 Gate og forpligtelse skilles

Opgave 8 lader en gatende post **udløbe** (`udloebet`, frist 30 dage, `_FRIST_DAGE`) så den ikke låser mutationer for evigt. Det er rigtigt for
*gaten* og forkert for *forpligtelsen*: udløbet lukker i dag begge. Forslag: ved fristens udløb **frigives gaten**
(`kraever_handling=0`, ingen mutationsblok), men posten forbliver `aaben` med mærket «forfalden» og kommer tilbage
i visningen med forrang. Forpligtelsen lukkes kun med en kode fra 3.1.

## 4. Obligatorisk stillingtagen — kæden, og hvor den knækker

| Led | I dag | Hul |
|---|---|---|
| Producent | poster oprettes med `kraever_handling=0`; kun `kraev_laesning` opgraderer, når en vækning ikke kunne starte fordi samtalen var aktiv; `bloker` sættes af enkelte producenter | forpligtende typer (referat, rutinelevering) bliver aldrig gatende af sig selv |
| Gate | trin 1 påmindelse, trin 2 nægter mutation; `paamindelser` durabelt | fail-open 91 gange / 14 dage: DB-fejl slipper igennem og efterlader intet spor på posten |
| Prompt | `inbox_prompt_section`: 8 linjer/sektion, 3500 tegn, `decision` udeladt, **intet i autonome runs** | en forpligtende post kan stå ude af visningen uden at nogen tæller det (`_skjult`-tællerne når ikke Mission Control) |
| Beslutning | `done` eller `drop` | **der findes ingen «udsæt»**. Jarvis må vælge mellem at lukke og at ignorere |
| Persistens | `paamindelser`, `sidste_paamindelse_*`, `sidste_vaekning_*` | ingen begrundelse og intet næste vurderingspunkt |
| Genvurdering | idle-waker for verificerede Jarvis-poster | gælder kun poster med `kraever_handling`; ikke-gatende, forpligtende poster vækkes aldrig |
| Afslutning | `afgoer()` nulstiller flaget | grund er fri tekst |

Forslag:

* **Ny beslutningsverbum `udsaet(post, grund, naeste_vurdering)`** ved siden af `done`/`drop`, under samme fence i
  `inbox_decisions`. Gaten tæller en udsættelse som stillingtagen. *Næste vurderingspunkt* gemmes **uden ny kolonne**
  som en selv-vækning (`self_wakeup_inbox_adapter`) der refererer posten (lineage), og posten bærer
  `afgjort_grund='udsat:<grund>'` uden at lukkes. Findes der ikke en levende vækning for en udsat post, er det en
  invariant-overtrædelse (se 6).
* **Ikke obligatorisk øjeblikkelig levering.** Stillingtagen er tre valg: *samme tur*, *næste naturlige tur*,
  *selvstændig vækning* (= `udsaet`). Valget afhænger af den fælles aktivitet; runtime håndhæver kun at der er et valg
  og en begrundelse.
* **Producentregel:** forpligtende typer registreres med en `stillingtagen_senest`-semantik via den eksisterende
  `expires_at`-frist, men **frigiver kun gaten** (3.3). Ellers uændret.
* **Autonome runs:** de får ikke sektionen i dag. De får i stedet en kort, begrænset liste over forpligtende poster
  de selv har skabt lineage til, så et run kan se at dets eget resultat er registreret (afsnit 5).

## 5. Rutiner og autonome runs som producenter

### 5.1 Workspace-rutiner

Bestilling ved forfald og resultat ved afslutning skal være **to hændelser på samme post**, ikke to forpligtelser:

* `kilde_id = routine:<routine_id>:run:<run_id>` (idempotent, eksisterende `opret_eller_hent`).
* Ved forfald/admission: posten oprettes `aaben` (bestillingen). Den eksisterende rutine-admission («user routines
  must execute via canonical inbox admission») bruger allerede indbakken — fortsæt dér.
* Ved afslutning: samme post **opdateres** (ikke en ny): resultatreference = `delivery_id` fra `routine_deliveries`,
  `importance` efter udfald. Den lukkes først med `leveret:<delivery_id>` eller `udsat`/`irrelevant`.
* `routine_deliveries` bevares som leveringshistorik. Dobbeltlevering undgås ved at **indbakken kun bærer en
  «der er noget nyt»-linje med reference**; indholdet ligger som i dag i leveringen (Bjørns regel 5/10).
  Idempotens: `(run_id, kanal)` findes allerede; indbakkeposten deler `run_id`.

### 5.2 Autonome producenter (fra kode og data; ikke bevist udtømmende)

| Producent | Skriver i dag | Bærer posten en behandlingsbar leverance? |
|---|---|---|
| heartbeat / autonome sessioner | `run_closure` (168), `digest` (885) | `run_closure`: **nej** — kun «Run X efterlod N ucommittede filer», ingen `output_sti` (alle 168). `digest`: ja, referatet |
| side-tasks | `side_task`, `vaekning` (origin `side-task-inspect`) | delvis |
| agenter | `agent_result`, `vaekning` (origin `agent-wake`), `worktree_decision` | resultat ligger i outbox; posten er en vækning |
| rutiner | `routine_event` (diagnostik) + `routine_deliveries` | resultatet er ikke koblet til posten |
| baggrundsanalyser / vagter | `background_attention` (266), `baggrundsjob_vagt` | afhænger af producent |
| drømme, tilbagevendende | `dream` (44), `recurring` (41) | referat |
| Nexus | `nexus` (787) | ja, ejer-relevant |
| afviste runs | `afvist_run` | teknisk |

`run_closure` er en **teknisk afslutningsregistrering** og skal mærkes sådan (informerende klasse), så den hverken
tæller som leverance eller støjer. Leverancen er referatet (`digest`). Hul: referatet skrives direkte som chatbesked
**og** som post, men posten lukkes af tid; der er ingen registreret stillingtagen til hvad der integreres, handles på
eller formidles.

Runtime-kontrakt (efterprøvelig): *hvert autonomt run der slutter med output eller ændringer har præcis én
forpligtende post med lineage til run-id*. Mangler den, er det en invariant-overtrædelse (6).

## 6. Beskyttelse og observerbarhed

| Trussel | Eksisterende værn | Tilføjes |
|---|---|---|
| Rekursive sløjfer | autonome runs får ikke sektionen; `oprettende_run_id` | test: behandling af en post må ikke skabe en post med samme lineage (dybde ≤ 1) |
| Dobbeltlevering | `kilde_id`-idempotens, `payload_hash`, `(run_id, kanal)` | test: samme run leverer via rutinekanal og indbakke → præcis én formidling til ejeren |
| Sultning af gamle poster | ældste først | **aldersboost** i rangordningen for forpligtende poster; `_skjult`-tæller vist i MC |
| Ubegrænset kontekst | 8 linjer/sektion, 3500 tegn | uændret; forpligtende forfaldne poster får forrang inden for loftet |
| Gentagne vækninger | `sidste_vaekning_*`, `paamindelser` | loft pr. post og pr. døgn, logget |
| Efter svarmarkøren | prompten bygges ved turens start | poster der ankommer efter `final_answer`-markøren persisteres og tages ved næste beslutningspunkt; **test** at en post der registreres midt i en tur ikke ændrer den igangværende turs svar |
| Fail-open i gaten | slipper igennem ved DB-fejl | skriv et spor på posten (`inbox_gate.fail_open` har i dag kun bus-eventet) |

**Invarianter** (kontrolleres af en skrivebeskyttet sweeper + MC, aldrig af en lukker):
1. En åben forpligtende post er enten *vist* inden for N timer, eller dens manglende visning har en registreret årsag
   (`filtreret`, `cap`, `autonomt_run`, `scope`).
2. En `udsat` post har en levende vækning.
3. En post hvis kilde er terminal har en afslutningskode eller en åben afvigelsesmarkering.
4. Hver forpligtende post har lineage til oprindelig session, run og evidens.

**Mission Control** viser kæden pr. post: *modtaget → vist (hvilken tur) → stillingtagen (hvem/hvornår/hvilket valg)
→ udsat (grund, næste punkt) → leveret (reference) → afsluttet (kode)*, og et «hvorfor ikke vist»-felt. Kilden er
eksisterende felter og `inbox.*`-events; ingen ny sandhed.

## 7. Acceptkriterier (målbare) og regressionstests

Kriterierne måles på produktion med `inbox_backlog_audit.py` + eventbussen.

| # | Kriterium | Mål |
|---|---|---|
| A1 | Åbne poster med **terminal kilde** | 0 uden afslutningskode (i dag 101) |
| A2 | Åbne forpligtende poster aldrig vist, ældre end 24 t, **uden registreret årsag** | 0 (i dag ukendt: 123 aldrig vist) |
| A3 | Forpligtende poster lukket **udelukkende af tid** | 0 (`afgjort_grund` må ikke være `…udsat efter N timer` for forpligtende typer) |
| A4 | Udsatte poster uden levende vækning | 0 |
| A5 | Autonome runs med output/ændringer uden forpligtende post | 0 over 7 dage |
| A6 | Rutinekørsler (7 d) uden kobling mellem post og levering | 0 (i dag 30 kørsler, 8 `routine_event` siden oktober) |
| A7 | `inbox.registreret`-events pr. døgn | < 5 % af i dag (≈70.000) |
| A8 | Rekursionsdybde, dobbeltleveringer | 0 / 0 |
| A9 | Tillægs-API-last pr. tur fra indbakkeoptælling | ≤ 5 ms median (må ikke vokse; målt mod den profil vi lige har rettet) |

Regressionstests (hver skal fejle når adfærden slås fra — mutationsprøves):
`test_inbox_backlog_audit` (findes), `test_lukkekoder_afviser_fri_tekst_for_forpligtende`,
`test_alder_alene_lukker_ikke_forpligtende`, `test_udloeb_frigiver_gate_men_lukker_ikke_posten`,
`test_udsaet_kraever_grund_og_vaekning`, `test_gate_taeller_udsaettelse_som_stillingtagen`,
`test_rutine_bestilling_og_resultat_er_samme_post`, `test_ingen_dobbeltlevering_rutine_og_indbakke`,
`test_hvert_autonomt_run_med_output_har_en_post`, `test_run_closure_er_informerende`,
`test_behandling_skaber_ikke_ny_post_med_samme_lineage`, `test_post_efter_svarmarkoeren_persisteres`,
`test_invariant_sweeper_er_skrivebeskyttet`.

## 8. Faser (hver for sig, hver målt)

0. **Diagnostik, intet skrives.** (a) «hvorfor ikke vist» pr. åben post, målt *inde i* en rigtig visning og logget;
   (b) find kilden til de 978.813 `inbox.registreret`; (c) hvorfor 3/30 rutinekørsler uden levering;
   (d) invariant-sweeper som ren rapport. Revisionsværktøjet er første trin og er klart.
1. **Lukkeordforråd + validator** bag runtime-flag, kun for forpligtende typer; gammel adfærd uændret når flaget er
   fra. Ingen ændring af eksisterende rækker.
2. **`udsaet`-verbet** + gate der tæller det + vækning-baseret næste vurderingspunkt. Gate frigives ved frist uden
   at lukke posten (3.3).
3. **Rutine-livscyklus**: bestilling og resultat på samme post; reference til `routine_deliveries`.
4. **Autonome producenter**: `run_closure` mærkes teknisk; forpligtende post pr. run med output; completeness-test
   mod listen over autonome sessionspræfikser.
5. **Efterslæbet, post for post, på bevis**:
   * 88 fyrede agentvækninger: kildens terminal-tilstand + `leveret_til_run_id`/receipt afgør `behandlet:` eller
     «forblev uleveret» (så leveres den). Kræver at fase 1 findes.
   * 13 `scheduled`: kilden findes ikke → `kilde_terminal`, men først efter at Jarvis har set dem (de er målopgaver
     om OOM; indholdet kan være dokumentation).
   * 65+2 `nexus` til ejeren: **ikke** terminal og ikke forældede; de skal vises og afgøres.
   * 23 `digest`: formidles/afgøres som referater.
   * øvrige 17+10+4+2+1+1: individuelt.

## 9. Hvad jeg ikke har verificeret

* Hvorfor de 123 ikke blev vist (kræver måling inde i en request).
* Om en `wake`-claim/receipt findes for de 88 (felterne `source_*_ack` er sat på alle 226 og kan være standardværdier).
* Fuldstændigheden af producentlisten (afledt af `kildetype=`-grep og data, ikke af et bevis).
* `routine_deliveries.status` for de 3 kørsler uden levering.
* Hændelsesfloden `inbox.registreret`s årsag.
