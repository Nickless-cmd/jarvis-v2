# Full Python checkpoint baseline — 2026-11-28

The untouched verified checkpoint `33f41676977a7ff9dd62c1200537928d0666e4cd`
was tested in `/tmp/jarvis-lifecycle-checkpoint`, independently of the implementation.

Command: `python -m pytest -q -p no:cacheprovider --timeout=45 --timeout-method=signal`.

Completed result: **50 failed, 25,857 passed, 15 skipped, 10 deselected,
6 xfailed**, 106 warnings, 1,761.99 seconds. This is a failing baseline;
these failures must not be described as a green full suite or attributed to the
new lifecycle implementation without differential evidence.

Full local log: `/tmp/jarvis-lifecycle-checkpoint-python-full.log`.
See [the implementation report](2026-11-28-runtime-finalization.md) for the
candidate comparison, targeted follow-up and acceptance status.

## Cross-check against the original main

All 50 failure IDs were selected explicitly on untouched `24f2ca517` in
`/tmp/jarvis-lifecycle-original` and repeated on checkpoint `33f416769`.
Both runs produced **44 failed, 6 passed**, with exactly the same 44 failing
IDs (12.67 s and 11.87 s). Those 44 are therefore confirmed before the task.
The following six full-suite failures passed both targeted runs; treat them as
order/environment-sensitive, rather than claiming an isolated reproducible
source regression:

- `tests/test_inbox_idle_waker_permission.py::test_continuation_baerer_samtalens_tilladelse`
- `tests/test_indre_puls.py::test_en_fejl_meldes_en_gang_men_igen_efter_den_er_rask`
- `tests/test_relation_creative_state_surface.py::test_relation_dynamics_er_udeladt_med_grund`
- `tests/test_self_repair_integration.py::test_failed_action_publishes_failure_event_and_pings_owner`
- `tests/test_turn_closed.py::test_en_lukket_tur_aabner_for_wakeup`
- `tests/test_wakeup_ticker.py::test_forfaldne_vaekninger_er_praecis_dem_dispatcheren_skal_tage[poster1-forventet1]`

Evidence: `/tmp/jarvis-lifecycle-original-baseline-cases.log`,
`/tmp/jarvis-lifecycle-checkpoint-baseline-cases.log`, and
`/tmp/jarvis-lifecycle-original-differential.json`.

## Exact baseline failure IDs

