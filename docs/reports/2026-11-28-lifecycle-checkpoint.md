# Verified lifecycle checkpoint — 2026-11-28

Checkpoint source: `33f41676977a7ff9dd62c1200537928d0666e4cd` on the requested
local `main` checkout, based on `24f2ca517`.

The following commits isolate the previously verified work:

- `7a0b34a6d`: runtime batch completion, explicit delivery metadata, compatible
  wire/echo extraction, ordering regressions and the Chromium audit harness.
- `cd851a12f`: separate content locks, terminal intent and paced visibility;
  stable round identity and replay/persistence regressions.
- `724328933`: round retirement and entrance, shared chat work rounds, reconnect
  continuity, paced handoff, and restoration of outside rounds in their original
  chronological slots with identity and manual disclosure state preserved.
- `33f416769`: findings, verification evidence and explicitly outstanding gaps.

Preserve these six verified fixes and their regression tests during the
remaining runtime contract implementation. This checkpoint does not certify
unclassified provider output or deployed-client visual acceptance. The full
Python suite must still finish, baseline failures must remain distinguishable,
and final visual acceptance belongs to the user in Desk and PWA.

See [the initial audit](2026-11-28-agentic-lifecycle.md) for evidence and limits.
