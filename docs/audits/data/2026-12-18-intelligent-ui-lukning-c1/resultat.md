# Lukning C1 — descriptor/outcome-model (01, 03, 04, 12, 18)

## Rettet
- `core/services/tool_presentation_registry.py`: lukkede enums `OUTCOMES` (ok/pending/partial/failed) og `VERIFICATIONS` (verified/reported); `classify_outcome()` (fail-closed; `verified` kun når kilden har `verified is True` og outcome er ok), `project_outcome()` (enum-styret tekst, ingen rå felter), `Descriptor.field_classes` + `unclassified_fields()`.
- `core/services/jarvis_ui_guard.py`: `_tool_findes()` + afvisning i `tool`-grenen af `_diagnosticér` → tool-flade med ukendt værktøj bliver «død» (degraderes) ved render, ikke først ved klik. Kendte = statiske TOOL_DEFINITIONS + REGISTRY (pilotværktøjer). Opslagsfejl afviser ikke.
- Eksisterende test brugte opfundet værktøj `weather`; ændret til `get_weather` (reelt).

## Rækker
- 18: lukket (render-tid-afvisning, test `test_row18_*`). Forbehold: tjekker mod statiske definitioner, ikke rolle-/scope-filtreret liste.
- 03, 04: model + tests på plads (`test_row03_*`, `test_row04_*`). Mangler: ingen producent sætter endnu `outcome`/`verified` i rigtige værktøjsresultater, og ingen kort-renderer kalder `project_outcome` endnu.
- 01: delvist. Der findes intet routine create/edit-værktøj (søgning: kun `list_my_routines`, `prepare_routine_pause`), så ingen descriptor kan bindes; `project_outcome` er den sikre succeslinje.
- 12: delvist. `unclassified_fields` detekterer felter uden klasse, men er ikke koblet ind i projektorerne, og flag-gating af afvisning er uændret.

## Test
`pytest tests/test_tool_presentation_registry.py tests/test_jarvis_ui_guard.py tests/test_tool_presentation_contract.py` → alle bestået (se kørsel). Ingen DB-tests.
