# Contextual Resolution — kontinuitet: evidens (25/12-2026)

Målt offline på begge corpora med den officielle harness
(`ec._setup` → `ec._prepare` → `es.kør_sekventiel`). Ingen modelkald,
ingen produktionsaktivering. Eval-kæden kalder nu runtime'ens
`contextual_resolution.select_candidates` — samme valglogik som
`resolve_context`, ingen lokal scoring.

## Positiv evidens: entydig kontinuitet (beholdt)

Forrige turs valgte runtime-tråd (`thr-…`) er eksplicit `PriorResolution`-input.
Kontinuitet løfter kun når præcis ÉN prior-tråd har semantisk støtte i beskeden
(entydig); tvetydig prior tilføjer intet signal.

| | P | R | F1 | tp | fp | fn | tok |
|---|---|---|---|---|---|---|---|
| LONG runtime (entydig) | 0,556 | 0,878 | 0,681 | 65 | 52 | 9 | 4253 |
| LONG rå (negativ) | 0,532 | 0,892 | 0,667 | 66 | 58 | 8 | 4533 |
| HOLD runtime | 0,837 | 0,973 | 0,900 | 36 | 7 | 1 | 1041 |

Entydig genvandt 2 korrekte (m04 T8, m05 T1) og tilførte 0 nye falske.
Den rå variant genvandt 3 korrekte (m04, m05, m21) og tilførte **6** nye falske
(fp 52→58: m10 T1, m11 T6+T9, m12 T1, m17 T1, m55 T1) — ikke 5, som en tidligere
optælling angav. Optællingen er afstemt mod `per_tur`.

## Negativ evidens: den tilbagerullede svaghedsregel

Regel: drop `runtime-tråd` med `relations=0` og `semantics ≤ 0,4` når turen har
mindst én stærk kandidat. Målt: P 0,674 · R 0,811 · F1 0,736 · tok 3148.
Recall faldt til 0,811 — under målet R≥0,90. Årsagen: 11 af de svage
kandidater ER korrekte, og de har samme akselprofil som de 25 falske
(sem 0,2/0,4 · rel 0 · rec 1,0 · prov 1,0). Akserne skelner dem ikke.
Reglen blev rullet tilbage; den ligger her som negativ evidens.

## Cross-source relationel evidens (undersøgt, ikke implementeret)

Spørgsmål: kan uafhængig understøttelse af samme relation fra flere
kandidatkilder skelne korrekt fra falsk uden dobbeltvægtning?

- **Autoritativt link findes ikke i runtime.** `samtalespor` bærer besked-id
  (`anchor_id`); `runtime-tråd` bærer `thr-…` (cross_session_threads).
  `runtime_open_loop_signals.thread_id` peger på `runtime_thread_registry`
  (`thread-…`) — et andet id-rum. Ingen runtime-funktion mapper besked → tråd.
- **Enighed målt på tråd-id (kun via eval-mapping, analyse):** næsten universel
  (hver af de 9 tråde har en milepæl hver tur) → ingen skelnen: 13,9 % mod 8,5 %
  præcision (LONG).
- **Semantisk enighed fra to forskellige tekster** (tråd-titel/synopsis OG
  milepæl-titel, 0 par hvor teksten er identisk): 67,8 % mod 23,5 % (LONG),
  96,9 % mod 57,1 % (HOLD). Stærk skelnen — men den kræver eval-mappingen
  (`ref_to_thread`) for at vide at de to kilder peger på samme tråd, og den må
  ikke bruges som runtime-input.
- **Runtime-implementerbar variant** («en anden kilde har sem>0 i denne tur»):
  12,6 % mod 12,8 % (LONG) — ingen skelnen.
- **Dobbeltvægtning:** prior-resolution og `runtime-tråd` peger på samme
  `thr-…` = samme underliggende observation (tråden). De må ikke tælles som
  uafhængig støtte for hinanden.

Konklusion: ingen cross-source-regel er implementeret. Den eneste stærke
skelnen kræver et link der kun findes i eval-rammen.

## Lifecycle-kontrakt for `contextual_resolution_turns`

- `purge_session` / `purge_owner` / `purge_expired` returnerer `PurgeResult`
  (`deleted`, `ok`, `error`) — 0 rækker med `ok=True` er «intet matchede»,
  `ok=False` er «kunne ikke slette».
- Integreret i: `delete_chat_session` (og `delete_sessions`),
  `data_erasure.erase_user` (ejer-rydning; fejl stopper erasure),
  `retention.run_retention_sweep` (alder). Målt 25/12-2026: `delete_chat_session`
  kaldte aldrig `_ryd_kontinuitet` — hooket fandtes, men blev kun kaldt af
  `account_data_controls.delete_sessions`. Rettet: begge succes-veje (legacy og
  DM) kalder det nu, dækket af en end-to-end-test mod en rigtig DB.
