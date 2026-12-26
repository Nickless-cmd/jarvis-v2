# `scripts.diagnostics` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `scripts/diagnostics/canary_measure.py`
_Canary-måling for tool_result_round_collapse — eksakt kobling, ingen gæt._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `parse_ts` | `(raw)` | Fuld præcision — mikrosekunder OG timezone bevares. | [src](../../../scripts/diagnostics/canary_measure.py#L34) |
| function | `main` | `()` | — | [src](../../../scripts/diagnostics/canary_measure.py#L56) |

## `scripts/diagnostics/contextual_temporal_probe.py`
_Reproducerbar probe: tidslækage, tilgængelighed og HOLD-tab._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `setup` | `()` | — | [src](../../../scripts/diagnostics/contextual_temporal_probe.py#L47) |
| function | `_clear_milestone_cache` | `()` | Milepæls-cachen er SQLite-baseret og ryddes IKKE af _seed_sources. | [src](../../../scripts/diagnostics/contextual_temporal_probe.py#L76) |
| function | `seed` | `(corpus, *, messages=…, threads=…)` | — | [src](../../../scripts/diagnostics/contextual_temporal_probe.py#L91) |
| function | `trace` | `(corpus, msg, *, r2t)` | Kør den faktiske valgkæde (kilder → select_candidates) og returnér sporet. | [src](../../../scripts/diagnostics/contextual_temporal_probe.py#L102) |
| function | `_prf` | `(tp, fp, fn)` | — | [src](../../../scripts/diagnostics/contextual_temporal_probe.py#L168) |
| function | `score_rows` | `(rows, r2t)` | — | [src](../../../scripts/diagnostics/contextual_temporal_probe.py#L175) |
| function | `leakage` | `(corpus)` | Del 1: ændrer senere beskeder eller tråde et tidligere valg? | [src](../../../scripts/diagnostics/contextual_temporal_probe.py#L204) |
| function | `availability` | `(corpus)` | Del 2: runtime-tilgængelighed vs facit-trådstart. | [src](../../../scripts/diagnostics/contextual_temporal_probe.py#L276) |
| function | `hold_trace` | `(corpus)` | Del 3: h12/h41 og HOLD's ekstra FP — før/efter-spor. | [src](../../../scripts/diagnostics/contextual_temporal_probe.py#L324) |
| function | `long_relations` | `(corpus)` | Del 4: LONG — hvilke relationer flytter sig trods uændret tur-hit? | [src](../../../scripts/diagnostics/contextual_temporal_probe.py#L408) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/diagnostics/contextual_temporal_probe.py#L457) |

## `scripts/diagnostics/recall_canary.py`
_Scoped-recall canary: seks invarianter, syntetiske poster, ingen produktion paavirket._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_seed` | `()` | — | [src](../../../scripts/diagnostics/recall_canary.py#L73) |
| function | `_cleanup` | `()` | — | [src](../../../scripts/diagnostics/recall_canary.py#L112) |
| function | `_as` | `(user_id, role, fn)` | — | [src](../../../scripts/diagnostics/recall_canary.py#L126) |
| function | `_refs` | `(res)` | — | [src](../../../scripts/diagnostics/recall_canary.py#L134) |
| function | `main` | `()` | — | [src](../../../scripts/diagnostics/recall_canary.py#L138) |

