# Indbakke trin 1b — skrivebeskyttet kortlægning af producenter, læsere og mutationsveje (23/12-2026)

Status: **kortlægning; ingen adfærdsændring.** Metode: grep/læsning af koden i `cdd2c0011` + read-only målinger på CT105.
Alt under «Verificeret» er læst i kode; «Ikke sporet» er navngivet, ikke gættet.

## 1. Det afgørende fund: to identitetsfamilier, og to skrivestier er ikke den ene

Producenterne skriver i dag **ejerens Discord-id** (`owner_user_id()` / `inbox_state._ejer_id()`), fordi læserne i
«legacy»-familien sammenligner med `_ejer_id()`. `inbox_state.normaliser_indbakke_bruger` normaliserer **mod** Discord-id'et —
altså modsat den kanoniske retning den scopede visning kræver. Trin 1b er derfor ikke «tilføj en normalisering» men «vend
retningen ét sted og gør alle læsere alias-bevidste, i den rigtige rækkefølge» (afsnit 5).

Der er **tre** INSERT-steder, ikke ét: `db_inbox.opret_eller_hent` (l. 388), `db_inbox_admission.register_occurrence`
(`INSERT … 'vaekning'`, nøgle `occurrence_key(owner, …)` indeholder ejeren, så en legacy- og en kanonisk ejer giver
FORSKELLIGE kilde_id'er og kolliderer aldrig), og `routine_pause_reconciliation` (`INSERT OR IGNORE … 'routine_event'`, ejer
`claims[0]`). En normalisering kun i `opret_eller_hent` ville efterlade de to andre.

## 2. Producenter (kald til `registrer_kilde`/`opret_eller_hent`/admission) og hvilket id de skriver

| Producent | Kildetype | `bruger_id` kommer fra | Familie |
|---|---|---|---|
| `run_guard` | afvist_run | `_ejer_id()` | Discord |
| `run_closure_gate` | run_closure/genstart-lignende | `_ejer_id()` | Discord |
| `dreaming_session` | dream | `_ejer_id()` | Discord |
| `autonomous_run_digest` | digest | `_ejer_id()` | Discord |
| `nexus_inbox`, `nexus_response_gate`, `nexus_closed_task_policy` | nexus, nexus_owner_notice | `normaliser_indbakke_bruger(_ejer_id())` | Discord (normaliserer MOD Discord) |
| `routine_diagnostics`, `routine_runner` | routine_event | `owner_user_id()` | Discord |
| `routine_inbox.project_event_to_inbox` | routine_event | `event.owner_user_id` (rutinens ejer; legacy for system-ejede) | blandet |
| `routine_pause_reconciliation` | routine_event | `claims[0]` | ikke sporet (ejer-claim fra rutinen) |
| `memory_hygiene` | proposal | `bruger_for_workspace(workspace)` → `_ejer_id()` for ejerens workspace | Discord |
| `restart_self_tools` | genstart | `_genstart_bruger_id` → fanget id, ellers `bruger_for_workspace(...)` | blandet; workspace-navn muligt |
| `agent_contract_service` | worktree_decision | `agent_worktrees.owner_user_id` | blandet |
| `scout_inbox_delivery` | agent_result | `context["user_id"]` | afhænger af kalder |
| `scheduled_inbox` | scheduled | kalderens `bruger_id` | afhænger af kalder |
| `ci_status_watch`, `central_agent_smith` | ci_svar/ci_alarm/agent_smith | `laese_bruger()` | ikke sporet |
| `decision_adherence_gate` | decision | parameter | afhænger af kalder |
| `inbox_state` (3 steder: l. 524/707/872) | generisk, flag, tool-post | tool-principalens id | autentificeret principal |
| `db_inbox_admission.register_occurrence` | vaekning | `owner` (canonical fra wake-gateway) | kanonisk |
| `self_wakeup_inbox_adapter`, `agent_wake_inbox_adapter`, `reminder_inbox_adapter` | vaekning/scheduled | `canonical_owner(...)` | kanonisk |