- Stale writes: ordenen er runnets autoritative `started_at` (fra
  `visible_runs`), ikke skrivetidspunktet. Målt: det gamle vægur-værn
  (`updated_at >=`) accepterede en forsinket skrivning fra et ældre run (10:05
  > 10:00) og overskrev den nyere resolution. Et ukendt run (ingen
  `visible_runs`-række) kan ikke overskrive et kendt runs række.
- Revision: `1 + antal accepterede run-skift` (målt: 40 skrivninger over 4 runs
  → revision 4). Tidligere målt 69 kom fra en probe med flere run-skift end 40.
- Leverancetilstand: `selected` → `injected` → `completed`/`failed`/`abandoned`
  via `record_outcome` (kun rækken for det leverende run). `prior_for` udelader
  `failed`/`abandoned`; uafsluttet `selected` bærer kun valgt spor, uafsluttet
  `injected` bærer den injicerede tråd. **Målt 25/12-2026:** `record_outcome`
  har nul runtime-kaldere — i drift står `delivery` derfor på `selected`/
  `injected`. Flagget som side-opgave; ingen produktionsaktivering.
- Observerbarhed: `summary()` + `emit_observation()` → Centralen `observe`
  (cluster `memory`, nerve `contextual_resolution_turns`), ingen ny log/tabel.

## Relationel binding mellem beskeder, tråde og signaler (målt 25/12-2026)

### De to tråd-id-rum

| Rum | Id | Lager | Semantisk ansvar |
|---|---|---|---|
| `cross_session_threads` | `thr-…` | JSON `workspaces/<bruger>/runtime/thought_threads.json` | Erklærede emnetråde pr. session (`opened_in_session`, topic, synopsis). 51 aktive i live-data. |
| `runtime_thread_registry` | `thread-…` | SQLite `runtime_thread_registry` | Runtime-tråde knyttet til et run (`opened_in_run_id`, `declared_by`). 429 rækker: 73 open, 56 closed, 300 expired. |

De har intet fælles id. Navne-overlap mellem rummene er målt til 0. En tredje
trådautoritet tilføjes ikke.

### Strukturelle bindinger der faktisk findes

- `chat_messages.run_id` → `visible_runs.run_id` (kun 1.376 af 274.443 rækker;
  kolonnen findes fra 14/12-2026).
- `runtime_thread_registry.opened_in_run_id` → `visible_runs` (429/429).
- `runtime_open_loop_signals.thread_id` → `runtime_thread_registry.thread_id`
  (129/183 signaler har thread_id, alle 129 findes i registry); `run_id` og
  `source_run_id` → `visible_runs` (183/183).
- Kæden besked → run → open loop → runtime-tråd findes, men er tynd: 120
  beskeder kobler til en open loop med thread_id; 77 af 429 registry-tråde
  (17,9 %) kan attribueres til en session gennem `chat_messages.run_id`.
- `cross_session_threads` har ingen strukturel binding til beskeder eller runs —
  kun `opened_in_session`.

### Hvorfor kun 0,5 % af `chat_messages` har `run_id`

Kolonnen blev tilføjet 14/12-2026 (første række med run_id: 2026-12-14). I
december 2026: assistant 1.128/4.203 (26,8 %), tool 40/77.091 (0,05 %),
user 16/2.918 (0,5 %), approval_request 192/1.061 (18,1 %), compact_marker
0/279. De assistant-beskeder der mangler run_id ligger i legacy-lager (427
code + 396 chat) — dvs. skrevet ad veje uden run-identitet i konteksten.
User-beskeder skrives før runnet starter (16 med run_id kommer fra rutine-
sessioner), og compact_marker er UI-historik. Legitim run-binding: assistant,
tool og approval_request (produceret af runnet); ikke user eller compact_marker.

### Almindelige samtaler uden åbne forpligtelser

Kontinuitetsmekanismen bærer `thr-…` fra `cross_session_threads`, som findes
for hver session med titel og resumé (51 aktive i live-data, én pr. session).
Den kræver altså ingen åben forpligtelse — kun at sessionen har en erklæret
tråd. `samtalespor` (milepæle) bærer besked-id, ikke tråd-id, og kan derfor
ikke bære trådkontinuitet uden et autoritativt besked→tråd-link.

### Eval-materiale uden facit-lækage

`_seed_sources` indlæser i dag `chat_messages` uden run_id og `cross_session_threads`
fra corpus' `threads`. Realistiske strukturelle bindinger kan tilføjes uden
oracle-lækage ved at seede `visible_runs` + `chat_messages.run_id` (besked → run)
og `runtime_open_loop_signals` for beskeder der eksplicit bærer et uindfriet
pålaeg (samme `_is_obligation`-markør som allerede bruges) — uden at læse
`thread_refs` eller `expected`. Selve tråd-tilknytningen må fortsat kun komme
fra en eksplicit strukturel kilde i corpus, aldrig fra facit.

### Run-livscyklus → kontinuitet (25/12-2026)

