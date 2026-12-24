# Rundebudget-mekanismer — kortlægning (side-2ad340e2b4, acceptkriterium 4) — rev. 3

Verificeret mod koden 24/12-2026. Ingen kode ændret. Rev. 3 efter andet review (changes_requested): rev. 2 udelod loop-gaten, kald-pr.-runde-loftet (5), council-deliberationens
rundeloft og routine-migrationens loft, og nogle fil:linje-henvisninger var forkerte (rettet, se «Rettelser rev. 3»).
Stier er relative til `core/services/` medmindre andet er angivet. «Alle» betyder: alle steder i `core/` der sætter, håndhæver eller
meddeler et RUNDE-loft eller tool-kald-loft (grep på `max_rounds|MAX_ROUNDS|round_limit|_MAX_CAPABILITIES_PER_TURN`). Perifere
tæller-lofter (`max_tool_only_rounds`, `max_empty_text_rounds`) er nævnt under A1/D2, ikke kortlagt hver for sig.
Mekanismerne er delt i A) tal der SÆTTER budgettet, B) hårde håndhævere og C) noter der FORTÆLLER modellen om det.

## A. Budgetsættere (hvor rundeloftet kommer fra)
| # | Mekanisme | Sted | Værdi / regel | Kaldere |
|---|-----------|------|---------------|---------|
| A1 | `AGENTIC_BUDGET_DEFAULTS` + `compute_agentic_loop_budget` | `affect_modulation.py:41` (default `max_rounds` 45, l. 65), funktion l. 214 | 45 runder; 18 ved resume (men ikke efter `pending-tool-intent`, `LOEB_TOER_FOR_RUNDER` l. 206, `loeb_toer_for_runder` l. 209); ≤12 ved pres ≥0,7, ≤20 ved ≥0,5 (fatigue/frustration/`body_pressure`) | `visible_runs.py:2358` → `_AGENTIC_MAX_ROUNDS` (l. 2364, fallback 100) bruges i `for _agentic_round in range(...)` (l. 2666), `_is_last_round` (fallback l. 2987-2991; primær afgørelse = D2 loop-gate l. 2961-2985) og `laeg_rundens_noter` (kald l. 3056). Samme dict leverer `max_tool_only_rounds` (l. 2541), `max_empty_text_rounds` (l. 2495), `round_total_timeout_s` (l. 3297) |
| A2 | `DEFAULTS["max_tool_calls_per_turn"]` | `affect_modulation.py:34` (30; affekt/krop sænker, l. 142-197, op til 40 l. 177) | **Rådgivende**, ikke håndhævet: vises som prompt-linje «Affect-sat denne tur» (`affect_modulation_section`) | `prompt_sections/emotion_sections.py:143-145`, `modulator_witness.py:165` (kun observation) |
| A3 | `_AGENT_TOOL_LOOP_MAX_ROUNDS` | `agent_runtime_base.py:131` (60) | loft for agent-loopet når der IKKE er deadline | `agent_runtime_base.py:517` (→ `run_tool_loop`), `agent_worker_runner.py:318` (sendes som `max_rounds` til sandboxet worker → `agent_worker_main.py:113`) |
| A4 | `_rutine_max_rounds` | `routine_runner.py:274` | politikkens `max_rounds`, default 8, klemt til 2..64; ugyldigt/bool → 8 | `routine_runner.py:746` → `execute_agentic` (`agentic_execution.py:368`, `range(1, max_rounds+1)`) |
| A5 | `_UDEN_RUNDELOFT` | `agent_loop_core.py:136` (10**6), sættes l. 881 | Når `deadline_at` er gyldig, ophæves rundeloftet: tiden er grænsen (målt 11/11-2026: median 3,5 s/runde). Mekanisme C1 kan derfor kun fyre uden deadline | `run_tool_loop` (l. 831); `_deadline_epoch` l. 139 parser `deadline_at`, som `agent_runtime_base.py:502-518` læser fra assignment |

