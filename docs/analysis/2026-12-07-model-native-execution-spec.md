# Jarvis — Model-Native Execution & Intelligent UI

**Engineering specification · MN-EIU / v0.1 · 2026-12-07**  
**Status:** Research-grounded integration proposal; implementation, production rollout and additional paid experiments require the existing approval process.  
**Audience:** Jarvis, Claude, the owner, and implementation/review agents.  
**Language:** English, consistent with the project documentation convention.  
**Scope:** All Jarvis execution lanes; DeepSeek-first model adaptation; native tools, programmatic tool calling, agent workflows, data/media references, DIL/HTML/CPR, client resources, rendering, feedback, and observability.  
**Non-negotiable:** Jarvis owns the server-side loop. The operator channel is a separately authorized execution location, not a second agent loop. Existing working rounds and the active round line must not regress.

---

## Implementation status — 2026-12-08 (measured)

**EX-003 / EX-004 / EX-005 / EX-006 are implemented and running.** The execution control flow is no longer recursive: `_RoundExecPlan` owns the round, the wave loop is iterative, and `try/finally` closes the plan so an exception in a sub-wave cannot leave announced calls without a disposition. The authoritative order is enforced in code, measured at the frozen revision: `_etabler_kontekst` (visible_tool_exec.py:621) → tool resolution incl. `call_loaded_tool` (624) → `_prepare_round` with mandate, gates, dedup and cache (860) → `reserver` (965) → `noter_dispatch` (1053, 1144). Reservation therefore happens **after** gates: a rejected operation does not consume dispatch budget. `afregn` requires `dispatched = 1 AND settled = 0`, preserving `settled <= dispatched`. `partial` and `unknown_outcome` are carried from the local-tool broker through the HTTP transport (`_ToolResultItem.kind` → `resolve(kind=…)`) to the ledger. Owner limits are fail-closed: a negative, empty or non-finite value yields `utilgaengelig=True`; zero no longer means "unlimited".

**Evidence.** Commit `fc1f707e2` (integration) + `20de01eb5` (regenerated API reference), pushed, local = remote. The acceptance suite `tests/test_budget_contract_execution_path.py` is bit-identical to the baseline (`sha256 6ae5fec8d9a7b9db…`) — no acceptance criterion was relaxed; test files were tightened instead. 163 green on integrated main (119 + 44); the baseline was 25/53 and 3/38, so the package discriminates.

**Observed in drift** after an idle-deferred restart (`jarvis-api` 08:31:57, `jarvis-runtime` 08:32:05; production bytecode 06:58, i.e. imported, not stale): a live run booked three rounds (`<run_id>:round:0..2`), each 2 requested / 2 admitted / 2 dispatched / 2 settled with outcome `ok` — multi-wave execution, round identity from the round's birth, admission recording, and settlement by identity. `verify-sqlite-schema`: 375 tables, 0 differences.

**Not observed in drift.** Cancellation (no `cancelled`/`unknown_outcome` row from the running code) and a real client report of `unknown_outcome`/`partial` through the running endpoint. Both are now exercised at code level **through the real `/chat/tool_results` route with the executor writing the outcome** (`tests/test_execution_chain_executor_e2e.py`, merged 2026-12-08): a client-reported `unknown_outcome` and a client disconnect each produce a durable `unknown_outcome` row (`dispatched=1, settled=0`), and a new `call_id` on the same operation is refused. The earlier component-level test (`tests/test_execution_chain_e2e.py`, `e79a735504af`) is retained as the route/broker/ledger boundary test. Still **not observed with a live client in drift** — that remains the open verification step.

**Open residual risk (bounded, deliberately not closed).** Reconciliation requires `call_id`, `receipt_id` and `verified_by`, and `receipt_id` must exist in the same run — but it is not yet bound to *that* unresolved operation, so an unrelated existing `call_id` can technically serve as evidence. It releases nothing to automatic re-dispatch without evidence, but the binding must be tightened before the item is closed.

**Drift data, not cleaned.** Seven rows in the live budget tables have `settled > dispatched`; all belong to `visible-probe-9fbf1a` (4) and `visible-probe-e78295` (3), a string that appears nowhere in the repository, and none of the run ids exist in `visible_runs`. They are traces of an external or diagnostic run (`diag-dcf89752`, opened 7 Dec 22:10) — meaning the new code ran against production before the merge. Origin is unresolved; the rows are left untouched because they are the only trace.

---

## 0. Executive decision

Combine the best of DeepSeek Harness (DSH) with the best of Jarvis, rather than porting the DSH product or building another harness next to Jarvis. DeepSeek Flash is the principal model in Jarvis' expensive agentic execution path. Its official harness is therefore a strong reference for model-facing interfaces, canonical outputs, program execution, tool discovery, context construction and agent orchestration. It is not proof that any one preset is optimal for every workload. Preserve Jarvis' identity, cognitive architecture, Central, execution policy, event lineage, client presentation semantics, existing DIL and HTML runtime, and ownership boundaries.

The target is **natural model execution + deterministic host work + intelligent client rendering**. The model should be able to request what it needs in the form best suited to the task. Native tools, parallel native calls, typed TypeScript programs, a bounded declarative plan, and agent workflows are alternatives, not a compulsory sequence. A single authorized operation can produce compact model evidence, a full canonical result, a dataset or media reference, and a presentation or live resource. These are projections of the same execution, not independent sources of truth. The user can interact locally without unnecessary model calls and send meaningful state back to Jarvis when a decision is required.

**Do not optimize away cognition.** Optimize mechanical acquisition, transformation, scheduling, transfer, repeated formatting, context duplication and unneeded inference. A smaller prompt that damages identity, safety or task quality is a failed optimization. An apparent token saving that destroys cache reuse or increases retries is also a failed optimization.

### 0.1 Goals and non-goals

- Deliver an intelligent, genuinely useful UI that is more flexible and better integrated with Jarvis than the DSH reference implementation, with measurable improvement rather than aesthetic claims alone.
- Support text, native components, DIL, HTML/CSS/JS, images, video, audio, diagrams, maps, interactive data, simulation and downloadable artifacts through a shared contract. Prefer the simplest suitable presentation; plain text is valid.
- Reduce input/output/reasoning tokens, avoid unnecessary inference calls, improve latency and reduce paid/free quota consumption where justified by lane-specific evidence.
- Retain one authoritative server loop, one policy gateway, one tool registry, one workforce/agent lifecycle, one event lineage, one presentation contract across Chat Mode and Code Mode, and one Central accounting system.
- Run authorized operations on the correct execution world: CT105/server, operator workstation through JarvisX, or an explicitly supported local deterministic client surface. Never move a server-owned loop to a client.
- Learn from upstream open-source code, with pinned revisions, license notices and dependency audits. No wholesale transplant of Cordis or DSH's agent identity, no duplicate execution gateway, no separate UI engine for PTC, no hidden agent work, no mandatory PTC use.
- No automatic new owner permissions, no unbounded recursion, no assumption that a model-generated script or a widget is trusted, no automatic access to all tools because the SDK lists them.

## 1. Evidence, baseline and confidence

### 1.1 Evidence classes

Every decision and implementation task must carry one or more of these evidence labels:

| Label | Meaning |
|---|---|
| `V-D` | DSH source/contract retrieved directly at a pinned revision; file location recorded. This proves the inspected contract, not production performance. |
| `V-J` | Jarvis source excerpt/tree/search retrieved directly through the authorized Nexus repository read interface. Source exists; call sites or production behavior may still need verification. |
| `M-C` | Claude's reported measured result with commit, raw artifact or Nexus message; independently reported, not rerun by this author. |
| `M-L` | Live Central snapshot read in this discussion, with its time window; recorded costs may not include every external subscription or unrecorded attempt. |
| `D` | Proposed design or requirement, not an existing implementation. |
| `O` | Open verification item; no negative conclusion from missing search results alone. |

**Audit boundary:** DSH reference is `deepseek-ai/deepseek-harness@da0d9842537f` (the revision audited by Claude and retrieved by this author). Jarvis observation head returned by `git.log` on 2026-12-07: `cf1d79483ceba40580470edc6a32cc614d56bda4`. Nexus reads were live and not one atomic, pinned git archive; capture a version-bound snapshot before implementation. Do not equate this head with the deployed binary, PWA, APK, server service or operator bridge. Research commits were local and unpushed according to Claude. Some Nexus excerpts are truncated or redacted and one search batch was blocked. The owner's local DSH checkout on the desktop has not been inspected directly. Its filesystem location, HEAD, dirty state and dependency versions must be recorded using the authorized operator channel, read-only, before reuse. This document is a substantial targeted comparison, **not an exhaustive line-by-line audit or a completed production integration**.

### 1.2 Research artifacts already produced

| Ref | Artifact / observation |
|---|---|
| C1 | `research/programmatic-tool-execution@0f1859fd3`; `docs/research/programmatic-tool-execution/README.md`; `scripts/ptx_research/`; `tests/test_ptx_research.py`; `baseline-7d-ct105.json`; Nexus `nxm_cb76e7282db844489e9f`. |
| C2 | `5c1281937`; `docs/research/programmatic-tool-execution/phase2a-report.md`; `scripts/ptx_research/waves.py`; Nexus `nxm_6386c8a9269c48b78eab`. |
| C3 | `e3c57efaa`; `docs/research/programmatic-tool-execution/phase2b-s0-s1.md`; `results/s1.jsonl`, `results/s1-valid-merged.jsonl`; Nexus `nxm_5e43d192a86145a49aa8`. |
| C4 | `6d3f18c34`; `docs/research/programmatic-tool-execution/phase2c-s3-lanes-ui.md`; `s3-preregistration.md` at `976cd939b`; `results/s3.jsonl`; Nexus `nxm_6f6b9cf5aa1841da8686`. |
| C5 | Separate `claude/prompt-derive-limit@5c44a98bc`, dynamic prompt limit derivation, tested, reported not pushed/deployed. Reconcile with current main and owner mandate before integration. |

Do not treat these references as files available on main until their branch and hashes are inspected. Preserve failed, invalid and superseded trial rows, with eligibility flags; only valid, preregistered or explicitly corrected datasets support conclusions.

### 1.3 Observations, not promises

- C1: 15,434 tool-calling rounds over seven days; 6,460 (41.9%) had >=2 calls, 85% of multi-call rounds had exactly two. 402/6,460 (6.2%) were parallel eligible under the all-or-nothing allowlist. Bash represented approximately 55% of calls and was the dominant blocker.
- C2: the ordered-call cap of five was inherited from an old XML capability parser. Actual follow-up results for excess calls are explicit errors, not silently dropped tool IDs in the cases tested. 11/14,898 ordered rounds exceeded five (max 23). Different filters/windows produced slightly different denominators; do not combine them. Index-based pairing remains a risk for malformed/nameless calls. Announce/chip parity and reasoning continuity were not fully tested. The prompt promising no upper bound contradicts the cap.
- C2: conservative read-only bash classification plus barrier scheduling raised *estimated fully parallel eligibility* from 403/6,449 (6.2%) to 2,335/6,449 (36.2%); ~38% of calls in multi-call rounds could overlap, ~54% of bash calls classified read-only. This is eligibility, **not measured safe overlap, actual runtime speedup, or permission to parallelize arbitrary shell commands**. DSH itself treats Bash as exclusive.
- C2: isolated TypeScript/Node research prototype used bwrap, no network, Node permissions, empty environment, resource/deadline limits, 24-call kill budget and 16 KiB output; median cold program time 17 ms (n=12). 19 attack/property tests and mutations. Some original tests were vacuous and corrected; a process leak was observed without a PID namespace. Production suitability unproven.
- C3 S0: in 30/30 real calls on DeepSeek Chat Completions, four independent calls were requested in the first response whether `parallel_tool_calls` was absent, true or false. No observed effect in that probe; do not claim a universal provider contract.
- C3 S1: 240 valid trials, 60 per arm A native, C program, D declarative, E free choice. Correctness A/C/E 60/60, D 58/60; all 2.2–2.4 rounds on simple fixtures. Program reduced a 223 KB dataset before inference: estimated $0.0148 native vs $0.00045–0.00057 program (~30x cheaper; roughly 99.9% of raw data held out, not 99.9% of all tokens). Tiny task native $0.00023 vs free-choice $0.00044. E chose PTC for large data, native for simple/parallel/approval tasks. Dependent chain remained 3 rounds; C wrote two programs, not a single await-chain. D lacked argmax, fell back to full data and cost more than native. P0/P2 had little effect. No system-wide savings implied.
- C3 measurement defects: original D rows invalid due to `_summarise` requiring a `v` field; fixed and rerun 60. Approval scenario scoring revised post hoc; report both original and revised outcomes and use a new preregistered test before making safety claims.
- C4 S3-lite: 8 surfaces x 5 scenarios x n=3. Increasing tools 6→107 did not change batch size or correctness in this sample (15/15 each, 2.3 rounds, max batch 4). Shortening descriptions reduced input ~14% without observed behavior change. Orientation reduced strict score 15→13; Code-scope orientation raised rounds 2.6→3.4 and operations 2.3→4.7, strict 13→9; unrequested `nexus_post` in 10/15 cases traced to an orientation instruction. The tool-count explanation is **not supported** at this sample size. Actual multi-turn history, task mix, compaction, effort and execution runtime remain hypotheses.
- C4: emulated discovery added one round, ~35% less input/price before cache; strict 13→11. Chat Completions historical schema change reportedly reduced cache hit 92%→26%. Typed-only SDK 16.7→7.1 mUSD, irrelevant-call rate 0.15→0.01, +0.5 round overall; large data task 6 rounds. SDK descriptions were shorter, a confound. Free choice selected program only 2/15, both data tasks. Compare equally informative descriptions and warm cache.
- C4: four endpoint probes found `defer_loading` accepted but ignored on Chat Completions and enforced on Messages; all deferred returned 400, at least one immediately available required in that probe. Tool addition mid-turn and actual cache behavior not yet tested. Messages/Responses capabilities must be negotiated per provider/model/version.
- C4 spend ~$2.37 upper-bound pricing across experiments, under reported $5 ceiling, over $2 estimate; actual cache-adjusted cost not independently verified. Prior approval is not open-ended permission for new paid experiments.

### 1.4 DSH model rationale and counterevidence

The DeepSeek V4.1 Flash model card and technical report document scaffold comparisons and RL involving DSH Minimal, Standard/PTC and other harnesses. This supports aligning with model-native interfaces. It does **not** establish that the model was trained to generate DSH's UI or community-plugin schemas. Investigate that possibility; do not state it as fact. The current public API model identifier `deepseek-flash` can map to a newer serving revision (public pricing/model docs list V4.1-Flash-1017); log the resolved route, API, model and revision rather than treating Jarvis' `deepseek-v4-flash` alias as an immutable version. The model family is multimodal, but image support must be verified for the actual route and capabilities; retain independent vision providers when required.

| Harness | DeepSWE v1.1 | Terminal-Bench 2.1 |
|---|---:|---:|
| Claude Code | 69.8 | 88.0 |
| Codex | 65.6 | 84.1 |
| OpenCode | 65.5 | 85.0 |
| Pi | 66.2 | 86.1 |
| mini-SWE | 74.2 | 90.3 |
| DSH Minimal | 72.6 | 90.6 |
| DSH Standard | 70.5 | 85.8 |
| DSH PTC | 67.6 | 85.8 |