Målt: 4.118 legacy, 137 kanonisk, 43 workspace-navnet «bjorn» (`bruger_for_workspace`-faldet), 8 andre brugeres rækker.
Afledt: de 137 kanoniske kommer fra adapterne/admission og tool-principalen; alle `_ejer_id()`-producenter er den legacy-strøm.

## 3. Læsere

**Legacy-læsere (sammenligner mod `_ejer_id()` eller rå streng):** `inbox_view` (`bruger_id != _ejer_id()`, l. 82/488/1155),
`inbox_state` (`_ejer_id`, `bruger_for_workspace`, og ejerskabsbeviset `uid == bruger_id` — rå streng-lighed, l. 220),
`inbox_idle_waker` (`brugere_med_vaekkespor`, poll pr. bruger), `notifikationer`-ruten (`current_user_id()`),
`side_tasks` (`current_user_id()`/`background_attention._owner_user_id()`), `background_attention.hent(owner)`,
`inbox_tools` (`hent`), `chat_inbox`-ruten, `nexus_observability`, `paid_lane_guard`.

**Kanoniske læsere (kræver kanonisk, fail-closed):** `inbox_binding.scoped_items`/`current_inbox_scope`, `inbox_view_scope`,
`inbox_gate` (`canonical_owner(bruger_id) != scope.owner_id`), `db_scheduled_tasks` (l. ~288), `db_routine_inbox._verify_canonical_inbox_row`,
adaptere (`agent_wake`, `self_wakeup`, `reminder`).

Konsekvens: en post under Discord-id'et ses af legacy-læserne men ikke af den scopede visning/gaten/adaptere; en post under det
kanoniske id omvendt. Begge familier lever side om side — det er årsagen til de 121 usynlige åbne poster.

## 4. Mutationsveje (hvem ændrer en række, og hvordan de finder den)

| Operation | Kaldere | Finder rækken via |
|---|---|---|
| lookup/upsert/dedup | `opret_eller_hent` (UNIQUE bruger_id,kildetype,kilde_id; `INSERT OR IGNORE`), `register_occurrence` (bruger_id,kilde_id), `routine_pause_reconciliation` | rå `bruger_id` |
| afgørelse `afgoer` | `inbox_state`, `side_tasks`, `nexus_closed_task_policy`, `central_agent_smith`, `notifikationer`-ruten | `(bruger_id, kilde_id)` — **en kanonisk kalder finder ikke en legacy-række** |
| genåbning / beskrivelse | `inbox_state` (`genaabn_af_kilde`, `opdater_beskrivelse`) | rå `bruger_id` |
| gate-påmindelse | `inbox_gate` → `noter_paamindelse` | scopet (kanonisk) |
| udløb/frist | `decision_adherence_gate` (`saet_udloeb`), `approval_expiry_daemon` (`fej_udloebne`, 6-timers-fejeren) | række-id / pr. type (alle ejere) |
| «vist» | `inbox_vist` (`marker_vist`, kun med flag) | række-id'er fra registreret sektion |
| levering | `inbox_idle_waker` (`noter_leveret_til_run`), `agent_result_inbox` (`claim_high_for_run`) | rå `bruger_id` |
| kilde færdig | `background_attention`, `agent_contract_service` (`meld_kilde_faerdig`) | rå `bruger_id` |
| claim/accept/settle/rebind | `db_inbox_admission`, `db_inbox_decisions`, `db_inbox_source_lifecycle`, `db_routine_inbox.accept/settle_inbox_run`, adaptere | række-id + binding + ejer-claim |
| scheduled | `db_scheduled_tasks` (`WHERE bruger_id = task.owner_id AND kilde_id`) | `owner_id` fra opgaven |
| reparation | `inbox_legacy_repair` (1 UPDATE) | kanonisk ejer |
| migrering | `inbox_owner_migration` (UPDATE `bruger_id`; DELETE af loser) | digest-bundet plan |

