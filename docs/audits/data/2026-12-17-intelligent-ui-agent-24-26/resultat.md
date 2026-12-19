# Resultat — scenarie 24 og 26 (SHA ed27bc147)

Kommando (kopi uden for den maskerede prod-state-sti; bwrap-isolationen skjuler worktree'et under ~/.jarvis-v2/state):
`python -m pytest tests/test_flade_render_correction_chain.py tests/test_flade_render_feedback_path.py -q`
→ **17 passed, 1 xfailed** (test-vagten blokerede netværk/prod-DB; ingen live-DB berørt).

## Række 24 — «repair failure truthful fallback»
1. Krav: modelkald-fejl under korrektionsrunden giver samme ærlige fallback, aldrig succes.
2. Målt: ny test `test_modelkald_fejl_under_korrektion_giver_ukendt_udfald_ikke_succes` (korrektionsrundens generator kaster). Korrektionsrunden blev forsøgt (2 runder), men leveringen indeholder INGEN «Fladens visning kan ikke bekræftes» — kun den oprindelige flade. Ingen succes-påstand, men heller ingen ærlig fallback → testen fejler på produktionsadfærd og er låst som `xfail(strict=True)`.
3. Mangler: produktionsrettelse (fejlstien i `visible_runs.py` ~3170 efter `_a_failure` leverer ikke `active_render_notice`; ~5646 kræver `delivery_status == 'completed'`). Ikke rettet her (uden for opgavens rammer, 8000-linjers fil).
4. Anbefalet status: **fortsat Delvis** (reelt hul målt).

## Række 26 — «ack timeout distinct from render success»
1. Krav: kvittering der aldrig kommer giver ukendt, ikke succes, ikke fejl.
2. Målt: `test_ack_timeout_uden_kvittering_er_ukendt_ikke_succes_og_ikke_fejl` (feedback_path): injiceret klokke > `_MAX_DEADLINE_SECONDS` uden ack → `ack_timeout`; `confirmed_render`/`observed_failure` = None; sen kvittering `expired`; `active_render_notice` == "". Grøn.
3. Mangler: testen går gennem AckConnections → RenderAckRun → active_render_notice, ikke gennem hele run-generatoren/HTTP-ruten (sen-ack-afvisning er tidligere målt live i ui10/ui14).
4. Anbefalet status: **Bestået**.
