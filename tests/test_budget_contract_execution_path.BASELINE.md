# Budget-kontrakt: uafhængig testbaseline

Testfilen `test_budget_contract_execution_path.py` er skrevet af en **uafhængig testagent**
(agent `9d306807`, assignment `asg-018add037397434f`) mod den faktiske execution-vej.
Den er kopieret ind **uændret** (sha256 `6ae5fec8…eed680`) og må ikke redigeres for at blive grøn.

Filen er acceptgrundlaget. Ændringer i producent-koden skal få den til at gå fra rød til grøn —
aldrig omvendt.

## Målte baselines

| Revision | Grønne | Røde | I alt | Målt |
|---|---|---|---|---|
| `d14f309c7` (agentens oprindelige kørsel) | 21 | 32 | 53 | 7/12-2026 |
| `72bef9a13` (efter fem kontraktbrud lukket) | 25 | 28 | 53 | 8/12-2026 |

Fremdrift fra første til anden måling: **+4 testcases**.

27 testfunktioner giver 53 cases, fordi hver kører parametriseret over `[server]` og `[local]` —
altså begge executor-veje gennem den samme kontrolstrøm.

## De 28 røde ved `72bef9a13`

Hver fejlende case kører i to varianter (`server`/`local`), så de 28 dækker 14 distinkte krav:

1. `test_db_only_open_fails_is_reported_as_unavailable_not_exhausted` — en DB-fejl ved åbning
   må ikke beskrives som «budget opbrugt».
2. `test_db_reserve_raises_after_a_refusal_gives_one_result_each` — et kast midt i reservationen
   må ikke tabe kald.
3. `test_budget_no_recursion_once_exhausted` — budgetudtømning skal stoppe afviklingen, ikke
   rekursere forgæves.
4. `test_cancel_before_next_dispatch_inside_a_wave` — stop skal håndhæves FØR næste dispatch
   inde i bølgen.
5. `test_cancel_at_wave_boundary_is_reported_to_the_caller` — afbrydelse ved bølgegrænsen skal
   nå kalderen.
6. `test_cancel_before_first_dispatch_cancels_every_ordered_call` — stop før første dispatch
   skal annullere alle bestilte kald.
7. `test_duplicate_call_id_does_not_overwrite_the_executed_outcome` — et gentaget call_id må ikke
   overskrive det faktisk udførte udfald.
8. `test_duplicate_operation_does_not_count_as_executed` — en dublet-operation må ikke tælles som
   udført.
9. `test_gate_rejected_result_does_not_look_successful` — et gate-afvist kald må ikke se udført ud.
10. `test_gate_rejected_call_does_not_count_as_executed_in_ledger` — gate-afvisning må ikke
    bogføres som execution.
11. `test_hook_blocked_call_gets_exactly_one_blocked_result` — hook-blokering skal give præcis
    ét resultat, ikke to.
12. `test_dispatched_call_without_result_is_never_described_as_not_dispatched` — et sendt kald
    uden svar må aldrig beskrives som «ikke dispatchet».
13. `test_unknown_outcome_replay_is_not_reported_as_without_side_effect` — ukendt udfald må ikke
    meldes som uden sideeffekt.
14. `test_unknown_outcome_same_operation_under_new_id_is_not_dispatched` — samme logiske operation
    under et nyt id må ikke dispatches igen efter ukendt udfald.
15. `test_executor_dies_in_second_wave_still_closes_the_round_plan` — et kast i bølge 2 skal
    stadig lukke rundens plan.

## Kendte, ikke-lukkede kontraktproblemer

- **Forsøgsbudgettet er afgrænset af `round_key`.** En ny agentisk runde får en ny nøgle, så et
  dispatchet kald med ukendt udfald kan genbestilles i næste runde som en almindelig gentagelse.
  Ukendte mutationsudfald skal kunne håndteres **på tværs af arbejdsrunder**.
- **Dedup må ikke blive et generelt forbud** mod identiske værktøjskald. En bevidst, autoriseret
  gentagelse er ikke en utilsigtet replay — gentagne læsninger kan være nødvendige for at
  verificere en ændret tilstand.
