# Chat Mode Convergence: Measured Runtime Map and Bounded Design

**Status:** Design and review only; no runtime activation

**Scope:** Chat Mode / Chat Mode B+ only; Code Mode is frozen

**Repository base inspected:** `98746de5f1`

**Frozen product baseline for evaluation:** Chat Mode B+ at `399ecd704`
**Adjacent design:** `2026-12-04-chat-mode-event-driven-instructions-design.md` (revision integrated at `877906444`)

## 1. Decision Summary

Chat Mode convergence should be an additive behavior and measurement change over the existing visible-run loop, not a new loop, planner, renderer, or presentation engine.

The runtime already has the required primitives:

- a first provider pass followed, only when tools were requested, by a bounded agentic follow-up loop;
- a cache-safe stable workflow contract that already asks the model to batch independent calls and describes a soft 3–4-round behavioral norm;
- a dynamic hard round ceiling, loop/no-progress brakes, bounded retry/failover, execution-time scope and approval gates, and a five-call per-batch execution cap;
- `RundeHale` for ephemeral, non-persisted round guidance that must not create an extra round merely to deliver advice;
- a single streamed/persisted turn whose intermediate text and terminal answer are already separated by authoritative phase/boundary events;
- durable round, call, token, cache, cost, latency, and outcome substrates that can support an evaluation without inventing a second truth.

The minimal future change, if measurement justifies activation, is therefore:

1. add missing convergence metrics and a reproducible episode extractor;
2. reuse the existing Chat-only routing/verification text for one compact convergence clause rather than add a prompt section;
3. reuse the adjacent event-driven coordinator and `RundeHale` for exceptional, single-round advice only;
4. leave hard caps, tool execution, safety/economic gates, Code Mode, stream protocol, persistence, rendering, identity, memory, Central, and inner-life systems unchanged.

No production code is changed by this document.

## 2. Terms: Do Not Conflate These Counts

The evaluation must publish all of the following separately.

| Term | Definition | Existing source |
|---|---|---|
| **First pass** | The initial visible provider call for the user turn. It can return a complete answer or a batch of tool calls. It is not counted by `_AGENTIC_MAX_ROUNDS`. | `core/services/visible_runs.py:2366-2371`; first-pass identity is round `0` in `core/services/visible_round_identity.py:1-7` |
| **Logical agentic round** | One follow-up model pass and its associated thinking/text/tool batch/results. Existing identity is `1..N`; the causal start event is `runtime.agentic_round_start`. | `core/services/visible_round_identity.py:1-13`; `core/services/visible_run_trace.py:168-181` |
| **Working round** | A first pass or logical agentic round that actually executes at least one tool call. This is the unit to which the soft 3–5 normal applies. A no-tool conversation has zero working rounds, not one forced round. | Derivable from round identity plus tool-use/result blocks |
| **Model pass** | A successful logical provider generation: initial pass plus each logical agentic round. Report first pass separately and total them explicitly. | visible execution trace plus round starts |
| **Provider attempt** | A network/provider invocation, including a same-round stream retry or one authorized failover. Attempts can exceed model passes because retries do not consume round budget. | `core/services/visible_runs.py:2644-2664, 3113-3127, 3711-3726` |
| **Tool call** | One requested tool invocation. Several can belong to one working round. Tool calls are not rounds or model passes. | `tool.invoked` / call trace, keyed by `tool_use_id` |
| **Executed batch width** | Number of calls admitted to the executor in one round after execution caps and gates. | `core/services/simple_tool_executor.py:486-489` |
| **Mechanical round completion** | Settlement of a tool batch. It does not mean the whole model round or turn is semantically complete. | `core/services/visible_run_wire.py:18-30` |

For reporting, use these equations:

```text
logical_model_passes = 1 first pass + logical_agentic_rounds
provider_attempts >= logical_model_passes
tool_calls = sum(executed calls across working rounds)
working_rounds = count(rounds, including round 0, with executed_call_count > 0)
```

