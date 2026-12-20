# Jarvis Intelligent UI v2 — Quality, Composition and Interaction

**Version:** 1.0 — 2026-12-19  
**Owner:** Bjørn  
**Status:** Proposed / BLOCKED — do not start implementation  
**Dependency:** Unified Fold, Nexus side-779ec6f38a, led by Codex  
**Scope:** Jarvis's own visual design, Desk and PWA, Chat and Code Mode  
**Baseline reference:** origin/main aec6dc5a81d6c26b8f0c369372e6995d24340b1a (observed 19 December 2026)

## 1. Objective

Make the existing Intelligent UI feel like a natural, high-quality part of Jarvis's answers. Improve the depth, reasoning about presentation, composition, interactivity and visual reliability of the existing system. The aim is functional quality, not imitation of another product's proprietary visual design, assets or internal implementation.

This is a distinct follow-on project, not a continuation of Unified Fold in parallel. Do not rebuild the UI catalogue, execution, rendering, state, actions, streaming, or agent infrastructure. The previous Intelligent UI acceptance baseline (90 scenarios and their evidence) is a protected regression contract, not evidence that every v2 extension works. The rough 15–20 percentage point opportunity discussed with Bjørn was an assessment, not a measured benchmark or a promise.

## 2. HARD START GATE — mandatory

Bjørn explicitly requires that Jarvis does not start this project until Codex is finished with Unified Fold.

Record this proposal only. Keep the task blocked/paused or awaiting mandate using the existing task machinery. No scheduling, assignment dispatch, agent worktree reservation, code change, implementation-oriented investigation, tests, paid probes, merges, deployment, or automatic retry before the gate opens. Do not wake or distract Codex to work on this follow-on. Do not change the fold task or claim it closed.

Start is permissible only when all of the following are satisfied:
1. Codex has completed side-779ec6f38a / Unified Fold, with evidence for UF-A01–A24 and one shared production transcript/round renderer. No unresolved required FAIL/PARTIAL, no old alternative visibilities, no regressions in chronological block/surface identity or pacing.
2. Bjørn has accepted the real Chat and Code recordings (including early and late work, delivered rich content, reload/reconnect) and the agreed Desk/PWA verification.
3. The accepted fold revision is integrated on the authoritative development baseline; required builds/CI are green and the existing owner release gates are respected. Sync the exact current SHA and preserve any newer legitimate work. Verify there are no concurrent conflicting changes to the same presentation files.
4. Bjørn has explicitly released this task for implementation under the normal task mandate. Creating or approving a proposal for intake does not itself waive the dependency. If the task system has no structural dependency field, keep the gate in the full task text and require explicit owner release; do not invent a dependency subsystem or substitute a timer.

At intake, side-779ec6f38a was observed as paused, with closure evidence absent. A reported agent completion, a high-priority message, a green component suite, elapsed time, or a temporary synthetic video does not satisfy this gate. On uncertainty keep waiting. No work on v2 while the fold remains open.

## 3. Verified starting inventory — not a new implementation plan

Re-measure on the accepted post-fold SHA after the gate opens. The present baseline already has substantial capabilities; do not implement them twice.

