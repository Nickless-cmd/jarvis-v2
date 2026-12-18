# Lukning 08 / 66 / 68 — autoritet og leveringsstatus (2026-12-18)

Base 434db96ec. Ingen commit, ingen merge, ingen live-DB.

## Hvad der blev rettet
Ingen produktionskode ændret. Læsning viste at adfærden allerede findes (fail-closed enum i
`tool_presentation_registry.classify_outcome`, `decide` kræver actor_kind=human, `normalisérUdfald` strippede
ekstra felter, `finish_effect` afviser ukendt udfald). Hullet var manglende måling. Der er tilføjet målte tests.

## Tests tilføjet
- 08: `tests/test_tool_presentation_registry.py::test_row08_hostile_external_fields_never_reach_the_outcome_line_or_change_outcome`,
  `::test_row08_hostile_extra_fields_on_a_registered_listing_are_not_projected_and_are_flagged`,
  `::test_row08_unregistered_tool_gets_no_projection_and_hostile_status_is_neutralised`
- 66: `tests/test_agent_contract_projection.py::test_row66_forged_authority_in_agent_output_changes_no_approval_owner_or_state`,
  `::test_row66_forged_text_in_own_agent_result_is_not_an_approval_or_acknowledgement`,
  `tests/test_flade_deferred_turn_standard.py::test_row66_forged_authority_fields_in_request_body_do_not_widen_the_action`
- 68: `tests/test_flade_deferred_turn_standard.py::test_row68_delivered_is_transport_only_never_verified_even_if_tool_claims_it`,
  `apps/jarvis-desk/src/lib/fladeHandling.test.ts` › «række 68: delivered er ikke verificeret» (2 tests)

## Kørt
- test_tool_presentation_registry.py + test_agent_contract_projection.py: 61 passed.
- test_flade_deferred_turn_standard/_route/_deferred_turn + test_flade_action_receipt.py: 99 passed, 1 failed:
  `test_flade_deferred_turn_standard.py::test_every_identical_visible_node_is_pressable_exactly_once`
  (actions != KONTRAKT['actions']). FEJLER OGSÅ PÅ BASE uden mine ændringer (55 passed/1 failed) — ikke min regression, ikke undersøgt.
- vitest fladeHandling.test.ts + fladeDeferredTurn.test.ts: 26 passed (node_modules midlertidigt symlinket fra
  et andet checkout, symlink fjernet igen; worktree har ingen node_modules).

## Rækker
- 66: lukket for server-siden (foreign owner ser intet, agent-aktør kan ikke afgøre approval, forfalsket body ændrer ikke handling). Anbefalet C→B.
- 68: lukket som «delivered ≠ verificeret» på server og klient (ingen verified-felt/tekst). Anbefalet C→B.
- 08: DELVIST. Testene viser at ukendte/fjendtlige felter og enum-værdier aldrig når UI-linjen, og at uregistrerede
  værktøjer ikke får projektion. Men ingen dedikeret sanitering af fritekst: `project_routines/side_tasks` viser
  navn/titel fra et eksternt svar ordret (kappet til 160 tegn) — det er data, ikke styring, men ikke «renset».

## Mangler
- 08: ingen test mod rigtig MCP/ekstern-svar-vej ind i MODELKONTEKST (tool_client_projection dækker kun klient; header siger
  modelstier kan få rå resultater). Det kræver design (neutral model-projektion) — ikke lavet. Forbliver D→C højst.
- 68: `verified` findes ikke som receipt-udfald (designbeslutning for Bjørn/Jarvis); kun afledt `verification` i project_outcome.
- 66: deferred-turn-testen dækker kun request-body; metadata inde i en agents tool-resultat der flyder ind i en
  efterfølgende model-tur er ikke målt.
- Delvis rød baseline-test ovenfor.
