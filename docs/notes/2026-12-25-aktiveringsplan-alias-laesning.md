# Aktiveringsplan — KUN alias-læseflaget `inbox_alias_laesning` (forslag; afventer godkendelse)

Uden for planen og fortsat SLUKKET: `inbox_kanonisk_skrivning`, migrerings-apply, ejerbanen, fase 2 (`inbox_stempl_afsendt`). Kollisionsforslaget (212469) er uændret.
Flaget læses højst hvert 5. sekund pr. proces (`runtime.json`, nøgle `inbox_alias_laesning` = `on`); tænd og sluk kræver ingen genstart.

## 0. Forudsætning: verificeret deployment-SHA
* Kandidat-SHA: **`e4909faff`** (pushet til `main`). CT105 kører i dag `b06e89acb` — mine commits er IKKE deployet.
* Efter deploy skal alle fire være sande før noget tændes: (1) `git -C /media/projects/jarvis-v2 rev-parse HEAD` = kandidat-SHA; (2) deploy-scriptets
  «kodeidentitet: koerende = forventet»-linje for BEGGE units (`jarvis-api`, `jarvis-runtime`; `ActiveEnterTimestamp` nyere end deployet);
  (3) flaget er stadig slukket (`read_runtime_key` tom) og tidsserien `inbox/alias_identitet` er tom/0; (4) **intet skemaskift**: `sqlite_master` før/efter er
  identisk (ingen `user_erasure_aliases`/triggere uden en sletning).
* Kendt uden for scope: `test_routine_pause_account_generation::test_named_session_reuse_has_no_conflicting_insert` fejler på `b06e89acb` (introduceret af
  `24d83ef8d`, en anden aktørs commit) — den er IKKE min, men skal afklares før deploy af den SHA.

## 1. Baseline FØR aktivering (målt 25/12; gentages ved T0)
| Mål | Baseline |
|---|---|
| Rækker pr. ejer-id | legacy-Discord 4.135 · kanonisk 140 · «bjorn» 43 · andre 0 |
| Åbne: kanonisk / legacy | 103 / 130 (heraf `kraever_handling`: 0 / 0; bundne: 5 / **0**; med `session_id`: 1 / 33; `vist_at` sat: 0) |
| Tvetydige kildeidentiteter (ét id, to ejer-ider) | **1** (`vaekning:vaek-run_d29e517a…`, 0 åbne) |
| Migrerings-dry-run | 4.119 grupper, 1 uafklaret kollision, 4.118 omskrivninger (digest ændrer sig med live-rækker) |
| Sweeper | 1.748 historiske, 1.510 i nu beskyttede typer; ingen genåbning |
| Test | 142 fejlet + 41 fejl i udvalget = samme baseline-id'er (+ ovenstående ene) |
| Resolver, enkelttrådet | p50 0,09–0,23 · p99 0,15–0,27 ms · ~0,2 ms CPU · 4–12 SQL |
| Resolver, 8 tråde (øvre skøn) | `hent`-miss p50 4,9 ms (flag fra 0,11) · kandidat-p99 76 ms · `liste_aktiv` p50 154 (fra 104) ms |
Forventning: da 0 åbne legacy-poster er bundne, ændres scoped visning, gate og idle-waker IKKE af flaget i dag (ingen nyt eligible); effekten er læsning/dedup/mutation.

## 2. Måling under belastning (FØR og EFTER tænding)
* Før: `scripts/maal_inbox_alias_resolver.py --traade 8` (read-only, flaget kun i processen) og `scripts/inbox_alias_negative_kontroller.py`.
* Efter: telemetrien (`inbox/alias_identitet`, 1 sample/min/proces, `resolver_p50/p95/p99_ms`, `kum_*`) plus prompt-samlingens og idle-wakerens egne tider
  (sammenlign med T0). Mål gate-/visnings-latens og antal `database is locked`.
* **Ikke bevist endnu:** prompt-samling og idle-waker ende-til-ende under belastning (kun proxy-stierne er målt).

## 3. Negative kontroller (owner-isolation) — skal bestå FØR og straks EFTER tænding
`scripts/inbox_alias_negative_kontroller.py --canonical <ejer>`: andre brugere/«bjorn»/ukendt/tomt id ser præcis det samme med flag fra og til; hver bruger ser kun rækker
under SINE EGNE verificerede id'er (ejer 140→4.275; to medlemmer med eget Discord-alias +1 hver); 0 `hent`-lækager; 0 overlap. Plus: et medlem kan ikke lukke/ændre en af
ejerens poster (`afgoer` → `ukendt`), og et tilbagekaldt alias udvider intet (testet).

## 4. Rollback-kriterier (ét er nok → sæt flaget `off`; virker inden ~5 s)
1. Ét negativt isolationstjek fejler, eller et medlem/ukendt id ser en post det ikke så før.
2. `resolver_p95_ms` > 10 for 3 sammenhængende vinduer, eller `resolver_p99_ms` > 50 for 3 vinduer, eller `resolver_fejl` > 0 i 3 vinduer.
3. Prompt-samling eller gate-latens p95 > baseline + 25 ms (liste_aktiv alene er +5,7 ms enkelttrådet).
4. `tvetydig` > 1 (baseline 1 kildeidentitet) eller `kollision` fra `afgoer`/`genaabn_af_kilde` uden en kendt årsag.
5. Gate-poster ≠ synlige scopede poster for samme session (de skal dele eligibility), eller idle-waker starter et run for en legacy-ejet post (forventet 0).
6. Antal `database is locked` stiger mærkbart over baseline (BEGIN IMMEDIATE i `opret_eller_hent`).
7. Afstemning (afsnit 5) afviger.
Flaget slukket tilbagerulning er datasikker: ingen skrivninger ændres af læseflaget; synlighedstab er ikke muligt ved læse-rollback (se rollback-evidens).

## 5. Afstemning af synlige poster og tvetydige kildeidentiteter (T0, T+15 min, T+1 t, T+24 t)
* `liste(kanonisk, kun_aabne=True)` med flag TIL = antal åbne under kanonisk + alle verificerede aliaser (SQL: `status='aaben' AND bruger_id IN (…)`) — **tæl fundne vs. i vindue**
  (maks-grænsen skjuler halen: `liste(kun_aabne=False)` giver 4.275 rækker mod standard `maks=500` — kontrollér at ingen kalder er afhængig af den fulde mængde).
* Tvetydige grupper: `SELECT kildetype,kilde_id,COUNT(*),SUM(status='aaben') FROM inbox_items WHERE bruger_id IN (k,l) GROUP BY 1,2 HAVING COUNT(*)>1` = 1 række, 0 åbne.
* Synlige = gaten: sammenlign `scoped_items` og gatens `poster` for hver aktiv session.
* Afstemningen logges (tal + tidspunkt) i en note; ingen automatisk handling.

## 6. Trin og varighed
T0 baseline + deploy med flag FRA → verificér SHA/skema → negative kontroller → sæt flag TIL (kun denne ene nøgle) → T+15 min/T+1 t-afstemning → 24 t observation → **ny godkendelse**
før noget andet flag. Afbrydes ved ethvert rollback-kriterium.
