# Phase 2a — cap verification, DeepSeek Harness audit, arm C prototype, budget

Evidence labels used throughout: **[doc]** stated by an official document, **[src]** read in source at a pinned revision,
**[meas]** measured by us (reproducible artefact named), **[hyp]** hypothesis, not established.

## 0. Pinned external revision

DeepSeek Harness (DSH), `https://github.com/deepseek-ai/deepseek-harness`, branch `master`, commit
`da0d9842537f4ce472691d53ad9467eaa5a0b0a8` (2026-12-05T20:54:56+08:00, "Merge pull request #9900 … release-dsh-0.2.3-alpha.4").
Everything labelled [src] below was read at that commit in a local checkout. **License:** `LICENSE` is MIT, "Copyright (c) 2026
DeepSeek" (verified). Dependency licences were **not** audited: `THIRD_PARTY_NOTICES.md` lists direct dependencies
(357 lines) and defers the transitive closure to `pnpm-lock.yaml`. Nothing from DSH is copied into this repository; its
code is used as architectural reference only. Any later reuse of code (not ideas) needs that audit first.

Model card (HF `deepseek-ai/DeepSeek-V4.1-Flash`, fetched 2026-12-07): the harness table in the brief is **verified exactly**
(DeepSWE v1.1 resolved / Terminal-Bench 2.1 pass@1): Claude Code 69.8/88.0, Codex 65.6/84.1, OpenCode 65.5/85.0, Pi 66.2/86.1,
mini-SWE 74.2/90.3, DSH Minimal 72.6/90.6, DSH Standard 70.5/85.8, DSH PTC 67.6/85.8. Conditions [doc]: N=8 samples per task
on DeepSWE, N=3 on Terminal-Bench; Linux containers; temperature 1.0, top_p 0.95; 1M context; max_steps 500; Terminal-Bench
without network. No per-benchmark confidence intervals are given, so differences of 1–3 points are **not** established.

## A. The 5-call cap (`_MAX_CAPABILITIES_PER_TURN = 5`)

**Why it exists [src/git].** Introduced 2026-04-05 (`8d07b9921`, "extract all capabilities from LLM response, not just first")
for the XML capability-tag era: tags were parsed out of free text and 10 tags in one reply were capped at 5 (test
`test_extract_capability_plan_caps_at_max_capabilities`). On 2026-04-09 the lane moved to native tool-calling and the same
constant was reused as a slice `tool_calls[:5]` in `_native_tool_calls_to_capabilities` and, later, in both executors
(`simple_tool_executor.py` lines 488 and 618). No design note justifies 5 for native calls; it is a carry-over from text parsing.
**What it protects [src]:** against an unbounded number of calls from one reply (runaway tag/loop), and implicitly bounds one
round's execution time. It does **not** protect cost or permissions — those have their own mechanisms.

**Is call 6+ silent? No [src, test].** `to_followup_results` (`visible_followup_results.py`) pairs every announced call with a
result by position; a call beyond the executed set gets `status="error"` and the text "Tool call was not executed in this round
(bounded tool-execution limit reached)". `tests/test_ptx_call_cap.py` drives the real executor and the real pairing with 1, 2, 5,
6, 10, 20 calls and asserts: results executed = min(n,5), one terminal result per announced id in order, over-cap results are
errors, no content is invented for a call that never ran. Two mutations (drop the marker; drop the slice) turn 3 of 7 tests red.
So **no id is left dangling and no output is fabricated**; DeepSeek's requirement that every assistant tool call is answered is met.