- apps/jarvis-desk/src/harness/fladeKatalog.ts contains 42 example entries in KATALOG plus tool, html and scene in HELE_KATALOG (45 in total). A catalogue entry is not equivalent to routability, authorization, tested client support or usability in production. The user's screenshots demonstrate stats, timeline, chart, list/tree and heatmap in actual conversation; the full catalogue is not independently exercised in those screenshots.
- core/tools/surface_tools.py: vaelg_flade, decide_surface, _afgoer_udvidet and guard-backed block construction; existing qualification, already-rendered and user preference decisions. Reuse this route and the authoritative schema, not a second router.
- core/services/jarvis_ui_guard.py, parseNativeRich.ts, NativeRichBlock.tsx (Desk), corresponding maintained PWA/shared client code, fladeKatalog.ts and fladeParitet.fixtur.json: existing validation, renderer and fixture paths. Determine which code is actually shipped in Desk/PWA at the post-fold SHA; a legacy mobile source file is not proof of PWA parity.
- core/services/flade_adoption.py, user-scoped message_feedback, existing render-ack, recovery and revision/authority machinery: reuse for adoption, feedback, rendering outcomes and live state. Distinguish qualified opportunities, offered surfaces, accepted renders, failures, timeouts, missing measurements and user feedback. Do not infer success from a missing ACK.
- apps/jarvis-desk/src/lib/udtryk.ts, formValidering.ts and client counterparts: existing constrained expression evaluation, local controls, formatting, validation and state. Commit bd1755ee5 introduced number/currency/date/plural formatting, form constraints and inline/PiP/fullscreen behaviour. Preserve and extend, do not copy evaluators or introduce arbitrary executable model payloads.
- Commit c6af20065 added sparkline, statdelta, emptystate, citation, followup, agenda and mapview. Commit 63d7f5cf1 added image, carousel, icon, badge, list, flashcard, tooltip and popover, including guards and tests. Current mapview renderer (NativeRichBlock.tsx, KortvisningFlade) draws normalized coordinates/polyline in SVG; map uses an external map link. This is not a navigable map or routing service.
- Chart, heatmap, table, searchtable, control, form, scene, box, tabs and existing tool-action cards can be extended in-place. Preserve semantic and visual placement and existing runtime delivery classification.
- The current vaelg_flade HTML branch explicitly returns text fallback because delivery is disabled; catalogue presence or a CSP alone is not proof of a safe HTML bridge. Do not reactivate it as a shortcut. Any change to that security boundary is separately gated on owner approval and verified sandbox/authority evidence.
- Sources: https://github.com/Nickless-cmd/jarvis-v2/commit/aec6dc5a81d6 ; https://github.com/Nickless-cmd/jarvis-v2/commit/bd1755ee5 ; https://github.com/Nickless-cmd/jarvis-v2/commit/c6af20065 ; https://github.com/Nickless-cmd/jarvis-v2/commit/63d7f5cf1 ; https://github.com/Nickless-cmd/jarvis-v2/blob/aec6dc5a81d6/core/tools/surface_tools.py ; https://github.com/Nickless-cmd/jarvis-v2/blob/aec6dc5a81d6/apps/jarvis-desk/src/components/rich/NativeRichBlock.tsx .

## 4. Architecture constraints and delivery slices

### S1 — Intent-aware selection and composition (highest priority)

Make the existing presentation decision route select appropriate surfaces when useful without requiring "use Intelligent UI" in the user prompt. The model still owns narrative/answer; runtime owns validation, provenance, authority, delivery and actual rendering. Reuse tool descriptions, surface contracts, the existing response policy and adoption signals. Make the active catalogue/capabilities discoverable through the existing route; avoid dumping a long schema catalogue into every prompt. Do not make a tool mandatory for trivial conversation. Avoid multiple model calls solely to decorate a valid answer.

Allow an ordered composition of complementary concise text and typed surfaces in a single answer. Reuse box/tabs/available layout primitives; extend only missing layout properties (responsive columns, spans, sizing and semantic grouping). Design content by importance rather than equal-weight decorative blocks. Show one headline conclusion, necessary supporting evidence, units, labels, accessible names, sources, explicit missing/uncertain data and meaningful next steps. Avoid duplicate prose restating a chart. Choose a table over a chart where exact values matter. Never invent dataset rows, addresses, prices, sources, measurements or action results. Preserve plain text if no visual adds value.

Use the current feedback/adoption path to improve presentation preference per authorized user. Separate measurement of qualifying requests from use and success. Keep security, privacy, mandate and truthfulness outside learned preferences. Use honest negative controls, blinded visual assessment and provider comparisons, not raw surface count as the objective.

### S2 — Visual depth: charting, geography and mathematics

Extend existing chart/heatmap renderers and schema rather than adding redundant chart systems. Support meaningful line/bar/scatter/pie (or donut), grouped/stacked comparisons when valid; useful numeric/date/category axes; units, integer tick handling for counts, legends, explicit null/gaps, negative values, reference bands and accessible values. Provide safe local hover/tap/keyboard details, series selection and zoom where useful. Maintain a readable tabular/text alternative. Pie requires meaningful nonnegative parts of a whole; no fabricated categories.

Improve map/mapview into a genuine geographic view with zoom, pan, markers, selection and fit-bounds using a suitable documented open-source mapping library if necessary. Reuse location data and existing network/permission/provider policy. Distinguish coordinate diagram, geocoded place and an actual road/transit/walking route; do not label a straight line as measured travel. Request a real route only via an approved provider with attribution and truthful status. Do not transmit private coordinates or addresses to a third party without applicable authorization. Provide bounded offline/blocked-network fallbacks. Any new external service, recurring cost, credential, license obligation or persistent geolocation storage requires a specific owner decision; no autoactivation. Free/local data is preferred if feasible.

