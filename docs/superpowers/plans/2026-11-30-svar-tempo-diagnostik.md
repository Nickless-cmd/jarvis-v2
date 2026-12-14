# Svar-tempo Diagnostic Instrumentation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the silent TTFT loss observable without changing tempo persistence or clock ownership.

**Architecture:** Keep `_tempi` keyed by the wrapper run id, as the traced server-authoritative flow already does. At `start` and `afslut`, emit one structured INFO line containing the received tempo key, the wrapper id, the best-effort alias-table inner id, and whether `_tempi` held the key before the operation.

**Tech Stack:** Python 3.11, stdlib logging, pytest.

**Spec:** `DEVLOG.md` section “2026-11-29 — De 12 ture uden tempo: årsagen er indsnævret, ikke fundet” and the task handoff dated 2026-11-30.

## Global Constraints

- Do not touch the prompt layer, authority model, or warmers.
- Do not change `db_tempo.gem`, move the clock, or invent a missing-TTFT reason before production evidence exists.
- Tempo instrumentation remains fail-safe.
- Update `DEVLOG.md` and `STATUS.md` and commit through `scripts/commit_with_attribution.py`.

## Review Focus

- Alias does not exist when `start` runs: log the wrapper and an empty inner id without failing.
- Alias exists when `afslut` runs: log both ids.
- Unknown tempo key at `afslut`: log `tempo_key_present=False` before returning unknown values.
- Existing tempo key at `afslut`: log `tempo_key_present=True` before popping it.
- Alias lookup failure: measurement behavior remains unchanged.

---

### Task 1: Correlatable start/end diagnostics

**Files:**
- Modify: `core/services/svar_tempo.py`
- Test: `tests/test_svar_tempo.py`
- Modify: `DEVLOG.md`
- Modify: `STATUS.md`

**Interfaces:**
- Consumes: `core.runtime.db_run_alias.indre_for(wrapper_run_id: str) -> str`
- Produces: INFO records for `tempo: start` and `tempo: afslut` with `run_id`, `wrapper_run_id`, `inner_run_id`, and `tempo_key_present`

- [ ] **Step 1: Write failing tests**

Add tests proving start logs the wrapper with an unavailable inner id, end logs the resolved inner id, and end reports whether the tempo key existed before removal.

- [ ] **Step 2: Run tests to verify RED**

Run: `/opt/conda/envs/ai/bin/python -m pytest tests/test_svar_tempo.py -q`
Expected: FAIL because the diagnostic records do not exist.

- [ ] **Step 3: Add minimal fail-safe logging**

Add a private alias-resolution helper and one INFO record in each of `start` and `afslut`; do not change their return values or storage semantics.

- [ ] **Step 4: Run focused and syntax verification**

Run: `/opt/conda/envs/ai/bin/python -m pytest tests/test_svar_tempo.py -q`
Expected: PASS.

Run: `/opt/conda/envs/ai/bin/python -m compileall core apps/api scripts`
Expected: success.

- [ ] **Step 5: Document measured ID provenance and pending production join**

Record that both normal and recovery paths currently receive the wrapper id, and that root cause remains pending a day of logs joined against missing rows.

- [ ] **Step 6: Commit through the attribution wrapper**

Stage only the files in this task and use `python scripts/commit_with_attribution.py` with actor `codex`, origin `interactive`, and approved-by `bjorn`.