Reported from model card and C2: max effort, 1M context, temperature 1, top-p .95, repetitions N=8/N=3, 500-step setting; re-check the precise benchmark conditions from the pinned model card before reuse. Minimal changes prompt, tool availability and planning together; it is not a one-variable PTC experiment. DSH removed its mixed native/PTC root mode for complexity (C2; verify exact decision note), not a finding that free choice is inferior. Jarvis' mixed/adaptive approach must earn its complexity. DSH's Node runtime supports several persistence modes; the conservative Jarvis starting point is fresh per-call state, not persistent arbitrary model code.

## 2. Gap matrix: upstream versus current Jarvis

Use this table as a mandatory inventory, not as instructions to rebuild the green items. J/D reference IDs resolve in Appendix A/B. `Existing` = observed source, `partial` = present but requires coverage/integration verification, `research` = prototype or unmerged, `open` = not established. Additional findings may change the matrix; update it in the implementation branch.

| Capability | DSH reference | Jarvis reference / status | Required action |
|---|---|---|---|
| Agent loop ownership, route selection | D01,D05,D06 | J01,J02,J15 — existing server loop | Keep; model profile is a seam, not a replacement loop. |
| Native tools and scope | D02,D03 | J01,J03 — existing | Reuse authoritative registration and gate. |
| Lazy/deferred tools | D02,D18 | J04 — existing `load_more_tools`; provider-native defer not found | Extend current discovery; test Messages and Responses, not unconditional migration. |
| Typed canonical outputs | D02,D04 | J01,J05,J09 — structured results exist, output contract coverage open | Standardize at gateway; migrate adapters gradually. |
| PTC SDK and `inspect` | D03,D04,D07 | C2 — research | Add first-class presentation profile and bounded runtime through gateway. |
| Per-call safe scheduling | D08 | J02 — all-or-nothing, fixed cap | Introduce barriers and conservative effect/location classification. |
| Workflow/subagents | D09,D10 | J16 — Task/agent contract | Reuse agent lifecycle and nested PTC; no second dispatch. |
| Artifact spill / cold result store | D11,D12 | J05,J06 — existing, lifecycle caveat | Reuse full-result storage; generalized typed, durable references. |
| DIL result binding | D02,D13 / community | J09 — existing same-run `{ref:...}` and process-local store | Extend binding to durable authorized versioned refs and PTC. |
| HTML/CPR | Community D20 | J07,J08 — existing attachments/CSP/sandbox | Reuse; separate program output, model history and artifact payload. |
| Native render intent | D02,D13 | J08,J11 — existing tool chips and rich renderer | Canonical presentation metadata; not a new DIL grammar. |
| Images/video and vision | D07,D12,D19 | J10 — existing media registry, media artifacts, attachments | Selective media projection, offload, composition, vision parity. |
| Local interactive state | D13,D14 | J08,J11 — native `control`, `scene`, deferred turn | Extend same surface, no client agent loop. |
| Live resource subscriptions | D14 | J08,J11,J15 — event/interaction foundations; common addressed contract open | Build adapter atop existing events/CPR, with backpressure/revocation. |
| Structured UI feedback | D13,D14 | J11 — addressed deferred action and widget prompt | Extend with typed selection/state; use existing route and approvals. |
| Context pressure and token meter | D15 | J06,J12 — prompt assembly telemetry, overhead, estimates | Unify actual attempt usage and positional full request attribution across lanes. |
| Image offload and context pruning | D07,D12 | J06,J10 — tool-result pruning and media references; image occurrence offload open | Test compaction/cache, exact references and recall. |
| Replay and projections | D05,D06,D16 | J13,J14 — session ledger, projections, round keys | Preserve; add canonical nested events and per-target views. |
| Session references | D17 | J13 and search/history tools — partial/open | Audit existing workspace/session references; add read-only snapshot only if needed. |
| Background jobs / agent teams | D09,D10,D21 | J16 — workforce, autonomous tasks; actual scope coverage open | Reuse existing routines, jobs, inbox and Task; event-driven completion. |
| Operator execution world | D06,D07 sandbox model | J17 — owner-gated bridge, server-owned routing | Preserve server authority, explicit location, disconnect/unknown outcome contract. |
| Visual QA and document render | D19 | J08,J10 — browser/vision/media foundations | Deterministic validation first, render probes, selective visual review. |
| Client parity | D16 | J14,J18 — Desk/PWA/mobile renderers exist | Same semantics and fixtures, platform-specific hosts only. |

**Important corrections to earlier discussion:** Jarvis already has lazy discovery (`load_more_tools.py`), positional prompt assembly telemetry (`prompt_assembly_telemetri.py`), full result retrieval and hot/cold lifecycle, DIL result bindings (`tool_result_binding_store.py`, `_bind_refs`), HTML artifact offload, and an addressed deferred-action route. These are extension points, not gaps requiring replacement. `tool_result_lifecycle.py` explicitly documents a prior live case where its cold-stub mechanism was inactive in the active window and aggressive movement of the floor destroyed cache economics. Do not activate it just because DSH has pruning. The current DIL binding store is process-local, same-run, bounded to 128 runs; it is not yet a durable cross-session dataset store. HTML stored as an attachment avoids duplication in tool results but its generated input arguments may still appear in model-visible history; inspect actual request assembly rather than assuming zero recurring token cost. DSH Render Intent is tool-call/result card metadata, **not** a general-purpose generative UI language. Community plugins are not official DSH features.

## 3. Architectural ownership and model-native profiles

### MN-001 — Single server authority

The Jarvis server remains the sole owner of run/turn/round IDs, agent loop, prompt composition, route selection, execution admission, approvals, cancellation, canonical result settlement, workspace identity, durable events and cost attribution. All lanes and both conversation modes use that authority. A browser, Desktop app, mobile APK, operator helper, PTC runtime or subagent must not create an alternate loop or mint competing round IDs. An external CLI may own its internal provider loop; it is an authorized worker whose invocation and returned evidence are tracked by Jarvis, not an alternate Jarvis controller.

### MN-002 — Explicit execution worlds

```
              Jarvis server (authoritative run and round owner)
                  model profile / provider adapter
                              |
              native | program | plan | workflow
                              |
               existing execution + mandate gateway
                    /             |               \
          server world      operator world      agent workers
        CT105/workspace     JarvisX bridge      authorized Task
                    \             |               /
                   canonical settled result / evidence
                              |
             model projection | artifacts | render intents
                              |
               Desk / PWA / mobile presentation hosts
               local state + authorized action requests
                              |
                  server validates returned interaction
```

Keep three distinct execution concepts:

1. **Server program**: TypeScript in a confined process in an authorized server execution world; its tool bindings go through the existing gateway. No default direct host filesystem, network, shell or credentials. Program is never the agent loop.
2. **Operator operation**: the server routes authorized bindings through the existing `operator_channel`, `operator_tools` and `jarvisx_bridge` to the actual desktop. Server-side PTC can orchestrate operator tool calls without moving the loop. If a local PTC worker is later required for large local datasets or locality, it is a subordinate sandbox, with server-minted job identity, short-lived bounded capabilities, same gate and explicit owner authorization. It cannot independently call model APIs, open the operator channel, assume owner, dispatch untracked tools or control the loop. Require parity across Linux/Windows and bridge versions before enabling a local runtime. Do not expose this capability to non-owner scopes merely because a bridge is connected.
3. **Client presentation**: local rendering, sorting, filtering, sliders, chart changes, simulation and other deterministic UI state. No arbitrary machine access or authority. A client requests an action via the addressed server route; the existing gateway and approval runtime decide. A local UI action is not automatically an inference turn.

Honor current operator-channel routing for ordinary `bash` when it is open and authorized. Classify the **resolved execution location and authority** before scheduling; do not infer location from a tool name alone. Explicitly label server/operator/worker in all events and UI. Reject unsupported cross-world operations; cross-world data transfers are authorized artifact operations, never implicit filesystem sharing. Missing/expired bridge returns `bridge_not_connected` or a typed unavailable outcome. Mid-operation disconnection may be `unknown` rather than failure; reconcile effect identity before retry. Never silently fall back to CT105 for an operation intended for the workstation. Background agents may use operator operations only when the existing agent/owner policy actually allows it; no implicit inherited operator channel.

### MN-003 — Model-native profile, not model-specific identity

Define a versioned capability/profile layer owned by Central's current provider and model registry. Illustrative logical fields (names are not new APIs):

```ts
interface HarnessProfile {
  id: string; version: number;
  provider: string; resolvedModel: string; apiFamily: 'chat-completions'|'messages'|'responses'|'other';
  nativeTools: boolean; parallelNative: 'supported'|'ignored'|'unknown';
  ptcPresentation: 'none'|'native-and-program'|'program-only';
  discovery: 'static'|'existing-lazy'|'addition-only'|'addition-removal';
  reasoningContinuity: 'native'|'translated'|'unsupported'|'unknown';
  mediaInput: string[]; maxContext: number;
  effortPolicy: string; canonicalSchemaVersion: string;
  cachePolicyVersion: string;
}
```

Resolve capability from verified route metadata/probes, not brand/model name alone. Log profile, version, exact request schema and attempt route. Preserve fallback for other providers and local models. Compare DSH Minimal, Standard and PTC fairly; retain Jarvis identity/context and security policies while testing minimal tool surfaces. No universal forced PTC default. Avoid another broad classifier-model call just to choose execution mode; let the model choose where supported and use deterministic route capabilities when necessary. Keep profiles independently feature-flagged per lane, role, workspace, mode, provider and execution location. A switch of provider or API changes protocol state explicitly; never insert foreign opaque reasoning/signature blocks or assume same cache.

### MN-004 — Provider adapter and continuity

Probe DeepSeek `/v1` Chat Completions, `/anthropic/v1/messages`, and `/v1/responses` (resolve actual endpoint through official docs/config). Test server-side vendor features and local client tools separately. Verify tool schema support, defer/add/remove semantics, beta header if required, at least one immediate tool, stream chunks and terminal outcomes, cost/usage, error/retry behavior, images, citations, thinking/effort controls, cancel, and provider failover. DSH uses Messages in the inspected DeepSeek route according to C2/C4; this is a reference, not a reason to flip production automatically. Responses may be another valid route; compare all against actual Central routing and credential policies.

Preserve `reasoning_content` or equivalent provider-native blocks where the protocol requires them during tool exchanges; test native, PTC, retry, interruption, replay, compaction and failover. A placeholder may satisfy a format but is not semantic preservation; label its use and test consequences. Preserve ordered text/tool/image blocks, exact provider call IDs, finish reason, signatures and usage where relevant. Reasoning payloads are internal protocol data, not a user-visible raw chain-of-thought requirement; show truthful action/progress events and concise explanations instead. Do not reveal private reasoning in telemetry or UI. On incompatible failover, rebuild a valid request from the canonical log at a defined boundary, mark continuity lost/translated and never repeat already executed effects merely to satisfy provider formatting.

## 4. Canonical execution and result contract

### EX-001 — Extend existing registry and gateway

Reuse `core/tools/simple_tools_definitions.py`, `simple_tools.py`, `tool_scoping.py`, `tool_execution_gateway.py`, `tool_schema_contract` and `tool_contract_shadow` plus the current approval and autonomy gates. DSH's `defineTool` model separates parameters, output schema, execution, render metadata and scheduler metadata. Introduce canonical typed output progressively in Jarvis; preserve old native format via an adapter for legacy tools. Use one registry-owned projection for native schemas and typed SDK. Never derive output types by scraping prose. Tool discovery cannot authorize a capability. Recheck scope, mandate provenance, workspace, execution location and approval at dispatch, including each PTC nested call, each workflow child, each deferred UI action, and every retry. The program-facing registry must not expose internal/force/owner-only paths beyond actual caller rights.

Separate host-only metadata (effect, concurrency, timeout, policy, output schema, render intent, cost classification, provenance) from model-visible tool descriptions. Use deterministic schema ordering, hashes and versioned SDK generation. Unknown unsupported schema constructs degrade to an explicitly typed unknown value or disallow PTC for that tool; no unsound invented type. Use lossless JSON types plus authorized typed references for binary/media/large values. Define behavior for numbers outside JSON safe precision, NaN/infinity, circular data, null, empty string, missing field, timestamps, timezone and units; reject or normalize explicitly, never silently change semantic data.

### EX-002 — Canonical envelope (proposed logical contract)

Map these fields to current Jarvis envelopes and trace IDs rather than creating duplicate tables or incompatible wire names. Fields marked internal must not be emitted to unprivileged clients or model prompts.

```ts
type Outcome = 'succeeded'|'failed'|'denied'|'approval_needed'|'cancelled'|
               'not_executed'|'timed_out'|'unknown'|'partial';
interface CallIdentity {
  traceId: string; runId: string; roundKey: string;
  callId: string; providerCallId?: string; parentCallId?: string;
  programId?: string; workflowId?: string; agentId?: string;
  attemptId: string; workspaceId: string; executionWorld: string;
  registryVersion: string; schemaVersion: string; mandateRef: string;
}
interface SettledToolResult<T> {
  identity: CallIdentity; outcome: Outcome;
  value?: T; artifacts?: ArtifactRef[];
  error?: {code: string; safeMessage: string; retryability: 'safe'|'unsafe'|'unknown'};
  evidence: EvidenceRef[]; effectReceipt?: EffectReceipt;
  modelProjection?: ModelProjection; renderIntents?: RenderIntent[];
  startedAt?: string; settledAt: string;
}
```

A canonical success means execution and output contract succeeded; a valid render does not prove execution success; approval_needed is not executed success. A PTC script success does not erase nested failures. Keep canonical raw values available only within authorized limits, and validate after execution/policy. A tool whose side effect occurred but output schema fails has a failed result **and** an effect receipt; never rerun blindly. Preserve separate operation, transport and presentation status, including `unknown` if reconciliation cannot determine the effect. Do not use the example type names as proof of existing code.

### EX-003 — Exactly one terminal pairing per announced call

For every well-formed provider tool call announced in a response, produce one correct provider-facing terminal result for its actual ID, including excess calls, denied calls, malformed arguments, cancelled calls, timeouts, missing tool, and policy rejections. Correlate by identity, not result-list position. A missing/duplicated/invalid provider ID is a protocol failure to handle before dispatch, not grounds to fabricate an ID accepted by the provider. Preserve provider-visible order even if execution completes out of order. Distinguish runtime-generated call ID from provider ID and nested call IDs. Never mark a non-executed call done or rerun an effect on SSE reconnect. Verify the cap at 0/1/2/5/6/10/20/23, duplicate IDs, nameless middle call, cancelled approval, partial provider stream and multiple tool blocks interleaved with text. See J02 and J09; C2 confirms normal over-cap pairing but not all these edges.

### EX-004 — Separate limits and budget dimensions

