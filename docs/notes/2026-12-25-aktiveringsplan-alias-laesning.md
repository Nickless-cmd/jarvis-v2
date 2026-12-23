# Aktiveringsplan — KUN alias-læseflaget `inbox_alias_laesning` (rev. 2: forudsætninger afklaret; afventer Bjørns operationelle go)

Uden for planen og fortsat SLUKKET: `inbox_kanonisk_skrivning`, migrerings-apply, ejerbanen, fase 2 (`inbox_stempl_afsendt`). Kollisionsforslaget (212469) er uændret.
Flaget læses højst hvert 5. sekund pr. proces (`runtime.json`, nøgle `inbox_alias_laesning` = `on`); tænd og sluk kræver ingen genstart.

## 0. Forudsætninger (status)
1. **Sessionsregressionen fra `24d83ef8d` — AFKLARET og rettet.** Rodårsag: commit'en kalder `chat_sessions._sikr_flag_kolonner(conn)` i `get_or_create_named_session`.
   Den migrerer ved at PRØVE seks `ALTER TABLE … ADD COLUMN` og sluge «duplicate column name» — seks fejlede forsøg ved HVERT kald (heartbeat-siloerne kalder løbende).
   Testen `test_named_session_reuse_has_no_conflicting_insert` registrerer enhver exception på forbindelsen og blev rød. Produktionseffekten var støj/overhead, ikke fejl.
   Rettelse: INSERT'en prøves først; migrationen køres KUN hvis den viser at `owner_user_id` mangler (`tests/test_chat_named_session_migration.py`, mutation dræbt).
2. **Deployment-SHA og kodeidentitet i BEGGE enheder.** Målt 25/12: jarvis-api (8080) kører `758ef7dda`, jarvis-runtime (8011) kører `b06e89acb`, disk-HEAD er `b06e89acb` →
   **blandet kodeidentitet allerede i dag.** `deploy_efter_commit.sh` målte kun 8080; den måler nu også 8011 og fejler med rc 3 («BLANDET kodeidentitet»), testet.
   Eksakt SHA = HEAD på `main` efter denne rev.'s commit (angives i commit-svaret; kontrolleres mod `commit_full` fra BEGGE `/health`).
3. **Kaldere af `liste(kun_aabne=False)` — GENNEMGÅET:** der er **ingen** produktionskaldere (kun mine read-only scripts). Alle produktionskaldere bruger `kun_aabne=True`:
   `inbox_idle_waker:130` (maks 500), `background_attention:91` (2000), `side_tasks:1473` (5000), `agent_contract_service:1231` (500), `inbox_state:1082` (500, sweep),
   `nexus_inbox_routine:130` (500); `inbox_view` bruger `liste_aktiv` (maks 500, ÅBNE først). Vinduesrisikoen er derfor «åbne rækker > maks», ikke «lukkede skjuler åbne».
   Åbne rækker for ejeren med flaget TIL = 103 + 130 = **233** (< 500). `liste` returnerer ÆLDSTE først (`id ASC LIMIT`), så ved >500 åbne ville de NYESTE kanoniske falde ud →
   rollback-kriterium 8 (åbne ≥ 400). Sweepen `inbox_state:1082` itererer distinkte `bruger_id` med vækkespor og kan se samme post under begge id'er, men er idempotent
   (hver liste hentes friskt; sporet er ryddet efter første afregning).
4. **Backup-restore-begrænsningen** er et SÆRSKILT sikkerhedsspor (se `2026-12-25-backup-retention-og-tombstones.md`, markeret åbent) og er IKKE en del af pilotens omfang.

