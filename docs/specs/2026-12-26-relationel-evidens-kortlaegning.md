# Relationel evidens på tværs af kilder — kortlægning (26/12-2026)

Formål: kortlægge hvordan beskeder, milepæle, erklærede emnetråde, runtime-tråde og åbne
forpligtelser kan forbindes gennem **eksisterende autoritative mekanismer** — uden en tredje
trådautoritet, uden automatisk sammenlægning og uden ny generel infrastruktur.

## 1. Hvad der er målt

### 1.1 Run-binding i et isoleret realistisk forløb

Målt gennem de rigtige indgange (`tests/test_contextual_resolution_run_binding_flow.py`):
brugerbesked → assistent → værktøj → godkendelseskort → samtidig recovery → forsinket
godkendelse efter genstart → fremmed sessions run.

| Række | Binding | Betydning |
|---|---|---|
| brugerbesked (intet run) | `absent` | legitim besked uden run-binding |
| assistent, værktøj, godkendelse | `verified` | rækken findes i `visible_runs` og session/ejer/workspace stemmer |
| samtidig recovery-run | `verified` | hver run binder sin egen tur — ingen blanding |
| forsinket godkendelse (gammelt run, samme session) | `verified` | stadig gyldig |
| godkendelse med run fra ANDEN session | `contradictory` → `run_id=""` | skrives, men uden binding |
| ukendt run | `unverified` | bevares som påstand, markeres `unverified` — ikke autoritativ |

Bindingstilstandene er nu fire: `verified` / `contradictory` / `unverified` / `absent`
(`chat_message_write.run_binding_status`, gemt på `contextual_resolution_turns.run_binding`).
Kun `verified` må bære autoritativ relationel evidens.

Ejer-sammenligningen bruger den eksisterende kanoniske identitetsmekanisme
(`inbox_identity.er_samme_ejer` + `routine_migration.resolve_canonical_identity` /
`canonical_identity_aliases`): Discord-id `1246415163603816499`, kanonisk bruger-id
`cec46ec0…` og legacy-stemplet `bjorn` findes alle i live-DB'en (målt 26/12-2026:
`visible_runs.user_id` 10 387 Discord-id + 72 kanonisk; `chat_messages.user_id` 232 140
Discord-id + 17 191 kanonisk + 113 `bjorn`). Der findes intet kode-symbol kaldet «L/K-alias»;
aliaserne i mekanismen er kanonisk id ↔ krypteret ekstern id (Discord), og et workspace-navn
er aldrig et alias. Kan det ikke afgøres → `unverified`, aldrig et gæt.

### 1.2 Strukturelle koblinger i live-DB (26/12-2026)

| Kobling | Målt |
|---|---|
| `chat_messages.run_id` → `visible_runs.run_id` | 1 356 af 1 388 run-bundne beskeder findes |
| `runtime_thread_registry.opened_in_run_id` → `visible_runs.session_id` | 82 af 434 tråde har run→session |
| `runtime_open_loop_signals.thread_id` → `runtime_thread_registry.thread_id` | 135 af 189 løkker |
| `chat_sessions` | 1 226 sessioner; 66 legacy-sessioner uden række (alle april 2026) |
| `contextual_resolution_turns.run_binding` | ny kolonne (denne commit) |

## 2. De to tråd-id-rum (bevares adskilt)

| Rum | Id-format | Semantisk ansvar | Bærer |
|---|---|---|---|
| **Erklærede emnetråde** | `thr-…` | eksplicit, menneske/agent-erklæret emne på tværs af sessioner; `opened_in_session` | `cross_session_threads` (fil-lager) |
| **Runtime-tråde** | `thread-…` | run-bundne arbejds-/åbne-løkke-tråde; `opened_in_run_id` | `runtime_thread_registry` (+ `runtime_open_loop_signals.thread_id`) |

Ingen automatisk sammenlægning: `thr-…` og `thread-…` er forskellige id-rum med forskelligt
ansvar. Ingen tredje trådautoritet oprettes. `contextual_resolution._thread_candidates` læser
`cross_session_threads` (kind `runtime-tråd` med ref `thr-…`) og `_open_loop_candidates` læser
`runtime_open_loop_signals` (kind `forpligtelse` med ref `signal_id`).