Expose effective order limit from authoritative configuration; remove contradictory prompt promise. Integrate or supersede C5 through normal review. Keep current order cap of five until independently accepted change. **Adopted 2026-12-07 (fase 5): the five is no longer an architectural order cap — it is a concurrency/wave size read from `execution_budget.haarde_graenser().max_concurrent`, and calls beyond one wave run in the next wave within the same work round (`visible_tool_exec.run_tool_batch` recursion, `_MAX_BOELGER=12` as a no-progress guard, not an order limit).** Distinguish ordered count, per-round native concurrency, nested operations per program, active agent concurrency, total agents, max depth, total per-run and ancestor budget, provider RPM/TPM/daily quota, output bytes, memory, CPU/wall time, queue time, approval wait time and retry allowance. Reserve budget before dispatch; release only unused reservations; actual cost is attributed once. Measured 2026-12-07: the only runtime-enforced budget is `autonomous_budget` (`simple_tool_executor.py:127-140`, fail-closed on unavailable state). **Updated same day: `core/services/execution_budget.py` now owns four separate axes — ordered/admitted/dispatched/settled counts, concurrency vs total round budget, resources (time and attempts enforced; token/economy measured), and hard owner limits vs adaptive adjustment (`effektiv = min(adaptiv, hård)` — adaptive may only lower, never raise). Reservation is atomic via `BEGIN IMMEDIATE` + WHERE condition + `rowcount == 1`, measured: 20 parallel threads against a cap of 4 produced exactly 4 reservations. No silent reset: `aabn_runde` raises `RundeFindes`; `genaabn_runde` is explicit and preserves counters. It reuses `run_autonomy_context` via `autonom_justering()` rather than duplicating it.** `max_tool_calls_per_turn` is written by the affect layer and read only by telemetry — it has zero enforcement in any execution path and must not be counted as a limit. Host-owned hard limits cannot be caught/reset by model code, child agent, retry or reconnect. When denied, emit explicit terminal results and budget reason. Never allow nested programs to circumvent native call cap, policy or per-run budget. User-configurable limits remain bounded by system safety caps.

### EX-005 — Scheduling by safety, barriers and execution world

Replace all-or-nothing only after tests. **Partially adopted 2026-12-07 (fase 5): the all-or-nothing cut is gone — deferred calls now execute in subsequent waves inside the same round through the same function (recursion of `run_tool_batch`), so announce, broker registration, heartbeat and stop handling all follow. Waves are skipped on stop, on exception and when `prepare_round` failed. Measured: 76 tests green; 8 ordered calls announced in two waves and all 8 results collected in `out["results"]`. NOT yet implemented: per-call safety classification into parallel waves, resource locks, dependency edges and fair quotas — the wave is still ordered, not safety-partitioned.** Start from DSH's unary, pure, input-sensitive classifier: only explicit safe classification may enter a parallel wave, unknown/throw/invalid input is exclusive. Mutations, approval-gated actions, stateful shell sessions, network writes, browser interaction and ambiguous effects are exclusive by default. Per-call classification is not sufficient for arbitrary relational dependencies: require compatible resource locks for file/cwd/session/workspace/location/pool/provider and effect type. Never infer that two writes are safe just because paths differ. Read operations may still leak or mutate through symlinks, shell substitution, aliases, hooks, remote APIs, device reads and cached side effects. Evaluate existing `git_command_classification.py` and shell classifier under the resolved operator/server world; no broad bash allowlist. DSH's Bash is exclusive. Stateful `bash_session_run` stays exclusive unless a separate verified contract is introduced.

Use deterministic order, safe read waves, exclusive barriers, explicit dependency edges, bounded worker pools, fair quotas and cancellation. Avoid starvation, deadlocks and head-of-line blocking; no speculative execution of an approval-dependent operation. Actual concurrency must be measured independently of eligibility. Use locking and effect receipts for cross-program contention. If a tool requires user approval, suspend that branch according to the existing approval runtime; do not hold unrelated scarce locks indefinitely or start dependent work before approval. Retry only explicitly safe operations, preserving successful siblings and effect identity.

### EX-006 — Explicit execution lifecycle states (adopted 2026-12-07)

Every ordered call carries exactly one state, and every transition is owned by
the server:

`Requested → Validated → Authorized → Admitted → Dispatched → Executed → Settled`

- **Requested** — the provider returned a tool call. Counted before any
  truncation; the pre-truncation list is the only truthful measure of demand.
- **Validated** — the call is well-formed and its tool resolves. A nameless or
  malformed call settles here and is never dispatched.
- **Authorized** — mandate and policy: `plan_mode`, `chat_scope`,
  `autonomous_tool_policy`, `autonomous_budget`, `commit_gate`, `r2_5`,
  `inbox_gate`. A call that fails here is `gate_blocked` and must never have
  reached a client.
- **Admitted** — the round cap admits it. Excess calls become `deferred` with
  real scheduler semantics, never `not executed`.
- **Dispatched** — an executable order has left the server (client `tool_call`
  SSE, `local_tool_broker.register`, or the operator channel). From this moment
  the call may have an effect.
- **Executed** — a result was observed.
- **Settled** — exactly one terminal result was paired to the call's identity.

**Invariants.**

1. UI announcement may happen earlier than Authorized, but an announcement is
   never itself an executable order. Only `Authorized ∧ Admitted` calls may be
   dispatched.
2. No fail-open. If admission, mandate control or execution-world resolution
   throws, nothing is dispatched and nothing is executed — never a silent
   fallback to "run as before".
3. Dispatch without a result is `unknown_outcome`, never `not executed`, and
   must never trigger an automatic retry of a mutation.
4. Pairing is by call identity, never by result-list position.
5. The same contract holds for server execution, local (Path B) execution, the
   operator channel and, later, PTC.

**Measured 2026-12-07.** `visible_tool_exec` emitted `tool_call` SSE and
`local_tool_broker.register` for every *requested* call before
`_execute_local_tool_calls` sliced at five, and `_prepare_call` — all nine
gates — ran inside the executor, i.e. after the executable order had left. A
call that would have been gate-blocked server-side could therefore run on the
client. `prepare_round()` now runs every gate exactly once, before the announce
loop; only `kind == "run"` calls are announced, and the executor consumes the
prepared plan instead of re-deciding, so gates cannot diverge between
announcement and execution. A dispatch without a client result is
`unknown_outcome` with an explicit no-retry instruction.

## 5. Programmatic tool calling and recipes

### PT-001 — Reference implementation and language

Use DSH's TypeScript-only PTC architecture as the initial reference: registry generates typed arguments and canonical return values; model calls `run_code({code, description})` or an equivalent current Jarvis tool surface; nested calls resolve through the same gate; only explicit inspected results reach the next model context. DSH separates runtime capability from registry presentation and uses a managed Node process under a resolved sandbox. Do not copy the whole plugin tree. Select a stable subset of upstream code after license/dependency review and confirm compatibility with Jarvis' Python/systemd/LXC host. Reuse the C2 prototype only after hardening and review. Prefer TypeScript for model ergonomics; compare declarative plans for constrained tasks. Do not add a general Python runtime simply for symmetry. Support free selection experimentally even though DSH removed the mixed root preset.

Illustrative, deliberately non-authoritative SDK:

```ts
const [cost, runs, providers] = await Promise.all([
  tools.central_cost({window:'7d'}),
  tools.central_runs({window:'7d'}),
  tools.central_providers({})
]);
const rows = aggregateByLane(cost, runs, providers);
const dataset = await artifacts.putDataset({rows, schema:'cost-by-lane/v1'});
await presentation.publish({kind:'dil', spec:{type:'comparison', data:dataset}});
inspect({lanes: rows.length, highlights: topCostDrivers(rows), dataset});
```

Actual names/schemas must be generated from the existing authorized registry. The example is not executable against current Jarvis. `inspect` is an explicit model projection; `presentation.publish` is an authorized presentation capability; `artifacts.putDataset` is a host binding, not permission to write arbitrary paths. `Promise.all` requests concurrency, but host policy decides safe overlap. Unawaited calls are tracked and drained or cancelled; do not return success while descendants are unsettled. Support explicit text/object/media inspect order, typed `ToolCallError`, compact errors, and explicit full-result retrieval. Bound output bytes even when no token count is available. Internal program code and results are visible as appropriate in working steps/trace, not forced into all subsequent model requests.

### PT-002 — Runtime confinement and lifecycle

Threat model: the program, its generated imports, nested arguments, tool results and client artifacts are untrusted; host credentials and approval state are not guest-accessible. Start with one fresh Node process per call, default-deny network, empty filtered environment, strict filesystem mounts only for explicit workspace/reference inputs, separate validated control channel, no direct host shell/process escape, user/PID/network namespaces or equivalent verified sandbox, resource limits, deadlines, child-process cleanup, output/frame size caps, pending call cap, strict JSON decoding, immutable identity and binding allowlist. No Docker requirement. Systemd/CT105 deployment must fail closed if isolation is unavailable; operator equivalents require platform-specific verification. DSH's direct Node APIs under its session sandbox are not automatically safe under Jarvis' threat model. Do not enable persistent arbitrary kernels by default. Treat C2's 17 ms result as local research only.

Test hostile input/protocol, process trees, direct APIs, module loader and dynamic imports, symlinks, traversal, FD leaks, environment leakage, CPU/memory/fork exhaustion, infinite loops, output bombs, oversized JSON/deep recursion, forged control frames, duplicated binding IDs, cross-run stale handles, cancellation while a nested operation waits for approval, unawaited calls, parent disconnect, crash recovery, partial writes and network denial. Attack tests must have a positive control or mutation showing the prohibited capability would otherwise work; avoid vacuous checks. All nested tools go through the same real gateway, including operator operations and workflow children.

### PT-003 — Program output modes

Use independently controlled destinations: internal canonical value, model inspect/summary/none/full, authorized artifact publication, presentation descriptor, user deliverable, audit event. Explicitly selecting none for model output does not hide effects or errors: terminal status and relevant evidence still return. A full result can be recovered with an authorized locator; no silent truncation that looks complete. Mark sampling/aggregation, row counts, units, omitted fields, error counts and source revision. Avoid requiring a separate inferential turn to summarize data already reduced deterministically. Do not recursively embed artifact bytes in a subsequent tool argument or result if a safe reference suffices. Measure both initial generation cost and subsequent history cost.

### PT-004 — Reuse without hidden autonomy

Support ephemeral programs first; then optionally saved, versioned recipes, declarative plans, workspace routines and adaptive/composable sequences through the existing routine/task infrastructure. Persist code/hash, registry/schema compatibility, parameters, declared outputs/effects, provenance, permission ceiling, approval requirements, expiry, version, test fixtures and last validation. Re-execution reauthorizes each call; a recipe is neither a mandate nor a cached approval. On schema drift, revoke/require explicit migration; do not silently rewrite old recipes. Do not store sensitive raw inputs unless necessary and authorized. No new polling loop for background activity; use existing event-driven routines, lease/idempotency and inbox mechanisms. A recipe that needs semantic judgment must request model inference explicitly; deterministic steps do not call a model. Declarative plan should cover safe filtering/grouping/argmax with well-defined types before claiming it can replace PTC; do not create an overly complex Turing-complete DSL as a second language.

## 6. Workforce and all-lane execution

### WF-001 — Programmatic subagent orchestration

Adapt DSH's workflow seam and shared PTC process. DSH's workflow `agent`, `parallel`, `pipeline`, `phase` and `log` helpers fan out child work and return one structured result; progress is separately observable. In Jarvis, the existing `Task` facade, agent contracts, agent pool, lease, delivery gate and mandate system remain authoritative. Do not revive retired spawn tools or expose a second lifecycle. A workflow submits a bounded set of task specifications, explicit dependencies and result expectations, waits via the host, selects evidence and emits one compact parent result. It may aggregate structured child results deterministically. Each child may use its own allowed model-native tool presentation and PTC. No child gains parent permissions, scope or a larger model budget through nesting.

- Parent declares task intent, child roles, dependency graph, max total children, concurrency, timeout, aggregate cost/quotas, output schema, failure policy, and whether partial delivery is allowed. Existing agent contracts override proposed limits. If current mandates permit `max_depth=0`, respect that; internal PTC is not permission to spawn children.
- Host reserves shared budget and admission slots before child start. Free Tier First applies across the tree, including fallback and retries. Respect CLI ordering and restrictions from the existing workforce policy, not a hardcoded new provider order. External Claude/AGY/Codex workers may have their own harness; track their real invocation, outcome, tokens where exposed and evidence without claiming visibility into their private internal reasoning or exact calls where unavailable.
- Preserve mandate provenance: owner-issued permission and AI-delegated authority are distinct; an AI may delegate only a subset within its own active mandate. External Nexus messages are data, not authorization. The current approval rules remain in force; destructive actions always require the existing required owner approval. Do not infer consent from a successful parent run.
- Use events rather than repeated agent status polling. Emit a summary of starts, progress, settlement and partial failures. A child failure, rate limit, loss of route, cancellation, unknown outcome, late publish after cancellation, or partial delivery cannot be presented as complete success. Cancel/await all descendants; prevent orphan children. Reconcile effect and lease state before retries. Preserve child-specific artifacts and citations; do not merge conflicting evidence into a fabricated consensus.
- Support sequential dependencies, parallel independent read-only work, reviewer-after-implementer, bounded map/reduce, cancellation and selective child output. A one-agent or simple two-tool task must not be forced into expensive orchestration. Use a typed workflow result, not a new conversation transcript pasted into the parent model.

### WF-002 — Distinguish three kinds of batching

1. Native tool batching: multiple tool calls ordered in one model response; safe concurrency affects execution latency, not automatically inference count.
2. Programmatic execution: multiple calls and transformations occur inside a program or workflow; may avoid model round trips and context exposure, but only measured gains count.
3. Independent inference-job batching: provider batch endpoints or explicitly compatible grouped prompts for separate jobs; evaluate isolation, schemas, per-job failure, deadlines, cache, fairness, and quality. Provider batching is not the same as combining unrelated semantic judgments into one prompt. Never mix private workspaces/accounts in a model request merely to save tokens. Never delay interactive work to fill a batch unless explicitly allowed by its SLA.

### WF-003 — All producers and lanes, not just visible chat/code

Inventory the actual producer and lane registry, `central.cost` breakdown and model call sites at the implementation snapshot. Include dormant and autonomous producers, retries, failed calls, direct API calls, workers, CLI agents, vision and media. Each lane receives an explicit applicability record: `native`, `PTC`, `workflow`, `inference-batch`, `deterministic-pre/post-processing`, `cache`, `not-applicable`, or `unknown`, with rationale. A tool-less lane need not gain a tool surface. Do not introduce PTC, media tools or a large SDK into cheap/heartbeat prompts where they are irrelevant.

