# Toolbox Audit — hele registret og kernen · 7/30/90 dage

Read-only audit (Nexus-forslag `nx-ba716a6fc48a`, intake `side-40227bb62d`).
Ingen ændringer i kode, prompts, flags, routing, tilladelser, data eller drift.

## Skæringstidspunkt og kilder

- **Skæringspunkt:** 2026-12-28 06:40 UTC (07:40 CET). Alle vinduer regnet herfra.
- **7 dage:** 2026-12-21 06:40 UTC → 2026-12-28 06:40 UTC
- **30 dage:** 2026-11-28 06:40 UTC → 2026-12-28 06:40 UTC
- **90 dage:** 2026-09-29 06:40 UTC → 2026-12-28 06:40 UTC

| Kilde | Indhold | Dækning fra | Dækningsgrad |
|---|---|---|---|
| `events` (kind `tool.invoked`) | model-initierede værktøjskald, tidsstemplet | 2026-12-14 | 14 dage → 7d ✓, 30d delvis, 90d ✗ |
| `events` (kind `tool.completed`) | udfald pr. kald (ok/error/timeout/…) | 2026-12-14 | 14 dage |
| `events` (kind `tool.execution_timing`) | latens (`process_ms`) | 2026-12-14 | 14 dage |
| `tool_router_decisions` | eksponering pr. tur (selected/core/picks) | 2026-11-13 | 45 dage → 7d ✓, 30d ✓, 90d delvis |
| `tool_router_load_more` | load_more-opslag | 2026-05-06 | 237 dage → alle ✓ |
| `agent_tool_calls` | agentkald (CLI-ruter) | 2026-09-10 | 109 dage → alle ✓ |
| `tool_usage` | kumulative tællere | — | **kan ikke bruges som periodetal** (ingen tidsstempler) |

## Datamangler (eksplicit)