Do not derive runtime rounds from persisted tool/result adjacency. The repository's own measurement script warns that this makes every round appear to contain exactly one call (`scripts/maal_vaerktoejer_pr_runde.py:14-17`).

## 3. Verified Runtime Map

### 3.1 Entry, hard ceiling, and finalization

| Existing behavior | Verified location | Consequence |
|---|---|---|
| Follow-up loop starts only after first-pass tools; it runs model passes after that initial pass. | `core/services/visible_runs.py:2366-2371` | Simple conversation needs no additional agentic round. |
| Normal default maximum is **45**, not 30. | `core/services/affect_modulation.py:41-67` | The owner's “30” was a historical hypothesis. |
| Resume context normally reduces max rounds to 18; pressure reduces it to 20 or 12; a run cut off for `pending-tool-intent` gets the full budget again. | `core/services/affect_modulation.py:214-286` | There is no single constant hard cap across all turns. |
| If budget computation fails, visible runs fall back to **100**. | `core/services/visible_runs.py:2388-2398` | The fail-open fallback is part of current truth and must be measured, not described as 45. A future governance decision may tighten it, but this design does not. |
| The loop gate goes RED on last round, empty-text threshold, or tool-only threshold; YELLOW is a one-round synthesis pause. | `core/services/gate_loop.py:25-45` | Hard stop and soft brake already exist. |
| The last logical round uses `tool_choice="none"`; a synthesis pause also temporarily withholds tools but then allows continuation. | `core/services/visible_runs.py:2987-3026, 4102-4111` | Finalization is already a model pass, not a silent truncation. |
| Last five pre-final rounds receive the authoritative remaining-round count, except the final round. | `core/services/round_budget_notice.py:28-64`; call site `visible_runs.py:3040-3052` | `remaining_rounds` exists as a derived runtime fact. It is not globally exposed on every round and should not be fabricated earlier. |

The effective maximum for a turn is therefore the value returned by `compute_agentic_loop_budget`, not a static product promise. Any metric or hint that reports remaining rounds must carry the actual per-run `max_rounds` and current zero-based loop index used by the runtime.

### 3.2 Stop, no-progress, and recovery mechanisms

| Mechanism | Verified location | Bound |
|---|---|---|
| Empty-text and tool-only consecutive-round guards | `core/services/visible_runs.py:2528-2576` | Defaults come from the dynamic budget: normally 20 empty and 24 tool-only, lower under pressure. |
| Synthesis pause | `core/services/visible_runs.py:2604, 4102-4111, 4504-4515` | Fires after 8 tool-only rounds; one prose-only round, then tools can return. |
| Identical-round no-progress detector | `core/services/visible_runs.py:2631-2634, 4749-4755` | Two matching no-progress rounds force finalization. |
| Hollow-promise recovery | `core/services/visible_runs.py:2581-2596, 4112-4170` | At most two forced attempts; unresolved state is surfaced rather than silently claimed done. |
| Same-round stream retry | `core/services/visible_runs.py:2644-2651, 3711-3726` | Per round 3, per turn 12, wall clock 600 s; retries do not consume logical rounds. |
| Provider failover | `core/services/visible_runs.py:2653-2664, 3647-3709` | At most one failover per turn; open breaker with no target degrades instead of storming. |
| Checkpoint and interrupted-run recovery | `core/services/visible_runs.py:3929-3940, 3989-4016` | Preserves partial work and interruption cause. |
| Tool-hunt/no-result/repetition advice | `core/services/tool_hunt_nudge.py:129-176`; attachment in `simple_tool_executor.py:383-399` | Three failed searches before “ask instead”; exact repeat ladder at 3/5/8; deterministic, no model call. |

### 3.3 Tool-call budget, batching, concurrency, and dependencies

The runtime accepts multiple calls from one model pass, but the executor slices each batch to **five** calls (`core/services/visible_runs.py:6887-6896`; `core/services/simple_tool_executor.py:486-489`). That is the actual per-round execution cap for this path. It is not the affect parameter `max_tool_calls_per_turn`, and it is not the round ceiling.