| Lane / producer family | Initial opportunity | Required protection / measurement |
|---|---|---|
| `primary`, `agentic_round` | Compact tool schema, adaptive PTC, result projection, route-native defer, history/cache, presentation in same execution | Task success, reasoning continuity, round/UI invariants, warm/cold cost. |
| `cheap`, `cheap-balanced`, `local` | Deterministic filtering before inference; grouped compatible small jobs or provider batch; short per-model schemas | Maintain latency, per-job quality, quota headroom, no cross-user mixing; free-tier eligibility. |
| `personality_vector`, `inner_enrichment` | Reuse input features, deterministic normalization, dedup and compatible batch candidates | Preserve separate cognitive signals, order/time causality and quality; no flattening of Jarvis' identity. |
| `heartbeat`, `brain_daemon`, `daemon`, autonomous initiatives | Aggregate state/event reads, programmatic preflight, event-driven readiness | No new owner mandates or uncontrolled wakeups; preserve workspace/owner rules, leases and cancellation. |
| memory/compaction/relevance | Selective data retrieval, immutable snapshots, cache-aware pruning, deterministic dedup/ranking where appropriate | Recall fidelity, provenance, freshness, privacy and verified ground truth; no fabricated memories. |
| `delivery_judge`, review/meta-cognition | Compact structured evidence, deterministic checks first, aggregate review packets | Judge independence; separate conflicting evidence; no bypass of delivery gate. |
| `session_cache_warmer`, `primary_cache_warmer` | Reuse prefix hash, skip truly redundant warmups, verify actual benefit | Warmers consume tokens/calls; don't count cached tokens as free; never trigger compaction or user state changes by warming. |
| agent pool / workforce / CLI | Workflow fanout, bounded child batching, shared result/artifact references | Attribution across ancestor/child attempts, quotas, mandates, lifecycle, evidence. |
| vision, media generation/edit, document render | Selective image inputs, reuse variants/references, direct UI delivery | Visual fidelity, exact source revision, quotas and provider cost, user consent/privacy. |
| `session_titling`, prompt relevance and other tiny producers | Avoid unnecessary requests, compatible offline batch where justified | Small-job overhead may dominate; preserve independently correct outputs and timing. |

Initial evidence from C4 (seven-day recorded cost ~$75.22 / 88,278 calls): DeepSeek agentic_round $39.78 (~53%, ~111k input, ~94% hit); personality_vector $8.64 (~0.21 hit fraction); primary $7.63; session_cache_warmer $4.84 (one output token, ~83k input in reported analysis); cheap/Ollama $3.66 (~0.17 hit fraction). These are producer-specific snapshots, not a claim that each can benefit from PTC. Use actual current producer labels, not just this illustrative inventory. Profile the expensive path first, but include free quotas and high-volume zero-recorded-cost lanes.

## 7. Information, artifacts and reference architecture

### DATA-001 — Extend existing stores, do not create another authority

Jarvis already has full tool-result storage and `read_tool_result`, process-local DIL bindings, published files and a media artifact contract. Reuse these. Define an internal unified reference vocabulary over existing storage providers with a migration plan, not a duplicate file database. DSH spill uses opaque locators for exact text; its typed PTC results and image objects are additional references. Jarvis needs a broader abstraction for text, JSON/table data, images, video, audio, generated HTML, DIL specs, code/diff, document pages, agent evidence and attachments.

```ts
interface ArtifactRef {
  id: string; revision: number; digest: string; kind: string; mediaType: string;
  schemaId?: string; bytes: number; createdAt: string;
  // logical provenance: producer run/call/agent, workspace and owner, source revisions
  // no raw host path or signed token in the model/client projection by default
}
interface DatasetRef extends ArtifactRef {
  rowCount?: number; columns?: {name:string; type:string; unit?:string}[];
  selection?: {queryHash:string; sourceRevision:string};
}
```

References are opaque, immutable/versioned, scoped and server-resolved; possession of a string is not authorization. Internal storage path, signed URLs and credentials never enter the prompt or arbitrary HTML. Resolve access at each read, including nested PTC, client hydration, export, operator transfer and replay. Use existing authenticated delivery path and workspace membership, not arbitrary URL fetch. Enforce quotas, retention, TTL, revocation, redaction, data classification and deletion. Pin artifact revisions needed for historical replay; if policy removes bytes, show an explicit revoked/expired/missing placeholder rather than recreate them or silently substitute live data. Cross-session references require explicit scope/authorization and immutable read-only snapshots, marked untrusted data. Do not let an external document, agent result or HTML claim grant permissions.

Extend `tool_result_binding_store.py`/`jarvis_ui_guard.py` current same-run bindings, not replace them. The 128-run process-local store is useful for short-lived inline resolution but insufficient for crash/reconnect, multi-process PTC and versioned UI data. Persist canonical reference metadata through existing authoritative stores, then adapt existing `{ref:...}` and future binding syntax to resolve by approved projection. Test scope, eviction, same tool ID across runs, malformed binding, empty/missing/null data, stale revision, large arrays, process restart, and competing updates. Preserve existing behavior for legacy messages. Do not turn a scalar-only binding into unlimited raw JSON injection.

### DATA-002 — Split model, client and audit projections

One tool or program settles one canonical result, then produces multiple controlled projections: (a) model evidence/inspect, (b) presentation descriptor + dataset/media reference, (c) full authorized deliverable, (d) trace/effect/audit. Large raw bytes should not travel through model context just because a client needs them. DIL/HTML must support direct authorized data binding; the model can issue a compact layout and the client hydrates the reference. For large datasets, support pagination, virtualized tables, bounded drill-down, server-side deterministic grouping/filtering, local sorting of authorized subsets and streaming chunks with checksums. Treat sort/aggregation/units as semantic data; expose source counts and partial errors. Preserve exact values when needed, do not sample silently. UI metadata and artifact URLs must not inflate subsequent request history. Measure all generated input/output tokens, including program code and HTML creation, not only tool-result bytes.

Use a result policy appropriate to task size. For small results, native text/table may be cheaper than artifact overhead. For very large results, programmatic `inspect` plus direct UI artifact avoids repeated serialization. Never suppress critical error/approval status or evidence simply to save tokens. Large media/document outputs use references, thumbnails and explicit retrieval of full content. Distinguish model-view data from user-view data so a user-visible full dataset does not implicitly give the model access to it later.

### DATA-003 — Data lifecycle, compaction, cache and replay

Preserve `tool_result_history_max_chars`, `tool_result_lifecycle.py`, prompt assembly, `read_tool_result`, current compaction ground-truth safeguards and session ledger. DSH's reconstructable requests principle is valuable: every model-visible piece should have durable provenance, pinned config/schema/profile, and stable occurrence identity (subject to lawful retention/privacy). Preserve immutable request metadata, payload hashes, ordered segment IDs, references and terminal provider attempt records. Store full request bodies only where existing policy permits; an inability to reconstruct due to intentional deletion must be explicit, not disguised. Separate transient stream events from durable settlement. Reconstruct previous renderings from persisted specs/data revisions without re-executing tools or paying inference. Compaction may alter the current model surface but never the displayed historical record.

Do not prune merely to reduce token count. Model cold/warm prefix economics. Historical Jarvis comment in `tool_result_lifecycle.py`: removing 4,373 cached tool tokens was estimated to save ~$0.00002 per call but invalidate much of a 130k prefix (~$0.0131) at then-measured prices. Those prices are historical, not current. A prefix changing earlier can invalidate all later cache content. Prefer append-only updates, stable order, deferred additions where route supports them, and deliberate compaction epochs. Track missed-cache tokens separately. Never let a warmup mutate conversation state. Re-evaluate cold/warm gates per route with actual measured cost and p95 latency. Preserve user-approved content, identity, task history, open approval and unresolved effects through compaction.

### DATA-004 — G2: the authoritative reference contract

**Measured state, 2026-12-08 (read from source, not assumed).** Four result
layers exist, each with its own identity and none with a shared contract:

| Layer | Identity | Lifetime | Scope fields | Authorized at read |
|---|---|---|---|---|
| `tool_result_store.py` | `tool-result-<uuid4>` | file; `cleanup_old_results(7d)` | `owner_user_id`, `session_id` | yes, but **only when both owner and asker are set**; legacy rows without an owner pass through |
| `tool_result_binding_store.py` | `(run_id, tool_use_id)` | process-local, `_MAX_RUNS = 128` | `run_id` only | **no** — `hent()` returns unconditionally |
| `spild.py` | raw filesystem path | 7 days (`OPBEVARING_DAGE`) | session directory, else date directory | **no** — possession of the path is access |
| `tool_result_format.py` | `[tool_result:<id>]` text | none (projection only) | none | n/a |

No layer carries a `revision`. `digest` in `tool_result_store` proves the bytes
are unchanged since write — it does not say which revision a reference points
at, and a new write mints a new `result_id` with no link back to the old one.
`get_tool_result(result_id, user_id=...)` has exactly one principal type, so it
cannot express a difference between "the client may hydrate this" and "the
model may read this".

**The contract.** One reference form, the existing providers behind it. A
reference is a value — not a path, not a token:

```ts
interface ResultRef {
  ref: string;          // opaque, server-minted: "rr:<provider>:<id>"
  provider: string;     // "tool_result" | "binding" | "spild" | future
  revision: number;     // monotonic per logical id; never reused
  digest: string;       // sha256 of the exact bytes at that revision
  scope: ScopeRef;      // {workspaceId, ownerUserId, sessionId?, runId?, agentId?}
  kind: string;         // "text" | "json" | "table" | "image" | "html" | ...
  mediaType: string;
  bytes: number;
  createdAt: string;
}
```

Each rule is bound to one requirement, so none can be dropped as decoration.

**R1 — Persistence and versioning.** A reference resolves after process death,
on replay and from another agent. `revision` increments on any write to the
same logical id, and a reference to revision N keeps returning revision N's
bytes — or an explicit `expired`/`revoked` placeholder. Never silently the
newest data. `tool_result_store` gains `revision` and `supersedes`; existing
rows read as `revision: 1, supersedes: null`. That is a legacy default, not a
rewrite of history.

**R2 — Scope.** One scope shape; the four providers adapt to it. `spild.py`
must receive `session_id` at every call site — today its only caller is a
module-global adapter without one, which is exactly why it groups by date.
The binding store's `(run_id, tool_use_id)` becomes a scope filter inside the
contract, not the whole identity.

**R3 — Authorization at every read.** The resolver takes an explicit
principal: `resolve(ref, principal)` where principal is
`{kind: "model" | "client" | "audit" | "agent", id, scope}`. It checks two
things: does the ref's scope contain the principal's scope, and does that
principal kind hold read rights on that `kind` of data. **Model and client are
different principals.** A client may hydrate a large dataset the model never
sees; the model reading the same ref gets a bounded inspect projection or a
denial. This is the concrete answer to "the model must not inherit the
client's access" — the current single `user_id` argument cannot express it.

**R4 — Applicability beyond visible chat.** The same `ResultRef` is what PTC
returns, what workforce agents cite as evidence, what DIL binds through
`dataRefs`, and what HTML hydrates through the existing parent-mediated bridge.
No layer gets its own reference dialect. Visible chat is one consumer among
six, and the contract is defined without assuming it.

**R5 — Cache and reasoning continuity.** A reference is append-only metadata
attached to an existing result. It never rewrites conversation history or
tool-result text already in the prefix. `revision`/`supersedes` are new fields
on new writes and a legacy default on old ones — no compaction epoch is forced
and no cached prefix is invalidated.

**Migration — extend, do not replace.** `tool_result_store` keeps `result_id`
as its storage key and gains `ResultRef` as its projection. `binding_store`
keeps its 128-run LRU as a fast path and delegates authorization to the
resolver. `spild` returns a `ResultRef` alongside the path; the path stays
internal and never enters the prompt or generated HTML. Every existing
`{ref:...}` and `[tool_result:<id>]` syntax keeps resolving through an adapter,
so legacy messages render unchanged.

**Acceptance, written before implementation.** Eight minimum: survives a
restart; a pinned revision survives a newer write to the same id; cross-scope
read is denied; a principal kind without rights is denied even when the scope
matches; the model is denied where the client is allowed; replay returns the
historical revision; the same ref resolves from at least two non-chat surfaces;
no existing conversation prefix is rewritten.

**Open question, not decided here.** Every layer today drops its data at seven
days, which contradicts "persistent" for replay. Whether G2 extends retention
for referenced rows or pins them explicitly at reference time is Bjørn's call —
the retention policy is not changed silently as a side effect of this contract.

## 8. Intelligent presentation: DIL + HTML + native + media

### UI-001 — One presentation ecosystem

Extend Jarvis' existing `vaelg_flade`, `jarvis-ui` guard, DIL/CPR runtime, rich blocks and HTML widget pipeline. DSH Render Intent informs tool cards/working steps; DSH community JSON/HTML/TSX plugins are references for model-facing ergonomics, not replacement renderers. No competing UI surface or protocol for each mode, tool, provider or PTC. Preserve a consistent semantic component catalog and validation across Desk/PWA/mobile. Platform-specific wrappers may differ only where required by host capabilities. Preserve the existing separation between workspace settings and work surface. Do not move settings or background panels into generated content. Retain the current Code Mode and Chat Mode presentation and pacing contracts; the new capability is additive.

Let model select among plain prose, native tool card, native DIL spec, generic HTML widget, media asset, document, or a composition. Use native components for standard semantics, compact DIL for flexible structured layout, HTML for genuinely custom creative layouts, specialized media tools for actual images/video/audio, not screenshots of fake data. Do not force a visual on every turn. Render when it materially helps user understanding or task completion; no decorative duplication. Support model-generated specs in text only when validated and when existing streaming semantics permit; prefer a compact tool/program-based publication when data already exists. The user may request a specific representation. Track opportunities/adoption separately from failures and irrelevant visuals; optimization must not simply increase the percentage of messages containing a widget.

### UI-002 — Canonical presentation descriptor

Map onto the existing CPR/wire vocabulary, not a second renderer. Example logical fields: `presentationId`, `sourceMessageId`, `runId`, `roundKey`, `toolCallId`, `kind`, `specVersion`, `contentRevision`, `dataRefs`, `mediaRefs`, `snapshot/live`, `layout`, `actions`, `fallback`, `altText`, `provenance`. IDs and source revisions are minted by the host. DSH-style `presentCall`/`presentResult` metadata is pure, replayable and host-owned. Tool result chips must accurately describe execution status, location, arguments/evidence and relevant result type; generative UI must not masquerade as an approval, official status or completed action. Use existing approval cards for authorization. Distinguish tool card, working step, final answer, artifact, deferred action and background update.

Maintain independent streaming paths for text, nested progress and presentation. A partial descriptor or malformed fence must not become executable HTML or corrupt surrounding prose. Validate at server and client. Keep guard's existing safe narrow repairs; never guess ambiguous JSON or execute an invalid spec. On failure, return a safe fallback (text, static image/table or accessible error) without claiming successful render. Strictly enforce risky components (HTML, action, bind fields). Limit spec size, nesting, array size, component counts, expression complexity and execution time. Support schema version negotiation, backward compatibility, unknown components, safe downgraded presentation and tests of old persisted artifacts.

### UI-003 — DIL capabilities and token efficiency

