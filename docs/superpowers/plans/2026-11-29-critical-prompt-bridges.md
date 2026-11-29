# Critical Prompt Bridges Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver every active critical heartbeat self-knowledge entry and restore compass/mood bridges with observable failures.

**Architecture:** Add a heartbeat-only must-include critical lane alongside the existing bounded self-knowledge lane. Reuse current DB and mood APIs; extract boredom input handling from the oversized heartbeat runtime.

**Tech Stack:** Python 3.11+, pytest, existing attention-budget and prompt assembly services.

**Spec:** `docs/superpowers/specs/2026-11-29-critical-prompt-bridges-design.md`

## Global Constraints

- No new subsystem or implicit user identity.
- No increase to the ordinary `self_knowledge` budget.
- Tests must prove non-zero source data reaches each consumer.

## Review Focus

- All seven critical producers remain complete under total-budget pressure.
- Critical content reaches the provider dispatch prompt.
- Empty critical content does not create a heading-only block.
- Missing user context is logged without changing warmth behavior.
- Source failures are logged and do not break heartbeat ticks.

### Task 1: Critical prompt lane

**Files:** `core/services/prompt_heartbeat_self_knowledge.py`, `core/services/attention_budget.py`, `core/services/prompt_contract.py`, `core/services/prompt_sections/heartbeat_budget.py`, `tests/test_prompt_critical_self_knowledge.py`

- [ ] Write and run failing renderer, budget-pressure, assembly, and dispatch tests.
- [ ] Implement critical-first rendering and heartbeat-only must-include selection.
- [ ] Run focused tests.

### Task 2: Restore state bridges

**Files:** `core/services/heartbeat_runtime.py`, `core/services/heartbeat_boredom_action.py`, `core/services/signal_pressure_accumulator.py`, `tests/test_runtime_state_bridges.py`

- [ ] Write and run failing non-zero compass and mood bridge tests.
- [ ] Extract boredom action and reuse existing compass DB getter.
- [ ] Reuse mood oscillator surface and log source failures.
- [ ] Run focused tests.

### Task 3: Warmth observability and documentation

**Files:** `core/services/prompt_heartbeat_self_knowledge.py`, `DEVLOG.md`, `STATUS.md`

- [ ] Write and run a failing no-user-context logging test.
- [ ] Add an explicit semantic comment and warning without fallback.
- [ ] Run regression tests, compile, document, and commit with attribution.
