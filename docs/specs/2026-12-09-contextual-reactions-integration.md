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
| `self_review_unified._gather_review_inputs` | Collects existing quality signals, not reaction evidence. Its visible-run query names `outcome_summary`/`created_at`; the inspected live visible_runs schema has `text_preview`/`started_at` instead, and exceptions are swallowed. Repair and scoped integration must be tested before claiming real consumption. No live review invocation was performed. |
| `user_model_daemon` | Uses module-wide state key `user_model` and message/run fallback without an explicit user/workspace parameter. Not a safe destination for multi-user reaction inferences until scope is carried throughout. Do not attach emoji to tone or mental-state inference. |
| `meta_learning_hypotheses.record_hypothesis_sample` | Existing sample-size threshold, supporting/contrary samples and Dream bridge are reusable governance concepts. Current samples are boolean, lack reaction revision/retraction lineage and explicit user/workspace fields. An emoji cannot be mapped directly to `supports`; interpretation must remain contextual and uncertain. |
| `dream_carry_over.record_dream_evidence` | Existing domain matching, external-source requirement and independent evidence references. Reuse these gates; assistant expression is not independent feedback. Replacement/removal must invalidate references and derived adjustments before integration is enabled. |
| `central_dream_action` | Existing action/evaluation record and Mission Control surface can expose evaluated adjustments. Preserve objective outcome evidence and existing promotion gates; a reaction never authorizes an action or promotes identity. |

## Implementation order within the existing task

1. Close the legacy target-authorization gap. Tests demonstrate foreign target set/change/remove refusal, missing identity/target, wrong author role, forged session, and canonical session derivation.
2. Extend the existing feedback persistence boundary with versioned observations and verified direction/scope, register any schema changes in the existing durable-format registry. Keep legacy votes compatible. Define transactional compare-and-set, retry keys, tombstones and retention before writes are exposed.
3. Add a curated single-grapheme repertoire and web picker/badge contract (implemented incrementally here), then native parity. Visual and learning settings are independent. Model expression stays within the current turn and never triggers a new inference call.
4. Extend scoped scheduled consumers with revision-bound eligible evidence, ambiguity/counterevidence, retraction, explicit-preference precedence and reversible proposals. Do not create a parallel reward engine or use reaction counts as success.
5. Prove real authenticated set/change/remove/replay, isolation, races, accessibility and installed-client geometry; then actual review/Dream consumption and evaluated reversible adjustment. Fixtures/builds establish contracts only; natural improvement requires subsequent observations.

## Evidence and limits

Eight new boundary tests failed against baseline6bfb69dee before the authorization fix. All24 message-feedback tests passed after it, including a ninth new missing-actor denial. The current incremental branch adds a curated reaction vocabulary persisted in existing feedback rows, user/session-scoped web set/read/retract routes, and separate visual/learning preference flags (learning defaults off and is not consumed). Focused feedback/preferences/routes tests: 42 passed; focused picker/settings/context tests: 13 passed; web build passed. Existing route names and vote response shapes remain compatible. Service-level legacy storage helpers remain internal and are not promoted to authenticated entry points. This slice still does not claim versioned observation lineage, race-safe revocation, per-user learning isolation, native parity, runtime deployment, actual review/Dream consumption or evaluated adjustment.
