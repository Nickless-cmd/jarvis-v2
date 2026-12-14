# Contextual reactions: existing integration boundaries

Status: audited integration map; scoped web reactions and independent preferences are implemented as an incremental slice. Experiential learning, mobile parity and operational acceptance remain open.
Kind: implementation contract and source audit for side-257605b5e7.
Scope: existing message feedback, scoped clients, review and learning consumers.
Exclusions: no emoji activation, extra inference, new grants, cognitive store or claim of empirical learning improvement.

## Existing services and required changes

| Boundary inspected | Reuse and observed gap |
| --- | --- |
| `routes/chat.py` feedback POST/GET; `message_feedback.py` | Existing votes are authoritative rows keyed by message/user, with replace/remove and reload. The POST previously trusted client session metadata and did not verify target access. Extract routes to `chat_feedback.py`, resolve the stored message session, require authenticated actor and existing session access, reject absent/non-assistant targets and conflicting supplied sessions. Retain the current owner/legacy session access policy; do not invent new authority. |
| `message_feedback.ugennemgåede`, `markér_gennemgået`, `tick_feedback_review` | Existing monthly review uses wake_gateway, bounded60 entries, and copied message excerpts. Review query/acknowledgement are not explicitly user/workspace partitioned; acknowledgement is by message ID rather than observation revision. Retraction deletes the raw vote but cannot retract a previously copied wakeup prompt. Do not feed emoji here unchanged. |
| `feedbackApi.ts` and native message feedback | Existing authenticated up/down and session reload contracts should remain compatible. Emoji is a distinct optional observation, not an automatic conversion to positive/negative vote. No second feedback database is proposed. |
| `registrer_jarvis_reaktion` and `reaktionshistorik_for_session` | A scoped, idempotent storage primitive already records Jarvis→human events separately and is tested for retry, direction isolation, and wrong-scope rejection (`tests/test_message_feedback.py`). It has no production call site: model output cannot select a reaction in the same turn yet. The public session GET returns only authenticated human reactions, so assistant expressions also have no client replay path. Treat this as a runtime/wire/client integration gap, not missing storage. |
| `self_review_unified._gather_review_inputs` | Collects existing quality signals, not reaction evidence. Its visible-run query names `outcome_summary`/`created_at`; the inspected live visible_runs schema has `text_preview`/`started_at` instead, and exceptions are swallowed. Repair and scoped integration must be tested before claiming real consumption. No live review invocation was performed. |
| `user_model_daemon` | Uses module-wide state key `user_model` and message/run fallback without an explicit user/workspace parameter. Not a safe destination for multi-user reaction inferences until scope is carried throughout. Do not attach emoji to tone or mental-state inference. |
| `meta_learning_hypotheses.record_hypothesis_sample` | Existing sample-size threshold, supporting/contrary samples and Dream bridge are reusable governance concepts. Current samples are boolean, lack reaction revision/retraction lineage and explicit user/workspace fields. An emoji cannot be mapped directly to `supports`; interpretation must remain contextual and uncertain. |
| `dream_carry_over.record_dream_evidence` | Existing domain matching, external-source requirement and independent evidence references. Reuse these gates; assistant expression is not independent feedback. Replacement/removal must invalidate references and derived adjustments before integration is enabled. |
| `central_dream_action` | Existing action/evaluation record and Mission Control surface can expose evaluated adjustments. Preserve objective outcome evidence and existing promotion gates; a reaction never authorizes an action or promotes identity. |

## Implementation order within the existing task

1. Close the legacy target-authorization gap. Tests demonstrate foreign target set/change/remove refusal, missing identity/target, wrong author role, forged session, and canonical session derivation.
2. Extend the existing feedback persistence boundary with versioned observations and verified direction/scope, register any schema changes in the existing durable-format registry. Keep legacy votes compatible. Define transactional compare-and-set, retry keys, tombstones and retention before writes are exposed. **Incremental implementation in the current worktree:** the existing `message_feedback` row remains current human→Jarvis state; `message_reaction_events` records text-free `set`/`replace`/`retract` revisions with actor/direction/scope, idempotent same-value retries, and a tombstone. A `chat_messages` delete trigger removes the lineage in the same transaction, so owner deletion and rewind follow the existing conversation-retention lifecycle. `registrer_jarvis_reaktion` is a tested storage primitive for Jarvis-authored events, but no production caller wires a same-turn model choice to it, and current session reads omit those events. No consumer is enabled yet; no model-turn metadata or native parity is claimed.
3. Add a curated single-grapheme repertoire and web picker/badge contract (implemented incrementally here), then native parity. Visual and learning settings are independent. Model expression stays within the current turn and never triggers a new inference call.
4. Extend scoped scheduled consumers with revision-bound eligible evidence, ambiguity/counterevidence, retraction, explicit-preference precedence and reversible proposals. Do not create a parallel reward engine or use reaction counts as success.
5. Prove real authenticated set/change/remove/replay, isolation, races, accessibility and installed-client geometry; then actual review/Dream consumption and evaluated reversible adjustment. Fixtures/builds establish contracts only; natural improvement requires subsequent observations.

## Evidence and limits

Eight new boundary tests failed against baseline6bfb69dee before the authorization fix. The deployed human→Jarvis web slice adds a curated reaction vocabulary, authenticated session-scoped set/read/retract routes and independent visual/learning preferences (learning defaults off and is not consumed). Current worktree adds append-only revision lineage, separate Jarvis-authored expression storage, idempotent retries, serialized revisions and destructive-lifecycle cleanup. Focused feedback, rewind, chat-session and retention suites pass: 90 tests. This lineage change is not yet deployed; the live SQLite schema snapshot has not yet been refreshed against Jarvis after deployment. Same-turn model metadata, native parity, race-safe cross-client compare-and-set, actual review/Dream consumption, per-user learning evaluation and measured reversible adjustment remain unproven.

## Update 2026-12-10 (asg-8e28eff2c0ce470c)

The table and order above describe the state at audit time. Since then the worktree history added `react_to_message`, assistant-reaction replay, Desk two-way display, compare-and-set (`expected_revision`) and a scoped self review (`reaction_review.py`, opt-in, tentative, never applied).

This assignment adds:

- Mobile shows Jarvis' reactions on the user's messages (read only).
- Mobile writes with `expected_revision` from `reaction-state`.
- Mobile reacts on the turn's server id; split replies previously sent `<id>-b<n>`.
- The general self review reads `started_at` instead of the missing `outcome_summary`/`created_at` columns, and copies no message text.

Still open: reaction evidence in Dream Phase, meta-learning and memory governance (needs retraction of derived references first, see rows above); the legacy thumbs review's partitioning; installed-client and live acceptance; measured improvement.

