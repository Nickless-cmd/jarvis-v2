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
