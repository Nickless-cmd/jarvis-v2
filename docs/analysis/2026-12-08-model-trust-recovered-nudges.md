# Model trust: recovered hollow-promise nudges

Status: implemented and locally verified; not deployed.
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

No production trust rows were recalculated, no historical streak was reconstructed, and no deployment was performed. Before/after production behavior and exhaustive producer telemetry remain open; the no-progress and terminal-status definitions were deliberately not broadened by this change.
