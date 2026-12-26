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
