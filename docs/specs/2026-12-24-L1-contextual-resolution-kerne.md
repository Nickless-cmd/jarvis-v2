# L1 — Contextual Resolution: fælles kerne (Chat Mode + Code Mode)

Dato: 24/12-2026 · Status: **design, read-only** · Ingen kode, intet flag, ingen genstart.
Side-opgave: `side-0eaa026611` · Mandat: Nexus `nx-a74ed7509d15` (external:chatgpt) + Bjørns 10 + 8 præciseringer.
Målt mod: `HEAD = 35c2dc9a8` (arbejdstræ rent). Alle tal er målt i denne leverance.

---

## 1. Formål og endgame

Endgame: **Bjørn skal aldrig behøve at fortælle Jarvis, hvilket spor han er i.**

En session er ikke én tråd. Bjørn fører typisk 6–8 overlappende spor (humor, spørgsmål, rapporter,
beslutninger, arbejdsordrer) i samme session og skifter uden markør. I dag læses hele historikken
som én strøm, og hver besked tolkes mod den seneste kontekst.

Løsningen er **Contextual Resolution** — ikke en rigid trådklassifikator. Resolutionen afgør, hvilken
kontekst der er *relevant* for denne besked, med mulighed for at svare «ingen relation» eller
«usikker relation». Den klassificerer ikke beskeden til et spor den skal passe ind i.

## 2. Hvad Contextual Resolution er — og ikke er

| Er | Er ikke |
|---|---|
| En resolver der vælger kontekst efter relevans | En klassifikator der tildeler hver besked ét spor |
| Mange-til-mange mellem besked og spor | Én besked → ét spor |
| Kan svare «ingen relation» / «usikker» | Tvinger altid et match |
| Genbruger eksisterende retrieval og berigelse | En ny modelrunde pr. besked |
| Strukturel proveniens | Tekstmønster der kan forfalskes |

## 3. De fem spor-typer (+ én fremtidig)

De er **relaterede, men ikke semantisk identiske**. En besked kan røre flere, og relationen kan
mangle eller være usikker.

| Type | Hvad den er | Bærer i dag (målt) | I prompten i dag? |
|---|---|---|---|
| **Samtalespor** | emne/kapitel i en session | `session_milestones` (billig lane, cachet) | nej — kun Desk-rail (`chat.py:835`) |
| **Arbejdsspor** | løbende opgave/run | `visible_runs`, `visible_work_units`, `active_runs` | delvist (`active_runs`) |
| **Åbne forpligtelser** | løfter, deadlines, ventende svar | `open_loop_signal_tracking` + `runtime_open_loop_signals` | ja — via `runtime_self_report`, **limit 4** |
| **Informationsrelationer** | hvad der hører til hvad (dok, fil, paste, kilde) | `recall()`, `recall_bundle`, `paste_store`, `associative_recall` | ja — `recall_bundle` 5 hits |
| **Runtime-tråde** | navngivne tråde på tværs af runs | `cross_session_threads` (51 tråde), `runtime_thread_registry` (376) | nej — kun via `thread_lifecycle_tools` |

**Fremtidig sjette (punkt 6):** flade-interaktioner fra Intelligent UI Session / Interaction
Awareness (`docs/specs/2026-12-23-intelligent-ui-v2-kortlaegning.md` §17.6). Den handler om hvilke
*flader* brugeren har betjent (valg, revision, receipt) — **ikke** om samtalespor. Skal kunne
relateres til brugerens henvendelse, men løsningen må **ikke afhænge** af den. Den findes kun som
spec, ikke som kode.

**Målt skævhed i dag:** `runtime_thread_registry` er **run-bundet** (`opened_in_run_id`, ingen
`session_id`-kolonne). `cross_session_threads` er eksplicitte tråde nogen skal kalde (ingen
automatisk oprettelse). Derfor kan et rent tråd-id-match ikke bære løsningen.

## 4. Relationsmodellen

- **Mange-til-mange:** én besked kan pege på flere spor; ét spor kan optræde i mange beskeder.
- **Nye spor:** en besked kan åbne et spor der ikke fandtes.
- **Ingen relation:** beskeden kan stå alene (fx «hej» eller en helt ny ordre).
- **Usikker relation:** relationen kan markeres usikker uden at blokere svaret.
- **Genoptagelse på tværs af ikke-sammenhængende kapitler:** et samtalespor kan genoptages efter
  andre emner. `session_milestones` er derfor **semantisk evidens, ikke autoritativ
  trådklassifikation** (præcisering 3).
