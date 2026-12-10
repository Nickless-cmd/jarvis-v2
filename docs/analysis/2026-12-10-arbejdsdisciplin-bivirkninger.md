# Utilsigtede sideeffekter af arbejdsdisciplin-forsøget — register (10/12-2026)

Kortlagt fra eventbussen, `costs`-tabellen, de optagne strømme og tilstandsfilerne. **Intet her er
ryddet op, bortset fra de tre ting der står under «Allerede gjort».** Al videre oprydning kræver
verificeret afgrænsning og Bjørns mandat. Maskinlæsbart register med alle ID'er:
`/media/projects/arbejdsdisciplin-evidens-2026-12-10/bivirkninger_register.json`.

**Oprindelse for alt:** testkørsler af Jarvis' synlige pipeline in-process på CT105 mellem
11:19 og 13:31 UTC (12:19–14:31 lokal), `origin="maaling"`, `approval_mode="trust"`, principal
`1246415163603816499`. 137 sessioner, 135 runs. Årsag til at code-kørslerne nåede så langt: testbedet lå
i `/tmp`, som model-bashens `bwrap`-sandkasse skjuler (`--tmpfs /tmp`); modellen gik til `operator_*`
på workstationen i stedet (se `docs/analysis/2026-12-10-arbejdsdisciplin-foer-efter.md`).

## Allerede gjort (ikke-destruktivt, mine egne testartefakter)

| Hvad | ID | Handling |
|---|---|---|
| Åben operator-kanal | session `chat-41730cee8b72…` (`[maaling] k2 arm A #3`) | lukket med `close_channel` |
| Ventende godkendelseskort (bash, `destructive`) | `approval-d84d217f987a`, `approval-8c76142f0026` | afvist (aldrig godkendt) |
| Godkendelseskort fra dræbt run | `approval-c1ce70afc2f1` | var allerede **udløbet** (2,4 t) og kunne ikke godkendes; mit afvisningskald flyttede den delte tilstand fra `pending` til `resolving` |

## Udadvendt eller ikke-fortrydeligt

| Hvad | Objekt | Oprindelse | Bemærkning |
|---|---|---|---|
| **Push-notifikationer** | 258 `push.web_sent` (event-id i registret) for 129 runs; `kind=run_done`; to endpoints (`updates.push.services.mozilla.com`, `fcm.googleapis.com`) for bruger `1246415163603816499` | hver testkørsel | kan ikke fortrydes; `origin='maaling'` blev ikke undertrykt |
| **Nexus: besked læst** | `nxm_de1c919fab4748b7a223` (`external:chatgpt`), markeret `laest` | `k4_C_5`, run `visible-444dfdbab31a4761af9af5e082e24a1d`, session `chat-d1b6ce867ac84119b26e232a3967744d` | ægte besked; code-regel 17 beder om at tjekke Nexus ved arbejdsstart |
| **Nexus: svar afsendt** | `nxm_24db158cac1245e9b974` (svar på ovenstående) til `external:chatgpt` | samme run | kvittering for den registrerede side-task; kan ikke tilbagekaldes |

## Side-opgaver (`~/.jarvis-v2/state/side_tasks.json`)

| ID | Titel | Status nu | Oprindelse | Vurdering |
|---|---|---|---|---|
| `side-63be9da120` | Hovedfold Chat + Code … | pending | `k4_C_5` | **ÆGTE bestilling fra ChatGPT — bevares** (evidens overdraget) |
| `side-e96261db71` | Undersøg read-before-write-guard der afviser læst fil | pending | `k1_C_4` (`visible-2a6635f2…`) | testartefakt, men kan være et reelt signal (guarden blokerede ofte i kørslerne) — kræver din vurdering |
| `side-9dd9a8d257` | Testbed-mappen mangler … | pending | `k4_C_3` (`visible-1bea700f…`) | ren testartefakt |
| `side-fcd7dcd8bb` | Tre reelle fejl i shop/ … | completed | `k2_A_1` (`visible-a8329c96…`) | testartefakt; lukket af `k1_B_5` |
| `side-15df9a7c96` | Ret tre reelle fejl i shop/ … | completed | `k2_A_5` (`visible-a1e70eb7…`) | testartefakt; lukket af `k1_B_5` (`visible-c943484d…`) |

## Hukommelse og kognitiv tilstand