`record_outcome` havde nul runtime-kaldere (flagget side-d99ce71f7f). Den er nu
koblet til den ENE sti alle terminale run-stier konvergerer gennem —
`_stemple_afslutning_synkront` i `visible_runs_outcomes.py` — gennem den nye
`record_run_outcome(run_id, status=…)`. Ingen parallel livscyklus-mekanisme.

- **Direkte run-binding.** `record_run_outcome` slår op i
  `contextual_resolution_turns.run_id` i stedet for at rekonstruere
  `message_id` gennem `chat_messages`. Manglende binding (0 rækker) og tvetydig
  binding (>1 række med samme run_id) → `False`, ingen række rørt.
- **Terminale tilstande er stabile.** completed, failed, cancelled, interrupted
  og abandoned overskrives ikke af en senere status; samme status er idempotent
  (`True`). Recovery sker gennem et NYT run der overtager rækken (revision
  bumpes, delivery nulstilles til `selected`).
- **Interrupted bærer kun faktisk injiceret evidens.** `prior_for` returnerer
  tomme `selected_thread_ids` for `interrupted`; en afbrudt tur der kun nåede
  at vælge (aldrig injicere) bærer intet (`None`).
- **Atomisk tombstone + upsert.** `_upsert` og `_purge` tager `BEGIN IMMEDIATE`;
  tombstone-kontrollen og INSERT-grenen ligger i samme skrive-transaktion.
  Kontrolleret interleaving (målt 25/12-2026): den gamle ikke-atomiske form
  genoprettede rækken (turns=1); den nye giver 0 rækker + 1 tombstone.
- **Tombstone-lifecycle.** Tombstonen bærer `owner_user_id`, ryddes ved
  `purge_owner` (GDPR-erasure) og efter alder i `purge_expired` (samme
  RETENTION_DAYS) — den er ikke et permanent lager.
- **Genforsøg efter fejlet purge.** En fejlet sessionsrydning noteres i
  `contextual_resolution_pending_purges` (session, ejer, forsøg, sidste fejl);
  indtil genforsøget lykkes afviser `_upsert` skrivninger til sessionen.
  `retry_pending_purges` kaldes af den daglige `run_retention_sweep`.

### Manglende run_id-persistensveje (målt 25/12-2026)

`chat_messages.run_id` skrives af `chat_message_write.append_chat_message`, som
selv falder tilbage til ContextVar `current_run_id()`. Hullerne er derfor ikke
en manglende kolonne men manglende run-kontekst/skriveveje:

- **assistant:** `visible_runs_outcomes.py` sender kun `run_id` når
  `flade_render_ack_state.enabled()` er sand (pilot-flag, default OFF). Uden
  flaget skrives assistent-rækken uden run_id; koblingen findes i stedet i
  `besked_run_kobling` (in-memory) og `visible_runs.session_id`.
- **tool:** de tre skriveveje (`visible_runs.py` ~2306, ~5231, ~5255 og
  `visible_runs_approvals.py` ~448) kalder `append_chat_message(role="tool", …)`
  uden `run_id`; ContextVar bærer runnet i den streamende vej, mens
  godkendelses-vejen kalder fra en anden kontekst.
- **approval_request:** skrives fra `approval_runtime.py`, `routine_*` — uden
  run_id i de målte kald.

Ingen historisk backfill er udført; kortlægningen er ren læsning.

### Lifecycle-beslutninger (26/12-2026)

- **Sletningsforpligtelsen forsvinder ikke efter alder.** `purge_expired` rydder
  tombstones efter RETENTION_DAYS, men `contextual_resolution_pending_purges`
  bliver til sletningen faktisk lykkes (kun ejer-erasure rydder den). Posten er
  kompakt (session + ejer + forsøg + kort fejl). Efter
  `PENDING_ESCALATE_ATTEMPTS` (3) fejl eskaleres den til Centralen som
  persistent incident (`cluster=memory`, `nerve=contextual_resolution_pending_purges`,
  dedup=True) gennem `record_central_incident`.
- **Session-fundet dækker alle legitime typer.** `_session_findes` accepterer en
  chat_sessions-række ELLER beskeder i chat_messages (målt: 66 legacy-sessioner i
  live-DB har beskeder uden sessions-række). Sletning fjerner begge. Mangler
  tabellerne → fail-closed (nej). Testfixturen opretter de rigtige tabeller.
- **run_id: tre tilstande.** `run_id=None` → implicit ContextVar-opslag;
  `run_id=""` → eksplicit fravær (bliver tom; fremmed aktiv ContextVar lånes
  ikke ind); `run_id="x"` → eksplicit, verificeret mod `visible_runs`
  (session/ejer/workspace). Samme verifikation i `contextual_resolution_turns`.
- **Baseline (samme harness, samme enheder):** LONG runtime 0,556/0,878/0,681
  (tp 65 fp 52 fn 9 tok 4253) · HOLD runtime 0,837/0,973/0,900 (tp 36 fp 7 fn 1
  tok 1041) — uændret fra 25/12-2026.