## 3. Tre relationstyper — med proveniens og styrke

| Type | Definition | Eksempler | Styrke |
|---|---|---|---|
| **Eksplicit** | nogen eller en autoritativ skriver har erklæret relationen | `cross_session_threads.opened_in_session`, `runtime_thread_registry.opened_in_run_id`, `approval_runtime`-kortets `run_id`, `expected`-uafhængig `opened_in_session` | stærkest |
| **Strukturel** | følger af en verificeret id-kæde uden fortolkning | `chat_messages.run_id` (verified) → `visible_runs.session_id`; `runtime_open_loop_signals.thread_id` → `runtime_thread_registry.thread_id`; `session_milestones.anchor_id` → `chat_messages.message_id` | stærk når bindingen er `verified`; `unverified` bærer ikke |
| **Infereret** | beregnet lighed eller arv | `_coverage` (dansk term-overlap), recall-FTS, kontinuitet fra forrige turs valg | svagest; skal kunne markeres usikker |

## 4. Cirkulær dobbeltvægtning — regler

En observation må kun tælle én gang, uanset hvor mange afledte kilder der bærer den:

- En milepælstitel er udledt af den samme brugerbesked (oftest `query` selv) → må ikke både
  være kandidat og give `relations`/`obligation`-støtte til sig selv.
- Kontinuitet fra forrige turs valg er resolverens eget tidligere valg, ikke en uafhængig
  kilde; den bærer derfor kun proportionalt med aktuel semantisk støtte (allerede indført:
  `CONTINUITY_WEIGHT` × `sem/(sem+FLOOR)` og entydighedsgaten).
- En åben løkke der er oprettet af samme run/besked som kandidaten, er samme observation —
  ikke to uafhængige beviser.
- `runtime-tråd`-kandidatens `obligation` er 0 (en erklæret tråd er relevans, ikke forpligtelse).

## 5. Hvad der kan forbindes gennem eksisterende mekanismer

1. **Besked → run**: `chat_messages.run_id` + `run_binding_status` (kun `verified` autoritativ).
2. **Run → session**: `visible_runs.session_id` (verificeret i samme kontrol).
3. **Run → runtime-tråd**: `runtime_thread_registry.opened_in_run_id` (eksplicit).
4. **Runtime-tråd → åben forpligtelse**: `runtime_open_loop_signals.thread_id` (eksplicit).
5. **Session → erklæret emnetråd**: `cross_session_threads.opened_in_session` (eksplicit).
6. **Milepæl → besked**: `session_milestones.anchor_id == chat_messages.message_id` (strukturel).
7. **Besked → åben forpligtelse**: `runtime_open_loop_signals.session_id` / `run_id` (strukturel).

## 6. Dokumenterede huller (ingen udvidelse uden konkret behov)

- `cross_session_threads` har ingen `message_id`-kobling — kun `opened_in_session`.
- `runtime_thread_registry` har ingen `session_id`-kolonne; session må udledes via run (kun
  82/434 tråde har en run-række med session).
- Kun 135/189 åbne løkker har `thread_id`.
- `runtime_open_loop_signals` mangler ofte `session_id` for ældre rækker.
- Disse huller betyder at strukturel evidens dækker en delmængde; resten må være infereret
  (og mærket som sådan).

## 7. Nyt acceptcorpus

`tests/fixtures/contextual_resolution/2026-12-26-acceptance-corpus.json` er oprettet og frosset
(`corpus_sha256` = `f8868fc0e1d933ff`, `sha256(json.dumps(messages, sort_keys=True))[:16]`):
30 beskeder, 7 nye tråde (A1–A7), emneskift, samtidige emner (a09, a22), korte svar (a06, a08),
autonome resultater (a15, a21, a27) og fem korrekte abstention-scenarier (a11, a12, a19, a23,
a30). a12 er unik (`"hvad er klokken hos dig lige nu?"`) — samme intention og abstention, ingen
delt tekst med holdout eller longitudinalt corpus. Coverage skelner nu `modeskift` (egentlige
chat↔code-skift: 0) fra `autonome_overgange` (6, omkring de tre autonome runs) og
`autonome_resultater` (3); begge optællinger er reproducerbare i frys-vagten
(`tests/test_contextual_resolution_acceptance_corpus.py`).

