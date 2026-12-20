# Desk 0.6.588: preserve the turn across transport failures

A rejected response-body read previously became a fatal unknown error, or (for AbortError) a false completion. Both could detach the active run. Resume HTTP 503 with structured detail was also treated as a final refusal. Finally, five failed retries exhausted cursor recovery even though the server still owned the run.

The client now treats body-read failures as retryable transport errors unless its own controller was cancelled. A known run resumes by GET at the last consumed cursor; transient resume 5xx keep retrying with a 30-second delay cap, without an attempt limit or a new POST. Explicit user abort and fatal authentication/protocol errors still terminate normally. This change does not diagnose the underlying network outage or change passive background subscriptions.

## Verification

- Four regression cases failed before the transport fix; the longer-outage case separately failed before removing the retry limit.
- Final frontend suite: 5,288 passed, 40 skipped (675 passing test files).
- A 65-second simulated outage retains the same run; user abort stops further requests.
- Built Electron E2E: 108/108 checks passed with two injected response-body failures per mode, before and at the answer boundary. Each mode sent one POST and two GET subscriptions to the same run, at cursors 4 and 59. Answer DOM identity, one-way fold state, later rounds, media placement, expansion and reload remained valid.
- The isolated fold fixture now enables server_authoritative_runs, matching production. Its previous false default had no replayable stream and made the first reconnect test fail with 503/410. No assertions were relaxed.
- E2E uses a deterministic six-round provider, real API/tool execution and the built Electron renderer. The transport failures are injected at the browser response-body layer; this is not a physical-network outage test.

Reproduce the E2E with FOLD_TRANSPORT_BREAKS=1 and scripts/run_flade_acceptance.py --runder 1 --scenarie fold-desk, with DISPLAY/XAUTHORITY for Electron. The ordinary fold timing was independently verified with live DeepSeek-v4-flash calls in chat and code after server deployment a550a7d0843959efc409fee13f6dd908188264df.