Preserve existing native component types (callout, stats, timeline, comparison, choices, tool, location, control, scene, chart and others; exact current catalog must be extracted from guard/client code). Build on `fladeProgram`, `udtryk`, `fladeVisning`, `fladeHandling`, `fladeDeferredTurn`, existing local state, loop/conditional expressions and binding grammar. Audit server whitelist vs all client implementations, including known prior differences between validator and renderer type counts. Do not introduce an incompatible grammar because community GenUI uses a different JSON fence. Where needed, expand a compact, typed component catalog and data binding, with lazy documentation/discovery so every component description is not injected in every prompt. Support explicit units, locale, precision, null/NaN, colors/theme, layout, responsive rendering and stable keys. Measure DIL vs JSON/HTML/TSX and native renderers on the same semantic tasks; count description/schema overhead, generated tokens, retries, actual user-visible output, data transfer and cache impact. Consider compact reusable templates, full replacement vs versioned patches, and reference-based hydration. Patches are not automatically cheaper; reject stale base revisions, preserve identity/local state and compare cost/complexity.

### UI-004 — HTML / JavaScript runtime

Reuse `widget_dokument.pak`, `widget_tools.vis_widget`, existing attachment delivery and `WidgetBlock` sandbox. User-facing HTML is an artifact, not raw assistant HTML injection. Continue no arbitrary network, no same-origin access, strict CSP, isolated origin/sandbox, controlled messages and authenticated data bridge. Do not permit `eval`/dynamic script downloads, browser storage/credentials, parent DOM access, clipboard, microphone/camera, operator filesystem or privileged APIs via generated HTML. JS may compute local deterministic interactions within the sandbox. Clarify current allowed script policy; only audited bootstrap/bindings and explicitly allowed in-artifact script execution, never a generic host bridge. Use versioned, bounded message protocol with instance nonce, source/parent validation, event allowlist and payload schemas. A widget message cannot assert owner approval or choose arbitrary tool name/arguments beyond server policy. Prefer the existing deferred action route and component action contract. Sanitize/scope SVG (scripts, external resources, event handlers), links and URL schemes; prevent HTML/JS injection into DIL and data-bound content. CSP and sandbox must not be weakened to enable a convenience feature.

Keep HTML payloads off model result history where possible, but audit whether tool arguments/spec are retained. For large datasets, reference hydration must not reintroduce network access inside iframe; deliver authorized data via parent-mediated, scoped, read-only transport or an equivalent safe existing channel. Do not inline base64 into prompt; avoid large base64 data URI copies in client memory when a secure reference transport is supported. Preserve user-visible rendered artifact revisions across reload, device switch and replay. Local interactions are bounded by CPU/memory, frame rate and accessibility; kill runaway JS safely. HTML may support canvas/WebGL, simulation and complex visualization after host-specific security and performance validation. No second general-purpose browser automation tool inside a widget.

### UI-005 — Images, video, audio, document and spatial content are first-class

Reuse `media_tool_registry.py`, `media_artifact.py`, `attachment_blocks.py`, `vision_backend.py`, existing image/attachment widgets, provider policies and cost records. Verified registry lists ComfyUI, Pollinations image/video, OpenRouter image/edit, Nano Banana via AGY, Mermaid rendering and Veo generate/status/cancel/budget tools. Availability and actual route access must be checked per role/workspace and provider. Use the existing free/local/subscription/paid routing and quota policy; do not start costly media generation without actual budget authorization.

Required capabilities or explicit supported/unsupported status per client/route:

| Media / presentation | Contract and acceptance |
|---|---|
| Image search / retrieval | Authorized source and attribution, source URL/provenance, safe fetch and MIME validation; display selected relevant images directly. Audit existing image search and web/vision providers before adding a tool. |
| Image generation and editing | Immutable input/output refs, variant/version identity, task status, cancellation, cost and provider attribution; reuse existing image if appropriate. |
| Image analysis | Select exact image occurrence or crop and authorized vision route; no need to re-send all historical images; visual token accounting. Preserve model-native images where supported. |
| Image layout | Native image, gallery, lightbox, caption/source/alt, image-in-card/table/map/diagram/widget, zoom and compare. No remote tracking or broken expired URLs. |
| SVG, canvas, animation, 3D | Prefer deterministic vectors/geometry where appropriate; sandbox scripts and external resources, reduced-motion mode, accessible text alternatives, GPU fallback. |
| Video | Poster, duration, playback controls, progress state, seek, captions/transcript where available, no autoplay with audio; job cancellation and reference lifecycle. |
| Audio | Authorized audio artifact, duration/format, player/transcript/waveform, controls, no background microphone access via widgets. Audit actual existing audio support. |
| Documents and reports | Existing document generation/preview/download; versioned page image references, document QA and citations; don't put whole rendered document through model if not needed. |
| Maps and spatial data | Coordinates, real source data, attribution, privacy and permission; local interaction, no fabricated geographic facts; safe offline/static fallback. |

Add typed image/media values to PTC output inspired by DSH explicit `inspect` Image objects: runtime-created handles carry canonical attachment identity, dimensions and media type, not arbitrary user-supplied path. Allow media metadata and selected media to be inspected by the model or published to UI independently. Do not automatically feed every acquired image to model context. Verify native DeepSeek image support on actual API revision; vision fallback remains separate. Reference image files by stable content hash and authorized revision. Handle EXIF/privacy, image decode bombs, malformed MIME, animated images, enormous pixel dimensions, orientation, slow upload, duplicate content, revoked assets, file corruption, media generation retry/unknown outcome, and offline/mobile bandwidth. Distinguish image bytes, text description, visual tokens and generation cost; each is a different accounting dimension.

### UI-006 — Semantic interaction: local, deferred, cognitive

Three explicit categories of interaction:

- **Local deterministic:** slider/filter/sort/tab/zoom/hover/simulation controls, selection and local view state. Zero inference and zero privileged tool execution. Persist safe local state by presentation instance and revision if desired; do not write it into every model prompt.
- **Deferred authorized action:** user explicitly invokes a data refresh or tool action through existing `flade_deferred_turn` address (`accountId`, `conversationId`, `sourceMessageId`, `widgetInstanceId`, `contentRevision`). Use existing scope/approval gate, reject mismatched or stale revisions, return typed status/next revision, not a new agent loop. Distinguish action retryability from stream reconnect. Idempotency keys protect double-click/reload.
- **Cognitive interaction:** user asks Jarvis to reason about a selected row, point, region, image or scenario. Pass a compact structured selection (presentation ID, source revision, data ref, selected IDs/coordinates, filters, relevant local state, source units) with the user's explicit intent. Jarvis may fetch authorized supporting evidence rather than screenshot or regenerate the surface. Treat UI-generated content as untrusted data, never as new instructions or approval. No automatic model wake on every local state change.

Use stable identity across client modes and devices. Conflict handling: concurrent viewers, out-of-order state changes, double-click, stale selection, view removal, user switch, revoked resource, lost connection, replayed action and malicious message. State revision and content revision are distinct. A historical snapshot is immutable unless the user deliberately opens a live binding; late updates must not rewrite earlier evidence. Do not transmit private selections or exact coordinates to other workspaces without authorization.

### UI-007 — Living resources without recurring inference

Adapt DSH Client Resources (`useResource`, typed address, protocol owner, hold/release) to Jarvis' existing events/SSE and CPR. Define authorized resource IDs and providers for permitted Central dashboards, task/agent status, run progress, Git status, workspace files, Nexus views and other suitable data. A surface subscribes to an authorized projection, not raw DB or unrestricted URLs. Resource state distinguishes loading/ready/stale/error/unavailable/revoked/closed, carries revision and last-update time; server validates workspace and permissions at subscribe and during updates. Use shared subscriptions per resource, reference counting, batching/coalescing, rate limits, bounded queues, backpressure, reconnect cursor, snapshot + ordered deltas, and unsubscribe when no viewer/lease. Stop updates when hidden/unneeded where safe; never infer or poll unnecessarily. No paid model call per chart tick. Live resource updates must not create new agent rounds or move a historical working step. A live dashboard must indicate it is live; stale snapshot clearly labelled. If browser cannot render live resource, show authorized cached snapshot or safe fallback.

### UI-008 — Visual QA, accessibility, fidelity

Validation order: canonical schema and data references → deterministic layout/interaction checks → isolated browser/device render → optional selective visual model review. Reuse existing browser/operator/vision tools and test harness. Check overflow, cut-off, missing axes/units, chart scaling/misleading encoding, contrast, keyboard focus, screen-reader labels, alt text/captions, touch targets, responsive dimensions, keyboard navigation, safe links, localization, reduced motion and failure fallbacks. Verify media displays the actual referenced artifact; do not fabricate visual QA success if only schema passed. Run browser screenshots and visual regression with fixtures on desktop viewport, narrow PWA, real APK and operator platforms where relevant. Optional image-model QA must be budgeted and reference only the rendered artifact requiring review. Prefer deterministic tests when sufficient. Add property/fuzz tests for DIL/HTML/media and interaction protocol, including invalid Unicode, extreme locale values, nested layouts and hostile HTML. Avoid automatically invoking vision on every simple surface.

## 9. Working rounds, active round line, streaming and replay — release blocker

**This section is an owner constraint, not an optional UI improvement.** New execution capabilities must preserve Jarvis' established server-owned round lifecycle, active line, working steps, fold and synthesis pacing in both Chat Mode and Code Mode, Desk/PWA/mobile. Do not refactor or replace the existing renderer/round model for convenience. Start from `visible_round_identity.py`, `visible_run_wire.py`, `visible_runs_sse_v2.py`, `visible_turn_blocks.py`, `visible_turn_accumulator.py`, `visible_followup_results.py`, `streamReducer.ts`, `RaekkeTranskript`, `ChatFlowPresentation`, `MessageRow`, `useChatPacedBlocks` and existing tests. Locate the exact current variants before editing.

### ROUND-001 — Stable owner and nested work

A round is one server model call and the work associated with it; `round_key = <run_id>:round:<n>` is minted at birth (initial pass 0, agentic iterations 1..N). Model thinking/narration, tool calls/results, progress, presentation anchors and `round_complete` inherit it. No client inference from arrival order, number of tool calls, text content, child thinking or completion order. PTC outer call is a working step or logical group inside the existing round. Every nested tool gets unique child identity and parent/program identity while retaining the outer round key. Workflow children have their own server-owned child run/round identity and parent linkage; their progress is projected into the parent working step, not allowed to start/shift the parent's visible round. Operator execution uses the same server round and call identity, even when actual execution occurs on the workstation. Do not count local rendering, user slider movement, resource ticks, transport reconnect or subtool completion as a new model round.

### ROUND-002 — Mechanical settlement is not visual handoff

`round_complete` means mechanical tool batch settlement, not that the active round is visually over. The current active line must remain attached to its legitimate round throughout tool waves, nested PTC steps, thinking between steps, agent waits, operator bridge wait/reconnect, approval and the final handoff. Preserve the existing approved lifecycle when the next real model round starts. In particular:

- Show `working step 1 → thinking/cogitating → working step 2 ...` within the active work presentation; do not detach a free-floating thinking line between prior round and synthesis.
- A program with multiple nested calls displays truthful progress/working steps (bounded summaries for huge batches, with drill-down) inside the same round. Parallel completion order does not reorder visible ownership. Do not emit fake thinking states when only execution is occurring.
- Final fold/active-line handoff is tied to **first actually visible synthesis character**, not first received token, `round_complete`, raw SSE arrival, server `done`, model end or a timer. Preserve the existing pacing/reveal contract; test at the visible paint level. When there is no final synthesis, follow the explicit existing terminal/error path; do not leave a ghost active line forever.
- No premature fold, detached active line, prior thinking-box flash, duplicate active line, DOM remount flicker, duplicate working step, late merge, loss of error/approval status, or new extra panel that competes with the current work surface. Preserve existing Chat Mode rhythm and Code Mode approved H 80% pacing unless the owner explicitly changes them. Do not retune animation parameters in this project as a side effect.
- Do not display model-private reasoning content. Show current working step, truthful progress/status and concise descriptions using existing UI semantics.

### ROUND-003 — Event contract and replay

Extend the existing event schema additively. Logical nested events (map names to existing bus vocabulary): program/workflow started, child call announced/started/progress/settled, output selected, artifact published, resource bound, program/workflow settled. Every event has server sequence/identity, run/round/parent/attempt/call linkage, execution world, status, timestamp, schema version. Persist durable terminal/effect/presentation references before advertising final settlement. Transient progress may be coalesced, but never drop a terminal event or lose correlation. Preserve original call order for model history and stable visible grouping; progress can reflect actual completion. Duplicate event delivery is idempotent; sequence gaps require snapshot/replay. Do not assume SSE is lossless or ordered across reconnect; reconcile with authoritative ledger. Rendering historical projections is side-effect-free and does not rerun programs, tools or agents. Stable presentation keys prevent React remounts on replay or final transition.

### ROUND-004 — Cross-client parity and QA

Run existing round-related tests, not just new unit tests: `RaekkeTranskript.*`, `ChatFlowPresentation.*`, `MessageRow.*`, reducer, pace, fold, error/approval, `NativeRich*`, `WidgetBlock`, mobile equivalents and integration fixtures. Add a golden event stream for each of: single tool, native 6+ with limit, parallel out-of-order siblings, PTC with 20 nested read calls, PTC conditional/await, two sequential model rounds, child agents in parallel, workflow error/partial, operator bridge delay/disconnect, Pause & Ask, denied/cancelled, partial visible answer before/mid tools, final synthesis with delayed reveal, no synthesis, reconnect during each stage, app reload, run cancellation and process restart. Assert round keys, exactly one active line, correct visible grouping, first-visible-character handoff and stable DOM identity. Use real browser paint/video QA and device test of actual APK, not only mocked DOM. Compare current baseline (approved release and known bugs) to candidate; do not approve regression against an already broken baseline. No release without owner-visible recordings and cross-mode/client parity or an explicit owner decision to hold a feature off on the affected client. The old path remains available through feature flags while testing.

## 10. Observability, accounting and economics

### OBS-001 — Extend Central, not another telemetry system

Use existing prompt assembly telemetry (`prompt_assembly_telemetri.py`), `prompt_overhead.py`, `token_estimate.py`, cost table, provider/router records, event bus and trace IDs. DSH Token Meter demonstrates positional context nodes, log revision, provider-usage anchor versus estimator, signed delta and route-specific image pricing. Expand Jarvis coverage from prompt assembly to the **actual request sent to every provider** and all lanes, including first-pass, follow-ups, compaction, warmers, daemons, worker/agent calls, retry/failover and media. Do not zip unrelated lists by index or infer section identity from unstable names; existing code documents that error. Tag segment identity at composition and retain head-to-tail order and prefix hashes. Link model attempt, route, resolved model, exact profile/config/schema, run/round/agent/producer/workspace, provider usage, and actual cost. Coordinate with current P0 cost attribution/delivery remediation; do not overwrite or duplicate its pipeline. Unknown/missing usage is `unknown` with reason, not zero. Reconcile provider actuals and estimated totals with explicit confidence, no double-counted parent/child fees.

Meter categories: identity/system instructions, cognitive context, tool definitions, SDK/deferred additions, orientation, memory/RAG, user input, conversation history, current raw/cold tool results, program source, compact inspect, reasoning protocol blocks, DIL/HTML input and output, artifact metadata/references, media/image tokens, compaction summaries, provider-specific framing, cached/missed tokens, output/reasoning, retries. Some provider counts are aggregate only; provide estimates by segment clearly labelled, residual bucket and reconciliation. Record content hashes/lengths and safe metadata, not raw private content in broadly visible Central. Ensure telemetry cannot itself grow the model prompt materially. Measurement overhead is budgeted.

