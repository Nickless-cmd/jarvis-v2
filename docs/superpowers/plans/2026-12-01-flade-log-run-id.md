# Flade-log run-id Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Persistér `run_id` i flade-loglinjer fra både desk og mobil.

**Architecture:** Serverkontrakten udvides bagudkompatibelt. Hver klient beriger snapshots ved transportgrænsen, og mobilens eksisterende native-rich renderbeslutning bliver mobilens målepunkt.

**Tech Stack:** FastAPI/Pydantic/pytest, React/React Native/TypeScript, Vitest/Jest.

**Spec:** `docs/superpowers/specs/2026-12-01-flade-log-run-id-design.md`

## Global Constraints

- Målingen må aldrig blokere, afvise eller ændre rendering.
- `besked_id` forbliver tomt.
- Arbejdet udføres og committes kun i assignment-worktree'et.

## Review Focus

- Manglende run-id skal fortsat give en accepteret loglinje med tom streng.
- Netværksfejl i klientloggen må ikke påvirke rendering.
- En ny run-id skal læses ved sendetid og må ikke blive stale i en closure.
- Mobilens parser-fallback skal være uændret.
- Rate limiting/deduplikering skal fortsat begrænse logmængden.

---

### Task 1: Serverkontrakt og persistence

**Files:**
- Modify: `apps/api/jarvis_api/routes/flade_log.py`
- Modify: `tests/test_flade_log_udfald.py`

**Interfaces:**
- Consumes: `FladeSnapshot`
- Produces: JSONL-linje med `run_id`

- [x] Skriv en test, som kalder route-handleren med en midlertidig logsti og læser `run_id` fra den skrevne linje.
- [x] Kør testen og bekræft forventet fejl.
- [x] Tilføj `run_id` til Pydantic-modellen med en tom bagudkompatibel standard.
- [x] Kør route-testene grønne.

### Task 2: Desk-sender

**Files:**
- Modify: `apps/jarvis-desk/src/lib/fladeLog.ts`
- Modify: `apps/jarvis-desk/src/views/ChatView.tsx`
- Create: `apps/jarvis-desk/src/lib/fladeLog.runId.test.ts`

**Interfaces:**
- Produces: en sender der POSTer `{ ...snapshot, run_id: hentRunId() ?? '' }`

- [x] Skriv og kør en rød sender-test.
- [x] Implementér sender-fabrikken og brug den fra `ChatView` med en synkront opdateret run-ref.
- [x] Kør sender-test og desk-typecheck grønne.

### Task 3: Mobil-sender og målepunkt

**Files:**
- Create: `apps/mobile/src/lib/fladeLog.ts`
- Create: `apps/mobile/src/lib/fladeLog.test.ts`
- Modify: `apps/mobile/src/screens/ChatScreen.tsx`
- Modify: `apps/mobile/src/components/NativeRichBlock.tsx`

**Interfaces:**
- Produces: samme POST-kontrakt som desk og best-effort snapshots fra mobilens renderbeslutning.

- [x] Skriv og kør en rød sender-test.
- [x] Implementér sender, wiring og render-måling uden guards.
- [x] Kør mobiltest og mobil-typecheck grønne.

### Task 4: Samlet verifikation og commit

**Files:** alle ovenstående.

- [x] Kør begge typechecks, berørte klienttests, route-tests og relevant bredere test-suite.
- [x] Kontrollér diff og mål eksisterende runtime-log hvis tilgængelig inden for sandboxen.
- [ ] Commit via repositoryets attribution-wrapper med assignmentets seks påkrævede attributionfelter (blokeret af read-only git-metadata i runtime).
