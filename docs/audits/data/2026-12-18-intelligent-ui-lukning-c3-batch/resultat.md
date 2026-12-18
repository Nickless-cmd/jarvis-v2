# Lukning C3 — række 15, 16, 44 (batch-identitet og replay)

Base 434db96ec. Ingen commit, ingen merge, ingen live-DB.

## Rettet
1. `core/services/visible_turn_accumulator.py::TurnAccumulator.add_tools` — kort-niveau-dedup på `(round_key, tool_use_id)` for både kald og resultater (første skrivning vinder, som `saet_disposition`). Tomme id'er dedupliceres aldrig; samme id i en ny runde er ikke en dublet.
2. `core/services/visible_followup_results.py::to_followup_results` — kald→resultat mappes på `call_id` når resultatet bærer det (ellers position, uændret). Før: `run_tool_batch`/`luk` leverer ét resultat pr. UNIKT id, så en dublet-id i `tool_calls` forskød efterfølgende kald (kald «b» fik «ikke udført»).

## Rækker
- **15: lukket for batch-vejen** (plan → followup → accumulator). Per-kald-mapping bevist: c2 `partial`/`error`, c1/c3 `ok`, hver med eget `tool_use_id`. Bemærk: testen kører `_RoundExecPlan` + projektion, IKKE hele `run_tool_batch` (async, kræver run/loop/executor).
- **16: lukket** for retry/reconnect-replay af samme tool_result og PTC ydre+indre replay (kort og resultat præcis ét pr. id, også med `content_protocol`).
- **44: lukket for widget-live** (sender altid fuldt snapshot; ny test med revisionshul). Spec-linjen står i widget-blokken (scenarie 41–45: «monotonic data revision within epoch»), så scenariet læses som widget-live.

## Kørt (alle grønne medmindre andet er anført)
Nye (19 inkl. eksisterende i epoch-filen):
- tests/test_batch_identitet_replay.py::test_batch_delvis_fejl_mapper_praecis_det_fejlende_kald
- ::test_dublet_id_i_batch_forskyder_ikke_naeste_kalds_resultat
- ::test_replay_af_samme_tool_result_giver_praecis_eet_kort
- ::test_replay_med_content_protocol_giver_eet_kort
- ::test_ptc_ydre_og_indre_replay_giver_et_kort_pr_kald
- ::test_samme_id_i_ny_runde_er_ikke_en_dublet
- tests/test_widgets_live_epoch.py::test_tabt_patch_med_revisionshul_resynkes_med_fuldt_snapshot
Uden rettelsen fejler 3 af dem (dublet-id, replay, PTC) — verificeret.

Eksisterende: test_widgets_live(_epoch), test_visible_tool_exec, test_ptc_dispatch, test_ptc_run_code, test_visible_round_identity, test_registered_tool_cards, test_sse_tool_result_block, test_visible_runs_sse_v2, test_tool_batch_truncation, test_turn_accumulator_wiring, test_visible_turn_accumulator, test_visible_followup_results, test_visible_followup_events: alle grønne (158 + 72).
tests/test_tool_client_projection_pilot.py: 21 grønne, 2 røde — `test_pilot_account_export_hides_historical_tool_rows` og `..._http_hides_nested_tool_result`; fejler IDENTISK uden mine ændringer (verificeret på base), urelaterede (account-export).

## Mangler
- 15: ingen end-to-end-test gennem async `run_tool_batch` med et fejlende kald; kun plan+projektion. Klientens `streamReducer.ts` er ikke testet for partial-batch-mapping.
- 16: ingen klient-reducer-test (streamReducer.ts) af replayet `tool_result`; dedup er serverside i akkumulatoren. SSE-v2-niveau-dedup af tool_result-frames er ikke tilføjet.
- 44: gælder scenariet også chat-stream-patches? Reducer har kun `tool_output_delta` (kasserer `seq <=` aktuel, men opdager IKKE huller i seq og har ingen resync) og flade-reparation (surface_id+revision). Kræver spec-afklaring; hvis ja, mangler gap-detektion + resync i `streamReducer.ts` — ikke lavet (uden for «mindste rettelse»).