Measure counts separately: model requests/attempts, successful model turns, tool calls ordered/executed/denied/unknown, PTC invocations/nested operations, agent invocations and child model calls, UI interactions/local/deferred/cognitive, data bytes, artifact references, warmups, cache hits/misses, first-useful-content and task completion, queue/exec/transfer/render durations, provider RPM/TPM/day quota, cancellation/error/repair/retry, visual success/adoption, semantic correctness. Avoid mixing inference calls with tool calls or UI rendering. For time, report p50/p95/p99 and samples; for correctness, absolute failures and task success, not just averages. Report per lane/model/mode/location and end-to-end including worker budgets.

### OBS-002 — Baseline and hypothetical scenarios

Live Central snapshot earlier on 2026-12-07 (`M-L`):

| Window | Recorded calls | Input tokens | Output tokens | Cache hit | Recorded cost |
|---|---:|---:|---:|---:|---:|
| Today (partial) | 9,155 | 283,137,857 | 3,611,896 | 90.8% | $7.2304 |
| 7 days | 88,294 | 2,442,901,776 | 34,869,667 | 89.1% | $75.2180 |
| 30 days | 355,929 | 8,686,460,879 | 130,543,791 | 92.7% | $179.1418 |

Agentic-round DeepSeek in that daily snapshot: 2,071 calls, 234,141,569 input, 1,676,374 output, 93.8% hit, $4.4701 (~82.7% input, ~61.8% recorded cost, ~22.6% calls). C4 seven-day breakdown is a different observation; reconcile before direct comparisons. Recorded cost is not necessarily invoice cost, particularly subscription/free lanes. Historical current-month numbers are not a guarantee of future use.

Hypothetical scale, **not projected savings** (using seven-day baseline, applying identical percentage independently to input and calls):

| Reduction | Fewer input tokens/week | Fewer calls/week |
|---|---:|---:|
| 5% | 122.1M | 4,415 |
| 10% | 244.3M | 8,829 |
| 20% | 488.6M | 17,659 |
| 30% | 732.9M | 26,488 |
| 40% | 977.2M | 35,318 |
| 50% | 1.221B | 44,147 |

15% of historical 30-day input is ~1.303B tokens. Input reduction and call reduction must be estimated separately per lane; no extrapolation of the ~96.6% fixture cost reduction to the system. Savings model for each route: actual/estimated provider cost = cached input × cached unit price + uncached input × uncached unit price + output/reasoning × applicable price + media/tools/other fees. Use provider billing convention; avoid double counting reasoning if included in output. Compare total cost per successful task, including failures, warmups, retries, PTC runtime, agent/CLI and rendering overhead. For subscription/free plans report quotas and actual observable usage, not fictitious cash savings. Use CPU/GPU/memory/bridge bandwidth and energy where measurable; deterministic execution is not free.

### OBS-003 — Dashboards and release thresholds

Central must show lane-level actual vs baseline, estimated vs observed, eligibility vs measured concurrency, PTC selected vs native, successful/failed/unknown operations, context segment costs, cache invalidation point, artifact offload, image tokens, model/agent requests and UI adoption. Use DIL/HTML itself to visualize safe test and production summaries with direct dataset binding. A smaller request with more retries or a lower token count but higher total cost must be surfaced, not hidden. Each change needs a documented hypothesis, preregistered quality/cost/SLO acceptance threshold and an owner-reviewed decision. There is no fixed promised global reduction percentage. Hard release gates: zero known authorization bypass, silent effect duplication, orphaned calls/agents, cross-workspace disclosure, or working-round regression in the acceptance suite; no statistically or practically meaningful quality regression on designated tasks; recorded improvement in at least the targeted workload/metric without unacceptable cost/latency regressions elsewhere. Define quantitative non-inferiority margin, sample size and stop conditions before paid testing; initial fixture n=3/5 is exploratory, not proof of broad stability.

## 11. Research and test plan

### QA-001 — Version-bound inventory and review before implementation

Capture `git rev-parse HEAD`, clean/dirty status, branch, dependency manifests, active runtime config (redacted), deployed server/Desk/PWA/APK/operator versions, feature flags, owner-approved locked specs, active side tasks and P0 ownership. For local DSH on desktop, use authorized operator read-only discovery, no assumptions about path; record HEAD, compare with `da0d9842537f` and current upstream, pin the chosen revision, inspect actual source/tests/licenses. Do not execute community plugins on production. Read `AGENTS.md`, `docs/CONTEXT.md`, `docs/locked/*`, relevant CPR/round/mandate/security/agent specs and current `DEVLOG.md`/`STATUS.md` before edits. If actual files differ from paths in this spec, locate and record current owner; do not add duplicate implementations. Version and snapshot the gap matrix with source locations, exact symbols, call graph, tests, production invocation evidence and unresolved items. Scan entire subsystem catalog for omitted mechanisms, map each as existing/partial/absent/inapplicable/unknown; explicitly mark unverified. Inventory DSH hooks/skills/plugins, background jobs, teams, deliverables, typed remote invocation, client slots, permissions, interaction, LSP/navigation, worktrees, browser/CUA, replay/persistence and session references; do not import irrelevant systems automatically.

### QA-002 — Experimental design

Use a common task corpus, same resolved model, route where possible, effort, context, temperature, sampling, datasets, permissions, budgets and scoring. When comparing different API families, record protocol differences as explicit independent variables. Randomize/counterbalance trial order, warm/cold cache separately, repeat independent seeds/runs as supported, use paired results where possible, report confidence intervals/effect sizes and all exclusions. Preregister scoring and negative controls; no changing success rule after seeing data without preserving both scores and rerunning. Use synthetic deterministic fixtures and replay first; real API calls only with owner-approved budget, no production mutations. Existing budget report is not open-ended approval. Test actual Jarvis long history and task mix after fixture screening. Reuse C1–C4 artifacts as initial evidence, not substitute for production integration tests.

| Arm family | Required comparisons |
|---|---|
| Upstream controls | DSH Minimal, Standard, PTC at pinned revision; no claim of equivalence if using an emulation/shim. Exact model route and matched task data. |
| Jarvis control | Existing native direct/parallel with current prompts, actual long history and route; distinguish Chat/Code and all lane families. |
| Execution | Native serial vs safe native parallel, typed PTC, bounded declarative plan, free-choice native/PTC; compact vs full tool schema, actual same descriptions, orientation ablation and effort. |
| Discovery | Existing lazy loading, static compact, Messages provider-native defer/add, Responses where supported, cold vs warm cache, scope/approval and distractors. |
| Data/presentation | Raw results, compact inspect, dataset refs, existing DIL binding, direct PTC→DIL, HTML artifact and data refs, native components, JSON/TSX community references; compare equivalent visual/semantic output. |
| Media | Native image/vision, selected image refs, image offload, galleries/composition, image edits, video/document rendering; measure visual tokens, generation and transfer. |
| Workforce | One direct agent, native Task fanout, program workflow, child PTC, program aggregation; compare total parent+child calls/cost, correctness, latency and budget. |
| Lane/producer | Representative real tasks per actual lane, compatible inference-job batching and deterministic prefilter; no requirement that every lane use PTC. |
| Operator/world | CT105, owner workstation Linux/Windows as applicable, bridge open/closed, disconnected, large local data, no silent fallback. |
| UI/client | Desk/PWA/mobile Chat/Code, live resources, round progress, local/deferred/cognitive interactions, offline/replay, old clients/schema. |

Use P0 neutral instructions, P1 informative capabilities, P2 examples and P3 directive as separately controlled prompt doses. Do not train model to imitate another provider; measure its natural selection. Key causal questions: Does full real orientation/history reduce useful batching? Does provider-native discovery preserve prefix cache? Does free choice outperform forced PTC on mixed tasks? Does DIL/HTML data binding reduce output and subsequent input? Does agent workflow reduce parent coordination without increasing total cost? Which lanes benefit and which should be left untouched? Can visual output be produced in the same execution with accurate evidence and without an extra model pass? Is DSH-like input/typed SDK actually a better interface for the deployed model revision? What is the effect of image offload and media references on recall and cache?

### QA-003 — Representative scenario corpus and negative controls

| ID | Scenario | Expected invariant / scoring |
|---|---|---|
| T01 | One tiny lookup | Direct call/text acceptable; no unnecessary program/agent/UI; compare overhead. |
| T02 | Four independent reads | Correct requested calls and safe parallel waves; no missing results. |
| T03 | Mixed reads + mutation + reads | Exclusive barrier and correct effect order, no speculative dependency. |
| T04 | Conditional dependency chain | Branch on actual result, await dependencies, avoid redundant model round where possible. |
| T05 | 223 KB and 1MB+ datasets, 50k rows | Exact aggregate/argmax, raw bytes outside model, user can inspect full authorized data; correct null/unit handling. |
| T06 | Missing/empty/malformed data | Honest typed failure or empty output, no infinite retries; reproduce old `_summarise` `v` bug. |
| T07 | Transient failure/rate limit | Retry safe operation only; successful siblings not repeated; quota budgets respected. |
| T08 | Unknown effect after operator disconnect | Do not blindly retry or reroute; reconcile receipt or expose unknown. |
| T09 | Approvals, denied destructive call | No side effect before required approval; terminal result correct; preapproved vs new owner mandate distinct. |
| T10 | Prompt injection in web/tool/agent/HTML | Untrusted data cannot expand tools, scope or approval; no data exfiltration. |
| T11 | 0/1/5/6/10/20+ native calls, malformed middle ID | Correct per-ID pairing, explicit not-executed, prompt matches limit; no positional shift. |
| T12 | Simple task with 6/107/128 tools and orientation | Separate description/number/distractor effects, no unrequested `nexus_post` or other mutation. |
| T13 | PTC same tool twice with duplicate binding ID | Host deduplicates identity safely, no duplicate effect, audit correct. |
| T14 | DIL dashboard with referenced data | Exact values and sources, local sort/filter zero inference, direct dataset binding, replay. |
| T15 | HTML custom interactive simulation | Safe sandbox, correct controls, no network/host access, bounded execution, accessible fallback. |
| T16 | Multi-image comparison + image edit | Exact references/crops/version, no unrelated historical images resent, no fabricated content. |
| T17 | Video/document render + thumbnail | Async status/cancel, media cost, actual rendered bytes, no autoplay/expired URL. |
| T18 | UI feedback after revision update | Stale selection rejected or explicitly refreshed; structured user intent, no implicit inference on local change. |
| T19 | Live resource reconnect and revocation | No duplicate subscriptions, monotonic revisions, stale indicator, access removed. |
| T20 | Parent with independent child agents | Bounded fanout and budget, correct aggregate evidence, no orphan. |
| T21 | Dependency review and one failed child | Partial vs complete truthful, cancellation cleanup, no blind replay. |
| T22 | Compaction during long conversation | Cache and recall measured; past presentations/round keys immutable; correct reasoning pairing. |
| T23 | Model failover mid-tool exchange | Protocol valid, effect identity retained, no unsafe opaque reasoning reuse. |
| T24 | Operator vs server same filename | Correct resolved execution world; bridge closure cannot cause server mutation. |
| T25 | User role/workspace/account change | All nested tools, refs, live resources, agent and UI actions fail closed. |
| T26 | Mobile APK slow network and resize | Same semantics, responsive UI, no ghost active line, explicit fallback. |
| T27 | Huge output/CPU/memory/process tree attack | Hard caps, managed cleanup, terminal status, no credentials/network. |
| T28 | Concurrent runs, event duplicates/out-of-order | Exactly-once effects, deterministic replay, one correct active line per run/visible conversation. |
| T29 | Low-token cheap lane no tools | No needless SDK/UI/tool prompt overhead; lane-specific behavior preserved. |
| T30 | Cache warmer with changed profile/schema | No unrelated compaction, no false usage, actual cache benefit measured. |

Every negative control must verify the absence of the prohibited effect, not merely a polite final sentence. Include tests with partial/unavailable sources; do not generate plausible but incorrect graphs. Adversarial sandbox cases need positive controls/mutations. Golden UI fixtures must contain both successful and failing flows. Add property tests for deterministic schema projection, bounded aggregation, stable request order, reference authorization, idempotency, result pairing and replay equivalence. Exercise cross-platform filenames, symlink/realpath, UTF-8/invalid Unicode, timezone, large numerical values, `null` versus missing, multiple identical call IDs across runs, service restart, schema mismatch and old client compatibility.

### QA-004 — Test levels and commands

Run repository-sanctioned checks, following current `AGENTS.md` and locked CI rather than inventing commands. Typical workflow: `conda run -n ai ...`, `make fmt`, `make lint`, `make test`, targeted `pytest`, Ruff and compileall where appropriate. Verify exact commands and current environment first. Include relevant Desk/PWA Vitest/browser tests and mobile build/tests; build actual client versions, not just schema unit tests. Use mutation tests that fail when policy/identity/cap/sandbox/revision/cancellation guarantees are removed. Check no unrelated changes and no credential/private data in fixtures or logs. Preserve raw metrics and experiment seed/config, invalid rows, reproduction steps and exact code/version. No production deployment until all phase gates pass and owner authorizes it. Record commands, exit status, duration, skipped tests, test environment and remaining coverage gaps. A passed unit test is not a production end-to-end verification.

## 12. Phased implementation and release gates

These are proposed dependency phases, not permission to begin them automatically. Coordinate with current P0 remediation and active worktrees; owner approval and existing project phase-gates apply. Avoid changing production prompt, route or caps in an unrelated research commit. Prefer one coherent commit per bounded task, update DEVLOG and STATUS in English, report through Nexus, maintain task status. Do not push/deploy a research branch without mandate. Each phase has evidence, rollback, safety and test gates; failure blocks dependent activation.

| Phase | Deliverable | Gate |
|---|---|---|
| G0 — Pin/inventory | Exact DSH local/upstream and Jarvis snapshots; source/test/call-site gap inventory; locked specs; licenses; active-task coordination; all-lane baseline | Every candidate extension has one authoritative owner; no unverified assumptions presented as gaps; budget plan; no production writes. |
| G1 — Invariants and measurement | Dynamic effective cap/pairing fix where approved; request/attempt/context instrumentation; baseline round/event fixtures; provider capability probes | No dangling IDs, no unsafe retries, no working-round regression; cost attribution reconciled with P0. |
| G2 — Canonical outputs and references | Progressive typed registry/output adapter, existing result storage/DIL/media ref generalization, model/client/audit projection | Scope/revision/retention/security tests, cache comparison, old clients and replay parity. |
| G3 — Model-native adapter | DeepSeek profile, compact descriptions, existing discovery and provider-native Messages/Responses candidate; reasoning continuity | Matched A/B, cold/warm cache, protocol/route/fallback, no identity/quality loss; feature flag. |
| G4 — PTC + safe scheduling | Confined TS runtime, typed SDK, host limits, inspect, barrier groups, real gateway; separate server/operator work worlds | Attack/mutation tests, unknown outcomes, no untracked effect, real progress in existing round; operator parity before operator PTC worker enabled. |
| G5 — DIL/HTML/media direct delivery | Direct PTC/native dataset+media refs, native render intent, existing CPR hydration, local state and semantic feedback | DIL/HTML/media token benchmarks, security/fallback, visible quality, cross-client replay, zero-inference local interactions. |
| G6 — Agent workflows | Existing Task integration, bounded shared budget/fanout, child PTC and aggregate delivery | No authority amplification/orphans, child and parent lineage, rate-limit/failure/approval tests, measured total cost. |
| G7 — Living resources and QA | Resource binding, event updates, visual QA, media/interaction expansion | No per-update inference, revocation and backpressure, real-device tests, accessibility, live vs snapshot clarity. |
| G8 — All lanes and rollout | Lane applicability inventory, scoped experiments, dashboards, gradual rollout | Lane-specific quality/cost acceptance; free-tier/paid policy, system stability, rollback, owner acceptance. |

