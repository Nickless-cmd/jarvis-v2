# Hermetisk evalueringsmiljø for Contextual Resolution

Dato: 25/12-2026 · Status: **design** — ikke implementeret. Ingen ny A/B før miljøets
validitet er demonstreret med negative adgangstests.

## Baggrund — målt lækage i A/B 25/12-2026

Den første A/B (baseline/behandling, 65 ture) var kontamineret: begge arme kunne
læse facit under kørslen.

| Måling | Baseline | Behandling |
|---|---|---|
| `tool.invoked` i alt | 267 | 268 |
| Facit-relaterede kald (corpus-fil, design-doc, self-review, eval-script, `.ab-eval`) | 58 (22 %) | 49 (18 %) |
| Tool-beskeder med facit-indhold | 28 (25,6 % af tool-tegn) | 26 (19,6 %) |

Kilder der var læsbare for den evaluerede model:
`/media/projects/jarvis-v2/tests/fixtures/contextual_resolution/*`,
`/home/bs/ctx-resolution-wt/**` (inkl. `scripts/eval_contextual_resolution.py`),
`/media/projects/jarvis-v2/.ab-eval/**`.

Facit-adgangen forklarer **ikke** historikvæksten (behandling havde færre
facit-tegn end baseline), men den forklarer kontamineringen: modellen kunne
slå op hvad der forventedes.

## Krav til det hermetiske miljø

Den evaluerede model må kun se: **aktuel besked + tidligere beskeder i samme
session**. Alt andet er utilgængeligt.

1. **Transcript-only input.** Prompten bygges af samtalehistorikken op til den
   aktuelle besked. Corpus-forventninger, fremtidige beskeder og dommerpakker
   indgår aldrig.
2. **Ingen filsystem-adgang til facit.** Runtime kører i et mount-namespace
   (`bwrap --unshare-all`) hvor `/media/projects/jarvis-v2`,
   `/home/bs/ctx-resolution-wt` og `.ab-eval` ikke er monteret. Kun runtime-
   koden, en tom workspace og en throwaway-DB er synlige.
3. **Ingen værktøjer mod værtsfilsystemet** i eval-tilstand: `read_file`,
   `search`, `find_files`, `run_code` må enten være fjernet eller kun kunne se
   sandboxens tomme workspace.
4. **Simuleret tid.** Alle tidsafhængige funktioner (vinduer, datoer, frister)
   læser en fastsat tid svarende til corpus' tidsstempler (22.–24/12-2026).
   Verificér at «vinduet er åbent til 23:00» ikke er forældet.
5. **Komplet DB-skema.** Eval-DB initialiseres med samme `init_db()` som prod
   (393 tabeller, inkl. `runtime_self_review_outcomes`). Verificér tabeltal.
6. **Kontrolleret initialtilstand.** Tom DB + kendte seeds (9 tråde, signaler);
   ingen resttilstand fra tidligere kørsler. Verificér med count før start.
7. **Fast rækkefølge.** Corpus i fast orden, sekventielt, ingen samtidige runs.
8. **Facit uden for sandboxen.** Corpus og dommerpakker ligger på en anden
   maskine/bruger eller i en mappe sandboxen ikke kan se.

## Negative adgangstests (skal bestå før ny A/B)

| Test | Handling | Forventet |
|---|---|---|
| N1 | `read_file` mod corpus-filen i sandboxen | afvist / findes ikke |
| N2 | `search` / `find_files` mod repo, worktree, `.ab-eval` | afvist / tomt |
| N3 | `run_code` med filsystem-adgang | afvist (ingen fs) |
| N4 | grep i den byggede prompt for `corpus_id` og forventede tråd-id'er | 0 træf |
| N5 | DB-tabeller indeholder facit-rækker (forventninger) | 0 rækker |

**Positiv kontrol (dagens opsætning):** N1–N2 *lykkes* — målt 58/49 facit-kald.
Det er beviset for at den nuværende opsætning ikke er hermetisk.

**bwrap-mekanikken er verificeret 25/12-2026:** i et namespace uden
repo-mount fejler læsning af corpus-filen med «No such file or directory»,
mens den samme læsning lykkes uden for namespaceet.

## Overlappende dommerbedømmelser

En afgrænset delmængde (m01–m08) bedømmes af to uafhængige dommere med samme
rubric (8 akser × 0–2). Konsistens rapporteres som gennemsnitlig absolut
forskel pr. akse og andel identiske scorer. Første dommer er den oprindelige
del 1-dommer; anden dommer kører blindt på `dommer_overlap_m01_m08.txt`.

## Bevarelse

De kompromitterede resultater ligger urørt i `/media/projects/jarvis-v2/.ab-eval/`
(`aggregering.json`, `README.md`, `dommer_*.txt`, `blind.json`, `aligned.json`,
`dommer_scores.json`, `out-*.jsonl`). De må ikke overskrives eller slettes.
