# Natural programmatic tool execution — phase 1 report

Status: **phase 1 complete; phase 2a complete** (see [phase2a-report.md](phase2a-report.md): cap verification, DeepSeek
Harness audit at a pinned commit, sandboxed arm C prototype, budget). No model experiments have been run, no production
change was made, nothing is deployed. The paid stages (budget in phase2a §F, ≈ $2 expected, $5 hard stop) need an explicit go.

## 1. What the evidence supports so far

| Claim | Status | Evidence |
|---|---|---|
| The model emits several tool calls in one response through Jarvis' current route | **Measured** | 6,460 of 15,434 tool-calling rounds (41.9 %) had 2+ calls over 7 days (`baseline-7d-ct105.json`) |
| Batches are small | **Measured** | 85 % of multi-call rounds are exactly 2 calls; 3→736, 4→187, 5→51, 6→1 |
| Most multi-call rounds do not run in parallel | **Measured** | only 402 of 6,460 (6.2 %) contain only allow-listed read-only tools; `bash` blocks 4,365 rounds, `bash_session_run` 793, `edit_file` 481 |
| Native parallel tool calling is *documented* by DeepSeek | **Not supported by the docs** | tool-call and thinking-mode guides do not mention a `parallel_tool_calls` parameter or multiple calls per message either way (silent, not forbidden) |
| DeepSeek V4 Flash can do programmatic tool calling / code-as-orchestration | **Unknown** | not tested; no provider feature exists for it — it would be a Jarvis-side tool |
| Prompt strength changes batching | **Unmeasured** | the 7/12 prompt changes were deployed 17:35 and 18:00 CET; the daily monitor now tracks the bash→bash chain share |

## 2. Layer separation (what is model, provider, adapter, runtime, prompt)

1. **Model capability** — V4.1-Flash is served for the names `deepseek-flash` / `deepseek-v4-flash` / `deepseek-chat`
   (verified against `/models` on 1/10-2026, see `core/services/deepseek_modelnavne.py`). Production config:
   `visible_model_provider=deepseek`, `visible_model_name=deepseek-flash`, thinking via request params
   (`fast` → disabled, `think` → `reasoning_effort=high`, `deep` → `max`).
2. **Provider API** — OpenAI-compatible chat completions; tool use works in thinking mode; for requests with `tools`,
   `reasoning_content` must be passed back in all later requests or the API returns 400 (documented). `strict` function
   schemas exist only on the `/beta` base URL. `parallel_tool_calls` is not documented (a third-party gateway page lists
   it for V4 Flash; that is the gateway, not DeepSeek). **Jarvis never sets it** (`grep parallel_tool_calls` → no hits),
   so arm B (explicit native parallel) is not "off" today — it is "provider default".
3. **Jarvis adapter** — `visible_model_adapters.py` (openai-compat streaming path) + `cheap_provider_runtime_adapters.py`.
4. **Jarvis execution runtime** — see §3.
5. **Prompt** — `prompt_sections/code_mode.py` rule 14 and `chat_mode.py` `_CHAT_FLERE_KALD*`.

## 3. Existing architecture (read from the code at `origin/main`)

| Piece | Where | What it does |
|---|---|---|
| Round executor | `core/services/simple_tool_executor.py` `_execute_simple_tool_calls` | prepares calls single-threaded, then runs sequentially or in a thread pool |
| Concurrency policy | `core/services/tool_concurrency.py` | **allow-list, all-or-nothing**: a round runs in parallel only if *every* call is a known read-only tool; cap 6 threads. Mode `on` in production (`runtime.json: tool_concurrency_mode=on`) |
| Per-turn cap | `core/services/visible_runs.py:6893` `_MAX_CAPABILITIES_PER_TURN = 5`; executor slices `tool_calls[:5]` | calls 6+ in one response are **not executed** |
| Gateway | `core/tools/tool_execution_gateway.py` | schema contract, chat-scope gate, restart guard, lifecycle hooks, observation |
| Batch pump | `core/services/visible_tool_exec.py` `run_tool_batch` | announce → execute → heartbeat; plan-mode and `PreToolUse` hooks; stop is honoured within 1 s |
| Discovery | `load_more_tools`, `copilot_tool_pruning.select_tools_for_copilot` | tools are not all exposed at once; late loading costs cache (memory `load_more_tools_braekker_turen`) |
| Programmatic runtime | **none** | no `run_program` / `execute_code` / batch tool exists. `bash` is the de-facto programmable surface |