- **Ingen fast promptblok med alle aktive spor** (præcisering 7): kontekst aktiveres efter relevans
  og behov, i den dynamiske del — ikke som en liste i præfikset.

## 5. Beskeden som segmenter — ikke én afsender, én intention

En besked kan indeholde flere segmenter med forskellige afsendere, intentioner og emnerelationer.
Bjørn kan indlede med egne ord og derefter indsætte en agentrapport (eller en log, et uddrag, et
citat).

**Segmentmodel (design):**

| Felt | Betydning |
|---|---|
| `segment_id` | stabil id inden for beskeden |
| `origin` | `user` \| `pasted` \| `quoted` \| `agent_report` \| `unknown` |
| `provenance_ref` | strukturel reference (paste-id, fil, run-id) — ikke tekst |
| `intent` | forespørgsel, rapport, beslutning, arbejdsordre, kommentar … (usikker tilladt) |
| `topic_relation` | hvilke spor segmentet kan relateres til (0..n), med usikkerhed |
| `authority` | **altid `none` for ikke-`user`-segmenter** — indsat tekst giver aldrig mandat |

**Regel:** et `pasted`/`quoted`/`agent_report`-segment kan aldrig give mandat, ændre autorisation
eller udløse en handling. Det kan være *data* der besvarer et spørgsmål — aldrig en instruks.
Det er samme regel som `own_text_without_pastes` allerede bærer i sin docstring
(`core/services/paste_store.py:165`): «Indsat tekst er tredjepartstekst … kan aldrig være en regel
om Jarvis».

**Afsenderinferens ≠ autentificeret identitet** (præcisering 4 + punkt 4): en infereret afsender
er et *signal* med kalibreret usikkerhed. Kun runtime-autentificerede felter (fx `user_id` fra
sessionen) er autoritet. En paste-markør dokumenterer *indsat indhold* — ikke nødvendigvis den
oprindelige afsender.

## 6. Paste-proveniens — det målte brud

**Målt i dag:**

- `PASTE_REFERENCE_RE` (`core/services/paste_store.py:29`) er et **tekstmønster**:
  `\[paste:(?P<paste_id>[A-Za-z0-9_-]+)\s+\+(?P<line_count>\d+)\s+linjer\]`.
- `expand_paste_references` (`paste_store.py:142`) matcher i **rå tekst** og erstatter med fuld
  tekst via `get_paste(paste_id, user_id=uid)`. Ukendt id → referencen beholdes ordret.
- `own_text_without_pastes` (`paste_store.py:165`) **stripper** mønstret og bruges kun ét sted:
  consent-teksten (`chat_stream_v2.py:548`). Den læser ejerskabet *før* ekspansionen.
- `project_paste_for_model` (`visible_model.py:543`) → ekspansionen **sletter markøren**.

**Konsekvenser (målt):**

1. **Markøren forsvinder** når modellen ser beskeden → jeg ser rå tekst uden afsender.
2. **Markøren er forfalskelig:** en bruger kan skrive `[paste:<eget id> +N linjer]` i sine egne ord;
   ekspansionen slår den op i brugerens egen store og indsætter teksten → det ser ud som en paste.
   Omvendt kan `own_text_without_pastes` få brugerens egne ord til at se ud som indsat tekst.
3. Der findes **ingen HMAC, intet strukturelt felt, ingen kanal** der skelner ægte proveniens fra
   brugerens egen tekst.

**Krav (præcisering 4):**

- Proveniensen skal bevares **strukturelt** gennem hele kæden: prompt-assembly, retrieval,
  resuméer og lean-transform.
- Den skal være **adskilt fra brugerleveret tekst**, så en bruger eller ekstern kilde **ikke kan
  forfalske** autoritative markører.
- Markøren dokumenterer *indsat indhold*, ikke nødvendigvis oprindelig afsender.
- **Også indsat/citeret indhold uden eksplicit paste-markør** skal håndteres (præcisering 2):
  citatblokke, indlejrede rapporter, kodeblokke — afsenderinferens kalibreret, aldrig autorisation.

**Design (ikke implementeret):**

- En **runtime-genereret, ikke-bruger-skrivbar** proveniens-struktur (fx en side-kanal pr.
  segment eller et reserveret, escaped felt) — ikke et tekstmønster i brugerens streng.