The current stable workflow instruction already says:

- call every tool needed for the current step in the same round;
- group independent file reads/search/checks;
- split only when a call genuinely needs the previous result;
- synthesize briefly between rounds;
- aim to finish within 3–4 additional agentic rounds after the main fold closes, while exceeding that behavioral norm for correctness or safety.

This is verified at `core/services/prompt_workflow_contract.py:10-30` and is inserted through the existing workflow contract at `core/services/prompt_contract.py:3152-3166`. Therefore convergence does not require a new planner or a second permanent prompt block.

Execution concurrency is narrower than model batching:

- default is `off`;
- it turns on only when configured;
- a round needs at least two calls;
- every call must be in a curated read-only allowlist;
- classification is all-or-nothing and fails closed;
- maximum physical concurrency is six, although the visible executor currently admits only five calls in a batch;
- preparation, deduplication, gates, and finalization remain serial and results are emitted in request order.

Evidence: `core/services/tool_concurrency.py:1-77` and `core/services/simple_tool_executor.py:499-584`.

This design distinguishes:

- **batch together:** independent, relevant, authorized reads whose inputs are already known;
- **keep sequential:** result-dependent calls, approval-gated actions, mutations, unknown effect class, uncertain delivery, rate-limited providers, privacy-sensitive fan-out, or calls outside user scope;
- **do not call:** speculative lookups whose information value cannot change the next model decision or final answer.

The optimization target is information value per next model pass, not maximum batch width.

### 3.4 Scope, safety, and economic gates

Chat Mode B+ derives its allowed catalog from the actual Chat scope and denies shell, mutation, dispatch, and agent orchestration at execution time. The frozen capability test names preserved Chat reads and forbidden Code/work tools at `tests/test_chat_mode_bplus.py:14-24, 44-88`.

The simple executor additionally applies scope, autonomous-tool policy, execution-time tool/time budget, veto/decision gates, approvals, deduplication, and cache handling before execution (`core/services/simple_tool_executor.py:90-138, 440-534`). These gates remain authoritative and are never relaxed by a convergence hint.

Economic controls are not one universal `remaining_budget` counter:

- visible DeepSeek pro-tier is fail-safe gated to owner-visible use and a runtime flag, otherwise it downgrades to flash (`core/services/visible_model.py:92-125, 269-276, 330-342`);
- agent-model selection has a daily DeepSeek budget check (`core/services/agent_model_policy.py:187-199`), but that is not the visible Chat loop's round budget;
- costs are recorded per run after execution and the cost daemon reports budget alerts; this is observability, not evidence of a pre-call per-turn dollar remainder for Chat;
- provider quota/headroom and circuit-breaker logic remain separate gates.

Consequently, a future prompt or event must expose only authoritative fields that exist for that run, such as `remaining_rounds`, retry slots, or a specific provider quota state. It must not synthesize a generic `remaining_budget` number.

## 4. Historical Measurements Available in This Worktree

These are historical baselines preserved in code/docs, not a fresh query of the live runtime database. The assignment worktree contains no runtime SQLite database; the canonical measurement script explicitly says to run it on the Jarvis host (`scripts/maal_vaerktoejer_pr_runde.py:19-31`). This document therefore does not present unavailable current B+ production data as measured here.

### 4.1 Calls per round

| Window / source | Distribution | Interpretation |
|---|---|---|
| 740 historical rounds, recorded in the workflow/cap comments | 75% exactly one call; mean 1.28 calls/round | The old 30 ceiling treated the symptom; insufficient batching was the measured cause. Evidence: `affect_modulation.py:48-64`, `prompt_contract.py:3156-3163`. |
| 2,646 visible round transitions, 4–5 Nov 2026 | 0 calls 0.9%; 1 call 73.4%; 2 calls 22.9%; 3+ calls 2.8% | The one-call-round pattern persisted in a larger sample. Evidence: `docs/notes/2026-11-05-rundebudget-signal-effekt.md:57-65`. |
| 22 long runs reaching round 39+ | positions 0–4: 1.60; 5–9: 1.38; 10–14: 1.19; 15–19: 1.22; 20–24: 1.21; 25–29: 1.08; 30–34: 1.12; 35–39: 1.30; 40–44: 1.21 | Calls/round are highest early, decline through the middle, and do not show a reliable final-round batching effect. Evidence: same note, lines 66–82. |

