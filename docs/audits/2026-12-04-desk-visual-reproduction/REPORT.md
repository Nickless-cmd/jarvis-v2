# Desk 1:1 Visual Reproduction & Dynamic Panel Architecture — Verification Report (2026-12-04)

## Artefacts
- **12 comparison crops (matching reference PNG widths)**: `ref-01.png` … `ref-12.png` in this folder.
- **12 full-window screenshots (1440×1076)**: `full-01.png` … `full-12.png` in this folder.
- **Dynamic layout & resizing video (1280×720)**: `dynamic-layout-demo.webm`.
- **Measured geometry & state checks**: `measurements.json`.
- **Reproducible capture script**: `apps/jarvis-desk/scripts/visual_verify_12.mjs`.

## 12-State Comparison Summary

| Ref | Captured | State Verified | Notes / Deviations |
|---|---|---|---|
| `billede-01.png` | `ref-01.png` | Miljø kompakt standardvisning (320px col, 5 sections, inline context pill, real running job + finished count) | Remote Control shows live `useConnection` ping/online status (no invented toggle). |
| `billede-02.png` | `ref-02.png` | Udvidet Context + Connectors (real token breakdown, segmented bar, `Compact session`, 3 connectors + `Show more`) | Uses real `/chat/context-usage` + `/workbench/context` data rather than fabricated deferred-tool rows. |
| `billede-03.png` | `ref-03.png` | Miljø scrolladfærd og nedre sektioner (independent `overflow-y: auto` column) | All 5 sections fit cleanly on 1076px height when Context has 2 real rows; scrolls independently when taller. |
| `billede-04.png` | `ref-04.png` | Selvstændigt Baggrundspanel (`Background tasks`, 44px header, `Running 1` card, collapsible `Finished 1`) | Live server returned `bridge_ok: false` + guest token (`isOwner: false`), so honest bridge notice is shown and stop/clear controls respect owner permissions. |
| `billede-05.png` | `ref-05.png` | Selvstændigt Terminalpanel (`>_ Terminal workspace +`, `… ⤢ ×`, dark `#151515` xterm surface, `ResizeObserver` fit) | Visual 1:1 match; multi-tab keep-alive verified. |
| `billede-06.png` | `ref-06.png` | Selvstændigt Ændringspanel (`main → arbejdstræ ▾`, `🔍 ≡ … ⤢ ×`, sticky file header, 2-col line numbers, 3px green gutter, wrapping lines) | Renders live 123-line diff on `sansernes-arkiv-journal.md`. Compact summary strip (`1 fil +123 -0`) kept for existing test compatibility; monochrome diff text (no per-token markdown syntax tinting). |
| `billede-07.png` | `ref-07.png` | Selvstændigt Browserpanel (`New tab +`, `AppWindow … ⤢ ×`, nav + URL bar, dark start surface with `ui :5173` / `desk :5174` from `.claude/launch.json`, bottom hint text) | Visual 1:1 match. |
| `billede-08.png` | `ref-08.png` | Selvstændigt Filpanel (`Files`, `⤢ ×`, sub-toolbar collapse/tree/`…`, rounded search input `Filter, or ? to search in files`) | Live `/chat/tree` returned HTTP 403 because `system_api_token` resolves to `role: "guest"` (access control intentionally NOT bypassed). Tree rendering, sorting, muted cache dirs, filetype icons, and filtering are verified in `FileTree.test.tsx`. |
| `billede-09.png` | `ref-09.png` | Miljø (expanded) + Terminal + Ændringer (2 dock columns + horizontal splitter between Terminal & Changes) | Visual 1:1 match; `full-09.png` confirms 0px composer clipping in the remaining 309px conversation column. |
| `billede-10.png` | `ref-10.png` | Miljø (expanded) + Ændringer + Browser | Visual 1:1 match. |
| `billede-11.png` | `ref-11.png` | Miljø (kompakt: Context + Connectors + Outputs collapsed) + Ændringer + Browser | Visual 1:1 match. |
| `billede-12.png` | `ref-12.png` | Miljø (kompakt) + Filer + Baggrund | Layout & proportions match 1:1; same live `/chat/tree` HTTP 403 note as `ref-08.png`. |

## Measured Dynamic Layout Verification (`measurements.json`)
- **Active ChatView centering (`activeChatConversation`)**:
  - 0 panels: `convW = 1150px`, `centerDeltaPx = 0`, `overlapPx = 0`.
  - With Browser open: `convW = 669px`, `dockW = 481px`, `centerDeltaPx = 0`, `overlapPx = 0`.
  - Maximize (`⤢`): `maximizedDockW = 1150px`; Restore: `convSameNode = true`, `transcriptSameNode = true`.
- **Horizontal & Vertical Resizing (`resizing`, Miljø + Terminal + Ændringer)**:
  - Horizontal drag on Tools handle: `toolsWidth 520 → 548px`, `convWidth 309 → 281px`, `centerDeltaAfterDrag = 0`, `overlapAfterDrag = 0`.
  - Vertical drag on `.desk-vsplit` (+140px): `termHeight 514 → 654px` (+140px exact).
- **Maximize & Restore (`maximizeRestore`)**:
  - `maximizedDockWidth = 1150px`, `convSameNode = true`, `termSameNode = true` (Terminal xterm session preserved, zero remount).
- **Narrow Viewport (900×800, `narrowViewport900`)**:
  - `conv.width = 281px` (≥ 280px min), `dock.right = 900px`, `overlapPx = 0`, `rightOverflowPx = 0`, `composerClipPx = 0`, `centerDeltaPx = 0`.
- **Streaming Continuity**: Verified in `DeskDock.test.tsx` — opening, closing, and maximizing panels during active streaming preserves DOM node identity and incoming chunks without remounting.

## Remaining Documented Deviations
1. **Files panel live listing with `system_api_token`**: Live `/chat/tree` requires an owner/member session with allowed root access; `system_api_token` resolves to `guest` (`HTTP 403`).
2. **Remote Control**: Displays honest `useConnection` online/latency indicator instead of a fabricated toggle switch.
3. **Danish UI strings pinned by existing tests**: Kept existing Danish strings (`Skriv en URL`, `1 fejlet`, `arbejdstræ`, `Ingen faner endnu`, Danish `aria-label`s) so all existing Desk regression suites stay green.
4. **Diff line syntax tinting**: Diff lines use clean monochrome text on green/red tinted rows with 2-column line numbers and 3px gutter, without per-token Markdown/code syntax coloring.
5. **Header extra chrome**: Desktop toggle and count badges on Changes/Background are retained from Jarvis Desk alongside the 6 reference panel toggles.
