# Local main synchronization — 2026-11-30

Server and GitHub main both pointed to `d88245dc7` when fetched. The clean
local main at `75eb7daf0` had 16 commits outside that history. All 16 are
preserved on `backup/local-main-before-server-sync-20261130`. No remote
branches, production configuration, or running services were changed.

`git cherry` reports all 16 as non-equivalent patches, but that does not
mean their features are absent. Server commit `ba79bc391` explicitly imported
Codex lifecycle modules onto its own baseline; `c013d6d9b` adapted the
contract to main's presentation model and deliberately removed the competing
answerRoundTimeline. Later server commits changed stream translation and UI
folding again. Replaying the old branch wholesale conflicts with these changes.

## Independently ported corrections

- `24f2ca517`: detect future-dated orphan running/recovering rows in the
  reconciler. Retain main's newer owner checks and autonomous-recovery rules.
  Real SQLite tests cover both observation and enforcement, cost-bearing
  orphans, recent/completed rows, and an active owner.
- `18938986e` (StreamContext only): follow a recovering stream segment on
  both initial stream completion and reconnect instead of treating it as a
  completed logical run. Retain main's stable turn and block identities.
- `c515a2401` (remaining transport guard): reject tools on a delivery-only
  request and restrict fallback transport to catalogued OpenAI-compatible
  providers. Do not register any new work-loop providers. Main already has
  the delivery_only binding in visible_delivery.

## Remaining local history

| Local commits | Disposition |
| --- | --- |
| `7a0b34a6d`, `cd851a12f`, `724328933` | Stream/UI contract substantially integrated and subsequently adapted on server; retain server presentation model rather than replaying old chronology and folding implementation. This is source/history evidence, not a claim of complete behavioral equivalence. |
| `33f416769`, `86d60f779` | Historical investigation/checkpoint notes remain accessible on backup; their acceptance and test results describe that branch, not current main. |
| `5adbcc6f1`, `2e3ba2560` | Delivery/content modules and tests imported in part by ba79bc391; complete runtime wiring from the local branch is absent. Preserve backup implementation and its acceptance harness. |
| `18938986e` (remaining changes) | Retain main's later block/turn identity implementation; recovering-segment follow-up ported separately. |
| `0a4307874` | First-pass cancellation persistence is tied to the branch's content-protocol accumulator and runtime integration; retained on backup. |
| `79cc842f5`, `75eb7daf0` | Strict completed-delivery recovery proof, including workspace scope, remains on backup. Main's runtime does not yet write the protocol's completed terminal blocks; replacing its recovery predicate alone would cause completed legacy replies to resume again. |
| `83290dd41` | Cost adjustment is tied to the separate delivery request; main does not call that finalizer, so its first-pass accounting must not be changed independently. |
| `0f6af036c` | Fixes undefined logger names introduced in the branch's extracted Ollama adapter. Main's inline adapter uses a guarded pass in those optional paths, so the same NameError is absent. |
| `2215a300a` | Main's visible_delivery already rejects pending_tool_intent as well as structured tool calls. |
| `c515a2401` (remaining changes) | Main already binds delivery_only in visible_delivery; transport guard ported above. |

Completing the old branch's runtime-owned finalization architecture is still
integration work, not accomplished by this synchronization. In particular,
existence of visible_delivery.py and passing module tests do not prove that
visible_runs invokes it. The backup preserves all remaining implementation
and evidence without silently replacing main's newer runtime or UI behavior.

## Validation

- 117 Python tests passed across reconciler, periodic cleanup, session boot,
  follow-up adapters and delivery tests.
- 22 StreamContext tests passed, including the ported recovering-segment test.
- Attribution hooks verified installed.