Provide a common safe math presentation in Desk/PWA, preferably reuse existing KaTeX or maintained equivalent with safe options. Support inline/display equations, labeled variables, stepwise explanation and plot-ready functions via the existing expression language, never eval or arbitrary code. Handle valid, invalid, singular/undefined and out-of-domain functions truthfully; use bounded computation and meaningful units. Keyboard and accessible textual alternatives must be usable. Add only the minimal missing schema/type when an existing extension cannot express the requirement.

### S3 — Shared interaction and dynamic scenes

Extend the existing constrained expression language, controls, scene, forms and binding mechanism so related native surfaces can respond to the same locally scoped control when explicitly bound. Use an existing surface/message/session context or minimal common binding adapter; no new event bus or parallel state store. Define typed dependency/ownership, no cross-user/session/run leakage, no cyclic updates, bounded computation. A local slider/filter/sort/series toggle must not invoke a model or mutate a tool. Preserve state when switching view mode inline/PiP/fullscreen, folding/unfolding and updating compatible revisions; use existing history/snapshot rules and distinguish historical state from live projections. Persist only what existing policy permits.

Deliver one complete example: an actual read-only capacity report (real Centralen-derived quantities or clearly labeled synthetic offline fixture). Current resource utilization, trend chart, RAM capacity slider, calculated headroom and comparison update together locally. Do not present hypothetical values as measured state. Explicitly label estimates and units; use real denominator and bounds. If the user later chooses an action (e.g. request a capacity change), use the existing typed action envelope, authorization/approval, idempotency, origin-surface identity, and model-facing selected reference. No executing actions on render/mount/effect, replay, local state changes or automatic feedback. Errors update the originating surface honestly.

Expand scene capabilities only as needed for dynamic explanations: paths/shape composition, scale/coordinate transforms, parameter labeling and optional bounded transitions. Reuse the current safe expression/evaluation path. No new general-purpose script sandbox, unrestricted JS, or HTML backdoor. Existing design tokens, reduced motion and accessibility apply.

### S4 — Visual robustness and finish

Use Jarvis's own theme and component library. Extend current layout primitives/tokens: responsive columns and spans, compact/mobile layout, wrapping of long labels and words, value formatting and typography, clear scales and legends, semantic colors plus redundant status labels, meaningful grouping and consistent interaction affordances. Do not require a separate appearance mode. Avoid decorative badges, redundant headings and empty surfaces.

Preserve the accepted Unified Fold: all new and existing content types enter the same production renderer and keep their stable identities and chronological slots. No mutation of folding/pacing policy to fix a new widget. Render/resize/deferred media load must not displace earlier delivered content, reset local state, steal focus or jump scroll. Test real Desk/PWA in both modes, narrow/wide and reduced motion. Existing readable fallback, error notices and no unsafe markup remain.

### S5 — Visual quality feedback

Reuse existing render ACK, correction/revision and adoption infrastructure. Add only bounded, typed, scoped visual diagnostics if absent: actual mount/paint, clipping/overflow, dimensions, missing required data, invalid domain, unusable control, hidden or inaccessible content, and unexpected layout shifts. Distinguish measurable DOM/layout diagnostics from subjective aesthetics; absence of evidence is unknown. A valid responsive mobile scroll area is not automatically overflow failure.

Report diagnostics to the existing correction path once per appropriate revision, with schema-constrained, redacted metadata; no raw DOM dump, private text, screenshot upload or new model call by default. Allow bounded correction before terminal settlement using existing mechanism. If no eligible correction, use truthful fallback. No loops, no reexecution of tools, no loss/reordering of delivered content. User feedback remains scoped to original surface and revision; learning cannot alter authority or security. Surface metrics through existing operational/Mission Control telemetry without a new dashboard service. Measure overhead, correction success and negative controls.

### S6 — Media and learning polish (bounded final slice)

Extend existing image/carousel/flashcard/choices/form/scene/agenda components rather than building a general course platform. Accessible gallery selection, stable media size/loading states, safe video/poster/link handling via existing media capabilities, quiz or flashcard sessions with local answer selection, reveal, feedback and progression; no local action invokes a model unless explicitly requested. Preserve source/credits and text equivalent. Respect media rights and external network policy. No automated third-party embedding, broad CSP relaxation, executable animation payloads, or new paid subscription. Defer optional external video/Lottie integrations when existing safe routes do not permit them, explicitly recording the missing owner decision instead of implying support.

## 5. Acceptance framework

The following 30 criteria are design/acceptance obligations, not 30 new independent systems. Use existing acceptance fixtures, tests, isolated browser harness and CI and add only necessary cases. Record PASS/PARTIAL/FAIL/NOT RUN for each at one exact integrated SHA. No next phase started before hard gate. A missing measurement may not be marked PASS. The baseline comparisons below use the accepted post-fold revision, not the pre-fold reference SHA.

