# Intelligent UI vNext Implementation Plan

> **For agentic workers:** Use superpowers:subagent-driven-development or superpowers:executing-plans. Checkboxes represent completed acceptance, not merely code written.

**Goal:** Deliver all P0/P1 requirements and acceptance evidence for `side-821e91464a` before requesting deployment.

**Architecture:** Extend the existing visible-run, surface, tool and event contracts. Runtime-owned scoped identity and authorization precede presentation; feature pilots stay off until their end-to-end gates pass. Existing APIs and protected channels remain compatible or fail safely with explicit evidence.

**Tech stack:** Python 3.11+, FastAPI, SQLite, React/TypeScript, existing SSE, pytest, Vitest/Jest, isolated browser fixtures.

**Spec:** `docs/specs/2026-12-15-intelligent-ui-vnext.md`. Evidence ledger: `docs/analysis/2026-12-15-intelligent-ui-acceptance.md` and `docs/analysis/2026-12-15-intelligent-ui-baseline.md`.

## Global constraints

- Preserve the one authoritative terminal outcome and prose; P0 invariants have deterministic acceptance.
- No production flags or deployment until owner approval after the complete reviewable result.
- Feature work must preserve owner/member isolation, revoked access, historical replay and multi-channel behavior; no unverified privilege expansion.
- Preserve old clients and safe rollback; do not make a client-observed claim from server validation or a mocked provider.
- Obey repository Boy Scout extraction, commit attribution and runtime-state separation.

## Review focus

- Foreign, revoked, unauthenticated, stale and mixed-version clients must never acquire data or authority.
- Two identical flades, partial fences, paced rendering and multiple subscribers must bind to the correct server revision.
- Lost replies, concurrent gestures, process restart and unknown outcomes must not duplicate mutations.
- Private tool fields, arguments and historical records must not leak through SSE, replay, incidents or telemetry.
- Offline, headless, disconnect, unavailable metrics and malformed state must not create false success or block final prose.

## Task 1: baseline and protected legacy

**Files:** `docs/specs/2026-12-15-intelligent-ui-vnext.md`; `docs/analysis/2026-12-15-intelligent-ui-{baseline,acceptance}.md`; `tests/test_widgets_live_epoch.py`.

- [x] Copy the full spec, record the base revision, perform an initial map of all 22 capabilities and maintain the 90-case evidence ledger.
- [x] Reproduce and fix stale epoch snapshot revision; verify widget tests.
- [ ] Complete cross-channel/callgraph and performance baseline; independently review security and compatibility before treating phase 0 as complete.

## Task 2: principal, source and attachment boundaries

**Files:** `core/services/attachment_authorization.py`, `core/tools/attachment_tools.py`, `apps/api/jarvis_api/routes/attachments.py`, chat/middleware and `tests/test_attachment_scope_security.py`.

- [ ] Prove owner/member/session/attachment binding for upload, gallery, read, hydration and tools, including revocation and no-token requests.
- [ ] Provide authenticated identity through CLI, Discord, routines and restart/resume without credential spoofing; test each legitimate and forbidden path.
- [ ] Bind live widget source and instance to authorized attachment/workspace; test logout, subscriptions, reconnect, revocation and load.
- [ ] Validate flag OFF, old clients, performance and rollout/rollback; obtain independent review.

## Task 3: typed tool/result and action contracts

**Files:** `core/services/tool_client_projection.py`, `tool_chip_payload.py`, `visible_turn_accumulator.py`, `visible_capability_round.py`, `flade_action_manifest.py`, `flade_action_receipt.py`, `apps/api/jarvis_api/routes/flade_deferred_turn.py`, `apps/jarvis-desk/src/lib/fladeHandling.ts` and corresponding tests.

- [ ] Trace and classify tool arguments, normal/error results, PTC, MCP, SSE, storage, replay and exports; keep model input separate from client projection.
- [ ] Bind action to authoritative principal, workspace, source/revision, typed arguments and current authority; retain one durable receipt per user intention.
- [ ] Prove retries, lost replies, process restart, concurrency, mixed client versions, mutations and owner-bound approvals, including unknown outcomes.
- [ ] Extend the pilot from owner-only read-only to the specified approved catalog only after those tests pass; prove flag-off compatibility and independent security review.

## Task 4: actual render evidence and bounded recovery

**Files:** `core/services/flade_stream_gate.py`, `visible_runs_sse_v2.py`, run lifecycle modules, `apps/api/jarvis_api/routes/chat_stream_v2.py`, Desk SSE/reducer/renderer modules, `tests/test_flade_render_ack_state.py` and new integration tests.

- [ ] Carry server-issued surface and revision identity through segmented SSE, reducer, paced Chat and Code rendering and replay; test identical and split surfaces.
- [ ] Bind per-connection authenticated client reports, nonce and revision to the run-owner process, with stale/foreign/replayed reports rejected.
- [ ] Implement bounded cancellation-aware before-persist contact for eligible connected clients, distinct timeout/no-client and late-report behavior; preserve one terminal outcome and text for headless/offline.
- [ ] Implement at most one scoped repair and semantic fallback with matching live/persist/reload snapshots; test both run branches and actual authenticated browsers.

## Task 5: telemetry, lifecycle and presentation

**Files:** `core/services/flade_adoption.py`, `flade_server_taeller.py`, `flade_log_reader.py`, `flade_guard_incidents.py`, `flade_revision_authority.py`, `apps/api/jarvis_api/routes/flade_log.py`, client loggers, lifecycle/revision modules and corresponding tests.

- [ ] Finish privacy-safe telemetry across new and historical accessible records, with reliable scoped correlation and explicit unavailable/partial metrics.
- [ ] Deliver stable references, revision conflict semantics, native live patch, capability handshake, scoped subscription lifecycle and typed events.
- [ ] Deliver routine and side-task cards, shared Chat/Code presentation and accessibility/responsive controls; prove no automatic action on render or replay.
- [ ] Complete multi-agent/workflow/MCP and evidence-based preferences in the spec's phase order, without changing policy or mandates.

## Task 6: evidence, review and deploy readiness

**Files:** acceptance ledger, test fixtures, browser recordings/traces, performance results, rollback documentation.

- [ ] Run all 90 acceptance scenarios with recorded environment, commands, actual results and explicit unsupported cases; include 100 replay/reconnect/mutation runs and simultaneous users.
- [ ] Run real authenticated Chat/Code browser E2E with actual model adapter where safe, accessible UX and mixed-version/rollback tests; retain synthetic fixtures and artifacts reproducibly.
- [ ] Run required regression suites, `python -m compileall core apps/api scripts`, performance comparisons and independent critical security/code review; address findings and rerun.
- [ ] Commit intended paths with `scripts/commit_with_attribution.py`; report exact commit, limitations and rollback to Bjørn. Request deploy only when every required gate has evidence.
