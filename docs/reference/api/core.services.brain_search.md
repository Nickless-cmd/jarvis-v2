# `core.services.brain_search` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/brain_search/index_rows.py`
_One version-checked metadata scan within a visible prompt build._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Read` | `` | — | [src](../../../core/services/brain_search/index_rows.py#L17) |
| method | `_Read.__init__` | `(self)` | — | [src](../../../core/services/brain_search/index_rows.py#L18) |
| method | `_Read.close` | `(self)` | — | [src](../../../core/services/brain_search/index_rows.py#L27) |
| function | `assembly_index_reads` | `()` | — | [src](../../../core/services/brain_search/index_rows.py#L41) |
| function | `_product_key` | `(matrix, count, query)` | — | [src](../../../core/services/brain_search/index_rows.py#L54) |
| function | `_checked_product_key` | `(matrix, count, query)` | — | [src](../../../core/services/brain_search/index_rows.py#L74) |
| function | `matrix_product` | `(source, matrix, count, query)` | Reuse only arithmetic on the immutable base for this one prompt. | [src](../../../core/services/brain_search/index_rows.py#L81) |
| function | `_version` | `(conn)` | — | [src](../../../core/services/brain_search/index_rows.py#L105) |
| function | `_stamp` | `(scope, path, ceiling)` | — | [src](../../../core/services/brain_search/index_rows.py#L112) |
| function | `_checked_stamp` | `(scope, db_path, ceiling)` | — | [src](../../../core/services/brain_search/index_rows.py#L142) |
| function | `read_index_rows` | `(connect_index, db_path, ceiling, kinds, domain, include_archived)` | — | [src](../../../core/services/brain_search/index_rows.py#L149) |
| function | `_fresh` | `(connect_index, kinds, domain, include_archived)` | — | [src](../../../core/services/brain_search/index_rows.py#L169) |

## `core/services/brain_search/title_matching.py`
_Exact lexical component of brain ranking._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_title_tokens` | `(query_text)` | Emne-ordene i et spørgsmål. Cachet: samme streng spørges for hver kandidat. | [src](../../../core/services/brain_search/title_matching.py#L37) |
| function | `_title_bigrams` | `(word)` | — | [src](../../../core/services/brain_search/title_matching.py#L45) |
| function | `_damerau_similarity` | `(a, b)` | 1 - (Damerau-Levenshtein afstand / længste ord). 0.0-1.0. | [src](../../../core/services/brain_search/title_matching.py#L49) |
| function | `_title_lexical_score` | `(query_text, title)` | Hvor meget af spørgsmålets emne-ord der faktisk står i titlen. 0.0-1.0. | [src](../../../core/services/brain_search/title_matching.py#L78) |
| function | `paired_title_scores` | `(query)` | Reuse only exact string scores, never candidates or their order. | [src](../../../core/services/brain_search/title_matching.py#L119) |

