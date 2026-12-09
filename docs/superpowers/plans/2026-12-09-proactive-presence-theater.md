# Proactive Presence Theater Removal Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove proactive outputs with no decision, prompt, or action consumer while preserving every verified live chain.

**Architecture:** Treat producer→consumer dataflow as the boundary. Delete the three ambient event-only chains and the actorless existential convene proposal; preserve the existential prompt path and all queue/bridge delivery paths.

**Tech Stack:** Python 3.11, pytest, event bus, SQLite-backed service state.

**Spec:** `docs/audits/2026-12-09-proactive-presence.md`

## Global Constraints

- Do not touch `apps/jarvis-desk/src/**`.
- Do not remove any output with a verified decision, prompt, or action consumer.
- Add no exception handler that hides failures.
- Run targeted tests only.

## Review Focus

- A generated existential wonder remains stored and prompt-visible.
- Cluster innervoice still produces the wonder output.
- Heartbeat no longer spends work on ambient-only events.
- Dream confirmation still updates confidence and its cognitive-state event.
- No import remains for the deleted ambient module.

---

### Task 1: Remove actorless existential convene output

**Files:**
- Modify: `core/services/existential_wonder_daemon.py`
- Modify: `tests/test_existential_wonder_daemon.py`
- Modify: `tests/test_cluster_innervoice.py`

**Interfaces:**
- Consumes: generated wonder text and private-brain persistence.
- Produces: `{"generated": True, "wonder": str}` with no council claim.

- [x] Write a regression test that fails if the actorless judge is consulted or a `convene_proposed` claim returns.
- [x] Run it and observe the expected failure on `convene_proposed=False`.
- [x] Remove `_maybe_propose_convening` and the false action flag.
- [x] Run existential-wonder and cluster-innervoice tests.

### Task 2: Remove ambient event-only chains

**Files:**
- Delete: `core/services/ambient_presence.py`
- Modify: `core/services/heartbeat_daemon_ticks.py`
- Modify: `core/services/dream_carry_over.py`
- Delete: `tests/test_ambient_presence.py`
- Delete: `tests/test_ambient_presence_uden_telefon.py`

**Interfaces:**
- Consumes: no retained interface.
- Produces: no ambient-only events.

- [x] Prove both exact event names have no non-test consumers.
- [x] Remove both production call sites and the producer module.
- [x] Remove tests whose sole contract was preserving the deleted output.
- [x] Run targeted heartbeat, dream, and compile verification.

### Task 3: Record and verify the measured audit

**Files:**
- Create: `docs/audits/2026-12-09-proactive-presence.md`

**Interfaces:**
- Consumes: exact producer/caller searches in the current checkout.
- Produces: a 22-row evidence table and before/after counts.

- [x] Record all 22 producer→consumer chains with file and line evidence.
- [x] Explain why current counts differ from the supplied snapshot.
- [x] Run exact dead-symbol searches, targeted tests, and syntax compilation.

### Task 4: Retire the orphaned shadow experiment

**Files:**
- Modify: `core/services/shadow_experiment_registry.py`
- Modify: `tests/services/test_shadow_experiment_registry.py`

**Interfaces:**
- Consumes: persisted `shadow_experiments` KV rows.
- Produces: retained historical `convene_judge` row with `retired=true`, never ripe.

- [x] Write and observe a failing test covering persisted `convene_judge` plus live `event_trigger`.
- [x] Remove `convene_judge` from live seeds and suppress ripe status for retained history.
- [x] Run the focused registry/reminder tests.
- [x] Re-run final targeted verification.
- [x] Commit through the attribution wrapper.
