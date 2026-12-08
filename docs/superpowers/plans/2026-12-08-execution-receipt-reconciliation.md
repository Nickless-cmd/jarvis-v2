# Execution Receipt and Reconciliation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bind execution-ledger operations to the existing durable `tool.completed` event source and enforce authorized reconciliation semantics.

**Architecture:** Runtime production paths stamp their already-derived operation identity into tool arguments; the existing telemetry payload lifts it into `events`. `execution_budget` validates exact event binding and verifier authority before state transition, while keeping event completion distinct from proof of external effect.

**Tech Stack:** Python 3.11, SQLite JSON1, pytest.

**Spec:** `docs/superpowers/specs/2026-12-08-execution-receipt-reconciliation-design.md`

## Global Constraints

- Reuse `tool.completed` and `events`; do not add a receipt system.
- Preserve append-only `execution_budget_transitions` history.
- Test production paths in `visible_tool_exec.py` and `ptc_dispatch.py`.
- Do not push.

## Review Focus

- Same call id with wrong operation key must be rejected.
- Same operation key with wrong call id must be rejected.
- Generic successful completion must not prove an external effect.
- A verifier under different authority must not reconcile the target.
- Legacy `confirmed` must remain conservative and must not be newly produced.

---

### Task 1: Durable completed-event identity

**Files:**
- Modify: `core/tools/tool_call_telemetry.py`
- Modify: `core/services/visible_tool_exec.py`
- Modify: `core/services/ptc_dispatch.py`
- Test: `tests/test_tool_call_telemetry.py`
- Test: `tests/test_budget_contract_execution_path.py`
- Test: `tests/test_ptc_dispatch.py`

**Interfaces:**
- Produces: root payload fields `call_id`, `operation_key`, `owner`, `workspace`, `execution_target`, `mandate`, `run_id`, `round_key`.

- [ ] Write payload and production-path tests; run them and observe missing fields.
- [ ] Stamp runtime-owned metadata in both paths and lift it in `byg_completed_payload`.
- [ ] Re-run focused tests green.

### Task 2: Exact receipt validation and authorized reconciliation

**Files:**
- Modify: `core/services/execution_budget.py`
- Test: `tests/test_execution_budget.py`
- Test: `tests/test_budget_cross_round_and_run_caps.py`

**Interfaces:**
- Produces: an exact event-receipt lookup/validation function consumed by `afklar_operation`.

- [ ] Write failing tests for exact binding, missing/ambiguous receipts, verifier authority, insufficient evidence, and compensation policy.
- [ ] Implement the minimal validation and reconciliation checks.
- [ ] Re-run focused tests green and mutation-check every branch.

### Task 3: Production settlement matrix and legacy audit

**Files:**
- Modify: relevant tests under `tests/` only unless a failing production branch requires code.

- [ ] Exercise confirmed-absent/applied/partial, compensated, and unknown through visible/PTC production entry points.
- [ ] Pin conservative legacy `confirmed` consumption and absence of production emitters.
- [ ] Run the three required suites, related focused suites, compileall, then the full pytest suite; record every failure.

### Task 4: Attribution commit

- [ ] Inspect the final diff and status.
- [ ] Stage only explicit changed paths.
- [ ] Commit through `scripts/commit_with_attribution.py` with the assignment run id and required attribution fields/trailers; do not push.