## B. Hårde håndhævere (tool-kald-budget, ikke rundenoter)
| # | Mekanisme | Sted | Rolle | Kaldere |
|---|-----------|------|-------|---------|
| B1 | `Graenser` / `haarde_graenser()` | `execution_budget.py:256` / `:322` (læser runtime-state `execution_budget_hard_limits`, fail-closed `utilgaengelig`); defaults l. 239-242 (concurrent 12, attempts 3, dispatched/seconds 0 = ubegrænset) | Hårde akser pr. run, pr. runde, concurrency, forsøg, tid, shared/ancestor | `visible_tool_exec.py:754`, `simple_tool_executor.py:581` (bølgestørrelse), `execution_budget_projection.py:99`, `central_budget_awareness_surface.py:148`, `agent_budget.py:130`, `execution_budget.py:621,717` |
| B2 | `aabn_runde` / `genaabn_runde` | `execution_budget.py:606` / `:658` | Åbner rundens budget (`RundeFindes` ved dublet) | `visible_tool_exec.py:752,756`, `ptc_run_code.py:216` |
| B3 | `reserver` / `resterende` / `noter_dispatch` / `afregn` | `execution_budget.py:684` / `:1389` / `:978` / `:1208` | Atomisk reservation pr. kald; strammeste af runde/run/ancestor | `visible_tool_exec.py:997` (reserver), `:812,:1070` (resterende); `ptc_dispatch.py:483` (PTC-subkald debiterer RUNDENS budget) |
| B4 | `autonom_justering` | `execution_budget.py:391` | Genbruger `run_autonomy_context`s autonome loft (kun autonome runs) | `visible_tool_exec.py:747` |
| B5 | `agent_budget` (`authorize_run_budget`, `reserve`, `release`, `settle_assignment_in_tx`) | `agent_budget.py:107,270,374,465` | Mandat-/delegationsbudget for sub-agenter, læser B1 | `agent_task_facade.py:17`, `agent_council.py:161,298`, `core/tools/agent_contract_tools.py:384`, `core/runtime/db_agent_runtime.py:428` |

## D. Øvrige rundeloft og kald-pr.-runde-loft (udeladt i rev. 2)
| # | Mekanisme | Sted | Regel | Kaldere / læsere |
|---|-----------|------|-------|------------------|
| D1 | `_MAX_CAPABILITIES_PER_TURN` | `visible_runs.py:7293` (5) | **Loft på antal kald, men kun i planlægnings-/parse-stien**, ikke i eksekutoren: `visible_runs_capabilities.py:95` stopper tekst-markup-parsing ved 5 (`break`), og `_native_tool_calls_to_capabilities` snitter `tool_calls[:5]` (l. 7301) — den funktion har dog INGEN kaldere i `core/` (legacy). Eksekutoren (`simple_tool_executor.py:733,953`, `_snit_og_rapporter`) og admission (`visible_tool_exec.py:802-840`, `admit_round`) snitter i stedet til B1 `max_concurrent` (default 12, `execution_budget.py:240`), og de overskydende kald rapporteres via `tool.batch_truncated`. `_MAX_CAPABILITIES_PER_TURN` importeres i `simple_tool_executor.py:668,939` men bruges ikke dér (kommentar l. 573). Er ikke A2 (30, rådgivende) | `visible_runs_capabilities.py:95`, `visible_runs.py:7301` (legacy, ingen kaldere), `simple_tool_executor.py:587,733,953`, `visible_tool_exec.py:802-840` |
| D1b | `execution_limits.max_calls_per_round` / `round_limit_sentence` / `round_limit_short` | `execution_limits.py:17,28,38` | Model-vendt formulering af D1; læser `_MAX_CAPABILITIES_PER_TURN` (5) i stedet for at hardkode tallet. Promptens «kald nr. 6+ udføres ikke» matcher dermed ikke eksekutorens faktiske bølgeloft (B1, default 12) — en divergens mellem prompt og eksekutor | `prompt_sections/chat_mode.py:23-29`, `prompt_sections/code_mode.py:48-49` |
| D2 | `loop_gate` (graderet loop-kontrol) | `gate_loop.py:25`; RED hvis `rnd >= mx-1` eller `ce >= me-1` eller `ct >= mt-1` (l. 37); YELLOW ved `tool_pause` (l. 41) | **Afgør «sidste runde» i visible chat** (også tomme-tekst- og tool-only-tællere, A1). SKIP (gate-fejl) = hård stop; RED stopper kun hvis `gate_enforcement.is_enforced("loop_control")`; lokal backstop ved central-fejl | `visible_runs.py:2959-2991` via `central().decide("loop_control", …)`; registreret i `gate_shadow.py:37` og `central_catalog.py:35-36` |
| D3 | `_MAX_ROUNDS` / `max_rounds` i council-deliberation | `council_deliberation_controller.py:24` (8), parameter l. 120, loop l. 138, `force_conclude` ved `round_num >= max_rounds` l. 187 | Eget rundeloft for råds-deliberation; ingen rundenote | `agent_runtime_council.py:627` (`max_rounds=8`), import l. 347 |
| D4 | Routine-migrationens `permission_policy.max_rounds` | `routine_migration.py:401` (20 for `recurring`, ellers ikke sat) | Skriver loft ind i politikken, som A4 læser (ellers default 8). Kommentaren l. 399-400: 8 gav `round_limit` før syntese | læses af `routine_runner.py:274` (A4) |
| D5 | `execute_agentic` sidste-runde-regel | `agentic_execution.py:374` (`final_round = round_number == context.max_rounds`), `ExecutionContext.max_rounds` l. 114/264/286 (`max(1, …)`) | Selvstændig «sidste runde»-regel for rutiner (adskilt fra D2 og fra C1) | `routine_runner.py:785` |

