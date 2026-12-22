# API-performance 22/12-2026 — måling, tiltag og effekt

Holdt adskilt fra indbakke-specen (`docs/superpowers/specs/2026-12-22-indbakke-behandlingskontrakt.md`), så ændringerne
kan vurderes og rulles tilbage uafhængigt.

## Udgangspunkt (CT105, rolig server, py-spy 12-60 s)

* API-workeren (port 8080) 85 % CPU, 4,7 GB RSS; nye klienter fik svært ved at komme ind.
* 12 s-profil: ca. 40 % i `semantic_memory.search` / `search_brain_scored` (recall). 60 s-profil (rolig): agent-kontrakt-feed
  (`_build_rows`) 25,6 %, `verify_token` 24,8 %, routine-listen 15,9 %.
* Årsag til recall-belastningen: efter skiftet til `text-embedding-3-large` læste hver søgning alle brugerens vektorer
  (110.767 rækker, 1,36 GB blobs, 3,25 s i SQL, ca. 3,4 s samlet) og holdt GIL'en.

## Tiltag (commits, alle bag flag eller med mutationsprøvede tests)

| Tiltag | Commit | Måling |
|---|---|---|
| Vektorindeks (1024 dim, float32, memmap-snapshot) | `03213c59b` | søgning 3.370-3.470 ms → **360-470 ms** inkl. OpenAI-kald; opbygning 56 s én gang, snapshot indlæses på 0,33 s; score-retention 0,993-1,000 over otte queries, top-1 ens |
| DEK/KEK-cache, delt skrivebeskyttet forbindelse | `b7fde3656` | `get_user_key` 12,9 ms → cache-hit; ny ro-forbindelse 4,2 ms → delt; `verify_token` ude af top 10 (var 24,8 %) |
| Hærdet OpenAI-embedder (keep-alive, 8 s query-timeout, cache uden nulvektorer, kredsløbsafbryder) | `2ddaa2d1f` | recall: 4 OpenAI-kald (631 ms) → 1 (166 ms) → 0 med cache |
| Batch-retry på 429/5xx | `656dffbe9` | fuldt reindeks af `memory_search`/`repo_index` gennemført trods 429 |
| `memory_search` og `repo_index` på OpenAI (1024 dim) | `6dd8cece8` | 17.013 / 23.558 chunks; søgning 51-70 ms / 450-770 ms |
| Vedvarende L2-embedcache, proceslås, routine-liste-cache | `4d62d7795` | `routine_list` 15,9 % af tiden → ud af profilen; L2 fyldes (100 rækker efter få ture) |
| **Regression rettet:** indeks afstemmes nøgle for nøgle, genopbygning ved siden af | `c2c809f5e` | se nedenfor |
| Autorisation ved søgetidspunktet + 0600 | `78077f159` | ingen performance-ændring; lukker et sikkerhedshul i det forældede indeks |

## Den faktiske effekt — 30 min overvågning (21:54-22:24 lokal, 175 målinger à 10 s)

| | p50 | p95 | max |
|---|---:|---:|---:|
| `/health` (ms) | 3 | 24 | 1.060 |
| api CPU (% af én kerne) | 13 | 120 | 298 |
| runtime CPU (%) | 9 | 105 | 251 |

Overvågningen fangede **fire** udsving:

1. **22:04-22:05, api 293 % / 172 %** — *min egen regression*: vektorindekset byggede sig selv forfra (42 s og 19 s CPU)
   fordi `refresh()` sammenlignede kun antal rækker, og en række der kom ind mellem to forespørgsler lignede en sletning.
   Søgningen faldt tilbage til skanningen imens (34 % i `iter_embedding_batches`). Rettet i `c2c809f5e`.
2. **22:08, `/health` 1.060 ms, api 87 %** — `visible_runs._post_process` → `track_runtime_awareness_signals_for_visible_turn` →
   `heartbeat_runtime_surface` (43 % af de 348 travle samples). **Ikke rettet; eget spor** (P-2).
3. **22:16, `/health` timeout** — deployets genstart (gammel proces drænes, `session_distillation` kalder en daemon-LLM).
4. **22:17-22:18, api 261-298 %, runtime 105-251 %** — opstartsarbejde efter genstarten, væk efter ca. 90 s.

Effekt af rettelsen: efter `c2c809f5e` blev snapshottet indlæst (246.997 rækker) og **ingen genopbygning logget** i de
følgende målinger (indtil 22:28 = 11 min; før rettelsen kom de med 19 min mellemrum, så 11 min er *ikke* nok til at
erklære den lukket — målingen fortsættes og skal gentages efter et døgn). Ingen `OpenAI-embed fejlede` eller
kredsløbsafbryder-linjer i perioden.

## Separate spor (ikke løst her)

* **P-1 Hændelsesfloden `inbox.registreret`** (se indbakke-specen 1.7): 125.584 events/døgn, 99,96 % fra én producent
  (`agent_contract_service._surface_worktree_decisions`, uden drosling i `supervise()`), 57 unikke poster, hver åben
  worktree-post re-registreres hvert ≈5,5 s. Eventet skrives uanset om posten er ny. `events` har 2,02 mio. rækker.
  Tiltag at overveje *efter* måling af skriveforstærkningen (UPDATE pr. kald er ikke målt): skriv kun event ved oprettelse
  (eksisterende `ny`-resultat), drosl `_surface_worktree_decisions` til ændring, og ryd/arkivér events.
* **P-2 `_post_process`-spidsen** (`track_runtime_awareness_signals_for_visible_turn` → `heartbeat_runtime_surface`).
* **P-3 `agent_contract_projection._build_rows`** står stadig for ca. 13 % af den rolige travle tid (routine-dekryptering,
  nu cachet; resten er opbygning bag en kort TTL).
* **P-4 To processer embedder samtidig** — løst med procesaflåsning for `memory_search`/`repo_index`; vektorindekset bruger
  allerede en fil-lås.