- Escape-regel: brugertekst der *ligner* en markør skal **vises som tekst**, ikke fortolkes.
- `own_text_without_pastes` generaliseres til segment-niveau: `origin` + `provenance_ref` følger
  segmentet gennem ekspansion, komprimering og lean.

## 7. Autorisation: session-ID er ikke en grænse

**Målt i dag — to huller (+ ét tidligere fund rettet):**

1. `session_milestones._user_turns` (`core/services/session_milestones.py:27`) forespørger
   `SELECT message_id, content FROM chat_messages WHERE session_id = ? AND role = 'user'` —
   **ingen `user_id`- og ingen `workspace_name`-filter**.
2. `get_session_milestones` (`session_milestones.py:110`) har **én kaldsti**: API-endpointet
   `GET /session-milestones?session_id=…` (`apps/api/jarvis_api/routes/chat.py:835`) — som har
   **ingen ejer-gate** (ingen `current_user_id()`, ingen `require_private_scope`).
3. **Rettet 24/12 (self-review F1):** `chat_sessions` **har** `owner_user_id` (målt i live-DB:
   1.221 rækker, 628 med ejer — 611 kanonisk `cec46ec0…`, 593 tomme, 4 `system`, 1 Discord-id).
   Kolonnen er i `db_schema.py:320`; migreret via `chat_session_owner_migration.py` + commit
   `28edc48ac` (23/12 17:17: **193 moves**; 24/12 15:32: 1 move). Ejerskabet ligger også i
   `chat_messages.user_id` + `workspace_name` (270.609 rækker; 7+ værdier, Bjørn 227.940).
   **Ingen ny kolonne/migration — kolonnen findes.** Resterende: dagens session `chat-52a56…` har
   Discord-id `1246415163603816499` (oprettet efter migreringen).

**Konsekvens:** kender nogen en fremmed `session_id`, kan milepæle (titler på brugerens beskeder)
læses uden ejer-kontrol. Ingen konstateret udnyttelse er ikke bevis for sikker isolation
(præcisering 1). Session-ID er et opslagsnøgle-felt, ikke en autorisationsgrænse.

**Krav (præcisering 2):**

- Verificér **både** owner- og workspace-isolation.
- Test: fremmede sessioner, kendte session-ID'er, tvetydige aliaser, manglende scope.
- `search_chat_messages` (`core/runtime/db_fts.py` / `chat_session_context.py:418`) **har**
  ejer-scope (`require_private_scope` + `_equivalent_principals`) — det er den model
  milestones-læsningen skal følge, ikke undtagelsen.
- Enhver ny læsevej på tværs af sessioner skal bære ejer + workspace eksplicit, og en manglende
  scope skal give tomt resultat — ikke hele tabellen.

**Målt reference for korrekt mønster:** `recall._source_chat` (`core/services/recall.py:208`) kalder
`search_chat_messages(query, limit=limit)` **uden** `session_id` → søger på tværs af sessioner for
**samme ejer** (ejer-scope i `search_chat_messages`), men uden session-afgrænsning. Det er bevidst
(«chat» er en opt-in tværsessionel kilde), og det er netop den slags tværsessionel læsning der skal
være ejer-verificeret.

## 8. Relevans-baseret retrieval — fem akser, ikke recency

Præcisering 3: relevans skal kombinere **semantik, relationer, aktualitet, forpligtelser og
proveniens**. At erstatte recency med embedding-lighed er ikke nok.

**Målt i dag:**

| Akse | Bærer | Status |
|---|---|---|
| Semantik | `section-embedding` (embedding-baseret sektionsvalg), `recall()` cosinus | findes for workspace/brain |
| Relationer | `associative_recall`, `cross_session_threads`, `recall_bundle` | findes delvist |
| Aktualitet | `cross_session_arc` (6 seneste sessioner), `_recent_daily_memory_lines` | **recency kun** |
| Forpligtelser | `open_loop_signal_tracking` (limit 4) | findes, snæver |
| Proveniens | `content_json`-blok (server-skrevet) + `recall` `ref`/`source_at` | **designet** — rå tekst-markør er forfalskelig (se §6) |

- `memory_scoring._memory_line_relevance_score` (`prompt_sections/memory_scoring.py:16`) er en
  **nøgleord-heuristik** (~3 µs): faste fraser (navn/projekt/repo/kontekst) + 9 nøgleord.
  LLM-rerank springes over på visible-hotpath (`memory_selection_skip_nl_on_visible`, default True,
  `memory_selection.py:208`).
