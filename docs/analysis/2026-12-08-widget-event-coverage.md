# Widget event coverage audit

Task: side-913bdc5581. Read-only CT105 measurement on 2026-12-08 around 22:09 CET: vis_widget lifetime usage 316 calls/103 errors, last used 19:46:49Z; retained tool.completed events 71, spanning Nov 25 05:00:19Z through Dec 8 19:46:49Z. Events retention is 14 days; the table's oldest row was Nov 24 21:03:18Z. The comparison tool calculate has 10 calls/1 error, last used September 28, and zero retained terminal events. tool_usage_store.record_use increments counters without per-call timestamps or expiry; events_retention.prune_old_events removes old events. The original 311-versus-67 subtraction therefore mixes different windows and cannot locate 244 missing calls.

A separate defect is demonstrated at the real outer gateway: lifecycle hooks can reject before execute runs, while observe_tool_call still counts the attempt. Schema/chat/restart gates also return before the inner publisher. Four red-before controls demonstrate missing events for normal/force lifecycle, chat and restart rejection. The repair emits a standard terminal payload with execution_started=false on these paths; the original inner publisher remains responsible after dispatch. Controls prevent duplicate inner events, retain schema rejection, and ensure event-sink failure cannot bypass rejection. 135 focused tests pass.

Limits: this does not prove which historical widget calls used those paths, recover expired events, or certify every early return inside the inner executor. Live matched-window before/after measurement remains open. No model calls, fabricated historical events, or changes to retention/counters were made (force restart rejections now receive the same observation as other rejected attempts).

## Inner-dispatch follow-up

The remaining inner early-return audit found five unreported terminal paths:
unknown tool in normal/force execution, role refusal, untrusted workspace and
blocking emotional gate. Each now uses the same self-safe undispatched
publisher, excluding internal calls. Five regression controls failed before
repair; 135 focused tests pass after. Outcome-memory persistence was extracted
unchanged and re-exported before the oversized dispatcher edit. This does not
reconstruct expired events or constitute natural production-window proof.

## Controlled before/after and natural post-deployment closure (2026-12-09)

The identical isolated harness now executes the actual gateway source from
3532e6aad and the deployed corrected gateway, changing only that source. Each
version runs normal lifecycle, forced lifecycle, chat and restart rejections.
All handlers are forbidden and both event/usage sinks are captured in memory:
no model, real widget, production counter or historical event is created.
Before: four counted attempts, zero terminal events (0/4). After: four counted
attempts, four terminal events (4/4). This directly measures the repaired cause;
it is not a recreated historical production window.

The read-only CT105 snapshot at 06:42:28Z compares against the recorded baseline
at 2026-12-08 21:12:59Z: usage increased 316/103 to 319/106, and exactly three
new matching tool.completed events exist (11411840, 11412622, 11412916).
All three explain that there was no active conversation. Natural post-baseline
coverage is therefore 3/3; the sample is small and establishes no broad trend.

Evidence: [controlled counts](2026-12-09-widget-rejection-before-after.json),
[reproduction harness](2026-12-09-measure-widget-rejections.py), and
[natural snapshot](2026-12-09-widget-event-natural-after.json). Existing
outer/inner regression tests prove single publication and no handler execution;
135 focused tests previously passed. The corrected gateway and inner publisher
are already deployed (9195f8a53 and 9684a2d25).

The audit and repair are complete on that evidence. The original 244-call
subtraction is invalid because the windows differ, corroborated by the older
calculate usage with no retained events. It cannot be used to identify 244
individual losses, and no such reconstruction is claimed. Historical retained
before/after coverage cannot be recovered from aggregate lifetime counters;
the controlled before/after comparison supplies the causal validation instead.
