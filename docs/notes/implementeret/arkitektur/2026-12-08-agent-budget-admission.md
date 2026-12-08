# Agent admission: budget and enforcement

Status: implementeret

## Problem

side-efcf5f69f1 requested60,000 tokens for a critic; Task allowed16,000.
Requested/effective values and substitutions were already made visible in the
first implementation batch. An effective budget can still be mistaken for a
hard provider ceiling, which the runtime does not enforce.

## Beslutning

2026-12-08. Owner: agent_contract_service / agent_admission_metadata.
Classification: **same-version**, additive `budget_enforcement` in existing
route-decision JSON and admission projection. Old decisions without the field
project an empty object, not today's policy. No schema migration.

Admission now warns that the assignment budget is an accounting threshold,
not a provider cap. It records when usage is available and checks occur.
Provider context/output ceilings remain explicitly `not_verified`. This is
the warning permitted by requirement(b), not certification of a provider limit.

Verified source trace:

- `agent_task_facade._budget_for`: model-facing Task can lower role defaults,
  never raise them. critic/planner/watcher default to16,000.
- `agent_contract_service.dispatch_agent`: direct runtime orchestration accepts
  its allocated budget. A supplied mandate must match. A real SQLite test
  demonstrates60,000 survives direct critic admission and persistence unchanged.
- `agent_contract_bridge`: stores tokens in assignment budget JSON.
- `db_agent_attempts.retry_admission`: sums all attempts' input+output tokens;
  the assignment limit survives route changes. It is not a provider-specific16k cap.
- `agent_runtime_base._InProcessLoopIO.over_budget` and `agent_loop_core`:
  account after tool rounds and can stop subsequent rounds. In-flight calls overshoot.
- `agent_cli_backend._command`: no assignment token-budget argument goes to
  the CLI; usage is parsed from output. Retry admission does not interrupt a
  subprocess at an exact token count. Subscription quota is separate.

## Overvejede alternativer

A caller-controlled orchestrator flag on Task would let model arguments raise
their own ceiling. Keep the distinction at the service boundary. Larger budgets
must be allocated by authenticated runtime orchestration, not inferred from prose.
Automatic role increases and new spending authority are outside this fix.

## Konsekvenser

174 focused tests pass: metadata, dispatch/replay, facade, routing, cumulative
attempt budgets and loop stopping with fake transport. One legacy test's obsolete
four-field route equality now verifies the expanded admission contract.
No paid probe, full suite or provider-account change occurred. Hard token
reservation and streaming cancellation remain separate engineering work.