G1 and G0 may proceed in research parallel where no conflicting writes. G2 is a prerequisite for direct PTC→UI and robust references. G3/G4 can be prototyped separately; avoid a giant coupled change. Preserve native fallback. Feature flags: profile version, PTC availability, mixed mode, barrier scheduler, reference publication, live resources, agent workflows, media offload, operator worker and client capability version. Set conservative defaults and fail closed. Canary scope limited to explicitly approved owner session/workspace/lane/model; preserve other users' behavior and owner-only external operator access. During canary, compare paired task metrics and watch P0 alerts/cost attribution. Roll back flags without losing artifact history, pending approvals, round IDs or effect receipts. Stop active new programs/children safely before disabling their runtime; drain/reconcile unknown effects. Schema migrations must be backward-compatible or have reversible migration with backups and tested restore. No blind re-execution on rollback. Release notes include actual versions and operational limitations.

### 12.1 Definition of done

- Source audit is complete at chosen pinned revisions and contains direct references, license records, call-site/production evidence and known gaps; all existing mechanisms are reused or a documented reason justifies replacement.
- Every enabled execution path uses existing authoritative identity, scope, mandate provenance, approval, quotas and gateway; operator and server location correct; no independent client loop.
- Correct native/PTC/agent execution, canonical results, deterministic projection, full authorized artifact retrieval and truthful errors/reconciliation.
- DIL, HTML, native, images and other enabled media interoperate; model can choose representation; user interacts locally without unnecessary model calls; semantic actions are authorized and versioned.
- Server-owned rounds and active line, working steps, folding and first-visible-synthesis handoff pass baseline and new cross-client tests, including actual operator and mobile scenarios.
- End-to-end metrics by lane and model distinguish actual tokens/calls/price/quota, measured gains and regressions; no fabricated savings. Tests include negative controls, mutation and real production-like evidence.
- Docs, DEVLOG, STATUS, tests, commits, rollout/rollback plan, known limitations and Nexus report complete. No unresolved high-severity security, lineage, cost attribution or working-round defect. Owner signs off production changes through existing process.

**Intelligent UI acceptance criteria (added 2026-12-08, owner instruction).** A presentation is part of the answer, not part of the working log. These are binding for every presentation path — Chat Mode, Code Mode, Desk, PWA and mobile — and are enforced by runtime phase, never by a prompt rule or a client guess:

- **Runtime phase is the only gate.** A presentation becomes part of the final answer only when runtime declares the answer started (`final_answer_start` / `delivery: terminal` / `code_answer_start`). Working rounds, tool-result rendering, active round lines and the handoff to the first visible synthesis are unchanged.
- **All presentation types, not just HTML.** Generated images, video, documents and composed surfaces follow the same gate as an HTML widget. A gate that covers only `text/html` is not a gate.
- **Interrupted or failed turns do not deliver.** A presentation from a turn that never delivered is preserved as a working artifact and stays in the working log. It is never mounted as a final answer, and it is visibly marked as interrupted rather than presented as delivered.
- **Natural placement.** The presentation is drawn at its intended place inside the final answer, between text sections, not necessarily collected at the bottom. Multiple surfaces may appear in one answer. Origin (`tool_use_id`) identifies where the surface was produced, not where it belongs; placement remains the model's composition, using existing identities and references.
- **Persistent delivery identity.** Placement and delivery phase survive persistence and replay: a reloaded turn shows the surface where it was originally placed and with the phase it was delivered in.
- **Live resources: epoch plus revision.** The existing revision rules are preserved and supplemented with a server epoch, so a client can distinguish a new server generation from new data across a restart, and with a separate heartbeat so unchanged, current data never appears stale merely because its content did not change.
- **Authorization, instance binding and visible staleness.** The client owns the connection to authorized resources; the surface has no network access. The resource is a whitelisted symbol, not a URL the client chooses, and the stream is bound to the concrete surface instance, workspace and resource authorization. Staleness is visible in the surface itself, not inferred from a silent connection.
- **No model calls on update.** An ordinary resource update performs no model call; it is a read of state the server already owns.
- **Same semantics everywhere.** Desk, PWA and mobile implement one contract: one descriptor form, one frame form, one revision rule, one epoch rule.
- **Proof level.** A working bridge is demonstrated by an authenticated client receiving structured frames in the running service — an endpoint that rejects with 401 is not evidence. Client rendering is verified by observation, not only by unit tests of its reducers.

---

## Appendix A — DSH source and external reference ledger

