# Arbejds Mode 2.0: inventory, design, and implementation plan

**Status:** design delivery only; no product or styling implementation is authorized by this document.

**Code baseline inspected:** `572d57c181e1367e8ad8f1be0ecbde1cfd635347` (the mandate's earlier verified baseline was `858a04573151e284dfc86dade72e8a6b967297a7`).

**Authoritative product mandate:** side task `side-942c1b1bf6`, full 11,735-character prompt read on 2026-12-04.

## 1. Decision and current blocker

The approved direction is to make the existing Desk Arbejde/Cowork surface one coherent application while retaining the existing Desk shell, runtime behavior, data authority, role boundaries, and all current functions. The approved composite is a reference for **four separate full-page views**, not a 2×2 dashboard in the product.

**The mandatory source image is now present and verified (2026-12-05 00:40).** The owner supplied the original; it was checked against the expectations recorded in the earlier revision of this document and matches all four:

- filename: `a_single_composite_ui_design_image_a_dark_mode_de.png`
- dimensions: 1672 × 941 px ✓
- size: 1,879,151 bytes ✓
- SHA-256: `f54e52e8201234104831546a06c168f384072bfed5135cb95c69707383ad31ec` ✓ (byte-identical to the expected hash)

Location in the repository: `docs/audits/2026-12-04-desk-visual-reproduction/a_single_composite_ui_design_image_a_dark_mode_de.png`.

The image shows four complete Desk views side by side in a dark theme, each with the full application shell. They are, left to right and top to bottom: **Mission Control**, **Arbejdsområde**, **Agent**, and **Jarvis Mind**. Each quadrant is a 836 × ~470 crop of the composite and must be scaled to a normal Desk viewport rather than reproduced at composite scale.

The seven decisions listed below were previously blocked. They are no longer blocked by missing source material; they remain open design decisions to be settled against the image during implementation.

The missing original prevents these decisions:

1. Exact page and sidebar geometry: widths, track ratios, gutters, paddings, row heights, and where each quadrant must be cropped before scaling to a normal Desk viewport.
2. Exact typography: font sizes, weights, line heights, tracking, truncation, and title-to-supporting-text relationships.
3. Exact visual hierarchy: which existing background token maps to each visible layer, border contrast, radius choice, icon-holder size, and shadow/overlay use.
4. Exact density and folding behavior: visible row counts, table column proportions, collapsed-section heights, chevron placement, and scrollbar behavior.
5. Exact state treatment: selected tabs/rows, progress, live indicators, semantic status, hover/focus appearance, and empty/loading/error/stale composition.
6. Exact responsive interpretation of each 836×approximately-470 quadrant when expanded to supported Desk/PWA layouts.
7. Objective before/after comparison. Pixel similarity alone is not sufficient, but geometry, hierarchy, and typography cannot be reviewed without the same source pixels, viewport, and scale.

The rest of this document is deliberately limited to facts measurable in code, the information architecture already approved in the mandate, and a gated implementation plan.

## 2. Goals, non-goals, and invariants

### Goals

- Preserve the Desk app shell, mode selector, top controls, account controls, window controls, presence, command palette, deep links, and back navigation.
- Replace the current collection of unevenly grouped Cowork pages with the approved navigation and one shared page grammar.
- Recompose existing authoritative functions into the four approved lead views and the remaining approved destinations without hiding functionality.
- Preserve server authorization and privacy isolation; client-side visibility is defense in depth, not authorization.
- Reduce redundant polling/subscriptions and make unknown/stale data explicit.
- Keep module boundaries suitable for a later standalone extraction after Nexus, without creating a fork now.

### Non-goals

- No new theme, scheduler, transport, permission model, auto-dispatch behavior, agent runtime, cognitive behavior, or source of truth.
- No changes to Chat/Code behavior, streaming, pacing, work rounds, approvals, safety gates, mandates, or system autonomy.
- No standalone Arbejde application in this project.
- No visual implementation or CSS changes before the original PNG is available and verified.
- No policy correction for the reported fail-open/sandbox or memory-classification findings; those are separate audit outcomes.

### Invariants

- Cowork remains a surface, not a conversation type (`apps/jarvis-desk/src/App.tsx:310-322,366`).
- One active Cowork destination is rendered; there is no internal second navigation rail (`components/cowork/CoworkZones.tsx:4-17`).
- Existing zone IDs, aliases, `normalizeZone`, `emitZone`/`onZone`, `open_ui_panel`, command-palette navigation, `focusSection`, settings shortcuts, and routine return behavior remain compatible (`lib/coworkZone.ts:1-61`; `App.tsx:341-350`).
- `notifikationer` remains notification history; legacy `notifications` remains the settings alias (`lib/coworkZone.ts:15-20,33-40`).
- Mission Control reads projections of runtime truth; it does not invent a second truth.
- Unknown is never rendered as zero, success, or “all calm.” Last known data must carry source age and stale/unknown state.

## 3. Existing surface inventory

### 3.1 Shell and top-level routing

The current shell mounts `CoworkView` only when `surface === 'cowork'` (`App.tsx:323-366`). The sidebar swaps the session list for `CoworkMenu` on that surface (`components/shell/Sidebar.tsx:325-328`). `CoworkMenu` derives visibility from `COWORK_ZONES`, filters `ownerOnly`, and routes through `emitZone` (`Sidebar.tsx:502-532`).

The current zone registry contains 11 visible destinations:

| Current ID | Current label/group | Access in navigation | Current composition |
|---|---|---:|---|
| `mc` | Mission Control / Arbejde | all roles | `MissionControl` |
| `notifikationer` | Notifikationer / Arbejde | all roles | `NotifikationerPanel` |
| `agentPool` | Agent pool / Arbejde | owner | `AgentPoolPanel` |
| `capacity` | Modeller og kapacitet / Arbejde | owner | stacked `CheapLanePanel` + `ProvidersPanel` |
| `integrations` | Værktøjer og forbindelser / Arbejde | all; owner-only children | Marketplace + Apps + owner MCP/Plugins |
| `general` | Generelt / Indstillinger | all roles | theme, language/style, notification preferences, location |
| `account` | Konto og sikkerhed / Indstillinger | all roles | profile/devices, quota, TOTP, privacy, permissions |
| `workspace` | Arbejdsområde / Indstillinger | all; owner-only children | workspace plus owner Workbench, side tasks, Nexus projection |
| `jarvis` | Jarvis og hukommelse / Indstillinger | all; owner-only children | user memory plus owner presence/Jarvis settings |
| `system` | Systemstatus / System | owner | Hooks, CentralBadge, JarvisMind, Matrix, PromptManifest |
| `about` | Om og hjælp / Om | all roles | introduction, version/about, shortcuts, connection |

Evidence: `lib/coworkZone.ts:11-40` and `views/CoworkView.tsx:64-194`.

The approved navigation has 15 destinations and must not be implemented by merely relabeling these 11 entries: it separates currently stacked functions and introduces Arbejde-local destinations for Opgaver and Rutiner.

### 3.2 Shared page structure

`CategoryPage` provides a header, description, content grid, optional wide mode, and legacy-section focus/scroll (`components/cowork/CategoryPage.tsx:3-45`). The current CSS fixes normal pages at 840 px, wide pages at 1120 px, and uses `48px auto 96px` margins (`styles/cowork-categories.css:2-10`). Sections use `--bg-2`, `--line`, and `--radius-lg` (`cowork-categories.css:25-51`); wide operational pages remove the extra container card to avoid card nesting (`cowork-categories.css:99-112`).

This is a useful behavioral base (`focusSection`, consistent headers, no internal rail), but its fixed widths and large margins are explicitly candidates for replacement after measuring the PNG. They are not reference-derived values.

### 3.3 Mission Control

`MissionControl` exposes nine tabs: Oversigt, Kørsler, Agenter (owner), Godkendelser, Opgaver, Gennemgang (owner), Planlagt, Forbrug (owner), and Hændelser (owner) (`components/cowork/missioncontrol/MissionControl.tsx:20-34,81`). It preserves:

- actionable approval queue and share guard;
- runs and run detail;
- agent roster and recent agent work;
- plans, todos, channels, review/lessons;
- scheduled work, cost, and event stream.

Its overview already has “Afventer dig,” recent runs, agents, a live indicator, and an explicit outage warning (`MissionControl.tsx:95-171`). The approved front page should recompose these sources into the four KPI fields, actionable waiting list, active runs, collapsed next routines, and recent deliveries; the remaining nine-tab capabilities stay available as details rather than disappearing.

### 3.4 Workspace, tasks, and routines

The current Workspace page combines `WorkspaceSection`, owner `WorkbenchSection`, `SideOpgavePanel`, and `ExternalWorkforcePanel` (`views/CoworkView.tsx:138-158`). `WorkspaceSection` reads `/account/workspace` through `getAccountWorkspace` (`lib/coworkApi.ts:239-240`). It is not yet the approved Overview/Files/Tasks/Routines/Deliveries workspace.

Tasks are currently fragmented across Mission Control's plans/todos/review tabs and the Workspace page's side-task panel. The cowork backend serves queue, side tasks/comments, plans, todos, channels, agents, share guard, and read-only Nexus observability with explicit owner checks for sensitive routes (`apps/api/jarvis_api/routes/cowork.py:68-623`).

Routines are a separate app surface today. `RoutinesView` has list/detail behavior, personal/system grouping, overview/runs/access tabs, run/pause/resume/stop/edit/delete actions, a 30-second visible refresh, and a deliberate handoff to the real ChatView for routine sessions (`views/RoutinesView.tsx:16-42,64-145,162-228`). `RoutineEditor` owns trigger kind/configuration and save behavior (`components/routines/RoutineEditor.tsx:17-53,83-89`). Arbejde 2.0 must adapt these contracts into its navigation; it must not rebuild a partial routine system.

### 3.5 Agents and Nexus

`AgentPoolPanel` currently has Oversigt, Start agent, Agenter, and Seneste arbejde tabs plus search/status pagination and start/interrupt/close/follow-up control (`components/cowork/agentpool/AgentPoolPanel.tsx:30-56,77-135`). It polls every five seconds only while active agents exist and the user is in a relevant non-overview tab (`AgentPoolPanel.tsx:114-125`).

`ExternalWorkforcePanel` is the current read-only Nexus projection. It is mounted under Workspace for owner only (`views/CoworkView.tsx:152-156`). The approved Agenter tabs—Oversigt/Agent pool/Arbejde/Nexus—should compose these two existing authorities while preserving distinctions among registered workers, availability, assignments, attempts, deliveries, and accepted/integrated results.

### 3.6 Models and providers

`CheapLanePanel` has six tabs: Oversigt, Kapacitet, Puljen nu, Udbydere, Kald, Diagnose (`components/cowork/cheaplane/CheapLanePanel.tsx:39-45`). `ProvidersPanel` has five: Udbydere, Modeller, Tilføj, Helbred, Sikkerhedskopier (`components/cowork/providers/ProvidersPanel.tsx:27-32`). They are currently stacked as separate sections on one capacity page (`views/CoworkView.tsx:86-94`).

The approved unified navigation—Oversigt/Kapacitet/Routing/Udbydere/Modeller/Kald/Diagnostik—must map to these existing functions, retaining add-provider, backups, logs, health, inspector, and controls as detail/actions rather than duplicate top-level tabs.

### 3.7 Tools and connections

The current page composes `MarketplacePane`, `McpSection`, `AppsSection`, and `PluginsPanel`, with MCP and plugins hidden from non-owners (`views/CoworkView.tsx:97-107`). Existing APIs include account apps and MCP list/add/remove, trust allow/revoke, and catalog/install operations (`lib/coworkApi.ts:283-344`). The redesigned surface can share one row/card grammar, but scopes and security details remain a detail view and server checks remain authoritative.

### 3.8 Settings, account, memory, and help

Current components already cover the mandated functionality:

- theme dark/light/auto and six accent families, plus Chat display preferences (`components/settings/ThemeSection.tsx:14-45,105-143`);
- language and response style (`SprogSection.tsx`, `SvarstilSection.tsx`);
- location and notification delivery preferences (`LocationSection.tsx`, `NotificationsSection.tsx`);
- profile/devices, quota, TOTP, privacy, and permissions (`AccountSection.tsx`, `KvoteSection.tsx`, `TotpSetup.tsx`, `DataPrivacyPanel.tsx`, `PermissionsSection.tsx`);
- searchable user memory plus technical/original-document details (`MemorySection.tsx:36-66`);
- version, guide, shortcuts, and connection/model settings (`views/CoworkView.tsx:187-193`).

The redesign changes organization and presentation only. Secrets stay masked; confirmation/revocation flows and existing Chat/Code preferences remain unchanged. The memory phase must separately audit user memory versus Jarvis identity/system memory; it must not broaden access.

### 3.9 Jarvis Mind, Central, and diagnostics

`JarvisMind` gets its section and subtab tree from `/central/mind`, polls the index at 60 seconds and the selected section at 20 seconds only while visible, and uses the shared Central stream for its live pulse (`components/cowork/JarvisMind.tsx:10-36,97-138`). It includes an advanced raw projection (`JarvisMind.tsx:126-153`) that must remain available as organized detail, not become the primary UI. Matrix remains a separate component and must preserve its figures.

`CentralBadge` is mounted in System. `CentralHud` exists and has tests, but repository usage search finds no production mount; it is referenced only by its own implementation/tests and an API comment. It must be audited for relevance before reuse. `getCentralRealtime` already uses a shared read with 3-second TTL and 15-second streaming TTL because CentralPanel, CentralHud, and CentralBadge previously caused 128 requests/minute (`lib/api.ts:925-933`). No dummy Central metrics are acceptable.

System currently stacks Hooks, CentralBadge, JarvisMind, Matrix, and PromptManifest (`views/CoworkView.tsx:173-184`). The approved design separates Jarvis Mind, Centralen, and System og diagnostik into full destinations while keeping all owner gates.

### 3.10 Existing reusable visual language

The implementation must reuse, not clone, these established patterns after the PNG maps them to roles:

- global theme tokens and scrollbar tokens;
- `CategoryPage` focus/deep-link behavior;
- `EditedFilesCard`'s compact expandable header, icon holder, file rows, actions, confirmation, and diff detail (`components/rich/EditedFilesCard.tsx:120-218`);
- Code Environment's evidence-first repository/branch/connection presentation (`components/code/EnvironmentPanel.tsx:112,231-248,532-535`);
- notification center/feed's compact history and agent-contract rows (`components/shell/NotifikationsFeed.tsx:166-461`; `styles/notification-feed.css`; `styles/agent-contract.css`);
- existing shared tab classes (`mc-tabs`/`mc-tab`), settings rows, state components, status chips, connection pill, presence dot, and semantic error/warning/success colors.

## 4. Token and theme inventory

The global tokens are the only allowed color/theme source. `styles/tokens.css` is explicitly locked to the Desk visual language (`tokens.css:1-2`). Relevant families are:

| Role | Existing tokens/evidence |
|---|---|
| surfaces | `--bg-0`, `--bg-1`, `--page-bg`, `--bg-2`, `--bg-3`, `--bg-4`, `--field-bg` (`tokens.css:42-53,73`) |
| borders/scroll | `--line`, `--scrollbar-thumb`, `--scrollbar-thumb-hover` (`tokens.css:53-57`) |
| text | `--fg-1`, `--fg-2`, `--fg-3`, aliases `--fg`, `--muted` (`tokens.css:63-65,181-190`) |
| interaction | `--accent`, `--accent-text`, `--on-accent`; six selectable accent families (`tokens.css:66-72,194-201`) |
| semantics | `--ok`, `--error-fg`, `--warn-fg`, `--diff-add`, `--diff-del` (`tokens.css:89-90,168-177`) |
| overlays | `--overlay-bg`, `--overlay-line`, `--overlay-shadow`, `--modal-shadow` (`tokens.css:74-86`) |
| geometry | `--radius-xs/sm/md/lg/xl/pill/cirkel` (`tokens.css:144-167`) |
| motion | `--dur-*`, `--ease-*` (`tokens.css:102-142`) |

Light theme overrides surfaces, borders, text, fields, overlays, semantics, and scrollbars (`tokens.css:203-276`); contrast theme is also present (`tokens.css:288-318`). A purple accent is one user-selectable family, not a design constant (`tokens.css:198,283`). Therefore no Arbejde component may hardcode purple or establish a parallel theme. Accent is reserved for selected/interactive state and real progress; semantic tokens represent status.

Literal colors already present in legacy Cowork CSS are migration/audit targets, not precedents. For example, `.location-section .loc-btn.active` currently uses `#111` (`styles/cowork-categories.css:78-81`) and must not be copied into new work.

## 5. Data and performance inventory

### Current behavior

- `useCoworkData` starts whenever `CoworkView` mounts, fetching queue/plans/todos plus owner channels/share guard/agents, then polling all sources every six seconds and refreshing on throttled Mission Control websocket messages (`hooks/useCoworkData.ts:12-16,34-70`). `CoworkView` discards its returned `agents` value (`views/CoworkView.tsx:51-52`).
- `useMissionControl` separately fetches runs, owner agents, scheduled tasks, and overview every six seconds and responds to the same websocket (`hooks/useMissionControl.ts:10-15,38-75`).
- `AgentPoolPanel` performs three data reads and conditionally polls every five seconds while active agents exist (`AgentPoolPanel.tsx:94-125`).
- `JarvisMind` uses visibility-scoped 60-second/20-second polling plus Central stream (`JarvisMind.tsx:21-36,97-138`).
- Cheap Lane uses one Central subscription, stops its fallback poll when matching stream events resume, debounces refresh, prevents concurrent reads, and preserves the last valid snapshot (`lib/cheapLaneStore.ts:94-180`).
- routines refresh on focus/visibility and at 30 seconds (`views/RoutinesView.tsx:81-93`).

At a continuously open owner Cowork surface, the two unconditional six-second hooks alone schedule up to ten endpoint reads per interval (six from `useCoworkData`, four from `useMissionControl`), before tab-local reads. This is a code-derived upper bound, not a measured network trace; Phase 0 must measure actual requests/minute, subscriptions, reconnect behavior, render count, and scroll performance before changing it.

### Required data design

1. Mount data by destination/tab visibility and role; do not make every page pay for Mission Control.
2. Deduplicate identical resources and inflight requests across overview/detail projections.
3. Use relevant event invalidation with a bounded fallback, following Cheap Lane and `usePollWhenVisible` rather than global live refreshes.
4. Key or clear private caches on identity, auth token, and role changes.
5. Keep last known data only with `observed_at`/source age and an explicit stale/unknown state.
6. Render zero only from a successful measured response.
7. Keep actions on the existing authoritative endpoints; projections may be shared, mutation paths may not be faked in client state.

## 6. Approved information architecture and compatibility map

The sidebar grouping is fixed by the mandate:

- **ARBEJDE:** Mission Control, Arbejdsområde, Opgaver, Rutiner, Agenter, Notifikationer
- **RESSOURCER:** Modeller og kapacitet, Værktøjer og forbindelser
- **INDSTILLINGER:** Generelt, Konto og sikkerhed, Hukommelse
- **JARVIS:** Jarvis Mind, Centralen, System og diagnostik (owner-protected)
- **Bottom:** Om og hjælp

Compatibility mapping:

| Old route/function | New destination | Compatibility/action |
|---|---|---|
| `mc` | Mission Control | ID retained; overview recomposed; all nine existing capabilities preserved in detail |
| `workspace` | Arbejdsområde | ID retained; workspace/workbench projections reorganized into approved five tabs |
| MC `opgaver` + plans/todos/review + `sideopgaver` | Opgaver | new canonical zone; legacy section links map to the appropriate subview |
| app `surface='routines'` + editor | Rutiner | adapter into Arbejde navigation; preserve surface/deep-link/back/editor/session contracts |
| `agentPool` + `externalWorkforce` | Agenter | retain `agentPool` alias; compose Agent pool/Arbejde/Nexus and role-safe own-work views |
| `notifikationer` | Notifikationer | retain ID; history remains distinct from preference alias `notifications` |
| `capacity`, aliases `cheapLane`/`providers` | Modeller og kapacitet | retain aliases; unify navigation, not data authorities |
| `integrations`, aliases `marketplace`/`connections` | Værktøjer og forbindelser | retain aliases and focus behavior |
| `general`, aliases `appearance`/`sprog`/`notifications`/`location` | Generelt | retain aliases and existing controls |
| `account`, aliases `konto`/`privacy`/`settings` | Konto og sikkerhed | retain aliases and confirmation/revocation flows |
| `jarvis` section `memory` | Hukommelse | `memory` maps to new destination; do not mix with Jarvis Mind/system identity |
| `jarvisMind` | Jarvis Mind | promote to own destination; preserve hub-driven tabs/subtabs and advanced detail |
| `central` | Centralen | promote to own owner-only destination; audit `CentralHud` before choosing component |
| `system` + hooks + prompt manifest | System og diagnostik | retain `system`; owner-only; add organized logs/errors/details without one long scroll |
| `about` | Om og hjælp | retain ID and bottom placement |

Role matrix to preserve and refine in Phase 0 fixtures:

| Capability | Owner | Partner/member/guest |
|---|---|---|
| own queue/plans/workspace/settings/notification history | yes | only own/relevant data |
| agents, channels, share guard, workbench, side tasks, Nexus observability | yes | no unless a server contract explicitly grants an own-work projection |
| MCP/plugins management | yes | Apps and explicitly granted connection views only |
| Jarvis Mind, Centralen, System diagnostics | yes | no |
| system routines | yes | no; personal routines only |

Every role must be verified against server responses, not only hidden buttons. Owner/member/partner/guest fixtures are mandatory before restructuring.

## 7. Design translation into the existing shell

Only one implementation approach satisfies the approved constraints: **progressive recomposition inside the existing shell**. A standalone fork would duplicate navigation/theme/runtime contracts; a new theme would violate the token decision; a big-bang replacement would obscure regressions and data-authority mistakes.

### Shared composition contract

1. Keep `App` and `Sidebar` as shell owners. Cowork supplies destinations and content, not a second rail.
2. Evolve `CategoryPage` into a shared Arbejde page frame: one page top, optional live/source state, one primary tab row, optional toolbar, and one bounded content scrollport. Exact metrics wait for the PNG.
3. Introduce shared primitives only for repeated roles proven across at least two destinations: KPI field, compact data row/table, collapsible summary section, toolbar, settings row, source-age/stale indicator, detail drawer/dialog, and standard loading/empty/error/unknown state.
4. Reuse global tokens and Lucide icons. Preserve provider logos, Matrix figures, and domain-specific visualizations.
5. Avoid cards inside cards. A row/table may open detail rather than embedding raw JSON/Markdown in the primary surface.
6. Preserve keyboard focus, tab semantics, accessible names, contrast, resize behavior, and a single intended scrollport.
7. Treat the approved four views as normal full-page destinations. No 2×2 product layout is created.

### Four lead views

- **Mission Control:** compose existing run, approval, agent, routine, delivery, review, plan, cost, event, channel, and share-guard sources. KPI values must carry known/unknown state. “Afventer dig” retains authoritative approve/reject/review actions. Active runs show real status/progress/duration only when sourced. Next routines and recent deliveries are collapsed summaries with detail navigation.
- **Arbejdsområde:** show selected workspace plus real connection/target; tabs Oversigt/Filer/Opgaver/Rutiner/Leverancer. Reuse Environment's evidence-first metadata pattern. Distinguish user workspace, local project roots, server workspace, and Nexus shared workspace. One routine definition/history may have multiple projections; no duplicate scheduler.
- **Agenter:** tabs Oversigt/Agent pool/Arbejde/Nexus, one shared KPI strip, active-assignment table, available-agent and recent-delivery columns. Labels and states must not collapse registration, availability, assignment, attempt, delivery, acceptance, and integration.
- **Jarvis Mind:** tabs Tilstand/Kognition/Hukommelse/Refleksion/Udvikling/Matrix, while retaining all existing server-defined sections/subtabs through mapping and organized detail. Snapshots show source and age. UI language describes measured projections, not asserted subjective feeling. Autonomous/cognitive runtime behavior is unchanged.

The exact layout of these views remains blocked on the PNG. This section defines function placement and truth semantics, not appearance.

## 8. Implementation plan

Each phase is independently reviewable. Later visual phases are blocked by Phase 0 reference acceptance. Do not combine phases into one large CSS rewrite.

### Phase 0 — reference custody, documentation discovery, and baseline evidence

**Depends on:** original PNG from owner.

**Work:**

1. Obtain the exact file; verify filename, dimensions, byte size, SHA-256, and actual visual readability. Store the immutable source in the approved closed workspace; keep labeled derivative quadrant crops only for inspection.
2. Capture every current destination, tab, subtab, dialog, role variant, and loading/empty/error/stale state using representative fixtures plus a real connected-client pass. Do not use `desk-audit`'s intentionally missing backend as live evidence.
3. Complete the old→new route/function/role/data-source matrix begun in section 6, including server authorization for every action.
4. Record supported Desk/PWA viewport sizes and baseline requests/minute, subscriptions, websocket/SSE reconnects, render counts, and scroll behavior.
5. Inspect current locked specs and component tests before edits. `docs/CONTEXT.md` was requested by the mandate but is absent on this baseline; locate its canonical replacement or record that absence before implementation.
6. Produce same-scale crops of the four reference quadrants and owner-approved mockups for all remaining destinations. No code change before those mockups are approved.

**Allowed patterns:** `CategoryPage` focus contract; global `tokens.css`; `usePollWhenVisible`; Cheap Lane's one-stream/bounded-fallback behavior; current role-aware backend routes.

**Verification:** hash/dimension command output; reference-open screenshot; inventory checklist; role/API matrix; baseline performance trace; owner approval record.

**Guards:** no implementation screenshot as reference, no invented pixels, no network behavior inferred from screenshots.

### Phase 1 — shared layout, tokens, and navigation compatibility

**Depends on:** Phase 0 approved reference/mockups.

**Work:** add the approved destination registry/grouping, preserve all old aliases/deep links, adapt the shared page frame, and introduce only the repeated primitives identified in Phase 0. Keep theme selection and accent families global.

**References:** `lib/coworkZone.ts:1-61`, `components/shell/Sidebar.tsx:502-532`, `components/cowork/CategoryPage.tsx:3-45`, `styles/tokens.css:38-201`.

**Verification:** targeted zone/sidebar/category/token tests; keyboard/focus; old alias/deep-link test table; dark/light/auto/accent/contrast screenshots at approved viewports.

**Guards:** no second rail, no hardcoded purple, no new theme store, no arbitrary per-page max-width, no card nesting.

### Phase 2 — Mission Control

**Depends on:** Phase 1.

**Work:** implement the approved overview from existing sources, then move the nine current capabilities into appropriate details without removal. Consolidate duplicate data reads where the same projection is used.

**References:** `MissionControl.tsx:20-171`; `useCoworkData.ts:12-70`; `useMissionControl.ts:10-75`; `missionControlApi.ts`; `coworkApi.ts`.

**Verification:** targeted MC render/run/approval tests; action tests separate from screenshots; unknown/outage/stale cases; owner and non-owner views; request-count comparison.

**Guards:** no “all calm” on outage, no fake progress, no client-only approval, no hidden legacy capability.

### Phase 3 — Workspace, Tasks, and Routines

**Depends on:** Phase 1; coordinate with `side-69b23670dc`, Operator/Paste work, and routine worktree before editing shared contracts.

**Work:** split Workspace and Tasks into approved destinations, adapt existing routines list/detail/editor into Arbejde navigation, and project one routine authority into Workspace and Routines. Add honest unavailable states for dependencies not yet supported.

**References:** `CoworkView.tsx:138-158`; `RoutinesView.tsx:16-145,162-228`; `RoutineEditor.tsx:17-89`; `WorkspaceSection.tsx`; cowork side-task routes `cowork.py:98-430`.

**Verification:** targeted workspace/side-task/routine tests; route/back/editor/session continuity; personal/system role boundaries; trigger/next-run/history/context/delivery states.

**Guards:** no new scheduler/transport/permission/auto-dispatch; no arbitrary local paths; no duplicate task or routine source of truth.

### Phase 4 — Agents and Nexus

**Depends on:** Phase 1 and stable assignment/Nexus contracts.

**Work:** compose AgentPool and ExternalWorkforce into the approved tabs and truthfully labeled states; retain start/follow-up/stop/inspect controls and mandate boundaries.

**References:** `AgentPoolPanel.tsx:30-135`; `ExternalWorkforcePanel.tsx`; `/cowork/agents` and `/cowork/nexus/observability` (`cowork.py:513-518,611-623`).

**Verification:** targeted agent/Nexus tests; live polling only when relevant; owner/non-owner server checks; lineage/provenance/read-only tests; action outcomes.

**Guards:** no new agent runtime, no inferred availability or success, no claim of acceptance/integration without authoritative state.

### Phase 5 — Models, capacity, tools, and connections

**Depends on:** Phase 1.

**Work:** unify Cheap Lane and Providers navigation; retain add/backups/logs/health/inspector/control; normalize marketplace/apps/MCP/plugins rows and details while preserving branding, scopes, and security actions.

**References:** `CheapLanePanel.tsx:39-45`; `ProvidersPanel.tsx:27-32`; `cheapLaneStore.ts:94-180`; `CoworkView.tsx:86-107`; account MCP/app APIs `coworkApi.ts:283-344`.

**Verification:** existing targeted panel/store/API tests plus tab mapping, stream loss/recovery, role/action tests.

**Guards:** no duplicated provider authority, invented APIs, undocumented parameters, or client-only trust changes.

### Phase 6 — settings and notifications

**Depends on:** Phase 1 and approved non-lead-page mockups.

**Work:** apply the shared settings-row grammar; reorganize General, Account/Security, Memory, and Notification History; preserve all controls and confirmations. Audit notification center commit/design `4d7c687ae` before reusing its compact pattern.

**References:** `CoworkView.tsx:68-78,110-170,187-193`; settings components listed in section 3.8; `NotifikationsFeed.tsx:166-461`.

**Verification:** targeted settings/notification tests; search/filter/pagination/actions; theme/accent persistence; masked-secret and revoke/confirm tests; role fixtures.

**Guards:** history is not preferences; no raw release-status card repetition; no memory scope expansion; no Chat/Code preference behavior change.

### Phase 7 — Jarvis Mind, Central, and system diagnostics

**Depends on:** Phase 1, approved lead-view reference, and Central mount audit.

**Work:** promote three owner-only destinations; map all Mind sections/subtabs into the approved structure; retain raw/advanced detail and Matrix figures; choose Central components only after proving current relevance; organize hooks/status/prompt/log/error diagnostics into tabs/details.

**References:** `JarvisMind.tsx:10-153,982-994`; `MatrixKarakterer.tsx`; `CentralBadge.tsx`; unmounted `CentralHud.tsx`; `api.ts:925-953`; `CoworkView.tsx:173-184`.

**Verification:** targeted Mind/Matrix/Central/hooks/prompt tests; source-age/stale states; stream reconnect; owner server authorization; no mount-time polling on unrelated pages.

**Guards:** no dummy metrics, no assertion of subjective feeling, no autonomy/cognition changes, no raw JSON as primary view.

### Phase 8 — performance, regression, and visual review

**Depends on:** Phases 1-7.

**Work:** compare before/after performance; exercise all destinations/subtabs/dialogs/states/roles; take same-viewport/same-scale screenshots of the four lead views and every remaining page; compare against the original and approved derived mockups; document legitimate data differences.

**Verification:** only targeted Desk tests plus affected API tests—never the full suite for this track. Test tabs/links, keyboard, resize, scroll, actions, loading/empty/error/stale/unknown, reconnect, role boundaries, and session continuity. Review typography, geometry, grids, spacing, theme, and hierarchy manually; screenshots do not prove runtime actions.

**Acceptance:** no missing function, no clipped/overlayed layout, no polling regression, no private-cache leakage, and owner visual approval against the original.

**Guards:** no hiding functions to improve screenshot similarity; no pixel percentage as sole evidence; no merge/deploy by the implementation agent.

## 9. Recommended workstream order and dependencies

1. Phase 0 is the hard gate for every visual change.
2. Phase 1 establishes compatibility and shared primitives.
3. Phase 2 should validate the lead-view grammar before parallel domain work.
4. After Phase 2, Phases 3, 4, 5, and 6 can proceed as independent worktrees if their shared-file ownership is coordinated.
5. Phase 7 follows the shared grammar and requires the Central mount audit.
6. Phase 8 is the sole completion gate.

Shared-file ownership must be explicit for `CoworkView.tsx`, `coworkZone.ts`, `Sidebar.tsx`, shared Arbejde styles/primitives, and data stores. Domain workstreams should prefer new focused modules and adapter composition over growing `CoworkView.tsx` into another routing monolith.

## 10. Open evidence required before implementation

- The exact original PNG, visually opened and hash-verified.
- Owner-approved mockups for every non-reference destination.
- A current connected-client inventory for all roles and states.
- Actual request/subscription/render/scroll measurements.
- Resolution of the missing `docs/CONTEXT.md` instruction on this baseline.
- Coordination status for Conversation UI Design System, Operator/Paste, `side-69b23670dc`, and routine work.
- Explicit audit disposition for the screenshot-reported fail-open/sandbox metrics and system identity under user memory; these remain findings, not silent UI fixes.

Until those items are satisfied, this document authorizes planning and evidence gathering only, not visual implementation.
