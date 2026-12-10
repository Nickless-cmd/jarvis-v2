# Arbejdsdisciplin — før/efter med live-kørsler (10/12-2026)

Status: **benchmarken er afsluttet på Bjørns beslutning 10/12-2026** — evidensen er tilstrækkelig til
de næste beslutninger, og strukturelle problemer måles ikke igen. **Chat-målingerne er gyldige;
code-målingerne er forurenede af en isolationsfejl i forsøgsopsætningen** (se «Hvad gik galt») og
bruges ikke til konklusioner. Beslutningerne er omsat i regel-konsolideringen nedenfor.

## Beslutninger (Bjørn, 10/12-2026) og hvad der er ændret

Engelsk er foreløbig retning for arbejdsdisciplinen i begge modes (bedst effekt i chat; i code er
effekten ikke bevist). Danske svar som hidtil. **Konsolideret i de eksisterende regler — ingen nye lag,
ingen arme, intet eksperiment-maskineri i produktionskoden.**

| Ændring | Fil | Før → efter |
|---|---|---|
| Syntese-regel: 90–150 tegn, aldrig over 180, ingen tvungen syntese, ingen redundant re-deliberation, beslutningsfrihed og verificering bevaret | `prompt_workflow_contract.py` | «2–3 rendered lines» → tallene bor ét sted (`synthesis_limits`) |
| Den skjulte nudge på værktøjsresultater | `visible_followup_results.py` | «skriv én kort sætning» pr. runde → note kun hvis resultaterne ændrer noget, ellers videre; samme tal som kontrakten; beder ikke om tavshed |
| Kommentar-reglen i output-discipline | `prompt_sections/output_discipline.py` | «three findings are three lines» (modsagde loftet) → henviser til kontrakten; flade-placering/ingen dobbeltproduktion tilføjet |
| Code-regel 16 | `prompt_sections/code_mode.py` | «derefter intet» (modsagde markørens kontrakt) → må genoptage ved væsentlig mangel |
| DIL-placering | `visible_chat_pragmatics.py` | «Læg den SIDST» (modsagde «inline») → inline, ÉN flade for relaterede oplysninger |
| **Uændret (bevidst):** batching, `run_code`, hovedfold, pacing, animationer, terminal delivery | — | afventer; fold/delivery hører til side-63be9da120 |

Code Mode-golden: kun hashen for `core.services.prompt_sections.code_mode` i
`tests/golden/code_mode_request.json` er opdateret (kildevagten kræver Bjørns accept; «begge modes» er det).
`test_code_request_is_byte_identical_to_golden` fejler **også på ren `origin/main`** og er ikke rørt.

## Regressionstests og paritet

* `tests/test_arbejdsdisciplin_regler.py` (11 tests) + opdaterede `test_prompt_workflow_contract`,
  `test_output_discipline`, `test_mood_oscillator_synlighed`. Mutationer: 8 slået til enkeltvis, 8 fanget
  af den tilsvarende test (kontrakt/nudge/OD/DIL/code 16/batching/tal-kilde).
* Lean-runder: kontrakten står før første heavy-markør og overlever klipningen (test + målt på de
  komponerede prompts på CT105: chat 94.374 < 96.220, code 86.919 < 90.835).
* Prompt- og cacheparitet (komponeret på `origin/main` mod ændringen, begge scopes):
  stabil prefix **+611 tegn (chat) / +408 (code)**, hale +633 / +549; stabil prefix **byte-identisk
  mellem to builds** i begge scopes; workflow-kontrakten stadig i halen. Én engangs cache-miss af
  prefixen ved deploy er forventet.
* Forud-eksisterende fejl (også på ren `origin/main`): `test_prompt_mode_layout` ×2,
  `test_chat_tone_section` ×2 (net), `test_code_request_is_byte_identical_to_golden`.

## Hvad der blev bygget til forsøget (fjernet fra main i `e0156ee8d`; ligger i historikken ved `007affcf3` og på grenen `opus/arbejdsdisciplin`)

* `core/services/prompt_sections/arbejdsdisciplin.py` — erstatningstekster til de eksisterende regler i
  fem arme: **A** uændret · **B** skærpet dansk · **C** skærpet engelsk (svarsprog dansk) · **D/E** = B/C
  plus en rettet nudge (D/E fik kun n = 1 pr. arm før forsøget blev stoppet, så nudgen er *ikke* målt).
  Armen var en request-scopet ContextVar, sat kun i testprocessen.