Referencer til række-id'er fra andre tabeller: **ingen** (se spec 6b); `routines.inbox_policy_enc` er læst gennem den autoriserede
read-only dekrypteringsvej: **207 af 207 rutiner dekrypteret, 0 fejl; 17 nøgle/værdi-par i alt, alle `bool`; ingen indlejrede
værdier, ingen strenge; 0 værdier eller nøgler matcher et inbox-række-id eller kilde_id.** Koden bekræfter formen: politikken er
`_DEFAULT_INBOX_POLICY` (12 bool-nøgler) + ejerens præference + en bruger-leveret `dict` (API-skemaet tillader
vilkårligt indhold, så skemaet alene beviser det ikke — målingen gør). Ingen værdier er gengivet her.

## 5. Rækkefølge: normalisering, alias-bevidst læsning og migrering

Mål: hverken miste synlighed eller skabe nye legacy-rækker eller nye kollisioner under overgangen. Hvert trin er for sig
deploybart, reversibelt (flag) og målbart; **intet er aktiveret.**

1. **Alias-bevidste opslag og læsning FØRST, ingen skriveændring.** Et fælles hjælpepunkt i `db_inbox` (`ejerkandidater(bruger_id)`
   = kanonisk + verificerede aliaser, fra `inbox_identity`) bruges af ALLE opslag/mutationer der i dag matcher rå `bruger_id`
   (`hent`, `afgoer`, `genaabn_af_kilde`, `opdater_beskrivelse`, `noter_*`, `marker_vist`, `meld_kilde_faerdig`, dedup-opslaget i
   `opret_eller_hent`/`register_occurrence`, ejerskabsbeviset i `inbox_state`). Dermed finder en kanonisk kalder en legacy-række
   (ingen «ikke fundet», ingen dobbeltpost), og en legacy-kalder finder en kanonisk række. Autorisation er uændret: kandidatmængden
   er det VERIFICEREDE alias-sæt for den kaldende identitet, aldrig bredere (negative tests: workspace-navn, andres id'er, tilbagekaldt alias).
   Pris: en resolver pr. opslag; til ikke-autoritativ opslags-orientering må den korte cache bruges, mens ejerskabs-/autorisationsbeslutninger er friske.
2. **Skriv-normalisering i ÉN funktion, brugt af alle tre INSERT-steder.** Ny række → kanonisk ejer hvis identiteten er verificeret;
   ukendt/tvetydig/workspace-navn → uændret + tæller/log (aldrig et gæt, aldrig afvisning af en systempost). Fordi trin 1 først
   har gjort dedup-opslaget alias-bevidst, gentager en producent aldrig en eksisterende legacy-post som en ny kanonisk (ingen nye
   kollisioner); kun genuint nye poster lander kanonisk. Fra dette trin skabes ingen nye legacy-rækker. `normaliser_indbakke_bruger`
   vendes samtidig til kanonisk retning (i samme commit som læserne i trin 1, bag samme flag).
3. **Observér** (en dags tid): dry-run mod produktion; legacy-tallet må kun falde, kollisionsgrupper må ikke vokse; tæller for
   «ukendt ejer ved skrivning» skal være nul for ejerens strøm.
4. **Migrer** (først efter særskilt godkendelse): planen over de resterende legacy-rækker med eksplicitte kollisionsløsninger; `BEGIN IMMEDIATE`
   gør at producenter ikke kan interleave; efter trinnet er `rest(owner)` = 0.
5. **Først derefter** kan ejerbanen/den scopede visning gøres til den eneste synlighedsvej, og alias-bevidstheden i læserne kan
   fjernes eller bevares som fail-closed forsvar. Rækkefølgen 1→2→4 sikrer at hver mellemtilstand er synlig i begge familier.

Hvorfor ikke 2 før 1: en producent der skriver kanonisk mens en eksisterende legacy-post for samme kilde endnu ikke findes
alias-bevidst, opretter en dublet (UNIQUE er pr. bruger_id) — det ville SKABE de kollisioner migreringen bagefter skal afgøre.
Hvorfor ikke 4 før 2: producenterne ville bare fortsætte med at skrive nye legacy-rækker.

## 6. De tidligere ikke-sporede kaldesteder — nu fulgt til bunds (24/12, ingen antagelser om ejeridentitet)

| Kaldested | `bruger_id` er | Bevis (kode) | Konsekvens |
|---|---|---|---|
| `ci_status_watch` (ci_svar, ci_alarm), `central_agent_smith` (agent_smith) | `laese_bruger()` = **`canonical_owner(current_user_id())`**, ellers `''` | `inbox_state.laese_bruger` (l. 366) | **Kanonisk allerede.** Ingen principal → `''` → ingen post (ikke et gæt). Blandt de 137 kanoniske rækker. |
| `routine_pause_reconciliation` | `claims[0]` = JWT-`sub`, krævet lig `current_user_id()` OG lig `intent.principal` og `event.owner_user_id`, med `canonical_generation > 0` | `routine_pause_transaction._claims` | Principalen i et verificeret HTTP-token; den bærer en canonical_generation, dvs. et kanonisk bruger-id. **Ikke antaget, men læst**: ingen normalisering nødvendig, men det er den eneste INSERT der kører i en fremmed transaktion (`INSERT OR IGNORE`, BEGIN IMMEDIATE) — alias-dedup må ikke tilføjes her uden at holde transaktionen. |
| `scout_inbox_delivery` (agent_result) | `surface.context["user_id"]` = **rå `current_user_id()` fanget ved spawn** | `agent_runtime_spawn` l. 221-228 | **Blandet**: kan være Discord-id (kanal) eller kanonisk (token). Kun for `legacy_unscoped` runs (kontraktbundne leverer via outbox). Kandidat til skrive-normalisering. |
| `scheduled_inbox.registrer_fyret_opgave` | kalderens `bruger_id` | **ingen produktionskaldere** (kun `tests/test_scheduled_inbox.py`, `test_scheduled_tasks.py`) | Død sti i produktion; de 24 historiske `scheduled`-sweeps kom fra `reminder_inbox_adapter`/admission (kanonisk). Ingen normalisering nødvendig, men må ikke genindføres uden. |
| `restart_self_tools._genstart_bruger_id` | fanget `user_id`, ellers `bruger_for_workspace(current_workspace_name())`, ellers `bruger_for_workspace("bjorn")` | l. 424-438 | **Kan blive Discord-id eller tom**; workspace-navn oversættes til `_ejer_id()` (Discord) — ikke aldrig workspace-navnet. Skrive-normalisering påkrævet. |
| `inbox_state` (3 INSERT-veje) | tool-principalens id | `_autentificeret_bruger_matcher` | Rå `current_user_id()` — hvad tokenet bærer. |

Lærdom: «Discord-strømmen» er snævrere end jeg skrev i afsnit 2: CI/Agent Smith og adapterne er allerede kanoniske. Den legacy-strøm
der skal normaliseres er `_ejer_id()`-producenterne (`run_guard`, `run_closure_gate`, `dreaming_session`, `autonomous_run_digest`,
nexus, `routine_diagnostics`/`routine_runner`, `memory_hygiene`, genstart) plus scout/genstart-faldene.

## 7. Status for trin 1b (24/12)

**Del 1 — alias-bevidste opslag: BYGGET, flag `inbox_alias_laesning`, standard SLUKKET** (`core/runtime/db_inbox_alias.py`).
Dækker i `db_inbox`: lookup (`hent`, `nyeste_for_kilde`), dedup (`opret_eller_hent`), mutation (`afgoer`, `genaabn_af_kilde`,
`opdater_beskrivelse`, `noter_paamindelse`/`nulstil_*`, `noter_vaekning`/`nulstil_vaekning`, `saet_udloeb`, `kraev_laesning`,
`noter_leveret_til_run`, `meld_kilde_faerdig`, `marker_vist`), lister/claim (`liste`, `liste_aktiv`, `claim_high_for_run`) og
ejerskabsbeviset i `inbox_state`. Regler: præcist match vinder; kandidater er kun fersk, to-vejs-verificerede aliaser af samme
person; flere match = «ikke fundet» (logges/tælles), aldrig et valg; workspace-navne, andre brugere og tilbagekaldte/slettede/ukendte
identiteter udvider intet; ingen scope-, binding- eller sessionregel er rørt.

**Claim/ack bruger rækkens egen ejer.** `claim_item`/`_ack`/`_read`/`deliver` (admission, source_lifecycle, decisions) arbejder på en
claim/post-dict hvis `bruger_id` er læst FRA rækken; de tager ikke kaldets identitet og er derfor ikke udvidet. Alias-bevidstheden sker
ved opslaget af posten, ikke ved claim/ack — så den kan ikke vælge en anden række end den kalderen allerede har fundet.

**Ikke dækket i del 1 (bevidst):** den scopede visning (`inbox_binding.scoped_items`) og gaten (de skal ikke se ubundne legacy-poster
før ejerbanen/migreringen), `brugere_med_vaekkespor`/idle-waker-poll, `db_scheduled_tasks` (owner_id-opslag), `register_occurrence`
(nøglen indeholder ejeren, så ingen kollision), `routine_pause_reconciliation`.

**Åbent:** kost af resolveren pr. miss er ikke målt på produktion (kun ved aktivering); «ukendt ejer»-tælleren (`db_inbox_alias.tael`) er
ikke eksponeret i Mission Control endnu; 43 rækker under «bjorn» er ikke et alias og røres ikke.

## 8. Del 2 — kanonisk skrivning (24/12): BYGGET, flag `inbox_kanonisk_skrivning`, standard SLUKKET

Ét sted: `db_inbox.opret_eller_hent` → `db_inbox_alias.skrivende_ejer`. Virker KUN når `inbox_alias_laesning` også er tændt.
1. Findes posten (eget id eller ét verificeret alias) → den eksisterende ejer (dedup). 2. Tvetydig (flere aliaser, ikke eget id) → **ingen
række oprettes**; typet fejl `tvetydig_ejer`. 3. Ny post og kaldets id er et to-vejs-verificeret alias af en aktiv kanonisk bruger → det
kanoniske id. 4. Alt andet (workspace-navn, ukendt, tilbagekaldt, ensrettet alias, andre brugere) → uændret og talt (`ukendt_ejer`,
`skrevet_uaendret`); en systempost afvises aldrig, og ejeren gættes aldrig. De to øvrige INSERT-steder er allerede kanoniske (admission)
eller kører i en fremmed transaktion med et token-bundet kanonisk id (pause-reconciliation) og er bevidst urørt.

**Rollback/recovery (testet, `tests/test_db_inbox_kanonisk_skrivning.py`):**
* **Rækkefølge: skrivning slukkes FØR læsning.** Efter `skriv=off, laes=on` ser både legacy- og kanoniske læsere alle rækker, nye nøgler skrives
  igen under legacy-id'et, eksisterende nøgler dedupliceres (ingen dubletter), og en forpligtelse lukkes præcis én gang uanset hvem der lukker.
* **Forkert rækkefølge (læsning slukket efter kanonisk skrivning)** giver et dokumenteret *synlighedstab*, ikke et datatab: rækker skrevet kanonisk
  kan en ren legacy-læser ikke se; kanoniske læsere ser dem; en genskrivning fra en legacy-producent uden alias-dedup opretter en dublet. Tændes
  begge flag igen, er dubletten en eksplicit kollision som migreringen afgør — ikke en stille skade. Konsekvens for driften: slå aldrig
  `inbox_alias_laesning` fra så længe der findes kanonisk skrevne rækker, før migreringen er gennemført eller rækkerne er migreret tilbage.
* Normalisering udvider ikke authority: andre brugeres id'er er uændrede, og en bruger ser aldrig en andens række via normaliseringen.

**Observation (trin 3):** `db_inbox_alias.tael` tæller `alias_brugt`, `tvetydig`, `ukendt_ejer`, `skrevet_kanonisk`, `skrevet_uaendret`. De er
procesinterne og ikke endnu eksponeret i Mission Control — det skal på plads før aktivering, ellers har observationstrinnet intet at måle på.
