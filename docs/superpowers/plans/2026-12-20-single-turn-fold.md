# Single-turn fold implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox syntax.

**Goal:** Preserve one answer boundary and presentation-only media in Chat and Code, proven through real app E2E and video.
**Architecture:** Extend the existing shared projection and renderer on 3aacf964a. Pin observed answer intent by turn/source identity before presentation placement. Queue image/video delivery outside work; do not alter original stream or pacing.
**Tech Stack:** React, TypeScript, Vitest, Python API, Playwright/Electron.
**Spec:** docs/superpowers/specs/2026-12-20-single-turn-fold.md

## Global Constraints
- One automatic fold per turn; stream/pacer independent; text preserved.
- Both modes use same renderer and projection.
- Images/videos never render in rounds; author answer placement honored.
- Settings: row display and smooth stream enabled.
- Preserve source and user data; test using isolated profiles and sessions.

## Review Focus
- Legacy answer metadata replaced after a late tool: observed boundary stays pinned.
- Turn change versus reconnect/remount: correct ownership and fresh state.
- Early media without attachment ID or delivery metadata: no work preview.
- Marker in early synthesis or split across pacing: no premature media release.
- Server stop before pacing finishes: late rounds remain until visible completion.

### Task 1: Fixed observed boundary
Files: src/lib/useTurnAnswerBoundary.ts; src/components/rich/ChatFlowPresentation.tsx; src/components/rich/UnifiedFold.contract.test.tsx (under apps/jarvis-desk).
Interface: hook takes turn key, canonical blocks, visible blocks; returns anchored canonical/visible arrays with original references except the boundary metadata.
- [x] Write MessageRow chat/code regression: answer, late tool with new runtime metadata, late synthesis, finish, manual reopen, remount. Assert original answer outside fold throughout and one fold transition.
- [x] Run test to see missing boundary fail.
- [x] Implement source-identity anchor scoped to logical turn; preserve manual disclosure.
- [x] Run focused tests and type build.

### Task 2: Presentation-only image/video
Files: src/lib/roundPresentation.ts; src/lib/roundPresentation.test.ts; src/components/rich/UnifiedFold.contract.test.tsx.
Interface: placePublishedSurfaces(source, visible, settled) returns same projection shape, with image/video withheld until author answer position or completed fallback.
- [x] Test media with/without metadata and IDs, early markers, late publication, settled fallback, manual expand. Fail on any image/video in work or premature display.
- [x] Implement shared placement and remove obsolete work-artifact expectations for image/video.
- [x] Run Desk suite and renderer/web/electron builds; record any baseline failures separately.

### Task 3: E2E, video, local delivery
Files: scripts/flade_fold.py; apps/jarvis-desk/proeve-fold-browser.mjs; task outputs.
- [x] Extend existing E2E assertions to count automatic folds and forbid media in rounds across every sampled frame and reload.
- [x] Run deterministic real app Chat/Code scenarios in built PWA and Electron; capture video.
- [x] Run real DeepSeek acceptance in isolated backend/profile; record provider and result.
- [x] Review change, package versioned AppImage, install locally preserving rollback, enable both settings and verify installed version.
- [x] Deliver concise evidence and playable video; distinguish deterministic provider from real DeepSeek.

## Measured result
- Desk suite: 5283 passed, 40 skipped (674 files passed, 15 skipped).
- Relevant Python suite: 40 passed.
- Built Electron + PWA: 200/200 acceptance checks; real DeepSeek V4 Flash Electron: 104/104.
- Local AppImage 0.6.587 installed and running; previous binary retained by installer.
- Server backend commit 32e363edb active after deferred idle restart; health identity verified.
- Videos and evidence: `/home/bs/Documents/Codex/2026-12-20/de/outputs/`.
- Independent review: both substantive findings fixed and retested; duplicate-URL React-key warning remains in an existing edge fixture, with no reproduced user failure.
