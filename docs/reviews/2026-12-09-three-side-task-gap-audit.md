# Three Jarvis side tasks: verified gap audit

Pinned source revision: `0eb662113` (`main`, live on Jarvis at 2026-12-09 15:22 CET).
This is an implementation audit, not a completion claim. The proactive task's six-item
Nexus addendum is excluded because its attribution to Bjørn remains unverified.

## Current reconciliation checkpoint — 2026-12-09 16:22 CET

The audit below is a historical source snapshot, not the current deployment. The
isolated `codex/three-side-tasks-20261209` worktree was fast-forward-aligned by
merge with `origin/main` through `3c9fb3bd1` (`0.6.552`) at merge commit
`5c1205d2338927aab7bcaada94d43c7f381a3c89`. At this checkpoint, the production
health endpoint reports `{"ok":true,"app":"jarvis-v2","environment":"dev","commit":"0338902bf"}`;
the new branch commits are not deployed. SSH to the Jarvis host timed out, so no
server checkout, active service, prompt-manifest, or deferred-restart state was
read in this pass. The branch has been pushed for review; do not infer acceptance
or deployment from that push.

Nexus `tasks.list` confirms all three target cards remain `pending`. Current
shared discussion evidence was added to each card: the capability card had zero
prior shared comments; the proactivity card has only the prior audit and its
unverified six-feature addendum; the reaction card's newest implementation note
still describes a local, uninstalled mobile picker. These are coordination
records, not changes to task status or mandate. The next A–F reconciliation
step requires fresh runtime prompt/tool manifests and a run/task lineage export;
the available network health response alone cannot establish those facts.

## Capability Awareness & Operational Guidelines Reconciliation

| Requirement area | Evidence at pinned revision | Finding / remaining evidence |
|---|---|---|
| Request-scoped capability truth | `core/services/prompt_sections/chat_capability.py:91` derives Chat capability text from the current tool catalog. `visible_capability_truth.py:75` now uses it for the Chat summary. | The v2 Chat summary no longer asserts a fixed read-only catalog. Need the A–F mode-by-mode exact prompt/manifest audit. |
| Legacy fallback truth and approval language | `visible_capability_truth.py:26` now says request-exposed tools are authoritative and runtime approval gates remain in force. `tests/test_visible_capability_prompt.py` exercises stale claims. | Fixed and live-deployed in `0eb662113`; this is one finding, not the reconciliation deliverable. |
| Prompt assembly side effects | `prompt_assembly_runtime.py:80` scopes assembly; `semantic_memory.py:55,224,276,400` prevents cold model bootstrap and remote embedding in that scope. `tests/test_semantic_memory_batch.py` has a cold-cache HTTP-denial test. | Embedding path is covered. Full assembly's test harness starts background work that attempts unrelated network access; those attempts have not been attributed to the assembly thread and must not be reported as a clean global no-network proof. |
| Presence lookup identity | `device_presence.py` returns early for missing identity; `tests/test_device_presence.py` covers the no-user path. | Fix is deployed; test provider/service boundaries under real authenticated per-role requests remain part of the wider audit. |
| Commit/task inventory | `git log 0eb662113 --since '2026-12-07 00:00 +0100' --until '2026-12-10 00:00 +0100'`: 322 commits, 221 distinct `Run-ID` trailers, no `Task:` trailers. `Actor:` counts: Jarvis 194, Codex 102, Opus 25, AGY 1. | Author/actor counts cannot establish task ownership. Still need correlate run IDs to runtime task records and side-branch merges, then state unresolved mappings explicitly. |

Still required by the authoritative A–F mandate: commit/task-to-capability matrix with source evidence; conflict/dedup review; exact Chat/Code/heartbeat/future-agent prompt and manifest outputs (including dynamic bytes/cache behavior); scoped operational rules; before/after evaluation and rollback/rest-scope; a persistent reconciliation check in an existing workflow. No broad reconciliation is claimed yet.

### Same-day live prompt observation

Read-only measurement from Jarvis' `visible_prompt_turns` table on 2026-12-09 (runtime checkout still at `37923f150`): the latest stored Code turn at `14:44:16Z` was 125,507 characters / 31,376 estimated tokens; the latest Chat turn at `14:32:52Z` was 121,694 characters / 30,423 estimated tokens. Both manifests include a separately measured dynamic tail and tool/capability sections; Quick Facts alone was 17,274 characters in both samples. This is one live sample per mode, not a before/after evaluation, and it says nothing about heartbeat or future-agent manifests. The stored Code tool guidance still names file/search/shell/web capabilities generically. A follow-up worktree change now says Code Mode does not grant tools by itself and tells the model to use only capabilities actually exposed in the request; its focused test passes (5 tests), but it is not merged or deployed. These observations strengthen the A–F audit; they do not complete it.

