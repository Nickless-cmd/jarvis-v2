# `core.services.brain_search` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/brain_search/title_matching.py`
_Exact lexical component of brain ranking._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_title_tokens` | `(query_text)` | Emne-ordene i et spørgsmål. Cachet: samme streng spørges for hver kandidat. | [src](../../../core/services/brain_search/title_matching.py#L31) |
| function | `_title_bigrams` | `(word)` | — | [src](../../../core/services/brain_search/title_matching.py#L39) |
| function | `_damerau_similarity` | `(a, b)` | 1 - (Damerau-Levenshtein afstand / længste ord). 0.0-1.0. | [src](../../../core/services/brain_search/title_matching.py#L43) |
| function | `_title_lexical_score` | `(query_text, title)` | Hvor meget af spørgsmålets emne-ord der faktisk står i titlen. 0.0-1.0. | [src](../../../core/services/brain_search/title_matching.py#L70) |
| function | `paired_title_scores` | `(query)` | Reuse only word comparisons, never candidates or their order. | [src](../../../core/services/brain_search/title_matching.py#L111) |