**Frys-vagt:** `tests/test_contextual_resolution_acceptance_corpus.py` binder `corpus_sha256`
til indholdet, kræver unikke tekster/id'er/tråde mod de to andre corpora og beviser at
eval-harnessen ikke peger på acceptcorpus endnu.

## 8. Produktionsdatabase-hændelsen 26/12-2026 (uafklaret)

Under testkørslerne i nat kunne en testproces nå den ægte produktionsdatabase
(`~/.jarvis-v2/state/jarvis.db`): `p5_eval`'s `_isolér_setup` muterede `core.runtime.config`-
stierne direkte via `isoler_home` uden at gendanne dem, så `_guard_prod_db_path` bagefter
sammenlignede mod en cal-home-sti og lod `db_core.DB_PATH` stå på produktionsbasen.

**Målt (read-only, 26/12-2026):** 0 testmønster-rækker i `chat_messages` og `visible_runs`;
`contextual_resolution_turns` findes ikke i prod; `chat_sessions` har ét træf fra 31/10-2026
(title `'t'`, tom ejer) — ikke fra i nat; `pytest`-cachen har ingen `lastfailed`.

**Uafklaret:** om der forekom læsninger eller mutationer i prod i nat. Kan ikke afgøres fra
tilgængelig evidens. Ingen oprydning i produktion er udført. Rettelsen (config-stierne
gendannes via `monkeypatch`) er verificeret i omvendt, varieret og OS-isoleret rækkefølge
(85 passed hver gang). Hændelsen hører til testisolationssporet.

### 8.1 Efterkontrol af historiske spor på Jarvis den 28. december

Spørgsmålet i `side-36949025ec` er, om de tilgængelige spor kan afgøre,
hvad der skete under testkørslerne. Svaret er fortsat uafklaret for natten
som helhed. Der er nu konkret evidens om isoleringen af de registrerede job.

- I systemjournalen fra 25/12 kl. 18 til 26/12 kl. 13 dansk tid var der
  749.285 poster. 127 nævnte både pytest og Jarvis' databasesti, heraf
  30 med `p5_eval`. Alle 127 var systemd-startbeskeder. Alle indeholdt
  bwrap med `--ro-bind / /`, et særskilt `--tmpfs` oven på produktionsbrugerens state-mappe og `--remount-ro` af samme mappe. Stien i
  startbeskeden er derfor ikke i sig selv bevis for databaseadgang.
  Med de angivne mounts ser disse processer en anden mappe.
- Den 28/12 havde den aktive WAL-fil oprettelsestid 28/12 kl. 09.42.15.
  WAL-filen ved døgnkopien fra 26/12 kl. 03.17 var tom. Metadataene
  viser hverken procesidentitet eller historiske læsninger. Ingen poster
  i det undersøgte journalvindue var mærket med audit-transport.
- I revisionen før rettelsen (`030f60dbc`) var der også en separat
  stivagt i `db_core.py`. En forkert sti i testopsætningen er ikke bevis
  for en vellykket forespørgsel. Testopsætningen kunne tillade skemalæsning
  uden læsning af brugerrækker.

Startbeskederne giver ingen garanti for, at alle testprocesser gik igennem
disse job. Der er ikke fundet et samtidigt spor, der forbinder en testproces
med åbning af den faktiske databasefil, læsning af brugerrækker eller en
gennemført skrivetransaktion. Derfor kan vi hverken påvise eller udelukke
sådan adgang. Efterkontrollen var skrivebeskyttet. Der er ingen oprydning
eller ændring i produktionsdata som led i undersøgelsen.

**Regel:** corpora må IKKE læses eller bruges til tuning/modelvalg før den endelige model er
valgt — kun til den endelige acceptmåling. Ingen facit-lækage.

## 9. Relationel kvalitet — målt 26/12-2026 (LONG + HOLD, ikke acceptcorpus)

### 8.1 Anti-cirkularitet: milepælens `relations` genbrugte `semantics`