## 1. Baseline FØR aktivering (målt 25/12; gentages ved T0)
| Mål | Baseline |
|---|---|
| Rækker pr. ejer-id | legacy-Discord 4.135 · kanonisk 140 · «bjorn» 43 · andre 0 |
| Åbne: kanonisk / legacy | 103 / 130 (heraf `kraever_handling`: 0 / 0; bundne: 5 / **0**; med `session_id`: 1 / 33; `vist_at` sat: 0) |
| **Unikke tvetydige kildeidentiteter** (grupper) | **1** gruppe (`vaekning:vaek-run_d29e517a…`, 2 rækker, 0 åbne). Mål ALTID som `COUNT(*)` over grupperne — ikke antal gentagne observationer (`tvetydig` i telemetrien tæller observationer, og kan stige uden at gruppeantallet gør) |
| `database is locked` (journal api+runtime, 15-min vinduer, 24 t) | 108 linjer i 13 af 96 vinduer; **max 81 i ét vindue (22/12 13:30, kendt hændelse)**, ellers ≤ 6/vindue; 83 vinduer = 0 |
| Migrerings-dry-run | 4.119 grupper, 1 uafklaret kollision, 4.118 omskrivninger (digest ændres med live-rækker) |
| Sweeper | 1.748 historiske, 1.510 i beskyttede typer; ingen genåbning |
| Test | 142 fejlet + 41 fejl i udvalget = samme baseline-id'er; regressionen i pkt. 0.1 er rettet |
| Resolver, enkelttrådet | p50 0,09–0,23 · p99 0,15–0,27 ms · ~0,2 ms CPU · 4–12 SQL |
| Resolver, 8 tråde (øvre skøn) | `hent`-miss p50 4,9 ms (fra 0,11) · kandidat-p99 76 ms · `liste_aktiv` p50 154 (fra 104) ms |
| Statussnapshot af alle rækker | `scripts/inbox_alias_snapshot.py --snapshot <t0.json>` (read-only) |
Forventning: da 0 åbne legacy-poster er bundne, ændres scoped visning, gate og idle-waker IKKE af flaget i dag; effekten er læsning, dedup og mutation via alias.

## 2. Rollback-kontrakten (præciseret)
Alias-læsning kan, også med kanonisk skrivning slukket, påvirke **persistente afgørelser og deduplikering**:
* **Mutationer:** en kanonisk (eller alias-)kalder kan lukke, genåbne, opdatere, påminde, levere-stemple og udløbssætte en række der ligger under det ANDET id (`afgoer`, `genaabn_af_kilde`, `noter_*`, `saet_udloeb`, `marker_vist`, `claim_high_for_run` m.fl.).
* **Dedup:** `opret_eller_hent` genbruger en eksisterende legacy-række i stedet for at oprette en kanonisk — en post der ellers var blevet en NY kanonisk række, oprettes ikke.
* **Rollback (flag → `off`) stopper yderligere alias-effekter, men ophæver INTET der allerede er sket:** lukkede/genåbnede/opdaterede rækker forbliver som de er (de er legitime, autentificerede afgørelser af samme person),
  og en post der blev deduppet findes kun som legacy-række. Efter rollback kan en senere producent oprette den kanoniske række → en **genoprettelig konflikt** (kollisionsgruppe), aldrig datatab.