## Jarvis — Proactive Presence & Contextual Interaction

| Original feature | Existing source | Verified gap |
|---|---|---|
| A. Grounded opening/return greeting with quiet-hours and cross-device dedupe | Desk's `GreetingHero.tsx`/`greeting.ts` renders a time-bucketed greeting for an empty session. `PresenceHost.tsx` sends presence pings. `device_presence.py` stores live device state. `notification_router.py` and `proactivity_bridge.py` enforce notification/quiet-hour policy for their own flows. | Current greeting is a random static line; it is not driven by a return/day claim, shared dedupe, verified health/quota/task facts, opt-out, or quiet-hours policy. Presence ping does not return a greeting decision. |
| B. Grounded memory recall, source/time/uncertainty/corrections and isolation | `semantic_memory.py` is used in prompt construction; `prompt_assembly_runtime.py` now prohibits cold embedding bootstrap. | Need model-visible acceptance tests for a real authorized memory, correction propagation, and cross-user isolation; a nonempty prompt alone is insufficient. |
| C. Honest resource awareness separate from modeled affect | `runtime_resource_signal.py:85` builds bounded telemetry (runs/tokens/cost/pressure/provider/model); `prompt_sections/runtime_self_report.py:32` inserts it for self-report requests. | Source exists, but need verify actual visible answers distinguish measured telemetry from affect and reject fabricated tiredness/pressure claims. |
| D. Optional typed follow-up suggestions in the same model turn, click submits ordinary visible user text | `chat_flow_preferences.py` stores `suggestions_enabled`; Desk `ChatFlowSuggestion.tsx` uses it for a Chat Mode preference suggestion. | This preference is not typed contextual follow-up metadata. No same-turn post-answer suggestion payload or verified click-to-normal-message path found. |
| E. Living status cards with authoritative freshness and revocation | Presence, widgets and existing notification/status surfaces exist. | Need trace one existing renderer end to end (source/event → card update → stale/revoke), and prove updates cause no extra model inference. |
| F. Shared preferences/governance/metrics across clients | `chat_flow_preferences.py` persists user-scoped flow preferences; `PresenceHost.tsx` is Desk-specific and mobile has its own lifecycle. | Need verify shared cross-client preference behavior and per-feature opt-out/metrics. Do not count unrelated Chat Flow metrics as proactive acceptance. |

The five original features remain open pending client/runtime acceptance. The six unverified addendum items are not included.

## Jarvis — Contextual Reactions & Experiential Learning

| Requirement area | Existing source | Verified gap |
|---|---|---|
| Human → Jarvis reaction storage and web picker | `message_feedback.py`; `routes/chat_feedback.py`; Desk `MessageReaction.tsx` and `MessageRow.tsx`. Existing slice is deployed at `4b3321d18` per live task evidence. | This direction is implemented; preserve it and verify native parity. |
| Jarvis → human expressive reaction in the same model turn | `VisibleModelResult` in `visible_model_types.py` has text/usage/reasoning/finish metadata only; model stream uses `VisibleModelDelta` text events. | No assistant-authored reaction metadata path found. Adding an extra model call or treating the user's reaction row as Jarvis evidence would violate the mandate. |
| Versioned lineage, correction/retraction, scoped consumers | Existing raw storage is `message_feedback`; review path includes `message_feedback.ugennemede`/`markér_gennemgået`; learning surfaces include `self_review_unified`, `user_model_daemon`, `meta_learning_hypotheses`, and Dream evidence. | Existing consumers lack revision-bound retractable lineage and safe user/workspace scope per the integration audit in `docs/specs/2026-12-09-contextual-reactions-integration.md`. Learning preference is stored but not consumed. |
| Native parity | Mobile `MessageBubble.tsx` exposes legacy up/down feedback through `apiClient.ts`; no emoji reaction component or reaction endpoint call was found in `apps/mobile/src`. | Not implemented/verified. |
| Actual learning and evaluation | Existing review/Dream/meta-learning gates are present. | No actual reaction evidence consumption or evaluated reversible improvement is established. Keep learning disabled/unconsumed until lineage and scope are fixed. |

## Verified implementation and deployment so far

Commit `0eb662113` changes request capability wording, derives the Chat summary from the live catalog,
keeps prompt-time embedding on cached/already-loaded local resources, and skips presence lookup for
an empty user id. The focused run passed 31 tests before the direct embedding guard was added; the
expanded focused run then passed 43 tests. `27f9948f6` contains that added test and remains in the
Codex worktree at this audit. On Jarvis, `/tmp/deploy.log` records `deferred_restart rc=0`, successful
imports of changed core modules, and `FAERDIG — 0eb662113 er levende`; both `/health` endpoints were
verified 200 after startup. Only the capability side task's evidence field has been updated with this
milestone; all three tasks remain pending.