## C. Noter (hvad modellen får at vide)
| # | Mekanisme | Sted | Trigger | Loop |
|---|-----------|------|---------|------|
| C1 | `_budget_note` (10/5/2) | `agent_loop_core.py:97` (`_BUDGET_NOTE_AT_REMAINING`, l. 94) | `remaining = max_rounds - rounds` ∈ {10,5,2} OG sidste besked er `tool`; `messages.append(role=user)` | agent `run_tool_loop` |
| C2 | `round_budget_notice` | `round_budget_notice.py:34` (`_VARSEL_FRA = 5`, l. 31; `tilbage = mx-1-r`, l. 47) | 0-baseret `round_index`, 1..5 tilbage; sidste runde giver `""` | visible chat + `execute_agentic` |
| C3 | `note_for_round` | `execution_budget_projection.py:164` (flag `awareness_enabled()`, l. 172) | diff-gated pr. run | visible chat |
| C4 | `_deadline_note` | `agent_loop_core.py:157`, tærskler `_DEADLINE_NOTE_MIN = (10, 3)` l. 127, injiceret l. 1015-1023 lige efter C1 | minutter til `deadline_at` ≤10/≤3, kun når sidste besked er `tool`, hver tærskel én gang | agent `run_tool_loop` |

### Kaldere (verificeret)
- **C1**: kun `run_tool_loop` (`agent_loop_core.py:1011`); den kaldes fra `agent_runtime_base.py:514` og `agent_worker_main.py:113`. Tests: `tests/test_agent_loop_core.py:326-374`.
- **C2**: `round_advisory_notes.py:79` (`laeg_rundens_noter`, kaldt fra `visible_runs.py:3054-3056` kun når `not _is_last_round`) og `agentic_execution.py:369` (`execute_agentic`, overskriver med afslutningsinstruktion på sidste runde; kaldt fra `routine_runner.py:785`, re-eksporteret `visible_runs.py:245`). Tests: `test_round_budget_notice.py`, `test_round_advisory_notes.py`.
- **C3**: `round_advisory_notes.py:88-89` lige efter C2; fejl logges og sluges. Tests: `test_execution_budget_projection.py`, `test_central_budget_awareness_surface.py`.
- **C4**: kun `run_tool_loop` (`agent_loop_core.py:1023`); kræver `deadline_ts` (A5).
- Afslutning ved udtømt budget: `agent_loop_core.py:1088` (nudge må ikke æde sidste runde → `stop_reason` «rundebudgettet løb ud») og `:1166` (ét afsluttende kald uden værktøjer med `synthesis_directive`).