Distinction the task asks for: Jarvis has **parallel execution of model-emitted calls** (limited to read-only rounds), but
**no programmatic runtime** in which the model expresses dependencies, conditions, loops or transformations.

## 4. Findings that change the picture

1. **`bash` is 55 % of all calls and is not parallel-safe**, so its batches run sequentially even when the model batches
   them. The model-side question ("does it batch?") and the runtime-side question ("does batching save wall time?") are
   independent: batching bash saves *inference rounds*, not execution time.
2. **A hard cap of 5 calls per round exists in the executor.** The prompt deployed 7/12 says "no upper limit". A round of
   6+ calls loses its tail. **Open question, not yet verified:** whether the dropped calls leave tool-call ids without a
   result in the transcript (provider 400) or are silently lost. This must be settled before any "batch more" push.
3. **Rounds are already small, not rare**: the lever is batch *size* (2 → 4+), not batch *presence*.
4. `bash` heredocs are already ad-hoc programs (3,900 of 14,823 bash calls span 3+ lines). A programmatic surface exists in
   practice; it just has no policy gate per inner operation.

## 5. Harness (this branch)

`scripts/ptx_research/` — offline, deterministic, no network, no paid calls.
- `fixtures.py` — fake tools with side-effect class (read / mutate / approval), latency, result size, injected failure.
- `executor.py` — reference **declarative** executor (arm D): dependency waves, conditions (`op.ok` / `op.failed`),
  bounded fan-out (24 ops), retry without repeating successes, mutation refused unless allowed, approval never executed,
  per-operation delivery (`none` / `summary` / `full`) so raw data can stay out of model context.
- `design.py` — arms A–E, prompts P0–P3, the 12 scenarios (5 negative controls where batching is wrong), `RunRecord`
  with the required metrics (cold/warm kept separate, program-writing tokens counted separately).
- `baseline.py` — arm A from the production event bus (rounds from `runtime.agentic_round_start`, never `content_json`).
- `tests/test_ptx_research.py` — 9 tests; five mutations (condition check, retry cache, mutation gate, eligibility,
  delivery mode) each turn a test red.

Not built on purpose: arm C (dynamic program). Its sandbox is a security decision, not a research detail (see §7).

## 6. Experiment plan for phase 2 (needs a go: real DeepSeek calls)

Matrix: 5 arms × 4 prompt levels × 12 scenarios × ≥5 repeats, cold and warm separated, same model/route as production
(`deepseek-flash`, thinking `high`) first; direct-to-API runs and through-Jarvis runs in pairs so model effects and
Jarvis context effects can be told apart. Read-only fixtures only; scenario 12 must stop at approval. Cost estimate to be
stated before running. Success is **situational** (right mechanism per scenario, including *not* batching in the
negative controls), not a high batching rate.

## 7. Preliminary recommendation (not a conclusion)

1. Fix the contradiction first: align the 5-call cap with the prompt (raise the cap after checking transcript pairing, or
   say "up to 5"). This is independent of the research.
2. Before building anything programmatic, measure whether lifting `bash` out of the all-or-nothing allow-list for
   *read-only* commands would matter: it is where 67 % of multi-call rounds stall. That needs a command classifier, and
   `git_command_classification.py` already exists.
3. Only then run phase 2, with arm C implemented as a thin tool whose every inner call goes through
   `tool_execution_gateway` — never a second dispatch path.