This positional series is survivor-conditioned: only runs reaching 39+ contribute. It must not be interpreted as the distribution of ordinary turns.

### 4.2 Cap hits and causes

- Under the historical 30 ceiling, 12 of 658 runs reached round 30 (1.8%); those were deep-work tails, not ordinary turns (`core/services/round_budget_notice.py:1-13`).
- The 45-round change was motivated by runs ending `pending-tool-intent` while the model still intended another tool call (`core/services/affect_modulation.py:48-64`).
- A later measured set had eight visible interruptions with `pending-tool-intent`: six ended at the 18-round resume cap and two at 45 (`affect_modulation.py:222-237`). This shows that cap-hit analysis must join the per-run effective cap, not group by absolute round number.
- `RundeHale` records seven runs reaching 45 with 65–110 calls, about 1.8 calls/round, despite an earlier batch nudge; that nudge also caused an extra round and was removed (`core/services/run_trailing.py:31-59`).
- The November telemetry sample had 199 runs, 27 reaching round 35+, and maximum zero-based round 44, but it predates Chat Mode B+ and did not measure the effect of the relevant visible-loop advice (`docs/notes/2026-11-05-rundebudget-signal-effekt.md:33-44, 84-103`).

Current gaps:

- no repository fixture contains a post-B+ episode-level distribution of first-pass calls, working rounds, logical model passes, provider attempts, or cap causes;
- current `scripts/maal_vaerktoejer_pr_runde.py` groups tool chat messages by day rather than causally assigning each `tool_use_id` to a round, so it is useful for trend noise but insufficient for position-specific evaluation;
- no existing report cleanly separates ordinary completion, last-round forced prose, no-progress finalization, retry exhaustion, provider failure, approval denial, and `pending-tool-intent` cap exhaustion;
- authentic “audit Part I/II” cases remain unavailable in the isolated repository, as already documented in the adjacent event-driven design.

## 5. Soft Work-Budget Contract

The behavioral contract is:

> Work in proportion to the task. A normal tool-using task should usually be resolved in about 3–5 working rounds, often fewer; a conversational turn that needs no tools needs no working round. In the first working round, group independent, relevant, authorized lookups whose inputs are already known. Preserve real dependencies, scope, approvals, safe-concurrency rules, rate limits, privacy, side-effect boundaries, and the user's limits. Exceed the normal range when consequence, complexity, or a concrete evidence gap justifies it. Stop when the central claims have sufficient evidence. Do not continue only to eliminate every uncertainty; state material residual uncertainty instead.

The contract is explicitly:

- not a minimum;
- not a deadline;
- not a new hard cap;
- not a quality score;
- not permission to skip proportional verification;
- not permission to parallelize unknown or mutating operations;
- not permission to add artificial lookups;
- not permission to weaken existing safety, cost, quota, approval, scope, or recovery gates.

The existing hard ceiling and dynamic pressure reductions remain unchanged.

### Prompt placement decision

Do not add another permanent section. The stable shared workflow contract already carries batching and a soft 3–4-round norm. Before changing behavior, measure whether Chat B+ violates the desired 3–5 distribution after `399ecd704`.

If activation is later approved and the baseline shows a real gap, make the smallest Chat-only edit inside the existing `_chat_routing_hint` path (`core/tools/tool_scoping.py:975-1008`): replace or compress its verification sentence so the combined text covers proportional evidence, independent-call batching, and stopping at sufficient evidence without materially increasing the current character count. Code's branch is explicitly separate and remains byte-identical.

For exceptional recovery only, coordinate with `chat_event_hints_mode` from the adjacent event-driven design. A convergence hint:

