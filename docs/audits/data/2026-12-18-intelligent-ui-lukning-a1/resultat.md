# Lukning A1 — scenarie 14, 28, 29, 40, 41, 57, 80 (base 71d59456f)

Kun testfiler ændret (ingen produktionskode, ingen live-DB, ingen commit). Kørsler: målrettede pytest.
Samlet: 188 grønne (binding, store, revision, revision-rute, ack-route/state, deferred-standard, 4 privacy-filer) + 48 grønne (kvittering_proces, action_receipt, ack_connections).

## Nye tests (3 filer)
- `tests/test_jarvis_ui_binding.py::test_ref_til_andet_runs_tool_id_er_haard_fejl_gennem_normalisér`
- `tests/test_flade_revision_rute.py::test_foraeldet_expected_base_revision_giver_revision_konflikt_409`
- `tests/test_flade_revision_rute.py::test_uden_base_revision_er_raekkefoelgen_last_writer_med_fortloebende_numre`
- `tests/test_flade_render_ack_route.py::test_duplicate_http_ack_is_idempotent_and_does_not_change_outcome`

## Rækker

| # | Kriterium | Kørt test (resultat) | Manglende kontrol | Anbefalet |
|---|---|---|---|---|
| 14 | other-run same tool_id rejected | NY `test_jarvis_ui_binding.py::test_ref_til_andet_runs_tool_id_er_haard_fejl_gennem_normalisér` (grøn): ref registreret under run-b, `normalisér(run_id="run-a")` → hård fejl «findes ikke i samme tur» + `_DEGRADERET`; positiv kontrol: samme ref opløses under run-b. Plus `test_tool_result_binding_store.py::test_resultat_kan_kun_hentes_med_samme_tur_og_tool_id` (grøn). | Testen går gennem store-stien (tool_results=None). Bemærk: `_bind_refs` fejler lukket på ALLE refs når `_unclassified_checkpoint_restricted()` er sand (pilot/ulæsbart flag) — i den tilstand er afvisningen generel, ikke run-specifik; testen kører med flaget ikke sat. | **Bestået** |
| 28 | duplicate ack idempotent | `test_flade_render_ack_state.py::test_concurrent_duplicate_reports_have_one_accepted_transition` (grøn), `test_flade_ack_connections.py::test_capacity_and_deadline_do_not_extend_on_replay` (grøn), NY `test_flade_render_ack_route.py::test_duplicate_http_ack_is_idempotent_and_does_not_change_outcome` (grøn: 204 + 204; modstridende gentagelse ingen 5xx). | HTTP-testen asserter kun statuskoder; «ingen ny event» er bevist på state-niveau, ikke via HTTP. | **Bestået** |
| 29 | multiple clients distinct ack evidence | `test_flade_render_ack_state.py::test_two_clients_have_independent_evidence_and_bounded_capacity` (grøn), `test_flade_ack_connections.py` (hele filen grøn). | To rigtige browsere ikke målt (ikke krævet af kriteriet). | **Bestået** |
| 40 | stale write conflict | `test_flade_revision.py::test_foraeldet_grundlag_afvises_som_konflikt` (grøn). **Fund:** `test_flade_revision_rute.py:107` er `flade_id_afvigelse` (flade_id-mismatch), IKKE revision_konflikt — kortlægningens henvisning var forkert; ingen eksisterende rute-test dækkede revision_konflikt. NY `test_foraeldet_expected_base_revision_giver_revision_konflikt_409` (grøn): 409 med `kode=revision_konflikt`, seneste state urørt (rev 2/antal 2). | Ingen. | **Bestået** |
| 41 | concurrent update deterministic | `test_flade_revision.py::test_samtidige_processer_med_samme_grundlag_giver_en_gemning` (grøn: én saved + én conflict, rev 2). NY `test_uden_base_revision_er_raekkefoelgen_last_writer_med_fortloebende_numre` (grøn: revs 1,2,3, sidste vinder). | Uden base_revision er resultatet last-writer (sekventielt målt via HTTP, ikke parallelt på tværs af processer). Det er designet adfærd, ikke tavst tab af numre. | **Bestået** (med noteret last-writer-semantik uden base_revision) |
| 57 | retry after ambiguous timeout no reexecution | `test_flade_deferred_turn_standard.py::test_57_retry_after_ambiguous_timeout_never_reexecutes`, `::test_57_handler_failing_after_its_effect_is_never_reexecuted`, `::test_approved_call_with_unknown_outcome_is_never_reexecuted`; `test_flade_action_receipt.py::test_crashed_dispatch_stays_unknown_and_cannot_retry`; `test_flade_kvittering_proces.py::test_unknown_outcome_is_never_executable_across_processes` — alle grønne. | Ingen browser-timeout-måling (server-side kriterium dækket). | **Bestået** |
| 80 | no sensitive telemetry | `test_flade_telemetry_privacy.py` (14), `test_flade_action_receipt_privacy.py`, `test_flade_repair_log_privacy.py`, `test_flade_incident_privacy.py` — alle grønne (nu også kørt af mig; kortlægningen kørte kun den første). | Kriteriet er generelt formuleret; kun flade-området er undersøgt. Ældre logfiler kan stadig indeholde run-id/fejltekst (ikke renset). Telemetri uden for flade ikke undersøgt. | **Delvis** (flade-området bestået; hele kriteriet ikke bevist) |

## Opsummering
Bestået: 14, 28, 29, 40, 41, 57. Delvis: 80.
Matrix-filen er IKKE opdateret (ikke bedt om); status skal føres af Jarvis.