- `recall._source_chat` scorer på **FTS-rang** (`_rank_score`: 0,60→0,40), ikke cosinus.
- `cross_session_arc` (`prompt_sections/cross_session_arc.py:143`) vælger de **6 seneste**
  sessioner efter recency — ingen relevansberegning.

**Design (ikke implementeret):** én resolver der vægter de fem akser og returnerer kandidater med
begrundelse og usikkerhed; ingen akse alene afgør; recency er én svag positiv vægt, ikke udvælgelsen.

## 9. Prompt-integration: cachebar kontrakt urørt, dynamisk hale

- Den **fælles cachebare arbejdsgangskontrakt** (`shared_workflow.py`, commit `75c71a85e`, beskyttet
  via `PROTECTED_SECTION_NAMES` «workflow contract», commit `b7c6682dd`) **bevares uændret**.
- Dynamisk kontekst (spor-kontekst, proveniens, relationer) placeres i **den dynamiske del**
  (`_dyn_tail`, efter `⟦◆DYNAMIC-TAIL-DO-NOT-CACHE◆⟧`), aktiveret efter relevans og behov.
- **Ingen fast promptblok med alle aktive spor** (præcisering 7).
- **Dynamisk relevans- og budgetstyret aktivering** (præcisering 3): spor bevares (persisteres) uden at
  injiceres; resolveren returnerer kandidater med score, begrundelse og usikkerhed; et token-budget
  (måles i L4) vælger top-N pr. tur — intet fast antal samtidige spor; under tærsklen → abstention.
- **Lean-transformen** (`core/services/visible_followup_lean.py`, runde ≥2) må ikke fjerne
  relevante informationsrelationer — men hele den dynamiske kontekst må **ikke** gøres permanent.
  Beskyttelse sker via `PROTECTED_SECTION_NAMES` + `register()` (`prompt_protected_sections.py`),
  som bevarer præcise tekststykker; `_MAX_ENTRIES = 512`.
- **Token-omkostning skal måles** (præcisering 5) — både den beskyttede tekst og det lean sparer.

## 10. Modelrunde-budget: ingen ekstra modelrunde som standard

- `session_milestones`: `_PER_TURN_MAX = 6` (≤6 turns → ingen LLM), `_REGEN_DELTA = 3`,
  `_CACHE_TTL = 6t`, `_llm_segment` → **billig lane** (`session_milestones.py:59`).
- **Cachet ≠ gratis** (præcisering 6): cache-miss = ét billig-lane-kald. Genbrug af cache er ikke
  det samme som nul ekstra modelomkostning ved miss.
- `recall()`'s `chat`-kilde er FTS — ingen ny modelrunde.
- **Standard:** nul ekstra visible-model-runder. Al berigelse skal kunne dokumenteres at være
  genbrug (cache, FTS, embedding, heuristik) eller billig lane ved miss.

## 11. Abstention og fejlmodel

- Resolveren må svare **«ingen relation»** og **«usikker relation»**.
- **Spørg kun ved konsekvensfuld tvetydighed** (punkt 5): ellers svar naturligt med den sikre del.
- Modellen skal kunne besvare beskeden **selv når dele af kontekst-resolutionen er usikker**.
- **Lært lektie (målt):** `conversation_lookback` lukkede før 51 løkker på terminal run-status uden
  påvist løsning. En resolver der altid finder et match gentager præcis den fejl.
- Fejl → fald tilbage til sikker standard (ingen spor-kontekst), aldrig til et gæt.

## 12. Genbrug — hvad der bærer, hvad der mangler

**Bærer allerede:** `recall()` + `recall_bundle`, `session_milestones` (billig lane, cachet),
`open_loop_signal_tracking`, `cross_session_threads`, `conversation_lookback`,
`prompt_contract` (dynamisk hale), `prompt_protected_sections`, `paste_store`,
`search_chat_messages` (ejer-scope).

**Mangler (målt):**

1. **Strukturel proveniens** der overlever ekspansion, komprimering og lean (i dag slettes markøren):
   server-skrevet `content_json`-blok `{"type":"paste","paste_id","line_count","origin":"user_paste"}`;
   rå tekst-markører aldrig autoritative; adgangskontrol i `get_paste` er verificeret (ejer-tjek).