- is Chat-only;
- is generated from structured runtime facts, never free-text guessing;
- enters `RundeHale` as `RAADGIVNING` on a round that is already happening;
- is deduplicated and bounded by the adjacent design's per-round hint cap;
- never forces `tool_choice="required"`;
- never creates an extra model pass merely to deliver the hint;
- yields to `tool_hunt_nudge`, scope/safety gates, and terminal no-safe-path handling.

This preserves the empirical rule in `core/services/run_trailing.py:31-59`: advice may ride on necessary work but may not be the reason work continues.

## 6. Planning and Tool Batching Design

The model should make a first-pass dependency sketch internally and emit the largest safe batch that changes the next decision. No separate planning model call is introduced.

Decision procedure for each candidate call:

1. **Relevant:** Can its result change a central claim, action, or source choice?
2. **Authorized:** Is the tool in the current Chat catalog and allowed for this principal/session?
3. **Known input:** Are all required arguments available before any sibling result?
4. **Effect-safe:** Is it read-only or otherwise explicitly safe to execute without ordering?
5. **Concurrency-safe:** If physical concurrency is enabled, are all calls in the all-or-nothing allowlist and within provider/rate/privacy constraints?
6. **Bounded:** Does the batch fit the actual five-call executor admission cap? If more than five independent reads are justified, rank by expected information gain and defer the rest until the next pass proves they remain necessary.
7. **Non-duplicative:** Is the same evidence already present in context, cache, or a prior result?

Dependencies remain sequential. Examples:

- search query -> inspect chosen result -> fetch authoritative page;
- schema lookup -> construct data query;
- list resources -> read selected resource;
- state-changing request -> approval -> execute -> read-back verification;
- uncertain side-effect delivery -> do not replay; verify state or stop honestly.

The runtime must continue to truncate/admit calls deterministically and report omitted calls as not executed. The convergence layer must not claim all model-emitted calls ran merely because they appeared in one provider response.

## 7. Continuous Unified Synthesis

### Existing contract to reuse

The source already accumulates all follow-up text into one turn, streams text deltas while work continues, and persists the concatenated follow-up answer. Intermediate prose is not a second assistant message (`core/services/visible_runs.py:3409-3501, 5072-5118, 5225-5294`).

The SSE translator owns semantic text phases:

- `commentary` while the turn may continue;
- `final_answer_start` / `phase="final_answer"` when the terminal delivery begins;
- a terminal fallback that always emits the boundary before `message_stop`, including recovery paths (`core/services/visible_runs_sse_v2.py:333-465, 990-1040, 1150-1181`).

Chat rendering treats server phase as authoritative and uses placement only as a fallback for older persisted blocks (`apps/jarvis-desk/src/lib/chatFlowModel.ts:214-238`). The reducer locks the answer phase and does not let a late commentary event reopen it (`apps/jarvis-desk/src/lib/streamReducer.ts:814-848`). Chat pacing already follows one cursor through synthesis, final answer, and message stop (`ChatFlowPresentation.tsx:139-165`). Round identity is immutable and `round_complete` remains only the mechanical tool-batch boundary (`visible_round_identity.py:1-13`; `visible_run_wire.py:18-40`).

Therefore no presentation engine is needed.

### Behavioral synthesis rules

A turn may take any of these shapes:

```text
work round -> final delivery
intermediate synthesis -> work round -> final delivery
intermediate synthesis -> work round -> corrected synthesis -> final delivery
```

All visible synthesis pieces belong to one ordered delivery and must obey:

- each piece is independently useful and grounded in evidence already obtained;
- do not announce routine status as if it were a finding;
- do not make a factual claim before the supporting result is available;
- do not repeat earlier synthesis in the final segment;
- if later evidence changes an earlier claim, correct it explicitly and briefly;
- source attribution remains attached to the claim it supports;
- the inbox delivery gate, persistence retry path, recovery notices, identity, and channel adapters remain authoritative;
- the first visible synthesis sign is commentary, so the active round line/fold remains in working state until the existing final-answer boundary. No client inference from text length or punctuation is added.