- `tests/test_agent_contract_wiring.py::test_real_execution_failure_settles_failed_with_the_same_single_run`
- `tests/test_agent_delvis_leverance_er_ikke_model_fejl.py::test_run_kode_uden_fase_faar_status_fasen`
- `tests/test_agent_memory_tools.py::test_a_text_only_policy_and_a_non_contract_spawn_get_no_memory_tool`
- `tests/test_agent_ufuldstaendig_baerer_tekst.py::test_teksten_bevares_naar_leverancen_er_ufuldstaendig`
- `tests/test_aktiv_session_vagten.py::test_de_fire_flyttede_gaar_gennem_vagten`
- `tests/test_aktiv_session_vagten.py::test_ingen_af_de_fire_tilfoejede_en_mobil_push`
- `tests/test_aktiv_session_vagten.py::test_kun_de_tilladte_skriver_direkte_i_en_session`
- `tests/test_approval_runtime_pending.py::test_pending_for_owner_finder_kort_paa_tvaers_af_samtaler`
- `tests/test_autonomi_koordinering_fem_steps.py::test_en_paamindelse_baerer_ikke_et_opgave_id`
- `tests/test_autonomi_koordinering_fem_steps.py::test_genoptagelsen_baerer_opgavens_id`
- `tests/test_autonomi_koordinering_fem_steps.py::test_genoptagelses_vaekning_binder_sin_samtale`
- `tests/test_central_mourning.py::TestLoggerFindes::test_loggeren_bruges_kun_hvor_den_findes`
- `tests/test_child_authority.py::test_værnet_giver_agenten_hele_sin_politik`
- `tests/test_cross_process_run_stream.py::test_runtime_owned_stream_survives_api_recreation_and_multiple_cursors`
- `tests/test_db_agent_feed.py::test_a_signal_carries_only_ids_and_state_and_is_sent_once_per_state_change`
- `tests/test_db_agent_wait.py::test_wait_registered_then_child_finishes_writes_exactly_one_system_marked_wake`
- `tests/test_dead_modules_verdicts.py::test_modulet_har_stadig_ingen_produktionskaldere[model_benchmark]`
- `tests/test_desk_toolnavne.py::test_desk_navne_findes_i_registret[lib/toolRound.ts-const NO_SUBJECT-NO_SUBJECT]`
- `tests/test_desk_toolnavne.py::test_desk_navne_findes_i_registret[lib/toolRound.ts-const VERBS-VERBS]`
- `tests/test_document_create_tools.py::test_praesentation_kan_laeses_tilbage`
- `tests/test_document_create_tools.py::test_regneark_faar_data_uanset_stavemaade[r\xe6kker]`
- `tests/test_document_create_tools.py::test_regneark_faar_data_uanset_stavemaade[raekker]`
- `tests/test_document_create_tools.py::test_regneark_faar_data_uanset_stavemaade[rows]`
- `tests/test_genoptag_afbrudte_koersler.py::test_SAMME_koersel_to_gange_giver_kun_ÉN`
- `tests/test_genoptag_afbrudte_koersler.py::test_TO_forskellige_koersler_giver_TO_genoptagelser`
- `tests/test_genoptag_afbrudte_koersler.py::test_doed_koersel_uden_journal_booker_STADIG`
- `tests/test_genoptag_afbrudte_koersler.py::test_et_massedoedsfald_har_et_loft`
- `tests/test_genoptag_afbrudte_koersler.py::test_genoptagelsen_naevner_HVILKEN_koersel`
- `tests/test_genoptag_afbrudte_koersler.py::test_indhentningen_genoptager_ALDRIG_den_samme_to_gange`
- `tests/test_genoptag_afbrudte_koersler.py::test_indhentningen_springer_de_besvarede_over`
- `tests/test_genoptag_afbrudte_koersler.py::test_indhentningen_tager_dem_ALLE_ikke_kun_den_foerste`
- `tests/test_genoptag_afbrudte_koersler.py::test_lytteren_indhenter_det_der_skete_FOER_den_abonnerede`
- `tests/test_genoptag_afbrudte_koersler.py::test_uden_run_id_deles_den_gamle_faelles_noegle`
- `tests/test_inbox_genstart_synlig.py::TestAabnePosterForsvinderIkke::test_afgjorte_poster_er_stadig_i_vinduet`
- `tests/test_inbox_idle_waker_permission.py::test_continuation_baerer_samtalens_tilladelse`
- `tests/test_indre_puls.py::test_en_fejl_meldes_en_gang_men_igen_efter_den_er_rask`
- `tests/test_mode_orientation.py::test_sektionen_er_ikke_tom_og_under_loftet[chat]`
- `tests/test_mode_orientation.py::test_warmeren_bygger_samme_orientering_som_live`
- `tests/test_ntfy_topic_ikke_i_kilden.py::test_de_gamle_kompromitterede_navne_er_væk`
- `tests/test_ntfy_topic_ikke_i_kilden.py::test_det_aktive_topic_navn_staar_ikke_i_kilden`
- `tests/test_relation_creative_state_surface.py::test_relation_dynamics_er_udeladt_med_grund`
- `tests/test_research_active_runs.py::test_active_runs_adds_research_snapshot`
- `tests/test_self_repair_integration.py::test_failed_action_publishes_failure_event_and_pings_owner`
- `tests/test_session_bound_process_restart.py::test_multi_worker_claim_race_has_exactly_one_winner_per_iteration`
- `tests/test_session_bound_process_restart.py::test_wake_survives_hard_restart_and_expired_claim_is_recovered_once`
- `tests/test_sidst_aktive_samtale_ejer.py::test_post_referat_med_tomt_sessionopslag_skriver_intet`
- `tests/test_task_facade_tom_owner.py::test_repo_alias_oploses`
- `tests/test_turn_closed.py::test_en_lukket_tur_aabner_for_wakeup`
- `tests/test_wakeup_ticker.py::test_forfaldne_vaekninger_er_praecis_dem_dispatcheren_skal_tage[poster1-forventet1]`
- `tests/test_ws_auth.py::test_alle_desk_kaldesteder_bruger_hjaelperen`
