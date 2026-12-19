# Lukning B2 — scenarie 09, 13, 27, 38 (base 71d59456f)

Ny testfil: `tests/test_intelligent_ui_lukning_b2.py` (kun test; ingen produktionskode; ingen live-DB; ingen commit).
Kørsel: `pytest tests/test_intelligent_ui_lukning_b2.py tests/test_jarvis_ui_binding.py tests/test_flade_render_ack_state.py` → 24 passed (7 nye).

Spec (`docs/specs/2026-12-15-intelligent-ui-vnext.md:53-55`) indeholder KUN scenarienavnene — ingen yderligere definition af «reference», «late ack» eller «nested secret field». Kriterierne nedenfor er derfor navnet læst bogstaveligt.

## 09 — malicious nested secret field
- **Kriterium:** indlejret hemmeligt felt når ikke klienten (stream, historik, export) — både ref-vej og ikke-ref-vej, med pilot-flag til.
- **Kørt:**
  - `tests/test_reference_vertical_production.py::test_projection_pilot_blocks_owned_durable_nested_reference` → **FEJL (miljø)**, 2 forsøg: (1) `OSError Read-only file system: ~/.jarvis-v2/tool_results/…` (tool_result_store skriver til rigtig home); (2) med `JARVIS_HOME=/tmp/…` afviser `tests/conftest.py:607` fixturen `isolated_runtime` (test-vagt: tmp-JARVIS_HOME tolkes som prod-DB). Stoppet efter to forsøg jf. instruks.
  - `tests/test_intelligent_ui_lukning_b2.py::test_09_ikke_ref_vejen_projektion_skjuler_indlejret_hemmelighed` → bestået (project_tool_result/arguments/visible_trace skjuler NESTED-SENTINEL med restriktion = True; patchet `_unclassified_checkpoint_restricted`, ikke det rigtige DB-flag).
  - Tidligere kortlægning: `tests/test_classified_source_model_gate.py:135` grøn.
- **Mangler:** (a) :530-durable-ref-testen er ikke bevist grøn; (b) historik (`project_historical_session`) og export/share-sentinel for ikke-ref-vejen ikke målt; (c) selve flag-læsningen (`_enabled()` via runtime_state_kv) ikke kørt med flag til; (d) default `_enabled()`=False ⇒ ingen beskyttelse uden flag (kendt flag-afhængighed).
- **Anbefalet status: Delvis.** Blokering er miljø, ikke bevist kodehul. Ikke afprøvet (ud over mine to forsøg): `HOME=<tmp>` uden JARVIS_HOME, så Path.home()/.jarvis-v2 er skrivbar og adskilt fra fixturens tmp-DB — foreslås som næste forsøg.

## 13 — same-run wrong tool_id rejected
- **Kriterium:** reference til forkert/ukendt tool_id i samme run afvises; et andet runs tool_id afvises.
- **Kørt (alle bestået):**
  - `test_13_samme_run_forkert_og_ukendt_tool_id_afvises_inline` — to resultater i samme run; ukendt id → «findes ikke i samme tur»; forkert id/sti → «stien findes ikke», ingen krydslæsning.
  - `test_13_store_vejen_samme_run_forkert_id_og_andet_runs_id` — ægte `tool_result_binding_store.hent(run_id, …)`: andet runs id afvises, genbrugt id i andet run læser kun eget, tom run_id læser intet.
  - `test_13_med_restriktion_taendt_afvises_alle_ref_inkl_korrekt_id` — med restriktion til afvises alt (fail-closed).
- **Mangler:** id-opslag nås kun med `_unclassified_checkpoint_restricted` patchet til False (testet; i produktion med flag til afvises alle refs — scenarie 12 / by design). Ref-formens tegnsæt `[A-Za-z0-9_-]+` ikke separat testet.
- **Anbefalet status: Bestået.**

## 27 — late ack cannot alter newer revision
- **Kriterium:** sen ack på rev 1 efter rev 2 ændrer ikke den nyere revision.
- **Kørt (bestået):**
  - `test_27_sen_ack_paa_rev1_efter_rev2_kan_ikke_aendre_nyere_revision` — durable sti (`flade_late_tickets.issue` + `flade_ack_authority.record_scoped` med ægte signeret bearer): rev 1 durable billet, `revise` → rev 2; sen ack (`rendered` og `render_failed`) på rev 1 → `rejected`; rev 2 forbliver `server_accepted`; durable `observation` for rev 1 forbliver `unknown`; forfalsket rev-2-billet med rev-1-nonce → `rejected`.
  - `test_27_durable_opslag_med_forkert_revision_giver_ingen_evidens` — `lookup_evidence_locked` med rev 2/3 → None.
  - Eksisterende: `tests/test_flade_render_ack_state.py` (grøn).
- **Observation (ikke hul i kriteriet):** `RenderAckRun.revise` har ingen produktionskalder (grep i core/ og apps/), og `flade_late_tickets.issue` afviser `revision != 1`. Rev > 1 findes dermed ikke på den durable sti i dag; scenariet er opfyldt strukturelt, og rev 2 kan ikke ack'es durable. Testen simulerer rev 2 via `revise` på run-state. Hvis revise senere kobles på, skal testen udvides med en durable rev-2-billet.
- **Anbefalet status: Bestået** (med note ovenfor). HTTP-ruten for ack er ikke kørt i denne test (record_scoped er kerne-stien ruten kalder).

## 38 — cross-workspace reference denied
- **Kriterium:** reference (flade-revision) til fremmed workspace afvises.
- **Kørt (bestået):** `test_38_get_hent_og_liste_med_fremmed_workspace_afvises_uden_laek` — gem som bjorn; egen kontekst kan GET hent og liste; kontekst mikkel mod `workspace=bjorn`: GET `/flade/revision`, `/flade/revisioner` og `?revision=1` → 403 uden sentinel i svar; eget workspace giver `null`/tom liste (ingen lækage); POST i fremmed ws → 403. Eksisterende: `test_flade_revision_rute.py::test_fremmed_workspace_afvises`, scope-pilot-tests (kortlægning).
- **Mangler:** spec definerer ikke «reference» ud over navnet; målt er revision-rutens workspace-reference (hent/liste/gem). Andre referencetyper på tværs af workspace (reference-kontrakt `rr:` ref-id'er, widgets_live) er ikke målt her — widgets_live har eget isolationstest (`test_widget_live_scope_pilot.py:164`, kortlægning), `reference_contract` ownership via `_owned` ikke målt cross-workspace. Test patcher `_owner_id`/`current_workspace_name` (ikke ægte token-kontekst).
- **Anbefalet status: Bestået** for revision-rute-fortolkningen; **Delvis** hvis Jarvis læser «reference» som også `rr:`-reference-kontrakten (ikke målt).

## Opsummering
| Række | Status |
|---|---|
| 09 | Delvis (miljøblokering, historik/export ikke målt) |
| 13 | Bestået |
| 27 | Bestået (revise uden prod-kalder, durable kun rev 1) |
| 38 | Bestået (revision-rute) / Delvis hvis `rr:`-referencer kræves |