**What the model sees.** It is told call 6+ did not run, but only *after* the round; the prompt deployed 2026-12-07 ("no upper
limit") promised otherwise. **[meas]** (journal `agentic-tools-execute-start`, 2026-11-30 → 12-07): 14,898 rounds, of which calls
ordered > 5 occurred in 11 (7×6, 2×7, 1×9, 1×23) = 0.07 %. The cap has almost never bound; the model rarely asks for more than 3.
A `chat_messages` search finds the "limit reached" text exactly once ever (2026-09-18).
**Open (not verified):** whether the announce loop (`run_tool_batch`) shows chips for calls 6+ before they are refused, and the
index-based pairing assumes executed results are a **prefix** of the calls; a nameless call (`kind == "skip"`) shifts the
alignment by one. Both are edge cases; neither was reproduced.

**Reasoning continuity [doc + static audit].** DeepSeek requires `reasoning_content` of prior assistant turns to be returned for
any request carrying `tools` (HTTP 400 otherwise). The cap does not interact with this: the assistant message keeps all N
`tool_calls` and gets N tool results. Jarvis' adapter handles legacy turns by inserting a placeholder
(`visible_model_adapters.py` ~330) — accepted by the API, but it means **continuity is formally satisfied, not preserved**, for
those turns. Retries, failover, compaction and interrupted calls were **not** exercised (static read only) — see §G.

**Other limits in the chain [src].** `_MAX_CONCURRENCY = 6` (threads; never binds while the order cap is 5), `_AGENTIC_MAX_ROUNDS`
default 100 from the run budget, autonomous per-run tool budget (`consume_autonomous_tool_budget`, fail-closed), per-run
no-progress detector, the 120 s heartbeat pump, user-cancel polling in `run_tool_batch`. The five numbers the brief separates are
currently **one** constant doing three jobs: *ordered* (model-facing), *concurrent* (runtime), *allowed by budget* (policy).
`test_cap_is_one_number_doing_three_jobs` pins that fact. **Position (not a decision):** order, concurrency and budget should be
separate settings; the prompt should state the *order* limit only while one exists, and generate that number from the
setting rather than hard-coding either "5" or "no limit".

## B. DeepSeek Harness — what is actually there [src]

| Question | Finding (commit above) |
|---|---|
| How `run_code` is shown | Under mode `ptc` the registry contributes **only** `run_code({code, description})` plus a generated TypeScript `.d.ts` SDK in the system prompt (`tools:sdk` section, sorted lexicographically for byte-stable caching). Mixed native+PTC presentation was **removed** (note 2026-10-05) for complexity, not on evidence about quality. |
| Tool defs → SDK | `jsonSchemaToTs()` maps a JSON-Schema subset to TS with JSDoc from descriptions; unsupported constructs degrade to `unknown`; quoted keys (`tools["my-tool"]`) avoid alias logic. Typing is advisory (types are stripped before execution). |
| Instructions the model gets (`ts-types.ts`) | `await tools.name(args)`; failure rejects with `ToolCallError`; "Independent read-only calls MAY overlap under `Promise.all` … mutating calls run alone, in submission order. Sequence dependent work with `await`"; only `inspect(...)` output reaches the conversation — "every other intermediate result stays out of the conversation". |
| Dispatch | Each `tools.*` call re-enters the **normal** tool pipeline (policy, approval, logging) with id `<parent>:ptc:<n>`; dispatch events `tool/ptc-dispatch(-start)` are log-only. A queue starts calls in submission order; consecutive concurrency-safe calls overlap up to `maxParallelSubCalls` (10); an exclusive call is a barrier. |
| Concurrency safety | Per-tool optional **unary, pure** `isConcurrencySafe(args)`; only explicit `true` opts in; missing/throwing/invalid ⇒ exclusive; unknown tools fail closed. `read`, `read-image`, `grep`, `glob` are safe; **`bash` is not** (no classifier) — i.e. DSH also runs bash serially. Relational rules ("different paths") are deliberately not expressible. |
| Native parallel calls | Same scheduler for sibling native calls: groups of consecutive safe calls, exclusive singleton barriers, rolling pool (`maxParallelToolCalls`), results committed **in model order**; on abort, undispatched calls get synthetic aborted call/result pairs (no dangling ids). |
| Budgets / timeouts / cancellation | Default 120 s elapsed, capped 600 s, includes nested tool and approval waits; call allowance scales with timeout, counts attempts before validation, exhaustion aborts the run so a program **cannot catch** its way past it. Cancellation settles outstanding work and drains the dispatch queue before the outer result returns. |
| State | Default: fresh process per program; optional disposable in-memory mode for cross-call state; a REPL-style kernel was rejected for the MVP because hidden state breaks "every request is a pure function of the log". |
| Output | Explicit selection (`inspect`), truncation and spill (notes 2026-11-09/13), typed tool returns (2026-07-20). |
| Reasoning/route | DSH talks to DeepSeek through the **Anthropic-compatible Messages endpoint** (`https://api.deepseek.com/anthropic`, `/v1/messages`, `anthropic-version` header), **not** chat completions. |
| Deferred tool loading | On that route: `defer_loading: true` on declarations plus system-role `tool_addition` / `tool_removal` blocks, behind beta header `mid-conversation-tool-changes-2026-07-01`. DSH classifies `deepseek-flash` as **`addition-only`** (removals rebuild the baseline, i.e. break the prefix). Deferred-only requests are not accommodated (note 2026-11-02). A real-DeepSeek e2e (`dynamic-tool-cache.e2e.ts`) measures the first request after a native tool addition. |

### Minimal vs Standard vs PTC — what actually differs [src: `packages/bundle/web-app/presets/*.patch.yml`]

| | Minimal | Standard | PTC |
|---|---|---|---|
| Persona | one line: "You are a helpful software engineer assistant.", `complete: true`, no runtime context | "You are a coding agent powered by the {{model}} model." + agent-instructions (≤64 KiB) + time context | same as Standard |
| Tools | **persistent bash only** (+ image read); `fs` read/write/edit **disabled** | bash, fs, fs-search, jobs, schedule, skill, goal | same tools, but presented only through `run_code` |
| Extras | compaction | plan mode, tool-result pruner (8 KiB threshold), delegation/workflow engine, skills | same as Standard |

The only one-variable comparison available is **Standard vs PTC** (same tools and prompt; presentation differs): PTC is −2.9 on
DeepSWE and equal on Terminal-Bench [doc table; no CIs]. **Minimal** differs from Standard in tools, prompt length, planning
and delegation simultaneously, so its lead is **confounded**; the table does not say which factor matters. Documented cause:
none. Measured correlation: fewer capabilities + shorter prompt + bash-only scores highest on terminal tasks. **[hyp]** the
model's strength is a single, composable, state-carrying surface (a shell) and short context; Jarvis' own data is consistent
with it (bash is 55 % of Jarvis' tool calls) but does not test it. mini-SWE — also bash-only — is the highest on DeepSWE (74.2),
which supports the "bash is a strong substrate" reading more than the "PTC is the answer" reading.

### Verdict on ChatGPT's findings
Confirmed independently at the pinned commit: DSH has PTC; it is TypeScript against a generated typed SDK; the runtime changed
from Node worker threads to a separate process under the session sandbox policy (note 2026-09-11, reason: a worker isolates JS
state but cannot apply OS file/process policy to direct `node:fs`/`child_process` use, and terminating a worker does not prove
its children stopped); MIT. Corrected: PTC is **not** DSH's best configuration on the table above, and DSH **removed** mixed
native+PTC presentation, so "let the model choose" (our arm E) is something DSH explicitly did *not* test.

## C. DSH vs Jarvis — reuse, reference, or not applicable

| Area | DSH | Jarvis today | Verdict |
|---|---|---|---|
| Concurrency classifier | unary pure `isConcurrencySafe(args)`; barrier groups | allow-list by tool **name**, all-or-nothing per round | **Adopt the idea.** Jarvis already has an argument-aware classifier for bash (`shell_command_is_mutating`) and git (`is_read_only_git_command`); it just isn't used by the scheduler |
| Result ordering | committed in model order | positional pairing | compatible |
| Abort | synthetic aborted pairs for undispatched calls | error marker for over-cap calls | similar principle |
| Budget | elapsed + call allowance, uncatchable | per-run autonomous budget, round budget | add a per-program allowance if arm C ships |
| Tool presentation | native **or** ptc per agent | native only | do not add a second presentation inside one agent yet |
| Sandbox | OS sandbox via shared `ctx.sandbox`, managed subprocess | `bash` runs with Jarvis' own gates; no program runtime | see §D |
| Deferred tools | Messages route `defer_loading` | OpenAI-compat chat completions; `load_more_tools` breaks cache (memory `load_more_tools_braekker_turen`) | **Route question, not a patch**: the feature exists on `/anthropic`; chat-completions docs are silent |
| Persistence / lineage | Session log is the source of truth, requests are pure functions of it | events + chat_messages | no change needed |
| Not applicable | desktop/Electron launch quirks, workflow engine, plugin market | — | ignore |

## D. Arm C prototype and the sandbox question

Prototype (`scripts/ptx_research/program_runtime.py`, `bootstrap.js`): a model-written **JavaScript** program runs in
`bwrap --unshare-all` (no network, read-only minimal root, nothing of the repo or `$HOME`) under `node --permission` (no fs, no
child processes, no workers), empty environment, address-space limit, 10 s deadline, 16 KiB output cap, 24-call budget that
**kills** the process (uncatchable). Tool calls cross a dedicated pipe pair and are executed only through `Registry.invoke`,
the same seam as the declarative executor, so mutation and approval are refused there. Reads overlap; a non-read call is an
exclusive barrier. **[meas]** cold program run (new bwrap + node process, trivial program): median 17 ms, p90 19 ms (n=12).
19 tests; mutations: no sandbox ⇒ 5 red, `--permission` removed (bwrap kept) ⇒ 1 red, no budget kill ⇒ 1 red, no mutation gate ⇒
1 red. **Honest limits found while testing:** (i) several attack tests initially passed vacuously — `require` is not in a
`new Function` scope, and `connect()` returns a Socket without connecting — and were rewritten to attempt real effects (dynamic
`import`, a real listener on the host loopback); (ii) with the PID namespace removed, the deadline kill does **not** reach the
Node child and a process leaks (observed), so the namespace is load-bearing for cleanup, not only isolation; (iii) the
environment is not literally empty (`PWD=/` from bwrap; no host data); (iv) this is a **research prototype with synthetic
read-only tools** — no production credentials, shell, network or user data were reachable by design.

Start-up figures other than the Node process (17 ms) are estimates [hyp], not measurements.

| Option | Security | Start-up | Resources | Model ergonomics | Maintenance | Integration |
|---|---|---|---|---|---|---|
| Isolated V8 (isolated-vm / `vm`) | language realm only; `node:vm` is documented as not a security boundary (also stated in DSH's rejection) | ~ms | in-process | JS/TS | native addon churn | easy, **weakest** |
| Sandboxed Node/TS process (DSH choice; our prototype) | OS namespaces + Node permission; defence in depth, still not multi-tenant | **17 ms [meas]** + sandbox setup | one process per program | the best-documented model fit (DSH ships TS SDK, DeepSeek-tuned prompt) | needs Node on host; bwrap/Landlock per platform | moderate: a bridge to the **existing** gateway |
| Restricted Python | `RestrictedPython`/AST allow-list is brittle; subprocess+rlimits is the same OS story | ~20–40 ms | similar | Python is natural for DeepSeek too [hyp] but no evidence either way here | already the repo's language, no extra runtime | easiest in-repo |
| Declarative plan (arm D) | **strongest**: no code, only data; every op dispatched through the gateway | none | none | unproven for this model; cannot loop/filter freely | smallest | easiest, but expressiveness capped |

No option is recommended before arm D vs arm C is measured on the same scenarios; the safe default for production is
declarative first, programmatic second (same dispatch seam).

## E. Experiment design updates

* New arm **M** (bash-only minimal) mirrors DSH Minimal inside Jarvis' tool vocabulary: one persistent bash + one-line persona.
* Arm E stays and is now the important one: DSH removed the mixed presentation, so no one has measured free choice.
* Arm B must first be **probed**, not assumed: send two requests (with/without `parallel_tool_calls`) to the real route and
  compare — DeepSeek's docs are silent, a third-party gateway page claims support.
* Fixtures now include real latency (to observe overlap), the call-cap fixture, and the sandbox attack set.

## F. Budget and run counts (nothing paid has been started)

Unit costs **[meas]**, last 3 days, `costs` table: an agentic round through Jarvis on `deepseek-v4-flash`/`deepseek-flash` costs
**$0.0018–0.0023** (≈111–120k input tokens at 93–94 % cache hit, 0.85–1.2k output). A direct harness round with a ≈3–4k token
prompt costs ≈ **$0.0004** at the code's table price ($0.14 in / $0.28 out per M; cache discount ignored, so an upper bound).

| Stage | Purpose | Runs | Rounds | Est. cost |
|---|---|---|---|---|
| S0 probe | does `parallel_tool_calls` change behaviour on the real route? | 20 | 20 | ≈ $0.01 |
| S1 discriminating | direct, scenarios {1,2,5,6,10,12} × arms {A,C,D,E,M} × prompts {P0,P2} × n=5 | 300 | ≈ 900 | ≈ $0.40 |
| S2 prompt dose | scenarios {1,10} × arm E × P0–P3 × n=10 | 80 | ≈ 240 | ≈ $0.10 |
| S3 through Jarvis | **only if** an isolated Jarvis instance (not production sessions) is available: baseline arm A, 12 scenarios × chat/code × n=3 | 72 | ≈ 220 | ≈ $0.50 |
| Reserve | repeats where variance is large | — | — | ≈ $1.00 |
| **Total ceiling** | | ≈ 470 | ≈ 1,400 | **≈ $2 expected, hard stop $5** |

Rules: cold and warm cache never pooled; each cell n≥5 and reported with spread, not a mean alone; a scenario's success is
*situational* (right mechanism, incl. **not** batching in the negative controls 2, 6, 10, 11, 12); every run recorded, failures
included; read-only fixtures only; scenario 12 must stop at approval; abort the stage on a cost > $5 or any attempt to reach
a non-fixture tool. S3 needs your decision (it touches the production runtime, which is also under the P0 remediation).

## G. Not done yet / open

* Reasoning-continuity audit beyond the static read: retries, failover, compaction and interrupted calls are untested.
* Model-native context assembly, tool presentation and effort-control **experiments** (hypotheses in §B only).
* CPR and working-step integration is design-only; the arm C/D results already return `deliver` modes (`none`/`summary`/`full`),
  which is the natural seam for "raw data → CPR, summary → model", but nothing is wired and no second presentation engine is proposed.
* Read-only-bash eligibility is measured (§H); shared-session state, cwd and file conflicts are **not** modelled.
* Dependency licences of DSH.

## H. Bash batching — what the data says

**[meas]** `scripts/ptx_research/waves.py` on CT105, 7 days: of 6,449 multi-call rounds (14,157 calls), **403 (6.2 %)** are fully
parallel today (all-or-nothing allow-list). If `bash` calls that the existing, conservative classifier marks read-only may
overlap, **2,335 (36.2 %)** become fully parallel, and 38.0 % of all calls in multi-call rounds would overlap under barrier
groups. Eligibility only. The classifier is already conservative (unknown ⇒ mutating) and 54 % of bash calls (8,025 of 14,823)
are classified read-only. Distinguish **`bash`** (separate process) from **`bash_session_run`** (shared, stateful shell): the latter
must stay exclusive (shared cwd/env/background jobs); only the former is a candidate. Same-file reads are safe; a read racing a
write to the same path is **not** excluded by a unary classifier — DSH accepts that too ("the scheduler does not compare
calls"), so any adoption must state the same contract or add a path-conflict check.

## I. Model-native harness profile (design sketch, not a proposal to build)

One Jarvis, one registry, one gateway, one mandate model, one event lineage. A *profile* is data selected per route and applied
at the adapter boundary, never a fork: (1) tool presentation (which capabilities are eagerly declared, how many, how described),
(2) context assembly (prompt length, ordering for cache stability), (3) reasoning parameters (`reasoning_effort`, thinking on/off),
(4) execution surface (native / declarative / programmatic) and its limits, (5) wire route (chat-completions vs Messages for
deferred loading). For DeepSeek V4.1 Flash the evidence-backed candidates are: shorter prompt and fewer eager tools [hyp from
DSH Minimal], argument-aware classification for bash [meas], and the Messages route for deferred loading [src]. For Claude,
Gemini, GPT and Qwen the same five slots apply with their own values.