* **Hvad rollback IKKE gør:** genåbner ikke noget, sletter ikke noget, flytter ikke ejer.
* **Bevis for hvad der skete:** der er ingen pr.-række-log af alias-mutationer. Derfor `scripts/inbox_alias_snapshot.py`: snapshot ved T0, `--diff` ved T+15 min/T+1 t/T+24 t og ved rollback. Diffet er den autoritative liste over ændrede/nye/forsvundne rækker.
* Skelnen: **datatab** (må aldrig ske; ingen sti sletter) · **synlighedstab** (kun hvis læsning slukkes EFTER kanonisk skrivning — skrivning er slukket i piloten, så ikke muligt) · **genoprettelig konflikt** (dublet under to ejer-id'er; detekteres i afsnit 5, afgøres af migreringens eksplicitte kollisionsløsning).

## 3. Måling under belastning og negative kontroller (FØR og EFTER tænding)
* `scripts/maal_inbox_alias_resolver.py --traade 8` (read-only; flag kun i processen) og `scripts/inbox_alias_negative_kontroller.py --canonical <ejer>` (andre brugere/«bjorn»/ukendt/tomt id uændrede; hver bruger ser kun egne verificerede id'er; 0 hent-lækager; 0 overlap).
* Efter tænding: telemetri `inbox/alias_identitet` (1 sample/min/proces: `resolver_p50/95/99_ms`, deltaer + `kum_*`). Prompt-samling og idle-waker ende-til-ende er **ikke bevist** — kun proxy-stierne er målt; telemetrien og kriterium 3 dækker det in situ.

## 4. Rollback-kriterier — præcis 8 (ét er nok → flag `off`, årsag dokumenteres; virker inden ~5 s)
1. Et negativt isolationstjek fejler, eller et medlem/ukendt id ser en post det ikke så før.
2. `resolver_p95_ms` > 10 i 3 sammenhængende vinduer, eller `resolver_p99_ms` > 50 i 3 vinduer, eller `resolver_fejl` > 0 i 3 vinduer.
3. Prompt-samlings- eller gate-latens p95 > T0-baseline + 25 ms.
4. **Unikke tvetydige kildeidentiteter** (grupper, SQL i afsnit 5) > baseline (1), eller en `kollision`-afvisning fra `afgoer`/`genaabn_af_kilde` uden en kendt gruppe bag.
5. Gate-poster ≠ synlige scopede poster for en session (de skal dele eligibility), eller idle-waker starter et run for en legacy-ejet post (forventet 0).
6. **`database is locked`:** ≥ 10 linjer pr. 15-min vindue (journal `jarvis-api` + `jarvis-runtime` samlet) i 2 sammenhængende vinduer, ELLER ≥ 25 i ét vindue. (Baseline-max uden den kendte 22/12-hændelse = 6.) Måling:
   `journalctl -u jarvis-api -u jarvis-runtime --since "-15min" | grep -ci "database is locked"`.
7. Afstemningen i afsnit 5 afviger (synlige ≠ SQL-tal, eller en ukendt ændring i snapshot-diffet).
8. **Vinduesrisiko:** åbne rækker for ejeren (kanonisk + verificerede aliaser) ≥ 400 (80 % af standard-`maks` 500; baseline 233).
(Den tidligere rapport nævnte «otte», planen havde syv: kriterium 8 var ikke skrevet ind. Nu stemmer plan og rapport: otte.)

## 5. Afstemning (T0, T+15 min, T+1 t, T+24 t)
* Synlige åbne = SQL: `liste(kanonisk, kun_aabne=True)` med flag TIL = `SELECT COUNT(*) FROM inbox_items WHERE status='aaben' AND bruger_id IN (kanonisk, alias…)` — **tæl fundne vs. i vindue**.
* Unikke tvetydige grupper: `SELECT COUNT(*) FROM (SELECT 1 FROM inbox_items WHERE bruger_id IN (k,l) GROUP BY kildetype,kilde_id HAVING COUNT(*)>1)` = 1 (baseline), 0 åbne i gruppen.
* Synlige = gaten pr. aktiv session (`scoped_items` vs. gatens `poster`).
* `scripts/inbox_alias_snapshot.py --diff <t0.json>` — hver ændret række forklares (producent/bruger/alias) eller udløser kriterium 7.
* Resultaterne logges (tal, tidspunkt, kommando) i en note; ingen automatisk handling.

## 6. Trin (afventer Bjørns operationelle godkendelse før trin 2)
1. Forberedelse (denne rev.): rettelser, tests, plan — ingen produktionsændring.
2. **Deploy med BEGGE flag slukkede** via `deploy_efter_commit.sh` (defer til idle); kræv rc 0 og begge kodeidentiteter = SHA; verificér at flagene er slukkede, tidsserien er tom og `sqlite_master` er uændret.
3. T0: baseline (afsnit 1) + negative kontroller (afsnit 3) + snapshot.
4. Tænd KUN `inbox_alias_laesning`. Negative kontroller straks; afstemning T+15 min, T+1 t, T+24 t.
5. Brud på et kriterium → flag `off`, snapshot-diff, årsag dokumenteret. Ellers efter T+24 t: STOP og afvent særskilt godkendelse. Intet andet flag tændes.
