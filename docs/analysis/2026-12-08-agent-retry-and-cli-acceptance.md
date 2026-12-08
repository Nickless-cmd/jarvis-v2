# Existing fixes: retry inheritance and explicit CLI routes

## side-af9c49b37f

The fix already exists in `db_agent_contract.settle_agent_status`: a successful
terminal result with final text clears inherited error code/phase. Historical
failed attempts keep their own error fields. The earlier runtime audit counted
55 historical completed outcomes with nonempty error fields, including recovery
errors. That count also includes delivery/decline codes and is not a count of
proven lease inheritance alone. No backfill was performed.

Added `test_retry_success_clears_old_lease_error_in_artifacts_and_outbox` uses real
SQLite and filesystem artifacts. It creates a successor attempt, seeds the
reported LEASE_EXPIRED recovery failure on its predecessor, supplies a successful
result and calls the real settle path. It verifies:

- completed assignment and final run with empty error fields;
- result.json with empty error code/phase and final.txt with the delivered text;
- exactly one completed result in the outbox, with no inherited error;
- the predecessor's LEASE_EXPIRED remains as history.

Mutation evidence: replacing `_arvet_kode_skal_ryddes` with false makes this test
fail on `result.json.error_code == LEASE_EXPIRED`. Unmodified code passes.
76 tests pass across attempts, leases, partial-delivery decisions, settle failure
markers and the explicit CLI route regression. This is offline acceptance, not
a new paid live agent run or proof of historical-row repair.

## side-4c16d27097

Fix `6be2ce824` already makes `agent_task_facade.derive` pass `model_required=True`
for explicit claude-cli, codex-cli and agy-cli requests. An absent model is a
preference; ordinary soft API preferences retain visible substitution traces.
The argument for fallback is availability when a preference is unavailable.
The argument against it wins for an explicit CLI mandate: API execution changes
the requested backend, tools and charging model. Rejection preserves that contract.

`test_en_cli_rute_er_et_krav_ikke_en_praeference` passes on current code. A mutation
making `_cli_rute` return false reproduces the old model_required=False and fails
the exact assertion. This is mutation evidence against a historical fault, not
a claim that the current fixed HEAD was initially broken. The 174-test budget /
routing group also verifies hard request refusal and persisted substitution.

No additional production fix was needed for either task. Test/docs changes are
separate from budget metadata changes. No full suite or paid inference was run.
