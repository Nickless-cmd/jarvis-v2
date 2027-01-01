# `core.services.brain_search` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/brain_search/central_index_rows.py`
_One owner-bound, immutable projection of the active Brain index in API memory._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Snapshot` | `` | — | [src](../../../core/services/brain_search/central_index_rows.py#L26) |
| function | `_enabled` | `()` | — | [src](../../../core/services/brain_search/central_index_rows.py#L37) |
| function | `_identity` | `(path)` | — | [src](../../../core/services/brain_search/central_index_rows.py#L44) |
| function | `_generation` | `(conn, path)` | — | [src](../../../core/services/brain_search/central_index_rows.py#L50) |
| function | `_publish` | `(snapshot)` | — | [src](../../../core/services/brain_search/central_index_rows.py#L59) |
| function | `clear` | `()` | Drop the projection and release its observer, including during shutdown. | [src](../../../core/services/brain_search/central_index_rows.py#L68) |
| function | `refresh_if_changed` | `()` | Probe the idle worker's open observer without waking other sources. | [src](../../../core/services/brain_search/central_index_rows.py#L74) |
| function | `_text_size` | `(rows)` | — | [src](../../../core/services/brain_search/central_index_rows.py#L91) |
| function | `_scan` | `(conn)` | — | [src](../../../core/services/brain_search/central_index_rows.py#L95) |
| function | `_scan_rows` | `(conn, kinds)` | — | [src](../../../core/services/brain_search/central_index_rows.py#L99) |
| function | `prepare` | `()` | Refresh while idle. Never hold the publication lock over a scan. | [src](../../../core/services/brain_search/central_index_rows.py#L118) |
| function | `current` | `(connect_index, db_path, identity, *, facts=…)` | Offer raw rows only to the stock reader inside a verified owner lookup. | [src](../../../core/services/brain_search/central_index_rows.py#L183) |
| function | `refresh_from_scan` | `(connect_index, db_path, scope, before, rows)` | Repair a changed generation from an already necessary full live read. | [src](../../../core/services/brain_search/central_index_rows.py#L212) |

## `core/services/brain_search/index_rows.py`
_One version-checked metadata scan within a visible prompt build._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Stamp` | `` | — | [src](../../../core/services/brain_search/index_rows.py#L21) |
| class | `_Read` | `` | — | [src](../../../core/services/brain_search/index_rows.py#L28) |
| method | `_Read.__init__` | `(self)` | — | [src](../../../core/services/brain_search/index_rows.py#L29) |
| method | `_Read.close` | `(self)` | — | [src](../../../core/services/brain_search/index_rows.py#L38) |
| function | `assembly_index_reads` | `()` | — | [src](../../../core/services/brain_search/index_rows.py#L52) |
| function | `_authority` | `(*, index=…)` | — | [src](../../../core/services/brain_search/index_rows.py#L65) |
| function | `_product_key` | `(matrix, count, query)` | — | [src](../../../core/services/brain_search/index_rows.py#L86) |
| function | `_checked_product_key` | `(matrix, count, query)` | — | [src](../../../core/services/brain_search/index_rows.py#L98) |
| function | `matrix_product` | `(source, matrix, count, query)` | Reuse only arithmetic on the immutable base for this one prompt. | [src](../../../core/services/brain_search/index_rows.py#L105) |
| function | `_version` | `(conn)` | — | [src](../../../core/services/brain_search/index_rows.py#L129) |
| function | `_stamp` | `(scope, path, ceiling)` | — | [src](../../../core/services/brain_search/index_rows.py#L136) |
| function | `_checked_stamp` | `(scope, db_path, ceiling)` | — | [src](../../../core/services/brain_search/index_rows.py#L158) |
| function | `read_index_rows` | `(connect_index, db_path, ceiling, kinds, domain, include_archived)` | — | [src](../../../core/services/brain_search/index_rows.py#L166) |
| function | `_select` | `(kinds, domain, include_archived)` | — | [src](../../../core/services/brain_search/index_rows.py#L210) |
| function | `_fresh` | `(connect_index, kinds, domain, include_archived)` | — | [src](../../../core/services/brain_search/index_rows.py#L233) |

## `core/services/brain_search/recall_timing.py`
_Aggregate monotonic spans in one visible recall worker, without source data._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `decision` | `()` | Keep the caller identifiable even when the index proof fails. | [src](../../../core/services/brain_search/recall_timing.py#L18) |
| function | `_clock` | `()` | — | [src](../../../core/services/brain_search/recall_timing.py#L27) |
| function | `_add` | `(fields, name, start)` | — | [src](../../../core/services/brain_search/recall_timing.py#L34) |
| function | `source` | `(name)` | Emit one record per measured source, including on an exceptional exit. | [src](../../../core/services/brain_search/recall_timing.py#L43) |
| function | `measured` | `(label)` | Accumulate one fixed stage, never the arguments or returned values. | [src](../../../core/services/brain_search/recall_timing.py#L65) |
| function | `index_source` | `(origin)` | Report where the raw rows came from, without a key or row count. | [src](../../../core/services/brain_search/recall_timing.py#L82) |

## `core/services/brain_search/title_matching.py`
_Exact lexical component of brain ranking._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_title_tokens` | `(query_text)` | Emne-ordene i et spørgsmål. Cachet: samme streng spørges for hver kandidat. | [src](../../../core/services/brain_search/title_matching.py#L37) |
| function | `_title_bigrams` | `(word)` | — | [src](../../../core/services/brain_search/title_matching.py#L45) |
| function | `_damerau_similarity` | `(a, b)` | 1 - (Damerau-Levenshtein afstand / længste ord). 0.0-1.0. | [src](../../../core/services/brain_search/title_matching.py#L49) |
| function | `_title_lexical_score` | `(query_text, title)` | Hvor meget af spørgsmålets emne-ord der faktisk står i titlen. 0.0-1.0. | [src](../../../core/services/brain_search/title_matching.py#L78) |
| function | `paired_title_scores` | `(query)` | Reuse only exact string scores, never candidates or their order. | [src](../../../core/services/brain_search/title_matching.py#L119) |