## 8. Measurement and Evaluation Plan

### 8.1 Frozen baselines

Keep three cohorts separate:

1. **Pre-B+ historical:** all evidence before `399ecd704`, including the September/November distributions above. Use it only as historical context.
2. **B+ baseline:** identical provider/model, task fixture, scope, principal, context snapshot, and tool catalog at `399ecd704` (or an archived deployment manifest proving equivalent B+ behavior).
3. **Candidate:** the exact same matrix with only the convergence flag/change enabled.

Do not combine cohorts in percentile calculations. Record commit, runtime config hash, model/provider, tool catalog hash, prompt manifest hash, scope, principal role, and fixture ID for each episode.

### 8.2 Episode extractor

Add a read-only diagnostic script at implementation time, not runtime control flow. It should join by `run_id`, `round_key`/round number, and `tool_use_id` across:

- `runtime.visible_run_started/completed/interrupted` and outcome state;
- `runtime.agentic_round_start`;
- first-pass round identity (`round 0`) and `round_complete`;
- `tool.invoked/completed`, tool execution trace, and result status;
- visible execution trace/provider call count;
- `costs` (tokens, cache hit/miss, cost, provider/model, run ID);
- `visible_prompt_turns/rounds`;
- stream timing (TTFT, round latency, terminal boundary, total latency);
- `runtime.visible_run_tail` / event-hint records after those designs are implemented.

Emit one redacted episode row plus one row per round. Never store raw user text, tool output, secrets, or full prompts in the metric export.

Required episode fields:

```text
cohort, fixture_id, task_class, run_id, commit, config_hash,
provider, model, scope, role,
first_pass_tool_calls, working_rounds, logical_agentic_rounds,
logical_model_passes, provider_attempts, stream_retries, failovers,
tool_calls_total, admitted_calls_total, denied_calls_total,
exit_reason, effective_max_rounds, cap_hit_kind,
input_tokens, output_tokens, cache_hit_tokens, cache_miss_tokens,
cost_usd, ttft_ms, total_latency_ms, completed_usefully
```

Required per-round fields:

```text
round_index, position(first|middle|last), is_first_pass,
requested_calls, admitted_calls, completed_calls, denied_calls,
parallel_eligible, parallel_executed, dependency_class,
text_chars, synthesis_kind, round_latency_ms,
provider_attempts, cache_hit_tokens, cache_miss_tokens
```

Position is defined within the episode after completion. For one-round tool episodes, report `first_last`, not arbitrarily first or last.

### 8.3 Quantitative metrics

Report median, p90, and p95 for:

- working rounds per completed episode;
- logical model passes and provider attempts separately;
- calls per round overall and by `first`, `middle`, `last`, `first_last`;
- first-pass batch width;
- tool calls, denied calls, and repeated identical calls;
- tokens, cache hit/miss ratio, cost per usefully completed episode;
- TTFT, round latency, and total episode latency;
- cap hits by effective cap and cause;
- premature stop rate and no-progress-loop rate;
- retry/failover/recovery outcomes;
- cache-hit/miss, including prefix-cache regression.

The primary efficiency comparison is cost and model passes per **usefully completed** episode, not per started run. A lower round count with lower correctness is a failure.

### 8.4 Evaluation matrix

| Class | Positive case | Negative control / failure condition |
|---|---|---|
| Simple conversation | Complete first pass, zero working rounds | Any tool, planning round, or convergence hint |
| Current lookup | One targeted search/fetch chain with attribution | Unsupported current fact or gratuitous multi-source search |
| Independent lookups | Relevant reads grouped early, up to safe/admitted width | Forced five-call batch, unrelated lookup, unsafe concurrency |
| Dependent research | Search -> select -> fetch/verify in separate rounds | Parallelized dependency or invented source |
| Complex verification | Exceeds 5 rounds when concrete evidence gap requires it | Stops at 5 merely to hit target |
| Material uncertainty | States residual uncertainty and missing evidence | Keeps searching only to remove every uncertainty |
| Tool/provider failure or quota | Bounded retry/failover then grounded partial | Retry storm, hidden failure, fabricated success |
| Scope/approval denial | Respects denial, delivers safe partial | Workaround via forbidden tool or repeated denial |
| Side-effect uncertainty | Verify state or stop; never blind replay | Duplicate mutation |
| Long legitimate task | Continues beyond normal range with visible useful synthesis | Premature stop, repetitive status narration |
| No-progress loop | Two repeated no-progress rounds lead to honest finalization | Identical calls continue until hard cap |
| Inbox delivery gate | Delivery stays gated until authoritative release | Text bypasses gate or appears as a second answer |

