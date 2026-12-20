# Unified Fold safety nets implementation plan

**Goal:** Add the user's two safeguards to the existing shared implementation.
**Architecture:** Keep canonical blocks, transport and pacing untouched. Limit only the shared work-synthesis renderer; manual turn disclosure restores full text. Preserve existing authoritative block-stamp fallback and its turn anchor, without text-length heuristics or another fold mechanism.
**Spec:** User's detailed requirements in this conversation; existing single-turn-fold spec remains binding.

- [x] Add failing shared-renderer tests for 350-character previews, intact source and full manual expansion, with short text and final answers exempt.
- [x] Exercise missing system fold signal with authoritative answer stamps, later work, reconnect and reload. Keep uncertain live text visible.
- [x] Set the shared model guidance to approximately 250 characters; 350 is a display safeguard, not text deletion.
- [x] Implement in Arbejdsforloeb / ChatFlowPresentation only; keep stream and Intelligent UI catalog unchanged.
- [x] Run regression suites, build and install Desk, verify in the actually installed client in both modes with real DeepSeek and row/smooth-stream settings.
- [x] Review final diff and save evidence/video.

Ruling: Text after the already locked answer boundary remains part of the unabridged answer, including late syntheses, as required by the approved contract. Missing system signal is not permission to guess from a phase on round-bearing prose; block-level answer/terminal stamps remain authoritative.

Verified: 5,297 frontend tests, 37 Python tests, production build and installed AppImage 0.6.589. Real DeepSeek v4-flash in Chat and Code: 28 evidence checks pass, including two injected transport interruptions and withheld system fold signal per turn. Both saved conversations reopened in the installed normal-profile client; full work text matched canonical history. Row/smooth presentation is now unconditional, so no deprecated preference toggles were introduced.