`_milestone_candidates` satte `relations = _coverage(query, f"{title} {ref}")`, men
`ref` er beskedens `message_id` (ingen danske termer), så værdien var identisk med
`semantics`: samme tekstoverlap blev talt i to akser (0,35 + 0,20 vægt). Rettet til
`relations = 0.0` — der findes intet autoritativt besked→tråd-link i runtime, så der
er ingen uafhængig relation at bære.

| Corpus | Før (P/R/F1 · tok) | Efter (P/R/F1 · tok) |
|---|---|---|
| LONG runtime | 0,556 / 0,878 / 0,681 · 4 253 | **0,565 / 0,878 / 0,688 · 4 188** |
| HOLD runtime | 0,837 / 0,973 / 0,900 · 1 041 | **0,857 / 0,973 / 0,911 · 1 026** |

Abstention HOLD: 4/10 → 5/10 (ingen forkerte). Recall uændret på begge corpora.
112 berørte tests grønne.

### 8.2 Negativ evidens: cross-source semantisk enighed (runtime-variant)

For svage erklærede tråde (sem ≤ 0,5) blev «en anden tekst i samme tur deler termer med
tråden» målt som skelnen mellem korrekte og falske — uden eval-mappingen:

| Corpus | Korrekte med enighed > 0,2 | Falske med enighed > 0,2 |
|---|---|---|
| LONG | 26/30 | 80/101 |
| HOLD | 7/12 | 4/4 |

Ingen skelnen — reglen er **ikke** implementeret. Den stærke skelnen fra 25/12 (67,8 % mod
23,5 %) krævede eval-mappingen (`ref_to_thread`) og er fortsat ikke runtime-implementerbar.

### 8.3 Strukturel evidens — status

Kæden besked → run (verified) → session/runtime-tråd → åben forpligtelse findes i live-DB
(§1.2), men `_seed_sources` indlæser endnu ikke `visible_runs`/`chat_messages.run_id` eller
`runtime_open_loop_signals`, og ingen runtime-funktion mapper besked → erklæret tråd
(`thr-…`). Strukturel evidens kan derfor ikke skelne i den nuværende eval-ramme uden at
indlæse oracle — ikke bygget.

## 10. Status for målene (26/12-2026)

| Corpus | P | R | F1 | tok |
|---|---|---|---|---|
| LONG runtime | 0,565 | 0,878 | 0,688 | 4 188 |
| HOLD runtime | 0,857 | 0,973 | 0,911 | 1 026 |

Mål: P ≥ 60 %, R ≥ 90 %, F1 ≥ 72 %, lavere tokenvolumen end oprindelig baseline, ingen
ekstra LLM-kald på kritisk promptvej. LONG er fortsat under P/R/F1-målet (recall 0,878 og
precision 0,565); HOLD er over. Næste skridt er fortsat relationel kvalitet — ikke mere
infrastruktur og ingen evaluering af acceptcorpus før den endelige kandidat er valgt.

## 10. Bindingskontrakten — afklaret 26/12-2026 (review af 1e66a362b)

- **Hvem verificerer når ejer/workspace-evidens mangler?** `run_binding_status`
  returnerer «verified» når `visible_runs`-rækkens egen `session_id` er sat og
  lig turnens session. Autoriteten er run-rækkens `session_id` (skrevet af
  runtime ved run-start); `user_id` og `workspace_name` er korroborerende
  kontroller der kun køres når BEGGE sider bærer dem. Mangler evidensen på én
  side, falder kontrollen væk — «verified» siger da kun at runnet hører til
  sessionen, aldrig at ejerforholdet er bevist. Dokumenteret i docstringen.
- **`prior_for` henter nu `run_binding`** og bærer den på `PriorResolution`
  (`run_binding`, `run_binding_verified`). Før blev den ikke læst: unverified,
  absent og historiske rækker (tom status fra før kolonnen fandtes) kunne
  påvirke kontinuiteten uden at nogen kunne se det.