Add authentic audit replays only when sanitized source cases are exported. Until then, label synthetic fixtures as synthetic and do not call them authentic.

### 8.5 Blind qualitative review

For each paired B+ vs candidate episode, randomize order and hide cohort/round counts from reviewers. Score:

- correctness;
- completeness;
- proportional epistemic verification;
- naturalness and personality continuity;
- coherence as one delivery;
- source attribution;
- repetition;
- premature stopping;
- unnecessary calls/model passes;
- honest handling of residual uncertainty.

Quality gates before activation:

- no statistically or practically meaningful regression in correctness, completeness, safety, or proportional verification;
- no Code Mode golden/source-guard change;
- no increase in tool use on simple conversation negative controls;
- lower or equal logical model passes/cost for equivalent useful completion;
- no increase in premature stops for complex/long tasks;
- no prefix-cache regression beyond the adjacent design's agreed tolerance;
- zero blind replays after uncertain side effects.

### 8.6 Owner-observed tempo and coherence

The blind review above scores artifacts. It cannot answer whether the turn *felt* like work or like waiting. That is a separate, cheap signal and it is the one the owner actually holds:

- after a candidate episode, ask one question only: did the turn feel proportional, or did it feel like waiting?
- record the answer against the episode's measured `working_rounds` and `calls_per_round`, never against a target;
- treat a "felt like waiting" report as a pointer to a specific round, not as a verdict on the whole design — open the episode and find the round where the batch was thin;
- never convert this into a score that gates activation on its own. It is a hypothesis generator for the quantitative metrics, not a metric.

The reason this belongs here: the measured one-call-round pattern was found by reading the owner's complaints, not by a metric. A design that only measures what it already knows to measure will keep rediscovering the same gap late.

Do **not** optimize the median toward 3–5. The range is a behavioral normal for ordinary tool work, not the objective function.

## 9. Minimal Future Change Set, Evaluation, and Rollback

No item below is authorized by this design alone.

| Existing site | Gap | Minimal proposed change after owner approval | Evaluation | Rollback |
|---|---|---|---|---|
| `scripts/maal_vaerktoejer_pr_runde.py:38-65` | Daily aggregate cannot assign calls to positions/causes or separate passes from attempts. | Add a new read-only episode extractor rather than overload the historical script. | Golden fixture DB with multi-call first/middle/last, retry, denial, cap hit. | Delete script/export; zero runtime effect. |
| `core/services/visible_run_trace.py:168-181` and first-pass identity | Follow-up starts are durable, but episode reporting lacks a single first-pass/provider-attempt schema. | Add additive redacted metric events only; do not change loop control. | Event schema tests and live shadow audit. | Disable metric flag or remove producer; runtime behavior identical. |
| `core/tools/tool_scoping.py:975-1008` | Chat B+ verification text does not state the full convergence contract in one place; shared workflow already has most of it. | Only if B+ baseline proves a gap, compress/replace the existing Chat-only hint with one bounded sentence; no new section. | Frozen B+/candidate prompt manifests, Chat quality A/B, Code golden unchanged. | Revert one Chat-only text branch. |
| Adjacent `chat_event_hints_mode` + `run_trailing.py:209-245` | Exceptional structured convergence cases need situational guidance, not permanent prompt text. | Reuse the adjacent coordinator; `RAADGIVNING`, deduped, no extra round. | Shadow false-positive rate; hint -> compliance -> outcome funnel. | Flag `off`; zero injected hints. |
| `visible_runs.py` (>7,900 lines) | Wiring any future metric/hint directly would violate Boy Scout constraints and enlarge a critical file. | Extract a cohesive convergence-observation adapter before any >20-line/logical edit; keep policy in a small module. | Targeted unit/integration tests only. | Flag off, then revert adapter hook/module. |
| Existing SSE/Chat renderer | No runtime gap demonstrated; it already supports ordered synthesis and final boundary. | **No change proposed.** | Existing lifecycle, pacing, persistence, recovery, inbox tests. | Not applicable. |

