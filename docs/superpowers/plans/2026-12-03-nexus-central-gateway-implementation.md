# Nexus Central Gateway Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `central_discover`, `central_read`, and `central_message` to the narrow `/nexus` MCP surface.

**Architecture:** A new service owns an explicit registry of existing Central projection builders, mandate checks, output redaction, and audited fail-closed errors. The MCP layer only adapts verified request context to this service; message delivery delegates to the existing Nexus inbox.

**Tech Stack:** Python 3.11+, FastMCP, pytest, existing Jarvis event bus/state projections.

**Spec:** `docs/superpowers/specs/2026-12-03-nexus-central-gateway-design.md`

## Global Constraints

- Do not modify `core/services/nexus_events/*`, `core/services/nexus_inbox.py`, or `core/services/nexus_observability.py`.
- Existing seven Nexus tools remain behaviorally unchanged; additions only.
- Never expose `/central/command`, arbitrary HTTP, owner tokens, credentials, raw secrets, callback paths, other users' private data, or owner-only mutations.
- Every denial is fail-closed and audited.

## Review Focus

- A household role colliding with an old capability name must not gain either new tool.
- A narrowed external mandate must affect discovery and calls immediately.
- Unknown, empty, or malformed area names must never invoke a projection.
- Nested secret/path/private keys and secret-looking string values must not survive projection redaction.
- Message delivery must retain principal/provenance/lineage while remaining non-gating and non-dispatchable.

---

### Task 1: Gateway service contract

**Files:**
- Create: `core/services/nexus_central_gateway.py`
- Create: `tests/test_nexus_central_gateway.py`

**Interfaces:**
- Consumes: `nexus_collaboration.may`, existing Central projection builders, `nexus_inbox.post_to_jarvis`.
- Produces: `discover(mandate)`, `read(mandate, area)`, and `message(mandate, **fields)` returning JSON-safe dictionaries.

- [x] Write failing tests for mandate checks, discover filtering, unknown-area denial/audit, projection redaction, and inbox delegation semantics.
- [x] Run the focused test and confirm failures are caused by the absent service.
- [x] Implement the minimal explicit registry, redactor, audit helper, and inbox delegation.
- [x] Run the focused test and confirm it passes.

### Task 2: MCP and capability integration

**Files:**
- Modify: `apps/api/jarvis_api/mcp_server.py`
- Modify: `apps/api/jarvis_api/nexus_surface.py`
- Modify: `core/services/mcp_capabilities.py`
- Modify: `core/services/nexus_collaboration.py`
- Modify: `tests/test_nexus_surface.py`
- Modify: `tests/test_mcp_capabilities.py`
- Modify: `tests/test_nexus_collaboration.py`

**Interfaces:**
- Consumes: Task 1 service functions and `_nexus_mandat()`.
- Produces: the three FastMCP tools on `/nexus`, guarded by `nexus.central.read` and `nexus.central.message`.

- [x] Write failing transport and all-role collision tests.
- [x] Run them and confirm the new tools/contracts are absent.
- [x] Add tool functions, capability declarations, external mandate grants, and surface registration.
- [x] Run the targeted tests and confirm they pass.

### Task 3: Regression verification

**Files:**
- No production changes expected.

**Interfaces:**
- Consumes: Tasks 1-2.
- Produces: measured evidence for the Nexus/MCP suite and syntax smoke test.

- [x] Run the focused gateway tests.
- [x] Run the existing Nexus/MCP suite named in the assignment baseline.
- [x] Run `python -m compileall core apps/api scripts`.
- [x] Review the final diff for forbidden files, callback paths, secrets, and accidental mutation exposure.