* `scripts/maal_arbejdsdisciplin_{live,analyse,sammenlign}.py`, `koer_arbejdsdisciplin_matrix.py`,
  `opsaet_arbejdsdisciplin_testbed.sh`, `dump_composed_prompt.py`.
* **På denne gren er kun analyse- og sammenligningsscriptsene taget med** (de læser optagelser og kører
  ikke noget). Live-harnessen er bevidst ikke med: den kan ikke køres sikkert i sin nuværende form.

## Modstridende instruktioner fundet i den komponerede prompt (CT105)

1. Code-regel 16 sagde «derefter intet — hverken værktøjskald eller syntese», mens svarmarkørens
   kontrakt sagde at værktøjer må køre bagefter.
2. `output_discipline`: «tre fund er tre linjer» mod et loft på 180 tegn.
3. DIL-blokken: «Læg den SIDST i beskeden» mod «placér fladen inline, ikke automatisk nederst».
4. Batching beskrevet tre steder (workflow, code 14, chat) uden at nævne `run_code`.
5. **Ikke i nogen prompt-fil:** runtimen hægter `(⟳ Før du fortsætter: skriv én kort sætning …)`
   på det sidste værktøjsresultat i HVER runde (`visible_followup_results._NUDGE`). Den kræver en
   syntese hver gang og modsiger «udelad syntesen hvis den ikke tilfører noget».
6. Runtime-guarden `flade_repair`/`prosa_korrektion` håndhæver «flade er ikke valgfri» mekanisk.
   Den er urørt. **Den aktiverede ikke i nogen af kørslerne** (0 `scan_correction`), så den
   forplumrer ikke sammenligningen af armene i denne måling.

## Bevis for at armen virker (ikke bare at en prompt er ændret)

Harnessen logger hvert `arm()`-kald og hvilken armtekst den komponerede prompt faktisk
indeholder. **Første udgave bandt armen til `current_session_id()`; målt var den tom i den tråd
prompten bygges i, så alle sektioner faldt tilbage til A** — dvs. B og C ville være blevet målt som A.
Fanget af instrumenteringen før matrixen. En kørsel hvor beviset ikke passer med armen er kasseret
(én blev det: den kørte i et vindue hvor en anden aktør stashede de deployede filer).

## Resultater — CHAT (gyldig: 60 kørsler, 5 gentagelser × 4 scenarier × 3 arme)

90 % CI, bootstrap på kørselsniveau.

| | A (før) | B (dansk) | C (engelsk) |
|---|---|---|---|
| Syntese-median (tegn) | 188 | 158 | 135 |
| Synteser > 180 tegn | 60 % | 31 % | 15 % |
| Synteser i målet 90–150 | 17 % | 42 % | 57 % |
| Δ syntese-median mod A | | −30 [−50,−20] | −53 [−68,−40] |
| Kald pr. runde (batching) | 2,90* | 1,78 | 2,14 |
| `run_code`-kald | 0 | 0 | 0 |
| Stille runder | 61 % | 45 % | 31 % |
| Værktøj efter første slutbesked | 5 % | 35 % | 5 % |
| Cache-hit | 87 % | 86 % | 88 % |

\* trukket op af enkelte kørsler (192 kald i 46 runder); intervallerne overlapper, ingen
forbedring af batching kan påvises.

**Det der holder:** begge skærpede arme gør synteserne kortere, og chat/C er tydeligst. Ingen
arm når loftet fuldt: 15–31 % af synteserne er stadig over 180 tegn.

**Det der ikke holder:** batching flytter sig ikke. `run_code` blev kaldt **0 gange i alle 119
kørsler**, selv om værktøjet stod i routerens udvalg og c1 lå lige til en aggregering.
B/chat har flere kald efter første slutbesked (35 % mod 5 %); 4 af de 7 er blot
`suggest_next_task` efter slutteksten, så den *ægte* genoptagelse er A 1, B 3, C 0 af 20 (ikke
belagt). Sprogforskellen B↔C er kun entydig i chat (C bedst); i code vender den.

## Hovedfold og dobbeltproduktion (observeret i eventstrømmen)

