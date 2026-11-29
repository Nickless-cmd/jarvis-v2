# Git Integration Authorization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bind human-approved agent integration commits to protected-ref updates while preserving ordinary attributed Git development.

**Architecture:** Extract semantic Git command classification from the oversized tool module. Freeze and persist integration authorization in the existing runtime DB, then enforce it in the reference-transaction hook before its attribution-rewrite logic.

**Tech Stack:** Python 3.11, SQLite, Git hooks, pytest

**Spec:** `docs/superpowers/specs/2026-11-29-git-integration-authorization-design.md`

## Global Constraints

- Do not change server-side GitHub settings.
- Do not let `JARVIS_ATTRIBUTED_REWRITE=1` bypass authorization.
- Keep ordinary correctly attributed development independent of integration approvals.
- Human review is required before this authorization-boundary diff is merged.

## Review Focus

- Git global options before semantic subcommands must remain correctly parsed.
- Combined/long branch flags must not turn mutations into reads.
- A live remote outage must not block valid local attributed development.
- A live remote match must not authorize an unregistered integration commit.
- DB or import failure must fail closed only for integration-attributed commits.

### Task 1: Semantic Git command classification

**Files:**
- Create: `core/tools/git_command_classification.py`
- Modify: `core/tools/simple_tools.py`
- Test: `tests/test_simple_tools_command_classification.py`

**Interfaces:**
- Produces: `is_read_only_git_command(command: str) -> bool`

- [ ] Add table-driven read/write classification tests and observe failures.
- [ ] Extract the Git classification unit and implement argument-aware semantics.
- [ ] Run the focused classifier suite.

### Task 2: Frozen integration target and durable authorization

**Files:**
- Create: `core/services/integration_authorization.py`
- Modify: `core/runtime/db_agent_contract.py`
- Modify: `core/services/agent_integration.py`
- Test: `tests/test_agent_integration.py`

**Interfaces:**
- Produces: `record_authorization(...)`, `is_authorized(...)`
- Consumes: frozen `target_ref`, `target_commit`, and existing approval identity.

- [ ] Add tests for frozen target, `HEAD_MOVED`, and persisted authorization; observe failures.
- [ ] Add the existing-DB table and exact-OID record/query functions.
- [ ] Freeze target at request, check it at execution, and persist successful integration.
- [ ] Run integration tests.

### Task 3: Protected ref authorization gate

**Files:**
- Modify: `scripts/block_unattributed_ref_rewrite.py`
- Test: `tests/test_block_unattributed_ref_rewrite.py`
- Test: `tests/test_commit_attribution_hooks.py`

**Interfaces:**
- Consumes: `is_authorized(repo, target_ref, integrate_commit)`.

- [ ] Add tests for authorized/unauthorized integration, ordinary work, remote fallback, and bypass behavior; observe failures.
- [ ] Enforce authorization before the attribution rewrite bypass.
- [ ] Verify hook installation and behavior tests.

### Task 4: Evidence, documentation, and commit

**Files:**
- Modify: `DEVLOG.md`
- Modify: `STATUS.md`

- [ ] Document the security boundary, chronology/mandate/enforcement distinction, remote observations, and remaining uncertainty in English.
- [ ] Run focused tests, syntax compilation, and the full suite; record any unrelated failures.
- [ ] Review the complete diff and commit intended paths with Actor `codex` via the repository wrapper.