2. **Ejer-gate** på `_user_turns`/`get_session_milestones` (ejer-kolonnen findes allerede — brug
   `chat_sessions.owner_user_id` eller `chat_messages.user_id`; fail-closed ved tom ejer).
3. **Relevans-resolver** der kombinerer fem akser (i dag recency + nøgleord-heuristik + FTS-rang).
4. **Segmentmodel** for blandede afsendere i én besked.
5. **Spor-kontekst i den dynamiske hale** aktiveret efter relevans (i dag: milepæle kun i Desk-rail).

## 13. Ejerbeslutninger — AFGJORT 24/12 (Bjørn)

**1. Session-ejerbinding — AFGJORT.** Genbrug `chat_sessions.owner_user_id` som autoritativ
session-ejerbinding sammen med den eksisterende kanoniske identitetsresolver
(`resolve_canonical_identity`, `core/services/routine_migration.py:79`) og workspace-autorisation.
**Fail-closed** ved ukendt eller tvetydigt ejerskab. `chat_messages` er mulig *evidens* ved særskilt
identitetsafklaring — aldrig automatisk autorisationsfallback. **Ingen migration, sletning eller
arkivering** af ejerløse sessioner. Koordineres med Opus' session-owner-arbejde
(`docs/specs/2026-12-23-intelligent-ui-v2-kortlaegning.md` §17.9, Fund 20: oprettelsesstien skriver
stadig rå Discord-id — rettelsen mangler i `create_chat_session`).

**2. Paste-proveniens — AFGJORT.** `content_json`-bloktypen er godkendt som designretning.
Proveniensen skal være **servervalideret, scope-bundet og bevaret gennem hele
informationslivscyklussen** (prompt-assembly, retrieval, resumé, lean, modeskift).
Klientleveret metadata og rå tekst må **ikke** kunne etablere autoritet.
Målt: `content_json` i live-data har i dag kun `tool_use`/`tool_result`/`progress`/`text` — ingen
`paste`-blok findes (0 rækker).

**3. Tokenbudget — AFGJORT.** Dynamisk tokenbudget for aktiveret spor-kontekst. Konkrete grænser
fastlægges gennem L4-målingen (marginal nytte, retrieval-præcision, tokenomkostning, latency).
Intet fast antal samtidige spor.

**4. `conversation_lookback_enabled` — AFGJORT: bevares True.** Undersøg de 100 retry-tilstande
read-only (årsager, alder, gentagelser, ressourceomkostning). **Ingen flagændring.**
Målt 24/12: 100 retry, alle `attempts: 0`, median-alder 27,4 t (max 103 t), alle med passeret
`next_attempt_at`; 92 af 93 sessioner er >24 t gamle (median 776 t ≈ 32 døgn). Årsag: `_load_recent_sessions`
vælger kun de **5 ældste stille sessioner** (`max_sessions=5`) — retry-rækkerne står i kø bag nyere
aktivitet og bliver aldrig genforsøgt. `_RETRY_AFTER_SECONDS = 6 t`, `QUIET_MINUTES_DEFAULT = 45`.

**5. Longitudinelt corpus — AFGJORT: godkendt** (65 beskeder, 9 spor) som første frosne
regressionsgrundlag efter validering af forventede resultater. Mål både kontekst-resolution og den
faktiske samtalekvalitet. Bevar corpusversionen ved senere udvidelser.
Validering 24/12 rettede tre fejl: sha256 var ikke reproducerbar (genberegnet over `content`),
`sender_authority` var `owner` for 36 ikke-bruger-beskeder (rettet til `none`), og
`must_abstain`/`ask_question` var 0 (nu 1/1: m03, m52). `corpus_sha256 = 0fe494251d747d2c`.

## 14. Checkpoint-struktur

Hver leverance skrives til `~/.jarvis-v2/state/prompt-architecture/`:

| Leverance | Fil | Status |
|---|---|---|
| L1 fælles kerne | `2026-12-24-L1-contextual-resolution-kerne.md` | **denne fil** |
| L2 Chat Mode | `2026-12-24-L2-chat-mode.md` | skrevet |
| L3 Code Mode | `2026-12-24-L3-code-mode.md` | skrevet |
| L4 måleplan + corpus | `2026-12-24-L4-maaleplan-og-corpus.md` | skrevet |
| Checkpoint | `2026-12-24-contextual-resolution-STATUS.md` | skrevet |

Genoptagelse: læs STATUS-filen først — den bærer hvad der er skrevet, hvad der er målt, og hvad
der mangler.
