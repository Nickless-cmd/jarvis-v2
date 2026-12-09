# Delivery provider prefix mismatch — measured cause

Status: targeted fix implemented; production counter verification is pending.

## Production evidence

Read-only inspection of `/home/bs/.jarvis-v2/state/jarvis.db` found 27
`delivery-provider-prefix-mismatch` rows. All 27 use `deepseek` /
`deepseek-v4-flash`; the task's target `visible-df392d21547344ce81eb4fb42887a23c`
records the exact mismatch error but has an empty `text_preview`. Two other rows
have previews (140 and 320 characters); no preview text was copied into this
evidence. The same query found zero `delivery-provider-truncated` rows. The
runtime therefore retains no raw delta/Done pair for the target run.

## Cause

The DeepSeek adapter builds each `FollowupDone.text` from the accumulated safe
`parts` that it also emitted as `FollowupDelta`s. For these recorded runs, the
adapter contract makes provider delta-vs-Done rewriting an unsupported cause.
The delivery code then normalized those same raw characters twice: once
incrementally at provider chunk boundaries and once as one complete string.
`StroemSkrubber` can settle a partial internal marker and trailing whitespace
differently across those paths. A deterministic fake-stream case with identical
raw delta concatenation and Done text reproduces the reported exception. This
classifies the cause as downstream streaming normalization (category c), rather
than provider rewriting (a) or a different scrub/echo path (b).

## Fix and verification

Delivery now compares the raw accumulated deltas with raw Done text. If they
match, the already-visible streamed result is authoritative and is not checked
against a second normalization. A genuine raw divergence still raises
`delivery-provider-prefix-mismatch`; a Done-only adapter passes its text through
the ordinary incremental pipeline. `finish_reason == "length"` still raises
`delivery-provider-truncated` before reconciliation.

`tests/test_visible_delivery.py` has a regression for the deterministic
same-source chunk-boundary case and retains separate mismatch and truncation
assertions. Runtime verification after deployment will query both counters;
this change does not relabel or hide the 27 historical rows.