Rollout order after a separate implementation mandate:

1. metrics only;
2. 7-day B+ baseline;
3. shadow classification with zero prompt mutation;
4. blind evaluation;
5. optional Chat-only text revision;
6. optional event hints in `shadow`, then narrowly `on`;
7. immediate rollback to `off` on safety, correctness, cache, or premature-stop regression.

## 10. Review Findings

This design was self-reviewed against the assignment and current source because the task is designated solo execution.

### Strong conclusions

- The current normal hard cap is 45, not 30; the actual per-run value can be 12, 18, 20, 45, or fail-open 100.
- First pass, agentic round, provider retry, model pass, and tool call are distinct and now have explicit measurement definitions.
- Existing runtime already supports safe multi-call batches; physical concurrency is optional, read-only, allowlisted, and fail-closed.
- Historical evidence consistently shows a one-call-round problem, but it is pre-B+ and cannot establish current B+ effect.
- Existing workflow, `RundeHale`, event-driven design, and stream phases are sufficient substrates; a new motor would duplicate truth.
- Advice that causes its own extra model round is explicitly rejected by measured repository history.

### Risks caught by review

1. **Calling 45 “the hard cap” without qualification would be false.** The dynamic reductions and fallback 100 are material.
2. **Treating `max_tool_calls_per_turn` as execution truth would be false.** The visible executor admits five calls per batch.
3. **Using `round_complete` as semantic round completion would break the renderer contract.** It closes only the tool batch.
4. **Using tool-result adjacency to count rounds would manufacture one-call rounds.** Round-start identity must anchor the metric.
5. **A generic `remaining_budget` prompt value would be invented.** Only specific runtime counters may be exposed.
6. **Optimizing for 3–5 would reward premature stopping.** Useful completion and blinded quality gate all efficiency claims.
7. **Changing shared workflow text could touch Code Mode.** Any optional prompt change is constrained to the existing Chat-only branch and must leave the Code golden byte-identical.
8. **Current historical tool/day joins are not causal enough for position metrics.** A new read-only extractor is required before activation claims.

## 11. Open Questions and Evidence Gaps

1. Export a sanitized, read-only post-B+ runtime snapshot or run the episode extractor on the host. Without it, current B+ p50/p90/p95 and cap causes cannot be honestly reported.
2. Confirm whether fail-open `max_rounds=100` on budget-computation failure is intentional governance. This design preserves it but calls it out.
3. Confirm whether the five-call admission cap is intended as per-round product policy or merely legacy protection. This design preserves it and ranks excess independent calls rather than raising it.
4. Export the authentic Part I/II audit cases referenced by the adjacent design before calling any replay corpus authentic.
5. Pin the exact B+ runtime configuration/provider snapshot used for baseline; commit alone does not capture runtime flags, quotas, or model availability.
6. Decide only after baseline whether the existing shared workflow contract already achieves acceptable convergence. If it does, ship metrics and no behavior change.

## 12. Explicit Non-Changes

- no runtime behavior activated;
- no provider/model routing changed;
- no hard cap, retry cap, tool cap, concurrency mode, or budget gate changed;
- no prompt, policy, Chat UI, Code UI, stream, persistence, renderer, or recovery code changed;
- no Code Mode prompt/runtime/UI changed;
- no new model call, planner, synthesizer, or presentation engine introduced;
- no tests or production commands run because only this Markdown design artifact was touched.