| ID | Measurable acceptance |
|---|---|
| IU2-A01 | Start-gate evidence: task/owner release and accepted Unified Fold SHA, no conflicting in-flight edits. No work or dispatch before release. |
| IU2-A02 | Source/data-flow inventory maps each proposed extension to its existing owner; one validator/renderer contract, one action authority and one common transcript. No competing UI system; explain minimal new extensions. |
| IU2-A03 | Re-run the existing 90-scenario Intelligent UI baseline and UF-A01–A24 relevant/full accepted evidence at the final SHA; identical historical delivery rules; no weakening, skips or legacy fallback restoration. |
| IU2-A04 | Freeze a stratified corpus of 24 read-only requests (at least 12 useful visuals, 8 prose-only negative controls, 4 ambiguous/unsupported), expected useful outcome reviewed before runs. No explicit instruction to use UI for positive cases. |
| IU2-A05 | Same corpus on baseline and candidate in Chat and Code, with two configured model tiers where quota permits. Report opportunity denominator, correct visual choice, no redundant visuals, plain-text negatives, failure/timeout, latency and cost. Proposed targets: at least 90% appropriate choices and all clearly prose-only negatives; no decrease against baseline. Targets are design proposals, not measured facts. |
| IU2-A06 | Centralen + git report composed from actual authorized read-only data: nøgletal/status, timeline, comparative chart/list, explanatory conclusion. Each value reconciles to source/time range; partial data clearly labeled; no unnecessary duplicated prose. |
| IU2-A07 | Surface order and keys are preserved through multiple complementary flades, early/late work and authoritative delivery; no type-based promotion of work artifacts. |
| IU2-A08 | Chart cases: numeric/category/date axes, line/bar/scatter/pie, grouped/stacked, negative/zero/missing values, count ticks integer, correct units/domain/ref bands; data reconciliation and nonvisual equivalent. Invalid pie fails honestly. |
| IU2-A09 | Chart details, series filter/selection and appropriate zoom are keyboard/touch usable. Local interactions produce zero model calls and no unauthorized mutation. |
| IU2-A10 | Map pans/zooms, fits markers and selects places in supported client. Coordinate-only fallback differentiated from real map; no wrong map point or incorrect route claim. |
| IU2-A11 | Route case uses authorized provider evidence with attribution/mode/actual geometry and failure fallback; unauthorized external data transfer and unsupported provider both fail closed. No activation or paid work without explicit approval. If blocked by owner decision, report PARTIAL/blocked, not PASS. |
| IU2-A12 | Inline/display math valid and readable in actual shipped Desk/PWA; malformed inputs degrade safely; function/domain/undefined cases and accessible equivalent match known expected values. |
| IU2-A13 | Shared RAM-capacity example using existing controls + expression + multiple related surfaces: 5 parameter values checked against expected calculations, no model calls, no tool mutation, measured values distinguished from hypothetical. |
| IU2-A14 | Invalid/cyclic/out-of-range/shared-binding requests fail closed and remain bounded; sibling or unrelated session/user state unchanged. |
| IU2-A15 | Local state, selection, focus and stable identity survive compatible revision, inline/PiP/fullscreen, disclosure and reload/reconnect according to existing snapshot semantics; no unexpected refetch/duplicate model/action. |
| IU2-A16 | Explicit action goes through existing authority, approval, originating surface/revision binding and idempotency; invalid, stale or unauthorized request yields typed failure on correct surface, no execution. |
| IU2-A17 | Native scene/interactive illustration with shared parameter labels, continuous local update and bounded expression/geometry; reduced motion and accessible alternatives verified. Malicious/unbounded expressions rejected. |
| IU2-A18 | Responsive grid/box composition at narrow, medium and wide widths; long labels, number formatting, text zoom, appropriate wrapping, no clipped controls, no horizontal overflow except intentional scrollable content. |
| IU2-A19 | Jarvis theme tokens, dark/light where supported, color-independent status, useful headings and consistent affordances; actual keyboard/screen-reader evidence for new interactions, not DOM role checks alone. |
| IU2-A20 | Real rendered image/gallery/video loading, size changes, failure and retry do not shift delivered content order, duplicate mounting, hide controls or trigger action on mount. Honest text/link fallback where unsupported. |
| IU2-A21 | Quiz/flashcard progression: local answer selection/reveal, correct feedback, state preservation, accessible keyboard/touch, no model calls unless user explicitly requests one. |
| IU2-A22 | Visual diagnostics detect induced clipping, missing mount, invalid data and broken control; clean negative controls and intentional scroll do not trigger unnecessary correction; correlate run/surface/revision. |
| IU2-A23 | Existing recovery path produces at most permitted bounded correction, preserves content/identity, no new tool execution, no misleading success after ACK timeout/rejection; inject genuine failure and positive control. |
| IU2-A24 | Adoption/feedback measurement denominator and outcome classes correct: no increment for absent ACK, duplicate replay or unrelated user; corrections and feedback cannot change mandate, approval or security. |
| IU2-A25 | Existing security gates: malformed schema, excessive size/depth/rate, injection, URI/protocol forgery, sandbox/bridge isolation, action replay and cross-principal references remain rejected. No reenablement of disabled HTML as a shortcut. |
| IU2-A26 | Real Desk and PWA builds in Chat and Code with identical relevant surface semantics and chronological presentation, local interactivity and fallback. Resized development page or unused mobile source is insufficient. |
| IU2-A27 | Two real user-facing multi-surface recordings (Chat/Code), plus actual Desk/PWA parity evidence, from accepted candidate: natural prompt, stream, work rounds, delivered surfaces, local interactions, action preview/failure where safe, fold/reload and feedback. Videos label version/SHA/provider and any fixture limitations. |
| IU2-A28 | Compare measured latency/paint and resource cost with baseline, including long session/large report. No new mandatory helper call or per-frame network request. Proposed performance budget: no >10% p95 render/interaction regression on comparable fixture; document noisy measurements and review budget with owner. |
| IU2-A29 | All relevant existing regression suites and official builds/CI pass on integrated candidate. No bypassed hooks, suppressed errors, stale generated docs or green matrix citing unintegrated worktrees. Report unresolved unrelated failures separately rather than silently relaxing gate. |
| IU2-A30 | Owner review: before/after real recordings, consolidated evidence matrix, limitations and rollback revision; only then authorized release. No claim of complete product equivalence from counts or screenshots alone. |