1. **90-dages vinduet kan ikke måles for modelkald.** `events` dækker kun 14 dage (fra 14/12-2026). For 90 dage findes kun agentkald (109 dage) og load_more (237 dage).
2. **`tool_usage` er kumulative totaler** uden tidsstempler pr. kald — forslaget forbyder dem som periodetal, og de er ikke brugt som det.
3. **Fejltyper pr. værktøj er ikke målbart.** `tool.error` bærer `source` (alle 383 er syntetiske `attention_blink`), ikke værktøjsnavn. Fejlraten er derfor målt via `tool.completed`'s `status`-felt i stedet.
4. **Schema-tokenpris pr. værktøj er ikke målt.** Der findes ingen logget størrelse pr. schema i de tilgængelige kilder.
5. **Retries pr. værktøj er ikke målt** (kræver parring af call-id'er på tværs af runder; ikke gjort i denne omgang).

## Registret

- **551 værktøjsdefinitioner** i `get_tool_definitions()`.
- **Kerne-limit: 70** (`settings.tool_router_always_core_size`), **pinned: 34** (var 36; `todo_add` fjernet i `a262de2d8`, `discord_channel` i `b0cb38c8`).
- **Eksponering pr. tur (30 dage, 8.909 ture):** 91,6 selected · 68,7 always_core · 25,0 embedding_picks.
- **Brugt i `tool.completed`-vinduet (14 dage): 127-128 unikke værktøjsnavne.** **Ikke kaldt i vinduet: 429-430 af 551.**

⚠️ **Tallene er øjebliksbilleder.** `events` vokser mens der måles — hændelsestallet blev aflæst til 45.148,
45.184 og 45.192 i tre på hinanden følgende målinger. Der er ikke låst til et cutoff-id. Unikke navne svinger
127-128 og «ikke kaldt» 429-430 i takt med at vinduet glider.

⚠️ **6 af de unikke navne er ikke registerposter:** `agent_note`, `bash_session`, `call_loaded_tool`,
`vis_widget`, `weather`, `wt_bash`. De logger under `tool.completed` uden at stå i kataloget (551). Derfor:
128 unikke − 6 = 122 registerposter kaldt → 551 − 122 = **429**.

### Rettelse 28/12 — `tool.invoked` var en ufuldstændig kaldskilde

Første udgave af denne audit talte kald fra `events` kind `tool.invoked` og fik «61 brugt / 494 aldrig kaldt».
Den kilde er **ufuldstændig**: den fangede kun 61 værktøjsnavne over 30 dage, mens `tool.completed` har 45.184
events og 128 unikke navne i samme vindue. `write_file` (311 kald), `inbox_done` (106) og `pause_and_ask` (23)
stod som «aldrig kaldt» i `tool.invoked` — de er kaldt. `tool.completed` er den fulde kaldskilde.

⚠️ **`tool.completed` dækker kun 14 dage (fra 14/12-2026)** — så «ikke kaldt» betyder «ikke kaldt i de 14 dage
kilden dækker», ikke «ikke kaldt på 30 dage». `tool_usage.last_used_at` bruges til at skelne: af de 430 har
**257 ingen `last_used_at` (aldrig brugt) og 173 har en `last_used_at`**. Kontrolmåling 28/12: ingen af de
«ikke kaldte» har `last_used_at` inden for de sidste 14 dage — en tidligere angivet gruppe på 4 var en
grupperingsfejl og findes ikke ved kontrolmåling.

## Kald pr. værktøj (7/30 dage, `tool.invoked`)

| Værktøj | 7 dage | 30 dage |
|---|---|---|
| read_file | 816 | 1135 |
| search | 797 | 1064 |
| operator_bash | 57 | 1044 |
| run_code | 215 | 314 |
| find_files | 127 | 242 |
| web_fetch | 150 | 186 |
| list_side_tasks | 104 | 167 |
| bash | 76 | 136 |
| nexus_post | 2 | 133 |
| mcp | 90 | 91 |
| vaelg_flade | 65 | 82 |
| recall | 52 | 71 |
| inbox | 49 | 63 |
| web_search | 33 | 50 |
| list_agents | 18 | 50 |
| db_query | 3 | 49 |
| central_query | 31 | 47 |
| git_log | 22 | 36 |
| wt_bash | 12 | 35 |
| load_more_tools | 17 | 33 |

## Udfald (30 dage, `tool.completed`)

- **ok:** 41.933 (92,9 %)
- **error:** 1.681 (3,7 %)
- **approval_needed:** 298 · **guard_blocked:** 187 · **timeout:** 178 · **denied:** 37 · **gate_blocked:** 14
- **Succes i første forsøg:** ikke målt (kræver retry-parring).

## Latens (30 dage, `process_ms`)

| Værktøj | kald | gns. ms |
|---|---|---|
| bash | 18.701 | 3.371 |
| bash_session_run | 4.464 | 3.724 |
| call_loaded_tool | 745 | 4.758 |
| operator_bash | 103 | 4.410 |

## load_more → call_loaded_tool

- `load_more_tools` kaldt 33 gange på 30 dage (`tool.invoked`).
- `tool_router_load_more` har 1.071 rækker på 30 dage.
- **Genopslag af allerede synlige værktøjer** er ikke isoleret målt i denne omgang (findes som kendt problem: ~15 % af hentede navne lå allerede i turens function-defs, målt 30/9-2026).

## Agentkald

- **30 dage:** 22.618 kald / 30 unikke værktøjsnavne (`agent_tool_calls`).
- **90 dage:** 25.349 kald.
- Top 90 dage: Bash 8.309 · read_file 4.584 · run_command 3.588 · command_execution 2.978 · Read 1.260.

## Oversete evner — kandidater (429 ikke kaldt i 14-dages-vinduet)

Grupperet efter mistanke om at være nyttige men usynlige:

- **Side-opgave-livscyklus:** `activate_side_task`, `check_good_enough`, `archive_brain_entry`
- **Kalender:** `calendar_create_event`, `calendar_list_events`
- **Browser:** `browser_click`, `browser_navigate`, `browser_read`, `browser_screenshot`, `browser_submit`, `browser_switch_tab`, `browser_type`, `browser_find_tabs`
- **Sikkerhed:** `check_email_breach`, `check_password_breach`
- **Plan/mood:** `approve_plan`, `adjust_mood`, `capture_emotion_tag`, `calculate`
- **Session/checkpoint:** `bash_session_open/close/list`, `checkpoint`, `cancel_task`, `cancel_self_wakeup`

**Skal skelnes** (forslagets punkt 3): sjældent nødvendigt · usynligt · forkert scope · uklart schema · reelt fravalgt. Denne audit har kun målt *at* de er ubrugte — ikke *hvorfor*. Årsagsbestemmelse kræver læsning af hver enkelt kaldesti (ikke gjort her).

## Prioritering (foreløbig, ud fra målte tal)

1. **Behold i kerne:** read_file, search, run_code, find_files, web_fetch, operator_bash, bash, list_side_tasks, nexus_post, mcp, inbox, recall.
2. **Tilbyd kontekstuelt:** de 61 brugte uden for kerne (fx git_log, db_query, central_query, vaelg_flade).
3. **Genopdag:** side-opgave-livscyklus, kalender, browser — målt 0 kald, men de dækker opgaver der nu løses via shell.
4. **Forbedr:** `load_more_tools` → `call_loaded_tool` (4.758 ms gns.) — to-trins-flowet er dyrt.
5. **Sammenlæg (papir):** `git_log`/`git_status`/`git_diff`/`git_branch` → én `git`-familie; `bash`/`bash_session_*` → én familie.
6. **Overvej udfasning:** de 494 ubrugte — men først efter årsagsbestemmelse.

## Årsagsbestemmelse af de 429 (målt 28/12, `tool.completed` + `tool_router_decisions`)

De 429 er ikke én fejl. Fordelt efter om routeren nogensinde har eksponeret dem (30 dage, 8.913 beslutninger):

| Kategori | Antal | Betydning |
|---|---|---|
| Eksponeret mindst én gang | 398 | i `selected_names` — synlig, men ikke kaldt |
| Kun kandidat-pick | 11 | i `embedding_picks`, aldrig valgt ind |
| Aldrig valgt | 20 | hverken pick eller selected |

**5 af de 429 står i den faste kerne hver tur (67 navne) og er ikke kaldt i vinduet:**
`discord_channel` (sidst 22/9) · `gmail_get` (13/11) · `gmail_send` (13/11) · `goal_create` (29/9) · `todo_add` (25/11).

**Mest eksponerede uden ét kald (router-valgte):** `propose_new_skill` 4.496 · `set_flag` 4.065 ·
`get_news` 4.012 · `render_mermaid` 3.878 · `ci_vent_paa` 3.774 · `pdf_create` 3.585 ·
`curiosity_search_events` 3.344 · `nudge_vent` 3.249 · `revise_plan` 3.226 · `think_language` 3.100.

**Forklaringen på at kerne-medlemmer ikke kommer ind:** `_always_core_set` er frekvens-drevet — pinned ∪
top-N over 7 dages `tool.invoked`. Et værktøj med nul kald kan pr. konstruktion ikke komme ind i top-N.
Undtagelsen er `_KOLDSTART_KERNE` (gmail_get, gmail_send). De 5 ovenfor er derfor i kerne via pinned/limit,
ikke via kald.

## Usikkerheder

- 30-dages tal for kald dækker reelt 14 af 30 dage (events fra 14/12).
- 90-dages kaldtal findes kun for agenter, ikke for chat/code-modelkald.
- Latens er kun målt for de fire værktøjer der logger `process_ms`.
- «Oversete» betyder ubrugt — ikke at evnen mangler værdi.