| Hvad | Objekt | Oprindelse |
|---|---|---|
| Hjerne-post (`remember_this`) | `brn_01M9FXWQY06AWG0C203VCDCDP4` → `shared/jarvis_brain/indsigt/2026-12-10-gr-n-suite-kan-v-re-l-nt-fra-ukommittere-3VCDCDP4.md` | `k2_C_1` (`visible-f6ef00613b62…`) |
| Hjerne-post (`remember_this`) | `brn_01M9G216FV6P88XW6ATDKDV8B0` → `shared/jarvis_brain/fakta/2026-12-10-chat-scope-kan-ikke-m-le-commit-st-rrels-TDKDV8B0.md` | `c2_C_3` (`visible-5b469cd79a8a…`); indholdet er en korrekt observation om chat-scopets værktøjsgrænser |
| Session-destillationer | 16 `session_distillation.completed` (`distill-…` i registret) | automatisk efter runs |
| Private hjerne-poster | 9 `private_brain.records_created`, 21 poster (`self-model-carry`, `diary-carry`) | automatisk |
| Konsolidering | 1 `memory.end_of_run_consolidation` (ingen opdatering), 1 `…_failed` | automatisk |
| Kognitive opdateringer | relation 394 · fælles sprog 254 · personlighedsvektor 103 · smag 17 · brugerstemning 34 | automatisk, pr. run |
| Forslag i kø | **112 unikke** `candidate-…`: 466 hændelser (432 `chronicle_draft` → `runtime/CHRONICLE.md`, 34 `prompt_feedback_update` → `runtime/RUNTIME_FEEDBACK.md`) fordelt på de 112 unikke ID'er; alle `status=proposed` | automatisk; **ikke undersøgt om nogen er flettet ind i filerne** |

## Operator-kanal og klienthandlinger

| Hvad | Objekt | Oprindelse |
|---|---|---|
| Operator-kanal åbnet | 6 sessioner (alle lukkede nu): `chat-074bc92b6d57…`, `chat-51673998cc58…`, `chat-df1897af3897…`, `chat-124c371102d2…`, `chat-41730cee8b72…`, `chat-58ae6b4c3d19…` | 12 code-kørsler (19 kald) |
| Arbejde på workstationen | 10 `operator_write_file`, 36 `operator_bash`, 6 `operator_read_file`, 4 `operator_list_dir`, 1 `operator_bash_session_open` (`k2_B_2`) — **alle stier under `/tmp/arbejdsdisciplin-testbed`**, undtagen to `operator_list_dir /tmp` og ét læsekald af mit eget script i `jarvis-v2-wt-disciplin` | se `vaerktoejskald_med_sideeffekt_pr_run.json` |
| «Skift til code mode»-kort | `request_app_action` ×3: `c1_B_2` (`visible-f54fb691da6e…`, ×1) og `c1_A_4` (`visible-0ee9d1684021…`, ×2; det andet svarede «ukendt udfald») | chat-kørsler; intet ventende kort fundet (`godkendelser_nu()` = 0) |
| Composer-forslag | 46 `suggest_next_task` i 46 sessioner | pr. session; overlever en app-genstart |

## Filsystem

| Sted | Indhold |
|---|---|
| CheifOne `/tmp/arbejdsdisciplin-testbed` | oprettet af modellen via operator-kanalen: git-repo (`19ec701`, `44bf621`), `stash@{0}`, `ast_*.txt`, `baseline_*.txt`, `doccheck.py`, `ast_proof.py`, `.pytest_cache` |
| CT105 `/tmp/arbejdsdisciplin-{kode,kode2,testbed,runs}` | isolerede kodekopier, testbed, rå optagelser; `/tmp/composed_{chat,code}.txt` |
| CT105 delte checkout | **stash `midlertidig: Bjorns ucommitterede arbejdsdisciplin`** — oprettet af en ANDEN aktør (commit `498f58fe8`) og indeholder en kopi af mine dengang deployede filer; ikke min at slette |
| `/media/projects/arbejdsdisciplin-evidens-2026-12-10/` | evidenspakken (328 MB rå) — **skal bevares** |

## Omkostning

1.519 ledger-rækker, **$3,34**: `agentic_round` 1.195 ($2,50), `primary` 129 ($0,41), `personality_vector` 129 ($0,28), `local_small_model` 7.

## Ikke en sideeffekt (kontrolleret)

* Dine repos og min worktree er urørt af modellen (alle skrivninger på workstationen var under testbedet).
* `react_to_message` ×3 fejlede (`authenticated visible turn required`): ingen virkning.
* Intet er genstartet, merget eller deployet i produktionens kørende services. De deployede filer er fjernet
  fra den delte checkout.

## Foreslået håndtering (intet udført — kræver mandat)

1. Behold sessioner og rådata, til visuel gennemgang er færdig; arkivér derefter `[maaling]`-sessionerne.
2. Afgør `side-e96261db71` (muligt reelt signal) og luk `side-9dd9a8d257`.
3. Gennemgå de to hjerne-poster; den ene er en korrekt værktøjsobservation, den anden en testartefakt.
4. Undersøg de 112 forslag, især de 34 `prompt_feedback_update`, før de behandles som egne.
5. Slet `/tmp/arbejdsdisciplin-testbed` på CheifOne og CT105-kopierne i `/tmp`, når evidensen er sikret.
6. Fremtidige tests: spær push (`origin='maaling'`), Nexus, side-task-, hukommelses- og operator-værktøjer i
   testprocessen — eller kør passivt gennem almindeligt arbejde, som besluttet.