## 6. Implementation discipline after release

1. Freeze accepted current baseline and map existing requirements to files/tests. Identify overlaps already implemented, measured, partial or absent; no duplicate work. Agree smallest extensions and any external dependency decisions. Reuse existing documentation and test harnesses.
2. Prioritize S1/S4 and integrate S2/S3 in bounded, nonoverlapping slices; S5 and S6 follow when foundations hold. If a smaller existing fix addresses several criteria, prefer it. Never add a visual system just to increase catalogue count.
3. Use Jarvis's existing agent pool where beneficial: check provider quota, worktree availability, assignment ownership and exact baseline, distribute independent work by write scope, ask for patches/tests/evidence with bounded budgets. Do not re-dispatch finished work; preserve partial outputs on quota failure and continue. Stop after repeated no-progress attempts and report the specific blocker, not repeated exploratory searches. Integrate and verify centrally before updating shared matrix. No agent starts before the hard gate.
4. Keep decisions and reports traceable to exact commits and real measurements. Separate deterministic fixture tests from real provider/client evidence; do not pay for probes, contact external services or run production mutations for demonstration without authorization. Use read-only safe data or explicitly labeled isolated fixtures.
5. The rough priority/scenario thresholds in this spec are proposed engineering defaults; Bjørn may refine them before implementation. Do not misrepresent percentages as proven. Any requirement that cannot be met due to absent environment, external provider, permissions or product decision remains open/blocked. None permits lowering the existing acceptance baseline.

## 7. Required deliverables

- A short post-fold baseline and architecture/reuse map, with a precise list of what already exists and what is extended; exact SHA and dependency proof.
- Small, coherent commits on an isolated candidate branch, test changes and regenerated docs as required; no unrelated redesign, no direct main integration just because unit tests are green.
- Regression and acceptance matrix IU2-A01–A30 with row-level evidence, frozen corpus and comparative measurements; relevant old matrix and fold evidence preserved.
- Owner-viewable actual recordings in Chat/Code and Desk/PWA evidence: report from Centralen and git, interactive capacity example, graph/map/math/scene/learning demonstration and at least one safe fallback. A fixture is clearly labeled, not substituted for real run evidence. Publish durable playable links, not merely temporary worktree paths.
- A concise before/after presentation-quality review, actual performance/resource evidence, limitations, security checks, and required owner decisions.
- No merge, deploy, paid provider use, security relaxation or activation beyond the owner's existing approval/release policy. Final approval belongs to Bjørn.

**Bottom line:** finish Codex's Unified Fold first. Then improve and compose what Jarvis already has. Make it naturally helpful and visually coherent, not a larger catalogue for its own sake.