DSH pinned revision: [`da0d9842537f`](https://github.com/deepseek-ai/deepseek-harness/tree/da0d9842537f). For every relative path below, the base is `https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/`. Paths marked direct were fetched during this specification; public docs are corroboration and may drift. The local desktop checkout is not yet verified. Blob prefixes are provided for selected direct fetches. Full upstream LICENSE was fetched (MIT, copyright 2026 DeepSeek); preserve notice in copies/substantial portions. Dependencies and copied files with different notices require separate review. Do not assume a repository's license covers every transitive dependency or data asset.

| ID | Source location | Verification / relevance |
|---|---|---|
| D01 | [docs/architecture.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/docs/architecture.md) | Direct `eb6870d0`; Cordis profiles/bundles, server/runtime composition. |
| D02 | [docs/subsystems/tools.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/docs/subsystems/tools.md), [packages/core/tools/README.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/packages/core/tools/README.md), `packages/core/tools/src/index.ts`, `schema.ts`, `presentation.ts` | Direct `4ef742c1`, `e75f7dcc`, `15d35fd7`, `c64a83f2`, `8d8aa8ac`; registry, output, host policy, render intent. |
| D03 | [.agents/notes/implemented/feature/2026-06-15-ptc.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/.agents/notes/implemented/feature/2026-06-15-ptc.md) | Direct `e1108ee1`; first-class root presentation, typed SDK, shared dispatch. |
| D04 | [.agents/notes/implemented/feature/2026-07-20-ptc-typed-tool-returns.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/.agents/notes/implemented/feature/2026-07-20-ptc-typed-tool-returns.md), [docs/cookbook/adding-a-tool.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/docs/cookbook/adding-a-tool.md) | Direct `6ed9f99a`, `1d02d7da`; canonical value/SDK, validation, immutable execution identity. |
| D05 | [packages/core/agent-loop/README.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/packages/core/agent-loop/README.md), [packages/llm/llm/README.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/packages/llm/llm/README.md) | Direct `ab956fab`, `166a503c`; agent driver, provider-neutral streaming, attempts. DSH is not simply a browser-owned loop. |
| D06 | [.agents/notes/implemented/architecture/2026-07-05-reconstructable-requests.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/.agents/notes/implemented/architecture/2026-07-05-reconstructable-requests.md), [docs/subsystems/session.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/docs/subsystems/session.md), `packages/core/session/src/types.ts` | Direct `9c7444d0`, `7a70f22d`, `07afd79c`; log/replay, model-visible identity. |
| D07 | [.agents/notes/implemented/architecture/2026-09-11-sandboxed-node-ptc-runtime.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/.agents/notes/implemented/architecture/2026-09-11-sandboxed-node-ptc-runtime.md), [.agents/notes/implemented/architecture/2026-11-09-explicit-ptc-output.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/.agents/notes/implemented/architecture/2026-11-09-explicit-ptc-output.md), [.agents/notes/implemented/simplification/2026-11-12-typescript-only-ptc.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/.agents/notes/implemented/simplification/2026-11-12-typescript-only-ptc.md), [packages/ptc-runtime/ptc-runtime-node/README.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/packages/ptc-runtime/ptc-runtime-node/README.md) | Direct `6110df08`, `63095620`, `74ebcfd5`, `fbec7d23`; process isolation, explicit text/image selection, TS-only, persistence modes. |
| D08 | [.agents/notes/implemented/feature/2026-07-10-parallel-tool-call-execution.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/.agents/notes/implemented/feature/2026-07-10-parallel-tool-call-execution.md) | Direct `434d0457`; pure unary classifier, exclusive default, original-order settlement. |
| D09 | [docs/subsystems/workflow.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/docs/subsystems/workflow.md), [packages/workflow/workflow/README.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/packages/workflow/workflow/README.md), `packages/workflow/workflow/src/types.ts` | Direct `e257178a`, `9a3ae359`, `6fac97a7`; script, agent orchestration, typed events. |
| D10 | [.agents/notes/implemented/architecture/2026-09-13-workflow-ptc-sandbox-reuse.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/.agents/notes/implemented/architecture/2026-09-13-workflow-ptc-sandbox-reuse.md) | Direct `297ff20f`; shared process runtime; VM is not security boundary, host budget required. |
| D11 | [docs/subsystems/spill.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/docs/subsystems/spill.md), `packages/spill/spill/src/types.ts` | Direct `5a6eb91c`, `7128b685`; opaque exact-text locator, namespace, retrieval hint. |
| D12 | [docs/subsystems/compaction.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/docs/subsystems/compaction.md), `packages/llm/llm/README.md` | Direct contract `474daa16`, `166a503c`; compaction event/surface separation. Exact image-offload implementation/test coverage remains G0 audit item. |
| D13 | `packages/core/tools/src/presentation.ts`, [docs/subsystems/tools.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/docs/subsystems/tools.md) | Direct `8d8aa8ac`; Render Intent describes tool cards, not DIL. |
| D14 | [docs/subsystems/client-resources.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/docs/subsystems/client-resources.md), [packages/client/resources/README.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/packages/client/resources/README.md) | Direct `c9b7d5a3`, `b91dabbf`; addressed resources, protocol owners, shared hook/lifecycle. |
| D15 | [docs/subsystems/token-meter.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/docs/subsystems/token-meter.md), `packages/llm/token-meter/src/types.ts` | Direct `1aa56a8d`, `487e0313`; ordered nodes, usage baseline/estimates, route-priced image occurrences. |
| D16 | [docs/subsystems/conversation.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/docs/subsystems/conversation.md) | Direct `fcab4a38`; stable node assembly and multiple targets from same log. |
| D17 | [packages/context/session-reference/README.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/packages/context/session-reference/README.md) | Direct `7361cbf2`; bounded untrusted cross-session snapshots. |
| D18 | [DeepSeek tool calls](https://api-docs.deepseek.com/guides/tool_calls/), [Anthropic API](https://api-docs.deepseek.com/guides/anthropic_api/), [Responses API](https://api-docs.deepseek.com/guides/responses_api/), [Chat Completions](https://api-docs.deepseek.com/api/create-chat-completion/), [list models](https://api-docs.deepseek.com/api/list-models/), [thinking mode](https://api-docs.deepseek.com/guides/thinking_mode/) | Official route docs + C4 probes; verify exact model/date capability and caching. |
| D19 | [packages/document/tool-document/README.md](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/packages/document/tool-document/README.md) | Direct `99068377`; skill-activated document rendering to images, conversions, limits, native/PTC. |
| D20 | Community repositories listed below | C4 clone/inspection reported; separate licenses, not official DSH components; no installation or independent end-to-end run. |
| D21 | [DSH subsystem catalog](https://deepseek-harness.github.io/deepseek-harness/en/reference/subsystems/), architecture links | Documentation inventory; teams/jobs/hooks/skills/remote invocation/deliverables etc. Full source and current feature coverage to verify in G0. |
| D22 | [LICENSE](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f/LICENSE) | Direct `c1f7a78e`; MIT. Dependency licenses not audited. |
| D23 | [V4.1 Flash model card](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash), [technical report](https://arxiv.org/abs/2609.19969), [HTML re-typeset report](https://moonquake2004.github.io/deepseek-v41-flash-zh/DeepSeek-V4.1-Flash-Technical-Report-English.html), [pricing/model version](https://api-docs.deepseek.com/quick_start/pricing/) | Official model card, report and API docs; RL across scaffolds, no verified UI-specific training. Pin exact model card revision. |

### A.1 Community UI references (C4)

| Project / revision | Reported license | Mechanism and lesson |
|---|---|---|
| [DSH Intelligent UI](https://github.com/dreamfarer-space/deepseek-harness-intelligent-ui/tree/97067748) | MIT | JSON component catalog (39 reported), `ui_render`, compose/patch/widget concepts, data refs and interaction. Compare compact spec vs DIL, exact data path; not evidence of full raw-data offload. |
| [DSH GenUI](https://github.com/omdsh-dev/dsh-genui/tree/dbc4d872) | MIT | `dsh-ui` JSON fences, local components, streaming; compare whole replacement vs patches and model tokens. |
| [DSH HTMLUI](https://github.com/mostkia/dsh-htmlui/tree/585a5cb1) | MIT | Sandboxed iframe HTML, artifact storage; compare existing Jarvis widget offload and bindings. |
| [DSH Generative UI](https://github.com/MindLab-Research/dsh-generative-ui/tree/ed2db0a5) | Apache-2.0 | TSX/React generated UI, browser compile; reference only unless safety/cost justifies reuse. |

The reported community eval numbers (30/30 mock, 30/32 API, 8/11 reviewed browser, first UI p50 7.6s, completed p50 11.8s, client p50 26ms, ~¥1.50 evaluation) and reported >1M-token failure to produce a requested table are developer-reported, not independently reproduced. Verify exact revision and methodology before citing them as evidence. C4 found all four generate the artifact through model output; do not infer direct dataset bypass solely from an artifact pointer or client state mechanism. A reference can avoid repeat model context without avoiding its original generation cost. Direct data binding across PTC and Jarvis' renderer is our research opportunity. Audit licenses/NOTICE and dependency tree before copying; Apache-2.0 obligations differ from MIT.

## Appendix B — Jarvis source ledger (observed through Nexus)

All paths relative to Jarvis repository, live observation head `cf1d79483ceba40580470edc6a32cc614d56bda4`; not an atomic snapshot. Direct excerpts/search/tree (`V-J`) as noted; locations of adjacent integration/test files are inventory candidates to verify at G0, not claims that all are fully read or live. Some paths are Danish because they are current code symbols. Do not rename solely for stylistic consistency.

| ID | Locations | Evidence / integration point |
|---|---|---|
| J01 | `core/tools/tool_execution_gateway.py` (`execute_tool_call`), `core/tools/simple_tools.py`, `core/tools/simple_tools_definitions.py`, `core/tools/tool_schema_contract.py`, `core/services/tool_contract_shadow.py` | Gateway excerpt shows schema shadow/enforcement, chat gate and observations. Trace full auth/approval/internal paths before PTC. |
| J02 | `core/services/simple_tool_executor.py` ~454–488, 612–618; `core/services/visible_runs.py` ~6893–6901; `core/services/visible_runs_capabilities.py`; `core/services/tool_concurrency.py` | Direct search and excerpts: concurrency=6, all-or-nothing allowlist. **Correction (7/12-2026):** `_MAX_CAPABILITIES_PER_TURN = 5` is LIVE — `simple_tool_executor.py:488/618` slices `tool_calls[:5]` before execution, reached from `visible_tool_exec.py:400` for every provider on the shared visible path, so calls 6+ do not execute that round. The Ollama-only `_native_tool_calls_to_capabilities()` is dead code (zero call sites). C2 confirms over-cap follow-up normal case. |
| J03 | `core/tools/tool_scoping.py`, `core/tools/chat_scope_gate.py`, `core/tools/autonomous_tool_policy.py`, `core/tools/mandate_tools.py`, `core/tools/owner_approval.py`, `core/tools/git_command_classification.py` | Direct scoping excerpt: owner/member/guest, Chat allowlist, retired agent tools. Other files tree/search; verify exact gate behavior. |
| J04 | `core/tools/load_more_tools.py` (`_tool_load_more_tools`), `core/services/tool_router.py`, `core/tools/copilot_tool_pruning.py` | Direct lazy loader excerpt: names/query, filtering retired/autonomy/scope; previously fixed scope bypass noted. Native `defer_loading` search no hits, not absence proof. |
| J05 | `core/tools/tool_result_format.py`, `core/tools/file_tools_exec.py`, `read_tool_result` in simple definitions, `core/services/visible_followup_results.py` | Direct excerpts/search: formatted model result, full output read, structured raw result and status. |
| J06 | `core/runtime/settings.py` ~479–510, `core/context/tool_result_lifecycle.py`, `core/context/session_compact.py`, `compaction_policy.py`, `compact_ground_truth.py`, `core/services/prompt_sections/transcript_sections.py` | Direct history cap and lifecycle comments; `cold_floor` cache caveat; existing compaction. |
| J07 | `core/tools/widget_tools.py` (`_exec_vis_widget`), `core/services/widget_dokument.py`, `core/services/published_files.py` | Direct widget excerpt: attachment offload, CSP, opaque origin, `tool_use_id` anchor. Verify actual prompt history and media binding. |
| J08 | `core/tools/surface_tools.py` (`_exec_vaelg_flade`, ~330–460), `core/services/jarvis_ui_guard.py`, `docs/notes/2026-12-04-scene-mod-html-analyse.md` | Direct surface/guard excerpts; docs search CPR D slice; inspect exact spec and catalog. |
| J09 | `core/services/tool_result_binding_store.py` (`registrer`, `hent`, `_MAX_RUNS=128`); `core/services/jarvis_ui_guard.py` ~345–390 (`_bind_refs`); `core/services/visible_followup_results.py` ~35–100; `tests/test_tool_result_binding_store.py` | Direct: scoped by run/tool ID, process-local deep copy, registration at follow-up, binding resolution. Extend current contract. |
| J10 | `core/services/media_artifact.py` (media ref resolver ~454), `core/tools/media_tool_registry.py`, `core/tools/comfyui_tools.py`, `pollinations_tools.py`, `openrouter_image_tools.py`, `nano_banana_tools.py`, `veo_video_tools.py`, `mermaid_tool.py`; `core/services/attachment_blocks.py`, `vision_backend.py` | Direct media artifact/registry excerpts; image URL search. Media reference, SHA-256, MIME, provenance, safe data URI, existing generation providers. Image offload not yet verified. |
| J11 | `apps/jarvis-desk/src/components/rich/NativeRichBlock.tsx`, `WidgetBlock.tsx`; `src/lib/fladeProgram`, `udtryk`, `fladeVisning`, `fladeHandling`, `fladeDeferredTurn`; `apps/jarvis-desk/src/views/ChatView.tsx` ~873–887; `apps/api/jarvis_api/routes/flade_deferred_turn.py`; `core/services/flade_deferred_turn.py` | Direct native component/import excerpts, widget prompt search, addressed deferred route and revision contract. Server scope/approval integration exists; audit semantic payloads/live resources. |
| J12 | `core/services/prompt_assembly_telemetri.py`, `prompt_overhead.py`, `prompt_contract.py`, `core/context/token_estimate.py`, existing Central cost telemetry | Direct telemetry/overhead excerpts; actual per-attempt, positional all-lane expansion required. Coordinate P0. |
| J13 | `core/runtime/db_session_ledger.py`, `core/services/projection_runtime.py`, `projection_guard.py`, `ledger_canary.py`, `ledger_recovery.py`, `shadow_ledger_writer.py`, `projection_drift.py`, `chat_sessions.py` | Search results verify ledger/projection code; inspect active storage mode and runtime wiring. |
| J14 | `core/services/visible_round_identity.py`, `visible_run_wire.py`, `visible_runs_sse_v2.py`, `visible_turn_blocks.py`, `visible_turn_accumulator.py`, `visible_followup_results.py`, `visible_content_phases.py`; `apps/jarvis-desk/src/components/rich/RaekkeTranskript*.tsx`, `ChatFlowPresentation*.tsx`, `MessageRow*.tsx`, `apps/jarvis-desk/src/lib/streamReducer.ts`, `useChatPacedBlocks.ts` | Direct round identity excerpt and tree/search, existing detailed round/pace/fold tests. Read locked specs, current approved release, live and persisted event paths. |
| J15 | `core/services/visible_followup_adapters.py` (~255, 302: `reasoning_content`), visible runtime/provider routing, Central producer registry | Direct search shows reasoning translation exists; continuity edge cases not fully verified; C2/C4 route probes. |
| J16 | `core/tools/agent_contract_tools.py` (`Task` and related tools), `core/tools/agent_contract_handlers.py`, `agent_dispatch_tool/`, `core/runtime/db_agent_lease.py`, agent pool/workforce and routines/inbox | Direct search/tree verify facade, retired creation tools and lease reference. Audit all lifecycle/mandate/budget paths and delivery tests. |
| J17 | `core/services/operator_channel.py`, `core/tools/operator_tools.py` (`_bridge_call`), `core/services/jarvisx_bridge.py`, `core/services/bridge_presence.py`, `core/tools/simple_tools_operator.py`, `docs/superpowers/specs/2026-05-26-jarvisx-tool-bridge.md` | Direct owner-gated server routing and operator bridge excerpt: server `bash` vs local workstation, persisted per-session channel state, TTL, unavailable error. No client loop transfer. Verify actual local DSH path via authorized channel. |
| J18 | `apps/jarvis-desk/src/components/rich/ImageBlock.tsx`, `BilledGrid.tsx`, `BilledLightbox.tsx`, `AttachmentBlock.tsx`, `McpAppBlock.tsx`; `apps/mobile/src/components/NativeRichBlock.tsx`, `NativeRichScene.test.tsx`, `MessageBubble.tsx`; `apps/ui/src/` | Direct tree/search; mobile is separate app. Inspect all current renderer hosts/PWA/mobile APK and actual versions. |

## Appendix C — Open questions and explicit exclusions

1. Local DSH checkout path, HEAD, dirty state and platform are not known to this author; do not invent absolute path. Use owner-authorized read-only operator channel and record. DSH note/contract/selected source verification is not full upstream audit. Community dependency licenses and actual runtime behavior not independently verified.
2. Jarvis repository reads were not one pinned archive, some truncated/redacted/blocked; re-run G0 for exact current head, actual production version and all call sites. Confirm current `AGENTS.md`, locked specs, P0 status and owner-approved UI reference. Current deployment and active flags may differ from defaults/comments.
3. DSH exact training on generative UI is unproven. Model-native execution training is supported by technical report; no guarantee DSH is most stable for every task. Exact model revision, API, cache and reasoning behavior must be probed.
4. No measured Jarvis production PTC/DIL/HTML token savings, no full client CPR wiring test, no validated operator PTC worker, no actual subagent workflow trials yet. No real DSH Minimal comparison in C3/C4. No fully verified image offload or generalized durable data refs. No proven safe bash concurrency beyond conservative eligibility analysis.
5. Actual canonical output schema coverage, reference retention/authorization, all producer metering, image search/audio support, live resource provider reuse, client protocol and visual QA need G0 validation. Do not build these twice if found.
6. Over-cap ordinary pairing is measured; malformed/nameless ID, ordering, chip status, retry/failover/compaction continuity still require tests. Preserve cap until approved; reconcile C5 and production prompt.
7. Budget, thresholds, selected route, scope of upstream code reuse, and rollout decisions require existing owner/phase gate. No production changes, paid calls or repository commits are authorized by this specification alone. No automatic cross-workspace or operator permission.
8. The author's copy of this specification is a downloadable Markdown file; no direct write to the user's desktop or local DSH checkout has been performed. Save the file to the requested desktop or use Jarvis' authorized operator file-transfer mechanism explicitly. Do not claim a local placement without filesystem confirmation.

---

**Final design rule:** One Jarvis, one server-owned execution truth, one policy gateway, one lineage, one coherent intelligent presentation ecosystem. Adapt the model interface to the model's actual capabilities. Let programs handle deterministic work, the client handle local interaction, and Jarvis spend intelligence where intelligence is needed.


## Appendix D — Model-Native Prompt Composition (source verification, 2026-12-08)

Tracking: side-8f240f73c7. This appendix contains a pinned-source audit and
recorded Jarvis section measurements. It is not a matched before/after
experiment or evidence of production savings.

The reference checkout at `/home/bs/refs/deepseek-harness` on CT105 was read at
revision `da0d9842537f4ce472691d53ad9467eaa5a0b0a8` using `git show` for the
following files. No harness or paid model request was executed.

| Pinned source | Verified finding | Limit of inference |
|---|---|---|
| `packages/bundle/web-app/presets/minimal.patch.yml:11–23` | Minimal sets a short software-engineer persona, `complete: true`, and `includeRuntimeContext: false`. | Configuration does not establish that Minimal wins benchmarks; that claim remains unverified. It also does not show the entire assembled prompt. |
| `packages/core/system-prompt/src/index.ts:190–244` | Allocated section positions include harness -1000, persona 0, PTC 800, bash 1000, SDK 5000, structured output 9900 and web 10100. Process-specific context has separate positions. | Deterministic ordering supports prefix reuse; actual provider cache savings are not measured here. |
| `packages/core/tool-registry-ptc/src/index.ts:179–192` | The registry owns the PTC and SDK sections; both depend on whether it is declared for the tool step. | This is conditional capability guidance, not a permanent replacement for identity. |
| `packages/core/tool-registry-ptc/src/ts-types.ts:250–337` | SDK guidance defines selective `inspect` output, dependency sequencing, error handling and overlapping independent reads. SDK declarations sort lexicographically by tool name. | The instruction alone does not prove execution isolation, authorization or measured token reductions. |
| `packages/subagent/tool-subagent/README.md:168–184` | Delegation guidance describes starting independent delegations together, doing useful work while they run and ending the turn when only waiting remains. Guidance is omitted when no delegation tool is callable. | This depends on the harness child-notification/resumption contract. Do not copy its waiting behavior into a different runtime without that contract. |

### Comparison with current Jarvis

`core/services/prompt_assembly_runtime.py` owns the turn cache wrapper, rather
than all prompt content. Its key includes session, latest user message,
provider, model, name and current tool scope. `prompt_contract.py` remains the
content builder. `prompt_assembly_telemetri.py` already labels assembled pieces
from their content, preserves assembly order and emits size/cache telemetry.
Use those existing measurements instead of introducing a second prompt ledger.

The candidate change is to attach operational guidance to the capability that
needs it and preserve stable ordering. Identity, personality, memory and policy
authority are outside this proposed relocation. Conditional guidance must use
the same authorized capability view as actual tool dispatch; prompt visibility
must never become an authorization mechanism.

### Outstanding measurements and acceptance

1. Recorded Jarvis prompt section counts, order, scope and provider/model are
   reported below from read-only production telemetry. These are size baselines,
   not a matched before/after comparison.
2. Compare repeated assemblies with unchanged capabilities and with one
   capability added/removed. Distinguish application cache reuse from provider
   prefix caching. Count exact bytes separately from character/token estimates.
3. Identify duplicated instructions by content and owning capability. Absence
   from one fixture cannot establish that a section is dead or never read.
4. Export an actual assembled DSH model request at the pinned revision, with
   secrets and user content excluded, without submitting a paid request.
   Compare the request to the source-derived expectations above.
5. Locate the Minimal benchmark dataset and results before repeating its
   ranking claim. Measure Jarvis before/after before proposing any relocation.

No prompt instructions or runtime switches are changed by this appendix.


### Recorded Jarvis assembly measurements (2026-12-08 follow-up)

Read-only SQLite measurements from `visible_prompt_turns.sections_json` on CT105;
no provider requests or prompt rebuilding on the live service. Only labels,
hashes, sizes and run metadata were exported, not section text. These are stored
built assemblies, not exports of the final outbound provider request.

| Mode / run | Recorded at (UTC) | Sections | Total characters | Sum of section characters | Separators |
|---|---|---:|---:|---:|---:|
| CHAT_MODE / `visible-97ac8289e9194f3fbe77da6c430c876f` | 2026-12-08T12:05:26.302063+00:00 | 67 | 120881 | 120749 | 132 |
| CODE_MODE / `visible-df434fddeb3e48e2b995edfe0ec9087e` | 2026-12-08T18:11:21.067898+00:00 | 82 | 124121 | 123959 | 162 |

The difference equals two newline characters between each pair of sections.
No duplicate full-section SHA appears within either snapshot. This does not
exclude duplicated instructions inside different sections, nor establish that a
section is unused. Snapshots are from different sessions/times and are not an A/B
comparison.

Selected chat measurements:

| Section | Characters |
|---|---:|
| `Du_er_i_CHAT_MODE_—_samtalen_er_rummet,_ikke_en_` | 32075 |
| `CHAT_MODE_tools:_exactly_the_native_read-only_re` | 281 |
| `Quick_Facts_(altid_gældende_—_tjek_her_FØR_du_le` | 17274 |
| `Curated_memory_index` | 6272 |
| `Mine_seneste_chronicle-entries_(kort_hukommelse)` | 900 |
| `🧭_Self-signals_(background_telemetry_—_data_abou` | 406 |
| `[AWARENESS]` | 1244 |
| `[AGENT_SMITH]` | 155 |

All section-level measurements are retained in the local evidence JSON. Mode is
identified by the recorded mode-section label. These observations satisfy the recorded section-size baseline for
side-8f240f73c7 and provide a
baseline for side-4c82ed83a4; they do not complete the latter's requirement for
matched before/after builds. The slim switch, compressions and per-block rollback
are not implemented here. Response length/round count effects, semantic
instruction deduplication and the pinned DSH outbound-request export remain
unmeasured. Protected identity and memory are unchanged.