## Rettelser
- **Rettet påstand:** tidligere «1 og 2 sender kun rundetal; ingen … tids-». Det er forkert for agent-loopet: C4 sender tidsnote (minutter til deadline). Korrekt: C1, C2, C3(rundetal/budgetprojektion) sender runder; kun C4 sender tid, og kun i agent-loopet. Ingen note sender kontekst-rest. Visible/rutine-loopet har ingen tidsnote.
- **Præcisering:** C1 fyrer kun når `max_rounds` ikke er sat til `_UDEN_RUNDELOFT` (dvs. ingen deadline).

## Rettelser rev. 3 (fil:linje)
- `affect_modulation.py:207` var en tom linje: konstanten er `LOEB_TOER_FOR_RUNDER` l. 206, funktionen l. 209.
- `visible_runs.py:2987-2991` er KUN fallback (`except`-grenen); «sidste runde» afgøres primært af loop-gaten (D2) l. 2961-2985.
- `tools/agent_contract_tools.py` og `runtime/db_agent_runtime.py` ligger under `core/`, ikke `core/services/`.
- Tilføjet D1-D5 (se ovenfor). Øvrige linjer i rev. 2 er genlæst i kilden og holder.

## Observationer / gaps
- Tærsklerne tæller forskelligt: C1 tæller `rounds` efter increment (1-baseret), C2 `max-1-r` på 0-baseret index. Off-by-one-risiko ved samling.
- C1 kræver `tool` som sidste besked; C2 har ingen sådan betingelse; C4 kræver samme som C1.
- I visible chat kan C2 og C3 begge lægge noter samme runde (C3 er diff-gated, C2 ikke).
- Agent-loopet (C1/C4) har ingen awareness-flade i projektionen (C3). 10/5/2 kan ikke erstattes før awareness også injiceres og måles dér.
- Fem uafhængige rundeloft-kilder (A1, A3, A4, D3, plus D4 som input til A4) og tre «sidste runde»-regler (visible: D2-gaten, med `_is_last_round` l. 2987-2991 kun som fallback; agent: `rounds >= max_rounds`; rutine: D5). To forskellige kald-pr.-runde-tal (D1=5 i parse-stien og i prompten, B1 `max_concurrent`=12 i eksekutoren, A2=30 rådgivende) — modellen kan få begge at se. Tidligere: tre kilder (A1, A3, A4) og to forskellige «sidste runde»-regler (visible `_is_last_round` l. 2987-2991 inkl. tool-only/tom-tekst-tællere vs. agent `rounds >= max_rounds`). A2 er ikke et hårdt loft trods navnet.
- Rundeloft (A) og tool-kald-budget (B) er adskilte akser: B-budgettet (inkl. PTC-subkald) er hårdt; C-noterne taler kun om runder/tid.

## Krav til regressionstests ved senere ændring
Behold uændrede: `test_agent_loop_core.py` (budget- og deadline-noter), `test_round_budget_notice.py`, `test_round_advisory_notes.py`, `test_execution_budget_projection.py`, execution_budget-tests, `tool_concurrency`-tests. Ny test: D1 (5), B1 (12) og A2 (30) må ikke give modsigende kald-pr.-runde-tal til modellen; D2-gaten og fallback l. 2987-2991 skal give samme «sidste runde»; `loop_gate`-tests og council-deliberationstests skal være uændrede. Ny test: A1/A3/A4 skal give samme `max_rounds` til noterne som til løkken; C1+C4 må ikke give mere end én rundenote pr. loop-type pr. runde; `_UDEN_RUNDELOFT` må ikke give C1-note.
