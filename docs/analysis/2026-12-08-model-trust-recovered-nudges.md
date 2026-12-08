# Model trust: recovered hollow-promise nudges

Status: deployed; focused regression and natural production follow-up verified.
Kind: measurement and change record for side-adc6aed110.
Scope: earned-trust accounting only. No changes to working rounds, tool forcing, pacing, owner pins or no-progress control.

## Read-only production evidence

Window: 2026-12-07 00:00 UTC through 2026-12-08 18:11:32 UTC. Queried `events`, `visible_runs` and `model_trust` in CT105's runtime database with SQLite `mode=ro`. No application import or production writes.

All 88 selected hollow-promise events identify `deepseek-v4-flash`:

| Producer / outcome | Observed count | Interpretation |
|---|---:|---|
| Follow-up forced hollow detection | 38 | The nudge branch sets the old degeneration flag immediately. |
| Follow-up resolved outcome | 38 | Subsequent round called at least one tool; not proof the overall task was solved. |
| Follow-up unresolved outcome | 0 | No evidence in this window supporting relaxation of exhausted-nudge behavior. |
| Detection without forcing | 4 | All DeepSeek, rounds 45/45/45/19; corresponds to final-round detection, retained as degeneration. |
| First-pass detection | 4 | Separate first-pass path, not one of the four follow-up flag producers. |
| First-pass resolved / unresolved | 3 / 1 | Excluded from the changed follow-up rule. |

The 38 resolved follow-up outcomes span 30 runs: latest recorded outcome per run joined to `visible_runs` gives 24 completed, 5 failed and 1 interrupted. The latter six retain terminal-failure classification. Other degeneration causes may overlap the 24 completed runs; this is not a claim that all 24 would become clean.

The bounded `runtime_state_kv.central_timeseries_durable` snapshot contains one `loop/no_progress_finalize` sample at 2026-12-08 10:53:16 UTC. Its 40-sample-per-nerve retention and best-effort persistence are not an exhaustive count for the whole window. No-progress classification is therefore unchanged. The exhausted-follow-up branch has no dedicated durable counter in the inspected code; zero unresolved outcome events is a proxy observation, not proof it never executed.

Trust row at measurement: earned strength weak, clean streak 0, pin auto, last degeneration 2026-12-08 18:05:02 UTC. Previous promotion timestamp was 2026-12-06 17:07:48 UTC, so the task's wording that promotion practically never happens must not be interpreted as impossibility.

## Narrow correction

Extracted per-run trust evidence from the oversized visible runtime into `core/services/visible_run_trust.py`. It stores independent reasons, instead of a single irreversible boolean.

A nudge adds `hollow_pending`. The directly following tool-call observation removes only that reason when at least one call exists. Zero calls or a missing observation leaves it pending. A later new nudge adds it again. Exhausted nudges, final pending tool intent and no-progress remain independent persistent reasons. Failed, interrupted and cancelled terminal statuses retain the previous reset behavior.

Recovery accounting uses the actual tool-call list, not success of telemetry publication. This does not certify tool success or semantic acceptance: it removes only the unsupported claim that a promise remained hollow after the model did issue a tool call. Existing error/terminal and independent degeneration evidence remain authoritative.

## Validation and remaining work

- Two helper/storage regression tests failed under the original irreversible classification.
- Real `_stream_visible_run` integration drives initial tool use, hollow response, forced follow-through, ordinary completion and final delivery; recorded earned-trust outcome is clean.
- Mutation restoring irreversible nudge classification makes that integration fail with `degenerated=True` instead of `False`.
- 35 focused trust, hollow-promise, runtime-delivery and wiring tests pass. Existing test guards blocked incidental background network/production-store attempts; no live provider call was made.
- Owner weak/strong/auto pin behavior is preserved; storage regression verifies earned promotion can occur without overriding an owner weak pin.

At initial implementation no production trust rows were recalculated, no historical streak was reconstructed, and deployment was still pending. The no-progress and terminal-status definitions were deliberately not broadened by this change. The production follow-up below supersedes the earlier deployment limitation; exhaustive producer telemetry is not claimed.


## Natural production follow-up — 2026-12-08 22:04 UTC

Read-only SQLite observation after deployment of 46edda92d. A conservative follow-up window starts at 19:47:33 UTC, later than the previously verified 19:47:33 CET deploy of its descendant 48f5f409b. No provider probes, trust-row writes or retrospective accounting repairs were performed.

| Outcome event | Run | Tool calls after nudge | Terminal status |
|---|---|---:|---|
| 11384268 | visible-38efc85829d9479884167b2f56bc2315 | 1 | completed |
| 11390327 | visible-cc50345e81c44d01b3434518dcf224ab | 2 | completed |
| 11391234 | visible-53d79316012e4071a3c5be59e172c464 | 1 | completed |

The current DeepSeek v4-flash row has `strength=strong`, `clean_streak=31`, `pin=auto`, promotion at 20:07:00.935190 UTC and last degeneration still at 18:05:02.429276 UTC. Thus natural recovered nudges occurred without the old unconditional streak reset, and automatic promotion occurred with the owner pin unchanged. Two additional recovered/completed runs occurred earlier at 18:39 and 19:33 UTC; these are excluded from this conservative window.

This observation plus the real-loop mutation regression supports the narrow requested correction. The latest row is not a per-run accounting audit, does not certify semantic task success, and does not establish a causal improvement rate. No-progress and exhausted/final failures remain conservative; the earlier bounded producer measurements remain the basis for not broadening those definitions.
