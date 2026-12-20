# General settings: enforcement and separate semantic evidence

20 December 2026. Reuses `chat_response_policy` and the existing prose correction delivery boundary. No new model calls, retry path, stream buffering or persisted preference writes are introduced.

## Objective contract

The existing current workspace/session preference lookup is refreshed for each call. Chat scope only; Code is exempt under the existing contract. Rare emoji and horizontal-rule limits are enforced on eligible prose, with conservative exemptions for code, math, quotes, links and tables. Setext headings are preserved. Tests cover current-user isolation, preference changes, positive correction, idempotency, protected syntax and lookup failure. Profanity lexicon and expressive-heading syntax are measured separately; they are not represented as a complete semantic or factual validator. Runtime enforcement uses the existing correction return value; detailed reports remain available in the benchmark and tests rather than introducing a second runtime metrics store.

This is bounded enforcement, not a claim that every possible representation of a quote/emoji or every General preference is mechanically guaranteed. Tone, useful detail, question appropriateness and suitable surface choice require separate semantic evaluation.

## Without-reminder probe

16 sequential local model calls: qwen3:8b and qwen3.5:2b; four natural user requests; short history and60 synthetic exchanges. Prompts include the existing CHAT_FORMAT_CORE and style contract. User turns do not remind the model of the settings. Profile patches are in-process only and are restored; no saved user preferences change.

15 completed; one generation-limit failure. Total31,276 input and3,414 output tokens;246.731 seconds summed call latency. External provider charge:0; local hardware cost unmeasured. Models unloaded after measurement. None of these16 responses required objective normalization; positive corrective behavior is demonstrated by integration tests, not inferred from these model outputs.

The60 synthetic exchanges are very short (maximum prompt2,628 tokens), so this checks history sensitivity, not context-limit endurance. These two local models are not production tier parity. Tools were absent: actual natural surface selection is unmeasured. This is a bounded prompt probe, not the full production prompt/tool/stream pipeline.

## Semantic assessment

All16 responses were read and scored separately by the implementing assistant, after generation:0 failure,1 partial,2 met in this example. This is not blind or human-validated. The partial ordinal scores are descriptive, not pass percentages.

| Dimension | Sum (maximum32) | Meaning |
|---|---:|---|
| Tone | 16 | Local qualitative assessment only |
| Presentation appropriateness | 26 | Prose usefulness, not actual tool selection |
| Usefulness | 8 | Correctness and relevance included |

Observed failures include repeated headings, invented kitchen details, incorrect comparison claims and missing expressive headings. The generation-limit case counts as failure. These findings remain failures even where emoji/separator counts comply. No semantic-quality acceptance is claimed.

Raw requests/responses and metrics: `work/iu2/local-settings-benchmark.json`; per-case semantic notes: `work/iu2/local-settings-semantic-review.json`. A shareable copy is included in release evidence. Reproduction: `scripts/benchmark_chat_settings.py`; deterministic coverage: `tests/test_chat_response_constraints.py` and `tests/test_benchmark_chat_settings.py`.
