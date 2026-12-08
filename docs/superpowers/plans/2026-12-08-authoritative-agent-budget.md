# Authoritative Agent Budget Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Establish an authoritative, explicitly typed parent-agent token budget with atomic dispatch reservation and terminal settlement.

**Architecture:** Extend the existing execution-budget domain with a focused agent-token service. Read allocation/consumption from existing agent runtime state, persist run authorization on `execution_budget_runs`, reserve under `BEGIN IMMEDIATE`, and carry the reservation through the existing assignment budget lineage.

**Tech Stack:** Python 3.11, SQLite, pytest

**Spec:** `docs/superpowers/specs/2026-12-08-authoritative-agent-budget-design.md`

## Global Constraints

- Do not use integer zero as both unknown and unlimited.
- Call `db_core.connect()` at most once per transaction and never from inside an open transaction.
- Only `role_ceiling` may clamp a role request; the measured default is not a ceiling.
- Budget decisions must be observable before dispatch.
- Do not push or merge the assignment branch.

## Review Focus

- A zero-token limited budget is exhausted, never unlimited; Task 1 tests this mutation.
- A missing parent/run source remains unknown and cannot reserve; Task 1 tests this branch.
- Unlimited mode without an owner/runtime authorization is rejected; Task 1 tests authorization provenance.
- Two threads racing for one pool cannot both receive the same tokens; Task 1 tests the real SQLite transaction.
- Terminal settlement is idempotent and frees only unused reservation capacity; Task 3 tests repeated settlement.

---

### Task 1: Authoritative source and atomic ledger

**Files:**
- Create: `core/services/agent_budget.py`
- Create: `tests/test_agent_budget_authority.py`

**Interfaces:**
- Produces: `BudgetState`, `BudgetSnapshot`, `budget_snapshot(parent_agent_id, parent_run_id)`, `authorize_run_budget(...)`, `reserve(...)`, `release(...)`, and `settle_assignment_in_tx(conn, assignment_id, agent_id)`.
- Consumes: `agent_registry.budget_tokens`, `agent_registry.tokens_burned`, and `execution_budget_runs`.

- [ ] Write failing tests for exhausted vs unlimited, unknown, explicit unlimited authorization, and two concurrent reservations.
- [ ] Run `pytest -q tests/test_agent_budget_authority.py` and verify failures name the missing API.
- [ ] Implement the enum, snapshot, schema extension, authorization, reservation, release, and settlement primitives.
- [ ] Run `pytest -q tests/test_agent_budget_authority.py` and verify all pass.

### Task 2: Facade reservation and pre-dispatch visibility

**Files:**
- Modify: `core/services/agent_task_facade.py`
- Modify: `core/tools/agent_contract_tools.py`
- Modify: `tests/test_budget_decision_lineage.py`
- Modify: `tests/test_agent_task_facade.py`

**Interfaces:**
- Consumes: Task 1 reservation and authorization APIs.
- Produces: `_budget_decision(..., parent_budget=BudgetSnapshot)` without `parent_remaining`, and dispatch decisions containing reservation provenance.

- [ ] Write failing facade tests proving exhausted/unknown refuse before dispatch, role default is not a ceiling, and root unlimited is explicitly authorized by the authenticated tool adapter.
- [ ] Run the focused facade tests and verify the expected failures.
- [ ] Replace the integer sentinel, reserve at `execute`/`execute_team`, log before dispatch, release on refusal, and authorize the root run in the Task adapter.
- [ ] Run the focused facade and lineage tests and verify all pass.

### Task 3: Terminal settlement

**Files:**
- Modify: `core/runtime/db_agent_contract.py`
- Modify: `tests/test_agent_budget_authority.py`

**Interfaces:**
- Consumes: `settle_assignment_in_tx(conn, assignment_id, agent_id)` from Task 1.
- Produces: terminal assignments atomically settle their active token reservation using the same SQLite connection.

- [ ] Write a failing real-database test that commits a terminal assignment twice and proves one settlement with actual tokens.
- [ ] Run the test and verify settlement is absent before the hook.
- [ ] Call the settlement helper inside `commit_terminal_outcome` before commit.
- [ ] Run the focused test and verify it passes.

### Task 4: Regression verification and attributed commit

**Files:**
- Verify all files above.

**Interfaces:**
- Consumes: completed Tasks 1–3.
- Produces: a verified, attributed local commit.

- [ ] Run `pytest -q tests/test_agent_budget_authority.py tests/test_budget_decision_lineage.py tests/test_agent_task_facade.py tests/test_budget_cross_round_and_run_caps.py tests/test_agent_rundebudget_udloeb_er_ikke_succes.py`.
- [ ] Run `python -m compileall core apps/api scripts`.
- [ ] Review the diff against this plan and the spec.
- [ ] Commit only the explicit changed paths through `scripts/commit_with_attribution.py`; do not push.
