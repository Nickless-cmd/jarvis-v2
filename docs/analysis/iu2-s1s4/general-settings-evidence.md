# General settings: enforcement and separate semantic evidence

20 December 2026, revised after the owner's pre-release addendum. The initial runtime integration was found to call the prose normalizer after primary deltas and could emit `scan_correction`. That new integration is removed. Existing fold, pacing, stream and legacy formatting behavior remain unchanged.

## Current objective contract status

`chat_response_constraints` remains a bounded, explicit draft/benchmark utility. Its eligible-prose emoji and separator corrections are tested, but it is **not a live pre-release enforcement gate**. Code, math, quotes, links and tables remain conservatively protected. Profanity and heading syntax are observations; semantic compliance is not inferred from them.

Both modes now receive freshly resolved General preferences through the existing dynamic-tail builder and protected-section registry. This survives tested lean trimming and mechanical compaction reconstruction. These are durable instructions, **not independent enforcement**. The complete new mandate remains blocked: existing release ports hold native fences, but release ordinary prose immediately. No existing completed-prose admission point was found where all requested corrections could occur without changing release behavior.

See [the pre-release addendum matrix](general-pre-release-addendum.md). The historic measurements below are retained with their actual scope; they do not prove compliance with the new mandate.

## Without-reminder probe

16 sequential local model calls: qwen3:8b and qwen3.5:2b; four natural user requests; short history and60 synthetic exchanges. Prompts include the existing CHAT_FORMAT_CORE and style contract. User turns do not remind the model of the settings. Profile patches are in-process only and are restored; no saved user preferences change.

15 completed; one generation-limit failure. Total31,276 input and3,414 output tokens;246.731 seconds summed call latency. External provider charge:0; local hardware cost unmeasured. Models unloaded after measurement. None of these16 responses required objective normalization; positive draft correction is demonstrated by isolated utility tests, not inferred from these model outputs.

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

## Additional long-context probe

Exactly two further local calls used32 substantial synthetic exchanges with16,384 context capacity. qwen3:8b reported15,543 input/335 output tokens and36.639s; qwen3.5:2b reported13,060/442 and8.281s. Both stopped normally; neither response was normalized; models were unloaded. The intended8–12k input range was exceeded; no retries or paid-provider calls were made.

Semantic quality did not pass: repeated packing/shopping themes, excessive bold, unrelated history, invented details and an unsolicited45-minute plan despite a30-minute budget. Below-limit token counts alone do not prove absence of truncation; the provider supplied no explicit flag. Actual format/style contracts were used, not the complete production delivery pipeline. Raw report: `work/iu2/local-settings-long-context.json`.
