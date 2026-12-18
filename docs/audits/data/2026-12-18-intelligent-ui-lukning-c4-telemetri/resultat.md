# Lukning c4 — telemetri og operatørprojektion (76, 78, 81) — 2026-12-18

Ingen commit, ingen merge, ingen live-DB.

## Rettet
- `core/services/flade_stream_gate.py`: ny `_noter_gate_fejl()`; `_frigiv` tæller nu når guarden kaster (kategori `degraderet`, `fejl='gate-fejl'`, ingen fejltekst/run-id i filen). Rører ikke fejlsinken.
- Ny `core/services/flade_projektion.py` (`projektion(dage)`): read-only samling af `taelling()`, `daekning()`, `flade_adoption.maal()`; ack-observation markeres eksplicit `not_projected`/`coverage:none`.
- Ny `scripts/flade_projektion.py`: headless CLI (`python -m scripts.flade_projektion [dage]`) der printer JSON.

## Rækker
- **78**: delvist lukket — gate-fejl i `_frigiv` tælles nu. IKKE lukket: ack-/authority-afvisninger kalder stadig ikke `noter`. Grund: `noter()` har et lukket udfaldsvokabular (`degraderet`/`repareret`/`ukendt`, håndhævet af privacy-testene); afvisninger er ikke degraderinger, og at udvide vokabularet er en designbeslutning (+ opdatering af register/privacy). `_frigiv_certified`s ydre except (→ `_degrader()` uden rapportér) er heller ikke ændret. Specen definerer ikke «early gates».
- **76**: lukket som headless/CLI-projektion (min. tolkning; specen definerer ikke «projektion», kun et listepunkt ~linje 57). Ingen HTTP-route: operatørautorisation for en ny route er ikke afklaret. Beslutningen om tolkning bør bekræftes.
- **81**: IKKE lukket. `retained_cohort_locked` er stadig ukoblet fra drift (kræver autoriseret snapshot; ingen endpoint). Projektionen beregner aldrig forbedring ud fra manglende ack (testet), men det er ikke bevis for drift. Særskilt registrering af ukendt/afvist status i scoped servermålinger mangler stadig.

## Kørt test
- tests/test_flade_lukning_c4_telemetri.py::test_78_frigiv_gate_fejl_taelles, ::test_76_projektion_er_readonly_og_samler_aggregatorer, ::test_76_cli_printer_json, ::test_81_projektion_taeller_aldrig_manglende_ack_som_succes — passed
- Eksisterende: test_flade_server_taeller.py, test_flade_telemetry_privacy.py, test_flade_ack_observation.py, test_flade_log_udfald.py — alle passed (samlet 41 passed med de nye).
- Stream-gate-pakken (test_flade_stream_gate.py, _all_surfaces, _segmentation, test_visible_stream_gate.py, _wrapper): 46 passed.

## Mangler
1. 78: tælling af ack-/authority-afvisninger (kræver nyt udfaldsvokabular + privacy-/register-opdatering).
2. 81: kobling af ack-observation til en autoriseret måling, eller dokumenteret beslutning om at den er bevidst ukoblet.
3. 76: bekræftelse af hvad «projektion» skal være; evt. autoriseret HTTP-route.