- **Skillelinjen:** kontinuitet fra `prior_for` er SESSIONSKONTINUITET (samme
  session, ejer, workspace; blød, betinget af aktuel semantisk støtte). Den er
  ikke autoritativ run-baseret relationel evidens og opgraderes aldrig: samme
  kontinuitetsscore for `verified`/`unverified`/`absent`/historisk (målt i
  `test_sessionskontinuitet_opgraderes_ikke_til_run_evidens`). Kun
  `run_binding_verified` kan bære run-baseret evidens.
- **Regressionstests:** alle fire bindingstilstande + historisk tom række
  (`test_prior_for_baerer_run_bindingens_tilstand`).

## 11. Tidsmæssig isolation — målt 26/12-2026

`_seed_sources` lagde alle beskeder og alle tråde ind på én gang, så m01 så
tråde der først erklæres ved m31 og milepæle fra fremtidige beskeder. Ny
`_kronologisk_prepare`/`kør_kronologisk` (`scripts/eval_sequential_resolution.py`)
indlæser besked for besked i seq-rækkefølge; en tråd bliver først synlig når
dens `start`-besked er nået.

| Corpus | Baseline (P/R/F1 · tok) | Kronologisk (P/R/F1 · tok) | Abstention (baseline → kronologisk) |
|---|---|---|---|
| LONG | 0,565 / 0,878 / 0,688 · 4 188 | 0,615 / 0,865 / 0,719 · 3 731 | 0/1 → 0/1 · falsk abst. 4 → 4 |
| HOLD | 0,857 / 0,973 / 0,911 · 1 026 | 0,875 / 0,946 / 0,909 · 1 005 | 5/10 → 6/10 · falsk abst. 0 → 1 |

Kronologisk hæver LONG-præcision og F1 og sænker tokenvolumen, men recall
falder under 90 % (0,865). Begge resultater bevares.

## 12. Strukturel evidens i eval-miljøet — målt 26/12-2026

`_seed_runtime_structure` (`scripts/eval_contextual_resolution.py`) seeder
`visible_runs` (65), `chat_messages.run_id` (32), `runtime_thread_registry` (9)
og `runtime_open_loop_signals` (9) gennem de eksisterende mekanismer
(`declare_runtime_thread`, `upsert_runtime_open_loop_signal`) — KUN fra
beskeder (id, ts) og tråde (navn, beskrivelse, start). Facit-uafhængigheden er
verificeret mekanisk: fjernes `expected` og ændres `thread_refs`, er det
genererede runtime-input identisk (`test_strukturel_seeding_er_uafhaengig_af_facit`).

De to tråd-id-rum holdes adskilt: erklærede `thr-…` (cross_session_threads) og
runtime `thread-…` (runtime_thread_registry) blandes ikke, og registry har
ingen kobling tilbage til corpus-tråden (mappingen findes kun i målingen).

**Marginaleffekt pr. signal (samme kæde, `kør_sekventiel`):**

| Signal | LONG | HOLD |
|---|---|---|
| baseline | 0,565 / 0,878 / 0,688 · 4 188 | 0,857 / 0,973 / 0,911 · 1 026 |
| + visible_runs + run_id | uændret | uændret |
| + runtime_thread_registry | uændret | uændret |
| + runtime_open_loop_signals | 0,404 / 0,905 / 0,558 · 8 892 | 0,837 / 0,973 / 0,900 · 1 871 |

`runs` og `runtime-tråde` læses ikke af resolveren i dag → nul effekt (de er
proveniens, ikke kandidater). Åbne løkker er den eneste kilde resolveren læser
(`_open_loop_candidates`), og effekten er NEGATIV: løkkens titel/summary er
trådens navn/beskrivelse — SAMME tekst som den erklærede tråd — så samme
observation tælles to gange (erklæret tråd + løkke med obligation 1,0), og
tokenvolumen fordobles. Det er den cirkulære dobbeltvægtning. Ingen løkke-regel
er derfor indført; signalet ligger som negativ evidens.

**Måleforbehold:** `_seed_sources` rydder ikke `runtime_open_loop_signals`, så
rækkefølgen i samme eval-DB betyder noget (HOLD-baseline målt efter LONG+loops
viste 2 539 tok og 4/10 abstention; efter rydning 1 026 tok og 5/10 = den
opgivne baseline). Fremtidige målinger skal rydde eller køre i frisk DB pr.
variant.