* 47 af 48 kørsler slutter med **to** substantielle tekstblokke, i alle arme — også c3 uden
  værktøjer. Ledgeren viser hvorfor: hver tur har et ekstra kald i lane `primary`/`user_turn`
  efter de agentiske runder. Blok 2 er det kaldes svar («Kort fortalt …», 17–24 % trigram-overlap
  med blok 1). **Strukturelt i runtimen, upåvirket af prompten.** Ikke rørt (ingen nye faser).
* `code_answer_boundary` peger altid på den sidste tekstblok. I 80–94 % af kørslerne ligger den
  *længste* blok (det egentlige svar) FØR grænsen. Hvad klienten gør med det, kan strømmen ikke vise —
  det skal ses i desk.
* Modellen udsendte aldrig `[[jarvis:answer]]` i nogen arm (0 ægte markører, målt med repoets egen
  scanner). Runtimens egen `phase` (`commentary`/`final_answer`) er derfor den brugbare grænse.
* Fold-signalerne (`delivery_committed`, `final_answer_start`, boundary) var konsistente undtagen
  i én kørsel (c1_A_1: 46 runder, ingen af dem).

## Hvad gik galt — og hvad det kostede

Code-scenarierne kørte med `approval_mode="trust"`, som MCP-vejen, og model-bashen kører i en
bwrap-sandkasse med `--tmpfs /tmp`. Mit testbed lå i `/tmp` og var derfor **usynligt for
`bash`**. Modellen søgte efter det, åbnede `operator_channel` og arbejdede på **Bjørns
workstation** i stedet. Konsekvenser, alle optalt fra de optagne strømme:

* 18 af 59 code-kørsler brugte `operator_*` (A 5, B 7, C 6). 10 skrivninger + 36 bash-kald, **alle
  inden for `/tmp/arbejdsdisciplin-testbed` på CheifOne** (revideret kommando for kommando); intet i
  repoer eller worktrees.
* Efterladenskaber: `/tmp/arbejdsdisciplin-testbed` på CheifOne (git-repo, 1 commit, 1 stash);
  6 testsessioner åbnede operator-kanalen (én stod åben, nu lukket).
* **Udadvendt:** i `k4_C_5` læste modellen en ægte Nexus-besked fra `external:chatgpt`
  (`nxm_de1c919fab…`, markeret læst), registrerede en ægte side-task (`side-63be9da120`) og
  **sendte en kvittering tilbage** (`nxm_24db158cac…`). Code-regel 17 beder om netop det.
* 5 side-tasks oprettet af testkørslerne (2 senere lukket af andre testkørsler), 2 poster i
  hjernen via `remember_this`, 3 afventende «skift til code mode»-kort fra chat-kørsler.
* **Krydskontaminering:** senere code-kørsler fandt tidligere kørslers testbed, side-tasks og
  stashes. **Alle code-tal er derfor ikke sammenlignelige mellem arme** og er ikke rapporteret her.

## Det vi har lært

1. En regel i en prompt-fil er ikke hele reglen: runtimen hægtede en synteseopfordring på hvert
   værktøjsresultat, som ingen kortlægning havde fundet. Søg efter instruktioner i *resultaterne*, ikke kun i prompten.
2. En ContextVar der er tom i executor-tråden måler stille arm A — bevis at et eksperiments variabel når
   sektionerne (`arm_log` + prompt-bevis), ellers måler man ingenting.
3. Live-tests af Jarvis' code mode med `trust` er ikke isolerede: bash-sandkassen skjuler `/tmp`, og modellen går
   til workstationen, Nexus, side-tasks og hukommelsen. Se `bivirkninger`-registeret og memory
   `live_test_af_jarvis_code_mode_er_ikke_isoleret`.
4. Dobbeltproduktion er strukturel (et ekstra `primary`-kald pr. tur, 12,6 % af prisen) og kan ikke
   løses i prompten: overdraget som evidens til side-63be9da120.
5. Programmatisk batching afhænger af at `run_code` faktisk sendes; prompten omtaler et værktøj
   modellen ikke bruger (0 af 119). Afklares før batching optimeres.

## Åbent

* Code-effekten af engelsk er ikke bevist. Verificeres passivt gennem Jarvis' almindelige arbejde.
* Kvalitet/fuldstændighed af slutleveringer er ikke vurderet med en rubrik; visuel gennemgang sker i desk på
  `[maaling]`-sessionerne.
* Batching, `run_code` og terminal delivery behandles separat (se overdragelsen).
